# C2 — entering the reset vector / a snapshot resume compiled (analysis + patch proposal)

Read-only, 2026-12-11. `external/snesrecomp` == fork worktree `snesrecomp-rampack` @ `21fd2a24`
(`diff -q interp_bridge.c`: identical). Evidence: `build/levers/cap885-c9pk28s18/finalfantasyiii/*.json`
(8 manifests, 208 `costs[]` rows = 924 cyc, one identity: program `0c352275`, generation `39fad210`,
build `6b457468`) joined per PC against `port/src/gen/dispatch_v2.c` (`g_dispatch_table` +
`g_aot_resume_table`) and the generated bodies.

## 0. Attribution — (b) entry routing, not (a) coverage

| cluster | cyc | mechanism | fix |
|---|---|---|---|
| `$C00000-$C0017F` (seg1) | 510 | **not coverage:** a 1-byte handback at `$C0001B` (XCE) drops the resume record, so a 128-boundary walk never re-enters | **P1** |
| `$00FF00-$00FF20` (seg1) | 10 | E=1 prologue: 6 irreducible, 4 recoverable | **P2** |
| `$C0C640-$C0C660` (segs 4,5,7,8) | 60 | start landing did not take the row at `$C0C651` `(2,sub_C0C62B_M1X0,2)` | **P2** |
| `$C30370-$C3039A` (segs 4,8) | 140 | same: `$C30372` row `(0,sub_C30341_M1X0,2)` at live M0X0 | **P2** |
| `$C38EF0-$C38F20` (seg4) | 63 | same: `$C38EFB` row `(2,sub_C38EED_M1X0,2)` | **P2** |
| `$C200CA-$C200CB` (segs 1,2,5) | 50 | PLP `$C200CA` (row exists at live M1X1) + RTL `$C200CB` with **no variant at the restored M1X0** | **P2** (~12) + **P3** (~38) |

**Every** interpreted cost PC except the three E=1 ones sits on a `g_aot_resume_table` row at the
*recorded live widths* (join, all 8 files), so (a)-coverage is exactly one site: `$C200CB`'s M1X0
continuation. Corrections to the steer I was given:

1. **`generic_frame_driver.c:105` is not this title's entry.** FF3 uses the **beam** driver
   (`port/src/game_rtl.c:221`): the quiescent entry is `beam_frame_driver.c:434` (`run_frame`) / `:203`
   (`run_slice_at`), chosen by `snes_beam_frame_driver_exact()`; `generic_frame_driver.c` serves titles
   with no driver of their own (`content_variant.c:170`). c9pk29 §4 cites the wrong driver.
2. **"114 of 128 boot targets have no node" is a node-vs-body error.** A node is an *entry point*;
   coverage is the body: `bank_C0_0019_M1X1` = 106 instructions spanning `C00019..C0010A`, plus
   `sub_C00119_M1X0`; `bankc0_part00_v2.c` emits `L_0053_M1X0`, `cpu_trace_block(cpu, 0xC00053)`…, and
   the resume table has a row per boundary (`dispatch_v2.c:16858+`). c9pk29 §4 says this; §8 denies it.
3. **Empty `exit_mode_set` on a root is expected and inert, not a defect.** Producer
   (`program_analysis.py:99-105`): "*proven multi-mode exit sets for entries whose return paths provably
   disagree on (m,x) … disjoint from `exit_modes`: an exact proof supersedes*" — a sparse, caller-side
   fact, and `grep -rn exit_mode external/snesrecomp/recompiler/ --include=*.py` hits only
   `program_analysis.py` (field + serialise) and `program_emit.py` (manifest write): **no codegen
   consumer**, so it cannot affect entry routing (the guard that matters comes from the CFG,
   `emit_function.py:1044-1062`). Cross-tab: 204 empty sets, 32 on roots, 0 of those in `exit_modes`.
4. **M1X1-vs-M1X0 is not the boot's cause.** The boot ran at the widths the table carries (M1X1
   `$C0001B-$1E`, M1X0 from `$C00020`, M0X0 at `$C00067`), each a block of `bank_C0_0019_M1X1`;
   `exit_mx_variant c00000` (bankc0.cfg:437-438) is `$C0:0000`, which the boot never enters.

## 1. Q1 — the deciding function, and what makes it choose interpreted

`_interp_run_core` (`interp_bridge.c:2513`), from `interp_bridge_run_until_quiescent` (`:4664`) →
`interp_bridge_run_ex2(…, yield_pc=0xFFFFFFFE)`; `auto_quiescent` at `:2521`. Per step, four ordered
gates — the first that hits decides compiled; if none hits, the instruction is interpreted:

1. `aot_resume_take_handback(pc)` (`:3726`): compiled code handed *this* instruction back → interpret
   it once (`handback_prev`, `:3730`).
2. resume record (`:3731-3762`): `s_aot_resume[]` matched on `in.sp == r->s` **and**
   `cpu_dispatch_pc_matches(r->pc, pc)`, then `cpu_aot_resume_fn(cpu, pc, r->entry_mx)`.
3. `AotFrameNote` (`:3763`) — only `steps == 0 && auto_quiescent`.
4. landing (`:3788-3862`): `landing_ctx = nmi_landing && g_snes && (inNmi | (stop_on_rti &&
   sp==s_enter) | (auto_quiescent && loop_landing_on())) && **!in.e**`, and `pc_before ==
   jump_landing`. `jump_landing` is armed at `:2530` (entry PC; needs `nmi_landing &&
   loop_landing_on() && start_landing_on()`) or at `:4080` after an interpreted `JMP/JML/JMP()/
   JML[]/BRA/BRL`, and **cleared unconditionally at `:3863` after every step**.

Lookups: `cpu_dispatch_has_entry` (`cpu_state.c:1496`) is true only for a dispatch row whose
`variant[live mx]` is non-NULL; `cpu_aot_resume_fn` (`:1458`) returns NULL if `s_program_dispatch`
(not set in a stock run: `cpu_select_program` is called only from `program_module.c:59/62`, and the
FF3 host never selects — `common_cpu_infra.c:1284` only reads identity), if `cpu->emulation`, or if
`(pc, live mx, entry_mx)` has no row. **There is no fall-through landing by design**: after an
interpreted instruction the bridge never asks whether the next boundary is compiled — that one rule is
why a single handback costs a whole body.

## 2. Q2 — what the handback does, and what the deliberate skip protects

`interp_tier_dispatch_tail(_ex)` (`:5037+`): `aot_resume_note_handback` (`:1692`, only when
`site == target`) arms `s_aot_resume_skip`; `aot_resume_capture_tail` (`:1702`) records the frame
chain; `interp_bridge_lle_yield_unwind` returns to the owning bridge frame, which interprets the
target once. The fork states the reason at `:5006-5010`: "*A handback runs its instruction interpreted
on purpose (the resume at a handed-back PC is skipped, or an MMIO handback would loop), so a compiled
entry at that PC is never taken.*" Emitter classes: `emit_function.py:2561` "*unmodeled region-paced
instruction*", `:2588` "*MMIO remains authoritative LLE*", plus the width guard
`cpu_width_guard_continue` (`:1061`, MR-A), which already re-enters compiled where a row exists. So the
skip protects (i) side-effecting/MMIO instructions (re-entering at the same PC would hand back
forever) and (ii) frames whose continuation is compiled for the frame's *entry* widths. It is per-PC
by intent; `:3901-3909` is the mechanism meant to re-enter at the *next* boundary — and it has a hole.

**Boot trace (proves it).** Reset → `$00FF00`, E=1 (`cpu_state_init`, `cpu_state.c:1531-1535`) ⇒
`I_RESET_M1X1` exists (`dispatch_v2.c:5148`, slot M1X1) but is triple-locked at E=1 (`landing_ctx`
`!in.e`; `cpu_aot_resume_fn` `cpu->emulation`; the generated prologue `if (cpu->emulation || (cpu->S
>= 0x1FFB && cpu->S < 0x6005)) … /* native-mode pacing only */`) ⇒ 3 instructions interpreted. The
`JML $C00019` at `$00FF03` arms `jump_landing`; `$C00019` **has** a dispatch row ⇒ landing fires ⇒
SEI/CLC run compiled (no cost rows at `$C00019/$C0001A`) ⇒ `$C0001B` is an *unmodeled region-paced*
handback (XCE: 2 cyc, next recorded boundary `$C0001C`, so length 1 is measured, not inferred) ⇒
discovery `site==target==$C0001B kind=indirect_dispatch reason=missing_entry yielded_hits=1` ✓.
`handback_prev == $C0001B`, so `:3901` should move the record to `$C0001C` — but its test is
`(uint16_t)(next_pc - pc_before) >= 2u`, written for 2-4-byte MMIO ops. **Delta 1 fails ⇒ the record
never matches again ⇒ 128 boundaries / 510 cycles interpreted**, `$C0001B`→`$C00176`.

**Snapshot trace.** A `--load-state` process has no compiled frames, and the producing run cut the
frame *inside the interpreter* (`:2771-2776`: the deadline exit records only `lle_resume_set(pc)`, no
`s_aot_resume` record), so a resume has neither record nor frame note. Its only route to compiled code
is the start landing at `:2530`, which demonstrably did not take rows that exist at the live widths.
Two causes remain candidates and are not separable statically: the arm's coupling to
`loop_landing_on()`, or the one-step window being consumed (§5 discriminator); **P2 removes both.**

## 3. Q3 — what `--load-state` and cold boot leave in the resume-PC state

`beam_frame_driver.c:54 static uint32_t s_resume_pc`. **Cold boot:** `s_resume_pc == 0` ⇒ `booting` ⇒
`s_resume_pc = reset_vector()` = `read_vector(0x00FFFC)` through the guest bus (`:63-67`), plus
`advance_parked(BFD_RESET_CLOCKS)`; the CPU is E=1, M=X=I=1, S=0x01FF, and NMI is deliberately not
delivered on the booting field. **After every slice:** `update_resume_pc()` (`:71-75`) ←
`interp_bridge_lle_resume_pc()` — the site `lle_resume_set` recorded (IRQ-pending / deadline / WAI /
D9). **Snapshot:** `host_main.c:4937 RtlLoadSnapshot` → `snes_beam_frame_driver_state_load`
(`beam_frame_driver_state.c:63-74`) reads `BeamFrameState{magic,size,resume_pc,wai_halted}` (validity
gated by `cpu_pc24_resumable()`), then `RtlLoadExecutionState`; `on_state_loaded` →
`RtlApplyExecutionState` → `interp_bridge_rb_state_load` → `bridge_aot_state_load`
(`interp_bridge.c:1449-1462`) restores `s_aot_resume[]`, the frame notes (re-deriving each `fn` with
`cpu_aot_resume_fn`) and `s_aot_resume_skip`. `GameReset()` (`host_main.c:691`) only touches
blend/`g_reset_clock` here (FF3's `kGameInfo` sets no `on_reset`), so the restored `s_resume_pc`
survives. **The compiled frames are not restorable** — recomp slot stack, `s_aot_landing_slot`, host
C stack — so a resumed process can only enter a body *frameless*.

## 4. Q4 — the change

### P1 `interp_bridge.c` — a 1-byte handback advances its resume record
```diff
         if (handback_prev == pc_before && s_aot_resume_n) {
             const uint32_t next_pc = ((uint32_t)in.k << 16) | in.pc;
             AotResumeRec *r = &s_aot_resume[s_aot_resume_n - 1];
-            if (in.sp == r->s && r->pc && cpu_dispatch_pc_matches(r->pc, pc_before) &&
-                (next_pc & 0xFF0000u) == (pc_before & 0xFF0000u) &&
-                (uint16_t)(next_pc - pc_before) >= 2u &&
-                (uint16_t)(next_pc - pc_before) <= 4u)
-                r->pc = next_pc;
+            /* "Fell through exactly one instruction", not "is 2-4 bytes long": a
+             * 1-byte handback (FF III's XCE at $C0:$001B / $00:$FF02) fell through
+             * by 1 and the range test dropped the record, so the rest of the
+             * compiled boot body ran interpreted. Branch/return opcodes fail the
+             * delta or the sp test; the probe is the take's own lookup, so a record
+             * is never advanced onto a boundary with no continuation (which would
+             * discard it). SNESRECOMP_HANDBACK_CONTINUE=0 restores the 2-4 window. */
+            const uint16_t delta = (uint16_t)(next_pc - pc_before);
+            const int one_byte_transfer = delta == 1u &&
+                (op == 0x40 || op == 0x60 || op == 0x6B || op == 0xCB ||
+                 op == 0xDB || op == 0x00);
+            sync_interp_to_cpu(&in, cpu);        /* live widths for the probe */
+            if (handback_continue_on() && in.sp == r->s && r->pc &&
+                cpu_dispatch_pc_matches(r->pc, pc_before) &&
+                (next_pc & 0xFF0000u) == (pc_before & 0xFF0000u) &&
+                delta >= 1u && delta <= 4u && !one_byte_transfer &&
+                cpu_aot_resume_fn(cpu, next_pc, r->entry_mx) != NULL)
+                r->pc = next_pc;
         }
```
### P2 `interp_bridge.c` — the start landing becomes its own decision
`SNESRECOMP_START_LANDING=0` cannot isolate it today (`:2531` *and* `landing_ctx` need
`loop_landing_on()`), and a first instruction the guards reject consumes the window. Replace the
arming (`:2530-2533`); add the block immediately before the jump landing (`:3829`):
```diff
-    uint32_t jump_landing = ((stop_on_rti && nmi_landing && vector_landing_on()) ||
-                             (auto_quiescent && nmi_landing && loop_landing_on() &&
-                              start_landing_on()))
-                            ? (entry_pc24 & 0xFFFFFFu) : 0xFFFFFFFFu;
+    uint32_t jump_landing =
+        ((stop_on_rti && nmi_landing && vector_landing_on()) ||
+         (auto_quiescent && nmi_landing && loop_landing_on()))
+        ? (entry_pc24 & 0xFFFFFFu) : 0xFFFFFFFFu;
+    /* Start landing (see start_landing_on): enter a compiled body at the run's
+     * entry PC, tried at the first step the guards ACCEPT — an instruction in
+     * emulation mode (the reset vector) cannot land at all, and used to consume
+     * the window before it could be used. */
+    int entry_landing = (auto_quiescent && nmi_landing && start_landing_on() &&
+                         entry_landing_on()) ? 1 : 0;
```
```c
        if (entry_landing && nmi_landing && g_snes && !in.e) {
            sync_interp_to_cpu(&in, cpu);              /* live widths for the lookup */
            RecompReturn (*efn)(CpuState *) = NULL;
            const int live = (int)(((cpu->m_flag & 1) << 1) | (cpu->x_flag & 1));
            const int has_entry = cpu_dispatch_has_entry(cpu, pc_before);
            if (!has_entry && !lle_bounce_target_excluded(pc_before))
                for (int k = 0; k < 4 && !efn; k++)
                    efn = cpu_aot_resume_fn(cpu, pc_before,
                                            k == 0 ? live : (k <= live ? k - 1 : k));
            entry_landing = 0;                          /* one attempt, in native mode */
            if ((has_entry || efn) && !lle_bounce_target_excluded(pc_before)) {
                target = pc_before;
                landing_take = 1;                       /* frameless, as a loop landing */
                if (efn) { resume_fn = efn; resume_entry_s = in.sp; resume_hrv = 0; }
                goto aot_bounce;
            }
        }
```
`handback_continue_on()` / `entry_landing_on()` are the repo's cached-getenv shape, placed next to
`start_landing_on()` (`:1536`); `start_landing_on()` keeps its meaning and `jump_landing` stops
doubling as the start-landing carrier (one mechanism, not two).

### P3 cfg — the one real coverage hole (`port/recomp/bankc2.cfg`)
`$C200CA` is `PLP` (generated `cpu->open_bus = 0x28u`, 4 cyc); it restores M1X0 and the table has
**no** `$C200CB` continuation at live M1X0 (`{0xC200CBu, 3, sub_CC24833_M1X1, 3}` only), so the
`PLP restored widths this path was not compiled for` guard hands back and the `RTL` at `$C200CB`
interprets; `$C200CC`'s only variant is M1X1. Fix with the existing mechanism (the
`exit_mx_variant c00000` shape, `bankc0.cfg:437-438`): record the proven exit widths of the
`PHP…PLP` pair bracketing `$C200CA` (`tools/prove_exit_widths.py`) so codegen emits the M1X0
continuation. Regen only, no runtime change.

## 5. Q5 — risk, and what would prove it

* **P1's exposure.** The skip survives: the handed-back instruction still runs interpreted exactly
  once (`s_aot_resume_skip` untouched); P1 only *moves the record*, and only when the bridge's own
  take-lookup resolves there, so an MMIO handback whose successor has no continuation behaves as
  today. The loop the comment warns about is at the handed-back PC, not the successor. Residual: a
  1-byte handback transferring control to `pc+1` — excluded by the opcode set plus `in.sp == r->s`.
* **P2 enters a body frameless** (`hrv=0`, `entry_s = in.sp`) with no compiled caller in the process —
  the contract `loop_landing`/`nmi_landing` already use, miss continuation at `:4193-4210` included.
  When the guest later RTS/RTLs into an absent caller, control flow is unchanged (the dispatch-miss
  path restores `S`) but the **tier** changes, and tier changes move APU sync points: exactly the
  c9pk25 §2 failure mode. So `of` equality is the gate, not a formality.
* **Gate order (the six).** (1) corpus `of` equality 27 / 15 / 15 on the build hosts that run it, each lever both ways;
  (2) 885k x86 then arm64: 833 → ≈42 with P1+P2 (6 E=1 stub + ~36 `$C200CB`), → ≈6 after P3
  [INFERENCE from the join, not measured]; (3) both co-sims on a build host with the candidate runtime swapped
  in *before* `cosim.sh` (the recorded c9pk25 trap); (4) P3 = regen + node lost/gained compare
  (`dispcmp.py`), then the same gates. Any `of` move on one save = stop: this is not free semantics.
* **One-run discriminator for the (B) cause, no patch needed.** Run seg2's shape (`--load-state
  b110648.sav`, ~200 frames) with `SNESRECOMP_LOOP_LANDING_LOG=0` + `SNESRECOMP_AOT_RESUME_LOG=1`: no
  `land $C200CA` line ⇒ the arm never fired (i.e. the staged runtime lacks MR-B's hunk — cf. c9pk29 §4's
  swap trap, §5's per-run file swap); a line present while still interpreted ⇒ the label lookup. P2
  covers both, and the run also says whether the gated 885k binaries really carry MR-B.
