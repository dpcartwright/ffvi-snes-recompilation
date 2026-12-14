#!/usr/bin/env bash
# Build and run the Enhanced edition (SNES Advance v1.7) as a standalone native
# headless binary, and print its frame hashes. This is the Phase 4.1 *plumbing*
# proof: the patched image recompiles to native C, boots, and is run-to-run
# deterministic. It is NOT a coverage or correctness gate (the new $F0+ code and
# the story corpus are Phase 4.2/4.4).
#
#   tools/enhanced-verify.sh [frames] [hash-every]
#
# It writes only under build/ (git-ignored) and never touches the committed
# Vanilla tree (port/src/gen) or the committed config. The one-binary product
# (both editions in one executable, edition chosen at boot) is ADR 0032's
# follow-up: it needs the fork image callback, which this script deliberately
# does not require — it links the Enhanced tree alone.
#
# Steps, all re-runnable:
#   1. ingest authority/snes_advance_v1.7.dispatch.json  -> build/auth-enh
#   2. v2_emit ... --module-id enhanced --module-prefix enh -> build/enh-gen-mod
#   3. stage a scratch port at build/port-enh linking that tree + its funcs.h
#   4. cmake configure + build ff3_headless, then run the patched image
#   5. build the same tree for wasm32 with Emscripten (pinned emsdk image),
#      then compare native vs wasm frame hashes for bit-identity (see note).
#
# The wasm build needs the scratch port's framework symlinks to be RELATIVE:
# the docker container mounts $PWD as /w and builds there, so absolute symlinks
# would point at host paths the container cannot see. The native build (which
# runs before the wasm one) does not care.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
FRAMES="${1:-3600}"
EVERY="${2:-1200}"

ROM="vanilla/ffvi_snes_advance_v1.7.sfc"
AUTH="authority/snes_advance_v1.7.dispatch.json"
IMAGE="${EMSDK_IMAGE:-emscripten/emsdk:4.0.6}"
[ -s "$ROM" ] || { echo "missing $ROM (the pinned hack image)"; exit 2; }
[ -s "$AUTH" ] || { echo "missing $AUTH"; exit 2; }
# Scratch space for the compiler/emitter; overridable via TMPDIR. Default is under
# build/ (git-ignored) so a run never writes outside the tree and no host-specific
# mount is needed.
export TMPDIR="${TMPDIR:-$ROOT/build/tmp-cc}"
mkdir -p "$TMPDIR"

echo "== 1. ingest the hack authority =="
rm -rf build/auth-enh build/auth-enh-mod; cp -r port/recomp build/auth-enh
# The 4 MiB image cannot carry the vanilla WRAM-routine directives: analyze.rs
# appends the blob at a $8000-aligned offset and rejects synth_bank >= $80, which
# a 4 MiB ROM reaches at once (a vanilla 3 MiB ROM reaches $60). They are a
# vanilla coverage optimisation, not needed to boot the hack.
sed -i -E 's/^(ram_routine )/#enh-stripped \1/' build/auth-enh/*.cfg
cp port/recomp/generate.toml port/recomp/symbols.toml build/auth-enh/
sed -i 's/^emit = false/emit = true/' build/auth-enh/symbols.toml
# --out-dir must be a NEW directory (the tool refuses an existing one, and
# refuses to write into its own --cfg-dir), so the ingest reads the staged
# cfg tree and writes an enriched copy under build/auth-enh-mod.
python3 external/snesrecomp/tools/ingest_disassembly_authority.py \
  --rom "$ROM" --authority "$AUTH" --cfg-dir build/auth-enh --out-dir build/auth-enh-mod

echo "== 2. generate the Enhanced tree (unprefixed: this is the port's MAIN module) =="
# No --module-id/--module-prefix here on purpose. A standalone Enhanced build is
# ONE program module, so the tree must define the framework's unprefixed tables
# (g_dispatch_table, g_aot_resume_table, ...) that cpu_state.c references. The
# module-prefixed tree (build/enh-gen-mod, ADR 0032) is for the one-binary,
# two-module product and will NOT link as the sole module.
rm -rf build/enh-gen
# --aot-resume turns on the resume-replay codegen in every entry (requires
# --region-paced); the framework references the resume tables, so it is required.
python3 external/snesrecomp/tools/v2_emit.py \
  --rom "$ROOT/$ROM" --cfg-dir "$ROOT/build/auth-enh-mod" --out-dir "$ROOT/build/enh-gen" \
  --cfg-roots --instruction-blocks --region-paced --aot-resume --no-link-closure-check

echo "== 3. stage a scratch port =="
# The scratch port is rebuilt clean from scratch every run.
rm -rf build/port-enh
mkdir -p build/port-enh
cp port/CMakeLists.txt port/headless -r build/port-enh/ 2>/dev/null || true
# CMakeLists.txt reads VERSION (line 17) and framework_pins.txt beside it; the
# staged port must carry both or configure fails "failed to open VERSION".
cp port/VERSION port/framework_pins.txt build/port-enh/ 2>/dev/null || true
cp -r port/src build/port-enh/src
# `cp -r port/src` also brings the committed Vanilla tree at src/gen; drop it so
# the Enhanced module can be linked in its place. Relative symlinks: see the note
# at the top of this file (the wasm container mounts $PWD as /w).
rm -rf build/port-enh/src/gen
ln -s ../../../build/enh-gen build/port-enh/src/gen
ln -s ../../external/snesrecomp build/port-enh/snesrecomp
cp -r port/recomp build/port-enh/recomp
cp -r port/mods build/port-enh/mods
# The scratch port's recomp/funcs.h is the header the port sources include; it is
# the same declaration set as the staged cfg's, so copy it from there.
cp build/auth-enh/funcs.h build/port-enh/recomp/funcs.h
# A per-edition identity: the patched image's digest + 4 MiB size.
sed -e 's/^expected_sha256 .*/expected_sha256 = 3c128e41751686d25d3199eae24a1f8179169a9910e18eeab6339e915c88017f/' \
    -e 's/^rom_size .*/rom_size        = 4194304/' \
    -e 's/^rom_file .*/rom_file        = ffvi_snes_advance_v1.7.sfc/' \
    -e 's/^expected_crc32 .*/expected_crc32  = 00000000/' \
    -e 's/^expected_md5 .*/expected_md5    = 00000000000000000000000000000000/' \
    -e 's/^expected_sha1 .*/expected_sha1   = 0000000000000000000000000000000000000000/' \
    port/rom_identity.txt > build/port-enh/rom_identity.txt

echo "== 4. build + run (native) =="
flock /tmp/ffvi-cbuild.lock env TMPDIR="$TMPDIR" cmake -S build/port-enh -B build/port-enh/build \
  -DCMAKE_BUILD_TYPE=Release -DFF3_HEADLESS=ON -DFF3_HEADLESS_ONLY=ON -DSDL_UNIX_CONSOLE_BUILD=ON >/dev/null
flock /tmp/ffvi-cbuild.lock env TMPDIR="$TMPDIR" cmake --build build/port-enh/build --target ff3_headless --parallel 4 >/dev/null
run_once() { build/port-enh/build/ff3_headless "$ROM" "$1" "$1" 2>/dev/null | grep '^hash'; }
echo "-- first run --";  A="$(run_once "$EVERY")"; echo "$A"
echo "-- second run (determinism) --"; B="$(run_once "$EVERY")"; echo "$B"
[ "$A" = "$B" ] && echo "DETERMINISTIC: identical hashes across runs" || { echo "NON-DETERMINISTIC"; exit 1; }
echo "-- extended run ($FRAMES frames) --"
build/port-enh/build/ff3_headless "$ROM" "$FRAMES" "$EVERY" 2>/dev/null | grep '^hash'

echo "== 5. build ff3_headless for wasm32 (docker, $IMAGE) =="
# The scratch port's framework symlinks are relative so the container sees the
# same tree at /w/build/port-enh. The image's CMake (3.22) is older than the
# shared-cores submodules need (3.24), so CMake 3.31.4 is pip-installed into
# the throwaway container (PYTHONPATH makes it importable); zlib comes from
# Emscripten's port, built in the same run (embuilder ignores EM_CACHE, so its
# cache does not survive the run). No flock needed: nothing else may run
# cmake concurrently.
rm -rf build/port-enh/build-wasm
# shellcheck disable=SC2016
docker run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp -v "$ROOT:/w" -w /w "$IMAGE" bash -c '
  set -e
  python3 -m pip install -q --target /tmp/cm cmake==3.31.4 >/dev/null 2>&1
  export PATH=/tmp/cm/bin:$PATH PYTHONPATH=/tmp/cm
  embuilder build zlib >/dev/null
  Z=/emsdk/upstream/emscripten/cache/sysroot
  emcmake cmake -S build/port-enh -B build/port-enh/build-wasm -DCMAKE_BUILD_TYPE=Release -DFF3_HEADLESS=ON -DFF3_HEADLESS_ONLY=ON \
    -DZLIB_INCLUDE_DIR=$Z/include -DZLIB_LIBRARY=$Z/lib/wasm32-emscripten/libz.a >/dev/null
  cmake --build build/port-enh/build-wasm --target ff3_headless -j"$(nproc)" >/dev/null'

echo "== 6. native <-> wasm hash parity ($FRAMES frames every $EVERY) =="
build/port-enh/build/ff3_headless "$ROM" "$FRAMES" "$EVERY" 2>/dev/null | grep '^hash' > build/enh-native-hashes.txt
node build/port-enh/build-wasm/ff3_headless.js "$ROM" "$FRAMES" "$EVERY" 2>/dev/null | grep '^hash' > build/enh-wasm-hashes.txt
echo "-- native --"; cat build/enh-native-hashes.txt
echo "-- wasm --";   cat build/enh-wasm-hashes.txt
if diff -q build/enh-native-hashes.txt build/enh-wasm-hashes.txt >/dev/null; then
  echo "PARITY: identical"
else
  echo "PARITY: MISMATCH"; diff build/enh-native-hashes.txt build/enh-wasm-hashes.txt || true
  exit 1
fi
