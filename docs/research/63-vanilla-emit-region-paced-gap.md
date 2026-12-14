# 63 — Vanilla emit under `--region-paced`: open-bus fetch asks for RAM

**Status:** latent emitter gap, reproduced and refuted-fix, not fixed. Discovered 2026-12-12 while
investigating why the *vanilla* config fails to emit (the romhack cfgs emit clean).

## Symptom

Emitting the vanilla config with `--region-paced` dies:

```
File ".../recompiler/v2/emit_function.py", line 2582, in emit_function
    _fetch_last = rom_offset(bank, (_insn.addr + _insn.length - 1) & 0xFFFF)
File ".../recompiler/snes65816.py", line 153, in rom_offset
    assert canonical_bank >= 0x40 or addr >= 0x8000, (
AssertionError: address $03:0000 is not in a HiROM ROM window
```

## Cause

The `region_paced` block emits, per node, an `open_bus` line recording the last fetched byte:

```python
_fetch_last = rom_offset(bank, (_insn.addr + _insn.length - 1) & 0xFFFF)
src.append(f'    cpu->open_bus = 0x{rom[_fetch_last]:02X}u; /* last opcode/operand fetch */')
```

`rom_offset(bank, addr)` maps a bank + 16-bit address to a ROM byte. Under HiROM, banks `$00–$3F`
have ROM only at `$8000–$FFFF`; below `$8000` they are RAM, and the assert at
`snes65816.py:153` deliberately refuses. Node `$03:F5A5:M1X1` walks to the `$03:0000` boundary byte
(it mirrors `$43:002B`), so `rom_offset($03, $0000)` asks for a ROM byte that does not exist.

## Fix attempt 1 — REFUTED

A one-site mirror-aware guard (`is_materialized_rom_address(bank, addr)`, the predicate the analyzer
already uses at `program_analysis.py:1175,1454`) at `emit_function.py:2582`:

- **Works for `$03:F5A5`**: emits 25,237 lines, `sha256=ebd5cb219011bffb…`; the already-working
  nodes `00:8000`, `40:8000`, `C2:9000`, `43:8000` are byte-identical before/after.
- **Does not fix the config**: the full vanilla emit then fails one line later at
  `emit_function.py:2587`, `_fl_open = rom_offset(bank, _fl_addr)` →
  `AssertionError: address $83:0000 is not in a HiROM ROM window`. Entry
  `FAIL bank=83 entry_pc=F5A5 m=1 x=1 end=None` — same body, same `$0000` fetch, but the bank tag is
  `$83`, so the `bank < 0x40` test never matches. Pre-existing, not caused by the patch.
- **A mirror-based "safe constant" is also wrong**: forcing `$8000`-mirror addressing moves the
  failure to `IndexError: index out of range` at `rom[_fetch_last]` for entry `65:F98E` (the 3 MiB
  image has no bank `$65`), and a mirrored `$8000` base is bus-wrong for the real `43:002B`.

Correction to the earlier framing: this is **not** specific to banks `$00–$3F`. A `$0000`
last-fetch exists in bank `$43` and bank `$65` too.

## Correct direction

Under `region_paced` the open-bus line is emitted per instruction, so every node whose last fetch
lands at `$0000-$7FFF` raises. The emitter must know that *this* fetch is RAM and take the value
from the **runtime bus state**, not from ROM bytes. The proven fix below turns out to be smaller
than first framed: the runtime already latches the value from what it reads, so omitting the line
is sufficient — no bus value has to be computed.

## Fix found and proven (2026-12-12)

A single hunk at the same block (`emit_function.py:2579`) is sufficient after all — the guard does
not have to compute a bus value, because the runtime's bus helpers already latch `cpu->open_bus`
from the value they read:

```python
try:
    _fetch_last = rom_offset(bank, (_insn.addr + _insn.length - 1) & 0xFFFF)
except AssertionError:
    _fetch_last = None
if _fetch_last is None:
    src.append('    /* last opcode/operand fetch was RAM; the bus latch follows the runtime read */')
else:
    src.append(f'    cpu->open_bus = 0x{rom[_fetch_last]:02X}u; /* last opcode/operand fetch */')
```

Proven on the build host in a working copy (`vdp/pa3`, emitter sha `d24954aa…`; shared tree
unchanged at `b343c4f9…`):

- Unpatched: the full vanilla emit ends `RC=1` with the `$03:0000` assertion.
- Patched: `v2_emit: 7819 roots, 12980 exact AOT variants, 2565 LLE variants` →
  `v2_emit: atomically published <work>/g5-fixed` → `v2_emit rc= 0` (247 files).
- No regression: nodes `00:8000`, `40:8000`, `C2:9000`, `43:8000`, `65:F98E` emit byte-identically
  to the unpatched emitter; node `$03:F5A5` under `region_paced` now emits (25,237 lines).

NOT LANDED: the change lives only in the working copy. Landing it means a fork commit + a game-repo
pin bump + re-proving the shipped vanilla build — a separate change with its own gate; the shipped
pipeline does not pass `--region-paced`.

## Why it is latent

The shipped vanilla pipeline does not pass `--region-paced` (the romhack rungs and the committed
vanilla generation do not hit it). This blocks re-generating vanilla with that flag, e.g. a
single-tree two-module build; it does not block the runtime equality gate, which runs the built
binary rather than re-emitting.

Evidence: the build host `vdp/` (`f2.py` minimal repro, `e2-pa-03_F5A5.c`, the pa-tree diff),
the `<work>/g5-patched` emit log; the patched emitter copy at `vdp/pa/snesrecomp`
differs from `external/snesrecomp/recompiler/v2/emit_function.py` by exactly one hunk.
