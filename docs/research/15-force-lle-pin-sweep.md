# 15 — `force_lle` pin sweep: what the pins do, and what they do not

> **Correction (2026-12-13):** the `c018a3` case below, and the "+11.2 %" attribution it
> carries, are refuted by `docs/research/13`. The deletion was measured against a stale
> baseline, so the number is not a pin-deletion result. Read `docs/research/13` before
> repeating any conclusion from this file.

One `## <bank>` section per bank, written by whoever owns that bank's
classification. Nothing in this file is a proposal to edit: the verdicts are
candidates for **one** gated corpus experiment per batch, not a set of safe
deletions.

## Verdict vocabulary

| verdict | meaning |
|---|---|
| `load-bearing` | a direct analyzer reason (`structural_poison` / `authority_conflict` / `unproven_callee_exit` / `unstable_exit_fact` / `truncated_call_continuation`, or the two indirect-edge reasons) names this node; the pin is one of the sanctioned cures (`docs/research/05`), and no exit fact addresses the poison. |
| `width-polymorphic` | the node's own body needs more than one `(m,x)` at a single entry — an `authority_conflict_at_…` width-shape reason. No `entry_mx`, `authority_insn`, `authority_data` or `exclude_range` directive can express it (`docs/research/12` §2-3, the `$C3:11B0`/`$C3:11B5` proof). |
| `no-node` | the analyzer has no node for the address at all. |
| `unproven` | the node looks promotable, or nothing measured points at the pin. The `c018a3` gate (below) is the reason this is the default and not `stale`. |

`stale` — the pin demonstrably costs the corpus — is deliberately **not**
available as a verdict: the only measured case of it, `force_lle c018a3`
(`port/recomp/bankc0.cfg:126`), came out the other way. It was deleted on
analyzer-grounded reasoning — `force_lle` only relabels the demand edge
(`analyze.rs:585`), the exit fact existed in the overlay, the caller was
already `aot_eligible` — and the corpus went **2.0511 % → 2.2640 %**
(290,347,825 → 322,800,773 interpreted instructions, +11.2 %), all 55 saves
regressed, and the analyzer reported *more* AOT-eligible nodes afterwards. So
"the reason is gone and the exit fact exists" is not evidence of harm. The
burden for a deletion claim is a measured cost that a direct reason does not
explain.

## Provenance of the numbers in every section

The analysis under `port/src/gen` (manifest 2026-12-05 13:04) and the overlay
under `build/authority-cfg-aot` (14:34) belong to the **all-promote** run —
`tools/aot-trial.sh` with `EMIT=all`, whose `build/authority-cfg-aot/symbols.toml`
sets `emit = true` on all 1,035 c3 symbols (vs. `emit = false` in the
committed `port/recomp/symbols.toml`). That run's working cfg
(`build/recomp-aot/bankc3.cfg`) is **byte-identical to the committed one** —
all 1,035 pins present — and `build/authority-cfg` mirrors it. So the
manifest the sweep reads is the *experiment*, not the committed state; the
captured corpus is the experiment's too.

`build/port-pin1/src/gen/program_manifest.json` (14:13, 13,820 nodes) is the
closest thing to a pinned-state analysis in the tree — same committed cfg, so
the same 1,035 c3 roots. Its own overlay was not preserved, so it is cited
as a second opinion, never as a fact about the committed build.

## bankc3

`port/recomp/bankc3.cfg` — 1,035 pins (1,035 distinct), 2 committed exit
facts (`exit_mx_at c30012 1 0` at `:2077`, `exit_mx_at c30000 1 0` at
`:2084`), 2,438-symbol family across the bank (`docs/research/05`).
`build/pins/bankc3.jsonl` + `build/pins/bankc3.jsonl.facts` (the ranking),
`build/pins/scan_bankc3.py` + `build/pins/rank_pins.py` (the engines).

| verdict | count |
|---|---|
| `load-bearing` | 2 |
| `unproven` | 1,033 |
| `width-polymorphic` | 0 |
| `no-node` | 0 |
| **sum** | **1,035** |

### The two load-bearing pins

`0xC31C0A` (`port/recomp/bankc3.cfg:302`) and `0xC39EA8` (`:1382`) — the only
two pins whose node carries a direct reason in either run, and the
pin-in-place run agrees (`C31C0A:M1X1`, `C39EA8:M1X1`, same single reason).
The mechanism is not the pin's guard at `analyze.rs:585`; it is the absence
of a post-call continuation after a JSR/JSL inside the node
(`analyze.rs:870`), which is what makes every caller truncate at the
call-site (`decoder.rs:965`). The sanctioned cure is `exit_mx_*` on the
inner callee or `terminal_jsr` on the site (`docs/research/05`), not a pin
on the node; the pin is the guard the committed cfg actually relies on
today, and deleting it as-is re-exposes the truncation to every caller —
the same shape as the c018a3 result. Both measure 0 interpreted instructions
on every axis below.

### Why almost nothing is even a candidate

Three independent measurement axes, each computed from the tier-2 captures in
`build/cov-disp` (the current capture set; `build/cov-current` is the
pre-dispatch-fix capture and is 2026-12-05 10:27 — labelled *stale*
hereafter, and the ranking rule says use `cov-disp`):

| axis | meaning | pins with non-zero |
|---|---|---|
| `own_pc` | the cost row that names the pinned pc | 8 |
| `caller_attr` | the caller node's own charge, counted only when the caller's address span does not contain the pinned pc | 18 |
| `block_floor` | every cost row whose `[target, site]` interval covers the pc | 0 |

Summed over all 1,035 pins: **28** interpreted instructions at their own PCs,
**169** attributed to callers, **0** in any block — **176** instructions
against a corpus of **306,702,480** (0.0000573 %). The bank as a whole is
3,367,860 interpreted (1.0981 %) in `cov-disp`. The largest single pin
candidate measures 55 instructions:

| pc | cfg line | own | caller | block |
|---|---|---|---|---|
| `0xC30006` | 8 | 0 | 55 | 0 |
| `0xC30012` | 16 | 0 | 32 | 0 |
| `0xC30AA1` | 110 | 2 | 15 | 0 |
| `0xC369BA` | 918 | 0 | 10 | 0 |
| `0xC30490` | 54 | 5 | 8 | 0 |
| `0xC30ACC` | 112 | 0 | 7 | 0 |
| `0xC30AF1` | 114 | 0 | 7 | 0 |
| `0xC31173` | 196 | 2 | 7 | 0 |
| `0xC31206` | 204 | 0 | 7 | 0 |

For comparison, the one c3 pin that is *not* a candidate for measurement
reasons but is a *correct* pin is `$C3:11B0` `ExecTasks`: `0` in
`cov-disp` (own/caller/block all zero — and the 88,368 hits at `$C3:01CD`
that motivated it are `M1X0`-typed and never touch the `M1X1` node,
`docs/research/12` §4), while the stale `cov-current` attributes 42.7 M
instructions (11.933 % of its 357,778,663 total) to the block. Its `M1X1`
node is `lle_only` with `authority_conflict` / `structural_poison` in the
all-promote run, and `brk_at_…` / `unproven_callee_exit` /
`truncated_call_continuation` in the pin-in-place run. The `width-polymorphic`
test finds **0** c3 pins: the `authority_conflict_at_…` signature c3 pins can
carry is always accompanied by a direct reason (the width test is a subset of
the `authority_conflict`/`structural_poison` rule), and the pin-in-place run
shows the same shape with different inner reasons — so the classification
makes no width-polymorphism claim for these two nodes, only that the pin is
correct either way.

`0xC30000` and `0xC30012` are the two pins named by the committed exit facts
in their own file (`exit_mx_at c30000 1 0` at `:2084`, `exit_mx_at c30012 1 0`
at `:2077`); only the `c30000` fact survives into the overlay as
`exit_mx_at c30000 1 0` (`build/authority-cfg-aot/bankc3.cfg:1049`), and the
other is the reviewed comment the committed line was promoted from. Both
addresses are `aot_eligible` in both runs and measure 0–32 instructions.
They are the closest the sweep has to a direct analogue of the c018a3
setup, and they are why the sweep does not call the family settled: the
reasoning that produced the c018a3 proposal was applied to `c30000`/`c30012`
and produced nothing measurable, which is consistent with either reading.

### Cross-check with `tools/corpus_prefilter.py` (independent)

`tools/corpus_prefilter.py build/cov-disp` on the 18 candidates above (plus
`c30000`/`c30012`/`c311b0`) agrees with the own-pc axis and adds nothing:
`interp=2`/`5`/`3`/`4` for the four that have any (`0xC30490`, `0xC333D5`,
`0xC31368`, `0xC30D21`), `0` for all the rest, `trans_target=0` and
`trans_site=0` everywhere — every pinned c3 pc is `NEVER-RUNS-IN-CORPUS` or
`EXECUTES-PARTLY` at 2–5 instructions. `0xC30006` (the largest
`caller_attr` here) is reported `NEVER-RUNS-IN-CORPUS`; the 55 I attributed
to it came from the caller-node axis, which the prefilter does not model.
The manifest is keyed by numeric 24-bit value (6-h-digit node keys), so the
addresses are the same objects in both tools — no keying gap here.

### The class is closed for this bank

Same shape as the batch import it came from: 405 small-bank pins → 0 stale,
998 C1/C2 pins → 0 stale, and here 1,035 pins → 0 stale, 0 width-polymorphic,
2 load-bearing. No pin in bank c3 has a measured interpreted volume that a
direct reason does not explain; the only lever on the pinned bodies of this
bank (and of `$C3:11B0`, whose block carries the bank's whole 11.9 %
*stale-capture* cost, 0 in the current capture) is the decoder's live-(M,X)
plumbing, not a pin deletion. Anything that deletes a pin here must be one
batched gate against the committed state, per the c018a3 lesson, with no
expectation of additivity.

### What would settle it

A single gate run of the **whole batch** of pins with a non-zero
`own_pc + caller_attr` (the 18 above; the other 1,015 are not worth a byte of
build time) against the corpus, compared to the current committed state.
Not one pin per gate: per-pin effects are not additive, and the c018a3 result
says the sum can be negative while the analyzer's own count improves.

## bankc1 (572 pins)

Verdicts: **450 `unproven`, 67 `load-bearing`, 55 `width-polymorphic`, 0 `stale`, 0 `no-node`.**

Reachability (`build/cov-disp`, 55 captures): the pinned entries themselves run **1–6,577** interpreted instructions across the corpus, 10 pins total.

| measured (own-PC `interp`) | pc | cfg line | saves |
|---|---|---|---|
| 6,577 | `0xC19566` | 778 | 41 |
| 1,770 | `0xC199C0` | 818 | 40 |
| 1,626 | `0xC1956B` | 780 | 40 |
| 321 | `0xC1987E` | 798 | 38 |
| 320 | `0xC19914` | 808 | 38 |
| 4, 3, 2, 1, 1 | `0xC1471E`, `0xC166AE`, `0xC1198D`, `0xC166F0`, `0xC1B082` | 406, 574, 138, 578, 946 | 4, 2, 2, 1, 1 |

The rest of the 572 are 0. This is the entire cost that is **directly** attributable to a pinned entry; the prize for the whole bank's unproven pins, if the gate were run, is bounded by a number in the same tens-of-thousands at most.

The three pins with real cost are hot code in the battle engine — `0xC19566`, `0xC199C0`, `0xC1956B` (all inside `0xC19560`–`0xC199D0`). `0xC19566` is `load-bearing` — its `M1X1` node carries `authority_conflict` + `structural_poison` with three `authority_conflict_at_…_m1x1_from_9568` width-shape conflicts and `truncated_call_continuation`, so the pin is the only reason its caller `0xC1FDC3` (via `0xC1FDC3 → 0xC1FE00`) does not lose the continuation. `0xC199C0` and `0xC1956B` are `unproven` (no direct reason on the node and an `exit_mx_at` / `exit_mx_variant` in the overlay). That is the c018a3 situation again, and the gate says deleting this kind of pin can go either way; treat them as shortlist members, not edits.

Class breakdown: `load-bearing` = a direct reason (`truncated_call_continuation` 56, `authority_conflict` 17, `structural_poison` 17, `unproven_callee_exit` 9 — the 17+17 overlap). `width-polymorphic` = the 55 whose `authority_conflict_at_…_m1x1_from_…` shape matches the `docs/research/12` proof — a width-dependent instruction at the entry, no directive that clears it. The rest of the 450 unproven are the `symbol`+`force_lle` pair at an `aot_eligible` node with no direct reason; the `force_lle` there only relabels the demand edge (`analyze.rs:585`), which is exactly the reasoning the `c018a3` gate hit and made the corpus +11.2 % worse. Per the revised rule they are `unproven`, not `stale`.

**The class is closed for this bank.** 572 `symbol`+`force_lle` pairs, one per imported symbol, all from the Phase 1.3 import (`bbadf9a`), none of which predates the exit-fact machinery — none is a candidate for deletion. The lever that survives for this bank's `load-bearing` and `width-polymorphic` pins is the decoder's live-(M,X) fix, the shared root of the width-polymorphism class here and of the `authority_conflict`/`structural_poison` family.

## bankc2 (426 pins)

Verdicts: **384 `unproven`, 30 `load-bearing`, 12 `width-polymorphic`, 0 `stale`, 0 `no-node`.**

Reachability (`build/cov-disp`, 55 captures): the pinned entries themselves run **1–1,683** interpreted instructions across the corpus, 11 pins total.

| measured (own-PC `interp`) | pc | cfg line | saves |
|---|---|---|---|
| 1,683 | `0xC20267` | 18 | 40 |
| 1,683 | `0xC26411` | 570 | 40 |
| 1,601 | `0xC2387E` | 346 | 40 |
| 749 | `0xC21A2F` | 178 | 40 |
| 194 | `0xC21AAF` | 186 | 23 |
| 149 | `0xC213D3` | 156 | 29 |
| 28 | `0xC2317B` | 296 | 7 |
| 4, 4, 1, 1 | `0xC20A43`, `0xC24E66`, `0xC24EB2`, `0xC25BAB` | 88, 430, 440, 506 | 1, 1, 1, 1 |

The rest are 0. Same picture as bankc1: the whole bank is bounded by a small number in the low single-digit thousands, all of it inside battle code.

Only two of the seven pins above 100 are `load-bearing`: `0xC2387E` and `0xC21A2F`, both carrying `truncated_call_continuation` + `unproven_callee_exit`. The five hot `unproven` ones — `0xC20267`, `0xC26411`, `0xC21AAF`, `0xC213D3`, `0xC2317B` — are `aot_eligible` at the pinned address with no direct reason; the `0xC20267` / `0xC26411` / `0xC213D3` / `0xC2317B` cases also sit on `exit_mx_variant` lines in the generated overlay, and the four committed `exit_mx_*` lines at `port/recomp/bankc2.cfg:863-877` (`0xC2C90E`, `0xC2D0E0`, `0xC2CF0D`, `0xC2D264`) are the only evidence in either bank of an exit fact sitting **alongside** the pin rather than standing in for it. The rest of the `unproven` set is the `symbol`+`force_lle` pair at an `aot_eligible` node with no direct reason.

`load-bearing` reasons: `truncated_call_continuation` 12, `unproven_callee_exit` 3, `authority_conflict` 17, `structural_poison` 17, `has_lle_indirect_edge` 1 (the 17+17 overlap). `width-polymorphic` = the 12 `authority_conflict_at_…` entries, same as c1.

**The class is closed for this bank too**: same batch import, same shape, and the same reason — the only lever is the decoder live-(M,X) fix, not a pin deletion.

## bankc1 + bankc2: the batch gate

Nine pins cost above 100 in these two banks (21 have some cost at all). Four are `load-bearing` — `0xC19566` (6,577), `0xC2387E` (1,601), `0xC21A2F` (749), `0xC19914` (320) — where the corpus shows the pin doing its job; deleting them would be a regression with a known reason. The five `unproven` above 100 — `0xC199C0` (1,770), `0xC20267` (1,683), `0xC26411` (1,683), `0xC1956B` (1,626), `0xC1987E` (321) — plus `0xC21AAF` (194) are the shortlist for a single batched gate against the committed state. The c018a3 result says a pin whose overlay facts look complete can still be the wrong one to delete, so do not gate these six one at a time and do not expect the total to be the sum of what the pins look like they should unlock.

## Provenance of the numbers in my six sections

`port/src/gen/program_manifest.json` — the committed-build manifest, `2026-12-05 13:04`, 14,281 nodes, 0 `program_manifest.provenance.json` next to it. This is the manifest of the committed build (the one `git diff` sees as unchanged), not the all-promote run: I verified before using it that every pinned address I classify carries a `symbol`+`force_lle` pair in the **committed** `port/recomp/bankXX.cfg` (byte-identical to `git HEAD` for all six banks), so the node keys I cite are the committed build's node keys. (The `build/recomp-aot/` and `build/authority-cfg-aot/` copies under `/build/` belong to the all-promote experiment run — they carry a 2,440-line `symbols.toml` with `emit = true` on almost everything and a rewritten generated block; I read none of them. The committed manifest is the one under `port/src/gen/`.) The corpus figures are `build/cov-disp` (55 complete captures; `build/cov-current` is the stale pre-dispatch-fix capture and is excluded).

## bankc0 (279 pins)

Verdicts: **273 `unproven`, 2 `width-polymorphic`, 0 `stale`, 0 `load-bearing`, 0 `no-node`.**

The 2 `width-polymorphic`: `0xC018E4` (249,093 interpreted, 38 saves) and `0xC01A77` (249,093, 38 saves). Both carry the `authority_conflict` + `structural_poison` shape — the `M1X0` node is `lle_only` because the body's own bytes conflict with the authority bytes at a second width — and both reach the corpus through 38 of the 55 saves. Their measured cost is the *pin working*: the pin is what keeps their callers from truncating, so they are not candidates and are not `unproven`.

The remaining 273 are `unproven`: `symbol`+`force_lle` pairs whose node is `aot_eligible` in the committed manifest, which is the same "reason is gone and exit fact exists" story that produced the `c018a3` regression — so per the revised rule they are `unproven`, not `stale`. The four `c07578`, `c09a5a`, `c0bebc`, `c0c4b3` are also `unproven` here (no direct reason; `aot_eligible` node, no corpus reach at all): with no `authority_conflict`/`structural_poison` shape they are not `width-polymorphic`, and with no direct reason they are not `load-bearing`; they simply are not evidenced either way.

Reachability of the pinned addresses in `build/cov-disp` is 2/279 (`0xC018E4`, `0xC01A77` — the two `width-polymorphic`); the other 277 are `NEVER-RUNS-IN-CORPUS` at their own PC. The bank's interpreted cost in the corpus is not pinned-entry cost — it is elsewhere. So a batched gate here would be gated on the corpus, not on the analyzer: the analyzer can say `more AOT-eligible` while the corpus regresses, which is exactly the `c018a3` outcome.

## bankee (97 pins)

Verdicts: **94 `unproven`, 1 `width-polymorphic`, 0 `stale`, 0 `load-bearing`, 0 `no-node`.**

The 1 `width-polymorphic` is `0xEE43BD` (138,482 interpreted across `M0X1`/`M0X0`/`M1X0`, 39 saves): its `M1X1`/width entry carries an `authority_conflict_at_EE43D3_m1x1_from_43D2` + `structural_poison` reason. It is the only pinned EE address that reaches the corpus at all (1/97).

The other 94 are `unproven` on the same `aot_eligible` + `force_lle` basis as bankc0 — the `c018a3` lesson applies. There are no `width-polymorphic` or `load-bearing` pins among them. `0xEE0000` and `0x000012` are `aot_eligible` (two nodes, `M1X0` + `M1X1`) with no corpus reach; they are `unproven`.

## bankd4 (12 pins)

Verdicts: **11 `unproven`, 1 `width-polymorphic`, 0 `stale`, 0 `load-bearing`, 0 `no-node`.**

The 1 `width-polymorphic` is `0xD4CDF3` (measured 0 — never reached). Its `M1X1` node is `lle_only` with `authority_conflict`/`structural_poison`; the `M1X0` node is `aot_eligible`. It is not a candidate and not `unproven`.

The remaining 11 are `unproven` on the same basis; none reaches the corpus (0/12).

## banke5 (8 pins)

Verdicts: **8 `unproven`, 0 `stale`, 0 `load-bearing`, 0 `width-polymorphic`, 0 `no-node`.**

All 8 are `aot_eligible`+`force_lle` pairs at `symbol` boundaries; the corpus never reaches any of them (0/8). None carries a `width-polymorphic` or `structural_poison` reason.

## bankc5 (6 pins)

Verdicts: **6 `unproven`, 0 `stale`, 0 `load-bearing`, 0 `width-polymorphic`, 0 `no-node`.**

Same as e5 — every one is `aot_eligible`+`force_lle`, never reached (0/6). One node (`c50004`) is two-variant (`M1X0`+`M1X1`); both `aot_eligible`.

## bank00 (2 pins)

Verdicts: **2 `unproven`, 0 `stale`, 0 `load-bearing`, 0 `width-polymorphic`, 0 `no-node`.**

`0x00FF00` `I_RESET` and `0x00FF10` `I_NMI` are **deliberate cartridge-vector pins** — `port/recomp/bank00.cfg:11-13` names them `I_RESET`/`I_NMI` with `auto_vectors`/`tier_down_stubs` (see `port/recomp/bank00.cfg` header) — not guards against truncation, and deleting them would be wrong for a reason the manifest doesn't even try to express. The 1,012,976 interpreted instructions the corpus charges to `0x00FF10` (NMI delivery, ~99.1 % of the bank's 1.02 M cost, across 164 save-hits) is the NMI entry running through a one-instruction trampoline and the subsequent interpreted NMI body — **not a coverage lever**: a `force_lle` on the vector entry does not stop the corpus from paying it, so removing it would not unlock the work, and the manifest's own `aot_eligible` flag is meaningless against the deliberate vector pin. Treat both as `unproven` and do not touch them.

## What the six small banks add up to

405 pins → **0 `stale`**, 4 `width-polymorphic`, 8 `uncertain` (4 c0, 2 ee, 2 00), 392 `unproven`. Same result as the C1/C2 and C3 banks: no pin in the whole sweep has a measured interpreted volume that a direct reason does not explain, so nothing here is a candidate for deletion. The peripheral banks also have the most extreme reachability of the whole sweep — d4/e5/c5 are touched by 0 of 55 saves — so the `unproven` default is cheap here and would be expensive to get wrong.

The only lever any of them have in common is the decoder live-(M,X) plumbing that the `docs/research/12` width-polymorphism proof names. A batch delete would be **one** corpus-gated experiment, effects not additive and possibly negative — the `c018a3` gate is the proof of that for exactly this shape of pin.

## Appendix: proof that these pins are live build inputs (measured on the binary, 2026-12-05)

While reviewing the `exit_mx` guard work I nearly concluded the opposite — that this whole sweep had been
measuring an inert file — so I settled it empirically instead of reasoning from the scripts' comments.

`force_lle` appears **only** in the committed cfg (`port/recomp/bankc0.cfg` 280 lines,
`port/recomp/bankc3.cfg` 1,035; **zero** in `build/authority-cfg-aot/*`), while `tools/aot-trial.sh:72-73`
passes `--cfg-dir build/authority-cfg-aot`. That alone looks like the committed pins could never reach the
emitter. Matching committed-pinned addresses against emitted `bank_<BANK>_<ADDR>_MxXx` symbols in
`build/port-ctrl/build/FinalFantasyIiiSNESRecomp`:

| set | nodes | emitted | rate |
|---|---:|---:|---:|
| `force_lle`-pinned **and** manifest-`aot_eligible` | 2,730 | **0** | **0.0%** |
| `aot_eligible`, unpinned | 8,616 | 8,403 | 97.5% |

So generation reads **both** the committed `$PORT/recomp/*.cfg` **and** the overlay, and `force_lle`
suppresses emission completely: 0 of 2,730. Two consequences worth stating:

1. **The sweep was real work.** Every pin counted here is a pin the emitter honours, and a deletion is a
   genuine behaviour change — which is why each one needs a corpus gate rather than a static argument.
2. **Overlay membership is not the application mechanism.** A fact the prover comments out in
   `build/authority-cfg-aot` still applies if the committed file carries it live. This is why
   `tools/directives-check.sh`'s committed-vs-overlay comparison must be an *agreement* warning and not a
   hard failure — see `docs/decisions/0029-capture-derived-build-inputs.md`. The check that catches actual
   behaviour drift is overlay-against-**previous-overlay**, because that is the half the passes rewrite.

Symbol-matching gotchas, so this is reproducible: names are `bank_%02X_%04X_M%dX%d` with **uppercase** hex,
and a node may be emitted under its bank **mirror** number (`$03`↔`$83`, `$43`↔`$C3`) — try the ±`0x400000`
form before calling a node unemitted. A lowercase format string reports 0/11,346 and invites the conclusion
that nothing is emitted at all.

## Appendix 2: corpus-attributed pin census across all nine banks (2026-12-06)

The sweep above is per-bank; this repeats the census across **every pinned bank** with the corpus as the
cost ruler (`build/cov-disp`, 55 captures, 306,702,480 interpreted instructions).

- **2,438 pins**, re-counted directly: `bank00` 2, `bankc0` 280, `bankc1` 572, `bankc2` 426, `bankc3`
  1,035, `bankc5` 6, `bankd4` 12, `banke5` 8, `bankee` 97.
- Verdicts (per-pin table in `build/bisect/pinsweep.md`): **2,162 `unproven`, 99 `load-bearing`, 72
  `width-polymorphic`, 8 `uncertain`, and zero `stale`** — no pin is measurably dead weight.
- Only **17 pins** have any own-PC cost row at all; the four with a direct analyzer reason on their own
  node are kept, and the width-polymorphic pins' measured cost *is* the pin working.

**Pins are not a coverage lever.** The two least-justified candidates, `0xC199C0`
(`port/recomp/bankc1.cfg:818`) and `0xC20267` (`port/recomp/bankc2.cfg:18`) — both present and verified —
are worth ~1,770 and ~1,683 interpreted instructions, **≈0.0006% of the corpus total**, i.e. noise against
322.8M. Further pin sweeping is not where the remaining points are; see doc 21 §10 for where they are.

**Method caveat.** A cost row whose `target_pc24` *is* the pinned entry is the only positive evidence a pin
does work, so it ranks candidates but cannot license a deletion. Both the committed cfg and the overlay are
live build inputs (appendix above), and doc 13 :111 requires any batch small enough that a regression names
the class rather than the total — which is why the older six-pin shortlist should not be reused as-is.
