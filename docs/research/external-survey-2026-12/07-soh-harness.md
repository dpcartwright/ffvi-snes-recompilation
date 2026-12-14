# 07b — Ship of Harkinian test harness: what SoH actually does to verify its recompiled port vs the original OoT

Sibling research to `07-cosim-exactness-ci.md` (which is the in-repo co-sim design
review). This file answers the external-research brief specifically for **Ship of
Harkinian** (the Ocarina of Time 64 **decompilation** port, HarbourMasters/Shipwright)
and, where the brief asks "what do the recomp projects do", for the two closest
**static-recomp** siblings (N64Recomp/Zelda64Recomp and gbarecomp/EmeraldRecomp).
Read-only; URLs for every non-obvious claim; no repo or box was modified, no
process started.

**Verdict up front.** SoH does **not** verify the recompiled build against the original
OoT binary by differential execution, state hashing, replay corpus, or
segment-parallel comparison. There is **no automated test suite at all** — changes are
verified manually in-game (Shipwright `AGENTS.md` is explicit). What SoH *does* enforce
is (a) a **ROM-hash gate** at first-run extraction and at `.o2r` load, and (b) a small
CI of **style/lint** checks plus a multi-OS build matrix and per-distro compiler matrix.
The differential-equivalence idea that maps onto our co-sim actually lives in the
**gbarecomp** framework (interpreter-vs-native lockstep validate + mGBA oracle diff),
which is the transferable model — and even it hard-skips in CI. The one project that
does true per-instruction fairness checking (Xenia's PPC codegen tests, reused by
XenonRecomp) is cheapest to borrow from and closest to our per-bank scene-replay gate.

---

## 1. How SoH verifies the recompiled build matches the original ROM

SoH is **not** a static recompiler: it is a port of the **decompiled source**
(OoT decomp → C, `zeldaret/oot`), so it does not need an AOT/LLE equivalence proof the
way a recompiler does. Its equivalence mechanism is **ROM authenticity**, enforced at
two layers:

1. **First-run extraction gate** (the `.o2r` generation step, `torch` asset
   processor). The user supplies any legally-dumped ROM; SoH computes its hash and
   only proceeds for a version on an allow-list. The supported versions are pinned in
   `docs/supportedHashes.json`
   (https://github.com/HarbourMasters/Shipwright/blob/develop/docs/supportedHashes.json):
   19 entries by region/version (PAL 1.0/1.1/GC/MQ±Debug, NTSC 1.0/1.1/1.2 US+JP, NTSC
   GC/MQ US+JP, Collector's Edition), each with its SHA-1. The user-facing
   compatibility checker is the web app at https://ship.equipment/ (SHA-1 in-browser,
   https://github.com/briaguya-ai/shipequip).
   README: "You can verify you have dumped a supported copy ... cross-reference its
   `sha1` hash with the hashes [in docs/supportedHashes.json]".
2. **Load-time allow-list** in `soh/soh/OTRGlobals.cpp::Initialize()`
   (https://github.com/HarbourMasters/Shipwright/blob/develop/soh/soh/OTRGlobals.cpp).
   It builds `std::unordered_set<uint32_t> ValidHashes` from the `OOT_*` version
   constants (`OOT_PAL_10`, `OOT_NTSC_US_10/11/12`, `OOT_NTSC_GC/MQ`, etc.), then reads
   the game version burnt into the generated `.o2r`, and if the version is not in the
   set, refuses to boot: `SDL_ShowSimpleMessageBox(MESSAGEBOX_ERROR, "Invalid OTR
   File", "Attempted to load an invalid OTR file. Try regenerating.", ...); exit(1);`
   (lines ~988-999). So the archive itself is sealed to the ROM hash at build time.

So the "match" is: **the code + assets shipped in the archive are provably derived from
a known-good original ROM** (hash sealed at generation, re-checked at load), not that
the recompiled build byte-matches an emulator at runtime. There is no gold-binary
differential anywhere.

## 2. Differential testing / state hashing

**None in SoH.** `AGENTS.md`
(https://github.com/HarbourMasters/Shipwright/blob/develop/AGENTS.md) states outright:

> There is no automated test suite, so changes are verified manually in the game.

The only "hashing" themes in the SoH tracker are un-related to equivalence: randomizer
seed-hash polish (e.g. PR #7432, #4973 FNV-1a, #3039) and save-file compatibility
(backward compat is a review requirement, `SaveManager.cpp`). No state-hash
comparison of a build against the original ROM exists in CI, tests/, or docs.

## 3. CI gate structure

`.github/workflows/` (develop branch):
https://github.com/HarbourMasters/Shipwright/tree/develop/.github/workflows

- **`generate-builds.yml`** — the only substantive gate. Jobs: `generate-soh-otr`
  (builds the asset archive), then `build-macos` / `build-linux` (x86_64+aarch64) /
  `build-windows`, all `needs: generate-soh-otr`, consuming that artifact. Builds
  Debug+Release across OSes; **no test step**.
- **`pr-artifacts.yml`** — leaves build-artifact download links on PRs (nightly.link).
- **`clang-format.yml`** — runs clang-format 14.x and fails on a non-empty diff.
- **`lint-json.yml`**, **`whitespace.yml`** — JSON and whitespace linters.
- **`test-builds-on-distros.yml`** — heavy cross-distro **build-only** matrix
  (workflow_dispatch; endoflife.date-driven Ubuntu/Fedora/Arch/openSUSE/Debian ×
  gcc/clang, plus `build-nix`), each asserting the compiler is modern enough then
  compiling. Still no tests — it proves *portability*, not equivalence.

So CI verifies: formatting, lint, multi-OS/multi-distro compilation, and that the
asset archive builds. It does **not** run, play, or diff anything.

## 4. Replay/TAS corpora

**None.** F5/F7 in README are the *user* save-state feature, not a test corpus. There
is no TAS/movie replay in the SoH repo or its CI. Manual playtesting is the only
runtime check (AGENTS.md's "offer a manual test plan covering the feature itself,
edge cases, and behavior the change may indirectly affect").

## 5. Saved-state segment parallelism

**Not used.** The closest analogue is gbarecomp's oracle diff (below), which
line-syncs the recompiled build and an emulator from the same save state — but it is
serial; the one thing it *does* offer that our current co-sim lacks is **loading a
shared save state into both sides as the starting point** (gbarecomp
`docs/conformance.md`: "Start both from the same save state"). Neither SoH nor
N64Recomp lineage parallelizes the comparison across checkpoints.

---

## The recomp-lineage comparison (where the transferable ideas actually are)

### N64Recomp / Zelda64Recomp (static recomp, N64)

- Repos: https://github.com/N64Recomp/N64Recomp (the tool), 
  https://github.com/Zelda64Recomp/Zelda64Recomp (Majora's Mask + OoT port).
- Their equivalence story is **not** differential execution either. The tool
  recompiles each source function 1:1 into native C; correctness is assumed from the
  literal translation, not re-verified. Verification artifacts in CI are:
  - **Pinned tooling + identity check**: Zelda64Recomp's `validate.yml` pins an exact
    `N64RECOMP_COMMIT` SHA and a `DXC_CHECKSUM`, and a CI step runs the checksum
    mod (`echo ${{ DXC_CHECKSUM }} ... | sha256sum --status -c`) so the recompiler
    toolchain is reproducible — the closest analogue to our `gen.lock` identity triple.
  - **Patch rebuild loop, not gold-diff**: changes go through `patches.toml` +
    single-file-output mode and a Makefile that overrides individual functions; CI
    recompiles, rebuilds, archives. No oracle compare.
- CI is the same build-matrix shape as SoH: validate-internal (push/PR on same repo)
  / validate-external (PRs from forks, gated through an environment for secrets),
  all `workflow_call` into one `validate.yml`. No test job.

### XenonRecomp / Xenia PPC tests (the one real per-instruction gate)

- https://github.com/hedge-dev/XenonRecomp — README "Tests" section: XenonRecomp can
  recompile **Xenia's PPC instruction tests** and run them through its XenonTests
  harness, comparing instruction results against expected values.
- Xenia's corpus: `src/xenia/cpu/ppc/testing/` (https://github.com/xenia-project/xenia
  tree master) — one `.s` per instruction (`instr_add.s`, `instr_vaddfp.s`, …) with
  `#_ REGISTER_IN` / `#_ REGISTER_OUT` annotations; the test sets registers to zero
  and checks named outputs after `blr`.
- This is the cheapest-to-borrow pattern for our per-bank/per-opcode scene-replay gate:
  a **per-instruction expected-result corpus**, not a full-game differential. It tests
  the *translator's* arithmetic/flags exactly, which is where our residual
  interpreted-share residual actually lives.

### gbarecomp (GBA, our sibling framework's sibling) — the direct transferable model

Repos: https://github.com/sp00nznet/gbarecomp (framework),
https://github.com/mstan/EmeraldRecomp (Pokémon Emerald title).
Docs: `docs/conformance.md` (gbarecomp).

Two complementary mechanisms, both headless:

1. **Lockstep validate** (`GBA_VALIDATE=K`): the runtime runs the first K calls of
   every recompiled function **twice from the same machine state** — once native,
   once through the built-in interpreter — and compares r0–r13 + EWRAM/IWRAM/PAL/VRAM/
   OAM; the native result is kept. "Callees run natively in both runs, so a mismatch
   points at one function." Interrupts are held off and main-loop calls are abandoned
   via `longjmp`. This is exactly our differentiated-co-sim-at-function-granularity,
   with the useful twist that **both executions ride the same memory**, shrinking the
   compare surface to registers + RAM.
2. **Oracle diff** (`tools/oracle/mgba_oracle`): run the same ROM + same input script
   on the recompiled build and on a locally-linked headless mGBA; both dump EWRAM/
   IWRAM/IO/PAL/VRAM/OAM at `--dump-at N`; `tools/memdiff.py` diffs the regions.
   Notes directly relevant to us:
   - Start both sides **from the same save state** (their analogue of our
     `--a-load-state`/`--b-load-state` stitching).
   - Delete the recompiled build's `.sav` first: a save written by an older build
     sends the game down a different boot path and "looked like a bug for an hour".
   - I/O region (timers, FIFO, IF bits) differs harmlessly — look at EWRAM/PAL/VRAM/OAM
     first. (Maps exactly onto our `apu/dsp/sio` nondeterminism caveat: never compare
     `combined`, compare `{cpu,ram,ppu,dma,cart}`.)
   - `conformance.py` runs it headless, compares **failures, not passes** against a
     committed `conformance_baseline.txt` ("passed total") because *how many functions
     get validated moves with the path a run takes* — the same reason our corpus
     compare enforces all-55 rather than a count. **`--update` rewrites the baseline.**
   - **Without the ROM it prints `conformance: skipped` and exits 0** — data-dependent
     runs report SKIP, never PASS, in CI. This is the right posture for any co-sim job
     that cannot carry a ROM into a shared runner.
3. Title-level (EmeraldRecomp): runtime **refuses to launch on an unrecognized ROM**
   (SHA-1 must match, README "ROM" section) — the same allow-list gate as SoH but at
   the recompiled app itself rather than at asset extraction.

**Segment parallelism — nobody does it, including these.** SoH/N64Recomp/Zelda64Recomp
have zero differential runs; gbarecomp's oracle diff is single-window serial (start
both from one save, run to N frames). Our in-repo segment-parallel plan (true
cross-execution-model pair with per-window saved-state runs) is ahead of what any of
these ship. The only borrowed bits worth taking are:
- the per-instruction expected-value corpus (Xenia) for a cheap translator gate,
- failure-name-scoped baselines + SKIP-in-CI (gbarecomp conformance.py),
- save-state-as-shared-startup + "delete the stale save first" hygiene (gbarecomp).

## Sources (URLs)

- Shipwright README, AGENTS.md, docs/supportedHashes.json, docs/BUILDING.md,
  docs/VERSIONING.md — https://github.com/HarbourMasters/Shipwright (develop)
- Workflows — https://github.com/HarbourMasters/Shipwright/tree/develop/.github/workflows
- OTRGlobals ValidHashes gate — https://github.com/HarbourMasters/Shipwright/blob/develop/soh/soh/OTRGlobals.cpp (lines ~850, ~985-999)
- ship.equipment checker — https://ship.equipment/ ; https://github.com/briaguya-ai/shipequip
- N64Recomp — https://github.com/N64Recomp/N64Recomp (README "How it Works", "Single File Output Mode")
- Zelda64Recomp — https://github.com/Zelda64Recomp/Zelda64Recomp (validate.yml, dev branch)
- XenonRecomp — https://github.com/hedge-dev/XenonRecomp (README "Tests"; XenonTests/)
- Xenia PPC codegen tests — https://github.com/xenia-project/xenia/tree/master/src/xenia/cpu/ppc/testing (+ README)
- gbarecomp — https://github.com/sp00nznet/gbarecomp (docs/conformance.md, tools/conformance.py, tools/oracle/)
- EmeraldRecomp — https://github.com/mstan/EmeraldRecomp (README "ROM", "Native execution")
- UnleashedRecomp (Xbox360, build-matrix CI only, no diff) — https://github.com/hedge-dev/UnleashedRecomp/.github/workflows
