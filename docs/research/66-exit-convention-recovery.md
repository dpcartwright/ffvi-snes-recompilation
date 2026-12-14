# 66 — Recovering exit conventions for a romhack whose callers and operands moved

Status: **design deliverable, 2026-12-12.** Part **measured** (every local claim cites a
`file:line` that I opened and read this session, or a command I ran this session on this
local build), part **quoted** (build-host rung results, cited to the worklog section), part
**inference** (tagged `[INFERENCE]`). No remote host was used: the build host was unreachable for
this package, so §4 is written for someone else to execute verbatim when it returns. Nothing
here was built, no co-sim ran, nothing is committed.

The question `docs/research/62` / `64c` leave open: entry recovery grew the hack's analysis
(t6 6,124 → t8 6,891 → t9 7,728 → t10 8,910 → t11 10,003 nodes) but the exit CONVENTIONS did
not follow. Of 2,178 exit facts dropped for the rewritten banks, t9 made 6 provable and t10
made 22, and carrying those 22 flipped 4 variants from `lle_only` to `aot_eligible`
(`t11work/WORKLOG_T10.md` §1, §8). Decoding more exposed more work, not less:
`unproven_callee_exit` went 590/7,728 = 7.6 % → 844/8,910 = 9.5 % (`WORKLOG_T10.md` §8) and
1,187 nodes / 1,462 occurrences on the t11 **pre-gate** rung (`t11work/WORKLOG_T11.md` §5, whose
reason-shape block is quoted from `logs/t11_run.log`; that worklog's post-gate `summary_t11.tsv`
row is still `TBD`, and it flags its own §1 10,003-node row the same way — "the rung with all 198
carried entries", the shape gate then removing 35).

**The answer, in one paragraph.** The convention is a fact about a *body*, not about an
address: it is the (M, X) flag state at the routine's own `RTS`/`RTL`/`RTI`. t8's transfer test
is **address-anchored** (same bytes at the same address), and the rewritten banks' content
moved by a handful of constant deltas, so the test fails exactly where the content survived.
The recovery method is therefore **body-anchored**: find the vanilla routine's proof body in
the hack's bytes, re-key the fact to the hack address, and let the repo's existing deterministic
prover (`tools/prove_exit_widths.py`) derive the widths by walking *those* bytes. Measured on
this build against the two ROM images already in `vanilla/`: of the 1,338 distinct callee
addresses named by the committed `$C3`/`$EE` exit facts, **227** have a proof body that ends on
an architectural return and occurs **exactly once** in the hack image; the prover, handed an
authority whose rows sit at those hack addresses, proves **448 `exit_mx_variant` lines across
211 callees** — against the 22 that five rounds of address-anchored work recovered. The same
prover, run on the vanilla side as a holdout, agrees with the committed cfg on **527 of 527**
checkable lines with **0 disagreements**. §1 is what the fact is; §2 why transfer fails; §3 the
methods; §4 the first experiment; §5 the unknowns.

---

## 1. What the exit convention is, in the source

### 1.1 The fact, and its three spellings

A convention fact is a mapping keyed by **callee address plus the entry width pair** to the
width pair(s) the callee presents at its architectural return:

- `(pc24, entry_m, entry_x) → (exit_m, exit_x)` — single-valued.
- `(pc24, entry_m, entry_x) → {(exit_m, exit_x), …}` — a set, for a callee that returns in more
  than one width.

A variant key is `(pc24, m, x)` everywhere in the pipeline
(`external/snesrecomp/recompiler/v2/program_analysis.py:43-56`), `m`/`x` being the 65816 emulated
M (accumulator/memory width) and X (index width) flag bits.

Three cfg directives declare it (`external/snesrecomp/recompiler-rs/src/cfg.rs:119-127`):

| directive | parsed at | ingested at | meaning |
|---|---|---|---|
| `exit_mx_at <addr24> <m> <x>` | `cfg.rs:926-938` | `analyze.rs:450-462` | one exit width, **broadcast to all four entry variants** (the loop is `for m in 0..=1 { for x in 0..=1`) |
| `exit_mx_variant <addr24> <em> <ex> <xm> <xx>` | `cfg.rs:940-973` | `analyze.rs:463-471` | one exit width for one entry variant; conflicts are a hard error (`cfg.rs:963-968`) |
| `exit_mx_set <addr24> <entryMmXn> <exits,…>` | `cfg.rs:976-1020` | `analyze.rs:472-486` | several exit widths for one entry variant; deliberately kept in a **separate** map — "a set is not a stronger version of an exact fact — it is a different one" (`analyze.rs:472-476`) |

Declared facts land in `declared_exit_modes` / `declared_exit_sets`
(`analyze.rs:134`, `analyze.rs:302`, `analyze.rs:605`), which seed the two working maps
`active_exact` / `active_sets` (`analyze.rs:1365-1366`) and outrank anything the analyzer infers
(`analyze.rs:1668`, `1704`, `1748`, `1813`). Committed surface today (measured): the 10 bank
cfgs in `port/recomp/` hold **5,892 `exit_mx_variant`, 39 `exit_mx_set`, 8 `exit_mx_at`, 124
`indirect_dispatch`, 121 `ram_routine`** — the same tally `docs/research/61` §4.4 quotes.

### 1.2 Where it is derived (no cfg line involved)

The analyzer derives the same fact from decoded code, in a fixed point:

- **What a return contributes**: the width state recorded on the return instruction itself —
  `local_modes.insert((ins.m_flag & 1, ins.x_flag & 1))` for `RTS`/`RTL`/`RTI`
  (`decoder.rs:2542-2546`), with a stack-delta analysis (`return_stack_delta_states`,
  `decoder.rs:2379`) deciding whether a return belongs to *this* frame at all
  (`return_site_is_partial_nlr` `decoder.rs:2484`, `has_unproven_nonlocal_return`
  `decoder.rs:2500`).
- **What it depends on**: direct tail calls, dispatch terminators and boundary exits become
  *dependencies* rather than local modes (`function_exit_mx_equation`, `decoder.rs:2530-2584`).
- **The exact meet**: `analyze_function_exit_mx` (`decoder.rs:2638`) meets the modes and returns
  `(None, None)` on ambiguity or any unproven dependency; the set form is
  `analyze_function_exit_mx_modes_with_sets` (`decoder.rs:2790`).
- **When it refuses** — this is the whole crux for the hack: `decoder.rs:2863-2870` returns
  `None` if the graph holds **any** `unresolved_indirects`, `suppressed_indirect_calls` or
  `unknown_callee_exit_sites`. A callee whose own body still contains one unknown callee exit
  yields no exit fact. So a fact is derivable only for a **rooted, closed** variant.
- **The rounds**: exact/set facts are published per round (`analyze.rs:1666-1687`), a
  self-recursive component is bootstrapped locally (`analyze.rs:1476-1530`), cross-component
  cycles are solved by Tarjan over the equation graph (`solve_exit_equation_sccs`,
  `analyze.rs:1095`, called `analyze.rs:1691-1717`), a fact that changes value between rounds
  becomes `unstable` and is withdrawn (`analyze.rs:1740`, `1764`), and a fact inferred from a
  graph that a later round truncates is retracted (`analyze.rs:1797-1830`).
- The manifest publishes both maps as `exit_modes` and `exit_mode_sets`
  (`analyze.rs:1940-1965`) — that is what the rung checkers (`tools/t8spot.py`, per
  `docs/research/62` §5) read as "the hack's own run derives this width".

A **third** producer exists and must not be rediscovered:
`external/snesrecomp/recompiler/v2/exit_mx_autoroute.py` (`detect_and_route`, `:155-190`) — an
iterative per-variant fixpoint that decodes every cfg `func` entry and records
`(target, entry_m, entry_x) → (exit_m, exit_x)` into `exit_mx_at_per_variant`, seeded first by the
hand-written `exit_mx_at` lines which it never overrides (`:161-164`), skipping ambiguous exits
never papered over (`:171-173` of the module docstring). It carries the project's hard-won
caution: the unrestricted 2026-05-03 fixpoint regressed `GraphicsDecompress` into an infinite loop
because intermediate widths polluted unreachable paths (`:16-21`), and the reason per-variant is
mandatory (`:50-56`: "a leaf with `REP #$20 ; RTS` always exits m=0 but preserves entry X"). It is
wired into the **legacy regen** (`tools/v2_regen.py:63-65`, called at `:1439`, `:1814`, `:2370`),
**not** into the native `v2_analyze` / `v2_emit` path the rung ladder and `enhanced-verify.sh`
use — grep finds no importer there. [INFERENCE] Which is why a hack rung sees no auto-detected
exit facts at all unless a cfg line declares them or the native rounds derive them.

### 1.3 Where it is read

`labeled_successors` (`decoder.rs:889` onward) handles the `JSR`/`JSL` fall-through:

1. exact fact for `(target, post_m, post_x)` → the continuation's widths are overwritten and
   `callee_exit_known = true` (`decoder.rs:917-932`);
2. else a **set** fact → the continuation **forks**, one successor per proven exit width
   (`decoder.rs:934-968`); a proven **empty** set is a terminal edge, not an unknown
   (`decoder.rs:949-954`);
3. else, with `stop_on_unknown_callee_exit` (`decoder.rs:971-978`) — the decoder records
   `(site, target, m, x)` into `unknown_callee_exit_sites` and returns **no successor**: the
   caller's decode stops there. The analysis loop sets that flag for the real run
   (`analyze.rs:1450`) and clears it only for the speculative probe pass that builds the
   equations (`analyze.rs:1629-1631`).

### 1.4 What `lle_only` means operationally

Reasons, then disposition (`analyze.rs:882-921`): `has_lle_indirect_edge` (:882),
`has_lle_suppressed_call_edge` (:885), `unproven_callee_exit` (:899) with one detail row per
site — `unproven_call_at_{site}_to_{target}_m{m}x{x}` (:900-904) — `unstable_exit_fact` (:907),
`truncated_call_continuation` (:909-911). The disposition rule is
`analyze.rs:913-921`: `lle_only` if `structural_poison` **or** `unproven_callee_exit` **or**
`unstable_exit_fact` **or** `truncated_call_continuation`, else `aot_eligible`. `has_truncated_call_continuation`
(`analyze.rs:663-684`) is true when a non-terminal `JSR`/`JSL` has **no** successor — i.e. the
stop of §1.3 step 3 also condemns the caller.

`lle_only` then costs a **body**: the emitter materialises variants only for `AOT_ELIGIBLE`
nodes (`recompiler/v2/program_emit.py:705-712`), and the dispatch row carries four fn pointers,
one per exact `(m,x)`, with `NULL = this exact architectural variant remains authoritative LLE`
(`program_emit.py:810-821`; `runner/src/cpu_state.h:579-592`). At runtime, an arrival at that
address with those live widths finds `has_body == 0` (`runner/src/snes/interp_bridge.c:4165`),
is **not** bounced into compiled code, keeps interpreting the ROM bytes, and is recorded as a
`TIER2_KIND_CALL_GAP` sighting (`interp_bridge.c:4439-4441`).

Two things follow, and both matter for §3:

- **A missing convention costs coverage, not correctness.** The interpreter is the authoritative
  floor (`docs/research/55-closing-the-interpreted-residual.md` §3 mechanism 5 names `lle_only`
  nodes — "`brk_at_*` desyncs and `unproven_callee_exit`; need an `exit_mx` fact"). The
  measured stakes: interpreted share is the project's headline metric (45.33 % corpus / 29.60 %
  playthrough at ship, 18.32 % / 3.25 % at `emit=all`, `docs/research/55` §1), and "inside a
  non-aot node only" is a named residual class (`docs/research/55` §2).
- **A WRONG convention costs the analysis in both directions.** The ungated control t8u carried
  all 6,050 non-WRAM lines with the byte gates off: +225 nodes but **253 t6 `aot_eligible` nodes
  flipped back to `lle_only`** and 29 node keys lost outright (`docs/research/62` §1/§3). The
  concrete failure shapes are recorded in the producers' own headers: a wrong broadcast made an
  AOT-resume split at hour-TAS frame 67,668 (`tools/infer_exit_widths.py:11-16`), and one
  mistyped exit width left a whole caller variant LLE-only via an authority conflict
  (`tools/prove_exit_widths.py:20-27`).

### 1.5 Where the hack's build gets its conventions **today** (measured, and it matters)

The one existing path that turns the hack into native code is
`tools/enhanced-verify.sh`: it copies the **whole vanilla directive set** into a scratch cfg tree
(`tools/enhanced-verify.sh:42`, `cp -r port/recomp build/auth-enh` — 2,867 `func` lines and the
5,892 `exit_mx_variant` / 39 `exit_mx_set` / 8 `exit_mx_at` lines counted in §1.1), comments out
the `ram_routine` lines that a 4 MiB image cannot carry (`:47`), ingests the hack's own dispatch
authority (`:53-56`), and emits (`:65-68`). In other words **the hack build asserts every vanilla
convention regardless of whether the callee moved or was rewritten** — precisely the "naive
transfer" `docs/research/61` §4 rejected on measurement (2,988 of 4,602 candidate entry addresses
have their entry bytes changed within the first 4). It works as a plumbing proof — the tree
compiles and the hack boots, 3,600 frames, exit 0, run-to-run deterministic, title framebuffer
hash equal to vanilla's (`docs/status/2026-12-06-way-forward.md:427-433`) — but an LLE-first
analysis built on unproven widths is not a coverage result, and t8u is the measured price of
ungating (§1.4). The rung ladder (t6…t11) is the evidence-gated replacement; **it is not wired
into that script.** Any method below should be judged against this state, not against zero.

### 1.6 What is NOT in the manifest

The dependency set that a derivation used (`function_exit_mx_equation`'s second return value,
`decoder.rs:2530`) is consumed by the SCC solver (`analyze.rs:1618-1627`, `1691`) and **never
published**: `NodeSummary::json` emits key, disposition, instruction counts, min/max pc, demands,
reasons, digest (`analyze.rs:90-106`), and the manifest's exit fields are only `exit_modes` /
`exit_mode_sets` (`analyze.rs:1962-1965`). [INFERENCE] That is why "is this transferred fact
still sound after its neighbours moved?" cannot be asked of the analyzer's output, and why §3's
methods derive the fact themselves instead of moving vanilla's.

---

## 2. Why transfer fails, and what a hack-native derivation has to establish

### 2.1 The three gates all key on the address

t8's carried facts (1,179 lines: 1,134 `exit_mx_variant`, 5 narrowed `exit_mx_at`, 20
`exit_mx_set`, 20 `indirect_dispatch`) passed one of two tests (`docs/research/62` §3, restated
in the checker's own docstring `t11work/tools/t10abi.py:9-19`):

- **J-A**: the two images read the same bytes over the union envelope **at that key** — i.e. at
  the *same address* — and vanilla derives the asserted width;
- **J-B**: the hack's own run derives the width **for a node at that address and entry width**.

Measured on this build (§6 has the command): of the **1,338** distinct callee addresses the
committed `$C3`/`$EE` exit facts name (1,822 lines over 1,218 addresses in `port/recomp/bankc3.cfg`,
403 over 120 in `port/recomp/bankee.cfg`), **all 1,338** have a vanilla-authority row at that
address, and only **24** have a row in the committed hack authority there — **1 in `$C3`**,
23 in `$EE`. The hack authority (`authority/snes_advance_v1.7.authority.json`, 41,533 rows) is
built by `tools/hack_authority.py:1-15` as a **same-address** byte-gated carry of the vanilla
rows, so a body that moved is by construction absent at the address its fact is keyed to.
`docs/research/64c` §1.3 measures the same phenomenon from the other side: in `$C3`, 41.4 % of
the bank's content survives in the hack but **0.2 % where vanilla put it**, and undoing a
15-segment piecewise shift makes 88.2 % of the modelled span vanilla again
(`t11work/WORKLOG_T9.md` §2).

So the honest statement of "the exit facts don't transfer" is narrower than it looks: **an
address-anchored byte test cannot see a body that moved, and a same-address authority cannot
feed a prover for one either.** It is not that the hack's conventions changed for that content.

Corroboration, from the entry side rather than the exit side: t10's relocated call sites show the
operand moving **independently** of the caller — 158 of 170 carried entries name an address
different from the vanilla target of the call that found them (`WORKLOG_T10.md` §2). An
address-keyed rule is the wrong key on both ends of the edge.

### 2.2 And the analyzer's own derivation needs more than a root

`t11work/WORKLOG_T10.md` §10 states the residual precisely: "2,156 of the 2,178 dropped exit
facts derive nothing … Closing those needs the hack's routines to be *entered* somewhere the
analyzer can prove an exit, which is a reachability problem in the callee". §1.2 above sharpens
what "entered somewhere" means: the callee variant must be **rooted** *and* **closed**
(`decoder.rs:2863-2870`) — one unknown callee exit, one unresolved indexed jump, one suppressed
dispatch inside the body, and no fact is published. Rooting more entries therefore cannot drain
the backlog: it adds new bodies that themselves contain unknowns, which is exactly the measured
direction of travel (t10: 590 → 844 nodes with `unproven_callee_exit`; t11: 1,187 nodes / 1,462
occurrences and `truncated_call_continuation` 960 → 1,493, `WORKLOG_T11.md` §1/§5, pre-gate rung).

### 2.3 What a derivation from the hack's own bytes must establish

Four separate things, and a method should say which one it buys:

1. **The callee's address in the hack.** The fact is keyed to an address; if the body moved, the
   key must move with it. (Evidence today: unique byte match — `docs/research/61` §5 classes
   E7/E8; or a call operand naming it — `WORKLOG_T10` §2; or a jump-table slot — `WORKLOG_T11` §2.)
2. **That the bytes at that address are the code the proof walks** — contiguous, instruction-grid
   correct, and terminated by a return that belongs to this frame. A ≥32 B unique match proves
   the grid for that length, nothing more.
3. **Closure.** Every nested callee reached from the body must itself be proven (or the walk must
   stop at a return before reaching it), and every dispatch terminator authorised. Otherwise the
   fact is a guess about a path.
4. **The entry widths the hack actually arrives with.** An `exit_mx_variant` line for an
   unreachable entry variant is inert (harmless: t8 carried 76 lines naming callees that are not
   nodes of the program at all, `docs/research/62` §3); a *missing* variant is what re-opens
   nothing. Note t10's own limit: for its operand-derived entries "entry widths are inherited
   from vanilla" (`WORKLOG_T10.md` §10) — the width half of the problem is not solved by naming
   an entry.

A fifth condition is methodological: whatever produces a line must be **checkable by something
that did not produce it**. Every rung so far honoured that (`tools/t8spot.py`,
`tools/t10spot.py` with its tamper self-test, `WORKLOG_T10.md` §7), and §3 states a falsifier for
each candidate before its payoff.

---

## 3. Candidate methods

Ranked by how cheaply each can be *falsified*, not by expected payoff.

### M1 — Body-anchored transfer: relocate the authority, then run the deterministic prover

**The idea.** Do not move vanilla's exit *fact*; move vanilla's **proof input**. Build a
hack-side disassembly authority whose rows sit at the **hack** addresses of relocated routine
bodies, then run the repo's existing deterministic prover, `tools/prove_exit_widths.py`, over it.
The prover walks a callee's own code per entry width, follows REP/SEP, tracks the stack so a
return at the wrong depth refuses the proof, and refuses everything it cannot settle
(`tools/prove_exit_widths.py:16-31`, refusal list `:25-29`, `insn_len_ok` `:86-94`,
`Prover.exit_widths` `:127`, `settle` `:107`, `main` `:352-360`). It needs no reachability, no
rooted node, and no caller observation — it is the only producer in the repo that "needs no
caller observation" (`tools/exitguard_diag.py:5-7`).

**Input** (all present locally, all already committed or in `vanilla/`):
`authority/ff3_us_v1.1.authority.json` (109,824 instruction rows, derived from a reassemblable
ca65 source: `provenance.source_commit`, `assembled_sha256` = the vanilla ROM digest);
`vanilla/ff3_us_v1.1.sfc`; `vanilla/ffvi_snes_advance_v1.7.sfc`; the committed exit facts in
`port/recomp/bank{c3,ee}.cfg`; `tools/prove_exit_widths.py`.

**Procedure** (implemented as the one-off `exit_probe_2026-12-12.py`, §6): for each callee, take
its **proof body** = contiguous vanilla-authority rows from the entry through the first
architectural return (cap 64 instructions / 512 B); search that exact byte string in the 4 MiB
hack; accept only a **unique** occurrence; synthesise an authority whose rows are the same
instruction bytes placed at `hack_entry + (row_pc − callee)`; run the prover on it.

**Evidence produced.** Measured this session (`time`: 0.98 s wall):

| class of callee body, 1,338 `$C3`/`$EE` exit-fact callees | count |
|---|---|
| identical in place, body ends on a return | 11 (+ 6 window-only) |
| **unique relocated body, ends on a return** | **227** (192 land in phys 03, 35 in phys 2e) |
| unique match but no return inside the cap (a window, weaker) | 23 |
| absent from the hack entirely | 608 (+ 196 window-only) |
| authority gap / body shorter than 16 B | 262 |
| ambiguous (≥ 2 occurrences) | 5 |

The 227 carry **471 committed fact lines**, have a median body of 36 B (min 16, max 161), land on
**13** distinct deltas whose heads are `+1` (76), `+95` (47), `+2` (35), `+150` (30), `+144` (19) —
the same geometry `docs/research/61` §7 measured independently from entry anchors (24 values,
+1 × 170, landing bank = source bank), and **223 of the 227 are self-contained**: no nested call
target outside the fact population, so the proof needs nothing else. Handed the synthesised
authority, the prover proves **448 `exit_mx_variant` lines across 211 of the 227 callees**
(52 prove all four entry variants, 81 two, 78 one, 16 none, 4 leave a partial variant);
79 of the 448 assert an actual width change. For comparison, address-anchored work recovered 6
(t9) and 22 (t10) lines from the same two banks.

**Falsification — three independent ways, one already run.**

1. **Holdout against ground truth (run, this session).** Run the same prover over the *vanilla*
   authority for the same 227 callees and compare its widths with the committed cfg lines:
   **agree 527, disagree 0, prover silent 6.** The engine is sound on this population before any
   relocation is involved. (Two disagreements with the committed tree would have been either a
   bad prover or a bad fact; either way the method dies here first.)
2. **Alignment negative control (run, this session).** Shift the synthesised authority by one
   byte: proven lines collapse **448 → 272** (+1) and **448 → 60** (−1); of the 142 keys both the
   honest and the +1 grid still prove, **16 report different widths**. A mis-anchored body is
   therefore detected most of the time — but not always, so the load-bearing evidence is the
   unique whole-body byte match, not the walk.
3. **Cross-method veto, before anything ships.** The hack's own analysis run derives widths for
   whatever it has rooted and closed (manifest `exit_modes` / `exit_mode_sets`,
   `analyze.rs:1962-1965`). t8's veto rule already implements the comparison — a derived width
   outside the asserted set, or a proven non-returning callee, drops the line
   (`t11work/tools/t10abi.py:14-19`). Any M1 line the hack's run contradicts is discarded, and
   any M1 line the hack's run *independently derives* is a second witness. Ultimate gate: the
   same ROM-agnostic differential co-sim (`docs/research/64d` §1a, `tools/cosim.sh`), which needs
   no new machinery for a hack ROM.

**Cost.** The probe is <1 s and read-only. One analyzer run per candidate rung
(`docs/research/62` §4 timed the same path), one emitter run (~54 s at t10,
`WORKLOG_T10.md` §6). The only new code is the ~200-line probe, which reuses the repo's prover
by import rather than re-implementing width logic.

**Honest limits.** (a) A unique byte match is not identity: `WORKLOG_T10.md` §10 makes the same
concession for call sites, and 5 candidates were rejected as ambiguous here. (b) The **entry**
width keying comes from vanilla's line, not from the hack — I relocate the callee, not the
caller, so an entry variant the hack never uses rides along (inert) and a variant the hack *newly*
uses may be missing (the t8 risk, `docs/research/62` §7's six lost `M1X1` keys, in mirror).
(c) The 608 absent bodies — the genuinely rewritten code — are untouched by this method; it
bounds the recoverable share of the hole at roughly a fifth of the 2,178 lines, not at all of it.
(d) Bodies without a return inside the cap (23 + 196) prove nothing here.

### M2 — Root-then-read, pointed at M1's addresses (an independent derivation, not a transfer)

**Idea.** Don't assert the convention; make the analyzer derive it. Take M1's 227 relocated
addresses, declare them as `func` entries at the hack address with `entry_mx` (the same
mechanism t10 used for call-named entries, `WORKLOG_T10.md` §3), re-run analysis, and read the
width back from `exit_modes` / `exit_mode_sets`. That is tier-T4 evidence by t8's own definition
("a proof about the hack, not a transfer", `docs/research/62` §3), and it is *not* circular with
M1: M1 proves from the authority grid, M2 proves from the analyzer's decode of the rooted graph.

**Input.** `bin/snesrecomp-analyze` (`a8e4f5f6…`) + `external/snesrecomp/tools/v2_analyze.py`
(`--rom/--cfg-dir/--manifest`, `tools/v2_analyze.py:242-244`, `SNESRECOMP_NATIVE_ANALYZER`
`:41`), the ROM, the rung cfg, M1's address list.

**Evidence.** Per address: a node exists, its disposition, and — only if the body came out
**closed** (`decoder.rs:2863-2870`) — the analyzer's own exit mode. Plus the disposition delta:
how many `lle_only → aot_eligible` flips and how many `unproven_call_at_*` reasons disappear.

**Falsification.** Agreement rate between M1's proven widths and M2's derived widths over the
intersection. Both must agree, or one is wrong about a body whose bytes are identical — and a
disagreement is diagnostic rather than ambiguous: it means either the anchor (M1) or the entry
width (M2) is wrong for that callee. The pattern to copy is `tools/t10spot.py`, which re-derives a
rung's claims from the ROM images and the analyses with *different* matcher parameters than the
builder used, and whose `--self-test` tampers four things and requires the checker to fail
(`WORKLOG_T10.md` §7) — a M1/M2 cross-check needs the same discipline, plus one planted wrong
width per bank. The known risk this method exposes and M1 alone cannot: rooting an address decodes
*more* of the body, so a newly-decoded unknown exit can flip the sign of the gain — measured at
t10/t11 (§0 above), so the rung must be measured, not assumed.

**Cost.** 1–3 analyzer runs (the harvest iterations t10 needed; `WORKLOG_T10.md` §4), no new tool
beyond a cfg writer.

### M3 — Caller-side continuation observation, recomputed on the hack's own continuations

**Idea.** The other classical witness: what the caller does **after** the call reveals the
callee's exit widths, because the assembler had to size the immediates in the continuation
correctly — `tools/infer_exit_widths.py:4-11` walks the straight line from `site + length` until
each of M and X is revealed by a sized immediate or overwritten by REP/SEP, asserts a flag only
if the callee can change it (`:13-16`), and refuses on conflicting callers (`:145-148`, quoted in
`docs/research/20` §2.1). For the hack the same observation must be made at the **hack's**
return site: for a relocated caller, read the continuation bytes out of the hack, decode them
with the port's canonical decoder `external/snesrecomp/recompiler/snes65816.py` — the same module
t11 used to derive instruction starts without hand-decoding (`WORKLOG_T11.md` §2) — and take the
widths from the instruction lengths.

**Input.** The hack run's manifest (decoded spans, per-node `entry_mx`, and the
`unproven_call_at_<site>_to_<target>_m<m>x<x` reason strings, `analyze.rs:900-904`), the hack
ROM, `snes65816.py`. No authority required — which is what makes it complementary to M1: M1 needs
the callee's grid, M3 needs only the caller's next few instructions.

**Evidence.** A width pair per callee backed by ≥1 observing caller, all agreeing, restricted to
flags the callee can change. Population: the 1,462 `unproven_call` occurrences on the t11 pre-gate rung name their
site and target, so each is a candidate observation — subject to the known weakness that in
vanilla this class was mostly `partial` for `$C3` because the c3 callees "return into `jsr` or
`rts`" (`docs/research/20` §2.1). Expect a thinner population than M1, over a *different* set of
callees.

**Falsification.** Leave-one-out against the carried tree: withhold each of t8's 1,179 carried
lines one at a time, re-derive with M3 from the hack's bytes, and score recovery + contradiction
rate against the value that was carried. A method that cannot reproduce the facts already
justified by other evidence is not credible on new ones — and unlike M1's holdout, this one
tests the method *on the hack image*, not on vanilla. Then the same analyzer veto as M1, then the
co-sim.

**Cost.** One script over artifacts that already exist; no rebuild per site (the caller's
continuation decode is already in the manifest). Falsifiable cheapest of all four in wall-clock
terms, but with a smaller expected payoff than M1 — its vanilla track record on `$C3` is 0 lines
accepted (`docs/research/20` §2 table).

### M4 — Dynamic witness: record the width transition the interpreter already sees

**Idea.** Stop proving, and observe. Whenever a routine actually returns, the machine state
*is* the convention. The runtime is already in that position twice: the interpreter executes the
`RTL`, and the AOT side decides whether to bounce on `has_body` for the live `(m,x)`
(`interp_bridge.c:4165`). A recorder that emits `(callee pc24, entry m/x) → (m/x at return)`
turns any hack run into a fact source, immune to relocation, editing, and self-modifying layout.

**Input today: none exists — say so precisely.** The tier-2 coverage record keys on
`(site_pc24, target_pc24, mx at entry)` plus hit counts and a frame window
(`interp_bridge.c:4775-4787`) — entry widths only, never exit. The interpreted-step rings carry
`{pc, op}` and `{pc, frame, sp, op}` (`interp_bridge.c:2171`, `:2200`) — no flag state. The
snesref oracle is invoked with a trace file (`tools/oracle.sh:15`,
`SNESREF_TRACE_FILE=$OUT/trace.jsonl`) but no snesref source is present at this tree's HEAD
(`ls tools/` has no `snesref/`; 64d §1b establishes snesref *is* the pinned snes9x,
`external.pins:117`), and the fork copy of its tool README describes that file as a **per-frame
WRAM changed-byte** trace, not an instruction trace
(`build/bisect/fork-028049fa/tools/snesref/README.md:35` — a bisect checkout, so cite it as the
fork's own words, not HEAD's). So this method needs a new recorder — roughly ten lines at the
bridge's return-unwind point, keyed `(callee pc24, entry m/x) → (m/x at RTL)`, journalled through
the tier-2 writer that already exists.

**Falsification.** The strongest there is: it is a witness of real executions, so any static
claim it contradicts is a static bug (or code that never runs, which is itself the answer). It
also cannot be faked by a coincidental byte match.

**Cost.** A runtime change (a shared-tree edit, so it needs its own review and its own
co-sim-neutral proof). The input story is **less blocked than it looks**: the hack already boots
and runs headless from generated code — 3,600 frames, exit 0, run-to-run deterministic, measured
2026-12-06 (`docs/status/2026-12-06-way-forward.md:427-433`) — through the path §1.5 describes, so
a first harvest needs no new input medium at all, only that the recorder exists. Reusing a
vanilla `.smv` movie is genuinely impossible — they replay only from their recorded reset state
(`from_reset` parsed at `tools/smv_to_input.py:29`, cited by `docs/research/64d` §0) — and the
save-corpus route carries the unverified save-layout risk (`docs/research/64c` §3.3 item 4).

### M5 — The fleet survey pass, under its existing guards (included so it is not re-litigated)

`tools/fleet/exit_pass.py` / `exit_variant_pass.py` already ask the framework's prover for exit widths and verify
replies against caller evidence plus `flags_changed` (`docs/research/20` §2.2, guard at
`tools/fleet/exit_pass.py:147-149` per `docs/research/22` §1). Its measured record on exactly
this class is bad: 0 accepted for `$C3` in the 15:06 run, and of 193 rejections **0** provably
total, **4** provably never (at 0 corpus instructions), 27 conditional, 162 unsettled — expected
corpus movement ~0.0000 % (`docs/research/22` §1). Falsification is built in (the guard), cost is
prompt volume. Verdict: keep the guard, do not spend another survey round on this lever; M1
supersedes it because M1's witness is a walk over bytes, not an assertion.

### Ranking

| method | new code | new runs needed | falsifier available now | measured/expected yield |
|---|---|---|---|---|
| **M3** | ~80 lines | 0 (reads manifests) | yes — leave-one-out on 1,179 carried lines | thin (vanilla: 0 accepted for `$C3`) |
| **M1** | probe exists, 0.98 s | 1 analyzer run | **already run twice** (527/0 holdout; 448 → 272/60 control) | **448 lines / 211 callees in `$C3`+`$EE`** |
| M2 | cfg writer only | 1–3 analyzer runs | cross-check vs M1, then co-sim | bounded by callee closure |
| M4 | runtime recorder + inputs | full hack run | strongest (execution witness) | unknown; blocked on inputs |

**Run order: M1 first** (its evidence already exists and its cheap falsifiers passed), **M3 as
the independent second witness on the same callees**, M2 as the payoff measurement, M4 as the
medium-term oracle the static claims must eventually survive.

---

## 4. The first experiment, verbatim (run this when the build host returns)

**Name: `t12-bodyxfer` — do the hack's decoded callers actually call the 227 relocated callees?**
One join decides whether M1's 448 lines can buy anything before a single rung is built.

Hypothesis (stated before running): the 448 lines are **inert** — the hack's decoded callers do
not have `unproven_call_at_…_to_<one of the 227 hack addresses>` reasons, because the callers were
also rewritten. Competing hypothesis: a meaningful share of the 1,462 `unproven_call` occurrences
measured on the t11 pre-gate rung name one of the 227, in which case carrying them reopens those
callers.

```bash
# ---- step 0, locally. Emits the candidate lines + the per-callee table.
# ---- (ROMs may be copied to the fleet — the owner's standing permission, 2026-12-12 — and both
# ---- images are already here, so step 0 needs no transfer to run.)
cd <local-work>/collab
python3 exit_probe_2026-12-12.py <local-repo> \
    --emit-cfg build/t12/exitx --emit-tsv build/t12/bodyxfer.tsv
# expect, verbatim: "proven exit_mx_variant lines: 448", population 227 callees
scp -r build/t12 <build-host>:<tree>/analysis1-t11/

# ---- step 1, on the build host. The join, against the t11 rung's own manifest (no rebuild).
Log into the build host   # then, as root, inside the build environment:
cd <tree>
A=<tree>/romhack-exp/analysis1-t11 ; mkdir -p $A/c3geom
ls $A/manifests $A/../analysis1/manifests 2>/dev/null   # confirm where t11.json landed
python3 - <<'PY'
import json, re, pathlib, collections
A = pathlib.Path('<tree>/romhack-exp/analysis1-t11')
# 1. M1's population: hack address -> set of entry (m,x) it carries a fact for
addr = collections.defaultdict(set)
for f in (A / 't12' / 'exitx').glob('exitx_bank*.cfg'):
    for l in f.read_text().splitlines():
        if l.startswith('exit_mx_variant'):
            _, a, em, ex, xm, xx = l.split()
            addr[int(a, 16)].add((int(em), int(ex)))
# 2. the hack run's own unknown-exit reasons, keyed by target.  Whichever rung manifest exists
#    (t11 is the current head per WORKLOG_T11; t10 is the fallback and still answers the question).
cands = [A / 'manifests' / 't11.json', A.parent / 'analysis1' / 'manifests' / 't11.json',
         A.parent / 'analysis1' / 'manifests' / 't10.json']
path = next((p for p in cands if p.exists()), None)
assert path is not None, f'no rung manifest in {[str(p) for p in cands]}'
print('manifest used:', path)
man = json.load(open(path))
R = re.compile(r'^unproven_call_at_([0-9A-F]{6})_to_([0-9A-F]{6})_m(\d)x(\d)$')
hit_sites, hit_nodes, by_kind = set(), set(), collections.Counter()
all_targets = collections.Counter()
for k, n in man['nodes'].items():
    for r in n['reasons']:
        m = R.match(r)
        if not m:
            continue
        site, tgt, mm, mx = m.group(1), int(m.group(2), 16), int(m.group(3)), int(m.group(4))
        all_targets[tgt] += 1
        if tgt in addr and (mm, mx) in addr[tgt]:
            hit_sites.add((site, tgt)); hit_nodes.add(k); by_kind['width_match'] += 1
        elif tgt in addr:
            hit_nodes.add(k); by_kind['address_match_width_mismatch'] += 1
print('M1 hack addresses:', len(addr), 'lines:', sum(len(v) for v in addr.values()))
print('unknown-exit reason rows naming any of them:', sum(by_kind.values()), dict(by_kind))
print('distinct (site,target) pairs:', len(hit_sites), 'nodes affected:', len(hit_nodes))
print('top t11 unknown-exit targets overall:', all_targets.most_common(5))
print('overlap of ALL t11 unknown targets with the M1 population:',
      len(set(all_targets) & set(addr)), 'of', len(set(all_targets)))
PY
```

**Pre-registered decision rule** (written before the run, so the number cannot be argued into
agreement afterwards):

- `≥ 25` reason rows naming an M1 address with a matching entry width → build the rung (step 2)
  and measure flips; the exit lever is live.
- `< 25` rows **and** `≥ 200` of the 1,462 pre-gate occurrences naming addresses **outside** M1
  population → the lever is address-keyed wrong in the other direction too: the hack's callers
  aim at code neither method recovers. Stop investing in conventions and go back to entries /
  dispatch (`WORKLOG_T11.md` §2's conclusion), keeping M1 only as a correctness review list.
- Anything in between → run step 2 anyway; it is cheap.

```bash
# ---- step 2, on the build host: the rung and the A/B (same path t8/t10 used, docs/research/62 §6).
# D is the rung tree; WORKLOG_T11's header puts t11 in analysis1-t11 with analysis1/ read-only,
# so pick whichever holds recomp_t11 (fall back to recomp_t10), and print where the manifests are.
D=<tree>/romhack-exp/analysis1-t11
[ -d $D/recomp_t11 ] || D=<tree>/romhack-exp/analysis1
M=$D/manifests ; [ -d $M ] || M=<tree>/romhack-exp/analysis1/manifests
echo "rung tree $D, manifests $M"
cp -a $D/recomp_t11 $D/recomp_t12
for f in $D/t12/exitx/exitx_bank*.cfg; do
  cat "$f" >> "$D/recomp_t12/bank$(basename "$f" | sed 's/exitx_bank//;s/\.cfg$//').cfg"
done
export SNESRECOMP_NATIVE_ANALYZER=<tree>/romhack-exp/bin/snesrecomp-analyze
timeout 900 python3 external/snesrecomp/tools/v2_analyze.py --rom romhack-1.7.sfc \
    --cfg-dir $D/recomp_t12 --manifest $M/t12.json --all-cfg-roots
python3 external/snesrecomp/tools/v2_emit.py --rom romhack-1.7.sfc --cfg-dir $D/recomp_t12 \
    --out-dir $D/emit_t12 --cfg-roots --instruction-blocks --region-paced --aot-resume \
    --no-link-closure-check
python3 external/snesrecomp/tools/check_link_closure.py $D/emit_t12
# node-set diff + reason tallies against the base rung: tools/t10struct.py <rung> <base>
# (WORKLOG_T10.md §11), and the same reason counters quoted in §8 of that worklog.
```

**Acceptance for step 2**, copied from the rung convention: the emitter's own counts must equal
the measured manifest (`docs/research/62` §6), link closure must report **0 dangling**, and the
A/B must be a **pure addition** — re-run with the appended block commented out and require the
flips to disappear (`WORKLOG_T10.md` §8's `t10a` ablation is the model). Report
`lle_only → aot_eligible` flips, `unproven_callee_exit` nodes before/after, and any node key that
**disappears** (t8 lost six that way, and that is the named co-sim risk,
`docs/research/62` §7). Only then is a co-sim of the t12 build worth its hours
(`docs/research/64c` §4.3 step 1).

**Do not skip the review gate.** These 448 lines are *not* committed evidence: they arrive from a
sub-agent-adjacent proof, and every one of them must be readable next to the byte comment that
states its proof (the `--emit-cfg` format does that; t8's per-line comment convention,
`docs/research/62` §3). Spot-proof a random 20 by re-reading the two ROM images, the way
`analysis1/tools/spotproof.py` does for the entry ladder (`docs/research/61` "Parent
verification"), before any of them enters a cfg.

---

## 5. Unknowns (explicit)

1. **Whether the hack's decoded callers point at the 227 addresses at all.** This is §4 step 1;
   nothing measured so far answers it, and it is the single number that decides whether M1 matters.
2. **The entry widths the hack arrives with** at those addresses. M1 keys the fact from vanilla's
   line; `WORKLOG_T10.md` §10 already concedes its operand-derived entries inherit vanilla widths. An unused
   variant is inert, a missing one buys nothing — the split is unmeasured.
3. **How many of the 227 relocated bodies are still *live* code** rather than dead copies the
   patch left behind. Byte uniqueness says "occurs once", not "is called".
4. **Whether a transferred fact contradicts the hack's own derivation anywhere.** t8's veto fired
   on 8 lines (`docs/research/62` §3); M1's veto rate over 448 lines is unmeasured because the
   hack manifest is on the build host.
5. **The 608 absent bodies.** Rewritten, not relocated. No method here reaches them; the unknown
   is whether they are hot. The corpus/playthrough cost join (`docs/research/19`,
   `docs/research/55` §2) would say so, on a hack build that does not exist yet.
6. **Whether the hack's save/replay evidence validates any of it.** `docs/research/64c` §3 is
   explicit that no hack build has been replayed and that save-layout compatibility is unverified.
7. **The interaction with dispatch tables.** `exit_mx_set` exists for width-polymorphic callees
   (39 committed lines) and the prover emits them (`tools/prove_exit_widths.py:57-60,398-400`),
   but my probe counted only the exact-variant lines; how many of the 227 really need a **set**
   because their returns disagree is unmeasured — the 4 callees it reported with a partial variant
   are the hint, not the answer.
8. **`ram_routine` conventions.** 121 vanilla lines, 0 carried, and the build aborts on them
   (`docs/research/62` §4). Untouched by every method here.
9. **Doc/tree drift, worth a separate correction:** `docs/research/20` §1 states the committed
   tree holds exactly **2** `$C3` exit facts. Today `port/recomp/bankc3.cfg` holds **1,822** exit
   lines. Doc 20 was measured 2026-12-05 and the facts landed later; the doc is now stale as a
   count, though its guard analysis still reads correctly. Also: `docs/research/62` §2's line
   numbers (`analyze.rs:1411`, `decoder.rs:965`, `decoder.rs:2589`) point at the **vendored
   ledger copy** (`external/snesrecomp/snesrecomp-ledger/…`, verified by grep), while the analyzer
   actually built and run is `recompiler-rs` (`tools/v2_analyze.py:46`) where the same mechanism is
   at `analyze.rs:1450` and `decoder.rs:917,930,971`. Use the latter.

---

## 6. What I ran, and what I read

Commands run locally (read-only over the repo; no ROM left it):

```
grep -n "stop_on_unknown_callee_exit\|exit_mx…" external/snesrecomp/recompiler-rs/src/{bin/analyze.rs,decoder.rs,cfg.rs}
for k in exit_mx_variant exit_mx_set exit_mx_at indirect_dispatch ram_routine; do cat port/recomp/*.cfg | grep -c "^$k"; done
python3 - <<'PY'   # per-bank authority row counts (41,533 / $C3 67 / $EE 2,780 vs vanilla 109,824 / 23,944 / 15,032)
python3 exit_probe_2026-12-12.py <local-repo> \
    --emit-cfg build/t12/exitx --emit-tsv build/t12/bodyxfer.tsv      # time: 0m0.984s
+ the two inline control scripts quoted in §3 M1 falsification 1 and 2 (holdout, ±1-byte grid)
```

The probe lives at `<local-work>/collab/exit_probe_2026-12-12.py` (one-off
measurement tool, deliberately **not** added to `tools/`: it reuses `tools/prove_exit_widths.py`
by import and would need the repo's review gate + `docs/TOOLS.md` row to land). Its outputs for
this run: `build/t12/exitx/exitx_bankc3.cfg` (340 lines), `exitx_bankee.cfg` (108),
`build/t12/bodyxfer.tsv` (227 rows), `build/t12_probe_out.txt` (the transcript).

Files read for §1–§2, all line numbers opened and verified in this session:
`recompiler-rs/src/cfg.rs:119-127,784-880,926-1020`;
`recompiler-rs/src/bin/analyze.rs:90-106,134,302,450-486,605,663-684,839-935,1028,1095-1140,1365-1366,1409-1563,1563-1733,1735-1830,1926-1975,2040-2075`;
`recompiler-rs/src/decoder.rs:155,238,264,889-1000,2261,2379-2610,2613-2883`;
`recompiler/v2/program_analysis.py:1-56`; `recompiler/v2/program_emit.py:700-740,780-830`;
`recompiler/v2/exit_mx_autoroute.py:1-190` (the third producer: iterative per-variant
exit-(M,X) fixpoint over cfg `func` entries, wired into the **legacy** `tools/v2_regen.py:63-65`
and not into the native `v2_analyze`/`v2_emit` path — verified by grep for importers);
`recompiler/v2/program_emit.py:484-500` (`discover_authority_roots`: authority-backed entries tried
at every width, "a discovery probe, not an assertion"); `runner/src/cpu_state.h:563-593`; `runner/src/snes/interp_bridge.c:2171,2200,2399-2410,4165,4415-4450,4775-4787`;
`tools/hack_authority.py`, `tools/prove_exit_widths.py`, `tools/infer_exit_widths.py`,
`tools/infer_entry_widths.py`, `tools/exitguard_diag.py`, `tools/add_dispatches.py`,
`tools/fleet/exit_pass.py` (headers + cited regions), `tools/oracle.sh:1-17`,
`tools/cosim.sh` (as quoted by `docs/research/64d` §1a);
`authority/snes_advance_v1.7.authority.json` + `authority/ff3_us_v1.1.authority.json`
(row counts, `provenance`); `docs/research/20`, `22`, `55`, `58`, `61`, `62`, `64c`, `64d`;
`t11work/WORKLOG_T9.md` (via `64c` §1.3), `WORKLOG_T10.md`, `WORKLOG_T11.md`,
`t11work/tools/t10abi.py`, `t11work/tools/t11diag_widths.py`, `t11work/tools/t11m5_relocate.py`,
`t11work/tools/t11dispatch.py`, `t11work/tools/t11m7_dynscore.py`.

## 7. Update 2026-12-12 — the negative control is weaker than §3 states, and the method now spans all banks

See `docs/research/67-exit-facts-all-banks.md` (evidence: `<local-work>/collab/exit_probe_allbanks_2026-12-12.py`, note + `build/t13_transcript.txt`; reproduced independently by the parent, holdout re-run agreed).

1. **The all-banks extension.** The same method over every bank cfg that names an exit fact
   (`$7E $C0 $C1 $C2 $C3 $C5 $D4 $E5 $EE`) yields **815 proven `exit_mx_variant` lines** over 435
   relocated bodies (399 self-contained), against 448 for the `$C3/$EE` scope — +62 %, concentrated in
   `$C0`/`$C1`/`$C2`/`$E5`. Holdout at the wider population: agree 2,017 / disagree 0. Proven widths
   are identical to the vanilla fact on all 815, none changed.
2. **§3's ±1-byte negative control does not generalise, and is an artefact of walk starvation.** It
   reproduces only in the *synthetic-only authority with an unshifted target label* shape (448→272/60
   scoped; 815→546/106 all-banks). In the realistic shape — the whole vanilla authority, body shifted,
   label shifted with it, which matches what the patched image actually looks like — the control is
   **blind**: ±1 still proves and still proves the *same* widths (815/815 identical, 0 differing). With
   both ends shifted it does not collapse at all (815→815). So the reliable guard is the **unique
   whole-body byte match**, not the negative control; and the prover's own grid-refusal covers only half
   of a one-byte error. Correct §3's "detected most of the time" to "detected only when the surrounding
   image is absent".
3. **Still not measured (needs the analyzer; the build host is down):** whether these facts change the emitted
   program (which `lle_only` variants flip to `aot_eligible`, which `unproven_call_at_*` reasons
   disappear, whether the t12 join matches the hack addresses, whether a relocated body is *live*).
   Nothing in this update claims a program effect; it claims provable facts, with the guard above.
