# N64 static-recompilation lineage and the librecomp/gbarecomp sibling

Survey of static-recomp porting in the N64Recomp lineage, plus the Ship-of-Harkinian
**decompilation** port (frequently conflated with it) and the GBA sibling gbarecomp —
which is the closest cousin to our own `snesrecomp` framework. Verdict up front: the
N64Recomp family does **not** ship a wasm/browser build and has **no interpreter
fallback** — it aborts on unhandled jumps — whereas gbarecomp (its sibling, same
family as `snesrecomp`) added exactly the interpreter-fallback + differential
conformance gate we are building. gbarecomp is the more transferable model for us.

## Sources

- N64: Recompiled (tool) — https://github.com/N64Recomp/N64Recomp (MIT; README, src/analysis.cpp, src/recompilation.cpp, src/cgenerator.cpp, src/main.cpp, src/symbol_lists.cpp, LiveRecomp/live_recompiler_test.cpp, us.rev1.toml)
- N64 Modern Runtime — https://github.com/N64Recomp/N64ModernRuntime (GPLv3; README, librecomp/src/recomp.cpp, librecomp/include/librecomp/*.hpp)
- Zelda 64: Recompiled (Majora's Mask, OoT) — https://github.com/Zelda64Recomp/Zelda64Recomp (README, us.rev1.toml, patches/, src/game/)
- RT64 renderer — https://github.com/rt64/rt64 (README)
- Recomp Frontend — https://github.com/N64Recomp/RecompFrontend (README)
- Ship of Harkinian / Shipwright — https://github.com/HarbourMasters/Shipwright (README, docs/supportedHashes.json, docs/BUILDING.md, CMakeLists.txt, roms/)
- Ocarina of Time decompilation — https://github.com/zeldaret/oot (README: `make` output `oot-*.z64: OK` = byte-exact ROM match)
- gbarecomp (GBA sibling) — https://github.com/sp00nznet/gbarecomp and https://github.com/mstan/gbarecomp (README; docs/conformance.md)
- Emeralds/FireRed GBA ports — https://github.com/mstan/EmeraldRecomp, https://github.com/mstan/FireRedLeafGreenRecomp
- Port list (GitHub repo search, "via N64Recomp" + known) — https://github.com/BanjoRecomp/BanjoRecomp, https://github.com/HarvestMoon64Recomp/HarvestMoon64Recomp, https://github.com/some-scurvy-dog/banjo-tooie-scurvy-dog-port, https://github.com/VibinToast/JetForceGemini-Recompiled, https://github.com/Conker64Recomp/conker64-recompiled, https://github.com/maximilianoide/sin-punishment-recompiled, https://github.com/danielgomesvieira2000/hybrid-heaven-recomp, https://github.com/THPS64Recomp/THPS2-64Recomp, https://github.com/bdragoncore/pommy-recomp, https://github.com/geno55/wg3d-recomp, https://github.com/navjack/cruisn-recomp, https://github.com/rpf16rj/california-speed-dc, https://github.com/RexTheLost/hey-you-pikachu-recompiled

## What these projects do

**N64Recomp** turns one N64 binary into one C function per original function, emitting
very literal C (`ctx->r*)`), leaving an interpreter for certain hard edges. Key mechanics:

- **Function discovery = metadata, not CFG.** Functions come from an ELF symbol table
  (mdebug `ST_PROC`/`ST_STATICPROC`, `src/mdebug.cpp`) or a `symbols_file_path` toml
  (`Zelda64RecompSyms/*.syms.toml` in Zelda64Recomp) derived from the decomp project.
  There is **no whole-binary auto-discovery of function boundaries** — the recompiler
  recompiles exactly the symbols you hand it. A `relocatable_sections_path` toml lists
  overlays. `ignored = [...]` drops non-function symbols caught by the symbol list.
- **Indirect jumps / jump tables.** `analysis.cpp` does a single linear register-state
  pass looking for the `lui`/`addiu`/`lw`-of-jumptable pattern feeding a `jr`; it records
  each `JumpTable { vram, lw_vram, addu_reg, entries }` and sizes it from the gap to the
  next jump table (assumes same section as the function). Position-independent tables are
  handled via GOT (`got_offset`) and an `addu ..., $gp` after the load is turned to nop.
  `recompilation.cpp`/`cgenerator.cpp` emit `switch (jr_addend_<vram> >> 2) { case i:
  goto L_<entry>; ... default: switch_error(...); }`. A `jr`/`jalr` that is **not** a jump
  table is emitted as an indirect call `LOOKUP_FUNC(...)` (for `jalr`) or "indirect tail
  call" `LOOKUP_FUNC(...); return;` (for `jr`), which the runtime resolves via the
  loaded-sections table. There is **no interpreter fallback and no runtime switch_error
  recovery**: the runtime's `switch_error`/`do_break` (librecomp/src/recomp.cpp) print and
  `assert(false); exit(EXIT_FAILURE)`.
- **Code they cannot compile.** Four explicit exit-hatches: (1) `stubs = [...]` (toml)
  emit an **empty function body** for functions the port needs gone or that touch
  unsupported hardware — e.g. `RcpUtils_Reset`, `CIC6105_Init` in Majora's Mask; (2)
  `reimplemented_funcs` — a hardcoded in-N64Recomp set of libultra OS functions
  (`src/symbol_lists.cpp`, e.g. `osInitialize`, `osViSwapBuffer`, `osCont*`, `osEeprom*`,
  DMA, thread, RSP) **not recompiled from the ROM at all**; the runtime supplies them as
  native `recomp_*` implementations (ultramodern) — this is exactly our `hle_func`
  mechanism; (3) `[[patches.instruction]]` — per-instruction opcode patches in the toml
  to sidestep unsupported behaviours (e.g. rewrite `lui $at,0x2000 -> lui $at,0x0000` to
  drop kseg1 uncached writes; disable RCP timeout detection); (4) `ignored` drops bad
  symbols. Single-file-output mode lets a linker override any function with a patched
  C version for fast iteration.
- **Validation.** `LiveRecomp/live_recompiler_test.cpp` is a per-function **differential
  test harness**: it loads a captured `_data.bin` (initial text+data bytes, plus an
  expected `_data_out.bin`), recompiles the function(s), runs them with the stack and
  registers set, then **byte-compares the resulting memory region** against the expected
  dump. Two distinct code-generation paths — a "live" sljit dynamic generator and the
  static C generator — share the same recompile core, so the test doubles as a
  dynamic-vs-static cross-check. On real projects the gate is manual playthrough +
  `switch_error` aborts surfacing any undecoded table path.
- **Wasm/browser:** none. RT64 renders with D3D12/Vulkan/Metal; RecompFrontend's input is
  SDL2; runtime is native C++. No Emscripten target exists anywhere in the lineage
  (verified by grep across N64ModernRuntime/librecomp, ultramodern, Zelda64Recomp, rt64).
- **ROM/assets legality.** Repos and releases carry no assets; ports require the player's
  own ROM ("This repository and its releases do not contain game assets. The original
  game is required"). Overlays come from the ROM at runtime; ROM version is fixed
  (e.g. Majora's Mask US only; `.z64` auto-converted).

**Zelda64Recomp** (Majora's Mask + Ocarina of Time) is the flagship consumer of the
above: N64Recomp output + N64ModernRuntime (ultramodern+librecomp) + RT64 rendering +
RecompFrontend menus/input. Its generated `RecompiledFuncs/` C is ~100% of the OS + game
code, with only stub/reimplement/patched exceptions above. Coverage-figure: they do not
publish a numeric "interpreted share"; correctness is established by full-game
playthroughs plus the abort-on-unhandled-path model. (Earlier N64Recomp runtime builds
had a `_ran_before` coverage dump; the current generator/runtime has dropped it — grep
found no coverage instrumentation in current code.)

**Ship of Harkinian / Shipwright (OoT/MM "recomp") — NOT a recompiler.** This is a
**source-level port** built from the matching-decompiled OoT C (`zeldaret/oot`), compiled
natively with a custom engine (libultraship). So its indirect-jump handling is just the C
compiler's; its correctness is the decomp project's, which is the strongest gate in this
whole space: **building the decomp must reproduce the original ROM byte-for-byte**
(`build/<ver>/oot-<ver>.z64: OK` = MD5 match, else FAILED). Assets are extracted from the
player's ROM at first run into an `.o2r` archive; ROM identity is verified by SHA1
(`docs/supportedHashes.json`, ship.equipment). Current mainline targets Windows/Linux/macOS
native only (no wasm target in CMake; a browser build existed historically on
play.shipofharkinian.com in an older line — absent from current mainline, unverified in
this clone).

**gbarecomp (GBA sibling — the one to copy).** Self-describes as "part of the recomp
family (snesrecomp, lynxrecomp, xboxrecomp, ps3recomp, pcrecomp, ...)" — i.e. our
`external/snesrecomp` folk. This is the only project here that answers the two questions
we are stuck on. (1) **Interpreter fallback for unresolvable code**: "the analyzer
resolves direct and indirect dispatch where it can"; at runtime "unresolved or
RAM-installed code can fall through to the interpreter and be **compiled into a
persistent native cache** instead of becoming a correctness hole." (2) **Conformance
harness** (`docs/conformance.md`): `GBA_VALIDATE=K` runs the **first K calls of every
recompiled function twice from the same machine state — once natively, once through the
built-in ARM/Thumb interpreter** — compares r0-r13, EWRAM/IWRAM/palette/VRAM/OAM; callees
run native in both runs so a mismatch points at one function. `tools/conformance.py` runs
it headless, prints `154/158 functions agree`, and **fails the build when the count
exceeds the committed baseline** (`passed total`; `--update` rewrites). It compares
failures, not passes, "because how many functions get validated moves with the path a run
takes." Plus an **oracle differential**: a locally built mGBA runs the same ROM headless
with the same `--frames/--input/--dump-at` flags; `--dump-at` writes EWRAM/IWRAM/IO/PAL/
VRAM/OAM raw in that order and `memdiff.py` diffs recompiled-vs-oracle dumps; the runtime's
`--headless --record` gives deterministic recorded inputs. Two sharp caveats it names: a
failure is a lead not a verdict ("either side can be wrong" — the interpreter once treated
any jump from RAM code into ROM as a call and false-failed), and shared-memory/interpreter
faults can pass lockstep.

**Other ports in the family** (all N64Recomp + RT64 + librecomp, same framework, bring-your-
own-ROM): Banjo-Kazooie Recompiled, Banjo-Tooie Scurvy Dog, Harvest Moon 64, Jet Force
Gemini, Conker's Bad Fur Day, Sin & Punishment (WIP), Hybrid Heaven, THPS2 64, Bomberman 64
Second Attack, Cruis'n (macOS), California Speed (Dreamcast/KallistiOS), Wayne Gretzky 3D
Hockey, Hey You Pikachu (PC/Android); on gbarecomp: Mario Kart: Super Circuit, Mega Man
Zero, The Minish Cap, Super Mario Advance 2, WarioWare Twisted, three DBZ GBA games, plus
Pokémon Emerald/FireRed.

## Gaps vs our project

- **No published numeric coverage/interpreted share in the N64 family.** Neither
  N64Recomp nor Zelda64Recomp reports what fraction of executed cycles are recompiled vs
  interpreted — they simply have no interpreter, so the number is trivially ~100% and
  uninteresting to them. Our project's central metric (interpreted-share %) has no
  counterpart to borrow.
- **No interpreter fallback to steal directly** in N64Recomp/Zelda64Recomp (they abort).
  gbarecomp has the fallback but is ARM/Thumb, not 65816.
- **No wasm/browser path to copy** — the whole lineage is native desktop (RT64 needs a
  real GPU; SDL2 window). Our browser target has no analogue here; the web-play idea we
  want is only historically present in SoH's old line, not current.
- **LiveRecomp differential tests are single-function and generated by hand/tool, not
  driven from a real playthrough corpus** the way our 55-save corpus is; N64Recomp's
  `_data.bin` fixtures are synthesized, not TAS/replay-captured.
- **Jump-table detection is linear-search, not CFG-based** (analysis.cpp even comments "a
  linear search ... won't be accurate due to not taking control flow into account, but
  it'll work for finding jtables"). It also assumes the table lives in the same section as
  the function. Our WRAM/`ram_routine`/table-in-different-segment cases have no precedent
  here.

## Transferable practices (ranked)

1. **Lockstep per-function conformance with a committed baseline gate** — run each
   recompiled function natively and via interpreter from identical state, diff registers +
   memory, fail the build above a baseline failure count; compare *failures* not passes
   (path-dependent pass counts). — why: the only mechanism here that both measures
   correctness numerically and gates CI on it. — gbarecomp `docs/conformance.md`,
   `tools/conformance.py`.
2. **Oracle differential with raw memory dumps** — run the same inputs headless on a
   reference emulator (mGBA; our analogue = the all-LLE/`--ref lle` side already in
   `snes_cosim.py`) and diff raw RAM/VRAM/OAM byte regions, not abstract counters. `--dump-at`
   + a `memdiff.py`. — why: catches the exact "shared-interpreter" blind spots lockstep
   can't. — gbarecomp `docs/conformance.md` (mGBA oracle), `tools/oracle/`.
3. **Runtime re-implements OS/hardware functions instead of recompiling them** — N64
   `reimplemented_funcs` + ultramodern/`recomp_*` (threads, VI, PIF, DMA, saves) rather
   than recompiling libultra; our `hle_func` is the same idea — grow it into a first-class
   `reimplemented` list with the function excluded from the ROM's compiled set and a
   runtime body. — why: kills whole HW-dependent classes from the "can't compile" bucket.
   — https://github.com/N64Recomp/N64ModernRuntime, `src/symbol_lists.cpp`.
4. **`ignored`/`stubs` symbol-list hygiene with hard errors on typos** — stubbing a
   function that doesn't exist fails the recompile (`exit_failure`), preventing silent
   coverage loss from a renamed symbol; `ignored` drops non-functions from the symbol
   list. — why: protects the symbol set (our AOT-eligible set) from accidental drift. —
   `src/main.cpp`, `us.rev1.toml`.
5. **Per-instruction patch table in the config** — patch specific func@vram opcodes
   (`[[patches.instruction]]`) to drop KSEG1 uncached-memory handling, disable RCP timeout
   checks, etc., instead of special-casing the emitter. — why: keeps the recompiler
   generic and pushes game-specific workarounds into data. — `us.rev1.toml`.
6. **Single-file-output + linker override for fast iteration** — emit patched functions to
   one file and let the linker shadow the original so you iterate without a full
   re-recompile. — why: makes our per-hunk `force_lle`/pin experiments cheap to revert. —
   N64Recomp README "Single File Output Mode", `patches.toml`/`patches/Makefile`.
7. **Interpreter fallback that promotes to a persistent native cache** — unresolved /
   RAM-installed code runs in the interpreter, and hot paths get promoted into native code
   (gbarecomp). This is the only design in the survey that reconciles "can't compile
   everything" with "drive interpreted share to zero" without aborting. — why: directly
   targets our stated goal #2. — gbarecomp README "What it is".
8. **Deterministic `--headless --record` input replay for both sides** — record real input
   once, replay it identically on recompiled and oracle. — why: makes the differential
   repeatable and comparable run-to-run. — gbarecomp README / conformance doc.
9. **ROM/hash verification as a first-class launcher step** — SoH checks the supplied ROM's
   SHA1 against `supportedHashes.json` before extracting assets. — why: pins exactly which
   binary a port is valid for. — https://github.com/HarbourMasters/Shipwright.

## Adopt first

1. **Port gbarecomp's lockstep conformance gate on top of `snes_cosim.py`.** Concrete
   first step: add a `GBA_VALIDATE`-style mode to the existing co-sim coordinator — run
   each AOT function's first N invocations twice (native AOT vs the `interp816`/LLE
   interpreter) from a snapshot, compare registers + a bounded memory region, and write a
   `tool`-owned `conformance_baseline.txt` that CI fails above. Reuse the existing
   socket/checkpoint plumbing; the reference side is already `--ref lle`.
2. **Promote `hle_func` to a `reimplemented_funcs`-style exclusion + runtime body.** First
   step: in the config loader, treat reimplemented names exactly like N64Recomp (exclude
   from function emission, emit `RECOMP_FUNC`-style runtime bodies, delete the pin), and
   add the "stub a nonexistent name = hard error" guard so the compiled set can't silently
   shrink.
3. **Add a per-instruction patch table for workarounds and a `--dump-at`+diff oracle
   path.** First step: mirror `[[patches.instruction]]` in our cfg so a KSEG/hardware
   workaround (like Majora's `lui` kseg1 rewrite or the RCP-timeout disable) is a config
   entry, not an emitter special-case; and teach the all-LLE run to dump raw RAM regions at
   a guest-frame checkpoint for a `memdiff.py` against the AOT run, in addition to the `of`
   counter.

## Uncertain / [INFERENCE]

- **"GG/PSX" in the brief.** No N64Recomp "GG" (Game Gear?) or PSX port could be verified.
  I read "GG" as the **GBA** static-recomp family = gbarecomp (EmeraldRecomp, FireRed-
  LeafGreenRecomp, WarioWare, Mario Kart etc.), which I verified. Any "PSX"/"Game Gear"
  N64Recomp port is unverified and, per the recomp-family README, PSX is a separate
  sibling (`ps3recomp`/xboxrecomp named, GBA named); I did not locate a shipped one.
- **The `soh`/`HarbourMasters/soh` repo now requires auth** (could not clone; `Shipwright`
  mainline has no emscripten target in its CMake). SoH's historical browser build
  (play.shipofharkinian.com) is `[INFERENCE]` from memory/prior art — I could not pin the
  exact tag from this checkout.
- **Earlier N64Recomp `_ran_before` in-game coverage dump** is absent from the current
  generator/runtime (grep found none); the "F10-style coverage" I recall is
  `[INFERENCE]`/legacy — current practice is the abort-on-unhandled-path model, not a
  coverage percentage.
- **Zelda64Recomp `Zelda64RecompSyms` submodule** was not fetched in the shallow clone;
  the syms.toml format is inferred from N64Recomp's parser + the Majora's Mask `us.rev1.toml`
  wiring (function name → address→ rom offset), not read directly.
- **N64Recomp jump-table PIC/GOT path** is implemented (analysis.cpp lines ~187-250) but not
  exercised by a test in the clone; the non-PIC path I read end-to-end in cgenerator.
