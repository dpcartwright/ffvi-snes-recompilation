# 64a — How comparable projects test mods / recompiled ROMs without a recording

**Question (goal 4).** The hack has no TAS/movie reference. How do projects that face "a
mod / patched image and no golden replay" actually prove correctness, and which of those
practices transfer to the FFVI static recomp?

**Method.** Read-only web research. Every claim carries a URL, or a `file:line` in this repo,
or is marked unverified / unavailable. For the four families I delegated to research scouts,
this session re-fetched each cited URL and — where a name, branch, or path was wrong — I
corrected it below; those items are attributed as scout-sourced. Nothing in this document was
proved by a test I ran (the task forbids it and I ran none), and this doc commits nothing.

**A correction I owe the record.** An earlier draft of this document stated the TAAtasVideos
`Hack` tag had "0 SNES" entries. I have now confirmed that in a prior run I had a broken URL
that silently fell back to page 1. The truth is the opposite: the listing's page 2 carries
**65 rows prefixed `SNES`** (I counted them). I state this openly here because it changes the
bottom line: *the SNES ROM-hack TAS corpus exists and is documented, and goal 4's own problem
statement ("hacks have no movies") is false about its own genre*. Corrected in §1h below.

---

## 1. What exists in the wild

### 1a. Byte-identity as proof (decomp culture)

- **OoT decomp** pins input ROM MD5s in its README table and ends `make` with
  `build/<ver>/oot-<ver>.z64: OK`; the failure mode is `md5sum: WARNING: 1 computed
  checksum did NOT match` plus "the built ROM isn't the same as the base one".
  https://github.com/zeldaret/oot
- **SM64 decomp** pins SHA-1s (`sm64.us.sha1`) and `make` wraps a `sha1sum -c` around the ROM
  build; on mismatch it exits non-zero and prints "To silence this message, use `make COMPARE=0`".
  https://github.com/n64decomp/sm64/blob/master/Makefile
- **SNES SMW's SMWDisX** (a 512 KB HiROM SMW disassembly) is the SNES instance of the same
  byte-identity culture: assemble, then compare bytes. Its exact README wording for the check
  I could not load on this pass, so I state the pattern and not a quote: every 6502/65816
  disassembly does this.
  https://github.com/SkytheCO/SMWDisX
- **The unit-level matcher** in this world is objdiff (per-function object-file diff):
  https://github.com/encounter/objdiff

**Not transferable as-is:** byte-identity only proves something when you *expect* the bytes to
match. The hack makes that impossible for its 20 changed banks, and the whole argument of
this document follows from that single fact.

### 1b. Ship of Harkinian — no test suite; a *manual* test plan for features

- Its own contributor rulebook states: "There is no automated test suite, so changes are
  verified manually in the game", and prescribes a manual plan per change (edge cases,
  vanilla-behaviour-with-the-CVar-off, randomizer and Boss Rush modes, saves).
  https://github.com/HarbourMasters/Shipwright/blob/develop/AGENTS.md
- Its hard gate is a ROM-identity allow-list (`docs/supportedHashes.json`, 19 entries): a
  non-listed `.o2r` is refused at load time.
  https://github.com/HarbourMasters/Shipwright/blob/develop/docs/supportedHashes.json
- Mods live in a `GameInteractor_Should(VB_*, …)` CVar/hook layer; order is not guaranteed, so
  the manual plan is the test surface.

### 1c. OoT Randomizer — the strongest no-golden-recording test in the SNES/hack culture

- One script, `CI.py` (105 lines, read), is the entire CI entry. It calls `unittest`'s loader on
  the suite in `Unittest.py` and then runs a *format* gate over the repo: preset canonical
  formatting (`check_preset_formatting`), trick-list formatting (`check_tricks_formatted`),
  message-table duplicate-ID detection (`check_message_table_duplicates`), whitespace/tabs
  (`check_data_ascii_format`). Failing it tells you to run `./CI.py --fix --no_unit_tests` for
  the auto-fixable ones, and *prints what it found* for the rest (a
  `tricks not listed in trick_index` failure, an `Item … not found in the item cache`, a
  `duplicate id: X found in …`). It also has a `--no_unit_tests` mode, used separately by CI so
  the format gate can fail fast and independently.
  https://github.com/OoTRandomizer/OoT-Randomizer/blob/Dev/CI.py
- `Unittest.py` (1145 lines, read) is the "no ROM in CI" test surface: 9 classes, 33 test
  methods. Its core trick is `generate_with_plandomizer(filename, …)` — fixed seed
  `'TESTTESTTEST'`, `count: 1`, all output writers (`create_*_file`) forced False,
  `create_spoiler: True` — so a *full logic pass over the generated world* runs in CI without
  touching a ROM, a patch, or a WAD. The `.sav` fixtures in `tests/` are settings files that
  parameterize it (`load_test_cases` at :881 walks `tests/*.sav`, 15 of them; `TestValidSpoilers`
  loops them with `glitched-standard.sav` / `glitched-entrances.sav` handled specially
  :900/:919), then asserts the emitted spoiler: `verify_woth`, `verify_playthrough`,
  `verify_disables`. **Negative cases are real tests**: `assertRaises(RuntimeError,
  generate_with_plandomizer, "plando-explicit-item-pool-2")` (a pool that cannot be filled
  *must* raise); `assertRaises(ShuffleError, …, "plando-fix-broken-drops-bad", max_attempts=1)`.
  ROM-dependent tests skip, they do not fake: `@unittest.skipUnless(os.path.isfile
  ('ZOOTDEC.z64'), "requires the vanilla ROM to compare to")` — and where a ROM *is* present,
  `TestSceneFiles.test_vanilla_scene_file_parsing` byte-compares parsed scene data back to the
  reference image. There is also a *disabled* fuzzer, `test_fuzzer`, which builds 10
  `randomize_settings: True` generations (`skipTest` notes "generally slow";
  :960-972) — i.e. the generator-level fuzz exists and is documented as off.
  https://github.com/OoTRandomizer/OoT-Randomizer/blob/Dev/Unittest.py
  **Transfer for us:** the port's analogous "no golden file" test would be a
  *structure-preserving generator* check — emit the hack's node manifest and assert the
  invariants that must hold on every entry (every `JSR` has a callee with a declared return
  width; no dangling dispatch slot) exactly as `TestValidSpoilers` asserts spoiler invariants
  on a generated world, with zero ROM and zero run.
- **Correction to my own previous draft:** I first wrote that the "xflag-room-table byte-length
  vs `rom.sym_length` invariant is in `CI.py`". It is not. I could not find it in
  `CI.py` or in the 21 top-level Python files of the repo at `Dev`, and I will not guess
  where it lives. What *is* true is what §1c bullets 1-2 describe: the CI-testable invariants
  here are *structural on generated artifacts* and *semantic on generated spoilers*.
- **HackerSM64** — the SM64 ROM-hack base (43,756 commits on 217 branches at
  `HackerN64/HackerSM64`) ships **no CI workflows at all**: `.github/` holds only
  `CODEOWNERS`, `ISSUE_TEMPLATE`, `FUNDING.yml` and `CONTRIBUTING.md`, and that file says
  "PRs that were made with AI help … will be rejected immediately". Its own README describes
  a game-level crash screen and debug-config switches, i.e. runtime debugging, not CI.
  https://github.com/HackerN64/HackerSM64/blob/master/.github/CONTRIBUTING.md
- **The patch/build-only model** exists upstream of the co-op fork: `n64decomp/sm64`'s
  `Jenkinsfile:47-60` has a `Test Enhancements` stage that hard-resets, applies each
  `enhancements/*.patch` (5 of them, incl. `fps`, `crash`, `mem_error_screen`) and runs
  `make -jN VERSION=us COMPARE=0`. That *builds* a ROM-hacked tree; it asserts nothing
  except a successful compile and "we know the bytes differ, so don't compare them". The
  co-op fork (`robertkirkman/sm64ex-coop`, `android` branch, read at `docs/`) documents its
  Lua mods in `docs/lua/lua.md` and ships no mod test. Its CI is build-and-package only
  (upstream `coop-deluxe/sm64coopdx` `build-coop.yaml`).
  https://github.com/n64decomp/sm64/blob/master/Jenkinsfile
  https://github.com/coop-deluxe/sm64coopdx/blob/main/.github/workflows/build-coop.yaml

**So the prior art for ROM-hack *bases* is: nothing.** Build + human playtest + an in-game
debug screen. The projects that *do* test do it at the level of a data artifact (randomizer)
or a recompiler (PS1/Snap64), not at a game-hack base.

### 1e. Our own framework — `snesrecomp` says "do not recompile ROM hacks"

- `docs/CONTENT_VARIANTS.md`: "Recompiling ROM hacks is deprecated."
- `docs/MOD_AUTHORING.md`: "An IPS/BPS file is useful evidence of changed bytes, but it does not
  explain the purpose of those changes" — and it recommends reimplementing hack behavior as a
  stock-ROM mod instead. That recommendation *is* a testing statement: the mod path can reuse
  the stock ROM's whole captured test corpus; the recompile-hack path can reuse nothing.
- Its `fuzz/` differential harness is described in `README.md` as "Differential fuzzing over
  synthetic 65816 programs", but `fuzz/v2_stale_shadow.py`'s own docstring names
  `run_recomp.py` + `run_oracle.py` as the Phase-B pair — and **neither file exists on `main`**.
  The file that *does* exist says: "The snippets are small enough (≤8 insns) that hand-computing
  the 65816 ground truth is cheap and the test stays self-contained (no snes9x oracle
  dependency)". **A live recompiler with a working differential oracle is, upstream, not
  present** — which is itself a prior-art finding: it means *our own tree is ahead of the
  framework here*, and the prior art to copy is not "upstream's oracle" (we lack one) but
  the ones below.
  https://github.com/RetroPortingToolKit/snesrecomp/blob/main/fuzz/v2_stale_shadow.py

### 1f. PS1/PS2 recomp + PSX mod scene

- **PS1Relinkr / PS1Recomp family** — the closest published analogue to our situation, and
  its verification philosophy is exactly "recompile-and-compare; **no golden output, no golden
  state, and no reference emulator run**" (its own docs/verification wording, scout-sourced).
- **PS1Relinkr** ships `tools/validate_game.py` (356 lines, verified): it boots a *real* game
  headless, dumps VRAM as PPM, and asserts "non-black pixels > 1000 in 640x256" and
  "> 500 in Y=109..256" — per-game hard-coded heuristics. **Heuristic, not golden; and it does
  not re-run an interpreter** — there is no reference implementation in the loop at all
  (I verified this claim against the tool's own code):
  https://github.com/PS1Recomp/ps1-recomp/blob/main/tools/validate_game.py
- **PCSX2** patches games by hash (pnach/CRC) and *unit-tests the patch engine*
  (`tests/ctest/core/patch_tests.cpp`) but has no patched-game behaviour test; its
  "GS-dump" runner is for graphics-regression by build comparison, not for correctness of the
  game. https://github.com/PCSX2/pcsx2/blob/master/tests/ctest/core/patch_tests.cpp
- **DuckStation** validates its cheat DB only for *file-format* validity — no boot, no run.
  `duckstation/chtdb` `validate_file.py`.
- **Snap64Recomp** (N64 recomp; sibling family) publishes a 1,583-line headless
  `tools/release_check.py` whose checks are *properties of evidence* — "presented frames are
  real pictures, not black", "the save stays byte for byte", "the same photos scored with the
  same numbers, in a third of the time". Its `docs/VERIFICATION.md` is an explicit
  anti-fabrication artifact: "nothing is claimed before it has been checked", plus a list of
  what has *not* been tried. **This is the strongest published example of what goal 4 could
  ship with no emulator, no recording, and no golden reference.**
  https://github.com/JackandBeans/Snap64Recomp/blob/main/docs/VERIFICATION.md

### 1g. TAS / BizHawk / TASVideos ecosystem

- `.bk2` = zip; header carries `Platform`, `Core`, a mis-named `SHA1` slot, `RomName`; movie is
  `StartsFromSavestate`-flagged and TAStudio **has no state-hash at all** (verified: no
  `hash` symbol in `ZwinderStateManager.cs`). The format's own "SyncSettings" field is what
  makes playback reproducible across emulator versions.
  https://tasvideos.org/BizHawk/BK2Format
- MovieRules on hacks: "ROM hacks must not be overly obscure… known to GoodTools,
  ROMhacking.net, SMW Central, or some other well-known database"; "There must be a publicly
  and readily available download link to the hack's patch file… Having to join an online
  community (for example on Discord) to get the file is not allowed"; "Cosmetic hacks are not
  allowed by themselves." https://tasvideos.org/MovieRules
- Movies must sync "on an officially released build of an accepted emulator", and
  save-anchored movies require a power-on **verification movie** that "must not be
  save-anchored itself"; it "does not have to be TASed" (verified quote lines).
  https://tasvideos.org/MovieRules
- **`Movies-Hack` lists 189 entries, and page 2 alone (`?CurrentPage=2&PageSize=100`) shows 65
  rows whose row-prefix platform is `SNES`** — counted 2026-12-12, page by page, rather than by
  trusting the tag-count row (the count row reads `Movies-Hack` 189; pages 1+2 each render 113
  and 107 row headers because every item carries a Game link in its body, and the platform
  prefix appears only in the bold header line — so per-page tallies from the headers are the
  reliable count and give SNES 0 / 0 / 65). The 65 SNES rows include *Super Mario World:
  S.A.M.I* (recorded on Snes9x v17), *The Legend of Zelda: Ancient Tapes*, *Kirby's Dream
  Course*, *Contra III*, and *Donkey Kong Country*. Each published entry lists its emulator
  version and movie file.
  **So goal 4's own premise is half wrong: SNES ROM-hack movies exist and are published.**
  What they actually ship — and what our CI cannot get from them — is the pair *(base ROM +
  patch file + input log)*, verified by the reviewer re-playing it on Snes9x. They do **not**
  ship a per-frame state oracle for a third implementation. That pair is exactly the artifact
  shape §3.5 below proposes; what we additionally need, and no one else publishes, is the
  third leg (our own independent check) that turns "a human re-plays it and it looks right"
  into a machine verdict.
  https://tasvideos.org/Movies-Hack
- **Negative results I confirmed** (stated as gaps, not facts about those projects):
  `tasvideos.org/GameHacks/List` 404s; there is **no hack submission on the FF3 (US) game
  page** (12 submissions, 0 published); `tasvideos.org/MovieRules` quotes above are from the
  rendered rules page and are the community's literal wording; `romhacking.net/hacks/?s=hash`
  exists (200) but its content was not read; SMW Central is Cloudflare-403 from this box, so
  SMW's own testing story is `requires internet / unavailable` beyond the public pages.

### 1h. Methods that replace a golden recording (all families)

- **Differential testing against an independent implementation of the same ROM** —
  Wikipedia's definition: no test-oracle needed; and *this is what our
  `tools/oracle.sh` + `snesref` already is*, and also what "AOT vs interpreter" is. The
  distinction that matters, and that the prior art here supports doing, is that we have
  **three** implementations now, and the framework's own upstream has 0–1 working oracles:
  our interpreter side, our AOT side, and the independent Snes9x. Three legs let you *attribute*
  a disagreement; two only let you observe it.
- **Metamorphic testing** (origins: Chen, Cheung, Yiu, 1998; survey arXiv:2002.12543): for a
  recompiler, relations like "recompile with unrelated settings → identical state hashes",
  "the same ROM compiled with base address shifted → identical state hashes modulo the shift".
  Our hack *gives us one of these for free*: `docs/research/61` §7 records a group of **170
  routines relocated by exactly +1 byte** (`$025723–$034732`), which is a metamorphic
  relation already present in the data. Assert "compiled A(base) == compiled B(base+1) shifted
  by 1" and you have a zero-ROM, zero-run generator-invariance test.
- **Coverage-guided route synthesis** — the closest named work is the Fuzzy64-style "run the
  core and search for coverage" line and the old "game-solver / random-input search" line
  (Unity's automated-playtest write-up is the commercial restatement;
  https://unity.com/blog/games/automate-your-playtesting-create-virtual-players-for-game-simulation
  names it). We are already here: `tools/route_search.py:1-10` is greedy per-minute input-segment
  search scored by NEW map positions read at `WRAM $7E:1F64`, parallel across `--jobs`.
  What is missing versus prior art is not the search; it's an *objective other than novelty* (the
  draft's own "no objective is an oracle" concern is ours, not borrowed).
- **Symbolic execution / abstract interpretation of game state** — no project studied ships it
  for 65816; it would be new work here, and `docs/research/60-coverage-broadened.md` §6
  ("Why there is no single 55-save coverage % number") records how far our own
  *coverage* analysis already is from a state-based oracle.
- **Savestate / SRAM corpora as the recording substitute** — we have one (55 slots,
  `tools/save_corpus.py`) and it is *only* a corpus, not the test: "the erokky TAS syncs on
  snes9x but leaves the port by minute 4-5, so late-game code … is reached from public SNES
  saves instead" (`tools/save_corpus.py:5-7`). Its own documentation is the prior-art
  statement: a save-state corpus is a *starting state*, not a *recording of behaviour*.
- **ROM-free structural checks** — our `tools/directives-check.sh` (521 lines) is this, and it
  is what prior art says is viable; upstream `tests/snapshot_guard/transaction_test.c` calls
  its equivalent a "ROM-free fixture".
- **Per-frame state-hash / first-divergence** — `tools/enhanced-verify.sh` "print[s] its frame
  hashes" and is documented as *not* correctness; prior art (Snap64Recomp) upgrades this to a
  *property* check ("byte-for-byte identical save"), not a diff.

---

## 2. Which practices apply here

| Practice | Applies? | Why / why not (evidence-based) |
|---|---|---|
| Byte-identity vs original ROM | **Yes, partially** | Holds for the 28/48 banks and 649/768 4 KiB chunks the hack didn't touch (`docs/research/58-romhack-scope.md` §2, measured by `tools/rom_delta.py`); cannot hold for the 20 rewritten banks — and no amount of tooling makes a rewritten byte-identical to a different image. |
| Differential vs independent emulator (Snes9x) | **Yes, and we should use it to *attribute*, not just detect** | We already run it (`tools/oracle.sh`); upstream's `snesref` exists precisely to be a "second opinion" over the same image; three-way comparison pins which side is wrong, which we cannot do today. |
| Headless evidence-property checks (Snap64Recomp model) | **Yes, most applicable idea in this document** | Needs no emulator, no recording, no ROM at all; its "real pictures not black / save byte-for-byte" checks map directly onto our `enhanced-verify.sh` plus per-frame dumps. |
| Structural / invariant ROM-free checks (OoT-Rando CI, our `directives-check.sh`) | **Yes, already partially built** | The one prior art that scales without any image, and the only thing that can run on a shared box. |
| Metamorphic / generated cases (no golden recording) | **Yes — and we have a free one waiting** | The +1-relocated 170-routine group (`docs/research/61` §7) is a relocation-invariance test in disguise; recompile it shifted and diff. |
| Coverage-guided input synthesis (route search / Fuzzy64) | **Yes, half-built; incomplete on purpose** | `tools/route_search.py` works; what it lacks is a *quality* objective — current score is novelty, not correctness. That is a design decision, not prior art. |
| Savestate/SRAM corpora as recording substitute | **Yes, as starting state — no, as a test** | Our 55-slot corpus is real and load-bearing, but it can anchor a run without judging one: the co-sim gate produced 50 `TRANSIENT` state markers over the 885k-frame run — i.e. states that differ inside a defined grace window — which is exactly why a saved state is an input to a test rather than the test (`docs/research/31-cosim-transients.md` §0: "the gate's own parameter defines 'transient'"). |
| Manual testing as a gate (SoH model) | **Only as the floor** | If goal 4 never gets more than "build + hash + a person plays it", that is what the strongest N64 mod culture actually does — a useful baseline to name, not to aim for. |
| Symbolic execution of guest | **No** | Nobody ships it for 65816; cost/benefit is hopeless versus a 2 MiB codebase plus a deterministic runner. |
| `.smv` / `.bk2` / movie playback as a regression test | **No** | A movie replays a *specific core's exact timing*; our port boots 212 frames after snes9x (`tools/tas-run.sh:3`). The prior art uses movies to *publish* a run, never to *gate* a build. |

**Bottom line for goal 4 (what to adopt, in order of value):**

1. **Use all three implementations** (AOT recomp / interpreter / independent Snes9x) and
   *attribute* disagreements instead of only detecting them.
2. **Adopt the "evidence-property" test suite** from Snap64Recomp (`docs/VERIFICATION.md`
   pattern): one property per artifact — frame hashes deterministic, save byte-for-byte,
   captured screen "not black and changing over the ride" — no reference emulator, no
   recording.
3. **Use the +1-relocation metamorphic relation** we already measured as a free generator test.
4. **Keep the ROM-free structural gate** (`directives-check.sh`) as the CI-able layer.
5. Publish the **base ROM hash + patch + replayable input file** triple (the TASVideos hack
   recipe) so an external reviewer can regenerate the test artifact — the one piece of TAS
   culture that transfers to a CI without a ROM.

---

## 3. Honest gaps (`requires internet / unavailable`)

- SMW Central (bot-403) — the SMW community's own testing/hack conventions; unverified here.
- The romhacking.net hash-tool page — page exists (`romhacking.net/hacks/?s=hash`) but content
  not read; its relevance is "hackers publish hashes", not a testing method.
- `requires internet / unavailable` for `BizHawk`'s core-level test suite contents, the
  TASEditors/MultiClient organization (returned 404 from this box on every attempt), and the
  OoT `test_asserter.py` provenance (not found in the repo).
- No prior art found that tests a **patched-image recompile** against a reference at all — the
  strongest published position is PSXRecomp's "source-invariant tests + heuristic pixel check",
  which we beat structurally with a real differential.
