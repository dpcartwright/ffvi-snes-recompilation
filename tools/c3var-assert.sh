#!/usr/bin/env bash
# Guard for the private exit-fact tree in build/c3var: assert that its port cfg
# set differs from the committed one *only* in the files the experiment edits,
# and that the directives in it are the exact values this experiment means to
# declare.
#
# Standing expectation, recorded here so the next experiment inherits it: an
# experiment needs a change that MUST produce zero movement, reported first, as
# a check on the harness itself. Here that is the `c30000` control (a
# semantically identical restatement of the broadcast); the manifest gate
# (`tools/c3var-manifest-gate.sh`) exits 1 if it moves. The co-sim lesson behind
# the rule: a stale reference side was invisible in the results and only visible
# in mtimes nobody printed, so three hours nearly went to a verdict that could
# prove nothing.
#
# Why this exists instead of a copy of tools/aot-trial.sh: the risk in a private
# tree is not that generation drifts, it is that the private tree quietly stops
# being the experiment — an edit applied to the wrong copy, or a tree re-seeded
# from `port/` after the directive rewrite, both leave the trial generating the
# committed content and reporting a clean diff against itself. That is a false
# negative and it is invisible: the manifest looks fine. So compare the trees
# to each other and require the intended difference to be exactly what shows up.
#
# The allowed set is the files this experiment legitimately changes:
# - `bankc3.cfg` — the directive rewrite under test (must differ, by assertion 2).
# - `funcs.h` — absent here and that is fine: the real script's `cp` of a
#   generated header into `$PORT/recomp/funcs.h` runs only at build time, so a
#   tree that has never been generated has no funcs.h. It is generated output,
#   not input.
# - `symbols.toml` — `tools/aot-trial.sh:42,45` applies local names and the
#   `emit` flip to the symbols file inside the *copied* `$RECDIR`, so the
#   private tree's committed copy is the untouched one. Asserting the untouched
#   value also pins the trap from `docs/research/28`: a private tree whose
#   symbols carry `emit = true` at rest has been flipped somewhere, and that is
#   not this experiment.
#
# This is read-only. It never writes to a tree and never touches
# build/recomp-aot, build/authority-cfg-aot, or anything under port/.
#
# Usage:  tools/c3var-assert.sh [tree-dir]   (default: build/c3var)
# Exit 0 = clean; 1 = the tree is not the experiment; 2 = tree missing.
set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# The tree is a real game tree, not a staging directory: `recomp/` and `src/`
# sit directly under $TREE, so `PORT=build/c3var` works exactly as the
# committed convention expects (`(cd port && git ls-files | tar -cf - -T -) |
# tar -xf - -C build/<n>`). The only difference from the committed tree is
# inside recomp/.
TREE="${1:-$ROOT/build/c3var}"
SRC="$ROOT/port/recomp"
FAIL=0

[ -d "$TREE/recomp" ] || { echo "FAIL: no $TREE/recomp (is this a real game tree?)"; exit 2; }

CFG="$TREE/recomp/bankc3.cfg"
[ -f "$CFG" ] || { echo "FAIL: no $CFG"; exit 1; }

# 1. The cfg must differ from the committed one only in the directive block:
#    the two broadcast lines replaced by the two comment-and-block groups. Any
#    other hunk is a stray edit that silently changes the experiment.
diff <(grep -v '^#' "$SRC/bankc3.cfg") <(grep -v '^#' "$CFG") > /tmp/c3var-assert.diff 2>&1 || true
removed=$(grep -c '^< exit_mx_at' /tmp/c3var-assert.diff 2>/dev/null || true)
added=$(grep -c '^> exit_mx_variant' /tmp/c3var-assert.diff 2>/dev/null || true)
other=$(grep -cE '^[<>]' /tmp/c3var-assert.diff 2>/dev/null || true)
if [ "${removed:-0}" -ne 2 ] || [ "${added:-0}" -ne 8 ] || [ "${other:-0}" -ne 10 ]; then
  echo "FAIL: cfg diff against committed is not the expected 2-lines-out / 8-lines-in"
  echo "      got: removed $removed, added $added, total changed lines $other"
  echo "      the whole diff is in /tmp/c3var-assert.diff"
  FAIL=1
fi

# 2. The directives must be the exact values the experiment means to declare.
#    A count of lines is a syntax check; pass-through vs control is the whole
#    distinction, so every value is compared.
check_values() {
  local pc="$1" spec have; shift
  for spec in "$@"; do
    have=$(grep -E "^exit_mx_variant ${pc} ${spec%%:*} " "$CFG" 2>/dev/null | head -1 | awk '{print $5" "$6}')
    if [ "$have" != "${spec#*:}" ]; then
      echo "FAIL: $pc entry ${spec%%:*}: have '${have:-MISSING}', want '${spec#*:}'"
      FAIL=1
    fi
  done
}
# c30012 (the hypothesis): the three proven entries keep their own widths, and
# M1X0 is the reviewed 1 0.
check_values c30012 "0 0:0 0" "0 1:0 1" "1 0:1 0" "1 1:1 1"
# c30000 (the control): the broadcast 1 0 restated for every entry.
check_values c30000 "0 0:1 0" "0 1:1 0" "1 0:1 0" "1 1:1 0"

# 3. No broadcast may survive for either target.
for pc in c30000 c30012; do
  k=$(grep -cE "^exit_mx_at ${pc} " "$CFG" 2>/dev/null || true)
  [ "${k:-0}" -eq 0 ] || { echo "FAIL: $pc still carries $k broadcast exit_mx_at lines"; FAIL=1; }
done

# 4. The tree's symbols.toml must be byte-identical to the committed one: the
#    emit flip belongs to the generation step (`aot-trial.sh:45`, on the
#    copied $RECDIR), never to the tree. (Compare by content, not by a count:
#    the pattern `^emit = false` matches at line start only, so a grep -c
#    inside a `|| true` group that returns zero matches prints an empty
#    string, not 0 — which is how this check silently passed on a file whose
#    lines it could not see. The comparison is what makes the check honest.)
if ! diff -q "$SRC/symbols.toml" "$TREE/recomp/symbols.toml" >/dev/null 2>&1; then
  echo "FAIL: private symbols.toml differs from the committed one (emit flip belongs in the copy)"
  FAIL=1
fi

# 5. The readout the run exists to produce, recorded here so the tree and the
#    expectation live in one file (parent, 2026-12-05):
#      - c30012: does the M1X1 node survive the broadcast -> variant rewrite?
#        Survives -> the node came from somewhere other than the broadcast and
#        the experiment's only finding is about continuation widths.
#        Vanishes -> the broadcast was creating it: dead emitted code, which
#        matters for wasm module size (docs/plan/phases.md:105) apart from
#        correctness.
#      - c30000: the control. Zero movement expected; non-zero means generation
#        or diffing is dishonest and neither c30012 result above is readable.
#    Until the run, the mechanism for *why* the M1X1 node exists at all is
#    UNDECIDED: the broadcast is the obvious candidate, but the entry is
#    recorded independently of the broadcast (`ingest_disassembly_authority.py`
#    emits a `func` line for the entry regardless of any exit directive), and
#    the node's `demands` array is its own outgoing calls, not an inbound count.
#    No mechanism claim is committed here.
#    Per-variant results MUST stay separated by variant: the playthrough
#    measurement says $C3:1380-$C3:13CF is 15.94% of interpreted work and sits
#    inside C30003:M1X0 *and* inside the lle_only sibling C3000F:M1X1, so if the
#    game runs that region in M1X1 the c30012 M1X1 line stops being a hypothesis.

echo "=== c3var-assert: $CFG ==="
echo "  cfg diff vs committed: $other changed lines (expected 10: 2 broadcast lines out, 8 variant lines in)"
echo "  values: c30012 pass-through 0 0/0 1/1 0/1 1; c30000 control 1 0 x4"
if diff -q "$SRC/symbols.toml" "$TREE/recomp/symbols.toml" >/dev/null 2>&1; then
  echo "  symbols.toml: identical to committed"
else
  echo "  symbols.toml: DIFFERS FROM COMMITTED"
fi
[ "$FAIL" = 0 ] && echo "OK: the tree is the experiment"
exit $FAIL
