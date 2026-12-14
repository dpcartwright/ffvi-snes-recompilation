# 0002 — Vanilla or Enhanced: one product, edition chosen when play starts

Status: **accepted** (owner requirement, 2026-12-03) · Deciders: owner
Relates to: ADR 0001 (decision 1), `docs/plan/phases.md` Phase 4, `docs/research/04-*` (ROM intake)

## Decision
1. The SNES Advance hack is an **optional edition**, never a replacement. The final version
   ships **two editions** and the player picks one when starting to play:
   - **Vanilla**: Final Fantasy III (USA) v1.1, unchanged content.
   - **Enhanced**: the same game with the SNES Advance patch applied (new content, rebalances, fixes).
2. **Vanilla is the default, and Enhanced is always available** in the final version (owner,
   2026-12-03): no patch file, patched ROM or hash check at runtime decides whether it is offered.
   The only runtime input is the one Vanilla already needs.
3. **The choice is made before the guest boots** (before the title screen) and holds for the whole
   session. The two editions are different cartridges (different ROM image, generated code and
   SRAM layout), so there is no switching mid-game. Loading a save starts that save's edition.
4. **The chooser is a stub until Phase 5.** For now the edition comes from the command line or
   config (`--edition vanilla|enhanced`, `FF3_EDITION`, default `vanilla`). The interface behind it is
   final: the host resolves an edition **before** booting the guest and hands the runtime one cartridge
   (ROM image, its generated code, its save namespace). The Phase 5 start screen replaces only how the
   value is chosen.
5. **The patch is consumed at build time, not at runtime.** The build applies the owner's patch to the
   vanilla ROM, verifies it once against the digests in `external.pins`, recompiles the patched code,
   and embeds the Enhanced edition's code and the data it changes or adds (the delta against vanilla) in
   the binary as build artefacts. At runtime Enhanced boots from the same vanilla input plus the embedded
   delta, with nothing to match. Repo rules are unchanged: neither the patch nor anything derived from it
   is committed (build output only, as with all generated C).
   - Interim (until Phase 4.1 lands): while the delta isn't embedded yet, the stub may read the patch file
     at runtime for development only. It is not part of the final design.
6. **Saves are kept apart per edition**: separate save files/directories (desktop) and separate save
   identities (web: the ROM digest is already part of the key, so the patched image gets its own). A
   Vanilla save never appears in an Enhanced session or the other way round. Moving a save between them
   is out of scope unless the hack's own converter is adopted later (Phase 4.3).
7. **"Enhanced" means content.** Host-side improvements (GPU renderer, widescreen, HD Mode 7, Phase 6.2)
   are separate options that apply to either edition and must not change guest state.

## Consequences
- One binary per target architecture links **both** editions' generated code, each in its own
  namespace (symbol prefix per edition) with its own dispatch tables, and the runtime is told which
  one is live at boot. Build cost and binary size roughly double. Two binaries plus a launcher was
  considered and rejected: the choice must happen inside the game, on every target, including the
  browser, where a launcher can't start a second program.
- Every gate runs per edition: replay corpus, co-sim, zero-interpreter coverage, native↔wasm and
  multi-architecture hashes. Vanilla's gates must stay green while Enhanced is developed.
- Generated C, the patch and the embedded delta stay out of git as today. `external.pins` gains the patch
  digest and the patched-ROM digest, checked by the build, never by the player's runtime.
- Built binaries contain material derived from the third-party hack. They stay within the owner's own
  distribution , like the generated C.
- The web host treats the two editions as two cartridges of one title. The lobby offers the choice;
  rooms and saves are per edition.

## Implementation on the framework (2026-12-03)
The fork already has the pieces, so editions use them rather than a second pattern
(`external/snesrecomp/docs/CONTENT_VARIANTS.md`, `runner/src/content_variant.h`, `program_module.h`):
- **Vanilla** = the port's builtin stock variant `vanilla`, module `main`, save root `saves` (unchanged
  for existing saves). Registered in `port/src/game_rtl.c` (plan 2.4).
- **Enhanced** = a second builtin variant `enhanced` (save namespace `saves/variants/enhanced/p<N>`), with
  its own module generated with `--module-id enhanced --module-prefix enh` and linked through
  `snesrecomp_target_program_module`, so both trees live in one executable.
- The framework's `patch_path` source (runtime patch + hash) is marked deprecated upstream and is the
  "ROM matching" this ADR rules out. Enhanced instead needs a **builtin image source**: the port supplies
  the image from the vanilla input plus the build-embedded delta, with no runtime digest gate of its own.
  That is a small fork change (a port-provided image callback on a builtin variant), made in Phase 4.1.
- Switching follows the framework's host-driven session restart (`RtlWriteSram` -> `snes_free` ->
  `snes_variant_prepare` -> `SnesInit` -> `RtlReadSram`); the Phase 5 start screen can be the framework's
  picker (`variant_selector.h`) or a pre-boot screen on the same calls.

## Rejected
- **Enhanced only** (the earlier Phase 4 shape): drops the original game the owner wants to keep.
- **A separate Enhanced build or product**: two things to ship and keep in step, and no in-game choice.
- **Runtime toggling of individual hack features**: the hack is one patch over code and data;
  splitting it into toggles would mean re-engineering a third party's hack.
