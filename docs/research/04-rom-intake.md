# 04 — ROM and patch intake: compatibility check (Phase 0.2 / 0.3)

Date: 2026-12-01. Inputs: the project supplied `Final Fantasy III (USA) (Rev 1).zip` and
`FFVI_SNES_Advance_v1.7.zip`. Both are kept in `vanilla/` (git-ignored). Every figure
below comes from running `tools/rom_info.py`, `tools/bps_apply.py` and `tools/rom_delta.py`
on those files.

## Results

| Check | Vanilla FF III US v1.1 | SNES Advance v1.7 (Regular) | Verdict |
|---|---|---|---|
| Copier header | none | none | ✅ |
| Size | 3,145,728 (3 MiB) | 4,194,304 (4 MiB) | ✅ |
| CRC32 / SHA-256 | `c0fa0464` / `10eccc5d…96bc` | `d220d0ed` / `3c128e41…017f` | ✅ The vanilla CRC is the one the hack README lists for v1.1. The patched SHA-256 equals the README's and the `RELEASE_MANIFEST.json` `regular` hash. |
| Internal header | `FINAL FANTASY 3`, map `0x31` = HiROM + FastROM, cart `0x02` (ROM+RAM+battery), SRAM 8 KiB, version 1.1 | same header; checksum updated and correct | ✅ |
| Mapper | HiROM | **HiROM, 4 MiB (not ExHiROM)** | ✅ This clears the main Phase 0 risk |
| Coprocessor | none | none | ✅ |
| snesrecomp support | `CART_HIROM` maps `(bank & 0x3f) << 16`, i.e. 64 × 64 KiB = 4 MiB (fork tree vendored in a sibling hosting project, `runner/src/snes/cart.c`) | same | ✅ |
| Disassembly | everything8215/ff6 builds US v1.1 (`make ROM_VERSION=1`) | no source for the hack; delta below | ✅ for vanilla |
| BPS integrity | — | patch, source and target CRC32s all verified | ✅ |

**Phase 0.3 decision: no mapper ADR needed.** Both targets are standard HiROM, and the
fork supports them as they are.

## Size of the hack delta (`tools/rom_delta.py`)

Changed bytes inside the original 3 MiB: **241,517**. They are concentrated in the code banks:
`$C0` 14.3K (field), `$C1` 38.3K, `$C2` 27.9K (battle), `$C3` 63.1K (menu, almost the
whole bank), `$C4` 27.2K, `$C5` 7.4K, `$EE` 34.3K (world map), plus data banks `$CC–$ED`.
New banks `$F0–$FB` and `$FF` hold **217,464 non-padding bytes** — re-measured 2026-12-05 with
`tools/rom_delta.py`, correcting the ~254K first recorded here; per-bank breakdown and method in
`docs/status/2026-12-05-phase4-readiness.md`. `$FC–$FE` are empty.

Consequences for the plan:
- Phase 4 is bigger than the "weeks" first estimated. The menu bank is effectively
  rewritten, and roughly 250 KB of new code and data sit in `$F0+`. Vanilla disassembly
  labels for `$C3` will mostly not carry over. Treat the hack as a second, largely
  analysis-driven target: discover from the entry vectors and follow the calls out of vanilla code into `$F0+`.
- Helpful: the package ships **partial source** that the vanilla disassembly lacks:
  - `Tools/Compatibility_Patcher/GBA_Presentation/MultiFont/ASM/*.asm` (banks C0/C1/C3)
  - `Bestiary/Source/*.asm`
  - the `Dancing_Mad` MSU-1 driver
  - Python/JS build scripts

  These cover the *optional* editions; they could seed symbols where they overlap
  Regular `[UNVERIFIED: overlap not yet measured]`.
- The package states it was made with AI assistance and is still being revised (v1.7, 2026-11-27).
  Pin v1.7 Regular; any later version is a new target.
- The SRAM layout follows the save-converter notes in the package. The Regular profile keeps
  8 KiB SRAM; only the optional "Cartridge Font" patch needs 16 KiB.
- Editions other than Regular (MoleMan, TWUE, ROSE, MSU-1 "Dancing Mad"…) are built by
  the HTML patcher. They are **out of scope** until Regular passes its gates. MSU-1 is
  supported by snesrecomp if wanted later.

## Recommendation

Proceed with the plan unchanged:
1. Recompile vanilla v1.1 first (Phases 1–3), with the disassembly as authority.
2. Then add v1.7 Regular as the second target (Phase 4), with its estimate revised upward.

Practice saves in the package (`Practice Saves/*.srm`) are useful Phase 4 test fixtures.
They stay local and are never committed.
