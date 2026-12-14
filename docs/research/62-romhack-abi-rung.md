# 62 — Romhack ABI rung (goal 4, third work package)

Status: **measured and verified 2026-12-12** on the x86-64 build host (`romhack-exp/analysis1/`).

Continues `docs/research/61-romhack-analysis-bootstrap.md`. From t6 (6,124 nodes), each of the vanilla
config set's calling-convention directives (6,063 lines) was re-tested against the hack's own bytes and
the hack's own t6 analysis; only what passed was carried, and every carried line sits under an evidence
comment naming its proof. The mechanism: the analyzer stops a caller's decode at any `JSR` whose
callee's return width is unknown (`stop_on_unknown_callee_exit: true`), so a *proven* width reopens the
continuation.

**Result: t8 = 6,124 → 6,891 nodes (+12.5 %), +977 AOT-eligible (+18.2 %), at an IDENTICAL root set
(5,441, set-equal) — growth from reopened callers, not new entry points. 44.3 % of the vanilla
control's node count. The generated tree links closed: 6,341 variant definitions, 0 dangling.**

**Parent verification.** Read back on the build host by the parent: `summary_t8.tsv` carries the ladder
(t6 6,124 → t8 6,891, roots 5,441 identical; control t8u 7,116), the 2,172 t6 `func` lines are
byte-preserved in `recomp_t8/`, and the job's own independent spot-checker `tools/t8spot.py` re-derives
every carried fact from the two ROM images and both manifests *without using the tool that wrote it*
(the run prints per-target byte excerpts and re-resolves the dispatcher targets). It reported
**0 contradictions** against the ROM bytes or either analysis, and had caught two defects in the draft.

**Carried vs dropped** (6,063 vanilla lines): `exit_mx_variant` 1,134/5,892 carried;
`exit_mx_at` 5 narrowed; `exit_mx_set` 20/39; `indirect_dispatch` 20/124 (200 of 1,726 targets);
`ram_routine` **0/121** — the abort was reproduced rather than trusted (`ram_routine 7E765D: appended
blob at ROM offset 0x400000 is outside the cart mapping's ROM window`), and a WRAM snapshot cannot be
justified by a ROM byte test, which also drops 13 dispatch tables whose targets point at `$7E`.

**Cost statement (the ungated control).** With the gates off (`t8u`, 6,050 lines) the rung buys 225
more nodes but **flips 253 t6 AOT nodes back to LLE-only** and loses 29 — so the evidence gates are
cost-justified, not decoration.

**Named risk (for whoever co-sims).** Six t6 keys (`C10286/B2/CA:M1X1` + `$41` aliases) vanish. They
were `lle_only`; the addresses remain AOT-eligible at M1X0 with their call edges. Ablation assigns the
cause: removing one carried table (`indirect_dispatch 450f 28 ptrtail` in `bankc1.cfg`) returns all six
and reproduces t8e's 6,815. **If the hack really reaches those handlers at M1X1 through `$C1:450f`, t8
models it at M1X0 — that line is the A/B switch.**

**Limits.** Byte identity is not behaviour — no co-sim ran. A dispatch table is a candidate list, not a
completeness proof. 4,758 exit facts and 104 tables remain unproven (`$C3` is still the hole).

The agent's own `WORKLOG_T8.md` follows, then the summary table and the head of `abi_facts.tsv`.


---

## Appendix A — WORKLOG_T8.md

# analysis1 t8 — carrying the vanilla ABI facts, one justified entry at a time

Goal 4, third work package on `ffvi_snes_advance_v1.7.sfc`. `WORKLOG.md` built the
ladder t0…t7 out of **entry points only**; its §4.4 records that the vanilla cfg
set's calling-convention directives — 5,892 `exit_mx_variant`, 124
`indirect_dispatch`, 39 `exit_mx_set`, 8 `exit_mx_at`, 121 `ram_routine` — were
deliberately *not* carried, so that no rung depended on an unproven convention.
This package closes that rung: **t8**.

Every number here was produced on the build host by `bash tools/run_t8_all.sh` and is read
back out of a file in this directory. Inputs re-digested:
`3c128e41751686d2…` romhack-1.7.sfc, `10eccc5d2fab8134…` vanilla ff3_us_v1.1.sfc,
analyzer `a8e4f5f6eecbd55f…` — the same binary and the same `v2_analyze.py` flags
(`--all-cfg-roots`) that produced t0…t7 and the 371/435 baselines.

## 1. Bottom line

| rung | ABI lines in the cfg | **nodes** | roots | **aot_eligible** | lle_only | node banks | derived exit modes |
|---|---|---|---|---|---|---|---|
| t6 (before) | 0 | 6,124 | 5,441 | 5,364 | 760 | 36 | 4,976 |
| t8e — exit facts only | 1,159 | 6,815 | 5,441 | 6,283 | 532 | 37 | 6,192 |
| t8i — dispatch tables only | 20 | 6,214 | 5,441 | 5,478 | 736 | 36 | 5,094 |
| **t8 — both classes = the new rung** | **1,179** | **6,891** | **5,441** | **6,341** | **550** | **37** | **6,220** |
| t8u — control, gates OFF | 6,050 | 7,116 | 5,441 | 6,581 | 535 | 37 | 20,374 |

`summary_t8.tsv` holds the same rows machine-readably (including the demand mix).

* **t8 = t6 + 767 nodes (+12.5 %) and +977 AOT-eligible variants (+18.2 %)** at the
  *identical* root set — `roots` is byte-identical between the two rungs
  (5,441 keys, set equality verified), so none of the growth comes from new entry
  points. It comes from re-opening callers whose decode had stopped.
* 210 fewer LLE-only variants (760 → 550); 248 nodes move `lle_only` →
  `aot_eligible`.
* t8 is 44.3 % of the vanilla control's 15,545 nodes and 48.9 % of its 12,980
  AOT-eligible variants (t6: 39.4 % / 41.3 %).
* The classes compose: t8e +691 and t8i +90 against t6, together +767 (14 nodes are
  reachable through either).
* Demand mix, t6 → t8: `direct_call` 8,184 → 11,901, `direct_tail_call`
  1,962 → 2,523, `static_dispatch` 127 → 2,013, `unresolved_indirect`
  417 → 363, `dynamic_dispatch` 13 → 8.
* Node growth is concentrated where the vanilla code was patched: `$C1` 785 → 1,219
  (+434), `$C2` 769 → 989 (+220), and the hack-only banks `F0` 1 → 13, `F5` 2 → 13,
  `F6` 9 → 14 with `F4` appearing for the first time (5 nodes).
* The emitted tree links closed — §6, verbatim.
* **Zero fabricated gain:** `tools/t8spot.py` re-derives every carried fact from the
  ROM images and the two manifests without using the tool that wrote them and
  reports `contradictions against the ROM bytes or either analysis: 0` — §5.

## 2. Why an exit fact buys coverage

`recompiler-rs/src/bin/analyze.rs:1411` runs the decoder with
`stop_on_unknown_callee_exit: true` (`decoder.rs:965`): a caller's decode **stops**
at a `JSR`/`JSL` whose callee's return width — the (A, X) flag state at the `RTL` —
is not known, because the post-call continuation cannot be forked without it. A
width that is either byte-transferred or derived reopens that continuation, and the
caller's blocks past the call become nodes. `lookup_exit_mx_modes`
(`decoder.rs:2589`) is the lookup; the fork at `decoder.rs:928` is where the
continuation fans out. That is the whole mechanism, and the `direct_call` demand
growth above is it happening.

## 3. The gates

A vanilla directive is carried only when the **hack** justifies it — not the fact
that vanilla wrote it down. Byte helpers and the address model are the ones
`tools/xfer.py` establishes (`phys(bank, addr) = (((bank & 0x7F) & 0x3F) << 16) |
addr`, four logical aliases per 64 KiB window, only the low 3 MiB shared; the
identical-4 KiB-chunk count for this pair is 649/768).

**Exit facts** (`exit_mx_variant`, `exit_mx_at`, `exit_mx_set`), evaluated per
(callee, entry width) the line names:

* **J-A** — both images read the same bytes over the *union* of the vanilla and the
  hack node's decoded envelope `[min_pc24, max_pc24 + 4)` at that key, **and** the
  vanilla run's own derived exit mode equals the asserted width. Same bytes ⇒
  vanilla's derivation is a derivation of the hack's code.
* **J-B** — the hack's own rung-t6 run derived this width for this node.
* **veto** — either run derives a width the line does not assert, or proves the
  callee never returns to its caller at all (`exit_mode_sets = []`). A veto drops
  the line even when the bytes match; it fired on 8 `exit_mx_variant` lines.

A line survives with (J-A or J-B) and no veto. Each carried line keeps its tier, so
a consumer can strip the weaker ones in one pass (`abi_facts.tsv`, column `tier`):

| tier | meaning | carried |
|---|---|---|
| T1 | body byte-identical **and** the hack's own t6 run derives the width | 792 |
| T2 | body byte-identical, vanilla derives it, the hack's t6 run derived none — **the class that reopens a stopped caller** | 165 |
| T3 | body byte-identical, neither run derives it (hand-written vanilla assertion, contradicted by neither) | 0 |
| T4 | body **differs** from vanilla, but the hack's own t6 run derives the width from the hack's bytes — a proof about the hack, not a transfer | 202 |

`exit_mx_at` is a *broadcast* (the analyzer applies one width to every entry
variant), so it was carried verbatim only when all four variants passed. None did:
5 of 8 had a proven subset, re-emitted as per-variant `exit_mx_variant` lines
(marked `narrowed from a vanilla broadcast` in the comment), and 3 had nothing
proven at all. 76 carried exit facts name a callee that is **not yet a node of this
program**; they govern the caller's continuation across that LLE boundary.

**Dispatch tables** (`indirect_dispatch`; all 124 are `ptrcall`/`ptrtail` with an
explicit `targets:` list — this cfg set contains no `tables:`/`idx:` forms):
carried only when

* **I1** the site sits inside a resolved t6 node of the bank whose cfg file carries
  the directive (the bank the analyzer keys the site on),
* **I2** that node's envelope **and** the 16 bytes at the site itself read
  byte-identical in both images,
* **I3** **every** entry of `targets:` is a resolved t6 node address whose first
  instruction is byte-identical (≥ 4 B),
* **I4** neither the site nor any entry points at WRAM.

**Carried vs dropped, by class** (6,063 directive lines evaluated, one
`abi_facts.tsv` row each):

| class | vanilla lines | carried | dropped | why the drops were dropped |
|---|---|---|---|---|
| `exit_mx_variant` | 5,892 | 1,134 | 4,758 | body differs and neither run derives the width 2,540; no node at that (address, width) in either analysis, so no byte proof is possible 2,209; veto — the hack proves the callee never returns 8; callee in WRAM 1 |
| `exit_mx_at` | 8 | 0 verbatim, **5 narrowed** | 3 | no byte proof / no node 7 variant-failures, body differs 5 (per-variant tally across the 8 broadcasts) |
| `exit_mx_set` | 39 | 20 | 19 | no byte proof / no node 13, body differs 6 |
| `indirect_dispatch` | 124 | **20** (200 of 1,726 authorised targets) | 104 | dispatcher body differs 76; site is in WRAM 13; a target is not a resolved t6 node 11; site bytes differ 4 |
| `ram_routine` | 121 (present in `repo_inputs`; the `vanilla_cfg` analysis copy already had them stripped — §4) | **0** | 121 | §4 |
| **total** | **6,063 + 121 probed** | **1,179 fact lines** | **5,005** | |

The control rung t8u carries all 6,050 non-WRAM lines with the gates off and reaches
7,116 nodes — 225 more than t8 — while flipping **253 nodes that t6 had as
`aot_eligible` back to `lle_only`** and losing 29 node keys outright. That is the
cost side of the trade stated as a measurement: unproven widths move the analysis in
both directions, which is exactly why they are not carried.

## 4. `ram_routine` does not transfer, and this build refuses the lines

Two independent reasons, the first re-measured here (`logs/t8_ramroutine_probe.log`):
t6's cfg set plus the 121 `ram_routine` lines from
`repo_inputs/port/recomp/bank7e.cfg`, same analyzer binary, same flags:

```
$ timeout 600 python3 external/snesrecomp/tools/v2_analyze.py --rom romhack-1.7.sfc \
    --cfg-dir <work>/t8rr --manifest <work>/t8rr/manifest.json --all-cfg-roots
exit=1
RuntimeError: native analyzer exited 101: thread 'main' (252954) panicked at src/bin/analyze.rs:2019:6:
load cfgs: "ram_routine 7E765D: appended blob at ROM offset 0x400000 is outside the cart mapping's ROM window"
```

`WORKLOG.md` §2 recorded the same abort on `7E72D5` for the vanilla control; this run
reproduces it on the hack with a different first offending line. Not fought.

Second, independent of the abort: those entries are runtime WRAM snapshots at
`$7E:xxxx`. No ROM byte test can show the hack produces the same bytes there, so
they would fail the byte gate anyway. Consequence worth naming: 40 of the 1,726
`indirect_dispatch` targets point into WRAM, which is why 13 tables fall at I4.

## 5. Evidence integrity — and the two defects the checker caught

`tools/t8spot.py` is deliberately not a re-run of `tools/t8abi.py`: it reads the
carried lines out of `recomp_t8/*.cfg` together with the evidence comment above
each one, then recomputes entry bytes, union envelopes, 16-byte site windows and the
derived-width lookups (both `exit_modes` and `exit_mode_sets`) from the ROM images
and the two manifests, and checks that the comment's own tier claim is what the
evidence supports.

```
$ python3 tools/t8spot.py ; echo $?
recomp_t8/ carries 1179 ABI lines: {'exit_mx_set': 20, 'exit_mx_variant': 1139, 'indirect_dispatch': 20}
re-checked 1159 (address, entry width) exit claims and 200 dispatch targets, independently of tools/t8abi.py
tier support across the carried exit facts: {'T1': 792, 'T2': 165, 'T4': 202, 'dispatch': 20}
contradictions against the ROM bytes or either analysis: 0
0
```

Written against the first draft of the cfg, it caught two real defects, both since
fixed and both of the kind that silently poison a cfg:

1. every T4 line was labelled "byte-identical in both images" although its body
   demonstrably differs — a false claim above 202 lines. The comment now states
   `DIFFERS from vanilla (first differing byte at +NB), so this is not a byte
   transfer`;
2. the tier test consulted `exit_modes` only, so 5 `exit_mx_set` facts that vanilla
   derives as a *set* were understated as T3 — and, as it turns out, no carried fact
   is left in T3 at all.

Sample of the verbatim byte evidence it prints (`logs/t8_spotproof.txt`) — a T1 fact,
then a T4 fact in the open:

```
  exit_mx_variant c0102b 1 0 1 0
    vanilla @ 0x00102b: [bytes removed]
    hack    @ 0x00102b: [bytes removed]
    envelope $102b-1052 = 43 B identical in both images: True
    vanilla derives [(1, 0)]  hack t6 derives [(1, 0)]  hack t6 node: aot_eligible, 13 insns

  exit_mx_variant c30018 1 0 1 0
    vanilla @ 0x030018: [bytes removed]
    hack    @ 0x030018: [bytes removed]
    envelope $0018-d630 = 54812 B identical in both images: False
    vanilla derives [(1, 0)]  hack t6 derives [(1, 0)]  hack t6 node: aot_eligible, 11 insns
```

The second is edited at the entry (`4c 7f d5` → `4c 15 d6`, a repointed absolute
jump), so no transfer is claimed; it is carried because the hack's own t6 run
derives M1X0 from the hack's bytes.

## 6. Generated program and link closure

```
$ python3 external/snesrecomp/tools/v2_emit.py --rom romhack-1.7.sfc \
    --cfg-dir analysis1/recomp_t8 --out-dir analysis1/emit_t8 \
    --cfg-roots --instruction-blocks --region-paced --aot-resume --no-link-closure-check
analysis: 5441 roots -> 6891 exact variants, 16834 edges
analysis: 6341 AOT-eligible, 550 LLE-only
v2_emit: 5441 roots, 6341 exact AOT variants, 550 LLE variants
v2_emit: 41 bank(s) emitted, 0 reused in 48.11s
v2_emit: atomically published <tree>/romhack-exp/analysis1/emit_t8

$ python3 external/snesrecomp/tools/check_link_closure.py analysis1/emit_t8
<tree>/romhack-exp/analysis1/emit_t8: 226 TU(s), 6341 variant definition(s), 6341 called, 0 dangling
```

**0 dangling.** The emitter's own analysis agrees with the measured rung manifest
exactly (6,891 / 6,341 / 550), the same cross-check t6 and t7 passed
(224 TU / 5,364 definitions and 234 TU / 7,451, both 0 dangling).

## 7. The six t6 node keys that no longer exist, and what caused them

t8 loses 6 node keys that t6 had — 3 addresses × 2 alias banks:
`C10286:M1X1`, `C102B2:M1X1`, `C102CA:M1X1` and their `$41` aliases. This is the
only place where t8 is smaller than t6, so it is traced to a single line:

* All six were `lle_only` in t6 (never AOT-compiled); the same three addresses
  remain nodes in t8 at **M1X0**, `aot_eligible`, with the calls between them intact
  (`C10257 → 0xC10286`, `C10286 → 0xC102B2` ×2, `C102CA → 0xC10286`).
* Neither rung roots them at M1X1: the root sets are set-equal, and in t6 **no node
  outside that trio demands it at M1X1** — the three only demanded each other, which
  is the signature of a speculated width, not of a reachability the hack has since
  lost.
* Ablation, not inference, assigns the cause. Dropping the 3 exit facts that name
  those callees changes nothing (6,891 nodes, same keys). Dropping exactly one
  carried dispatch table — `indirect_dispatch 450f 28 ptrtail …` in `bankc1.cfg` —
  returns all six keys and gives 6,815 nodes, which is t8e's number:
  `manifests/t8_ablate_no_c1450f.json`, `logs/t8_ablate_no_c1450f.log`
  (`analysis: 5441 roots -> 6815 exact variants`), and
  `manifests/t8_ablate_c102xx_exitfacts.json` for the null result.
* So that table both adds 76 nodes and removes 6 speculated ones: with the
  dispatcher's successor set authorised, the analyzer stops forking an M1X1 entry
  into those handlers.

**The risk this names, stated plainly:** if the hack really does reach one of those
three handlers at M1X1 through `$C1:450f`, t8 now models the path at M1X0 and the
AOT code would behave differently from the interpreter. This is the first thing the
co-sim gate should exercise, and the single line to strike to A/B it is the one
above.

## 8. Honest limits

* **Bytes are not behaviour.** No co-sim, no replay ran here: byte identity and the
  analyzer's own derivation prove the *static* claim. A t8 build must still pass the
  co-sim gate before any of this means the game is right.
* **A dispatch table is a candidate list, not a completeness proof.** The gate shows
  every vanilla candidate is still the same compiled code at the same address; it
  cannot show the hack added no *new* runtime pointer value. Exposure is limited —
  20 of 124 tables — but real, and §7 is one observed consequence of carrying a table.
* **T4 carries facts about bytes that differ.** They are proofs about the hack, from
  the hack's run — but if the t6 derivation is wrong, the carried line is wrong.
  T1+T2 (957 lines) are the byte-anchored subset; `abi_facts.tsv` filters on `tier`.
* **Most of the class still does not transfer**: 4,758 of 5,892 exit facts and 104 of
  124 tables are unproven, and 121 WRAM routines cannot be carried at all in this
  build. `$C3` remains the hole `WORKLOG.md` §6 described.
* Node counts inherit the analyzer's ×4 alias expansion exactly as every other rung
  here, so rung-to-rung comparison is valid and comparing nodes with seed counts is
  not.
* t8's cfg is additive and auditable: `grep -h '^func ' recomp_t8/*.cfg | sort` is
  **identical** to the same command over `recomp_t6/` (2,172 lines), and
  `grep -c '^ram_routine' recomp_t8/*.cfg` is 0 in every file.

## 9. Files added by this package

| file | contents |
|---|---|
| `WORKLOG_T8.md` | this record |
| **`recomp_t8/`** | **the new rung**: t6's 2,172 `func` lines verbatim + 1,179 carried ABI lines, evidence comment above every one, in 7 bank cfgs |
| `recomp_t8e/`, `recomp_t8i/` | the two classes measured separately, for attribution |
| `recomp_t8u/` | control: every vanilla ABI line, gates off — not a recommended surface |
| `abi_facts.tsv` | 6,063 rows, one per vanilla ABI directive line: verdict, tier, drop reason, envelope, byte identity, both derivations, source line |
| `recomp_t8.classes.tsv`, `recomp_t8e/`, `recomp_t8i/` | carried fact lines per class |
| `manifests/t8e.json` … `t8u.json` | the measured programs, same manifest contract as t0…t7 |
| `manifests/t8_ablate_no_c1450f.json`, `manifests/t8_ablate_c102xx_exitfacts.json` | the two §7 ablations |
| `summary_t8.tsv` | §1 + the demand mix, machine-readable |
| `emit_t8/` | the generated C tree, 226 TU, 0 dangling |
| `logs/t8_apply.log`, `t8_measure.log`, `t8_spotproof.txt`, `t8_ramroutine_probe.log`, `t8_ablate_no_c1450f.log`, `emit_t8.log`, `link_closure_t8.txt` | stdout/stderr of every step, including the `ram_routine` abort |
| `tools/t8abi.py` | the gates, the rung writer, the carried/dropped tally |
| `tools/t8spot.py` | the independent re-check (exit code 0 = no contradiction) |
| `tools/run_t8.sh`, `tools/run_t8_all.sh` | measurement with the t0…t7 flags; the whole package in one command |

Reproduce from scratch:

```bash
bash <tree>/romhack-exp/analysis1/tools/run_t8_all.sh   # ~95 s
```

## 10. Next

1. Co-sim a t8 build against the interpreter, exercising `$C1:450f` first (§7) —
   these numbers are static until that runs.
2. `terminal_jsr` / `noreturn_jsr` / `inline_dispatch_loops` appear **0 times** in the
   vanilla cfg set, so the 363 remaining `unresolved_indirect` demands need
   derivation on the hack, the way the 20 carried tables were justified here.
3. The 4,758 unproven exit facts sit mostly on callees the hack has not rooted yet
   (2,209 with no node in either analysis). The `$C3` re-derivation
   (`WORKLOG.md` §11.2) is what unlocks them; more transfer will not.
4. 13 dispatch tables are blocked purely by WRAM handlers; if a future analyzer build
   takes `ram_routine` outside the ROM window, the byte-free part of that class
   becomes addressable and the 40 WRAM targets stop being an automatic veto.

---

## Appendix B — summary_t8.tsv

rung	abi_lines	nodes	roots	aot_eligible	lle_only	banks	exit_modes	demand_kinds
t6	0	6124	5441	5364	760	36	4976	direct_call=8184,direct_tail_call=1962,dynamic_dispatch=13,static_dispatch=127,suppressed_indirect_call=38,unresolved_indirect=417
t8e	1159	6815	5441	6283	532	37	6192	direct_call=11789,direct_tail_call=2477,dynamic_dispatch=15,static_dispatch=1097,suppressed_indirect_call=44,unresolved_indirect=419
t8i	20	6214	5441	5478	736	36	5094	direct_call=8346,direct_tail_call=2010,dynamic_dispatch=6,static_dispatch=1005,suppressed_indirect_call=20,unresolved_indirect=361
t8	1179	6891	5441	6341	550	37	6220	direct_call=11901,direct_tail_call=2523,dynamic_dispatch=8,static_dispatch=2013,suppressed_indirect_call=26,unresolved_indirect=363
t8u	6050	7116	5441	6581	535	37	20374	direct_call=12792,direct_tail_call=2796,dynamic_dispatch=1,static_dispatch=4702,suppressed_indirect_call=2,unresolved_indirect=19

---

## Appendix C — abi_facts.tsv (head)

class	cfg	site_line	verdict	tier	reason	callee_or_site	entry	asserted	mode	env	env_len	bytes_identical	hack_node	hack_derived	van_derived	count	targets	missing	dirty	src_line
exit_mx_at	bankc1.cfg	812	narrow	T2	M0X0:no_byte_proof_and_no_vanilla_node;M0X1:no_byte_proof_and_no_vanilla_node;M1X1:no_byte_proof_and_no_vanilla_node	$C1:369f	M1X0	M1X0		369f-36de	67	True	yes	-	M1X0					exit_mx_at c1369f 1 0
exit_mx_at	bankc1.cfg	813	drop		M0X0:no_byte_proof_and_no_vanilla_node;M0X1:no_byte_proof_and_no_vanilla_node;M1X0:body_differs_and_nothing_derives_it;M1X1:no_byte_proof_and_no_vanilla_node	$C1:36df	M0X0	M1X0					no	-	M1X0					exit_mx_at c136df 1 0
exit_mx_at	bankc2.cfg	439	narrow	T2	M0X0:no_byte_proof_and_no_vanilla_node;M0X1:no_byte_proof_and_no_vanilla_node;M1X1:no_byte_proof_and_no_vanilla_node	$C2:6800	M1X0	M1X0		6800-6816	26	True	yes	-	M1X0					exit_mx_at c26800 1 0
exit_mx_at	bankc2.cfg	440	narrow	T2	M0X0:no_byte_proof_and_no_vanilla_node;M0X1:no_byte_proof_and_no_vanilla_node;M1X1:no_byte_proof_and_no_vanilla_node	$C2:6803	M1X0	M1X0		6803-680f	16	True	yes	-	M1X0					exit_mx_at c26803 1 0
exit_mx_at	bankc2.cfg	441	narrow	T2	M0X0:no_byte_proof_and_no_vanilla_node;M0X1:no_byte_proof_and_no_vanilla_node;M1X1:no_byte_proof_and_no_vanilla_node	$C2:6806	M1X0	M1X0		6806-681d	27	True	yes	-	M1X0					exit_mx_at c26806 1 0
exit_mx_at	bankc2.cfg	442	narrow	T2	M0X0:no_byte_proof_and_no_vanilla_node;M0X1:no_byte_proof_and_no_vanilla_node;M1X1:no_byte_proof_and_no_vanilla_node	$C2:6809	M1X0	M1X0		6809-6824	31	True	yes	-	M1X0					exit_mx_at c26809 1 0
exit_mx_at	bankc3.cfg	1070	drop		M0X0:no_byte_proof_and_no_vanilla_node;M0X1:no_byte_proof_and_no_vanilla_node;M1X0:body_differs_and_nothing_derives_it;M1X1:body_differs_and_nothing_derives_it	$C3:0000	M0X0	M1X0					no	-	M1X0					exit_mx_at c30000 1 0
exit_mx_at	bankee.cfg	114	drop		M0X0:no_byte_proof_and_no_vanilla_node;M0X1:no_byte_proof_and_no_vanilla_node;M1X0:body_differs_and_nothing_derives_it;M1X1:body_differs_and_nothing_derives_it	$EE:0012	M0X0	M1X0					no	-	M1X0					exit_mx_at ee0012 1 0
exit_mx_set	bankc1.cfg	2341	drop		M1X0:body_differs_and_nothing_derives_it	$C1:c48b	M1X0	M0X0,M1X0		c435-c64f	542	False	no	-	M0X0,M1X0					exit_mx_set c1c48b M1X0 M0X0,M1X0
exit_mx_set	bankc1.cfg	2342	drop		M1X0:body_differs_and_nothing_derives_it	$C1:c496	M1X0	M0X0,M1X0		c435-c64f	542	False	no	-	M0X0,M1X0					exit_mx_set c1c496 M1X0 M0X0,M1X0
exit_mx_set	bankc2.cfg	2138	drop		M0X0:no_byte_proof_and_no_vanilla_node	$C2:1aaf	M0X0	M0X1,M1X0,M1X1					no	-	M0X1,M1X0,M1X1					exit_mx_set c21aaf M0X0 M0X1,M1X0,M1X1
exit_mx_set	bankc2.cfg	2139	drop		M0X1:no_byte_proof_and_no_vanilla_node	$C2:1aaf	M0X1	M0X1,M1X0,M1X1					no	-	M0X1,M1X0,M1X1					exit_mx_set c21aaf M0X1 M0X1,M1X0,M1X1
exit_mx_set	bankc2.cfg	2140	carry	T2		$C2:1aaf	M1X0	M0X1,M1X0,M1X1		1a7b-1b44	205	True	yes	-	M0X1,M1X0,M1X1					exit_mx_set c21aaf M1X0 M0X1,M1X0,M1X1
exit_mx_set	bankc2.cfg	2141	carry	T2		$C2:1aaf	M1X1	M0X1,M1X0,M1X1		1a7b-1b44	205	True	yes	-	M0X1,M1X0,M1X1					exit_mx_set c21aaf M1X1 M0X1,M1X0,M1X1
exit_mx_set	bankc2.cfg	2142	carry	T2		$C2:1bb7	M1X1	M0X1,M1X1		1bb7-1bc7	20	True	yes	-	M0X1,M1X1					exit_mx_set c21bb7 M1X1 M0X1,M1X1
exit_mx_set	bankc2.cfg	2143	carry	T2		$C2:1bc8	M1X1	M0X1,M1X1		1bc8-1bd6	18	True	yes	-	M0X1,M1X1					exit_mx_set c21bc8 M1X1 M0X1,M1X1
exit_mx_set	bankc2.cfg	2144	carry	T2		$C2:1bd7	M1X1	M0X1,M1X1		1bd7-1c25	82	True	yes	-	M0X1,M1X1					exit_mx_set c21bd7 M1X1 M0X1,M1X1
exit_mx_set	bankc2.cfg	2145	drop		M1X0:no_byte_proof_and_no_vanilla_node	$C2:1c3b	M1X0	M0X0,M1X0					no	-	M0X0,M1X0					exit_mx_set c21c3b M1X0 M0X0,M1X0
exit_mx_set	bankc2.cfg	2146	carry	T1		$C2:1c3b	M1X1	M0X1,M1X1		1c3b-1c5d	38	True	yes	M0X1,M1X1	M0X1,M1X1					exit_mx_set c21c3b M1X1 M0X1,M1X1
exit_mx_set	bankc2.cfg	2147	drop		M1X0:no_byte_proof_and_no_vanilla_node	$C2:1c5e	M1X0	M0X0,M1X0					no	-	M0X0,M1X0					exit_mx_set c21c5e M1X0 M0X0,M1X0
exit_mx_set	bankc2.cfg	2148	carry	T1		$C2:1c5e	M1X1	M0X1,M1X1		1c55-1c6f	30	True	yes	M0X1,M1X1	M0X1,M1X1					exit_mx_set c21c5e M1X1 M0X1,M1X1
exit_mx_set	bankc2.cfg	2149	carry	T4		$C2:3a3c	M1X1	M0X1,M1X1		3a3c-3b28	240	False	yes	M0X1,M1X1	M0X1,M1X1					exit_mx_set c23a3c M1X1 M0X1,M1X1
exit_mx_set	bankc2.cfg	2150	carry	T4		$C2:3ac5	M1X1	M0X1,M1X1		3ac5-3b28	103	False	yes	M0X1	M0X1,M1X1					exit_mx_set c23ac5 M1X1 M0X1,M1X1
exit_mx_set	bankc2.cfg	2151	carry	T4		$C2:3b29	M1X1	M0X1,M1X1		3b1b-3b69	82	False	yes	M0X1,M1X1	M0X1,M1X1					exit_mx_set c23b29 M1X1 M0X1,M1X1
