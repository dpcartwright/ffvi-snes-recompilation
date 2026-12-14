# 10 — HLE practices: native replacement of guest OS/hardware code, and honest reporting

All URLs fetched, HTTP 200 (2026-12-11); caches in `build/research/.hle-cache2/`. `[INFERENCE]`
marks a derivation, not a retrieved statement.

## 1. Mechanism and list format

**N64Recomp — the exclusion list lives in the tool, not the config.** `reimplemented_funcs` is a
`const std::unordered_set<std::string>` in the recompiler's `src/symbol_lists.cpp`, naming libultra
routines (`osViSwapBuffer`, `osEepromWrite`, `osContInit`, `osSpTaskLoad`, `osPi*`, `osMotor*`,
`osPfs*`). For each such symbol `main.cpp` renames it to `<name>_recomp` and sets
`func.reimplemented = true`, `func.ignored = true`, so ROM bytes are never recompiled; a
reimplemented function gets size 0 in the overlay function table and the header carries only a
declaration.
— https://github.com/N64Recomp/N64Recomp/blob/main/src/symbol_lists.cpp ,
https://github.com/N64Recomp/N64Recomp/blob/main/src/main.cpp
The body arrives at link time from N64ModernRuntime (`librecomp/src/eep.cpp`, `pi.cpp` define
`osEepromWrite_recomp`, PI DMA over `ultramodern`), "a reimplementation of much of the core
functionality of libultra"; librecomp adds "Overlay handling, PI DMA (ROM reads), EEPROM, SRAM and
Flashram saving". The `_recomp` suffix is the entire binding contract. `ultra_stubs.cpp` is the mirror
list: "None of these functions need to be reimplemented, so stub them out" — unused ones are
`assert(false)`, so an unsupported service aborts rather than being silently served.
— https://github.com/N64Recomp/N64ModernRuntime/blob/main/README.md ,
https://github.com/N64Recomp/N64ModernRuntime/blob/main/librecomp/src/ultra_stubs.cpp

**`patches.toml` — per-function override + single-file output.** `[patches]` holds `stubs`,
`ignored` ("Not actually a function"), `[[patches.instruction]]` (func+vram+value), `[[patches.hook]]`.
`patches.toml` sets `single_file_output = true`, `func_reference_syms_file`, `allow_exports`,
`strict_patch_mode = true`; the patch ELF is built from decomp sources with `-nostdinc -nostdlib
--unresolved-symbols=ignore-all --emit-relocs`. N64Recomp's README: single-file mode exists "to be able
to compile patched versions of functions"; linker static-library order "will result in the patches
taking priority over functions with the same names from the original recompiler output".
— https://github.com/Zelda64Recomp/Zelda64Recomp/blob/master/patches.toml ,
https://github.com/N64Recomp/N64Recomp/blob/main/README.md

**psxrecomp — HLE as opt-in tier over an LLE oracle; gbarecomp — HLE inside the runtime, no
exclusion list.** psxrecomp links two recompiled BIOS backends (OpenBIOS, retail `SCPH1001.BIN`):
"that low-level (LLE) recompiled BIOS is the foundation and the correctness oracle. Everything is
architected LLE-first: accuracy comes first, and convenience is layered on top, opt-in, never
underneath." The HLE tier is default-on, fully opt-out (`[runtime] bios_hle = false`); "Anything it
doesn't implement falls straight through to the selected recompiled BIOS, so the LLE path stays
load-bearing and remains the oracle every accuracy check runs against ... the kernel-call half is
enabled per image and says so at startup when it isn't." gbarecomp: "No BIOS image is needed or used;
BIOS calls are reimplemented in `src/runtime.c`", with a `BUS_BIOS_HLE` bus mode and an SWI dispatcher
timed "from mGBA's HLE BIOS (src/gba/bios.c)".
— https://github.com/RetroPortingToolKit/psxrecomp/blob/master/README.md ,
https://github.com/sp00nznet/gbarecomp/blob/main/README.md ,
https://github.com/sp00nznet/gbarecomp/blob/main/src/runtime.c

**Decompilation world.** zeldaret/mm does not HLE; it rebuilds the game's source and proves
byte-exactness, listing the produced `mm-n64-us.z64` with `md5: f46493eaa0628827dbd6ad3ecd8d65d6`;
zeldaret/oot's build prints `.../oot-<version>.z64: OK`, on mismatch `FAILED / md5sum: WARNING: 1
computed checksum did NOT match ... some part of the code doesn't match`. Their contribution here is the
metadata chain Zelda64Recomp consumes: its patch Makefile compiles against `../lib/mm-decomp/include` /
`src`, so a hand-written replacement compiles as a drop-in MIPS function, and it credits the decomp
"for headers and some function definitions, used for making patches or some enhancements".
— https://github.com/zeldaret/mm/blob/main/README.md , https://github.com/zeldaret/oot ,
https://github.com/Zelda64Recomp/Zelda64Recomp/blob/master/patches/Makefile ,
https://github.com/Zelda64Recomp/Zelda64Recomp/blob/master/README.md


## 2. Honesty and provenance

**Hard errors, never silence.** N64Recomp's `main.cpp` validates every `stubs`/`instruction`/`hook`
entry against the symbol database; a nonexistent name is `exit_failure(...)` with comment "present an
error to the user instead of silently failing to stub it out". Strict patch mode
(`config.cpp`: "ensures that patch functions are marked and that other functions are not marked as
patches"; default-on when a reference symbol file is given) checks both directions — patch-section
function without a same-named reference symbol, or non-patch function colliding with one — and on
failure deletes the generated C and exits, so an undeclared replacement cannot ship.
— https://github.com/N64Recomp/N64Recomp/blob/main/src/config.cpp

**Per-implementation identity record.** psxrecomp's `psxrecomp_add_implementation(... HLE_SOURCES
... LLE_SOURCES ...)` links exactly one list; "Source and contract-file hashes identify a family
independently of absolute paths"; each runtime writes `<executable>.execution.json` and "Startup
reports its profile and identity"; the release stager "checks that the staged binary embeds that
identity ... A mismatched or missing sidecar stops staging"; selections also enter "startup output and
crash-report build identity". Build-time only: "A normal release selects qualified HLE; it does not
execute both implementations or offer live implementation switching." Save-state separation: "Each HLE
family needs a stable, distinct, nonzero 32-bit `SNAPSHOT_TAG`" XOR-composed into
`PSX_SAVESTATE_IMPL_TAG`, checked by the snapshot loader; "Do not promise cross-profile savestate
compatibility or netplay."
— https://github.com/RetroPortingToolKit/psxrecomp/blob/master/docs/HLE_EXECUTION.md ,
https://github.com/RetroPortingToolKit/psxrecomp/blob/master/docs/GUEST_IMPLEMENTATIONS.md

**Counters / SKIP-never-PASS.** gbarecomp: `GBA_FUNC_TRACE=1` ("distinct functions among the last
4096 entered ... 'where is it stuck'"), `GBA_TRACE_INTERP=N` ("the first N entries into the
interpreter (RAM code, and any ROM code missing from the dispatch table)"), `GBA_SWI_LOG=from,to`.
Conformance is per-function — `validate: 154/158 functions agree (native vs interpreter)`, baseline
file holding `passed total` — and `tools/conformance.py`, without the ROM, "prints
`conformance: skipped -- ...` and exits 0, so data-dependent runs report SKIP rather than PASS",
counting *failing functions over baseline*, not passes: "It compares failures, not passes, because how
many functions get validated moves with the path a run takes."
— https://github.com/sp00nznet/gbarecomp/blob/main/docs/headless.md ,
https://github.com/sp00nznet/gbarecomp/blob/main/tools/conformance.py ,
https://github.com/sp00nznet/gbarecomp/blob/main/docs/conformance.md

**Replacement reported as a typed outcome.** N64ModernRuntime's mod loader: "Function to be replaced
does not exist", "Failed to find replacement function", "Attempted to replace a function that's been
patched by the base recomp", "Function is not hookable".
— https://github.com/N64Recomp/N64ModernRuntime/blob/main/librecomp/src/mod_manifest.cpp

## 3. Failure modes written down

- **Silent no-op on a wrong address** — our own recorded `hle_func` pitfall: "If it is wrong (in the
  middle of an instruction, or an address in a different revision), nothing is replaced ... the build
  stays quiet" (`external/snesrecomp/docs/HLE_FUNC.md`). N64Recomp makes exactly this class fatal (§2).
- **Version/backend-dependent HLE, announced per image** — PSXRecomp §1; MAME keys the NVRAM save by
  selected BIOS ("start with either basename or basename_biosnum", plus `_<biosnum>` when the system
  BIOS differs from the default) because state is per-BIOS.
  — https://github.com/mamedev/mame/blob/master/src/emu/machine.cpp
- **HLE timing divergence quantified, not denied.** gbarecomp's HLE BIOS loops pay the same
  per-access cycles but record where models differ ("mGBA's DMA and HLE BIOS don't [pay the VRAM
  stall]"; "Timing follows mGBA's cycle model but isn't cycle-exact"), drift diagnosed by aligning BIOS
  calls (`ORACLE_SWI`/`GBA_SWI_LOG`). psxrecomp: "The timing budget is deliberately approximate, not a
  claim of cycle equivalence"; "Do not promote the experimental choice ... from compilation, a synthetic
  fixture, or one busy-host timing pair."
— https://github.com/sp00nznet/gbarecomp/blob/main/src/runtime.c ,
https://github.com/sp00nznet/gbarecomp/blob/main/docs/conformance.md ,
https://github.com/RetroPortingToolKit/psxrecomp/blob/master/docs/HLE_EXECUTION.md
- **Interpreter agreement ≠ hardware agreement.** gbarecomp: "Either side can be wrong. A failure is a
  lead, not a verdict; the reference below settles it", and lockstep "can't see runtime bugs ... a fault
  there ... passes validation". psxrecomp's promotion gate is hardware-derived (pinned public PS1
  hardware-test logs; "A matched physical-PS1 recapture remains the promotion gate for a
  hardware-qualified receipt"), plus promotion needs "isolated HLE/LLE caller-result comparisons,
  measured useful gameplay throughput/load time, clean audio, and owner playtest acceptance. Preserve
  the LLE floor even when it is slower than real time." gbarecomp's own `runtime.c` and conformance doc
  hold the timing/lockstep statements above.
  — https://github.com/RetroPortingToolKit/psxrecomp/blob/master/docs/CONFORMANCE_TESTROM_STATUS.md
- **A replacement must not be silently bypassed at runtime.** Our note: a runtime function-pointer swap
  "reaches only the sites that look the address up. Direct compiled calls and cfg-named dispatch targets
  bypass it. `hle_func` is resolved at generation time and does not have this gap"
  (`external/snesrecomp/docs/HLE_FUNC.md`).

## 4. Adopt / Non-finding

1. **Adopt — generation-time hard errors for every `hle_func` row** (fail, not stay quiet, when the
   PC is not an instruction entry, is unmapped in the built revision, has no `func` name, or names an
   undefined C symbol), mirroring N64Recomp's `exit_failure` discipline plus `strict_patch_mode`'s
   two-way check. Generator-side, no runtime cost, retires the documented quiet-failure pitfall.
2. **Adopt — one provenance row per replaced routine** in `program_manifest.json`/gen.lock plus a
   startup line (PC, stub symbol, cfg, body sha256, `--no-hle` state), on psxrecomp's
   `execution.json` model. Our identity rules (`docs/STATUS.md` §2.1: ROM sha, program digest, exe
   sha) record no per-routine replacement state — a recorded run's HLE set is currently only
   recoverable by hand-diffing cfg files. [INFERENCE: the gap itself is ours, from STATUS.md.]
3. **Adopt — SKIP-never-PASS plus a "never executed natively" counter for HLE gates**
   (`GBA_TRACE_INTERP` model): distinguish "HLE body disagreed with the plain build" from "HLE body
   never ran in this window", which is a coverage gap, never a pass.
4. **Non-finding — psxrecomp's dual-implementation build machinery and N64's mod-hook taxonomy.**
   `HLE_SOURCES`+`LLE_SOURCES` families and `SNAPSHOT_TAG` XOR solve cross-build save/netplay
   compatibility we do not have: our HLE story is one build compared against a regenerated
   `--no-hle` binary (`tools/v2_emit.py --no-hle`, plus the cycle/guest-RAM comparison in
   HLE_FUNC.md#validation). The mod-hook taxonomy targets runtime-loadable mods; `hle_func` is
   generation-time by design. Take the identity record (item 2), not the switching.
