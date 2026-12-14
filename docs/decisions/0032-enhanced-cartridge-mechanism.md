# 0032 — Enhanced cartridge mechanism: one executable, two modules, port-driven selection

Status: **accepted** (2026-12-06; owner veto window per `docs/plan/phases.md` "gates are
self-accepted: the runner runs the gate and reports, the owner can veto") · Deciders: owner (ADR 0002)
Relates to: ADR 0002 (edition chosen at game start), ADR 0001 (multi-target bit-identity),
`docs/plan/phases.md` (owner ruling 2026-12-05 evening, which paused Phases 4/5 pending this),
`docs/status/2026-12-05-phase4-readiness.md`, `docs/research/23`, `docs/research/25`,
the Phase-4 enhanced-boot report , `external/snesrecomp/docs/CONTENT_VARIANTS.md`.

## Context

The owner's 2026-12-05 ruling paused Phases 4 and 5 until "the Enhanced-cartridge machinery is settled
by an ADR". The stated reason: 4.1's one-binary/two-cartridge shape appeared to rest on framework
machinery that `CONTENT_VARIANTS.md:8-14` marks deprecated, that the desktop host never calls, with
`port/rom_identity.txt` single-valued — so Enhanced "cannot boot at all today".

Re-reading the evidence (2026-12-06, this session) narrows the blocker materially:

1. **The deprecation is narrower than the pause read it.** `CONTENT_VARIANTS.md:8-14` deprecates
   *third-party mods that recompile a patched ROM and select it through the legacy package patch/variant
   mechanism*. The same doc keeps documenting program modules and the **port-driven** pattern as
   first-party title work, and names a working precedent (Super Mario World / Super Mario All-Stars,
   `CONTENT_VARIANTS.md:16-24`). The desktop host is zero-variant **by design** there.
2. **`v2_emit` supports the module path end to end today**: `--module-id` / `--module-prefix`
   (`tools/v2_emit.py:226-235`), and the generated tree's `module_v2.c` carries the image digest that
   `runner/src/program_module.c:51-53` checks before `SnesInit`.
3. **The identity pair for the hack already exists and ingests**: `authority/snes_advance_v1.7.{authority,dispatch}.json`
   ingest against the patched image (`rom_sha256 = 3c128e41…`) with 41,533 instructions — verified this
   session (`build/auth-enh/`, `{instructions: 41533}`).
4. **The gap is a port-side API + identity extension, not a dead end**: `host_main.c` loads whatever image
   it is handed (`:4615-4622`); the one fork change ADR 0002 already names is a *port-provided image
   callback on a builtin variant* for the embedded Enhanced image.

## Decision

**Phase 4 uses shape (i): one executable per target links both editions' generated modules; the edition
is resolved before the guest boots and held for the session; the port drives variant/module selection.**

1. **Both modules in one binary.** Vanilla = the builtin variant `vanilla`, module `main`, save root
   `saves` (unchanged). Enhanced = a second builtin variant `enhanced` with its own generated module,
   `--module-id enhanced --module-prefix enh`, linked via `snesrecomp_target_program_module(... OPTIONAL)`
   so a build without the tree still works (the runtime then reports the module absent).
2. **Builtin image source (the one fork change).** A port-provided image callback supplies the embedded
   Enhanced image to `SnesInit` when the edition is `enhanced`; the framework's deprecated runtime
   `patch_path` (patch + hash at run time) stays unused — "no patch file, no ROM match at runtime".
3. **Identity is a format extension, not a rule break.** `port/rom_identity.txt` gains `enhanced_*` keys
   (`enhanced_rom_sha256`, `enhanced_rom_size`, `enhanced_rom_module_sha256`), parsed by the same
   `tools/rom_identity.py` and emitted as `SNESRECOMP_ENHANCED_*`; the file stays the single source of
   truth. The module's own recorded digest (`program_module.c:51-53`) is the **runtime** gate; the
   identity file is the **build-time** gate (4.1's "a wrong patch fails the build, never the player's
   session").
4. **Saves stay per edition.** The `enhanced` variant routes to `saves/variants/enhanced/p<N>`
   (`content_variant.c:347-357`); no Vanilla→Enhanced converter (ADR 0002 §6).
5. **Selection follows the framework's host-driven restart.** Nothing switches mid-game; the Phase 5.1
   start screen replaces only *how* the value is chosen, on the same `snes_variant_prepare → SnesInit`
   calls.

**Lifted:** the 2026-12-05 pause on Phases 4 and 5. Phases 4 and 5 restart with the boot slice below.
**Unchanged:** every Phase 3 gate and every per-edition gate (ADR 0002, ADR 0031); Vanilla's gates stay
green throughout.

## Rejected

- **(ii) Two separately-built cartridges.** Contradicts ADR 0002 §1 (the choice must happen inside the
  game, on every target, including the browser where a launcher cannot start a second program) and the
  Phase 5.1/5.3 "two cartridges of one title" framing. Its only real attraction — avoiding the fork
  affordance and the identity extension — is not worth invalidating the accepted product shape. Kept as
  the documented fallback if the owner rejects the fork change.
- **Driving the deprecated runtime patch/variant source.** It is exactly the "ROM matching" ADR 0002
  rules out; the builtin image source replaces it.

## Consequences

- **Build cost / size roughly double** (Phase 4.1 row; risk 7). The plan's own answer stands: generate the
  Enhanced tree as an `OPTIONAL` module, built in CI/nightly and locally as needed; for wasm, load the
  Enhanced module on demand behind the same edition seam (`docs/plan/phases.md` risk 7).
- **First boot slice is plumbing, not correctness.** The slice proves the machine + one module selection
  end to end, all-LLE. The `$F0+` new code stays interpreted; the story corpus and the picture gate are
  untouched. A title screen is **not** a green for 4.2/4.4.
- **Framework limitation found (recorded):** a `ram_routine` directive cannot coexist with a full 4 MiB
  image. **ERRATUM 2026-12-13 (doc 93):** the mechanism cited here was wrong. `synth_bank >= $80` /
  `analyze.rs:527-535` does not exist at HEAD (it survives only in stale `build/` checkouts; the old
  LoROM-shaped `off / 0x8000` arithmetic was replaced). The abort is the HiROM window check:
  `external/snesrecomp/recompiler-rs/src/rom.rs:161-175` yields a window only while `off < 0x40_0000`
  (asserted both ways at `rom.rs:277-278`), and `analyze.rs:542-558` (`one_window` / `rom.resize(start,0)` /
  `window(start).ok_or_else`) aborts inside the `ram_routine` loop when the appended blob crosses it.
  The limitation is real; the cited line numbers were not. The Enhanced generation therefore ships
  without the vanilla WRAM-routine directives (they are a vanilla coverage optimisation); a fork fix
  (~20 lines: append past the image or use a separate blob segment) is deferred to 4.2. Doc 93 also
  records the second half: the 121 shipped blobs are VANILLA WRAM captures, and whether the 4 MiB hack
  leaves those bytes at `$7E:5xxx/$7E:7xxx` is not answerable from this repo - it needs a live capture.
- **Fork changes carry a test-pinned single-identity rule** (`tools/rom_identity.py`); the extension is
  written *with* that test, not around it.
