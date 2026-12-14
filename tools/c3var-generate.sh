#!/usr/bin/env bash
# Generate the private exit-fact tree (build/c3var) through the real pipeline.
#
# This is NOT a reimplementation of the generation steps. It is a thin, one-off
# driver for the shape the real script cannot take: the same directives and
# passes the control was built with, applied to `build/c3var/port` instead of
# `port/`. `tools/aot-trial.sh` is now run directly from here with
# `TRIAL_DIRS=1` so it uses its own tag-suffixed work dirs and never touches
# the shared `build/recomp-aot` / `build/authority-cfg-aot` overlay that
# `why_lle.py`, `directives-check.sh` and `build/cfg-archive` read.
#
# The one thing this driver still has to do itself is apply the rewrite's
# directives, since those are the experiment (docs/research/28). Everything else
# is the real script's job; the old copy of the steps is gone.
#
# Usage:
#   tools/c3var-generate.sh [--trial]     # --trial = also print a manifest diff
# Set TAG to override the trial tag (default c3var); the node-count and
# AOT/LLE numbers are printed by the script, not by the parent shell.
set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TREE="$ROOT/build/c3var"
TAG="${TAG:-c3var}"

# The gate the parent set: roots/AOT and node counts must be near the committed
# control or the run is broken rather than interesting. Do not interpret
# anything if the gate fails; do not report the c30012 result at all if the
# c30000 control moves (see `# 3b` in tools/c3var-assert.sh).
#
# Standing rule, generalized from this experiment (parent, 2026-12-05): every
# experiment needs a change that MUST produce zero movement, reported first, as
# a check on the harness itself. Here that is the `c30000` control; the gate
# exits 1 if it moves. The co-sim lesson behind the rule: a stale reference side
# was invisible in the results and only visible in mtimes nobody printed, so
# three hours nearly went to a verdict that could prove nothing.
CONTROL_ROOTS=6873
CONTROL_NODES=13820

[ -d "$TREE/recomp" ] || { echo "no private game tree at $TREE (need $TREE/recomp)"; exit 2; }
[ -d "$TREE/src" ] || { echo "no private game tree at $TREE (need $TREE/src)"; exit 2; }
"$ROOT/tools/c3var-assert.sh" || exit 1

# The emit flip is NOT applied by this driver. `tools/aot-trial.sh:45` already
# does it: [ "$EMIT" = all ] && sed -i 's/^emit = false/emit = true/'
# "$RECDIR"/symbols.toml — and with `EMIT=all` as the default (`:12`) and
# `RECDIR=build/recomp-aot-$TAG` under `TRIAL_DIRS=1` (`:33`), the step runs on
# the copy the script itself makes of `$PORT/recomp`. The driver has no
# business reaching into a work dir the script owns; that is how the old copy
# got the emit trap past me in the first place. This line exists so the next
# reader does not "fix" it by adding a duplicate sed.
echo "=== generating the private tree through the real pipeline (TRIAL_DIRS=1, CFG_SNAPSHOT=0) ==="
PORT=build/c3var TAG="$TAG" TRIAL_DIRS=1 CFG_SNAPSHOT=0 \
  "$ROOT/tools/aot-trial.sh" 2>&1 | tail -30

echo "=== manifest lands in $TREE/src/gen ==="
ls -la "$TREE/src/gen" 2>/dev/null | head

echo "=== sanity gate: roots / nodes against the committed control ==="
"$ROOT/tools/c3var-manifest-gate.sh" || exit 1
