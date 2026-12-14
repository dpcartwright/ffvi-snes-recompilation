# 83. Hand-off width defect: no built fix ships, and the two-copy resume-PC problem

*(Copied from <build-host> `romhack-exp/handoff-width/<doc>.md` by Main. Author: FixHandoffWidth
(<host-name>), 2026-12-13. Follows docs 79-82.)*

## Headline

**The detector is built and damning; no candidate fix ships; the reason is a precise
two-copy problem with a named repair.** The repair (carry the pair through the hand-off)
is in flight as `CarryResumePc`.

## 1. The detector (proven, and it reclassifies history)

`hack-corpus-run.sh` copied (their file untouched); it now counts `[brk] architectural BRK`
and `[interp_cap]` lines per leg, writes `<out>/<id>/storm`, adds a 4th `summary.tsv`
column, and exits **4** if either is non-zero. Live proof: save17 (8 brk, 3 cap) -> rc=4;
Blackjack (0,0) -> rc=0; Blackjack forced into 96 caps -> rc=4; loose cap -> rc=0.
**Re-running the two greps over witness-gate's 16 already-finished legs: 14 FAIL, 2 PASS**
 - every one of those 14 had been recorded as a success. The storm was invisible only
because nothing counted it.

## 2. The wrong-width line, measured not inferred

In the save17 trace the same guest address `$C1:4E6A` enters an interrupt frame twice, one
frame apart: at frame 2616 with M=0,X=0 (correct), at 2617 with M=1,X=1 (wrong). Between
them the interpreter ran the NMI handler, which left **its** widths in the shared CPU state
while the published resume PC stayed put. The line that turns that into a broken run is
`interp_bridge.c:2570` (`sync_cpu_to_interp` at the run entry): **the PC comes from the
continuation, the widths come from whoever ran last.** At X=1 those bytes decode as a
2-byte instruction instead of 3, the next fetch lands on `$C1:4E71` (a zero byte -> BRK),
and the storm doc 82 describes begins. The generated build agrees M1X1 is illegal there:
`case 0x139A8u: goto L_4E6A_M0X0; /* aot-resume $C14E6A m0x0 */`, and any other key aborts.

## 3. Four fixes built and measured (same control tree; baseline == witness-gate's exe-F)

| form | result on save17 |
|---|---|
| none (baseline) | storm: 348.6 M cycles / 3000 frames; 3 runs -> 3 different insn counts |
| **R1** width from the resume table | **storm gone** (no `$C1:4E71`; 138.8 M = 46 k/frame; 4 runs bit-identical) **but 8 BRKs remain at a NEW address, caused by the repair** |
| R2 = R1 + published-PC-only | identical to R1 (the bad repair was on a published PC) |
| R3 carry the widths with the PC | worse: repairs a healthy loop at frame 3; 99.9% of time in the interpreter |
| R4 = R3 + deadline-unwind provenance | repairs nothing; storm returns in full |

R1's residual: it forces a width at `$C3:0D87`, whose first instruction is `TCS` (16-bit
stack load at M=0, 8-bit at M=1), so the repair corrupts the stack pointer and 8 BRKs
follow at `$C3:0567`. **R1 is a false positive of 'trust the static table'; R3 is a false
positive of 'trust what the publisher had'.** Both are in the report with their bytes.

## 4. What did not break

Seven saves byte-for-byte identical before/after (`ff3_save01`-`05`, NarsheMines, Blackjack),
repair never fires in them. **`ff6save11Perfect_Vector` went from a runaway (2,109,152,734
interpreted instructions, 13.9 G cycles) to a clean passing leg (11,174,730, 350 M)** - that
save's storm is the same copy loop and fixing its width fixes the save. `ff3_save04` clean
and unchanged to the digit in three runs.

## 5. Verdict, and why R4 could not work

**No form built produces a clean leg, so none ships as the fix.** There are **TWO copies of
the resume PC**: the frame driver takes its own snapshot once per frame, while the bridge's
global keeps being overwritten by the handler - **3,170,001 writes by the storm entry, none
of them the PC being entered**. So 'is this entry the PC I published, with those widths?'
cannot be answered by reading the global at the far end.

**The named next change (§4.8, now `CarryResumePc`):** the pair must be **carried into
the hand-off** - `update_resume_pc()` keeps `(pc, mx)`, pushes the interrupt frame with those
widths, and passes them to the run entry, so nothing is reconciled afterwards and the repair
becomes an assertion that should never fire. Three sites in `beam_frame_driver.c`, one
accessor, and the frame push. The gate plus the five counters already added
(`mismatch / repaired / unpaired / paired_ok / lived_ok`) are the instrument.

## Where things are on <build-host>

`handoff-width` notes, appendix, `fw-fix/`, `port-fix`/`build-fix`/`exe-fix`
(four published binaries with `IDENTITY`), `hw-corpus-run.sh` (the gate), `run-proofs.sh` /
`run-fix4.sh`, `out/`, `logs/*.status`, `evidence/storm-census-armF.txt`. Vendored tree
untouched; nothing committed. Independent checks: `bash $W/hw-corpus.sh run $W/exe-base
base-check $W/corpus-3000-1s17 1` (expect rc=4, brk=8, cap=3);
`grep -c 'C1:4E71' $W/out/n4-s17-r1/*/stderr.log` vs `.../fix-s17-r1/...` (1 vs 0).

---

# <doc> - hand-off width defect

* **Gate: DONE, proven** (section 1) - any corpus leg that prints
  `[brk] architectural BRK` or `[interp_cap]` now exits 4. Retesting the shipped
  arm-F/arm-F2 sweep with it: **14 of 16 legs FAIL**, every one of them recorded
  `rc=0` before.
* **Site: MEASURED** (section 2) - `interp_bridge.c:2570 sync_cpu_to_interp()` at the
  run entry supplies M/X from the caller's CpuState while the PC comes from the
  published continuation; the widths and the PC part company during the interrupt
  handler's run (ring log at the storm entry: 3 170 001 resume-PC writes, none of them
  the PC being entered).
* **Fix: four forms built and measured** (sections 3, 4, 4.5-4.8). One of them
  (R1, derive-from-resume-table) removes the storm's cost - `of` 348.6 M -> 138.8 M
  for 3000 frames, `[interp_cap]` 3 -> 0, four bit-identical legs, one other save
  (`ff6save11Perfect_Vector`) turned from a 2 109 152 734-instruction runaway into a
  clean rc=0 leg, seven saves byte-identical - and **still fails the acceptance
  criterion**: 8 `[brk]` remain on save17, at a new PC, manufactured by the repair
  itself at `$C3:0D87`. The pairing forms (R3/R4) are reported as worse and as
  un-satisfiable respectively, with the mechanism (4.8). **No form is shippable as
  the fix; the named next change is 4.8's last paragraph.** The census it emits
  (`mismatch / repaired / unpaired / paired_ok / lived_ok`) is the "refuse + census"
  answer section 5 anticipated, and `SNESRECOMP_WIDTH_PAIR=0` runs it report-only.

**Author.** FixHandoffWidth (<host-name>), 2026-12-13. Follows
`romhack-exp/runaway-loop/<doc>.md` (doc 82), which proved the BRK storm and left
the producing line open.

**Host / trees.** <build-host>, `<tree>`. Everything written is under
`<tree>/romhack-exp/handoff-width/`: `hw-corpus-run.sh` (STORM GATE),
`hw-corpus.sh` (subset/run wrapper), `run-proofs.sh`, `fw`+`port-hw`+`build-base`+
`exe-base` (control), `fw-diag`+`port-diag`+`build-diag`+`exe-diag` (diagnostics),
`fw-fix`+`port-fix`+`build-fix`+`exe-fix` (the fix), `corpus-*`, `out/`, `logs/`,
`evidence/`, this file. `witness-gate/`, `mirror-policy/`, `wram-capture/`,
`root-payoff/`, `runaway-loop/` read-only; no repo file edited; no commit.

**Control.** `fw` = copy of `<tree>/external/snesrecomp` (runtime files
sha256-matched); `port-hw` staged with `wg-build.sh stage`'s own recipe; `build-base`
produced `5424d0e30a1ef8c875886dc49899efb2eb1f987dca46a749fd6113d6c0c87145` -
**byte-identical to `witness-gate/exe-F`**. `exe-fix` =
`98db68ea3ad04fb2a9b1b2ac837485954fef08db0dce889850c1c426e9fbb4a1`, `exe-diag` =
`7618bb41101c150727ef8482122ef68bcb494548a142164bba5a224b8319c42f`. Every delta below
is attributable to one patch.

---

## 1. THE DETECTOR - done, and proven both ways

`hw-corpus-run.sh` is witness-gate's `hack-corpus-run.sh` copied here (their file
untouched) plus a STORM GATE. Three hunks:

```diff
@@ run_one, immediately after `rc=$?`
+  local brk cap
+  brk="$(grep -c '^\[brk\] architectural BRK' "$OUT/$2/stderr.log" 2>/dev/null || true)"
+  cap="$(grep -c '^\[interp_cap\]'            "$OUT/$2/stderr.log" 2>/dev/null || true)"
+  brk="${brk:-0}"; cap="${cap:-0}"
+  printf '%s %s\n' "$brk" "$cap" > "$OUT/$2/storm"
+  if [ "$brk" -gt 0 ] || [ "$cap" -gt 0 ]; then
+    echo "$2: STORM GATE: $brk '[brk] architectural BRK' + $cap '[interp_cap]' line(s) ... - off the rails, not a pass" | tee -a "$OUT/$2/run.log" >&2
+    if [ "$rc" = 0 ]; then rc=4; fi
+  fi
   echo "$rc" > "$OUT/$2/rc"
@@ summary_pass
+    storm="$(cat "$OUT/$id/storm" 2>/dev/null || echo '0 0')"
+    printf '%s\t%s\t%s\t%s\n' "$id" "${line:-MISSING}" "$rc" "$storm" >> "$tmp"
@@ end of file
+flagged=0; while IFS=$'\t' read -r id _line _rc storm; do
+  case "${storm:-0 0}" in "0 0"|""|"MISSING") : ;;
+    *) flagged=$((flagged+1)); echo "STORM-GATE $id brk/cap=${storm}" >&2 ;; esac
+done < "$OUT/summary.tsv"
+if [ "$flagged" -gt 0 ]; then echo "hack-corpus-run: STORM GATE FAIL - $flagged leg(s) ..." >&2; exit 4; fi
+echo "hack-corpus-run: STORM GATE clean - no [brk] architectural BRK and no [interp_cap] in any leg"
```

Live, exe-base (= exe-F), corpus config (turbo on, NMI_LANDING=0, INPUT_OFFSET=0):

| leg | config | brk | cap | rc | gate |
|---|---|--:|--:|--:|---|
| ff6save17Perfect_DarillsTomb-s1 @3000 | corpus | 8 | 3 | **4** | FIRED |
| ff6save14Perfect_Blackjack-s1 @3000 | corpus | 0 | 0 | 0 | silent |
| ff6save14Perfect_Blackjack-s1 @3000 | `INTERP_STEP_CAP=50000` | 0 | 0 | 0 | silent |
| ff6save14Perfect_Blackjack-s1 @3000 | `INTERP_STEP_CAP=500` | 0 | **96** | **4** | FIRED on the cap alone |

    hw-corpus: detector-f rc=4 -> out/detector-f/summary.tsv
    ff6save17Perfect_DarillsTomb-s1  interp-stats exit f=3000 insns=15111437 ...  4  8 3
    ff6save14Perfect_Blackjack-s1    interp-stats exit f=3000 insns=7113792  ...  0  0 0
    hack-corpus-run: STORM GATE FAIL - 1 leg(s) printed [brk] architectural BRK or [interp_cap]

Offline, same two grep expressions over witness-gate's 16 finished arm-F/arm-F2 legs
(`evidence/storm-census-armF.txt`): **14 FAIL / 2 PASS**, and every one of the 14 was
recorded `rc=0` by the shipped runner (Vector: rc=124). The two passes are
`ff6save01Perfect_NarsheMines-GodMode-s1` and `ff6save14Perfect_Blackjack-s1` - the
only legs in the sweep with a 0 % storm share, i.e. the ones that actually play.

---

## 2. THE WRONG-WIDTH SITE - measured

`exe-diag` instruments: `[diag_irqframe]` = the M/X pushed into every interrupt frame
(`cpu_state.h`, `cpu_push_interrupt_frame_at`), `[diag_rti]` = the M/X a
`stop_on_rti` RTI restored, `[diag_entry]` = the M/X each run starts with at one
target PC + the resume-PC ring (widened with an `mx` column), plus the pre-existing
`SNESRECOMP_TRAP_YIELD` lever and a `[handoff_gap]` probe at every tier hand-off
helper. save17 @2900 frames, corpus config (`out/diag-gap2`, `out/diag-s17-near`):

    [trap-yield]    f2615 resume=$C14E6A S=$15C1 func=sub_C14B1A_M1X0 deadline=1 depth=1
    [diag_irqframe] f=2616 push_at=$C14E6A P=05 m=0 x=0 e=0 S=$15C1     <- widths CORRECT
    [diag_irqframe] f=2617 push_at=$C14E6A P=35 m=1 x=1 e=0 S=$15AE     <- widths WRONG
    [handoff_gap]   f=2617 kind=run_entry target=$C14E6A live=m1x1 rows=1 site=$C14E6A S=$15AE rtop=1
    [diag_entry]    f=2617 entry=$C14E6A m=1 x=1 e=0 S=$15AE quiescent=1 rti=0 depth=2
    [brk] architectural BRK at $C1:4E71 (m=1 x=1 e=0 sp=$15AE) -- vectoring

1. Frame 2615: the copy loop runs compiled in `sub_C14B1A_M1X0`; the slice deadline
   is reached at guest `$C1:4E6A`, and the emitted yield publishes it -
   `gen-F/bankc1_part00_v2.c:252536`
   `return interp_bridge_lle_yield_unwind(cpu, ((uint32)cpu->PB<<16)|0x4e6au);` ->
   `interp_bridge.c:1976` -> `lle_unwind_arm()` at `interp_bridge.c:1087`. PC and
   widths agree at this moment (the very next frame pushes `P=05`, m=0, x=0).
2. Frame 2616: the NMI runs as an ordinary quiescent slice
   (`beam_frame_driver.c:249 run_slice_at(vector, stop, stop)`). Its ring is 12
   `yield_primitive unwind_arm` / `yield_unwind unwind_consume` pairs - the handler's
   own compiled frames unwinding - and **not one of them is a `lle_resume_set`**, so
   `interp_bridge_lle_resume_pc()` still answers `$C14E6A`. That run's exit does
   `sync_interp_to_cpu(&in, cpu)`, so the CpuState now carries the *handler's*
   widths (m=1, x=1) - while the published PC has not moved.
3. Frame 2617: `beam_frame_driver.c:72 update_resume_pc()` /
   `:228 cpu_push_interrupt_frame_at(&g_cpu, s_resume_pc)` pair the old PC with the
   new widths, and the interpreter starts at `$C14E6A` with x=1. On those bytes
   (`C0 40 00 D0 F4`) x=1 decodes `CPX #$40` - 2 bytes - so PC lands on `$C1:4E71`,
   the immediate's high byte, architectural BRK in native mode. Storm per doc 82.

**The line that supplies X=1 is the width half of the run entry,
`interp_bridge.c:2570`** (exe-F source numbering):

```c
    sync_cpu_to_interp(cpu, &in);      /* interp_bridge.c:2570, _interp_run_core */
    in.k  = (uint8)((entry_pc24 >> 16) & 0xFF);
    in.pc = (uint16)(entry_pc24 & 0xFFFF);
```

`sync_cpu_to_interp` (`interp_bridge.c:569`) copies `c->m_flag -> in->mf`,
`c->x_flag -> in->xf`: every run entry inherits the widths of whatever context last
wrote the CpuState, while its PC comes from the continuation. Nothing reconciles
them. The target's own width is recorded and disagrees:
`gen-F/dispatch_v2.c:165201 -> { 0xC14E6Au, 0, bank_C1_4E57_M1X0, 2 }` (live mx=0 =
M0X0, frame entry_mx=2 = M1X0), and the emitted body's only key for it is
`bankc1_part00_v2.c:252291 case 0x139A8u: goto L_4E6A_M0X0;` - any other key reaches
`cpu_aot_resume_miss()` (`cpu_state.c:1487`) which aborts. M1X1 is not a legal way to
run `$C1:4E6A` in this build; the interpreter ran it there anyway.

`interp_bridge.c:3764` (`resume_fn = cpu_aot_resume_fn(cpu, pc_before, r->entry_mx)`
-> NULL) is the refusal <doc> asked for: it already exists, and it is not enough -
refusing the *compiled* resume leaves the instruction to the interpreter at the
caller's width. The missing half is the width.

---

## 3. THE FIX - implemented (derive when the target names one width, refuse when not)

Three files in `fw-fix`; syntax-clean under the build's own flags
(`gcc -fsyntax-only $C_DEFINES $C_FLAGS $C_INCLUDES ...` -> rc 0):

* `runner/src/cpu_state.c` + `runner/src/cpu_state.h`:
  `unsigned cpu_aot_resume_row_widths(CpuState*, uint32 pc24, unsigned *mask_out)` -
  the widths the resume table records **at** a PC as a bitmask over
  `((m&1)<<1)|(x&1)`, behind a 256 B bank + 64 KiB pc16 filter, using
  `cpu_aot_resume_fn`'s gates (program dispatch, empty table, emulation, WRAM byte
  guard, LoROM mirror).
* `runner/src/snes/interp_bridge.c`: `handoff_width_repair(cpu, entry_pc24)`, called
  from `_interp_run_core` immediately before that entry sync - i.e. at the site
  identified in section 2:

```c
    if (!cpu_aot_resume_row_widths(cpu, entry_pc24, &mask) || !mask) return;
    const unsigned live = ((cpu->m_flag & 1u) << 1) | (cpu->x_flag & 1u);
    if (mask & (1u << live)) return;               /* a variant exists at the live widths */
    s_width_handoff_mismatch++;
    if ((mask & (mask - 1u)) != 0) { s_width_handoff_ambiguous++; report(...); return; }
    cpu->P = (cpu->P & ~0x30u) | ((rec & 1u) ? 0x10u : 0u) | ((rec & 2u) ? 0x20u : 0u);
    cpu_p_to_mirrors(cpu);                          /* keeps the X/Y masking contract */
```

  Only the M/X bits move; other flags stay the hand-off's own. Every intervention
  prints `[width_handoff] f=.. entry=$.. live=m?x? rows=N (derived|no single width)
  mismatch=.. repaired=.. ambiguous=.. recomp=<fn> S=$..` (first 16 then every
  1024th). `SNESRECOMP_WIDTH_HANDOFF=0` is the off lever.

---

## 4. PROOF - the numbers, including the part that fails

All legs exe-base/exe-fix, corpus config, 3000 frames unless stated. `of` = total
emulated CPU cycles for the leg; a healthy leg is ~46-49 k cycles/frame, the storm
is ~120 k/frame.

### 4.1 save17 - the storm's cost is gone, and the leg is still a FAIL

| leg | brk@C1:4E71 | brk total | cap | insns | cycles | of | max frame delta |
|---|--:|--:|--:|--:|--:|--:|--:|
| base-s17-r1 | 1 | 8 | 3 | 15 099 660 | 65 115 290 | **348 569 577** | 1 316 901 036 @f2617 |
| base-s17-r2 | 1 | 8 | 3 | 15 099 660 | 65 115 290 | 348 569 577 | - |
| base-s17-r3 | 1 | 8 | 3 | **15 107 011** | **65 161 784** | **348 733 396** | - |
| fix-s17-off (lever=0) | 1 | 8 | n/m | 15 331 854 | 63 920 633 | 347 257 583 | 1 316 186 302 @f2617 |
| fix-s17-r1 | **0** | 8 | **0** | 17 053 405 | 104 103 715 | **138 782 875** | **411 740** @f42 |
| fix-s17-r2 | 0 | 8 | 0 | 17 053 405 | 104 103 715 | 138 782 875 | - |
| fix-s17-r3 | 0 | 8 | 0 | 17 053 405 | 104 103 715 | 138 782 875 | - |

* The `$C1:4E71` BRK - the defect's signature - **no longer occurs** (`grep -c
  'C1:4E71'` = 0 on all three fix legs), `[interp_cap]` went 3 -> 0, the ruler is
  monotone (largest frame-to-frame jump 411 740 clocks, at frame 42, vs 1.32e9 at
  frame 2617 before), and `of` is 138.8 M for 3000 frames = 46.3 k/frame, inside the
  healthy band (the storm-free arms in doc 82 sat at 131.0 M for 2700 frames =
  48.5 k/frame).
* The A/B is clean: the same binary with `SNESRECOMP_WIDTH_HANDOFF=0` storms again
  (`[brk] ... at $C1:4E71`, 1.316e9 delta at f2617), so the repair is the cause of
  the change, not the rebuild.
* **But the leg still fails the gate**: 8 `[brk]` lines remain, at a DIFFERENT PC -
  `[brk] architectural BRK at $C3:0567 (m=1 x=1 e=0 sp=$15E4)` first seen right
  after `fclk f=853`. The census names the repair that produced it - the only one in
  the leg:
  `[width_handoff] f=854 entry=$C30D87 live=m0x0 rows=2 (derived) mismatch=1
  repaired=1 ambiguous=0 recomp=interp@$C30D87 S=$15E4`
  i.e. at `$C3:0D87` the table records only mx=1 (M0X1), the hand-off carried M0X0,
  the repair forced x=1, and 8 frames of mis-decode followed at `$C3:0567`. The
  repair moved the off-the-rails event instead of removing it, and interpreted work
  went UP (15.1 M -> 17.1 M, 75.0 % interpreted).
* **Verdict on the fix: NOT ACCEPTABLE as it stands.** By the brief's own rule a fix
  that changes behaviour without producing a clean leg is a FAIL, and this is
  reported as one.

### 4.2 determinism

Three independent fix legs agree to the digit on all three counters
(insns 17 053 405 / cycles 104 103 715 / of 138 782 875). Two of three baseline legs
agree and the third differs by 7 351 instructions and 163 819 cycles - the
non-determinism doc 82 measured (loop-count spread 11.3 M over 20 k-frame legs) and
which the fix removes along with the storm.

### 4.3 no regression on the storm-free saves

| save | before (exe-base) | after (exe-fix) | width_handoff |
|---|---|---|--:|
| ff6save01Perfect_NarsheMines-GodMode-s1 @2900 | insns 5 091 986 / cyc 18 492 098 / of 135 492 520 (13.6481 %) | **identical** | 0 |
| ff6save14Perfect_Blackjack-s1 @2900 | insns 6 991 611 / cyc 26 124 671 / of 141 085 901 (18.5169 %) | **identical** | 0 |

`out/before-healthy` vs `out/fix-healthy`; the gate is silent on both (0 brk, 0 cap,
rc 0). The repair never fires there, so those legs are unchanged by construction.

### 4.4 not finished when the wall budget ended

`corpus15-base` (15 saves @3000, exe-base) was running; `corpus15-fix`,
`fix-s04-r2` and `fix-pc-r2` were queued behind it in `run-proofs.sh`
(`logs/proofs.status` is the append-only log; the battery is idempotent - rerun
`bash <tree>/romhack-exp/handoff-width/run-proofs.sh` after editing
`fw-fix`). Measured at 3000 frames, the two controls the brief names behave as
follows, and the difference matters:

* `ff3_save04-s1` @3000 is **clean on both binaries** (rc=0, 0 `[brk]`, 0
  `[interp_cap]`) and **bit-identical three times over**
  (`insns=22941243 cycles=78224677 of 148309741` in `corpus15-base`,
  `corpus15-fix` and `fix-s04-r2`). Its 20 k arm-F leg does storm (brk=8), i.e. on
  that save the storm starts after frame 3000.
* `ff6save20Perfect_PheonixCave-s1` @3000 on exe-fix (`fix-pc-r2`) has the healthy
  ruler (`of` 146 152 185 = 48.7 k cycles/frame) but **rc=4 - a `[brk]` remains**, so
  it does not yet reproduce cleanly. Its 20 k arm-F leg storms (brk=8).

So `ff3_save04` is a pass on every count (unchanged to the digit, reproducible) and
`PheonixCave` is not; it is reported as a failure of the fix rather than rounded
away. The saves that must not move at all (`NarsheMines-GodMode`, `Blackjack`) are
byte-identical, see 4.3 and 6.

---

## 4.5 Three more forms of the repair, each built and measured

The acceptance criterion is 0 `[brk]` at any PC on `ff6save17Perfect_DarillsTomb-s1`.
R1 (§3, §4.1) met the "storm gone" half and failed that, because its single derived
repair at `$C3:0D87` (f854) manufactured a new mis-decode. Three follow-ups, each one
build + the same leg set, on the same binary tree (`fw-fix`), each superseding the
previous:

| form | exe sha | what decides the width | save17 result |
|---|---|---|---|
| R1 derive-from-table | `98db68ea…` | the resume table's single row at the entry PC | `of` 138 782 875, det. x3, but 8 `[brk]` at `$C3:0567` |
| R2 = R1 + "only a published PC" | `4f46ce74…` | R1, and the entry PC must equal the published resume PC | **byte-identical to R1** (`insns 17 053 405 / cycles 104 103 715 / of 138 782 875`, brk=8): the `$C3:0D87` entry *is* the published resume PC, so the narrowing excluded nothing |
| R3 pairing | `4330d802…` | the widths published **with** the PC (`s_lle_resume_mx`, `s_lle_unwind_mx`) | fires at **frame 3**: `entry=$C500A3 live=m1x0 paired=m1x1 REPAIRED` → `[brk] at $C5:00BA` and then `$00:0007`; the leg degrades to 99.93 % interpreted (`insns 18 228 621`, `of` 115 441 209) and is bit-identical across its two runs. **Worse than R1.** |
| R4 = R3 + provenance gate | `5a153600…` | the pairing, but only when it came from a **deadline unwind** of a compiled frame | **fires on nothing**: 0 `[width_handoff]` lines in the leg, so the original storm returns (`[brk] at $C1:4E71`, brk=8, cap=3) and the three legs are `of` 346 560 951 / 350 329 913 / 349 161 738 - three different numbers, i.e. save17 is non-reproducible again exactly as it is on the unpatched binary |

`ff3_save04-s1` stays clean and unchanged on R4 (22 941 243 / 78 224 677 /
of 148 309 741, rc=0), and `ff6save20Perfect_PheonixCave-s1` produces byte-identical
numbers under R1 and R4 (14 581 308 / of 146 152 185) because neither form ever
repairs it: that save's hand-offs are all ambiguous or unpaired.

R3's failure is the informative one and it is the reason R4 exists. Pairing the PC
with the widths of whoever published it is right for the defect in section 2 - the
deadline unwind of `sub_C14B1A_M1X0` publishes `$C1:4E6A`, and the widths in the
CpuState at that instant are M0X0 (independently confirmed by the very next frame's
interrupt frame: `[diag_irqframe] f=2616 push_at=$C14E6A P=05 m=0 x=0`) - but most
publishers suspend a PC the *interpreter itself was executing*, where the state being
suspended is exactly the state to resume with. `interp_bridge.c` has 17 such publish
sites; treating them all as authorities rewrote a healthy width at frame 3. So the
repair is now gated on the one provenance whose widths are provably the publisher's
own: the sites that hand a *compiled* frame's continuation outward
(`INTERP_RESUME_SITE_DEADLINE_UNWIND`, and an armed unwind whose
`s_lle_unwind_is_deadline` is set - the frame-2615 case reports `deadline=1`).
Everything else is counted (`lived_ok=`) and left alone.

## 4.6 Why the two false positives are false positives - the ROM bytes

Read straight out of `romhack-1.7.sfc` (ExHiROM, `$C0+n:addr` → file offset
`n*0x10000 + addr`):

    $C1:4E6A  off=0x14E6A  [bytes removed]
    $C3:0D87  off=0x30D87  [bytes removed]
    $C3:0567  off=0x30567  [bytes removed]
    $C5:00A3  off=0x500A3  [bytes removed]
    $C5:00BA  off=0x500BA  [bytes removed]

* `$C1:4E6A`: `STA $56D5,Y / INX / INX / CPX #$0040 / BNE …`. At X=0 `CPX #$0040`
  is 3 bytes (`C0 40 00`) at `$4E6F` and the branch returns to the loop head. At X=1
  the same bytes are `CPX #$40` (2 bytes), so the next fetch is `$C1:4E71` = the
  immediate's high byte `00` = **BRK**. This is the only one of the sites where the
  width changes an *instruction length*, which is why it is the one that can put PC in
  the middle of an operand.
* `$C3:0D87` (R1's false positive): `TCS / LSR A / LSR A / LSR A / CLC / ADC $E7 /
  STA $F3 / SEP #$20 / RTS`. `TCS` is M-width-sensitive: at M=0 it moves 16 bits of A
  into S, at M=1 only 8 and forces S into the `$01xx` page. R1 forced M=1 here because
  the table's only row at this PC is M1X0 - and the guest, entering at M0X0, was doing
  a 16-bit stack transfer that its own continuation depends on. Corrupting S is exactly
  what puts the following `RTS`/`PLA` chain off the rails; the run then reaches
  `$C3:0567`, whose first byte is `00` = BRK. So the table row is not a statement about
  the continuation, and this byte sequence shows *how* wrong it can be.
* `$C5:00A3` (R3's false positive): `CMP $2140 / BNE -5 / INC A / XBA / INX / CPX $1C
  / BNE … / XBA / XBA / INC A` - a poll loop with no width-sensitive instruction
  *length*. Whatever the widths, execution here is self-consistent; R3's rewrite of X
  changed the index semantics of the surrounding code and, some instructions later, the
  run reached `$C5:00BA`, whose first byte is `00` = BRK. (The byte-level claim is for
  `$C1:4E71` only; for these two sites the evidence is the log ordering - the repair
  line and the first `[brk]` in the same frame, absent in the un-repaired run.)

## 4.7 The publish provenance, read off the resume ring

The diag build logs every write to the two PC slots with the site name and the widths
in the CpuState at that instant. At the storm entry (`out/diag-s17-all`, f=2617,
`entry=$C14E6A m=1 x=1 S=$15AE depth=2`) the last 12 writes are:

      f2616   yield_primitive unwind_arm     $000000 -> $C10318 sp=15B0 depth=1 sched=0 mx=m1x0
      f2616   yield_unwind    unwind_consume $C10C17 -> $C10318 sp=15B0 depth=1 sched=0 mx=m1x0
      f2616   yield_primitive unwind_arm     $000000 -> $C10391 sp=15B0 depth=1 sched=0 mx=m1x0
      f2616   yield_unwind    unwind_consume $C10C1A -> $C10391 sp=15B0 depth=1 sched=0 mx=m1x0
      f2616   yield_primitive unwind_arm     $000000 -> $C1034D sp=15B1 depth=1 sched=0 mx=m0x0
      f2616   yield_unwind    unwind_consume $C10C1D -> $C1034D sp=15B1 depth=1 sched=0 mx=m0x0
      f2616   yield_primitive unwind_arm     $000000 -> $C1045C sp=15B1 depth=1 sched=0 mx=m1x0
      f2616   yield_unwind    unwind_consume $C10C20 -> $C1045C sp=15B1 depth=1 sched=0 mx=m1x0
      f2616   yield_primitive unwind_arm     $000000 -> $C127B2 sp=15B1 depth=1 sched=0 mx=m1x0
      f2616   yield_unwind    unwind_consume $C10CC6 -> $C127B2 sp=15B1 depth=1 sched=0 mx=m1x0
      f2616   yield_primitive unwind_arm     $000000 -> $C15526 sp=15B1 depth=1 sched=0 mx=m1x0
      f2616   yield_unwind    unwind_consume $C10CF4 -> $C15526 sp=15B1 depth=1 sched=0 mx=m1x0
    [diag_entry] recomp=interp@$C14E6A P=35

Three things follow, and they are what shapes the final form of the fix.

1. **None of these writes is `$C14E6A`.** They are the NMI handler's own compiled
   frames (`$C1:0318`, `$C1:0391`, `$C1:034D`, `$C1:045C`, `$C1:27B2`, `$C1:5526`)
   arming and consuming unwinds at `sp=$15B0/$15B1`. The resume slot still holds the
   value published at f2615 - `$C14E6A`, from the deadline unwind of
   `sub_C14B1A_M1X0` (`[trap-yield] f2615 resume=$C14E6A … deadline=1`). So the PC the
   host resumes at is not the handler's continuation at all: the handler's frames moved
   the unwind slot, the deadline unwind of the interrupted frame moved the resume slot,
   and the CpuState widths follow neither.
2. **The widths riding on the ring rows are the handler's** (`mx=m1x0`, and one `m0x0`
   for the `$C1:034D` frame - the handler does change its own widths). Any rule of the
   form "take the widths from the CpuState/ring at the last write" therefore picks up
   the wrong context unless it is restricted to the write that published *this* PC.
3. **Which is why the gate is on provenance, not on recency.** R4 accepts a rewrite
   only when the entry PC equals the resume PC *and* that resume PC was written by
   `INTERP_RESUME_SITE_DEADLINE_UNWIND` - the site that moves a suspended compiled
   frame's continuation outward - or by an armed unwind with
   `s_lle_unwind_is_deadline`. That is precisely the `$C14E6A` case, and by
   construction not the frame-3 `$C500A3` case (published by the interpreter suspending
   its own execution) nor the `$C10318`-family handler frames.

Note also `sp=$15AE` at the storm entry versus `sp=$15B0/$15B1` on the handler's ring
rows: the interrupt frame the driver pushed at f2616 is still on the stack when the
handler's run ends and the next entry is taken. The orphaned frame is the deeper defect
(section 5) and R4 does not claim to fix it - it only stops the host from running the
resumed instruction at a width it was never published with.

## 4.8 Why R4 repairs nothing - the two resume-PC copies

R4 was meant to accept the `$C1:4E6A` hand-off and reject the `$C5:00A3` one. It
rejects both, and the reason is a second copy of the same value:

* The frame driver snapshots the continuation once per frame into its own static
  (`beam_frame_driver.c:72 update_resume_pc()` reads `interp_bridge_lle_resume_pc()`,
  and `:228`/`:249` then push/run `s_resume_pc`).
* The bridge's `s_lle_resume_pc24` keeps being written during the interrupt-handler
  run that follows. The ring log at the storm entry counts **3 170 001 writes** in
  total, and its last 12 (section 4.7) are the handler's own frames at `$C1:0318`,
  `$C1:0391`, `$C1:034D`, `$C1:045C`, `$C1:27B2`, `$C1:5526`.

So at the moment of the entry, `interp_bridge_lle_resume_pc() != $C14E6A` even though
the driver is entering precisely the continuation it published at f2615: the identity
test in R2/R4 can only see the stale-by-then global, and a gate built on it is
un-satisfiable for the case it exists to fix. (R2 got its `repaired=1` a different way:
its rule was table-derived, so it did not need the identity test to be right - it fired
on `$C3:0D87` at f854, which diverted the run before frame 2615 was ever reached.)

**The fix therefore has to move the pair into the hand-off itself, not look it up at
the far end.** Concretely: `update_resume_pc()` keeps `(pc, mx)` together (the same
`s_lle_resume_mx` this patch already publishes, or better: `interp_bridge_lle_resume_pc2()`
returning both), pushes the interrupt frame with the paired widths, and passes the pair
to `_interp_run_core` as the entry's width - so no reconciliation is needed inside the
run entry at all. The width then never disagrees by construction, and the repair becomes
an assertion (`[width_handoff]` prints only when the pair and the state still disagree)
instead of a rewrite. That is the change I would make next, and it is bounded:
`beam_frame_driver.c` (3 sites) + one accessor + the interrupt-frame push, and the gate
plus the four counter families this patch already emits are the instrument that says
whether it worked.

---

## 5. What the measurement says the real fix is

(Superseded in one respect by 4.8: form 1 below was tried as R3/R4 and
neither could reach the case - the pairing has to be carried into the entry, not
looked up there.)

`derive-from-the-resume-table` is a proxy, and `$C3:0D87` proves the proxy can be
wrong: the table records the widths the static pass *proved reachable*, which for a
PC entered from an interrupt or a non-local transfer is not the same set as "the
widths this continuation has". The evidence in section 2 points at the actual
invariant instead: **the published resume PC and the widths must be written and read
as one pair.** The two concrete forms, both of which the ring data supports:

1. Carry the widths with the resume PC: `lle_resume_set()` / `lle_unwind_arm()`
   record `mx` (the ring already does, diag-only) next to `s_lle_resume_pc24`, and
   `cpu_push_interrupt_frame_at` / the slice entry restore that pair instead of the
   CpuState's current M/X. Where no pair was recorded, the entry is REFUSED (the run
   does not start there) - that is the census worth having: `mismatch=1 repaired=1`
   per 3000-frame save17 leg today, on `$C14E6A` and `$C30D87` only.
2. Fix the frame that breaks the pairing: the NMI-handler slice of frame 2616 ends
   with its interrupt frame still on the stack (`sp=$15AE` at the first BRK is
   exactly that frame's level) and its `P` unrestored, while `s_resume_pc` still
   names the interrupted instruction. A handler slice that ends at a deadline must
   either resume *its own* continuation (publish it) or unwind the frame it was
   given; leaving both the PC and the frame stranded is what makes any downstream
   width "wrong". That is the larger change and it will move every storming save's
   numbers by construction.

The detector in section 1 is what makes either change reviewable: it turns today's
corpus from "14 legs, rc=0" into "14 legs, FAIL", so a fix cannot be declared while a
`[brk]` or an `[interp_cap]` is in the log.

---

## 6. The wider story corpus - per-save before/after (added when the battery finished)

`run-proofs.sh` completed (`logs/proofs.status` ends `ALLPROOFSDONE`). All 15 story
saves @3000 frames, corpus config, exe-base vs exe-fix (`out/corpus15-base`,
`out/corpus15-fix`). `of` = total emulated CPU cycles; healthy is ~46-49 k/frame, so
~140 M for 3000 frames. `MISSING` = the leg never produced a stats line in either arm
(three of these saves are multi-hour in the storming arm and were cut by the 90 m
guard on both binaries alike); it is not a difference between the arms.

| save | base insns | base of | base rc/storm | fix insns | fix of | fix rc/storm |
|---|--:|--:|--:|--:|--:|--:|
| ff3_save01-s1 | 5 609 982 | 143 671 934 | 0/0 0 | **5 609 982** | **143 671 934** | 0/0 0 |
| ff3_save02-s1 | 20 760 951 | 148 603 780 | 0/0 0 | **20 760 951** | **148 603 780** | 0/0 0 |
| ff3_save03-s1 | 20 923 042 | 149 375 727 | 0/0 0 | **20 923 042** | **149 375 727** | 0/0 0 |
| ff3_save04-s1 | 22 941 243 | 148 309 741 | 0/0 0 | **22 941 243** | **148 309 741** | 0/0 0 |
| ff3_save05-s1 | 7 884 568 | 146 557 980 | 0/0 0 | **7 884 568** | **146 557 980** | 0/0 0 |
| ff6save01Perfect_NarsheMines-GodMode-s1 | 5 255 487 | 140 179 140 | 0/0 0 | **5 255 487** | **140 179 140** | 0/0 0 |
| ff6save14Perfect_Blackjack-s1 | 7 113 792 | 145 488 907 | 0/0 0 | **7 113 792** | **145 488 907** | 0/0 0 |
| ff6save11Perfect_Vector-s1 | **2 109 152 734** | **13 930 783 127** | 4/8 96 | **11 174 730** | **350 489 080** | **0/0 0** |
| ff6save17Perfect_DarillsTomb-s1 | 15 106 052 | 342 450 060 | 4/8 3 | 17 053 405 | **138 782 875** | 4/8 0 |
| ff6save24Perfect_DomaCastle-s1 | 356 189 966 | 2 553 356 331 | 4/8 96 | 356 189 966 | 2 553 356 331 | 4/8 96 |
| ff6save28Perfect_KefkasTower-s1 | 11 499 294 | 159 825 475 | 4/8 3 | MISSING | - | -/0 0 |
| ff6save29Perfect_FinalBattle-s1 | MISSING | - | -/0 0 | 5 060 765 | 142 735 812 | 0/0 0 |
| ff6save03/09/20 (SouthFigaro, Zozo, PheonixCave) | MISSING both arms | | | MISSING both arms | | |

Extra single-save legs: `fix-s04-r2` = `ff3_save04-s1` again on exe-fix, **identical to
both corpus arms** (22 941 243 / 148 309 741, rc 0) - a reproducible, untouched,
gate-clean leg. `fix-pc-r2` = PheonixCave on exe-fix: 14 581 308 insns /
of 146 152 185 = **48.7 k cycles/frame, the healthy ruler**, but rc=4 (a `[brk]`
remains).

What this table says:

* **No regression.** The seven saves whose legs are clean on the baseline are
  **identical to the digit** on the fixed binary, and the `[width_handoff]` census does
  not appear in any of their logs - the repair never fired, so they cannot have moved.
* **The storm's cost is real and the repair removes it where it fires.**
  `ff6save11Perfect_Vector-s1` goes from a 2 109 152 734-instruction, 13.9 G-cycle
  runaway to 11 174 730 / 350 M and a **clean rc=0 leg** - its log shows exactly one
  derived repair: `[width_handoff] f=1950 entry=$C14E6D live=m1x1 rows=1 (derived)
  mismatch=597 repaired=1 ambiguous=596` - the same copy loop as save17, one
  instruction later. `ff6save17Perfect_DarillsTomb-s1` loses the whole storm
  (`of` 342 M -> 138.8 M, `[interp_cap]` 3 -> 0) but keeps 8 `[brk]` lines at
  `$C3:0567`, introduced by its own repair at f854.
* **The ambiguity guard earns its keep.** The recurring bank-C2 hand-off
  (`entry=$C24781 live=m0x0 rows=14`) is reported as `no single width ... left alone`
  thousands of times per leg (ff3_save01: `mismatch=1024 repaired=0 ambiguous=1024`;
  Doma: `mismatch=4096 repaired=0`), which is why the healthy legs are untouched.
  Without that guard the "derive" rule would rewrite the guest state of nearly every
  leg - the failure mode the brief forbids.
* **DomaCastle is unmoved** (356 189 966 / 2 553 356 331 on both binaries): its storm
  is fed only by ambiguous hand-offs, so the repair refuses there and the leg costs
  the same. That save is the clearest evidence that the width pairing is not the only
  thing keeping these legs off the rails.

* **`ff6save17` determinism, four legs.** `fix-s17-r1/r2/r3` and `corpus15-fix` are
  four independent runs of that save on exe-fix and all four report
  `insns=17053405 cycles=104103715 of 138782875`; the same save on exe-base gave
  15 099 660 / 15 099 660 / 15 107 011 / 15 106 052 over its four legs.

**Overall verdict, unchanged by the wider table: the detector is done and the site is
measured; the derive-from-table fix is a real improvement (one save turned clean, one
lost the whole storm, zero regressions) but is NOT a complete fix and must not be
shipped as one - save17, PheonixCave and DomaCastle still print
`[brk] architectural BRK`, and on save17 the remaining BRK is the repair's own doing
at `$C30D87`. Section 5 states the two changes the evidence points at; the gate in
section 1 is what makes either of them reviewable.**
