# Decomp-project symbol/naming conventions and tooling (decomp.me, splat, asm-differ, objdiff, decomp-toolkit, and the naming guides of SM64 / OoT / MM / Paper Mario / pokered)

Read-only web research, 2026-12-11. Every claim below is backed by a URL that returned HTTP 200 on
the exact path shown unless marked `[INFERENCE]` or listed under *Uncertain*. Focused on: how a
function gets its name, how *how it was named* is recorded, and how names stay honest over time.
Measured against our tree: `port/recomp/symbols.toml` (2,484 `[[func]]` entries; key counts —
`name`/`addr`/`bank`/`emit` 2484 each, `entry_m` 2259, `entry_x` 1796, `note` **48**, `interrupt` 16),
`tools/gen-lock.sh` / `gen-lock-check.sh`, `tools/check-no-rom.sh`, `tools/local_names.py`,
`.gitignore`, and `port/gen.lock`.

## Sources

- splat README — https://raw.githubusercontent.com/ethteck/splat/master/README.md
- splat `docs/Adding-Symbols.md` (the symbol-map format) — https://raw.githubusercontent.com/ethteck/splat/master/docs/Adding-Symbols.md
- splat `docs/Configuration.md` (options incl. `symbol_addrs_path`, `dump_symbols`, `dump_symbols_references`, `symbol_name_format`, `segment_symbols_style`) — https://raw.githubusercontent.com/ethteck/splat/master/docs/Configuration.md
- splat `docs/General-Workflow.md` (segment pairing, hints, `GLOBAL_ASM`/`INCLUDE_ASM`, label macros) — https://raw.githubusercontent.com/ethteck/splat/master/docs/General-Workflow.md
- splat `docs/Segments.md`, `docs/Quickstart.md`, `docs/Examples.md` (the project registry; Banjo-Kazooie is listed there) — https://raw.githubusercontent.com/ethteck/splat/master/docs/Examples.md
- splat `CHANGELOG.md` (the `create_config` / `$VRAM_$SEG` history) — https://raw.githubusercontent.com/ethteck/splat/master/CHANGELOG.md
- splat source, from `https://codeload.github.com/ethteck/splat/tar.gz/refs/heads/main`:
  `src/splat/util/symbols.py` (the `Symbol` record + parser + `default_name`),
  `src/splat/util/options.py`, `src/splat/segtypes/linker_entry.py`,
  `src/splat/scripts/create_config.py`, `src/splat/util/file_presets.py`,
  `pyproject.toml`, `.gitignore`
- objdiff README — https://raw.githubusercontent.com/encounter/objdiff/main/README.md
- objdiff `config.schema.json` — https://raw.githubusercontent.com/encounter/objdiff/main/config.schema.json
- objdiff WIT API — https://raw.githubusercontent.com/encounter/objdiff/main/objdiff-wasm/wit/objdiff.wit
- objdiff-cli report — https://raw.githubusercontent.com/encounter/objdiff/main/objdiff-cli/src/main.rs and https://raw.githubusercontent.com/encounter/objdiff/main/objdiff-cli/src/cmd/report.rs
- objdiff-web README — https://raw.githubusercontent.com/encounter/objdiff-web/main/README.md
- asm-differ README — https://raw.githubusercontent.com/simonlindholm/asm-differ/master/README.md
- asm-differ implementation — https://raw.githubusercontent.com/simonlindholm/asm-differ/master/diff.py
- decomp-toolkit README — https://raw.githubusercontent.com/encounter/decomp-toolkit/master/README.md
- decomp.me README — https://raw.githubusercontent.com/decompme/decomp.me/main/README.md
- decomp.me MCP server README — https://raw.githubusercontent.com/itsgrimetime/decomp-me-mcp/main/README.md
- Zelda MM style guide — https://raw.githubusercontent.com/zeldaret/mm/master/docs/STYLE.md
- Zelda MM contributing guide — https://raw.githubusercontent.com/zeldaret/mm/master/docs/CONTRIBUTING.md
- Zelda MM review guidelines — https://raw.githubusercontent.com/zeldaret/mm/master/docs/REVIEWING.md
- Zelda MM README — https://raw.githubusercontent.com/zeldaret/mm/master/README.md
- Zelda MM `Makefile` — https://raw.githubusercontent.com/zeldaret/mm/master/Makefile
- Zelda MM `.gitignore` / `.gitattributes` — https://raw.githubusercontent.com/zeldaret/mm/master/.gitignore
- Zelda MM tools: `tools/progress.py` — https://raw.githubusercontent.com/zeldaret/mm/master/tools/progress.py ;
  `tools/rename_sym.sh` — https://raw.githubusercontent.com/zeldaret/mm/master/tools/rename_sym.sh ;
  `tools/namefixer.py` — https://raw.githubusercontent.com/zeldaret/mm/master/tools/namefixer.py ;
  `tools/rename_global_asm.py` — https://raw.githubusercontent.com/zeldaret/mm/master/tools/rename_global_asm.py ;
  `tools/overlayhelpers/actor_symbols.py` — https://raw.githubusercontent.com/zeldaret/mm/master/tools/overlayhelpers/actor_symbols.py ;
  `tools/m2ctx.py` — https://raw.githubusercontent.com/zeldaret/mm/master/tools/m2ctx.py
- Zelda MM in-repo tool guide `docs/tools.md` — https://raw.githubusercontent.com/zeldaret/mm/master/docs/tools.md
- Zelda MM tutorial: `docs/tutorial/contents.md`, `docs/tutorial/beginning_decomp.md`,
  `docs/tutorial/other_functions.md` — https://raw.githubusercontent.com/zeldaret/mm/master/docs/tutorial/other_functions.md
- Zelda OoT README — https://raw.githubusercontent.com/zeldaret/oot/master/README.md
- Zelda OoT `docs/Documenting.md` — https://raw.githubusercontent.com/zeldaret/oot/master/docs/Documenting.md
- Zelda OoT `.gitignore` — https://raw.githubusercontent.com/zeldaret/oot/master/.gitignore
- Zelda OoT `docs/includes.md` — https://raw.githubusercontent.com/zeldaret/oot/master/docs/includes.md
- Zelda OoT `docs/decompiling_tutorial.md` (records the tutorial's deletion) — https://raw.githubusercontent.com/zeldaret/oot/master/docs/decompiling_tutorial.md
- Zelda OoT metadata-drift gate — https://raw.githubusercontent.com/zeldaret/oot/master/tools/check_disasm_metadata_unksyms.py
- Zelda OoT `tools/sym_info.py` — https://raw.githubusercontent.com/zeldaret/oot/master/tools/sym_info.py
- Zelda OoT rename ledger `tools/namefixer.py` — https://raw.githubusercontent.com/zeldaret/oot/master/tools/namefixer.py
- Zelda OoT `tools/permuter_settings.toml` — https://raw.githubusercontent.com/zeldaret/oot/master/tools/permuter_settings.toml
- Zelda OoT `undefined_syms.txt` (provisional raw-address names) — https://raw.githubusercontent.com/zeldaret/oot/master/undefined_syms.txt
- Zelda OoT `.clang-tidy` (strict parameter-name matching) — https://raw.githubusercontent.com/zeldaret/oot/master/.clang-tidy
- Zelda OoT `requirements.txt` — https://raw.githubusercontent.com/zeldaret/oot/master/requirements.txt
- Paper Mario README / `.gitignore` / `SETUP.md` / `CONTRIBUTING.md` — https://raw.githubusercontent.com/pmret/papermario/main/CONTRIBUTING.md
- pokered README / `.gitignore` / `INSTALL.md`; symbols on a branch — https://github.com/pret/pokered/tree/symbols
- pokecrystal README — https://raw.githubusercontent.com/pret/pokecrystal/master/README.md
- Dr. Mario 64 README / `.gitignore` — https://raw.githubusercontent.com/AngheloAlf/drmario64/master/README.md
- decomp.dev (progress index; now retired) — https://decomp.dev/
- Zelda progress shield endpoint — https://zelda.deco.mp/assets/csv/progress-oot-shield.json

## What these projects do

### How a function name is *formed*

**splat** separates the machine-generated placeholder from the human name, and the placeholder is a
function of the address. `Symbol.default_name` (`src/splat/util/symbols.py`) emits
`func_{suffix}` / `jtbl_{suffix}` / `D_{suffix}`, and `{suffix}` is
`symbol_name_format` (default `$VRAM`) or `symbol_name_format_no_rom` (default `$VRAM_$SEG`);
`name = given_name if given_name else default_name`. Overlay symbols therefore need both addresses
in their name because the same VRAM can recur across overlays. Segment symbols are auto-derived from
the segment name and section, with a style switch `segment_symbols_style` ∈ `["splat", "makerom"]`
(`src/splat/util/options.py`), which yields `{Segment}_ROM_START` / `{Segment}_VRAM_END` vs
`_{Segment}SegmentRomStart` / `_{Segment}SegmentEnd` (`src/splat/segtypes/linker_entry.py`). A
`to_cname()` sanitiser replaces `[^0-9a-zA-Z_]` with `_` and prefixes a leading digit.

**C-level naming is by project style guide, not by tool.** `zeldaret/mm` `docs/STYLE.md` `## Naming`
is a normative table — locals `camelCase`, globals `gCamelCase`, statics `sCamelCase`, struct members
`camelCase`, struct/enum types `PascalCase`, enum values and macros `SCREAMING_SNAKE_CASE`, files
`snake_case`, functions `SystemName_FunctionName`, names are "big-endian"
(`DM_RAVINE_STATE_ACTIVE`, not `DM_RAVINE_ACTIVE_STATE`), action functions are present-tense verbs
(`{...}_Talk`, `{...}_FallToGround`), setup functions `Setup{name of action}`; and "Ideally names
should be both short and clear, although it's better to be clear than short." The same rules are
restated as reviewer checkboxes in `docs/REVIEWING.md` (`TitleCase` `DmRavine`, `DmRavine_Init`,
`g`/`s` prefixes). `zeldaret/oot` ships no naming table — its `docs/` has the comment/documentation
guide (`docs/Documenting.md`: `/**` function blocks, `@param`/`@return`/`@see`/`@note`,
`//! @bug`, file-level `@file`/`@brief`) plus `docs/includes.md`; its README points at Discord and the
website only. [INFERENCE: SM64's `include/textcode.h` / `docs/*` naming rules could not be fetched —
see *Uncertain*.]

**The same name must appear at three layers, and each layer is generated from one source.** In splat
a `c` segment causes per-function assembly under `{asm_path}/nonmatchings/<segment>/<name>.s`; the
`.c` references it via `INCLUDE_ASM`/`GLOBAL_ASM`, whose *string argument is the name*
(`docs/General-Workflow.md`). Label macros are generated so the assembler can express the kind of
symbol: `glabel` (function), `alabel` (alternative entry), `jlabel` (jump-table label), `dlabel`
(data), `endlabel`/`enddlabel`, and `nonmatching` (`docs/General-Workflow.md`, generated by
`src/splat/util/file_presets.py`). On rename the `.s` filename has to follow: MM ships
`tools/rename_global_asm.py` precisely so — "Will rename the single-function assembly files in
`asm/non_matchings` when the function they contain has been renamed"
(https://raw.githubusercontent.com/zeldaret/mm/master/tools/rename_global_asm.py, described in
`docs/tools.md`).

### How a name's *provenance/kind* is recorded

**splat's curated map is the only de-facto metadata schema in the ecosystem.** One line per symbol,
`symbol = address; // key:value key:value`, parser-enforced by `assert line.count(";") == 1` in
`src/splat/util/symbols.py` (`osInitialize = 0x801378C0; // type:func`). Accepted attributes, read
exhaustively from the parser: `type`, `size`, `rom`, `segment`, `name_end`, `filename`, `visibility`,
`function_owner`, `align`, `absolute`, `defined`, `extract`, `ignore`, `force_migration`,
`force_not_migration`, `allow_addend`, `dont_allow_addend`, `can_reference`, `can_be_referenced`,
`allow_duplicated`, `use_non_matching_label`. Types are `func`, `jtbl`, `jtbl_label`, `label`,
`alabel` plus data types (`s8`…`u64`, `f32`, `Vec3f`, `asciz`, `char*`), and any custom type starting
capitalised; any unknown type errors. `docs/Adding-Symbols.md` states it plainly: "This file is an
input to splat, it should **NOT** be passed to the linker (pass `undefined_syms_*.txt` files to the
linker)". `symbol_addrs_path` accepts a list so a project may split the map across files.

The in-memory `Symbol` dataclass is the closest thing to a provenance record:
`given_name`, `given_name_end`, `given_size`, `given_filename`, `given_visibility`, `rom`, `type`,
`segment`, `defined`, `referenced`, `extract`, **`user_declared`**, `function_owner`,
`linker_section`, `allow_duplicated`, `can_reference`, `can_be_referenced`, `unknown_segment`,
`absolute`, `seg_meta`. The `user_declared` field is the only confidence/provenance-ish bit present;
there is **no** field for *why* a name was chosen, no evidence pointer, no confidence, no
`how_determined`. So splat records *what kind* a thing is and *which segment owns it*, not *why the
human chose that name*.

**The machine-generated counterpart keeps provisional names honest.** `create_undefined_syms_auto`
writes `undefined_syms_auto.txt` and `create_undefined_funcs_auto` writes
`undefined_funcs_auto.txt`; the `defined` attribute suppresses an entry from
`undefined_syms_auto.txt`. The auto map *must* stay consistent with the curated one, and
`undefined_syms.txt` (OoT root) shows the provisional form used for data: `D_01000000 =
0x01000000;`, with a `// z_kankyo, z_demo_kankyo, ...` ownership comment (`undefined_syms.txt`).

**`tools/disasm/<version>/{functions,variables}.txt` is a metadata file that lives outside the map.**
MM's rename script greps `tools/disasm/**/functions.txt` and `tools/disasm/**/variables.txt`, and the
MM build consumes a `spec/spec` plus `spec/*.inc` (`Makefile:279`) so the split/segment list itself is
committed input. [INFERENCE: the exact syntax of MM's `functions.txt` was not fetched; the file, not
its schema, is the observable.]

### How names are kept honest over time

1. **A build that must match, per commit.** Every project above has one. MM's `Makefile` supports
   `COMPARE=1` → `@md5sum -c $(BASEROM_DIR)/checksum.md5` and a `CC_CHECK` pass with
   `-Werror` (`RUN_CC_CHECK ?= 1`), so a rename cannot be committed while breaking the build; the
   Jenkins agent checks "the contents of the spec" and the warnings files
   (`docs/CONTRIBUTING.md`: `make` OK, `./tools/format.py`, "New variables & functions should follow
   standard naming conventions", `tools/warnings_count/check_new_warnings.sh`).
2. **A rename ledger, reviewed as code.** MM and OoT both ship `tools/namefixer.py` holding a
   `wordReplace`/`simpleReplace` dictionary of old→new names applied repo-wide (MM's is 81.6 KB,
   OoT's 23.4 KB) — a *name migration committed to the repo*. MM adds
   `dictSanityCheck()`: refuses to run if any key is also a value, because "This would produce
   unintended renames". MM also ships `tools/rename_sym.sh` and the docs warn it explicitly:
   "**Be very careful with this script**: it has no sanity checks".
3. **A metadata-drift gate.** `oot/tools/check_disasm_metadata_unksyms.py` reads the linker `.map`
   and `build/<version>/undefined_syms.txt`, then for `tools/disasm/<version>/{functions,variables}.txt`
   reports symbols "that are neither in the map nor in undefined_syms.txt" with the human sentence
   "Were they renamed and the disasm metadata not updated? (or is the map out of date?)" and exits 1.
   An explicit allow-list (`IGNORE_NTSC_1_2_SYMS_MISSING`, entries like
   `func_800ADC5C_unknown`) records the *known-stale* names rather letting them pass silently.
4. **A score, per function, in machine-readable form.** `asm-differ/diff.py` exposes
   `--format json` (choices `color|plain|html|json`) and emits `current_score`, `max_score`,
   optional `previous_score` (`max_score = len(lines1) * config.penalty_deletion`,
   penalties `penalty_stackdiff=1, penalty_regalloc=5, penalty_reordering=60,
   penalty_insertion=100, penalty_deletion=100`); `-3`/`-b` add a third column so the *previous
   attempt* is diffable; `--write-asm` and `--base-asm` let you move a function between machines;
   `-d/--diff-function-symbols` diffs the function symbols themselves. It also
   infers a symbol pairing (`check_for_symbol_mismatch` builds a `symbol_map: Dict[str, str]` and
   scores mismatches) — a *name-equality* check embedded in a diff tool.
5. **A per-unit symbol mapping and per-function display metadata.** objdiff's
   `config.schema.json` defines `units[].symbol_mappings` ("Manual symbol mappings from target to
   base") and `units[].metadata` with `complete`, `source_path`, `auto_generated`,
   `progress_categories[]`. Its WIT API models what is displayed per function:
   `symbol-info{name, demangled-name, address, size, kind(function|object|section|unknown),
   section, section-name, flags(global|local|weak|…|size-inferred|compiler-generated), align,
   virtual-address}` and `symbol-display{info, target-symbol, match-percent:option<f32>,
   diff-score:option<tuple<u64,u64>>, row-count}`.
6. **Progress, exported and diffable.** `objdiff-cli report generate -f json|json-pretty|proto` plus
   `objdiff-cli report changes <previous> <current>` (both in
   `objdiff-cli/src/cmd/report.rs`). MM's `tools/progress.py` has `text|csv|shield-json`; the CSV row
   is `[version, timestamp, git_hash, src, total, …, asm, len(non_matching_functions), …]` built with
   `git.Repo().head.object`, i.e. **progress is tied to a commit hash**, and the
   `--matching` flag distinguishes "decompiled" from "matched" (`adjective = "decompiled" if not
   args.matching else "matched"`). The shield JSON shape
   `{"schemaVersion":1,"label":"progress","message":"100%","color":"brightgreen"}` is live at
   https://zelda.deco.mp/assets/csv/progress-oot-shield.json. Paper Mario publishes four region
   shields (`progress_us_shield.json` etc.) and MM's README badge points at
   `zelda.deco.mp`.
7. **Two named states for unfinished work, both committed.** `#ifdef NON_MATCHING` (equivalent
   behaviour, not byte-identical) and `#ifdef NON_EQUIVALENT` (neither), each with the assembly
   `#else` branch kept beside it — MM `docs/CONTRIBUTING.md` and Paper Mario
   `CONTRIBUTING.md` both spell out the template and "please leave a comment above the function with
   a brief description of the issue(s)". splat records the same state machine-side:
   `nonmatchings_path`/`matchings_path`, the `nonmatching` label macro, and
   `use_non_matching_label` ("keep handwritten assembly extracted by splat without counting against
   the total matching progress"; `docs/Configuration.md`: "useful for other tools that consume the
   build artifacts"). MM's `Makefile` builds with `-DNON_MATCHING` when `NON_MATCHING=1`, so an
   unfinished function is *still compiled and checked* in the CI shape.
8. **Reservation, not code review alone, prevents duplicate naming work.** MM's
   `docs/CONTRIBUTING.md`: "We track who is working on what on some Google Sheets available in the
   Discord… mark it as Reserved… If you unreserve a file on which you have useful progress, please
   leave a link to your branch in the Notes column". `docs/tools.md` lists a *retired*
   "Reservation Tracking" section, i.e. it moved out of the repo deliberately.
9. **Shared naming substrate via a platform, not per-project.** decomp.me hosts scratches and
   *presets*; objdiff's schema has `units[].scratch{platform, compiler, c_flags, ctx_path,
   build_ctx, preset_id}`, so a project commits the recipe that makes a function compilable off-tree;
   the decomp.me MCP server README describes fetching scratches, compiling, and searching "through
   massive header files (45k+ lines) to find type definitions and struct layouts". MM/OoT generate
   the context (`tools/m2ctx.py` → `ctx.c`, git-ignored in both) and hand it to `mips_to_c`; Paper
   Mario documents the same loop in `CONTRIBUTING.md`.
10. **Derived-name propagation, and renames across non-C naming surfaces.** MM
    `tools/overlayhelpers/actor_symbols.py` hardcodes the actor slot→`ovl_…` name table so names are
    *generated* from a table, not hand-written per site, and MM's tool guide documents
    `tools/graphovl.py`: "Creates a graph of action functions (black and green arrows) and function
    calls (blue arrows) for a given overlay file", run by overlay name
    (`./tools/graphovl/graphovl.py En_Firefly`) — name-coupled structures beyond C
    (`https://raw.githubusercontent.com/zeldaret/mm/master/docs/tools.md`). A rename is therefore a
    repo-wide, multi-file, multi-surface operation — hence the ledgers and the drift gate. MM also
    documents `tools/actorfixer.py`: "Provided it is kept up-to-date with function renames, you can
    run this to automatically update your branch with the new names".

### `gdk` — a negative finding

`gdk` is **not** a splat tool. splat's `pyproject.toml` declares `name = "splat64"` and exactly one
console script, `splat = "splat.__main__:splat_main"`; `gdk` appears nowhere in README, CHANGELOG,
docs or source. splat's README routes GameCube/Wii elsewhere: "For Gamecube / Wii projects, see
[decomp-toolkit]". In decomp-toolkit the closest CLI is `dtk` and its own README calls two of its
subcommands misnamed ("`dol diff` … (Yes, not DOL. It's misnamed.)"; "`dol apply` … (Again,
misnamed.)"). [INFERENCE] `gdk` as a splat-adjacent tool exists only in our project's assumptions;
we found no repo named `gdk`, `gdk-splat` or `afunc` under any discoverable owner, so **the brief's
`gdk` and per-function-YAML premises are unsupported.**

### What is committed vs kept private

Every project commits: the curated symbol map, the segment/split spec, the naming ledger
(`namefixer.py`), the style/review docs, and the rename helpers.

None commits, and each ignores: the ROM, the extracted disassembly, the build tree, generated
include-context, and machine-generated artifacts.

| Repo | ROM | Disasm/extracted | build | generated config/context | notes |
|---|---|---|---|---|---|
| `zeldaret/mm` | `*.z64`, `*.n64`, `*.v64` | `extracted/`, `asm/`, `data/` | `build/`, `expected/` | `ctx.c`, `ctx.c.m2c`, `.make_options.mk`, `graphs/`, `docs/doxygen/` | committed naming ledger + `spec/`; per-user ignores documented *in* the file ("`git config core.excludesFile …` / edit `.git/info/exclude`") |
| `zeldaret/oot` | `*.z64`, `*.n64`, `*.v64` | `extracted/` | `build/`, `expected/` | `ctx.c`, `compile_commands.json`, `graphs/` | `docs/decompiling_tutorial.md` records the tutorial was *deleted* and left a pointer to the last revision |
| `pmret/papermario` | `baserom.*`, `*.z64/v64/n64` | (splat cache `.splat_cache`) | `build/`, `expected/`, `build.ninja`, `.ninja*` | `ctx.c`, `ctx.c.m2c`, `*.ld`, `*.elf`, `*.o`, `/ver/*/assets`, `include/ld_addrs.h`, `include/message_ids.h`, `include/sprite/`, `include/map`, `tools/permuter_settings.toml`, `tools/to_rename.txt` | explicit warning comment: "** DO NOT UNIGNORE THESE FILES!! SEE THE FOLLOWING LINK IF YOU'RE MODDING ASSETS:**" pointing at a wiki page |
| `AngheloAlf/drmario64` | `*.z64`, `*.n64`, `*.v64`, `*.sym` | `asm/` | `build/`, `bin/` | `.splat/`, `.make_options`, `ctx.c`, `ctx.c.m2c`, `*.o` | scratch files `asdf.c/txt/py` ignored too |
| `pret/pokered` | builds ROMs but `.gb/.gbc/.patch` ignored | — | `*.o`, generated graphics `*.1bpp/2bpp/pic` | `*.map`, `*.sym` ("rgbds extras") | **symbol map lives on its own branch** `symbols` (`pokered.sym` header "; File generated by rgblink", 21,127 address-keyed rows: `00:0061 DisableLCD`, `00:006b DisableLCD.wait`) and is linked from README as "Symbols"; `roms.sha1` commits the expected hashes; CI runs `rgbds v1.0.4` and rebuilds |
| `ethteck/splat` (the tool) | `*.n64`, `*.z64`, `*.yaml` | — | `*.ld` | `uv.lock` | no `build/` rule at all — that convention belongs to consuming projects |

Two structural choices worth noting: **pokered separates the *derived* symbol map from the source**
(generated by `rgblink`, published on a branch, not merged) and every N64 project separates the
**per-user** ignore file from the shared one — the ignore file documents how to extend it without
editing it.

## Gaps vs our project

1. **No provenance field at all.** Our `symbols.toml` has `name/addr/bank/emit/entry_m/entry_x/
   interrupt/note`; the `note` is free text (48 of 2,484 entries) and is the only carrier of "how the
   name was determined". splat's `user_declared` and `use_non_matching_label` are the only
   provenance-ish bits in the ecosystem — so we can adopt a richer schema than any of them *and*
   stay inside a "attribute list on one record" idiom, which every one of them uses.
2. **No machine-checkable naming convention.** MM's rules are prose in `docs/STYLE.md` + reviewer
   checkboxes in `docs/REVIEWING.md`; nothing lags them. Our gate (`tools/check-no-rom.sh`) is
   about ROM material, not names; `tools/local_names.py` strips/applies names but asserts only the
   `sub_[0-9A-F]{6}` shape plus the `I_RESET`/`I_NMI` keep-list. Adopting a per-prefix lint is ours,
   and MM/OoT give us the precedent of "the same rules as a checklist a reviewer runs".
3. **Metadata-drift gate: we have the analogue and it is the strongest thing here.**
   `tools/gen-lock.sh`/`gen-lock-check.sh` already record `symbols_toml_digest` — so
   `port/gen.lock` *is* the naming-audit artifact; `check_disasm_metadata_unksyms.py` shows the
   useful error phrasing and the explicit allow-list. We have no *name*-vs-*program* check: gen.lock
   records a digest, not a name state.
4. **No rename ledger.** MM/OoT commit `namefixer.py` (with a sanity check that refuses a key that
   appears as a value) plus `rename_sym.sh` / `rename_global_asm.py`; our renames are per-file edits
   with no ledger and no propagation check.
5. **No per-function score, exported.** asm-differ emits `current_score`/`max_score`/
   `previous_score` as JSON; objdiff emits `match-percent` + `diff-score` per symbol and a whole
   project JSON report with a `changes` diff against the previous report. Our co-sim gates on
   equality of `of` only: pass/fail, no score, nothing exported.
6. **No named intermediate state.** `NON_MATCHING` / `NON_EQUIVALENT` and splat's
   `use_non_matching_label` mark "understood but not exact" as *data*. Our tree carries no
   such marker: the `[[func]]` key set is exactly `name, addr, bank, emit, entry_m, entry_x,
   interrupt, note` (per-key counts 2484/2484/2484/2484/2259/1796/16/48). `emit = true` on all 2,484
   entries means every listed symbol is promoted, and `port/recomp/*.cfg` contains no `force_lle`
   directive at all in the current committed tree (grep across all ten bank configs: 0 matches), so
   even the one flag that *did* record a tier decision is gone. There is no field that says "this
   name is understood but unproven".
7. **No provenance-vs-confidence distinction in the commit gate.** We have the right *boundary*
   already — `tools/local_names.py` keeps GPL-derived readable names out of git (`strip`→`sub_BBAAAA`,
   `apply`→disassembly names, owner decision 2026-12-02) — and our docs note
   "`check-no-rom.sh` cannot see a name leak; this script's `strip` direction is the safety".
   pokered's `symbols` branch and splat's "input to splat, not to the linker" both show the same
   shape we have: *the name map is a generated/derived artifact, kept off the primary tree*.

## Transferable practices

1. **Two-name discipline: placeholder name + human name, and the placeholder is derived from the
   address** — removes the "did I guess a name?" failure mode by construction — splat
   `Symbol.default_name`, `symbol_name_format` `$VRAM` / `$VRAM_$SEG`
   (https://raw.githubusercontent.com/ethteck/splat/master/docs/Configuration.md).
2. **One record per symbol with a whitespace-separated `key:value` attribute list** — a schema our
   TOML can grow additively without breaking existing parsers — splat
   `docs/Adding-Symbols.md` + `src/splat/util/symbols.py`.
3. **Type/kind on the record, with a closed vocabulary and an error on unknown values** (`type:func`
   / `jtbl` / `label` / `alabel`) — splat `docs/Adding-Symbols.md`.
4. **Ownership attributes that disambiguate the same address in multiple containers** (`rom`,
   `segment`) — directly applicable to our `$7E`/`$7F` WRAM and bank-relevant
   addresses — splat `docs/Adding-Symbols.md`.
5. **Two generated auto maps (curated vs machine-inferred) whose intersection is checked** — exactly
   the digest-vs-program check we lack — splat `create_undefined_syms_auto` /
   `undefined_syms_auto.txt` (`docs/Configuration.md`); OoT
   `tools/check_disasm_metadata_unksyms.py`.
6. **A committed rename ledger, with a sanity check refusing a key that is also a value** — MM
   `tools/namefixer.py::dictSanityCheck`, OoT `tools/namefixer.py`.
7. **Explicit allow-lists for known-stale names, with the stale entries spelled out** — OoT
   `IGNORE_NTSC_1_2_SYMS_MISSING` (`func_800ADC5C_unknown`…).
8. **`how-uncertain` as committed syntax rather than prose**: `NON_MATCHING` vs `NON_EQUIVALENT`,
   with the assembly kept beside the C in an `#else` branch; splat's
   `use_non_matching_label` so an unfinished function does not count as progress — MM
   `docs/CONTRIBUTING.md`, Paper Mario `CONTRIBUTING.md`, splat `docs/Configuration.md`.
9. **Per-function score exported as JSON, plus a third column for the previous attempt** — so
   "did this rename/attempt help?" is measurable, not asserted — asm-differ `diff.py`
   `--format json`, `TableData{current_score,max_score,previous_score}`; objdiff
   `symbol-display{match-percent,diff-score}`.
10. **Whole-project machine-readable progress report + a `changes` diff against the previous report**
    — the pattern for a per-name/per-function report over time — objdiff
    `objdiff-cli report generate|changes`; MM `tools/progress.py` (CSV row carries
    `git_hash` + `timestamp`; `--matching` = "matched" vs "decompiled").
11. **Review as a checklist of naming rules, kept separate from the style guide** so a reviewer's
    answer is binary per rule — MM `docs/REVIEWING.md`.
12. **"Better to leave it unnamed than name it wrongly"**, stated as a rule, plus "it is fine to make
    a note of something you are not sure about when PRing, it means the reviewers will pay special
    attention to it" — MM `docs/STYLE.md`.
13. **Reservation tracking with an obligation to hand over a branch link on unreserving** — MM
    `docs/CONTRIBUTING.md`.
14. **The derived name map on its own branch, generated from the link's map file** — the copyright
    idiom closest to ours — pokered `symbols` branch
    (https://github.com/pret/pokered/tree/symbols); splat's warning that `symbol_addrs.txt` is an
    input, never passed to the linker.
15. **`expected/` — a known-good copy of the build tree regenerated only from an OK ROM** so diffs by
    name are possible after a rename: MM `make diff-init` described in
    `docs/tutorial/beginning_decomp.md` ("you need to remake `expected` if you want to diff a
    function you have renamed: `diff.py` looks in the mapfiles for the function name, which won't work
    if the name has changed!").
16. **Commit the input hashes: `roms.sha1` in pokered, `sha1:` in the splat YAML header** (written by
    `create_config.py`) — our ROM-hash-in-lockfile discipline already matches.
17. **Per-user ignore without editing the shared `.gitignore`** (`core.excludesFile`,
    `.git/info/exclude`) — documented inside MM's `.gitignore`.
18. **`objdiff.json` recommended to be generated by the build script and git-ignored** ("If your
    project has a generator script … it's highly recommended to generate the objdiff configuration
    file as well. You can then add `objdiff.json` to your `.gitignore`") — objdiff README: a
    per-machine view, not committed state.
19. **`.clang-tidy` strict parameter-name matching as an executable naming rule**
    (`readability-inconsistent-declaration-parameter-name`, with
    `readability-inconsistent-declaration-parameter-name.Strict = 1`: "Require argument names to match
    exactly (instead of allowing a name to be a prefix/suffix of another)") — OoT `.clang-tidy`.
20. **Retired-tool documentation** — MM's `docs/tools.md` keeps a "Retired tools" section
    instead of deleting knowledge; OoT deletes the tutorial and links the last revision that had it.
21. **A decompilation project should state explicitly that it is not a PC port** — MM/OoT READMEs
    ("It is not producing a PC port" / "It is not, and will not, produce a PC port") and the
    decomp.dev sunset note treat conflation of the two as the damage. Our goal 3 (browser wasm)
    should be described with the same distinction.

## Adopt first

### 1. Add `kind`, `owner`, `how`, `evidence`, `confidence` to each `[[func]]` record (provenance schema)

The schema is splat's attribute-list shape, carried into TOML so the tools that consume
`symbols.toml` (`tools/why_lle.py`, `tools/infer_entry_widths.py`, `tools/local_names.py`, the
generator via `port/recomp/generate.toml`) keep parsing it, with the two provenance fields nobody in
the ecosystem has. Proposed fields, each chosen to correspond to something fetched, not invented:

```toml
[[func]]
name = "sub_C10BA7"          # placeholder form, splat-style (default_name), until proven
addr = "0ba7"
bank = 0xc1
emit = true
entry_m = 1
entry_x = 0
interrupt = true

# --- provenance (new) ---
kind = "func"                    # splat's closed vocabulary: func|jtbl|jtbl_label|label|alabel
owner = "bankc1"                 # which container's address this is (splat `segment`/`rom`)
how = "capture"                  # how the name was determined, ONE of:
                                 #   vector  = ROM interrupt/reset vector
                                 #   jump    = reached via a JSR/JSL/JML in the disassembly
                                 #   table   = reached via an indirect_dispatch target entry
                                 #   capture = reached by a tier-2 capture observation
                                 #   lle     = force_lle pin in port/recomp/*.cfg
                                 #   manual  = hand assignment, no recorded evidence
confidence = "proven"            # one of: proven | indicated | tentative | placeholder
evidence = ["tier2:2026-12-10:c9pk14", "capture:2026-12-04"]
revisit = "2026-12-31"
```

Rules, mirroring what those projects enforce:
- `how`/`confidence` are **closed vocabularies**, and an unknown value is an error (splat: "Any other
  type will produce an error", `check_valid_type` in `src/splat/util/symbols.py`).
- `placeholder` is the default and needs no `evidence`; `proven` REQUIRES at least one `evidence`
  token naming a capture id, a capture record, or a config file:line. This is the machine-checkable
  form of MM's "it is better to be clear than short" and "better to leave it unnamed than name it
  wrongly".
- `interrupt = true` already exists and is our own evidence-bearing flag, so `interrupt`/`entry_m`/
  `entry_x` should be reported *as evidence* by the gate when they contradict `how`
  (an `interrupt = true` entry cannot have `how = "jump"`).
- Add an allow-list block, in the style of OoT's `IGNORE_NTSC_1_2_SYMS_MISSING`, for entries whose
  `confidence` is *known stale* — `tools/check-naming.sh` reports them separately from the drift
  failures and exits nonzero only for drift.

### 2. A two-way name↔program audit, wired into `gen.lock`

Adopt OoT's `check_disasm_metadata_unksyms.py` shape against our own `gen.lock`:

- Recompute `symbols_toml_digest` via `tools/gen-lock.sh --print` (already implemented) and compare
  to `port/gen.lock`;
- **new:** for each `[[func]]` with `how ∈ {jump, table}` assert an entry fact exists for that
  address in the generated program's manifest, and for each `confidence = "placeholder"` assert
  `name == sub_<6 hex>` matching `addr`+`bank` (the regex our `tools/local_names.py` already uses);
- report the failure with OoT's sentence pattern: "Were they renamed and the generated program not
  regenerated? (or is the lock out of date?)".

Concrete first step: extend `tools/gen-lock.sh --print` to emit
`symbol_names_digest` and `symbol_confidence_counts = proven:N/indicated:N/tentative:N/placeholder:N`
alongside the existing `emit_counts = true:2484/false:0` key; the schema-grows-additively rule in
`tools/gen-lock-check.sh` already tolerates new keys, so a new key reports as `note` and does not
fail until committed. Then make the gate run in CI:
`tools/gen-lock-check.sh` (exit 1 = drift) and the naming check.

### 3. A rename ledger + a committed score, instead of ad-hoc renames

Adopt MM's `tools/namefixer.py` idiom: a committed ledger of `old → new` with a
`dictSanityCheck`-equivalent refusing any key that also appears as a value, applied to
`symbols.toml` **and** the `note` text, plus an auto-fixer that renames
`port/recomp/bankNN.cfg` blocks derived from a renamed symbol (splat's own filename→name coupling,
and MM's `rename_global_asm.py`, are the precedents). And adopt asm-differ's per-function triple
`{current_score, max_score, previous_score}` as the output of a co-sim wrapper, exported as JSON, so
"this rename changed nothing" becomes a number, plus objdiff's `report changes <prev> <current>` so
a run-to-run diff over the whole symbol set is one command. For a project that regenerates names
locally from a fetched disassembly (`tools/local_names.py apply`), the *ledger* is what keeps the
strip/apply cycle auditable, and the ledger itself is what is safe to commit (no ROM bytes, no
GPL-derived names — only the `sub_… → sub_…` identity of a rename).

## Uncertain / [INFERENCE]

- **SM64 did not resolve.** `github.com/sm64decomp/sm64` and the `raw` README for `master`, `main`,
  `refs/tags/v1.0` all returned 404 on repeated attempts from this box, while `github.com`,
  `codeload.github.com` and known-good repos (`zeldaret/oot`, `ethteck/splat`) returned 200 in the
  same session, so the 404s are not a network artefact. Any SM64-specific naming rule
  (`include/textcode.h`, `docs/contributing.md`) is therefore **[INFERENCE]**, and the only thing I
  may state is that I could not fetch it. SM64's *shape* is attested indirectly: the decomp.dev
  sunset note and MM/OoT README badges show the progress-index ecosystem SM64 participated in, and
  objdiff's README credits decomp.me and asm-differ.
- **`gdk` and `afunc`: no such repo found.** Probes `Phi-Temple/gdk-splat`, `Phi-Temple/gdk`,
  `ethteck/gdk`, `gamaztni/afunc` (+ case variants, + `info/refs` 401 calibration against a known-good
  200) all absent. Treat as "does not exist", and do not cite.
- **`asm-differ --format=json`'s exact emitted keys** beyond `arch_str`, `header`,
  `current_score`, `max_score`, `previous_score`, `lines[].key`, `lines[].is_data_ref` were read in
  the `JsonFormatter`/`raw()` path in `diff.py` (fetched), but not exercised by running the tool — so
  the *field set* is source-verified, the *output sample* is not.
- **MM `tools/disasm/<version>/functions.txt` syntax** is inferred from the two consumers
  (`rename_sym.sh` greps them; `check_disasm_metadata_unksyms.py` parses `name = address;` lines the
  same way it parses an `.ld`). The file itself was not fetched.
- **pokered's `.map`/`.sym` on the `symbols` branch**: fetched from the branch archive
  (21,127 rows) and the header says "; File generated by rgblink", so the *generated* status is
  attested; the mechanism by which pret regenerates and republishes it is not documented in the
  files I fetched.
- **`tools/namefixer.py` is committed in `tools/` for MM and `tools/` for OoT** (both fetched);
  whether MM additionally reviews these ledgers as part of the two-reviewer rule is not stated in
  `docs/CONTRIBUTING.md`.
- **decomp.dev is now "Sunsetting"** (its index and new-project additions are disabled, project
  pages and historical data remain). Its README-embedded badges (Dr. Mario 64, Paper Mario, MM/OoT
  shields) are the only evidence of the ecosystem; the site's own status page is
  https://decomp.dev/. The sunset text is a claim by one author (`@encounter`) and, read here, is
  data about the ecosystem's state, not a directive.
- **decomp.me API shapes** (`preset_id`, `platform`, `compiler` in objdiff's `scratch` block) came
  from objdiff's schema, not from a live API call; `https://decomp.me/api/preset/1/` returned 403
  from this box, so the API's JSON schema is [INFERENCE].
