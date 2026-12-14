# 64b — Hack test-harness inventory: what works on the romhack and what breaks

Date: 2026-12-12. Research deliverable (goal-4 line, package "64b"). No code change.
Every claim cites a repo file:line (all paths relative to the repo root
`<repo-root>` unless absolute). Directories and any
execution here are on this machine; where a claim is [INFERENCE] it is marked.

The repo is the FF3/FF6 USA SNES static-recompilation project. It recompiles the game to C,
proves correctness by co-simulating the compiled ("AOT", side A) binary against an
all-interpreted reference (side B) of the **same ROM**, gates on a save corpus plus an
885,173-frame segmented playthrough, and has now begun applying the same technique to the
owner's romhack (`vanilla/ffvi_snes_advance_v1.7.sfc`). This document inventories the test
machinery and, file by file, classifies each piece as *works on a hack / breaks on a hack /
unknown*, with the exact commands to find out.

Companion document: `docs/research/64d-oracle-and-inputs.md` covers the input/oracle half in
detail (its §0 bullet 1 already states the key architectural fact this inventory confirms from
the harness files, and its §(b) already covers the save-corpus format with more save-layout
detail than is repeated here).

---

## 1. The co-simulation harness

### 1.1 What it compares and how it is driven

`external/snesrecomp/tools/snes_cosim.py` is the coordinator. Its docstring
(`snes_cosim.py:1-11`) states the model: it "drives two deterministic instances (A = code under
test, B = reference) in frame-keyed checkpoint lockstep on the guest master clock, [and]
compares full-state chain hashes". The compared subsystems are declared at
`snes_cosim.py:29` (`SUBS`) and `snes_cosim.py:30` (`COMPARED = ["cpu", "ram", "apu", "ppu",
"dma", "cart", "sio"]`). It speaks the `#ifdef SNES_COSIM` TCP protocol in the fork's
`runner/src/cosim.c` (cited `snes_cosim.py:7`, `docs/research/17-segmented-cosim.md` §1).

Side A and side B commands are provided by `--a-cmd`/`--b-cmd` or attached by
`--a-port`/`--b-port` (`snes_cosim.py:11-17`); each side is launched with
`SNES_COSIM_PORT`, `SNES_COSIM_STRIDE`, `SNESRECOMP_HEADLESS=1` and `SNESRECOMP_NO_AUDIO=1`
injected (`snes_cosim.py:37-47`). Per-checkpoint lockstep is `step 1` with the chain string,
and the **guest ruler (`master_cycles`) is the alignment key**, not the process-local `cp`
counter (`snes_cosim.py:137-146`, `421-427`; the ruler is asserted equal at entry unless
`--allow-ruler-skew`, `snes_cosim.py:436-449`). Per-subsystem variance can be ignored with
`--compare` subset + `--transient-grace`/`--ram-mask` (`snes_cosim.py:334-504`; the mask is
byte-re-verified per occurrence, `snes_cosim.py:265-278`).

**The masks are the anti-schmutz layer, and they are vanilla-specific measured facts:**
- `$15D0-$15FC`: "stack-adjacent band" with live writers named from the vanilla disassembly
  (`tools/cosim.sh:17-22`, `tools/dump-diff.py:31` cites `tools/cosim.sh:25-33`).
- `$0630-$0632`, `$F230-$F232`: world-map save/copy window (`tools/cosim.sh:34-36`).
These are **vanilla RAM addresses whose deadness was measured on vanilla**; whether the hack
touches them or shifts the battery window is unknown until measured (§ table row).

### 1.2 The ROM argument — arbitrary? Not in the shipped drivers

`snes_cosim.py` is genuinely ROM-agnostic: the ROM is just a positional argument on each side's
command line, and the coordinator never inspects or hashes it. The **drivers are hardcoded**:

- `tools/cosim.sh:37` — `ROM="$ROOT/vanilla/ff3_us_v1.1.sfc"`.
- The script then passes `$ROM` to both sides: A at `tools/cosim.sh:135`
  (`--a-cmd "$ROOT/port/build-cosim/FinalFantasyIiiSNESRecomp --no-launcher … $ROM"`), and B
  at `tools/cosim.sh:112` (`build/port-lle/... $ROM`, the all-interpreted "LLE" reference) or
  `tools/cosim.sh:114` (`build/cosim-ref/ff3_cosim_ref $ROM --no-render`, the interpreter
  reference).
- Before launching, `cosim.sh` verifies the **program** (gen.lock) but reads no ROM
  (`tools/cosim.sh:119-130`); it zeroes both sides' `saves/save.srm` so the battery RAM is
  identical (`tools/cosim.sh:116-118`).

So: **the driver is a one-line ROM swap away from running the hack**, and the coordinator
would accept it. But see §5 — the binary that gets generated from/compiled for the hack ROM is
what actually matters, and each side's binary **is** ROM-specific (it embeds the generated
program). The `--ref lle` B side is generated from the same committed tree with
`emit = false` for every row (`tools/cosim.sh:76`), so on a hack run it would be the
all-interpreted **hack** program — which is exactly the right reference. The `--ref
interp816` reference (`port/cosim/ref_stubs.c`, `ff3_cosim_ref`) boots `argv[1]`
(`external/snesrecomp/cosim/ref_driver.c:421`, `451-457` calls `snes_loadRom`) and is
ROM-agnostic too — [INFERENCE: the ref driver has no digest gate in its boot path].

### 1.3 Segment stitching inside the co-sim (`--load-state`)

The coordinator supports resuming a side from a snapshot: `--a-load-state`/`--b-load-state`
(`snes_cosim.py:408-422`) append `--load-state <abs>` to the side's own command line
(`snes_cosim.py:47-53`) and assert the two sides' entry rulers are equal (`snes_cosim.py:436-
449`). The snapshot itself is the fork's savestate slot (`runner/src/snes_savestate_menu.c:392-402`
→ `RtlSaveSnapshot`), carrying CPU/APU/DMA/PPU/cart + beam resume + interp-bridge residue
(`docs/research/17-segmented-cosim.md` §1 rows; the ruler `master_cycles` continues across the
resume). This mechanism is used for the playthrough, not the co-sim gates themselves; the
playthrough segment harness is §3.

---

## 2. The save-corpus gate

### 2.1 What a save file contains, and the format

The corpus lives at `build/saves/corpus/`: **55 entries**, each an 8 KiB `.srm` (battery SRAM)
plus a `.input.txt` movie (`build/saves/corpus/manifest.json`, 55 rows). Verified on disk: 55
`.srm` + 55 `.input.txt`. `tools/corpus-compare.py:32` gates on `--expect 55`.

The `.srm` is an **8 KiB battery image** whose layout `tools/save_corpus.py:14-19` describes
and validates: a 0xA00-byte (`$A00`) slot, a 16-bit sum of bytes `0..0x9FD` little-endian at
`0x9FE`, a `1BE4` signature at `$1FF8`, the last-slot byte at `$1FF0`; each entry's slot is
placed as slot 1 with slots 2-3 zeroed so the game's load screen opens on slot 1. The movie
is `start-frame:duration:hex-mask` event lines in the runner's own format
(`tools/smv_to_input.py:2-9`; `tools/save_corpus.py:19-25` builds a **synthetic, seeded**
exploration movie per entry — the corpus is not TAS-based at all; `docs/research/64d` §0).

The corpus is **not 15 entries** — the 55 is the gate of record (`tools/corpus-compare.py:32`).
The "15" in `docs/STATUS.md:19` is the named-rename leg, a *subset* of 15 that the 885k gate
exercises more (`docs/status/2026-12-12-authored-names-consumer-gap.md:169`, 184, 203). The
55-entry full corpus is the Phase 3/residual gate.

### 2.2 Would a hack load the SAME save format?

- **SRAM carrier yes, contents no.** The 8 KiB battery image is the same HiROM `$6000-$7FFF`
  battery mapping; the hack is also HiROM at 4 MiB
  (`docs/research/58-romhack-scope.md` §1: same internal title, same map mode `0x31`, same
  reset vector). But the save **contents** encode item/character tables and RAM layout that the
  hack changes (`docs/research/64d` §(b) item 3: "a save made by vanilla FF3 will not
  necessarily load on the hack … The corpus must come from hack players, not from vanilla
  saves"). `docs/plan/phases.md:84` (4.3) makes this a plan item: "Saves per edition: confirm
  the Enhanced SRAM layout … no Vanilla → Enhanced converter".
- The **validator** (`tools/save_corpus.py:15-19`) is game-structural (slot size, checksum,
  signature) and would likely accept hack saves **if the hack keeps those offsets** — unknown
  until measured ([INFERENCE: not tested; the hack's SRAM layout is itself an open item,
  `docs/plan/phases.md:84`]).

### 2.3 What the corpus would prove for a hack

The corpus runner's job is to measure the **interpreted share** (`tools/save-corpus-run.sh`
header: `summary.tsv`: id, interpreted instructions, all instructions, percent). It runs each
entry through `tools/tas-run.sh` (`tools/save-corpus-run.sh:87-91`), which boots the port over
an `.srm` + movie and sums `interp-stats`. `tools/corpus-compare.py:38-46` gates a candidate
against a baseline on per-entry **interpreted-cycle regressions**; `of` (total guest cycles)
is reported but deliberately not a pass criterion (`tools/corpus-compare.py:22-27`) — the `of`
gate of record is the 885k playthrough. So for a hack, a *hack* corpus would prove the same
thing: that a candidate (named code, wider promotion) does not regress the interpreted share
over the hack's own story points. What it does **not** do is prove correctness — correctness is
the co-sim (which for the hack needs a hack-authored binary, §1.2/§5). The runner is
ROM-agnostic in the sense that the `.srm`/`.input.txt` pair is what feeds the host, and the
host's ROM comes from `tools/tas-run.sh:25` (`ROM="$ROOT/vanilla/ff3_us_v1.1.sfc"`) — a
hardcoded driver, again a one-line swap (`tools/tas-run.sh:25`, passed at `:70`).

---

## 3. The segmented 885k-frame playthrough

### 3.1 The segment harness and its inputs

The playthrough is `build/playthrough/erokky_full.input.txt` (885,173 frames; the header line
says "converted from erokky-ffvi.smv (885173 frames)"; `docs/STATUS.md:503-510` records the
source: the only Snes9x `.smv` published for the US `Final Fantasy III (U) (Rev 1)` cartridge,
TASVideos `549M`). The conversion is `tools/smv_to_input.py`.

The segment **harness lives outside the repo** at a directory of segment scripts (playthrough-
segments.sh` (686 lines, referenced as `HARNESS_LOCAL` in `build/fleet/fleet-measure.sh:173`).
Its model, with citations:

- Boundaries `b_i = 1 + i*step` for `--segments K` (`playthrough-segments.sh:3-6`); the
  concrete 885k run is `--segments 8`, frames 885173, offset 212, and the boundary states are
  `b110648, b221295, b331942, b442589, b553236, b663883, b774530`
  (`docs/status/2026-12-11-c9pk29-c3-dispatch-and-7e5744-epilogue.md:124`; also
  the fleet-vs-guest cycle measurement is a proven measurement ruler; see the section above).
- **HARVEST**: one serial pass per boundary, writing one full machine state via the runner's
  `savestate 1` verb (`playthrough-segments.sh:10`, `:365-367`, `:310-320` — `echo "savestate 1"`;
  `savestate 1` = `RtlSaveSnapshot` of the whole machine incl. interp-bridge residue,
  `playthrough-segments.sh:10`). States land as `<states-dir>/b<frame>.sav`
  (`playthrough-segments.sh:10-11`).
- **MEASURE**: K segments run concurrently; segment 1 boots cold, segment i>1 starts from
  `b<b_{i-1}>.sav` via `--load-state <abs>` (`playthrough-segments.sh:20-24`, `:323-325`).
  Each segment prints its own `interp-stats exit`; the harness sums them into one line
  (`playthrough-segments.sh:22-24`).
- **Inputs needed**: the `.input.txt` movie (absolute path, `playthrough-segments.sh:24-32`),
  the boundary `.sav` states (absolutely required unless `--measure-only` has them,
  `playthrough-segments.sh:56-61`; provenance sidecar `.build` guards reuse across builds,
  `playthrough-segments.sh:14-17`, `:25-31`, `:200-232`), the pinned binary, and `--offset`
  (FF3_INPUT_OFFSET, host boots ~212 frames after the TAS tool that produced the movie,
  `playthrough-segments.sh:57-59`; `tools/tas-run.sh:16`, `:26`). Zero SRAM per worker
  (`playthrough-segments.sh:73-75`).
- **No `bframe.sav` anywhere in the repo.** The only occurrence of the token `bframe` outside
  SDL's Haiku headers is `docs/research/64d-oracle-and-inputs.md:169`, which *names* the
  boundary-state corpus "the existing `bframe.sav`-equivalent corpus" as an analogy. The real
  file names are `b<frame>.sav` (`docs/status/2026-12-11-c9pk29-c3-dispatch-and-7e5744-
  epilogue.md:33`, `:124`). The `--load-state` parser is in the fork's host
  (`external/snesrecomp/runner/src/host_args.c:155`, `:167`).

### 3.2 Where the inputs come from

- The **movie** is the single public TAS (TASVideos `549M`), and there is deliberately no
  second one: `docs/STATUS.md:503-510` records the live negative survey (TASVideos sweep; the
  two sibling runs `2725M`/`3387M` are BizHawk/lsnes, `.bk2`/`.lsmv`, unreadeable by
  `tools/smv_to_input.py`, and target V1.0 not V1.1). The 72k movie
  (`build/tas/erokky_72k.input.txt`, `tools/tas-run.sh:20`, `:63`) is a prefix of the full
  movie.
- The **boundary states** are produced once per ROM/movie by the harvest phase and then reused
  (`playthrough-segments.sh:26-30`, "The payoff is REUSE"); the 885k boundary states live on
  the build hosts (the state directory, `playthrough-segments.sh` call sites in
  `tools/residual-gates/*-c9pk29job.sh:20` and the fleet scripts).

### 3.3 On a hack

The **mechanism is a movie + states for whatever ROM the segments boot** — the binary's ROM
comes from `playthrough-segments.sh:90` (`ROM="$REPO/vanilla/ff3_us_v1.1.sfc"`), again a
hardcoded constant, again a one-line swap. What breaks is inputs: there is no hack TAS, and a
vanilla SMV replayed on the hack desyncs at the first reinterpreted input
(`docs/research/64d` §(a)); the harvest would need a **hack** movie and hack boundary states.
The `.srl`/`.sav` format itself is ROM-agnostic (it stores full machine state, §1.3), so hack
harvest states are plausible — but would be produced from a hack movie that does not exist.

---

## 4. Exactness CI and the tests/ directory

### 4.1 The CI job

`.gitlab-ci.yml` is one gate: `gate:directives-drift` runs `tools/directives-check.sh
--no-capture` (`tools/directives-check.sh:10-14`; the job's `script` block, `.gitlab-
ci.yml:72-129`). It checks drift between the committed capture-derived directives
(`port/recomp/*.cfg`) and what a capture now discovers, plus capture-free structural checks on
the generated tree (`tools/directives-check.sh:67-73`). Exit-code contract: 0 pass, 1 fail
(lost overlay entry/blob/guard), 2 usage error, 3 warning (a committed exit fact the overlay
comments out) — `.gitlab-ci.yml:17-27`.

**The CI job never builds, never runs the emulator, and never has a ROM** (`.gitlab-ci.yml:52-
58`, `:83-90`); on a clean clone the checks with teeth "stay gates on a workstation"
(`.gitlab-ci.yml:44-47`). So exactness — co-sim, corpus, playthrough — is **not CI**; it is
the workstation/fleet gate described in §1-3. That separation is documented:
`docs/research/external-survey-2026-12/07-cosim-exactness-ci.md`, and `.gitlab-ci.yml:13-16`
notes what CI "was missing" historically.

### 4.2 The tests/ directory

There is no repo-level `tests/`; the tests live under `tools/tests/`:
`test_add_dispatches.py`, `test_author_names.py`, `test_dispatch_from_capture.py`,
`test_naming_provenance.py`, `test_phase4_identity.py`, `test_prove_exit_widths.py`,
`test_ram_routines_from_capture.py`. `docs/TOOLS.md:85` documents
`tools/tests/test_phase4_identity.py` ("Unit test for the headless-hash identity model (also
collectable by pytest)"; the same file appears twice, :83 and :85 — a doc inaccuracy). The
phase4 test's own gate line is `python3 -m pytest tools/tests -q`
(`tools/tests/test_phase4_identity.py:22-23`), exercises our own tools against the framework's
functions with **synthetic fixtures — "the real ROM is never opened"**
(`tools/tests/test_phase4_identity.py:15-19`), which is why the tool tests are ROM-agnostic.

What "a change is validated today" means: the acceptance chain of record is the **workstation
gate** — co-sim GATE PASS (`tools/cosim.sh:144` prints GATE PASS from `snes_cosim.py:...
:583`), corpus `of`/interpreted share (`tools/corpus-compare.py`), and the 885k playthrough
(`tools/residual-gates/*`, `build/fleet/*`). Every *claim* in `docs/STATUS.md` names which of
these it passed (e.g. `docs/STATUS.md:19`, `:20`). The hard-and-fast invalidator is `tools/
check-no-rom.sh` (fails if a ROM-like file is tracked: `*.sfc .smc .swc .fig .bs .st
rom.cfg`, `tools/check-no-rom.sh:5-8`).

---

## 5. Can the interpreter side run the HACK ROM, and is there a ROM-specific gate?

### 5.1 The machine itself is mapping-driven, not digest-driven

The SNES core (`external/snesrecomp/runner/src/snes/snes_other.c`) loads by **header
detection**, not digest: `snes_loadRom` reads the four possible copier-header positions
(`snes_other.c:51-66`), picks the best by score, derives `cartType` (LoROM/HiROM/SFX/SA1/SDD1/
DSP/Cx4, `snes_other.c:79-134`), refuses only "unsupported type" boards
(`snes_other.c:95-97`), rejects nothing on size beyond "too small" (<`0x8000`,
`snes_other.c:50`), and **expands to a power of two** — so a 4 MiB hack image loads fine
(`snes_other.c:146-151` power-of-two expansion, `:209-213` `cart_load` with `newLength`).
ROM addressing is via `cart_getRomPtr`/`cart_rom_at` which mirror by power-of-two mask
(`snes/cart.c:140-146`, `:183` HiROM case) — nothing checks identity or size against a pinned
value. **Both the recomp-side port and the interpreter reference therefore execute whatever
ROM they are handed.** Empirically the hack image is the same base title (same internal title,
map mode, reset vector; `docs/research/58-romhack-scope.md` §1), and the repo's own
`tools/rom_info.py` (`tools/rom_info.py:1-6`) verifies both images' checksums OK.

### 5.2 The ROM-specific gates are at *build/generation* time, not runtime

Gates that **will** reject a hack ROM unless handled:

1. **Generation digest gate.** `port/tools/regen.sh` verifies the ROM against
   `rom_identity.txt` (`tools/regen.sh:59-73`): it reads `expected_crc32`/`expected_sha256`
   from the identity file (`port/rom_identity.txt:20-21`) and runs
   `verify-rom` (`external/snesrecomp/tools/sdk_rom.py:64-93` — size range 32 KiB-16 MiB,
   `.sfc`/`.smc` only, digest compare). regenerating **from** the hack means passing a
   different identity (or `--no-verify`, `tools/regen.sh:78-86`).
2. **rom_identity.h → launcher/catalog.** The desktop host enforces the SHA-256 of the
   generated-from ROM via `expected_sha256_hex` (`port/src/main.c:50`, `:44-56`), decoded at
   `host_main.c:257-282`, catalogued by `HostBuildRomCatalog`/`HostRomRevisionSupported`
   (`host_main.c:3485-3516`, `:3615`), and refused by the launcher resolver
   (`runner/src/launcher.c:97`, `:123`, `:117-125`). **but**: a *positional* ROM is
   warning-and-continue, not refuse (`launcher.c:104-107`, `:134-137`; "Preserve the
   historical warning-and-continue behavior for explicit command-line overrides"). So a
   headless/CI run that passes the ROM positionally boots it with a warning; the GUI launcher
   would refuse it as "Wrong ROM".
3. **The committed `ram_routine`/`bank7e.cfg` capability.** The analyzer appends
   WRAM-routine blobs at an `$8000`-aligned offset and maps them with `synth_bank`; the
   `synth_bank >= $80` rejection `docs/research/61` and `tools/enhanced-verify.sh:44-45`
   record that the **4 MiB hack reaches `$80` at once** (a vanilla 3 MiB reaches `$60`), so
   hack generation requires stripping the vanilla `ram_routine` lines
   (`tools/enhanced-verify.sh:44-46` does exactly this with
   `sed -i -E 's/^(ram_routine )/#enh-stripped \1/' build/auth-enh/*.cfg`). This is a
   **known break** (§ table).
4. **A separate vanilla analyzer defect** — running the emitter on the vanilla config crashes
   (`docs/research/61`: "AssertionError: address $03:0000 is not in a HiROM ROM window") while
   both hack rungs emit fine; unrelated to the hack ROM but recorded there.

### 5.3 What a hack run needs to change, concretely

To run the *co-sim/corpus/playthrough* on the hack with the existing harness you would:
1. Point the driver constants at the hack ROM: `tools/cosim.sh:37`, `tools/tas-run.sh:25`,
   `playthrough-segments.sh:90` (and the other `ROM=` pins in §6's table).
2. Generate/compile the **hack program** (a tree whose `regen.sh` uses the hack identity, a
   hack authority `tools/hack_authority.py`, `tools/aot-trial.sh`/`enhanced-verify.sh` with
   the hack `ROM=vanilla/ffvi_snes_advance_v1.7.sfc`, stripping `ram_routine` lines,
   `tools/enhanced-verify.sh:34`, `:44-46`, `:54`, `:66`, `:102-130`).
3. Feed **hack inputs** (hack save corpus or hack movie + hack boundary states).

The `--ref lle` interpreter side needs no special handling — it is generated from the same
hack tree with `emit=false` (`tools/cosim.sh:75-76`), and the interpreter executes the hack
bytes (§5.1). The `--ref interp816` third side would also boot the hack ROM directly
(`ref_driver.c:421`, `:451-457`).

---

## 6. Works / breaks / unknown table

Each row: component · key evidence · verdict for the romhack · how to find out.

| # | Component | Evidence | Hack verdict | Find out by |
|---|---|---|---|---|
| 1 | `snes_cosim.py` coordinator (compare/drive) | `snes_cosim.py:1-11,29-30,37-47,408-422` | **works** — ROM-agnostic, ROM is per-side positional arg; segments via `--load-state` | `grep -n 'rom\|argv' external/snesrecomp/tools/snes_cosim.py` (no ROM references beyond env) |
| 2 | `tools/cosim.sh` driver | `tools/cosim.sh:37,112,114,116-118,119-130,135-144` | **breaks as-written (hardcoded `ff3_us_v1.1.sfc`)** — but a one-line swap; would then need the hack program + a hack mask verdict | edit line 37 → hack path; regenerate both sides from the hack tree; run and watch which mask ranges move |
| 3 | Save corpus `.srm` carrier / validator | `tools/save_corpus.py:14-19` | **unknown contents** (hack changes item/table layout), **carrier likely OK** (same HiROM battery mapping) | validate a known hack `.srm` through `save_corpus.py` checks; boot it on the hack build |
| 4 | `save-corpus-run.sh` runner + `tas-run.sh` | `tools/save-corpus-run.sh:4,87-91`; `tools/tas-run.sh:25,70` | **breaks as-written** (hardcoded source ROM in `tas-run.sh:25`); otherwise input-driven → works once ROM pin swapped | point line 25 at hack; feed a hack `.srm`/`.input.txt` |
| 5 | `tools/corpus-compare.py` gate | `tools/corpus-compare.py:22-27,32,38-46` | **works** — compares interpreted cycles per entry; `of` reported, not gated | run on a hack corpus base vs candidate |
| 6 | 885k playthrough segments (`playthrough-segments.sh`, `--load-state b<frame>.sav`, HARVEST/MEASURE) | `playthrough-segments.sh:3-6,10-11,20-24,26-30,310-325,57-61,90`; `host_args.c:155,167` | **breaks at inputs** (no hack movie to HARVEST; vanilla SMV desyncs, `docs/research/64d` §(a)); mechanism is ROM-agnostic once a hack movie+states exist | run `playthrough-segments.sh --dry-run` with hack `--movie`+`--rom`-swapped harness; no hack movie exists, so this stays blocked |
| 7 | The real boundary-state names | `docs/status/2026-12-11-.md:33,124`; `docs/research/64d:169` (`bframe` is only used as an analogy token there) | **works** — states are ROM-agnostic full-machine snapshots (§1.3) | `ls <state-dir>/b*.sav` (build hosts only); reuse on a hack needs a hack harvest |
| 8 | Exactness CI job `gate:directives-drift` | `.gitlab-ci.yml:12-14,44-47,72-129`; `tools/directives-check.sh:10-14` | **works / unaffected** — no ROM, no build, no emulator; checks committed cfg vs capture, which for the hack would simply compare the *hack* cfg set | run `bash tools/directives-check.sh --no-capture` on the hack cfg tree |
| 9 | `tools/tests/` unit tests | `tools/tests/test_phase4_identity.py:15-23,79-120`; `docs/TOOLS.md:85` | **works** — synthetic fixtures, real ROM never opened | `python3 -m pytest tools/tests -q` |
| 10 | Generation digest gate | `tools/regen.sh:59-73,78-86`; `port/rom_identity.txt:20-21`; `sdk_rom.py:64-93` | **breaks unless handled** — rejects the hack digest; `--no-verify` or a hack identity file required | `python3 tools/regen.sh --rom vanilla/ffvi_snes_advance_v1.7.sfc` (expect reject); then `--no-verify` or fork the identity |
| 11 | Runtime launcher ROM catalog/refusal | `port/src/main.c:44-56`; `host_main.c:3485-3516,3615`; `launcher.c:97,104-107,117-125,134-137` | **breaks in GUI, warning-and-continue by positional** — the single-binary product refuses a non-`expected_sha256` ROM in the launcher; headless positional passes with a warning | run the binary with the hack ROM positionally; observe the `[Launcher] Warning` line (`launcher.c:104-107`) |
| 12 | SNES interpreter / runner core | `snes_other.c:46-66,79-134,146-151,209-213`; `snes/cart.c:140-146,183` | **works** — header/mapping-driven, no digest/size gate beyond `<0x8000`; power-of-two expansion handles 4 MiB | `tools/enhanced-verify.sh:102-130` already boots the hack headless and prints hashes — run it |
| 13 | `ff3_headless` headless hash driver | `port/CMakeLists.txt:145-147,158-179`; `port/headless/ff3_headless.c:66-86`; `tools/enhanced-verify.sh:102-107` | **works** — takes `argv[1]` as the ROM, no digest gate; already used to boot the hack (`enhanced-verify.sh:103-107`) | `ff3_headless vanilla/ffvi_snes_advance_v1.7.sfc N E` and compare `hash f=` lines (tool is ROM-agnostic) |
| 14 | `ram_routine`/`bank7e.cfg` blob append | `docs/research/61`; `tools/enhanced-verify.sh:44-46` | **breaks** — 4 MiB hack reaches `synth_bank>=0x80`; must strip `ram_routine` lines before hack generation | rerun `enhanced-verify.sh`'s ingest step; see the strip comment at `tools/enhanced-verify.sh:44-45` |
| 15 | Co-sim RAM mask ranges `$15D0-$15FC`,`$0630-$0632`,`$F230-$F232` | `tools/cosim.sh:17-22,34-36` | **unknown** — deadness measured on vanilla; hack may touch/shift them | run the hack co-sim; watch which ranges report `mask-absorbed:` (`snes_cosim.py:252-263`) vs new un-masked splits |
| 16 | `snesref`/snes9x oracle | `tools/oracle.sh:15-24` (`SNESREF_*`, ROM positional `ff3_us_v1.1.sfc`); `tools/compare_frames.py` | **works as an oracle** — the same emulator runs the hack; **breaks as an input source** (vanilla movie desyncs, `docs/research/64d` §(a)) | `tools/oracle.sh build/replay/x replay/opening_walk.txt` with the ROM arg swapped; compare `compare_frames.py` on a hack boot |
| 17 | Tool-only analyzers (naming, rank, corpus, cause-split, prefilter, dump-diff, idcmp, frame-ladder, first_diff, clkread-diff, corpus-summary, directives-check) | `tools/{naming_audit,rank-interp-sites,corpus_prefilter,playthrough_cause_split,corpus-summary,corpus-compare,dump-diff,idcmp,frame-ladder,first_diff,clkread-diff}.py` headers | **works / unaffected** — they read captures, manifests, dumps, cfg, or two ROMs by path, never a pinned ROM constant (verified: none reference `ff3_us_v1.1.sfc`) | `grep -rn 'ff3_us_v1.1\|ROM=' tools/*.py` (only the shell drivers and `enhanced-verify.sh` carry a ROM pin) |

---

## 7. Exact commands to find out

These are the acceptance commands the table's "find out by" column names, given as a runnable
block. All are relative to the repo root.

```bash
# 13 — headless hash driver boots the hack and is deterministic (this already runs today;
#      tools/enhanced-verify.sh:102-130 is the same shape)
cmake -S port -B build/port-enh/build -DFF3_HEADLESS=ON -DFF3_HEADLESS_ONLY=ON -DSDL_UNIX_CONSOLE_BUILD=ON >/dev/null
cmake --build build/port-enh/build --target ff3_headless -jN
build/port-enh/build/ff3_headless vanilla/ffvi_snes_advance_v1.7.sfc 2000 600   # expect hash f= lines
build/port-enh/build/ff3_headless vanilla/ffvi_snes_advance_v1.7.sfc 2000 600   # rerun; hashes must match

# 10 — generation digest gate rejects the hack unless identity is handled
python3 tools/regen.sh --rom vanilla/ffvi_snes_advance_v1.7.sfc   # expect verify-rom reject
python3 tools/regen.sh --rom vanilla/ffvi_snes_advance_v1.7.sfc --no-verify   # expected to generate (then ram_routine breaks: see 14)

# 14 — ram_routine blob append rejects the 4 MiB hack (reproduces docs/research/61)
#      (strip `ram_routine ` lines first as tools/enhanced-verify.sh:44-46 does)

# 12+2+15 — hack co-sim: swap tools/cosim.sh:37 then run the stride-100 gate and read mask-absorbed lines
#      edit tools/cosim.sh:37 to ROM="$ROOT/vanilla/ffvi_snes_advance_v1.7.sfc"  (after generating the hack program tree)
#      tools/cosim.sh --max 100 --stride 100 --compare ram,ram # per mask ranges; watch mask-absorbed:

# 11 — launcher refusal on a non-pinned ROM
#      PortFinalFantasyIiiSNESRecomp --no-launcher --script <work>/empty.port.txt vanilla/ffvi_snes_advance_v1.7.sfc
#      (expect a [Launcher] Warning: continuing anyway with an unverified ROM line, launcher.c:104-107)

# 3+4 — hack save-corpus validity
python3 - <<'EOF'
import json
m = json.load(open('build/saves/corpus/manifest.json'))   # 55 entries, --expect 55 (tools/corpus-compare.py:32)
# validate a hack .srm against tools/save_corpus.py:15-19 (0xA00 slot, 1BE4 sig at $1FF8)
EOF
# then tools/save-corpus-run.sh <hack-exe-dir> build/out-hack   (with tools/tas-run.sh:25 pointed at the hack ROM)

# 8+9 — CI + unit tests (ROM-free, unaffected)
bash tools/directives-check.sh --no-capture
python3 -m pytest tools/tests -q

# 6 — segment mechanism (dry-run; a hack movie does not exist, so this is the shell of what a hack run needs)
#     <segment-harness>/playthrough-segments.sh --movie <hack.input.txt> --frames N --segments 8 --dry-run
```

---

## 8. One-paragraph bottom line

**The oracle is ROM-agnostic; the inputs are not.** The co-sim coordinator, the SNES
interpreter core, the headless hash driver and every tool-only analyzer take whatever ROM the
command line names and never digest-check it; the only hard ROM gates are the **generation-time
`verify-rom`** (`tools/regen.sh:59-73`) and the **launcher catalog** (`launcher.c`), both of
which a positional/`--no-verify` flow already escapes, and the **`ram_routine` blob append**,
which provably rejects the 4 MiB hack (`docs/research/61`; `tools/enhanced-verify.sh:44-46`
strips it). What genuinely breaks is **inputs**: every driver hardcodes
`vanilla/ff3_us_v1.1.sfc` (`tools/cosim.sh:37`, `tools/tas-run.sh:25`,
`playthrough-segments.sh:90`, `tools/replay.sh:12`, `tools/aot-trial.sh:39`, `tools/build-
ff6.sh:14`, `tools/port-build.sh:14`), and — more fundamentally — the save corpus encodes
vanilla item/table layout the hack changes, and the playthrough's single TAS movie desyncs on
the hack. The machine is ready; the data is not.
