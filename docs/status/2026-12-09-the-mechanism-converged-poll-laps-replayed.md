# The mid-extent mechanism, converged: declared poll laps replayed in the interpreter

Two investigations attacked this from different artifacts and arrived at one mechanism. Measured 2026-12-09.

## The mechanism

**Declared idle-poll laps are replayed in the interpreter.** The interpreted work in the hot
already-compiled owners is **95–100 % interior, not entry-site**:

- `WaitVblank`: `$C00566`/`$C00568` back-edge laps; **`$C00568` alone is 49 %** of the wait's interpreted work.
- `MenuNMI`: 97.2 % interior.
- `game_rtl.c:227-233` sets the declarations (`$C00566`, `$7E7206`, `$C11A26`, plus three sound-driver ack
  PCs behind `!FF3_NO_DEVICE_POLL`), under the guard at line 200.

The declarations, exactly as the file reads: line 200 gates on `FF3_NO_IDLE_POLL`; lines 227-233 declare the
six committed PCs; **line 235 `FF3_IDLE_POLL_C`** adds the capture-top **exit-side** PCs `$C00568`/`$C11A28`;
**line 239 `FF3_IDLE_POLL_D`** adds the **loop-head** PCs `$C00564`/`$C11A24`. The set is capped at **8
distinct PCs** (`interp_bridge.c:255`), which base+`C` exactly reaches — so `D` additionally needs the fork's
cap raised to seat its 9th and 10th. The bridge-side exclusion that keeps the lap interpreter-resident lives
in the **fork's** `runner/src/snes/interp_bridge.c`, **not** in `game_rtl.c` — an earlier note naming
`game_rtl.c:281 bridge_in_idle_poll_lap` was wrong, and `grep` confirms that symbol is not in that file. The
corrected statement of the mechanism is the one tested below.

Independent corroboration, from a different artifact than the arrival census: of 117,765,309 attributed
instructions, **97,071,014 (82.4 %) sit inside an `aot_eligible` node extent** and only **3,646,549** at an
entry PC. That reproduces the census's "the residual is inside compiled functions" conclusion without
sharing its capture.

## The negative result that matters most

A measured A/B — base versus `FF3_IDLE_POLL_C`, same pinned program `b89264651981…` — gave **byte-identical
336,968 instructions**. So **declaring the exit-side poll PC does not change the count.** The cost is the
lap *replay*, not the declaration list. That kills a plausible-but-wrong fix (adjust the declaration set)
and points at the one that works: stop re-entering the lap.

Ruled out, with citations: MMIO tier-down (`docs/research/24` §3.1) and `--aot-resume` (§3.4 — it is
default-on, worth 0.75 points, and does not target these PCs).

## Falsifier, stated and cheap

`SNESRECOMP_AOT_RESUME_LOG=1` would log a push/take at those PCs if they were resume targets, splitting the
mechanism cleanly. It needs an emulator run, so it waits for the memory hold to lift or runs on the x86 measurement host;
the verdict above does not depend on it.

## The lead: the loop head, confirmed on the ROM bytes

An earlier version of this section — and one correction from me — said the back edge targets the
already-declared `$0566`. **That was wrong, and a direct A/B on the ROM bytes settles it.** The guest
instruction at `$0566` is `BEQ` with offset **`$FC` (−4)**, so the branch target is **`$0564`, the loop
head**; the `$C1` pair is identical (`$1A26 BEQ $FC` → `$1A24`). My error was reading a **generated C label**
(`goto L_0566_M1X0`, which is simply where the fall-through from `$0564` lands) as if it were the guest's
branch target.

The committed declarations name the **interior** PC (`$C00566`/`$C11A26`), and the poll detector requires the
declared PC to be **the first instruction of the cycle it recovers** — for a back-edge loop, the head
(`$C00564`/`$C11A24`). That is why the exit-side declaration is inert on the shape the capture measures, and
why the byte-identical `FF3_IDLE_POLL_C` A/B is consistent rather than surprising.

**The pay-off is measured.** With `FF3_NO_IDLE_POLL=1` the boot window's interpreted share rises from
**30.40 % to 81.48 %** (frames 0/926 identical): the wait loop *is* the dominant interpreted work in that
window, and the remaining 30 % is what the poll replay already fast-forwards. So the replay is the mechanism
that removes this class, and declaring the head is what makes it fire.

**What blocks it**: `interp_bridge.c:246` caps `kInterpIdlePollSlots = 8` and the committed set already
occupies the slots, so the heads need the cap raised — a **fork** change
(`external/snesrecomp/runner/src/snes/interp_bridge.c`). Because `snesrecomp/` is inside the core
fingerprint's scope, that means a fork commit, a pin move, and re-recording **both** titles' fingerprints;
the snapshot `abi` segment should not move for a cap change, and if it would, the cost is a reset of every
in-progress room and lobby-visible save and must be reported before shipping.

Two corrections to earlier notes from the same read: `$C00564` is a **2-byte direct-page write** of zero
(`cpu_write8_paced(cpu, 0x00, D + 0x0055, 0)`, `cycles += 3`, two master clocks `0x0564`/`0x0565`) — not a
3-byte load — and the source file's own comment ("`0564 LDA $0055,x`") contradicts its generated body. Code
beats comment, and the comment is the likely origin of the error.

## The declaration road is closed: the replay cannot fire from a compiled entry

A deeper read of the fork's bridge (`interp_bridge.c`) ends the declaration road, and the arguments are
worth keeping because they are not obvious. **Conditions 1 and 2 below are the sufficient argument; condition
3 is corroboration, not an independent necessary condition** — it is inexact both for the lap on which the NMI
fired and for a lap where the NMI fires between the STA and the LDA. The replay lives at `interp_bridge.c:2892-2990`, inside the
interpreter's step loop (`interp_bridge_run_ex2`, `:3374`). For these waits that loop never runs the lap:

1. **The epochs cannot match.** Cycle detection requires `old->volatile_read_epoch == now.volatile_read_epoch`
   (`:2876-2879`), and every read below `$2000` bumps the volatile and continuous epochs
   (`:3580-3585`; `bridge_continuous_read` at `:317` returns 1 for `a < 0x2000`), which the direct-page flag
   read is. The exemption that keeps the declared poll's own read from bumping them (`:3590`) is armed
   **per-step at `:3599` only when the run's PC is the declared PC**. A compiled lap performs that read
   inside `cpu_read8_paced` (`cpu_state.c:799`), **outside the step loop**, so the epochs are never bumped
   for it and the recorded key can never match.
2. **The step loop never executes the lap.** The compiled body loops internally
   (`bankc0_part00_v2.c:11093`, `goto L_0566_M1X0`) and its only exit is the deadline yield
   (`interp_bridge_lle_master_deadline_reached` → `interp_bridge_lle_yield_unwind`, `:1771`), which returns
   `RECOMP_RETURN_LLE_UNWIND_BASE` and unwinds past the caller; `interp_tier_run_call_frame` (`:4890`) then
   sees `s_lle_unwind_active` (`:4902-4905`) and returns UNWIND immediately, so the interpreter run below it
   is **never started** for the lap.
3. **The state key cannot match across laps.** `QuiescentState` is stamped per step (`:2747-2764`) and the
   key requires full CPU equality (`:2870-2878`); the lap's `A` changes every lap — `$0564` writes 0 (so
   `A=0`) and `$0566` reloads whatever the NMI wrote — so `old->a != now->a` exactly when the flag flips,
   which is the transition the replay exists to capture. The `answered` path exists only for `device_poll`
   APU reads (`:2903`, `:2935`).

**Therefore raising the slot cap and declaring the heads does not make them replayable** — the replay does
not run for compiled-entry waits regardless of the declared PC, since conditions 1 and 2 are
entry-mode-independent. Declaring a head changes only the compiled side (`bridge_in_idle_poll_lap`, `:281`),
and is expected to be inert on cost. The cap change alone changes nothing and should not ship.

## The lever that replaces it

**A shape-specialised spin fast-forward in the bridge**, on an existing precedent for the same shape: the
Star Ocean `$00D9` wait at `interp_bridge.c:2578` hard-codes verified ROM bytes (`A5 D9 F0 FC`) and then
fast-charges each lap in a tight loop with IRQ and deadline checks and an inline break when the flag clears —
**without touching the detector or the replay machinery at all**. That path can carry the whole wait inside a
single interpreted step and charge per-lap from the emitted block values — read them from
`bankc0_part00_v2.c:11043-11119` and `bankc1_part00_v2.c:68266-68320`; an earlier revision of this document
quoted a per-lap figure written from memory (202/1552) which its author has since withdrawn and which is
deliberately not repeated here.

**The veto keeps the laps interpreted; the replay exploits that independently.** Declaring nothing else: the
veto is why the wait's laps run interpreted at all, and the replay is what fast-forwards their stable repeats —
it does not *depend* on the veto beyond needing the laps to be in the tier it observes. Removing the veto fires
the resume-into-compiled path (`:3526`) at `0566`/`0568`/`1A26`/`1A28`, and the compiled body's only exit from
a mid-lap resume is its deadline check, which yields `UNWIND` from a caller frame it has already half-consumed.

Crucially, staying inside an interpreted step is what makes it charge-honest: the enclosing step pays the
DRAM refresh for the master clocks the wait elapses, so refresh is neither double-charged nor missed — the
exact property the `hle_func` port could not obtain without a fork export (see the charge wall below). `$C0`
first, per its cost split.



The `hle_func` port is **charge-infeasible without a fork patch**, established statically from the generated
code and the harness:

- The per-lap charges are explicit in the generated bodies — the `$C0` lap is 14 cycles (plus 2 when
  `D.l != 0`) with 8+8+8 master clocks at region speed and `+6` on `D.l`; the `RTS` exit adds 6 cycles, 8
  master and 18 internal (`bankc0_part00_v2.c:11054-11119`); the `$C1` lap is 12+2 (plus 2 on `D.l`) plus 6
  internal and an MMIO-guard branch (`bankc1_part00_v2.c:68266-68315`).
- **Refresh cannot be reproduced by a helper.** `snes_refresh_charge()` is per-line-crossed and
  beam-anchored (40 master clocks). Called from an AOT body it **double-charges**, because the watermark
  advances on the interpreter's own opcodes (`interp_bridge.c:3701` records the charge before the
  instruction; `interp_bridge.c:3582` resets `s_poll_read.count` first). **Not** calling it
  **under-charges**, because the helper never returns to the interpreter and the frame driver's frame-end
  charge uses `master_cycles` only (`beam_frame_driver.c:131`, `advance_parked`, exempt) — so the 40-clock
  stalls are simply missed.
- The interpreter's charge state (`s_refresh_phase`, `g_refresh_charged_upto`) is **not exported**, and
  `snes_refresh_charge` is not reentrant-safe from a nested helper.

Pricing the wait exactly therefore needs a fork change — exporting the interpreter's refresh state, or a mode
in which the interpreter charges a whole wait at once. That is the second reason the replay question above
matters more than it did.

## Consequences

- **The fix for this class is the head declaration plus a fork-side cap raise**, not a port. The poll replay
  is what removes this work (measured: 30.40 % → 81.48 % of the boot window with polls off), the detector
  needs the cycle's *first* instruction, and the heads are not declared because the 8-slot cap is full. That
  is a fork commit, a pin move, and two re-recorded core fingerprints, with the snapshot `abi` segment
  expected to stay put — and if it would move, the cost is a reset of live rooms and saves and needs a call
  before shipping.
- **Declaring the *interior* (`$C00566`) or *exit-side* (`$C00568`) PC is inert** — the exit side was
  measured byte-identical (336,968 instructions with and without `FF3_IDLE_POLL_C`), and both follow from
  the detector's first-instruction rule. The *head* declaration is the change that should fire, and it is
  the pending one.
- **The seven nodeless owners are dropped from config work**, with the evidence per owner: `DoneScroll` has
  only `X=0` proven (`M` unprovable — four leading `JSR`s into `M`-clobbering callees), `BattleLoop` has
  only `M=1` proven (`X` unreachable — its only `X`-immediate sits past a jump the tool refuses to walk),
  and `FieldIRQ`, `FieldNMI`, `UpdateSpriteAnim`, `InitSound`, `WorldNMI` have **neither** width: their first
  instruction is `PHP`/`XCE`, which ends width evidence immediately. A half-width is not a legal
  `entry_mx:M,X` row, so zero rows ship — the normative tool's own refusal is the result.
