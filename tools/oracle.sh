#!/usr/bin/env bash
# Run the snesref oracle (snes9x, test-only) with EVERY output pinned under an output dir.
# snesref otherwise writes snesref_audio.wav / snesref_trace.jsonl / dumps into the cwd, which is
# how ROM-derived files once got committed (docs/status, incident 2026-12-02).
#
#   tools/oracle.sh <out-dir> <script|-> [extra KEY=VAL env ...]
#   e.g. tools/oracle.sh build/replay/ow replay/opening_walk.txt
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$(mkdir -p "$1" && cd "$1" && pwd)"; SCRIPT="$2"; shift 2
SRAM="$ROOT/build/replay/sram_zero.bin"
[ -f "$SRAM" ] || { mkdir -p "$(dirname "$SRAM")"; head -c 8192 /dev/zero > "$SRAM"; }
cd "$OUT"   # anything snesref still drops in its cwd lands here, not in the repo root
env SNESREF_HEADLESS=1 SNESREF_WRAM_FILL=0 SNESREF_SRAM_IN="$SRAM" \
    SNESREF_DUMP_DIR="$OUT" SNESREF_WAV="$OUT/audio.wav" SNESREF_TRACE_FILE="$OUT/trace.jsonl" \
    ${SCRIPT:+SNESREF_SCRIPT="$(cd "$ROOT" && realpath "$SCRIPT")"} "$@" \
    "$ROOT/build/snesref/snesref" "$ROOT/external/snes9x/libretro/snes9x_libretro.so" "$ROOT/vanilla/ff3_us_v1.1.sfc"
