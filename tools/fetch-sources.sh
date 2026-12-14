#!/usr/bin/env bash
# Fetch every pinned external input into external/ (git-ignored, disposable):
#   external/snesrecomp  — our framework fork at the external.pins tag
#   external/ff6         — everything8215/ff6 disassembly (reference only; GPL-3, never vendored)
#   external/ff6-labels-gpl — GPL-3 routine name map consumed by local_names.py (never vendored).
#                            OPT-IN ONLY (--with-labels): the repository is private today, so a
#                            third-party clone cannot fetch it, and the build does not need it —
#                            port/tools/regen.sh consumes the committed port/recomp/names.toml, and
#                            tools/check-no-rom.sh forbids GPL-derived names in git. Pass a .dbg to
#                            `local_names.py apply` yourself if you have one from another source.
#   external/cc65        — cc65 toolchain source, built to external/cc65/bin (ca65/ld65)
# The ROM is never fetched: it lives in vanilla/ (git-ignored).
#
#   tools/fetch-sources.sh --with-labels   # also fetch external/ff6-labels-gpl (fails if private)
#   tools/fetch-sources.sh --oracle-skip   # stop after the port's own inputs: snesrecomp,
#                            disassembly, labels (opt-in), cc65 — skip snes9x/snesref/sdl2.
set -euo pipefail

WITH_LABELS=0
ORACLE=1
while [ $# -gt 0 ]; do
  case "$1" in
    --with-labels) WITH_LABELS=1 ;;
    --oracle-skip|--no-oracle) ORACLE=0 ;;
    -h|--help) sed -n '2,/^set -euo/p' "$0" | sed -n '1,/^#$/p' | sed 's/^# \?//'; exit 0 ;;
    *) echo "fetch-sources.sh: unknown flag: $1 (try --help)" >&2; exit 2 ;;
  esac
  shift
done

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EXT="$ROOT/external"
mkdir -p "$EXT"

pin() { sed -n "s/^$1 *= *//p" "$ROOT/external.pins" | head -1 | tr -d '[:space:]'; }

fetch() { # name repo ref
  local dir="$EXT/$1" repo="$2" ref="$3"
  if [ ! -d "$dir/.git" ]; then
    git clone --filter=blob:none --no-checkout "$repo" "$dir"
  fi
  git -C "$dir" fetch -q --tags origin
  git -C "$dir" checkout -q --detach "$ref"
  printf '%-11s %s @ %s\n' "$1" "$ref" "$(git -C "$dir" rev-parse --short HEAD)"
}

SR="$(pin snesrecomp)"
fetch snesrecomp "${SR%%#*}" "${SR##*#}"
git -C "$EXT/snesrecomp" submodule update --init --recursive -q   # shared-cores, recomp-net, rbengine

# The port resolves the framework as ${CMAKE_SOURCE_DIR}/snesrecomp, and regen.sh
# reads $SNESRECOMP_ROOT/snesrecomp_cli.py (default: port/snesrecomp). Neither is
# tracked — port/.gitignore:33 keeps /snesrecomp out of git — so this symlink is
# the only thing that can create it. Idempotent; a real checkout you placed by
# hand is never touched.
FWLINK="$ROOT/port/snesrecomp"
# A fresh clone may not have a port/ directory yet if the fetch runs before the
# repo is checked out; mkdir -p keeps the step self-contained.
mkdir -p "$ROOT/port"
if [ -L "$FWLINK" ] && [ ! -e "$FWLINK" ]; then rm -f "$FWLINK"; fi
if [ ! -e "$FWLINK" ]; then
  ln -s ../external/snesrecomp "$FWLINK"
  printf '%-11s %s\n' "snesrecomp" "port/snesrecomp -> ../external/snesrecomp"
elif [ "$(readlink -f "$FWLINK")" != "$(readlink -f "$EXT/snesrecomp")" ]; then
  echo "FAIL: $FWLINK exists but does not resolve to $EXT/snesrecomp" >&2
  echo "      Remove it or point it at the fetched framework, then re-run." >&2
  exit 1
fi
# Local fixes not yet in the fork (patches/snesrecomp/*.patch); idempotent.
for p in "$ROOT"/patches/snesrecomp/*.patch; do
  [ -e "$p" ] || continue
  if git -C "$EXT/snesrecomp" apply --check "$p" 2>/dev/null; then
    git -C "$EXT/snesrecomp" apply "$p" && echo "  applied framework fix: $(basename "$p")"
  elif git -C "$EXT/snesrecomp" apply --reverse --check "$p" 2>/dev/null; then
    echo "  framework fix already applied: $(basename "$p")"   # idempotent re-run
  else echo "FAIL: $p neither applies nor is already applied" >&2; exit 1; fi
done

FF6="$(pin ff6_disassembly)"
fetch ff6 "${FF6%%#*}" "${FF6##*#}"

if [ "$WITH_LABELS" -eq 1 ]; then
  # Opt-in and non-fatal: ff6-labels-gpl is a PRIVATE repository today, so a
  # third-party clone cannot reach it. The build never needs it: regen.sh:90 consumes
  # the committed recomp/names.toml, and check-no-rom.sh:41-52 forbids GPL-derived
  # names in git. If you have a .dbg from another source, pass it to
  # `tools/local_names.py apply` directly.
  LBL="$(pin ff6_labels_gpl)"
  if ! fetch ff6-labels-gpl "${LBL%%#*}" "${LBL##*#}"; then
    echo "WARN: could not fetch ff6-labels-gpl (private repo?) — skipping; the build does not need it" >&2
  fi
else
  printf '%-11s %s\n' "labels" "skipped (opt-in: --with-labels); build does not need it"
fi

CC65="$(pin cc65)"
fetch cc65 "${CC65%%#*}" "${CC65##*#}"
if [ ! -x "$EXT/cc65/bin/ca65" ]; then
  make -C "$EXT/cc65" -j"$(nproc)" bin >/dev/null
fi
"$EXT/cc65/bin/ca65" --version 2>&1 | head -1

if [ "$ORACLE" -eq 0 ]; then
  echo "oracle: skipped (--oracle-skip); port build inputs complete"
  exit 0
fi

# ---- oracle (test-only, never linked into the port): patched snes9x core + snesref ----
S9X="$(pin snes9x)"
fetch snes9x "${S9X%%#*}" "${S9X##*#}"
PATCH="$EXT/snesrecomp/tools/snesref/patches/snes9x-snesref-debug-exports.patch"
if git -C "$EXT/snes9x" apply --check "$PATCH" 2>/dev/null; then git -C "$EXT/snes9x" apply "$PATCH"
elif ! git -C "$EXT/snes9x" apply --reverse --check "$PATCH" 2>/dev/null; then
  echo "FAIL: snesref snes9x patch neither applies nor is already applied" >&2; exit 1; fi
[ -f "$EXT/snes9x/libretro/snes9x_libretro.so" ] || make -C "$EXT/snes9x/libretro" -j"$(nproc)" >/dev/null

SDL2="$(pin sdl2)"
fetch sdl2 "${SDL2%%#*}" "${SDL2##*#}"
if [ ! -d "$EXT/sdl2-install" ]; then   # headless: no X11/Wayland dev headers on this host
  cmake -S "$EXT/sdl2" -B "$EXT/sdl2/build" -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$EXT/sdl2-install" \
    -DSDL_SHARED=OFF -DSDL_STATIC=ON -DSDL_TEST=OFF -DSDL_X11=OFF -DSDL_WAYLAND=OFF -DSDL_KMSDRM=OFF \
    -DSDL_OPENGL=OFF -DSDL_OPENGLES=OFF -DSDL_VULKAN=OFF >/dev/null
  cmake --build "$EXT/sdl2/build" -j"$(nproc)" >/dev/null && cmake --install "$EXT/sdl2/build" >/dev/null
fi
cmake -S "$EXT/snesrecomp/tools/snesref" -B "$ROOT/build/snesref" -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_PREFIX_PATH="$EXT/sdl2-install" >/dev/null
cmake --build "$ROOT/build/snesref" -j"$(nproc)" >/dev/null
echo "oracle: $ROOT/build/snesref/snesref + $EXT/snes9x/libretro/snes9x_libretro.so"
