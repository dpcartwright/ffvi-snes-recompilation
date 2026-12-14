# Desktop host: route boot through the content-variant registry

## What changes

`runner/src/desktop/host_main.c` (the framework's desktop host, pinned at
`c5b1c787` = vendored HEAD) is the only framework call site of `SnesInit`.
Before this change it never consulted the content-variant registry: it read
`argv[0]` and handed those bytes to `SnesInit`. A port that declared a
patched-image edition of its own ROM — or a second program inside the same
tree — therefore always booted the stock image.

The patch makes `SnesInit` receive the image of the **selected variant**,
resolved through `snes_variant_prepare` (`runner/src/content_variant.h:142`,
`runner/src/content_variant.c:411`), which already returns a builtin's
launched image or a malloc'd patched image and owns the digest / patch /
module-identity verification for it (`content_variant.c:198-266`). No new
image machinery is added: the resolver, the patch application and the digest
check are the framework's own and already pass `tests/run_c_tests.sh`
(`content_variant_test: all checks passed`, `rom_patch_test: all checks
passed`).

`runner/src/desktop/host_main.h` gains three identity fields on
`SnesDesktopHostGame` — `variant_id`, `variant_module`, `save_root` — all
`NULL`-defaulted, so a port's descriptor that does not mention them keeps its
current behaviour and its current layout at every offset above them
(`SnesDesktopHostGame` is a struct of fields; the three are inserted before
`default_config_ini` and the host's own `game->...` reads).

## The decision, stated

The framework's host:

1. **Registers the stock variant** (`HostStockVariant`) from the port's
   descriptor. It is always present and never removable — that is what the
   registry needs before `SnesInit` runs, because `SnesInit` asserts
   `g_rtl_game_info` (`common_cpu_infra.c:1273`) and `snes_variant_prepare`
   is what selects the module and the frame driver. A port that declares no
   variants of its own now also has exactly one registered variant and an
   active save root. That is the part of the change that is load-bearing
   today.
2. **Resolves** the variant to boot (`HostSelectVariantBoot`): the descriptor's
   explicit `variant_id`, else the player's last saved selection
   (`snes_variant_load_last_selection`), else the stock variant.
3. **Feeds it** (`HostPrepareVariant` → `snes_variant_prepare`) through the
   registry's verification, then hands the returned image to `SnesInit`.
4. **Falls back** to the stock game with the launched image when a declared
   variant is refused (wrong digest, patch missing, module not linked, patched
   image not matching its declared digest, or the variant's module not being
   this build). It reports which and why, and never blocks the stock game on
   a broken install. Only a **stock** refusal is fatal, and that path lands
   in the existing `error_reading` block.
5. **Rebuilds on switch** (`HostRebootForVariant`, `HostApplyVariantSwitch`)
   when the in-game picker confirms a new variant: flush the old namespace,
   `snes_free` + `SnesInit` around the new image, then `RtlReadSram` the new
   one, re-basing the frame ruler and the `disableRender` flag. This is the
   documented switch order (`content_variant.h:38-40`,
   `docs/CONTENT_VARIANTS.md:131-137`). The picker (`variant_selector.c`) was
   already wired to draw and to take a switch and is now actually driven
   (`HostVariantFrameInput`, `HostVariantTakeSwitch`, `HostVariantDrawOverlay`)
   by the frame loop, and its input word is filtered before `RtlRunFrame`
   exactly as its header prescribes.

## The `deprecated` note — what it means for this change

`content_variant.h:19-22` and `:74-76` mark `patch_path` /
`patch_target_sha256` as *"legacy patched-ROM support … retained for legacy
compatibility only. New mods reimplement hack behavior against the supported
stock ROM."* That is a statement about **mod authoring**, not about the host
wiring:

- It is not a reason to avoid this change. The alternative to the registry is
  what the host does today — no registry at all — and the host being blind to
  the registry is a bug, not a policy.
- It is, however, the reason to expect a **small** benefit from the patch half
  of the registry for this title. A patched image needs its own recompiled
  program module, and the framework's generator does not emit a patched
  tree; a variant whose declared `module_id` is not linked is refused by
  `check_declared` (`content_variant.c:264-271`). The patched-image path
  works only for a variant whose module is also linked into this executable —
  i.e. the *one-binary, two-trees* shape, where the port links a second
  generated tree. That is exactly what `port/CMakeLists.txt:84` wires
  `OPTIONAL` and `port/src/game_rtl.c:125-150` already resolves, and what
  the `enhanced` variant declaration would use.
- **Preferred alternative**, per the note: new content goes through the
  stock ROM and a module (`v2_emit --module-id`), not a patch file. If the
  goal is an edition of this game rather than a legacy-compatibility
  demonstration, the one-binary path (a second recompiled tree inside the same
  executable, selected by variant) is the supported shape and is unblocked by
  this change in exactly the way a patched image is. The framework's own
  `tests/v2/test_variant_demand.py` / `test_variant_dispatch_*.py` exercise
  the same shape.

**Recommendation:** land the host change. It is the smallest thing that makes
the framework's own registry real to the ports it already claims to support
(`docs/CONTENT_VARIANTS.md` already documents the host calling it), and it is
the only way the declared-variant / save-namespace / picker machinery gets
exercised. **Do not** adopt the patched-image half as the shipping mechanism
for an edition; treat it as legacy, and use the second-module variant shape
for an edition (see the `enhanced` triple in the status doc: source digest +
pinned BPS + target digest, byte-verified in-repo).

## Evidence of compilation

- `tests/run_c_tests.sh` runs its whole suite **before** the module-registry
  and content-variant sections because the `SNES lobby caps` section uses a
  `lib/recomp-net` path that is a submodule (not tracked) in a bare checkout,
  and `set -e` stops the run there. Run the relevant sections directly:
  `gcc -std=c11 -Wall -Wextra -Werror -O1 … tests/content_variant/content_variant_test.c
  runner/src/content_variant.c runner/src/variant_selector.c
  runner/src/program_module.c runner/src/rom_patch.c runner/src/crc32.c
  runner/src/sha256.c runner/src/snes_overlay_draw.c` →
  `content_variant_test: all checks passed` — the changed host file is not in
  that line, and that is deliberate: it is the *host*, not the registry.
- Syntax: `gcc -fsyntax-only -std=c11 -I <sdl stub> … runner/src/desktop/host_main.c`
  produces **51 errors both with and without the patch** — identical count,
  all from the same missing SDL/`recomp_input.h` headers (no SDL dev package
  installed on this box, no root). The change introduces **zero** new errors;
  no error names any `Host*Variant*` function. This is a syntax check, not a
  build.

## Files touched

- `runner/src/desktop/host_main.c` (+286/-4)
- `runner/src/desktop/host_main.h` (+9)

Patch: the build tree's `build/web/variant-boot.patch`
(378 lines, two files, `git apply --check` clean against `c5b1c787`; base blob
md5 `d1496704…` / `7ac2f8c3…` match the pinned commit exactly).
