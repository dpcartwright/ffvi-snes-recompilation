# iter4 — entry widths from a fresh census of the current build

Parent: `docs/status/2026-12-09-deploy-and-iterations.md`, `docs/research/55-closing-the-interpreted-residual.md`.
This record is written after the measurement and the gate; both numbers below were observed, not estimated.

## Result

| axis | WIN #2 (before) | iter4 | delta |
|---|---|---|---|
| playthrough insns | 198,157,776 | **172,764,962** | −25,392,814 (−12.8 %) |
| playthrough cycles | 722,113,631 | **631,019,767** | −91,093,864 (−12.6 %) |
| playthrough share | 1.7918 % | **1.5657 %** | **−0.2261 pts** |
| `of=` (the ruler) | 40,302,065,620 | 40,302,065,620 | unchanged |

`of=` unchanged is the acceptance key: the ruler is not perturbed.

Command (the build host, the ship build):

```
REPO=$REPO bash playthrough-segments.sh --exe-dir $REPO/port/build \
  --frames 885173 --segments 8 --states-dir $STATES_DIR \
  --measure-only --allow-foreign-states --offset 212 --jobs <N> --min-available 15
```

## What changed

378 `func <sym> <addr16> entry_mx:1,0` lines (bankc0 132, bankc1 139, bankc2 5, bankc3 102)
plus 29 `indirect_dispatch … ptrtail targets:…` lines (bankc0 2, bankc1 13, bankc2 4, bankc3 26).

Both sets come from a tier-2 capture of the **current** build, taken with
`SNESRECOMP_TIER2_CAPTURE=1 SNESRECOMP_COVERAGE_DIR=…`; the capture reproduces the harness
exactly (insns 198,157,776 / cycles 722,113,631, delta +0 on both axes), so the ranking below
it is not a partial capture.

Generation after the edit: variants 4085 → **4360**, AOT-eligible 3274 → **3510**, edges 8459 → 16334.
`iter3-rows.toml` is exhausted — its only unapplied rows are `M1X1`, which is the pre-existing
default and therefore inert.

## Gate

`tools/cosim.sh --ref lle --stride 100 --max 60` on the workstation: **GATE PASS** —
"no UNMASKED PERSISTENT divergence in 60 checkpoints (219s); 54 MASKED ram divergence(s)
(byte-verified within --ram-mask each time), 130 byte-occurrence(s) absorbed".
Input replay confirmed (`FF3_INPUT_FILE` absolute — a relative path silently replays nothing
and yields a convincing but meaningless pass).

The first gate run **aborted** instead: `port/gen.lock does not describe the program on disk`
(`gen_files lock=94 tree=95` — the new `bankc2.cfg` adds a generated file). Re-record with
`bash tools/gen-lock.sh` after any regeneration, and do **not** `git add port/gen.lock` before
running the gate (`REF_FP` reads `git ls-files -s`).

## Method, and the correction that matters

The lever is "declare the missing (M,X) variant at an address the CPU demonstrably executed".
The widths are **observed in the capture**, never guessed, which is what makes the declaration
safe and is how WIN #2 was built.

Two estimates were wrong on the way here and are recorded so they are not repeated:

1. An earlier reading of the same data (`all 722M cycles sit at variants with no body`) was an
   artefact of a str-vs-int key mismatch — `costs[].target_pc24` is a hexadecimal **string**.
2. The candidate list's 0.976 pts was an over-count: it sums every hot address, but many are
   *interior* to one interpreted run and are therefore paid for by a single entry. The delivered
   0.2261 pts is 23 % of that figure. Choosing one entry per run (rather than every hot address)
   is the correct selection and would have needed fewer rows for the same result.

## Why the remainder resists this lever

Of the residual, 696,607,200 cycles (1.7285 pts) sit at variants with no body, but only a small
part is reachable this way: re-censusing the gap population on the current build finds 292
addressable entries worth **8,346,083 cycles (0.0207 pts)** — i.e. this lever is now essentially
exhausted. The rest is reached without a call/jump the capture can label a gap (returns, and
`cpu_aot_resume_fn`'s refusal of `bank == 0x7E || bank == 0x7F`, `runner/src/cpu_state.c:1428`),
plus the deliberately charged idle-poll replay
(`port/src/game_rtl.c:200-207`; measured 2026-12-08 as *cheaper* than stepping the poll live —
removing it makes the headline worse). Those are design decisions, not config rows.

An earlier census concluded "there is no 'add a missing root' lever left of any size"; that
census ran on an `emit_mode = all` build, where every node is emitted, so it could not see a
coverage gap by construction. WIN #1, WIN #2 and iter4 are all in that class and together are
~1.7 points.

## Loop economics (measured 2026-12-09; supersedes the numbers assumed earlier)

| step | measured | note |
|---|---|---|
| regen (`port/tools/regen.sh`) | **14 s** | was believed 31 s |
| native build | 60–200 s with ccache (the build host 203 s; a build host 2810 s) | ccache is already enabled over the 403-TU tree |
| co-sim gate | **214 s** | serial; it rebuilds the LLE reference when `REF_FP` changes (`tools/cosim.sh:65-79`) |
| playthrough measurement | **376 s** | 8 segments on the build host |
| tier-2 capture run | ~6 min | same harness with `SNESRECOMP_TIER2_CAPTURE=1` |

So **~12 minutes per candidate is already reachable**; the loop is not the bottleneck, and
parallelising the gate buys little. The co-sim states file proves the two sides can be
resumed — `external/snesrecomp/tools/snes_cosim.py:408,421,435-437` (`--a-load-state` /
`--b-load-state`) — but `tools/cosim.sh:137-142` never passes them and a checkpoint costs
~12 ms, so a 4-pair split only pays beyond ~2000 checkpoints. The blocker analysis in
`docs/research/17` and `32` predates `!26` and is stale on this point.

**Delete work rather than parallelise it.** Two measured savings dominate:

1. **Pre-screen every batch before measuring** (`tools/callgap_from_capture.py <cov>
   --report …`, `tools/corpus_prefilter.py`). It found **246 of 258 rows in the current
   candidate file are same-width declarations that emit no variant at all** — 20 min/batch
   becomes ~3 min. Prediction never replaces the gate for a *positive* verdict, only the
   measurement of a batch that cannot win.
2. **Do not re-ladder-measure.** `of=` shifts by ≈0.0025 %/hop; K=1107 moved it **−2.8 %**,
   which would swallow the headline. Absolute shares are only valid at one K (K=8 here).

**The 55-save corpus is a correctness sample, not a timing gate for this lever class.**
Across three candidates it moved −0.0012 pts where the playthrough moved −0.2261; use it to
sample correctness across save states, not to rank width declarations.

**Do not use `--cfg-roots`**: 2509→7019 roots / 3510→10920 AOT-eligible, and its regen
asserts at `$03:0000` (emitter bug, `recompiler/v2/emit_function.py:2582` →
`recompiler/snes65816.py:153`).

## Measurement provenance: a correction, and the rules it forces

A cross-artifact comparison produced a wrong conclusion. It is recorded so it is not repeated.

An 885k playthrough at 1.5657 % was compared against 20k-frame story-save windows measuring
2.7426–40.1551 % (windowed mean 14.1229 %), and the 9× gap was reported as a possible concentration
of the residual in busy states. It is not that. Measured:

- **The denominator is exonerated.** `of` is the guest's own cycle counter (`game_rtl.c:62`,
  `interp_bridge.h:352`) and agrees line-for-line with the independent fclk ruler
  (`ctlcorp/ff3_save01-s1/fclk.txt` line 19999 `cycles=912561424` equals that run's summary `of`).
  Harness flags match as well, and the first-window hypothesis is refuted by a **2.775–96.626 %**
  spread inside a single program.
- **Build identity is the culprit.** On identical corpus work (guest cycles 50,678,873,973 vs
  50,677,523,584, +0.0027 %) the interpreted cycles differ **4.6×** (37,015,609,742 vs
  8,042,689,579) because a different generated program ran it. And this workstation's on-disk
  binary is *not* the one that produced the runs: 39,457,688 B sha `dcf526c2a91b3a08`, `gen.lock
  emit_counts=true:2470`, versus the build host's 45,631,000 B sha `57fd00c4a70a1c2521a5c28e` with
  `program_manifest` 4360 nodes. A local re-measurement would have been confidently wrong.

Decomposition of the 9×: compiled-set / build-identity mismatch ≈4.5–5.5×; corpus sampling bias
≈2–3×; denominator, flags and window effects 0.

Rules that follow (the first is the framework's own):

1. Every share figure carries ROM sha256 + generated-program digest + executable sha256 — the
   capture identity defined in `docs/COVERAGE_FEEDBACK.md`.
2. Never compare a playthrough figure against a corpus figure unless both carry the same build
   identity. The corpus spans 2.8–96.6 % within one program: it is a correctness sample and never
   a timing gate.
3. The interpreted share is dominated by **which paths are allowed to be interpreted** (the
   compiled set), not by which subsystem the code belongs to.
4. When two artifacts disagree, suspect build identity before suspecting the measurement path.

## Not yet done

- **Corpus run: inconclusive, and not decision-grade for this lever.** Two independent runs of
  `tools/save-corpus-run.sh` on the build host with the iter4 build produced only **16 valid rows of 55**;
  the other 39 (`ff6save*Perfect_*`, the late-game/`GodMode` saves) ended `MISSING` with empty entry
  directories and failed fast, not by timeout — all 55 entries have both `.srm` and `.input.txt`, so
  this is not a missing-input problem. The 16 valid rows are **byte-identical between the two runs**
  (insns 615,347,801; cycles 2,083,459,851; of 14,752,399,628 = 14.1229 %), which is determinism
  evidence but *not* comparable to the documented 55-save figure (15.6667 % on of 50,677,523,584):
  different subset, different ruler. Per the loop economics above, the corpus is a correctness sample
  for this lever class anyway, so iter4 stands on the playthrough measurement and the co-sim gate.
- Not pinned in the web repo (`external.ff3.pins` is still `3f6dc61` = the WIN #2 tree), so this
  is not served.
