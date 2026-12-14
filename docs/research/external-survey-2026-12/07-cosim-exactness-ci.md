# 07 — Differential / lockstep co-simulation and exactness CI: how recomp & decomp projects prove a build is equivalent to the reference

Survey, 2026-12-11. **Scope:** how recompilation and decompilation projects verify that a
rebuilt build is equivalent to the reference ROM/emulator — byte-exact state hashing, replay /
TAS corpora, segmented comparison, first-mismatch capture, transient-vs-real classification —
and how that gates their CI. Sources: Ship of Harkinian / N64Recomp/Zelda64Recomp test
harnesses, decomp "match" CI (oot, pret, ultralib, conker-decomp, sonicheroes, decomp.me),
emulator determinism testing (Dolphin, PCSX2, libretro/RetroArch, mupen64plus, bsnes, BizHawk),
and `snesrecomp`'s own co-sim. URLs on every practice; claims not verified myself read
`[INFERENCE]`. This file is the merged deliverable for our own lane (CosimExactnessCI), the
parent's synthesis of the wave is `00-SYNTHESIS.md`, the SoH-specific external survey is
`07-soh-harness.md`, and the N64Recomp lineage map is `01-n64recomp-lineage.md`.

**Headline:** the decomp ecosystem gates on **whole-artifact hash equality** (the rebuilt ROM
must byte-match the original — provable because a matching build *reconstructs* the input), the
emulator ecosystem gates on **same-build record-and-playback repeatability** (a build reruns
deterministically; it does not diff against a second implementation), and **only `snesrecomp`-class
static recompilers need the third thing: a cross-execution-model differential** (AOT candidate vs
LLE reference, gated on the guest master-cycle ruler `of`). Our co-sim gate is *ahead* of both
ecosystems on that axis — the transferable pieces are the *CI-gate structure* and *determinism
hygiene* of the decomps, the *savestate-identity/resume* mechanics of the emulators, and the
*per-instruction corpus* idea of Xenia. **Nobody** segment-parallelises a differential; the plan in
§7 of this report would be the first.

---

# Part I — `snesrecomp`'s own co-sim (our baseline, so the comparison is fair)

Read-only design review of the harness under study, so the "gaps vs peers" in Part III are
measured. Local paths; repo root `R = <repo-root>`.

## I.1 The harness stack, four layers

| Layer | File | Role |
|---|---|---|
| Host instrumentation | `R/external/snesrecomp/runner/src/cosim.c` (338), `cosim_state.c` (287) | `#ifdef SNES_COSIM` park/step engine + line TCP server (`status/step/chain/sub/cpu/dev/window/inject/reset/dumpram/dumpfb`). Shared hash module compiled into BOTH sides, so the hash is provably identical. |
| Coordinator | `R/external/snesrecomp/tools/snes_cosim.py` (583) | Launches A (candidate) + B (reference), drives lockstep checkpoints, compares, classifies, reports the first divergence, runs validation gates 1–4. |
| Project wrapper | `R/tools/cosim.sh` (144) | Builds both sides, pins reference inputs, guards a promoted reference, seeds identical zero-SRAM, verifies `port/gen.lock`, then execs the coordinator. |
| Scene/movie drivers | `R/tools/{tas-run,replay,oracle,save-corpus-run,save_corpus}.{sh,py}` | Deterministic movie replay (TAS or corpus-generated), dump ladder, and the 55-save story corpus with its parallel runner. |

Design facts that matter:

- **Checkpoint ruler = guest master cycles (`mcyc`/`of`), not the process-local `cp`.** `cp`
  restarts on a resumed process; the ruler never does (`snes_cosim.py:129-146`,
  `docs/COSIM.md`). A ruler skew without `--allow-ruler-skew` is fatal ("the comparison would
  compare different frames forever", `snes_cosim.py:477-483`).
- **Two comparison modes.** Full-chain hash (`step_chain`, a running fold over cp+ruler+all
  sub-hashes — any past divergence sticks) vs per-subsystem signature (`step_subset`,
  `sub|joined` over `--compare` — reconverges; only this mode makes `--transient-grace` and
  `--ram-mask` work). The gate uses `--compare ram,ppu,cart` (`tools/cosim.sh:33`).
- **Per-subsystem sub-hashes** (`cosim_state.c`, `31-cosim-transients.md` §3, `39` §2): `ram` = full
  128 KiB `g_ram`; `ppu` = last drawn 256×224 *framebuffer* (host-renderer hash, not PPU
  register state); `cart` = 8 KiB battery SRAM; `cpu` = 65816 registers (PC deliberately
  excluded — no live PC on the A side); the APU family (`apu/dsp/spc/sio/pace`) is hashed but
  excluded from the compared set at checkpoint granularity.
- **Identity is `cpu,ram,ppu,dma,cart + mcyc`, never `combined`**: two runs of the *same*
  binary produce different `apu`/`dsp`/`sio` sub-hashes (host nondeterminism), so `combined` is
  a diagnostic string, not a gate (`docs/research/17` §5, `32` §4.2, measured twice).
  `docs/research/42` §11 establishes generation determinism, which is what makes bisect/regen
  trustworthy.

## I.2 Segments / checkpoints

1. **Checkpoint = `step N` on a launch-fixed stride.** `SNES_COSIM_STRIDE` is injected before
   either side runs an instruction (no set-stride race). One `step 1` advances `--stride`
   guest frames on both sides, bounded by one recv timeout (`SNESRECOMP_COSIM_SOCK_TIMEOUT`,
   default 60 s; a hardcoded 5 s killed a full-playthrough run at `--stride 300`,
   `snes_cosim.py:60-67`).
2. **Gate parameter set:** `--stride 200 --transient-grace 200 --compare ram,ppu,cart --max 4427`
   (frames = max × stride; the 885,173-frame run).
3. **Snapshot segments exist and ARE wired.** Host `--save-state-at N` / `--save-state-path`
   (`SNESRECOMP_SAVE_ROOT` moves the save root), `--load-state`, script `savestate N` /
   `loadstate N` (`host_main.c:4937-4995`). The coordinator has `--a-load-state` /
   `--b-load-state`, keys stitching on the ruler, asserts entry-ruler equality
   (`snes_cosim.py:408-422,465-488`). Full-machine snapshot = guest blob + beam chunk +
   `RtlRollbackResidue` v8, **including `master_cycles` and `cycles`**, 1,246,619 B (~1.2 MB)
   (`docs/research/17` §1, `32` §1).
4. **Corpus segments are per-save, not intra-run.** 55 story-point saves, each an independent
   replay job (`tools/save-corpus-run.sh`), seed = entry id (deterministic), `flock -n` claims,
   serial retry, build-identity sha per worker.

## I.3 Transient vs real classification

Three mechanisms, whose combined power must be read with its parameters:

1. **`--transient-grace K`**: on divergence, step up to K more checkpoints; reconverge →
   TRANSIENT, else fatal. **The gate defines "transient" by its parameter** — at stride 200 /
   grace 200 a persistent divergence of up to 40,000 guest frames is still transient, so
   "0 divergences" is tautological without the parameter attached (longest observed
   reconvergence 12,800 frames / 64 cps) (`31-cosim-transients.md` §0, §8). Bimodal: 49/50 transients
   reconverge within 10 checkpoints.
2. **`--ram-mask`**: consults only when the split set is exactly `["ram"]`; both sides are
   `dumpram`'d and byte-diffed, MASKED only if every differing offset lies inside the mask,
   re-verified per occurrence (`snes_cosim.py:262-281`). Not a hash mask (`ram` is always the
   full 128 KiB hash). The `MaskLedger` reports absorption with first-frame/ruler.
3. **First-mismatch capture** (added 2026-12-05): at the first mismatch of every episode, one
   `sub` query pair names the split subsystems *before* grace stepping; `--divergence-report
   FILE` persists it (stderr alone is lost on a long run).

Structural caveats: `ppu` = framebuffer (a `ppu` split while `ram` matches is a renderer
difference no recompilation fixes); `cart` can split from a side writing the battery image. The
reliable transient-vs-real arbiter is the narrow re-run protocol (`31-cosim-transients.md` §5:
`--compare` narrowed to one subsystem, `--transient-grace 2`), which is minutes-cheap once a
segment can start mid-movie.

## I.4 CI gate structure (ours)

- **`R/.gitlab-ci.yml`**: exactly ONE job, `gate:directives-drift`, `python:3.12-slim`, tag
  `<build-host>-docker`, `timeout 540 bash tools/directives-check.sh --no-capture`; exit 0 PASS / 1
  drift / 2 broken / 3 PASS-with-warning. **No co-sim and no corpus in CI** — by design (a clean
  clone has no ROM-derived inputs; <build-host> contention). The correctness gate is a
  human/agent workstation run.
- **Fork CI** (`external/snesrecomp/.gitlab-ci.yml`, 320 lines): two required jobs,
  `tests:python` + `tests:c`; publication of a failure-*name*-set (`tools/ci_failure_set.py`;
  a count is not portable — same commit reads "1131 passed" vs "570 passed" by machine, the
  *names* are portable).
- **`tools/gen-lock.sh` / `gen-lock-check.sh`**: reproducibility gate — recomputes the recorded
  generation fields, fails unless the on-disk program is what the lock recorded; cosim.sh runs
  it pre-launch. Identity triple `(fork SHA, emit-recipe digest, generated-program digest)`.
- **Fleet variant pattern** (`tools/residual-gates/*`): per-box rsync of `src/gen`, manifest
  digest assertion, incremental build, `(exe_sha256, manifest, build_seconds)` in an IDENTITY
  file, then the shard; `corpus-compare.py` refuses a comparison that does not hold all 55.

## I.5 Cost model (measured in-tree)

| Gate | Cost |
|---|---|
| `gate:directives-drift` (CI) | hundreds of ms; never touches co-sim/corpus |
| Story corpus, 55 saves | one save ≈ 2–3 min wall; parallel bounded by the slowest shard;
| Co-sim gate | lockstep = min(A,B) = **LLE reference ~10–15 f/s**; 885,173 frames ≈ 10–20 h (`docs/research/17` §8, `32` §3). Turbo on both sides only helps if both sides unpaced; the LLE side is the wall |
| LLE reference rebuild | fingerprint-triggered (`REF_FP` = HEAD + `git ls-files -s port/` + fork pin; `tools/cosim.sh:49-68`); a stale reference vs fresh AOT side is the one artifact producing convincing fake divergence (2026-12-05 "divergence near-miss") |

Turbo caveat: unpaced runs are byte-identical to paced on the whole corpus
(`docs/status/2026-12-05-throughput-and-wasm.md`), so `turbo on` is safe for replay; but a
lockstep pair runs at the slower side regardless, so a 4–6× A-side turbo gain does NOT shorten
the gate. Baseline for gate arithmetic = paced ~40.9 f/s lockstep pair.

## I.6 Bottlenecks

1. **Serial lockstep against a slow reference** — the whole gate duration is the LLE side's
   f/s × frames; segmenting needs resumability on both sides (`docs/research/17` §7, `32` §2).
2. **Grace-window ambiguity** — with grace 200, a clean PASS can't be attributed without a
   narrow re-run that currently costs a full window replay.
3. **CI has no co-sim/corpus** — a promotion merge is only text-drift gated in CI.
4. **Shared-tree hazards** — `tools/cosim.sh` always reconfigures/rebuilds `port/build-cosim`;
   never run it while another co-sim is live.
5. **Replay-input fragility** — a relative/empty `FF3_INPUT_FILE` yields a convincing
   GATE PASS with no input (gated at dispatch in `save-corpus-run.sh`).

## I.7 Segment-parallelism opportunity (the mechanism is proven)

| Requirement | Status | Evidence |
|---|---|---|
| Host writes snapshot at a frame | works | `--save-state-at` / `--save-state-path`, `SNESRECOMP_SAVE_ROOT` (`host_main.c:4949-4995`) |
| Host boots into a snapshot | works | `--load-state` (`host_main.c:4937-4947`) |
| Snapshot carries + continues the ruler | works, measured | resumed ruler continues, `cp` restarts; A-side stitch bit-exact 5/5 against continuous reference; `cpu/ram/ppu/dma/cart` + ruler matched (`docs/research/17` §6, `32` §4.1) |
| Cross-build resume (AOT-written → all-LLE) | works | byte-identical 1,246,619 B slot; pair identical 9 cps, real split at next cp (`docs/research/40`) |
| Coordinator starts BOTH sides from snapshots | **wired** | `--a-load-state` / `--b-load-state`, ruler-keyed, entry-ruler asserted (`snes_cosim.py:408-422`) |
| Save dir per segment | works | `SNESRECOMP_SAVE_ROOT` |
| Loadstate script costs 1 frame; socket-close sends quit | known | `docs/research/17` §6, `32` §7 |

The honest arithmetic: **wall = max(window_i), not sum.** N pairs × 2 hosts ≈ 12 pairs on 24
cores; 885,173/12 ≈ 74 k frames ≈ 370 checkpoints at stride 200; but per-checkpoint cost
~triples under full-corpus contention, so the win is O(total)→O(longest segment), not a clean N×N
(`docs/research/32` §6). The 30–45 min target remains unmeasured for a *paired* segmented run
(no B-side-resumed pair has ever been timed here).

---

# Part II — the peer survey

## II.A Decomp "match" CI — whole-artifact hash is the gate

*Detail in the Appendix ("Decomp 'match' CI — the deep survey") at the end of this file; condensed here for the comparison.*

Every matching decomp gates on a whole-artifact checksum declared in a tracked file, checked
outside the build:

- **zeldaret/oot**: `rom:` runs `md5sum -c <baserom>/checksum.md5` (both decompressed and
  Yaz0-compressed ROM have two expectations); mismatch prints `FAILED` and stops the build.
  https://raw.githubusercontent.com/zeldaret/oot/main/Makefile ;
  https://raw.githubusercontent.com/zeldaret/oot/main/README.md
- **fireemblem8u**: `make compare` is literally `sha1sum -c checksum.sha1`;
  https://raw.githubusercontent.com/FireEmblemUniverse/fireemblem8u/master/checksum.sha1
- **sonicheroes** (strictest): expectation manifest `config/<ver>/build.sha1` (DOL + every
  overlay REL); CI adds an *independent* `build/tools/dtk shasum -c config/G9SE8P/build.sha1`
  step after the build, with the comment: a gate inside the build graph "is a dependency edge,
  not a line anyone reads — if `progress` stops depending on `ok`, the compare disappears
  silently. So state it."
  https://raw.githubusercontent.com/Jovinull/sonicheroes/main/.github/workflows/build.yml
- **ultralib**: per-object `cmp` plus whole-archive `cmp` vs the shipped `.a` (byte compare, no
  hash); https://raw.githubusercontent.com/decompals/ultralib/main/Makefile
- **ido-matching-decomp**: `make all` ends in `diff_objfiles.py`, readelf section-by-section
  compare; per-function is a *progress* claim, whole-ELF is the gate.
  https://raw.githubusercontent.com/decompals/ido-matching-decomp/main/Makefile

**No project hashes per function as the merge gate.** Per-function identity is progress
reporting only; whole-artifact is the yes/no.

### CI gate structure that blocks the merge

1. **Matrix + aggregate gate** (oot): build all 15+ versions `fail-fast: false`, then a second
   job `all_versions_built` exists purely to be the required check; on failure a job *merges*
   BSS-order fix patches (`apply_fix_bss_patches.py`) — the gate generates a candidate fix for a
   known mismatch class. https://raw.githubusercontent.com/zeldaret/oot/main/.github/workflows/ci.yml
2. **Trusted-base merge gating** (conker-decomp): every checker runs from the *trusted base*
   checkout; the code under test is `merge-tree --write-tree` + `commit-tree` of PR head into
   the trusted commit; `--network none` build; `.git` read-only; committed blob list
   (`git ls-tree -r --full-tree HEAD`) written before the build and mounted read-only so the
   checker refuses any linked source that isn't a committed blob (closes "build script
   regenerates a file from the ROM's asm, and it 'matches' because it *is* the original");
   anti-fabrication grammar on hand-written asm (`.word 0x27BDFFE8` assembles to the same bytes
   as `addiu $sp,$sp,-0x18`); the `result` job (`needs: gate`, `if: always()`) is the only
   branch-protected required check.
   https://raw.githubusercontent.com/sholdee/conker-decomp/master/.github/workflows/gate.yml ;
   https://raw.githubusercontent.com/sholdee/conker-decomp/master/ACCOUNTING.md
3. **Informational job for the class of diff the gate can't see** (sonicheroes): per-function
   match % moving backward inside a still-NonMatching unit is invisible to the sha1 gate, so CI
   runs `objdiff-cli report changes --format json-pretty baseline.json report.json` and diffs it
   against the **last successful main-branch run** (downloaded via `gh run list --branch main
   --status success --limit 1`, not a frozen tracked baseline — avoids "baseline drifted, gate
   passes on the drifted state"); a unit that moves to another unit at the same address is not a
   regression (address-keyed, not name-keyed).
   https://raw.githubusercontent.com/Jovinull/sonicheroes/main/tools/changes_fmt.py
4. **Ship of Harkinian is the counter-example**: `generate-builds.yml` just builds the decompiled
   PC port (mac/linux/windows, ccache) with **no** ROM-hash step — nothing to hash, because SoH
   ships `.o2r` assets and never reproduces a byte-exact ROM; the `sha1`s it documents are for
   the user's dump, not the build. A "PC port" does not gate on binary equality; a *matching*
   decomp does. Our project is a matching recomp: gate like (1)–(3), not like SoH.
   https://raw.githubusercontent.com/HarbourMasters/Shipwright/develop/.github/workflows/generate-builds.yml

### Transient vs real — the decomp taxonomy

There is no general noise filter; every accepted noise class has a mechanical treatment:

1. **Build-metadata nondeterminism → normalize, don't tolerate.** ultralib rewrites archive
   member timestamps/uid/gid/mode from the original (`patch_ar_meta.py`), `touch -r`s built
   objects to extracted originals' mtimes, and strips debug on *both* sides (`strip_debug.sh`,
   `fix_objfile.py`) so the plain `cmp` is meaningful.
   https://raw.githubusercontent.com/decompals/ultralib/main/tools/patch_ar_meta.py
   https://raw.githubusercontent.com/decompals/ultralib/main/tools/fix_objfile.py
   A gate that accepted "only metadata differs" would have no teeth.
2. **Cosmetic disassembly noise → canonicalize once in a committed tool.** asm-differ's
   `ignore_addr_diffs`, `ignore_large_imms`, and `preprocess_objdump_out` normalize at
   presentation; decomp.me hardcodes `ignore_addr_diffs=True`.
   https://raw.githubusercontent.com/simonlindholm/asm-differ/main/README.md
3. **Known non-matching residue → count and floor it.** conker `tools/accounting.py` fails if
   anything is unaccounted; committed `*_max.txt` limit files mean counts "may only decrease"
   (the ratchet). oot `NON_MATCHING=1` C guards force `COMPARE=0` — structurally cannot pass.
   https://raw.githubusercontent.com/sholdee/conker-decomp/master/ACCOUNTING.md
4. **One structural mismatch class automated** (oot BSS fix, section II.A.1).
5. **"Real mismatch" diagnosis is first-difference oriented.** oot ships `first_diff.py`:
   compare built vs base ROM, decode words at the first divergence via rabbitizer, resolve
   embedded `jal` targets through both sides' map files, print symbol names — from `FAILED` to
   "which function" in one command.
   https://raw.githubusercontent.com/zeldaret/oot/main/first_diff.py

The decomp lesson for our co-sim: determinism issues get *fixed or normalized*, never tolerated;
presentation issues get canonical disposal in committed tools; residue gets *counted and floored*;
diagnosis goes to the first divergence with symbol names. **None of them run an adversarial
fuzzing/consensus process to classify a mismatch as "probably transient" — no precedent there.**

### Diff tooling landscape

- **asm-differ** (https://github.com/simonlindholm/asm-differ): objdump-based Levenshtein line
  alignment; arch plugins MIPS/PPC/AArch64/ARM32/SH2/SH4/m68k — **no 65816 plugin**.
- **objdiff** (https://github.com/encounter/objdiff): Rust whole-object diff (functions+data),
  `objdiff-cli report generate / report changes`; powers the sonicheroes/conker gates.
- **rabbitizer** (https://github.com/Decompollaborate/rabbitizer): MIPS instruction decoder —
  not 65816; "for our architecture, nothing comparable exists" is a real gap.
- **m2c** (https://github.com/decompals/m2c): machine-code-to-C reconstruction aid, never a
  gate.
- **mapfile-parser** (angheloalf): under oot's `first_diff.py`; "diff the two link maps, not
  just the blobs" — has a use in our tree (link map of the recompiled binary vs node manifest,
  to catch a node whose address moved).
- **N64Recomp has no match-diff CI**: it *transforms* rather than *reconstructs*, so it
  never claims byte-exactness; verification is runtime behavior + patches.

## II.B Emulator determinism testing — same-build repeatability, not differential

The emulators test that a build reruns deterministically, not that it matches a second
implementation. Key mechanisms, with the piece each contributes to our co-sim:

**Dolphin** (https://github.com/dolphin-emu/dolphin)
- The **DTM movie header is a replay identity envelope**: game ISO MD5, DSP ROM/coef hashes,
  emulator git revision, CPU-core choice, per-emulation-mode settings, `tickCount` (emulation
  clock), and `bFromSaveState` (replay can start from a savestate)
  https://raw.githubusercontent.com/dolphin-emu/dolphin/master/Source/Core/Core/Movie.h ,
  plus CLI `-e game -s savestate -m movie -b` = deterministic replay from a snapshot, headless —
  exactly the resume-from-snapshot segment mechanism we have
  (https://github.com/dolphin-emu/dolphin/ README).
  The DTM envelope is our `(ROM sha, program digest, exe sha, of)` gate made explicit.
- **Savestates carry a version cookie** (`State.h` version_string) so a stale state can't be
  silently resumed on a new program — a gate our resume driver should add
  https://raw.githubusercontent.com/dolphin-emu/dolphin/master/Source/Core/Core/State.h .
- **hwtests** (https://github.com/dolphin-emu/hwtests/): a hardware-reference corpus run on
  real Wii hardware (results streamed over TCP 16784) and replayable against the emulator —
  the two-implementations-one-corpus pattern our co-sim uses, except the reference is real HW.
- **FIFO Player**: records graphics API calls to a file and replays them
  (https://github.com/dolphin-emu/dolphin/wiki/FIFO-Player-Overview) — a deterministic
  capture/replay used in graphics-precision testing.
- CI is the **buildbot** (dolphin.ci), not a semantic gate.

**PCSX2** (https://github.com/PCSX2/pcsx2)
- **`tests/ctest/core/GS/swizzle_test_main.cpp`** is the reference-vs-implementation byte-exact
  pattern at unit granularity: hand-written scalar reference vs production SIMD (sse4/avx/avx2,
  one binary exercising all), seeded input so it's deterministic, `assertEqual` renders both as a
  hex string and `EXPECT_STREQ` the whole block — the same AOT-vs-interpreter pattern our cosim
  uses, at instruction granularity. The same test compiled once per ISA level is a
  same-workload-across-codegen-variants gate.
  https://raw.githubusercontent.com/PCSX2/pcsx2/master/tests/ctest/core/GS/swizzle_test_main.cpp
- **`pcsx2-gsrunner`** is a complete recorded-replay regression harness: `test_run_dumps.py`
  records `.gs` dumps (GS state + display) headless (`-surfaceless`), **`multiprocessing.Pool`
  fans them out — each dump is an independent unit, so it parallelizes without shared state**
  (`-noshadercache` de-shards shared caches when parallel > 1); `test_check_dumps.py` compares
  baseline-vs-test per-frame md5, treats `@HWSTAT@` perf stats as deltas (reported, not failed —
  a transient-vs-real classifier), exit-1 on a real mismatch, and **re-emits results in input
  order to keep output byte-stable** (parallel workers must not write the shared output file).
  https://raw.githubusercontent.com/PCSX2/pcsx2/master/pcsx2-gsrunner/test_run_dumps.py
  https://raw.githubusercontent.com/PCSX2/pcsx2/master/pcsx2-gsrunner/test_check_dumps.py
  The `.gs` dump carries a **game serial + CRC** and a settable frame range — recorded replay
  with ROM identity + windowed replay.
- gsrunner is **not wired into GitHub CI** (no workflow invokes it) — the harness lives in-repo,
  the corpus lives out-of-CI, so CI stays compile-level. A useful data point for our posture.

**libretro / RetroArch**
- The **`RETRO_SAVESTATE_CONTEXT_NORMAL` API contract** formalises state portability: NORMAL
  states are loadable "in a separate session or on another device" and "should not contain any
  pointers to code or data"; the other contexts may not be. Our resumed-segment snapshots need
  the NORMAL contract — the standard to cite for what a segment-loadable state must satisfy.
  https://raw.githubusercontent.com/libretro/libretro-common/master/include/libretro.h (the
  `retro_savestate_context` enum / `RETRO_EXECUTION_PHASE`).
- **Run-ahead** is an explicit documented snapshot/restore loop — "disable audio and video, run
  a frame, save state; … load state", state in RAM only, with the honest caveat that "many
  cores do not leave audio emulation in a clean state after loading state" (a transient-vs-real
  divergence class: side effects emitted during a discarded run). Its **"Second Instance" mode
  = resume from a state in a second process** — literally the segment-parallel-via-saved-state
  pattern, and the workaround when in-process restore is unsound.
  https://raw.githubusercontent.com/libretro/docs/master/docs/guides/runahead.md
- CI is build-matrix only (per-platform cross-compile); the rewind machinery (`state_manager.c`)
  uses delta compression in a ring buffer.

**mupen64plus — the most transferable external harness for our exact gate**
- **`tools/regtests/regression-video.py`** (https://raw.githubusercontent.com/mupen64plus/mupen64plus-core/master/tools/regtests/regression-video.py)
  is a complete end-to-end CI harness: checkout → **test builds** (multiple build configs,
  counting warnings/errors) → **speed tests, best-of-3 trials across builds** → one designated
  video build → run a corpus → compare against `reference/` screenshots → archive in dated
  `archive/` + email report. Exactly "same workload on multiple builds, compare state, plus a
  perf delta table".
- The emulator exposes **`--testshots <frame list>`** (headless "run ROM to frame N and
  screenshot", designed for the harness) plus `--nospeedlimit`, `--audio dummy`, `--noosd` for
  determinism, **a 60-s timeout with kill-by-PID per run**, best-of-3 for perf, per-plugin/
  per-game `skipvideo` opt-out.
- **`--savestate <path>` loads a state at startup** (`M64CMD_STATE_LOAD` before the run loop) —
  combined with a frame callback, that is resume-from-state + instrumented-run, exactly the pair
  needed for snapshot/segment-parallel testing.
- **The comparison rule is a graded threshold, not byte equality** (`-metric PSNR`, pass
  `> 60.0 dB`); mismatches are warnings while a **missing screenshot is an error**, and when a
  reference doesn't exist they **auto-adopt the current run's image as reference and count a
  warning** — an explicit policy split ("content differs → warning; artifact missing → error")
  + auto-bootstrap of a baseline.
- **`daily-tests.cfg`** (https://raw.githubusercontent.com/mupen64plus/mupen64plus-core/master/tools/regtests/daily-tests.cfg)
  is a declarative corpus manifest: ROM → explicit frame numbers, a **cross-implementation
  speed matrix** (same workload on pure interpreter / cached interpreter / dynarec × 32-bit and
  64-bit builds — the exact analogue of our LLE-vs-AOT + build-identity matrix, and the corpus
  is the *perf* gate too), per-item opt-outs, cron-driven nightly runs with an emailed report.

**bsnes** (the SNES accuracy reference, closest to our ROM)
- **Savestate validation with a magic signature carrying a version** (`0x5a22'0000`, high byte =
  format version), and refusal to load on mismatch; `unserialize` returning false → "is in
  incompatible format" — a hard refusal, not a silent misresume
  https://raw.githubusercontent.com/bsnes-emu/bsnes/master/bsnes/target-bsnes/program/states.cpp .
- **`rewindReset()` invalidates rewind history on a state load** — the invariant a segment
  harness must maintain (no rewinding past a resume point).
- Core interface exposes `hashes()` for the loaded game + `serialize(bool synchronize)` /
  `unserialize(serializer&)` (https://raw.githubusercontent.com/bsnes-emu/bsnes/master/bsnes/emulator/interface.hpp).
- CI is build-only.

**BizHawk** (the TAS ecosystem's emulator)
- CI runs `dotnet test BizHawk.sln` across runtimes/OSes; the interesting part is the
  **testrom suite** (`ExternalProjects/TestromSuiteReportProcessor` + `src/Testroms.props`) — a
  ROM-corpus with report processors.
- Its **TAS rerun/movie-diffing** (rerecord verification) is the closest public analogue to
  "replay a movie on two builds, assert equivalence" — but it is a same-build repeatability
  tool, not a differential.

**PPSSPP** — `Tools/CompareSavStates.cpp` is a *state-diffing* tool (compare two savestates to
find where they diverge): the savestate-comparison analogue of our first-divergence capture.

## II.C SoH / N64Recomp / gbarecomp — the static-recomp family

*Full detail in `07-soh-harness.md` and `01-n64recomp-lineage.md`; the transferable pieces:*

- **SoH is a decomp port, not a recompiler**, and has **no automated test suite** (its own
  `AGENTS.md`: "There is no automated test suite, so changes are verified manually in the
  game"). Its equivalence mechanism is a **ROM-hash allow-list** at first-run extraction
  (`docs/supportedHashes.json`, https://ship.equipment/) and at `.o2r` load
  (`OTRGlobals.cpp::Initialize()` builds `ValidHashes`, refuses + `exit(1)` on mismatch).
  (https://github.com/HarbourMasters/Shipwright/blob/develop/soh/soh/OTRGlobals.cpp)
- **N64Recomp / Zelda64Recomp**: correctness assumed from literal 1:1 translation; no oracle
  compare. CI pins `N64RECOMP_COMMIT` + `DXC_CHECKSUM` (`sha256sum --status -c`) so the toolchain
  is reproducible — the closest analogue of our `gen.lock` identity triple, but ours is stronger
  (it adds the artifact digest). (https://github.com/Zelda64Recomp/Zelda64Recomp/tree/dev/.github/workflows)
- **XenonRecomp / Xenia PPC tests**: the one real per-instruction gate — recompile Xenia's PPC
  instruction tests (`src/xenia/cpu/ppc/testing/`, one `.s` per instruction with `#_ REGISTER_IN` /
  `#_ REGISTER_OUT`) and diff the translated result against expected values. Cheapest-to-borrow
  pattern for a per-opcode translator gate.
  https://github.com/hedge-dev/XenonRecomp (README "Tests"); https://github.com/xenia-project/xenia/tree/master/src/xenia/cpu/ppc/testing
- **gbarecomp** (our sibling framework's sibling) is the **direct transferable model**:
  - **Lockstep `GBA_VALIDATE=K`**: run each recompiled function's first K calls twice from one
    machine state — native + interpreter — comparing r0–r13 + EWRAM/IWRAM/PAL/VRAM/OAM; callees
    run native in both, so a mismatch points at one function.
    https://raw.githubusercontent.com/sp00nznet/gbarecomp/master/docs/conformance.md
  - **Oracle diff** (`tools/oracle/mgba_oracle`): run the same ROM + input script on the
    recompiled build and on a headless mGBA; both dump EWRAM/IWRAM/IO/PAL/VRAM/OAM at
    `--dump-at N`; `memdiff.py` diffs. Notes that map onto us: **start both from the same save
    state** (their analogue of our `--a-load-state`/`--b-load-state`), **delete the stale `.sav`
    first** (a save from an older build sends the game down a different boot path — "looked like
    a bug for an hour"), and I/O-region noise differs harmlessly (our `apu/dsp/sio` caveat).
  - **`conformance.py` compares failures, not passes** against a committed
    `conformance_baseline.txt` (pass count moves with the path a run takes), **`--update` rewrites
    the baseline**, and **without a ROM it prints `conformance: skipped` and exits 0** — a
    data-dependent run reports SKIP, never PASS, in CI. (The parent's synthesis §A2 notes our CI
    already fetches + sha256-checks the ROM in every harness job, so the SKIP posture does not
    apply here.)
  - https://raw.githubusercontent.com/sp00nznet/gbarecomp/master/tools/conformance.py

**Nobody in the static-recomp family segment-parallelises the differential.** gbarecomp's oracle
diff is single-window serial; SoH/N64Recomp have zero differential runs. Our per-window
saved-state cross-execution-model pair plan (§I.7) is ahead of what any of these ship.

## II.D Segment parallelism via saved states — prior art

The clearest prior art for "snapshot mid-run and fork parallel segments" is in three places:

1. **PCSX2 gsrunner** — explicitly fans independent recorded dumps across `multiprocessing.Pool`
   (each dump an isolated process, shared caches de-sharded with `-noshadercache`); the closest
   published example of parallelizing a long comparison corpus by independent units.
   https://raw.githubusercontent.com/PCSX2/pcsx2/master/pcsx2-gsrunner/test_run_dumps.py
2. **RetroArch run-ahead "Second Instance"** — resume from a state in a *second process* when
   in-process restore is unsound; the mechanism is documented as the portability fallback.
   https://raw.githubusercontent.com/libretro/docs/master/docs/guides/runahead.md
3. **mupen64plus `--savestate <path>` + `--testshots <frames>`** — CLI load-a-state-at-startup
   plus a frame callback, i.e. the instrumentation pair a segment runner needs.
   https://raw.githubusercontent.com/mupen64plus/mupen64plus-core/master/src (the `--testshots`
   handler) and the regtests harness (II.B).

The recurring *cost model* for snapshot-based parallelism:
- Overhead is the save/load + the 1-frame `loadstate` entry cost (`docs/research/32` §7) — small
  against a multi-hour segment, but the *contention* bound is real: per-checkpoint cost ~triples
  at full-corpus parallelism, so the realised win is O(longest segment), not clean N×N (`docs/research/16`).
- The savestate must be **versioned and refused on mismatch** (Dolphin `State.h`,
  bsnes magic signature) so a stale state won't silently misresume on a new program.
- The replay driver must be **deterministic from a committed input** (input log seeded by entry
  id in our corpus; mupen64plus's `--nospeedlimit --audio dummy --noosd` are the determinism
  flags to keep).

The scaling benefit, honestly: a 10–20 h full-playthrough co-sim on the LLE reference can be
turned into a **minutes-scale** job only by (a) resuming both sides from segment snapshots so no
segment re-pays the boot (our `docs/research/32` measured 190–238 f/s turbo single-side ≈ 4–6×
the paced pair, before contention) AND (b) running the segments on distinct core pairs. The
reference-side f/s is still the floor; segmenting removes the *serial* sum but not the per-pair
reference cost.

---

# Part III — Gaps vs our project, and three concrete changes ranked by value

## Gaps vs our project (what peers have that we lack)

1. **CI-visible whole-artifact gate.** Every trusted decomp runs a hash/`cmp` of the rebuilt
   artifact *inside CI*, so a merge cannot land a build that stopped matching. Our co-sim and
   corpus are workstation gates; CI only does text-drift. The decomp's "gate outside the build
   graph, so a dependency change can't silently drop it" is the discipline we lack in CI.
2. **Committed expectation files as data.** oot/fireemblem8u/sonicheroes pin expected bytes in
   tracked `checksum.sha1`-style files, re-verified by a dedicated step. Our analogue (per-node
   generated-code expectations, `of`-equality manifest per segment) is not yet committed data
   with a `sha1sum --check` step.
3. **Canonicalization-before-compare, never tolerance-after.** ultralib/asm-differ normalize
   non-semantic variance in committed tools and then compare raw; no "ignore these fields" flags.
   Our `apu/dsp/sio` nondeterminism is excluded by *subset selection*, not canonicalized — for
   fields that must be compared, a canonicalizer is the stronger pattern.
4. **First-difference diagnosis with symbol names.** oot's `first_diff.py` goes from FAILED to
   "which function" in one command via map lookup. Our first-mismatch capture names the
   subsystem, not the site/symbol; a manifest-annotated first-byte walk is the missing piece.
5. **Resume-state identity/versioning.** Dolphin's savestate version cookie and bsnes's magic
   signature refuse a stale state; our resume path keys on `mcyc` equality but has no
   explicit snapshot-version/signature refusal.
6. **Per-instruction expected-value corpus.** Xenia's PPC tests / PCSX2's swizzle test catch
   translator arithmetic cheaply; we have per-bank scene replays but not a synthetic per-opcode
   translator gate. (Parent synthesis §A1 parks this until the residual is known-not-arithmetic.)
7. **Nothing we lack: the cross-execution-model differential itself.** Neither the decomp
   (ROM-is-the-state) nor the emulator (same-build replay) ecosystem runs a two-implementation
   differential; ours is unique and ahead.

## Three concrete changes ranked by value

**1. `tools/cosim_segments.sh` — segment-parallel gate driver, with snapshot-version refusal.
(Ranked 1: it's the single largest cost lever for the co-sim gate, and every primitive exists.)**
The objection that blocked the earlier `cosim_segments.py` (`docs/research/32`: "no load-state
flag for either side") is gone — `--a-load-state`/`--b-load-state` exist, ruler-keyed, with
entry-ruler asserted. The driver: (a) run the movie once with `--save-state-at` at segment
boundaries (a ladder pass), tagging each snapshot with a **version cookie** (Dolphin `State.h`,
bsnes magic) refused on mismatch; (b) fan out N segment pairs on distinct `--port-base`s, each
`--a-load-state <slot> --b-load-state <same slot> --compare ram,ppu,cart --transient-grace 3`,
`SNESRECOMP_SAVE_ROOT` per pair, private binary copies, `save.srm` zeroed + `.bak` removed per
exe dir (gbarecomp hygiene), script final `quit` ~100 frames after the last checkpoint; (c) merge
verdicts keyed on ruler ranges, never cp. Adds the doc'd `-noshadercache`-style de-sharding
(PCSX2) and the corpus-manifest-per-segment (`daily-tests.cfg` style). Addresses I.6(1) + I.7.
_Priority evidence: `docs/research/32` §3, §4.1; `docs/research/40`; `snes_cosim.py:408-422`;
Dolphin `State.h`; bsnes `states.cpp`; gbarecomp hygiene._

**2. Canonicalize non-semantic variance before compare, and refuse resume-state mismatch on the
program identity. (Ranked 2: it hardens the gate against the two real "false result" classes we
have measured — `apu/dsp/sio` host nondeterminism and build-identity skew.)**
(a) For the compared set, add a committed canonicalizer that normalizes the fields that *should*
match but vary non-semantically (log ordering, report timestamps, build IDs — ultralib) and keep
comparison byte-raw afterwards; (b) make the resume path refuse a snapshot whose recorded program
digest / format version differs from the running binary — else a stale state silently misresumes
(bsnes magic refusal, Dolphin version cookie; our 2026-12-05 "divergence near-miss" and 2026-12-09
regen incidents are the exact failure classes). (c) Keep `apu/dsp/sio` out of the gate (already
done) but *document* the subset choice as canonicalization, not waiver. Addresses I.3 + the
transient-vs-real taxonomy of II.A.
_Priority evidence: `docs/research/17` §5, `32` §4.2 (nondeterminism); `docs/research/39` (cp-3368
build-identity); `docs/status/2026-12-05-fork-cosim-load-state.md`; ultralib patch_ar_meta.py;
bsnes states.cpp; Dolphin State.h._

**3. CI-visible whole-artifact + metric gate, "outside the build graph". (Ranked 3: closes the
CI hole and matches the decomp pattern, at lower cost than the first two.)**
Add a CI job — not in the build graph — that (a) verifies the committed generated-program
manifest digest against the built binary's identity (`gen-lock-check.sh`-style) and re-checks a
pinned `checksum.sha1`-style expectation file for the code-segment artifacts, refusing to merge
a build that stopped matching (sonicheroes' "state the gate" comment); (b) diffs the interpreted-
share metric against the **last green main artifact** (`report changes`-style, sonicheroes),
regression = error, address-keyed so a moved node isn't a false regression; (c) publishes the
per-node progress as a byte-free metric (conker's "report has percentages, no bytes" rule) so the
metric can never contaminate the gate. The co-sim itself stays a workstation gate (ROM/compute
constraint), but the *identity* gates move into CI. Addresses I.4/I.6(3).
_Priority evidence: `tools/gen-lock.sh`/`gen-lock-check.sh`; `docs/research/42` §11 (generation
determinism); sonicheroes build.yml + changes_fmt.py; oot Makefile/ci.yml; conker gate.yml._

## Uncertain / [INFERENCE]

- **`pfe-lib` and `zeldamotion`** (from the brief) do not exist on GitHub — the decomp
  ecosystem the brief means lives in `decompals`/`zeldaret`/`pret`/`decompme`/per-game orgs.
- **PCSX2 gsrunner not wired into CI** — read from the workflows listing; the official regression
  corpus lives in a private/external baseline set `[INFERENCE]`.
- **Dolphin/snes9x/bizhawk "units"** under the lane-level claims are read from repos/READMEs I
  could partially reach; the segment-parallel *prior-art* claims (II.D) rest on the PCSX2 gsrunner
  `Pool` code, RetroArch run-ahead docs, and mupen64plus `--testshots`/`--savestate`, all fetched
  this session.
- **Our 30–45 min segmented target** remains unmeasured for a *paired* B-side-resumed run — no
  such pair has ever been timed here; the §I.7 arithmetic and the §II.D scaling cost model are the
  honest bounds.
- **ida/Hex-Rays and dtk regression baselines** (mentioned in passing by lanes) were not verified
  this session; no claim rests on them.

## Cross-references (in-repo)

- `docs/research/16-cosim-throughput.md`, `17-segmented-cosim.md`, `31-cosim-transients.md`,
  `32-segmented-cosim-parallel.md`, `39-cosim-divergence-cp3368.md`, `40-cross-build-snapshot-resume.md`,
  `42-pacing-coupling-and-route-1.md`; `docs/COSIM.md`; `docs/decisions/0030-ram-mask-gate-scope.md`;
  `docs/plan/phases.md` §Phase 3; `AGENTS.md:40-54`, `docs/CONVENTIONS-AND-GOTCHAS.md:14,84-87`;
  `tools/residual-gates/{<build-host>,<build-host>,<build-host>}-*.sh` + `cjob.sh` + `corpus-shard.sh`.
- The wave's other reports: `00-SYNTHESIS.md`, `01-n64recomp-lineage.md`, `07-soh-harness.md`.

---

# Appendix — Decomp "match" CI: the deep survey

The full detail behind Part II.A, written by the decomp-match lane of this wave; preserved so the
specifics (files, line claims, project names) are not lost. URLs for every non-obvious claim.

## A1. The gate primitive: whole-artifact hash, declared as data, checked outside the build

Every project found gates on a whole-artifact checksum declared in a tracked file, checked
*after* the build — never inside it. The file, not the Makefile, is the trusted expectation:

- **zeldaret/oot**: `make` builds the ROM, then `rom:` runs `md5sum` + `md5sum -c
  $(BASEROM_DIR)/checksum.md5` (or `checksum-$(REGION).md5`). Mismatch prints `FAILED` and stops
  the build. It hashes both the decompressed and the Yaz0-compressed ROM (two artifacts, two
  expectations, both whole-file). https://raw.githubusercontent.com/zeldaret/oot/main/Makefile
  ; https://raw.githubusercontent.com/zeldaret/oot/main/README.md
- **FireEmblemUniverse/fireemblem8u**: `make compare` is literally `$(SHASUM) -c checksum.sha1`;
  the tracked file has one line `<sha1> fireemblem8.gba`. CI mocks the baserom with
  `head -c 16M /dev/urandom > baserom.gba` precisely so the compare target is the only thing the
  baserom is needed for. https://raw.githubusercontent.com/FireEmblemUniverse/fireemblem8u/master/checksum.sha1
  ; https://raw.githubusercontent.com/FireEmblemUniverse/fireemblem8u/master/.github/workflows/build.yml
- **pret/pokeruby**: CI is a matrix of `make all syms` under env `COMPARE=1` for every
  version/revision/language; the compare target's failure *is* the job failure.
  https://raw.githubusercontent.com/pret/pokeruby/master/.github/workflows/build.yml
- **Jovinull/sonicheroes** (strictest): expectation manifest `config/<version>/build.sha1`
  (DOL + every overlay REL); CI adds a step — *after and independent of the build* — re-verifying
  them. The workflow comment states why explicitly: the ninja graph already fails on mismatch, but
  "That guarantee is a dependency edge, not a line anyone reads: if `progress` ever stops depending
  on `ok`, the byte comparison disappears silently and every build still looks green. So state it."
  https://raw.githubusercontent.com/Jovinull/sonicheroes/main/.github/workflows/build.yml ;
  https://raw.githubusercontent.com/Jovinull/sonicheroes/main/config/G9SE8P/build.sha1
- **decompals/ultralib** (matches SDK archives): `COMPARE=1` runs `cmp` per object file and
  archive-wide `cmp` on the whole `.a` — byte compare, no hash, expectation extracted from the
  shipped archive during `setup`. https://raw.githubusercontent.com/decompals/ultralib/main/Makefile
- **decompals/ido-matching-decomp**: `make all` ends in `./tools/diff_objfiles.py $(VERSION)`,
  reads `.text`/`.data`/`.rodata` bytes of each compiled `.o` vs the disassembled asm's `.o` via
  readelf offsets, compares section-by-section, prints `[OK]`/`[--]`, dumps mismatching bytes to
  `.bin`. Their README's status table tracks per-program *functions* vs *whole-ELF* as separate
  claims. https://raw.githubusercontent.com/decompals/ido-matching-decomp/main/tools/diff_objfiles.py
  ; https://raw.githubusercontent.com/decompals/ido-matching-decomp/main/README.md

Robustness details worth copying: sonicheroes and conker-decomp both pin their objdiff-cli tool
download by sha256 (`echo "$OBJDIFF_SHA256 ..." | sha256sum --check --quiet`) — a tool download
that fails with an odd status but passes `--retry` is vouched for by the sha256 whatever arrives.
https://raw.githubusercontent.com/Jovinull/sonicheroes/main/.github/workflows/build.yml ;
https://raw.githubusercontent.com/sholdee/conker-decomp/master/.github/workflows/gate.yml

## A2. CI gate structure: what actually blocks the merge (deep)

**(a) Matrix + aggregate gate (oot).** Build all 15+ versions in one matrix job,
`fail-fast: false`, then a second job `all_versions_built` exists purely to be the required status
check (it does nothing but test `needs.build_repo.result` and exit nonzero). On failure a
`merge_bss_fixes` job downloads per-version BSS-order fix patches and merges them into
`#pragma increment_block_number` annotations — the gate *generates* candidate fixes for a known
mismatch class. https://raw.githubusercontent.com/zeldaret/oot/main/.github/workflows/ci.yml ;
https://raw.githubusercontent.com/zeldaret/oot/main/.github/scripts/apply_fix_bss_patches.py

**(b) Trusted-base merge gating (conker-decomp `gate.yml`).** The workflow and every checker run
from the **trusted base branch checkout**; the code under test is a merge of PR head into the
trusted commit via git plumbing (`merge-tree --write-tree` + `commit-tree`) *before* the build; the
build container runs `--network none`; secrets live only in the fetch step; `.git` is read-only for
the build; the *expected sha1s come from the trusted tree*; the list of committed blobs
(`git ls-tree -r --full-tree HEAD -- conker/src conker/include`) is written before the build and
mounted read-only so the checker can refuse any linked source file that isn't a committed blob —
closing the hole where a build script regenerates a file from the ROM's asm and that file
"matches" because it *is* the original. Anti-fabrication of hand-written asm: every linked `.s`
must pass a fixed grammar (labels, known mnemonics, small directive whitelist, no `.incbin`, no
`.reloc`); their accounting doc explains `.word 0x27BDFFE8` assembles to the same bytes as
`addiu $sp,$sp,-0x18`, and `nop` + a relocation will link any word. The `result` job
(`needs: gate`, `if: always()`) is the only branch-protected required check, so a skipped matrix
cell can't count as passing. https://raw.githubusercontent.com/sholdee/conker-decomp/master/.github/workflows/gate.yml
; https://raw.githubusercontent.com/sholdee/conker-decomp/master/ACCOUNTING.md

sonicheroes has the same shape with a twist: fork PRs are *not* built automatically (the private
container has the retail inputs); a maintainer triggers a separate workflow for the exact reviewed
commit, and the required check stays "Expected" until it publishes — a deliberate choice against
the skipped-check-counts-as-passing fork hole.
https://raw.githubusercontent.com/Jovinull/sonicheroes/main/.github/workflows/build.yml

**(c) Informational job for the class of diff the gate can't see (sonicheroes).** A per-function
match percentage moving backward inside a still-NonMatching unit is invisible to the sha1 check
(because that unit's source isn't linked into the compared artifacts yet). So CI computes an
objdiff progress report and diffs it against the last successful main-branch run; a regression is
an error:
```
build/tools/objdiff-cli report changes --format json-pretty baseline.json report.json -o report_changes.json
python3 tools/changes_fmt.py report_changes.json    # regressions -> exit 1
```
The baseline is *not* a tracked file: CI queries `gh run list --branch main --status success
--limit 1` and downloads its `report.json` artifact — head-vs-main, not head-vs-a-frozen-baseline,
so the classic "baseline drifted, gate now passes on the drifted state" failure cannot happen. The
tool handles a subtle case: a unit that disappears from the report because its functions moved to
another unit at the same address is *not* a regression — it follows function virtual addresses and
data ranges to distinguish a rename/re-carve from a loss.
https://raw.githubusercontent.com/Jovinull/sonicheroes/main/tools/changes_fmt.py

**(d) Ship of Harkinian is the counter-example.** `generate-builds.yml` builds the decompiled PC
port (mac/linux/windows, ccache) with **no** ROM-hash step — nothing to hash, because SoH ships
assets re-encoded into `.o2r` and never reproduces a byte-exact ROM; the `sha1`s it *documents*
(`docs/supportedHashes.json`) are for verifying the *user's dump*, not a build. Zelda64Recomp's
validate workflow likewise rebuilds with the pinned N64Recomp commit and never compares recompiled
output to guest bytes — it gates build success + artifact publication. A recomp that claims "a PC
port" does not gate on binary equality; a *matching* decomp does. Our project is a matching recomp.
https://raw.githubusercontent.com/HarbourMasters/Shipwright/develop/.github/workflows/generate-builds.yml
; https://github.com/Zelda64Recomp/Zelda64Recomp/tree/dev/.github/workflows

## A3. Per-function vs whole-binary hashing

**Whole-binary (or section-level) hashing is the gate everywhere**; per-function exists only as a
diff *score*, not a hash. decomp.me's cromper pipeline: objdump two ELFs → preprocess with
asm-differ → `current_score`/`max_score` (Levenshtein/difflib over normalized lines,
`ignore_addr_diffs=True`); `is_match` is literally `score == 0`.
https://raw.githubusercontent.com/decompme/decomp.me/main/backend/coreapp/models/scratch.py ;
https://raw.githubusercontent.com/decompme/decomp.me/main/cromper/cromper/wrappers/diff_wrapper.py

The objdiff `report.json` carries per-function `fuzzy_match_percent` + unit-level
`matched_code_percent` / `matched_data_percent`; conker-decomp generates a report only after the
sha1 checks pass, then filters it through a trusted allow-list ("names, paths, sizes, addresses,
counts, percentages; **no bytes**") — the report is *metrics*, deliberately byte-free, so the byte
claim lives only in the sha1 gate. https://raw.githubusercontent.com/sholdee/conker-decomp/master/.github/workflows/gate.yml

Progress aggregation is map-file arithmetic, not hashing. fireemblem8u's `calcrom.pl` parses the
linker map for section sizes per directory (`src` = decompiled, `asm` = not yet) and `nm` for
symbol-name percentage; POSTed to **frogress** (https://github.com/decompals/frogress), a
project/version/category/entry/measure time-series store; `?mode=shield` renders README badges.
oot's README badge points at zelda.deco.mp; conker publishes progress SVGs to a `progress` branch
regenerated by CI after each merge. The README shows both "CI green" and "decompilation %" as
separate signals; the progress number is reported, never gates.

For our project: an interpreted-share percentage is a frogress-style *metric* (trend it, badge
it), while `of` equality + per-node byte equality is the *gate*; conker's "report has percentages,
no bytes" rule is the pattern for keeping the two from contaminating each other.

## A4. Transient vs real taxonomy (deep)

Four named classes, each with a named mechanical response — no general noise filter:

1. **Build-metadata non-determinism → normalize, don't tolerate.** ultralib rewrites archive
   member timestamp/uid/gid/mode from the original (`patch_ar_meta.py`), patches the creation time
   with `dd bs=1 skip=24 seek=24 count=12 conv=notrunc`, and `touch -r`s built objects to the
   extracted originals' mtimes ("Because we patch the object file timestamps, we can't use them as
   the targets"). sonicheroes "Cached DTK output is timestamp-based" → `git-restore-mtime
   --merge --commit-time` before building. Both are *deliberate byte-level patching* to make the
   comparison meaningful — a gate that accepted "only the metadata differs" would have no teeth.
   https://raw.githubusercontent.com/decompals/ultralib/main/tools/patch_ar_meta.py
2. **Cosmetic disassembly noise → canonicalize once in a committed tool.** asm-differ's
   `ignore_addr_diffs`, `ignore_large_imms`, and `preprocess_objdump_out` (decompiles
   `lui/addiu` pairs back into 64-bit immediates) normalize at presentation, once, never per-run;
   decomp.me hardcodes `ignore_addr_diffs=True`. ultralib strips debug on both sides
   (`objcopy -p --strip-debug` into `.cmp/`, `strip_debug.sh`) and `fix_objfile.py` overwrites
   header/section-header/section-data padding bytes so the plain `cmp` is meaningful. The lesson:
   canonicalize once, in a committed tool, then compare raw; nobody filters at report time.
   https://raw.githubusercontent.com/decompals/ultralib/main/tools/fix_objfile.py ;
   https://raw.githubusercontent.com/decompals/ultralib/main/tools/strip_debug.sh
3. **Known non-matching residue → count and floor it.** conker `tools/accounting.py` fails if
   anything is unaccounted, plus committed `warnings_max.txt` / `devices_max.txt` so counts "may
   only decrease" (the ratchet). oot `NON_MATCHING` C guards force `COMPARE=0` — non-matching code
   structurally cannot pass. https://raw.githubusercontent.com/sholdee/conker-decomp/master/ACCOUNTING.md
4. **Diagnosis is first-difference oriented.** oot `first_diff.py` compares built vs base ROM,
   decodes words at the first divergence via rabbitizer, resolves embedded `jal` targets through
   both sides' map files (mapfile-parser), prints symbol names — `FAILED` → "which function" in one
   command. https://raw.githubusercontent.com/zeldaret/oot/main/first_diff.py

None of them run an adversarial fuzzing/consensus process to classify a mismatch as "probably
transient" — no precedent; that is ours alone.

## A5. Applicability to an AOT recomp — where the analogy holds / breaks

Holds: gate = whole-artifact hash as declared data checked by a dedicated CI step outside the build
graph; expectations as tracked files; trusted-base merge gating (run the checker from the merge's
first parent; never let a PR weaken its own gate); per-function percentages are metrics, byte
equality is the gate; the interpreted-share metric should be diffed against the last green main
artifact (regression = error); first-difference diagnosis with symbol names; determinism hygiene as
committed tools.

Breaks: no instruction-semantic diffing exists for 65816 (asm-differ/objdiff/rabbitizer are
MIPS/other; we'd have to write the arch plugin); our recompiled C's bytes differ from the ROM by
design (equivalence is *behavioral*, so per-function hashing of the artifact is meaningless); and
**segment-parallel co-sim via saved states has no precedent in decomp CI at all** — the transferable
pieces are the general ones (per-version matrix with per-version expected hashes, the `always()`
aggregate gate, expectation-files-as-data per segment), not the differential harness itself.

Sources for this appendix are inline with each claim (oot, fireemblem8u, pokeruby, ultralib,
ido-matching-decomp, conker-decomp, sonicheroes, asm-differ, objdiff, rabbitizer, decomp.me,
Shipwright, Zelda64Recomp, N64Recomp URLs, all `https://github.com/...` / `raw.githubusercontent.com/...`).
