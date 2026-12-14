# 50a. Clock-dependent read trace — implementation record

Status: **implemented in the framework fork; syntax-checked and unit-exercised; not built,
not run** (2026-12-06). The requirement is `50-clock-read-trace.md`; this note
records what was written, where, and which checks were actually run. It is not
a claim that any acceptance run in that document happened.

## What exists

The change lives in a fork at `build/snesrecomp-clkread/` (the pinned
`external/snesrecomp/` tree, `git add`-ignored; the fork carries its own `.git`
at the same commit `e4239cf`), and it is applicable deliberately:

```
patch -p1 -d external/snesrecomp < build/snesrecomp-clkread.patch
```

The patch touches five files: `runner/runner.cmake` (one line, the new module),
`runner/src/common_rtl.c` (three hunks), `runner/src/snes/interp_bridge.c`
(three hunks), plus the new pair `runner/src/clkread_trace.{c,h}`. The patch
was applied to a fresh copy of the pinned tree and the result was compared
against the fork: byte-identical outside `.git`.

## Read surface and insertion points

`ReadRegOpenBus` (`common_rtl.c:2046`) is where the runner serves the register
set; the fork hooks the two branches that resolve it:

| file:line | what |
|---|---|
| `common_rtl.c:2070-2084` | PPU branch, after the `ppu_read` / open-bus decision |
| `common_rtl.c:2085-2093` | APU-port branch, through the same `snes_read` |
| `common_rtl.c:2025-2044` | `clkread_traced_reg` (the window), `clkread_block_pc`/`clkread_publish_aot` (the AOT attribution) |
| `common_rtl.c:1062-1065` | the per-frame flush, in `RtlRunFrame` |
| `interp_bridge.c:140-147` | `adr24_traced_read`, the LLE-side window test |
| `interp_bridge.c:412-431` | the LLE hook, in `bridge_bus_read` |

The spec names `$2137`, `$213C`, `$213D`, `$213E`, `$2140-$2143`. The
implementation's windows are `$2134-$213E` and `$2140-$214F`: the first is the
latch and data bytes around the three named ones, the second the whole port
group, because the game's handshake reads `$214F` and the high byte of
`$2143` and a four-register cut would fall through the middle of the group.
`$2137` is inside the window but can never appear as a row: the bus forces
open bus there (`common_rtl.c:2072`), and the log's header line says so.

## Switch, log format, PC field

`SNESRECOMP_CLKREAD_TRACE` is the switch; the value must be an absolute path,
and the module refuses anything else rather than write inside the tree under
test (the coverage-capture trap `tools/tas-run.sh` records). A failed `fopen`
prints one line and disables. One row, one read:

```
f=<frame> master=<master cycles> pc=<pc24> [blk=<block>] reg=$<reg> val=<byte> tier=AOT|LLE
```

`pc` is the reading instruction's PC on the LLE tier. On the AOT tier it is
the block's start PC, derived from the block name the live attribution already
carries (`bank_%02x_%04x_M%dX%d`) — compiled code keeps no per-instruction PC
(`cpu_state.h`), which is why the row also carries the block name. Records are
appended once per guest frame, at the frame boundary; a frame that outruns the
8192-entry ring gets one `f=<frame> overflow=<n>` row, so the log states its
own gaps instead of hiding them.

## Checks actually run

- `gcc -fsyntax-only` clean on `runner/src/clkread_trace.c` and on
  `runner/src/snes/interp_bridge.c`.
- `common_rtl.c` cannot be compiled in isolation here (no SDL headers on this
  box), so the check was differential: the pristine file and the edited one,
  compiled with identical flags and a stubbed SDL header, produce the same 18
  diagnostics — all inside the runner's SDL shim and `config.h` — and hashing
  the two diagnostic sets gives the same digest, `65d6fe402b90d21b8a5d0107044f9699`.
  The edit adds no diagnostic of its own.
- The module's object needs exactly two symbols beyond libc: `g_cpu` and
  `snes_frame_counter`.
- `tools/clkread-diff.py` on hand-written traces: agreeing traces print
  `AGREE` and exit 0; a differing value at a known frame/register prints both
  rows with both `master` values and both `pc` fields and exits 1; a
  read-count mismatch exits 1; a missing input exits 2.
- `nm -u` on the module object, and the patch-apply/diff comparison above.

## Not done

No build, no run, no `ff3_save02-s3` to frame 17200: the fork was not
compiled, because a second build must not stack on the one running on this box.
So the hook's effect on timing is unmeasured, and the spec's two acceptance
outcomes — armed/unarmed identity, and the AOT-vs-LLE comparison at 17200 —
remain open.
