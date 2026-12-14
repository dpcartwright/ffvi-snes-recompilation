# 01 — How to get Final Fantasy VI (SNES) and the "SNES Advance" hack into C/Rust → WASM/OpenGL

Date: 2026-12-01 · Status: evidence, not law (decisions go in `docs/decisions/`).
Sources are listed at the end; anything not confirmed from a fetched page is marked `[UNVERIFIED]`.

## 1. What we are recompiling

| Input | Facts | Open items |
|---|---|---|
| Final Fantasy III (USA) / FF VI | HiROM, 24 Mbit (3 MiB). Main CPU is a 65816; music/SFX run on the SPC700 sound CPU from a driver the game uploads at boot. Heavy use of HDMA (battle and wave effects), Mode 7 (world map, airship), bytecode interpreters for the event script and battle animation scripts, and jump tables throughout. | US 1.0 vs 1.1: the hack's required base revision is still unconfirmed. Header or no header: check at intake. |
| "Final Fantasy VI: SNES Advance" hack | v0.9.20, "close to, but not at, a final 1.0". Ports the GBA content: Dragon's Den, Soul Shrine, Gilgamesh, Cactuar, Leviathan and Diabolos with their quests, extra weapons, spells and summons, saving after the ending, and the Evade, Vanish/Doom and Sketch bug fixes. Base: North American FF III. Ships a save converter and a tool to merge MoleMan's GBA-script hack. **The page says it was made with AI assistance.** No source code is published. | **ROM size and mapper after patching are unknown.** If the patch expands the ROM to ExHiROM, that blocks snesrecomp (see §3.1). The patch format (IPS/BPS) is also unknown. Phase 0 settles all of this from the files themselves. |

Consequences:
- The hack is a moving binary target with no source. Pin it by the SHA-256 of the patch and of the patched ROM. Treat any new hack release as a new build target, not as an upgrade.
- Any disassembly labels that exist are for **vanilla** code only. New code in the hack has to be discovered by analysis and found by diffing it against vanilla.

## 2. Existing building blocks

| Project | What it gives us | Licence / status |
|---|---|---|
| **snesrecomp** (upstream: RetroPortingToolKit; **framework fork**) | A static recompiler for 65816 → C. It finds code, tracks M/X register widths and resolves indirect dispatch where it can. Code it cannot resolve runs in an **interpreter tier**, so nothing reachable is a hole. Hardware (PPU/APU/DMA/SPC700/DSP) comes from a C runtime derived from LakeSnes. Validation: TCP co-simulation against `interp816` stops at the first full-state divergence, and `snesref` checks framebuffer, audio and RAM against a libretro bsnes or Snes9x core. `hle_func` replaces a routine with hand-written C. There is per-game config (`bank*.cfg`, `symbols.toml`) and a `new_project` scaffolder. | PolyForm **Noncommercial** 1.0.0. Beta. Supports HiROM and LoROM; **ExHiROM and ExLoROM are unsupported**. |
| **a sibling hosting project** | Already builds a snesrecomp title (another title) natively **and to WebAssembly with bit-identical state and pixels**. It has a WebGL2 presenter, an AudioWorklet and a manifest per title (ADR 0008). Research note 30 there scoped FF VI as "a porting project, months". | Not published. |
| **everything8215/ff6** | A full ca65/ld65 disassembly of FF VI. It rebuilds US 1.0 and 1.1 byte for byte (Japanese is near-matching). The modules are field, battle, menu, sound, cutscenes, world map and more. Assets come from the user's ROM (`make rip`). Many routines are named; the rest are labelled by address. | GPL-3.0. Used **as a reference input only, never vendored** (this keeps the GPL out of our tree). |
| everything8215/ff6tools | An editor for the ROM data in the browser. Useful for reading map, event and monster data while debugging. | Tool. |
| snesrev zelda3 / smw / sm | The precedent for **hand-written** C reimplementations, verified by comparing RAM against an emulator running alongside. zelda3 is about 70–80k lines of C. | Precedent only. |
| GBAtemp "FF III disassembled, C reimplementation in progress" | Claims a matching disassembly and some functions rewritten in C. **No public repo**, and the claims are disputed in the thread. | Can't use. Watch for it. |
| clementgallet/ff6-tas wiki | TAS research: RNG, routes and input files. Its input movies are a ready-made **replay corpus** for regression gates. | Reference. |
| Ghidra 65816 / SNES loader (achan1989) | Usable for ad-hoc exploration. **Unmaintained**: the loader was archived on 2024-03-27, and the processor module needs M/X flags set by hand. | Low value here, because a full disassembly already exists. |
| "Reverse Engineer Anything" (REA) skills | Several community SKILL.md and MCP packages with this name (morluto, laaielichter, skills-hub). They target general binaries, apps and firmware. | **Unvetted third-party code.** Not needed, since disassembly plus co-simulation covers the job. If wanted, review the source before installing. |

## 3. Options

### 3.1 Option A — static recompilation on snesrecomp (framework fork) **← recommended core**
How it works: the ROM is the source of truth. The analyzer emits C per bank, unresolved code is interpreted, and the hardware is emulated. We then promote functions from interpreted (LLE) to AOT-compiled C, bank by bank, behind co-simulation gates.

- **Pros:** reuses a working framework *and* our working WASM/WebGL2 path. Correctness is checked by machine (co-sim divergence, snesref framebuffer/audio). The game is playable early, because the interpreter tier covers what isn't yet compiled. Disassembly import is a documented workflow (`DISASSEMBLY_AUTHORITY.md`). Mode 7 and HDMA are already in the runtime.
- **Cons / pitfalls:**
  - ExHiROM is unsupported. If the hack is ExHiROM, we either add mapper support to our fork (a contained change in the memory map) or convert the hack to 4 MiB HiROM (only possible if it fits).
  - The disassembly-authority exporter supports `asar65816` only. FF VI's disassembly is ca65, so we write a ca65 `.dbg`-based exporter. That is about a week, and it is upstreamable.
  - Many jump tables need dispatch config: the event script opcodes, battle commands, animation script and menu state machines.
  - The generated C is *machine-shaped*, not readable game logic. Readability comes later, through `hle_func` rewrites.
  - PolyForm Noncommercial: this is fine for personal use and our hosting, but it bars selling the result.
  - The framework is beta and moves quickly, so pin it (`external.pins`), as a sibling hosting project does.
- **Effort [estimate]:** boot to the title screen through the interpreter tier in 1–2 weeks. Whole game playable in hybrid mode within weeks. Full AOT coverage with gates passing on a full replay takes months.

### 3.2 Option B — hand-written C reimplementation (snesrev style)
- **Pros:** readable, moddable code, and the best base for a real OpenGL renderer and new features.
- **Cons:** FF VI is far bigger than zelda3, so this is **years** of expert work. Doing it big-bang means nothing is playable until very late.
- **Use it as Phase 6:** replace AOT functions with hand-written C one at a time through `hle_func`. The co-sim still checks each replacement. This is "decompilation by replacement", and it is the only safe way to get B.

### 3.3 Option C — matching decompilation (C that recompiles to the identical ROM)
- There is no C compiler for the 65816 that produces matching output. This is the very objection raised in the GBAtemp thread. **Not viable.** The disassembly's job is to supply authority: boundaries, symbols, and the split between code and data.

### 3.4 Option D — Rust
- No SNES recompiler emits Rust. There are three routes:
  - **D1:** keep the generated core in C and write the host and presenter in Rust over FFI. Note: the C must be compiled for wasm by the same toolchain (wasi-sdk or emscripten) and linked into a `wasm32-unknown-emscripten` or `wasm32-wasip1` Rust target.
  - **D2:** write a Rust emitter backend for snesrecomp. The analyzer is already partly Rust, but the authoritative emitter is Python, so this is a big fork.
  - **D3:** port hand-written `hle_func` code to Rust.
- **Recommendation:** C for the core, because it is proven native↔wasm bit-identical in our stack. Rust is optional for the host in Phase 5 or 6. Don't fork the emitter.

### 3.5 Option E — run an emulator core in WASM (bsnes or Snes9x via libretro)
- Trivial, with no recompilation and any ROM works. But it isn't the goal, and ADR 0008 in a sibling hosting project rejects it as the platform default. **Use it as the oracle** (`snesref`) and as a playable baseline only.

### 3.6 Option F — lift to LLVM IR or another custom lifter
- Nothing exists for the 65816. It would re-solve problems snesrecomp has already solved. **Rejected.**

## 4. Rendering target: "WASM or OpenGL"
- Phase 5: the snesrecomp PPU renders a framebuffer, which is presented through WebGL2 (browser) or OpenGL/SDL (native). This is the web-hosting path.
- Phase 6: a real GPU renderer needs PPU layer extraction (`HOST_OVERLAY_EXTRACTION.md`, `HD_MODE7.md`). It suits widescreen and an HD Mode 7 world map. It only makes sense once the frame model is stable.

## 5. Tooling for reverse engineering
1. **Disassembly + co-sim divergence + an emulator debugger** (Mesen2 or bsnes-plus with trace logs) is the main loop.
2. ff6tools and the disassembly `notes/` for understanding the data.
3. Ghidra only for one-off exploration of the hack's new code, with M/X flags set by hand. Skip installing it unless the hack delta is large.
4. REA-style skills: not adopted (unvetted, and redundant with item 1).

## Sources
- snesrecomp upstream README: https://github.com/RetroPortingToolKit/snesrecomp (also https://github.com/mstan/snesrecomp)
- Local: `README.md` and `docs/research/30-multi-title-feasibility.md`, `docs/decisions/0008-multi-title-strategy.md`, `<sibling>/snesrecomp/docs/{DISASSEMBLY_AUTHORITY,LLE_FIRST_ANALYSIS}.md` in the sibling web-hosting repo
- FF VI disassembly: https://github.com/everything8215/ff6 · editor: https://github.com/everything8215/ff6tools
- SNES Advance hack: https://cdromance.com/hacks/final-fantasy-vi-snes-advance
- GBA content: https://tcrf.net/Final_Fantasy_VI_Advance · https://www.cavesofnarshe.com/ff6/gba-espers.php?ff6mode=snes
- GBAtemp thread: https://gbatemp.net/posts/10917270/
- Ghidra plugins: https://github.com/achan1989/ghidra-snes-loader · https://github.com/achan1989/ghidra-65816 · https://retroreversing.com/ghidra
- REA skills: https://skillsllm.com/skill/rea · https://www.skillsdirectory.com/skills/laaielichter-reverse-engineer-anything
- TAS wiki: https://github.com/clementgallet/ff6-tas/wiki
