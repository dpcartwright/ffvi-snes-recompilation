# 0029 — Capture-derived build inputs may be committed so a clean build reproduces compiled coverage

**Status:** accepted · Date: 2026-12-05 · Supersedes: — · Amends: the contribution-rulebook rule "No ROM, patch,
extracted asset, save file or generated game C in the repo" · Deciders: owner
(this repo has no ratified constitution yet — the contribution rulebook names `.specify/memory/constitution.md` as
pending, so the normative document being narrowed here is the contribution rulebook itself)

The owner was asked which of three schemes gave the best build and development capability and answered:

> "Choose the option that gives us the best performance and capability for building and developing.
> If we end up with some ROM data in the repo we can later clean it out"

This record is that decision, narrowed to what it actually requires.

## Context

Two of today's coverage wins are produced by tools that mine **tier-2 replay captures** on the
development machine:

- `tools/dispatch_from_capture.py` → 14 `indirect_dispatch` directives (the menu task dispatcher and
  its chained tails), worth 2.4789% → 2.1391% interpreted cycles;
- `tools/ram_routines_from_capture.py` → 32 `ram_routine` directives (WRAM-resident routines), worth
  2.1391% → 2.0511%.

Both write into the generated cfg overlay under `build/`, which is git-ignored. So a fresh clone — or
CI, which has no ROM and cannot run the corpus — builds a binary **without** that coverage: silently
~19% slower guest execution than the build the gates were run against. A coverage claim that only
reproduces on one laptop is not a claim.

The dispatch directives are addresses only, which nothing in this repo forbids. The `ram_routine`
directives are different in kind: **each carries the captured code snapshot of the routine it
compiles**, i.e. ROM-derived bytes. That is what this ADR authorises, and what it bounds.

## Options considered

| Option | Pros | Cons | Cost to reverse |
|---|---|---|---|
| **A. Keep generating from captures only** | Nothing ROM-derived in the repo. | Clean clones and CI build the slow binary; the win is invisible to anyone without this machine and its captures. Captures need the ROM *and* a 55-save corpus run. | Low. |
| **B. Commit the whole capture manifests** | Fully reproducible, self-documenting. | ~55 MB of ROM-derived dumps per build, against `check-no-rom.sh`'s intent; 99% of it is not needed to rebuild. | High — history rewrite. |
| **C. Commit the derived directives, add-only, with a drift check** *(chosen)* | A clean build reproduces the gated coverage with no capture; text-only; small (14 lines + 32 short blobs); the generators still work, so discoveries keep accumulating. | The repo now contains ROM-derived code bytes in its history. Mitigated by the non-commercial licence (Principle IV), by the size being trivial, and by `tools/directives-check.sh` making drift visible instead of silent. | Medium — revert the files; history rewrite only if the repo is ever published. |

## Decision

**Capture-derived build inputs MAY be committed under `port/recomp/`, as delimited generated blocks,
provided they stay build *inputs* and never become a cartridge.**

- **In scope:** `indirect_dispatch` directive lines (addresses only) and `ram_routine` directive
  lines (address, entry widths, and the captured code snapshot of the routine's extent). Committed in
  a block delimited by `# >>> BEGIN capture …` / `# <<< END capture …` so tooling can rewrite it.
- **Still excluded:** complete ROM or patch images (`check-no-rom.sh` extensions and size rules are
  unchanged), emulator/host dumps, save files, and the generated game C under `port/src/gen/`. A
  bounded code snapshot of a routine is not "generated game C" — it is the analysis input that lets
  the generator produce it.
- **Generation is add-only.** A capture of an already-fixed build records nothing at a site that has
  been resolved, so a rewrite-style generator would delete the committed directives and undo the win
  in silence. Both passes therefore merge committed content with whatever a capture discovers, and
  `ram_routine` ranking puts committed bodies ahead of new candidates when the fork's 32-bank budget
  is the limit. `--replace` is the explicit opt-out.
- **Drift is checked, not assumed:** `tools/directives-check.sh [cov-dir]` re-runs the generators
  against a capture into a scratch copy of the committed cfgs and exits non-zero if anything new was
  discovered, so "the committed set is stale" becomes a loud result rather than a quieter build.
- **Exit facts are guarded the same way:** the committed `exit*` fact directives in `port/recomp/`
  have no generator, so `tools/directives-check.sh` additionally checks — per bank, without a
  capture — that every committed exit fact is still a live (un-commented) `exit*` fact in the
  newest generated overlay, and names the missing lines. Because the committed cfg is itself a
  build input the emitter reads (`tools/aot-trial.sh:72-73`), this is an **agreement** signal
  between the two sources, not an application check: a committed fact the overlay comments out as
  `# contradicted by the callee's code` is a human/prover disagreement, printed as `WARN` and
  reported with exit code `3` (pending adjudication, not a build fault). It never suppresses the
  capture or snapshot halves — every check always runs, and the exit code combines by
  precedence (1 fatal drift/loss beats 3 pending adjudication beats 0), so an open adjudication
  cannot mask a build fault. An older overlay than the committed cfgs prints `STALE` and exits
  `0`; an older overlay legitimately lacks facts committed later.
- **Overlay-to-overlay loss is snapshotted:** the failure no committed-side check can see is
  generation N+1's overlay dropping a fact generation N's overlay had ($C3: ~217 exit facts in
  era-1, 1 now). `directives-check.sh --snapshot-overlay` writes the overlay's cfgs to
  `build/cfg-archive/<UTC>/` (pruned to the newest 20) and compares against the previous archive; lost facts are fatal
  (exit `1`), gained facts are legal add-only drift. `tools/aot-trial.sh` is unchanged — the
  generation owner wires the snapshot call into it.
- **Capture bodies are compared by content, not by count:** the `ram_routine` payload is the code
  the guest executes, so a committed body that differs from the capture is a defect even when the
  directive count is unchanged — a byte flip in the last byte changes neither length, entry
  address, nor count. Measured across the corpus (build/cov-disp): every entry's 512-byte
  snapshot is identical in every manifest that recorded it (64/64 entries, one distinct hash
  each), no entry was flagged nondeterministic, and all 32 committed bodies equal their
  capture-derived extent-bounded body — so content equality IS the invariant, and
  `directives-check.sh` now enforces it (lost or differing bodies are fatal; new bodies are
  legal add-only drift).
- **Handling:** the repo is non-commercial. If it is ever published or the posture
  changes, these blocks are removed first (they are revertible; the history rewrite is the only cost).

Satisfies Principle III (a build is identified by its inputs — those inputs must be in the repo to be
meaningful) and Principle VIII (what ships is what was proven: the gated coverage is the committed
coverage).

## Consequences

**Easy.** Any clone or CI run reproduces the compiled coverage that the story-corpus and co-sim gates
were measured against; the tools remain the path for further discoveries; committed provenance is
human-readable (one comment line per entry naming what the capture saw).

**Costly / hard.** ROM-derived code bytes are now in git history. They are bounded (32 routines, ~11 KB
total) and the repository carries these blobs, but "delete later" is not free: removing them is a rewrite, not
an `rm`. The committed set can also go stale in the other direction — a routine whose live WRAM bytes
change no longer matches its guard and falls back to the interpreter, which costs coverage, never
correctness.

**Forbidden by this decision.** Committing whole ROM or patch images, save files, emulator dumps, or
`port/src/gen/` output. Rewriting a committed capture block destructively (dropping entries a previous
gate validated) without `--replace` and a re-gate. Treating a committed `ram_routine` extent as proof
the whole routine was captured — the runtime guard checks the bytes, not the extent.

## Verification

The decision is right if these hold:

1. **A clean build reproduces the coverage:** with no capture directory present,
   `tools/aot-trial.sh` still emits the committed directives and the analyzer reports the same
   AOT-eligible / LLE-only counts as the gated run.
2. **Merge is non-destructive:** running either generator twice, the second time against a capture of
   a build where the gaps are already closed, leaves every committed directive present
   (`grep -c '^indirect_dispatch'` and `grep -c '^ram_routine'` unchanged).
3. **Drift is loud:** `tools/directives-check.sh <cov-dir>` exits non-zero when the capture reveals a
   directive absent from the committed set, and zero when it does not.
4. **The line holds:** `tools/check-no-rom.sh` stays green, and no complete image, dump or generated
   C is tracked.
