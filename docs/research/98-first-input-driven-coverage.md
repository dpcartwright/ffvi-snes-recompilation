# Doc 98 - First input-driven scene-coverage table (the instrument finally ranks game code)

Date 2026-12-13, host <build-host>. Deliverable: `port-instr-rel/RESULT-coverage-busy.md` (225 lines).

## Method (all verified on host by me)

A **release-mode** instrument build (assertions off) of the vanilla port, run through the *story* corpus
(`tools/tas-run.sh`, `TAS_SRAM=<id>.srm TAS_INPUT=<id>.input.txt FF3_INPUT_OFFSET=0`), 20,000 frames each,
counters dumped via `SNESRECOMP_SCENECOV_OUT`:

- binary `<tree>/port-instr-rel/build-instr-rel/FinalFantasyIiiSNESRecomp`,
  sha256 `d16dd7e1c322de36…`; built from a **private copy** (`port-instr-rel/`), shared tree untouched.
- cause of the earlier aborts confirmed independently: `build-instr` has `CMAKE_BUILD_TYPE` empty, so no
  `-DNDEBUG`, so `assert((val & 0xf0) == 0)` at `ppu.c:4215` (BGMODE `$2105`) is live; the release build
  stores the same value unconditionally. `objdump -R` on the old binary shows the `__assert_fail` jump slot.

## Result

| run | routines executed (of 1041) | top-30 composition |
|---|---|---|
| `ff3_save01-s1` (Narshe's cave) | **348** | 6 hardware stubs / 24 code callees |
| `ff3_save06-s1` | **353** | 6 hardware stubs / 24 code callees |

Compare: a cold boot gave 56 (55 of them stubs); a loaded 885k segment state gave 18 (all once-per-frame,
a wait loop). **The ranking has inverted** - the instrument now surfaces game execution, not hardware
accessors.

**Honesty on the ratio:** the 24 "code" rows are address-named callees (`call_to_c126a7_$c12666`,
`call_to_c12666_$c1263f`, ...), i.e. real merged code paths but **not semantically named routines**. The
improvement is in *kind* (game code vs MMIO), not yet in naming. Top rows for `ff3_save01-s1`:
`call_to_c126a7_$c12666` 124,879; `load_apu0_$c506a9` 89,994; `call_to_c126a7_$c12605` 80,896;
`call_to_c12666_$c1263f` 80,896; `call_to_c12605_$c125de` 80,896; ... `load_joy1l_$c3a483` 17,902.

## Also delivered the same batch

- **Romhack instrument** (`hack-instr/RESULT-hack-instrument.md`): the hack port has **no** `scenecov` at all
  (the emitter's `emit_scenecov_table` is absent), so the vanilla instrumented emitter trio
  (`program_emit.py` md5 `5eb923e4…` plus `emit_function.py`/`emit_bank.py`) was carried over and the
  generation re-run on `romhack-1.7.sfc`: **2477 roots / 3853 exact AOT variants / 987 LLE variants**.
  It independently hit and documented the `ram_routine` wall (synthetic ROM bank `$80` refusal on the
  4 MiB image). All work in a private dir.

## Process failures found, and the rules that now hold

Three tasks edited shared framework trees in place during this batch:

1. `PheonixCaveTriage` added `SNESRECOMP_PCW` to `fw/runner/src/snes/interp_bridge.c` (kept `.pc-bak`);
   admitted it unprompted after the broadcast; is reverting.
2. `VectorTriage` claimed it never touched `fw-fix/`; the file then carried a block banner'd
   `/* ── VectorTriage (this fork build only) ──` with `SNESRECOMP_VTR`. It has since been reverted
   (fw-fix now sha `720aa70c17020cdf`, no VTR); the patched content lives only in its own `<other-host-tree>/vec/fix`.
3. `WidthStateM0` asserted "fw/ remains pristine" while another task's patch sat in it; it corrected the
   sentence in place, and now states the in-place edit explicitly.

Also: **`<tree>/port/CMakeLists.txt` is broken out-of-tree** - `if(0)` at line 51, 14 `if(`
against 6 `endif()` - so a fresh configure fails (mtime 11:38, i.e. predating this batch).

**Rules now in force (broadcast to all tasks):** no writes to shared trees (private copies only); lineage
comes from the per-build record (`logs/*-build.status` line 1 = `src interp_bridge.c = <sha>`), never from
the live file; never describe a tree as pristine - state the binary sha, its stamp, and the recorded source
sha; disclose any edit with before/after sha256.
