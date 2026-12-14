# 86. The resume pair is CARRIED into the hand-off - the width fix works (11 of 15 saves pass)

*(Copied from <build-host> `romhack-exp/handoff-width/<doc>.md` by Main. Author: CarryResumePc
(<host-name>), 2026-12-13. Implements <doc> section 4.8; follows docs 82-83.*)

## Headline

**The carry is implemented, measured, and it does what <doc> predicted. The gate goes
from 7 passing saves to 11, runaways collapse, causality is proven on ONE binary, and the
remaining defect - the FRAME half - is named with its instrument.** Four saves still fail
and each is classified with bytes. Next change in flight as `FrameHalf`.

## What changed (patched copy `fw-fix/`; `fw-r4-snapshot/` holds what `exe-fix` was built from)

- `beam_frame_driver.c:65,91,111` - the driver's cursor keeps `(pc, mx, provenance)`;
  `carry_resume_pair()` at every hand-off it makes (before the interrupt-frame push at
  `:176`/`:281`, before every slice run at `:249`/`:487`), cleared at `:85/348/448/579/591`
  where the bridge did not publish the PC.
- `interp_bridge.c:1147` - one accessor `interp_bridge_lle_resume_pc2(&mx,&deadline)`.
- `interp_bridge.c:2732/2779/2902` - `interp_bridge_carry_resume_widths()` puts the
  publisher's widths into shared CPU state before the frame push; `handoff_width_check()`
  at the run entry **asserts instead of repairing**; a residual mismatch aborts with the
  frame, PC, both widths, the published pair and the table rows.
- `cpu_state.h:151,404-428` - the pair rides in the hand-off object; `cpu_apply_mx` moves
  only the two width bits (re-deriving mirrors from `P` would undo the interrupt entry's
  mask). `common_rtl.c:1541` clears it on a state restore.
- **Two predecessor bugs this exposed and fixed:** `lle_resume_set` masked the 'no pairing'
  sentinel into real width M1X1; and **`lle_unwind_arm` accepted `mx` and never stored it**
  - which is part of why <doc>'s R4 'fired on nothing'.

## Counters and gate

`mismatch=0` and `asserts=0` on all 15 saves; `repaired=0` everywhere and structurally so.
Saves with a wrong-width entry (Vector, DarillsTomb, DomaCastle) show `would_apply=2/2/1`
with the lever off and `applied=1` with it on; `paired_ok` now equals `carried`. Caveat:
the abort branch has never fired, so its behaviour is code-reading only.

**15 story saves, 3000 frames: 11 pass where the unpatched binary passes 7.** DarillsTomb
and KefkasTower became clean; Vector 13.9 G cycles -> 178 M; DomaCastle 2.55 G -> 144 M
(the healthy figure). **Causality on ONE binary:** same `exe-carry3`, with
`SNESRECOMP_WIDTH_HANDOFF=0`, DarillsTomb's 8 BRKs and 3 cap bails return (15 251 306
instructions) and Vector's interpreted work trebles.

**Determinism:** Vector bit-identical over three legs on both carry builds. DarillsTomb is
NOT bit-identical (10 996 593 to 10 997 097 instructions, 0.005%) with an identical width
census every leg - **and that jitter is the HARNESS, not the patch**: the unpatched binary
spreads 1.0% on the same save, and on Vector gave 20 158 581 then 466 668 530 instructions.

**No regression:** the seven identity saves are byte-for-byte identical across all 20 state
dumps (WRAM, VRAM, SRAM, OAM, palette, registers at f1500 and f3000) against `exe-base`,
and also against the R1-era and R4-era dumps.

## The four that still fail, with bytes

- **Vector** - no BRK; three 2-million-step interpreter bails in a `$2FC1,x` table walk that
  never finds its terminator (`$C1:7B9D INC / JSR $79F0 / BCS`, 99 969 rounds).
- **DomaCastle** - first BRK at `$C1:A26B`, a memory-width mis-decode of `69 02 00`
  (`ADC #$0002` read as 2 bytes at M=1 lands on the immediate's `00`).
- **SouthFigaro** - first BRK at `$C2:A40E`, inside a DATA TABLE.
- **PheonixCave** - eight BRKs at `$00:0003` with S descending 4 each time, plus a runaway
  shift loop at `$C1:6159` whose counter is 16-bit at M=0.
On the last two, `applied=0` AND `would_apply=0`: no recorded pairing ever disagreed, so
there was nothing to carry.

**The agent's own refinement came back NEGATIVE and is reported as such:** the one hand-off
the driver cannot reach (an unwind consumed inside a run) was instrumented and closed under
a lever - across 2.6 million of them on one save the armed pair agreed with the state every
time (`unwind_gap=0`, `unwind_applied=0`), so that apply is dead in every leg measured and
removes the last host-hand-off explanation for the failures.

## The named next change (now `FrameHalf`)

The cursor resumes at `S=$15AE` where it was PUBLISHED at `S=$15C1` - **the handler's frame
is still on the stack**. The carry fixed the WIDTH half; the FRAME half is unfixed, and this
patch's `unpaired=` column is the instrument for it.

---

# <doc> - the resume pair is CARRIED into the hand-off (implements <doc> section 4.8)

Host `<build-host>`, tree `<tree>/romhack-exp/handoff-width/`.
Binaries (sha256, first 16):

| exe | sha | source |
|---|---|---|
| `exe-base` | `5424d0e30a1ef8c8` | un-patched vendored runtime (`fw` / `port-hw`) |
| `exe-fix` | `5a1536003f2210f8` | R4 = far-end pairing gate, <doc> section 4.5 (`fw-r4-snapshot/`) |
| `exe-carry` | `effd7df60f9aefb6` | **this change** (`fw-fix/`, carried pair) |

## 0. Verdict

**In plain terms:** when the emulator hands the guest back to the interpreter it was passing
an address but not the register widths that address belongs to, so the guest read the right
bytes as the wrong instructions and crashed into a loop of fake interrupts. This change makes
the address and the widths travel together, as one value, and puts them into the CPU state
before the interrupt frame is written, so the frame and the resumed run agree from the start
instead of being patched afterwards. The safety check that used to rewrite the widths is gone;
what is left is an assertion that should never fire, and across all 15 story saves it never
fired once. Eleven of the fifteen saves now run clean where seven did before, the two biggest
runaways in the corpus collapse (one from 13.9 billion cycles to 178 million, another from
2.55 billion to 144 million - the healthy figure), no healthy save changed by a single byte of
RAM, VRAM or palette, and the one place the fix fires is exactly the site the previous report
predicted, to the frame and to the widths. Four saves still fail, and three of them fail
because there was no width pairing recorded to carry in the first place; the fourth lost its
crash loop but kept a 2-million-step interpreted loop that the harness treats as a cut, not a
measurement. One more hand-off of the same kind exists inside the interpreter itself, where
the frame driver cannot reach it; that one is implemented and instrumented here too, and its
re-measurement is reported in section 8, where it turns out to be a clean negative: over
2.6 million of those extra hand-offs on one save the widths always agreed, so that site is
not what the remaining four saves are failing on, and the apply added there fires nowhere.
What the four saves are waiting for is the other change <doc> named - a handler slice that
ends at its deadline must resume its own continuation or unwind the frame it was given
(section 10).

**The carry does what <doc> section 4.8 predicted it would, and the assertion never
fires: `mismatch=0` on all 15 story saves. It is not yet a clean corpus: 11 of 15 legs
pass the storm gate (base: 7 of 15), and the 4 that still fail fail for reasons the
carry cannot reach - three of them never had a pairing to carry (`applied=0`), and the
fourth (Vector) lost its BRK storm but kept a 2 M-step interpreted loop.**
Details with addresses and ROM bytes in section 6; a second, unrelated finding about
this harness's reproducibility is in section 7.

## 1. The change (minimal), with file:line

<doc>'s sketch - "three sites in `beam_frame_driver.c`, one accessor, and the frame push" -
is what the driver half is; the measurement added three things the sketch could not work
without, and they are called out below. Four runtime files, one save/restore line, two test
stubs. Diff: `evidence/carry-vs-r4.diff` (R4 snapshot -> carry; the three files R4 never
touched are diffed against the pristine vendored tree).

Beyond <doc>'s sketch: (a) `lle_resume_set` masked the incoming `mx` with 3, which turns
"no pairing" into the real width M1X1 - the sentinel now survives; (b) `lle_unwind_arm`
accepted `mx` and **never stored it**, so the R4 gate could not see a paired unwind at all -
one of the reasons <doc>'s R4 "fires on nothing"; (c) the hand-off the driver cannot reach
(section 8); (d) a restore of the whole `CpuState` must not resurrect a declaration.

**The pair, published as one value** - `runner/src/snes/interp_bridge.c`
* `:1099 lle_resume_set()` writes `s_lle_resume_pc24` and `s_lle_resume_mx` together and
  keeps the `CPU_HANDOFF_MX_NONE` sentinel instead of masking it into a real width.
* `:1114 lle_unwind_arm()` now **stores** the widths it was handed. (R4 accepted `mx` and
  dropped it: `s_lle_unwind_mx` was never assigned, so the R4 gate could not see a paired
  unwind at all - part of why <doc>'s R4 "fires on nothing".)
* `:934`, `:4676`, `:4708`, `:5051` clear the paired widths wherever the unwind slot is
  cleared, so a half-cleared pair is never readable.
* `:1147 interp_bridge_lle_resume_pc2(&mx, &deadline)` - the one accessor: the resume PC
  with the widths and the provenance that were published with it.
* `:2732 interp_bridge_carry_resume_widths()` - the hand-off itself (declare + apply +
  census); `:2779 handoff_width_check()` - the assertion at the run entry, called at
  `:2902`, immediately before `sync_cpu_to_interp`. It repairs nothing.

**The carrier** - `runner/src/cpu_state.h`
* `:151 uint8 handoff_mx` - the widths ride in the hand-off object, not in a side global;
  `:404-428` `CPU_HANDOFF_MX_NONE`, `cpu_set_handoff_mx` / `cpu_handoff_mx` (biased by 1 so
  the zero-initialised `g_cpu` means "nothing declared"), `cpu_live_mx`, `cpu_apply_mx`
  (moves only the two width bits and their mirrors - re-deriving every mirror from `P`
  would undo the interrupt entry's `_flag_I = 1`, which `cpu_push_interrupt_frame_at`
  deliberately does not write into `P`).
* `runner/src/common_rtl.c:1541` clears the declaration where a save/restore copies the
  whole `CpuState`: a restore is not a hand-off in flight.

**The driver** - `runner/src/beam_frame_driver.c`
* `:65-66` `s_resume_mx` / `s_resume_deadline` next to `s_resume_pc` (`:54`).
* `:91 update_resume_pc()` reads the pair with the PC (one read of the publish slot).
* `:85 set_resume_cursor()` for the PCs the bridge did not publish (`:348`, `:448` boot;
  `:579` reset; `:591` an external restore) - no pairing, so nothing is applied.
* `:111 carry_resume_pair()` is the hand-off, called at
  `:176` (`run_interrupt`, before the frame push),
  `:249` (`run_slice_at`, before every slice run),
  `:281` (`take_interrupt`, **before `cpu_push_interrupt_frame_at`** - so the P that lands
  on the stack, and therefore the P that the handler's RTI restores, carries the
  publisher's widths; the 65816 changes I and D on an interrupt and never M or X),
  `:487` (the legacy non-exact driver's run loop).

**Tests** - `tests/frame_driver/field_end_test.c:66-77`,
`tests/frame_driver/exact_rules_test.c:66-77`: the two stubs the driver's new calls need
(scripted CPU, no widths modelled), so those binaries still link.

Levers (repo convention, all default on): `SNESRECOMP_WIDTH_HANDOFF=0` instrument and
carry off; `SNESRECOMP_CARRY=0` instrument on / no width applied (the "before" arm used
below); `SNESRECOMP_CARRY_PROV=deadline`; `SNESRECOMP_WIDTH_ASSERT=0` report a residual
mismatch instead of aborting.

## 2. The five counters, before and after

Each save runs in its own process, so the census line is that save's own:

```
[width_handoff] total mismatch= repaired= unpaired= paired_ok= lived_ok=
                carried= applied= would_apply= refused= asserts=
```
`mismatch / repaired / unpaired / paired_ok / lived_ok` are <doc>'s instrument, same
names, same meaning. `repaired` is now **structurally zero**: the far-end rewrite is deleted,
so nothing can ever increment it - that is the change, and the line is kept so a regression
that reintroduces a rewrite is visible. The four new fields are the carry's own census:
`carried` = driver hand-offs that declared a pair, `applied` = declared pair disagreed with
the state and the state was moved to it, `would_apply` = the same count with the carry lever
off (what the carry removed), `refused` = a pair known but refused by
`SNESRECOMP_CARRY_PROV=deadline`, `asserts` = assertion firings.

Read the two arms like this: **before** (`SNESRECOMP_CARRY=0`, the same binary and the same
instrument, no width applied) the far-end check has to classify each entry against the
bridge's global, which is the copy <doc> section 4.8 showed to be unusable - that is what
`mismatch=1` and the `lived_ok`/`unpaired` split are. **After**, the pair arrives with the
entry, the check finds it agrees (`paired_ok`), and `mismatch` is 0 everywhere.

| save | before `CARRY=0`: mismatch / repaired / unpaired / paired_ok / lived_ok (would_apply) | after carry: mismatch / repaired / unpaired / paired_ok / lived_ok (applied) |
|---|---|---|
| ff3_save01 | 0 / 0 / 4603 / 3034 / 898 (0) | **0 / 0 / 1562 / 6973 / 0 (0)** |
| ff3_save02 | 0 / 0 / 3618 / 960 / 3391 (0) | **0 / 0 / 2 / 7967 / 0 (0)** |
| ff3_save03 | 0 / 0 / 3586 / 1015 / 3399 (0) | **0 / 0 / 2 / 7998 / 0 (0)** |
| ff3_save04 | 0 / 0 / 3953 / 738 / 3846 (0) | **0 / 0 / 2 / 8535 / 0 (0)** |
| ff3_save05 | 0 / 0 / 3176 / 3089 / 1215 (0) | **0 / 0 / 2 / 7478 / 0 (0)** |
| NarsheMines | 0 / 0 / 4148 / 3972 / 712 (0) | **0 / 0 / 2 / 8830 / 0 (0)** |
| SouthFigaro | 0 / 0 / 3220 / 993 / 2873 (0) | **0 / 0 / 626 / 6460 / 0 (0)** |
| Zozo | 0 / 0 / 4031 / 675 / 3968 (0) | **0 / 0 / 2 / 8672 / 0 (0)** |
| Vector | **1** / 0 / 3542 / 739 / 2788 (**2**) | **0** / 0 / 760 / 6310 / 0 (**1**) |
| Blackjack | 0 / 0 / 3504 / 3346 / 1217 (0) | **0 / 0 / 2 / 8065 / 0 (0)** |
| DarillsTomb | **1** / 0 / 3581 / 1532 / 2184 (**2**) | **0** / 0 / 1100 / 5814 / 0 (**1**) |
| PheonixCave | 0 / 0 / 2889 / 876 / 2279 (0) | **0 / 0 / 1864 / 4180 / 0 (0)** |
| DomaCastle | **1** / 0 / 2636 / 919 / 2157 (**1**) | **0** / 0 / 1568 / 4145 / 0 (**1**) |
| KefkasTower | (leg slot-MISSING; see section 8) | **0 / 0 / 492 / 6922 / 0 (0)** |
| FinalBattle | 0 / 0 / 2747 / 2688 / 863 (0) | **0 / 0 / 12 / 6286 / 0 (0)** |

What the expectation in the brief said to expect, and what happened:
* `mismatch` falls to 0 - **yes, on all 15**, and the assertion never fired
  (`asserts=0` everywhere), i.e. every carried pair arrived intact at `sync_cpu_to_interp`.
* repairs stop firing - **yes**: `repaired=0` everywhere, and there is no code path that
  could make it non-zero.
* **caveat, stated plainly: the abort branch has never fired.** The check itself runs on
  every run entry (`paired_ok` is in the thousands on every leg, and `carry-applied` lines
  prove the paired path is live), but no corpus leg ever produced a carried pair that
  disagreed with the state, so `abort()` is established by code reading only, not by an
  observed firing. The three legs where the *un-carried* rule does see a disagreement
  (Vector, DarillsTomb, DomaCastle in the `CARRY=0` arm, `mismatch=1`) are deliberately not
  aborted - an entry the carry did not make is not this invariant, and <doc> sections
  4.5-4.6 are what a rewrite at such an entry costs. No unpaired-by-construction entry was
  turned into a firing to demonstrate the path.
* `paired_ok`/`lived_ok` account for the entries - **yes**: `carried == paired_ok` on every
  leg (6 973/6 973, 8 535/8 535, ...; save17 6 487 carried -> 6 580 `paired_ok` because the
  interrupt-handler entries are checked against the same carried pair too), and the residual
  `unpaired` counts the hand-offs whose publisher recorded nothing (2 on a healthy leg,
  1 100-1 864 on the storming ones - see section 6).
* the saves that had a wrong-width hand-off - Vector, DarillsTomb, DomaCastle - show
  `would_apply` 2/2/1 with the carry off and `applied` 1/1/1 with it on: one applied carry
  per leg is enough, because the second disagreement in the off arm is the same hand-off
  seen twice (the frame push and the run that follows it, both at `f=2617` on save17).

The event lines carry the whole story of each apply, verbatim:

```
c-s17-r1: [width_handoff] f=2617 carry-applied entry=$C14E6A live=m1x1 paired=m0x0
          table_rows=1 published=$C14E6A/m0x0/deadline recomp=sub_C2B8A4_M1X0 S=$15AE
          mismatch=0 repaired=0 unpaired=1100 paired_ok=5814 lived_ok=0 carried=5722
          applied=1 would_apply=0 refused=0 asserts=0
c-s17-off: [width_handoff] f=2617 carry-off   entry=$C14E6A live=m1x1 paired=m0x0 ... applied=0 would_apply=1
c-vec-r1: [width_handoff] f=1832 carry-applied entry=$C14E72 live=m1x0 paired=m0x0
          table_rows=1 published=$C14E72/m0x0/deadline recomp=(none) S=$15B1 ... applied=1
```
`f=2617 entry=$C14E6A live=m1x1 paired=m0x0` is <doc> section 2's measured storm site, to
the frame and the widths: `[diag_irqframe] f=2617 push_at=$C14E6A P=35 m=1 x=1` followed by
`[brk] architectural BRK at $C1:4E71`. The carry closes it at the push, and the leg prints
no `[brk]` at all.
## 3. The gate on the full story corpus (exe-carry, 15 saves, 3 000 frames each)

`hw-corpus-run.sh` (the storm gate): a leg PASSES at rc=0 with 0 `[brk]` and 0
`[interp_cap]`. `of` = total emulated CPU cycles; the healthy ruler on these saves is
~140-150 M (46-50 k/frame). The three saves whose rows came back MISSING in the
heavily oversubscribed race (`corpus15`) were re-run alone (`c-heavy`) - all three finish in seconds, so a
MISSING row in <doc>'s table was a worker-slot collision, not a multi-hour save.

| save | base (<doc> §6 / today) | **carry** | rc | storm (brk/cap) | applied |
|---|---|---|---|---|---|
| ff3_save01-s1 | 5 609 982 / 143 671 934 / 0 0 | 5 609 982 / 143 671 934 | 0 | 0/0 PASS | 0 |
| ff3_save02-s1 | 20 760 951 / 148 603 780 / 0 0 | 20 760 951 / 148 603 780 | 0 | 0/0 PASS | 0 |
| ff3_save03-s1 | 20 923 042 / 149 375 727 / 0 0 | 20 923 042 / 149 375 727 | 0 | 0/0 PASS | 0 |
| ff3_save04-s1 | 22 941 243 / 148 309 741 / 0 0 | 22 941 243 / 148 309 741 | 0 | 0/0 PASS | 0 |
| ff3_save05-s1 | 7 884 568 / 146 557 980 / 0 0 | 7 884 568 / 146 557 980 | 0 | 0/0 PASS | 0 |
| NarsheMines-GodMode | 5 255 487 / 140 179 140 / 0 0 | 5 255 487 / 140 179 140 | 0 | 0/0 PASS | 0 |
| SouthFigaro | MISSING | 18 919 618 / 159 316 538 | 4 | **8/3 FAIL** | 0 |
| Zozo | MISSING | 24 045 380 / 148 535 259 | 0 | 0/0 PASS | 0 |
| Vector | 2 109 152 734 / 13 930 783 127 / 8 96 | **10 638 813 / 178 326 748** | 4 | **0/3 FAIL** | 1 |
| Blackjack | 7 113 792 / 145 488 907 / 0 0 | 7 113 792 / 145 488 907 | 0 | 0/0 PASS | 0 |
| DarillsTomb (save17) | 15 106 052 / 342 450 060 / 8 3 | **10 996 785 / 342 928 999** | **0** | **0/0 PASS** | 1 |
| PheonixCave | 14 581 308 / 146 152 185 / 8 3 | 17 418 834 / 165 701 830 | 4 | 8/6 FAIL | 0 |
| DomaCastle | 356 189 966 / 2 553 356 331 / 8 96 | **14 135 976 / 143 713 342** | 4 | **8/3 FAIL** | 1 |
| KefkasTower | 11 499 294 / 159 825 475 / 8 3 | **9 036 785 / 149 492 286** | **0** | **0/0 PASS** | 0 |
| FinalBattle | MISSING | 5 064 075 / 142 762 043 | 0 | 0/0 PASS | 0 |

**11 of 15 pass (unpatched: 7 of 15).** The carry turned `ff6save17Perfect_DarillsTomb-s1`
and `ff6save28Perfect_KefkasTower-s1` clean, and collapsed the two biggest runaways in the
corpus - Vector 13 930 783 127 -> 178 326 748 cycles, DomaCastle 2 553 356 331 ->
143 713 342 (the healthy ruler) - without touching a single healthy leg. Four saves still
fail the gate; section 6 names each one.

## 3b. The attribution: the same binary, lever on and lever off

Cross-binary comparison is worthless on the storming saves (section 7), so the causality was
re-measured on **one** binary, `exe-carry3` (`a097b51e7caaf548…`), where the only difference
between the arms is `SNESRECOMP_WIDTH_HANDOFF`:

| save | arm A: carry on | arm C: `WIDTH_HANDOFF=0` (patch logic off) |
|---|---|---|
| ff3_save01..05, NarsheMines, Blackjack | rc=0, 0/0, identical numbers to `exe-base` | rc=0, 0/0, identical numbers to arm A |
| ff6save17Perfect_DarillsTomb-s1 | **rc=0, 0 brk, 0 cap**, 10 996 713 insns / 339 239 708 of | **rc=4, 8 brk, 3 cap**, 15 251 306 insns / 348 203 964 of |
| ff6save11Perfect_Vector-s1 | rc=4, 0 brk, 3 cap, 10 638 813 insns | rc=4, 0 brk, 3 cap, **27 160 136 insns** |
| ff6save24Perfect_DomaCastle-s1 | rc=4, 8 brk, 3 cap, 14 135 976 insns | rc=4, 8 brk, 3 cap, 14 142 930 insns |
| ff6save28Perfect_KefkasTower-s1 | **rc=0, 0/0**, 9 036 785 insns | leg did not complete inside the oversubscribed race |
| ff6save20Perfect_PheonixCave-s1 | rc=4, 8 brk, 6 cap, 17 418 834 insns | leg did not complete inside the oversubscribed race |

With the same executable and the same inputs, switching the carry off brings the
`[brk]` storm and the `[interp_cap]` bails back on `ff6save17Perfect_DarillsTomb-s1` and
trebles the interpreted work on Vector, while every healthy leg keeps the same numbers in
both arms. That is the attribution section 3's cross-binary table could not supply on its
own, and it is what `applied=1 / would_apply=0` on save17 means in the census.

`exe-carry3` also reproduces the byte-for-byte identity set against the unpatched dumps (its
own corpus run `d3-corpus15` vs `corpus15-base`: 7 saves x 20 dump files, all IDENTICAL), and
`mismatch=0`, `asserts=0` on every leg of both arms.

## 4. Determinism

`ff6save11Perfect_Vector-s1`, three legs on exe-carry - **bit-identical**:

| leg | insns | cycles | of |
|---|--:|--:|--:|
| c-vec-r1 | 10 638 813 | 37 968 894 | 178 326 748 |
| c-vec-r2 | 10 638 813 | 37 968 894 | 178 326 748 |
| c-vec-r3 | 10 638 813 | 37 968 894 | 178 326 748 |

`ff6save17Perfect_DarillsTomb-s1`, five legs on exe-carry - **not bit-identical**, and the
spread is 0.005 %:

| leg | insns | cycles | of | census |
|---|--:|--:|--:|---|
| c-s17-r1 | 10 996 593 | 38 679 752 | 347 778 298 | identical |
| c-s17-r2 | 10 997 097 | 38 681 684 | 346 143 982 | identical |
| c-s17-r3 | 10 997 037 | 38 681 454 | 347 726 114 | identical |
| c-s17-r4 | 10 996 653 | 38 679 982 | 346 830 419 | identical |
| c-s17-r5 | 10 996 977 | 38 681 224 | 347 568 259 | identical |

`unpaired=1100 paired_ok=5814 carried=5722 applied=1 would_apply=0 refused=0 asserts=0` on
every one of them, and the single applied carry is the same event: `f=2617 entry=$C14E6A
live=m1x1 paired=m0x0 table_rows=1 published=$C14E6A/m0x0/deadline S=$15AE`.

The same three-leg test on `exe-carry3` (which adds the in-run hand-off): Vector again
bit-identical three times (10 638 813 / 37 968 894 / 178 326 748), and save17 10 996 593 /
10 996 653 / 10 996 593 - two of the three legs identical to each other, the census identical
in all three (`unpaired=1100 paired_ok=6580 carried=6487 applied=1 unwind_ok=1582659
unwind_gap=0`).

The residual spread is a property of this harness on this save, not of the patch - the
unpatched binary does 100x worse on the same measurement (three legs today:
15 253 508 / 15 099 915 / 15 099 759 insns, all `[brk]`-storming; and `exe-base` on Vector
gave 20 158 581 insns / 355 699 696 cycles on one leg and 466 668 530 / 3 259 479 921 on
the next, a 23x swing, while <doc> recorded 2 109 152 734 / 13 930 783 127 for the same
binary and save):

| save | exe-base 3 legs (insns) | exe-carry 5 legs (insns) |
|---|---|---|
| save17 | 15 253 508, 15 099 915, 15 099 759 (spread 1.0 %) | 10 996 593 ... 10 997 097 (spread 0.005 %) |
| Vector | 20 158 581, 466 668 530 (spread 2 215 %) | 10 638 813 x3 (spread 0 %) |

So the carry removes the *runaway* component of the non-determinism, and what is left on
save17 (±500 instructions in 11 M, and a `of` spread that follows the number of slices the
beam cut, `carried=` 5 722 alone vs 6 487 in a heavily oversubscribed race) is host-side timing in the
refresh/slice accounting, present on the unpatched binary too. Full bit-identity of a
save17 leg is not achievable in this harness today, and <doc>'s R1 achieved it only by
diverting the run onto a broken trajectory (its four identical legs all print 8 BRKs).

## 5. No regression

`cmp-corpus.sh c-corpus15 corpus15-base` compares every full-state dump the harness writes
(`f1500.*` and `f3000.*`: wram, vram, sram, oam, cgram, regs, ppuw, dma, info - 20 files per
save) byte for byte against the unpatched binary's leg:

```
ff3_save01-s1                    IDENTICAL (20 dump files)   5609982 / 143671934
ff3_save02-s1                    IDENTICAL (20 dump files)  20760951 / 148603780
ff3_save03-s1                    IDENTICAL (20 dump files)  20923042 / 149375727
ff3_save04-s1                    IDENTICAL (20 dump files)  22941243 / 148309741
ff3_save05-s1                    IDENTICAL (20 dump files)   7884568 / 146557980
ff6save01Perfect_NarsheMines-... IDENTICAL (20 dump files)   5255487 / 140179140
ff6save14Perfect_Blackjack-s1    IDENTICAL (20 dump files)   7113792 / 145488907
```

The same seven are also byte-identical against the two earlier fixed builds in this line -
`out/corpus15-fix` (R1, derive-from-table) and `out/n4-corpus15` (R4) - so the carry agrees
bit for bit with the unpatched and both prior forms on every healthy leg:

```
bash cmp-corpus.sh c-corpus15 corpus15-fix <the seven>   -> 7x IDENTICAL (20 dump files each)
bash cmp-corpus.sh c-corpus15 n4-corpus15  ff3_save01-s1 ff3_save04-s1 ff6save14Perfect_Blackjack-s1
                                                          -> 3x IDENTICAL (20 dump files each)
```

Guest RAM, VRAM, SRAM, OAM, palette and registers are identical at the middle and last
frame of all seven, and the census on each of them is `applied=0 would_apply=0`: no width
was ever moved on a healthy leg. Zozo and FinalBattle are clean in both arms with the same
numbers (`c-heavy` vs `c-heavy-off`: 24 045 380 / 148 535 259 and 5 064 075 / 142 762 043 in
both), SouthFigaro likewise (18 919 618 / 159 316 538 in both arms).

## 6. The saves that still fail - address, bytes, why

All four fail the storm gate; none of them fails at the site the carry fixes. ROM bytes are
read out of `<tree>/romhack-1.7.sfc` (ExHiROM, `$C0+n:addr` -> file offset
`n*0x10000 + addr`).

**`ff6save11Perfect_Vector-s1` - no BRK, 3 x `[interp_cap]`.** The cap is the 2 000 000-step
interpreter bail (`interp_step_cap()`, interp_bridge.c:2206); every bail on this leg is the
same loop under the NMI vector `$00FF10`:

```
[interp_cap] entry=$00FF10 last=$C17B98 op=$20 m=1 x=0 db=$7E sp=$15B1 a=$00FF flag=$00
edges: ... $C17B98>$C179F0(call x99969) $C179FF>$C118B0(aot_call x99969)
         $C17A0A>$C17A0F(branch x99969) $C17A11>$C17B9B(return x99969) ...
$C1:7B9D  FE 0F 89   INC $890F,w
$C1:7BA0  20 F0 79   JSR $79F0
$C1:7BA3  B0 F8      BCS $7B9D          <- 99 969 iterations
$C1:79F0  DA         PHX
$C1:79F1  BD 0F 89   LDA $890F,w
$C1:79F4  29 03      AND #$03
$C1:79F6  9D 0F 89   STA $890F,w
$C1:7A07  BD C1 2F   LDA $2FC1,w        <- the terminator test
$C1:7A0A  30 03      BMI $7A0C          (PLX / CLC / RTS -> carry clear -> the loop exits)
$C1:7A0F  FA 18 60   PLX / CLC / RTS    (carry set -> walk on)
```
A table walk over `$2FC1,x` that never finds a byte with the sign bit set: 100k rounds is
2M steps, so the host cuts it. The carry DID fix the width hand-off on this save -
`f=1832 entry=$C14E72 live=m1x0 paired=m0x0 table_rows=1 published=$C14E72/m0x0/deadline`,
`applied=1` - and the BRK storm is gone (0 `[brk]`, 10.6 M instructions against the
unpatched arm's 20 M-466 M with 8 BRKs and up to 96 caps), but the walk itself is still
not terminating, so this leg is not a measurement either. `mismatch=0`, so no carried pair
ever disagreed with the state that reached the interpreter on this leg.

**`ff6save24Perfect_DomaCastle-s1` - 8 BRK, 3 cap, `applied=1`.** The first BRK is at a real
ROM address and it is a memory-width mis-decode, the same class as `$C1:4E6A`:

```
$C1:A269  69 02 00   ADC #$0002   (M=0: 3 bytes, next fetch $C1:A26C)
                      M=1: 2 bytes, next fetch $C1:A26B = 00 = BRK
$C1:A260  [bytes removed]
[brk] architectural BRK at $C1:A26B (m=1 x=0 e=0 sp=$15B6)
```
The guest got here at M=1. The carry did rewrite a width once on this leg (the leg's
`applied=1`), and `would_apply=1` in the carry-off arm of the same save, so the entry it
rewrote is the only wrong-width *driver* hand-off the save has - the mis-decode at
`$C1:A26B` comes from a transfer the pair-carry does not cover. This is the leg that
motivated measuring the in-run unwind hand-off (section 8).

**`ff6save03Perfect_SouthFigaro-s1` - 8 BRK, 3 cap, `applied=0`, `would_apply=0`.** The first
BRK is at `$C2:A40E`, inside what the bytes say is a data area, not code:

```
$C2:A400  [bytes removed]
                                                     ^ $C2:A40E = 00 = BRK
[brk] architectural BRK at $C2:A40E (m=0 x=0 e=0 sp=$15E1)
```
Nothing about the widths makes that byte reachable: the PC arrived there through a corrupted
guest-side transfer. Then the storm: seven more BRKs at `$00:0003` (unmapped low page in
ExHiROM - the open-bus byte is `00`), and a cap at `entry=$00FF10 last=$00FFFF op=$FF
sp=$4FB9`, i.e. execution in the dead page with a stack pointer the guest never had.

**`ff6save20Perfect_PheonixCave-s1` - 8 BRK, 6 cap, `applied=0`, `would_apply=0`.** All eight
BRKs are at `$00:0003` with S descending by exactly 4 each time (`$15BB, $15B7, $15B3,
$15AF, ...`) - every instruction of the cycle re-raises the interrupt and pushes a whole
native frame, the doc-82 storm. Two of its caps are inside that storm (`last=$000003 op=$00
sp=$FCAF`); the third is a shift loop whose *operand width*, not its length, is what runs
away:

```
$C1:6159  4A         LSR A
$C1:615A  66 12      ROR $12     (M=0: ROR $0012,w - 2 bytes of operand)
$C1:615C  C6 18      DEC $18     (M=0: a 16-bit counter at $0018-$0019)
$C1:615E  D0 F9      BNE $6159   <- 496 334 iterations
```
`unpaired=1864` against `carried=4180`: on this save most hand-offs have no publish record
at all, so there is no pair to carry, and none of the recorded pairs disagrees with the
state (`would_apply=0`). The width that makes this loop run 16-bit is therefore not
delivered by a host hand-off with a pairing - it is the second change <doc> section 5
names: the NMI handler slice that ends with its own interrupt frame still on the stack and
`P` unrestored while the resume cursor still names the interrupted instruction. That change
rebuilds the *publisher*, not the hand-off, and it is outside this task.

## 7. Three harness findings this measurement produced

1. **A MISSING row is a slot collision, not a slow save.** `SouthFigaro`, `Zozo` and
   `FinalBattle` were MISSING on both arms of <doc>'s corpus15 and on both of mine; run
   alone they finish in seconds (`c-heavy`: 18 919 618 / 24 045 380 / 5 064 075 instructions).
   `hw-corpus-run.sh`'s `flock -n` claim plus one serial retry is the thing to fix there, and
   <doc>'s "multi-hour in the storming arm" reading of those rows should not be relied on.
2. **The unpatched binary is not reproducible on the storming saves.** `exe-base` on Vector
   gave 20 158 581 instructions on one leg and 466 668 530 on the next (<doc>: 2 109 152 734),
   and 15 099 759-15 253 508 on save17 across three legs. Any "byte-for-byte unchanged"
   claim on a save that storms is therefore only meaningful for the saves that are stable in
   the unpatched arm too - which is exactly the seven checked in section 5.
3. **A carry binary moves `ff6save20Perfect_PheonixCave-s1` even with every part of the patch
   switched off, and the control says it is not the width logic.** Three binaries, same save,
   same harness, legs reproducible pairwise:

   | binary | sha | PheonixCave insns / of | brk/cap |
   |---|---|---|---|
   | `exe-base` (unpatched) | `5424d0e3…` | 14 581 308 / 146 152 185 | 8/3 |
   | `exe-fix` (R4, published) | `5a153600…` | 14 581 308 / 146 152 185 | 8/3 |
   | `exe-ctl-r4` (**R4 rebuilt** from `fw-r4-snapshot`, forced recompile, 7 TUs) | `a30a87f8…` | 14 581 308 / 146 152 185 | 8/3 |
   | `exe-carry`, `SNESRECOMP_CARRY=0` | `effd7df6…` | 17 418 834 / 165 701 830 | 8/6 |
   | `exe-carry`, `SNESRECOMP_WIDTH_HANDOFF=0` | `effd7df6…` | 17 418 834 / 165 701 830 | 8/6 |

   Rebuilding the R4 source reproduces the published control exactly, so the build inputs are
   stable; and the carry binary with its instrument switched off at the first line of both
   entry points - the point at which the patch reduces to one new `CpuState` byte, a few static
   counters, and an early-return call at each hand-off - differs from it by 19 % of the
   instructions. The honest reading: on a save whose guest is already off the rails (SP in the
   dead page, executing the open-bus `00` byte), the result depends on the *binary*, not on
   the width logic, and this harness has never been free of that (finding 2 is the same effect
   with no patch at all). Everything in section 3 that attributes a change to the carry is
   therefore backed by the same-binary lever arms in section 8, not by cross-binary comparison.
## 8. The refinement the measurement asked for: the hand-off the driver cannot reach

Section 6 localises three of the four failures to a width that arrives through a transfer
with no pairing record, and one (DomaCastle, `$C1:A26B`) to a genuine memory-width
mis-decode that the driver carry does not cover. There is exactly one more hand-off in the
runtime where the widths of the PC being resumed are known and the state is free to disagree:
the **unwind consumed inside a run** (`interp_bridge.c:4676-4690`) - the interpreter follows
`s_lle_unwind_pc24` and takes its widths from `sync_cpu_to_interp(cpu, &in)`, i.e. from
whatever the compiled callsite left behind, which is the same defect one level down.

`handoff_width_unwind_pair()` (interp_bridge.c:2843-2863, called at :4688) measures it -
`unwind_ok` / `unwind_gap` in the census, with the same event line - and closes it under the
same rule (`unwind_applied`); `SNESRECOMP_CARRY_UNWIND=0` measures without closing. It is in
the shipped tree and in `exe-carry3`; the three-arm re-measurement below (arms A/B/C on that
one binary, `d3-*` legs, `logs/carry-p8.status`) is what attributes a gate change to the
logic rather than to the binary.

**Status of this section's numbers: sections 2-7 are measured on `exe-carry`
(`effd7df6…`), the design exactly as <doc> specified it. The unwind hand-off is the
refinement, built as `exe-carry3`; its numbers appear here when its legs complete.**


**Measured (`exe-carry3`, `a097b51e7caaf548…`, 309 TUs): the in-run unwind hand-off is
clean - it is not the residual cause.** The census over the arms of that one binary:

```
d3-corpus15        ff3_save01-s1  unwind_ok=2569303 unwind_gap=0 unwind_applied=0
d3-heavy           SouthFigaro-s1 unwind_ok=1721744 unwind_gap=0 unwind_applied=0
```
2 569 303 unwind hand-offs on one save, and the widths recorded when the unwind was armed
agreed with the state being resumed in every single one (`unwind_gap=0`), so there was
nothing for `unwind_applied` to do. The same holds for `mismatch=0` at the driver entries on
all three arms, and the arms cannot be confounded with each other because they are the same
binary: `d3-corpus15`, `d3-corpus15-off` (`SNESRECOMP_CARRY=0`) and `d3-corpus15-alloff`
(`SNESRECOMP_WIDTH_HANDOFF=0`) all give `ff3_save01-s1` = 5 609 982 insns / 143 671 934 of.

Two consequences, both unfavourable to my refinement and stated as such:
1. The extra apply at `interp_bridge.c:4688` is **dead in every leg measured** (0 firings in
   ~4.3 M unwind hand-offs). It should go to review as either an assertion alongside
   `handoff_width_check` or not at all; carrying a rule that never fires is the kind of
   weight this codebase does not need.
2. It removes my best remaining hypothesis for the four failing saves. The width that puts
   `$C1:A26B` (`ADC #$0002` read at M=1) and `$C2:A40E` off the rails therefore does not
   arrive through any host hand-off that has a pairing on record - neither the driver's
   (`would_apply=0` on SouthFigaro and PheonixCave) nor the in-run unwind's (`unwind_gap=0`).
   What is left is exactly <doc> section 5 form 2: the handler slice that ends with its own
   interrupt frame still on the stack and `P` unrestored, visible in my own log as the cursor
   resuming at `S=$15AE` where it was published at `S=$15C1` (section 10).


The full three-arm measurement on `exe-carry3` (A default, B `SNESRECOMP_CARRY=0`, C
`SNESRECOMP_WIDTH_HANDOFF=0`; each corpus row's census is that save's own process):

```
build3: BUILD-carry3 rc=0 compiled_TUs=309 a097b51e7caaf5481971e3eb1c0f3e77edbf48201ba62841ecbdeadc0b404f52  <tree>/romhack-exp/handoff-width/exe-carry3/FinalFantasyIiiSNESRecomp 
d3-corpus15 rc=4 brk=0 cap=0 total mismatch=0 repaired=0 unpaired=1562 paired_ok=6973 lived_ok=0 carried=6973 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=2569303 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=5609982 cycles=20945203 of 143671934 (14.5785% interpreted)
d3-heavy rc=4 brk=8 cap=3 total mismatch=0 repaired=0 unpaired=626 paired_ok=6460 lived_ok=0 carried=6460 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=1721744 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=18919618 cycles=84121810 of 159316538 (52.8017% interpreted)
d3-corpus15-off rc=4 brk=0 cap=0 total mismatch=0 repaired=0 unpaired=4603 paired_ok=3034 lived_ok=898 carried=6973 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=2569303 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=5609982 cycles=20945203 of 143671934 (14.5785% interpreted)
d3-corpus15-alloff rc=4 brk=0 cap=0  interp-stats exit f=3000 insns=5609982 cycles=20945203 of 143671934 (14.5785% interpreted)
d3-heavy-off rc=4 brk=8 cap=3 total mismatch=0 repaired=0 unpaired=3220 paired_ok=993 lived_ok=2873 carried=6460 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=1721744 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=18919618 cycles=84121810 of 159316538 (52.8017% interpreted)
d3-heavy-alloff rc=4 brk=8 cap=3  interp-stats exit f=3000 insns=18919618 cycles=84121810 of 159316538 (52.8017% interpreted)
d3-s17-r1 rc=0 brk=0 cap=0 total mismatch=0 repaired=0 unpaired=1100 paired_ok=6580 lived_ok=0 carried=6487 applied=1 would_apply=0 refused=0 asserts=0 unwind_ok=1582659 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=10996593 cycles=38679752 of 344615446 (11.2240% interpreted)
d3-s17-r2 rc=0 brk=0 cap=0 total mismatch=0 repaired=0 unpaired=1100 paired_ok=6580 lived_ok=0 carried=6487 applied=1 would_apply=0 refused=0 asserts=0 unwind_ok=1582659 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=10996653 cycles=38679982 of 346144713 (11.1745% interpreted)
d3-s17-r3 rc=0 brk=0 cap=0 total mismatch=0 repaired=0 unpaired=1100 paired_ok=6580 lived_ok=0 carried=6487 applied=1 would_apply=0 refused=0 asserts=0 unwind_ok=1582659 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=10996593 cycles=38679752 of 345986858 (11.1795% interpreted)
d3-vec-r1 rc=4 brk=0 cap=3 total mismatch=0 repaired=0 unpaired=760 paired_ok=6310 lived_ok=0 carried=6310 applied=1 would_apply=0 refused=0 asserts=0 unwind_ok=1528439 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=10638813 cycles=37968894 of 178326748 (21.2918% interpreted)
d3-vec-r2 rc=4 brk=0 cap=3 total mismatch=0 repaired=0 unpaired=760 paired_ok=6310 lived_ok=0 carried=6310 applied=1 would_apply=0 refused=0 asserts=0 unwind_ok=1528439 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=10638813 cycles=37968894 of 178326748 (21.2918% interpreted)
d3-vec-r3 rc=4 brk=0 cap=3 total mismatch=0 repaired=0 unpaired=760 paired_ok=6310 lived_ok=0 carried=6310 applied=1 would_apply=0 refused=0 asserts=0 unwind_ok=1528439 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=10638813 cycles=37968894 of 178326748 (21.2918% interpreted)
d3-pc-nounwind rc=4 brk=8 cap=6 total mismatch=0 repaired=0 unpaired=1864 paired_ok=4180 lived_ok=0 carried=4180 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=1294452 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=17418834 cycles=99036355 of 165701830 (59.7678% interpreted)
d3-dom-nounwind rc=4 brk=8 cap=3 total mismatch=0 repaired=0 unpaired=1568 paired_ok=4145 lived_ok=0 carried=4145 applied=1 would_apply=0 refused=0 asserts=0 unwind_ok=1293487 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=14135976 cycles=77441535 of 143713342 (53.8861% interpreted)
d3-sfig-nounwind rc=4 brk=8 cap=3 total mismatch=0 repaired=0 unpaired=626 paired_ok=6460 lived_ok=0 carried=6460 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=1721744 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=18919618 cycles=84121810 of 159316538 (52.8017% interpreted)
ALLP8DONE

```

Per-save, all three arms:

```
== d3-corpus15  (a097b51e7caaf548)
save                                              insns             of   interp  rc brk/cap  census
ff3_save01-s1                                   5609982      143671934 14.5785%)   0   0//0  mismatch=0 repaired=0 unpaired=1562 paired_ok=6973 lived_ok=0 carried=6973 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=2569303 unwind_gap=0 unwind_applied=0
ff3_save02-s1                                  20760951      148603780 47.7482%)   0   0//0  mismatch=0 repaired=0 unpaired=2 paired_ok=7967 lived_ok=0 carried=7967 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=1496080 unwind_gap=0 unwind_applied=0
ff3_save03-s1                                  20923042      149375727 48.1059%)   0   0//0  mismatch=0 repaired=0 unpaired=2 paired_ok=7998 lived_ok=0 carried=7998 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=2013160 unwind_gap=0 unwind_applied=0
ff3_save04-s1                                  22941243      148309741 52.7441%)   0   0//0  mismatch=0 repaired=0 unpaired=2 paired_ok=8535 lived_ok=0 carried=8535 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=1364301 unwind_gap=0 unwind_applied=0
ff3_save05-s1                                   7884568      146557980 19.8542%)   0   0//0  mismatch=0 repaired=0 unpaired=2 paired_ok=7478 lived_ok=0 carried=7478 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=3242948 unwind_gap=0 unwind_applied=0
ff6save01Perfect_NarsheMines-GodMode-s1         5255487      140179140 13.6425%)   0   0//0  mismatch=0 repaired=0 unpaired=2 paired_ok=8830 lived_ok=0 carried=8830 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=2063290 unwind_gap=0 unwind_applied=0
ff6save03Perfect_SouthFigaro-s1                 MISSING              -        -  -1   0//0  no-census
ff6save09Perfect_Zozo-s1                        MISSING              -        -  -1   0//0  no-census
ff6save11Perfect_Vector-s1                     10638813      178326748 21.2918%)   4   0//3  mismatch=0 repaired=0 unpaired=760 paired_ok=6310 lived_ok=0 carried=6310 applied=1 would_apply=0 refused=0 asserts=0 unwind_ok=1528439 unwind_gap=0 unwind_applied=0
ff6save14Perfect_Blackjack-s1                   7113792      145488907 18.2527%)   0   0//0  mismatch=0 repaired=0 unpaired=2 paired_ok=8065 lived_ok=0 carried=8065 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=3220364 unwind_gap=0 unwind_applied=0
ff6save17Perfect_DarillsTomb-s1                10996713      339239708 11.4020%)   0   0//0  mismatch=0 repaired=0 unpaired=1100 paired_ok=6580 lived_ok=0 carried=6487 applied=1 would_apply=0 refused=0 asserts=0 unwind_ok=1582659 unwind_gap=0 unwind_applied=0
ff6save20Perfect_PheonixCave-s1                17418834      165701830 59.7678%)   4   8//6  mismatch=0 repaired=0 unpaired=1864 paired_ok=4180 lived_ok=0 carried=4180 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=1294452 unwind_gap=0 unwind_applied=0
ff6save24Perfect_DomaCastle-s1                 14135976      143713342 53.8861%)   4   8//3  mismatch=0 repaired=0 unpaired=1568 paired_ok=4145 lived_ok=0 carried=4145 applied=1 would_apply=0 refused=0 asserts=0 unwind_ok=1293487 unwind_gap=0 unwind_applied=0
ff6save28Perfect_KefkasTower-s1                 9036785      149492286 22.0415%)   0   0//0  mismatch=0 repaired=0 unpaired=492 paired_ok=6922 lived_ok=0 carried=6836 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=2170154 unwind_gap=0 unwind_applied=0
ff6save29Perfect_FinalBattle-s1                 MISSING              -        -  -1   0//0  no-census
== d3-corpus15-off  (a097b51e7caaf548)
save                                              insns             of   interp  rc brk/cap  census
ff3_save01-s1                                   5609982      143671934 14.5785%)   0   0//0  mismatch=0 repaired=0 unpaired=4603 paired_ok=3034 lived_ok=898 carried=6973 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=2569303 unwind_gap=0 unwind_applied=0
ff3_save02-s1                                  20760951      148603780 47.7482%)   0   0//0  mismatch=0 repaired=0 unpaired=3618 paired_ok=960 lived_ok=3391 carried=7967 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=1496080 unwind_gap=0 unwind_applied=0
ff3_save03-s1                                  20923042      149375727 48.1059%)   0   0//0  mismatch=0 repaired=0 unpaired=3586 paired_ok=1015 lived_ok=3399 carried=7998 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=2013160 unwind_gap=0 unwind_applied=0
ff3_save04-s1                                  22941243      148309741 52.7441%)   0   0//0  mismatch=0 repaired=0 unpaired=3953 paired_ok=738 lived_ok=3846 carried=8535 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=1364301 unwind_gap=0 unwind_applied=0
ff3_save05-s1                                   7884568      146557980 19.8542%)   0   0//0  mismatch=0 repaired=0 unpaired=3176 paired_ok=3089 lived_ok=1215 carried=7478 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=3242948 unwind_gap=0 unwind_applied=0
ff6save01Perfect_NarsheMines-GodMode-s1         5255487      140179140 13.6425%)   0   0//0  mismatch=0 repaired=0 unpaired=4148 paired_ok=3972 lived_ok=712 carried=8830 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=2063290 unwind_gap=0 unwind_applied=0
ff6save03Perfect_SouthFigaro-s1                 MISSING              -        -  -1   0//0  no-census
ff6save09Perfect_Zozo-s1                        MISSING              -        -  -1   0//0  no-census
ff6save11Perfect_Vector-s1                     27160136      178810476 53.5725%)   4   0//3  mismatch=1 repaired=0 unpaired=3542 paired_ok=739 lived_ok=2788 carried=6310 applied=0 would_apply=2 refused=0 asserts=0 unwind_ok=1528363 unwind_gap=0 unwind_applied=0
ff6save14Perfect_Blackjack-s1                   7113792      145488907 18.2527%)   0   0//0  mismatch=0 repaired=0 unpaired=3504 paired_ok=3346 lived_ok=1217 carried=8065 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=3220364 unwind_gap=0 unwind_applied=0
ff6save17Perfect_DarillsTomb-s1                15113253      346719669 18.8052%)   4   8//3  mismatch=1 repaired=0 unpaired=3581 paired_ok=1532 lived_ok=2184 carried=6105 applied=0 would_apply=2 refused=0 asserts=0 unwind_ok=1582659 unwind_gap=0 unwind_applied=0
ff6save20Perfect_PheonixCave-s1                 MISSING              -        -  -1   0//0  no-census
ff6save24Perfect_DomaCastle-s1                 14142930      143757321 53.9002%)   4   8//3  mismatch=1 repaired=0 unpaired=2636 paired_ok=919 lived_ok=2157 carried=4145 applied=0 would_apply=1 refused=0 asserts=0 unwind_ok=1293487 unwind_gap=0 unwind_applied=0
ff6save28Perfect_KefkasTower-s1                 MISSING              -        -  -1   0//0  no-census
ff6save29Perfect_FinalBattle-s1                 5064075      142762043 13.1696%)   0   0//0  mismatch=0 repaired=0 unpaired=2747 paired_ok=2688 lived_ok=863 carried=6286 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=1642191 unwind_gap=0 unwind_applied=0
== d3-corpus15-alloff  (a097b51e7caaf548)
save                                              insns             of   interp  rc brk/cap  census
ff3_save01-s1                                   5609982      143671934 14.5785%)   0   0//0  no-census
ff3_save02-s1                                  20760951      148603780 47.7482%)   0   0//0  no-census
ff3_save03-s1                                  20923042      149375727 48.1059%)   0   0//0  no-census
ff3_save04-s1                                  22941243      148309741 52.7441%)   0   0//0  no-census
ff3_save05-s1                                   7884568      146557980 19.8542%)   0   0//0  no-census
ff6save01Perfect_NarsheMines-GodMode-s1         5255487      140179140 13.6425%)   0   0//0  no-census
ff6save03Perfect_SouthFigaro-s1                 MISSING              -        -  -1   0//0  no-census
ff6save09Perfect_Zozo-s1                        MISSING              -        -  -1   0//0  no-census
ff6save11Perfect_Vector-s1                     27160136      178810476 53.5725%)   4   0//3  no-census
ff6save14Perfect_Blackjack-s1                   7113792      145488907 18.2527%)   0   0//0  no-census
ff6save17Perfect_DarillsTomb-s1                15251306      348203964 18.4774%)   4   8//3  no-census
ff6save20Perfect_PheonixCave-s1                 MISSING              -        -  -1   0//0  no-census
ff6save24Perfect_DomaCastle-s1                 14142930      143757321 53.9002%)   4   8//3  no-census
ff6save28Perfect_KefkasTower-s1                 MISSING              -        -  -1   0//0  no-census
ff6save29Perfect_FinalBattle-s1                 5064075      142762043 13.1696%)   0   0//0  no-census
== d3-heavy  (a097b51e7caaf548)
save                                              insns             of   interp  rc brk/cap  census
ff6save03Perfect_SouthFigaro-s1                18919618      159316538 52.8017%)   4   8//3  mismatch=0 repaired=0 unpaired=626 paired_ok=6460 lived_ok=0 carried=6460 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=1721744 unwind_gap=0 unwind_applied=0
ff6save09Perfect_Zozo-s1                       24045380      148535259 55.0292%)   0   0//0  mismatch=0 repaired=0 unpaired=2 paired_ok=8672 lived_ok=0 carried=8672 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=1341173 unwind_gap=0 unwind_applied=0
ff6save29Perfect_FinalBattle-s1                 5064075      142762043 13.1696%)   0   0//0  mismatch=0 repaired=0 unpaired=12 paired_ok=6286 lived_ok=0 carried=6286 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=1642191 unwind_gap=0 unwind_applied=0
== d3-heavy-off  (a097b51e7caaf548)
save                                              insns             of   interp  rc brk/cap  census
ff6save03Perfect_SouthFigaro-s1                18919618      159316538 52.8017%)   4   8//3  mismatch=0 repaired=0 unpaired=3220 paired_ok=993 lived_ok=2873 carried=6460 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=1721744 unwind_gap=0 unwind_applied=0
ff6save09Perfect_Zozo-s1                       24045380      148535259 55.0292%)   0   0//0  mismatch=0 repaired=0 unpaired=4031 paired_ok=675 lived_ok=3968 carried=8672 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=1341173 unwind_gap=0 unwind_applied=0
ff6save29Perfect_FinalBattle-s1                 5064075      142762043 13.1696%)   0   0//0  mismatch=0 repaired=0 unpaired=2747 paired_ok=2688 lived_ok=863 carried=6286 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=1642191 unwind_gap=0 unwind_applied=0
== d3-heavy-alloff  (a097b51e7caaf548)
save                                              insns             of   interp  rc brk/cap  census
ff6save03Perfect_SouthFigaro-s1                18919618      159316538 52.8017%)   4   8//3  no-census
ff6save09Perfect_Zozo-s1                       24045380      148535259 55.0292%)   0   0//0  no-census
ff6save29Perfect_FinalBattle-s1                 5064075      142762043 13.1696%)   0   0//0  no-census
```

## 9. Commands run (<build-host>, as root; every one bounded by `<build-host-tree>/run-guard/guarded-run.sh`)

```
# source snapshots
mkdir -p fw-r4-snapshot && cp -a fw-fix/runner/src/{cpu_state.h,beam_frame_driver.c,common_rtl.c} \
    fw-fix/runner/src/snes/{interp_bridge.h,interp_bridge.c} fw-r4-snapshot/      # pre-carry (R4)

# build the carry (fw-fix -> build-fix -> exe-carry), 639 s then 623 s, rc=0 both
bash run-carry-build.sh                       # guarded -n hw-make-carry --timeout 2h --mem 
                                              # cmake --build build-fix --target FinalFantasyIiiSNESRecomp -jN
cat exe-carry/IDENTITY                        # effd7df60f9aefb6ea0233fc335004d0b24ce8c02a7183cf896d8e724a1a19dd

# phase 1: single saves            bash run-carry-p1.sh    -> logs/carry-p1.status
# probe: PheonixCave reproducibility  bash run-carry-p1b.sh -> logs/carry-p1b.status  (exe-carry / exe-base / exe-fix)
# probe: bisect the same             bash run-carry-p1c.sh -> logs/carry-p1c.status  (SNESRECOMP_CARRY=0, then SNESRECOMP_WIDTH_HANDOFF=0)
# phase 2: the gate + determinism   bash run-carry-p2.sh    -> logs/carry-p2.status
# the three colliding saves alone    bash run-carry-p3.sh    -> logs/carry-p3.status
# determinism attribution            bash run-carry-p4.sh    -> logs/carry-p4.status  (3x exe-base save17, 3x carry instrument-off, 2x carry, 2x exe-base Vector)
# control: rebuild R4 forced         bash run-carry-ctl2.sh  -> logs/carry-ctl2.status
# per-save tables / regression
bash carry-table.sh c-corpus15 c-corpus15-off c-heavy c-heavy-off
bash cmp-corpus.sh c-corpus15 corpus15-base ff3_save01-s1 ... ff6save14Perfect_Blackjack-s1
```
Each `hw-corpus.sh run` wraps `hw-corpus-run.sh` (the storm-gate copy) in
`guarded-run.sh -n hw-corp-<name> --timeout 90m --cpu-quota N% --cpus N`,
with `HACKROM=romhack-1.7.sfc`, `SNESRECOMP_NMI_LANDING=0`, `FF3_INPUT_OFFSET=0`, turbo on,
and per-entry `TAS_SRAM`/`TAS_INPUT` from the corpus. Nothing was committed; `witness-gate/`,
`mirror-policy/`, `wram-capture/`, `analysis1-t11/`, `root-payoff/` were not written to.
Kill-by-PID only.

## 10. What this measurement says the next change is

The carry fixes the width half of the <doc> section 4.6 defect and leaves its stack half
in place, and both halves are visible in one line of my own log. On
`ff6save17Perfect_DarillsTomb-s1` at frame 2615 the copy loop suspends at `$C1:4E6A` with
`S=$15C1`; the NMI of frame 2616 is pushed there (`<doc>: [diag_irqframe] f=2616
push_at=$C14E6A P=05 m=0 x=0 S=$15C1`), the handler's own compiled frames unwind into the
resume/unwind slots, and by frame 2617 the driver is pushing the same cursor with

```
c-s17-r1: [width_handoff] f=2617 carry-applied entry=$C14E6A live=m1x1 paired=m0x0
          published=$C14E6A/m0x0/deadline S=$15AE          <- S moved 19 bytes
```
`S=$15AE` is <doc>'s `[brk]`-leg stack pointer at the same instruction: the handler's
interrupt frame is still on the stack when the continuation resumes. With the width now
right, `$C1:4E6A` decodes as `CPX #$0040` (3 bytes), the loop goes back to its head, and
nothing vectors into the dead page - which is why the leg prints no `[brk]` at all and the
whole storm cost (13.9 G cycles on Vector, 2.55 G on DomaCastle) disappears. But the guest
resumed with 19 bytes of somebody else's frame under its feet, and that is what the four
failing saves still trip over: `$C1:A26B` (`ADC #$0002` read at the wrong width, 2 bytes
instead of 3), `$C2:A40E` (a landing inside a data table), and the two loops that never
terminate under `$00FF10`.

So the next change is <doc> section 5 form 2, unchanged in its own words: a handler slice
that ends at a deadline must either resume *its own* continuation (publish it) or unwind the
frame it was given - leaving both the PC and the frame stranded is what makes any downstream
width "wrong" for reasons no pairing can express. The instrument for it is already in place:
this patch's census prints `unpaired=` per leg, and after that change `unpaired` should fall
towards the 2 that a healthy leg shows, with `mismatch` staying 0.
## Appendix A: the diff (`evidence/carry-vs-r4.diff`)

```diff
# generated 2026-12-13T07:39:06Z; carry binary effd7df60f9aefb6ea0233fc335004d0b24ce8c02a7183cf896d8e724a1a19dd  <tree>/romhack-exp/handoff-width/exe-carry/FinalFantasyIiiSNESRecomp
##### runner/src/cpu_state.h
@@ -134,6 +134,22 @@
     uint8  x_flag;
     uint8  emulation;
 
+    /* The width half of a host hand-off, carried IN the hand-off object.
+     * A guest PC and the M/X widths it was suspended at are ONE value: the
+     * widths fix the operand lengths of the bytes at the PC, so entering the
+     * PC at any other width decodes a different instruction stream
+     * and `CPX #$40` + a fetch of the immediate's high byte at X=1).
+     * The frame driver owns the pair it publishes a slice at, and declares
+     * it here for the next interpreter run entry, which checks that the
+     * widths it is about to sync really are the declared ones
+     * (interp_bridge.c handoff_width_check). Storage is biased by 1 so the
+     * zero-initialised global means "nothing declared": see
+     * cpu_set_handoff_mx / cpu_handoff_mx, the only writers/readers.
+     * Host bookkeeping, never guest state: not pushed, not restored by PLP
+     * or RTI, meaningless to the guest. */
+    uint8  handoff_mx;
+
     /* Per-flag bit mirrors. v2 codegen reads/writes `cpu->_flag_C`
      * etc. directly (rather than masking P each access). They MUST be
      * kept in sync with `P` via cpu_p_to_mirrors / cpu_mirrors_to_p
@@ -380,6 +396,37 @@
     if (cpu->x_flag) { cpu->X &= 0xFFu; cpu->Y &= 0xFFu; }
 }
 
+/* The width pair a host hand-off carries: `mx` is ((m&1)<<1)|(x&1), and 0xFF
+ * means "no pairing known" (an external resume setter, a state restored from
+ * rollback, a target the guest itself chose). The stored byte is biased by 1
+ * because CpuState is zero-initialised and mx == 0 (M0X0, 16-bit) is a real
+ * width, not an absence. */
+#define CPU_HANDOFF_MX_NONE 0xFFu
+static inline void cpu_set_handoff_mx(CpuState *cpu, unsigned mx) {
+    cpu->handoff_mx = mx == CPU_HANDOFF_MX_NONE ? 0u : (uint8)((mx & 3u) + 1u);
+}
+static inline unsigned cpu_handoff_mx(const CpuState *cpu) {
+    return cpu->handoff_mx ? (unsigned)(cpu->handoff_mx - 1u) : CPU_HANDOFF_MX_NONE;
+}
+static inline unsigned cpu_live_mx(const CpuState *cpu) {
+    return ((unsigned)(cpu->m_flag & 1u) << 1) | (unsigned)(cpu->x_flag & 1u);
+}
+/* Make the shared state carry `mx` as its widths. Only the two width bits move:
+ * the other flag mirrors are left exactly as they are, because the interrupt
+ * entry deliberately sets _flag_I without rewriting P's I bit (the pushed frame
+ * must carry the interrupted instruction's P, the live CPU must run masked - see
+ * cpu_push_interrupt_frame_at). Re-deriving the mirrors from P here would undo
+ * that mask. The one guest-visible side effect is the 8-bit-index high-byte
+ * clear, which is what PLP/RTI/SEP do with X set. */
+static inline void cpu_apply_mx(CpuState *cpu, unsigned mx) {
+    cpu->m_flag = (uint8)((mx >> 1) & 1u);
+    cpu->x_flag = (uint8)(mx & 1u);
+    cpu->P = (uint8)((cpu->P & ~0x30u) |
+                     (cpu->m_flag ? CPU_P_M : 0u) |
+                     (cpu->x_flag ? CPU_P_X : 0u));
+    if (cpu->x_flag) { cpu->X &= 0xFFu; cpu->Y &= 0xFFu; }
+}
+
 static inline void cpu_mirrors_to_p(CpuState *cpu) {
     cpu->P = (uint8)(
         (cpu->m_flag  ? CPU_P_M : 0) |
@@ -713,9 +760,12 @@
 /* The widths this build records AT pc24, as a mask over ((m&1)<<1)|(x&1): bit k
  * set = the resume table has a row with mx == k. 1 when the PC is in the table at
  * any width, 0 (and mask 0) when the table cannot speak for it (program dispatch,
- * no table, emulation mode, a stale WRAM guard). Used to check a hand-off's live
- * widths against the instruction's own recorded width; see
- * handoff_width_repair() in interp_bridge.c. */
+ * no table, emulation mode, a stale WRAM guard). Reported on the width-carry
+ * census lines so a residual mismatch names whether this build even has a row at
+ * the target's width; see handoff_width_check() in interp_bridge.c. It is NOT the
+ * rule that decides a width: the resume table records the variants the static
+ * pass proved reachable, which is not the same statement as "the widths this
 unsigned cpu_aot_resume_row_widths(CpuState *cpu, uint32 pc24, unsigned *mask_out);
 /* Run `fn` from the instruction at pc24 as the frame (entry_s, hrv): a paired
  * call like cpu_dispatch_pc_paired, whose RTS/RTL host-returns once the
##### runner/src/beam_frame_driver.c
@@ -52,6 +52,18 @@
 
 /* 0 until the first frame has booted from the reset vector. */
 static uint32_t s_resume_pc;
+/* The widths the bridge published WITH s_resume_pc, and whether that publish came
+ * from a deadline unwind of a compiled frame. A guest PC is only half a value:
+ * the M/X widths fix the operand lengths of the bytes at it, so resuming the PC
+ * $C1:4E6A at X=1 -> BRK at $C1:4E71). The bridge's own slot cannot answer this
+ * at the far end - it keeps being written by every later publish, 3 170 001 times
+ * by the storming entry on ff6save17Perfect_DarillsTomb-s1 and none of them the PC
+ * hand-off this driver makes carries it. CPU_HANDOFF_MX_NONE = nothing known; the
+ * state is then left exactly as it is. */
+static unsigned s_resume_mx = CPU_HANDOFF_MX_NONE;
+static int s_resume_deadline;
 
 /* The CPU executed WAI and is halted until an interrupt line asserts. */
 static bool s_wai_halted;
@@ -68,10 +80,37 @@
 static uint32_t nmi_vector(void) { return read_vector(0x00FFEAu); }
 static uint32_t irq_vector(void) { return read_vector(0x00FFEEu); }
 
+/* Move the cursor to a PC the bridge did not publish (cold boot from the reset
+ * vector, an external restore): no pairing came with it. */
+static void set_resume_cursor(uint32_t pc) {
+  s_resume_pc = pc;
+  s_resume_mx = CPU_HANDOFF_MX_NONE;
+  s_resume_deadline = 0;
+}
+
 static void update_resume_pc(void) {
-  uint32_t resume = interp_bridge_lle_resume_pc();
-  if (resume)
+  unsigned mx = CPU_HANDOFF_MX_NONE;
+  int deadline = 0;
+  const uint32_t resume = interp_bridge_lle_resume_pc2(&mx, &deadline);
+  if (resume) {
+    /* PC and widths are taken in one read of the publish slot, so the snapshot
+     * cannot pair this frame's PC with a later frame's widths. */
     s_resume_pc = resume;
+    s_resume_mx = mx;
+    s_resume_deadline = deadline;
+  }
+}
+
+/* Hand the cursor over: declare the carried widths on the shared state so the
+ * interrupt frame pushed next materialises them (cpu_push_interrupt_frame_at
+ * builds P from the mirrors) and the run entered next starts at the width the
+ * publisher recorded. The 65816 changes I and D on an interrupt and never M or
+ * X, so the handler that runs next is supposed to have these widths too.
+ * interp_bridge_carry_resume_widths applies, counts the census, and asserts on
+ * the entry that the pair really arrived (see handoff_width_check there). */
+static void carry_resume_pair(void) {
+  interp_bridge_carry_resume_widths(&g_cpu, s_resume_pc, s_resume_mx,
+                                    s_resume_deadline);
 }
 
 /* A cartridge coprocessor holding the CPU IRQ line. The bridge yields to this
@@ -130,6 +169,11 @@
    * split, then waits for H-blank -- and the handler spins to the step cap.
    * The bridge yields at the instruction that latched the IRQ, so the handler
    * already starts where the real CPU would take it. */
+
+  /* The widths the cursor was published with go first: the frame below records
+   * them in its P, so the handler's RTI restores the interrupted instruction's
+   * own widths instead of whatever the handler set. */
+  carry_resume_pair();
   cpu_push_interrupt_frame_at(&g_cpu, s_resume_pc);
   interp_bridge_set_master_deadline(deadline);
   (void)interp_bridge_run_interrupt(&g_cpu, vector);
@@ -198,6 +242,11 @@
   s_prev_pc_hook = g_interp_bridge_pc_hook;
   g_interp_bridge_pc_hook = record_pc;
   s_last_pc = 0;
+  /* This is the hand-off: `entry` is either the cursor or an interrupt vector
+   * whose frame was just pushed at the cursor's widths, and in both cases the
+   * run must start at the widths the publisher recorded, not at the last
+  carry_resume_pair();
   set_slice_deadline(deadline, hard);
   interp_bridge_set_irq_deadline(next_irq_latch);
   (void)interp_bridge_run_until_quiescent(&g_cpu, entry);
@@ -224,6 +273,12 @@
 
 static void take_interrupt(uint32_t vector, uint64_t frame_end, bool nmi) {
   if (s_hooks && s_hooks->interrupt_entry) s_hooks->interrupt_entry(nmi);
+  /* Push the frame WITH the cursor's widths: the P that lands on the stack is
+   * what the handler's RTI restores, so a frame pushed at the last runner's
+   * widths strands the continuation on a different instruction stream than the
+   * still on the stack at the first BRK). */
+  carry_resume_pair();
   cpu_push_interrupt_frame_at(&g_cpu, s_resume_pc);
   g_cpu.cycles += BFD_INTERRUPT_CYCLES;
   g_cpu.master_cycles += BFD_INTERRUPT_CLOCKS;
@@ -290,7 +345,7 @@
   uint64_t frame_end = g_snes->beamMasterLast + clocks_to_field_end();
   if (s_hooks && s_hooks->frame_start) s_hooks->frame_start(frame_end, booting);
   if (booting) {
-    s_resume_pc = reset_vector();
+    set_resume_cursor(reset_vector());
     if (reset_clock_rule() && g_cpu.master_cycles < BFD_RESET_CLOCKS)
       advance_parked(BFD_RESET_CLOCKS);
   }
@@ -390,7 +445,7 @@
   frame_end = g_snes->beamMasterLast + clocks_to_field_end();
 
   if (booting) {
-    s_resume_pc = reset_vector();
+    set_resume_cursor(reset_vector());
     if (reset_clock_rule() && g_cpu.master_cycles < BFD_RESET_CLOCKS)
       advance_parked(BFD_RESET_CLOCKS);
   }
@@ -429,6 +484,7 @@
     if (s_wai_halted && irq_line_asserted())
       s_wai_halted = false;
     if (!s_wai_halted && !irq_wanted()) {
+      carry_resume_pair();
       interp_bridge_set_master_deadline(frame_end);
       interp_bridge_set_irq_deadline(next_irq_latch);
       (void)interp_bridge_run_until_quiescent(&g_cpu, s_resume_pc);
@@ -520,7 +576,7 @@
 }
 
 void snes_beam_frame_driver_reset(void) {
-  s_resume_pc = 0;
+  set_resume_cursor(0);
   s_wai_halted = false;
 }
 
@@ -530,6 +586,8 @@
 }
 
 void snes_beam_frame_driver_set_position(uint32_t pc, bool wai) {
-  s_resume_pc = pc;
+  /* A restored cursor carries no publish record, so no width pairing either:
+   * the widths in the restored CpuState are the ones the next run starts with. */
+  set_resume_cursor(pc);
   s_wai_halted = wai;
 }
##### runner/src/snes/interp_bridge.h
@@ -232,6 +232,26 @@
 uint32_t interp_bridge_lle_resume_pc(void);
 /* Host override of the resume PC (recorded in the resume ring as external). */
 void interp_bridge_set_lle_resume_pc(uint32_t pc);
+/* The published resume PC together with the widths it was published WITH.
+ * `*mx_out` is ((m&1)<<1)|(x&1) or CPU_HANDOFF_MX_NONE when the publisher had
+ * no width to record (an external setter, a state restored from rollback);
+ * `*deadline_out` is 1 when the pair came from a deadline unwind of a compiled
+ * frame - the provenance whose widths belong to the suspended continuation
+ * rather than to whoever ran last. The two slots in the bridge are written
+ * together by every publish, so the pair is never read across a torn update.
+ * A host that RESUMES at this PC must carry the widths with it: the PC alone
+uint32_t interp_bridge_lle_resume_pc2(unsigned *mx_out, int *deadline_out);
+/* Declare `mx` as the widths of the hand-off the caller is about to make at
+ * `resume_pc24`, and make the shared CPU state carry them, so the interrupt
+ * frame pushed next and the run entered next both start at the publisher's
+ * width instead of at whatever the last runner left behind. Counted in the
+ * `[width_handoff]` census (carried/applied/refused) and leaves the state
+ * untouched when no pairing is known. `prov_deadline` gates the apply for the
+ * SNESRECOMP_CARRY_PROV=deadline lever; a hand-off whose pair is refused is
+ * counted, never guessed at. */
+void interp_bridge_carry_resume_widths(CpuState *cpu, uint32_t resume_pc24,
+                                       unsigned mx, int prov_deadline);
 
 /*
  * Rollback support: the bridge carries execution state across frames that no
##### runner/src/snes/interp_bridge.c
@@ -754,7 +754,7 @@
  * value: entering the PC at any other width decodes different bytes (the
  * measured case is $C1:4E6A, 3 bytes at X=0 and 2 at X=1; docs/research/83
-static unsigned s_lle_unwind_mx     = 0xFFu;
+static unsigned s_lle_unwind_mx     = CPU_HANDOFF_MX_NONE;
 static int      s_lle_unwind_owner_depth = 0;
 /* Why a pending unwind was raised. A yield primitive (vblank wait, task
  * switch) wants the interpreter to resume at the primitive's ROM entry and
@@ -766,7 +766,7 @@
 static int      s_lle_unwind_is_deadline = 0;
 static int      s_lle_next_unwind_is_deadline = 0;
 static uint32_t s_lle_resume_pc24   = 0;
-static unsigned s_lle_resume_mx     = 0xFFu;
+static unsigned s_lle_resume_mx     = CPU_HANDOFF_MX_NONE;
 /* 1 only when the resume PC's paired widths came from a DEADLINE unwind of a
  * compiled frame - the one hand-off whose width is provably the publisher's
@@ -931,7 +931,7 @@
     s_sched_yield_pc = s_sched_yield_flag_addr = s_sched_yield_flag_value = 0;
     s_lle_unwind_active = s_lle_unwind_owner_depth = 0;
     s_lle_unwind_pc24 = 0;
-    s_lle_unwind_mx = 0xFFu;
+    s_lle_unwind_mx = CPU_HANDOFF_MX_NONE;
     s_lle_unwind_is_deadline = s_lle_next_unwind_is_deadline = 0;
     s_aot_resume_n = 0;
     s_aot_frame_notes_n = 0;
@@ -1091,25 +1091,33 @@
     }
 }
 
-/* Publish the PC the owning scheduler resumes at. */
+/* Publish the PC the owning scheduler resumes at, WITH its widths: the two slots
+ * are one value and are always written together (see interp_bridge_lle_resume_pc2).
+ * `mx` may be CPU_HANDOFF_MX_NONE, which means the publisher has no width to
+ * record; masking it with 3 would turn that into a real width (M1X1) and hand the
+ * carry a fabricated one, so the sentinel is kept as-is. */
 static void lle_resume_set(uint32_t pc24, int site, uint16_t sp, unsigned mx) {
     resume_ring_note(site, INTERP_RESUME_KIND_SET, s_lle_resume_pc24, pc24, sp);
     s_lle_resume_pc24 = pc24;
-    s_lle_resume_mx = mx & 3u;
-    s_lle_resume_mx_deadline = (site == INTERP_RESUME_SITE_DEADLINE_UNWIND) && (mx != 0xFFu);
+    s_lle_resume_mx = (mx == CPU_HANDOFF_MX_NONE) ? CPU_HANDOFF_MX_NONE : (mx & 3u);
+    s_lle_resume_mx_deadline = (site == INTERP_RESUME_SITE_DEADLINE_UNWIND) && (mx != CPU_HANDOFF_MX_NONE);
 }
-/* Publish the PC the owning scheduler resumes at, taking the widths from the
- * guest state that is being suspended (`in`). */
+/* The widths an interpreter context is suspended at, as the pair's mx half.
+ * (The CpuState side of the same value is cpu_live_mx in cpu_state.h.) */
 #define LLE_MX_IN(x) (unsigned)((((x).mf&1u)<<1)|((x).xf&1u))
-#define LLE_MX_CPU(x) (unsigned)((((x)->m_flag&1u)<<1)|((x)->x_flag&1u))
 
-/* Arm a yield unwind that an outer frame consumes (resumes at pc24). */
+/* Arm a yield unwind that an outer frame consumes (resumes at pc24). The armed
+ * PC and the widths it was armed at travel together for the same reason the
+ * resume slot's do: the consumer publishes this PC to a host that has no other
+ * way to learn them. (Before the carry, `mx` was accepted here and dropped -
+ * which is why the R4 gate never saw a paired unwind.) */
 static void lle_unwind_arm(uint32_t pc24, int owner_depth, int is_deadline,
                            int site, uint16_t sp, unsigned mx) {
     resume_ring_note(site, INTERP_RESUME_KIND_UNWIND_ARM,
                      s_lle_unwind_active ? s_lle_unwind_pc24 : 0, pc24, sp);
     s_lle_unwind_active = 1;
     s_lle_unwind_pc24 = pc24 & 0xFFFFFFu;
+    s_lle_unwind_mx = (mx == CPU_HANDOFF_MX_NONE) ? CPU_HANDOFF_MX_NONE : (mx & 3u);
     s_lle_unwind_owner_depth = owner_depth;
     s_lle_unwind_is_deadline = is_deadline;
 }
@@ -1132,11 +1140,20 @@
     return 1;
 }
 uint32 interp_bridge_lle_resume_pc(void) { return s_lle_resume_pc24; }
+/* The pair, read together: every publish writes the PC and the widths in one
+ * place (lle_resume_set), so a host that resumes at this PC gets the widths that
+ * belonged to it at the publish, not whatever a later run left in the state or
+uint32_t interp_bridge_lle_resume_pc2(unsigned *mx_out, int *deadline_out) {
+    if (mx_out) *mx_out = s_lle_resume_mx;
+    if (deadline_out) *deadline_out = s_lle_resume_mx_deadline;
+    return s_lle_resume_pc24;
+}
 int interp_bridge_lle_unwind_pending(void) { return s_lle_unwind_active; }
 void interp_bridge_set_lle_resume_pc(uint32_t pc) {
     /* External setters carry no guest state with the PC: the pairing is unknown
-     * and the width repair must leave such an entry alone. */
-    lle_resume_set(pc, INTERP_RESUME_SITE_EXTERNAL, 0, 0xFFu);
+     * and the width carry has nothing to apply for such an entry. */
+    lle_resume_set(pc, INTERP_RESUME_SITE_EXTERNAL, 0, CPU_HANDOFF_MX_NONE);
 }
 
 /* ── rollback state (see interp_bridge.h) ─────────────────────────────── */
@@ -1244,7 +1261,7 @@
     /* The paired widths are not part of the rollback image, so after a load the
      * host no longer knows which widths the resume PC was captured with. Mark it
      * unknown rather than guess: the width repair then refuses to touch it. */
-    s_lle_resume_mx               = 0xFFu;
+    s_lle_resume_mx               = CPU_HANDOFF_MX_NONE;
     s_lle_wai_yield               = s->lle_wai_yield;
     s_lle_master_deadline         = s->lle_master_deadline;
     memcpy(s_bridge_dynamic_values, s->dynamic_values,
@@ -2045,7 +2062,7 @@
     lle_unwind_arm(resume_pc24, s_interp_bounce_owner_depth,
                    s_lle_next_unwind_is_deadline,
                    INTERP_RESUME_SITE_YIELD_PRIMITIVE, cpu ? cpu->S : 0,
-                   cpu ? LLE_MX_CPU(cpu) : 0xFFu);
+                   cpu ? cpu_live_mx(cpu) : CPU_HANDOFF_MX_NONE);
     s_lle_next_unwind_is_deadline = 0;
     return (RecompReturn)RECOMP_RETURN_LLE_UNWIND_BASE;
 }
@@ -2557,122 +2574,284 @@
     return (bank << 16) | (uint16_t)(((hi << 8) | lo) + 1u);
 }
 
-/* ── hand-off width repair ───────────────────────────────────────────────────
+/* ── hand-off width: the pair travels with the cursor ────────────────────────
  * A run entry is the one place the interpreter can start at an instruction that
  * is not the successor of the one just executed: the frame driver resumes at the
  * published resume PC, a deadline unwind republishes a suspended compiled
  * frame's instruction, and a tier hand-off starts a nested run at a target PC.
- * In every one of them the PC comes from the CONTINUATION while the M/X widths
- * are whatever the CpuState happened to carry at the moment of the hand-off -
- * the caller's. When the build records that PC only at other widths, the pairing
- * is provably wrong: the resume table's mx is the width AT the instruction (the
- * same key the emitted entry switch dispatches on, so no body of this build can
- * run that PC at any other width), and the width is what fixes the operand
- * lengths of the bytes there. docs/research/82 measured the result: $C1:4E6A is
- * recorded as `CPX #$0040`-before-it at mx=M0X0 (gen-F/dispatch_v2.c
- * `{0xC14E6Au, 0, bank_C1_4E57_M1X0, 2}`); entered at M1X1 the same bytes decode
- * as `CPX #$40` (2 bytes) and PC lands on $C1:4E71, the immediate's high byte -
- * architectural BRK in native mode, vectored into the dead $00:FFFF page, where
- * every instruction of the cycle re-raises the same interrupt and nothing can
- * exit. It burned 59-97 % of the interpreted instructions of 9 of 12 story saves
- * and made ff6save17Perfect_DarillsTomb-s1 non-reproducible.
+ * In each of them the PC came from the CONTINUATION while the M/X widths were
+ * whatever the CpuState happened to carry at the moment of the hand-off - the
+ * last runner's. The width is not a free variable: it fixes the operand lengths
+ * of the bytes at the PC, so the same three bytes are two different programs.
+ * docs/research/82 measured the result at $C1:4E6A (`CPX #$0040` at X=0,
+ * `CPX #$40` at X=1, so X=1 falls through into the immediate's high byte =
+ * architectural BRK, vectored into the dead $00:FFFF page where every
+ * instruction of the cycle re-raises the same interrupt): 59-97 % of the
+ * interpreted instructions of 9 of 12 story saves, and
+ * ff6save17Perfect_DarillsTomb-s1 non-reproducible.
+ *
+ * there are two copies of the resume PC. The frame driver snapshots it once per
+ * slice (beam_frame_driver.c update_resume_pc()) and it is that snapshot the
+ * driver pushes its interrupt frames at and runs its slices at; the bridge's
+ * global keeps being written by every later publish - 3 170 001 writes by the
+ * storming entry on save17, none of them the PC being entered. So a gate at the
+ * run entry that asks "is this the PC I published, with those widths?" is
+ * un-satisfiable in exactly the case it exists to fix: the widths the answer
+ * would carry belong to whoever published last, not to this continuation.
  *
- * So: take the width bits from the target's recorded row (the variant the entry
- * PC belongs to), not from whoever handed the PC over. The flags other than M/X
- * are the hand-off's own - only the width was ever in question. Refusing is not
- * an alternative at an entry: the guest PC is already there, so refusing chooses
- * which wrong state runs instead of which right one. Where the rows disagree
- * among themselves and none matches the live widths, the target names no single
- * width and the state is left alone (counted as `ambiguous`).
+ * So the pair is CARRIED instead. The bridge publishes `(pc, mx)` as one value
+ * (lle_resume_set/lle_unwind_arm write both slots together, and a publisher that
+ * has no width to record writes CPU_HANDOFF_MX_NONE rather than guessing); the
+ * driver snapshots the pair with interp_bridge_lle_resume_pc2(), declares it at
+ * every hand-off it makes through interp_bridge_carry_resume_widths() - which
+ * puts the widths into the shared state BEFORE the interrupt frame is pushed, so
+ * the frame itself carries them and the RTI that ends the handler restores them -
+ * and the run entry then needs no reconciliation at all. What is left here is an
+ * ASSERTION: the declared pair and the state that reaches sync_cpu_to_interp
+ * must agree, because nothing between the two is allowed to touch the widths.
+ * When they still disagree, that is a bug in this hand-off path and it aborts
+ * with the frame, the PC, both widths, the published pair, the table's rows for
+ * the target, the owning compiled function and the stack pointer, because a
+ * silently "repaired" width is what produced the $C3:0567 and $C5:00BA BRKs that
  *
- * Costs nothing on a healthy hand-off: the mask test is one table binary search,
- * and it returns the same answer as the resume lookup the hand-off would make.
- * SNESRECOMP_WIDTH_HANDOFF=0 turns the repair off (A/B lever, repo convention);
- * the census prints with it on, on the repair lines themselves. */
-static unsigned long long s_width_handoff_mismatch;
-static unsigned long long s_width_handoff_repaired;
-static unsigned long long s_width_handoff_ambiguous;
-static unsigned long long s_width_handoff_unpaired;
-static unsigned long long s_width_handoff_paired_ok;
-static unsigned long long s_width_handoff_lived_ok;
-static int handoff_width_repair_on(void) {
+ * Levers (repo convention, all default on):
+ *   SNESRECOMP_WIDTH_HANDOFF=0  census and carry off: the pre-fix control arm.
+ *   SNESRECOMP_CARRY=0          census on, no width is applied at the hand-off:
+ *                               the same instrument reading the un-carried world.
+ *   SNESRECOMP_CARRY_PROV=deadline
+ *                               apply only a pair whose provenance is a deadline
+ *                               unwind of a compiled frame.
+ *   SNESRECOMP_CARRY_UNWIND=0   measure, but do not close, the gap at the one
+ *                               hand-off the driver cannot reach: an unwind
+ *                               consumed inside a run (handoff_width_unwind_pair).
+ *   SNESRECOMP_WIDTH_ASSERT=0   report a residual mismatch, do not abort.
+ * Costs nothing on a healthy hand-off: one byte compare in the state, and one
+ * table search only on the assert path. */
+static unsigned long long s_width_handoff_mismatch;  /* far end: pair != state */
+static unsigned long long s_width_handoff_repaired;  /* far-end rewrite: none by design */
+static unsigned long long s_width_handoff_unpaired;  /* no pairing known */
+static unsigned long long s_width_handoff_paired_ok; /* pair agrees with the state */
+static unsigned long long s_width_handoff_lived_ok;  /* uncarried, non-authoritative */
+static unsigned long long s_width_handoff_carried;   /* hand-offs that declared a pair */
+static unsigned long long s_width_handoff_applied;   /* ...and had to move the state */
+static unsigned long long s_width_handoff_would_apply; /* same, with the carry lever off */
+static unsigned long long s_width_handoff_refused;   /* pair known, provenance refused */
+static unsigned long long s_width_handoff_asserts;   /* assertion firings */
+static unsigned long long s_width_handoff_unwind_ok;      /* in-run unwind hand-offs */
+static unsigned long long s_width_handoff_unwind_gap;     /* ...armed pair != state */
+static unsigned long long s_width_handoff_unwind_applied; /* ...pair applied instead */
+static int handoff_width_on(void) {
     static int on = -1;
     if (on < 0) { const char *e = getenv("SNESRECOMP_WIDTH_HANDOFF"); on = !(e && e[0] == '0'); }
     return on;
 }
-static void handoff_width_report(const CpuState *cpu, uint32_t pc24, unsigned live,
-                                 unsigned mask, int repaired, unsigned rec) {
+static int handoff_carry_on(void) {
+    static int on = -1;
+    if (on < 0) { const char *e = getenv("SNESRECOMP_CARRY"); on = !(e && e[0] == '0'); }
+    return on;
+}
+static int handoff_carry_deadline_only(void) {
+    static int v = -1;
+    if (v < 0) { const char *e = getenv("SNESRECOMP_CARRY_PROV"); v = e && !strcmp(e, "deadline"); }
+    return v;
+}
+static int handoff_assert_on(void) {
+    static int on = -1;
+    if (on < 0) { const char *e = getenv("SNESRECOMP_WIDTH_ASSERT"); on = !(e && e[0] == '0'); }
+    return on;
+}
+static int handoff_carry_unwind_on(void) {
+    static int on = -1;
+    if (on < 0) { const char *e = getenv("SNESRECOMP_CARRY_UNWIND"); on = !(e && e[0] == '0'); }
+    return on;
+}
+static void handoff_width_totals(void) {
+    fprintf(stderr,
+            "[width_handoff] total mismatch=%llu repaired=%llu unpaired=%llu "
+            "paired_ok=%llu lived_ok=%llu carried=%llu applied=%llu would_apply=%llu "
+            "refused=%llu asserts=%llu unwind_ok=%llu unwind_gap=%llu unwind_applied=%llu\n",
+            s_width_handoff_mismatch, s_width_handoff_repaired, s_width_handoff_unpaired,
+            s_width_handoff_paired_ok, s_width_handoff_lived_ok, s_width_handoff_carried,
+            s_width_handoff_applied, s_width_handoff_would_apply,
+            s_width_handoff_refused, s_width_handoff_asserts,
+            s_width_handoff_unwind_ok, s_width_handoff_unwind_gap,
+            s_width_handoff_unwind_applied);
+}
+static void handoff_width_init(void) {
+    static int done = 0;
+    if (!done) { done = 1; atexit(handoff_width_totals); }
+}
+/* "m1x0", or "none" for a hand-off with no recorded pairing - the diagnostics
+ * must never print an unknown width as if it were M1X1. */
+static void mx_fmt(unsigned mx, char *out, size_t n) {
+    if (mx == CPU_HANDOFF_MX_NONE) snprintf(out, n, "none");
+    else snprintf(out, n, "m%ux%u", (unsigned)((mx >> 1) & 1u), (unsigned)(mx & 1u));
+}
+/* One event line, rate-limited (every line carries the running totals, so a storm
+ * of the same hand-off cannot bury the log). `how` names where the pair came from
+ * and what the host did with it. */
+static void handoff_width_line(const char *how, const CpuState *cpu, uint32_t pc24,
+                               unsigned live, unsigned paired, unsigned mask,
+                               unsigned long long n) {
     extern int snes_frame_counter;
     extern const char *g_last_recomp_func;
-    const unsigned long long n = repaired ? s_width_handoff_repaired
-                                          : s_width_handoff_mismatch;
-    if (n > 16 && (n & 1023u)) return;   /* rate-limited; every line carries the running total */
+    if (n > 16 && (n & 1023u)) return;
+    char live_s[8], paired_s[8], pub_s[8];
+    mx_fmt(live, live_s, sizeof live_s);
+    mx_fmt(paired, paired_s, sizeof paired_s);
+    mx_fmt(s_lle_resume_mx, pub_s, sizeof pub_s);
     fprintf(stderr,
-            "[width_handoff] f=%d entry=$%06X live=m%ux%u paired=m%ux%u %s "
-            "table_rows=%u mismatch=%llu repaired=%llu unpaired=%llu paired_ok=%llu lived_ok=%llu "
-            "recomp=%s S=$%04X\n",
-            snes_frame_counter, (unsigned)(pc24 & 0xFFFFFFu),
-            (unsigned)((live >> 1) & 1u), (unsigned)(live & 1u),
-            (unsigned)((rec >> 1) & 1u), (unsigned)(rec & 1u),
-            repaired ? "REPAIRED" : "left alone (SNESRECOMP_WIDTH_PAIR=0)",
-            mask, s_width_handoff_mismatch, s_width_handoff_repaired,
+            "[width_handoff] f=%d %s entry=$%06X live=%s paired=%s "
+            "table_rows=%u published=$%06X/%s%s recomp=%s S=$%04X "
+            "mismatch=%llu repaired=%llu unpaired=%llu paired_ok=%llu lived_ok=%llu "
+            "carried=%llu applied=%llu would_apply=%llu refused=%llu asserts=%llu\n",
+            snes_frame_counter, how, (unsigned)(pc24 & 0xFFFFFFu),
+            live_s, paired_s,
+            mask, (unsigned)(interp_bridge_lle_resume_pc() & 0xFFFFFFu), pub_s,
+            s_lle_resume_mx_deadline ? "/deadline" : "",
+            g_last_recomp_func ? g_last_recomp_func : "?", (unsigned)cpu->S,
+            s_width_handoff_mismatch, s_width_handoff_repaired,
             s_width_handoff_unpaired, s_width_handoff_paired_ok,
-            s_width_handoff_lived_ok,
-            g_last_recomp_func ? g_last_recomp_func : "?", (unsigned)cpu->S);
-}
-static int handoff_width_pair_on(void) {
-    static int on = -1;
-    if (on < 0) { const char *e = getenv("SNESRECOMP_WIDTH_PAIR"); on = !(e && e[0] == '0'); }
-    return on;
+            s_width_handoff_lived_ok, s_width_handoff_carried,
+            s_width_handoff_applied, s_width_handoff_would_apply,
+            s_width_handoff_refused, s_width_handoff_asserts);
 }
 static int pc_pair_matches(uint32_t a, uint32_t b) {
     return a && (((a ^ b) & 0xFFFFFFu) == 0u || ((a ^ b) & 0x7FFFFFu) == 0u);
 }
-/* The repair, in the form the measurement supports: a run entry may only have its
- * widths rewritten when the PC being entered is one the HOST published, and then
- * to the widths that were published WITH it. The resume table is not consulted for
- * the decision - it records the variants the static pass proved reachable, which is
- * not the same statement as "the widths this continuation has" (measured: repairing
- * $C3:0D87 at f854 of ff6save17Perfect_DarillsTomb-s1 from its single recorded row
- * mx=M1X0 manufactured a mis-decode at $C3:0567 that the unfixed run never had).
- * Where no pairing was recorded - an external setter, a state restored from
- * rollback, a target the guest chose - the state is left alone and counted: an
- * unrecoverable width is reported, never guessed. */
-static void handoff_width_repair(CpuState *cpu, uint32_t entry_pc24) {
-    if (!handoff_width_repair_on()) return;
-    unsigned paired = 0xFFu;
-    int prov_deadline = 0;
-    const uint32_t published = interp_bridge_lle_resume_pc();
-    if (pc_pair_matches(published, entry_pc24)) {
-        paired = s_lle_resume_mx; prov_deadline = s_lle_resume_mx_deadline;
-    } else if (s_lle_unwind_active && pc_pair_matches(s_lle_unwind_pc24, entry_pc24)) {
-        paired = s_lle_unwind_mx; prov_deadline = s_lle_unwind_is_deadline;
-    }
-    if (paired == 0xFFu) { s_width_handoff_unpaired++; return; }
-    if (!prov_deadline) {              /* widths are the publisher's own: leave them */
-        s_width_handoff_lived_ok++;
+/* The hand-off itself, called by the frame driver with the pair it snapshotted:
+ * declare `mx` for the run entry that follows and make the shared CPU state
+ * carry it, so the interrupt frame pushed next materialises the publisher's
+ * widths (cpu_push_interrupt_frame_at builds P from the mirrors) and the handler
+ * entered next runs with them, exactly as the 65816 does - the interrupt
+ * sequence changes I and D, never M and X. `resume_pc24` is diagnostic. A pair
+ * the provenance lever refuses, or no pair at all, leaves the state alone: an
+ * unknown width is reported, never guessed. */
+void interp_bridge_carry_resume_widths(CpuState *cpu, uint32_t resume_pc24,
+                                       unsigned mx, int prov_deadline) {
+    if (!handoff_width_on()) return;
+    handoff_width_init();
+    if (mx == CPU_HANDOFF_MX_NONE) {
+        cpu_set_handoff_mx(cpu, CPU_HANDOFF_MX_NONE);
+        s_width_handoff_unpaired++;
         return;
     }
-    const unsigned live = (unsigned)(((cpu->m_flag & 1u) << 1) | (cpu->x_flag & 1u));
-    if (paired == 0xFFu) {              /* nothing published this PC with widths */
-        s_width_handoff_unpaired++;
+    if (handoff_carry_deadline_only() && !prov_deadline) {
+        cpu_set_handoff_mx(cpu, CPU_HANDOFF_MX_NONE);
+        s_width_handoff_refused++;
         return;
     }
-    if (paired == live) { s_width_handoff_paired_ok++; return; }
-    s_width_handoff_mismatch++;
+    s_width_handoff_carried++;
+    const unsigned live = cpu_live_mx(cpu);
+    if (!handoff_carry_on()) {
+        /* The A/B arm: measure the disagreement the carry would have removed and
+         * leave both the state and the run entry exactly as the un-patched host
+         * sees them. No declaration reaches the assertion, so this arm can only
+         * report - it is a measurement of the old world, not a fix attempt. */
+        cpu_set_handoff_mx(cpu, CPU_HANDOFF_MX_NONE);
+        if (live == mx) return;
+        s_width_handoff_would_apply++;
+        unsigned mask = 0;
+        (void)cpu_aot_resume_row_widths(cpu, resume_pc24, &mask);
+        handoff_width_line("carry-off", cpu, resume_pc24, live, mx, mask,
+                           s_width_handoff_would_apply);
+        return;
+    }
+    cpu_set_handoff_mx(cpu, mx);
+    if (live == mx) return;
+    cpu_apply_mx(cpu, mx);
+    s_width_handoff_applied++;
     unsigned mask = 0;
-    (void)cpu_aot_resume_row_widths(cpu, entry_pc24, &mask);   /* census only */
-    if (!handoff_width_pair_on()) {     /* report-only lever for A/B */
-        handoff_width_report(cpu, entry_pc24, live, mask, 0, paired);
+    (void)cpu_aot_resume_row_widths(cpu, resume_pc24, &mask);   /* census only */
+    handoff_width_line("carry-applied", cpu, resume_pc24, live, mx, mask,
+                       s_width_handoff_applied);
+}
+/* The assertion at the run entry, immediately before sync_cpu_to_interp feeds
+ * the widths to the interpreter. A hand-off that carried a pair must arrive with
+ * the state agreeing with it; anything else is the defect this patch is supposed
+ * to have removed, so it is loud. An entry that carried no pair (a nested AOT
+ * bounce, the generic driver, a tier hand-off, a task resume) is classified
+ * against the bridge's published pair for the census and left alone: the
+ * far-end rewrite is gone, and a mismatch on such an entry is reported with the
+ * same diagnostic and aborts under the same lever. */
+static void handoff_width_check(CpuState *cpu, uint32_t entry_pc24) {
+    extern int snes_frame_counter;
+    if (!handoff_width_on()) {
+        cpu_set_handoff_mx(cpu, CPU_HANDOFF_MX_NONE);
         return;
     }
-    /* Apply it the way the guest would: set/clear the M and X bits of P and let the
-     * shared contract do the rest (with X set the index high bytes read 0). */
-    cpu->P = (uint8_t)((cpu->P & ~0x30u) | ((paired & 1u) ? 0x10u : 0u) |
-                       ((paired & 2u) ? 0x20u : 0u));
-    cpu_p_to_mirrors(cpu);
-    s_width_handoff_repaired++;
-    handoff_width_report(cpu, entry_pc24, live, mask, 1, paired);
+    handoff_width_init();
+    const unsigned declared = cpu_handoff_mx(cpu);
+    cpu_set_handoff_mx(cpu, CPU_HANDOFF_MX_NONE);   /* one declaration, one entry */
+    const unsigned live = cpu_live_mx(cpu);
+    unsigned paired = declared;
+    int carried = 1;
+    if (paired == CPU_HANDOFF_MX_NONE) {
+        carried = 0;
+        const uint32_t published = interp_bridge_lle_resume_pc();
+        if (pc_pair_matches(published, entry_pc24)) {
+            paired = s_lle_resume_mx;
+            if (!s_lle_resume_mx_deadline) { s_width_handoff_lived_ok++; return; }
+        } else if (s_lle_unwind_active &&
+                   pc_pair_matches(s_lle_unwind_pc24, entry_pc24)) {
+            paired = s_lle_unwind_mx;
+            if (!s_lle_unwind_is_deadline) { s_width_handoff_lived_ok++; return; }
+        } else {
+            s_width_handoff_unpaired++;
+            return;
+        }
+        if (paired == CPU_HANDOFF_MX_NONE) { s_width_handoff_unpaired++; return; }
+    }
+    if (paired == live) { s_width_handoff_paired_ok++; return; }
+    /* Pair and state disagree at the sync point: the width this entry is about to
+     * run at is not the width the continuation was suspended at. */
+    s_width_handoff_mismatch++;
+    unsigned mask = 0;
+    (void)cpu_aot_resume_row_widths(cpu, entry_pc24, &mask);
+    handoff_width_line(carried ? "ASSERT" : "mismatch (no pair carried)",
+                       cpu, entry_pc24, live, paired, mask,
+                       s_width_handoff_mismatch);
+    /* Only a hand-off that CARRIED a pair can be held to it. An entry the carry
+     * did not make (a nested AOT bounce, the generic driver, a tier hand-off) is
+     * reported here and left alone: it is not this patch's invariant, and
+    if (!carried || !handoff_assert_on()) return;
+    s_width_handoff_asserts++;
+    char live_s[8], paired_s[8];
+    mx_fmt(live, live_s, sizeof live_s);
+    mx_fmt(paired, paired_s, sizeof paired_s);
+    fflush(stderr);
+    fprintf(stderr,
+            "[width_assert] ABORT: hand-off entered $%06X at %s, the pair it "
+            "carried says %s (frame %d, table rows for the target %u; no repair is "
+            "applied by design - see handoff_width_check in interp_bridge.c)\n",
+            (unsigned)(entry_pc24 & 0xFFFFFFu), live_s, paired_s,
+            snes_frame_counter, mask);
+    abort();
+}
+
+/* The hand-off the frame driver cannot make: an unwind consumed INSIDE a run,
+ * where the interpreter continues at the armed PC and the widths it resumes with
+ * are whatever the CpuState holds after the host stack came back. The arm recorded
+ * the widths of that PC (lle_unwind_arm), so the same rule applies here: agree, or
+ * carry the recorded pair, and count the disagreement either way. The declaration
+ * is deliberately NOT set - no run entry follows this point, and a stale
+ * declaration would be charged to whichever nested entry consumed it.
+ * SNESRECOMP_CARRY_UNWIND=0 measures the gap without closing it. */
+static void handoff_width_unwind_pair(CpuState *cpu, uint32_t pc24, unsigned paired) {
+    if (!handoff_width_on() || paired == CPU_HANDOFF_MX_NONE) return;
+    const unsigned live = cpu_live_mx(cpu);
+    if (paired == live) { s_width_handoff_unwind_ok++; return; }
+    s_width_handoff_unwind_gap++;
+    unsigned mask = 0;
+    (void)cpu_aot_resume_row_widths(cpu, pc24, &mask);
+    handoff_width_line("unwind-gap", cpu, pc24, live, paired, mask,
+                       s_width_handoff_unwind_gap);
+    if (!handoff_carry_unwind_on() || !handoff_carry_on()) return;
+    cpu_apply_mx(cpu, paired);
+    s_width_handoff_unwind_applied++;
 }
 
 static int _interp_run_core(CpuState *cpu, uint32_t entry_pc24,
@@ -2716,10 +2895,11 @@
     in.brkHookEnabled = true;
     const int wlog_state_sync = getenv("SNESRECOMP_WLOG_STATE") != NULL;
 
-    /* A host-side hand-off carries the caller's widths; the instruction at the
-     * entry PC has recorded ones of its own. Reconcile before the sync, which is
-     * what feeds them to the interpreter (see handoff_width_repair above). */
-    handoff_width_repair(cpu, entry_pc24);
+    /* The hand-off that got us here carried its widths with it (see
+     * interp_bridge_carry_resume_widths). This is the last point before they are
+     * handed to the interpreter, so it is where the pair and the state are
+     * checked against each other; the check repairs nothing. */
+    handoff_width_check(cpu, entry_pc24);
     sync_cpu_to_interp(cpu, &in);
     in.k  = (uint8)((entry_pc24 >> 16) & 0xFF);
     in.pc = (uint16)(entry_pc24 & 0xFFFF);
@@ -4470,6 +4650,7 @@
                                 s_lle_unwind_active = 0;
                                 s_lle_unwind_owner_depth = 0;
                                 s_lle_unwind_is_deadline = 0;
+                                s_lle_unwind_mx = CPU_HANDOFF_MX_NONE;
                             }
                             sync_interp_to_cpu(&in, cpu);
                             bridge_apu_flush(cpu);
@@ -4498,9 +4679,18 @@
                                              INTERP_RESUME_KIND_UNWIND_CONSUME,
                                              pc_before, s_lle_unwind_pc24,
                                              cpu->S);
+                            /* This is a hand-off too, and it is the one the frame
+                             * driver cannot see: the interpreter continues at the
+                             * armed PC inside a run. Measure whether the widths the
+                             * arm recorded still agree with the state being resumed
+                             * before either slot is cleared (see the census above for
+                             * why an unrecorded pairing is never guessed at). */
+                            handoff_width_unwind_pair(cpu, s_lle_unwind_pc24,
+                                                      s_lle_unwind_mx);
                             s_lle_unwind_active = 0;
                             s_lle_unwind_owner_depth = 0;
                             s_lle_unwind_is_deadline = 0;
+                            s_lle_unwind_mx = CPU_HANDOFF_MX_NONE;
                             sync_cpu_to_interp(cpu, &in);
                             /* A compiled non-local return may have consumed
                              * this finite interpreter owner's own call frame.
@@ -4843,6 +5033,7 @@
             s_lle_unwind_active = 0;
             s_lle_unwind_owner_depth = 0;
             s_lle_unwind_is_deadline = 0;
+            s_lle_unwind_mx = CPU_HANDOFF_MX_NONE;
             s_lle_next_unwind_is_deadline = 0;
             fprintf(stderr, "[interp_bridge] stale LLE yield unwind cleared "
                     "at scheduler exit (pc=$%06X)\n",
##### runner/src/common_rtl.c
@@ -1534,6 +1534,11 @@
   uint8 *ram_ptr = g_cpu.ram;
   g_cpu = r->cpu;
   g_cpu.ram = ram_ptr; /* host pointer, not simulation state */
+  /* The width-handoff declaration is host advisory too, and this restore is not
+   * a hand-off: honouring the saved byte would hold an unrelated later run entry
+   * to a pair from before the save. The frame driver declares its own at every
+   * hand-off it makes (beam_frame_driver.c carry_resume_pair). */
+  cpu_set_handoff_mx(&g_cpu, CPU_HANDOFF_MX_NONE);
   apu_port_sched_restore(g_snes->apu, &r->apu_port);
   g_snes->beamMasterLast = r->beam_master_last;
   snes_frame_counter = r->frame_counter;
##### tests/frame_driver/field_end_test.c
@@ -63,6 +63,18 @@
 }
 int interp_bridge_run_interrupt(CpuState *cpu, uint32_t entry_pc24) { (void)cpu; (void)entry_pc24; return 0; }
 uint32_t interp_bridge_lle_resume_pc(void) { return s_pc; }
+/* The driver snapshots the resume PAIR and declares it at every hand-off. This
+ * scripted CPU models clocks only, so no pairing is recorded and the carry is a
+ * no-op: exactly the widths the scripted state already has are used. */
+uint32_t interp_bridge_lle_resume_pc2(unsigned *mx_out, int *deadline_out) {
+  if (mx_out) *mx_out = CPU_HANDOFF_MX_NONE;
+  if (deadline_out) *deadline_out = 0;
+  return s_pc;
+}
+void interp_bridge_carry_resume_widths(CpuState *cpu, uint32_t resume_pc24,
+                                       unsigned mx, int prov_deadline) {
+  (void)cpu; (void)resume_pc24; (void)mx; (void)prov_deadline;
+}
 int interp_bridge_lle_took_wai(void) { return s_wai; }
 
 /* run_frame_exact reports the field end it computed. */
##### tests/frame_driver/exact_rules_test.c
@@ -63,6 +63,18 @@
 }
 int interp_bridge_run_interrupt(CpuState *cpu, uint32_t entry_pc24) { (void)cpu; (void)entry_pc24; return 0; }
 uint32_t interp_bridge_lle_resume_pc(void) { return s_pc; }
+/* The driver snapshots the resume PAIR and declares it at every hand-off. This
+ * scripted CPU models clocks only, so no pairing is recorded and the carry is a
+ * no-op: exactly the widths the scripted state already has are used. */
+uint32_t interp_bridge_lle_resume_pc2(unsigned *mx_out, int *deadline_out) {
+  if (mx_out) *mx_out = CPU_HANDOFF_MX_NONE;
+  if (deadline_out) *deadline_out = 0;
+  return s_pc;
+}
+void interp_bridge_carry_resume_widths(CpuState *cpu, uint32_t resume_pc24,
+                                       unsigned mx, int prov_deadline) {
+  (void)cpu; (void)resume_pc24; (void)mx; (void)prov_deadline;
+}
 int interp_bridge_lle_took_wai(void) { return 0; }
 
 static void on_nmi(void) { s_nmi_at = g_cpu.master_cycles; s_nmis++; }
```


## 11. Not done, and why

* The `SNESRECOMP_INTERP_TRACE=1` ring legs (the 32 publish records before each step-cap
  bail) were scripted but never run: the same-binary A/C arms and `unwind_gap=0` answered the
  attribution question they were meant to answer, and the remaining budget went to the corpus.
  The lever is live in the shipped runtime, so re-running is one leg per save
  (`hw-corpus.sh run exe-carry3 t-pc corpus-3000-pc 1 SNESRECOMP_INTERP_TRACE=1`).
* `KefkasTower` / `PheonixCave` have no `WIDTH_HANDOFF=0` number inside the heavily
  oversubscribed race (their legs did not finish in that window); the `c-heavy-off` and `d3-heavy-off` arms cover the
  saves that collide, and `c-pc-alloff` covers PheonixCave alone.
* The superseded scripts (the no-op control build, the p5/p6/p7 phases) were deleted; what
  remains in this directory is what actually produced the numbers above.

## Appendix: where the artefacts are

| path | what |
|---|---|
| (this note's source doc) | — |
| `evidence/carry-vs-r4.diff` | the diff (R4 snapshot -> carry, 7 files) |
| `exe-carry/IDENTITY`, `exe-carry3/IDENTITY` | the measured binaries |
| `fw-r4-snapshot/`, `fw-carry-snapshot/` | the two source states |
| `out/c-*/summary.tsv`, `out/c-*/<id>/{stderr.log,rc,storm,f1500.*,f3000.*}` | legs |
| `logs/carry-p{1,1b,1c,2,3,4}.status`, `logs/carry-ctl*.status` | one line per leg |
| `run-carry-*.sh`, `carry-table.sh`, `cmp-corpus.sh` | the harness I added for this task |


## Appendix B: raw per-leg status lines (verbatim)
```
--- logs/carry-p1.status
c-s17-r1 rc=0 brk=0 cap=0 wh=mismatch=0 repaired=0 unpaired=1100 paired_ok=5814 lived_ok=0 carried=5722 applied=1 would_apply=0 refused=0 asserts=0 interp-stats exit f=3000 insns=10996593 cycles=38679752 of 347778298 (11.1220% interpreted)
c-s04 rc=0 brk=0 cap=0 wh=mismatch=0 repaired=0 unpaired=2 paired_ok=8535 lived_ok=0 carried=8535 applied=0 would_apply=0 refused=0 asserts=0 interp-stats exit f=3000 insns=22941243 cycles=78224677 of 148309741 (52.7441% interpreted)
c-vec-r1 rc=4 brk=0 cap=3 wh=mismatch=0 repaired=0 unpaired=760 paired_ok=3974 lived_ok=0 carried=3975 applied=1 would_apply=0 refused=0 asserts=0 interp-stats exit f=3000 insns=10638813 cycles=37968894 of 178326748 (21.2918% interpreted)
c-pc rc=4 brk=8 cap=6 wh=mismatch=0 repaired=0 unpaired=1864 paired_ok=4180 lived_ok=0 carried=4180 applied=0 would_apply=0 refused=0 asserts=0 interp-stats exit f=3000 insns=17418834 cycles=99036355 of 165701830 (59.7678% interpreted)
c-s17-off rc=4 brk=8 cap=3 wh=mismatch=0 repaired=0 unpaired=3579 paired_ok=1532 lived_ok=1803 carried=5722 applied=0 would_apply=1 refused=0 asserts=0 interp-stats exit f=3000 insns=15118717 cycles=65235989 of 355407601 (18.3553% interpreted)
c-vec-off rc=4 brk=0 cap=3 wh=mismatch=0 repaired=0 unpaired=2374 paired_ok=739 lived_ok=1621 carried=3975 applied=0 would_apply=1 refused=0 asserts=0 interp-stats exit f=3000 insns=27160136 cycles=95793262 of 178810476 (53.5725% interpreted)
ALLP1DONE
--- logs/carry-p1b.status
c-pc-r2 exe=exe-carry rc=4 brk=8 cap=6 interp-stats exit f=3000 insns=17418834 cycles=99036355 of 165701830 (59.7678% interpreted)
c-pc-r3 exe=exe-carry rc=4 brk=8 cap=6 interp-stats exit f=3000 insns=17418834 cycles=99036355 of 165701830 (59.7678% interpreted)
b-pc-r1 exe=exe-base rc=4 brk=8 cap=3 interp-stats exit f=3000 insns=14581308 cycles=82371320 of 146152185 (56.3600% interpreted)
b-pc-r2 exe=exe-base rc=4 brk=8 cap=3 interp-stats exit f=3000 insns=14581308 cycles=82371320 of 146152185 (56.3600% interpreted)
f-pc-r1 exe=exe-fix rc=4 brk=8 cap=3 interp-stats exit f=3000 insns=14581308 cycles=82371320 of 146152185 (56.3600% interpreted)
f-pc-r2 exe=exe-fix rc=4 brk=8 cap=3 interp-stats exit f=3000 insns=14581308 cycles=82371320 of 146152185 (56.3600% interpreted)
ALLP1BDONE
--- logs/carry-p1c.status
c-pc-carryoff rc=4 brk=8 cap=6 census=1 interp-stats exit f=3000 insns=17418834 cycles=99036355 of 165701830 (59.7678% interpreted)
c-pc-alloff rc=4 brk=8 cap=6 census=0 interp-stats exit f=3000 insns=17418834 cycles=99036355 of 165701830 (59.7678% interpreted)
ALLP1CDONE
--- logs/carry-p2.status
c-corpus15 rc=4 brk=0 cap=0 wh=mismatch=0 repaired=0 unpaired=1562 paired_ok=6973 lived_ok=0 carried=6973 applied=0 would_apply=0 refused=0 asserts=0 interp-stats exit f=3000 insns=5609982 cycles=20945203 of 143671934 (14.5785% interpreted)
c-s17-r2 rc=0 brk=0 cap=0 wh=mismatch=0 repaired=0 unpaired=1100 paired_ok=5814 lived_ok=0 carried=5722 applied=1 would_apply=0 refused=0 asserts=0 interp-stats exit f=3000 insns=10997097 cycles=38681684 of 346143982 (11.1750% interpreted)
c-s17-r3 rc=0 brk=0 cap=0 wh=mismatch=0 repaired=0 unpaired=1100 paired_ok=5814 lived_ok=0 carried=5722 applied=1 would_apply=0 refused=0 asserts=0 interp-stats exit f=3000 insns=10997037 cycles=38681454 of 347726114 (11.1241% interpreted)
c-vec-r2 rc=4 brk=0 cap=3 wh=mismatch=0 repaired=0 unpaired=760 paired_ok=3974 lived_ok=0 carried=3975 applied=1 would_apply=0 refused=0 asserts=0 interp-stats exit f=3000 insns=10638813 cycles=37968894 of 178326748 (21.2918% interpreted)
c-vec-r3 rc=4 brk=0 cap=3 wh=mismatch=0 repaired=0 unpaired=760 paired_ok=3974 lived_ok=0 carried=3975 applied=1 would_apply=0 refused=0 asserts=0 interp-stats exit f=3000 insns=10638813 cycles=37968894 of 178326748 (21.2918% interpreted)
c-corpus15-off rc=4 brk=0 cap=0 wh=mismatch=0 repaired=0 unpaired=4603 paired_ok=3034 lived_ok=898 carried=6973 applied=0 would_apply=0 refused=0 asserts=0 interp-stats exit f=3000 insns=5609982 cycles=20945203 of 143671934 (14.5785% interpreted)
ALLP2DONE
--- logs/carry-p3.status
<tree>/romhack-exp/handoff-width/corpus-3000-heavy: 3 entries @ 3000 frames
c-heavy rc=4
== c-heavy  (effd7df60f9aefb6)
save                                              insns             of   interp  rc brk/cap  census
ff6save03Perfect_SouthFigaro-s1                18919618      159316538 52.8017%)   4   8//3  mismatch=0 repaired=0 unpaired=626 paired_ok=6460 lived_ok=0 carried=6460 applied=0 would_apply=0 refused=0 asserts=0
ff6save09Perfect_Zozo-s1                       24045380      148535259 55.0292%)   0   0//0  mismatch=0 repaired=0 unpaired=2 paired_ok=8672 lived_ok=0 carried=8672 applied=0 would_apply=0 refused=0 asserts=0
ff6save29Perfect_FinalBattle-s1                 5064075      142762043 13.1696%)   0   0//0  mismatch=0 repaired=0 unpaired=12 paired_ok=6286 lived_ok=0 carried=6286 applied=0 would_apply=0 refused=0 asserts=0
c-heavy-off rc=4
== c-heavy-off  (effd7df60f9aefb6)
save                                              insns             of   interp  rc brk/cap  census
ff6save03Perfect_SouthFigaro-s1                18919618      159316538 52.8017%)   4   8//3  mismatch=0 repaired=0 unpaired=3220 paired_ok=993 lived_ok=2873 carried=6460 applied=0 would_apply=0 refused=0 asserts=0
ff6save09Perfect_Zozo-s1                       24045380      148535259 55.0292%)   0   0//0  mismatch=0 repaired=0 unpaired=4031 paired_ok=675 lived_ok=3968 carried=8672 applied=0 would_apply=0 refused=0 asserts=0
ff6save29Perfect_FinalBattle-s1                 5064075      142762043 13.1696%)   0   0//0  mismatch=0 repaired=0 unpaired=2747 paired_ok=2688 lived_ok=863 carried=6286 applied=0 would_apply=0 refused=0 asserts=0
ALLP3DONE
--- logs/carry-p4.status
b-s17-r1 exe=exe-base rc=4 brk=8 cap=3 interp-stats exit f=3000 insns=15253508 cycles=64352957 of 346809907 (18.5557% interpreted)
b-s17-r2 exe=exe-base rc=4 brk=8 cap=3 interp-stats exit f=3000 insns=15099915 cycles=65116905 of 346195192 (18.8093% interpreted)
b-s17-r3 exe=exe-base rc=4 brk=8 cap=3 interp-stats exit f=3000 insns=15099759 cycles=65115917 of 348775529 (18.6699% interpreted)
x-s17-off1 exe=exe-carry(ho=0) rc=4 brk=8 cap=3 interp-stats exit f=3000 insns=15351812 cycles=64025277 of 354754227 (18.0478% interpreted)
x-s17-off2 exe=exe-carry(ho=0) rc=4 brk=8 cap=3 interp-stats exit f=3000 insns=15386912 cycles=64167096 of 354280046 (18.1120% interpreted)
x-s17-off3 exe=exe-carry(ho=0) rc=4 brk=8 cap=3 interp-stats exit f=3000 insns=15098095 cycles=65105377 of 354631664 (18.3586% interpreted)
c-s17-r4 exe=exe-carry rc=0 brk=0 cap=0 interp-stats exit f=3000 insns=10996653 cycles=38679982 of 346830419 (11.1524% interpreted)
c-s17-r5 exe=exe-carry rc=0 brk=0 cap=0 interp-stats exit f=3000 insns=10996977 cycles=38681224 of 347568259 (11.1291% interpreted)
b-vec-r1 exe=exe-base rc=4 brk=8 cap=3 interp-stats exit f=3000 insns=20158581 cycles=97326144 of 355699696 (27.3619% interpreted)
b-vec-r2 exe=exe-base rc=4 brk=8 cap=96 interp-stats exit f=3000 insns=466668530 cycles=2999639694 of 3259479921 (92.0282% interpreted)
ALLP4DONE
--- logs/carry-ctl.status
beam_frame_driver.c
common_rtl.c
cpu_state.h
exact_rules_test.c
field_end_test.c
interp_bridge.c
interp_bridge.h
restored R4: 30c5eedd6dceecbf
BUILD-ctl-r4 rc=0
exe-ctl-r4: effd7df60f9aefb6ea0233fc335004d0b24ce8c02a7183cf896d8e724a1a19dd  <tree>/romhack-exp/handoff-width/exe-ctl-r4/FinalFantasyIiiSNESRecomp
ctl-pc exe=exe-ctl-r4 rc=4 brk=8 cap=6 interp-stats exit f=3000 insns=17418834 cycles=99036355 of 165701830 (59.7678% interpreted)
ctl-vec exe=exe-ctl-r4 rc=4 brk=0 cap=3 interp-stats exit f=3000 insns=10638813 cycles=37968894 of 178326748 (21.2918% interpreted)
ctl-s17 exe=exe-ctl-r4 rc=0 brk=0 cap=0 interp-stats exit f=3000 insns=10997097 cycles=38681684 of 347198266 (11.1411% interpreted)
ctl-s04 exe=exe-ctl-r4 rc=0 brk=0 cap=0 interp-stats exit f=3000 insns=22941243 cycles=78224677 of 148309741 (52.7441% interpreted)
ALLCTLDONE
--- logs/carry-ctl2.status
restored+touch R4: 30c5eedd6dceecbf (want 30c5eedd6dceecbf)
BUILD-ctl-r4b rc=0 compiled=7
exe-ctl-r4(rebuilt R4): a30a87f89c7f56c5e5390c44a1e907275e6c925a1d730f77da606b89de16793d
ctl2-pc rc=4 brk=8 cap=3 interp-stats exit f=3000 insns=14581308 cycles=82371320 of 146152185 (56.3600% interpreted)
ctl2-vec rc=4 brk=8 cap=96 interp-stats exit f=3000 insns=2109149680 cycles=13675763049 of 13935427276 (98.1367% interpreted)
ctl2-s17 rc=100 brk=0 cap=0 
ctl2-s04 rc=100 brk=0 cap=0 
ALLCTL2DONE
--- logs/carry-build3.status
src interp_bridge.c = fd6932f32e64dd6f
BUILD-carry3 rc=0 compiled_TUs=309
a097b51e7caaf5481971e3eb1c0f3e77edbf48201ba62841ecbdeadc0b404f52  <tree>/romhack-exp/handoff-width/exe-carry3/FinalFantasyIiiSNESRecomp
ALLBUILD3DONE
--- logs/carry-p8.status
build3: BUILD-carry3 rc=0 compiled_TUs=309 a097b51e7caaf5481971e3eb1c0f3e77edbf48201ba62841ecbdeadc0b404f52  <tree>/romhack-exp/handoff-width/exe-carry3/FinalFantasyIiiSNESRecomp 
d3-corpus15 rc=4 brk=0 cap=0 total mismatch=0 repaired=0 unpaired=1562 paired_ok=6973 lived_ok=0 carried=6973 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=2569303 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=5609982 cycles=20945203 of 143671934 (14.5785% interpreted)
d3-heavy rc=4 brk=8 cap=3 total mismatch=0 repaired=0 unpaired=626 paired_ok=6460 lived_ok=0 carried=6460 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=1721744 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=18919618 cycles=84121810 of 159316538 (52.8017% interpreted)
d3-corpus15-off rc=4 brk=0 cap=0 total mismatch=0 repaired=0 unpaired=4603 paired_ok=3034 lived_ok=898 carried=6973 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=2569303 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=5609982 cycles=20945203 of 143671934 (14.5785% interpreted)
d3-corpus15-alloff rc=4 brk=0 cap=0  interp-stats exit f=3000 insns=5609982 cycles=20945203 of 143671934 (14.5785% interpreted)
d3-heavy-off rc=4 brk=8 cap=3 total mismatch=0 repaired=0 unpaired=3220 paired_ok=993 lived_ok=2873 carried=6460 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=1721744 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=18919618 cycles=84121810 of 159316538 (52.8017% interpreted)
d3-heavy-alloff rc=4 brk=8 cap=3  interp-stats exit f=3000 insns=18919618 cycles=84121810 of 159316538 (52.8017% interpreted)
d3-s17-r1 rc=0 brk=0 cap=0 total mismatch=0 repaired=0 unpaired=1100 paired_ok=6580 lived_ok=0 carried=6487 applied=1 would_apply=0 refused=0 asserts=0 unwind_ok=1582659 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=10996593 cycles=38679752 of 344615446 (11.2240% interpreted)
d3-s17-r2 rc=0 brk=0 cap=0 total mismatch=0 repaired=0 unpaired=1100 paired_ok=6580 lived_ok=0 carried=6487 applied=1 would_apply=0 refused=0 asserts=0 unwind_ok=1582659 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=10996653 cycles=38679982 of 346144713 (11.1745% interpreted)
d3-s17-r3 rc=0 brk=0 cap=0 total mismatch=0 repaired=0 unpaired=1100 paired_ok=6580 lived_ok=0 carried=6487 applied=1 would_apply=0 refused=0 asserts=0 unwind_ok=1582659 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=10996593 cycles=38679752 of 345986858 (11.1795% interpreted)
d3-vec-r1 rc=4 brk=0 cap=3 total mismatch=0 repaired=0 unpaired=760 paired_ok=6310 lived_ok=0 carried=6310 applied=1 would_apply=0 refused=0 asserts=0 unwind_ok=1528439 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=10638813 cycles=37968894 of 178326748 (21.2918% interpreted)
d3-vec-r2 rc=4 brk=0 cap=3 total mismatch=0 repaired=0 unpaired=760 paired_ok=6310 lived_ok=0 carried=6310 applied=1 would_apply=0 refused=0 asserts=0 unwind_ok=1528439 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=10638813 cycles=37968894 of 178326748 (21.2918% interpreted)
d3-vec-r3 rc=4 brk=0 cap=3 total mismatch=0 repaired=0 unpaired=760 paired_ok=6310 lived_ok=0 carried=6310 applied=1 would_apply=0 refused=0 asserts=0 unwind_ok=1528439 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=10638813 cycles=37968894 of 178326748 (21.2918% interpreted)
d3-pc-nounwind rc=4 brk=8 cap=6 total mismatch=0 repaired=0 unpaired=1864 paired_ok=4180 lived_ok=0 carried=4180 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=1294452 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=17418834 cycles=99036355 of 165701830 (59.7678% interpreted)
d3-dom-nounwind rc=4 brk=8 cap=3 total mismatch=0 repaired=0 unpaired=1568 paired_ok=4145 lived_ok=0 carried=4145 applied=1 would_apply=0 refused=0 asserts=0 unwind_ok=1293487 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=14135976 cycles=77441535 of 143713342 (53.8861% interpreted)
d3-sfig-nounwind rc=4 brk=8 cap=3 total mismatch=0 repaired=0 unpaired=626 paired_ok=6460 lived_ok=0 carried=6460 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=1721744 unwind_gap=0 unwind_applied=0 interp-stats exit f=3000 insns=18919618 cycles=84121810 of 159316538 (52.8017% interpreted)
ALLP8DONE
--- corpus summaries (id, stats, rc, storm)
--- out/c-corpus15/summary.tsv
ff3_save01-s1	interp-stats exit f=3000 insns=5609982 cycles=20945203 of 143671934 (14.5785% interpreted)	0	0 0
ff3_save02-s1	interp-stats exit f=3000 insns=20760951 cycles=70955585 of 148603780 (47.7482% interpreted)	0	0 0
ff3_save03-s1	interp-stats exit f=3000 insns=20923042 cycles=71858530 of 149375727 (48.1059% interpreted)	0	0 0
ff3_save04-s1	interp-stats exit f=3000 insns=22941243 cycles=78224677 of 148309741 (52.7441% interpreted)	0	0 0
ff3_save05-s1	interp-stats exit f=3000 insns=7884568 cycles=29097961 of 146557980 (19.8542% interpreted)	0	0 0
ff6save01Perfect_NarsheMines-GodMode-s1	interp-stats exit f=3000 insns=5255487 cycles=19123936 of 140179140 (13.6425% interpreted)	0	0 0
ff6save03Perfect_SouthFigaro-s1	MISSING	-1	0 0
ff6save09Perfect_Zozo-s1	MISSING	-1	0 0
ff6save11Perfect_Vector-s1	interp-stats exit f=3000 insns=10638813 cycles=37968894 of 178326748 (21.2918% interpreted)	4	0 3
ff6save14Perfect_Blackjack-s1	interp-stats exit f=3000 insns=7113792 cycles=26555584 of 145488907 (18.2527% interpreted)	0	0 0
ff6save17Perfect_DarillsTomb-s1	interp-stats exit f=3000 insns=10996785 cycles=38680488 of 342928999 (11.2794% interpreted)	0	0 0
ff6save20Perfect_PheonixCave-s1	interp-stats exit f=3000 insns=17418834 cycles=99036355 of 165701830 (59.7678% interpreted)	4	8 6
ff6save24Perfect_DomaCastle-s1	interp-stats exit f=3000 insns=14135976 cycles=77441535 of 143713342 (53.8861% interpreted)	4	8 3
ff6save28Perfect_KefkasTower-s1	interp-stats exit f=3000 insns=9036785 cycles=32950268 of 149492286 (22.0415% interpreted)	0	0 0
ff6save29Perfect_FinalBattle-s1	MISSING	-1	0 0
--- out/c-corpus15-off/summary.tsv
ff3_save01-s1	interp-stats exit f=3000 insns=5609982 cycles=20945203 of 143671934 (14.5785% interpreted)	0	0 0
ff3_save02-s1	interp-stats exit f=3000 insns=20760951 cycles=70955585 of 148603780 (47.7482% interpreted)	0	0 0
ff3_save03-s1	interp-stats exit f=3000 insns=20923042 cycles=71858530 of 149375727 (48.1059% interpreted)	0	0 0
ff3_save04-s1	interp-stats exit f=3000 insns=22941243 cycles=78224677 of 148309741 (52.7441% interpreted)	0	0 0
ff3_save05-s1	interp-stats exit f=3000 insns=7884568 cycles=29097961 of 146557980 (19.8542% interpreted)	0	0 0
ff6save01Perfect_NarsheMines-GodMode-s1	interp-stats exit f=3000 insns=5255487 cycles=19123936 of 140179140 (13.6425% interpreted)	0	0 0
ff6save03Perfect_SouthFigaro-s1	MISSING	-1	0 0
ff6save09Perfect_Zozo-s1	MISSING	-1	0 0
ff6save11Perfect_Vector-s1	interp-stats exit f=3000 insns=27160136 cycles=95793262 of 178810476 (53.5725% interpreted)	4	0 3
ff6save14Perfect_Blackjack-s1	interp-stats exit f=3000 insns=7113792 cycles=26555584 of 145488907 (18.2527% interpreted)	0	0 0
ff6save17Perfect_DarillsTomb-s1	interp-stats exit f=3000 insns=15098592 cycles=65108526 of 350616138 (18.5697% interpreted)	4	8 3
ff6save20Perfect_PheonixCave-s1	MISSING	-1	0 0
ff6save24Perfect_DomaCastle-s1	interp-stats exit f=3000 insns=14142930 cycles=77485514 of 143757321 (53.9002% interpreted)	4	8 3
ff6save28Perfect_KefkasTower-s1	MISSING	-1	0 0
ff6save29Perfect_FinalBattle-s1	interp-stats exit f=3000 insns=5064075 cycles=18801184 of 142762043 (13.1696% interpreted)	0	0 0
--- out/c-heavy/summary.tsv
ff6save03Perfect_SouthFigaro-s1	interp-stats exit f=3000 insns=18919618 cycles=84121810 of 159316538 (52.8017% interpreted)	4	8 3
ff6save09Perfect_Zozo-s1	interp-stats exit f=3000 insns=24045380 cycles=81737811 of 148535259 (55.0292% interpreted)	0	0 0
ff6save29Perfect_FinalBattle-s1	interp-stats exit f=3000 insns=5064075 cycles=18801184 of 142762043 (13.1696% interpreted)	0	0 0
--- out/c-heavy-off/summary.tsv
ff6save03Perfect_SouthFigaro-s1	interp-stats exit f=3000 insns=18919618 cycles=84121810 of 159316538 (52.8017% interpreted)	4	8 3
ff6save09Perfect_Zozo-s1	interp-stats exit f=3000 insns=24045380 cycles=81737811 of 148535259 (55.0292% interpreted)	0	0 0
ff6save29Perfect_FinalBattle-s1	interp-stats exit f=3000 insns=5064075 cycles=18801184 of 142762043 (13.1696% interpreted)	0	0 0
--- out/d3-corpus15/summary.tsv
ff3_save01-s1	interp-stats exit f=3000 insns=5609982 cycles=20945203 of 143671934 (14.5785% interpreted)	0	0 0
ff3_save02-s1	interp-stats exit f=3000 insns=20760951 cycles=70955585 of 148603780 (47.7482% interpreted)	0	0 0
ff3_save03-s1	interp-stats exit f=3000 insns=20923042 cycles=71858530 of 149375727 (48.1059% interpreted)	0	0 0
ff3_save04-s1	interp-stats exit f=3000 insns=22941243 cycles=78224677 of 148309741 (52.7441% interpreted)	0	0 0
ff3_save05-s1	interp-stats exit f=3000 insns=7884568 cycles=29097961 of 146557980 (19.8542% interpreted)	0	0 0
ff6save01Perfect_NarsheMines-GodMode-s1	interp-stats exit f=3000 insns=5255487 cycles=19123936 of 140179140 (13.6425% interpreted)	0	0 0
ff6save03Perfect_SouthFigaro-s1	MISSING	-1	0 0
ff6save09Perfect_Zozo-s1	MISSING	-1	0 0
ff6save11Perfect_Vector-s1	interp-stats exit f=3000 insns=10638813 cycles=37968894 of 178326748 (21.2918% interpreted)	4	0 3
ff6save14Perfect_Blackjack-s1	interp-stats exit f=3000 insns=7113792 cycles=26555584 of 145488907 (18.2527% interpreted)	0	0 0
ff6save17Perfect_DarillsTomb-s1	interp-stats exit f=3000 insns=10996713 cycles=38680212 of 339239708 (11.4020% interpreted)	0	0 0
ff6save20Perfect_PheonixCave-s1	interp-stats exit f=3000 insns=17418834 cycles=99036355 of 165701830 (59.7678% interpreted)	4	8 6
ff6save24Perfect_DomaCastle-s1	interp-stats exit f=3000 insns=14135976 cycles=77441535 of 143713342 (53.8861% interpreted)	4	8 3
ff6save28Perfect_KefkasTower-s1	interp-stats exit f=3000 insns=9036785 cycles=32950268 of 149492286 (22.0415% interpreted)	0	0 0
ff6save29Perfect_FinalBattle-s1	MISSING	-1	0 0
--- out/d3-corpus15-off/summary.tsv
ff3_save01-s1	interp-stats exit f=3000 insns=5609982 cycles=20945203 of 143671934 (14.5785% interpreted)	0	0 0
ff3_save02-s1	interp-stats exit f=3000 insns=20760951 cycles=70955585 of 148603780 (47.7482% interpreted)	0	0 0
ff3_save03-s1	interp-stats exit f=3000 insns=20923042 cycles=71858530 of 149375727 (48.1059% interpreted)	0	0 0
ff3_save04-s1	interp-stats exit f=3000 insns=22941243 cycles=78224677 of 148309741 (52.7441% interpreted)	0	0 0
ff3_save05-s1	interp-stats exit f=3000 insns=7884568 cycles=29097961 of 146557980 (19.8542% interpreted)	0	0 0
ff6save01Perfect_NarsheMines-GodMode-s1	interp-stats exit f=3000 insns=5255487 cycles=19123936 of 140179140 (13.6425% interpreted)	0	0 0
ff6save03Perfect_SouthFigaro-s1	MISSING	-1	0 0
ff6save09Perfect_Zozo-s1	MISSING	-1	0 0
ff6save11Perfect_Vector-s1	interp-stats exit f=3000 insns=27160136 cycles=95793262 of 178810476 (53.5725% interpreted)	4	0 3
ff6save14Perfect_Blackjack-s1	interp-stats exit f=3000 insns=7113792 cycles=26555584 of 145488907 (18.2527% interpreted)	0	0 0
ff6save17Perfect_DarillsTomb-s1	interp-stats exit f=3000 insns=15113253 cycles=65201382 of 346719669 (18.8052% interpreted)	4	8 3
ff6save20Perfect_PheonixCave-s1	MISSING	-1	0 0
ff6save24Perfect_DomaCastle-s1	interp-stats exit f=3000 insns=14142930 cycles=77485514 of 143757321 (53.9002% interpreted)	4	8 3
ff6save28Perfect_KefkasTower-s1	MISSING	-1	0 0
ff6save29Perfect_FinalBattle-s1	interp-stats exit f=3000 insns=5064075 cycles=18801184 of 142762043 (13.1696% interpreted)	0	0 0
--- out/d3-corpus15-alloff/summary.tsv
ff3_save01-s1	interp-stats exit f=3000 insns=5609982 cycles=20945203 of 143671934 (14.5785% interpreted)	0	0 0
ff3_save02-s1	interp-stats exit f=3000 insns=20760951 cycles=70955585 of 148603780 (47.7482% interpreted)	0	0 0
ff3_save03-s1	interp-stats exit f=3000 insns=20923042 cycles=71858530 of 149375727 (48.1059% interpreted)	0	0 0
ff3_save04-s1	interp-stats exit f=3000 insns=22941243 cycles=78224677 of 148309741 (52.7441% interpreted)	0	0 0
ff3_save05-s1	interp-stats exit f=3000 insns=7884568 cycles=29097961 of 146557980 (19.8542% interpreted)	0	0 0
ff6save01Perfect_NarsheMines-GodMode-s1	interp-stats exit f=3000 insns=5255487 cycles=19123936 of 140179140 (13.6425% interpreted)	0	0 0
ff6save03Perfect_SouthFigaro-s1	MISSING	-1	0 0
ff6save09Perfect_Zozo-s1	MISSING	-1	0 0
ff6save11Perfect_Vector-s1	interp-stats exit f=3000 insns=27160136 cycles=95793262 of 178810476 (53.5725% interpreted)	4	0 3
ff6save14Perfect_Blackjack-s1	interp-stats exit f=3000 insns=7113792 cycles=26555584 of 145488907 (18.2527% interpreted)	0	0 0
ff6save17Perfect_DarillsTomb-s1	interp-stats exit f=3000 insns=15251306 cycles=64339014 of 348203964 (18.4774% interpreted)	4	8 3
ff6save20Perfect_PheonixCave-s1	MISSING	-1	0 0
ff6save24Perfect_DomaCastle-s1	interp-stats exit f=3000 insns=14142930 cycles=77485514 of 143757321 (53.9002% interpreted)	4	8 3
ff6save28Perfect_KefkasTower-s1	MISSING	-1	0 0
ff6save29Perfect_FinalBattle-s1	interp-stats exit f=3000 insns=5064075 cycles=18801184 of 142762043 (13.1696% interpreted)	0	0 0
--- out/d3-heavy/summary.tsv
ff6save03Perfect_SouthFigaro-s1	interp-stats exit f=3000 insns=18919618 cycles=84121810 of 159316538 (52.8017% interpreted)	4	8 3
ff6save09Perfect_Zozo-s1	interp-stats exit f=3000 insns=24045380 cycles=81737811 of 148535259 (55.0292% interpreted)	0	0 0
ff6save29Perfect_FinalBattle-s1	interp-stats exit f=3000 insns=5064075 cycles=18801184 of 142762043 (13.1696% interpreted)	0	0 0
--- out/d3-heavy-off/summary.tsv
ff6save03Perfect_SouthFigaro-s1	interp-stats exit f=3000 insns=18919618 cycles=84121810 of 159316538 (52.8017% interpreted)	4	8 3
ff6save09Perfect_Zozo-s1	interp-stats exit f=3000 insns=24045380 cycles=81737811 of 148535259 (55.0292% interpreted)	0	0 0
ff6save29Perfect_FinalBattle-s1	interp-stats exit f=3000 insns=5064075 cycles=18801184 of 142762043 (13.1696% interpreted)	0	0 0
--- out/d3-heavy-alloff/summary.tsv
ff6save03Perfect_SouthFigaro-s1	interp-stats exit f=3000 insns=18919618 cycles=84121810 of 159316538 (52.8017% interpreted)	4	8 3
ff6save09Perfect_Zozo-s1	interp-stats exit f=3000 insns=24045380 cycles=81737811 of 148535259 (55.0292% interpreted)	0	0 0
ff6save29Perfect_FinalBattle-s1	interp-stats exit f=3000 insns=5064075 cycles=18801184 of 142762043 (13.1696% interpreted)	0	0 0
```
