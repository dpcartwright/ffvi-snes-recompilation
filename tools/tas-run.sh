#!/usr/bin/env bash
# Run a long input movie on one port build,
# the documented way (FF3_INPUT_FILE, FF3_INPUT_OFFSET=212: this host boots 212 frames after snes9x), from
# zero SRAM, with per-frame master clocks and full-state dumps at the given frames.
#
#   tools/tas-run.sh <exe-dir> <out-dir> [frames=72000] [dump-frames...]
#
# Default movie is build/tas/erokky_72k.input.txt (tools/smv_to_input.py). The full 4-hour
# playthrough is build/playthrough/erokky_full.input.txt (885,173 frames) - it needs
# FF3_TAS_TIMEOUT raised, since the default cap is 2 hours of wall clock.
#
# Extra environment (SNESRECOMP_AOT_RESUME=0, FF3_NO_IDLE_POLL=1, ...) passes through, so two runs
# that differ in one lever compare with `diff <out1>/fclk.txt <out2>/fclk.txt` and `cmp` on the dumps.
#
# Zero SRAM, as tools/replay.sh does: the host writes saves/save.srm on exit and the next run would
# boot with it. Use FF3_INPUT_FILE (this script), not the host's --input-script: the latter has no
# offset, so the movie plays a different path and results do not compare with the documented ones.
# The exe-dir is used as-is (config, saves); give each parallel run its own copy.
#
# Story-point corpus (tools/save_corpus.py, tools/save-corpus-run.sh): TAS_INPUT=<movie> TAS_SRAM=<8 KiB
# image> FF3_INPUT_OFFSET=0 replace the TAS movie and the zero SRAM.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EXE_DIR="$(cd "$1" && pwd)"; OUT="$(mkdir -p "$2" && cd "$2" && pwd)"; FRAMES="${3:-72000}"; shift 3 || shift $#
ROM="$ROOT/vanilla/ff3_us_v1.1.sfc"
# Absolute paths are MANDATORY: the host runs with cwd = its own exe dir, so a relative
# TAS_INPUT/TAS_SRAM resolves there, the movie silently fails to load
# (`ff3-input: cannot open <path>`) and the run plays NO input - a convincing but wrong
# trajectory that still prints interp-stats. This has happened twice (2026-12-05 playthrough
# coverage; 2026-12-06 corpus reproduction, blamed on the repo for hours), so normalise here
# rather than trust the caller, and assert after the run.
INPUT="$(readlink -f "${TAS_INPUT:-$ROOT/build/tas/erokky_72k.input.txt}" 2>/dev/null || true)"
[ -n "$INPUT" ] && [ -f "$INPUT" ] || { echo "tas-run: ${TAS_INPUT:-$ROOT/build/tas/erokky_72k.input.txt} missing (tools/smv_to_input.py)" >&2; exit 2; }
SRAM=""
if [ -n "${TAS_SRAM:-}" ]; then
  SRAM="$(readlink -f "$TAS_SRAM" 2>/dev/null || true)"
  [ -n "$SRAM" ] && [ -f "$SRAM" ] || { echo "tas-run: TAS_SRAM $TAS_SRAM missing" >&2; exit 2; }
fi
mkdir -p "$EXE_DIR/saves"; rm -f "$EXE_DIR/saves/save.srm.bak"
if [ -n "$SRAM" ]; then cp "$SRAM" "$EXE_DIR/saves/save.srm"; else head -c 8192 /dev/zero > "$EXE_DIR/saves/save.srm"; fi
{
  # `turbo on` keeps the run unpaced. TURBO=off exists to measure pacing, and the measurement came
  # back: the whole corpus re-run paced is BYTE-IDENTICAL (290,347,825 interpreted instructions,
  # 1,036,798,868 cycles) - the frame budget is in guest cycles (FF3_FRAMECLK), so pacing cannot
  # change which tier runs anything. An earlier comment here claimed unpaced runs therefore skip the
  # idle-poll replay entirely; that was disproved too (FF3_NO_IDLE_POLL=1 takes one save from
  # 3,680,480 to 22,416,756 interpreted instructions, so the replay engages and is load-bearing).
  # Default unchanged. See docs/status/2026-12-05-throughput-and-wram.md.
  echo "turbo ${TURBO:-on}"; at=0
  for f in "$@"; do [ "$f" -gt "$at" ] || continue; echo "wait $((f - at))"; echo "dump f$f"; at=$f; done
  if [ "$FRAMES" -gt "$at" ]; then echo "wait $((FRAMES - at))"; fi
  echo "quit"
} > "$OUT/script.port.txt"
# Coverage capture must be an ABSOLUTE path and must exist: the host runs with cwd = its own exe dir,
# so a relative SNESRECOMP_COVERAGE_DIR resolves inside the tree being tested, its parent is missing,
# and the host logs `[coverage] cannot create capture directory/path` and runs the whole job with NO
# capture. That silently destroyed the playthrough frontier dataset on 2026-12-05 (a 4-hour run that
# looked complete and produced nothing), so normalise and create it here rather than trust the caller.
if [ -n "${SNESRECOMP_COVERAGE_DIR:-}" ]; then
  case "$SNESRECOMP_COVERAGE_DIR" in
    /*) : ;;
    *) SNESRECOMP_COVERAGE_DIR="$PWD/$SNESRECOMP_COVERAGE_DIR" ;;
  esac
  mkdir -p "$SNESRECOMP_COVERAGE_DIR" || { echo "tas-run: cannot create coverage dir $SNESRECOMP_COVERAGE_DIR" >&2; exit 2; }
  export SNESRECOMP_COVERAGE_DIR
fi

FF3_INPUT_FILE="$INPUT" FF3_INPUT_OFFSET="${FF3_INPUT_OFFSET:-212}" SNESRECOMP_DUMP_DIR="$OUT" SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy FF3_INTERP_STATS="${FF3_INTERP_STATS:-1}" \
  FF3_FRAMECLK="1:$FRAMES" timeout "${FF3_TAS_TIMEOUT:-7200}" "$EXE_DIR/FinalFantasyIiiSNESRecomp" --no-launcher \
  --script "$OUT/script.port.txt" "$ROM" > "$OUT/host.log" 2> "$OUT/stderr.log"
grep '^fclk' "$OUT/stderr.log" > "$OUT/fclk.txt"
# Assert the movie actually loaded. A run with no input still prints fclk and interp-stats,
# so without this guard the failure is silent (see the note at the top).
if grep -q 'ff3-input: cannot open' "$OUT/stderr.log" 2>/dev/null; then
  echo "tas-run: the host could NOT open the movie ($INPUT) - it played NO input and its numbers are meaningless" >&2
  exit 3
fi
grep 'interp-stats exit' "$OUT/stderr.log" || true
