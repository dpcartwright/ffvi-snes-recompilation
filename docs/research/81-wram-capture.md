# 81. WRAM-shadow capture: option (c) is NOT buildable - the calls never happen

*(Copied from <build-host> `romhack-exp/wram-capture/<doc>.md` by Main. Author: WramCapture
(<host-name>), 2026-12-13. Follows docs 79 and 80.)*

## Headline

**A clean NEGATIVE, and it hands back a bigger lever than it was sent to find.**

1. **The calls never happen.** Replaying on the UNCHANGED arm-F baseline, 0 of the 88
   routines the mirror aliased were ever fetched and 0 of the 434 call sites ever ran,
   over ~120M instructions per leg, confirmed by two independent instruments (the
   tier-2 capture and a per-instruction trace: `pctrace insn lines=119994779 ...
   jsr-sites-hit=0 romwin-hit=1 alias-hit=0`).
2. **The bytes are residue, not code.** All 88 addresses sit in a repeating four-byte
   fill; the entire WRAM low page has only THREE distinct 4-byte groups; they appear in
   neither the hack nor the vanilla image; 0 of 88 are identical across 11-20 dumps.
   From frame 2618 the low page is overwritten every frame, 1326 times, with a constant.
3. **Positive: the real fix is a WINDOW POLICY, not bytes.** The same ROM offsets DO run
   through the ROM window (`$C3:14AD` x1252, `$C3:068D` x1125, `$C3:0386` x547,
   `$C3:04C1` x20, plus `$C0:0374/1BC7/022A/0EB3`). **208 of the 246 blocked callers
   already have an aot_eligible body at the same offset under `$4x/$Cx`.** The block
   attaches only to the echo-bank copy (`cfg-F/bank00.cfg` = `bank = 0` + auto_vectors;
   0 shadow-class roots; every declared `func` root is in a ROM window).
4. **CORRECTION OWED TO DOC 80 - the baseline does not reproduce itself on ff6save17.**
   9 runs of the same binary give 9 different results, all pairs first differing at
   frame 2617, spread **15,845,776 cycles / 12,269,751 instructions** - LARGER than the
   10,451,518 / 11,490,276 doc 80 attributed to the mirror. So that divergence was NOT
   caused by the mirror. (Doc 80's STATIC falsification stands and was re-confirmed:
   0 of 67, then 0 of 88.) The harness reproduces `ff3_save04` and `PheonixCave` to the
   digit, so the non-determinism is save-specific.
5. **The named mechanism: a runaway loop** `$00:0003 -> $00:0005 -> $00:FFFF ->
   $00:0003` (`rom[0xFFFF]=FF`, an undefined 4-byte op whose PC+4 wraps to `$0003`),
   starting one frame before every pair of runs parts company, consuming **60.6%** of
   that save's interpreted instructions (**39-61% across the corpus**) - the single
   largest interpreted-cost item in the corpus, independent of this brief. The bisect of
   the 88 could not be done because none of them executes.

**Suggested follow-ups (agent's own):** a per-save two-run determinism pre-flight in
`hack-corpus-run.sh`; and the `$00:0003` loop as its own lever (now running as
`RunawayLoop`). Instrumentation note: the agent's first unbounded pctrace filter wrote
13 GB before it killed it BY PID; the guest is back to its used size and every
stream is now byte-capped.

---

# WRAM-shadow capture: is there a stable byte source behind the blocked calls?

Date 2026-12-13. Author: WramCapture (<host-name> lane). Host for every measurement:
`<build-host>` (`<build-host-name>`), tree `<tree>`,
runtime `<tree>/external/snesrecomp`, program under test
`root-payoff/witness-gate/exe-F` (arm-F baseline, sha256
`5424d0e30a1ef8c875886dc49899efb2eb1f987dca46a749fd6113d6c0c87145` — the same binary
the witness gate ran, verified by `sha256sum` against
`out/arm-F/build-identity.txt`). Everything written by this task is under
`<tree>/romhack-exp/wram-capture/`; `witness-gate/`, `mirror-policy/`,
`analysis1-t11/`, `root-payoff/` were read only. Nothing committed.

Continues `docs/research/79` (decoder exonerated) and `docs/research/80` (name mirror
falsified; option (c) "declare the copy source with measured data" left standing).

---

## 0. Answer, in plain words

**The calls are never made.** I replayed three story saves on the baseline runtime and
watched every single instruction the interpreter executed — about 120 million
instructions per save — plus the runtime's own capture of every call it had to hand back
to the interpreter. **Not one of the 88 routines that the mirror used to resolve by name
was ever fetched, in any save, by either instrument.** The 434 call sites themselves never
execute either. So there is no "moment of the call" to capture: the blocked calls this
task was asked to characterise are static-analysis artefacts, not live game behaviour.

**And the bytes that sit where those calls would land are not code and not a copy of
anything.** At every one of the 88 addresses the guest would fetch from, the emulator's WRAM
holds a repeating four-byte pattern (`07 00 00 35`, with `37`/`34` variants). The whole
8 KiB low page contains exactly three distinct four-byte groups. Those twelve-byte windows
appear **nowhere** in the hack ROM image and **nowhere** in the vanilla ROM image. They
change between saves and between two frames of the same save, and they are different again
across repeated runs. There is no nameable origin and nothing stable to declare.

**What IS live is a different population.** The runtime's own RAM-routine tracker recorded
177 executed WRAM routines across the three saves, at `$7E:50xx`, `$7E:55xx`, `$7E:73xx`–
`$7E:78xx`, and it marked **all 177 of them deterministic** — same bytes every time it
looked. None of them carries the bytes of any of the 88 callee aliases. So the relocation
story of doc 80 Appendix A does not connect: the code that really runs in WRAM is reached
through `$7E` dispatch entries, and the shadow addresses are not its callers.

**The routines behind the 88 addresses are not missing either — they run through the other
window.** Traced instruction by instruction, `$C3:14AD` executes 1252 times, `$C3:068D`
1125, `$C3:0386` 547, `$C3:04C1` 20, plus `$C0:0374`, `$C0:1BC7`, `$C0:022A`, `$C0:0EB3` —
**the same ROM offsets the mirror claimed as WRAM-shadow callees, executing as real code
under the `$4x/$Cx` ROM window.** 208 of the 246 blocked callers have an `aot_eligible`
sibling at the same offset under that window. The defect is that the analyzer walks the game
a second time through the HiROM *echo* banks, where a short `JSR $xxxx` lands on WRAM instead
of on the ROM byte the same instruction names in every real window. That is a root/window
question, not a byte question. §5.

**Verdict on option (c): not buildable for this class, and not needed.** There is no
per-routine copy rule to measure, because there is no per-routine copy. The route that the
measurements do support is named in §7: the blocked callers are echo-bank duplicates of
routines that are already compiled and running under the ROM window.

**One result the brief did not ask for and that changes how doc 80 must be read:** the
harness does not reproduce itself on the save doc 80 blamed on the mirror. Nine independent
runs of the *unchanged baseline* binary on `ff6save17Perfect_DarillsTomb-s1` give nine
different results, all diverging from each other at the same frame (2617), with audio on and
with audio off — while two other saves reproduce the gate's numbers to the digit under my
own harness. The baseline's own spread on that save (15.8 M cycles) is larger than the
movement doc 80 measured for the mirror (10.5 M). §1.

---

## 1. The determinism floor (measured first, because everything else depends on it)

"Are the bytes identical across two independent runs?" is only answerable if a run can be
reproduced at all. Legs: `wc-det.sh`, five sequential runs of the same binary on the same
save, on an otherwise idle box (load 0.09), three with `EnableAudio = 1` (the corpus
config) and two with `EnableAudio = 0`.

```
LEG a1a rc=0 interp-stats exit f=20000 insns=118366345 cycles=719137633 of 1006053245 (71.4811% interpreted)
LEG a1b rc=0 interp-stats exit f=20000 insns=128594935 cycles=717541239 of 1003782189 (71.4838% interpreted)
LEG a1c rc=0 interp-stats exit f=20000 insns=118343686 cycles=718994120 of 1005088407 (71.5354% interpreted)
LEG a0a rc=0 interp-stats exit f=20000 insns=129649743 cycles=718050798 of 1006315748 (71.3544% interpreted)
LEG a0b rc=0 interp-stats exit f=20000 insns=118235314 cycles=718307770 of 1003786057 (71.5598% interpreted)
=== first differing frame vs a1a ===
  vs a1b: frames=19998 first-differ=2617
  vs a1c: frames=19998 first-differ=2617
  vs a0a: frames=19998 first-differ=2617
  vs a0b: frames=19998 first-differ=2617
=== dump byte comparison ===
  a1a vs a1b: f10000.wram.bin=DIFF f20000.wram.bin=DIFF f10000.sram.bin=DIFF ... fb.bgrx=DIFF vram.bin=DIFF cgram.bin=DIFF
  a1a vs a1c: f10000.wram.bin=DIFF f20000.wram.bin=DIFF f10000.sram.bin=SAME f20000.sram.bin=SAME f10000.fb.bgrx=SAME f20000.fb.bgrx=SAME f10000.vram.bin=SAME f20000.vram.bin=SAME f10000.cgram.bin=SAME f20000.cgram.bin=SAME
  a0a vs a0b: ... all DIFF
```

Three earlier legs of the same binary (`ctrl`, `rep1`, `rep2`, before the audio variants)
add three more distinct values: `insns=130452775`, `130505065`, `118388849`. **Nine runs of
the arm-F binary on this save, nine different triples (`insns`, `cycles`, `of`), every pair
first differing at frame 2617.** Interpreted *cycles* stay within 0.3 % while instruction
counts move by 9 %, which is the signature of a different execution path at the same cost,
not of pacing.

**The property is specific to this save — proved by the same instrument on two others.**
`wc-direct.sh` legs with the tier-2 capture enabled (`out/t2`, `out/t3`) reproduce the gate's
own numbers *to the digit*, on both binaries:

| save | run | insns | interp cycles | `of` | % |
|---|---|---:|---:|---:|---:|
| `ff3_save04-s1` | witness-gate `arm-F` | 137,033,756 | 702,619,808 | 892,885,979 | 78.6909 |
| `ff3_save04-s1` | mirror-policy `arm-M2` | 137,033,756 | 702,619,808 | 892,885,979 | 78.6909 |
| `ff3_save04-s1` | **this task, `out/t2`** | 137,033,756 | 702,619,808 | 892,885,979 | 78.6909 |
| `ff6save20Perfect_PheonixCave-s1` | mirror-policy `arm-M2` | 119,019,730 | 743,814,661 | 807,595,526 | 92.1024 |
| `ff6save20Perfect_PheonixCave-s1` | **this task, `out/t3`** | 119,019,730 | 743,814,661 | 807,595,526 | 92.1024 |
| `ff6save17Perfect_DarillsTomb-s1` | witness-gate `arm-F` | 129,705,865 | 718,397,022 | 990,469,972 | 72.5309 |
| `ff6save17Perfect_DarillsTomb-s1` | mirror-policy `arm-M2` | 118,215,589 | 718,182,842 | 980,018,454 | 73.2826 |
| `ff6save17Perfect_DarillsTomb-s1` | my 9 legs (`ctrl`,`rep1`,`rep2`,`a1a`,`a1b`,`a1c`,`a0a`,`a0b`,`t1`) | 118,235,314 – 130,505,065 | 716,075,912 – 719,280,154 | **997,212,862 – 1,006,315,748** | 71.3544 – 71.8077 |

So `hack-tas-run.sh`/`wc-direct.sh` reproduce the gate exactly on the two reproducible saves
(a useful control on my own harness), and `ff6save17` does not reproduce under any
configuration — audio on, audio off, idle box, tier-2 on, pctrace on.

**What that does to doc 80's gate result.** Doc 80 reported the mirror arm moving
`of` by −10,451,518 and interpreted instructions by −11,490,276 on `ff6save17`, and called
that the divergence. The baseline's *own* run-to-run spread on that save is **15,845,776
cycles** (990,469,972 … 1,006,315,748 over ten runs) and **12,269,751 interpreted
instructions** (118,235,314 … 130,505,065). Both of doc 80's deltas are smaller than the
noise the save produces with no change at all. A single baseline point cannot separate them.

Consequences, stated precisely:

1. **Doc 80 §5/§6's single diverging save is not evidence against the mirror.** The
   baseline does not reproduce itself on `ff6save17` from frame 2617; a comparison of two
   arms on that save can differ for that reason alone. Doc 80's *static* falsification of
   the mirror (its §5a, 0 of 67 addresses hold the alias bytes) stands on its own and is
   confirmed here independently (§4); the corpus leg is not evidence either way.
2. Doc 77 §4.4's determinism control was real but narrow: it used
   `ff6save29Perfect_FinalBattle-s1`, which does reproduce. The property is save-specific,
   so **the corpus gate needs a determinism pre-flight per save**, run twice on the
   baseline, before a divergence can be attributed to a change.
3. For this task: whole-run byte identity cannot be the stability test. It is replaced by
   (a) asking whether the call happens at all, and (b) asking whether the bytes at the
   fetched address repeat across independent runs and across sites — both measured below.

**What I did not do:** I did not root-cause the frame-2617 race. It is out of this brief
and large enough to be its own task; §6 narrows it considerably (the frame where the runs
part company is the frame at which a runaway instruction cycle at `$00:0003`/`$00:0005`/
`$00:FFFF` begins).

---

## 2. Instruments used — all of them already in the runtime

No capture machinery was invented. Every lever below exists in
`<tree>/external/snesrecomp` and was read before use.

| lever | what it gives | source |
|---|---|---|
| `witness-gate/hack-tas-run.sh` | the corpus leg itself: movie + SRAM + script timeline + state dumps. Read, never edited, and invoked directly by `wc-run.sh`. | witness gate's own |
| `SNESRECOMP_INTERP_PCTRACE=1` | one line per **interpreted** guest instruction: `step`, `pc`, and the **byte actually fetched at that pc** (`bridge_bus_read`). | `snes/interp_bridge.c:2744` |
| `SNESRECOMP_TIER2_CAPTURE=1` + `SNESRECOMP_COVERAGE_DIR` | the project's tier-2 capture: per-target interpreted costs, `discoveries[]` (site → target, `site_kind`, `fallback_reason`, hit counts), and `ram_routines[]` (WRAM routines: entry, widths, 512-byte snapshot, hits, first frame, first caller, **determinism verdict**). | `snes/tier2_capture.c`, `snes/interp_bridge.c` |
| `SNESRECOMP_WATCH` / `_WATCH_BAND` / `_WATCH_MAX` / `_WATCH_LOG` | interpreter write-watch: per store, frame, writer PC, DB, offset, old → new. | `snes/interp_watch.c` |
| script verb `dump <tag>` + `SNESRECOMP_DUMP_DIR` | the full guest state at a frame: `wram.bin`, `sram.bin`, `fb.bgrx`, `vram.bin`, `oam.bin`, `cgram.bin`, `regs.json`. | `host_main.c:1179`, `state_dump.c:201` |

Two identity checks that make the byte measurements mean what they say:

```
common_cpu_infra.c:1246   g_snes = snes_init(g_ram);
snes/snes.c:244           snes->ram = ram;
common_rtl.c:80           uint8 g_ram[0x20000];
state_dump.c:201          rc |= write_blob(dir, tag, ".wram.bin", g_ram, sizeof(g_ram));
```
So `wram.bin` **is** the array the bus answers from; and `snes_read` answers a system bank
(bank ≤ $3F or $80–$BF) below `$2000` from `snes->ram[addr]`, so for a shadow address the
WRAM offset in the dump *is* the byte the guest would fetch. The two instruments also agree
with each other: the trace at `$00:0005` reports `op=00` and the same run's dump has `00`
at `$7E:0005`; the trace's fill values at `$00:0003` (`35`/`34`) are the same period-4
family the dump shows across the whole page.

`wc-direct.sh` is a thin copy of `hack-tas-run.sh`'s command line, needed only because
`hack-tas-run.sh` redirects stderr to a regular file and then greps it, which a FIFO cannot
serve (the pctrace stream is ~350 M lines and must not touch disk). **It is validated by
reproducing the gate's own numbers to the digit** on the two saves where the gate is
reproducible: `wc-direct` on `ff3_save04-s1` gives
`insns=137033756 cycles=702619808 of 892885979 (78.6909%)`, identical to witness-gate
`arm-F` and to mirror-policy `arm-M2`; on `ff6save20Perfect_PheonixCave-s1` it gives
`insns=119019730 cycles=743814661 of 807595526 (92.1024%)`, identical to `arm-M2`
(§1's table). Same movie assertion too: `ff3-input: 1362 events from … (offset 0)`.

---

## 3. Liveness: does the guest ever fetch one of the 88?

### 3.1 Instrument A — the runtime's own tier-2 capture

Three saves, full 20 000-frame legs, `wc-phase1.sh`; analysed with `wc-cov.py` and
`wc-live.py`. `wc-live.py` deliberately reports the capture's own honesty counters so a
null result cannot be blamed on overflow:

```
########## t1  ff6save17Perfect_DarillsTomb-s1
capture counters: costs=9532 distinct_sites=1303 total_tier_hits=1191 dropped_cost_samples=0
overflowed_tuples=0 ram_routines_overflow=0 journal_write_failures=0 checkpoint_complete=True
record_kind census: {'instruction': 9532}
  434 JSR sites          records mentioning it:     0   []
  246 caller nodes       records mentioning it:     0   []
  alias ($4x) bodies     records mentioning it:     0   []
discoveries: 1303 rows -> discoveries whose target is ANY shadow-class address: 0
=== WRAM-SHADOW targets executed (interpreted) in this capture: 5 ===
  $000003  interpreted_instructions 35845217  guest_cycles 215008534
  $000005  interpreted_instructions 35843833  guest_cycles 286750664
  $001504  interpreted_instructions 523       guest_cycles 2092
  $001500  interpreted_instructions 2         guest_cycles 7
  $001502  interpreted_instructions 1         guest_cycles 8

########## t2  ff3_save04-s1        costs=10732 dropped=0 overflowed=0 checkpoint_complete=True
  $000003 26817769 insns   $000005 26816380   $001500 6111   $001504 3991   $001502 1
########## t3  ff6save20Perfect_PheonixCave-s1   costs=9175 dropped=0 overflowed=0 checkpoint_complete=True
  $000003 36107507 insns   $000005 36106110   $001500 893    $001504 68     $001502 1
```

Five shadow-class addresses are ever executed, the **same five in all three saves**, and
**none of them is one of the 88**. (`wc-live.py`'s whole-record scan also printed
"88 shadow callees: records mentioning it: 8" — that is a false positive of my own scan: it
matched the *integer* 723/200506 appearing as a cycle count. The class scan above and the
`discoveries` scan (`0 shadow-target discoveries` of 1303) are the precise tests, and the
two agree.)

### 3.2 Instrument B — per-instruction trace of every interpreted step

`wc-pct.sh` runs a leg with `SNESRECOMP_INTERP_PCTRACE=1` and pipes the stream live through
`wc-pctfilter.py`, which counts every PC and records only the interesting slice. The
filter's detail set is the 88 callees (in the `$00/$03/$80/$83` shadow windows **and** the
`$40/$43/$C0/$C3/$7E` windows of the same 44 offsets), the 434 JSR sites, the sites'
`$4x/$Cx` counterparts, and the 44 alias bodies.

Smoke leg (2000 frames, `out/smoke`):
```
pctrace insn lines=11426691 shadow-class steps=1862 distinct shadow PCs=2 jsr sites hit=0 romwin hit=1 alias hit=0
   PC $001500 {'hits': 1336, 'first_opcode': 92}
   PC $001504 {'hits': 526,  'first_opcode': 92}
   ROMWIN $C3803E {'hits': 1, 'first_opcode': 32}
```
6000-frame leg with the live loop in the detail set (`out/p3`, `pipes/p3.summary.json`):
```
pctrace insn lines=37312597 shadow-class steps=16611596 $7E/$7F steps=0
distinct shadow/$7E PCs=5 detail entries=6 jsr-sites-hit=0 romwin-hit=1 alias-hit=0
```
i.e. 44 % of every interpreted instruction in the leg is the WRAM-shadow class, and all of
it is the five addresses of §3.1 — **zero of the 88 callees, zero of the 434 JSR sites, zero
of the 44 alias bodies**. The full-length leg (20 000 frames, both saves) is §3.3.1.

The same leg is where the positive half of the story shows up. Five of the 44 offsets are
being executed as ROM, through the `$C0` window, verbatim from `pipes/p3.events.txt`:
```
=== ENTER-detail $C00374 op=9C ===      (TYX)
=== ENTER-detail $C01BC7 op=85 ===      (STA d)
=== ENTER-detail $C00386 op=AD ===      (LDA abs)
=== ENTER-detail $C0022A op=8D ===      (STA abs)
=== ENTER-detail $C00EB3 op=AD ===      (LDA abs)
=== ENTER-detail $001500 op=5C ===      (the fill, as code)
```
`$C0:0374` and the mirror's alias `$40:0374` are the same ROM offset (`rom_offset =
((bank & 0x3F) << 16) | addr`): **the routine the mirror claimed to be reaching really does
run — just never through the address the echo-bank `JSR` names.**

### 3.3 Reading

Both instruments say the same thing: the 88 callee addresses are never fetched, and the
434 call sites never execute. The blocked population is dead code in these saves.

### 3.3.1 Full length, every interpreted instruction, Darill's Tomb (`out/p1c`, 338 s)

`pipes/p1c.summary.json`, one leg of 20 000 frames, **119,994,779 interpreted instructions
traced** (the leg's own `interp-stats` line agrees with the run):

```
pctrace insn lines=119994779 shadow-class steps=71731035 $7E/$7F steps=0
distinct shadow/$7E PCs=5 detail entries=40 jsr-sites-hit=0 romwin-hit=1 alias-hit=0
   PC $000003  hits=35864577          PC $000005  hits=35863976
   PC $001500  hits=1955              PC $001504  hits=526      PC $001502 hits=1
   ROMWIN $C3803E hits=1 (first_opcode=32 = $20 = JSR abs)
entries: $C00374 $C01BC7 $C00386 $C0022A $C00EB3 $C00374 $C00374 $C00386 $C0022A $C0022A …
```
* **0 of the 434 JSR sites executed** (`jsr-sites-hit=0`) over the whole save.
* **0 of the 88 callee addresses executed** — the five shadow PCs listed are the complete
  shadow population, and they are the same five the tier-2 capture found (whose own counts,
  35,845,217 / 35,843,833, agree with this independent leg to within the run-to-run drift of
  §1).
* **0 of the 44 alias bodies executed through any window** (`alias-hit=0`) and **0 steps at
  any of the 44 offsets through `$7E/$7F`**.
* the caller's own ROM-window counterpart *does* execute (`$C3803E`, opcode `$20` = `JSR abs`).

### 3.4 Full length, second save — `ff3_save04-s1` (`out/p2c`, 319 s)

The save doc 80 found the relocated copies in, traced instruction by instruction:

```
pctrace insn lines=139230588 shadow-class steps=53650766 $7E/$7F steps=0
distinct shadow/$7E PCs=5 detail entries=40 jsr-sites-hit=0 romwin-hit=2 alias-hit=0
   PC $000003 hits=26820561 (first_opcode=00)   PC $000005 hits=26820018 (first_opcode=00)
   PC $001500 hits=6174      (first_opcode=5C)  PC $001504 hits=4012     (first_opcode=5C)
   DET $C314AD hits=1252 (first_opcode=A4)   DET $C3068D hits=1125 (first_opcode=A5)
   DET $C30386 hits=547  (first_opcode=AA)   DET $C304C1 hits=20   (first_opcode=A0)
```
Again **0 of the 434 JSR sites, 0 of the 88 callee addresses, 0 of the 44 aliases** — and
this leg carries the decisive positive counterpart: `$C3:14AD`, `$C3:068D`, `$C3:0386`,
`$C3:04C1` are **four of the 44 low-page offsets the mirror claimed as WRAM-shadow callees**,
executing 1252 / 1125 / 547 / 20 times as ROM, under the `$C3` window, with real instruction
opcodes (`A4` = `LDY d`, `A5` = `LDA d`, `AA` = `TAX`, `A0` = `LDY #imm`). The bytes the
mirror wanted are code and they run — at `((bank & 0x3F) << 16) | lo16`, reached through the
ROM window, never through the shadow address.

### 3.5 Per-site verdicts (the acceptance table)

Sites chosen from `mirror-policy/mirrored-edges.json`, all on the Darill's Tomb save
(the one doc 80 blamed on the mirror), one caller each except `$030300` (three):

| # | caller node | JSR site | shadow target (fetched addr) | WRAM off | alias the mirror used | ROM offset |
|---|---|---|---|---|---|---|
| S1 | `00A7C7:M1X0` | `$00A7CD` | `$00:102B` | `$7E:102B` | `$40102B` | `0x102B` |
| S2 | `00B861:M1X0` | `$00B863` | `$00:02D3` | `$7E:02D3` | `$4002D3` | `0x2D3` |
| S3 | `00C5E1:M1X0` | `$00C634` | `$00:0F56` | `$7E:0F56` | `$400F56` | `0xF56` |
| S4 | `038035:M1X0` (+`M1X1`), `038894:M1X0` | `$03803E` | `$03:0300` | `$7E:0300` | `$430300` | `0x300` |
| S5 | `03E3E1:M0X0` | `$03E40A` | `$03:0AD0` | `$7E:0AD0` | `$430AD0` | `0xAD0` |

For each: **bytes at the fetched address, measured from the runtime's own WRAM dumps, over
20 independent dumps** (9 fresh runs of this save × f10000/f20000 + the witness gate's
arm-F dumps), by `wc-bytes2.py`:

```
target   fetch       fill   dist   alias? hackROM   vanROM    block    sites   bytes @ first dump
$00102B  $00:102B    p4     4/20   no     not-found not-found -        1       [bytes removed]
$0002D3  $00:02D3    p4     4/20   no     not-found not-found -        1       [bytes removed]
$000F56  $00:0F56    p4     3/20   no     not-found not-found -        1       [bytes removed]
$030300  $03:0300    p4     3/20   no     not-found not-found -        3       [bytes removed]
$030AD0  $03:0AD0    p4     3/20   no     not-found not-found -        1       [bytes removed]

=== aggregate over 7 site-rows (the same test over all 88 targets and 11 dumps) ===
  equal to the ROM alias at the fetched address : 0        (88 sites: 0)
  window found anywhere in the hack image       : 0        (88 sites: 0)
  window found anywhere in the vanilla image    : 0        (88 sites: 0)
  alias bytes present inside $7E:7877-$7E:94E2  : 0        (88 sites: 0)
  window is part of a repeating fill            : 7        (88 sites: 72 have period 4 outright; the other 16 are the same fill with one variant byte inside the 12-byte window — the alphabet across all 88 windows is exactly {00, 07, 34, 35, 37}, and every window is a phase-shifted run of `07 00 00 XX`)
  window IDENTICAL across all dumps             : 0        (88 sites: 0)
```

Per-site verdict, uniform across all five (and all 88):

* **Is there a stable, capturable source? NO.** Three reasons, each measured:
  (i) the fetch never happens, so there is no call instant whose bytes could be declared;
  (ii) what sits at the address is a four-byte fill, identical for every one of the 88
  sites up to phase, so it is not a routine and cannot name a per-routine blob;
  (iii) the fill's value is not a copy of the hack image or the vanilla image anywhere, and
  it differs between runs of the same save (3–4 distinct windows per site over 20 dumps)
  and between frames of one run.
* **Copy rule if there were one:** none expressible. The strongest statement the data
  supports is `WRAM[$0000-$1FFF] = fill(u32 0x??000007)` with the high byte varying by
  save and time — a rule about a *fill*, not about routines, and one no callee body could
  be compiled from.

---

### 3.6 Corpus sweep — 12 saves, not three (`cov-sweep/`, `wc-phase4.sh`, `sweep-summary.json`)

The remaining reproducible entries of the 15-save story corpus, each a full leg with the
tier-2 capture on (`wc-phase4.sh`, 4 workers, own exe dir per worker because `save.srm` is
written into it):

| save | cost rows | shadow-class PCs executed (interpreted insns, top 3) | of the 88 | counters |
|---|---:|---|---:|---|
| ff3_save01-s1 | 9102 | $000003:31762559, $000005:31761157, $001500:2911 | 0 | dropped=0 overflow=0 ckpt=True disc-shadow=0 site-hits=0 |
| ff3_save02-s1 | 10334 | $000003:32459276, $000005:32457879, $001500:3590 | 0 | dropped=0 overflow=0 ckpt=True disc-shadow=0 site-hits=0 |
| ff3_save03-s1 | 9818 | $000003:33304213, $000005:33302815, $001500:3134 | 0 | dropped=0 overflow=0 ckpt=True disc-shadow=0 site-hits=0 |
| ff3_save04-s1 | 10732 | $000003:26817769, $000005:26816380, $001500:6174 | 0 | dropped=0 overflow=0 ckpt=True disc-shadow=0 site-hits=0 |
| ff3_save05-s1 | 11441 | $000003:48880585, $001500:4083, $001504:2874 | 0 | dropped=0 overflow=0 ckpt=True disc-shadow=0 site-hits=0 |
| ff6save01Perfect_NarsheMines-GodMode-s1 | 12312 | $001500:18668, $001504:14536 | 0 | dropped=0 overflow=0 ckpt=True disc-shadow=0 site-hits=0 |
| ff6save03Perfect_SouthFigaro-s1 | 9524 | $000003:36868474, $000005:36867077, $001500:1772 | 0 | dropped=0 overflow=0 ckpt=True disc-shadow=0 site-hits=0 |
| ff6save14Perfect_Blackjack-s1 | 9281 | $001500:18049, $001504:15162 | 0 | dropped=0 overflow=0 ckpt=True disc-shadow=0 site-hits=0 |
| ff6save17Perfect_DarillsTomb-s1 | 9532 | $000003:39602489, $000005:39601105, $001500:1955 | 0 | dropped=0 overflow=0 ckpt=True disc-shadow=0 site-hits=0 |
| ff6save20Perfect_PheonixCave-s1 | 9175 | $000003:38414862, $000005:38413465, $001500:930 | 0 | dropped=0 overflow=0 ckpt=True disc-shadow=0 site-hits=0 |
| ff6save28Perfect_KefkasTower-s1 | 10896 | $000003:999615, $001500:2200, $001504:803 | 0 | dropped=0 overflow=0 ckpt=True disc-shadow=0 site-hits=0 |
| ff6save29Perfect_FinalBattle-s1 | 8839 | $000003:33438233, $000005:33436833, $001500:2793 | 0 | dropped=0 overflow=0 ckpt=True disc-shadow=0 site-hits=0 |

**Total hits on the 88 mirrored callees across all 12 saves: 0.** `disc-shadow=0` is
`discoveries[]` rows whose target is any shadow-class address; `site-hits=0` is any cost or
discovery row naming one of the 434 JSR sites. Not one capture dropped a cost sample or
overflowed a table, and every capture is `checkpoint_complete=True`. Add the three §3.1 legs
(which overlap these) and the population is **every story save except the two multi-hour ones
(Zozo, Doma) and the one with no baseline (Vector)**.

Two saves — `ff6save01Perfect_NarsheMines-GodMode-s1` and
`ff6save14Perfect_Blackjack-s1` — never enter the `$000003/$000005` loop at all and show only
the `$0015xx` pair, yet still **zero** shadow fetches of the 88: the result does not depend on
the runaway loop.

## 4. Why the bytes are what they are (the origin, measured)

`wc-peek.py` on the witness gate's own `f10000.wram.bin` for Darill's Tomb:

```
low page $0000-$2000: distinct 4-byte groups 3 top: [(b'\x07\x00\x005', 1743), (b'\x07\x00\x007', 249), (b'\x07\x00\x004', 56)]
nonzero bytes in low page: 4096 / 8192
```
and the region census over the whole 128 KiB:
```
  $7E:0000-1FFF nonzero= 4096/8192 distinct4=    3 top=07 00 00 35
  $7E:2000-3FFF nonzero= 6613/8192 distinct4=  620 top=ff ff ff ff
  $7E:4000-5FFF nonzero= 4644/8192 distinct4=  259 top=00 00 00 00
  $7E:6000-7FFF nonzero= 8190/8192 distinct4=    4 top=21 ff 21 ff
  ...  $7E:A000-BFFF .. distinct4= 1 top=21 ff 21 ff
```
All 88 shadow addresses live in the first row: one fill, three distinct groups, exactly half
the bytes non-zero (the `07` and the varying byte). The varying byte takes a small set of
values that differ per save and per frame: `0x35/0x37/0x34` (Darill's Tomb f10000),
`0x34` throughout at f20000, `0x27` in `ff3_save04`, `0x15` in PheonixCave, and doc 80's
preflight saw `0x95` in another dump set.

So the "origin" of the fetched bytes is: **whatever the machine last put in the low page,
which is a uniform strided fill whose value is a runtime quantity.** It is not a cartridge
window (0 of 88 windows occur in either ROM image), not the relocation block (0 of 88 alias
byte strings occur in `$7E:7877-$7E:94E2` in any dump examined), and not stable.

The interpreter write-watch, run again uncapped (`out/w2`, 11,101 records over 2706 distinct
frames, 8 slots), gives a much cleaner picture — every watched byte is rewritten **1326 times
between frame 2618 and frame 13028, always with the same value per offset**:

```
| WRAM off | writer PC | hits | first f | last f | values written             |
| $02D3 | $000005 | 1326 | 2618 | 13028 | 37 x1325, B5 x1                    |
| $0920 | $000005 | 1326 | 2618 | 13028 | 07 x1326                           |
| $0920 | $EE3F1A |  487 | 1088 |  1574 | B9 x487                            |
| $0EAA | $000005 | 1326 | 2618 | 13028 | 00 x1326                           |
| $102B | $000005 | 1326 | 2618 | 13028 | 37 x1325, B5 x1                    |
| $103D | $000005 | 1326 | 2618 | 13028 | 00 x1326                           |
| $1174 | $000005 | 1326 | 2618 | 13028 | 07 x1326                           |
| $185B | $000005 | 1326 | 2618 | 13027 | 37 x1325, B5 x1                    |
| $1CAD | $000005 | 1326 | 2618 | 13027 | 00 x1326                           |
```
Two things follow. (a) Before frame 2617 there is a **nameable game writer**: `$7E:0920` is
written 487 times at frames 1088-1574 by `$EE3F1A` — bank `$EE`, one of the ten banks the
cfg declares roots in. (b) From frame 2618 — one frame after the divergence point — the
low page is **stomped with a constant by the runaway loop of §6**, every frame, forever:
`$02D3←37`, `$0920←07`, `$0EAA←00`, `$102B←37`, `$103D←00`, `$1174←07`, `$185B←37`,
`$1CAD←00`, the same four-byte group as §4's census. So the content at the fetched addresses
is not a relocated routine and not even meaningful table data at that point in the run: it is
**residue of a runaway write loop, refreshed every frame**.

(For completeness: the earlier capped leg `out/w1` shows the same thing in its first 20,000
records, e.g.)

```
watch f=2617 pc=000003 db=18 w=1 off=0102b 00->b5
watch f=2618 pc=000005 db=18 w=1 off=0102b b5->37
```
Both legs attribute the stores to `$00:0003` / `$00:0005` — the loop's own PCs, from §6. I
therefore do **not** claim the game routine that owns the low page is named: `interp_watch`
publishes the *interpreted* PC, and in this regime the published PC is the loop's address.
Naming the writer behind the loop needs the AOT-side watch (`SNESRECOMP_WRITE_WATCH`,
`cpu_state.c:589`), which is `#ifdef SNES_COSIM` and therefore absent from this binary, or an
all-LLE build. This does not weaken the verdict: whatever writes it, the content is a fill
with no ROM correspondence, refreshed per frame, and not reproducible.

## 4b. The relocated routines of doc 80 Appendix A do not connect either

Two independent tests of "the routines are ROM-derived code the hack relocates into WRAM":

1. `wc-bytes2.py`, over every dump listed above: **0 of 88** alias byte-strings occur
   anywhere inside `$7E:7877-$7E:94E2` (nor in either ROM image as the *fetched* window).
2. `wc-reloc.py` compares each routine the runtime actually executed in WRAM — the
   `ram_routines[]` rows of the tier-2 capture, which carry a 512-byte snapshot — against
   the 88 alias byte-strings:
```
########## cov-t1 (Darill's Tomb)   mirrored callees whose ROM alias bytes are the bytes of an executed WRAM routine: 0 of 88
########## cov-t2 (ff3_save04)      0 of 88
########## cov-t3 (PheonixCave)     0 of 88
```
And the executed-WRAM population is real and *stable*:
```
ram_routines across the three tier-2 captures: {'rows': 'nondet=False': 177}
entry ranges: $7E:50xx 27, $7E:55xx 27, $7E:73xx 21, $7E:78xx 15, $7E:75xx 15, $7E:76xx 15 …
  e.g. entry=0x7E765D mx=M1X0 hits=5372 first_frame=366 first_caller=0x7E762F nondeterministic=False
       entry=0x7E755C mx=M1X0 hits=1235 first_frame=366 first_caller=0x7E7539 nondeterministic=False
```
That is the runtime's own faithfulness gate (`interp_bridge.c:4897`, re-hash on the first 64
sightings then every 256) saying: *these* WRAM routines are byte-stable and safe to declare.
They are reached from `$7E:50xx`/`$7E:7xxx` callers, they are the same family the vanilla
port already declares in `port/recomp/bank7e.cfg` (126 `ram_routine` lines, `$7E:71FD`–
`$7E:76EB`), and **none of them is one of the 88**.

---

## 5. What the blocked callers actually are (this is the finding to act on)

Static, over `mirror-policy/man-F0.json` + `mirrored-edges.json` (`wc-echo.py`, and the
inline census in this task's transcript):

* **0 of the 88 shadow identities is a node** (doc 80 confirmed), while **86 of 88 aliases
  exist as nodes under both the `$4x` and the `$Cx` window**.
* For the 246 blocked caller nodes, looking up the *same ROM offset* in every HiROM window:

```
caller-window disposition patterns (bank: disposition):
    79  {'03': 'lle_only', '43': 'aot_eligible', '83': 'lle_only', 'C3': 'aot_eligible'}
    79  {'43': 'aot_eligible', '83': 'lle_only', 'C3': 'aot_eligible'}
    18  {'03': 'lle_only', '43': 'lle_only', '83': 'lle_only', 'C3': 'lle_only'}
    18  {'43': 'lle_only', '83': 'lle_only', 'C3': 'lle_only'}
    13  {'01': 'lle_only', '41': 'aot_eligible', '81': 'lle_only', 'C1': 'aot_eligible'}
    13  {'41': 'aot_eligible', '81': 'lle_only', 'C1': 'aot_eligible'}
     7  {'00': 'lle_only', '40': 'aot_eligible', '80': 'lle_only', 'C0': 'aot_eligible'}
     7  {'40': 'aot_eligible', '80': 'lle_only', 'C0': 'aot_eligible'}
     5  {'03': '-',      '43': 'aot_eligible', '83': '-',      'C3': 'aot_eligible'}
     5  {'43': 'aot_eligible', '83': '-',      'C3': 'aot_eligible'}
```
  **208 of the 246 blocked callers have an `aot_eligible` sibling at the same offset under
  the ROM window** (counted node by node, not from the pattern table). The 38 that do not are
  blocked on the window in *both* copies — e.g. `00B9D2:M1X0`, a one-instruction node whose
  reasons are `["truncated_call_continuation", "unproven_call_at_00B9D2_to_000505_m1x0",
  "unproven_callee_exit"]`, and `03AD3A:M1X0` (`unproven_call_at_03AD43_to_031AE3_m1x0`) — so
  for them the sibling question is moot until the caller itself resolves.
* The echo banks are analysed because the cfg declares them: `cfg-F/bank00.cfg` is exactly
  `bank = 0` + `auto_vectors` + `tier_down_stubs`, and every declared `func` root is in a
  ROM window (`788 $C3, 714 $C1, 630 $C2, 459 $C0, 111 $EE, 12 $D4, …`), with **0 roots in
  the shadow class** — the `$00/$03` nodes are produced by the walk, not declared.

The runtime confirms the direction: in the trace, `$C3803E` — the `$C3` window of S4's call
site `$03803E` — **executes** (`first_opcode=32`, i.e. `$20`, the `JSR abs` opcode) while the
echo-bank site does not. Under `$C3`, that same `JSR $0300` targets ROM, which is why it
never needed a WRAM answer. And the routines behind the 44 offsets are being executed: the
6000-frame live-loop leg recorded entries at `$C00374`, `$C01BC7`, `$C00386`, `$C0022A`,
`$C00EB3` — five of the 44 offsets, running through the ROM window.

So the mechanism is: **the analyzer walks the game a second time through the HiROM echo
banks; a short `JSR $xxxx` there stays in the echo bank and lands on WRAM instead of on the
ROM byte it names in every real window. The callee is not missing, relocated or shadowed —
it is compiled, under the caller's own window, and the echo-bank duplicate of the caller is
what reports `truncated_call_continuation`.**

That is a *window/root* problem, not a byte problem. Option (c) asks the runtime for bytes
that were never needed; the question worth asking instead is why `$00/$01/$03` (and their
`$80/$81/$83` mirrors) are seeded and walked at all, and whether those nodes should be
suppressed or re-pointed at the `$4x/$Cx` body of the same offset.

---

## 6. Side finding: the biggest interpreted cost in the corpus is a runaway cycle over the fill

`$00:0003` and `$00:0005` together account for 71,689,050 of the 118,324,853 interpreted
instructions in the Darill's Tomb leg (60.6 %), 53,634,149 of 137,033,756 in `ff3_save04`
(39.1 %) and 72,213,617 of 119,019,730 in PheonixCave (60.7 %) — in all three saves they are
**two of the only five shadow-class addresses ever executed**.
The pctrace shows what they are:

```
[pctrace] step=171589 pc=000003 op=35
[pctrace] step=171590 pc=000005 op=00
--- EXIT to $00FFFF op=FF ---
[pctrace] step=171592 pc=000003 op=35
[pctrace] step=171593 pc=000005 op=00
--- EXIT to $00FFFF op=FF ---
```
`$7E:0003 = $35` = `AND (d),X` (2 bytes), `$7E:0005 = $00` = `NOP`, then a fetch at
`$00:FFFF` (the last byte of the echo bank, `$FF`, an undefined 4-byte opcode whose PC
increment wraps back into `$0003`). The three-cycle repeats with `step` climbing past
171 000 inside a single bridge call, and it starts at frame 2617-2618 — the frame at which
all nine runs part company, and the frame at which the write-watch's first hit lands.
**[INFERENCE]** the frame-2617 nondeterminism is a consequence of this cycle's bail
condition (bridge step cap / poll replay), not of the guest program; resolving it is a task
of its own, but it is now bounded to three addresses. The write-watch of §4 shows the same
cycle re-writing the WRAM low page with its own constant every frame from 2618 to the end of
the run, so the loop both fetches and refreshes the fill — the content of every one of the
88 shadow addresses after frame 2618 is this loop's output. It is, independently of this
brief, the single largest interpreted-cost item in the story corpus and worth a lever of its
own.

---

## 7. Verdict and recommendation

1. **Option (c) as specified is not buildable.** There is no per-routine byte source to
   capture for the WRAM-shadow callees: the fetch never occurs (two instruments, **15 save
   legs** — 12 swept saves plus full per-instruction traces of the two that matter,
   ~120 M traced instructions each), the content at the address is a four-byte fill with
   zero ROM correspondence, and it is not reproducible across runs or frames. A NEGATIVE is
   what the brief asked me not to stretch past, and this is that negative.
2. **The WRAM-shadow branch of blocking is not addressable by recompilation** — but not
   for the reason "the bytes are unknowable". It is addressable *more cheaply* than by
   bytes: 208 of 246 blocked callers already have an `aot_eligible` body at the same ROM
   offset under the `$4x/$Cx` window, and the runtime shows the guest running that window
   (`$C3803E`, `$C00374`, `$C01BC7`, `$C00386`, `$C0022A`, `$C00EB3`). The candidate fix is
   to stop treating the echo-bank duplicate as a separate caller that must resolve a WRAM
   callee — i.e. a roots/window policy (`bank = 0` + `auto_vectors` seeding in `cfg-F`,
   `analyze.rs` root handling), not a cfg of declared RAM bodies.
3. **Do not trust a corpus gate on `ff6save17Perfect_DarillsTomb-s1` until the frame-2617
   race is fixed or the save is excluded.** Doc 80's "the gate FAILS on this save" is not
   supported by that save: the baseline moves 15,845,776 cycles and 12,269,751 interpreted
   instructions run-to-run there with no change at all, which is more than the 10,451,518 /
   11,490,276 doc 80 attributed to the mirror. Doc 80's §5a static falsification of the
   mirror (0 of 67 addresses hold the alias bytes) is unaffected and is re-confirmed here
   independently (0 of 88, §3.4/§4). Add a per-save two-run determinism pre-flight to
   `hack-corpus-run.sh`, or mark this save non-comparable.
4. **For the genuinely relocated WRAM code the existing mechanism already works and is
   measured good**: 177 executed `$7E:` routines, all `nondeterministic=False`, at
   `$7E:50xx/$55xx/$73xx-$78xx`, reached via `$7E` dispatch. `tools/ram_routines_from_capture.py`
   turns those into `ram_routine` declarations with a runtime byte-match guard. If anyone
   wants more WRAM coverage, that is the population to mine, and it needs no new capture
   surface.
5. **The bisect Main asked for, answered directly.** The 88 addresses cannot be bisected
   against `ff6save17` to name the offending routine, because in the baseline **none of them
   executes** — there is no substituted body to attribute. What *can* be named as the culprit
   for the divergence doc 80 saw is the frame-2617 runaway cycle
   `$00:0003 → $00:0005 → $00:FFFF → $00:0003` (§6): it begins one frame before every pair of
   runs first differs, it is the largest interpreted cost in the save (~61 % of interpreted
   instructions), and from frame 2618 it rewrites the WRAM low page — where all 88 shadow
   addresses live — with a constant every frame (§4). One named mechanism, and it is not in
   the mirror.

---

## 8. Boundaries of this result — what I did NOT establish

1. **Not every save.** Liveness was measured per instruction on the two saves that matter
   (`ff6save17Perfect_DarillsTomb-s1`, `ff3_save04-s1`, §3.3.1/§3.4) and per capture on
   12 of the 15 story saves (§3.6). The two multi-hour saves
   (`ff6save09Perfect_Zozo-s1`, `ff6save24Perfect_DomaCastle-s1`) and
   `ff6save11Perfect_Vector-s1` (no baseline: it times out at 1500 s and again at 3600 s in
   the gate's own legs) are not swept here.
2. **Not the writer of the fill, semantically.** The write-watch attributes the stores to
   the runaway loop's own PCs (§4); the AOT-side watch that could name a recompiled writer is
   `#ifdef SNES_COSIM` and absent from this binary. "No ROM correspondence and not
   reproducible" is measured; "written by game routine X" is not claimed.
3. **Not the cause of the frame-2617 race** — only that it exists, is save-specific, starts
   at a fixed frame, and is bounded to three addresses (§1, §6).
4. **Not the `$0x/$8x` node population as a whole.** I measured the 88 callee addresses and
   the 246/434 caller/site pairs the mirror resolved. Other echo-bank nodes
   (7095 roots, 9847 variants) were not individually liveness-tested.



## 9. Repro

```
X=<tree>/romhack-exp/wram-capture          # everything this task wrote
bash $X/wc-det.sh                                     # §1  determinism floor (5 legs, ~9 min)
bash $X/wc-run.sh ctrl ff6save17Perfect_DarillsTomb-s1 20000 10000 20000   # via hack-tas-run.sh
bash $X/wc-phase1.sh                                  # §3 tier-2 t1/t2/t3 + first pctrace attempt
bash $X/wc-phase3.sh                                  # §3.3.1/§3.4 p1c + p2c full traces, §6 p3, §4 w2 watch
bash $X/wc-phase4.sh                                  # §3.6 corpus sweep with the tier-2 capture (12 saves, 4 workers)
python3 $X/wc-cov.py    $X/cov-t1/finalfantasyiii/*.json                  # cost rows by address class
for d in $X/cov-sweep/*/; do python3 $X/wc-live.py $d/finalfantasyiii/*.json $X/mirrored-edges.json; done  # §3.6
python3 $X/wc-live.py   $X/cov-t1/finalfantasyiii/*.json $X/mirrored-edges.json
python3 $X/wc-reloc.py  $X/mirrored-edges.json $X/cov-t1                  # executed WRAM routines vs aliases
python3 $X/wc-bytes2.py $X/sites5-targets.json $X/mirrored-edges.json <label>=<wram.bin> …   # §3.4
python3 $X/wc-bytes2.py $X/sites88.json         $X/mirrored-edges.json <label>=<wram.bin> …
python3 $X/wc-origin.py $X/out/w1/interp-watch.log <tree>/romhack-exp/mirror-policy/man-F0.json
python3 $X/wc-peek.py   <wram.bin>              # low-page fill census
python3 $X/wc-echo.py                           # caller-window dispositions (inline in transcript)
```
Scripts: `wc-run.sh` (calls the witness gate's own `hack-tas-run.sh`), `wc-direct.sh`
(same command line, stderr redirectable), `wc-pct.sh` (pctrace + FIFO), `wc-pctfilter.py`
(counting/bounded filter), `wc-det.sh`, `wc-watch.sh`, `wc-phase0/1/3.sh`, `wc-cov.py`,
`wc-live.py`, `wc-reloc.py`, `wc-bytes.py`, `wc-bytes2.py`, `wc-peek.py`, `wc-origin.py`.
Data: `sites88.json`, `sites5.json`, `sites5-targets.json`, `lo16.csv`,
`mirrored-edges.json` (copy), `*.table.json`, `mirrored-edges.json.reloc.json`,
`cov-t1|t2|t3/`, `cov-sweep/<save-id>/`, `out/{ctrl,rep1,rep2,a1a,a1b,a1c,a0a,a0b,t1,t2,t3,smoke,pctchk,p0,p3,w1,w2,s-*}/`,
`workers/w1..w4/`, `sweep-entries.txt`, `sweep-<save-id>.log`,
`pipes/p*.summary.json`, `phase*.log`.

Two operational notes, learned the hard way on this box: an unbounded version of the filter
wrote **13 GB** of event lines before I killed it (the ext4 volume is a sparse VHDX; sparse expansion is enabled
for the volume, and after deletion the guest is back to its used size) — the filter now caps every byte of its event stream (`--maxbytes`) and counts
without writing; and the first pctrace attempt silently did nothing because the lever was
never exported, which is why the legs print `pctrace insn lines=` in the summary so a zero
can never masquerade as a result.
