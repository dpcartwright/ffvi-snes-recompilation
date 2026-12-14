> **DRAFT** — written 2026-12-01 from the repo docs, tool docstrings and the hack cross-check; not yet reviewed by a human or ratified via `/speckit.clarify`. Tool names marked NEW do not exist yet.

# spec.md — Phase 4: SNES Advance v1.7 Regular

## Overview

Phase 4 adds the second static-recompilation target: **Final Fantasy VI: SNES Advance v1.7 Regular**, a 4 MiB HiROM patched image (SHA `3c128e41…017f`) with 241,517 changed bytes inside the vanilla 3 MiB image and 217,464 new non-padding code/data bytes in `$F0-$FB` and `$FF` (measured 2026-12-05, `docs/status/2026-12-05-phase4-readiness.md`; supersedes the ~254 KB first recorded).

Vanilla FF III US v1.1 remains the reference. The hack has no authoritative source, so Phase 4 inherits ca65 authority only where patched bytes and instruction boundaries are unchanged, derives new patched-ROM authority, discovers entries in `$F0-$FF`, rebases safe symbols, and promotes code behind the same machine gates used for vanilla: hack AOT-vs-LLE co-simulation, zero interpreter-executed instructions at exit, snesref pixel comparison, and save-RAM round trip.

## User stories

### P1 — Native hack boot and opening

As owner, I want the patched ROM to build and play as native code without falling back to the interpreter.

Independent test: starting from green vanilla Phase 3 gates, run NEW `tools/hack-build.sh`, then NEW `tools/hack-run.sh --replay replay/boot_newgame.txt --fail-lle --frames 10000`. The command exits 0, prints `interpreter_executed=0`, and NEW `tools/hack-pixel-gate.sh --replay replay/boot_newgame.txt` exits 0 against snesref.

### P2 — New content verified

As owner, I want Dragon's Den, Soul Shrine, esper quests, bug fixes, and the rewritten Config/menu to be AOT-covered rather than hidden behind the interpreter.

Independent test: run NEW `tools/hack-cosim.sh --corpus replay/snes_adv_content.txt --compare ram,ppu,cart` and NEW `tools/hack-run.sh --corpus replay/snes_adv_content.txt --fail-lle`. Every checkpoint converges, every visited `$F0-$FB/$FF` dispatch site is resolved or listed with an approved exception, and interpreter count is zero.

### P3 — Saves survive

As owner, I want old saves to load, the hack save converter to preserve state, and new saves to round-trip through the native port.

Independent test: run NEW `tools/hack-save-roundtrip.sh --practice <srm> --convert` against the package's practice saves and the Regular 8 KiB SRAM profile. It exits 0 only when port-saved SRAM, converted SRAM, and post-load state checkpoints match.

## Functional requirements

FR-001 Verify hack inputs with `tools/fetch-sources.sh`, `tools/doctor.sh`, `tools/rom_info.py`, and `tools/check-no-rom.sh`; pin vanilla ROM, patch, and patched ROM hashes in `external.pins`.

FR-002 Add a hack build manifest sharing vanilla config; NEW `tools/hack-build.sh` wraps/reuses the same generation and build path exercised by `tools/port-build.sh`.

FR-003 Apply and verify the patch with `tools/bps_apply.py`; reject images whose internal header does not report HiROM, 4 MiB, 8 KiB SRAM for Regular, and a checksum consistent with the patched image.

FR-004 Generate the hack delta map with `tools/rom_delta.py` and, where useful, `tools/first_diff.py`; record changed `$C0-$EE` ranges and new `$F0-$FB/$FF` ranges as analysis targets.

FR-005 Use `tools/fleet/hack_inventory.py` and the cross-check note only to prioritize regions; any address from hack docs or partial ASM must be re-checked against measured delta and patched-ROM bytes before it becomes a symbol, authority entry, or test.

FR-006 Create patched-ROM authority without a hack disassembly using NEW `tools/hack_authority.py`; preserve vanilla authority from `tools/export_ca65_authority.py` only for byte-identical, instruction-aligned regions, and classify changed or new regions as data/unknown until decoded and verified.

FR-007 Accept the patched authority through the framework's `ingest_disassembly_authority.py`; resolve every `authority_conflict` with `authority_data`, `exclude_range`, `authority_insn`, or LLE, and never by suppressing the analyzer message.

FR-008 Rebase unchanged vanilla symbols with NEW `tools/symbol_rebase.py`; preserve names produced by `tools/import_symbols.py` only when the callee bytes, instruction start, and local control flow are unchanged, otherwise emit address-style `sub_*` entries or drop the name.

FR-009 Discover entries in `$F0-$FF` with NEW `tools/hack_entry_scan.py`; seed RESET/NMI/IRQ, verified JSR/JSL targets, and long-call/vector evidence that enters new banks. Seed these as `emit = false` until co-sim and pixel gates justify promotion.

FR-010 Resolve indirect dispatch where evidence exists with `tools/add_dispatches.py` against the patched ROM and patched authority; unresolved sites remain LLE and appear in an analyzer exception report by bank/site and reason.

FR-011 Derive call exit widths using `tools/infer_exit_widths.py`; for unresolved callees, use `tools/fleet/exit_pass.py` proposals only if they agree with observed caller continuations. Unproven widths remain LLE.

FR-012 Promote code progressively using the same trial loop pattern as `tools/aot-trial.sh`; begin with named entries and expand AOT coverage bank by bank only after the relevant scene co-simulates and renders clean.

FR-013 Add deterministic replay files in `replay/` for boot/opening and hack-specific scenes: Dragon's Den, Soul Shrine, esper quests, Config/menu, bug fixes, ending/save. These files are the evidence for the gates, not manual claims.

FR-014 Keep snesref as oracle only. Any visual or behavioural oddity in new hack content must first be reproduced in snesref before being classified as a porting bug.

FR-015 Implement save handling for Regular's 8 KiB SRAM layout; support loading practice saves and round-tripping through the hack's converter without growing SRAM or requiring optional cartridge-font memory.

FR-016 Add host telemetry that counts 65816 instructions executed in the interpreter tier during a replay and fails when the count is nonzero. If an `entry_hook` or equivalent framework hook is used, it must not alter state.

FR-017 Add NEW `tools/hack-build.sh`, `tools/hack-run.sh`, `tools/hack-cosim.sh`, `tools/hack-save-roundtrip.sh`, `tools/hack-pixel-gate.sh`, and `tools/hack-accept.sh` as thin gate wrappers. They invoke the existing generators/build/co-sim/oracle tools listed above; they add no correctness authority of their own.

## Success criteria

SC-001 Intake/build gate: `tools/doctor.sh && tools/rom_info.py <patched> && tools/check-no-rom.sh && NEW tools/hack-build.sh` exits 0 and prints the pinned hack manifest plus AOT/LLE variant counts.

SC-002 Authority/entry gate: `NEW tools/hack_authority.py`, `NEW tools/symbol_rebase.py`, `NEW tools/hack_entry_scan.py`, then framework `ingest_disassembly_authority.py` exit 0. The analyzer reports 0 abandoned sites and lists every unresolved dispatch site with an accepted exception.

SC-003 Boot/opening pixel gate: `NEW tools/hack-pixel-gate.sh --replay replay/boot_newgame.txt` exits 0. It aligns the port framedump with snesref frames using `tools/compare_frames.py` and requires zero unexplained pixel diffs after the approved boot offset and colour model.

SC-004 Hack co-simulation gate: `NEW tools/hack-cosim.sh --corpus replay/snes_adv_content.txt --compare ram,ppu,cart` exits 0. It builds the hack AOT and hack LLE variants and runs them through `tools/cosim.sh` / `tools/snes_cosim.py`; no persistent divergence remains outside approved masks.

SC-005 Zero-interpreter gate: `NEW tools/hack-run.sh --corpus replay/snes_adv_content.txt --fail-lle` exits 0 and emits `interpreter_executed=0` at the final checkpoint.

SC-006 Save-RAM gate: `NEW tools/hack-save-roundtrip.sh --practice <srm> --convert` exits 0 only when saved SRAM CRCs match the oracle/converter results and the port reloads without SRAM-layout growth.

SC-007 Full acceptance gate: `NEW tools/hack-accept.sh --corpus replay/snes_adv_full.txt` runs SC-001..SC-006 on the full hack replay, fails on any LLE hit, co-sim split, unexplained pixel diff, save mismatch, or missing authority exception, and writes a linked report to `docs/status/`.

## Risks

R1. No hack source: new code in `$F0-$FB/$FF` must be discovered from patched-ROM evidence; missed entries can stay LLE until reached by replay.

R2. Changed vanilla code, especially `$C3`, invalidates many vanilla symbols and dispatch tables; wrong rebasing or wrong exit widths can poison callers through mis-decoded operands.

R3. The hack is AI-assisted and still revised; its bugs can look like recompilation bugs. Every oddity must be reproduced in snesref before code changes.

R4. New dispatch-heavy tables may require manual `indirect_dispatch` directives; false targets create lost code, phantom branches, or promotion of data.

R5. Save compatibility may depend on converter behaviour, SRAM layout, battery state, or post-ending save flags beyond raw CRC equality.

R6. HDMA, IRQ, DMA, and frame-driver timing differences can create transient co-sim splits; use the existing cycle/PC ruler and explicit approved masks.

R7. Framework beta changes, GPL-3 symbol reference constraints, and generated-code/licence boundaries require deliberate import and private handling of generated artifacts.

## Out of scope

Other SNES Advance editions, including MoleMan, TWUE, ROSE, MSU-1 "Dancing Mad", Spanish/other language variants, and cartridge-font patches, until Regular passes all Phase 4 gates.

Shipping, committing, or reverse-engineering published hack source; the hack target is pinned only by ROM/patch hashes and measured delta.

Using snesref as runtime, recompiling SPC700, GPU layer extraction, widescreen/HD Mode 7, hand-written `hle_func` rewrites, or Phase 6 enhancements.

## Open questions

[NEEDS CLARIFICATION] Which exact scenes and save-state checkpoints form `replay/snes_adv_content.txt` and `replay/snes_adv_full.txt`?

[NEEDS CLARIFICATION] What is the authoritative command or package path for invoking the hack's save converter during `tools/hack-save-roundtrip.sh`?

[NEEDS CLARIFICATION] Should the pixel gate compare native 15-bit RGB, 24-bit RGB, or both after the boot-offset and colour-expansion issues are separated?

[NEEDS CLARIFICATION] Are any co-sim RAM masks allowed in Phase 4 beyond the current stack-residue mask, and who approves them?

[NEEDS CLARIFICATION] Should partial ASM from optional edition tools seed Regular symbols when overlapping `$C0/$C1/$C3` addresses are verified?

[NEEDS CLARIFICATION] How should unchanged-but-relocated vanilla routines be treated if their bytes are moved without semantic change: rebase the symbol, create a new symbol, or use address-only `sub_*`?

[NEEDS CLARIFICATION] Does Phase 4 exit require wasm/native/ARM portability for the hack target, or does Phase 5.2/5.2b first prove portability?