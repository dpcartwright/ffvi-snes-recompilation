#!/usr/bin/env bash
# Gate: is the recorded generation lock still true of the program on disk?
#
#   tools/gen-lock-check.sh [lockfile]     # default: port/gen.lock
#
# Recomputes every field via tools/gen-lock.sh --print (which writes nothing) and compares
# the current on-disk state against the recorded lock, one line per field. This is the
# reproducibility gate the defect names: "can this build be reproduced" and "did this run
# use the program the repo says it used" collapse into `tools/gen-lock-check.sh`.
#
# Exit codes follow the per-gate convention documented in tools/directives-check.sh
# (0 pass / 1 fail / 2 usage-or-setup):
#   0  every recorded field matches the current tree — the recorded generation is the
#      generation on disk,
#   1  at least one recorded field differs — the recorded generation is NOT what is on
#      disk (a regeneration happened without a new lock, or the tree drifted),
#   2  the lock is absent — nothing has ever been recorded (the defect, unfixed).
#
# `lock_written_utc` is a stamp about the lock itself, not tree state, so it is exempt
# from comparison (a lock written yesterday must still pass today); it is reported as
# `stamp`. Only the lock's own keys are verified; a key the current schema computes but
# the lock does not record is reported as `note` and does not fail (schema grows additively).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; cd "$ROOT"

case "${1:-}" in
  --help|-h)
    cat <<'USAGE'
usage: tools/gen-lock-check.sh [lockfile]

Verify port/gen.lock (or the given lockfile) against the current on-disk program, one line
per field, recomputed by tools/gen-lock.sh --print (no writes). Exit codes, matching the
tools/directives-check.sh convention: 0 all fields match · 1 fields differ · 2 lock absent.
USAGE
    exit 0 ;;
  -*) echo "gen-lock-check: unknown option: $1" >&2; exit 2 ;;
esac

LOCKFILE="${1:-$ROOT/port/gen.lock}"
if [ ! -f "$LOCKFILE" ]; then
  echo "gen-lock-check: no lock file: $LOCKFILE" >&2
  echo "  (run tools/gen-lock.sh — a program with no recorded generation is exactly the defect" >&2
  echo "   docs/status/2026-12-05-aot-build-not-reproducible.md describes)" >&2
  exit 2
fi

CUR=$(mktemp)
trap 'rm -f "$CUR"' EXIT
if ! "$ROOT/tools/gen-lock.sh" --print > "$CUR"; then
  echo "gen-lock-check: tools/gen-lock.sh --print failed; cannot compute the current lock" >&2
  exit 1
fi

n=0; diffs=0
while IFS= read -r line; do
  case "$line" in ''|'#'*) continue ;; esac
  key=$(printf '%s\n' "$line" | sed -E 's/^[[:space:]]*([^=[:space:]]+)[[:space:]]*=.*/\1/')
  [ -n "$key" ] || continue
  if [ "$key" = lock_written_utc ]; then
    echo "stamp lock_written_utc (not compared: a stamp about the lock, not tree state)"
    continue
  fi
  lockval=$(printf '%s\n' "$line" | sed -E 's/^[[:space:]]*[^=]*=[[:space:]]*//')
  n=$((n + 1))
  curval=$(sed -n -E "s/^[[:space:]]*${key}[[:space:]]*=[[:space:]]*(.*)$/\1/p" "$CUR" | head -1)
  if [ -z "$curval" ]; then
    echo "FAIL $key: recorded in the lock but the generator no longer computes it (schema drift?)"
    diffs=$((diffs + 1))
  elif [ "$curval" = "$lockval" ]; then
    echo "ok   $key = $lockval"
  else
    echo "FAIL $key: lock=$lockval tree=$curval"
    diffs=$((diffs + 1))
  fi
done < "$LOCKFILE"

if [ "$diffs" -gt 0 ]; then
  echo "gen-lock-check: $n fields compared, $diffs differ — the recorded generation does NOT match the on-disk program"
  exit 1
fi
echo "gen-lock-check: $n fields compared, all match — the recorded generation matches the on-disk program"
