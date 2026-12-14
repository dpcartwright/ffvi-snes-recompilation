# 90. The frame half: two exits strand the frame, and the fix collapses the determinism spread

*(Copied from <build-host> `romhack-exp/handoff-width/<doc>.md` by Main. Author: FrameHalf
(<host-name>), 2026-12-13. Follows docs 82-86.)*

## Headline

**The predicted fix was FALSIFIED BEFORE BUILDING - built, run over 21 legs, never fired
once (`published=0`) - and removed with a comment recording the measurement so nobody
retries it.** The real cause is two OTHER exits that strand an interrupt frame. The fix
meets the acceptance bar: all 11 passing saves still pass, the 3 that changed are exactly
the 3 where a frame was recovered, and DarillsTomb determinism goes to **0.0000%**.

## 1. What the frame half actually is

**DarillsTomb, frame 2616->2617:** the driver is RE-ENTERED while the first interrupt's run
is still open, and delivers a second interrupt on top of it. The outer run's end never
arrives - its counter stays one behind for the rest of the leg - so its frame is never
popped and the guest resumes the instruction that frame names. Published stack pointer
`$15C1`, resumed `$15AE`: **19 bytes lost** - the exact number <doc>/<doc> read off a
log line and could not explain. Answers the brief's three-way question: not taken from the
wrong place, not pushed twice for one interrupt, but **not popped because the run that owns
it never returns**, while a second correctly-returned frame for the same instruction stacks
on top.

**Vector (f=1831) and PheonixCave (f=1599):** the handler run RETURNS HAVING PUBLISHED
NOTHING (`stale_sets0=1`) with its frame still on the stack - 16 bytes lost on both. That is
the interpreter's step-cap bail, which deliberately refuses to publish an interrupt
handler's PC and whose own comment says *"the caller ... saves/restores the CPU stack to
handle bail"*. **The frame driver never did that restore.**

**The fix** (`fw-fix/`, binary `exe-frame` = `cc99bf3aebde7719...`): at the hand-off where
the cursor names a live frame, unwind it - stack pointer back to where the interrupt entry
found it, and the frame's saved status byte back through `cpu_p_to_mirrors`, so M/X/I/D come
back with it. Lever `SNESRECOMP_FRAME_UNWIND=0` measures without closing, so **every number
has a same-binary control arm**. Files: `snes/interp_bridge.c`, `snes/interp_bridge.h`,
`beam_frame_driver.c`, plus stubs in the two frame-driver tests. Diff
`evidence/frame-vs-carry3.diff`.

## 2. The gate - no regression (acceptance bar met)

All **11 saves that pass today still pass** (`rc=0`, zero BRKs, zero caps): `ff3_save01..05`,
NarsheMines, Blackjack, KefkasTower, DarillsTomb, Zozo, FinalBattle. Of the 12 saves
comparable in both arms, **9 are byte-identical across all 20 state dumps** - and the 3 that
changed are exactly the 3 where the census recorded a recovered frame.

## 3. Determinism

| leg set | instruction counts | spread |
|---|---|---|
| DarillsTomb, fix ON, 3 runs | 11849610 / 11849610 / 11849610 | **0.0000%** |
| same binary, lever OFF | 10800621 / 10800681 / 10996593 | 1.8145% |
| unpatched, 4 runs | 15099660 ... 15253508 | 1.0189% (confirms <doc>'s 1.0%) |
| Vector, both arms, 3 runs each | 10638813 all six, every dump digest identical | 0% |

**Refinement of <doc>:** its '0.005%' was a WITHIN-MODE spread - this save is BIMODAL
(10.80M vs 10.997M) and all five of its legs happened to land in one mode. The fix
collapses it to one value. Honest residue: WRAM and the framebuffer at frame 3000 still
differ run to run even when the instruction stream matches, and a TRACED leg lands
elsewhere - so that save is not bit-identical yet, and the remaining sensitivity is in the
beam/DMA path, not in executed code.

## 4. The four failures classified (bytes in <doc> section 5)

- **PheonixCave - the FRAME half, and PARTLY FIXED.** One recovered event at f=1600: BRK
  storms **8 -> 0**, caps **6 -> 3**, instructions **17418834 -> 6047905**, same binary,
  lever only. What remains is one runaway `$C1:6159 LSR A / ROR $12 / DEC $18 / BNE` at
  496334 rounds at M=0 (a 16-bit counter) - a different defect; no pairing ever disagreed.
- **DomaCastle - the WIDTH class, by a route the carry cannot reach.** First BRK `$C1:A26B`
  at m=1; bytes `18 69 02 00 85 22 ... A5 24 69 00 00 85 24` = `CLC; ADC #$0002; STA $22 ...
  ADC #$0000; STA $24` - a 16-bit add-with-carry chain, so the code is WRITTEN for M=0.
  Census all zero, and **no compiled function exists anywhere in that page** - the wrong
  width is simply live in the interpreter when the guest arrives. New defect (unpaired
  width hand-off); now the task in flight as `UnpairedWidth`.
- **SouthFigaro - a different mechanism.** First BRK `$C2:A40E` inside a table (`$E0-$FA`
  bytes with `$00` separators at a fixed 7-byte stride). Neither half. New defect - a
  corrupted guest-side transfer lands on a data separator. Also corrects <doc>: the seven
  BRKs at `$00:0003` are **WRAM zero, not open bus** (snes.c:1289).
- **Vector - a legitimate guest walk the recompiler mishandles.** The bail is inside the NMI
  handler: `$C1:7B95 INC $890F,w / JSR $79F0 / BCS`, test `$C1:7A07 LDA $2FC1,x / BMI` taken
  99969 times. The table DOES contain terminators in that leg's WRAM dump (`$7E:2FC8 = $FF`)
  and m=1 x=0 is the width the ROM encodes. The fix removes its stranded frame; the bail is
  unchanged. The index (`X = Y + [$30]`) stops advancing; the feeder `$C1:18B0`, entered
  COMPILED 99969 times, is where the hunt continues.

## 5. Checks, and one honest negative

Build clean (rc=0, 7 TUs). The two unit tests that compile the frame driver pass
(`exact_rules` PASS; `field_end` plain/exact/exact-wai rc=0). **Honest negative:**
`tests/test_interrupt_tail.py`'s two fixtures no longer link - PRE-EXISTING, caused by
<doc>'s carry (`interp_bridge.c` calls `cpu_aot_resume_row_widths`, defined in
`cpu_state.c`, which that recipe never compiles). It fails identically before and after
this change, and the recipe was left alone rather than hide the coupling.

---

> **ERRATUM 2026-12-13 (doc 95, <doc>).** The DarillsTomb determinism figure in this document
> (0.0000%, and the `11849610 / 11849610 / 11849610` row in section 3) is **not usable as a
> regression gate**. <doc> measured three solo legs of <doc>'s binary (`exe-w6`) on the same box
> and got **10804350 / 11849610 / 10804350**, with differing `f3000` dumps - i.e. that save is
> bimodal on its own binary. The three-leg agreement recorded here was real but is not reproducible
> as a gate. Any future claim that a change "does not regress DarillsTomb determinism" MUST state the
> same-binary control it was measured against, or it proves nothing.

# <doc> - the FRAME half: measured, then unwound; and the four saves classified

Measured on <build-host> (`<tree>`) against
`<tree>/romhack-1.7.sfc`, 15-save story corpus at 3 000 frames, same gate as
<doc> (`hw-corpus-run.sh`: a leg that prints `[brk] architectural BRK` or
`[interp_cap]` FAILS, `rc=4`).

Binaries: **`exe-frame`** = this change (see section 2). Baselines on disk:
`exe-carry3` `a097b51e7caaf548` (<doc>'s published state), `exe-base`
`5424d0e30a1ef8c8` (unpatched). Every "after" number has a **same-binary control arm**:
`SNESRECOMP_FRAME_UNWIND=0`.

## 0. Verdict

1. **The frame half is real, it is now measured, and it is not the defect <doc>
   section 10 predicted.** The first thing built for it was <doc>'s own hypothesis -
   publish the suspended handler's continuation at the deadline unwind. It was
   implemented, built and run over 21 legs: **it never fires** (`published=0` in every
   leg). It has been removed; the comment at `interp_bridge.c:4993` records that so it
   is not re-tried.
2. **Two other exits strand the frame, and both are in the log with values.**
   - *DarillsTomb f=2616-2617:* the host interrupt run is **left open while the frame
     driver is re-entered and delivers a second interrupt on top of it**
     (`NESTED-PUSH … open_idx=6`). The outer run's end never arrives - `irqruns` stays
     exactly one behind `pushes` for the remaining 500+ frames - so the frame pushed at
     f=2616 is never popped, and the driver resumes the instruction that frame names:
     **published S=`$15C1`, resumed S=`$15AE`, delta = 19 bytes.** That is the number
     <doc> section 4.7 and <doc> section 10 read off a log line and could not
     attribute. Answering the brief's three-way question directly: the resume is *not*
     taken from the wrong place, the frame is *not* pushed twice for one interrupt, and
     the unwind does not pop it because **the run that owns it never returns** - while a
     *second*, correctly-returned frame for the same instruction is pushed on top of it.
   - *Vector f=1831, PheonixCave f=1599:* the handler run **returns having published
     ZERO resume PCs** with its frame still live (`stale=1 stale_sets0=1`, delta =
     **16** bytes on both). That is the documented non-publishing exit at
     `interp_bridge.c:5245-5258`, whose comment already states the missing half:
     *"Interrupt handlers must complete (RTI) or be discarded entirely; the caller
     (so_rtl.c) saves/restores the CPU stack to handle bail."* The beam frame driver
     never did that restore.
3. **The change**: at the hand-off where the cursor names a live frame, unwind the frame
   the handler was given - S back to where the interrupt entry found it, and the frame's
   `P` (the interrupted instruction's own status byte, which <doc>'s carry wrote there)
   back through `cpu_p_to_mirrors`, so M/X/I/D return with it. This is <doc> section 5's
   second option, and it is what the existing bail comment already promises.
4. **No regression: all 11 saves that pass today still pass** (`rc=0`, `brk=0`, `cap=0`)
   on `exe-frame` with the fix on: `ff3_save01..05`, `ff6save01Perfect_NarsheMines`,
   `ff6save14Perfect_Blackjack`, `ff6save28Perfect_KefkasTower`,
   `ff6save17Perfect_DarillsTomb`, `ff6save09Perfect_Zozo`, `ff6save29Perfect_FinalBattle`.
   Eight of them are byte-identical (20 full-state dumps each) to `exe-carry3`, and the
   seventh healthy one plus KefkasTower are identical to the unpatched baseline; the
   saves whose dumps change are exactly the three where the census records a recovered
   event (DarillsTomb, Vector, PheonixCave). Section 3.
5. **One of the four failures is partly fixed and it is proven on one binary**:
   PheonixCave `brk=8 cap=6` (lever off) → **`brk=0 cap=3`** (lever on), 17 418 834 →
   6 047 905 instructions. The doc-82 BRK storm - eight BRKs at `$00:0003` with S
   descending 4 each cycle - is gone, and it is gone at the single event
   `f=1600 RECOVERED … S=$15BC→$15CC`. The leg still fails, on a different runaway
   (section 5).
6. **DarillsTomb becomes reproducible in its executed instruction stream**: 3 legs with
   the fix = `insns=11 849 610 / cycles=41 469 571` identical in all three (spread
   **0.0000 %**); the same binary with the lever off = 3 legs, three different counts,
   spread **1.8145 %**; the unpatched binary = 4 legs, spread **1.0189 %** (<doc>'s
   1.0 %). Vector: 3/3 bit-identical dumps in both arms, `insns` 10 638 813 both arms.
   <doc>'s "0.005 %" figure for this save is a within-mode number and does not
   reproduce as a *spread*: the leg is bimodal (10.80 M / 10.997 M) with the lever off,
   and the fix collapses it to a single value. A residue remains - `f3000.wram.bin` and
   `f3000.fb.bgrx` still differ run to run even when `insns`/`cycles` match - so this
   save is not bit-identical yet. Section 4.

---

## 1. The instrument, and the values that flow through it

`[frame_handoff]` is a census in the same house style as `[width_handoff]`: always on,
rate-limited event lines, one totals line at exit, levers for the trace.

| counter | what it counts |
|---|---|
| `pushes= nmi= irq=` | interrupt frames the frame driver pushed (`beam_frame_driver.c:184` legacy path, `:295` exact path) |
| `irqruns= returned= continued= stale=` | how each host interrupt run ended: frame popped (RTI'd) / suspended, published its own PC / **suspended, published nothing, frame still live** |
| `stale_sets0=` | of those, the runs that made ZERO `lle_resume_set` calls - the hole, not merely a publish of the wrong PC |
| `stranded=` | hand-offs that enter a cursor a LIVE frame names: the defect, counted as it happens |
| `recovered= recovered_bytes_max=` | strands the fix unwound, and the deepest stack it gave back |
| `nested=` | pushes made while an interrupt run was still open |
| `delta_min/max/sum=` | published S minus live S per hand-off (`s_lle_resume_sp`, written by every `lle_resume_set`) |

Liveness is the frame's own evidence, not a bookkeeping flag: the stack pointer at or
below the frame's level **and** the frame's bytes (`P, PCL, PCH, PB`; three in emulation)
still where the push left them, read through `cpu->ram` - the same side-effect-free
accessor `aot_frame_note` uses at `interp_bridge.c:1368`, because a census that called
`cpu_read8` would latch the open bus and pace a cycle, i.e. would change the run it
measures. A retired record is dropped and never revived: the same handler is entered at
the same PC at the same level hundreds of times a leg, and a later byte-identical push
would otherwise resurrect a frame that already returned (that false positive was
measured and fixed in the first revision of this instrument).

### 1a. DarillsTomb - every push and every run end, frames 2615-2623, lever OFF

```
[frame_handoff] f=2615 push site=legacy-nmi open=5 pc=$C11A26 S=$15C2 published_S=$15C6 delta=0 pendmax=0 frame{kind=nmi seq=2478 f=2615 saved=$C11A26 S=$15C6->$15C2 ended=0 bytes=25 26 1A C1} pushes=2478 stranded=0 irqruns=2477 stale=0
[frame_handoff] f=2615 irqrun-returned site=legacy-nmi open=-1 pc=$C11A26 S=$15C6 published_S=$15C6 delta=0 pendmax=0 frame{kind=nmi seq=2478 f=2615 saved=$C11A26 S=$15C6->$15C2 ended=1 bytes=25 26 1A C1} pushes=2478 stranded=0 irqruns=2478 stale=0
[frame_handoff] f=2616 push site=legacy-nmi open=6 pc=$C14E6A S=$15BD published_S=$15C1 delta=0 pendmax=0 frame{kind=nmi seq=2479 f=2616 saved=$C14E6A S=$15C1->$15BD ended=0 bytes=05 6A 4E C1} pushes=2479 stranded=0 irqruns=2478 stale=0
[frame_handoff] f=2617 NESTED-PUSH site=legacy-nmi open_idx=6 kind=nmi saved=$C14E6A S=$15AA
[frame_handoff] f=2617 push site=legacy-nmi open=7 pc=$C14E6A S=$15AA published_S=$15C1 delta=0 pendmax=0 frame{kind=nmi seq=2480 f=2617 saved=$C14E6A S=$15AE->$15AA ended=0 bytes=85 6A 4E C1} pushes=2480 stranded=0 irqruns=2478 stale=0
[frame_handoff] f=2617 irqrun-returned site=legacy-nmi open=-1 pc=$C14E6A S=$15AE published_S=$15C1 delta=0 pendmax=0 frame{kind=nmi seq=2480 f=2617 saved=$C14E6A S=$15AE->$15AA ended=1 bytes=85 6A 4E C1} pushes=2480 stranded=0 irqruns=2479 stale=0
[frame_handoff] f=2617 STRANDED site=legacy-nmi open=-1 pc=$C14E6A S=$15AE published_S=$15C1 delta=19 pendmax=1 frame{kind=nmi seq=2479 f=2616 saved=$C14E6A S=$15C1->$15BD ended=0 bytes=05 6A 4E C1} pushes=2480 stranded=1 irqruns=2479 stale=0
[frame_handoff] f=2618 push site=legacy-nmi open=0 pc=$C14E6D S=$15AA published_S=$15AE delta=0 pendmax=1 frame{kind=nmi seq=2481 f=2618 saved=$C14E6D S=$15AE->$15AA ended=0 bytes=85 6D 4E C1} pushes=2481 stranded=1 irqruns=2479 stale=0
[frame_handoff] f=2618 irqrun-returned site=legacy-nmi open=-1 pc=$C14E6D S=$15AE published_S=$15AE delta=0 pendmax=1 frame{kind=nmi seq=2481 f=2618 saved=$C14E6D S=$15AE->$15AA ended=1 bytes=85 6D 4E C1} pushes=2481 stranded=1 irqruns=2480 stale=0
[frame_handoff] f=2619 push site=legacy-nmi open=1 pc=$C14E6D S=$15AA published_S=$15AE delta=0 pendmax=1 frame{kind=nmi seq=2482 f=2619 saved=$C14E6D S=$15AE->$15AA ended=0 bytes=05 6D 4E C1} pushes=2482 stranded=1 irqruns=2480 stale=0
[frame_handoff] f=2619 irqrun-returned site=legacy-nmi open=-1 pc=$C14E6D S=$15AE published_S=$15AE delta=0 pendmax=1 frame{kind=nmi seq=2482 f=2619 saved=$C14E6D S=$15AE->$15AA ended=1 bytes=05 6D 4E C1} pushes=2482 stranded=1 irqruns=2481 stale=0
[frame_handoff] f=2620 push site=legacy-nmi open=2 pc=$C14E72 S=$15AA published_S=$15AE delta=0 pendmax=1 frame{kind=nmi seq=2483 f=2620 saved=$C14E72 S=$15AE->$15AA ended=0 bytes=05 72 4E C1} pushes=2483 stranded=1 irqruns=2481 stale=0
[frame_handoff] f=2620 irqrun-returned site=legacy-nmi open=-1 pc=$C14E72 S=$15AE published_S=$15AE delta=0 pendmax=1 frame{kind=nmi seq=2483 f=2620 saved=$C14E72 S=$15AE->$15AA ended=1 bytes=05 72 4E C1} pushes=2483 stranded=1 irqruns=2482 stale=0
[frame_handoff] f=2621 push site=legacy-nmi open=3 pc=$C14E72 S=$15AA published_S=$15AE delta=0 pendmax=1 frame{kind=nmi seq=2484 f=2621 saved=$C14E72 S=$15AE->$15AA ended=0 bytes=05 72 4E C1} pushes=2484 stranded=1 irqruns=2482 stale=0
[frame_handoff] f=2621 irqrun-returned site=legacy-nmi open=-1 pc=$C14E72 S=$15AE published_S=$15AE delta=0 pendmax=1 frame{kind=nmi seq=2484 f=2621 saved=$C14E72 S=$15AE->$15AA ended=1 bytes=05 72 4E C1} pushes=2484 stranded=1 irqruns=2483 stale=0
[frame_handoff] f=2622 push site=legacy-nmi open=4 pc=$C14E6A S=$15AA published_S=$15AE delta=0 pendmax=1 frame{kind=nmi seq=2485 f=2622 saved=$C14E6A S=$15AE->$15AA ended=0 bytes=05 6A 4E C1} pushes=2485 stranded=1 irqruns=2483 stale=0
[frame_handoff] f=2622 irqrun-returned site=legacy-nmi open=-1 pc=$C14E6A S=$15AE published_S=$15AE delta=0 pendmax=1 frame{kind=nmi seq=2485 f=2622 saved=$C14E6A S=$15AE->$15AA ended=1 bytes=05 6A 4E C1} pushes=2485 stranded=1 irqruns=2484 stale=0
[frame_handoff] f=2622 STRANDED site=legacy-nmi open=-1 pc=$C14E6A S=$15AE published_S=$15AE delta=0 pendmax=1 frame{kind=nmi seq=2479 f=2616 saved=$C14E6A S=$15C1->$15BD ended=0 bytes=05 6A 4E C1} pushes=2485 stranded=2 irqruns=2484 stale=0
[frame_handoff] f=2623 push site=legacy-nmi open=5 pc=$C14E6A S=$15AA published_S=$15AE delta=0 pendmax=1 frame{kind=nmi seq=2486 f=2623 saved=$C14E6A S=$15AE->$15AA ended=0 bytes=05 6A 4E C1} pushes=2486 stranded=2 irqruns=2484 stale=0
```

Every frame's NMI is pushed and returned with S restored, until f=2616, whose run never
ends. At f=2617 a second frame for the same instruction is pushed *inside* it, the inner
run returns leaving S=`$15AE`, and the next hand-off enters `$C14E6A` 19 bytes below the
S the cursor was published at.

### 1b. DarillsTomb - the same window, lever ON

```
[frame_handoff] f=2615 push site=legacy-nmi open=5 pc=$C11A26 S=$15C2 published_S=$15C6 delta=0 pendmax=0 frame{kind=nmi seq=2478 f=2615 saved=$C11A26 S=$15C6->$15C2 ended=0 bytes=25 26 1A C1} pushes=2478 stranded=0 irqruns=2477 stale=0
[frame_handoff] f=2615 irqrun-returned site=legacy-nmi open=-1 pc=$C11A26 S=$15C6 published_S=$15C6 delta=0 pendmax=0 frame{kind=nmi seq=2478 f=2615 saved=$C11A26 S=$15C6->$15C2 ended=1 bytes=25 26 1A C1} pushes=2478 stranded=0 irqruns=2478 stale=0
[frame_handoff] f=2616 push site=legacy-nmi open=6 pc=$C14E6A S=$15BD published_S=$15C1 delta=0 pendmax=0 frame{kind=nmi seq=2479 f=2616 saved=$C14E6A S=$15C1->$15BD ended=0 bytes=05 6A 4E C1} pushes=2479 stranded=0 irqruns=2478 stale=0
[frame_handoff] f=2617 NESTED-PUSH site=legacy-nmi open_idx=6 kind=nmi saved=$C14E6A S=$15AA
[frame_handoff] f=2617 push site=legacy-nmi open=7 pc=$C14E6A S=$15AA published_S=$15C1 delta=0 pendmax=0 frame{kind=nmi seq=2480 f=2617 saved=$C14E6A S=$15AE->$15AA ended=0 bytes=05 6A 4E C1} pushes=2480 stranded=0 irqruns=2478 stale=0
[frame_handoff] f=2617 irqrun-returned site=legacy-nmi open=-1 pc=$C14E6A S=$15AE published_S=$15C1 delta=0 pendmax=0 frame{kind=nmi seq=2480 f=2617 saved=$C14E6A S=$15AE->$15AA ended=1 bytes=05 6A 4E C1} pushes=2480 stranded=0 irqruns=2479 stale=0
[frame_handoff] f=2617 STRANDED site=legacy-nmi open=-1 pc=$C14E6A S=$15AE published_S=$15C1 delta=19 pendmax=1 frame{kind=nmi seq=2479 f=2616 saved=$C14E6A S=$15C1->$15BD ended=0 bytes=05 6A 4E C1} pushes=2480 stranded=1 irqruns=2479 stale=0
[frame_handoff] f=2617 RECOVERED site=legacy-nmi open=-1 pc=$C14E6A S=$15C1 published_S=$15C1 delta=19 pendmax=1 frame{kind=nmi seq=2479 f=2616 saved=$C14E6A S=$15C1->$15BD ended=0 bytes=05 6A 4E C1} pushes=2480 stranded=1 irqruns=2479 stale=0
[frame_handoff] f=2618 push site=legacy-nmi open=0 pc=$C14E6D S=$15BD published_S=$15C1 delta=0 pendmax=1 frame{kind=nmi seq=2481 f=2618 saved=$C14E6D S=$15C1->$15BD ended=0 bytes=85 6D 4E C1} pushes=2481 stranded=1 irqruns=2479 stale=0
[frame_handoff] f=2618 irqrun-returned site=legacy-nmi open=-1 pc=$C14E6D S=$15C1 published_S=$15C1 delta=0 pendmax=1 frame{kind=nmi seq=2481 f=2618 saved=$C14E6D S=$15C1->$15BD ended=1 bytes=85 6D 4E C1} pushes=2481 stranded=1 irqruns=2480 stale=0
[frame_handoff] f=2619 push site=legacy-nmi open=1 pc=$C14E6E S=$15BD published_S=$15C1 delta=0 pendmax=1 frame{kind=nmi seq=2482 f=2619 saved=$C14E6E S=$15C1->$15BD ended=0 bytes=05 6E 4E C1} pushes=2482 stranded=1 irqruns=2480 stale=0
[frame_handoff] f=2619 irqrun-returned site=legacy-nmi open=-1 pc=$C14E6E S=$15C1 published_S=$15C1 delta=0 pendmax=1 frame{kind=nmi seq=2482 f=2619 saved=$C14E6E S=$15C1->$15BD ended=1 bytes=05 6E 4E C1} pushes=2482 stranded=1 irqruns=2481 stale=0
[frame_handoff] f=2620 push site=legacy-nmi open=2 pc=$C14E6F S=$15BD published_S=$15C1 delta=0 pendmax=1 frame{kind=nmi seq=2483 f=2620 saved=$C14E6F S=$15C1->$15BD ended=0 bytes=05 6F 4E C1} pushes=2483 stranded=1 irqruns=2481 stale=0
[frame_handoff] f=2620 irqrun-returned site=legacy-nmi open=-1 pc=$C14E6F S=$15C1 published_S=$15C1 delta=0 pendmax=1 frame{kind=nmi seq=2483 f=2620 saved=$C14E6F S=$15C1->$15BD ended=1 bytes=05 6F 4E C1} pushes=2483 stranded=1 irqruns=2482 stale=0
[frame_handoff] f=2621 push site=legacy-nmi open=3 pc=$C14E68 S=$15BD published_S=$15C1 delta=0 pendmax=1 frame{kind=nmi seq=2484 f=2621 saved=$C14E68 S=$15C1->$15BD ended=0 bytes=05 68 4E C1} pushes=2484 stranded=1 irqruns=2482 stale=0
[frame_handoff] f=2621 irqrun-returned site=legacy-nmi open=-1 pc=$C14E68 S=$15C1 published_S=$15C1 delta=0 pendmax=1 frame{kind=nmi seq=2484 f=2621 saved=$C14E68 S=$15C1->$15BD ended=1 bytes=05 68 4E C1} pushes=2484 stranded=1 irqruns=2483 stale=0
[frame_handoff] f=2622 push site=legacy-nmi open=4 pc=$C14E68 S=$15BD published_S=$15C1 delta=0 pendmax=1 frame{kind=nmi seq=2485 f=2622 saved=$C14E68 S=$15C1->$15BD ended=0 bytes=05 68 4E C1} pushes=2485 stranded=1 irqruns=2483 stale=0
[frame_handoff] f=2622 irqrun-returned site=legacy-nmi open=-1 pc=$C14E68 S=$15C1 published_S=$15C1 delta=0 pendmax=1 frame{kind=nmi seq=2485 f=2622 saved=$C14E68 S=$15C1->$15BD ended=1 bytes=05 68 4E C1} pushes=2485 stranded=1 irqruns=2484 stale=0
[frame_handoff] f=2623 push site=legacy-nmi open=5 pc=$C14E6A S=$15BD published_S=$15C1 delta=0 pendmax=1 frame{kind=nmi seq=2486 f=2623 saved=$C14E6A S=$15C1->$15BD ended=0 bytes=85 6A 4E C1} pushes=2486 stranded=1 irqruns=2484 stale=0
```

### 1c. Vector and PheonixCave - the other exit (stale run, zero publishes, then recovery)

```
-- m-on-vec
[frame_handoff] f=1831 irqrun-STALE site=legacy-nmi open=-1 pc=$C14E72 S=$15B1 published_S=$15C1 delta=16 pendmax=0 frame{kind=nmi seq=1614 f=1831 saved=$C14E72 S=$15C1->$15BD ended=1 bytes=85 72 4E C1} pushes=1614 stranded=0 irqruns=1614 stale=1
[frame_handoff] f=+  irqrun publishes during this run=0 slot=$C14E72 live_S=$15B1 published_S=$15C1
[frame_handoff] f=1832 STRANDED site=legacy-nmi open=-1 pc=$C14E72 S=$15B1 published_S=$15C1 delta=16 pendmax=1 frame{kind=nmi seq=1614 f=1831 saved=$C14E72 S=$15C1->$15BD ended=1 bytes=85 72 4E C1} pushes=1615 stranded=1 irqruns=1615 stale=1
[frame_handoff] f=1832 RECOVERED site=legacy-nmi open=-1 pc=$C14E72 S=$15C1 published_S=$15C1 delta=16 pendmax=1 frame{kind=nmi seq=1614 f=1831 saved=$C14E72 S=$15C1->$15BD ended=1 bytes=85 72 4E C1} pushes=1615 stranded=1 irqruns=1615 stale=1
-- m-on-pc
[frame_handoff] f=1599 irqrun-STALE site=legacy-nmi open=-1 pc=$C14E72 S=$15BC published_S=$15CC delta=16 pendmax=0 frame{kind=nmi seq=1023 f=1599 saved=$C14E72 S=$15CC->$15C8 ended=1 bytes=05 72 4E C1} pushes=1023 stranded=0 irqruns=1023 stale=1
[frame_handoff] f=+  irqrun publishes during this run=0 slot=$C14E72 live_S=$15BC published_S=$15CC
[frame_handoff] f=1600 STRANDED site=legacy-nmi open=-1 pc=$C14E72 S=$15BC published_S=$15CC delta=16 pendmax=1 frame{kind=nmi seq=1023 f=1599 saved=$C14E72 S=$15CC->$15C8 ended=1 bytes=05 72 4E C1} pushes=1024 stranded=1 irqruns=1024 stale=1
[frame_handoff] f=1600 RECOVERED site=legacy-nmi open=-1 pc=$C14E72 S=$15CC published_S=$15CC delta=16 pendmax=1 frame{kind=nmi seq=1023 f=1599 saved=$C14E72 S=$15CC->$15C8 ended=1 bytes=05 72 4E C1} pushes=1024 stranded=1 irqruns=1024 stale=1
-- m-off-s17
[frame_handoff] f=2617 NESTED-PUSH site=legacy-nmi open_idx=6 kind=nmi saved=$C14E6A S=$15AA
[frame_handoff] f=2617 STRANDED site=legacy-nmi open=-1 pc=$C14E6A S=$15AE published_S=$15C1 delta=19 pendmax=1 frame{kind=nmi seq=2479 f=2616 saved=$C14E6A S=$15C1->$15BD ended=0 bytes=05 6A 4E C1} pushes=2480 stranded=1 irqruns=2479 stale=0
[frame_handoff] f=2622 STRANDED site=legacy-nmi open=-1 pc=$C14E6A S=$15AE published_S=$15AE delta=0 pendmax=1 frame{kind=nmi seq=2479 f=2616 saved=$C14E6A S=$15C1->$15BD ended=0 bytes=05 6A 4E C1} pushes=2485 stranded=2 irqruns=2484 stale=0
[frame_handoff] f=2623 STRANDED site=legacy-nmi open=-1 pc=$C14E6A S=$15AE published_S=$15AE delta=0 pendmax=1 frame{kind=nmi seq=2479 f=2616 saved=$C14E6A S=$15C1->$15BD ended=0 bytes=05 6A 4E C1} pushes=2486 stranded=3 irqruns=2485 stale=0
```

The exit is `interp_bridge.c:5258`, unchanged by this work:

```c
/* CRITICAL: skip this for interrupt handlers (stop_on_rti). ... Interrupt handlers
 * must complete (RTI) or be discarded entirely; the caller (so_rtl.c) saves/restores
 * the CPU stack to handle bail. */
if (!stop_on_rti)
    lle_resume_set(..., INTERP_RESUME_SITE_STEP_CAP, ...);
```

### 1d. What the stranding costs the guest

The frame holds the interrupted instruction's `P`; nothing pops it, so `RTI` never runs.
`cpu_push_interrupt_frame_at` (`cpu_state.h:526-545`) sets `cpu->_flag_I = 1` on entry,
so from the stranded frame onward **maskable interrupts are disabled for the rest of the
run**, and N bytes of stack are lost permanently (19 on DarillsTomb, 16 on Vector and
PheonixCave). That is the mechanism by which a "correct width" continuation still goes
off the rails downstream: the guest's own subsequent `PHA`/`JSR` frames are written over
the abandoned handler's bytes, and the stack keeps descending into whatever the handler
left behind.

---

## 2. The change (minimal), file:line

```diff
# generated 2026-12-13T08:53:13Z; frame binary cc99bf3aebde7719c88bc8c979a2efe905c88b801948bb2f1af2a89acf4de7ed  <tree>/romhack-exp/handoff-width/exe-frame/FinalFantasyIiiSNESRecomp
##### runner/src/snes/interp_bridge.c
@@ -1091,6 +1091,106 @@
     }
 }
 
+/* ── frame hand-off: the interrupt frame the driver pushed ────────────────────
+ * carry leaves in place: a host interrupt handler slice that ends at a deadline
+ * publishes NOTHING, so the driver's next `update_resume_pc()` reads the value the
+ * slot held BEFORE the interrupt - the suspended instruction the frame it has just
+ * pushed names - and enters it with the handler's frame still on the guest stack.
+ * The width that arrives there is then "wrong" for a reason no pairing can
+ * express, and the stack pointer the cursor is entered at sits below the one the
+ * cursor was published at ($15AE against $15C1 on ff6save17Perfect_DarillsTomb-s1,
+ *
+ * The instrument is the pushed frame itself, so the census cannot be fooled by a
+ * width that happens to agree. Every frame the frame driver pushes is recorded
+ * with the PC it returns to, the bytes it laid down and S on both sides of the
+ * push; every hand-off the driver makes then asks, of each outstanding frame: is
+ * S still at or below this frame AND are its bytes still intact (the frame is
+ * LIVE), and is the PC being entered the one this frame returns to. Both true is
+ * the defect: the continuation is resumed with somebody else's frame under it.
+ * `published S` is recorded by every publish (lle_resume_set), so the delta per
+ * inferred.
+ *
+ * Levers (repo convention, both default as stated):
+ *   SNESRECOMP_FRAME_UNWIND=0   measure the stranding, do not close it (the control
+ *                               arm on the same binary, as SNESRECOMP_CARRY is for
+ *                               the width half)
+ *   SNESRECOMP_FRAME_TRACE=1    one line per push, per observed unwind, per
+ *                               stranding, per recovery, and per interrupt run that
+ *                               ends with its frame still live
+ *   SNESRECOMP_FRAME_TRACE_FROM=<f> [SNESRECOMP_FRAME_TRACE_TO=<f>]
+ *                               print EVERY push and every run end in that frame
+ *                               window: the sequence, not a sample of it
+ * Costs: a four-byte read-back per push and one walk of an eight-entry ring per
+ * hand-off. Nothing on the guest-visible path. */
+#define FRAME_PUSH_HISTORY 8
+typedef struct {
+    uint32_t saved_pc;      /* the instruction this frame returns to */
+    uint16_t s_before;      /* S as the push started */
+    uint16_t s_after;       /* S once the frame lies on the stack */
+    uint8_t  bytes[4];      /* ascending: P, PCL, PCH, PB (3 bytes in emulation) */
+    uint8_t  nbytes;
+    int      frame;
+    int      nmi;
+    const char *push_site;  /* which driver call pushed this frame */
+    unsigned long long seq;   /* the push ordinal, so a ring slot is identifiable */
+    int      ended;         /* its host run has returned */
+    int      dropped;       /* retired: the stack moved past it (never revived) */
+} FramePushRec;
+static int s_frame_open_idx = -1;   /* the push whose host run has not returned */
+static unsigned long long s_frame_nested;  /* pushes made while one was open */
+static FramePushRec s_frame_push[FRAME_PUSH_HISTORY];
+static unsigned s_frame_push_slot;
+static unsigned long long s_frame_push_n;         /* frames pushed by the driver */
+static unsigned long long s_frame_push_nmi;
+static unsigned long long s_frame_push_irq;
+static unsigned long long s_frame_unwound;        /* S came back above it: RTI'd */
+static unsigned long long s_frame_overwritten;    /* S still below it, bytes gone */
+static unsigned long long s_frame_stranded;       /* hand-off at its PC while live */
+static unsigned long long s_frame_handoffs;       /* driver hand-offs inspected */
+static unsigned long long s_frame_irqruns;        /* host interrupt runs observed */
+static unsigned long long s_frame_irqrun_returned;/* handler RTI'd: frame popped */
+static unsigned long long s_frame_irqrun_cont;    /* suspended, published its own PC */
+static unsigned long long s_frame_irqrun_stale;   /* suspended, published NOTHING */
+static unsigned long long s_frame_stale_nmi;      /* ...of which: the NMI route */
+static unsigned long long s_frame_stale_irq;      /* ...of which: the IRQ run */
+static unsigned long long s_frame_stale_sets0;    /* ...and published ZERO resume PCs */
+static unsigned long long s_frame_recovered;      /* strands the driver unwound */
+static unsigned long long s_frame_recovered_bytes_max;
+static unsigned long long s_frame_delta_n;        /* hand-offs with S != published S */
+static int s_frame_pending_max;                   /* deepest live-frame overlap seen */
+static long long s_frame_delta_sum;
+static int s_frame_delta_min, s_frame_delta_max;
+static uint16_t s_lle_resume_sp;                  /* S as the last publish saw it */
+static unsigned long long s_frame_resume_sets;    /* publishes, for the hole test */
+static int frame_unwind_on(void) {
+    static int on = -1;
+    if (on < 0) { const char *e = getenv("SNESRECOMP_FRAME_UNWIND"); on = !(e && e[0] == '0'); }
+    return on;
+}
+static int frame_trace_on(void) {
+    static int v = -1;
+    if (v < 0) { const char *e = getenv("SNESRECOMP_FRAME_TRACE"); v = e && e[0] != '0'; }
+    return v;
+}
+/* A frame window in which EVERY push and EVERY run end is printed, whatever the
+ * rate limit says: `SNESRECOMP_FRAME_TRACE_FROM=2610
+ * SNESRECOMP_FRAME_TRACE_TO=2630`. The sequence around one hand-off is the answer
+ * to "pushed twice, wrong frame, or not popped", and it cannot be read off a
+ * sampled log. */
+static int frame_window_hit(int frame) {
+    static int from = -2, to = -2;
+    if (from == -2) {
+        const char *e = getenv("SNESRECOMP_FRAME_TRACE_FROM");
+        const char *t = getenv("SNESRECOMP_FRAME_TRACE_TO");
+        from = e ? atoi(e) : 0;
+        to = t ? atoi(t) : 0;
+    }
+    return from > 0 && frame >= from && (to == 0 || frame <= to);
+}
+
 /* Publish the PC the owning scheduler resumes at, WITH its widths: the two slots
  * are one value and are always written together (see interp_bridge_lle_resume_pc2).
  * `mx` may be CPU_HANDOFF_MX_NONE, which means the publisher has no width to
@@ -1101,6 +1201,11 @@
     s_lle_resume_pc24 = pc24;
     s_lle_resume_mx = (mx == CPU_HANDOFF_MX_NONE) ? CPU_HANDOFF_MX_NONE : (mx & 3u);
     s_lle_resume_mx_deadline = (site == INTERP_RESUME_SITE_DEADLINE_UNWIND) && (mx != CPU_HANDOFF_MX_NONE);
+    /* The third half of the hand-off, for the frame census: the stack pointer the
+     * continuation had when it was suspended. A cursor resumed at another S is a
+     * continuation with somebody else's frames under it, or with its own lost. */
+    s_lle_resume_sp = sp;
+    s_frame_resume_sets++;
 }
 /* The widths an interpreter context is suspended at, as the pair's mx half.
  * (The CpuState side of the same value is cpu_live_mx in cpu_state.h.) */
@@ -2854,6 +2959,282 @@
     s_width_handoff_unwind_applied++;
 }
 
+/* ── the frame census ───────────────────────────────────────────────────── */
+/* Which driver call asked the question (the exact driver's slice, the legacy
+ * driver's slice): a hand-off that happens while a frame is OPEN (its host run has
+ * not returned) can only come from a nested entry, and that is a different defect
+ * from a hand-off after the run returned. */
+static const char *s_frame_site = "?";
+
+static void frame_handoff_line(const char *how, const CpuState *cpu,
+                               uint32_t pc24, const FramePushRec *r, int delta) {
+    extern int snes_frame_counter;
+    fprintf(stderr,
+            "[frame_handoff] f=%d %s site=%s open=%d pc=$%06X S=$%04X "
+            "published_S=$%04X delta=%d "
+            "pendmax=%d frame{kind=%s seq=%llu f=%d saved=$%06X S=$%04X->$%04X "
+            "ended=%d bytes=%02X %02X %02X %02X} "
+            "pushes=%llu stranded=%llu irqruns=%llu stale=%llu\n",
+            snes_frame_counter, how, r->push_site ? r->push_site : "?",
+            s_frame_open_idx,
+            (unsigned)(pc24 & 0xFFFFFFu),
+            (unsigned)cpu->S, (unsigned)s_lle_resume_sp, delta,
+            s_frame_pending_max,
+            r->nmi ? "nmi" : "irq", r->seq, r->frame, (unsigned)r->saved_pc,
+            (unsigned)r->s_before, (unsigned)r->s_after, r->ended,
+            r->bytes[0], r->bytes[1], r->bytes[2], r->bytes[3],
+            s_frame_push_n, s_frame_stranded, s_frame_irqruns, s_frame_irqrun_stale);
+}
+
+static void frame_handoff_totals(void) {
+    fprintf(stderr,
+            "[frame_handoff] total pushes=%llu nmi=%llu irq=%llu unwound=%llu "
+            "overwritten=%llu stranded=%llu handoffs=%llu pendmax=%d irqruns=%llu "
+            "returned=%llu continued=%llu stale=%llu stale_nmi=%llu stale_irq=%llu "
+            "stale_sets0=%llu recovered=%llu recovered_bytes_max=%llu nested=%llu "
+            "delta_n=%llu delta_sum=%lld delta_min=%d delta_max=%d\n",
+            s_frame_push_n, s_frame_push_nmi, s_frame_push_irq, s_frame_unwound,
+            s_frame_overwritten, s_frame_stranded, s_frame_handoffs,
+            s_frame_pending_max,
+            s_frame_irqruns, s_frame_irqrun_returned, s_frame_irqrun_cont,
+            s_frame_irqrun_stale, s_frame_stale_nmi, s_frame_stale_irq,
+            s_frame_stale_sets0,
+            s_frame_recovered, s_frame_recovered_bytes_max, s_frame_nested,
+            s_frame_delta_n, s_frame_delta_sum, s_frame_delta_min, s_frame_delta_max);
+}
+static void frame_census_init(void) {
+    static int done = 0;
+    if (!done) { done = 1; atexit(frame_handoff_totals); }
+}
+
+/* Is this frame still on the stack? Its own level and its own bytes: a pointer at
+ * or below the frame plus the field values the push wrote. A popped frame leaves
+ * the bytes behind, so the level test is what separates "still there" from
+ * "returned and not yet reused".
+ * The read is the WRAM window itself, not cpu_read8: a census that latched the
+ * open bus or paced a cycle would change the run it is measuring. Same accessor
+ * the compiled-frame return-address check above uses (interp_bridge.c
+ * aot_frame_note). */
+static int frame_is_live(const CpuState *cpu, const FramePushRec *r, int *intact) {
+    int local_intact = 1;
+    for (unsigned i = 0; i < r->nbytes; i++) {
+        if (cpu->ram[(uint16_t)(r->s_after + 1u + i) & 0x1FFFu] != r->bytes[i]) {
+            local_intact = 0;
+            break;
+        }
+    }
+    if (intact) *intact = local_intact;
+    return (uint16)cpu->S <= r->s_after && local_intact;
+}
+
+/* Retire every record the stack has moved past. A record is NEVER revived: the
+ * same handler is entered at the same PC at the same stack level hundreds of times
+ * per leg, and a new byte-identical push would otherwise resurrect a frame that
+ * already returned. Returns how many are still live. */
+static int frame_retire_scan(CpuState *cpu) {
+    int live_n = 0;
+    for (unsigned i = 0; i < FRAME_PUSH_HISTORY; i++) {
+        FramePushRec *r = &s_frame_push[i];
+        if (r->dropped) continue;
+        int intact = 1;
+        if (frame_is_live(cpu, r, &intact)) { live_n++; continue; }
+        if ((uint16)cpu->S > r->s_after) {
+            s_frame_unwound++;
+            if (frame_trace_on() &&
+                (s_frame_unwound <= 4u || !(s_frame_unwound & 8191u)))
+                frame_handoff_line("unwound", cpu, r->saved_pc, r, 0);
+        } else {
+            s_frame_overwritten++;
+            if (frame_trace_on())
+                frame_handoff_line("overwritten", cpu, r->saved_pc, r, 0);
+        }
+        r->dropped = 1;
+    }
+    return live_n;
+}
+
+/* The census compares stack pointers, so both sides must BE stack pointers: the
+ * external resume setter publishes no S at all (sp = 0), and a WRAM-window cursor
+ * against a zero is not a delta. */
+static int frame_sp_comparable(uint16_t published, uint16_t live) {
+    return published != 0u && published <= 0x1FFFu &&
+           live <= 0x1FFFu;
+}
+
+/* The driver pushed a frame for this interrupt. Returns its ring slot so
+ * interp_bridge_frame_irqrun_end can name the same frame back. */
+int interp_bridge_frame_note_push(CpuState *cpu, uint32_t saved_pc,
+                                  uint16_t s_before, int nmi, const char *site) {
+    extern int snes_frame_counter;
+    frame_census_init();
+    s_frame_site = site ? site : "?";
+    /* A second push while the first one's host run has not returned is the
+     * "frame pushed twice" shape, and it is reported on every occurrence, not
+     * rate-limited: on the story corpus it should never happen. */
+    if (s_frame_open_idx >= 0) {
+        s_frame_nested++;
+        if (frame_trace_on() && s_frame_nested <= 64u)
+            fprintf(stderr,
+                    "[frame_handoff] f=%d NESTED-PUSH site=%s open_idx=%d kind=%s "
+                    "saved=$%06X S=$%04X\n",
+                    snes_frame_counter, s_frame_site, s_frame_open_idx,
+                    nmi ? "nmi" : "irq", (unsigned)(saved_pc & 0xFFFFFFu),
+                    (unsigned)cpu->S);
+    }
+    s_frame_push_n++;
+    if (nmi) s_frame_push_nmi++; else s_frame_push_irq++;
+    /* Nested delivery is legitimate; a frame still live when a second one goes on
+     * is also the shape the census must not confuse with an unwound one, so the
+     * existing records are retired first and the overlap is reported. */
+    const int pending = frame_retire_scan(cpu);
+    if (frame_trace_on() && pending && s_frame_push_n <= 40u)
+        fprintf(stderr,
+                "[frame_handoff] f=%d push-over-live pending=%d kind=%s saved=$%06X "
+                "S=$%04X\n",
+                snes_frame_counter, pending, nmi ? "nmi" : "irq",
+                (unsigned)(saved_pc & 0xFFFFFFu), (unsigned)cpu->S);
+    FramePushRec *r = &s_frame_push[s_frame_push_slot & (FRAME_PUSH_HISTORY - 1u)];
+    const int idx = (int)(s_frame_push_slot & (FRAME_PUSH_HISTORY - 1u));
+    s_frame_push_slot++;
+    r->saved_pc = saved_pc & 0xFFFFFFu;
+    r->s_before = s_before;
+    r->s_after = cpu->S;
+    r->nbytes = cpu->emulation ? 3u : 4u;
+    for (unsigned i = 0; i < r->nbytes; i++)
+        r->bytes[i] = cpu->ram[(uint16_t)(r->s_after + 1u + i) & 0x1FFFu];
+    for (unsigned i = r->nbytes; i < 4u; i++) r->bytes[i] = 0u;
+    r->frame = snes_frame_counter;
+    r->nmi = nmi;
+    r->push_site = site;
+    r->seq = s_frame_push_n;
+    r->ended = 0;
+    r->dropped = 0;
+    s_frame_open_idx = idx;
+    /* The push line is the noisiest event in the system (every field takes an
+     * NMI, every save thousands of IRQs), so it is shown for the first few only;
+     * a frame that matters is re-printed by whichever outcome line names it. */
+    if (frame_trace_on() &&
+        (s_frame_push_n <= 4u || frame_window_hit(r->frame)))
+        frame_handoff_line("push", cpu, saved_pc, r, 0);
+    return idx;
+}
+
+unsigned long long interp_bridge_frame_resume_sets(void) { return s_frame_resume_sets; }
+
+/* A hand-off the frame driver is about to make at `entry_pc24` (the cursor). Every
+ * outstanding frame is re-classified here, so `stranded` counts the entries that
+ * really happen rather than the frames that exist. */
+void interp_bridge_frame_handoff(CpuState *cpu, uint32_t entry_pc24,
+                                 const char *site) {
+    frame_census_init();
+    s_frame_site = site ? site : "?";
+    s_frame_handoffs++;
+    const int delta = (int)(int32_t)s_lle_resume_sp - (int32_t)cpu->S;
+    if (delta != 0 && frame_sp_comparable(s_lle_resume_sp, (uint16)cpu->S)) {
+        s_frame_delta_n++;
+        s_frame_delta_sum += delta;
+        if (s_frame_delta_n == 1u || delta < s_frame_delta_min) s_frame_delta_min = delta;
+        if (s_frame_delta_n == 1u || delta > s_frame_delta_max) s_frame_delta_max = delta;
+    }
+    /* Retire first (a frame the run popped is gone, whatever its bytes say now),
+     * then look at what is left. */
+    const int pending = frame_retire_scan(cpu);
+    if (pending > s_frame_pending_max) s_frame_pending_max = pending;
+    for (unsigned i = 0; i < FRAME_PUSH_HISTORY; i++) {
+        FramePushRec *r = &s_frame_push[i];
+        if (r->dropped || !frame_is_live(cpu, r, NULL)) continue;
+        if (!pc_pair_matches(r->saved_pc, entry_pc24)) continue;
+        /* The continuation is being entered while the frame that names it is
+         * still on the stack: the handler never returned and never published. */
+        s_frame_stranded++;
+        if (frame_trace_on() && (s_frame_stranded <= 16u || !(s_frame_stranded & 1023u)))
+            frame_handoff_line("STRANDED", cpu, entry_pc24, r, delta);
+        if (!frame_unwind_on()) continue;
+        /* THE FIX. The frame driver owns the frame it pushed, and a handler
+         * slice that ends without its RTI has already been decided about by the
+         * runtime: interp_bridge.c's step-cap bail refuses to publish an
+         * interrupt handler's PC precisely because "interrupt handlers must
+         * complete (RTI) or be discarded entirely; the caller saves/restores the
+         * CPU stack to handle bail". The caller never did the restore, so the
+         * guest resumed the interrupted instruction 19 bytes (measured,
+         * ff6save17Perfect_DarillsTomb-s1 f=2617) below the stack pointer the
+         * cursor was published at, with the handler's I/D/M/X still in force and
+         * every later interrupt stacking on top of it. Unwind the frame the
+         * handler was given: S back to where the interrupt entry found it, and P
+         * carry wrote into that frame - back through the mirrors, so M/X/I/D come
+         * back with it. What is discarded is exactly the abandoned handler's
+         * frames, which is the outcome the bail already chose; what stops being
+         * corrupted is the interrupted program's stack.
+         * SNESRECOMP_FRAME_UNWIND=0 measures the stranding without closing it. */
+        const uint16_t reclaimed = (uint16_t)((uint16_t)r->s_before - (uint16_t)cpu->S);
+        if (reclaimed > s_frame_recovered_bytes_max)
+            s_frame_recovered_bytes_max = reclaimed;
+        s_frame_recovered++;
+        cpu->S = r->s_before;
+        cpu->P = r->bytes[0];
+        cpu_p_to_mirrors(cpu);
+        r->dropped = 1;
+        if (frame_trace_on() && (s_frame_recovered <= 16u || !(s_frame_recovered & 1023u)))
+            frame_handoff_line("RECOVERED", cpu, entry_pc24, r, delta);
+    }
+}
+
+/* The interrupt run this driver frame just made. Three outcomes, and only the
+ * third is the hole: the handler returned (frame popped), the handler was
+ * suspended and published its OWN continuation, or the handler was suspended and
+ * published nothing, leaving the pre-interrupt cursor in the slot with the frame
+ * still live. */
+void interp_bridge_frame_irqrun_end(CpuState *cpu, int idx,
+                                    unsigned long long sets_before) {
+    frame_census_init();
+    s_frame_irqruns++;
+    s_frame_open_idx = -1;
+    FramePushRec *r = (idx >= 0 && idx < FRAME_PUSH_HISTORY) ? &s_frame_push[idx] : NULL;
+    if (!r) return;
+    extern int snes_frame_counter;
+    const int win = frame_trace_on() && frame_window_hit(snes_frame_counter);
+    r->ended = 1;
+    /* This record is judged before the sweep, while its own bytes are the freshest
+     * evidence of what the run left behind. */
+    const int live = frame_is_live(cpu, r, NULL);
+    const uint32_t slot = interp_bridge_lle_resume_pc() & 0xFFFFFFu;
+    const int names_frame = pc_pair_matches(slot, r->saved_pc);
+    const unsigned long long sets_during = s_frame_resume_sets - sets_before;
+    if (!live) {
+        r->dropped = 1;
+        s_frame_irqrun_returned++;
+        if (win || (frame_trace_on() &&
+                    (s_frame_irqrun_returned <= 4u || !(s_frame_irqrun_returned & 8191u))))
+            frame_handoff_line("irqrun-returned", cpu, slot, r, 0);
+        (void)frame_retire_scan(cpu);
+        return;
+    }
+    if (!names_frame) {
+        s_frame_irqrun_cont++;
+        if (win || (frame_trace_on() &&
+                    (s_frame_irqrun_cont <= 4u || !(s_frame_irqrun_cont & 8191u))))
+            frame_handoff_line("irqrun-continued", cpu, slot, r, 0);
+        (void)frame_retire_scan(cpu);
+        return;
+    }
+    /* Suspended, frame still on the stack, and the slot still names the frame's
+     * own saved PC: `sets_during=0` is the proof that the run published nothing at
+     * all, which is the hole (not merely a publish of the wrong PC). */
+    s_frame_irqrun_stale++;
+    s_frame_stale_sets0 += sets_during ? 0u : 1u;
+    if (r->nmi) s_frame_stale_nmi++; else s_frame_stale_irq++;
+    if (win || (frame_trace_on() && (s_frame_irqrun_stale <= 16u || !(s_frame_irqrun_stale & 1023u)))) {
+        frame_handoff_line("irqrun-STALE", cpu, slot, r,
+                           (int)(int32_t)s_lle_resume_sp - (int32_t)cpu->S);
+        fprintf(stderr, "[frame_handoff] f=+  irqrun publishes during this run=%llu "
+                        "slot=$%06X live_S=$%04X published_S=$%04X\n",
+                sets_during, (unsigned)slot, (unsigned)cpu->S,
+                (unsigned)s_lle_resume_sp);
+    }
+    (void)frame_retire_scan(cpu);
+}
+
 static int _interp_run_core(CpuState *cpu, uint32_t entry_pc24,
                                  uint16_t s_exit, uint32_t *out_landing,
                                  uint32_t *out_return_pc,
@@ -4639,7 +5020,15 @@
                              * nested gap lets its compiled caller continue
                              * with inner guest frames still on the stack.
                              * Preserve the sentinel through every gap; only
-                             * the scheduler publishes the suspended PC. */
+                             * the scheduler publishes the suspended PC.
+                             *
+                             * A host interrupt run was measured (21 legs of
+                             * exe-frame, the `[frame_handoff]` census:
+                             * `published=0`) as never reaching this branch: its
+                             * suspension exits through the step-cap bail
+                             * below, which deliberately does not publish. The
+                             * frame it leaves behind is recovered by the driver
+                             * (interp_bridge_frame_handoff), not here. */
                             if (yield_pc) {
                                 /* Move the PAIR: the suspended PC and the widths it
                                  * was captured with, not the interpreter's current
##### runner/src/snes/interp_bridge.h
@@ -253,6 +253,31 @@
 void interp_bridge_carry_resume_widths(CpuState *cpu, uint32_t resume_pc24,
                                        unsigned mx, int prov_deadline);
 
+/* ── the interrupt-frame hand-off (see the `[frame_handoff]` census in
+ * interp_bridge.c) ────────────────────────────────────────────────────────
+ * A host interrupt run owns the frame the frame driver pushed for it. If the
+ * slice ends at a deadline without publishing the handler's own continuation,
+ * the driver resumes the instruction that FRAME names while the frame is still
+ * half of. These three calls are how the driver reports its own hand-offs; the
+ * census is always on (a ring walk and a byte read-back), the trace is not. */
+/* Record the frame the caller has just pushed at `saved_pc` (S was `s_before`).
+ * Returns the census index to hand back to interp_bridge_frame_irqrun_end. */
+int interp_bridge_frame_note_push(CpuState *cpu, uint32_t saved_pc,
+                                  uint16_t s_before, int nmi, const char *site);
+/* A run/hand-off entry the driver is about to make at the cursor `entry_pc24`:
+ * classify every outstanding frame (still live? its PC being entered?). `site`
+ * names the call for the trace ("slice", "legacy-slice"). */
+void interp_bridge_frame_handoff(CpuState *cpu, uint32_t entry_pc24,
+                                 const char *site);
+/* The interrupt run for the frame `idx` has returned: count which of the three
+ * outcomes it was (returned / suspended-and-published / suspended-and-stale). */
+void interp_bridge_frame_irqrun_end(CpuState *cpu, int idx,
+                                    unsigned long long sets_before);
+/* Publishes so far, so a caller can tell "this run published" from "the slot
+ * still holds somebody else's cursor". */
+unsigned long long interp_bridge_frame_resume_sets(void);
+
 /*
  * Rollback support: the bridge carries execution state across frames that no
  * guest snapshot can hold — the LLE resume cursor, the batched APU debt, and
##### runner/src/beam_frame_driver.c
@@ -163,7 +163,7 @@
   cart_sync_coprocessors(g_snes->cart, g_cpu.master_cycles);
 }
 
-static void run_interrupt(uint32_t vector, uint64_t deadline) {
+static void run_interrupt(uint32_t vector, uint64_t deadline, bool nmi) {
   /* The beam keeps running through the handler, as on hardware. A held beam
    * cannot satisfy a handler that polls it -- Doom's reads OPVCT to choose its
    * split, then waits for H-blank -- and the handler spins to the step cap.
@@ -174,9 +174,15 @@
    * them in its P, so the handler's RTI restores the interrupted instruction's
    * own widths instead of whatever the handler set. */
   carry_resume_pair();
+  const uint16_t s_pre = g_cpu.S;
+  const unsigned long long sets_pre = interp_bridge_frame_resume_sets();
   cpu_push_interrupt_frame_at(&g_cpu, s_resume_pc);
+  const int frame_idx =
+      interp_bridge_frame_note_push(&g_cpu, s_resume_pc, s_pre, nmi,
+                                    nmi ? "legacy-nmi" : "legacy-irq");
   interp_bridge_set_master_deadline(deadline);
   (void)interp_bridge_run_interrupt(&g_cpu, vector);
+  interp_bridge_frame_irqrun_end(&g_cpu, frame_idx, sets_pre);
   /* A deadline left armed stays true for every AOT block prologue afterwards
    * and turns each compiled body into an immediate yield. */
   interp_bridge_set_master_deadline(0);
@@ -247,6 +253,12 @@
    * run must start at the widths the publisher recorded, not at the last
   carry_resume_pair();
+  /* The frame hand-off, named by the PC this run ACTUALLY enters: a cursor that
+   * is the saved PC of a frame the driver pushed and that is still on the stack
+   * is a continuation resumed under the handler's frame. (Checked here rather
+   * than in carry_resume_pair because an interrupt hand-off enters the VECTOR
+   * while its fresh frame is live, which is the correct thing to do.) */
+  interp_bridge_frame_handoff(&g_cpu, entry, "slice");
   set_slice_deadline(deadline, hard);
   interp_bridge_set_irq_deadline(next_irq_latch);
   (void)interp_bridge_run_until_quiescent(&g_cpu, entry);
@@ -279,7 +291,14 @@
    * still on the stack at the first BRK). */
   carry_resume_pair();
+  const uint16_t s_pre = g_cpu.S;
+  const unsigned long long sets_pre = interp_bridge_frame_resume_sets();
   cpu_push_interrupt_frame_at(&g_cpu, s_resume_pc);
+  /* The census needs the frame back by name when the run returns: this is the
+   * frame whose lifetime the driver owns. */
+  const int frame_idx =
+      interp_bridge_frame_note_push(&g_cpu, s_resume_pc, s_pre, nmi,
+                                    nmi ? "exact-nmi" : "exact-irq");
   g_cpu.cycles += BFD_INTERRUPT_CYCLES;
   g_cpu.master_cycles += BFD_INTERRUPT_CLOCKS;
   snes_refresh_charge(); /* a refresh point inside the sequence stalls it */
@@ -295,10 +314,12 @@
      * the same mutable IRQ deadline and last-instruction observer as a slice
      * entered at the saved cursor. */
     (void)run_slice_at(vector, stop, stop);
+    interp_bridge_frame_irqrun_end(&g_cpu, frame_idx, sets_pre);
     return;
   } else {
     set_slice_deadline(frame_end, frame_end);
     (void)interp_bridge_run_interrupt(&g_cpu, vector);
+    interp_bridge_frame_irqrun_end(&g_cpu, frame_idx, sets_pre);
   }
   set_slice_deadline(0, 0);
   snes_refresh_charge();
@@ -463,7 +484,7 @@
     g_snes->inNmi = true;
     s_wai_halted = false;
     snes_rdnmi_nmi_handler_enter();
-    run_interrupt(nmi_vector(), frame_end);
+    run_interrupt(nmi_vector(), frame_end, true);
     snes_rdnmi_nmi_handler_exit();
     g_snes->inNmi = false;
   }
@@ -485,6 +506,7 @@
       s_wai_halted = false;
     if (!s_wai_halted && !irq_wanted()) {
       carry_resume_pair();
+      interp_bridge_frame_handoff(&g_cpu, s_resume_pc, "legacy-slice");
       interp_bridge_set_master_deadline(frame_end);
       interp_bridge_set_irq_deadline(next_irq_latch);
       (void)interp_bridge_run_until_quiescent(&g_cpu, s_resume_pc);
@@ -503,7 +525,7 @@
       break;
     if (irq_wanted()) {
       s_wai_halted = false;
-      run_interrupt(irq_vector(), frame_end);
+      run_interrupt(irq_vector(), frame_end, false);
       continue;
     }
     /* Pay the beam what it owes first: those clocks can latch the next
##### tests/frame_driver/field_end_test.c
@@ -75,6 +75,21 @@
                                        unsigned mx, int prov_deadline) {
   (void)cpu; (void)resume_pc24; (void)mx; (void)prov_deadline;
 }
+/* The interrupt-frame census the driver reports its hand-offs to. This scripted
+ * CPU models clocks only: no guest RAM, no frame to keep, so the census records
+ * nothing and the driver's control flow stays what the test measures. */
+int interp_bridge_frame_note_push(CpuState *cpu, uint32_t saved_pc,
+                                  uint16_t s_before, int nmi, const char *site) {
+  (void)cpu; (void)saved_pc; (void)s_before; (void)nmi; (void)site; return -1;
+}
+void interp_bridge_frame_handoff(CpuState *cpu, uint32_t entry_pc24, const char *site) {
+  (void)cpu; (void)entry_pc24; (void)site;
+}
+void interp_bridge_frame_irqrun_end(CpuState *cpu, int idx,
+                                    unsigned long long sets_before) {
+  (void)cpu; (void)idx; (void)sets_before;
+}
+unsigned long long interp_bridge_frame_resume_sets(void) { return 0; }
 int interp_bridge_lle_took_wai(void) { return s_wai; }
 
 /* run_frame_exact reports the field end it computed. */
##### tests/frame_driver/exact_rules_test.c
@@ -75,6 +75,21 @@
                                        unsigned mx, int prov_deadline) {
   (void)cpu; (void)resume_pc24; (void)mx; (void)prov_deadline;
 }
+/* The interrupt-frame census the driver reports its hand-offs to. This scripted
+ * CPU models clocks only: no guest RAM, no frame to keep, so the census records
+ * nothing and the driver's control flow stays what the test measures. */
+int interp_bridge_frame_note_push(CpuState *cpu, uint32_t saved_pc,
+                                  uint16_t s_before, int nmi, const char *site) {
+  (void)cpu; (void)saved_pc; (void)s_before; (void)nmi; (void)site; return -1;
+}
+void interp_bridge_frame_handoff(CpuState *cpu, uint32_t entry_pc24, const char *site) {
+  (void)cpu; (void)entry_pc24; (void)site;
+}
+void interp_bridge_frame_irqrun_end(CpuState *cpu, int idx,
+                                    unsigned long long sets_before) {
+  (void)cpu; (void)idx; (void)sets_before;
+}
+unsigned long long interp_bridge_frame_resume_sets(void) { return 0; }
 int interp_bridge_lle_took_wai(void) { return 0; }
 
 static void on_nmi(void) { s_nmi_at = g_cpu.master_cycles; s_nmis++; }
```

Files touched: `runner/src/snes/interp_bridge.c` (census + recovery + the two hooks in
`lle_resume_set`), `runner/src/snes/interp_bridge.h` (the census API),
`runner/src/beam_frame_driver.c` (push/hand-off/run-end at both the exact and legacy
paths; `run_interrupt` gains a `bool nmi` parameter so the census knows which line it
was on), and the two frame-driver tests, which `#include` the driver and need stubs.

**Written, measured, removed**: the publish-on-deadline form described in section 0.1.
`published=0` in 21 legs, so it is not in the tree.

---

## 3. The gate, all 15 story saves, both arms of one binary

`rc`: 0 = clean, 4 = storm-gate FAIL. `b`/`c` = `[brk]`/`[interp_cap]` counts.
`insns`/`of` from the interpreter's own totals line. `-` = the save is not in that run:
SouthFigaro/Zozo/FinalBattle collide in the oversubscribed race (<doc> section 7) and are in
the `H-*` table below, run 3-up on their own.

Oversubscribed race:

```
save                                       corpus15-base                            d3-corpus15                              G-off                                    G-on                                    
ff3_save01-s1                                0 b0 c0    5609982  143671934   0 b0 c0    5609982  143671934   0 b0 c0    5609982  143671934 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    5609982  143671934 stranded=0 recovered=0 stale=0 nested=0
ff3_save02-s1                                0 b0 c0   20760951  148603780   0 b0 c0   20760951  148603780   0 b0 c0   20760951  148603780 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0   20760951  148603780 stranded=0 recovered=0 stale=0 nested=0
ff3_save03-s1                                0 b0 c0   20923042  149375727   0 b0 c0   20923042  149375727   0 b0 c0   20923042  149375727 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0   20923042  149375727 stranded=0 recovered=0 stale=0 nested=0
ff3_save04-s1                                0 b0 c0   22941243  148309741   0 b0 c0   22941243  148309741   0 b0 c0   22941243  148309741 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0   22941243  148309741 stranded=0 recovered=0 stale=0 nested=0
ff3_save05-s1                                0 b0 c0    7884568  146557980   0 b0 c0    7884568  146557980   0 b0 c0    7884568  146557980 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    7884568  146557980 stranded=0 recovered=0 stale=0 nested=0
ff6save01Perfect_NarsheMines-GodMode-s1      0 b0 c0    5255487  140179140   0 b0 c0    5255487  140179140   0 b0 c0    5255487  140179140 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    5255487  140179140 stranded=0 recovered=0 stale=0 nested=0
ff6save03Perfect_SouthFigaro-s1                    -                  -                  -                  -         
ff6save09Perfect_Zozo-s1                           -                  -                  -                  -         
ff6save11Perfect_Vector-s1                   4 b8 c96 2109152734 13930783127   4 b0 c3   10638813  178326748   4 b0 c3   10638813  178326748 stranded=2 recovered=0 stale=1 nested=0   4 b0 c3   10638813  178326748 stranded=1 recovered=1 stale=1 nested=0
ff6save14Perfect_Blackjack-s1                0 b0 c0    7113792  145488907   0 b0 c0    7113792  145488907   0 b0 c0    7113792  145488907 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    7113792  145488907 stranded=0 recovered=0 stale=0 nested=0
ff6save17Perfect_DarillsTomb-s1              4 b8 c3   15106052  342450060   0 b0 c0   10996713  339239708   0 b0 c0   10997037  340346129 stranded=4 recovered=0 stale=0 nested=1   0 b0 c0   11849610  340465379 stranded=1 recovered=1 stale=0 nested=1
ff6save20Perfect_PheonixCave-s1                    -            4 b8 c6   17418834  165701830   4 b8 c6   17418834  165701830 stranded=1 recovered=0 stale=1 nested=0   4 b0 c3    6047905  162757374 stranded=1 recovered=1 stale=1 nested=0
ff6save24Perfect_DomaCastle-s1               4 b8 c96  356189966 2553356331   4 b8 c3   14135976  143713342   4 b8 c3   14135976  143713342 stranded=0 recovered=0 stale=0 nested=0   4 b8 c3   14135976  143713342 stranded=0 recovered=0 stale=0 nested=0
ff6save28Perfect_KefkasTower-s1              4 b8 c3   11499294  159825475   0 b0 c0    9036785  149492286   0 b0 c0    9036785  149492286 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    9036785  149492286 stranded=0 recovered=0 stale=0 nested=0
ff6save29Perfect_FinalBattle-s1                    -                  -                  -                  -         
```

The three collision saves (3-up, `corpus-3000-heavy`), against `c-heavy` = the
<doc>-era carry run of the same three:

```
save                                       c-heavy                                  H-off                                    H-on                                    
ff3_save01-s1                                      -                  -                  -         
ff3_save02-s1                                      -                  -                  -         
ff3_save03-s1                                      -                  -                  -         
ff3_save04-s1                                      -                  -                  -         
ff3_save05-s1                                      -                  -                  -         
ff6save01Perfect_NarsheMines-GodMode-s1            -                  -                  -         
ff6save03Perfect_SouthFigaro-s1              4 b8 c3   18919618  159316538   4 b8 c3   18919618  159316538 stranded=0 recovered=0 stale=0 nested=0   4 b8 c3   18919618  159316538 stranded=0 recovered=0 stale=0 nested=0
ff6save09Perfect_Zozo-s1                     0 b0 c0   24045380  148535259   0 b0 c0   24045380  148535259 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0   24045380  148535259 stranded=0 recovered=0 stale=0 nested=0
ff6save11Perfect_Vector-s1                         -                  -                  -         
ff6save14Perfect_Blackjack-s1                      -                  -                  -         
ff6save17Perfect_DarillsTomb-s1                    -                  -                  -         
ff6save20Perfect_PheonixCave-s1                    -                  -                  -         
ff6save24Perfect_DomaCastle-s1                     -                  -                  -         
ff6save28Perfect_KefkasTower-s1                    -                  -                  -         
ff6save29Perfect_FinalBattle-s1              0 b0 c0    5064075  142762043   0 b0 c0    5064075  142762043 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    5064075  142762043 stranded=0 recovered=0 stale=0 nested=0
```

Full-state dumps compared byte for byte (20 files per save: wram, vram, sram, oam,
cgram + regs, ppuw, dma, info, at the middle and last frame):

```
== G-on vs G-off (the lever)
ff3_save01-s1 IDENTICAL (20 dump files)
ff3_save02-s1 IDENTICAL (20 dump files)
ff3_save03-s1 IDENTICAL (20 dump files)
ff3_save04-s1 IDENTICAL (20 dump files)
ff3_save05-s1 IDENTICAL (20 dump files)
ff6save01Perfect_NarsheMines-GodMode-s1 IDENTICAL (20 dump files)
ff6save03Perfect_SouthFigaro-s1 MISSING-ON-ONE-SIDE
ff6save09Perfect_Zozo-s1 MISSING-ON-ONE-SIDE
ff6save11Perfect_Vector-s1 DIFFERS: f3000.wram.bin
ff6save14Perfect_Blackjack-s1 IDENTICAL (20 dump files)
ff6save17Perfect_DarillsTomb-s1 DIFFERS: f3000.sram.bin f3000.wram.bin f3000.info.json f3000.regs.json f3000.ppuw.tsv
ff6save20Perfect_PheonixCave-s1 DIFFERS: f3000.sram.bin f3000.vram.bin f3000.wram.bin f3000.info.json f3000.regs.json f3000.apu.tsv
ff6save24Perfect_DomaCastle-s1 IDENTICAL (20 dump files)
ff6save28Perfect_KefkasTower-s1 IDENTICAL (20 dump files)
ff6save29Perfect_FinalBattle-s1 MISSING-ON-ONE-SIDE

ff3_save01-s1 IDENTICAL (20 dump files)
ff3_save02-s1 IDENTICAL (20 dump files)
ff3_save03-s1 IDENTICAL (20 dump files)
ff3_save04-s1 IDENTICAL (20 dump files)
ff3_save05-s1 IDENTICAL (20 dump files)
ff6save01Perfect_NarsheMines-GodMode-s1 IDENTICAL (20 dump files)
ff6save03Perfect_SouthFigaro-s1 MISSING-ON-ONE-SIDE
ff6save09Perfect_Zozo-s1 MISSING-ON-ONE-SIDE
ff6save11Perfect_Vector-s1 DIFFERS: f3000.wram.bin
ff6save14Perfect_Blackjack-s1 IDENTICAL (20 dump files)
ff6save17Perfect_DarillsTomb-s1 DIFFERS: f3000.sram.bin f3000.wram.bin f3000.info.json f3000.regs.json f3000.ppuw.tsv
ff6save20Perfect_PheonixCave-s1 DIFFERS: f3000.sram.bin f3000.vram.bin f3000.wram.bin f3000.info.json f3000.regs.json f3000.apu.tsv
ff6save24Perfect_DomaCastle-s1 IDENTICAL (20 dump files)
ff6save28Perfect_KefkasTower-s1 IDENTICAL (20 dump files)
ff6save29Perfect_FinalBattle-s1 MISSING-ON-ONE-SIDE

== G-on vs exe-base (unpatched)
ff3_save01-s1 IDENTICAL (20 dump files)
ff3_save02-s1 IDENTICAL (20 dump files)
ff3_save03-s1 IDENTICAL (20 dump files)
ff3_save04-s1 IDENTICAL (20 dump files)
ff3_save05-s1 IDENTICAL (20 dump files)
ff6save01Perfect_NarsheMines-GodMode-s1 IDENTICAL (20 dump files)
ff6save03Perfect_SouthFigaro-s1 MISSING-ON-ONE-SIDE
ff6save09Perfect_Zozo-s1 MISSING-ON-ONE-SIDE
ff6save11Perfect_Vector-s1 DIFFERS: f3000.cgram.bin f3000.oam.bin f3000.sram.bin f3000.vram.bin f3000.wram.bin f3000.info.json f3000.regs.json f3000.apu.tsv f3000.ppuw.tsv
ff6save14Perfect_Blackjack-s1 IDENTICAL (20 dump files)
ff6save17Perfect_DarillsTomb-s1 DIFFERS: f3000.cgram.bin f3000.oam.bin f3000.sram.bin f3000.vram.bin f3000.wram.bin f3000.info.json f3000.regs.json f3000.apu.tsv f3000.ppuw.tsv
ff6save20Perfect_PheonixCave-s1 MISSING-ON-ONE-SIDE
ff6save24Perfect_DomaCastle-s1 DIFFERS: f1500.cgram.bin f1500.oam.bin f1500.vram.bin f1500.wram.bin f3000.cgram.bin f3000.oam.bin f3000.sram.bin f3000.vram.bin f3000.wram.bin f1500.info.json f3000.info.json f3000.regs.json f1500.apu.tsv f3000.apu.tsv
ff6save28Perfect_KefkasTower-s1 DIFFERS: f3000.cgram.bin f3000.oam.bin f3000.sram.bin f3000.vram.bin f3000.wram.bin f3000.info.json f3000.regs.json f3000.apu.tsv
ff6save29Perfect_FinalBattle-s1 MISSING-ON-ONE-SIDE

== H-on vs H-off (the three collision saves)
ff6save03Perfect_SouthFigaro-s1 IDENTICAL (20 dump files)
ff6save09Perfect_Zozo-s1 IDENTICAL (20 dump files)
ff6save29Perfect_FinalBattle-s1 IDENTICAL (20 dump files)

== H-on vs c-heavy (the carry-era run of those three)
ff6save03Perfect_SouthFigaro-s1 IDENTICAL (20 dump files)
ff6save09Perfect_Zozo-s1 IDENTICAL (20 dump files)
ff6save29Perfect_FinalBattle-s1 IDENTICAL (20 dump files)
```

**Two precisions about the gate's own columns** (both inherited from <doc>'s harness,
stated here so the numbers are read the same way downstream): `cap` counts
`[interp_cap]` **lines**, and one bail prints three (`entry=`, `head:`, `edges:`), so
`cap=3` is ONE 2-million-step bail and `cap=6` is two. And `[brk]` is printed at most
8 times per leg (interp816.c's own cap), so `brk=8` means *at least* eight; `brk=0`
means genuinely zero, which is what makes the PheonixCave result (8 → 0) safe to claim.

**What the tables say.**

* **The 11 saves that pass today pass on `exe-frame` too**, with `rc=0 brk=0 cap=0` in
  both arms: `ff3_save01..05`, `ff6save01Perfect_NarsheMines-GodMode`,
  `ff6save14Perfect_Blackjack`, `ff6save28Perfect_KefkasTower`,
  `ff6save17Perfect_DarillsTomb`, and (from the 3-up run) `ff6save09Perfect_Zozo` and
  `ff6save29Perfect_FinalBattle`. No regression.
* **The fix's blast radius is exactly the measured stranding set.** Of the 12 saves
  comparable in both arms, 9 are byte-identical across all 20 dumps - and the 3 that
  differ (DarillsTomb, Vector, PheonixCave) are the only 3 whose census has
  `recovered>=1`. `stranded=0 recovered=0` on the other 9: the recovery never ran, so
  they cannot change, and they did not. The three collision saves are identical between
  the arms *and* identical to the carry-era `c-heavy` dumps.
* **DarillsTomb does more work with the fix** (`10 997 037` → `11 849 610` insns,
  +7.7 %). That is the expected direction: the guest keeps its stack and its `I` flag,
  so the interrupted program runs instead of being re-entered under a foreign frame. It
  still prints no `[brk]` and no `[interp_cap]`.
* **PheonixCave is the improvement**: `brk 8 → 0`, `cap 6 → 3`, `17 418 834 →
  6 047 905` insns, from one recovered frame (`f=1600 RECOVERED … S=$15BC→$15CC`).
* **Vector** stays `rc=4 brk=0 cap=3` in both arms (its dumps differ only in
  `f3000.wram.bin`): the frame event on this save is real and is repaired, and the
  runaway does not care.
* **DomaCastle and SouthFigaro** are identical in both arms and identical to
  `exe-carry3`/`c-heavy`: `stranded=0 stale=0` there, so this change does not reach them.


---

## 4. Determinism

Three legs per arm on `exe-frame`, interleaved; plus the four `exe-base` legs already on
disk as the unpatched baseline. "Bit-identical" means the sha256 of every dump, not only
the counters.

```
== DarillsTomb - exe-frame, fix ON (default)
leg              insns      cycles           of  sha256(12) of f1500.wram f3000.wram f3000.vram f3000.sram f3000.fb
k-on-s17-1    11849610    41469571    345948481  22ecf21729a1 d4bd66a33b57 4794d48bf562 314121f6d6d7 31043083f132   stranded=1 recovered=1 stale=0 nested=1
k-on-s17-2    11849610    41469571    346000489  22ecf21729a1 943b77c10603 4794d48bf562 314121f6d6d7 c254916335ba   stranded=1 recovered=1 stale=0 nested=1
k-on-s17-3    11849610    41469571    345578233  22ecf21729a1 a51ad4254bd4 4794d48bf562 314121f6d6d7 2299a11799ac   stranded=1 recovered=1 stale=0 nested=1
spread(insns) = 0.0000%  (max 11849610 - min 11849610) / min 11849610
distinct insn counts: [11849610]

== DarillsTomb - exe-frame, fix OFF (SNESRECOMP_FRAME_UNWIND=0)
leg               insns      cycles           of  sha256(12) of f1500.wram f3000.wram f3000.vram f3000.sram f3000.fb
k-off-s17-1    10800621    37928526    343943264  22ecf21729a1 c374ad77b362 4794d48bf562 d577f3e4cee2 e0590a678c01   stranded=1 recovered=0 stale=0 nested=1
k-off-s17-2    10800681    37928756    345523987  22ecf21729a1 1ed91573f463 4794d48bf562 d577f3e4cee2 e0590a678c01   stranded=1 recovered=0 stale=0 nested=1
k-off-s17-3    10996593    38679752    344615446  22ecf21729a1 8717d0f2011b 4794d48bf562 d577f3e4cee2 e52d1c30f27f   stranded=3 recovered=0 stale=0 nested=1
spread(insns) = 1.8145%  (max 10996593 - min 10800621) / min 10800621
distinct insn counts: [10800621, 10800681, 10996593]

== Vector - exe-frame, fix ON
leg              insns      cycles           of  sha256(12) of f1500.wram f3000.wram f3000.vram f3000.sram f3000.fb
k-on-vec-1    10638813    37968894    178326748  8c2f9a177cc2 f535951461ca d013bb3541c1 3ffb46f03d3f a3ee78234ae8   stranded=1 recovered=1 stale=1 nested=0
k-on-vec-2    10638813    37968894    178326748  8c2f9a177cc2 f535951461ca d013bb3541c1 3ffb46f03d3f a3ee78234ae8   stranded=1 recovered=1 stale=1 nested=0
k-on-vec-3    10638813    37968894    178326748  8c2f9a177cc2 f535951461ca d013bb3541c1 3ffb46f03d3f a3ee78234ae8   stranded=1 recovered=1 stale=1 nested=0
spread(insns) = 0.0000%  (max 10638813 - min 10638813) / min 10638813
distinct insn counts: [10638813]

== Vector - exe-frame, fix OFF
leg               insns      cycles           of  sha256(12) of f1500.wram f3000.wram f3000.vram f3000.sram f3000.fb
k-off-vec-1    10638813    37968894    178326748  8c2f9a177cc2 adcd1457cf6d d013bb3541c1 3ffb46f03d3f a3ee78234ae8   stranded=2 recovered=0 stale=1 nested=0
k-off-vec-2    10638813    37968894    178326748  8c2f9a177cc2 adcd1457cf6d d013bb3541c1 3ffb46f03d3f a3ee78234ae8   stranded=2 recovered=0 stale=1 nested=0
k-off-vec-3    10638813    37968894    178326748  8c2f9a177cc2 adcd1457cf6d d013bb3541c1 3ffb46f03d3f a3ee78234ae8   stranded=2 recovered=0 stale=1 nested=0
spread(insns) = 0.0000%  (max 10638813 - min 10638813) / min 10638813
distinct insn counts: [10638813]

== DarillsTomb - exe-base (unpatched baseline, the legs already on disk)
leg               insns      cycles           of  sha256(12) of f1500.wram f3000.wram f3000.vram f3000.sram f3000.fb
b-s17-r1       15253508    64352957    346809907  22ecf21729a1 7fc369ad0540 056d1c9ca820 60d8da478b3d 8216aa87b635   stranded=- recovered=- stale=- nested=-
b-s17-r2       15099915    65116905    346195192  22ecf21729a1 e592417f652b ff438d8e5a41 064fadc73201 d94ba1bd324f   stranded=- recovered=- stale=- nested=-
b-s17-r3       15099759    65115917    348775529  22ecf21729a1 71768e707384 ff438d8e5a41 064fadc73201 d94ba1bd324f   stranded=- recovered=- stale=- nested=-
base-s17-r1    15099660    65115290    348569577  22ecf21729a1 06da6b3c0b3b ff438d8e5a41 064fadc73201 d94ba1bd324f   stranded=- recovered=- stale=- nested=-
spread(insns) = 1.0189%  (max 15253508 - min 15099660) / min 15099660
distinct insn counts: [15099660, 15099759, 15099915, 15253508]

== DarillsTomb - exe-frame fix ON, traced leg (the sensitivity note in section 4)
leg            insns      cycles           of  sha256(12) of f1500.wram f3000.wram f3000.vram f3000.sram f3000.fb
m-on-s17    10804350    37940650    345559484  22ecf21729a1 60dd4cbb131b 4794d48bf562 d577f3e4cee2 b96425273a3b   stranded=1 recovered=1 stale=0 nested=1
w-s17       10997097    38681684    341189690  22ecf21729a1 a3259aa237f5 4794d48bf562 d577f3e4cee2 e52d1c30f27f   stranded=2 recovered=- stale=0 nested=1
spread(insns) = 1.7840%  (max 10997097 - min 10804350) / min 10804350
distinct insn counts: [10804350, 10997097]
```

**Reading it.**

* **DarillsTomb, fix ON: 3 legs, identical instruction stream.** `insns` 11 849 610 and
  `cycles` 41 469 571 in all three, and `f1500.wram`, `f3000.vram`, `f3000.sram` digests
  match across the three. Spread **0.0000 %**.
* **DarillsTomb, fix OFF, same binary**: three legs, three different counts
  (`10 800 621`, `10 800 681`, `10 996 593`), spread **1.8145 %**. The two modes are the
  ones <doc> saw as a "0.005 %" spread: its five `exe-carry` legs
  (`10 996 593 … 10 997 097`) all landed in the high mode, so the low mode was never
  sampled. The 0.005 % figure is a within-mode number and does not reproduce as a spread.
* **Unpatched `exe-base`, 4 legs**: `15 099 660 … 15 253 508`, spread **1.0189 %** -
  <doc>'s 1.0 % confirmed on the same legs. So this change takes the save from a
  swing larger than the baseline's to a reproducible value, which is the opposite of the
  risk the acceptance bar was worried about.
* **Vector**: 3 legs per arm, all bit-identical (insns, cycles, and every dump digest
  including `f3000.wram`) in both arms - `10 638 813 / 37 968 894 / of 178 326 748`,
  which is exactly <doc>'s number for this save. Reproducible before and after.
* **Residue, stated plainly**: on DarillsTomb the ON legs still differ in
  `f3000.wram.bin` and `f3000.fb.bgrx` even though `insns`, `cycles`, `vram` and `sram`
  match, so the remaining nondeterminism is not in the executed instruction stream - it
  is in the beam/DMA/render path that writes WRAM and the framebuffer without changing
  the instruction count. And a *traced* leg of the same binary and lever
  (`m-on-s17`, `SNESRECOMP_FRAME_TRACE=1`) lands at `10 804 350` insns, i.e. this save
  is still sensitive to out-of-band timing in this harness. Both are properties of the
  harness and of that save, present with the lever off; neither is caused by the fix, and
  neither is claimed fixed here.


---

## 5. The four saves that still fail: address, bytes, verdict

ROM bytes are from `<tree>/romhack-1.7.sfc` with the ExHiROM mapping
`$C0+n:addr -> n*0x10000+addr`; WRAM bytes are from the leg's own `f3000.wram.bin`.
`$00:xxxx` with `xxxx < $2000` is **WRAM**, not open bus - `snes.c:1285-1291`
(`snes_read`) returns `snes->ram[adr]` there, which corrects <doc> section 6's
"unmapped low page" label while leaving its conclusion (the byte is `$00` = BRK) intact.

### 5.1 `ff6save11Perfect_Vector-s1` - `rc=4 brk=0 cap=3` in both arms

The runaway is inside the **NMI handler**. Entry chain, read off the leg's own
`[interp_cap]` head ring: `$00FF10/5C -> $001500/5C -> $C10BA7/08 -> …`, i.e. the vector
holds `$FF10`, `$00:FF10` is `5C 00 15 00` = `JML $00:1500`, and `$00:1500` is **WRAM**
(`snes.c:1289`) where the game wrote a trampoline - this leg's `f3000.wram.bin` at
`$7E:1500` is `5C A7 0B C1` = `JML $C1:0BA7`, whose bytes are the handler prologue
`08 PHP / C2 30 REP #$30 / 48 PHA / DA PHX / 5A PHY / 8B …`.

The loop that never ends (edge counts from the bail line):

```
$C1:7B95  FE 0F 89   INC $890F,w
$C1:7B98  20 F0 79   JSR $79F0          x99 969
$C1:7B9B  B0 F8      BCS $7B95           -> back to the INC
$C1:7A07  BD C1 2F   LDA $2FC1,x        the terminator test
$C1:7A0A  30 03      BMI $7A0E           x99 969 taken (SEC path), never fall-through
$C1:7A0C  FA 18 60   PLX / CLC / RTS     ("found": carry clear, the loop exits)
```

* The table has terminators. This leg's WRAM at `$7E:2FC1` =
  [bytes removed]; the first byte with the sign bit set
  is `$7E:2FC8`. So the walk is **not** a game construct whose terminator is genuinely
  absent.
* The widths are **right**, not wrong. The bail line says `m=1 x=0`, and the ROM encodes
  itself for exactly that: `A2 08 00` at `$C1:18B3` (inside the routine the walk calls)
  is `LDX #$0008`, which needs X 16-bit (`x=0`), and `29 03` at `$C1:79F4` is `AND #$03`,
  which needs A 8-bit (`m=1`). The census agrees from the other side: `mismatch=0`,
  `unwind_gap=0` on this leg.
* The frame half is present (`stale=1 stale_sets0=1` at f=1831, delta 16) and the fix
  repairs it (`recovered=1`) - **and nothing changes**: `cap=3`, `insns` 10 638 813, the
  same in both arms. So the stranding is not what makes the walk run.

**Verdict: a DIFFERENT mechanism - (a) legitimate guest behaviour the recompiler
mishandles.** The walk's index is `X = Y + [$30]` (`98 TYA / 18 CLC / 65 30 ADC $30 /
AA TAX` at `$C1:7A02-7A06`) and the only thing that advances `[$30]` is `JSR $18B0`, an
8-round rotate/accumulate over `$2E/$30/$31` which the trace shows running **compiled**
(`$C179FF>$C118B0(aot_call x99969)`). Something in that round trip does not advance the
index the way the ROM's does, so the scan re-tests the same non-terminating offsets.
[INFERENCE] - what is measured is: no width disagreement, no surviving stranding, the
terminators are in RAM, and the loop burns ~2 M instructions in one interpreter run
(a frame is ~30 k), which is not a wait a game would intend.

### 5.2 `ff6save24Perfect_DomaCastle-s1` - `rc=4 brk=8 cap=3`, byte-identical in both arms

```
[brk] architectural BRK at $C1:A26B (m=1 x=0 e=0 sp=$15B6)
$C1:A260  22 20 28 A4   JSL $A4:2820
$C1:A264  97 26         STA $26,y
$C1:A266  A5 22         LDA $22
$C1:A268  18            CLC
$C1:A269  69 02 00      ADC #$0002      <- 3 bytes: M=0
$C1:A26C  85 22         STA $22
$C1:A26E  A5 24         LDA $24
$C1:A270  69 00 00      ADC #$0000      <- the carry chain that proves the width
$C1:A273  85 24         STA $24
```

At `M=1` the same bytes are `ADC #$02` (2 bytes) and the next fetch lands on the
immediate's high byte `$00` = architectural BRK. The `ADC #$0002` / `ADC #$0000` pair on
`$22` / `$24` is a 16-bit add-with-carry over a 32-bit pointer: the code is unambiguously
written for **M=0**, and the guest arrived at M=1.

* Not the frame half: `stranded=0 stale=0 nested=0` on this save in every arm, and its
  20 dumps are identical between the arms and to `exe-carry3`.
* Not a pairing the carry could carry: `mismatch=0`, `unwind_gap=0`, and the one driver
  rewrite on this leg (`applied=1`) is the unrelated `$C14E72` cursor <doc> fixed.
* Not variant selection either: there is **no compiled function anywhere in `$C1:A2xx`**
  (`funcs.h` has no `sub_C1A2??` entry; the nearest are `$C1:AE2C` and up), so the
  mis-decode happens under the interpreter, and the wrong `M` is simply the live state
  when the guest transfer arrived.

**Verdict: the WIDTH class, reached by a route the carry does not cover - (c) a NEW
defect.** The wrong width is delivered by a guest-internal transfer with no host
hand-off and no pairing anywhere on its path; the carry's instrument (a published pair)
does not exist at that edge, which is why `applied`/`would_apply` never fire here even
though the symptom is the same instruction read at the wrong `M`.

### 5.3 `ff6save03Perfect_SouthFigaro-s1` - `rc=4 brk=8 cap=3`, byte-identical in both arms

```
[brk] architectural BRK at $C2:A40E (m=0 x=0 e=0 sp=$15E1)
$C2:A3F0  [bytes removed]
$C2:A400  [bytes removed]
$C2:A410  [bytes removed]
                                    ^ $C2:A40E = $00 = BRK
```

Every byte in the region is in `$E0-$FA` with `$00` separators at a fixed 7-byte stride
(`$A3F6`, `$A3FE`, `$A407`, `$A40E`, `$A417`, …): it is a **table**, not code at any
width. The PC landed on a separator.

* `applied=0` **and** `would_apply=0` (<doc>, unchanged here): no recorded pairing ever
  disagreed, so this is provably not the carry's class.
* `stranded=0 stale=0 nested=0`: also not the frame half - the recovery never had an
  event to unwind on this save, and the arm comparison is byte-identical.
* The storm that follows is the doc-82 shape: seven more BRKs at `$00:0003` (WRAM `$7E0003`,
  zero) with `sp` descending 4 each time, and a cap at `entry=$00FF10 last=$00FFFF op=$FF
  sp=$4FB9` - a stack pointer the guest never legitimately held.

**Verdict: a DIFFERENT mechanism - (c) a NEW defect.** A corrupted guest-side transfer
(a jump/return whose address was computed from wrong data, upstream of anything this
instrument watches) puts the PC inside a data table. It is not (b): the table is
legitimate data, but nothing in the game makes the CPU execute a separator byte; and it
is not the frame half or the width pairing.

### 5.4 `ff6save20Perfect_PheonixCave-s1` - `brk 8 → 0`, `cap 6 → 3` with the fix

The frame event, from the leg log:

```
[frame_handoff] f=1599 irqrun-STALE site=legacy-nmi pc=$C14E72 S=$15BC published_S=$15CC delta=16
[frame_handoff] f=+  irqrun publishes during this run=0 slot=$C14E72 live_S=$15BC published_S=$15CC
[frame_handoff] f=1600 STRANDED   ... S=$15BC published_S=$15CC delta=16
[frame_handoff] f=1600 RECOVERED  ... S=$15CC published_S=$15CC delta=16
```

With the lever off, that stranded frame is followed by the storm: eight `[brk]` at
`$00:0003 (m=1 x=0)` with `sp = $15BB, $15B7, $15B3, $15AF, …` - S descending by exactly
4 per BRK, i.e. every instruction of the cycle re-raises an interrupt and pushes a whole
native frame. With the frame unwound at f=1600 **the storm does not happen**: `brk=0`.

```
arm          rc   brk  cap   insns        of
UNWIND=0      4    8    6   17 418 834   165 701 830
UNWIND=1      4    0    3    6 047 905   162 757 374
```

What is left is a different runaway: the remaining bail (`cap=3` lines = one
2-million-step cut; the lever-off arm has two bails, this one and the storm's):

```
$C1:6159  4A         LSR A
$C1:615A  66 12      ROR $12
$C1:615C  C6 18      DEC $18        M=0: the 16-bit word $0018-$0019
$C1:615E  D0 F9      BNE $6159      496 334 iterations   [interp_cap] m=0 x=0
```

At `M=0` the decrement is 16-bit, so the counter runs from whatever `$0019` holds; the
leg's own bail line says `m=0`, which is the width this code is written for - and, as on
the other two saves, `applied=0 would_apply=0`: no pairing disagreed, so the carry's
class is excluded here too.

**Verdict: the FRAME half for the storm - fixed and proven (BRK storm 8 → 0 at one
recovered event) - plus a residual DIFFERENT mechanism for the three caps: (c) a new
defect whose shape is a 16-bit counter that should not be that large.** Whether `$0019`
is legitimately non-zero at entry is a guest-data question this measurement does not
settle, and no fix is claimed for it.

### 5.5 Summary of the four

| save | frame half? | width pairing? | verdict |
|---|---|---|---|
| Vector | present (`stale=1`), repaired, **no effect on the failure** | excluded (`mismatch=0`, `unwind_gap=0`; `m=1 x=0` is the width the bytes encode) | **different mechanism** - (a) legitimate walk, index not advancing |
| DomaCastle | absent (`stranded=0 stale=0`) | same *effect* (wrong M), no pairing on the path; no compiled body in the page | **width class, uncovered route** - (c) new defect |
| SouthFigaro | absent | provably absent (`applied=0 would_apply=0`) | **different mechanism** - (c) new defect: corrupted transfer into a data table |
| PheonixCave | **present and causal** (`stale=1` → BRK storm); removed by the fix (`brk 8→0`) | provably absent (`applied=0 would_apply=0`) | **frame half fixed**; residual shift-loop runaway is (c) new defect |


---

## 6. Not done, and why

* **The re-entry itself is not fixed.** The instrument proves the frame driver is
  re-entered while an interrupt run is open (`NESTED-PUSH … open_idx=6`, one per
  DarillsTomb leg), and the recovery makes the guest survive it, but the re-entrant call
  - something inside `interp_bridge_run_interrupt` reaching
  `snes_beam_frame_driver_run_frame()` again - is a separate and bigger defect: two field
  loops are live at once and the outer one's deadline/beam state is abandoned. Pinning it
  needs a host-stack trace at the push, which this change deliberately does not add.
* **Vector's non-terminating walk** is classified (section 5) but not root-caused: that
  needs per-iteration values of `X`, `Y`, `$30`, `$2C`, `$890F`, a different instrument.
* **PheonixCave's remaining shift loop** is not resolved: whether `$0019` is legitimately
  non-zero at entry is a guest-data question this measurement does not answer.
* The `$00:1500` NMI trampoline is written by the game into WRAM at run time - the Vector
  leg's dump has `5C A7 0B C1` there, the DarillsTomb leg's dump has zeros - so the NMI
  entry cannot be reasoned about from the ROM image alone.

---

## Appendix A. Artefacts

| path | what |
|---|---|
| (this note's source doc) | — |
| `evidence/frame-vs-carry3.diff` | the diff (`fw-carry3-snapshot` -> `fw-fix`), 5 files |
| `evidence/<doc>-gate-table.txt`, `<doc>-gate-table-h.txt` | the gate tables as generated |
| `evidence/<doc>-determinism*.txt` | the determinism tables (counters + dump digests) |
| `evidence/<doc>-window-s17-{off,on}.txt`, `<doc>-stale-lines.txt` | the mechanism traces |
| `evidence/cmp-G-on-vs-*.txt`, `cmp-H-on-vs-*.txt` | the dump-for-dump comparisons |
| `exe-frame/IDENTITY` | the measured binary |
| `fw-carry3-snapshot/`, `fw-fix/` | the before and after source states |
| `logs/frame-p{1,2,3,4,5,6,7}.status` | one line per leg, verbatim |
| `run-frame-p{1..7}.sh`, `frame-table.py`, `frame-determinism.py` | the harness added for this task |

## Appendix B. Commands (<build-host>, root; heavy jobs via `guarded-run`)

```sh
# source state before / after
cp fw-fix/runner/src/{cpu_state.h,beam_frame_driver.c,common_rtl.c} fw-carry3-snapshot/
cp fw-fix/runner/src/snes/interp_bridge.{c,h} fw-carry3-snapshot/

# build exe-frame (guarded run)
bash <tree>/romhack-exp/handoff-width/run-frame-build.sh

# the gate, both arms of one binary (15 saves @3000 frames, 3 workers)
bash hw-corpus.sh run exe-frame G-on  corpus-3000-15 3
bash hw-corpus.sh run exe-frame G-off corpus-3000-15 3 SNESRECOMP_FRAME_UNWIND=0
# the three saves that collide in the oversubscribed race
bash hw-corpus.sh run exe-frame H-on  corpus-3000-heavy 3
bash hw-corpus.sh run exe-frame H-off corpus-3000-heavy 3 SNESRECOMP_FRAME_UNWIND=0

# the mechanism, every push and run end in a frame window
bash hw-corpus.sh run exe-frame m-off-s17 corpus-f-s17 1 \
     SNESRECOMP_FRAME_UNWIND=0 SNESRECOMP_FRAME_TRACE=1 \
     SNESRECOMP_FRAME_TRACE_FROM=2610 SNESRECOMP_FRAME_TRACE_TO=2625
bash hw-corpus.sh run exe-frame m-on-s17  corpus-f-s17 1 \
     SNESRECOMP_FRAME_TRACE=1 SNESRECOMP_FRAME_TRACE_FROM=2610 SNESRECOMP_FRAME_TRACE_TO=2625
bash hw-corpus.sh run exe-frame m-on-vec  corpus-f-vec  1 SNESRECOMP_FRAME_TRACE=1 \
     SNESRECOMP_FRAME_TRACE_FROM=1826 SNESRECOMP_FRAME_TRACE_TO=1840
bash hw-corpus.sh run exe-frame m-on-pc   corpus-f-pc   1 SNESRECOMP_FRAME_TRACE=1 \
     SNESRECOMP_FRAME_TRACE_FROM=1594 SNESRECOMP_FRAME_TRACE_TO=1610

# determinism (3 per arm, interleaved) and the tables
bash run-frame-p6.sh            # build + windows + gate + k-*/n-* legs + comparisons
python3 frame-table.py corpus15-base d3-corpus15 G-off G-on
python3 frame-table.py c-heavy H-off H-on
python3 frame-determinism.py ff6save17Perfect_DarillsTomb-s1 k-on-s17-1 k-on-s17-2 k-on-s17-3
python3 frame-determinism.py ff6save17Perfect_DarillsTomb-s1 k-off-s17-1 k-off-s17-2 k-off-s17-3
python3 frame-determinism.py ff6save11Perfect_Vector-s1  k-on-vec-1  k-on-vec-2  k-on-vec-3
python3 frame-determinism.py ff6save11Perfect_Vector-s1  k-off-vec-1 k-off-vec-2 k-off-vec-3
python3 frame-determinism.py ff6save17Perfect_DarillsTomb-s1 b-s17-r1 b-s17-r2 b-s17-r3 base-s17-r1
IDS=$(awk '{print $1}' out/G-on/entries.txt)
bash cmp-corpus.sh G-on G-off         $IDS
bash cmp-corpus.sh G-on d3-corpus15   $IDS
bash cmp-corpus.sh G-on corpus15-base $IDS
bash cmp-corpus.sh H-on H-off ff6save03Perfect_SouthFigaro-s1 ff6save09Perfect_Zozo-s1 ff6save29Perfect_FinalBattle-s1
bash cmp-corpus.sh H-on c-heavy ff6save03Perfect_SouthFigaro-s1 ff6save09Perfect_Zozo-s1 ff6save29Perfect_FinalBattle-s1
```

---

## Appendix C. Verification commands run on this change (<build-host>, 2026-12-13)

```
# build: exe-frame = fw-fix (carry + frame census + recovery), incremental in build-fix
bash <tree>/romhack-exp/handoff-width/run-frame-build.sh
  -> BUILD-frame rc=0 compiled_TUs=7
  -> cc99bf3aebde7719c88bc8c979a2efe905c88b801948bb2f1af2a89acf4de7ed  exe-frame/FinalFantasyIiiSNESRecomp
  -> no `error:` and no `warning:` line mentioning interp_bridge.c or beam_frame_driver.c

# the two frame-driver unit tests that #include beam_frame_driver.c (the recipe is the
# repo's own: tests/test_beam_events.py). Stubs added for the new census API.
gcc -std=c11 -O1 -DSNESRECOMP_REVERSE_DEBUG=0 -ffunction-sections -fdata-sections \
    -Irunner/src -Irunner/src/snes -Itests/dma tests/frame_driver/exact_rules_test.c \
    runner/src/snes/snes.c runner/src/snes/dma.c runner/src/snes/sdd1.c -lm -o exact.exe
./exact.exe   -> "exact rules: NMI after the instruction with a cycle from H=6,
                  60-clock sequence, late NMI in its field PASS"            rc=0
gcc ... tests/frame_driver/field_end_test.c ... -o field.exe
./field.exe plain      rc=0
./field.exe exact      rc=0
./field.exe exact-wai  rc=0
(system python3 on <build-host> has no pytest module, so the tests were compiled and run with
 the exact command lines tests/test_beam_events.py uses.)

# the gate, both arms, and the corpus legs: logs/frame-p{1..7}.status, out/G-*, out/H-*,
```

# tests/test_interrupt_tail.py's two fixtures (they LINK the real
# runner/src/snes/interp_bridge.c, i.e. the file this change lives in).

# NOTE on those two fixtures (measured 2026-12-13): the link failure is PRE-EXISTING and
# belongs to the <doc> carry, not to this change. `interp_bridge.c` calls
# `cpu_aot_resume_row_widths` four times in <doc>'s own published source
# (`fw-carry3-snapshot/interp_bridge.c`, the tree `exe-carry3` was built from), and that
# symbol is defined in `runner/src/cpu_state.c` - the one translation unit
# `tests/test_interrupt_tail.py` does not put on these fixtures' command line. So
# `interrupt_tail_test.c` and `bridge_test.c` stopped linking when the width census
# landed, and they fail identically with and without this change. Follow-up for this
# line of work: add `runner/src/cpu_state.c` (or a stub for that one symbol) to the
# fixture recipe; not done here, because that recipe is outside the files this task owns
# and silently patching it would hide a real coupling between the census and cpu_state.c.
