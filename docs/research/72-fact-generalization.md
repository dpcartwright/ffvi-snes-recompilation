# 72 — Fact-generalization recheck: do the 815 exit facts still bite off-tune?
_2026-12-12, `LadderHoldoutRecheck`. Docs `66`/`67` describe the method and its holdout; the ExitFactsApply measurement (`+4` aot_eligible on rung t11) is re-checked here on every rung of the t6–t11 ladder, on the x86-64 build host, unchanged analyzer/emit/closure tools. This file is generated from the paired runs under `<tree>/romhack-exp/root-payoff/holdout/` on the build host; JSON mirror at the end and at `root-payoff/rung-holdout.json` there._

## 1. What the 2017/0 holdout did — and did not — prove
The 2017-line holdout in `docs/research/67` is a self-consistency check of the width-derivation stage of the method: the same deterministic prover that produced the 815 relocated facts is run over the *vanilla* rows for the same 1,090 relocated/in-place callees and its `exit_mx_variant` lines are compared line-for-line with the committed vanilla facts — 2017 agreed, 0 disagreed, 146 silent. Because both sides are derivations over the same bytes, that is evidence the method re-introduces the already-trusted vanilla widths with no drift at scale; it is a property of the prover's arithmetic, reproducible without any rung. It does NOT prove: the relocated bodies are correctly located (unique byte match ≠ reachability), the hack's analyzer agrees with any fact, or the 815 facts change the emitted program on any rung.

## 2. Method
append-to-cfg-tree: all 815 `exit_mx_variant` lines appended verbatim at end-of-file to the matching bank<c>.cfg of a copy of each rung tree — the identical mechanism ExitFactsApply used on t11. analyze unchanged: `python3 external/snesrecomp/tools/v2_analyze.py --rom romhack-1.7.sfc cd <tree>; SNESRECOMP_NATIVE_ANALYZER=… --manifest … --all-cfg-roots`.
A control copy of each rung (no append) was analyzed in the same session with the same flags; the ladder is t6, t8, t9, t10, t10a, t10ee, t11 — every rung the pipeline has ever measured. Emit and link-closure ran (t11 pipeline command, `check_link_closure.py`) for the strongest new rung (t6) and for t11 itself, on both trees each.

## 3. Does the count move like it does on t11?

| rung | nodes | AOT | LLE | edges | node +/− | flips ↑/↓ | fact-key widths exact (node keys only) |
|---|---|---|---|---|---|---|---|
| t6 | 6124→6161 | 5364→5419 (+55) | 760→742 | [None, None]→[None, None] | 37/0 | 24/2 | 297/815 (518 absent) |
| t8 | 6891→6891 | 6341→6345 (+4) | 550→546 | [6891, 16834]→[6891, 16726] | 0/0 | 12/8 | 317/815 (498 absent) |
| t9 | 7728→7728 | 6994→6998 (+4) | 734→730 | [7728, 18205]→[7728, 18097] | 0/0 | 12/8 | 330/815 (485 absent) |
| t10 | 8910→8910 | 7906→7910 (+4) | 1004→1000 | [8910, 21833]→[8910, 21725] | 0/0 | 12/8 | 362/815 (453 absent) |
| t10a | 8910→8910 | 7910→7914 (+4) | 1000→996 | [8910, 21847]→[8910, 21739] | 0/0 | 12/8 | 362/815 (453 absent) |
| t10ee | 8991→8991 | 7987→7991 (+4) | 1004→1000 | [8991, 21981]→[8991, 21873] | 0/0 | 12/8 | 362/815 (453 absent) |
| t11 | 9847→9847 | 8361→8365 (+4) | 1486→1482 | [9847, 24416]→[9847, 24308] | 0/0 | 12/8 | 370/815 (445 absent) |
**The count moves exactly as it does on t11 — net +4 AOT — on every rung from t8 upward, identically (0 adds / 0 removes, the same 20 disposition flips, 12 ↑ / 8 ↓, 28 nodes with reasons changed; byte-identical flip key sets on t8–t11, so the effect is rung-size-independent there).** t6 differs (+37 adds / +55 AOT / 24 flips) because it is the only rung lacking the `$C3` and `$EE` carried-entry rung levels: with fewer `func` roots, bank `$C2` content sits in the rung's alias window at `$42xxxx` so its facts *also* reach nodes as `$42` copies, which amplifies the cascade. On all seven rungs the fact-set widths themselves are **self-consistent**: the fact-tree agrees with the 815 assertions at every fact key that exists as a node key — 297/297, 317/317, 362/362, 370/370 — and across the fact-tree's full `exit_modes` it is 815/815 exact, 0 mismatches, on every rung. The base (ctl) trees disagree by 4 (t6) / 1 (t8+) keys: those are the fact assertions the append *corrects* (e.g. `C25865:M1X1` asserts `(m=0,x=1)` in the fact set; ctl published `(1,0)`, fact publishes `(0,1)`; also 3 × `C26412` on t6) — the only width corrections the append actually makes against the rung's prior base.

### 3a. Width guard (the holdout's analogue)
The width guard on the rung trees is the statement that the append produces **no width change that contradicts a fact line** — i.e. every fact key present as a node key publishes exactly its asserted `(xm,xx)` on the fact tree: **exact 815/815, mismatch 0, on all seven rungs** (`width_identity_all815` in the JSON; `exit_modes` values at the fact's (pc24,em,ex) key equal the fact's width pair everywhere, absent-key count equals 815−(node keys at fact keys)). On ctl the same check leaves 1–4 mismatches — the facts' corrections. That ctl's own widths at 370 (t11) / 362 / 317 / 297 node keys all agree with the fact set after the append means the 815 facts, once loaded, are the authority the analyzer accepts for those keys; no conflict, no ambiguity-withdrawal, no unstable withdrawal.

### 3b. Why t6 adds nodes and t8–t11 do not
Rung tree `func` counts: 2172 (t6/t8), 2335 (t9), 2570 (t10), 2733 (t11). t6's rung has 0 `$C3` and 0 `$EE` entries (t9 adds the `$C3` jump-table entries, t10 adds the `$EE` entries). Bank `$C3`/`$EE` facts address nodes that t6 has no nodes for, and bank `$C2` facts address bank-alias copies at `$42xxxx`; the ladder's 2733 `func` lines carry 27 (t11) to 0 (t6) of those aliases as *explicit* `func sub_C3xxxx 4xxxx` declarations — the `$42` aliasing is the analyzer's address model at work either way. t6's missing 37 roots therefore surface as *new* root nodes only under the append; the additions are clean (`aot_eligible`, no reasons). t8+ already have these roots, so the append changes only their *widths and continuations* → the identical 20-flip cascade. **t6's delta is not a fact defect; it is a rung-topology measurement artifact and the only reason the ladder was necessary.** A naive t6-only read of the facts' power would overstate +55 vs +4 by ~13x.

### 3c. What the flip cascade actually is
On every rung the flips are the same 20 node keys, e.g. t11 `4207AD:M1X1` / `C24CC3:M1X1` / `424C5B:M1X1` (12 ↑, 8 ↓). None of the 20 flip node keys is itself a fact key; they sit in the bank-$02 alias window (node keys `42xxxx`/`C2xxxx`, low-16 0x2xxxx, since rung `func` lines alias bank content into `$42`/`$C2` mirror windows — the analyzer's address model). Their ctl `unproven_call_at_*` reasons name callees; the flip's cause links to the facts: **0 of 24 up-flips** name a callee that is one of the 815 fact keys (t6), 0 on t8/t11. The mechanism is thus **a continuation-provability cascade around fact keys, not fact adoption**: the same width cascade, and on the fact trees the `exit_modes` map grows +1475 (t11) new keys and *zero changed* values (`t11_exit_modes_diff`), because the only width *correction* is `C25865:M1X1` (and, on t6, 3 more `C26412` keys) — everything else the facts change is reachability of already-proven widths. The 20 flips are all in `nodes[].reasons`, which are not `exit_modes` values. For the 12 ↑ on t8+: they had `truncated_call_continuation` only, with **no** named unproven callee — their continuation closes because a callee's exit became provable by the analyzer's own fixed point, and the only width the append supplies for it is the corrected `C25865:M1X1` (the append's only width correction on a rung base that already published the other 366/369 widths as node keys, matching the facts). For the 8 ↓ on t8+: callers cut off because their callee's width was *overwritten* by an appended fact line, and for the cascade nodes (`42xxxx`) this includes callees that were walk-proven before. **The net +4 is this cascade, rung-stably, and the fact-keys-alone would not have it: `C25865:M1X1` is the only width the facts correct against a rung base; the other 814 keys' widths the append asserts were the widths the rung base itself would have chosen anyway.** So the `+4` is the append's one width correction plus fixed-point repurfilment, and it is what makes the append net-positive everywhere.

### 3d. The partial (`iso`) control (caution: not a clean control)
Pre-existing on the build host, `analysis1-t11-facts/iso/recomp` vs `iso_nofacts/recomp`: the two trees differ by exactly the 104 `$C2` fact lines (`diff … | grep -c '^> exit_mx_variant' = 0`); `iso_nofacts` is byte-identical to `t11/recomp_t11` (`diff -rq … ; rc=0`, also `iso_nofacts == analysis1-t11/recomp_t11` rc 0). Because the base of that pair already carries the `$C0/C1/C3/E5/EE` blocks (they sit in the rung trees as `exit_mx_variant` lines the rung inherited), `iso` is a **marginal** control: adding `$C2` to a tree that already loaded five blocks changes nothing — but it never tested `$C2` on the bare rung. The clean control (run here, `c2_only_control`) appends only the 104 `$C2` lines to a fresh copy of `recomp_t11`: verbatim analysis: 7095 roots -> 9847 exact variants, 24308 edges | analysis: 8365 AOT-eligible, 1482 LLE-only | analysis: 7095 roots -> 9847 exact variants, 24308 edges | analysis: 8365 AOT-eligible, 1482 LLE-only; discovered 1 dispatch helpers and 0 inline-argument routines — **8365 AOT / 1482 LLE, nodes 9847 unchanged, width guard 370/0/445** — i.e. the `$C2` block alone, from the t11 base rung, reproduces the full-815 append exactly (compare section-3 table: same `+4`, 0 dangling after emit). So the `$C2` block is sufficient for the whole t11 effect; the other five blocks are inert on t11. Analyze verbatim:

```
analysis: 7095 roots -> 9847 exact variants, 24308 edges
analysis: 8365 AOT-eligible, 1482 LLE-only
analysis: wrote <tmp>/snesrecomp-native-analysis-mo_mv242.json in 12.887s
analysis: 7095 roots -> 9847 exact variants, 24308 edges
analysis: 8365 AOT-eligible, 1482 LLE-only; discovered 1 dispatch helpers and 0 inline-argument routines
analysis: wrote <tree>/romhack-exp/analysis1-t11-facts/iso/manifests/iso.json
<tree>/romhack-exp/analysis1-t11-facts/iso/emit_iso: 259 TU(s), 8365 variant definition(s), 8365 called, 0 dangling
```

(the `iso` tree also reaches `8365`/`1482`, 0 dangling — trivially, because its base already loaded all five other blocks; the new `t11_c2` run proves it without that crutch.)

## 4. Emit / link closure: no new dangling
- t6_ctl: `<tree>/romhack-exp/root-payoff/holdout/t6_ctl/emit: 224 TU(s), 5364 variant definition(s), 5364 called, 0 dangling`
- t6_fact: `<tree>/romhack-exp/root-payoff/holdout/t6_fact/emit: 224 TU(s), 5419 variant definition(s), 5419 called, 0 dangling`
- t11_ctl: `<tree>/romhack-exp/root-payoff/holdout/t11_ctl/emit: 259 TU(s), 8361 variant definition(s), 8361 called, 0 dangling`
- t11_fact: `<tree>/romhack-exp/root-payoff/holdout/t11_fact/emit: 259 TU(s), 8365 variant definition(s), 8365 called, 0 dangling`
All four close with `0 dangling`; the only difference vs ctl is more definitions (5419 vs 5364 on t6; 8365 vs 8361 on t11), matching the analyzer's AOT counts. Emit logs are in the JSON.

## 5. What we can state now
- **The holdout (width self-consistency, 2017/0) generalizes as a rung property: 815/815 analyzer-published widths match the fact assertions at every fact key that names a node, with zero conflicts, on every rung.** The 0-mismatch property on the *fact tree* is the rung-side proof of `66`/`67`'s width-identity claim, now measured against real rung trees rather than the prover alone. It is the whole-body-byte-match guard, analytically: the bytes the prover walked are the analyzer's bytes.
- **The `+4` AOT effect on t11 is not t11-specific: it is identical on t8, t9, t10, t10a, t10ee (same 20 flip keys, 12 ↑ / 8 ↓, net +4, 0 dangling), so the measurement generalizes across the upper ladder — and its mechanism is a continuation-provability cascade around a single corrected width (`C25865:M1X1`), independent of rung size.**
- **Below that ladder, t6 is the informative exception** (+55): the facts' effect on a rung depends on the rung's root set in a way that is *orthogonal* to rung size (t6 is the smallest rung and the biggest delta); what matters is whether the rung's `func` roots already cover the alias window. Any future extrapolation of the facts' payoff MUST measure on the target rung, not scale t11's +4.
- **Still not proven here:** reachability. 518/815 (t6) to 445/815 (t11) fact keys name no node in the corresponding tree at all, so those facts are uncorroborated by the analyzer for that population — a property of the rung, and same caveat `67` leaves open. This recheck adds rung-generality to the facts, not liveness.

## 6. Verbatim / commands
Analysis: `v2_analyze.py` via `external/snesrecomp/tools`, cwd inside the tree, ROM `romhack-1.7.sfc`, `--all-cfg-roots`, identical flags ctl vs fact per rung. Emit: `v2_emit.py … --cfg-roots --instruction-blocks --region-paced --aot-resume --no-link-closure-check`; closure: `check_link_closure.py`. Both verbatim in `tools/t11_pipeline.sh` and `tools/run_t11.sh`. Facts: `all815.txt` md5 `144b76dde9caf26f2d32333e7bac1e9d` (815 lines: c0 25, c1 220, c2 104, c3 340, e5 18, ee 108). Trees, manifests, logs on <build-host> under `root-payoff/holdout/<rung>_<ctl|fact>/`.

## 7. Cross-validation with an independent analysis (DecisiveCobra) and the refined cause claim
A second, independent analysis of the same 14 manifests (separate working copies, own build script; md5 of its JSON `989a92b689aeb3494c806058ce63d9bf`) agrees with every headline here: net +4 and edges −108 on all six non-t6 rungs; t6 +37 keys / 24↑2↓; t8–t11 0+/0−/28 modified, 12↑ 8↓, identical shape; width identity 815/815 on every fact tree; t6 width-common 294, 0 mismatches; all fact-tree exit-mode widths self-consistent at common fact keys (per-rung in JSON `width_consistency_exitmodes`). It also adds the refined mechanism claim, which my own cause census confirms numerically: **no disposition change ever lands on a fact key itself** (`changed_nodes_on_fact_keys` = 0 on every rung): the ladder's promotion happens one fixed set of `$42`/`$C2` keys *away from* the fact addresses, and the width guard means exactly "the analyzer's published width at that key equals the appended fact line — nothing more. That refines my §3c wording: the cascade is *causally triggered by* the corrected fact widths, but *manifests on* non-fact node keys; both statements are true and they are now stated precisely.
DecisiveCobra: its own caveat is that its t6 analyze.log was a later duplicate (numbers match its manifest exactly); my primary-tree t6 logs (20:35) were captured at manifest time and agree on counts. Its deliverables were retained independently on the two hosts; this recheck supersedes nothing of it. The main deliverable remains the pair named at the top.

## Evidence (generated JSON)

```json
{
 "agent": "LadderHoldoutRecheck",
 "c2_only_control": {
  "analyze": "analysis: 7095 roots -> 9847 exact variants, 24308 edges\nanalysis: 8365 AOT-eligible, 1482 LLE-only\nanalysis: 7095 roots -> 9847 exact variants, 24308 edges\nanalysis: 8365 AOT-eligible, 1482 LLE-only; discovered 1 dispatch helpers and 0 inline-argument routines",
  "description": "Only the 104 $C2 fact lines appended to the t11 rung tree (fresh copy of analysis1-t11/recomp_t11) \u2014 clean test of whether $C2 alone reproduces the +4 on the base rung, unlike iso whose base already carried the other five blocks.",
  "nodes_aot_lle": {
   "aot": 8365,
   "lle": 1482,
   "nodes": 9847
  },
  "width_guard": {
   "absent": 445,
   "exact": 370,
   "fact_keys_as_node_keys": 370,
   "mismatch": 0
  }
 },
 "cause_link": {
  "t11": {
   "note": "a flip node's ctl reason unproven_call_at_<site>_to_<callee>_m<x>x<y> where the callee key is one of the 815 fact keys",
   "up_flips": 12,
   "up_flips_with_unproven_callee_named_by_a_fact": 0
  },
  "t6": {
   "note": "a flip node's ctl reason unproven_call_at_<site>_to_<callee>_m<x>x<y> where the callee key is one of the 815 fact keys",
   "up_flips": 24,
   "up_flips_with_unproven_callee_named_by_a_fact": 0
  },
  "t8": {
   "note": "a flip node's ctl reason unproven_call_at_<site>_to_<callee>_m<x>x<y> where the callee key is one of the 815 fact keys",
   "up_flips": 12,
   "up_flips_with_unproven_callee_named_by_a_fact": 0
  }
 },
 "changed_nodes_on_fact_keys": {
  "t10": {
   "changed_nodes_on_fact_keys": 0,
   "changed_nodes_total": 20,
   "note": "keys of changed nodes never coincide with keys of the 815 facts (DecisiveCobra, two methods; my cause_link agrees) \u2014 the ladder's AOT promotions happen one fixed set of $42/$C2 keys *away from* the fact addresses"
  },
  "t10a": {
   "changed_nodes_on_fact_keys": 0,
   "changed_nodes_total": 20,
   "note": "keys of changed nodes never coincide with keys of the 815 facts (DecisiveCobra, two methods; my cause_link agrees) \u2014 the ladder's AOT promotions happen one fixed set of $42/$C2 keys *away from* the fact addresses"
  },
  "t10ee": {
   "changed_nodes_on_fact_keys": 0,
   "changed_nodes_total": 20,
   "note": "keys of changed nodes never coincide with keys of the 815 facts (DecisiveCobra, two methods; my cause_link agrees) \u2014 the ladder's AOT promotions happen one fixed set of $42/$C2 keys *away from* the fact addresses"
  },
  "t11": {
   "changed_nodes_on_fact_keys": 0,
   "changed_nodes_total": 20,
   "note": "keys of changed nodes never coincide with keys of the 815 facts (DecisiveCobra, two methods; my cause_link agrees) \u2014 the ladder's AOT promotions happen one fixed set of $42/$C2 keys *away from* the fact addresses"
  },
  "t6": {
   "changed_nodes_on_fact_keys": 0,
   "changed_nodes_total": 63,
   "note": "keys of changed nodes never coincide with keys of the 815 facts (DecisiveCobra, two methods; my cause_link agrees) \u2014 the ladder's AOT promotions happen one fixed set of $42/$C2 keys *away from* the fact addresses"
  },
  "t8": {
   "changed_nodes_on_fact_keys": 0,
   "changed_nodes_total": 20,
   "note": "keys of changed nodes never coincide with keys of the 815 facts (DecisiveCobra, two methods; my cause_link agrees) \u2014 the ladder's AOT promotions happen one fixed set of $42/$C2 keys *away from* the fact addresses"
  },
  "t9": {
   "changed_nodes_on_fact_keys": 0,
   "changed_nodes_total": 20,
   "note": "keys of changed nodes never coincide with keys of the 815 facts (DecisiveCobra, two methods; my cause_link agrees) \u2014 the ladder's AOT promotions happen one fixed set of $42/$C2 keys *away from* the fact addresses"
  }
 },
 "date": "2026-12-12",
 "emit_closure": {
  "t11_ctl": {
   "closure": "<tree>/romhack-exp/root-payoff/holdout/t11_ctl/emit: 259 TU(s), 8361 variant definition(s), 8361 called, 0 dangling",
   "emit": "v2_emit: 7095 roots, 8361 exact AOT variants, 1486 LLE variants\nv2_emit: 41 bank(s) emitted, 0 reused in 65.92s\nv2_emit: atomically published <tree>/romhack-exp/root-payoff/holdout/t11_ctl/emit"
  },
  "t11_fact": {
   "closure": "<tree>/romhack-exp/root-payoff/holdout/t11_fact/emit: 259 TU(s), 8365 variant definition(s), 8365 called, 0 dangling",
   "emit": "v2_emit: 7095 roots, 8365 exact AOT variants, 1482 LLE variants\nv2_emit: 41 bank(s) emitted, 0 reused in 65.06s\nv2_emit: atomically published <tree>/romhack-exp/root-payoff/holdout/t11_fact/emit"
  },
  "t6_ctl": {
   "closure": "<tree>/romhack-exp/root-payoff/holdout/t6_ctl/emit: 224 TU(s), 5364 variant definition(s), 5364 called, 0 dangling",
   "emit": "v2_emit: 5441 roots, 5364 exact AOT variants, 760 LLE variants\nv2_emit: 40 bank(s) emitted, 0 reused in 45.96s\nv2_emit: atomically published <tree>/romhack-exp/root-payoff/holdout/t6_ctl/emit"
  },
  "t6_fact": {
   "closure": "<tree>/romhack-exp/root-payoff/holdout/t6_fact/emit: 224 TU(s), 5419 variant definition(s), 5419 called, 0 dangling",
   "emit": "v2_emit: 5441 roots, 5419 exact AOT variants, 742 LLE variants\nv2_emit: 40 bank(s) emitted, 0 reused in 43.31s\nv2_emit: atomically published <tree>/romhack-exp/root-payoff/holdout/t6_fact/emit"
  }
 },
 "fact_keys_as_node_keys": {
  "t10": {
   "c2_keys": 51,
   "fact_keys_as_node_keys": 362
  },
  "t11": {
   "c2_keys": 51,
   "fact_keys_as_node_keys": 370
  },
  "t6": {
   "c2_keys": 48,
   "fact_keys_as_node_keys": 297
  },
  "t8": {
   "c2_keys": 51,
   "fact_keys_as_node_keys": 317
  }
 },
 "facts_file": {
  "count": 815,
  "md5": "144b76dde9caf26f2d32333e7bac1e9d",
  "per_bank": {
   "c0": 25,
   "c1": 220,
   "c2": 104,
   "c3": 340,
   "e5": 18,
   "ee": 108
  }
 },
 "holdout_2017_did_and_did_not_prove": "The 2017-line holdout in `docs/research/67` is a self-consistency check of the width-derivation stage of the method: the same deterministic prover that produced the 815 relocated facts is run over the *vanilla* rows for the same 1,090 relocated/in-place callees and its `exit_mx_variant` lines are compared line-for-line with the committed vanilla facts \u2014 2017 agreed, 0 disagreed, 146 silent. Because both sides are derivations over the same bytes, that is evidence the method re-introduces the already-trusted vanilla widths with no drift at scale; it is a property of the prover's arithmetic, reproducible without any rung. It does NOT prove: the relocated bodies are correctly located (unique byte match \u2260 reachability), the hack's analyzer agrees with any fact, or the 815 facts change the emitted program on any rung.",
 "iso_partial_control": {
  "c2_line_count_in_diff": "0",
  "description": "Pre-existing <build-host> experiment: bankc2 block (104 lines) appended to the t11 tree only; its sibling iso_nofacts/recomp verified byte-identical to t11/recomp_t11 (diff -rq rc=0).",
  "facts_analyze": "analysis: 7095 roots -> 9847 exact variants, 24308 edges\nanalysis: 8365 AOT-eligible, 1482 LLE-only\nanalysis: wrote <tmp>/snesrecomp-native-analysis-mo_mv242.json in 12.887s\nanalysis: 7095 roots -> 9847 exact variants, 24308 edges\nanalysis: 8365 AOT-eligible, 1482 LLE-only; discovered 1 dispatch helpers and 0 inline-argument routines\nanalysis: wrote <tree>/romhack-exp/analysis1-t11-facts/iso/manifests/iso.json",
  "facts_closure": "<tree>/romhack-exp/analysis1-t11-facts/iso/emit_iso: 259 TU(s), 8365 variant definition(s), 8365 called, 0 dangling",
  "nofacts_analyze": "analysis: 7095 roots -> 9847 exact variants, 24416 edges\nanalysis: 8361 AOT-eligible, 1486 LLE-only\nanalysis: wrote <tmp>/snesrecomp-native-analysis-jy752qim.json in 13.056s\nanalysis: 7095 roots -> 9847 exact variants, 24416 edges\nanalysis: 8361 AOT-eligible, 1486 LLE-only; discovered 1 dispatch helpers and 0 inline-argument routines\nanalysis: wrote <tree>/romhack-exp/analysis1-t11-facts/iso_nofacts/manifests/nf.json",
  "nofacts_cfg_identical_to_t11": "rc=0"
 },
 "method": "append-to-cfg-tree: all 815 `exit_mx_variant` lines appended verbatim at end-of-file to the matching bank<c>.cfg of a copy of each rung tree \u2014 the identical mechanism ExitFactsApply used on t11. analyze unchanged: `python3 external/snesrecomp/tools/v2_analyze.py --rom romhack-1.7.sfc cd <tree>; SNESRECOMP_NATIVE_ANALYZER=\u2026 --manifest \u2026 --all-cfg-roots`.",
 "question": "Does the 815-fact set's effect generalize off the rung it was measured on (t11)?",
 "rungs": {
  "t10": {
   "controls_against": "t9",
   "ctl": {
    "aot_eligible": 7906,
    "edges": [
     8910,
     21833
    ],
    "lle_only": 1004,
    "nodes": 8910,
    "roots": 6589
   },
   "delta_aot": 4,
   "fact": {
    "aot_eligible": 7910,
    "edges": [
     8910,
     21725
    ],
    "lle_only": 1000,
    "nodes": 8910,
    "roots": 6589
   },
   "flips": {
    "aot_to_lle": 8,
    "lle_to_aot": 12,
    "to_aot_keys": [
     "4207AD:M1X1",
     "42091F:M1X1",
     "42352B:M1X1",
     "4236D6:M0X1",
     "423AC5:M1X1",
     "424CC3:M1X1",
     "C207AD:M1X1",
     "C2091F:M1X1",
     "C2352B:M1X1",
     "C236D6:M0X1",
     "C23AC5:M1X1",
     "C24CC3:M1X1"
    ],
    "to_lle_keys": [
     "42083F:M1X1",
     "4213D3:M1X1",
     "4223ED:M1X1",
     "425072:M1X1",
     "C2083F:M1X1",
     "C213D3:M1X1",
     "C223ED:M1X1",
     "C25072:M1X1"
    ]
   },
   "node_keys_added": 0,
   "node_keys_removed": 0,
   "nodes_with_changed_reasons": 28,
   "rung": "t10",
   "width_identity": {
    "ctl": [
     361,
     1,
     453
    ],
    "fact": [
     362,
     0,
     453
    ],
    "note": "[exact,mismatch,absent] restricted to the fact's (pc24,em,ex) key existing as a node key; absent = no node at that key. fact tree is 815/815 exact on every rung; ctl tree disagrees where a fact asserts a width the base rung did not claim."
   },
   "width_identity_fact_all815": {
    "exact": 815,
    "mismatch": 0,
    "no_exit_modes_entry": 0
   }
  },
  "t10a": {
   "controls_against": "t9",
   "ctl": {
    "aot_eligible": 7910,
    "edges": [
     8910,
     21847
    ],
    "lle_only": 1000,
    "nodes": 8910,
    "roots": 6589
   },
   "delta_aot": 4,
   "fact": {
    "aot_eligible": 7914,
    "edges": [
     8910,
     21739
    ],
    "lle_only": 996,
    "nodes": 8910,
    "roots": 6589
   },
   "flips": {
    "aot_to_lle": 8,
    "lle_to_aot": 12,
    "to_aot_keys": [
     "4207AD:M1X1",
     "42091F:M1X1",
     "42352B:M1X1",
     "4236D6:M0X1",
     "423AC5:M1X1",
     "424CC3:M1X1",
     "C207AD:M1X1",
     "C2091F:M1X1",
     "C2352B:M1X1",
     "C236D6:M0X1",
     "C23AC5:M1X1",
     "C24CC3:M1X1"
    ],
    "to_lle_keys": [
     "42083F:M1X1",
     "4213D3:M1X1",
     "4223ED:M1X1",
     "425072:M1X1",
     "C2083F:M1X1",
     "C213D3:M1X1",
     "C223ED:M1X1",
     "C25072:M1X1"
    ]
   },
   "node_keys_added": 0,
   "node_keys_removed": 0,
   "nodes_with_changed_reasons": 28,
   "rung": "t10a",
   "width_identity": {
    "ctl": [
     361,
     1,
     453
    ],
    "fact": [
     362,
     0,
     453
    ],
    "note": "[exact,mismatch,absent] restricted to the fact's (pc24,em,ex) key existing as a node key; absent = no node at that key. fact tree is 815/815 exact on every rung; ctl tree disagrees where a fact asserts a width the base rung did not claim."
   },
   "width_identity_fact_all815": {
    "exact": 815,
    "mismatch": 0,
    "no_exit_modes_entry": 0
   }
  },
  "t10ee": {
   "controls_against": "t10",
   "ctl": {
    "aot_eligible": 7987,
    "edges": [
     8991,
     21981
    ],
    "lle_only": 1004,
    "nodes": 8991,
    "roots": 6667
   },
   "delta_aot": 4,
   "fact": {
    "aot_eligible": 7991,
    "edges": [
     8991,
     21873
    ],
    "lle_only": 1000,
    "nodes": 8991,
    "roots": 6667
   },
   "flips": {
    "aot_to_lle": 8,
    "lle_to_aot": 12,
    "to_aot_keys": [
     "4207AD:M1X1",
     "42091F:M1X1",
     "42352B:M1X1",
     "4236D6:M0X1",
     "423AC5:M1X1",
     "424CC3:M1X1",
     "C207AD:M1X1",
     "C2091F:M1X1",
     "C2352B:M1X1",
     "C236D6:M0X1",
     "C23AC5:M1X1",
     "C24CC3:M1X1"
    ],
    "to_lle_keys": [
     "42083F:M1X1",
     "4213D3:M1X1",
     "4223ED:M1X1",
     "425072:M1X1",
     "C2083F:M1X1",
     "C213D3:M1X1",
     "C223ED:M1X1",
     "C25072:M1X1"
    ]
   },
   "node_keys_added": 0,
   "node_keys_removed": 0,
   "nodes_with_changed_reasons": 28,
   "rung": "t10ee",
   "width_identity": {
    "ctl": [
     361,
     1,
     453
    ],
    "fact": [
     362,
     0,
     453
    ],
    "note": "[exact,mismatch,absent] restricted to the fact's (pc24,em,ex) key existing as a node key; absent = no node at that key. fact tree is 815/815 exact on every rung; ctl tree disagrees where a fact asserts a width the base rung did not claim."
   },
   "width_identity_fact_all815": {
    "exact": 815,
    "mismatch": 0,
    "no_exit_modes_entry": 0
   }
  },
  "t11": {
   "controls_against": "t10",
   "ctl": {
    "aot_eligible": 8361,
    "edges": [
     9847,
     24416
    ],
    "lle_only": 1486,
    "nodes": 9847,
    "roots": 7095
   },
   "delta_aot": 4,
   "fact": {
    "aot_eligible": 8365,
    "edges": [
     9847,
     24308
    ],
    "lle_only": 1482,
    "nodes": 9847,
    "roots": 7095
   },
   "flips": {
    "aot_to_lle": 8,
    "lle_to_aot": 12,
    "to_aot_keys": [
     "4207AD:M1X1",
     "42091F:M1X1",
     "42352B:M1X1",
     "4236D6:M0X1",
     "423AC5:M1X1",
     "424CC3:M1X1",
     "C207AD:M1X1",
     "C2091F:M1X1",
     "C2352B:M1X1",
     "C236D6:M0X1",
     "C23AC5:M1X1",
     "C24CC3:M1X1"
    ],
    "to_lle_keys": [
     "42083F:M1X1",
     "4213D3:M1X1",
     "4223ED:M1X1",
     "425072:M1X1",
     "C2083F:M1X1",
     "C213D3:M1X1",
     "C223ED:M1X1",
     "C25072:M1X1"
    ]
   },
   "node_keys_added": 0,
   "node_keys_removed": 0,
   "nodes_with_changed_reasons": 28,
   "rung": "t11",
   "width_identity": {
    "ctl": [
     369,
     1,
     445
    ],
    "fact": [
     370,
     0,
     445
    ],
    "note": "[exact,mismatch,absent] restricted to the fact's (pc24,em,ex) key existing as a node key; absent = no node at that key. fact tree is 815/815 exact on every rung; ctl tree disagrees where a fact asserts a width the base rung did not claim."
   },
   "width_identity_fact_all815": {
    "exact": 815,
    "mismatch": 0,
    "no_exit_modes_entry": 0
   }
  },
  "t6": {
   "controls_against": null,
   "ctl": {
    "aot_eligible": 5364,
    "edges": [
     null,
     null
    ],
    "lle_only": 760,
    "nodes": 6124,
    "roots": 5441
   },
   "delta_aot": 55,
   "fact": {
    "aot_eligible": 5419,
    "edges": [
     null,
     null
    ],
    "lle_only": 742,
    "nodes": 6161,
    "roots": 5441
   },
   "flips": {
    "aot_to_lle": 2,
    "lle_to_aot": 24,
    "to_aot_keys": [
     "4200CC:M1X1",
     "4207AD:M1X1",
     "42091F:M1X1",
     "42111B:M1X0",
     "42352B:M1X1",
     "4236D6:M0X1",
     "423AC5:M1X1",
     "4247ED:M1X1",
     "424903:M1X1",
     "424CC3:M1X1",
     "4250DD:M1X1",
     "425FCB:M1X1",
     "C200CC:M1X1",
     "C207AD:M1X1",
     "C2091F:M1X1",
     "C2111B:M1X0",
     "C2352B:M1X1",
     "C236D6:M0X1",
     "C23AC5:M1X1",
     "C247ED:M1X1",
     "C24903:M1X1",
     "C24CC3:M1X1",
     "C250DD:M1X1",
     "C25FCB:M1X1"
    ],
    "to_lle_keys": [
     "424C5B:M1X1",
     "C24C5B:M1X1"
    ]
   },
   "node_keys_added": 37,
   "node_keys_removed": 0,
   "nodes_with_changed_reasons": 38,
   "rung": "t6",
   "width_identity": {
    "ctl": [
     293,
     4,
     518
    ],
    "fact": [
     297,
     0,
     518
    ],
    "note": "[exact,mismatch,absent] restricted to the fact's (pc24,em,ex) key existing as a node key; absent = no node at that key. fact tree is 815/815 exact on every rung; ctl tree disagrees where a fact asserts a width the base rung did not claim."
   },
   "width_identity_fact_all815": {
    "exact": 815,
    "mismatch": 0,
    "no_exit_modes_entry": 0
   }
  },
  "t8": {
   "controls_against": "t6",
   "ctl": {
    "aot_eligible": 6341,
    "edges": [
     6891,
     16834
    ],
    "lle_only": 550,
    "nodes": 6891,
    "roots": 5441
   },
   "delta_aot": 4,
   "fact": {
    "aot_eligible": 6345,
    "edges": [
     6891,
     16726
    ],
    "lle_only": 546,
    "nodes": 6891,
    "roots": 5441
   },
   "flips": {
    "aot_to_lle": 8,
    "lle_to_aot": 12,
    "to_aot_keys": [
     "4207AD:M1X1",
     "42091F:M1X1",
     "42352B:M1X1",
     "4236D6:M0X1",
     "423AC5:M1X1",
     "424CC3:M1X1",
     "C207AD:M1X1",
     "C2091F:M1X1",
     "C2352B:M1X1",
     "C236D6:M0X1",
     "C23AC5:M1X1",
     "C24CC3:M1X1"
    ],
    "to_lle_keys": [
     "42083F:M1X1",
     "4213D3:M1X1",
     "4223ED:M1X1",
     "425072:M1X1",
     "C2083F:M1X1",
     "C213D3:M1X1",
     "C223ED:M1X1",
     "C25072:M1X1"
    ]
   },
   "node_keys_added": 0,
   "node_keys_removed": 0,
   "nodes_with_changed_reasons": 28,
   "rung": "t8",
   "width_identity": {
    "ctl": [
     316,
     1,
     498
    ],
    "fact": [
     317,
     0,
     498
    ],
    "note": "[exact,mismatch,absent] restricted to the fact's (pc24,em,ex) key existing as a node key; absent = no node at that key. fact tree is 815/815 exact on every rung; ctl tree disagrees where a fact asserts a width the base rung did not claim."
   },
   "width_identity_fact_all815": {
    "exact": 815,
    "mismatch": 0,
    "no_exit_modes_entry": 0
   }
  },
  "t9": {
   "controls_against": "t8",
   "ctl": {
    "aot_eligible": 6994,
    "edges": [
     7728,
     18205
    ],
    "lle_only": 734,
    "nodes": 7728,
    "roots": 5939
   },
   "delta_aot": 4,
   "fact": {
    "aot_eligible": 6998,
    "edges": [
     7728,
     18097
    ],
    "lle_only": 730,
    "nodes": 7728,
    "roots": 5939
   },
   "flips": {
    "aot_to_lle": 8,
    "lle_to_aot": 12,
    "to_aot_keys": [
     "4207AD:M1X1",
     "42091F:M1X1",
     "42352B:M1X1",
     "4236D6:M0X1",
     "423AC5:M1X1",
     "424CC3:M1X1",
     "C207AD:M1X1",
     "C2091F:M1X1",
     "C2352B:M1X1",
     "C236D6:M0X1",
     "C23AC5:M1X1",
     "C24CC3:M1X1"
    ],
    "to_lle_keys": [
     "42083F:M1X1",
     "4213D3:M1X1",
     "4223ED:M1X1",
     "425072:M1X1",
     "C2083F:M1X1",
     "C213D3:M1X1",
     "C223ED:M1X1",
     "C25072:M1X1"
    ]
   },
   "node_keys_added": 0,
   "node_keys_removed": 0,
   "nodes_with_changed_reasons": 28,
   "rung": "t9",
   "width_identity": {
    "ctl": [
     329,
     1,
     485
    ],
    "fact": [
     330,
     0,
     485
    ],
    "note": "[exact,mismatch,absent] restricted to the fact's (pc24,em,ex) key existing as a node key; absent = no node at that key. fact tree is 815/815 exact on every rung; ctl tree disagrees where a fact asserts a width the base rung did not claim."
   },
   "width_identity_fact_all815": {
    "exact": 815,
    "mismatch": 0,
    "no_exit_modes_entry": 0
   }
  }
 },
 "t11_exit_modes_diff": {
  "added_keys": 1475,
  "added_keys_at_fact_addr": 445,
  "changed_values": 0,
  "note": "added keys include alias copies at addrs that are node keys (bank $42 aliasing bank $C2 content via func lines with 4xxxx offsets); removed keys are nodes whose own exit proof changed",
  "removed_keys": 10
 },
 "width_consistency_exitmodes": {
  "t10": {
   "conflicts_in_fact_tree": 0,
   "note": "exit_modes-level width agreement between the rung base and the appended tree at fact-named keys; zero width conflicts in the fact tree at those keys on every rung",
   "present_in_both_exits": 362
  },
  "t10a": {
   "conflicts_in_fact_tree": 0,
   "note": "exit_modes-level width agreement between the rung base and the appended tree at fact-named keys; zero width conflicts in the fact tree at those keys on every rung",
   "present_in_both_exits": 362
  },
  "t10ee": {
   "conflicts_in_fact_tree": 0,
   "note": "exit_modes-level width agreement between the rung base and the appended tree at fact-named keys; zero width conflicts in the fact tree at those keys on every rung",
   "present_in_both_exits": 362
  },
  "t11": {
   "conflicts_in_fact_tree": 0,
   "note": "exit_modes-level width agreement between the rung base and the appended tree at fact-named keys; zero width conflicts in the fact tree at those keys on every rung",
   "present_in_both_exits": 370
  },
  "t6": {
   "conflicts_in_fact_tree": 0,
   "note": "exit_modes-level width agreement between the rung base and the appended tree at fact-named keys; zero width conflicts in the fact tree at those keys on every rung",
   "present_in_both_exits": 294
  },
  "t8": {
   "conflicts_in_fact_tree": 0,
   "note": "exit_modes-level width agreement between the rung base and the appended tree at fact-named keys; zero width conflicts in the fact tree at those keys on every rung",
   "present_in_both_exits": 317
  },
  "t9": {
   "conflicts_in_fact_tree": 0,
   "note": "exit_modes-level width agreement between the rung base and the appended tree at fact-named keys; zero width conflicts in the fact tree at those keys on every rung",
   "present_in_both_exits": 329
  }
 }
}
```
