#!/usr/bin/env bash
# Run every story-point corpus entry (tools/save_corpus.py) on one port build, in parallel.
#
#   tools/save-corpus-run.sh <exe-dir> <out-dir> [corpus-dir=build/saves/corpus] [jobs=8]
#
# Each entry goes through tools/tas-run.sh with its own SRAM image and movie (TAS_SRAM, TAS_INPUT,
# FF3_INPUT_OFFSET=0), with full-state dumps at the middle and last frame. Each entry is an
# independent job on the xargs -P pool; it runs in a copy of <exe-dir> (binary + Configs) under
# <out-dir>/w<N>, claimed non-blocking (flock -n) so a stuck save can never hold up the queue.
# A save that fails to terminate is bounded by SAVE_RUN_TIMEOUT (default 900s; a normal save is
# ~2-3 min). A save whose slot was still busy gets a single serial retry in its own timed-out
# run's worker dir (the stuck process is killed by then). Writes <out-dir>/summary.tsv: id,
# interpreted instructions, all instructions, percent, exit code. Extra environment passes
# through (as with tas-run.sh). The tool also writes <out-dir>/build-identity.txt: the sha256
# of the binary in every worker dir, and <out-dir>/<id>/run.log + <out-dir>/<id>/rc:
# per-entry log and exit code.
# Residual risks (not exercised by the acceptance harness):
#  - the retry path calls run_one WITHOUT the flock, so if a timed-out process were
#    somehow still alive it would share its worker dir and out-dir with the retry
#    (acceptable given timeout -k 30, but an assumption);
#  - the retry reuses the worker dir's binary + Configs, so a worker dir that lacks
#    them makes the retry fail silently and the row stay MISSING - a safe failure,
#    but a MISSING row after the retry is not proof the save is unrunnable.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Absolute paths everywhere: the corpus dir and the exe-dir are interpolated
# directly into the per-entry `tas-run.sh` environment, and they get copied into
# every worker dir, so a relative path would resolve against whatever cwd the
# host process lands in, not this shell's (learned lesson, 2026-12-09,
# docs/plan/2026-12-09-toward-zero-and-readable-c.md §7). A non-directory or
# missing path is a fatal input error, not a MISSING row.
EXE_DIR="$(readlink -f "$1")" || { echo "save-corpus-run: exe-dir '$1' does not resolve" >&2; exit 2; }
[ -d "$EXE_DIR" ] || { echo "save-corpus-run: exe-dir '$1' resolved to '$EXE_DIR' which is not a directory" >&2; exit 2; }
mkdir -p "$2"; OUT="$(cd "$2" && pwd)"
CORPUS="$(readlink -f "${3:-$ROOT/build/saves/corpus}")" || { echo "save-corpus-run: corpus dir '${3:-$ROOT/build/saves/corpus}' does not resolve" >&2; exit 2; }
[ -d "$CORPUS" ] || { echo "save-corpus-run: corpus dir '${3:-$ROOT/build/saves/corpus}' resolved to '$CORPUS' which is not a directory" >&2; exit 2; }
JOBS="${4:-8}"
SAVE_RUN_TIMEOUT="${SAVE_RUN_TIMEOUT:-900}"
[ -f "$CORPUS/manifest.json" ] || { echo "save-corpus-run: $CORPUS/manifest.json missing (tools/save_corpus.py build)" >&2; exit 2; }
# Per-entry input gate: refuse to dispatch any entry whose corpus input file is
# absent or empty. An empty .input.txt replays nothing (the 2026-12-05 lesson: a
# relative or empty movie silently unreadable by both sides yields a
# convincing-but-meaningless pass), and an empty .srm loads a zeroed RAM the
# movie cannot correct; either way the host reaches its stats line with the wrong
# state, which is a whole pipeline cycle lost. Gate at dispatch, not inside
# run_one, so the diagnosis names the entry id before anything runs, and exit 2
# with the reason on stderr instead of burning 55 timeout slots and printing
# 55 silent MISSING rows.
python3 -I -c '
import json, os, sys
corpus = sys.argv[1]
bad = []
for e in json.load(open(os.path.join(corpus, "manifest.json"))):
    eid = e["id"]
    for ext in (".srm", ".input.txt"):
        p = os.path.join(corpus, eid + ext)
        if not os.path.isfile(p): bad.append(eid + ext + ": absent")
        elif os.path.getsize(p) == 0: bad.append(eid + ext + ": empty")
for b in bad: print("save-corpus-run: input gate: " + b, file=sys.stderr)
sys.exit(2 if bad else 0)
' "$CORPUS"
# Build identity: the sha256 of every worker's copy, recorded before the run, so
# a worker dir that turns out to hold a different program is caught against
# instead of silently measured on it. A corpus row is meaningless without this.
BUILD_ID="$OUT/build-identity.txt"; : > "$BUILD_ID"
for w in $(seq 1 "$JOBS"); do
  mkdir -p "$OUT/w$w"; touch "$OUT/w$w.lock"
  cp "$EXE_DIR/FinalFantasyIiiSNESRecomp" "$OUT/w$w/"; cp -r "$EXE_DIR/Configs" "$OUT/w$w/" 2>/dev/null || true
  sha256sum "$OUT/w$w/FinalFantasyIiiSNESRecomp" | sed "s|$OUT/w$w/||" >> "$BUILD_ID"
done
python3 -I -c 'import json,sys; [print(e["id"], e["frames"]) for e in json.load(open(sys.argv[1]))]' "$CORPUS/manifest.json" > "$OUT/entries.txt"
run_one() {  # <worker> <id> <frames>
  # Per-entry input gate: a missing or empty .srm/.input.txt is an unusable entry
  # and must be visible. An empty/relative input replays nothing; the host then
  # happily reaches its stats line against the wrong state (2026-12-05 lesson: a
  # relative movie is silently unreadable by both sides and yields a
  # convincing-but-meaningless pass). Fail visibly, before the host runs.
  [ -s "$CORPUS/$2.srm" ] || { echo "$2: input gate: missing/empty $CORPUS/$2.srm" | tee -a "$OUT/$2/run.log" >&2; echo 2 > "$OUT/$2/rc"; return 2; }
  [ -s "$CORPUS/$2.input.txt" ] || { echo "$2: input gate: missing/empty $CORPUS/$2.input.txt" | tee -a "$OUT/$2/run.log" >&2; echo 2 > "$OUT/$2/rc"; return 2; }
  mkdir -p "$OUT/$2"
  # Per-entry failure capture: the old `> /dev/null 2>&1 || echo ...` swallowed
  # everything, so a failing run left no evidence beyond a MISSING row with an
  # empty entry dir (the 2026-12-09 iter4 incident, 39 entries, had no
  # way to diagnose it after the fact). Save the log in the entry dir and record
  # the exit code in a file summary_pass can read across the xargs subshell.
  TAS_SRAM="$CORPUS/$2.srm" TAS_INPUT="$CORPUS/$2.input.txt" FF3_INPUT_OFFSET=0 \
    timeout -k 30 "$SAVE_RUN_TIMEOUT" "$ROOT/tools/tas-run.sh" "$OUT/w$1" "$OUT/$2" "$3" "$(($3 / 2))" "$3" \
    >> "$OUT/$2/run.log" 2>&1
  rc=$?
  echo "$rc" > "$OUT/$2/rc"
  [ "$rc" = 0 ] || echo "$2: exit $rc (see $OUT/$2/run.log)" >&2
  return "$rc"
}
export -f run_one; export ROOT OUT CORPUS SAVE_RUN_TIMEOUT
# Each save is one independent job on the xargs -P pool and claims its worker dir with a
# non-blocking lock (flock -n), so a stuck save can never hold up the queue. A claim that
# loses (the dir is still busy with the previous run of the same save on this slot) is not
# fatal: the summary pass below marks it MISSING and the retry pass retries it serially.
# The pipeline's status is guarded so a nonzero claim never aborts the run under set -e.
awk -v j="$JOBS" '{ print (NR - 1) % j + 1, $1, $2 }' "$OUT/entries.txt" \
  | xargs -P "$JOBS" -L 1 bash -c 'flock -n "$OUT/w$0.lock" bash -c "run_one $0 $1 $2" || exit 1' || true
# The summary pass is the only thing that writes summary.tsv, so it always runs - even if
# the parallel pass died for any reason. A MISSING row is data, never a fatal state.
# The pipefail-safe reader (used by both the first and the retry summary) reads a save's
# stderr.log and returns its stats line, or nothing. Both no-stats cases must yield an
# empty string AND exit 0, or `set -euo pipefail` aborts
# the pass mid-list and silently truncates the summary: the ABSENT log (the save never ran)
# and the PRESENT log with no stats line (the save ran, but never reached its exit - a host
# that was killed, or one still starting). The second case is not hypothetical: on
# 2026-12-08 one such log cut a 29-entry run's summary down to its first five rows, and the
# missing rows were then read as "saves that failed". They had not. A missing row is data,
# never a fatal state. `|| true` is on the whole pipeline because `pipefail` makes grep's
# status the pipeline's, which is exactly what used to kill the pass.
read_line() {
  [ -f "$1" ] || return 0
  grep -h 'interp-stats exit' "$1" 2>/dev/null | tail -1 || true
}
# Written to a temp and moved into place, so a pass that dies partway can never leave a
# truncated summary.tsv behind - the previous one survives instead, which is recoverable.
summary_pass() {
  local tmp="$OUT/.summary.tsv.$$"
  : > "$tmp"
  while read -r id _; do
    line="$(read_line "$OUT/$id/stderr.log")"
    # Third column: per-entry exit code from run_one (survives the xargs -P
    # subshell, because run_one writes $OUT/$id/rc); -1 only when the entry
    # never dispatched or never finished, i.e. a MISSING row from a run that
    # died before this entry's run_one completed.
    rc="$(cat "$OUT/$id/rc" 2>/dev/null || echo -1)"
    printf '%s\t%s\t%s\n' "$id" "${line:-MISSING}" "$rc" >> "$tmp"
  done < "$OUT/entries.txt"
  mv -f "$tmp" "$OUT/summary.tsv"
}
summary_pass
# Pre-clean: any prior worker dir left by a previous pass or a concurrent
# aborted pass would supply a stale binary/config set to the retry. A worker dir
# is not allowed to survive a pass, so remove all of them first (the retry
# re-copies a fresh set for each retried slot), then rebuild exactly the worker
# set that the retry pass is about to use. The parallel dispatch has already
# written its summary.tsv by this point, so removing w$w is safe: it is not the
# parallel pass that re-runs, only the serial retry, and the retry reuses the
# dir it just re-created (never the one the timed-out process wrote into).
rm -rf "$OUT"/w*.retry
for w in $(seq 1 "$JOBS"); do
  [ -d "$OUT/w$w" ] || continue
  mv "$OUT/w$w" "$OUT/w$w.retry"
  mkdir -p "$OUT/w$w"
  cp "$EXE_DIR/FinalFantasyIiiSNESRecomp" "$OUT/w$w/"
  cp -r "$EXE_DIR/Configs" "$OUT/w$w/" 2>/dev/null || true
  sha256sum "$OUT/w$w/FinalFantasyIiiSNESRecomp" | sed "s|$OUT/w$w/||" >> "$OUT/build-identity.txt"
done
# One bounded retry: saves still MISSING after the parallel pass are rerun serially, one at
# a time, in the worker dir they were assigned (the timed-out run is dead by then, so the
# dir is free), with the same SAVE_RUN_TIMEOUT. A save that is still MISSING after this
# single retry stays MISSING.
while IFS=$'\t' read -r id _; do
  [ "$_" = MISSING ] || continue
  slot=$(awk -v id="$id" '$1==id{print NR; exit}' "$OUT/entries.txt")
  frames="$(awk -v id="$id" '$1==id{print $2}' "$OUT/entries.txt")"
  run_one "$(( (slot - 1) % JOBS + 1 ))" "$id" "$frames" < /dev/null
done < <(awk -F'\t' '$2=="MISSING"{print $1"\t"$2}' "$OUT/summary.tsv")
summary_pass
cat "$OUT/summary.tsv"
