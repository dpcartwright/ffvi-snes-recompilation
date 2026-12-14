# 08 — APU handshake polls: exact device-poll replay (design, not yet built)

Status: proposal, 2026-12-02. Framework change (fork `ffvi/dev`), gated like every Phase 3 change.

## Why

After the two idle-poll declarations (`$C0:0566`, `$7E:7206`), the New Game replay interprets 13.8% of
CPU cycles. Tier-2 capture puts about 28% of the remaining interpreted cycles in the sound driver's
acknowledgement waits:

```
sta hAPUIO0          ; command to the SPC700
@01b5: cmp hAPUIO0   ; $C5:01B5  wait for the echo
       bne @01b5     ; $C5:01B8
```

(also `$C5:06AF`, `$C5:00A3`, and the `WaitTfrSPC` / `TfrSamples` transfer loops).

## Two approaches that do not work

- **Compiled port reads** (`paced_mmio = "writes+apu"`, tried 2026-12-02): share 13.8% → 12.7%, but
  AOT~LLE fell to 99.96-99.99% after the title. The interpreter reads `$2140` at a bus cycle inside
  the instruction (`bridge_timing_bus`) and flushes the SPC's pending time there (`bridge_apu_flush`).
  A compiled read syncs at a different clock, so a handshake can complete one lap earlier or later.
- **The existing idle-poll replay**: by design it refuses any lap with a volatile read, so an APU
  port poll never qualifies (docs/IDLE_POLL.md guard 3).

## Proposal: replay with a live port read

Extend the idle-poll replay (`interp_bridge.c`, quiescent ring) with a second class of declared
poll: one whose only volatile read is an **APU port read by the declared instruction**.

Recording (already there): per step, the state, `idle_cost[e]` (cycles, master clocks, open bus).
Add per step: the master-clock offset of the port read inside the step (from the progressive bus
timing), its address, and the value read in the recorded lap.

Replay, per lap step `e`:
1. Step cap and deadline checks, as now.
2. If `e` is the port-read step: add the master clocks up to the read to the APU pending time, call
   `bridge_apu_flush` exactly as the interpreted read does, then read the port. If the value differs
   from the recorded one, stop **before** this step: restore the recorded state for step `e` and
   continue interpreting (not yield). The flush is idempotent at the same clock, so the interpreted
   re-read sees the same value.
3. Otherwise charge `idle_cost[e]` as now.

Guards: all existing ones, except that guard 3 allows exactly one volatile read per lap, an APU port
read by the declared PC. No write in the lap (so no port write is skipped). No HDMA/IRQ change.

## Gate plan

Unit: a bridge test with a stub SPC whose echo arrives after N master clocks; replayed and
interpreted runs must end with identical CPU cycles, master clocks, open bus and SPC clock.
Port: frames 2,401/2,401; three-way replay 100.00%; scripted New Game co-sim with `--compare`
including `apu` (the default compare set excludes the APU, which would hide a one-lap drift until it
reaches RAM); hour TAS AOT vs LLE.

Expected gain: about 28% of the remaining interpreted cycles (13.8% → about 10% on the New Game
replay), more in battle-heavy play, where the earlier hour run was 46.6% interpreted.
