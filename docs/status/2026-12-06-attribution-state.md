# Pacing-divergence attribution and the band watch: state at 2026-12-06

## The `$7E:0630` latch divergence has no sampling-instant cause

The PPU-beam latch at `$7E:0630` — written once per frame by the field-loop tail at `field/reset.asm:153-168` —
diverges by a stable **+3 H-counter units, dV = 0**, reproducible across runs and independent dump sets
(`dumps_sc400` from a second run agrees). `docs/research/42` §24.19 left one host-free candidate: that the AOT
tier answers a beam read at a different instant than the bridge. **Tested and refuted** (§24.22): both tiers back
the transfer's pre-charge out of the instruction clock before the hardware read, publish the same access lead, and
sample at `rtl_cpu_master_now() + lead` — **offset 0 master clocks**. The bracketing that does this was added
after MMIO reads without it put the game one frame out of step, so it is the fix for a different divergence.

What remains is a **ledger-content** question: whether the emitter charges a fetch/operand/internal amount the
bridge does not. That is bounded at ~24–36 masters for a 3-byte opcode, the right order for a small constant
offset. A static audit of the emitter's charge split and a host falsification test (`PACELOG` vs `CYC_WATCH`) are
in flight.

## The band write watch (decision 0030 rule 4) is merged and pinned

The merge request on the framework fork took the contiguous-band write watch into `main` as `e4239cf5`; `external.pins`
is re-pinned and `port/gen.lock` re-recorded (`tools/gen-lock-check.sh`, 14/14). The band gives rule 4 a single
launch for `$15D0–$15FC`, which the 8-slot exact table cannot watch. It has **no real-game run yet**, so rule 4
remains unsatisfied; the band run and the armed/unarmed purity control in band mode are next.

## One inherited claim is corrected

The assertion that the stack cannot be in the band — "the 65816 stack pointer is 8 bits", placing the hardware
stack at `$DB:0100–$01FF` — does not hold. `field/reset.asm:16-18` clears emulation mode (`clc` / `xce`) with
`longi` before `ldx #$15ff` / `txs`, so `S` is 16-bit, the stack page is `$15` (inside the band), and the
hardware stack is always bank `$00`, so `$DB:01xx` is not a stack address at all. The measurement that
`$7E:0100–$01FF` reads zero therefore tests the wrong page. Recorded as contested in `docs/research/45` §6 and
`docs/decisions/0030`; the band run discriminates, because a CPU push writes without passing the interpreter's
store helper.

## Static band writers

Only two of the band's 45 bytes have a concrete store in the authority — `$15E9` and `$15ED`, the HP/MP high
bytes at `battle/equip.asm:81` and `:74` — with indexed reads at `$15DB`/`$15EB`/`$15F5`/`$15FB`, no reference to
`$15DF` anywhere, and **30 bytes UNCHECKED**. Note that `battle/equip.asm` indexes a `$15DB` base with stride
`0x25`, so the watched bytes `$15DC–$15DF` are character-record 0 offsets +1..+4 — live state, not residue.

## ARM64 three-way leg in flight

Building on a build host (87→88%, past the point where the previous attempt stopped silently). A detached watcher runs
6,600 / 100,000 / 885,173 frames at stride 600, offset 212 on the `erokky_full` corpus, and a detached collector
pulls the outputs and runs `tools/idcmp.py` against `run-native-full.out` and `run-wasm-885k.out` (1,475
checkpoints each). The repo's older ARM64 capture is **not** comparable: it used the `erokky_72k` corpus (465
events against 8,976), so it agrees with native at f=600 and diverges from f=1200 purely by input.
