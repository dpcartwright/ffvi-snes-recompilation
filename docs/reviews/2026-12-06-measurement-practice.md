# Review: measurement practice on the FF6 Phase-3 divergence effort — 2026-12-06

**Verdict.** The *evidence discipline* here is above what most emulator projects manage: claims get withdrawn
when they cannot be regenerated, ADRs carry measured tables, the generation lock pins provenance, counters are
mutation-tested. The weak axis is **instrumentation practice** — what a probe is allowed to do to the machine it
measures — and it has cost four vacuous results this session (one of which was cited as a cause for a day), a
crash-loop worth of "data", and two near-misses on the measurement machine itself. Nine changes below, ordered by value per unit
of cost. Nothing here is a rewrite; most are tens of lines in already-written drivers.

## Top five, if nothing else gets done

1. **A purity gate**: every instrumented run must be hash-identical to the same run uninstrumented (§1).
2. **A known-answer test per instrument**, sourced from the authority DB, that fails when the instrument is
   broken (§2). The `$0630 → $C0014C–$C00176` anchor is exactly this shape and it is the only reason the watch's
   broken PC column was caught.
3. **A run manifest per run** — binary id, fork SHA, lock digest, argv, env, input hashes, output digests (§3).
4. **Failure-loud resource acquisition**: no tool may silently change mode because a port was taken (§4).
5. **Waivers enumerated with counts, default exact** — the mask absorbed 82.5% of one corpus's "clean" verdicts
   before anyone had a number for it (§7).

## 1. Instruments must be provably pure, and purity must be a gate

**Observed.** The interpreter write-watch reads the *old value of the address being written* for every store
whenever any watch is armed (`runner/src/snes/interp816.c:101-104`). In this core that read has side effects:
`snes_readBBus` on `$2180` does `ret = snes->ram[snes->ramAdr++]; snes->ramAdr &= 0x1ffff;`
(`runner/src/snes/snes.c:498-501`), and the matching write advances the same pointer (`:508-530`). So one
`STA $2180` became *read then write* = two advances: every byte landed one address late. FF6 moves data to WRAM
through `$2180` everywhere (`external/ff6/src/field/reset.asm:670` decompression, `field/map.asm:1710`,
`field/obj.asm:744`, `field/text.asm:64`, `btlgfx/decomp.asm:42`), and an armed run died at frame 61
(`[brk] architectural BRK at $00:0007`, `[ppu] *** WILD STACK: frame 61 ***`). `$2140-$217F` reads also lock and
re-sync the APU (`snes.c:480-492`); `$2100-$213F` reads reach `ppu_read` and latch on `$2137/$213C/$213D`.

**Practice.** A probe either cannot affect guest state, or its effect is measured and bounded. Reading memory that
the guest can observe is not a read-only operation.

**Change.**
- Purity by construction: test armed-ness *before* touching memory; never re-read a byte the interpreter already
  holds (the RMW path has the old byte in a register — pass it); never map a store record onto an MMIO address.
- **Add a gate**: run the same config twice, instrumentation off and on, and require identical guest-state hash
  chains at every checkpoint. Roughly one extra pair run per instrument change, and it subsumes a whole class of
  future probes (traces, counters, profilers).

**Acceptance.** With the watch armed on eight WRAM offsets, `armed` and `unarmed` state chains are equal for
≥2,000 frames; the frame-61 death disappears.

## 2. Every instrument ships a known-answer test from an independent source

**Observed.** The writer table's PC column read `$000005`/`$000007` — a BRK vector — on 7,065 of 7,072 records and
nothing in the pipeline noticed; the numbers were one step from being used to justify a mask change. What caught
it was an *independent* anchor: the authority DB places the documented writers of `$0630–$0632` at
`reset.asm:153-170` = pc24 `$C0014C–$C00176`.

**Sequel, same day.** That anchor was correct but **incomplete**. After the perturbation fix, a 20,000-frame run
produced three `$0630` PCs *outside* the range, and all three turned out to be genuine writer sites: an indexed store
in the world-map rotator (`world/rotate.asm:921`, base `$05BC` + `$74`) and two block copies
(`world/init.asm:1436`, `:1420`). A static sweep of the authority showed why no closed list exists from direct
stores alone — 38 `abs,X/Y` candidates and 35 block-copy sites reach the same offsets, and `$F230`, `$15DC` and
`$15E0` have **no direct or indexed writer at all**. The check therefore became a *cited writer set* per offset,
with an uncited offset reported `UNCHECKED` and never a pass. The general lesson: a known-answer test needs its
answer to be **complete**, not merely correct — otherwise a correct instrument fails its own gate and the honest
reader is pushed toward doubting the right thing. Doc 42 §24.4.

**Practice.** An instrument is not "working" because it produces output; it is working because it reproduces a
value known from somewhere else.

**Change.** For each probe, define one KAT: a documented writer, a documented read, a documented counter. Source
it from `authority/ff3_us_v1.1.authority.json` (`instructions[].source` is `basename:line`, `pc24` the address) or
from the disassembly. Run it in CI. **Require the KAT to fail when the instrument is disabled or perturbed** —
otherwise it is decoration.

**Acceptance.** `$0630` records name PCs inside `$C0014C–$C00176`; disabling the publish makes the KAT fail.

## 3. An artifact must carry the configuration that produced it

**Observed.** The cp-3368 dump pair had to be withdrawn because no recorded configuration reproduced it (the
run's own log was turbo-only with no `ff3-input`). pt1/pt2 of the playthrough were void for a relative
`FF3_INPUT_FILE` — an idle boot that still "ran". The 7,072-record log's driver had to be reconstructed by
forensics on deleted files, and it turned out the driver could not have produced it (§4).

**Practice.** A measurement and its configuration are one artifact. If a later session cannot answer "what exactly
produced this file?", the file is not evidence.

**Change.** Every driver writes `<out>.manifest.json` beside its outputs: binary path + md5 + **embedded build id**
(§8), fork SHA and pin, `port/gen.lock` digest, argv, the relevant env (not the whole environment), ROM sha256,
input movie sha256 + offset, stride/checkpoint count, script path + content hash, and the digests of what it
wrote. Gates and parsers read the manifest and refuse to compare artifacts whose provenance fields disagree.

**Acceptance.** A future "was this run valid?" question is answered by reading one file, and the corpus scripts
can reject a mismatched pair before comparing a single byte.

## 4. Drivers must prove they drove, and must never silently degrade

**Observed.** Both `run2.sh` and `run3.sh` launch with `--cosim --cosim-port N`. Neither flag exists: the binary
prints `unknown option: --cosim` plus usage and exits. Cosim is compiled in (`common_rtl.c:960-968` calls
`cosim_init()` unless `SNES_COSIM_OFF` is set), configured from `SNES_COSIM_PORT`/`SNES_COSIM_STRIDE`
(`cosim.c:111-140`), and **blocks in `accept()`**. The run that produced the session's watch data free-ran
*accidentally* — `build/port-watch-run.log:22` is `[cosim] bind(4500) failed`, because a stale host still held the
port — and was paced at 35.97 fps with no turbo. Two of my own attempts ended as usage dumps while reporting
"done".

**Practice.** Fail loud; never fall back to a different mode because a resource was unavailable, and never
hand-roll an invocation from memory.

**Change.**
- Make the bind failure fatal when `SNES_COSIM_PORT` was explicitly requested, or print a `MODE=free-run` banner
  the driver must echo and validate against what it asked for.
- Drivers print `argv`, the env subset, and `MODE=` at start; the manifest (§3) records them.
- One shared `run_host.sh` used by every driver, with a `--selftest` that asserts the flag/env contract and exits
  non-zero on drift. Scripts that cannot run must fail before spending 200 seconds.

**Acceptance.** `bash run3.sh` (or its replacement) either drives the host or exits immediately with a named
reason; no run is ever produced by a fallback nobody chose.

## 5. Tests must be able to fail

**Observed.** The mask-absorption ledger was mutation-tested four ways and two of those mutations found real
defects — that is the standard this repo sets. By contrast the watch harness reports **48/48 passed** while the
tool corrupts the guest, because its bus is `bus_read = MEM[adr & 0xFFFFFF]`: a pure array read, structurally
incapable of expressing the very side effect that breaks the run.

**Practice.** A test that cannot fail for the bug in question is not evidence of absence.

**Change.** (a) Extend the watch harness with a bus read that has an observable side effect (counter) and assert
that an unarmed store performs **no** read; (b) document a 5-minute mutation recipe for new counters/guards and
require each new instrument test to ship with the mutation that makes it red.

**Acceptance.** The new purity test fails against the current `interp816.c` and passes after the fix.

## 6. The comparison surface must be pacing-invariant, or pacing must be specified

**Observed.** §15 of doc 42 records a guest-visible divergence on a 40-frame clock (`$7E:000A`), and the
`paced_mmio` setting (`all|writes|off`) changes guest-visible state; runtime-only bisection across `42fcc219` is
impossible *because* host pacing couples into the comparison. The coordinator already carries a master-cycle
ruler (`mcyc`) next to each checkpoint.

**Practice.** A differential test's key must be guest-intrinsic (instruction boundary or master cycle); any knob
that changes guest-visible state is part of the specification, not a build flag.

**Change.** Key checkpoints on the ruler where the model permits, keeping the frame index as a label; promote the
scored clock test from experiment to gate; and if `paced_mmio` remains tunable, bound its divergence budget and
record which side is authoritative. `[INFERENCE]` this is the deepest item here — it decides whether codegen
bisection can be made runtime-only again.

## 7. Waivers enumerated, cited, counted — default exact

**Observed.** 82.5% of `phase38k`'s checkpoints differed only inside the committed mask, i.e. printed "clean"
while RAM differed; the ranges had no writer citation and were described as dead stack. the mask-absorbed counter MR now prints
per-range `compared`/`absorbed`/earliest-absorbing-checkpoint, and the offline counter reproduces 311 / 325 / 0.

**Practice.** Compare exactly by default; every exclusion carries evidence and a number; a run end prints the
totals it waived.

**Change.** Finish what the mask-absorbed counter MR started: replace blanket ranges with individually cited bytes (or demonstrated
non-writers), and fail a gate whose absorption exceeds a budget. Keep the ledger printing on green runs.

**Acceptance.** A green gate run states, in its own output, the maximum it could have absorbed and what it did.

## 8. Provenance must be embedded in the artifact, not inferred from the tree

**Observed.** The pins file said `3dbf8bd2` while the vendored checkout sat on an unmerged branch commit; binaries
were attributed to "the pinned fork" they were not built from; `port/gen.lock` now records checkout-vs-pin as two
distinct facts with a loud MISMATCH line — good, but it validates the *tree*, not the *binary*.

**Practice.** Artifacts self-describe; a consumer refuses mismatches.

**Change.** Embed fork SHA + gen-lock manifest digest + emit recipe into the binary, print them at startup, and
have every gate write them into the run manifest (§3) and refuse to compare binaries whose embedded provenance
disagrees with their manifest or with `external.pins`.

**Acceptance.** No binary can be used in a gate without printing which source and emit recipe produced it.

## 9. Resource discipline and long-run economics

**Observed.** Oversubscription (a wide corpus run + 2 hosts + 2 paced playthroughs) pushed a co-sim from
~11 s/checkpoint to ~40 s and turned a 5-hour job into ~2 days; a stale orphan host ran 4¼ hours at ~100% of a
core while the census reported `hosts=0` (the census has since been fixed and proven with a compiled stand-in);
another stale host held port 4500 and silently changed a later run's mode (§4).

**Practice.** One heavy job at a time, measured; resource acquisition asserted; long jobs resumable.

**Change.** Launch scripts take a lockfile and refuse to run while the census is non-zero; keep the census
regression test; record wall-clock per job; and implement snapshot-resume segmentation (the fork capability the
project already identified) so a full-playthrough gate is minutes rather than hours.

**Acceptance.** Two long jobs never overlap; a stalled orphan is visible within one census call; the playthrough
gate fits in a coffee break.

## 10. Delegation contract

**Observed.** ~12 delegated-run "green/absent/clean" claims were wrong or unsound this session, and two of *my own*
citations to the delegated runs were wrong; delegated runs share the parent's cwd, so relative paths have silently landed in a
sibling worktree.

**Keep.** Absolute paths everywhere; evidence artifacts over assertions; independent re-verification of every
claim; "prove the instrument was active"; never kill by pattern — all of these earned their place.

**Add.** The §3 manifest requirement applies to delegated-run reports (attach path + digest); every brief is checked
against the tree before it is sent (cheaper than the round trip that corrects it); and any claim that would change
a gate must arrive with a re-derivable artifact, not a summary.

## 11. What is already good and should be protected

- **Withdrawal discipline.** cp-3368 was retired with banners in five places while keeping the analysis — the
  honest default for evidence that cannot be regenerated.
- **ADRs with measured tables** and the rule that quotable evidence must be regenerable.
- **Determinism and provenance**: two generation runs must agree; the lock records checkout and pin separately.
- **Mutation-tested counters** and independent parsers (`build/bisect/watch_analyze.py`, exit 2 on "no records").
- **Observability-only changes** (the ledger is silent without `--ram-mask`, changes no verdict).
- **Clean-room hygiene**: no ROM bytes in docs or context, enforced by `tools/check-no-rom.sh`.
- **Sequencing**: "root-cause the divergence first; coverage is parked" is the right call and held under pressure.

## 12. One job that would have saved this session

A single CI job — call it *instrument contract* — that for any probe change: builds the pinned tree; runs the KAT
(§2); runs the armed/unarmed invariance pair and requires equal state chains (§1); asserts the activation lines
and the manifest (§3, §4); and mutation-tests the probe's own test (§5). The watch's three defects were found by
careful reading over several hours; this job finds all three in about twenty minutes, on every future change.

## 13. Technical-strategy observations (beyond measurement)

These are about what the project is measuring and how the gate is priced, not about how carefully it is measured.
Marked `[INFERENCE]` where they are judgement rather than observation.

1. **"Interpreted fraction" is a symptom metric; pair it with a cause budget.** `1.0781%` tells the project how
   much work remains but not which work or whose. The repo already has the machinery to bucket it by cause (the
   tier-2 capture manifest join). `[INFERENCE]` The concrete improvement: the gate prints interpreted
   instructions **by cause class**, each class has an owner and a target, and the phase exit criterion becomes
   "no class above zero" rather than "one global percentage below a threshold". A percentage invites shrinking the
   denominator (more LLE fallbacks) as much as fixing the numerator.
2. **Price the gate in two tiers.** A full-playthrough co-sim is ~6 h of machine time at the measured reference rate;
   that cannot be the per-commit gate. `[INFERENCE]` Make the per-commit gate a *windowed* run (a stated frame
   window, the same window as the last known-good run) whose verdict is regression-relative, and keep the full
   playthrough as a scheduled job whose output is the cause-budget table. Both write §3 manifests, so a windowed
   result is never mistaken for a global one — which is the mistake that produced cp-3368's artifact.
3. **Make the reference cheap before making the comparison clever.** The reference side dominates cost
   (measured 21.4 f/s paced, 40.9 f/s turbo, versus 161 f/s for the interpreter reference that diverges and is
   therefore unusable). `[INFERENCE]` Snapshot-resume segmentation is the only lever that changes the order of
   magnitude here: with a load-state entry per segment, N pairs run across the available cores and a full playthrough
   becomes minutes. Until that exists, every "let us just re-run the playthrough" decision costs a session, and that
   cost is what makes people accept weak evidence instead.
4. **Every masked byte should have an owner.** The divergence family (`$0630`, `$15xx`, `$000A`, `$F230`) is
   currently "waived", which is an absence of information, not a decision. The writer table (once the instrument
   is trustworthy) converts each byte into one of three verdicts: our codegen's fault, the reference's fault, or
   expected non-determinism — and only the third may be masked, with the count printed. `[INFERENCE]` That is the
   difference between a gate that is green and a gate that is *right*.

## Appendix: the failure record this review is drawn from

| # | What failed | How it was caught | Cost |
|---|---|---|---|
| 1 | Watch PC column = BRK vector (`$000005`) | Independent PC anchor from the authority DB | Writer table withheld |
| 2 | `g_interp_watch_frame` never assigned | `grep` over the fork | Frame column meaningless |
| 3 | Watch read perturbs MMIO (`$2180` port advance) | Reading the core's read handlers | Armed runs invalid; frame-61 death |
| 4 | `--cosim` flag does not exist; drivers never ran | Running the binary | A run's provenance misattributed |
| 5 | Run free-ran because a stale host held port 4500 | Reading the run log's own first lines | Paced, uncoordinated "socket" run |
| 6 | Census blind to a host holding a superseded binary | Cross-checking `memwatch.log` against the census | 4¼ h of a core invisible |
| 7 | Stray-kill parsed `ppid=` as a host process id | Kernel refused to signal the shell's ancestor | One step from killing the session |
| 8 | cp-3368 dump pair unreproducible | Faithful re-runs at two strides | A "named cause" withdrawn |
| 9 | Mask absorbed 82.5% of "clean" verdicts | Offline diff of already-captured pairs | Now counted, was unbounded |
| 10 | `run_variant.sh` tested a file with `-d` | Reading it while chasing a slow rebuild | Every variant paid a full rebuild |
| 11 | Anchor range for `$0630` was a subset of the real writer set | A 20,000-frame run, then decoding the three extra PCs against the authority | One scare on a *correct* instrument; the check re-founded as a citation table |
