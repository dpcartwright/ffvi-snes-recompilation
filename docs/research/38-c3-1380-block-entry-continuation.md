# 38 — `$C3:1380–$C3:13CF`: why 15.94 % of the interpreted work is interpreted

Numbered 38 (was 33; `33-directives-check-structural-gate.md` took the collision). 34/35 are
reserved, 36/37 are taken.

**This revision drops the mechanism claim of the first draft.** The first draft cited a
`build/authority-cfg-aot/bankc3.cfg` comment block at `:1050-1053`, an `entry_type` field, and a
`roots`-block claim — the lead checked all three against the tree and none of them exists.
Those citations are gone. What survives, and what I now claim, is in §1–§7; §8 states the honest
version of why the gap is unentered, and §9 is the next experiment.

**Verdict.** The block is an **entry-less region** — no root, no node, no `demands` reference,
for 38 of its 41 PCs. **Hypothesis 4, and it accounts for 18,770,724 of the block's 18,770,907
(99.999 %).** Hypotheses 1 and 2 are excluded at 0. Hypothesis 3 is excluded as a *failure*
(0): the resume path is what runs the block, and the only thing it can do is not resume, because
there is nothing to resume *to*.

## 0. Control first — what must not move

The `$C0:0566`/`$C0:0568` poll pair **must stay interpreted replay**, and the block must not be
lumped in with it.

| | poll pair | the `$C3` block |
|---|---|---|
| instructions | 11,839,773 (10.05 %) | 18,770,907 (15.94 %) |
| declared idle poll? | **yes** — `interp_bridge_set_idle_poll(0xC00566)` `port/src/game_rtl.c:191` | no |
| inside a tight loop? | **yes** — back edge `L_0568_M1X0` `port/src/gen/bankc0_part00_v2.c:21212` | no back edge |
| body emitted? | `WaitVblank_M1X0` `0x6b8b140` | no symbol in the gap |
| why interpreted | designed replay of two identical state-hash laps (`interp_bridge.c:281`, `bridge_in_idle_poll_lap`) | no entry at all (§1–§4) |

`game_rtl.c:191-197` declares six idle-poll PCs; `bridge_in_idle_poll_lap` is defined at
`interp_bridge.c:281` (confirmed by direct read; the first draft's line range `281-288` for the
body was over-narrow — the function ends at `:288`). Any mechanism that predicts the polls
should have run compiled is wrong, and the block is distinguished from them on three
properties only the block has: no poll declaration, no back edge, and no emitted body.

**Control result: zero movement, in both directions.** The `c3var` exit-facts run (fresh 20:49
manifest, 13,820 nodes) moved `c30000` zero nodes and added `exit_modes` entries nothing
consumes; `force_lle c30000/c30003/c30009/c3000f/c30012` stand as committed in
`port/recomp/bankc3.cfg`. The two `exit_mx_at` facts near the region are
`build/authority-cfg-aot/bankc3.cfg:1042` (commented out, "contradicted by the callee's code",
`prove_exit_widths.py`) and `:1049` (`exit_mx_at c30000 1 0`), and they are both **above**
line 1050 in the committed file — the capture-dispatch block starts at `:1050` — so neither
touches the block.

## 0a. Verified by the lead — the split that makes "0 of 41" exact

The lead re-verified against the same two files in one python pass — a single pass over
`build/cov-playthrough2/finalfantasyiii/finalfantasyiii_1796494344_p82950_s1.json` and
`port/src/gen/program_manifest.json`, not a third source.

| bucket | PCs | instructions | share | entry fact |
|---|---:|---:|---:|---|
| in the entry-less gap `0xC31387–0xC313C7` | 38 | 18,770,724 | 99.999 % | none owns it |
| inside `C31368`'s eligible extent (`≤ $C3:1386`) | 3 | 183 | 0.001 % | `C31368:M1X0` (root, emitted) |
| total | 41 | 18,770,907 | 100 % | |

**The range does contain a node entry.** `C313C8:M1X0`/`M1X1` — `aot_eligible`, extent
`0xC313C8–0xC31411`, and a `roots` entry (`pc24=0xC313C8, m=1, x=0`) — sits inside the stated
range, and the guest never executes that address: the highest interpreted row is `$C3:13C6`
(the `M0X0` run of it). So "there is no entry in the range" is false; "there is no entry
**that execution reaches**" is true. The fix has to name the gap, not dispute `C313C8`.

**`site_pc24` is populated on `discoveries[]` and absent from `costs[]` instruction rows — it is not a dead field.** It is `0x000000` on **all 6,595** `record_kind: instruction` rows here (and all 192,795 in the corpus captures), but **nonzero on all 313 playthrough and 6,730 corpus `discoveries[]` rows** (e.g. `0x7E5014`, `0x7E503F`, `0x7E5017`). Consequence, stated narrowly: no ordering, caller, or bridge-entry inference can be drawn from instruction cost rows, because that field carries no information there — which is why the burst-entry question is unanswerable from this artifact. It does **not** invalidate the tools that read it (`callgap_from_capture.py`, `dispatch_from_capture.py`, `corpus_prefilter.py` all consume `discoveries[]`, where the field is valid), and nobody should "fix" them.

## 0b. What the capture's transfer table says about the block — and it says nothing at all

`discoveries[]` rows are the host's record of **transfers**: `{site_pc24, target_pc24, entry_mx, emulation, site_kind, fallback_reason, observed/completed/yielded/pending/bail_hits, sequence, first_frame, last_frame}`. Two facts from it:

- **Zero discoveries touch `$C3:1380–$C313CF`** — no `site_kind`, no `fallback_reason`, nothing. The host never recorded a transfer *into* this block, which is consistent with the decode: its only in-edge is fall-through from `$1386`. There is no dispatch event for it to have logged.
- **This is not a `missing_exact_variant` case.** Across the captures, `fallback_reason` splits `missing_entry` 6,383 / `missing_exact_variant` 660 (145 distinct sites, **841,911 interpreted instructions = 0.715%** of all interpreted work at those site PCs, top: `$C000E5` 206,925, `$C31F01` 187,151, `$C018DD`/`$C018E0` 186,354 each — the `$C0:18xx` pair being the same neighbourhood as the pending `force_lle c018a3` question). **None of those 145 sites lies in this block.** So the remedy here is an entry, not `force_variant_at` — though the 0.715% class is a separate candidate lever worth its own sizing later.

Correction to an assumption the whole thread ran on: **`discoveries[]` rows do carry `first_frame`/`last_frame`.** Cost rows carry no time axis, but transfers do. So "the capture has no ordering information" is too broad; what is true is that ordering exists for recorded transfers and the block has none. Any future "who enters this code" question should be asked of `discoveries[]` first — and a **zero result there is itself the answer**, as it was here.

## 1. Comparison scope (explicit; this is the revision)

The first draft's list of top-level blocks was wrong: it named `schema_version`,
`analysis_epoch`, `entry_roots`, `edges`, `coverage_gaps`, `provenance`, and described
`demands` as top-level. The actual top-level blocks of
`port/src/gen/program_manifest.json` are:

`exit_mode_sets`, `exit_modes`, `format_version`, `nodes`, `roots`

— verified by listing `m.keys()` directly. `demands` is **nested inside each node** (a node's
`demands` field is a list of `{kind, resolution, site_pc24, target{m,pc24,x}}`), not a top-level
block. `roots` is a **list of 6,873 `{m, pc24, x}`** (sample: `{'m': 1, 'pc24': 32871, 'x': 0}`).

**What I compared:** `nodes` (keys, extents, dispositions, reasons, `instruction_count`,
`demands`) and `roots` (list membership by `pc24`). I checked **all** nodes' nested `demands`
for references to any block address, and I checked `roots` by integer `pc24` range — the point
the lead made about `exit_modes`, that a `nodes`-only diff silently misses a change that landed
elsewhere, is exactly why I checked the other two blocks that exist. **What I did not
compare:** `exit_mode_sets` and `exit_modes` contents — I recorded their key format and the
integer range of their keys (below), and I did not diff them before/after anything because I
ran nothing.

Sub-finding, reported rather than dropped: **`exit_modes` has 17,939 entries and zero of them
lie at or above `0xC30000`** (keys are `008067:M1X0`-style; my range test over them for the
`$C3` bank returned an empty set). So the block has no exit-width fact anywhere in the
manifest that could be read at all, and no `exit_modes` change of any kind could touch it —
which is consistent with, and independent of, the `c3var` result.

`entry_type` is **not** a field in this manifest. Node fields are exactly `demands, digest,
disposition, instruction_count, key, max_pc24, min_pc24, reasons` (verified). The first draft's
`entry_type: 0/1` claim is withdrawn; the `roots` list is what records dispatchability, and it
is what §3 uses.

## 2. The 41 PCs and the modes the game runs them in

`build/cov-playthrough2/finalfantasyiii/finalfantasyiii_1796494344_p82950_s1.json`
(`capture_id` …`p82950_s1`; 6,595 cost rows; 117,765,309 interpreted instructions total, which
reproduces `build/playthrough/pt3/stderr.log`: `interp-stats exit f=885173 ins=117765309
cyc=434478171 of 40299681072 (1.0781 % interpreted)`).

44 rows / 41 distinct PCs in the window. `entry_mx` is one of `M1X0`/`M0X0` per PC and never
both.

| mode | PCs | instructions | share |
|---|---:|---:|---:|
| `M1X0` | 19 | 11,491,687 | 61.22 % |
| `M0X0` | 22 | 7,279,220 | 38.78 % |

`processor` is `snes_cpu` and `emulation` is 0 for **all 44 rows** — native mode, and index
width is the only axis: `M1X0` and `M0X0` both occur, and `M1X1` never does. `entry_mx` here is
the live mode at execution (`interp_bridge.c:3578,3646`; `tier2_capture.c:322,348` emit one row
per `(pc,mx,emul,processor)` tuple), not the bridge entry's state.

Per-PC, the two modes alternate across one straight-line span: `$C3:1387/1388` 519,944 + 2;
`$C3:138A–138F` `M0X0` 519,946; `$C3:1391–139F` `M1X0` 519,946; `$C3:13A1/13A4/13AA/13AC`
`M1X0` 519,931; `$C3:13A6/13A8` `M0X0` 519,931; `$C3:13AE/13AF` `M1X0` 26,379; `$C3:13B1–13BE`
`M1X0` 519,946; `$C3:13C0–13C5` `M0X0` 519,946; `$C3:13C6` 519,944 + 2; `$C3:1381/1384/1386`
61 each. That is one span reached in two guest modes, not two routines.

## 3. No root, no node, and no `demands` reference for what is executed

`roots` is the dispatchable-address list, and the facts from it:

- **Exactly one root lies in `0xC31380–0xC313CF`: `pc24 = 0xC313C8, m = 1, x = 0`** — the
  `C313C8` entry the guest never reaches (§0a).
- **Zero roots lie in the gap `0xC313C7–0xC31387`** — i.e. zero of the 38 PCs that carry
  99.999 % of the block's work.

Covering `nodes` are *bounding boxes* over a larger region (`program_analysis.py:66-79`), not
bodies:

| node key | disposition | extent | `instruction_count` |
|---|---|---|---:|
| `C30003:M1X0` / `:M1X1` | aot_eligible | `$C3:0003–$C3:A53C` | 27 |
| `C30009:M1X0` / `:M1X1` | aot_eligible | `$C3:0009–$C3:A53C` | 15 |
| `C3000F:M1X0` | aot_eligible | `$C3:000F–$C3:151C` | 15 |
| `C3000F:M1X1` | **lle_only** | `$C3:000F–$C3:151C` | 10 |
| `C30012:M1X0` / `:M1X1` | aot_eligible | `$C3:0012–$C3:C575` | — |
| `C31338:M0X0` | aot_eligible | `$C3:1338–$C3:134C` | 12 |
| `C3134D:M1X0` | aot_eligible | `$C3:134D–$C3:1367` | 13 |
| `C31368:M1X0` / `:M1X1` | aot_eligible | `$C3:1368–$C3:1386` | 15 |
| `C313C8:M1X0` / `:M1X1` | aot_eligible | `$C3:13C8–$C3:1411` | 31 |

- **No node key exists at any `$C3:1380–$C3:13CF` address in any variant.** The nearest below is
  `C31368` (15 instructions, extent ends `$C3:1386`); the nearest above is `C313C8`.
- **No node's nested `demands` list references any block address** (all nodes checked). The
  only `$C3:13xx` address named anywhere in any node's `demands` is `0xC313C8`, reached by
  `direct_tail_call`/`aot_exact` (two of them flagged `declared_boundary`) from `C3000C:M1X0`
  — and `0xC313C8` is the address the guest never executes.
- The emitted C for the neighbourhood exists only on the two neighbours: `WaitVblank_C31368`
  (`0x6b8b140`) and `IncGameTime`/`C313C8` (`build/authority-cfg-aot/bankc3.cfg:110-111`
  `func WaitVblank_C31368 1368 entry_mx:1,0` / `func IncGameTime 13c8 entry_mx:1,0`). `nm` on
  `port/build-cosim/FinalFantasyIiiSNESRecomp` shows **no symbol anywhere in
  `$C3:1387–$C3:13C7`**. In the emitted C the only references into the block are in
  `WaitVblank_C31368`: `$C3:137F/1380` cycle accounting at `bankc3_part00_v2.c:95190,95572`,
  and `$C3:1384` at `:95220,95224,95226` (which is an unwind *record* target, not a body) —
  nothing emits the block itself.

So the analyzer does not fail to *compile* the block: it never gives it a root, never records
a node, and never names it in any `demands` edge.

## 4. The block's shape, and what the gap's own emission shows

In the emitted C, the only thing that reaches into the block is a **handback/unwind target**:
`interp_bridge_lle_yield_unwind(cpu, PB<<16 | 0x1384u)` and `| 0x1386u`, at
`bankc3_part00_v2.c:58597,58612` and `:95220,95602`. Those are the handback sites inside
`WaitVblank_C31368`, and they say: when the step budget is exhausted inside that function, the
host hands the *next* step to the interpreter with the resume address set to `$C3:1384`/
`$C3:1386`. That is the last emitted address before the block — the block has no body to
resume into.

The three 61-instruction rows at `$C3:1381/1384/1386` are the only interpreted instructions
in the block that any emitted code touches, and they are touched by the `BEQ` at `$C3:1386`
(inside `WaitVblank_C31368`) and by those unwind records. The 38 PCs / 18,770,724 in the gap are
touched by nothing in the emitted C.

The block also has **no back edge in the emitted C**: no `beq`/`bne`/`bra`/`jsr`/`jmp` in the
whole `$C3` emitted region targets a gap address, so the block cannot replay its own way out
the way the poll's `L_0568` does (`bankc0_part00_v2.c:21212`).

## 5. Why the host runs it interpreted, honestly stated

**What is verified** (all of the above): the guest is executing a 38-PC region that has no
root, no node, no `demands` reference, and no emitted body, and the one root in the stated
range is the address the guest never reaches. The interpreter executes it because the host has
no compiled body to hand it to and, for a handback resume to work, a target block would have to
exist — the unwind record's `return_pc` names `$C3:1384`, and the block has no body at that
address.

**What I am not claiming:** that I have identified the analyzer rule that declines to give the
gap a root. The first draft asserted a specific rule (a `RET`-with-no-frame comment in the
emitter's vocabulary) with a citation that does not exist in the tree, and I found nothing
equivalent after the lead's correction. **Downgraded statement: the gap is given no entry,
and the rule responsible is not yet identified.** The falsifiable version is §9's experiment —
if a declared `func` at the gap's own address produces a root and a node, then the block was
simply never declared, and the cause is declaration, not a rule that rejects it.

## 6. Where the other hypotheses stand

| hypothesis | accounts for | why |
|---|---:|---|
| 1 variant mismatch | **0** | covering `aot_eligible` nodes exist in both `M1X0` and `M1X1` (`C30003`, `C30009`, `C31368`, `C313C8`); the guest's modes are `M1X0`/`M0X0`, so an `M1X1`-only gap cannot bite |
| 2 the `C3000F:M1X1` pin | **0** | `lle_only` on `truncated_call_continuation` + `unproven_call_at_C31506_to_C319D1_m1x1`, a prover issue ~470 bytes away; not the node the block falls under, and the `c3var` run moved `c30000` zero nodes |
| 3 dispatch/resume failure | 0 as a failure | the resume path is what runs the block, and it can only decline — there is no body at the `return_pc` the handback names. Not a dispatch bug |
| **4 entry-less region** | **18,770,724** | §3; the 3 remaining PCs / 183 ins are inside `C31368`'s own extent and are that function's own tail, not a second cause |

## 7. Falsifier

- **Any root record at an executed block address** (a `roots` entry at `0xC31387`–`0xC313C7`,
  or a node key at any of the 41 PCs) refutes §3 and moves the cause to the dispatcher.
- **A `func` declaration or `symbol` directive in any `port/recomp` or
  `build/authority-cfg-aot` cfg landing on an executed block address** refutes §3.
- **If `nm` ever shows a symbol in `$C3:1387–$C3:13C7`**, or the resume log shows a compiled
  body entered at a gap address, §4/§5 are wrong.
- **If the mechanism ever predicts the `$C0:0566/$C0:0568` polls should have run compiled, the
  whole doc is void** — see §0.

## 8. Cost of the fix, and the cheaper one

The first draft proposed an emitter rule. The lead's check found something cheaper, and it
is config-level. `external/snesrecomp/recompiler-rs/src/cfg.rs:785` handles `if head == "func"`
— the cfg format has a **`func` directive for declaring a function entry** (`func <name>
<hex_pc> [end:..] [exit_mx:M,X] …`, and the `entry_mx:1,0` usages at
`build/authority-cfg-aot/bankc3.cfg:110-111` are that directive) — and **no committed
`port/recomp/*.cfg` file currently uses it** (all `grep -c "^func "` → 0; the committed
`build/authority-cfg-aot/bankc3.cfg` has 1,035 `func` lines, the *generated* output, and none
of them is `c31387` — `grep` for `c31387` in any cfg returns nothing). If a `func` line at the
gap's own address makes the analyzer give it a root, a body is emitted, dispatch gets an entry
point, and the fix is **a directive plus regeneration — no Rust change, no fork change**.

**The experiment (staged, not run — and per the lead, not to be run until the doc is
confirmed clean):**

```
# private tree (not the fenced ones), one line in its port/recomp/bankc3.cfg:
func   c31387 1 0
# plus, per the width question below:
func   c31387 0 0
# then emit-only, ~10 min, no compile, no guest:
GEN_ONLY=1 PORT=<tree> TAG=c3gap TRIAL_DIRS=1
```

**Width question, with reasoning.** The mode split is **61.22 % `M1X0` / 38.78 % `M0X0`, and
22 of the 41 PCs run only in `M0X0` while 19 run only in `M1X0` — the gap is not single-mode
work, it is both modes, and both are material** (the 7.28 M `M0X0` instructions are 38.78 % of
the block, not a rounding). So:

- **`1 0` is required** — it is the majority mode and the mode of the 19 `M1X0`-only PCs
  (11,491,687 ins). One `func … 1 0` line makes the root `pc24=0xC31387, m=1, x=0`.
- **`0 0` is also required**, not optional: the 22 PCs that run only in `M0X0` carry
  7,279,220 ins (38.78 %). Declaring only `1 0` would leave 38.78 % of the block's instructions
  still without a root in the mode the guest actually uses — i.e. the same class of gap,
  smaller. The two 38.78 %/61.22 % figures are the justification, and both belong.
- **`M1X1`/`M0X1` are not to be declared** — no row in the block has `x == 1`, and
  `M1X1`-only coverage is exactly what hypothesis 1 already excluded; declaring it would add a
  node no one reaches, which is the `C313C8` situation repeated.

**Assert (manifest-level only):** `roots` now contains `pc24=0xC31387` with the declared
`m`/`x` (`+1` or `+2` roots — one per declared width); `nodes` gains `C31387:M1X0` (and
`C31387:M0X0`) with a disposition; the delta in top-level counts is `roots +2`, `nodes +2` per
width, and **everything else must not move** — that is the control. The `c30000` control (the
`c3var` run's "must not move" control) also must not move. Then, and only then, the real proof
is the corpus gate and a co-sim segment, which the lead schedules.

## 9. Open questions

- **Which rule, if any, actively declines the gap** vs. simply never being told about it — §5.
  The §8 experiment distinguishes them: if one `func` line produces a root and a node, no rule
  was fighting us, and the fix is declaration; if the directive is accepted but nothing roots,
  a rule is rejecting it and §5 is still open.
- **Whether the block has a name.** I do not have one, and I am not inventing one. Its
  structural signature: it sits between the vblank wait (`WaitVblank_C31368`) and
  `IncGameTime` (`C313C8`), runs 519,946 times each across 885,173 frames (≈0.59 per frame),
  and is reached in both index widths at adjacent addresses — the signature of a fixed
  per-frame span read out of an unentered region.
- **`README.md:98`** names the block "`$C3:1380–$C3:13CF` | 15.94 %", which the data confirms
  exactly. It should also carry the qualifier: **entry-less region, 38/41 PCs with no root, no
  node, no emitted body — not a missing compile and not a poll.** I did not edit the README:
  everything outside `docs/research/38-*.md` is read-only to me.

## 9b. What I ran and what I read

**I ran nothing** — no builds, no guest, no corpus, no co-sim; the co-sim (pid 352015) and the
fenced trees are untouched. Everything above is read-only: the capture JSON, the manifest,
`port/src/gen/program_manifest.json`, `build/authority-cfg-aot/bankc3.cfg`,
`port/recomp/bankc3.cfg`, `port/src/gen/bankc0_part00_v2.c`, `port/src/gen/bankc3_part00_v2.c`,
`port/src/game_rtl.c`, `external/snesrecomp/runner/src/snes/interp_bridge.c`,
`external/snesrecomp/recompiler-rs/src/cfg.rs`, `build/playthrough/pt3/stderr.log`, and `nm`
on `port/build-cosim/FinalFantasyIiiSNESRecomp`.

**Two corrections to the first draft, both recorded here because they are the record.** The
`entry_type` claim and the `build/authority-cfg-aot/bankc3.cfg:1050-1053` comment block were
wrong — the lead grepped them and they do not exist in the tree. I had both cited with
`file:line`. I had also described six manifest blocks that are not in the manifest. The
pattern (a specific-sounding citation, `file:line` shape, that survives a read of the file
because no one reads the file) is exactly the failure the lead named, and this revision
exists to keep it from becoming lore.

## 10. The entry-declaration experiment (`c3gap`) — provenance verdict and the channel it taught

**The transferable mechanism finding, stated once and cleanly:** `aot-trial.sh`
analyzes the **overlay**, and the overlay's declaration input is `symbols.toml`
(synthesized into the owned block by `sync_symbols`, `external/snesrecomp/tools/sync_symbols.py`)
plus what `ingest_disassembly_authority.py` writes itself — **not** the tree cfg's
hand-written tail. So a `func` line appended to a private tree cfg is invisible to the
analyzer, and **`+0 roots` in that configuration says nothing about the analyzer, the
address, or `force_variants`.** That is the fact with the most value in this section —
it explains a whole class of "my directive did nothing" reports, and it is worth more
than the experiment I was trying to run.

**Provenance verdict: all three of my runs are nulls, each for a different reason, and I
caught each one myself.** The three of them:

| run | tree | outcome | reason it is a null |
|---|---|---|---|
| 1 (`bg_381`) | `build/c3gap` | ran `analyze` (88 s), then `v2_emit` died mid-write (`No such file or directory: …/src/..gen.snesrecomp-staging-p55xxmn6.snesrecomp-staging-gg4fwfot/…`); **no manifest was produced** | the second run's `rm -rf` removed its tree while it was still staging; the **nested** staging path is the signature of two writers, not of a plain delete |
| 2 (`bg_390`) | `build/c3gap` (rebuilt by run 1's `rm`) | produced a manifest byte-identical to the committed one; `grep -c "gap_C31387"` in the overlay = **0** | the tree copy `ingest` read predates the `func` line; the line was in the tree tail, which the overlay never re-reads |
| 3 (`bg_401`) | `build/c3gap2` (single writer) | manifest byte-identical to the committed one; overlay byte-identical to the committed `build/authority-cfg-aot/bankc3.cfg` | same channel reason as run 2, now with a clean tree — so the null is clean, and it is still a null |

**The timeline, recorded as it actually happened, including the two times my causal story
was the reverse of the facts.** The first draft said my `rm -rf` killed the first run's
`v2_emit`. The second said the runs collided. Both are partly backwards. The real
sequence, by timestamps I read from the filesystem:

```
21:25:23  my second run's `rm -rf` + fresh tree (build/c3gap, the second time)
21:25:30  first run's `cp -r` writes the tree copy
21:25:34  first run's `ingest` writes its overlay
21:28:55  first run's `v2_emit` dies, mid-write, on the doubled staging path
```

The first run's overlay was written from a tree that had just been replaced, and the
first run died because of that. The second run (run 2, then run 3 in a fresh tree)
never saw the line at all, because the channel does not carry it.

**What assertion (a) earned:** `grep -c "gap_C31387" <overlay>` = 0 is the only thing in
this section that makes the +0 a null instead of a verdict. Without it, the report of
all three runs would have been the false sentence "declaring an entry at `$1387` does
not root it." **A `+0` that has not passed (a) is a pipeline-wiring fact, not a fact
about the analyzer.** That is the one sentence worth keeping from to<notes>.

**The `force_variants` / `or_insert_with` reasoning (kept from the earlier draft, still
correct, still the reason the experiment has the shape it has):**

`analyze.rs`, the block inside `for entry in &cfg.entries`:

```rust
let pc24 = (bank << 16) | (entry.start & 0xFFFF);
entries.entry(pc24).or_insert_with(|| entry.clone());
```

`entries` is keyed by `pc24`; the first `func` line for a given address wins, and the
second is silently discarded — even though both lines still run their `roots.insert`. So
a two-line version (one `func` per width) would have reported `roots +2` — the exact
number that looks like success — while only one entry governed semantics, with the
`M0X0` root analyzed under the first line's `exit_mx`. It would have been a false
positive dressed as the cleanest result of the <notes>. One line + `force_variants:0,0`
inserts the entry once and adds the second root from the directive designed for it.

**The remaining step, parked, not failed:** the next attempt puts the declaration in
`symbols.toml` (the file `sync_symbols` reads) so it reaches the overlay — **in a
private tree**, because `symbols.toml` is fenced read-only for worker runs and it is the
lead's to schedule. This run's tree `build/c3gap` and its overlay `build/authority-cfg-aot-c3gap`
and run 2's `build/c3gap2` / `build/authority-cfg-aot-c3gap2` are all **nulls** —
left in place for the next attempt's baseline, but they are not results, and nobody
should read `build/c3gap*/src/gen/program_manifest.json` as if it were data.

**The open question, stated plainly:** the `$C3:1380` question is still open. To<notes>
established that the block has no reachable entry in the committed tree, that both
widths are needed, that one `func` line + `force_variants` is the right shape, and that
the pipeline cannot be fed that declaration through the path we tried. The next attempt
goes through `symbols.toml`, and the lead — not a worker run — will schedule it against the
divergence being fixed first.

