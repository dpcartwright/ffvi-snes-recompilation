# 06 — How comparable projects measure and gate accuracy
Verified public repos only; claims are URLs fetched this session or `[INFERENCE]`; a path called absent was probed and 404s. Nothing modified/built/run. **URLs are relative to
`https://raw.githubusercontent.com/<owner>/<repo>/<branch>/`; `.../` = that prefix.**

## 1. Per-instruction / per-function conformance corpora
**Xenia (PPC) — the canonical shape.** `src/xenia/cpu/ppc/testing/` has 164 `instr_<op>.s` files (count from a paginated listing → §4 caveat); a case is `test_<name>:` + `#_ REGISTER_IN r<n> <hex>` +
the instruction + `#_ REGISTER_OUT r<n> <hex>`; a `_constant` twin re-runs it with operands built by instructions, not annotations (`.../xenia/master/src/xenia/cpu/ppc/testing/instr_add.s`).
`ppc_testing_main.cc`: `test_bin_path` defaults to `src/xenia/cpu/ppc/testing/bin/`, cases load via
`module->LoadFile(START_ADDRESS, ...)`, `REGISTER_IN`/`MEMORY_IN` seed state, `CheckTestResults` fails on `CompareRegWithString` mismatch of `REGISTER_OUT` (same branch for `MEMORY_OUT`). Binaries come
from `xb gentests` (`GenTestsCommand`: "Generates test binaries (under src/xenia/cpu/ppc/testing/bin/). Run after modifying test .s files.") calling
`ppc_as -a32 -be -mregnames -mpower7`. **The committed expected result is the annotation; the binary is generated** (`bin/instr_add.bin` 404). `.appveyor.yml` builds `tests\xenia-cpu-ppc-tests`,
`xb gentests` in `before_test`, `xb test --config=%CONFIGURATION% --no_build` in `test_script`,
uploading `xenia-cpu-ppc-test.log`; no `.github/workflows` (404); `.drone.star` builds `xenia-base-tests`. Cites (`.../master/`): `src/xenia/cpu/ppc/testing/{ppc_testing_main.cc,
premake5.lua}` (the latter `files({"*.s"})` + `filter("files:*.s") flags({"ExcludeFromBuild"})` — present, not compiled by that project), `xenia-build`, `.appveyor.yml`. Xenia's own
`src/xenia/cpu/testing/` (21 files) is a *separate* corpus: `TEST_CASE("ADD_I8", "[instr]") { TestFunction test([](HIRBuilder& b){…}); test.Run([](PPCContext* ctx){ ctx->r[4]=…}) }` — Catch2,
expected values inline, HIR backend not the PPC front end (`.../src/xenia/cpu/testing/{util.h,add_test.cc}`).
**XenonRecomp consumes the corpus, adds no case** (README §Tests): "XenonRecomp can recompile Xenia's PPC tests and execute them through the XenonTests project… process the
`src/xenia/cpu/ppc/testing/bin` directory as input, generating C++ files"; "refresh XenonTests' CMake cache to make them appear in the project. The tests can then be executed to compare the results of
instructions against the expected values." CLI: `[input testing dir] [PPC context header] [output dir]`; `XenonTests/CMakeLists.txt` is `file(GLOB TEST_FILES *.cpp)` into one executable.
Cites: `.../hedge-dev/XenonRecomp/main/{README.md,XenonTests/CMakeLists.txt}` (owner is `hedge-dev`;
`XenonNora/XenonRecomp` 404s).
**gbarecomp (ARM7TDMI) — expected values computed, never committed.** `tests/codegen/test_cases.h`:
"L1 testing answers 'does ArmCodegen::emit_instr produce C code that matches Interpreter::step on a synthesized input?'": a generator emits one `tc_<idx>` function per case; a runner runs the
interpreter once on the same snapshot, calls the generated function, then **diffs registers, CPSR, and memory**. Struct `{name, thumb, pc, word, r_init[16], mem_init}`; intent "single instruction,
fully pinned initial state, no surrounding control flow… to catch divergence at the per-IrOp level, BEFORE it compounds in a 16 KB BIOS workload"; honesty note "expanding the corpus to every addressing
mode + every shift type is incremental work". `tests/{codegen,armv4t,bus,dma,heal_gate,gba,gen3_view,gpio}` exist; **gbarecomp has no `.github/workflows`** (`.github/` = one PNG), so local `ctest` is the
whole gate. Cites: `.../mstan/gbarecomp/main/tests/codegen/{test_cases.h,test_cases.cpp}`. **Emulator suites.** PCSX2 `tests/ctest/CMakeLists.txt` (`enable_testing()`, `add_custom_target(unittests)`, `add_test(NAME ${target} COMMAND ${target})`) +
`tests/ctest/core/CMakeLists.txt` (`core_test`: `patch_tests.cpp`, `StubHost.cpp`, `GS/swizzle_test_main.cpp` per ISA as `MULTI_ISA_TEST`). Tests run as a *build step*:
`linux_build_qt.yml` "Run Tests" → `ninja unittests`; `windows_build_qt.yml:135` → `cmake --build build --config Release --target unittests`. `swizzle_test_main.cpp` recomputes expected values with a
reference `swizzle()` and `GTEST_SKIP()`s absent host ISAs — not a committed-golden corpus. `tests/` exposes only `ctest` + `run_test.pl` (`tests/pcsx2-gsrunner` absent on master). Dolphin
`Source/CMakeLists.txt` guards `add_subdirectory(UnitTests)` behind `ENABLE_TESTS`;
`Source/UnitTests/Core/CMakeLists.txt` lists `MMIOTest`, `CoreTimingTest`, `DSPAssemblyTest` (`DSPTestBinary.cpp`+`DSPTestText.cpp`+the DSP VM pair = committed DSP microcode), `ESFormatsTest`,
`FileSystemTest`; `Source/Tests/` is absent (404). Mesen2 has no test dir; bsnes/ares ship cores, no tests; `ares-emulator/ares-{decompiler,recompiler}` absent. **Negative: no committed
per-instruction corpus exists in the SNES emulator family** [INFERENCE] — corpora live with rewriters, determinism tests with emulator gtest targets, and the two never meet in one repo.
Cites: `.../PCSX2/pcsx2/master/tests/ctest/{CMakeLists.txt,core/CMakeLists.txt,
core/GS/swizzle_test_main.cpp}`; `.../dolphin-emu/dolphin/master/Source/{CMakeLists.txt,UnitTests/CMakeLists.txt,UnitTests/Core/CMakeLists.txt}`.

## 2. Artifact-hash vs state-hash vs differential gates
**Zelda64Recomp gates the toolchain, not the output.** `.github/workflows/validate.yml` (`workflow_call`) takes `inputs.N64RECOMP_COMMIT` (default `a13e5cff…`) + `inputs.DXC_CHECKSUM`
(default `4e6f4e52…3ff5`); every job clones `Mr-Wiseguy/N64Recomp` + `git checkout ${{ inputs.N64RECOMP_COMMIT }}`, then `./N64Recomp us.rev1.toml` and two `./RSPRecomp` — **no digest
of the generated C is ever checked**. The digest gate is a *pre-mutation* assertion in the linux x64 job only: "# check if dxc was updated before we replace it, to detect changes" / `echo
${{ inputs.DXC_CHECKSUM }} ./lib/rt64/src/contrib/dxc/bin/x64/dxc-linux | sha256sum --status -c -`. arm64/flatpak/windows/macos run the same recompile with **no checksum step at all**: a toolchain pin
enforced in 1 of 5 matrices; no state-hash, corpus, or differential gate in that repo. Caller
`validate-internal.yml`: `push` to `dev`, PR `[opened, synchronize]`.
Cites: `.../Zelda64Recomp/Zelda64Recomp/master/.github/workflows/{validate.yml,validate-internal.yml}`.
**N64Recomp — the ancestor ships no test tier.** README documents TOML config and literal emission (`addiu $r4, $r4, 0x20` → `ctx->r4 = ADD32(ctx->r4, 0X20);`) plus "Planned Features"; no `tests/`,
conformance doc, or CI test step appears (`.../Mr-Wiseguy/N64Recomp/master/README.md`). The rewriter repos have no accuracy gate; the real gates are the consumer title's toolchain pin or its own corpus
(Zelda64Recomp, gbarecomp §1, psxrecomp §2). [INFERENCE]
**gbarecomp's four named gates precede belief in any co-sim** (`COSIM_ORACLE.md`, status "**DESIGN — plan-first, no engine code yet**", 2026-07-01, branch `cosim/gba-first-divergence`, base `main`
cc0284a): Gate 1 determinism `state_hash` cold×2 · Gate 2 `interp-vs-interp = 0` · Gate 3 "Injected fault halts at the right cycle + names the subsystem… the ONLY gate that catches a silently-blind
coordinator (a parser bug comparing `None==None` passes gate 1 while catching nothing)", injected on LIVE state "so it flows into the hash naturally", + "a hard assert that each compared sub-hash parsed
non-null" · Gate 4 "Hash-vs-byte audit every N checkpoints: force a full byte compare even when hashes match". Rule: "Only after the relevant 1–4 pass do we run the A-vs-B and believe its
first-divergence report." Fixture by construction = no-input attract/demo ("BIOS chime + Nintendo logo (~2 s, no input)"; MinishCap "boots fully native, 0 interpreted, 0 dispatch misses; burndown ran 800
frames no input"). Non-goal: "Oracle independence is NOT a requirement for this procedure"; recomp-vs-NanoBoyAdvance is "OPTIONAL later accuracy escalation, NOT a prerequisite". Cites:
`.../mstan/gbarecomp/main/{COSIM_ORACLE.md,PRINCIPLES.md}`. **psxrecomp commits a per-title corpus as JSON with identity baked in.**
`accuracy/full_symbol_corpus_results.json` (`schema: 1`, `scope: "115 archives in DebuggingGames/PlayStation"`) carries `baseline_commit`, `candidate_emitter_hash: "0df37b5a"`,
`analyzer_sha256`, `summary` (`qualified_views: 90, unique_recovered: 377, unique_lost: 0, unique_remaining: 5`) and a `method` that *defines the number*: `deduplication: "executable SHA-256
plus entry address; revisions and containers may repeat implementations"`, `qualification: "Frozen baseline pair choices: … >=90% explicit-entry agreement and >=90% debug-frame/instruction agreement;
one reference per executable view"`. Its own `limits`: **"Entry recall does not prove precision, extent or runtime correctness."** `validation` embeds CI (`ctest: {passed: 147, preexisting_failed:
13, disabled: 3}`), per-game `input_sha256` of `game.toml`/`exe`/`seeds`,
`builds.baseline.exe_sha256`, `generated_files: 61` — pinned to both a baseline build and a candidate emitter hash. Companion `accuracy/symbol_reference_results.json` is per-input (`CROC.EXE`,
`exe_sha256`, `baseline_functions: 1075`, `direct_call_pairing_samples: [{site, target, symbol}]`).
`accuracy/` = 9 files (5 axis docs + `load_readfudge_ldabsorb.md` + 2 JSONs); psxrecomp CI is release-only (`cli-release.yml`, `nightly-source-release.yml` → `sha256sum … > SHA256SUMS`): a committed artifact, not a machine-enforced gate.
Cites: `.../RetroPortingToolKit/psxrecomp/master/accuracy/{full_symbol_corpus_results.json,
symbol_reference_results.json}`, `.../master/.github/workflows/nightly-source-release.yml`.

## 3. Does anyone publish an "interpreted share" number?
**One yes, one goal statement, nothing else.**
- **gbarecomp — the only published native-vs-interpreted share I found, with explicit bounds.** `docs/SHARED_BUILD.md`: "The `[GBA-NATIVE-SHARE]` exit line reports compiled versus interpreted
 guest instructions **only when every executable generated domain declares instruction accounting. Missing metadata or an empty denominator produces `n/a`.** Native HLE operations do not invent a
 guest-instruction equivalent. Host-only shadow runs are excluded… Counts include all simulated
 machines and rollback re-runs, rather than unique game instructions." The unit is **guest
 instructions** — never cycles, never wall time. Sound is named separately: "MP2K PCM entry-call
 coverage… is not a measure of all sound work; the latter is reported as **unmeasured until both
 paths have a comparable work denominator**." Unchanged code still counts: "Changed/unknown code…
 remain **explicitly counted guest coverage, never reported as successful native synthesis. Per-machine exit reports distinguish native calls and each guest reason.**" Profiles:
  `GBARECOMP_EXECUTION_PROFILE` = `hle`/`lle`/`qa-stop` (stop on dispatch miss); "Normal builds always
 link the counted interpreter fallback… the exit path audit reports the paths and fallback work that
 actually ran." Its burndown reports axis 6 as a **coverage banner** with an exception list —
  "**fully native, 0 interpreted, 0 misses** (NOT_STATIC = 2 warm-cache boot shards only) | GREEN" —
 axis 2 as a delta ("steady per-frame Δ **bit-identical (280896=280896, +0)**; **+42 cyc** in the
 first boot-region interval only"), axis 7 "recomp **byte-identical** (all regions)" from
  `state_hash` cold×2; it calls itself "modeled 1:1 on the psxrecomp `ACCURACY_BURNDOWN.md` 7-axis
 framework… That project owns the methodology" (`.../mstan/gbarecomp/main/GBA_ACCURACY_BURNDOWN.md`; that doc is *named* there but absent from psxrecomp's root and `docs/` — both probed, 404).
 Honesty rules (`PRINCIPLES.md`): "every PC is counted and dumped in a **coverage report at exit**", the coverage JSON carries `phase: running|abort|exit`, flushed from the SIGABRT handler "so an
 aborted or killed run keeps its harvest"; "We must never be able to call a half-interpreted run
  'statically recompiled / done' without that fact being visible"; misses feed "a reviewed proposal
 file, NEVER an auto-write — for the NEXT full build, so **coverage improves monotonically**"; "Coverage honesty is load-bearing is named doctrine — all three quotes verbatim from
`PRINCIPLES.md` §"The interpreter MAY bridge a dispatch miss… ONLY under all three of these
 conditions, together" (rules 1–3: counted per-PC coverage report at exit + SIGABRT flush +
  "NEVER an auto-write", verbatim, and the doctrine heading is quoted verbatim from that file's
  "STILL FORBIDDEN" list). Cites: `.../mstan/gbarecomp/main/{docs/SHARED_BUILD.md,GBA_ACCURACY_BURNDOWN.md,PRINCIPLES.md}` (all three read; every quote in §1-§3 verbatim).
- **psxrecomp states the target, never publishes a ratio.** README: the interpreter "is explicitly meant to be **compiled away**… The more a game runs, the less the interpreter is doing — the goal
 state is an **idle interpreter and 100% native execution**"; the LLE recompiled BIOS is "the foundation and the **correctness oracle**… remains the oracle every accuracy check runs against".
 AOT docs: "Interpreter and runtime-compiler fallbacks remain useful until individual titles
 demonstrate sufficient coverage. **An inventory of every overlay file is not proof of every
 execution path**"; per-image methods require verified load addresses and byte guards
 (`checks[].method = words` = "Verify loader instructions or descriptors at explicit file offsets /
 virtual addresses"); "New placements remain interpreted."
 (`.../RetroPortingToolKit/psxrecomp/master/{README.md,docs/AOT_SHARDING.md}`.)
- **Negative, stated explicitly.** N64Recomp, Zelda64Recomp, XenonRecomp, Xenia, PCSX2, Dolphin, Mesen2, bsnes, ares: **none publishes a percentage of guest work executed by an interpreter vs
 recompiled code, in any unit.** Where a project *has* a number it is per-case pass/fail (Xenia `.s`
 corpus, PCSX2/Dolphin gtest), a static coverage/impl count, or a per-frame bit-identity verdict —
 never a workload-wide share; Xenia's corpus is a *translator* gate, not a coverage claim
  [INFERENCE]. No project bounds an interpreted share by wall time: gbarecomp's `n/a` and "unmeasured
 until both paths have a comparable work denominator" are the only published guardrails.
## 4. Adopt / Non-finding
1. **Adopt — `n/a` as a legal value for the interpreted-share figure.** gbarecomp emits no share when a generated domain lacks accounting or the denominator is empty, and reports `unmeasured` absent a
 comparable denominator; psxrecomp treats new placements the same way. Our residual always resolves
 to a percentage; a `share: n/a` verdict — naming *which* domain lacks accounting — turns an
 unbounded number into a claim with a precondition, the same reason the corpus gate enforces all-N
 rather than a count.
2. **Adopt — an injected-fault positive control on the co-sim** (gbarecomp Gate 3). We have no equivalent: XOR one byte / one PC into one side at checkpoint K, assert the harness halts at ≈K and
 names the subsystem from the sub-hash, and assert "each compared sub-hash parsed non-null". Their
 reason: it is "the ONLY gate that catches a silently-blind coordinator". Given our
   {cpu,ram,ppu,dma,cart} split the cost is minutes, and it retires the known "both sides replayed
 nothing → meaningless PASS" class — a failure mode we already hit once, via a relative input path.
3. **Adopt — per-PC exit coverage dump as the residual's canonical form.** gbarecomp dumps "every PC… counted and dumped in a coverage report at exit", flushed from SIGABRT "so an aborted or
 killed run keeps its harvest"; psxrecomp dedupes on "executable SHA-256 plus entry address". Ours is cluster-based and keyed by frame range — switch to (PC, count) with identity dedup plus
 abort flush, so per-segment harness entries and per-PC totals stay separate artifacts. Their
 miss→reviewed-proposal→next-build loop is the feedback we lack between a capture and a cfg change; per-PC counts already exist in capture `observed_hits`.
4. **Non-finding — a hand-authored `.s` expected-value corpus, and the toolchain-digest gate.** Xenia's 164 annotation files are PPC-only and no 65816 conformance corpus exists (§1 negative);
 gbarecomp's L1 tier *generates* expectations from the interpreter and reports coverage as a static
 count, so our corpus generator must own its expectations — no `.s` corpus for us. Zelda64Recomp's
 DXC checksum covers an external compiler binary in 1 of 5 jobs with no digest of generated output; our (fork SHA, emit-recipe digest, generated-program digest) triple in `port/gen.lock` +
   `tools/gen-lock-check.sh` already exceeds a per-job toolchain pin, so nothing there is worth
 copying. [INFERENCE] No prior-art share number exists to compare ours against (§3 negative), so
 ours would be the first published figure of its kind apart from gbarecomp's exit line. Verification caveats: the 164 count comes from a paginated listing and may under-report; Xenia's
   `premake5.lua` and `.drone.star` were confirmed by file *read* at the URLs cited, and their
 content quoted above is verbatim.
