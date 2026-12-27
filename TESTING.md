# Testing

The port is tested by **differential execution**: the same input is run by two
builds of the same game, and their state must agree. The reference is the same
port regenerated with every routine left to the framework's 65816 interpreter;
the build under test runs the compiled C. A compiled routine that disagrees with
the interpreter shows up at the first checkpoint where it matters.

Two further measurements keep the comparison honest. A long fixed input (the
TASVideos movie 549M, 885,173 frames) is replayed to count the guest cycles the
program spends and how many of them the interpreter still executes; the total
guest cycle count must not move when only the compiled coverage changes. And an
external reference emulator (snes9x, through the framework's `snesref` driver)
runs the same scripted inputs, so both builds can also be compared with an
emulator that shares no code with the port.

Everything below rebuilds from public inputs and your own cartridge. No gate
needs anything that is not in this repository, the pinned framework, the
reference emulator sources in `external.pins`, or the movie on TASVideos.

## 1. What the gates prove

| Gate | Input | Proves |
|---|---|---|
| **Unit tests** (`tools/tests`) | Synthetic fixtures, no ROM | The configuration tools (dispatch, entry/exit width and naming tools, the capture parsers) do what their headers say; one test runs `tools/check-no-rom.sh` |
| **Generation lock** (`tools/gen-lock.sh`, `tools/gen-lock-check.sh`) | The generated tree on disk | The program a gate runs is the generation recorded in `port/gen.lock` (manifest digest, file and byte counts, directive-file digests, framework revision) |
| **Directive structure** (`tools/directives-check.sh`) | Committed `port/recomp/*.cfg`, the generated tree | Committed directives and the generated tree agree: every WRAM guard row has exactly one body and its hash matches the committed snapshot, and committed exit facts are still live. With no snapshots committed (this tree) both sides of the WRAM check must be empty |
| **Co-simulation** (`tools/cosim.sh --ref lle`) | Power-on with zero save RAM; optionally a `replay/*.port.txt` script | The compiled build and the all-interpreted build hold the same game-visible state (WRAM, PPU, cartridge RAM) at every checkpoint, apart from a short list of masked WRAM ranges |
| **Playthrough measurement** (`tools/tas-run.sh`) | Movie 549M, 885,173 frames | Total guest cycles (`of`) are unchanged by a change to compiled coverage, and the interpreted instruction and cycle counts are what the change claims |
| **Three-way replay** (`tools/replay.sh`) | `replay/*.txt` scripts | WRAM agreement at each `dump` point between the compiled build, the all-interpreted build and snes9x |
| **Disassembly round trip** (`tools/build-ff6.sh`) | Your cartridge and the pinned everything8215/ff6 disassembly | The disassembly the configuration cites rebuilds your image byte for byte, so its addresses describe your cartridge |

A story-point save corpus (`tools/save_corpus.py`, `tools/save-corpus-run.sh`,
`tools/corpus-compare.py`) was also used in development to measure the
interpreted share across late-game scenes. It is built from save files posted
publicly by third parties; they are not redistributed here and no expected
values are published for it. Build your own corpus if you want that axis.

## 2. Reference emulator

There are two references. The **primary** one is the port itself, regenerated
with every routine interpreted: `tools/cosim.sh --ref lle` builds it in
`build/port-lle/` from the committed tree, forcing `emit = false` on every
symbol, and refuses to run if that build turns out to contain compiled code.

The **external** one is snes9x, built as a libretro core at commit
`1bcc369e89f08243e0a462882fb1f3e42e51de3a` (`external.pins`), with the
framework's debug-exports patch
(`external/snesrecomp/tools/snesref/patches/snes9x-snesref-debug-exports.patch`)
and the framework's `snesref` driver linked against a static, headless SDL
`release-2.32.8`. `tools/fetch-sources.sh` (without `--oracle-skip`) fetches,
patches and builds all three: `external/snes9x/libretro/snes9x_libretro.so` and
`build/snesref/snesref`. `tools/oracle.sh OUTDIR SCRIPT` runs it with every
output kept under `OUTDIR`. It is a test oracle only and is never linked into
the port.

Note that the movie in §3 was recorded on Snes9x 1.43, not on this snes9x
commit; the port's boot reaches the first input 212 frames after snes9x's does,
which is why every replay of the movie on the port uses an input offset of 212.

## 3. Inputs

| Input | Source | File | SHA-256 |
|---|---|---|---|
| Movie | [TASVideos publication 549M](https://tasvideos.org/549M) by erokky (Snes9x 1.43, from power-on, 885,172 frames) | `erokky-ffvi.smv` (inside the publication's download, `549M.zip`) | `58f4b0612e9ac93cccaa2d1a4146528799798762ca8af27d9351fa82f10b872b` |
| Scripted inputs | this repository | `replay/{boot_newgame,opening_mash,opening_walk,route}.txt` (snes9x) and `*.port.txt` (port: offset 212, unpaced) | (tracked) |

The movie's SHA-256 was computed from the TASVideos download on 2026-12-26 (the
zip itself was `e2e22d9e5c246749e2bfd451e5a45e3451876838bbd590da91b463c734294f97`);
the development tree keeps only the converted input files, not the movie.
Download it and extract `erokky-ffvi.smv` anywhere outside the repository.

**Input format.** The port reads one event per line, `start:duration:mask`, with
1-based frames and the mask in the framework's bit order (B=0x001 Y=0x002
Select=0x004 Start=0x008 Up=0x010 Down=0x020 Left=0x040 Right=0x080 A=0x100
X=0x200 L=0x400 R=0x800), through `FF3_INPUT_FILE` and `FF3_INPUT_OFFSET`. The
`replay/` scripts use the shared `wait`/`press`/`dump` grammar of `snesref` and
the host's `--script`. You can write your own of either kind; a script you
write is a gate for your own changes.

## 4. Converting inputs

```sh
mkdir -p build/playthrough build/tas
python3 tools/smv_to_input.py convert /path/to/erokky-ffvi.smv build/playthrough/erokky_full.input.txt
#   885173 frames, 8975 input events
#   sha256 2fbea7b993fad2e5ba8b153d7dc55706bacd2b2da0194ddf98f3984b7d5bc6fe
python3 tools/smv_to_input.py convert /path/to/erokky-ffvi.smv build/tas/erokky_72k.input.txt --max-frames 72000
#   sha256 ce4e6a66b7a97be470c1f1577eae525ac10b908c9975d45c997e163c306ba028
```

Both outputs were reproduced byte for byte against the development tree's
copies on 2026-12-26 by running these commands on the downloaded movie. The
script parses the movie with `struct` only. There is no re-timing step: the
port plays the movie as recorded, shifted by the 212-frame boot offset that
`tools/tas-run.sh` applies (`FF3_INPUT_OFFSET=212`).

## 5. Running the gates

After BUILDING.md §2-4 (and the reference emulator from §2 above for the
three-way replay):

| Gate | Command | Passing output |
|---|---|---|
| Unit tests | `python3 -m pytest tools/tests -q` | all passed |
| Generation lock | `tools/gen-lock-check.sh` | exit 0, every recorded field matches |
| Directive structure | `tools/directives-check.sh` | exit 0 (3 = an exit fact awaiting adjudication, advisory; 1 = drift or corruption) |
| Co-sim, stride 100 | `tools/cosim.sh --ref lle --stride 100 --max 60` | `… in 60 checkpoints … — GATE PASS` |
| Co-sim, New Game | `tools/cosim.sh --ref lle --max 6370 --script replay/boot_newgame.port.txt` | `… in 6370 checkpoints … — GATE PASS` |
| Playthrough | `FF3_TAS_TIMEOUT=86400 TAS_INPUT=build/playthrough/erokky_full.input.txt tools/tas-run.sh port/build build/tas-full 885173` | `interp-stats exit f=885173 insns=… cycles=… of …` |
| Three-way replay | `tools/replay.sh boot_newgame` (and the other three scripts) | one line per dump point with `AOT~oracle` (and `AOT~LLE`, `LLE~oracle` when an all-interpreted desktop build exists at `build/port-lle/build/`) WRAM agreement percentages |
| Disassembly round trip | `tools/build-ff6.sh` | `PASS: … is byte-identical to ff3_us_v1.1.sfc` |

`tools/cosim.sh` builds both sides itself the first time and rebuilds the
reference whenever the tracked `port/` tree or the framework pin changes. It
checks `port/gen.lock` before it starts (`GEN_LOCK_SKIP=1` overrides, loudly).
`--port-base P` runs several co-sims side by side. A pass prints `no divergence`
or `no UNMASKED PERSISTENT divergence`, then the transients (divergences that
reconverge within the grace window) and the masked checkpoints it absorbed: a
pass is not a claim of full RAM equality. The masked ranges and the reason each
is waived are in the header of `tools/cosim.sh`.

`tools/tas-run.sh` runs from zero save RAM, refuses a movie it cannot open, and
writes `fclk.txt` (per-frame master clocks) and the host logs into the output
directory. Its default timeout is two hours of wall clock, too short for the
whole movie, hence `FF3_TAS_TIMEOUT`.

Cost: the development notes record a whole-playthrough co-simulation at about
six hours of machine time, which is why the co-sim gates above are windows.
Times for this configuration are not recorded. Each generated tree is about
300 MB (309,947,934 bytes recorded in the development configuration) and the
co-sim gate adds a second generated tree and two more builds; build sizes are not
recorded. Scratch and outputs go under `build/` (ignored).

## 6. Expected results

These are the development tree's records, at framework `663c00ef` (the commit the
published branch in `external.pins` mirrors) or at its parent `563e870b` where
noted, **with the 121 captured WRAM routine snapshots that this tree does not
carry**. A build of this tree runs those routines in the interpreter, so its
interpreted counts will be higher. The development ladder records the same `of`
for every program from 2026-12-10 to the published state, through large changes
in compiled coverage, so the same `of` is expected here; that is not measured.

| Gate | Configuration | Frames / checkpoints | Recorded result |
|---|---|---|---|
| Playthrough, 549M, offset 212 | development, `663c00ef` | 885,173 frames | `of` 40,302,065,620; interpreted 43 instructions / 152 cycles; x86-64 = arm64 |
| Co-sim, stride 100 | development, `563e870b` | 60 checkpoints | GATE PASS; 1 transient; 8 masked |
| Co-sim, New Game | development, `563e870b` | 6,370 checkpoints | GATE PASS; 8 transients; 5,164 masked |
| Generated program | development, `663c00ef` | | manifest digest `473c59f46ba6ee23835ec775c601f501b97f43e0e13f20510b10cab0872c9123`; 94 files, 309,947,934 bytes |
| Playthrough, co-sims, program | **this tree** (snapshots removed) | as above | **not recorded** |
| Three-way replay, unit tests, round trip | this tree | | not recorded as a published table; run them and compare against your own baseline |

Two caveats about the playthrough row. It was measured with a segmented harness
(the movie cut into 8 segments resumed from saved states, run in parallel) that
is not part of this repository; `tools/tas-run.sh` replays the movie in one
process, and no single-process figure for 885,173 frames is recorded. And it is
a measurement workload, not a claim that the movie completes the game on the
port.

A rehearsal from a clean clone of this repository is the release gate, and it
has not been run yet. Until its results are recorded here, treat any mismatch
as a possible documentation error and report it.

## 7. When a gate fails

| Tool | Use |
|---|---|
| `tools/cosim_dump.py` | Step both co-sim sides to the reported checkpoint and byte-diff their WRAM, with each side's CPU state |
| `tools/dump-diff.py`, `tools/frame-ladder.py` | Compare two runs' state dumps; find the first frame on a ladder where two builds' WRAM/VRAM/CGRAM/OAM differ |
| `tools/idcmp.py` | Compare two headless-hash runs checkpoint by checkpoint |
| `tools/clkread-diff.py` | First difference in the clock-dependent register-read trace (`SNESRECOMP_CLKREAD_TRACE`) between the compiled and interpreted builds |
| `tools/why_lle.py ADDR` | Why an address is still interpreted: committed state, generated manifest, analyzer reason, with file:line citations |
| `tools/rank-interp-sites.py` | Rank interpreted sites by cost from tier-2 capture files (`SNESRECOMP_TIER2_CAPTURE=1`) and separate the promotable ones |
| `tools/first_diff.py` | Differing byte ranges between two images, labelled with the disassembly's segments (for the round trip) |
| Runtime levers | `SNESRECOMP_ENTRY_LANDING=0` and `SNESRECOMP_HANDBACK_CONTINUE=0` turn off the two most recent runtime changes in the pinned framework; `SNESRECOMP_FORCE_LLE` keeps chosen code interpreted |

A worked example, from the comments in `tools/cosim.sh`: a co-sim once reported
19 divergences that each reconverged one to three checkpoints later. That
signature is a mismatched pair, not a codegen fault: the reference had been
built two days earlier, and seven commits under `port/`, including hardware-model
changes, had landed since. The script now fingerprints the tracked `port/` tree
and the framework pin and rebuilds the reference whenever they change, and
prints both sides' generation digests so a verdict can be attributed to a
generation.
