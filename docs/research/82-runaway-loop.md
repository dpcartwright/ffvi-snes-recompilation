# 82. The `$00:0003` runaway loop is a BRK storm from a WRONG-WIDTH interpreter entry

*(Copied from <build-host> `romhack-exp/runaway-loop/<doc>.md` by Main. Author: RunawayLoop
(<host-name>), 2026-12-13. Follows docs 79-81.)*

## Headline

**It is a RECOMPILATION DEFECT, it is not a game loop at all, and it explains both the
residue doc 81 found and the non-determinism doc 80 mis-attributed.** The fix is now in
flight as `FixHandoffWidth`.

The chain, every link measured:

1. Frame 2615, the host entered the interpreter at guest `$C1:4E6A` with `X=1`. Those
   bytes are `$C0 $40 $00 $D0 $F4` = `CPX #$0040` (3 bytes at X=0) + `BNE $4E6A`.
2. At X=1 the same bytes decode as `CPX #$40` (2 bytes), so PC lands on `$C1:4E71` -
   **the high byte of the immediate** - where `$00` is `BRK` in native mode. The host's
   own log says it: `[brk] architectural BRK at $C1:4E71 (m=1 x=1 e=0 sp=$15AE)`.
3. `BRK` vectors to `$00:FFFF` (`$FF`, an undefined 4-byte opcode); PC+4 wraps to
   `$0003` where `$7E:0003` is `$00` = `BRK` again. It cannot exit, re-raising the same
   interrupt into the same dead vector and pushing 4 stack bytes per pass - **that push
   pattern IS the 4-byte 'fill' doc 81 measured as WRAM residue**.

## The four answers

1. **Defect, not game property.** On the interpret-everything path (`SNESRECOMP_LLE_BOUNCE=0`,
   the framework's own A/B lever) the storm does not exist: 0 steps at all three addresses
   and two 20,000-frame runs identical to the digit (`insns=167829557 cycles=574449700`),
   with byte-identical wram/sram/vram/oam/cgram/framebuffer dumps. The baseline storms
   instead (screen frozen frame 2620-20000) and does 42% LESS work than the pure
   interpreter - it is not playing the game.
2. **The loop causes the non-determinism.** Frames 1-2616 are bit-identical between two
   baseline runs; first differing frame is **2617** and the delta there is exactly the
   storm's instruction count (`steps` +1530 = `loop_steps` +1530). First differing state:
   the beam/time record at f2617, then 1901 bytes of the WRAM low page at f2618 (the
   storm's own pushed frames). First differing register: the **stack pointer**. The
   storm's entry is perfectly reproducible (frame 2615 in all 14 baseline legs).
3. **Entry and no-exit** as in the chain. The build's generated table knows that PC only as
   `aot-resume $C14E6A m0x0` - **no M1X1 body exists**. Healthy saves run it 495136 /
   320608 / 14553 times with `$C1:4E71` never executed. Same bytes in the vanilla ROM, so
   it is not a hack bug; at the correct width real hardware never fetches an opcode there.
   Not a lost mitigation either: 8 other landing/poll-gate/deadline levers leave it untouched.
4. **Cost: 58.7-96.8% of ALL interpreted instructions in 9 of the 12 story saves** (0% in
   NarsheMines-GodMode and Blackjack, 0.73% in KefkasTower). This CORRECTS doc 81's
   '60.6% / 39-61%', which counted only 2 of the 3 loop addresses and missed the
   `$00:FFFF` fetch. On save17 the count is NOT stable (107567908 / 117923875 / 118855736;
   spread 11287828 = the entire instruction spread - subtract it and the real work is
   identical to the instruction in all three legs). It IS stable on `ff3_save04` and
   `PheonixCave`, so the storm is necessary but not sufficient: save17's slices are
   separated by HOST-TIMED boundaries (watchdog, step cap, deadline).

## A/B sweep (16 legs)

Only three levers remove it, and all three gate the interpreter<->compiled-body hand-off:
`LLE_BOUNCE=0`, **`AOT_RESUME=0`**, **`HANDBACK_CONTINUE=0`** (they land within 0.05% of
each other: `of` 131031884 / 131031923 / 131099127, versus ~336M for every storming leg).
`NO_POLLGATE`, `LOOP_LANDING`, `ENTRY_LANDING`, `START_LANDING`, `VECTOR_LANDING`,
`NESTED_DEADLINE`, `WRAM_JML_FOLD`, `NO_D9FF` change nothing. `NMI_LANDING=1` aborts at
frame 48 (`SIGABRT in recomp func: interp@$00FF10`), documenting why the corpus pins it
to 0.

## The fix (now running as FixHandoffWidth)

1. **Detector, cheap:** fail any corpus leg whose stderr contains `[brk] architectural BRK`
   or `[interp_cap]`. Both are already printed and both were in every broken leg.
2. **The fix:** a resume target's width must come from the TARGET's recorded variant, and
   an entry whose width does not exist for that PC must be REFUSED, not run at the
   caller's width.

## Not established

Which exact line supplies the wrong X (the fix task's first job); the M-bit discrepancy
between arms; the storm's fate after a step-cap bail; and three multi-hour/vector story
saves still without baseline coverage.

---

# <doc> - the runaway `$00:0003` loop is a BRK storm caused by a wrong-width interpreter entry

**Task.** Characterise the `$00:0003 / $00:0005 / $00:FFFF` loop and the
non-determinism of `ff6save17Perfect_DarillsTomb-s1`, and decide which causes the
other. Four questions, one answer each, with the command and the raw output behind it.

**Author.** RunawayLoop (<host-name>), 2026-12-13. Follows and corrects
`romhack-exp/wram-capture/<doc>.md` (doc 81 sec.6).

**Host / artifacts.** <build-host>, tree `<tree>`; binary
`romhack-exp/wram-capture/exe/FinalFantasyIiiSNESRecomp`, sha256
`5424d0e30a1ef8c875886dc49899efb2eb1f987dca46a749fd6113d6c0c87145` (its `IDENTITY`
file points at `root-payoff/witness-gate/exe-F`, read-only). ROM
`<tree>/romhack-1.7.sfc` (3c128e41), control `vanilla-ff3.sfc` (10eccc5d).
Everything this task wrote is under **`<tree>/romhack-exp/runaway-loop/`**:
`run-leg2.sh` (bounded pctrace leg), `rl-direct.sh`, `loopfilter.py`,
`cmplegs.py`, `loopcost.py`, `longsum.py`, `run1.sh`, `pipes/*` (perframe.csv,
entry.txt, other.log, summary.json), `cov/*` (tier-2 captures), `logs/*`,
`ab.tsv`, `loopcost-sweep.json`. Nothing outside that directory was written.
No commit; `witness-gate/`, `mirror-policy/`, `analysis1-t11/` were read only.

---

## 0. The four answers

**It is a recompilation defect, and the loop causes the non-determinism - not the
other way round.**

1. **Game property or recompilation defect? RECOMPILATION DEFECT.** On the
   interpret-everything path (`SNESRECOMP_LLE_BOUNCE=0`, the framework's own
   A/B lever, same binary, same host, same scheduler, no recompiled body runs)
   the loop **does not exist**: 0 steps at `$00:0003`, `$00:0005`, `$00:FFFF` in a
   20 000-frame leg, and 22.19 M instructions traced in 2 700 frames against the
   baseline's 14.89 M (it does *more* real work). Over 20 000 frames the
   interpreter path gives `insns=167829557 cycles=574449700 of 942171740` -
   **identical to the digit in two independent runs**, and identical state dumps
   (`wram/sram/vram/oam/cgram/fb/regs/info/apu/dma` all SAME) at every sampled
   frame. The baseline on the same save gives `118358493 / 128714460 / 129646321`
   instructions in three runs (spread 11.3 M). The interpreter is the same core in
   both arms; only the compiled-body dispatch differs.

2. **Loop's fault or amplification? THE LOOP GENERATES IT, and the loop's entry is
   reproducible.** Every baseline leg enters the storm at frame **2615**, in every
   run. Frames 1-2616 are bit-identical between two baseline runs in *every*
   dumped array; the first differing ruler row is frame **2617** and the delta in
   that row is *exactly* the runaway loop's own instruction count
   (`steps` +1530 and `loop_steps` +1530, nothing else differs). So the fork is
   **inside the loop**, not upstream of it: the guest is stuck, and how many
   2-instruction slices the host fits into a frame varies run to run. The first
   differing *state* is the beam/time record at f2617 (`info.json`:
   `master_clock`, `beam_master_clock`, `vpos`, `hpos`) and then, at f2618, 1 901
   bytes in the WRAM low page - the storm's own 4-byte stack frames
   (SP walks `$15AE, $15AA, $15A6, ...`, 4 bytes per BRK). Game-visible state
   (sram/vram/cgram/framebuffer) diverges only 3 frames later, at f2620.

3. **What enters it, and why never exit?** Not a game jump. The host **entered the
   interpreter at `$C1:4E6A`** (an `entry` edge, no predecessor PC) inside the NMI
   task run with the **wrong index width X**. At that PC the code is a 32-iteration
   copy loop; with X=0 its `CPX #$0040` is 3 bytes and control flows
   `$4E6F => $4E72` (the `BNE`), which is what every healthy save does - 14 553
   times in `ff3_save04-s1`, with `$C1:4E71` **never executed**. With X=1 that same
   immediate is decoded as `CPX #$40` (2 bytes) and PC lands on `$C1:4E71`, which is
   the immediate's **high byte `$00`** - and in native mode `$00` is architectural
   **BRK**. The host reports it verbatim ("a guest that reaches BRK is off the
   rails") and vectors it into the dead vector page at `$00:FFFF`; `$FF` there is an
   undefined 4-byte opcode whose `PC+4` wraps to `$0003`, and `$7E:0003` is `$00` =
   BRK again. It never exits because **every instruction of the cycle re-raises the
   same software interrupt into the same dead vector**: there is no flag to
   converge, no handler to return to, and the only thing that ever stops a slice is
   the host (the 2 M-step cap, the frame deadline, the 5 s wall-clock watchdog).
   Original hardware would have done exactly the same *given that PC and that
   width* - which is why the width is the defect: the game's own bytes at
   `$C1:4E6F-$4E73` are `$C0 $40 $00 $D0 $F4` in the **vanilla** ROM as well, and
   are only ever correct with X=0.

4. **Cost, and is it stable?** The loop is **58.7-96.8 % of all interpreted
   instructions** in 9 of the 12 swept story saves (0 % in 2, 0.73 % in one) -
   much larger than the 39-61 % in doc 81 sec.6, which counted only 2 of the 3
   loop PCs and missed the `$00:FFFF` fetch (bank `$FF` is outside that task's
   "shadow class" filter). It is **NOT stable**: three baseline legs of
   `ff6save17` at 20 000 frames report loop instruction counts that differ
   (table in sec.5), and five 2 700-frame legs with per-instruction counting give
   loop steps 2 490 120 / 2 546 076 / 2 542 908 / 2 492 224 / 2 531 914 on the
   same save and the same binary. **The loop's iteration count is itself the
   non-deterministic quantity**, which is the mechanism asked about.

---

## 1. What the loop actually is (corrected shape)

Doc 81 sec.6 described `$00:0003 => $00:0005 => $00:FFFF => $00:0003`, a
three-instruction guest cycle. Per-instruction tracing with
`SNESRECOMP_INTERP_PCTRACE=1` plus the runtime's `pre-/post-runOpcode` lines
(which carry the cycle charge and the PC *after* the instruction) shows the real
shape: a **two-instruction interrupt storm**, in which the PC after the second
instruction is `$00:FFFF` because that instruction *is* a BRK.

```
$ RING=1500 AFTER=600 SNESRECOMP_IBRWATCH=00ffff-00ffff SNESRECOMP_IBRWATCH_FRAME=2620 \
      bash runaway-loop/run-leg2.sh c1 ff6save17Perfect_DarillsTomb-s1 2700 2620
  [pctrace] step=1 pc=00FFFF op=FF
  [pctrace] step=1 pre-runOpcode pc=00FFFF
  [pctrace] step=1 post-runOpcode cyc=5 pc=00:0003     <- undefined $FF: 4 bytes, PC+4 wraps
  [pctrace] step=1 pc=000003 op=00
  [pctrace] step=1 pre-runOpcode pc=000003
  [pctrace] step=1 post-runOpcode cyc=8 pc=00:FFFF     <- $00 = BRK: the vector IS the next PC
  [pctrace] step=1 pc=00FFFF op=FF
  [pctrace] step=1 post-runOpcode cyc=5 pc=00:0003
  [pctrace] step=2 pc=000003 op=00
  [pctrace] step=2 post-runOpcode cyc=8 pc=00:FFFF
```

The host says the same thing in its own words, from the same leg
(`pipes/base.other.log`, same for `c1`/`e4`):

```
=== WATCHDOG: Frame 2616 exceeded 5.0s ===
Game mode: 0 | WatchdogCheck calls: 0
Call stack (most recent first):
  [0] sub_C2B8A4_M1X0
  [1] sub_C10B73_M1X0
  [2] interp@$00FF10
[brk] architectural BRK at $C1:4E71 (m=1 x=1 e=0 sp=$15AE) -- vectoring; a guest that reaches BRK is off the rails
[brk] architectural BRK at $00:0003 (m=1 x=1 e=0 sp=$15AA) -- vectoring; a guest that reaches BRK is off the rails
[brk] architectural BRK at $00:0003 (m=1 x=1 e=0 sp=$15A6) -- vectoring; ...
[brk] architectural BRK at $00:0003 (m=1 x=1 e=0 sp=$15A2) -- vectoring; ...
[brk] architectural BRK at $00:0003 (m=1 x=1 e=0 sp=$159E) -- vectoring; ...
[interp_cap] entry=$00FF10 last=$000005 op=$00 m=1 x=1 db=$7E sp=$40BA a=$0000 flag=$00
[interp_cap] head: $00FF10/5C $001500/05 $001502/00 $00FFFF/FF $000003/B5 $000005/00 $00FFFF/FF $000003/B5
[interp_cap] edges: $00FF10>$001500(jump x2) $001500>$C10BA7(jump x1) $C10BBF>$C10D42(jump x1)
   $000000>$C14E6A(entry x1) $C14E71>$00FFFF(vector x1) $000003>$00FFFF(vector x1386)
   $000005>$00FFFF(vector x667599) $001502>$00FFFF(vector x1)
```

Read line by line, this is the whole mechanism:

* The run is an **NMI run** (`entry=$00FF10`, the `interp@$00FF10` frame in the
  watchdog's call stack). `$00:FF10` holds `5C` = `JML` into the WRAM trampoline at
  `$1500`, which in a healthy leg holds `5C A7 0B C1` = `JML $C1:0BA7`
  (`xxd -s 0x1500` of `out/lg-i17-1/f2620.wram.bin`), and the edge ring confirms it:
  `$00FF10>$001500(jump) $001500>$C10BA7(jump) $C10BBF>$C10D42(jump)`.
* Then `$000000>$C14E6A(entry x1)`: the host put the interpreter at `$C1:4E6A` - a
  **host-side entry**, not a guest transfer.
* `$C14E71>$00FFFF(vector x1)`: the first BRK, one time.
* `$000003>$00FFFF(vector x1386)` then `$000005>$00FFFF(vector x667599)`: the
  self-sustaining storm. The PC inside the storm *moves* (`$0003`, then `$0005`)
  because each BRK pushes 4 bytes of return address into the WRAM low page that the
  storm is simultaneously fetching instructions from - that is the "4-byte fill"
  doc 81 sec.4 measured, and it is why doc 81 saw three PCs where the storm is
  really two.

The stack erosion is visible in the `[brk]` SP column (`$15AE => $15AA => $15A6 =>`,
4 bytes per iteration, SP at `$40BA` by the time of the step-cap report). The low
page at f2620 in a hung leg is the storm's own pushed frames, repeated:

```
$ xxd -l 32 out/t1/f20000.wram.bin        # hung baseline leg (doc 81's own t1)
00000000: 0700 0037 0700 0037 0700 0037 0700 0037  ...7...7...7...7
```

while the interpret-everything leg at the same frame has ordinary game data there.

---

## 2. Q1 - the same save on the interpreter path

Two independent levers turn the recompiled bodies off; the framework defines the
comparison itself (`external/snesrecomp/docs/LLE_SCHEDULER.md`:
"`SNESRECOMP_LLE_BOUNCE=0` restores interpret-everything (the A/B differential
lever - bounced vs interpreted must be guest-state bit-exact)", and the runtime
prints its effective policy at startup).

```
$ RING=200 AFTER=60 WCTIMEOUT=900 SNESRECOMP_LLE_BOUNCE=0 \
      bash runaway-loop/run-leg2.sh lle0 ff6save17Perfect_DarillsTomb-s1 2700 2615
[run-leg] lle0 rc=0 filterrc=0 exe=exe
interp-stats exit f=2700 insns=22188854 cycles=75788480 of 131031884 (57.8397% interpreted)
traced=22192185 loop=0 first_loop_frame=None entry_bytes=0 capped=False
```

`loop=0` means: zero traced steps at `$000003`, `$000005`, `$000006`, `$000007`,
`$0000FF`, `$00FFFF` over 22 192 185 interpreted instructions. The baseline in the
same batch reports `loop=2531914 first=2615`.

**Cycle counts, and determinism, 20 000 frames** (`cov/` = the runtime's own tier-2
capture; `logs/lg-*.log` the ruler):

```
$ python3 runaway-loop/longsum.py
lg-a17-1  ff6save17  insns=128714460 cycles=718218547 of 994955497
lg-a17-2  ff6save17  insns=118358493 cycles=719087899 of 997702186
lg-a17-3  ff6save17  insns=129646321 cycles=718029127 of 995382077
lg-i17-1  ff6save17  insns=167829557 cycles=574449700 of 942171740
lg-i17-2  ff6save17  insns=167829557 cycles=574449700 of 942171740
```

| arm | what runs | insns (3 runs) | interp cycles | `of` | storm |
|---|---|---|---|---|---|
| baseline (exe-F) | compiled bodies + interpreter | 118 358 493 / 128 714 460 / 129 646 321 | 719 087 899 / 718 218 547 / 718 029 127 | 997 702 186 / 994 955 497 / 995 382 077 | yes |
| **interpret-everything** | interpreter only | **167 829 557 / 167 829 557** | **574 449 700 / 574 449 700** | **942 171 740 / 942 171 740** | **no** |

* **The interpreter path is deterministic on this save** - identical instruction
  count, identical cycle count, identical `of`, and byte-identical state dumps:
  `cmplegs.py l1 l1b` reports `IDENTICAL ruler over all 2699 frames` plus
  `wram/sram/vram/oam/cgram/fb/regs/info/apu/dma = SAME` at f2614, f2617, f2620,
  f2622. The 2 700-frame legs (`l1`, `l1b`, pctrace on) and the 20 000-frame leg
  (`i17-1`, tier-2 on, pctrace off) all produce the **same** f2620 framebuffer
  hash `1811ad27ba6f` and wram hash `4b656af6b562` - three different instrumented
  runs, one state.
* The baseline is **not** deterministic on this save (3 runs, spread 11 287 828
  instructions), which is doc 81 sec.1's nine-run result reproduced with a
  different instrument.
* The interpreter path is not "the same run, slower": it executes **42 % more
  instructions** (167.8 M vs 128.7 M) than the baseline over the same 20 000
  frames, because the baseline is not running the game - it is storming. The same
  holds on a save the baseline reproduces bit-for-bit (`ff3_save04-s1`), where the
  storm is 58.71 % of the leg:

```
a04-1  ff3_save04-s1  insns=137033756 cycles=702619808 of=892885979   loop=80451918  (58.71 %)
a04-2  ff3_save04-s1  insns=137033756 cycles=702619808 of=892885979   loop=80451918  (58.71 %)
i04-1  ff3_save04-s1  insns=189631370 cycles=640439309 of=947116531   loop=         0  (0.00 %)
a20-1  PheonixCave    insns=119019730 cycles=743814661 of=807595526   loop=115243189 (96.83 %)
i20-1  PheonixCave    insns=209297852 cycles=704390426 of=954124744   loop=         0  (0.00 %)
```

* The baseline's framebuffer is **frozen** from f2620 to f20000 while the
  interpreter's keeps changing:

```
lg-a17-2 f2620  fb= d94ba1bd324f (229376) distinct4x=29   wram= e592417f652b
lg-a17-2 f20000 fb= d94ba1bd324f (229376) distinct4x=29   wram= e592417f652b   <- frozen
t1       f20000 fb= d94ba1bd324f (229376) distinct4x=29   wram= fddce327f964   <- same frozen screen
i17-1    f2620  fb= 1811ad27ba6f (229376) distinct4x=120  wram= 4b656af6b562
i17-1    f20000 fb= 85df650461cf (229376) distinct4x=83   wram= efcafa4ba1ea   <- still playing
```

**Verdict for Q1: the loop is not a property of the game. It is created by the
recompiled-body dispatch. The interpreter path - same core, same host, same movie,
same SRAM - never reaches any of its three addresses and is exactly reproducible.**

---

## 3. Q2 - where the two runs actually part company

The instrument is the runtime's own per-frame ruler (`FF3_FRAMECLK="1:N"`, printed
as `fclk f= master= cycles=`) interleaved in the same stderr stream as the
per-instruction trace, so each frame row also carries the **cumulative interpreted
step count and the cumulative loop step count**
(`runaway-loop/pipes/<leg>.perframe.csv`, produced by `loopfilter.py`; compared by
`cmplegs.py`).

```
$ python3 runaway-loop/cmplegs.py d1 d2      # both: exe-F, 2700 frames, same config
d1 vs d2: 2698 common frames (A to 2699, B to 2699)
  FIRST DIFFERING FRAME: 2617
     master     A=2251725302     B=2249223782     delta=-2501520
     cycles     A=321353598      B=320981990      delta=-371608
     steps      A=12398676       B=12400206       delta=+1530
     loop_steps A=1504           B=3034           delta=+1530
  frames differing on cumulative steps: 83 (first 2617)
  frames differing on cumulative LOOP steps: 83 (first 2617)
     f=2614  A=[934466858, 127336921, 12068667, 0]  B=[934466858, 127336921, 12068667, 0]
     f=2615  A=[934824266, 127381900, 12069484, 0]  B=[934824266, 127381900, 12069484, 0]
     f=2617  A=[2251725302, 321353598, 12398676, 1504]  B=[2249223782, 320981990, 12400206, 3034]   <-- DIFFER
  f2614   wram.bin=SAME sram.bin=SAME vram.bin=SAME oam.bin=SAME cgram.bin=SAME fb.bgrx=SAME regs.json=SAME info.json=SAME apu.tsv=SAME dma.tsv=SAME
  f2616   wram.bin=SAME ... (all SAME)
  f2617   wram.bin=SAME sram.bin=SAME vram.bin=SAME oam.bin=SAME cgram.bin=SAME fb.bgrx=SAME regs.json=DIFF info.json=DIFF apu.tsv=SAME dma.tsv=SAME
  f2618   wram.bin=DIFF sram.bin=SAME vram.bin=SAME oam.bin=SAME cgram.bin=SAME fb.bgrx=SAME regs.json=SAME info.json=DIFF apu.tsv=SAME dma.tsv=SAME
  f2620   wram.bin=DIFF sram.bin=DIFF vram.bin=DIFF oam.bin=SAME cgram.bin=DIFF fb.bgrx=DIFF regs.json=DIFF info.json=DIFF apu.tsv=DIFF dma.tsv=SAME
  f2622   wram.bin=DIFF sram.bin=DIFF vram.bin=DIFF oam.bin=SAME cgram.bin=DIFF fb.bgrx=DIFF regs.json=DIFF info.json=DIFF apu.tsv=DIFF dma.tsv=SAME
  f2618.wram.bin: 1903 differing bytes, first 12 ($7E: addr A->B):
     $0000:0E->07, $0001:20->00, $0003:00->B5, $0004:00->05, $0005:08->00, $0007:08->B5, ...
     of which in the WRAM low page (<$2000): 1901
  f2620.wram.bin: 2051 differing bytes, first 12 ($7E: addr A->B):
     $0003:37->36, $0007:37->36, $000B:37->36, $000F:37->36, ... (period 4)
     of which in the WRAM low page (<$2000): 2049
```

And the control, the same comparison on the interpret-everything arm:

```
$ python3 runaway-loop/cmplegs.py l1 l1b
l1 vs l1b: 2699 common frames (A to 2699, B to 2699)
  IDENTICAL ruler over all 2699 frames
  f2614 ... all SAME    f2617 ... all SAME    f2620 ... all SAME    f2622 ... all SAME
```

**Read:**

* Doc 81 sec.6's "every pair first differs at frame 2617" is **confirmed**, and now
  has a subject: the first thing that differs is **the number of storm instructions
  the frame contained**. `steps` and `loop_steps` move by the same +1530 - i.e.
  100 % of the first divergence is the loop and 0 % is anything upstream. Frames
  1-2616 are bit-identical in every dumped array, cumulative step count included.
* The divergence point is **inside** the storm. The storm starts at frame 2615
  (`first_loop_frame=2615` in all 14 baseline legs of sec. 6), so the loop is
  already running two frames before anything measurable differs. It is not
  downstream of an upstream fork; there is no upstream fork.
* First differing *state*: at f2617 only the time/beam record differs
  (`info.json` = `master_clock`, `beam_master_clock`, `vpos`, `hpos`; `regs.json` =
  the PPU snapshot). At f2618 the first differing bytes are 1 901 of 1 903, all in
  the **WRAM low page** - the addresses the storm pushes its BRK frames into and
  fetches its opcodes from. Named concretely: `$7E:0003` = `$00` in run A and `$B5`
  in run B; the pushed return-address bytes `$7E:0000/0001` = `0E 20` vs `07 00`.
* First differing *register*: the **stack pointer**, which the storm moves 4 bytes
  per iteration (`$15AE, $15AA, $15A6 ...` at the `[brk]` reports, `$40BA` at the
  step-cap report). 1530 instructions = 765 BRK pushes = 3 060 stack bytes, which is
  exactly the per-run difference in SP at the frame boundary.
* Why the count varies: the storm makes no guest progress, so a frame ends only by
  host action - the master deadline, the 2 M-step cap (`interp_bridge.c:2161`,
  reported as `[interp_cap]`), or the wall-clock watchdog
  (`=== WATCHDOG: Frame 2616 exceeded 5.0s ===`). During the storm the guest master
  clock runs far past a frame's worth: frame 2615 `master=934 824 266`, frame 2617
  `master=2 251 725 302` = **+1.32e9 master cycles in two frames**, about 3 700
  frames of guest time. Between two runs that runaway quantity slips by an exact
  number of frame periods (delta 2 501 520 = 7 x 357 360). The slice count is set
  by host timing, not by the guest program.

**Verdict for Q2: the non-determinism is generated by the loop. The loop's *entry*
is reproducible (frame 2615 in every run, identical state through frame 2616); the
storm's slice count per frame is not, and that is what forks the run. The loop is
therefore the cause of the divergence, not an amplifier of a divergence that
already existed.**

---

## 4. Q3 - what enters the loop, and why it never exits

### 4.1 the guest code at the entry PC

`$C1:4E60-$4E79`, from `dd if=romhack-1.7.sfc bs=1 skip=85600 count=32 | xxd`. The
vanilla image is byte-identical there except `$4E61` (a table pointer), so nothing
about this code is hack-specific:

```
$C1:4E60  BF BB E0 C2   LDA $C2E0BB,x
$C1:4E64  85 10         STA $10
$C1:4E66  A4 00 ..      LDY #..
$C1:4E68  B7 10         LDA ($10),y
$C1:4E6A  99 D5 56      STA $56D5,y     <- the PC the host entered the interpreter at
$C1:4E6D  C8            INX
$C1:4E6E  C8            INX
$C1:4E6F  C0 40 00      CPX #$0040      <- 3 bytes with X=0; 2 bytes if X=1
$C1:4E72  D0 F4         BNE $4E6A
$C1:4E74  7B            TDX
$C1:4E75  E2 20         SEP #$20
```

`$C1:4E71` is **the high byte of the `CPX #$0040` immediate**. It is not an
instruction: the loop copies 32 entries with `INX INX` per pass and terminates on a
16-bit `CPX #$0040`, i.e. X=0.

### 4.2 the width at that PC, measured in three arms (tier-2 capture)

| leg | arm | `$C1:4E6A` | `$C1:4E6F` | `$C1:4E71` | `$C1:4E72` |
|---|---|---|---|---|---|
| `lg-i17-1` save17 | interpret-everything | **495 136 @ M0X0** | 495 136 @ M0X0 | **absent** | 495 136 @ M0X0 |
| `lg-i17-2` save17 | interpret-everything | 495 136 @ M0X0 | 495 136 @ M0X0 | **absent** | 495 136 @ M0X0 |
| `i20-1` PheonixCave | interpret-everything | 320 608 @ M0X0 | 320 608 @ M0X0 | **absent** | 320 608 @ M0X0 |
| `a17-2` save17 | baseline | **1 @ M1X1** | 1 @ M1X1 | **1 = the BRK** | absent |
| `a17-3` save17 | baseline | 1 @ M1X1 | 1 @ M1X1 | 1 | absent |
| `cov-sweep/ff3_save04` | baseline, a save that works | 14 553 @ M1X0 | 14 554 @ M1X0 | **absent** | 14 554 @ M1X0 |
| `cov-sweep/ff6save17` | baseline, this save | 1 @ M1X1 | 1 @ M1X1 | 1 | absent |

Every arm that executes this loop correctly executes it with **X=0** and never
touches `$4E71`. The only arm that reaches `$4E71` is the baseline on this save,
which got there with **X=1**, once. The build's own generated table agrees about the
width - `root-payoff/witness-gate/gen-F/bankc1_part00_v2.c:252291`:

```
case 0x139A8u: goto L_4E6A_M0X0;  /* aot-resume $C14E6A m0x0 */
```

There is no M1X1 body and no M1X1 resume label for `$C1:4E6A` anywhere in `gen-F`
(`grep -rho 'aot-resume \$C14E(6A|71|72)' gen-F/*.c` yields only `... $C14E6A m0x0`,
`$C14E6D m0x0`, `$C14E72 m0x0`). One mis-decoded instruction later, the storm:

```
  [pctrace] step=0 pc=C14E6A op=99   post-runOpcode cyc=5  pc=C1:4E6D
  [pctrace] step=1 pc=C14E6D op=C8   post-runOpcode cyc=2  pc=C1:4E6E
  [pctrace] step=2 pc=C14E6E op=C8   post-runOpcode cyc=2  pc=C1:4E6F
  [pctrace] step=3 pc=C14E6F op=C0   post-runOpcode cyc=2  pc=C1:4E71    <- 2 bytes, not 3
  [pctrace] step=4 pc=C14E71 op=00                                       <- the immediate byte, executed
  [brk] architectural BRK at $C1:4E71 (m=1 x=1 e=0 sp=$15AE) -- vectoring
  [pctrace] step=1 pc=00FFFF op=FF    post-runOpcode cyc=5 pc=00:0003
  [pctrace] step=1 pc=000003 op=00    post-runOpcode cyc=8 pc=00:FFFF
```

The predecessor chain is the NMI task run: the edge ring of the same leg reads
`$00FF10>$001500(jump) $001500>$C10BA7(jump) $C10BBF>$C10D42(jump)
$000000>$C14E6A(entry)`, and the pctrace ring before the storm ends with
`pc=C10D46 op=7A / C10D47 FA / C10D48 68 / C10D49 28 / C10D4A 40` and then
`step=0 pc=C14E6A` - a fresh run whose entry PC is not the successor of any traced
instruction. **A host-side entry (resume/hand-back) chose `$C1:4E6A` with the wrong
width.** The watchdog's call stack for the same frame names the compiled frames
above it: `sub_C2B8A4_M1X0 / sub_C10B73_M1X0 / interp@$00FF10`.

### 4.3 why the exit condition never fires

There is no exit condition. The cycle is "software interrupt into a dead vector",
and the vector is dead: the fetch at `$00:FFFF` returns `$FF` (the image's vector
page reads `... FF FF | 00 FF | FF FF` at `$FFF8-FFFF`: reset `$FFFC/$FFFD = $FF00`,
`$FFFE/$FFFF = $FFFF`), an undefined 4-byte opcode whose `PC+4` wraps to `$0003`;
`$7E:0003` holds `$00`, which in native mode is BRK again. Each pass pushes 4 more
bytes into the same WRAM page the storm fetches its opcodes from, so the storm's
*shape* mutates (`$0003`, then `$0005`, then `$B5` at `$0003`) while its property -
BRK into `$FFFF` - cannot change. **It cannot terminate by construction.** Nothing
in the guest can break it, because the task scheduler, the NMI handler and the stack
it would return to are all being consumed by it; the only terminations available are
the host's (2 M-step cap - which re-enters the same state,
`[interp_cap] entry=$00FF10`; the frame deadline; the 5 s watchdog).

**Game bug or lost mitigation? Neither.**
* Not a game bug the original hardware would have had: with the width the game's own
  bytes require, `$4E71` is never an instruction - measured 495 136, 320 608 and
  14 553 correct passes with `$4E71` absent, across three arms. Given the wrong
  width, real hardware would of course storm identically - which is exactly why the
  *width* is the defect and the storm is only its symptom.
* Not a lost mitigation: `NO_POLLGATE`, `LOOP_LANDING=0`, `ENTRY_LANDING=0`,
  `START_LANDING=0`, `VECTOR_LANDING=0`, `NESTED_DEADLINE=0`, `WRAM_JML_FOLD=0`,
  `NO_D9FF=1` all leave the storm in place (sec. 6). What removes it is disabling
  the compiled-body hand-off - `LLE_BOUNCE=0`, `AOT_RESUME=0`,
  `HANDBACK_CONTINUE=0`.

---

## 5. Q4 - the loop's cost profile, per save, and is it stable

### 5.1 per save (baseline arm-F binary, 20 000-frame legs, tier-2 capture)

Read out of the captures `wram-capture/cov-sweep/*/` left by doc 81's phase-4 sweep -
no new runs needed - with `runaway-loop/loopcost.py` (`python3 loopcost.py`, output
also stored as `runaway-loop/loopcost-sweep.json`). "loop" = the three PCs
`$00:0003 + $00:0005 + $00:FFFF`; "leg" = all interpreted instructions/cycles of the
leg. Every capture reports `checkpoint_complete=True`, `dropped_cost_samples=0`,
`overflowed_tuples=0`, so no row is an artefact of a truncated capture.

| save | leg insns | loop insns | **loop share** | loop cycles | loop cyc share |
|---|---:|---:|---:|---:|---:|
| ff3_save01-s1 | 102 079 057 | 95 286 275 | **93.35 %** | 666 954 776 | 96.33 % |
| ff3_save02-s1 | 126 188 733 | 97 376 432 | **77.17 %** | 616 702 881 | 86.23 % |
| ff3_save03-s1 | 130 435 005 | 99 911 242 | **76.60 %** | 632 756 676 | 85.85 % |
| ff3_save04-s1 | 137 033 756 | 80 451 918 | **58.71 %** | 509 480 129 | 72.51 % |
| ff3_save05-s1 | 118 537 589 | 97 761 171 | **82.47 %** | 635 447 610 | 89.08 % |
| ff6save01Perfect_NarsheMines-GodMode-s1 | 27 454 994 | 0 | **0 %** | 0 | 0 % |
| ff6save03Perfect_SouthFigaro-s1 | 124 274 547 | 110 604 026 | **89.00 %** | 774 179 029 | 94.23 % |
| ff6save14Perfect_Blackjack-s1 | 30 805 250 | 0 | **0 %** | 0 | 0 % |
| **ff6save17Perfect_DarillsTomb-s1** | 129 596 668 | 118 806 083 | **91.67 %** | 679 855 913 | 94.72 % |
| ff6save20Perfect_PheonixCave-s1 | 119 019 730 | 115 243 189 | **96.83 %** | 729 859 009 | 98.12 % |
| ff6save28Perfect_KefkasTower-s1 | 272 759 801 | 1 999 231 | **0.73 %** | 12 995 000 | 1.35 % |
| ff6save29Perfect_FinalBattle-s1 | 105 870 014 | 100 313 300 | **94.75 %** | 624 178 313 | 96.80 % |

**CORRECTION owed to doc 81 sec.6.** Its "60.6 % of Darill's Tomb / 39-61 % across
the corpus" counted only the two shadow-class PCs `$00:0003` and `$00:0005`; the
third member of the cycle, the `$00:FFFF` fetch, is bank `$FF` and so fell outside
that task's `shadow = lo < 0x2000 and (bank <= 0x3F or 0x80 <= bank <= 0xBF)`
filter. Counted properly the storm is **58.7-96.8 % of the interpreted instructions
of 9 of the 12 swept saves**, and in cycles 72-98 %. It is not the largest
interpreted-cost item in the corpus; **it is almost the entire interpreted cost of
the corpus.** Two saves have none of it (`NarsheMines-GodMode`, `Blackjack`, both
with low total instruction counts: 27 M and 31 M - these two are the only legs in
the sweep that actually play), and `KefkasTower` has 0.73 %.

For reference, the same save measured with the per-instruction trace instead of the
capture agrees: leg `p1c` (doc 81) traced 119 994 779 steps of which
3 x 35 864 577 = 107 593 731 are the storm = 89.7 %.

### 5.2 is the cost stable across runs? NO, on exactly the save that is non-deterministic

Three baseline legs, same save, same binary, same config, 20 000 frames
(`cov/a17-*`, `logs/lg-a17-*.log`):

```
a17-1  leg_insns= 128714460 loop= 117923875 share= 91.62%  of= 994955497
a17-2  leg_insns= 118358493 loop= 107567908 share= 90.88%  of= 997702186
a17-3  leg_insns= 129646321 loop= 118855736 share= 91.68%  of= 995382077
  arm=a save=ff6save17  loop  n=3 values=[117923875, 107567908, 118855736] spread=11287828 identical=False
```

The **storm's own instruction count is the quantity that moves** - spread
11 287 828 = 10.5 % of the mean - and it accounts for *all* of it: subtracting the
storm from each leg leaves **exactly 10 790 585 instructions in all three runs**
(128 714 460 − 117 923 875 = 118 358 493 − 107 567 908 = 129 646 321 − 118 855 736 =
10 790 585). The interpreter's real work is instruction-count-identical run to run;
only the storm's length differs. Per-instruction legs agree: loop steps 2 490 120
(d1) / 2 546 076 (d2) / 2 542 908 (b1) / 2 492 224 (c1) / 2 531 914 (base), all
`ff6save17` at 2 700 frames.

Contrast the saves that reproduce, measured the same way:

```
a04-1  loop= 80451918    a04-2  loop= 80451918    (and cov-sweep/ff3_save04: 80451918)
a20-1  loop=115243189    (and cov-sweep/ff6save20: 115243189)
  arm=a save=ff3_save04  loop  n=2 values=[80451918, 80451918] spread=0 identical=True
  arm=i save=ff6save17   loop  n=2 values=[0, 0]                spread=0 identical=True
```

So: **the storm's iteration count is unstable on `ff6save17` (the non-deterministic
save) and bit-stable on `ff3_save04` / `ff6save20` (the deterministic ones), even
though the storm is present in all three (58.7 %, 96.8 %, 91.7 %).** The storm is
necessary but not sufficient for the non-determinism; what save17 adds is that its
storm slices are separated by host-timed boundaries (sec. 3, `WATCHDOG` + runaway
`master` clock), while on the other two saves the same slice count is reached every
run. **This is the mechanism the brief asked about, and it is yes: the loop's
iteration count is itself the non-deterministic quantity.**

---

## 6. Where the mechanism lives: single-lever A/B, 16 legs

`ff6save17Perfect_DarillsTomb-s1`, 2 700 frames, one lever per leg, identical in
everything else (`runaway-loop/ab.tsv`; `loop` = storm steps, `first` = the frame of
the first storm step):

| leg | lever | storm steps | first | leg insns | `of` | reading |
|---|---|---:|---|---:|---:|---|
| base | corpus config | 2 531 914 | 2615 | 13 322 417 | 336 245 236 | reference |
| nmil1 | `NMI_LANDING=1` | 0 | - | 417 880 | - | **crashes at frame 48** (`SIGABRT in recomp func: interp@$00FF10`) - the documented reason the corpus pins it to 0 |
| nopg | `NO_POLLGATE=1` | 2 492 005 | 2615 | 13 282 508 | 335 506 274 | poll-shape recognizers not implicated |
| **nores** | **`AOT_RESUME=0`** | **0** | - | 18 240 374 | **131 031 923** | **storm gone**, healthy ruler |
| noloop | `LOOP_LANDING=0` | 2 487 997 | 2615 | 13 278 500 | 336 360 889 | not implicated |
| noent | `ENTRY_LANDING=0` | 2 490 721 | 2615 | 13 281 224 | 336 466 141 | not implicated |
| nostart | `START_LANDING=0` | 2 492 466 | 2615 | 13 282 969 | 336 565 197 | not implicated |
| novec | `VECTOR_LANDING=0` | 2 562 217 | 2615 | 13 352 720 | 333 228 348 | not implicated |
| nonest | `NESTED_DEADLINE=0` | 2 496 924 | 2615 | 13 287 453 | 337 209 530 | not implicated |
| **nohand** | **`HANDBACK_CONTINUE=0`** | **0** | - | 16 950 460 | **131 099 127** | **storm gone**, healthy ruler |
| nojml | `WRAM_JML_FOLD=0` | 2 490 146 | 2615 | 13 280 649 | 334 673 174 | not implicated |
| cap100k | `INTERP_STEP_CAP=100000` | 615 629 | 2621 | 11 256 183 | 132 793 942 | bail-per-frame breaks the storm's rhythm (not a fix; see sec. 8) |
| nod9ff | `NO_D9FF=1` | 2 515 286 | 2615 | 13 305 789 | 334 204 785 | not implicated |
| lle0 | `LLE_BOUNCE=0` | 0 | - | 22 188 854 | 131 031 884 | storm gone |

Note the `of` column: a storming leg reports `of` ~335 M for 2 700 frames (124 k
cycles/frame, 2.5x a frame's worth of CPU time) while every storm-free leg reports
`of` ~131.0 M (48.5 k/frame). The three levers that remove the storm are precisely
the three that gate the interpreter <-> compiled-body hand-off
(`interp_bridge.c:2100-2150` bounce policy, `:1612-1620` `aot_resume_on()`,
`:1550-1556` `handback_continue_on()`), and they land within 0.05 % of each other on
`of` (131 031 884 / 131 031 923 / 131 099 127) - i.e. the same correct run.

**On the harness deviation `SNESRECOMP_NMI_LANDING=0`** (pinned by `wc-direct.sh`
and by `wg-corpus.sh:54` / `mp-corpus.sh:15`, documented in doc 77 sec.3a): it is
*not* what creates the storm - with it ON (`nmil1`) the build aborts at frame 48 and
never reaches 2615. It is why the corpus harness runs with the NMI landing disabled
at all, and this task shows the deviation is load-bearing in a worse way than
recorded: the storm *is* the NMI run (`entry=$00FF10`, watchdog call stack
`interp@$00FF10`), so the corpus is currently measuring a game whose vblank handler
is abandoned into a wrong-width resume.

---

## 7. What I did NOT establish

1. **Not which component hands `$C1:4E6A` to the interpreter with X=1.** The A/B
   localises it to the hand-off trio (bounce / aot-resume / handback-continue) and
   the generated table proves the build knows that PC as `m0x0` only. Pinpointing
   the line needs a targeted instrument in `cpu_dispatch_resume_paired` /
   `handback_continue_on` (`interp_bridge.c:3960-3990`) - a one-line change in a
   read-only tree from here, and out of this brief.
2. **Not the full width story.** The capture's width key for this loop is M1X0 in
   `ff3_save04` and M0X0 in the interpret-everything legs; the `gen-F` resume table
   says `m0x0`. All three agree on the bit that matters (`X=0`), which is the bit
   that decides the length of `CPX #imm`. The M discrepancy is unexplained and not
   needed for this finding.
3. **Not the fate of the storm after the step-cap bail.** `[interp_cap]` fires once
   per leg (rate-limited to 32 reports) and the run continues storming; I did not
   trace what re-enters it.
4. **Three story saves are not covered** (inherited from doc 81's sweep):
   `ff6save09Perfect_Zozo-s1`, `ff6save24Perfect_DomaCastle-s1` (multi-hour),
   `ff6save11Perfect_Vector-s1` (no baseline). The per-save cost table is therefore
   12 of 15.
5. **Not a co-sim run against `interp816` as reference side.** `tools/cosim.sh
   --ref interp816` builds `port/cosim` against the **vanilla** ROM
   (`vanilla/ff3_us_v1.1.sfc`) and its divergence behaviour on this game is already
   recorded (memory: it diverges at checkpoint 2 against the AOT side), so it would
   not have been a valid reference here. `SNESRECOMP_LLE_BOUNCE=0` is the
   framework's own sanctioned A/B for exactly this question, and it uses the same
   `interp816` core that the reference side would (`runner/src/snes/interp816.c` is
   the core the bridge drives), which is why the width evidence in sec. 4.2 is
   comparable PC-for-PC.

---

## 8. Recommendations, in the order I would do them

1. **Gate it, cheaply and immediately:** `[brk] architectural BRK` is already a
   loud, cheap, per-run signal (`interp816.c:1058`, currently rate-limited to 8
   lines). Any corpus leg that prints it is off the rails. `hack-corpus-run.sh`
   should fail the leg on `grep -c '^\[brk\]' stderr.log`, and
   `hack-tas-run.sh` should assert `[interp_cap]` count = 0 too - a 2 M-step bail
   means an unbounded loop was cut, which is not a pass.
2. **Do not use this save's storm cost as a proxy for game work.** 9 of 12 story
   legs spend 59-97 % of their interpreted instructions in a BRK storm; the corpus
   "interpreted share" metric is therefore mostly measuring the storm. The honest
   numbers are the `arm=i` column: save17 167.8 M instructions / 574.4 M cycles
   against the baseline's 118-130 M / 718-719 M.
3. **Fix the width at the hand-off, then re-baseline the corpus.** The candidate
   assertion is in the resume path: a resume target's width must come from the
   target's recorded variant (`gen-F` already keys resume labels by `mXx`), and an
   entry whose width does not exist for that PC must be refused (interpreted at the
   correct width, or a loud diagnostic), not run at the caller's width. Today
   `$C1:4E6A` has no M1X1 body and was run at M1X1 anyway.
4. **`cap100k` is a diagnostic, not a fix** - it does not stop the storm, it just
   bails out of it every 100 k steps (2 621 vs 2 615, cost 615 k). Do not ship it.
5. **Doc 80/81 gate arithmetic.** The doc 80 mirror delta (10 451 518 cycles /
   11 490 276 insns on this save) is smaller than the baseline's own storm-driven
   spread measured here again (11 287 828 insns / 2 746 689 cycles over 3 legs). The
   "per-save two-run determinism pre-flight" recommendation in doc 81 sec.7.3 should
   use `[brk]`/storm-share as the trigger, since that is the actual mechanism.

---

## 9. Repro

```
X=<tree>/romhack-exp/runaway-loop
# sec.5.1  per-save storm cost, from doc 81's existing captures (no runs)
python3 $X/loopcost.py                       # + loopcost-sweep.json
# sec.2 / sec.5.2  long legs (20 000 frames, tier-2 capture, pctrace off).
#   entry format: <worker> <arm a|i> <save-id> <tag>; see long-entries.txt and
#   long-batch2.txt; run1.sh is one leg.
xargs -P 4 -L1 bash -c 'flock -n $X/w$0.lock bash $X/run1.sh $0 $1 $2 $3' < $X/long-entries.txt
xargs -P 4 -L1 bash -c 'flock -n $X/w$0.lock bash $X/run1.sh $0 $1 $2 $3' < $X/long-batch2.txt
python3 $X/longsum.py                        # the tables in sec.2 and sec.5.2
# sec.3  divergence: per-frame ruler + cumulative loop counts, and dump diffing
bash  $X/run-leg2.sh d1 ff6save17Perfect_DarillsTomb-s1 2700 2614 2616 2617 2618 2620 2622
bash  $X/run-leg2.sh d2 ff6save17Perfect_DarillsTomb-s1 2700 2614 2616 2617 2618 2620 2622
SNESRECOMP_LLE_BOUNCE=0 bash $X/run-leg2.sh l1  ff6save17Perfect_DarillsTomb-s1 2700 2614 2617 2620 2622
SNESRECOMP_LLE_BOUNCE=0 bash $X/run-leg2.sh l1b ff6save17Perfect_DarillsTomb-s1 2700 2614 2617 2620 2622
python3 $X/cmplegs.py d1 d2 ; python3 $X/cmplegs.py l1 l1b
# sec.6  the 16-leg single-lever A/B table
bash  $X/ab-sweep.sh                          # -> ab.tsv (16 legs, ~8 min)
# sec.4  the entry chain: ring of raw trace before the first storm step + [brk]/[interp_cap]
RING=600 AFTER=300 WCTIMEOUT=900 SNESRECOMP_IBRWATCH=c14e6a-c14e6a SNESRECOMP_IBRWATCH_FRAME=2615 \
  bash $X/run-leg2.sh e4 ff6save17Perfect_DarillsTomb-s1 2660 2615
sed -n "/preceding 600 raw/,+40p" $X/pipes/e4.entry.txt ; grep -h '\[brk\]\|\[interp_cap\]' $X/pipes/e4.other.log
# sec.1 / 4.1  ROM bytes and the generated width table
dd if=<tree>/romhack-1.7.sfc bs=1 skip=85600 count=32 2>/dev/null | xxd
grep -rho 'aot-resume \$C14E[0-9A-F]* m[01]x[01]' <tree>/romhack-exp/root-payoff/witness-gate/gen-F/*.c
xxd -s 0x1500 -l 16 <tree>/romhack-exp/wram-capture/out/lg-i17-1/f2620.wram.bin
xxd -l  0x20      <tree>/romhack-exp/wram-capture/out/t1/f20000.wram.bin
```

`run-leg2.sh` is doc 81's `wc-direct.sh` copied to `rl-direct.sh` with exactly one
line changed (`diff` shown at install: `export SNESRECOMP_NMI_LANDING=0` becomes
`: "${SNESRECOMP_NMI_LANDING:=0}"; export ...`) so that the corpus-pinned knob could
be A/B-ed; with no override it is byte-equivalent in behaviour to the leg doc 81
validated against the witness gate. Streams: pctrace goes through a FIFO into
`loopfilter.py`, whose event and identity streams are byte-capped (4 MiB / 2 MiB);
counting is never capped. No leg exceeded 20 000 frames or 2 400 s; the box stayed
at 4 concurrent hosts maximum, and everything started was waited for and reaped by
PID.



