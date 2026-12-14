#!/usr/bin/env bash
# Regenerate src/gen/*.c for Final Fantasy III from a verified ROM.
#
# Generated C is derived from copyrighted ROM data and is never committed;
# every developer regenerates from their own copy. The ROM digests come from
# rom_identity.txt, which the build and the release workflow read too, so
# there is one place to change when a revision changes.
#
# Flags:
#   --rom <path>  ROM to generate from. Defaults to SNESRECOMP_ROM, a known
#                 filename at the repo root, then the path in rom.cfg (which
#                 the setup wizard writes). The ROM does not have to live in
#                 the repo — keeping it on your own drive is the better
#                 habit, and SNESRECOMP_ROM sets it once for a shell.
#   --no-verify   skip the ROM digest check (for a revision this project has
#                 not been pinned to yet — expect the generated C to differ)
#   --cfg-roots   seed analysis from every func declaration in recomp/*.cfg
#   -h|--help     this message
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
# The caller's cwd, kept because the cd below discards it: a --rom given as a
# relative path is anchored here, in the caller's shell, not under $ROOT.
INITIAL_PWD="$(pwd)"
cd "$ROOT"

VERIFY=1
CFG_ROOTS=0
ROM=""
while [ $# -gt 0 ]; do
  case "$1" in
    --rom) ROM=$2; shift 2 ;;
    --no-verify) VERIFY=0; shift ;;
    --cfg-roots) CFG_ROOTS=1; shift ;;
    -h|--help) sed -n '2,/^set -euo/p' "$0" | sed -n '/^# /p' | sed 's/^# //'; exit 0 ;;
    *) echo "regen.sh: unknown flag: $1 (try --help)" >&2; exit 2 ;;
  esac
done

SNESRECOMP_ROOT="${SNESRECOMP_ROOT:-snesrecomp}"
CLI="$SNESRECOMP_ROOT/snesrecomp_cli.py"
if [ ! -f "$CLI" ]; then
  echo "regen.sh: $CLI missing — run: git submodule update --init --recursive" >&2
  exit 1
fi

PYTHON=${PYTHON:-}
if [ -z "$PYTHON" ]; then
  # Windows App Execution Aliases can exist on PATH without running Python:
  # the alias prints a real Python 3 version but cannot run a script, so it
  # must not be the thing we then hand the CLI to. Ask each candidate to name
  # its own real executable (sys.executable is the resolved path, not the
  # alias) and use that — one and the same interpreter is probed and used.
  for _snes_python in python3 python; do
    if ! command -v "$_snes_python" >/dev/null 2>&1; then continue; fi
    _snes_real=$("$_snes_python" -c 'import sys, os
if sys.version_info[0] != 3: sys.exit(1)
print(os.path.realpath(sys.executable))' 2>/dev/null) || continue
    [ -n "$_snes_real" ] && [ -x "$_snes_real" ] || continue
    PYTHON=$_snes_real
    break
  done
fi
if [ -z "$PYTHON" ]; then
  echo "regen.sh: no python3 on PATH" >&2
  exit 1
fi

# The framework parses rom_identity.txt (the same parser CI uses), so this
# script carries no copy of a digest to forget on a revision bump.
IDENTITY="$SNESRECOMP_ROOT/tools/rom_identity.py"
EXPECTED_CRC32="${SNESRECOMP_EXPECTED_CRC32:-$("$PYTHON" "$IDENTITY" "$ROOT/rom_identity.txt" --get expected_crc32)}"
EXPECTED_SHA256="${SNESRECOMP_EXPECTED_SHA256:-$("$PYTHON" "$IDENTITY" "$ROOT/rom_identity.txt" --get expected_sha256)}"

# The framework owns the search: --rom, then SNESRECOMP_ROM, then a known
# name in port/ (the --project-root it is given), then rom.cfg there.
RESOLVE=(resolve-rom --project-root "$ROOT"
         --name "ff3_us_v1.1.sfc" --name "finalfantasyiii.sfc" --name "finalfantasyiii.smc")
# A --rom given as a relative path is anchored against the caller's working
# directory (kept in INITIAL_PWD, since the cd above discarded it), exactly
# as the shell would resolve it in the caller's command line. The framework
# CLI joins an unanchored --rom onto --project-root instead, so passing it on
# as-is would report it under the wrong directory. A path already anchored
# (absolute or drive-letter) is handed through untouched.
if [ -n "$ROM" ]; then
  if [ "${ROM:0:1}" != "/" ] && ! [[ "$ROM" =~ ^[A-Za-z]:[\\/] ]]; then
    ROM="$INITIAL_PWD/$ROM"
  fi
  RESOLVE+=(--rom "$ROM")
fi
if ! ROM=$("$PYTHON" "$CLI" "${RESOLVE[@]}"); then
  echo "regen.sh: pass --rom /path/to/ff3_us_v1.1.sfc, set SNESRECOMP_ROM, put it" >&2
  echo "          in port/ (the build's project root), or record its path in" >&2
  echo "          rom.cfg there. You must" >&2
  echo "          legally own a copy of Final Fantasy III." >&2
  exit 1
fi
ROM=${ROM%$'\r'}  # Windows Python ends lines with CRLF

VERIFY_ARGS=()
if [ "$VERIFY" -eq 1 ]; then
  VERIFY_ARGS=(--expected-crc32 "$EXPECTED_CRC32" --expected-sha256 "$EXPECTED_SHA256")
  echo "== Verifying $ROM =="
  "$PYTHON" "$CLI" verify-rom --rom "$ROM" "${VERIFY_ARGS[@]}"
else
  echo "== Skipping ROM verification (--no-verify) =="
fi

GEN_ARGS=(--rom "$ROM" --cfg-dir recomp --out-dir src/gen
          --funcs-h recomp/funcs.h --project-root "$ROOT"
          --names recomp/names.toml)
if [ "$CFG_ROOTS" -eq 1 ]; then GEN_ARGS+=(--cfg-roots); fi
if [ "$VERIFY" -eq 1 ]; then GEN_ARGS+=("${VERIFY_ARGS[@]}"); fi

echo "== Generating src/gen =="
"$PYTHON" "$CLI" generate "${GEN_ARGS[@]}"

echo
echo "Done. Build with:"
echo "  cmake -S . -B build -DCMAKE_BUILD_TYPE=Release && cmake --build build -j"
