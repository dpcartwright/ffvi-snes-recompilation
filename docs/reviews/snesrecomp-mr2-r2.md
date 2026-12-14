# Review: snesrecomp MR 2, revision 2 (`d381842`) — from the FF6 project

**Verdict: approve once item 1 is done.** Item 2 is a small non-blocking cleanup.

The four explicit DSP writes are back, and the region now ends at the last member
(`offsetof(sampleRead) + sizeof(sampleRead)`): 33,660 bytes on LP64 and wasm32 alike. That is the
right fix for the width problem. Verified on `d381842`:

- `tests/test_dsp_clock_snapshot.py`: **passes** (failed on revision 1).
- `tests/audio/run_dsp_mix_test.py`: passes, counters identical to main (nonzero_pcm 7133,
  ring_wraps 4).

## 1. Blocking: the netplay digest now folds the output ring

Revision 2 keeps the ring and its cursors in the `dsp_saveload` stream, but `snes_state_digest.c`
still carries revision 1's change: the skip window is deleted and the comments say "dsp_saveload now
ends its region at the ring". It no longer does. So `SNES_DIGEST_PART_APU` (and the master digest on
the FRAME_COMMIT wire) now includes `sampleBuffer`/`sampleWrite`/`sampleRead`. `sampleRead` is
advanced by the SDL audio thread in wall-clock time, so two peers in identical guest state will
report different digests: false desyncs.

The repo's own test shows it. `tests/netplay/rb_state_digest_test.c` (built as in
`tests/run_c_tests.sh`, "rollback state digest"): **PASSED on main `1240d13`, FAILED on `d381842`**:

```
FAIL producer cursor (sampleWrite) is excluded
FAIL consumer cursor (sampleRead) is excluded
FAIL output sample buffer is excluded
FAIL DSP register restore is exact
FAIL digest returns to baseline after restore
FAIL final state matches baseline
```

**Fix:** revert the `snes_state_digest.c` / `.h` part of the MR, i.e. restore main's
`skip_begin`/`skip_end` window, with the window computed from the new region end:

```c
#define DSP_REGION_BYTES     (offsetof(Dsp, sampleRead) + sizeof(((Dsp *)0)->sampleRead) - offsetof(Dsp, ram))
#define DSP_SIM_PREFIX_BYTES (offsetof(Dsp, sampleBuffer) - offsetof(Dsp, ram))
```

(`skip_begin = APU_REGS_BYTES + DSP_SIM_PREFIX_BYTES`, `skip_end = APU_REGS_BYTES + DSP_REGION_BYTES`;
the explicit konDelay/rateCounter/endPending/clk writes follow the region, so they stay folded).
**Acceptance:** `rb_state_digest_test` passes, and `tests/test_dsp_clock_snapshot.py` still passes.

## 2. Non-blocking: stale comments about a "ring-free" layout

The `RTL_SAV_VERSION` 13 comment (`common_rtl.c`), `snes.c`'s `s_saveload_version` comment, and the
`beam-frame-state-v3` comment still describe v13 as "our v11 ring-free DSP region". With revision
2, v13 is "region ends at the last member (no trailing pad; ring included) + the four explicit
fields + the v12 field-parity tail". The bump itself is still needed (the LP64 region shrinks by 4
bytes vs v12), and MIN 13 is fine for FF6, which persists no savestates.

## Impact on FF6

None beyond the above: FF6 gates compare RAM/PPU/cart and per-checkpoint WRAM, never persist
savestates, and do not use netplay. I will repin FF6 to main and re-run its gates after the merge.
