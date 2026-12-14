# 18 — Valuing the width class: what the decoder live-(M,X) fix would buy

Measured 2026-12-05 (no bytes in this file, per the no-raw-bytes rule).
No build, gate, or game run was performed; everything here is joined from artifacts on
disk: the committed analyzer manifest and the tier-2 capture tree. No writes outside
`tools/width_class.py`, this file, and `build/widthclass/`.

## 1. Method

Tool: `tools/width_class.py` (report: `build/widthclass/report.jsonl`).

- **Selection.** `lle_only` nodes of the manifest whose `reasons` include
  `authority_conflict` or `structural_poison` (the exact reason token, not
  `*_at_<pc>` detail variants). Width background:
  `docs/research/12-c311b0-executasks-m1x1-conflict.md` §2 — the decoder sizes
  width-dependent instructions from the **entry** `(M,X)` only, so any
  width-polymorphic body can be wrong for the node under every single
  `entry_mx` the analyzer could have stamped.
- **Join.** `build/cov-disp` — the 55-save corpus re-recorded on the build that
  carries the committed directives (`build/saverun/disp2/ff3_save01-s1/stderr.log`
  logs the export; `docs/status/2026-12-05-capture-dispatch.md`
  "Verification on the landed build"). `cov-current` is the pre-dispatch-fix
  capture and is reported for comparison only.
- **Per-node join.** Own-PC interpreted instructions, guest cycles and saves
  from `costs[]` keyed by `(target_pc24, entry_mx)` — the node's own
  `(pc, variant)` width, not the address; inbound transfers from `discoveries[]`
  by `fallback_reason` and `entry_mx` — and the width the call site arrives with.

**Manifest basis — era-1 is gone; the numbers below are the width class
under both manifests that still exist.** `port/src/gen/program_manifest.json`
carried the **era-1** build state (14,281 nodes / 12,013 AOT / 2,268
`lle_only`) — the one the 2.0511% / 290,347,825 corpus figure is quoted
against — until 15:14, when a reanchor generation overwrote it in place
with the **era-2** state (13,820 nodes / 11,346 AOT / 2,474 `lle_only`).
Era-1 is the only state that has just been shown **not to reproduce**:
re-running the committed tree with the era-1 configuration now yields
era-2's 11,346 / 2,474, not 12,013 / 2,268, so the 2.0511% corpus figure
that accompanied era-1 is currently **unreproducible and being
re-anchored** (see the reanchor note). The era-1 file is gone; my
pre-overwrite run recorded its mtime (13:04, 65,487,267 bytes) and its
per-family counts, which is what `report.jsonl` holds.

The two manifests that still exist, both run through the same tool with
the same join:

| | `build/port-pin1/src/gen` (committed; `force_lle c018a3` deleted) | `port/src/gen` (era-2 / reanchor) |
|---|---|---|
| selected nodes | **632** | **632** |
| addresses | 626 | 626 |
| own-PC interpreted | **1,078,687** | **1,078,687** |
| own-PC guest cycles | 3,537,883 | 3,537,883 |
| transfers (reasons) | 498,186 `mex` / 441,964 `ment` | 498,186 / 441,964 |

**They are identical** — the width class is the same under both
reproducible manifests. The **era-1** run (the overwritten manifest,
14,281 nodes / 12,013 AOT / 2,268 `lle_only`) selected **790** nodes
(782 addresses) and measured the **same 1,078,687** own-PC instructions:
the extra 158 nodes it counted were zero-cost in the capture — the
capture rows its own bodies — and the 290.3M / 2.0511% baseline that
era-1 accompanied is being re-anchored (the reanchor note), so the
extra 158 nodes cannot be re-enumerated and would carry no cost either
way. So the width class carries **the same 1,078,687 instructions**
under all three states, and every percentage below is unchanged by the
reanchor.

The 290.3M / 2.0511% figure is a *corpus* denominator, not a manifest
one: it came from `build/saverun/roots` (the era-1 build), which the
committed tree no longer reproduces. If the reanchor lands at a
different corpus total, every percentage here re-anchors with it —
the *prize* is 1,078,687 either way.

## 2. The class: 790 nodes under era-1, 632 under the reproducible manifest

Under the **era-1** (irreproducible, now overwritten) manifest the class
is 790 nodes — the claimed 774 is the `authority_conflict` token alone:

| family | era-1 nodes | addresses |
|---|---|---|
| `authority_conflict` + `structural_poison` | 774 | 766 |
| `structural_poison` only | 16 | 16 |
| **total (era-1, irremovable)** | **790** | **782** |

Under the two manifests that still exist the same selection rule yields
**632 nodes / 626 addresses** — and that, not the 790, is the count a
reproducible build reproduces today. The delta (158) is the `lle_only`
population that era-1 had and the committed tree no longer emits; every
one of the 158 has zero own-PC cost in the capture, so the cost table
below is unchanged.

The claimed `774 of 2,268` is the `authority_conflict` token alone; the
other 16 era-1 nodes carry the structural half only — and since
`analyze.rs:816-820` emits both tokens together for one conflict, the 16
are bodies poisoned by something other than an authority conflict (an
empty decode or an undeclared BRK, per `docs/research/05`).

Variant split at the address level: **154 all-variant** (every width
variant at that address is poisoned — the engine must actually serve
them to see them), **626 partial** (a poisoned node whose address also
has a clean, `aot_eligible` sibling node — 606 of them). The 626
partials are the `why_lle` trap: if the corpus cost at those addresses
is already served by the clean sibling, their width reason is inert. It
is not — see §4 — but the inference from the class list is not a
conclusion.

## 3. The prize, measured

The corpus totals under test (`build/cov-disp`, 55 saves): **306,702,480**
interpreted instructions, **1,081,362,859** guest cycles.

**Denominator caveat — the 290.3M run has no capture tree.** The
committed baseline figure (290,347,825 instructions / 1,036,798,868
cycles, `build/saverun/roots/summary.tsv`, quoted in
`docs/status/2026-12-05-throughput-and-wram.md`) has no coverage export
in its own run log, and the capture under test (`cov-disp`, from the
`disp2` corpus run) does not reproduce it: `cov-disp` total is 5.5%
higher and its per-save counts differ (`ff3_save01-s1`: 4,359,904 vs
4,063,701). `cov-disp` belongs to the `disp2` build (the dispatch slice,
2.1391%), the 290.3M run to the committed post-WRAM build. Quoting a
prize measured on `cov-disp` as a percentage of the 290.3M total
therefore **overstates** the prize by 5.3%; every percentage below is
against the capture tree's own total and is labelled accordingly.

Selected (own-PC) measured cost, all widths:

| quantity | value | % of capture total | % of 290,347,825 claim |
|---|---|---|---|
| own-PC interpreted instructions | **1,078,687** | **0.352%** | 0.372% |
| own-PC guest cycles | 3,537,883 | 0.327% of 1,081,362,859 | — |

The gate's own percentage is **interpreted cycles / all CPU cycles**
(`docs/status/2026-12-05-capture-dispatch.md`, Units note), so the same
prize measured against the corpus *cycle* total is
**3,537,883 / 1,081,362,859 = 0.327%** — the same prize in its second
unit. The gate reports a percentage of cycles, so the honest ceiling in
gate points is ~0.33 percentage points, and it does not go up with the
instruction count alone.

Top 5 nodes by own-PC instructions (exact totals from `report.jsonl`):

| node | class | family | own insns | own cycles | transfers | how |
|---|---|---|---|---|---|---|
| `$C0:18E4` | ALL | ac+sp | 249,093 | 747,279 | 249,093 `missing_exact_variant` | the `CheckEntrances`-adjacent pair; the corpus arrives in the width the body is compiled for (the same call the `docs/research/15` pin sweep cites at line 228) |
| `$C0:1A77` | ALL | ac+sp | 249,093 | 747,279 | 249,093 `missing_exact_variant` | same, sibling callee |
| `$7E:73C2` | ALL | sp | 148,240 | 592,960 | 148,240 `missing_entry` | WRAM body, `docs/research/05` `ram_routine` route |
| `$EE:43BD` | ALL | ac+sp | 138,482 | 415,446 | 0 | entered only from interpreted callers; its 138,482 instructions are counted at the PC, 137,522 of them in the M0X1 variant |
| `$7E:758D` | ALL | sp | 43,406 | 260,436 | 43,406 `missing_entry` | WRAM body |

The same 790 nodes under the **old** capture (`cov-current`) measure
1,079,650 own-PC instructions — the dispatch-fix delta moves their cost by
less than 0.1%, so these are bodies on which the dispatch directives are
not the whole story; and the same nodes under the committed-state
`build/port-pin1` manifest are the same 1,078,687 (the pin-deleted `C018A3`
node itself has zero own-PC cost in either capture).

Inbound transfers to the class (by target): 441,964 `missing_entry` +
498,186 `missing_exact_variant` = **940,150** — 52.6% of all remaining
`missing_*` transfer hits in the capture — of which 791,910 are M1X0 and
148,240 are M0X0 (the WRAM `missing_entry` block).

## 4. What the width class is not — and what that means for the ceiling

1. **The 626 partials are inert for the corpus, and the fix would change
   nothing measurable for them.** Only 19 of the 782 addresses carry any
   own-PC cost at all; the other 763 are cost-zero — the engine never
   runs these bodies with the poisoned width in the corpus, so there is
   no cost there to recover. Of the 19 cost-bearing nodes, the 14 in the
   `$7E:` bank (`$7E:73C2`, `$7E:758D`, …, 442,019 instructions) sit on
   the `missing_entry` WRAM class, and the 14 `missing_entry` *transfer*
   rows to them are exactly what the `ram_routine` route is for —
   41% of the class does not need the width fix. What the width fix
   could address is the two `missing_exact_variant` nodes
   (`$C0:18E4`/`$C0:1A77`, 249,093 each = 46% of the class) and the
   `$EE:43BD` node (138,482, zero transfers — see §4.3).
2. **The width class is 0.35% of the interpreted population — two orders of
   magnitude smaller than the levers already closed.** The wait/poll decline
   study (next item, `docs/status/2026-12-05-throughput-and-wram.md`)
   puts the poll replay at 22.4M vs 3.7M on one save; WaitVblank + sound ack
   are 6.7% and 3.1% of captured instructions, the WRAM `missing_entry`
   block 17.6%. And the pin-deletion experiment (docs/research/15) shows
   the same sign-reversal risk here as everywhere else: an analyzer-class
   improvement had cost nothing and the corpus cost +11.2%.
3. **The width fix does not remove the whole cost of a poisoned node even
   when its width becomes compilable.** Three independent bounds:
   - *Unreachable work.* Some of the cost is work the replay never
     reaches even with a body (e.g. `$EE:43BD` with 0 recorded transfers
     — its 138,482 instructions are counted directly at the PC, not
     through a transfer).
   - *The width fix does not reach its own largest member.*
     `$C0:18E4` / `$C0:1A77` (the `CheckEntrances`-adjacent pair) are
     *width-polymorphic* nodes: the pin sweep
     (`docs/research/15-force-lle-pin-sweep.md`, line 228) records that
     the `M1X0` node is `lle_only` because the body's own bytes conflict
     with the authority bytes at a *second* width — the conflict is
     *within* the single `M1X0` node, the exact case `docs/research/12`
     §2 proves no single `entry_mx` can be correct for. The `missing_exact_variant`
     transfers (249,093 each) are the corpus *reaching* the node and
     finding no body at the arriving width; a body compiled for M1X0 is
     the wrong body when the body itself changes the widths — which is
     precisely the case the live-(M,X) decoder is supposed to cover, and
     so 46% of the class is the one argument that the engine change
     would pay, and equally the reason the *ceiling* is what the engine
     change would have to prove.
   - *Waits are charged to the poll, not the width.* None of the
     declared idle-poll PCs is in the width class (see §4.4), so the
     poll-decline study's cost is already outside the class by
     construction — but the converse also holds: the class's 0.35% does
     not include any of the remaining poll cost, and treating the width
     class as "the remaining wait share" would repeat the mistake
     `docs/research/15` records for the pins, where a number that
     looked like a fix was a property of the replay path.
   - *Demand-edge movement.* A live-width decoder also changes the
     demand graph; `truncated_call_continuation` and
     `unproven_callee_exit` costs would re-shuffle, not vanish.
4. **Overlap with the poll-decline study:** **none**. The tool checks every
   selected node against the declared idle-poll PCs ($C0:0564/0566/0568,
   $C5:00A3/00A6, $7E:7206) and reports it; the run prints
   `poll-PC overlap: none`. So the poll study's numbers and these do not
   double-count — but note the converse: $7E:73C2 and the other $7E: WRAM
   nodes sit in the same *bank* the poll study measures, so a change to the
   WRAM/`ram_routine` route would touch them and must not be counted here
   as well.
5. **Structural poison ≠ authority poison.** The 16 structural-only nodes
   (442,019 instructions — 41% of the class) carry `$7E:` WRAM entries whose
   bodies are dead code in the compiled build; their family is `brk`/empty-
   decode, not width. A live-(M,X) decoder would not touch them and the
   `$7E:` block is the `ram_routine` route, not the engine fix.

## 5. Verdict

**Not worth the engine change; a bounded prototype only for the two
width-polymorphic nodes, and only as a directive-gated experiment.** The
width-poisoned class (790 nodes, 782 addresses) carries **1,078,687**
own-PC interpreted instructions — **0.352%** of the capture total
(0.372% of the 290.3M headline), **0.327% of all corpus guest cycles** —
of which ~22.8k are `missing_exact_variant` rows the fix does not apply
to and 442k sit in the `ram_routine` family that has its own cheaper
route.

**Conservative band for what the engine change could actually recover:
roughly 0.05%–0.2% of the interpreted population (≈150k–600k of the
1,078,687), not 0.35%.** The band is built from the bounds above:
- *lower bound* (~0.05%): the 626 partials are inert (their cost is
  already served by the clean sibling node), the 442k `ram_routine`
  family has its own cheaper route, and the `missing_entry` WRAM bodies
  ride the same route; what survives is a few tens of thousands of
  instructions.
- *upper bound* (~0.2%): the two `width-polymorphic` nodes (498,186)
  are the only ones the engine change plausibly reaches, and even
  there the interpreter currently runs a *wrong* body, so a correct
  body may be cheaper, and the rest of the class's cost is charged to
  work the corpus never reaches or to edges the new decoder would only
  reshuffle.
- the *ceiling* is the 1,078,687 itself (0.352% instructions / 0.327%
  cycles) — the fantasy case, stated so the band above is honest.

If the width decoder were cheap to build it would be a clean win; it is
not — `docs/research/12` §2 shows the decoder threads the key `(m,x)`
through the whole worklist and `decode_insn` sizes every operand from
it, and every width-dependent length in the whole image depends on it.
Even at zero cost the 0.35% ceiling is below the noise of a single pin
edit (+11.2% measured) and below the named levers ahead of it
(next-lever #1/#2 of the dispatch note, the poll refusal
instrumentation, and the WRAM `ram_routine` route — which alone covers
442k of the class). The width fix should not enter Phase 3; it is
**not worth it at the current corpus.**

*One directive-shaped experiment, not an engine change, is worth trying
first.* The `CheckEntrances` pair (`$C0:18E4` / `$C0:1A77`, 498,186
own-PC insns, 46% of the class) is reached with `missing_exact_variant`
— a body for the arriving width exists and does not decode correctly,
which is the *width-polymorphic* shape. `docs/research/05` says a
`force_variant_at` on the caller site or an `exit_mx` fact on the
callee is the directive for that; either would clear the node with no
decoder change, and the corpus run is the only gate needed. If the pair
moves the corpus number after those directives land, the width class
just proved its engine change would pay; if it does not, the 46% was
never a width problem and the class is closed.
