# 07 — Why the AOT build takes one fewer lag frame than the interpreter (cycle accounting)

Date: 2026-12-02. First analysis (local model) from `interp816.c` and `recompiler/v2/*.py`.
The lead agent verified the mechanism against the code and **corrected the magnitudes** (12 master
cycles for WRAM were used first; the real figure is 8).

## Verified mechanism
- **AOT** (`recompiler/v2/emit_function.py:2259-2270`): each basic block charges
  `cycles += static_cpu_cycles` and `master_cycles += static_cpu_cycles × code-region speed`
  (`_block_speed` → `runtime_code_speed(pc)`). Per the emitter's own comment, that is
  "CPU cycles x code-region speed". The block-move loop (`codegen.py:2770-2771`) charges
  `7 × speed_expr` per byte with the same code-region speed.
- **Interpreter** (`interp_bridge.c:2745-2751`): `master = s_interp_bus_master + internal_cycles × 6`.
  Every bus access is charged at its real memory speed (FastROM 6, WRAM/SlowROM 8, slow I/O 12).
- FF III runs from FastROM, so AOT charges **every** cycle at 6, including WRAM data accesses
  that cost 8: a **−2 master clocks per WRAM data access** undercharge. A block move (2 data
  accesses per byte) is undercharged ~4 of ~46 master clocks per byte, about 9%. Loops of WRAM-heavy
  decompression are undercharged similarly. That is enough to fit work into a frame the hardware
  (and the interpreter) would overrun, i.e. one fewer lag frame. This matches the measured skew
  (docs/status: AOT one game frame ahead after the post-New-Game load).

## Other differences the first analysis listed (lower impact, not yet verified)
- `(dp),Y` page-cross penalty not charged by AOT ("left as a measured residual" in the emitter).
- Width changes inside a block: the static block cost uses the entry M/X.
- Interrupt entry 7 vs 8 cycles in native mode.

## Fix options (framework / emitter work, framework fork)
1. Charge data accesses at their real speed in AOT: a static +2 per access for operands provably in
   WRAM (`$7E/$7F`, or `$0000-$1FFF` in banks `$00-$3F/$80-$BF`), and a runtime check for
   DB/D-relative operands.
2. Cheaper approximation: a per-title calibration factor for WRAM-heavy blocks. Rejected: it hides
   the error instead of modelling it.
Gate for any fix: the scripted New Game co-sim (AOT vs LLE) without the lag-frame skew.

## Second opinion (2026-12-02) and verification
- The second analysis **independently** names the same primary cause (data accesses charged at code-region
  speed) with the correct magnitudes (+2 per WRAM access, +6 per SlowROM access), so the two analyses agree.
- The second analysis's claim that AOT misses the "+1 for every 16-bit indexed read" is **wrong**: the static
  table already charges it (`recompiler/snes_cycles.py:260-269`, "Indexed reads pay the
  address-indexing cycle whenever X=0"). The dynamic page-cross check in `emit_function.py:178-190`
  applies only to the 8-bit-index case.
- Still to verify: hardware NMI/IRQ entry cost on the AOT path (second analysis: AOT charges none; first: 7 vs 8),
  and whether DMA stall time is charged identically on both paths.
