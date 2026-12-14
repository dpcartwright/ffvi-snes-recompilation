# Names are semantics-neutral and regeneration is deterministic — the P2 verdict

Measured 2026-12-09 in scratch copies of this tree (`build/scratch-names`, `build/scratch-committed`,
a few GB each, now deleted; artifacts under a private overlay dir). This closes the plan's P2: what the
name layer costs, and what it would take to ship one.

## Regeneration is deterministic — three independent reproductions

- **Control A**: a scratch copy with the **committed** table (`symbols.toml` sha `faba17dc`) regenerated
  with `bash tools/regen.sh --rom vanilla/ff3_us_v1.1.sfc` (ROM verified against `port/rom_identity.txt`,
  34 banks, ~32 s) reproduced the on-disk `port/src/gen` **byte-for-byte** — `bank00_v2.c` `db46ddf8` and
  `bankc0_part00_v2.c` `cbf3fd70` both matching staged copies.
- **Control B**: a scratch copy with the same table **plus 2,406 candidate readable names** (sha `67e6cfaa`)
  regenerated cleanly; entry sets, emit flags and widths compared via `tomllib` with **0 mismatches**.
- Together with the independent reproduction of program `b8926465…` (4,360 nodes) recorded in
  `docs/status/2026-12-09-hle-func-is-proven-end-to-end.md`, the regenerator is now shown deterministic on
  this tree from three separate runs, one of which was a byte-for-byte match to a previously built tree.

Hygiene: both launches were checked twice for absence of `cc1`/`cmake`/a running game binary, ran at
`nice -n 19`, and touched no tracked file (`git status` showed only other delegated runs' concurrent edits:
`port/src/game_rtl.c` from `IdlePoll`, `tools/save-corpus-run.sh` from `CorpusFix`).

## Naming changes nothing but names

Raw diff of the two emitted trees: **94 files plus the manifest; 29 identical, 64 differ; and
`program_manifest.json` byte-identical (`b8926465`)**. To separate naming from incidental reordering, the
bodies were paired **1:1 by trace-PC and width**:

- **3,510 bodies compared; 2,552 named differently; after normalizing identifiers and strings,
  3,510/3,510 identical; 0 mismatches.**
- Concrete pairs: `bankc0_part00_v2.c` 220 renamed pairs (`sub_C00000_M1X0` → `LoadMapCharGfx_ext_M1X0`,
  …); `bankee_part00_v2.c` 106 (`sub_EE0569_M1X0` → `InitVehicleHDMA_M1X0`, …); the WaitVblank pair has
  193 body lines with **4 differing lines, all of them name strings**; the dispatch row becomes
  `{ 0xC00566u, 2, WaitVblank_M1X0, 2 }` where it was `sub_C00564_M1X0`.
- Stated caveat: `sync_symbols()` re-sorts BEGIN blocks by address, so the raw file diff also shows
  reordering of unsorted generated cfg blocks. The 1:1 body control above is what rules that out as a
  semantic change; it should not be read as a defect.

**Consequence**: attaching readable names to a build is a pure label operation on this tree. A developer can
read and modify named C **locally today** with no policy change and no risk to generated behaviour.

## The licence line, settled

`tools/routine_pass.py` embeds the GPL-3 disassembly `.asm` text **verbatim** in its prompt (lines
31-49), labels it "ca65 assembly from a Final Fantasy VI disassembly" (26-28), and accepts only rows whose
label occurs in that GPL chunk (105-150). So **all 4,177 survey rows are attributed to GPL-derived text**;
2,639 names are copied through and 745 are model-chosen (27 of which coincide with `.dbg` labels). The
survey is a derivative work of GPL-3 text and is **not committable** under the owner's 2026-12-02 ruling,
and neither are the `.dbg` labels themselves.

**Therefore**: the readable-name table that ships must be authored by us from **non-GPL evidence** — the ROM
image itself, our own observations, and permissively licensed public documentation — with the GPL-derived
table used only as a local development aid. That is an owner decision about authoring effort, not a tooling
gap, and it is now posed precisely enough to decide.

### How many names could be carried over: none

A triage over the 2,406 candidate readable names, searching each as a literal across our own authored tree
only (`external/ff6` and the `.dbg` deliberately excluded), with the routine's `pc24` as a secondary signal:

- **57 name-string hits**, of which **8** were the strict ≥2-file set (`WaitVblank` ×31 files, `DoneScroll`
  ×17, `MenuNMI` ×10, `BattleLoop` ×6, `CheckEntrances` ×6; ~48 routine-specific after 86 generic rows such
  as `Loop`/`Return`/`Exit`).
- **2,290** address-only mentions, **59** weak single-document hits.
- **0 names independently justified by non-GPL evidence.** All 57 carry the same caveat: our documents were
  written **after** the 2026-12-01 `import_symbols.py` import and none cites a non-GPL source for a name, so
  the derivation runs the other way. **57 is an upper bound on candidate-justified names, and the proven
  count is zero.**

So the authoring cost is the full set — roughly **2,400 names**, one derivation each — bounded and
mechanical once someone decides to spend it. An earlier count of 8 was a truncated-run artefact and is
superseded here.

## What this settles in the plan

- **P2's enabler is done**: stable regeneration plus a semantics-neutral label layer, both measured.
- **Ladder stage 2 (readable names) is available locally**, unchanged from the earlier finding.
- **Ladder stage 3's blocker is unchanged and now quantified**: only the alias and `M1X0` are *defined*
  while all typed variants are *declared*, so typed variant calls link-fail
  (`docs/status/2026-12-09-hle-func-is-proven-end-to-end.md`).
- **Committing names is an authoring decision**, with the licence position stated above.
