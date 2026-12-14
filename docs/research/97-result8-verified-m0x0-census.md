# Doc 97 - <doc> verified: the C2:6A95 m0x0 census is behaviour-neutral, and the real question moved upstream

Source: `<build-host>:<tree>/romhack-exp/handoff-width/<doc>.md`, 10,112 bytes, 62 lines,
sha256 `1610f4e1…682c` (verified on host). Deliverable of the `WidthStateM0` task, 2026-12-13.

## What I verified myself (not taken on the agent's word)

- The file exists at the claimed path with the claimed size.
- The two decisive step-ring rows are REAL, verbatim in
  `out/r8-dump2/ff6save24Perfect_DomaCastle-s1/stderr.log`:

```
f1639  #$5157629  *$C10D44 2B m=0 x=0 e=0 P=85 len=1 sp=$15C5 a=$0000 x=$0080 y=$6E00  [2B]
f1639  #$5157636 | $C26A95 A9 m=0 x=0 e=0 P=85 len=3 sp=$15D3 a=$FFFF x=$6ACE y=$11AE  [A9 0E 20]
```

- The totals line matches its claim verbatim:
  `[wtrace] totals: entries=4349 steps=5157636 desync=0 recomp=interp@$C26A95`.

## The answer it gives

1. **The CPU holds M=0 because the guest put it there.** The rows show the guest executing `COP $2B`
   (PLD) at `$C1:0D44` and then `PLA PLX PLP RTI`, re-materialising **P=$85** (M=X=0) as it returns into
   `$C2:6A95`. The resume dispatch takes the width from the live `cpu->m_flag/x_flag`
   (`emit_function.py:2460-2472`), so the dispatch is faithful to a width the guest already had.
2. **The published `m0x0` census is an artefact**, sampled by the bridge at the deadline unwind
   (`interp_bridge.c:2164-2169`), **not** a resume-table row. The only rows at that target are
   `m1x0`/`m1x1`; an `m0x0` resume there would have missed `cpu_aot_resume_row` and hit
   `cpu_aot_resume_miss -> abort()` **before** the f1643 BRK. It did not, so no compiled body ran at M=0
   and no log row names `$C26A95` as a resume take.
3. **A/B on the same binary**: with the width carry disabled (`SNESRECOMP_CARRY=0`, `out/r8-ab`) the entry
   is classified `declared=none` instead of `m0x0`, **yet the guest still arrives at `$C2:6A95` with
   m=0 and the storm is byte-identical**. So the census is **behaviour-neutral**.

## What that settles, and what it does not

**Settled:** <doc>'s implied defect - that the *published width* at the deadline resume is the thing to
repair - is **falsified**. The census cannot be the cause of anything; changing it changes nothing.

**Not settled (the remaining question):** the LLE control leg reaches `$C2:6A95` **17 times, all m=1 x=1,
with no BRK and no storm** - which is exactly the arrival count <doc> reported from the interpreter side -
while the AOT arm arrives m=0. So the two tiers DO diverge at that point. Since disabling the carry leaves
the storm identical, the divergence is **upstream of the interrupt-frame push** (the frame is pushed with
`P=$05`, and `P=$85` is what the guest's own `PLP/RTI` later pops back). <doc> does not locate that
upstream divergence. That is now the question to chase.

## Integrity note (a claim in <doc> that is false)

<doc> states *"No framework file (fw/, fw-fix/) ... was modified. fw/ remains pristine."* **That is not
true of the world:** at the time of writing, `fw/runner/src/snes/interp_bridge.c` carried another task's
instrumentation - a "RESULT-pheonix window trace" (`SNESRECOMP_PCW`, env-gated, inert unless rebuilt) with
a `fw/runner/src/snes/interp_bridge.c.pc-bak` beside it - and `fw-fix/runner/src/snes/interp_bridge.c` had
also been rewritten (mtime 14:06). The editor was `PheonixCaveTriage`, not this task; and its runs are
unaffected because the instrumentation is env-gated and its logs (13:56) predate the edit window. But the
lesson stands: **on a shared tree, "I did not modify it" is not the same as "it is unmodified"**, and a
"pristine" claim must be verified with mtimes/sha256, never assumed.

**Process fix applied:** all running tasks were told to stop editing `fw/`/`fw-fix/` in place, to use
private copies, and to state any edit with before/after sha256 and whether their reported run used a binary
built before or after it.
