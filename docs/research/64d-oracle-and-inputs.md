# 64d — Romhack oracle and input strategy (no-TAS test design)

# 64d — Testing a hack with no TAS: the oracle and the inputs

Status: research deliverable (goal-4 line, package "64d"); 2026-12-12. No code change.
Claims cited to a repo file:line or a URL. Nothing ran the hack binary end to end in
this session; everything measured here is either in the repo tree or measured by me
directly (digests, tool traces).

## 0. Premise check, and the two halves of the question

The stated premise is that a hack has "few or no TAS recordings", so the missing piece
is inputs. The first half of that is only partly true and it changes the shape of the
plan, so it is worth saying precisely what is missing:

- The **oracle is ROM-agnostic**. It compares two execution models of the *same ROM on
  the same host* (`tools/cosim.sh:2` — "differential co-simulation"; side A = the
  compiled port, side B = an all-interpreted build of the same tree, `tools/cosim.sh:75`
  strips every `emit = true` row; ADR 0031 defines the side-B interpretation budget
  `docs/decisions/0031-phase3-gate-budgeted-interpretation.md:16-19`).
  Swapping in a hack ROM does not invalidate one line of that machinery. What must
  change is only the *analysis surface* that produces side A.
- What the project has been treating as "inputs" (`build/saves/corpus/*.input.txt`) are
  not TAS recordings at all. `tools/save_corpus.py:6-9` is explicit: "The erokky TAS
  syncs on snes9x but leaves the port by minute 4-5" — because the real TAS is
  unusable against this port, the corpus was built from **public save games plus a
  synthetic movie** generated from a seeded random walker. The project's own input
  story is already "synthesized, not recorded". A no-TAS hack is therefore not a new
  kind of problem; it is the continuation of the method already in use.
- The TAS recordings for vanilla FF3 are, in any case, unusable at their root for the
  hack in a way that has nothing to do with TAS quality: `tools/smv_to_input.py:21-26`
  reads a `.smv` header flag `from_reset`, i.e. a recording replays only from its
  initial state. The hack image differs (digest `3c128e41751686d25d3199eae24a1f8179169a9910e18eeab6339e915c88017f`, recorded in `docs/research/61-romhack-analysis-bootstrap.md:82-104`) — a vanilla movie replays against a different reset state and different RAM. It dies at frame 1, before any question of save compatibility.

So: the oracle decision is mostly already made, and the entire design problem is
inputs + how to read a failure. Sections 1-5 do that; §6 is the plan.

## 1. Oracle options

### 1a. Default (recommended): same-host differential co-sim, unchanged
`tools/cosim.sh` A/B. Nothing about the harness names vanilla FF3 except the ROM path
(`tools/cosim.sh:37 ROM="$ROOT/vanilla/ff3_us_v1.1.sfc"`) and the mask note
(`tools/cosim.sh:13-21`). For the hack: same runner, `--sram` image from the hack's
own save corpus (§2b), ROM swapped. Cost: build side A (emitted tree) and side B
(all-LLE copy of the same tree); both from one committed tree or the guard aborts
(`tools/cosim.sh:94-104` — the 2026-12-07 guard, added after two 2,400-checkpoint PASS
lines were found void by a stale reference). (The same guard, `COSIM_ALLOW_PROMOTED_REF=1`,
exists as an override for a deliberate same-program control — `tools/cosim.sh:96`.)

### 1b. Interpreter-on-hack: "already available?" — yes, two ways
1. **An all-interpreted build of the hack program** (`--ref lle` semantics): side B in
   ADR 0031's sense, interpreted only where side A is emitted and LLE where A is — so
   the LLE-only residual, ~1,238 of 8,689 nodes at rung t7 (`docs/research/61-romhack-analysis-bootstrap.md:50-61` (§1)
   table), remains LLE on both sides and never compares at the model level.
2. **snesref, which IS snes9x** (`external/snes9x` pinned at commit `1bcc369e…`,
   `external.pins:117` — "oracle only (never shipped)"). The repo's oracle path
   (`tools/oracle.sh:14-17`, building the command line) already runs it with the ROM as
   argument; pointing it at the hack image works with no code change. It is not in the
   gate, but it is a useful second opinion (§3) and it is the engine the story saves
   were originally made on (an SNES9X save-game format, per `tools/save_corpus.py:17`).
3. **The framework's own reference driver, `interp816`** (`--ref interp816`,
   `tools/cosim.sh:14`): measured at the co-sim but **splits at checkpoint 2, inside
   the boot APU-handshake poll at `$C5:00A3`**, against the AOT port and against the
   all-interpreter port alike (`docs/status/2026-12-01-phase0-1.md:98-110`: "The two
   [execution models] reach a frame boundary at different points of the boot
   APU-poll loops" is the harness note itself, `tools/cosim.sh:15-17`; the status file's
   line 110 shows the control behaves the same way). It remains a sweep tool, never a
   correctness reference for this game, which is why `tools/cosim.sh` keeps `--ref lle`
   as the default.

**Decision: the oracle of record for the hack is §1a — option (a)** — same
`tools/cosim.sh` co-sim, side B the all-interpreted build of the same tree, same host.
That is
ROM-agnostic, and it preserves the only two properties the vanilla gate ever relied on:
same host (so no cross-host timing noise) and same committed tree on both sides (so a
PASS means what the guard claims). Add snesref (b2) as a *third* opinion for
triage (§3), and keep interp816 (b3) for coarse sweeps with `--stride`, never for a
verdict, exactly as the status docs already warn about masked/narrowed comparisons
(`tools/cosim.sh:14-17`: a passing masked run "does NOT assert full RAM equality").

### 1c. Comparing state instead of input-replay: the oracle already does, and how
The comparison is state, not transcripts: `--compare ram,ppu,cart` default
(`tools/cosim.sh:10 COMPARE=ram,ppu,cart`), checkpoint stride, plus `--grace`: the two
sides "reach a frame boundary at different points of the boot APU-poll loops"
(`tools/cosim.sh:15-17`), so the comparison ruler is game-visible state, not CPU
registers, until instruction alignment lands. For the hack, keep it as-is and add the
mask discipline: the vanilla mask ranges ($15D0-$15FC, $0630-$0632, $F230-$F232) are
waived for *provenance*, never as dead stack (`tools/cosim.sh:13`, ADR 0030), and each
range must be re-derived against the hack's own RAM map, not copied. A hack that
relocates a routine can move a struct into a masked band; then a real bug hides inside
the mask (see the `$F230` copy-back mechanism: `tools/cosim.sh:18-21`).

### 1d. The failure you actually expect: incomplete recompilation is not emulator error
For the vanilla project, an uncovered call/return either aborts or is a miscompile,
never a skip — ADR 0031's consequences (`docs/decisions/0031-phase3-gate-budgeted-interpretation.md:38-40`). For the hack
at **8,689 of the 15,545-node vanilla reference** — the published rung t7
(`docs/research/61-romhack-analysis-bootstrap.md:8-9,69`, 55.9 %; the brief quoted 8,910, ~250 nodes / 1.6 % of the
reference higher; same conclusion either way and nothing here depends on the delta) —
there is no emit=all equivalent to lean on: most of the game is a fallback path. So the
failure mode is a *runaway*, not a miscompile:

**The two-signal rule** (this is the heart of it): a run aborts, and the *divergence*,
if any, tells you the cause class only in combination:

| observed at side B vs A | observed cause | what it means |
|---|---|---|
| abort on an uncovered address at A | B agrees up to that frame; B follows | **recomp incomplete** (a call into an unbuilt region, or a dispatch table pointing at a bank never analyzed at all) — *the expected failure*. Fix = the rung ladder / dispatch facts / entry recovery (§3), not the emulator. |
| abort on an uncovered address at A, and B diverged *earlier* | B's state already wrong before the abort | **emulator/analysis error**, or the two builds drifted apart (check identity: the `cosim: A=… B=…` digest lines `tools/cosim.sh:106-107`; the guard `tools/cosim.sh:94-104` catches the "reference promoted to emitted" failure exactly as seen with the 2026-12-05 pair). |
| no abort; divergence at checkpoint k, re-joins within `--grace` | timing-coupled transient | benign, same class as the known APU-poll split; not a bug — never mask it away (`tools/cosim.sh:16-17`), just re-run with the window at `--stride 1`. |
| no abort; divergence at k, does not rejoin | one bad byte | either a real defect at k, or a masked-band write (§1c). |
| divergence exactly at an entry/exit boundary of a routine that side A compiled but side B interpreted | model mismatch | suspect the analysis: a wrong exit fact corrupts the caller's decode, a hazard the rung ladder explicitly refuses to carry (§4 of `docs/research/61-romhack-analysis-bootstrap.md:139-181`). This is why no rung in the ladder depends on an unproven ABI fact. Carry only facts whose callee address is proven. |
| divergence in an RLE / raster-timing window | emulator timing, not recomp | the trap on this engine is known to be at the CPU/DMA timing edge. Don't touch the recompiler; use the state-vs-frame comparison with a different script or a save-state pair instead of a movie (§2a). |

**What this does NOT do:** infer "OK" from a run that never aborts and never
diverges, because 55.9 % coverage means a lot of the game's dispatchers aren't
reached in a given movie. That is the difference between green and covered (§5).
A run that finishes with zero aborts on a 20k-frame movie does not mean the compiled
side is sound; the same movie may have walked past three quarters of the dispatch
tables in $C0/$C1/$C2 and never out of the load-time state machine. So every co-sim
run MUST ship its coverage report (§5). The abort-on-uncovered situation is a coverage
instrument, not a correctness oracle. It tells you where you're not.

**The one oracle that does NOT need the hack to be analyzed at all**: run snesref
(snes9x test-only oracle, option b2) against the hack ROM with the same script and
save-state pair and compare its per-frame state dumps to a co-sim of the same script.
The snesref run is the ground truth for the *emulator* half; the co-sim tells you the
AOT side; the hack's analysis (rung manifest, `--all-cfg-roots` `docs/research/61-romhack-analysis-bootstrap.md:82`)
) tells you whether an abort is a hole or a bug. But a mismatch of snesref-vs-co-sim
B — both interpreters, same ROM, no AOT — is *the* emulator-is-wrong signal, and the
AOT abort with no B-divergence is *the* recompile-is-incomplete signal, and they can
only be separated by running the interpreter of the *same* ROM twice.

That is the reason this project's choice is right: a no-TAS, no-known-good reference
engine, one where you can run the *same* code interpreter twice, is one where an
oracle for correctness and an oracle for coverage are both available with just an
input source. That is not true of a port with one compiled executable and a black-box
ROM; here it is true, and the only missing ingredient was ever what to feed both.

### 1e. A word on what a divergence at an *uncovered* address means, concretely
The safety rail in the emitted code aborts the process (`abort()` in every variant
alias: `port/src/gen/bank00_v2.c:648` / `:669` / `:685`, e.g. "non-local-return
SKIP_%d leaked past void alias" followed by `abort()`). This is a *host abort*, not a
silent wrong answer: the port crashes, and the log tells you the PC. For the hack, the
same abort will fire at an address for which there is no rung evidence at all — which
is the answer to "which node was hit": the log's address is the node, and the analysis
rung ladder already classifies the candidate address (the ladder is
`analysis1/stats.txt` §2 on the build host, `docs/research/61-romhack-analysis-bootstrap.md:182-206`) with an evidence class that
determines how the rung analysis should treat it. §4 feeds this back.

## 2. Input sources, ordered by cost

Naming note: "inputs" are `start-frame:duration:hex-mask` event lines in the runner's
own format (`tools/smv_to_input.py:5-9`), and everything here is about producing them
for the hack.

### (a) Cheapest: replay ORIGINAL TAS inputs on the hack — validity analysis
- **Validity:** the *emulated engine* is identical — the same snesref/snes9x runs both
  images — but a TAS recording is only valid "from reset" (`tools/smv_to_input.py:25`
  `from_reset` bit), so an SMV movie replays only against its own ROM, and it will
  desync at the first input to be interpreted differently: the hack changes RAM
  contents at reset and (with a block shift like the 170-routine +1 shift,
  `docs/research/61-romhack-analysis-bootstrap.md:262-316`) changes the timing of what reads what. Input replay is state
  replay; two images with different reset RAM are different games.
- A hack that also moves code (all three shift groups in `docs/research/61-romhack-analysis-bootstrap.md:262-316`)
  invalidates timing assumptions at once: the movie's *machine* state is still FF3, but
  its *memory* is not.
- The one thing the original TAS *is* useful for is a name: its route tells you which
  story beats the player touches, and those beats — not its timing — can be rebuilt as
  a scripted movie. This is what §(c) is.
- Cost if attempted anyway: one command, but its result must be reported as
  immediately-invalid: an SMV movie of vanilla FF3 replayed against the hack ROM will
  desync in the first few frames of the reset sequence; a port run of that movie will
  either abort in an uncovered area or diverge at checkpoint 2 (the SRAM-not-loaded
  signature). It is diagnostic, not a gate, and I do not recommend even running it.

### (b) Savestate-derived inputs — the existing `bframe.sav`-equivalent corpus
This is the project's own corpus: public saves + synthetic movies
(`build/saves/corpus/`, 55 `*.srm` + 55 `*.input.txt` pairs — I counted them on this
machine; 55 entries as the `--expect 55` of `tools/corpus-compare.py:32` gates on). The
method is worth copying verbatim onto the hack:
1. obtain the hack's public save games the same way the vanilla set was obtained: the
   README in `tools/save_corpus.py:11-19` records the sources (fantasyanime.com's
   "Jackie's Perfect Game Saves" 30 points and the site's casual set of 8 files x 3
   slots). The hack, being a 1.7 released patch with a community, plausibly has a
   similar corpus (I did not enumerate hack-community sources; see §6 E2, whose first
   job is to find them or fall back to method (d)).
2. validate every slot before use, exactly as the script does: the 0xA00-byte slot, the
   16-bit checksum little-endian at `0x9FE` over bytes `0..0x9FD`, and the
   1BE4 signature at `$1FF8`
   (`tools/save_corpus.py:15-19`). The game-agnostic part of this rule: the SRAM layout
   is a property of the battery mapping (HiROM `$6000-$7FFF` window, and the hack's
   4 MiB size means it still maps the save through the same $6000 window or a 512KB
   mapping); §6 experiment E1 asks whether that is true for the hack. If the checksum
   does not validate, the save is unusable on this port regardless of the emulator, and
   that is a property to know before building the corpus.
3. the synthetic-movie part is where (d) below enters. For each story point, build the
   load presses + a seeded exploration movie the same way, from a seed, deterministic
   (`tools/save_corpus.py:19-25`), with a different seed per entry — the corpus is
   reproducible by construction and never a flaky test.
- What the hack changes: a save made by *vanilla* FF3 will not necessarily load on the
  hack (the hack changes item/character tables and RAM layout), and a hack save is not
  vanilla. The corpus must come from hack players, not from vanilla saves. That is the
  validity condition, and it is exactly what the "save-state compatibility" question is
  about: vanilla `.srm` is invalid for the hack, end to end. There's no workaround
  except using hack saves — or a save-state pair created on the same side (`--sram`).

### (c) Scripted inputs: menus, buttons, coverage
- Format exists: the script files in `replay/` (`replay/boot_newgame.txt`,
  `opening_mash.txt`, `opening_walk.txt`, `route.txt`, plus their
  `*.port.txt` companions) are frame-exact input scripts for the port's own scripted
  mode (`--script` in cosim; `tools/cosim.sh:172`). The format is tiny: text with a
  `KEY=<value>` and timeline entries; the host parses them.
- On the hack, scripts are the *coverage* tool: a menu round-trip (X, cursor, A, B out),
  battle-enter, save-screen, warp. These are exactly the story beats a TAS hits, and
  they don't care what version of the code they're driving. Cost: a day of authoring,
  no machine needed until a port of the hack runs. These scripts pair with (b) —
  a scripted movie per story point — to form the corpus.
- This is the first thing I would actually do for the hack (plan §6 E3), because unlike
  TAS input it has zero desync risk: a script starts from a save-state pair, not reset.

### (d) Coverage-guided / search-based generation
- No harness exists today (`tools/corpus_prefilter.py` filters, does not generate), but
  the primitives do: a `--frames N` seeded movie generator (`tools/save_corpus.py:3`)
  is already a per-frame parameterized stochastic input generator, and
  `tools/save-corpus-run.sh` reports the interpreted share per entry, which is
  feedback. The missing piece is a fitness function — a per-entry coverage report. The
  per-PC capture exists on the vanilla side:
  `docs/research/23-conversion-share-and-wasm-position.md` §7 gives the cause split of
  interpreted work over the story corpus, with its **corrected** containment table at
  `docs/research/23-conversion-share-and-wasm-position.md:114-122` — mid-extent of an `aot_eligible` node 68.99 % of interpreted
  instructions (95.26 % on the playthrough), no extent covering the address 20.75 %
  (2.41 %), inside an `lle_only` node 9.31 % (0.69 %), at node entry 0.95 % (1.63 %) —
  the earlier §4 table having been retracted at `docs/research/23-conversion-share-and-wasm-position.md:105-110`.
  `docs/research/24-midextent-resume-verification.md:1-13` then shows why the dominant
  mid-extent bucket is *not* a resume mechanism for the top sites (deliberate
  idle-poll replay plus a $7E/$7F resume refusal), which means a coverage-guided loop
  that climbed mid-extent share would be climbing a bucket whose largest part is
  intentional polling, not a defect to fix. `docs/research/60-coverage-broadened.md`
  §1 line 8 explicitly labels its own 55-row table "an observed-behaviour measurement,
  not a code-coverage measurement", so it is a feedback *source* for a coverage loop,
  never a code-coverage truth. The coverage-guided search over the synthetic
  input space (e.g. hill-climbing the random seed, or the frame offsets of the A pulses)
  can only be built once the per-site capture exists for the hack's build — which is one
  `--profile` flag and an analyzer
  run away, exactly the run the ladder already does (`docs/research/61-romhack-analysis-bootstrap.md:350` (§9 reproduce block). This is the first experiment that is *new* code, so it is later in the plan
  than the ones that reuse existing tools.
- External practice for the record: coverage-guided fuzzer design is well documented
  (`https://lcamtuf.coredump.cx/afl/`, afl++'s coverage map +
  `https://aflbit123.blog/category/fuzzing/`) and applies here in the exact way AFL
  applies to a normal program once the "coverage" axis is program-node coverage (the
  `aot_eligible` / `lle_only` node population at `docs/research/23-conversion-share-and-wasm-position.md:54` — 11,346 of 13,820 nodes on the
  vanilla tree of that era — and, on the corpus's *address* axis, the corrected
  containment row of its §7 table) instead of AFL's edge coverage,
  and the "mutate the input" axis mutates an input movie. That is the shape of the
  problem here: one deterministic program, a byte-ish input, a coverage counter, and an
  observable exit reason (the abort). The difference: the fuzz target here is the *run*
  of the recompiled program — expensive per frame, and no compile-time instrumentation —
  so a coverage-guided loop only pays when the per-run cost is low. Which is exactly
  what E5 measures.
- Practical variant to use now with zero new code: **seeded random search over the
  existing synthetic-movie generator**, score each generated movie by (1) does it
  terminate without abort and (2) does it hit more distinct PCs than its neighbours,
  then keep the ones that do. The corpus runner already emits the interpreted-cycle
  numbers; a divergence from baseline is already detectable from `interp-stats`.

### (e) Fuzzing with state comparison
- Definition that fits this repo: run A and B over the same script, same save-state,
  compare every checkpoint; the fuzzing axis is the input movie. This is not new —
  `docs/research/48-first-divergence-is-a-timing-observable.md` and
  `docs/research/39-cosim-divergence-cp3368.md` are exactly the outcome log of such
  comparison runs (the cp3368 analysis concluded the first divergence in a co-sim is
  itself a timing observable, and it had to be settled by `git diff` afterwards
  because the log could not say it — `tools/cosim.sh:71-77`).
- Why state-comparison fuzzing is *safer* here than generic fuzzing: a false positive
  (both sides slow down on the APU poll and diverge) is caught by grace/re-convergence
  (`tools/cosim.sh:11 GRACE=200`), and a true positive never re-joins. The project's
  discipline when a co-sim run diverges is already exactly what fuzzing output would
  demand: re-run the window at `--stride 1` (`tools/cosim.sh` header) and attribute the
  first frame at which a game-visible byte differs (`docs/research/46-zero-page-diverging-addresses.md`).
- But the corpus is the only real gate here: the 55-entry corpus gate:
  `tools/corpus-compare.py:32`) must run as the corpus, not as a fuzzing corpus — a
  fuzzing run that finds no divergence says nothing about coverage.

## 3. What to do when a run diverges because the recompilation is incomplete, vs
because the emulator is wrong
The full decision table is in §1d; here is the operating procedure:

1. **Never conclude anything from a co-sim whose two binaries are not known to be
   from the same tree.** Read the identity banner (`tools/cosim.sh:106-107`) first, and
   if it disagrees with your working tree, the run is invalid — the 2026-12-05 incident
   (`tools/cosim.sh:59-78`) is the lesson. Only then:
2. **Classify the abort.** `abort()` in the AOT side (`port/src/gen/bank00_v2.c:648`)
   with a `[recomp]` message naming the address = incomplete compilation. Class that
   address against the evidence ladder (which rung of the ladder does it belong to:
   E1/E2/E6/E7? none?) and the rung manifest's root/node set — see §4 for how.
3. **Classify the divergence** (no abort). Re-run at the window with `--stride 1` and
   look at whether a game-visible byte differs, which the harness reads first
   (`tools/cosim.sh` header + ADR 0030's masking discipline, ADR
   `docs/decisions/0030-ram-mask-gate-scope.md`). Then:
   - re-joins within grace → timing, not a bug;
   - first difference in a masked range → suspect the mask, not the code
     (`tools/cosim.sh:13` explicitly forbids using the mask as a dead-stack assumption);
   - first difference at an entry/exit boundary → suspect a wrong exit/dispatch fact
     (rung design principle: don't carry an unproven ABI fact, `docs/research/61-romhack-analysis-bootstrap.md:139-181`);
   - first difference in an RLE/raster window → emulator timing; snesref-vs-co-sim-B run
     to separate.
4. **Never blame a change without a control** — the pinned-`force_lle` incident
   (memory-learned + `docs/research/13-aot-build-not-reproducible.md` §8, and the corpus baseline note in `README.md`)
   is the cautionary lesson: rebuild the pre-change tree as control before attribution.

**A caveat about cost, honestly stated:** a co-sim run today is one pair of processes,
and `tools/cosim.sh` has no load-state flag — it exposes `--script` and `--sram` only.
The underlying coordinator `external/snesrecomp/tools/snes_cosim.py` does take
`--a-load-state` / `--b-load-state` (`snes_cosim.py:408-415`: load a save state on a
side before its first frame "so the comparison starts partway through the movie"),
produced by the host's own `--save-state-at/--save-state-path`, and that path is what
`docs/research/41-topgear-adoption.md:55,131` calls the existing snapshot restore
mechanism (`common_rtl.c:1216-1245`) — it exists but is not wired into the
`tools/cosim.sh` wrapper, and the segmented-parallel study in
`docs/research/32-segmented-cosim-parallel.md` recorded a blocker to making it
parallel-friendly (§2 "Blocker, confirmed"). Two consequences for the hack: a first
co-sim should be short (bounded `--max` at the default `MAX=2400` stride-1 checkpoints)
rather than a playthrough, and it can *start on a story-point save state* only by
passing the coordinator's flags through directly or extending `tools/cosim.sh`. On
vanilla, 2,400 checkpoints with 64 transients, all reconverged within ≤ 53 checkpoints
(`docs/status/2026-12-01-phase0-1.md:157`) is the shape of the budget to copy.

## 4. Divergence → coverage signal → back into the rung analysis
- **The node identity is the address in the abort.** The emitted code keys aborts to an
  absolute address (`interp_tier_dispatch(cpu, 0x00ff00u)`, `port/src/gen/bank00_v2.c:640`);
  the co-sim coordinator already dumps per-checkpoint state (`external/snesrecomp/tools/snes_cosim.py`).
  So an abort gives you a `bank:offset` node identity for free.
- **Feeding it back:** check which rung the node belongs to. If it's an `E6_broken`
  (2,988 of 4,602 candidates have entry bytes changed within 4 bytes,
  `docs/research/61-romhack-analysis-bootstrap.md:182-206`) or a `X_outside` (only the 4 in the top MiB, §3), the ladder
  has no rung yet. If it's an E5/E5-head node, the ladder deliberately refused to emit
  it on that evidence; the fix is to strengthen the evidence (a longer match window, or
  a captured call edge in a run trace), which is exactly how rung t5/t6 was built. If a
  *relocated* node aborts, the displacement group table (`docs/research/61-romhack-analysis-bootstrap.md:262-316`, 24
  deltas, e.g. +1 x170, −82 x142) gives it away immediately: the dispatch table that
  reaches it was rebuilt at the shifted address and the rung's re-anchor is correct or
  not.
- The feedback loop to the analyzer's own data: `external/snesrecomp/tools/coverage_replay.py`
  (fork tool) and `tools/first_diff.py` exist; rung t4 already used "call targets of
  nodes whose own region survived" (`docs/research/61-romhack-analysis-bootstrap.md:139-181` method chosen). A new rung
  (t8?) would be "+ call targets observed in a trace over the hack's own replay corpus"
  — an evidence class no stronger than `C_call`, but only reachable by running it, and
  reachable for the hack only when §2's input corpus exists and can drive the capture
  bridge. Concretely, the capture exists:
  `tools/callgap_from_capture.py:1-30` documents the tier-2 `call_gap` population
  recorded by the interpreter bridge (`interp_bridge.c:4313-4315`, return-frame widths
  at `interp_bridge.c:3745`) and turns it into `func`/`exit_mx_*` candidates with frame
  evidence and an explicit refusal to guess. It also warns that the recorded call-gap
  population is **not** convertible into an `indirect_dispatch` as captured (`ptrcall`
  is the only frame-aware directive in the grammar and models the wrong shape for every
  group). I did not find the strings `entry_edge` / `call_edge` / `exit_edge` anywhere
  in this repo — that naming came from my own memory note on the tier-2 capture join,
  not the tree, so the claim here is narrow: a capture bridge exists and yields
  call-gap records; the rung feed-in is the ladder's existing method (§4 of
  `docs/research/61-romhack-analysis-bootstrap.md:139-181`), not a specific
  schema-name claim. This is the feedback path that
  makes the rung ladder a measurement loop and not a one-shot analysis.
- One hard boundary to restate: this loop is *about* coverage, never about correctness.
  If the run aborts and B agreed until the abort, that node is uncovered; if it's mid
  range of an emitted node, it's a broken caller. Two different tickets.

## 5. Coverage from the oracle (not the other way around), and what not to trust
The gate for coverage numbers is the runner: `tools/save-corpus-run.sh` (55 parallel
entries, flock worker dirs, timeouts) + `tools/corpus-compare.py` (gate on interpreted
count per entry, not `of` equality — the header says `of` drifts by ppm between
programs and is only gated for exactness by the 885k playthrough,
`docs/decisions/0033-close-the-residual-by-measurement.md` §1 "the `of` equality is
pinned by the full-playthrough gate"; see also `docs/research/55-closing-the-interpreted-residual.md:194-224` (§6/§7 on why a
single corpus % number doesn't exist). For the hack, the same runner is ROM-agnostic
(its inputs are a dir of exe + corpus + SRAM), so the moment the hack port builds, you
have a coverage baseline for free. The numbers are comparable only to the same runner
on the same corpus; they are not comparable to a playthrough number (`README.md`
"Axis note, 2026-12-08" — the diary 2.2640 %, the runner's 10.3028 % / 34.2480 % for
the same corpus, and 1.0781 % for the 885k playthrough: different denominators and
populations; only axis-for-axis comparisons are sound; 5.6x between corpus and
playthrough per `docs/research/55-closing-the-interpreted-residual.md:20`). Do not
report a hack coverage number against a vanilla one across different corpora or axes
without saying which.

## 6. Ordered plan, with the first experiment named and cost

Two framings the plan must inherit, so the plan matches the project's own rule of
measuring on both axes: the corpus gate and the full-playthrough headline are not the
same quantity and differ ~5.6× because a corpus pays startup cost the continuous run
does not (`docs/research/55-closing-the-interpreted-residual.md:10-20`, "The
playthrough number is the headline; the corpus number is the gate ... a change must be
judged on both"). For the hack the playthrough number does not exist yet, so the plan
below produces the *corpus* axis first and the continuous-run axis only after a real
route can be replayed.

Inputs cost order: E1 and E2 are free-ish; E3 is a day; E4 is a build; E5+ require
first a built hack.

1. **E0 (already done, reference only).** Rung t6/t7 emit a link-closed tree: 2,172 /
   2,569 entries, 6,124 / 8,689 nodes (`docs/research/61-romhack-analysis-bootstrap.md:50-61`). It's a good input to
   everything. Nothing to run.
2. **E1 — Does a vanilla save load on the hack? (½ day, 1 person, local)** Feed the
   vanilla corpus's 55 SRAM images to a snesref run of the hack ROM; count slots that
   checksum-pass. Any that passes are a *possible* corpus with the caveat; likely zero
   or almost zero given the images differ (`3c128e41…` vs `10eccc5d…`,
   `docs/research/61-romhack-analysis-bootstrap.md:82-104`) at every code offset the save layout could depend on. Result
   determines whether E2 is "collect hack saves" or "build save-state pairs from
   scratch".
3. **E2 — Find hack story-point saves (1 day)**; same provenance rules as vanilla:
   public saves are untrusted data, read as bytes, never executed
   (`tools/save_corpus.py:19`). If none exist: fall back to hand-made states, i.e. the
   co-sim `--sram` image plus a save-state capture from a hack session (owner's own
   playthrough), which needs owner input and is the only way; state this explicitly
   rather than inventing a corpus.
4. **E3 — Script the story beats (1 day)**: port `replay/*.txt` to hack-mapped menus,
   pair with a chosen load save; this drives `--script` in `tools/cosim.sh` and
   `SNESREF_SCRIPT` in `tools/oracle.sh`.
5. **E4 — First co-sim of the hack (½ day + ~30 min build)**: build the hack rung t6
   tree (AOT side) and its all-LLE twin (side B, `tools/cosim.sh:75` strips every
   `emit = true`); run `tools/cosim.sh --ref lle` with the E2/E3 pair. Expect aborts.
   That is the point; the run is a *coverage* instrument, §1d.
6. **E5 — Seed-search coverage loop (2-3 days, requires E4)**: extend
   `tools/save_corpus.py` to iterate; score by abort-free completion and distinct-PC
   count from the coverage dump; mutate seeds. Only after the per-site capture exists
   for the hack build (same recipe as `docs/research/60-coverage-broadened.md`'s 55-row table, run on the
   host that has the working set).

**First experiment, named:** E1 — vanilla SRAM into hack ROM. Cost: half a day, one
machine, zero new code (snesref exists, the 55 SRAM images exist; the hack ROM exists on
the build host, `docs/research/61-romhack-analysis-bootstrap.md:82-104`). It is the cheapest
experiment whose answer is needed by two decisions (E2's corpus source, E4's SRAM
setup), and it tests whether the hack even acknowledges an FF3 save structure — i.e. the
cheapest possible probe of save-state compatibility.

## 7. Limits, and what would change my mind
- Nothing in this plan was run end-to-end on the hack; the port of the hack does not
  exist as a runnable binary yet (`docs/research/61-romhack-analysis-bootstrap.md:19`: nothing ran the hack here, and
  `docs/research/61-romhack-analysis-bootstrap.md:19` warns that byte identity is not behavioural proof). If someone builds the
  hack's tree and runs E1-E4, the plan stands or falls on its first result; this is a
  plan, not a result.
- **A prior-art correction this doc had to make against itself:** my first draft quoted
  the cause-split numbers that `docs/research/23-conversion-share-and-wasm-position.md`
  §4 originally published (mid-extent 48.2 % / uncovered 32.0 % / `lle_only` 19.2 % of
  interpreted instructions). Those numbers were computed with a broken lookup, are
  retracted at `docs/research/23-conversion-share-and-wasm-position.md:105-110`, and the corrected containment table at `docs/research/23-conversion-share-and-wasm-position.md:114-122` gives
  **mid-extent 68.99 % / uncovered 20.75 % / inside-`lle_only` 9.31 % / at-entry 0.95 %
  of corpus interpreted instructions** (playthrough: 95.26 / 2.41 / 0.69 / 1.63 %). That
  is the row the corpus story actually runs on, and it changes what an input plan is
  for: the corpus is not mostly reaching never-discovered code, it is mostly running C
  that exists but is not entered — mid-extent 69 % on the corpus versus the *amended*
  playtable caveat that the playthrough's "ROM/uncovered" row is really two WRAM
  addresses reached only through the bank-$00 mirror (`23:246`, `tools/rom-gap-ledger.py`
  pass). If that is what a coverage-guided loop maximises, the loop is aiming at
  emission entry points, not at new code; and §2(d)'s fitness function has to say which
  axis it is climbing. Quoted here instead of from memory: the §7 corrected rows, the
  `docs/research/23-conversion-share-and-wasm-position.md:54` node population (11,346 of 13,820 `aot_eligible`), and the amendment. This is
  exactly the discipline the survey notes enforce (`docs/research/external-survey-2026-12/06-accuracy-scoring.md:1-20`:
  a corpus of per-instruction expectations, committed with their inputs, rather than
  reseeded each run — the failure mode doc 23's table hit); and it is worth naming the
  one survey finding that *does* transfer into the plan's ordering. SoH (Ship of
  Harkinian), the project that would be the closest peer on a *decompilation* port,
  has **no automated test suite** and verifies manually in-game
  (`docs/research/external-survey-2026-12/07-soh-harness.md:10-16`) — so the
  no-TAS hack is, in the external world, the normal case: nobody tests these ports
  differentially. Everything in this plan is therefore about the parts of our harness
  that are *not* shared by the peers, and the plan's ordering exists precisely to lean on
  them (co-sim + corpus + capture) rather than on recording-replay, which the peers
  cannot do and which the vanilla TAS already could not do against this port.
- **The one external prior-art pattern I did not use in the plan, and why:** the Top
  Gear port (`docs/research/40-topgear-lessons.md`) checks its translated C call-by-call
  against an embedded cycle-level emulator running the same ROM alongside. The pattern
  this project's co-sim does not have is "the reference *keeps running* through a
  mismatch" (`docs/research/40-topgear-lessons.md:15-20` "Translated code takes no
  time"; `docs/research/41-topgear-adoption.md:55`): a corpus run can then test many
  generations from one recording. On the vanilla side that continuation idea is worth
  a real ticket; for the hack it would be the difference between "every abort costs a
  rebuild + rerun" and "the run keeps going and I get every abort from one launch".
  It is not in this plan's critical path because it is a fork change and I cannot price
  it here.
- The only external claims relied on are the afl/afl coverage-guided-fuzzing pattern
  and the SMV format's reset coupling. Everything else is in-repo.
- I have not enumerated a hack-save corpus (unverified web search this session); E2
  assumes a corpus plausibly exists because the hack is a widely used 1.7 patch. If it
  does not, the save-state-pair path of (b) still works with hand-made states, and the
  rest is unchanged.

- **Second correction, kept visible:** my first draft also claimed "the 55-save corpus
  reaches only ~82 % of discovered code by node" while quoting `docs/research/23-conversion-share-and-wasm-position.md:54`, which is not
  what that line says. `docs/research/23-conversion-share-and-wasm-position.md:54` is the *discovered program* denominator
  (11,346 `aot_eligible` of 13,820 nodes; 2,474 `lle_only`), i.e. what the analyzer
  finds; the corpus reaching that node and the corpus reaching that *address* are
  different questions, and the corrected 68.99 %-mid-extent row above is the address
  number. The claim here relies on the address row, not the node row.

### Sources
- `docs/research/58-romhack-scope.md` §1-3 (two-image comparison, divergence,
  transfer); `docs/research/61-romhack-analysis-bootstrap.md`
  §1, §2, §4, §5, §7, §8; `docs/research/60-coverage-broadened.md` §1-3, §6, §8;
  `docs/research/55-closing-the-interpreted-residual.md:10-20`; `docs/research/46-zero-page-diverging-addresses.md`;
  `docs/research/39-cosim-divergence-cp3368.md`; `docs/decisions/0030-ram-mask-gate-scope.md`,
  `docs/decisions/0031-phase3-gate-budgeted-interpretation.md`, `docs/decisions/0033-close-the-residual-by-measurement.md`.
- `tools/cosim.sh` (oracle: A/B pair, REF_FP staleness guard, identity banner, mask note,
  script/sram/port-base flags); `tools/oracle.sh:12-16` (snesref invocation);
  `tools/save_corpus.py:3-25` (synthetic movie, save validation, untrusted-data rule);
  `tools/smv_to_input.py:21-26` (SMV reset coupling); `tools/corpus-compare.py:10-32`
  (gate semantics, `of` caveat, `--expect 55`); `tools/save-corpus-run.sh:2-18`
  (corpus runner, MISSING-row semantics); `port/src/gen/bank00_v2.c:640-685`
  (the emitted aborts and the dispatch-address format); `README.md` (corpus baseline
  note; the 2026-12-08 axis note).
- `external/snesrecomp/tools/coverage_replay.py` (fork tool, referenced for the coverage
  replay axis).
- External: AFL coverage-guided design — `https://lcamtuf.coredump.cx/afl/`; Snes9x
  movie format (`SMV`, the `from_reset` option byte the converter reads) —
  `https://www.snes9x.com/documentation/snes9x.html`.

### Verification log for this file
Paths cited above were checked to exist; the `file:line` anchors below were read and are
paraphrased or quoted exactly, none invented. `external/snesrecomp/runner/src/snes/interp_bridge.c`
and `common_rtl.c` line numbers are quoted *by another doc* (`tools/callgap_from_capture.py`,
`docs/research/41-topgear-adoption.md:55,131`), not opened here, and that dependency is
visible wherever those files are cited.
- `tools/cosim.sh`: `:2` (differential co-sim), `:10-11` (`COMPARE` / `GRACE`),
  `:13-21` (mask-provenance note), `:15-17` (APU-poll frame-boundary note), `:37`
  (`ROM=`), `:49,65` (`REF_FP`), `:67-78` (rebuild-on-stale, missing-guard note),
  `:90-97` (promoted-reference abort, `COSIM_ALLOW_PROMOTED_REF`), `:110-111`
  (`cosim: A=` / `cosim: B=` identity banner).
- `tools/oracle.sh:2-3,14-17`; `tools/save_corpus.py:3,6-11,15-19`;
  `tools/smv_to_input.py:5-9,25`; `tools/corpus-compare.py:10-22`;
  `tools/callgap_from_capture.py:1-30`; `external/snesrecomp/tools/snes_cosim.py:405-415`.
- `port/src/gen/bank00_v2.c:640-685` (`interp_tier_dispatch(cpu, 0x00ff00u)` + the
  `[recomp] ... leaked past void alias` message + `abort()` at `:648/669/685`).
- `docs/research/23-conversion-share-and-wasm-position.md:54,105-122,246`; `24-midextent-resume-verification.md:1-13`; `32-segmented-cosim-parallel.md:2,42`; `55-closing-the-interpreted-residual.md:10-20`;
  `60-coverage-broadened.md:1-2,8`; `61-romhack-analysis-bootstrap.md:7-9,19-23,182-206,262-316`; `58-romhack-scope.md:1,7,67,100`;
  `40-topgear-lessons.md:1,7,15`; `41-topgear-adoption.md:55,131`; `external-survey-2026-12/07-soh-harness.md:10-16`;
  `06-accuracy-scoring.md:1-20`; `docs/status/2026-12-01-phase0-1.md:98,110,157`.
- Counted directly here: `build/saves/corpus` = 55 `.srm` + 55 `.input.txt`.

One figure in this file I could not confirm and therefore flag instead of using:
`docs/research/61-romhack-analysis-bootstrap.md:19` (§ caveats) records 88 of 1,134 `E2` envelopes at ≤7 bytes; where this doc cites
E2 counts it uses the §5 table's own numbers (32 / 1,134 / 169 / 162 / 113 / 2,988
and the 675 / 397 relocated), copied from `docs/research/61-romhack-analysis-bootstrap.md:182-206` verbatim.
- The "24 distinct displacement values / 170 routines at +1 byte" figures are quoted at
  `61:14-15` and `61:267-272` (`stats.txt` §3 form) rather than read from `stats.txt`
  itself, which is not mounted here.
- The only node count this doc states on its own is §1d's **8,689 of 15,545** — the
  published rung t7 (`61:8,69`, 55.9 %; rung t6 is 6,124 = 39.4 %). The brief's 8,910 is
  ~250 nodes (1.6 % of the reference) above the published table and nothing here depends
  on the difference; the brief's figure is therefore not used anywhere in this file and
  must not be quoted from it as an input to a future rung calculation.
- Per-bank transfer numbers in §6 step 2 come from `docs/research/61-romhack-analysis-bootstrap.md:208-260`
  (`per_bank_transfer.tsv` as transcribed there).
If a rung number in this document ever conflicts with `analysis1/stats.txt`, that file is
the source and this one is the copy.
