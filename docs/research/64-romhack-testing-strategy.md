# 64 — Testing a ROM hack with no TAS: the strategy

**Status:** strategy, synthesised 2026-12-12 from four research slices (64a prior art, 64b harness
inventory, 64c vanilla-knowledge reuse, 64d oracle and inputs). Each claim below is developed, with
file:line or URL citations, in the slice named.

## The question

The original game is tested by co-simulating the recompiled side against the interpreter side of the
same ROM, frame by frame. A ROM hack has few or no TAS recordings, so what drives the test?

## Decision 1 — the oracle needs no change

The differential oracle is **ROM-agnostic**: `snes_cosim.py` takes the ROM as a positional argument
per side and never inspects it; the SNES core is mapping-driven with no digest or size gate
(64b §1-2). So we do not need a golden recording *of the hack* — we need **inputs**. The one signal
that separates "the recompilation is incomplete" from "the emulator is wrong" is a reference-vs-side-B
run (`tools/oracle.sh`, snesref vs the all-interpreted build), i.e. interpreter vs interpreter
(64d §1).

## Decision 2 — inputs, ordered by cost (64d §2)

1. **Vanilla TAS replay on the hack** — invalid at the root: a `.smv` replays from reset against
   different code and RAM.
2. **The save corpus** — 55 `.srm` + 55 `.input.txt` (the "15" we quote is the named-rename subset;
   the directory holds 111 entries, 64b §4). It is the model to copy, but the contents encode the
   vanilla item/table layout the hack changes, so **hack saves are the corpus** — collect them, do not
   generate them.
3. **Scripted `replay/*.txt`** — the zero-desync-coverage tool: it exercises exactly the paths the
   script names, regardless of desync.
4. **Coverage-guided / seed search** — needs a per-site capture for the hack first.
5. **State-comparison fuzzing** — sits on the same primitives.

The one thing we cannot manufacture is save-states from the **owner's own playthrough** of the hack.

## First experiment, named (64d §6)

**E1 — vanilla SRAM into the hack ROM.** Feed the corpus's SRAM images to a reference run of the hack
(`tools/oracle.sh`); count slots that checksum-pass. Half a day, one machine, zero new code. It settles
whether the corpus is reusable at all, and is the cheapest possible probe of save-state compatibility.
E2 (find/collect hack saves) and E4 (first hack co-sim) both depend on its answer.

## What we reuse from the original (64c)

- **Inherit (byte-gated):** routine identities and names, t8's 1,179 carried ABI facts, the shift
  model, the committed 41,533-row authority file.
- **Re-derive (what moved):** `$C3`'s exit conventions, the dropped dispatch tables and exit facts,
  `ram_routine`, and **all replay validity**.
- Measured basis: 649/768 4 KiB chunks and 28/48 banks are identical; `$C3` is a *reversible piecewise
  shift* (undo it and 88.2 % of in-segment bytes are vanilla again vs 2.1 %), not a rewrite.

## What the harness already gives us (64b)

- **Works on a hack:** the co-sim (ROM positional), the segment/harvest mechanism, CI and the unit
  tests (ROM-free).
- **Breaks:** seven drivers hardcode the vanilla ROM (one-line swap each, listed); the provable break
  is the `ram_routine` blob append (the 4 MiB hack reaches `synth_bank >= $80` where vanilla reaches
  `$60`) — `tools/enhanced-verify.sh:47` already strips it as a workaround; the co-sim mask ranges are
  vanilla-measured and **unknown** on the hack.

**Requirement that follows:** every co-sim run must ship a coverage report. A green run is not
"covered": at 55.9 % node coverage a clean 20k-frame movie may have walked past most dispatch tables
(64d §4-5).

## Prior art (64a)

**Snap64Recomp** (N64 recompilation) is the only comparable project that *replays and checks* a mod
(`docs/VERIFICATION.md`); **OoT Randomizer** has the strongest automated mod-testing in console-hack
culture; Ship of Harkinian/Shipwright has no test suite; this framework (snesrecomp) is documented as
hostile to mods. SNES hack culture tests by manual playtest and hash-allow-listed emulators — an
*inference from absence* (the community sites are bot-gated from this box), flagged as such.

## Honest gaps

- **No hack build has run under the oracle (co-sim) yet.** E1-E4 are unrun. Be precise: a hack build
  *does* build and boot — `tools/enhanced-verify.sh` builds it from the whole vanilla directive set
  (`:42` copies `port/recomp`, `:47` strips `ram_routine`), and the boot slice runs it (recorded in
  `docs/status`, and reproduced this session at 1,200 frames with machine-state hashes differing from
  vanilla). So the gaps are the *oracle* run and the input corpus, not the build.
- The romhack's analysis is still short of the original's (t10 = 8,910 of 15,545 nodes; t11 = 10,003
  measured but not yet emitted/checked).
- The machine that hosts this work is currently unresponsive; the banked rung results are on its
  disk.
