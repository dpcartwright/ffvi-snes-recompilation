# 0001 — Static recompilation on the snesrecomp fork, C core, progressive HLE

Status: **proposed** · Date: 2026-12-01 · Deciders: owner
Evidence: `docs/research/01-recompilation-options.md`

## Decision (proposed)
1. Recompile FF VI (US) and then the SNES Advance hack (an optional Enhanced edition chosen at game
   start, never a replacement: ADR 0002) with **snesrecomp**, pinned to
   our fork of the framework (URL redacted). Changes we make go
   to that fork through its import procedure.
2. The core language is **C**, because it is the framework's output and is proven native↔wasm
   bit-identical in our stack. Rust is optional later for host and presenter code over FFI.
3. **everything8215/ff6** is the disassembly authority (boundaries and symbols) and is referenced,
   not vendored.
4. Readable code comes from **progressive `hle_func` replacement** under co-sim, not from a
   rewrite all at once.
5. A libretro emulator core is used **only as the oracle** (snesref), never as the shipped runtime.

## Rejected
Hand-written rewrite all at once (years of work, nothing playable for most of it); matching decompilation (no 65816 C compiler
produces matching output); a custom lifter or LLVM (re-solves what snesrecomp already solves); a Rust emitter fork (large, and
gives nothing D1 doesn't); an emulator core in wasm as the product (not a recompilation).

## Open
The mapper of the patched ROM (Phase 0.3) may need a second ADR covering ExHiROM support.

## Delivery contract (owner requirement, 2026-12-01)
The shipped product is **native code**. All 65816 game code is AOT-compiled to portable C and
built per target architecture (x86, ARM64, wasm32). Requirements:
- Phase 3 exit requires **zero interpreter-executed 65816 instructions** over the full replay. The
  interpreter remains only as a fail-loud safety net.
- The emulator core (snes9x via snesref) is a **test oracle only**. It is never linked into, or
  shipped with, the port.
- Fixed-function SNES hardware (PPU, S-DSP, DMA/HDMA) is modelled in C inside the same native
  binary, as in all SNES/N64 static recompilations. The SPC700 sound driver runs on a modelled
  SPC700 by default. Recompiling it is optional Phase 6.4.
- Phase 5.2b proves portability: x86, ARM64 and wasm32 builds produce identical state and
  pixel hashes.
