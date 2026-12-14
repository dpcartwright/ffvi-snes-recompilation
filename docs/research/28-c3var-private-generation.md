# 28 — Private-tree generation for the c30000/c30012 exit-fact rewrite

**The trap, stated before anything else: an isolated port tree that skips
`tools/aot-trial.sh:38`'s `sed -i 's/^emit = false/emit = true/' build/recomp-aot/symbols.toml`
generates 36 roots / 13 AOT against the control's 6,873 / 11,346 — a 190×
difference, and the difference is entirely the `sed`.**

The committed `port/recomp/symbols.toml` has **1** `emit = true` line; the
2,440 `emit = true` in `build/authority-cfg-aot/symbols.toml` and the 1,035
`func` lines in `build/authority-cfg-aot/bankc3.cfg` exist only because the
`sed` ran first. So any private tree that skips it is garbage in exactly this
way: the analyzer never sees the promoted symbols, `ingest` emits 0 `func`
lines into the overlay, and the root count collapses from 6,873 to 36. Any
number that agent then reports — node count, AOT / LLE split, diff against the
control — is meaningless. (This is the omission in my own recipe notes too,
which is why it is the first thing here.)

**Status of this experiment: not run; the rewrite is still unmeasured, and the
fix is one line in `tools/c3var-generate.sh`.** I am not running it while the
full-playthrough co-sim has the box. The static picture from
`docs/research/26` is unchanged; this file records the measurement attempt,
the two claims I got wrong, and the one-line fix.

## 1. What I built and what it produced

Private tree per the recipe, with the two `exit_mx_at` lines for
`c30000`/`c30012` replaced by the four `exit_mx_variant` lines each
(`build/c3var/port/recomp/bankc3.cfg:2077-2080, 2087-2090`), passes applied
(`local_names` → `ingest` → `infer_exit`/`exit_pass`/`exitvar`/`prove_exit` →
`generate`), plus `--cfg-roots --instruction-blocks --region-paced` — but
**without** the `EMIT=all` `sed`.

| | committed (reanchor) | private (mine, no sed) |
|---|---|---|
| roots | 6,873 | 36 |
| AOT / LLE | 11,346 / 2,474 | 13 / 23 |
| emit requests (from log) | 2,439 / 2,439 | 0 / 2,439 |
| `func` lines in `authority-cfg/bankc3.cfg` | 1,035 | 0 |

The first three rows are the gap; the fourth row is the *cause* of the gap
(the `sed` in `tools/aot-trial.sh:38`, which I omitted), and its effect on
`build/c3var/authority-cfg/bankc3.cfg` is the 0 `func` lines in the last row.

## 2. The two claims I got wrong in the first draft of this doc

1. I first wrote that the committed tree "already has 2,439 `emit = true` in
   its committed `symbols.toml`", and that `aot-trial.sh`'s `EMIT` flag
   "controls nothing in the v2 emitter". Wrong on both, and the first is
   what made me think my tree was the right instrument: the committed symbols
   file has **0** `emit = true`, and `EMIT=all` *is* the `sed` that makes them
   appear — it writes to the copied `build/recomp-aot/symbols.toml`, which
   `ingest` then copies into the overlay it produces, which is how the 2,440
   `emit = true` and 1,035 `func` lines got into the committed overlay. I
   read the wrong file's line count.
2. I also claimed a manifest diff could not settle the question regardless of
   the emit flag, because under `emit=all` the node count is "structurally
   invariant" to the exit facts. Wrong too: the count is the inventory of
   *all promoted* variants, but the `disposition` and `reasons` fields the
   corpus gate reads are exactly what a changed exit width would move. The
   manifest diff *is* the test, and I would have missed it.

The one thing that *is* true and uninteresting: my tree, as run, cannot be the
comparison — 36 roots are not 6,873. The fix is one line; I did not do it
because the box is loaded and the gate needs two generations plus a build.

## 3. What it would take to actually run this

One line in `tools/c3var-generate.sh` (the `sed` on the copied `symbols.toml`),
plus a second run for the control (with the broadcast left in, for a same-tree
baseline under the same emit config). The two private generations are then
comparable to each other; the corpus remains the gate either way. The report
should be node count, `aot_eligible` / `lle_only` counts, and the reason-list
diff — not per-pin detail, which bloats it.

## 4. Files

- `build/c3var/` — private tree (git-ignored): 508 KB of port sources + 1.7 MB
  of stub C from my `emit=none` run; kept so the rewrite's diff is on record,
  not as a comparison.
- `tools/c3var-generate.sh` — the driver (private tree only; writes only inside
  `build/c3var/`).
- `docs/research/26-c30012-prover-vs-review.md` — the verdict; the
  "wrong level of proof" note on the demand-edge count.
- `docs/research/27-c30000-demand-edges.md` — the `c30000` demand-edge
  question; answer unchanged.
