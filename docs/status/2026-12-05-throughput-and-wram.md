# 2026-12-05 — WRAM routines landed, and the experiment loop made 110× cheaper

Cumulative today, story corpus (55 saves, `tools/corpus-summary.py`):

| | before | after | change |
|---|---|---|---|
| mean interpreted-cycle share | 2.4789% | **2.0511%** | −0.4278 points (−17.3%) |
| cycle-weighted share | 2.4734% | **2.0464%** | −17.3% |
| interpreted instructions | 357,778,663 | **290,347,825** | **−18.9%** |

Two slices: the capture-driven dispatch directives (`2026-12-05-capture-dispatch.md`) and the WRAM
routines below, the second **batched with** the first into a single gate run.

## WRAM routines: the 24% bucket opened

`tools/ram_routines_from_capture.py` (new), wired into `tools/aot-trial.sh` behind `RAM_ROUTINES=1`.

The tracker deliberately does not decide a RAM routine's extent — `interp_bridge.c:4478-4491`
captures 512 bytes and leaves `likely_len = 0`: *"extent deliberately unknown until decoded offline;
a return-shaped operand must never truncate code"*. Nothing had ever done that offline decode, so
zero `ram_routine` directives existed. The pass answers extent **from evidence rather than from a
disassembler**: the same capture lists every WRAM address the corpus actually executed
(`costs[].target_pc24`), which are real instruction boundaries, so the extent is the first executed
PC at or after the entry whose captured opcode is `RTS`/`RTL`/`RTI`, plus that byte.

All 64 deterministic blobs got extents (0 skipped for lack of evidence). The fork places one blob
per $8000-aligned synthetic ROM bank, so a 3 MiB HiROM image has 32 slots; the tool caps at the
budget and says so — and **the cap costs almost nothing**: the 32 emitted directives cover 948,997 of
951,163 entry hits (99.8%), so the fork change to pack several blobs per bank is **not worth an MR**.

Result: analyzer `12000 → 12009 AOT-eligible` with `LLE-only 2245 → 2268`, corpus
**2.1391% → 2.0511%**, no save regressing.

### What the guard does and does not promise

`_ram_guard_blocks` (`runner/src/cpu_state.c:1108-1126`) FNV-hashes **exactly the declared extent**
of the live WRAM bytes and refuses the AOT body when they differ. So the guard proves the bytes
still match what was compiled; it does **not** prove the extent was the whole routine. Coverage gaps
inside a body hand back to the interpreter, and any actual state divergence is the co-sim's to
catch. Stating it the other way ("a wrong body cannot diverge") is looser than the code supports.

### Gates for this slice

- **Replay `boot_newgame`**: `title`/`opening_1`/`opening_2`/`opening_3` 100.00% AOT~LLE,
  `after_newgame` 99.99% — the same single known transient as before the change.
- **Co-sim New Game, 6370 checkpoints**: **GATE PASS**, no unmasked persistent divergence,
  **8 transient at the identical checkpoint positions** as the pre-change run
  `[1167, 1835, 1837, 1846, 2731, 2745, 2758, 4053]`, 5164 masked.
- **Co-sim Albrook (story save), 6000 checkpoints**: **GATE PASS**, 9 transient at the identical
  positions `[5235, 5877, 5880, 5882, 5888, 5897, 5900, 5906, 5911]`, 770 masked.
- `tools/check-no-rom.sh` clean; `abandon sites: 0 brk: 0`.

## Batch additive directives, gate once (measured, not assumed)

One build carried both the 14 `indirect_dispatch` directives and the 32 `ram_routine` directives, and
paid one gate set for both. That is safe because both mechanisms **fall back** rather than guess: an
unlisted pointer at a value-matched `ptrtail`, and a live-byte mismatch at a RAM guard, each return
control to the interpreter. The corpus and co-sims are still what decides, and they did.

**The warning this run earns:** analyzer counts are **not** a proxy for the corpus. Adding the WRAM
blobs moved AOT-eligible +9 but LLE-only **+23** — by the analyzer's own headline the change looked
*bad* — while the corpus improved 0.088 points and no save regressed. Earlier today the inverse
happened: 13 accepted exit-width facts improved the analyzer (+20 variants) and the corpus not at
all. **Gate on the corpus; use analyzer counts only as a diagnostic.**

## Cycle time: 548.7 s → 5.0 s

`ccache` (built from source into a private tool dir; no sudo on the host) enabled in `port/CMakeLists.txt`,
inert when absent. Full compile of the 403 generated translation units: **548.7 s** cold, **5.0 s**
warm (403/403 direct hits), a fraction of the private cache cap. A directive-level change is now a link, not a
compile, so the experiment cycle drops from ~55 min to roughly 10–15 (generate 54 s + build ~5 s +
corpus ~4.5 min), with the co-sims (~13 min each) now the long pole.

## Tools added to shorten the loop

- `tools/corpus_prefilter.py` — does this address execute in the corpus at all; **1.3 s** vs a
  45-minute gate, verdicts `NEVER-RUNS-IN-CORPUS` / `EXECUTES-INTERPRETED` / `EXECUTES-PARTLY` /
  `AMBIGUOUS`, prints the manifest it used (path + mtime) so a stale artifact cannot mislead.
- `tools/why_lle.py` — why is this address interpreted: committed cfg/symbols state with line
  numbers, overlay state, per-variant analyzer verdict + reason strings + which callers demand it,
  generated-code references, and the exact directive that clears the reason cited to
  `docs/research/05`. `--json`, `--check` for CI. ~1.4 s.
- `tools/ram_routines_from_capture.py`, `tools/corpus-summary.py` (the corpus aggregate in correct
  units — see the units note in the dispatch write-up).

## Survey record (docs/research/02 asks for accepted-vs-rejected)

- **Naming survey**: `tools/routine_pass.py make` → 1,044 chunk prompts over
  `external/ff6/src`, batched 16-wide: **1,993 s**, then `check` gave **4,177 claims accepted,
  66 rejected, 11 unparseable** (~98.4% of parseable). Acceptance requires every claimed label,
  RAM address and table to literally occur in the chunk, so this is measured, not trusted. The
  accepted file is ROM-derived text and stays in `build/` (never sent to a cloud model); applying it to
  `symbols.toml` is a cheap follow-up that needs its own regen gate.
- **Prefilter + why_lle tools** were authored in the open; both needed review fixes (verdict
  precedence that would have silenced the frontier; a hardcoded machine path; a test misfiled into
  the pinned framework checkout via the `port/snesrecomp` symlink, now relocated and the fork clean;
  and `authority_insn` byte payloads masked on output, since ROM bytes must not reach a cloud model).
- **One delegated run was cancelled** after 53 min for stopping improving — it had already produced
  a working `why_lle.py`, which is kept.

## Third slice measured and reverted: roots at the wait-loop heads

Follow-up on lever #1 from `why_lle`. `$C0:0564 WaitVblank` already had an `aot_eligible` body, so the
two loop instructions (`$C0:0566 lda`, `$C0:0568 beq`, 6.7% of interpreted cycles) looked like a
missing root at the loop head. Declared `sub_C00566` and `sub_C500A3` (sound ack, 3.1%) as roots at
the corpus-entry widths and gated it:

- analyzer `6873 → 6877` roots, `12009 → 12013 AOT-eligible`, `LLE-only 2268 → 2268`;
- **story corpus byte-identical**: interpreted instructions **290,347,825 in both runs**, cycles
  identical, mean 2.0511% both, no save differing.

So the bodies exist and are never entered. **Reverted** — same policy as the exit-width batch: no
inert compiled weight kept for a number that did not move.

Why, from the resume log (`SNESRECOMP_AOT_RESUME_LOG=1`, one corpus save, 2,000 frames): the loop
head `$C00566` was pushed as a resume frame **once**, and `$C00564` not at all. For contrast the WRAM
body `$7E755C` was pushed **7,117 times** — which is the mechanism the WRAM slice actually rides on —
and the declared sound polls `$C506AF`/`$C506B2` appear too. So the WaitVblank share is **not**
resume-miss — and the explanation I first gave for what it *is* (unpaced stepping, because the replay
does not engage in corpus runs) was also wrong. The measurement below settles it, in the other
direction.

**Pacing hypothesis tested and disproved.** `tools/tas-run.sh` now honours `TURBO=off` (default
unchanged) and the whole corpus was re-run paced: **byte-identical** to the unpaced run — interpreted
instructions 290,347,825, cycles 1,036,798,868, mean 2.0511% — while taking 432 s longer wall clock,
so the flag demonstrably took effect. It changes nothing because the frame budget is measured in
*guest* cycles (`FF3_FRAMECLK`), not wall time.

**Second correction, and the measurement that settles it.** Both earlier claims here — "under
`turbo on` the replay never arms" and its corollary that these laps are stepped because the poll
machinery is inert in corpus runs — are **wrong**. Declared polls are load-bearing: on one save,
2,000 frames, with `FF3_NO_IDLE_POLL=1` versus the normal build,

| | declared (as shipped) | declarations off |
|---|---|---|
| interpreted instructions | 3,680,480 | **22,416,756** |
| interpreted share of that save | 13.80% | **74.50%** |
| `$7E7206` (cutscene/title WRAM wait) | 4,892 | **9,550,351** |
| `$C5:00A3/00A6` (sound acknowledgements) | 100,752 | 0 |
| `$C0:0566/0568` (WaitVblank) | 1 | 0 |

So the replay **does** engage in corpus runs and already removes an order of magnitude of interpreted
work. Two consequences. (1) The remaining interpreted waits are cases the replay **declines**, per
PC — and there is no counter anywhere that says why (`bridge_idle_replay_allowed`,
`interp_bridge.c:299`, returns a bare 0/1; no refuse reasons are recorded). (2) The sound acknowledgements
and WaitVblank are not even comparable to `$7E7206`: with declarations off, `$C5:00A3` contributes
**nothing** interpreted, which means that path is served by compiled code once the poll machinery is
absent — so its 100,752 instructions with declarations on are a *property of the replay path*, not of
missing compilation. Any attempt to "fix" it by compiling more code is aimed at the wrong layer.

The first real step is therefore a small fork change: record, behind an env, the **refusal reason and
PC** whenever a declared poll is not replayed (state mismatch / write in cycle / volatile or live read
/ IRQ armed / HDMA into `$2180-$2183` / step cap), plus the lap count it would have saved. Without it,
every further argument about the remaining wait share is speculation — including parts of this note.

## Owner decisions, later the same day

**Phases 4 and 5 are paused** until the Vanilla zero-interpreter gate is met — recorded in
`docs/plan/phases.md` with the reason (4.1 depends on framework machinery
`CONTENT_VARIANTS.md:8-14` deprecates, and `port/rom_identity.txt` is single-valued so Enhanced
cannot boot today). The identity slice stays merged; one-binary-versus-two-builds remains an open
ADR question to settle **before** Phase 4 restarts.

**The capture-derived directives are now committed — ADR 0029.** Otherwise a fresh clone or CI build
silently loses today's ~19%: the directives lived only in a git-ignored overlay, and regenerating
them needs both the ROM and a 55-save corpus run. `port/recomp/bankc3.cfg` (14 dispatch sites) and
`port/recomp/bank7e.cfg` (32 `ram_routine` code snapshots) carry them as delimited blocks.

- `tools/check-no-rom.sh` is unchanged and still green: whole images, host dumps, saves and
  `port/src/gen/` stay excluded; ADR 0029 authorises only these bounded build inputs, and
  `the contribution rulebook` names the exception in the rules themselves.
- **Both generators are add-only now.** A capture of an already-fixed build records nothing at a
  resolved site, so rewrite-style regeneration would delete the committed directives and undo the win
  without erroring. Verified: regenerate from `build/cov-disp` (post-fix, 0 gaps) → 14 sites and 32
  routines survive. `--replace` opts out.
- `tools/directives-check.sh [cov-dir]` proves it and names drift; **both branches tested** — clean
  run 46 → 46 exit 0, and with one committed directive removed it names the line and exits 1. The
  first version of that script was broken (`tr -s '[:space:]'` also collapsed newlines, so every
  count read as 1 and it "passed" while comparing a single line) — recorded because a check that
  cannot fail is the failure mode most worth remembering.

## Next levers, each with a root cause from `why_lle`

0. **Instrument poll-replay refusals in the fork — do this before any other wait work.**
   `bridge_idle_replay_allowed` (`interp_bridge.c:299`) returns a bare 0/1 and nothing records
   *which* guard rejected, so the remaining wait share is currently undiagnosable. Add an env-gated
   counter per (PC, reason): state mismatch, write in cycle, volatile/live read, IRQ armed, HDMA into
   `$2180-$2183`, step cap — plus laps and cycles it would have saved. Every other claim about the
   waits, including two I made and had to retract today, is speculation until that exists.
1. **`$C0:0566/0568` WaitVblank — 6.7% of interpreted instructions, not a config problem.** A root at
   the loop head changed no counter; pacing changed no counter; declared polls are proven
   load-bearing (13.8% → 74.5% on one save with them removed). Caller `$C0:0019` and entry
   `$C0:0564` are both `aot_eligible`. So this is the replay declining for a reason we cannot yet
   observe — see item 0.
2. **`$C3:11B0` `ExecTasks` — `missing_exact_variant` (88,368 hits) named**: M1X0 is `aot_eligible`
   (41 insns) but M1X1 is `lle_only` with `authority_conflict` at `$C3:11B5` and structural poison.
   Fix the authority for that one address, not the widths.
3. **`$C0:18A3` `CheckEntrances` — 388,189 hits**: `truncated_call_continuation`, demanded by
   `$C0:0019` in two widths; callees `$C0:18E4`/`$C0:1A77` already carry proved exit variants.
4. **`call_gap` (941,391 hits)** — needs each site's return-frame shape confirmed before `ptrcall`.
5. **Remaining WRAM beyond 32 slots** — 0.2% of entry hits; skip unless the bank-packing change
   arrives for another reason.
