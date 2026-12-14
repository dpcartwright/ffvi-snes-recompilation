# 2026-12-05 — Phase 4 (Enhanced) readiness: what exists, what blocks it, first slice

Recon, every claim below re-checked by hand against the cited file. Nothing
was built or executed; this is a readiness statement, not a gate.

## Verdict

Phase 4 has **inputs, not plumbing**. The patched image, its derived authority pair and two helper
tools exist; the edition seam exists but is **inert** — it resolves `FF3_EDITION`, logs one line, and
returns a value nothing consumes (`port/src/game_rtl.c:107-118`, single reader is the log at
`:144-150`). There is no second generated tree, no second `recomp` config dir, no
`snesrecomp_target_program_module` call (`port/CMakeLists.txt:51-62,100` reference only `src/gen`),
and no per-edition save root (`main.c:57` declares one `sram_path = "save.srm"`).

## Measured delta (replaces three stale documents)

`tools/rom_delta.py vanilla/ff3_us_v1.1.sfc vanilla/ffvi_snes_advance_v1.7.sfc`:

- **241,517 changed bytes inside the 3 MiB base** + **217,464 non-padding bytes in the new upper
  banks `$F0-$FF`** = **458,981**.
- Code banks `$C0–$C5` + `$EE` account for **172,596** of the changed bytes; the rest is text, fonts
  and data (`$F2` alone 50,948 — the MultiFont insert, `docs/research/06` §A).
- HiROM, 4 MiB, internal header `$FFC0` = `0x31` in **both** images: **not ExHiROM**, so Phase 0.3's
  assumption holds and no mapper ADR is needed (`docs/research/04-rom-intake.md:12-24`).

**Correction to record:** `docs/plan/phases.md:43`, `docs/research/04-rom-intake.md:31` and
`specs/004-snes-advance-hack/spec.md:5` all quote "~254 KB new". The measured figure is **217,464**.

The derived authority (`authority/snes_advance_v1.7.authority.json`, `rom_sha256` = the patched image)
carries **41,533 instructions / 2,786,906 data bytes**, confined to 8 banks — i.e. it is only the
vanilla instructions that are byte-identical at the same address (`tools/hack_authority.py:41-47`),
with **zero instruction coverage of `$F0+`** and **no dispatch tables carried** (`:63-67`).

## The blocker nobody has written down

`external/snesrecomp/docs/CONTENT_VARIANTS.md:8-14` marks **recompiling ROM hacks as deprecated**, and
the framework's desktop host never calls `snes_variant_prepare` / `snes_variant_select` (no `variant`
reference in `runner/src/desktop/host_main.c`). The variant/registry/save-namespace machinery exists
as a library (`content_variant.c:347-357` gives non-builtin variants `saves/variants/<ns>/p<N>`;
`program_module.c:51-53` requires the module's `rom_size` + digest to match the image) — but **the
product has to drive it itself**, against a documented direction the framework has walked away from.

Two consequences the owner should rule on before Phase 4.1 is treated as routine:
1. `port/rom_identity.txt` is deliberately **single-valued** ("the single source of truth", `:1-13`,
   and a fork test pins that no consumer may carry its own digest copy). A second cartridge needs
   either a second identity source — breaking that rule — or an extension of the header format in
   the fork. 4.1's "a wrong patch fails the build" has no home today.
2. `SnesInit` would happily mirror a 4 MiB image (`snes_other.c:151-172`), but the identity check
   rejects it before boot, so **Enhanced cannot currently be launched by the host at all**.

If the framework's deprecation is firm, the alternatives are (a) the port owns variant selection
entirely (more of our code, on a deprecated library path), or (b) Enhanced ships as a second
*build key* of the same title rather than a second module in one binary — which contradicts ADR 0002
and the "one build, chooser at start" definition of done in `docs/plan/phases.md`. That is an ADR
decision, not an implementation detail.

## First committable slice, and its gate

**"Name the Enhanced module."** Two tools plus a test, touching neither Vanilla's code path nor any
generated code:

1. `tools/authority_to_layout.py` — authority v1 → `disassembly-layout.json` for one `rom_sha256`.
   This is the missing consumer: `port/snesrecomp/tools/disassembly_layout.py:25` looks for that file
   beside the cfg and `ingest_disassembly_authority.py:25-31` rejects a digest mismatch, so the
   existing authority pair is currently ornamental.
2. `tools/hack_module_descriptor.py` — emit a `module_v2.c` **descriptor** for the patched image via
   `v2_emit`'s module-descriptor path (`recompiler/v2/program_emit.py:156-213`): id `enhanced`,
   `rom_size` 4,194,304 and the digest only. Identity, no code, no ROM in the tree.

Gate (fork-style, no guest execution, no ROM committed):

```
cd port/snesrecomp && python3 -m pytest tests/test_hack_module_descriptor.py -q
```

asserting the descriptor's id/prefix, that `rom_size` and the 32 digest bytes come from a **fixture**
image (the fork's `write_fixture_rom` pattern — never the real ROM), that a bad digest is rejected,
and that the emitted file is byte-stable across two runs (the `test_regen_first_run_fixed_point.py`
idempotence rule).

**Why not Phase 4.2 (analyse the new code) first:** the carry-over authority is far too thin to seed
a root set (zero `$F0+` instructions, no dispatch tables), there is no cfg for any new bank, and its
gate would be co-sim numbers that only exist once a second generated tree runs. It is downstream of
this slice, not parallel to it.
