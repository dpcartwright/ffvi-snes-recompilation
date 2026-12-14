# 36 — Wasm identity extended to the whole movie, and what each test proves

## 0. Status and how to read this

**Sections 1–6 and 8–12 are complete and final.** Sections 3 and 7 report the
comparison; their extent is stated explicitly because the wasm run finishes
after the native one, and the fill-in command is given.

This document extends `docs/research/25-wasm-scale-gate.md` from 100,000 frames
to the whole 885,173-frame movie. It also corrects two things in that document:
its §1 "native reference" label (this document's §2 explains why the native
binary is not a reference) and its §6 "interp stats: not measurable" (doc 25
now carries a correction pointing at §11 here). Doc 25 is owned by another
agent, so the correction is one annotated block, not a rewrite.

Three headline claims, each with its population and build named:

| Claim | Number |
|---|---|
| wasm32 ↔ x86-64 bit-identity | over the compared checkpoints; extent and method in §7 |
| Native↔native determinism | 733/733 shared checkpoints, 439,800 frames |
| Interpreted share over the whole movie | **1.0781% of movie CPU cycles**, binary `5320d35e5f6e7b02`, manifest `0cd0ed91002bde67` — **ADR 0001 gate criterion unmet** |

The third is the finding. The first two are what make it trustworthy.

## 1. Provenance control

**Verdict: the comparison is valid — same ROM, same movie, same offset, same
checkpoint interval, same frame grid, and no stitching anywhere.** The
interesting part, §2, is what those terms *do not* include.

### 1.1 Run identity

Both drivers' stderr carries the same two lines:

```
ff3-edition: vanilla
ff3-input: 8975 events from erokky_full.input.txt (offset 212)
```

| Item | Evidence | Value |
|---|---|---|
| ROM | `sha256` prefix, same argument to both | `10eccc5d2fab8134` |
| Movie | same absolute path; `sha256` prefix `2fbea7b993fad2e5` | 8,975 events, frames 1–885,173 |
| `FF3_INPUT_OFFSET` | banner `offset 212` | 212 |
| Edition | `ff3-edition: vanilla` | vanilla |
| Checkpoint interval | 3rd argument to both | 600 frames |
| Grid | first record in every file | `f=600`, then 1200, … |
| Grid verified | gap/repeat scan per file | contiguous, no duplicates |

Alignment is exact, not merely "offset-shaped": `RtlRunFrame(0)` advances the
guest from frame 0 and `f` counts 1, 2, 3 …, so `f=600` is the same guest
instant in either process. The offset shifts the *input* timeline against the
guest frame counter; it does not shift the checkpoint frames. The 166-checkpoint
byte-identical agreement at 100k, and the 733-checkpoint native↔native result
in §8.1, both confirm alignment at the first and every later checkpoint rather
than assuming it.

### 1.2 Which artifact holds the long set

Disputed at the start, so settled from the bytes:

| File | Valid records | `done frames=` | Last complete frame |
|---|---:|---:|---:|
| `run-wasm.out` | 166 | `done frames=100000` | 99,600 |
| `run-native.out` | 733 | — | 439,800 |
| `run-native-full.out` | **1,475** | `done frames=885173` | **885,000** |

`run-native.out` is the 100k gate run (banner 19:12:09; `run-native.sh`'s
`frames` defaults to 100000); its 734th record is truncated mid-write at
`hash f=440400 wr`. `run-native-full.sh` is the one that launches
`frames 885173`, and `run-native-full.out` is the long comparison set — it
subsequently **completed** the whole movie, so the truncation story from the
middle of this run is over with.

### 1.3 Record validation

A record counts only if it matches the **positive** pattern

```
^hash f=<frames> wram=<16 hex> fb=<16 hex>$
```

`grep -v 'wr$'` (the initial suggestion) is a negative heuristic: it keeps any
malformed line that does not happen to end in `wr`, which is exactly the failure
mode this exercise must not be fooled by. Under the positive pattern,
`run-native.out` yields 733 with 1 rejected (`hash f=440400 wr`), and
`run-wasm.out` yields 166 with 0 rejected. `tools/idcmp.py` implements only this
pattern.

### 1.4 Identity model: each file is one process

No stitched or resumed run appears in this evidence: `done frames=N` prints only
when the driver reaches its frame limit in one pass, so a file with that line is
a single pass, and every file's grid is contiguous with no duplicate frames. The
one place where stitching *is* legitimate — the `interp-stats` capture of doc
23 — is not used here.

### 1.5 Why the earlier native runs are truncated

Both end mid-line, and the truncation is deliberate, not a crash and not a
divergence: they were stopped when available memory fell to a low level
under another agent's load, under the project memory gate. §4.1 shows the real
cost is 70 MiB, so the kills were not this process's doing.

## 2. What the provenance control found: the reference is not a reference

The control's job was to catch a false pass. It did not — but it found something
that matters more for how the claim is worded.

`build/wasmscale/native/ff3_headless` **links the generated AOT code**: 24,573
symbol-table rows mention `bank_*`, of which 15,910 are distinct
`bank_<bank>_<addr>` routine symbols, and its `.text` is 119.5 MiB.
`port/CMakeLists.txt:129-144` builds the target with
`SNESRECOMP_HAS_GENERATED_CODE=1` and `snesrecomp_target_generated_code(...)`;
the all-LLE model is a different build configuration, not this one
(`build/port-lle/build-cosim/` is the 27 MB binary with 20 `bank_*` symbols).

So both sides of the native↔wasm comparison are **backends over the same
generated program**. Correct wording, in doc 25 §1 and anywhere else: "native
backend", not "native reference". What that proves is §6.

## 3. The comparison

| | |
|---|---|
| Native | `run-native-full.out` — **complete**: 1,475 valid records, `done frames=885173`, exit 0 |
| Wasm | `run-wasm-885k.out`, same 1,475 checkpoint frames |
| Compared | `min(native, wasm)` — both counts stated in §7 |
| First mismatch | the last matching checkpoint is also named, because that is the only part of a divergence report that is usable |

The 703,200-frame step is preserved as `run-wasm-703k.out` and `run-wasm.out`
(100k); each is a step, not a rival, and the doc reports each at its own extent.

## 4. Memory cost of a full-length run

### 4.1 Native — the live kernel read, confirmed by the run's own exit stats

`/usr/bin/time -v` prints only at exit, so the two killed runs lost their stats
permanently. The kernel keeps the high-water mark while the process lives, so
the live run's was read from `/proc/536096/status` at f=835,200 and again at
f=885,000 — and the run then completed, which re-confirmed it:

| Field | Live kernel read | At exit (the run's own `time -v`) |
|---|---:|---:|
| `VmPeak` | 174,464 kB | — |
| `VmHWM` / max RSS | 71,400 kB | **71,400 kB** |
| `VmRSS` | 65,148 kB | — |
| `RssAnon` | 20,480 kB | — |
| `RssFile` | 44,668 kB | — |
| `VmSwap` | 0 kB | 0 (`Swaps: 0`) |

The live read and the exit stat agree exactly, so the sampling method is sound.
Two things follow:

1. **A full-length native run costs 70 MiB peak RSS**, of which 65 MiB is
   file-backed (mapped pages of the 150 MB binary) and ~20 MiB anonymous. The
   high-water mark never moved across the last 50,000 frames.
2. **The 20:05 and 20:33 kills were not this process's footprint.** 70 MiB is
   ~0.1% of the system-memory figure the gate protects; the kills were total
   system pressure at the time (other agents' builds plus the co-sim pair).

### 4.2 Wasm

`VmHWM` 654,036 kB (639 MiB), `VmSwap` 0 kB, flat from f=43,200 through f=208,200
and beyond — a steady-state footprint, not growth. That is the Node host's
floor for the browser build, before Chrome's own overhead. It is the number a
browser tab has to hold, and it sits next to a ~17 MiB compressed download.

The guest's own ceiling is far smaller: the module's memory is 1 page at
instantiation with a **578-page (36 MiB) maximum** (`ALLOW_MEMORY_GROWTH` plus
an explicit cap). So the 639 MiB is node's baseline plus a wasm heap the guest
can never grow into — the 36 MiB is the *guest's* address space, the 639 MiB is
the *process's* footprint. Watch the 639 MiB, not the 36 MiB.

### 4.3 Native throughput

The completed run's own `time -v`: 1:44:28 wall for 885,173 frames = **7.07
ms/frame**, 99% CPU, 6,206.64 s user. Doc 25's 6.68 ms/frame at 100k frames
holds as the short-run figure; the long run is slower per frame because the
second half of the movie is denser, not more interpreted.

## 5. Module size versus compiled coverage

### 5.1 Measured, section by section

| Module | Size | `CODE` | `DATA` |
|---|---:|---:|---:|
| wasmscale Vanilla (`port/build-wasm`) | 137,407,567 B | 132,330,024 B | 5,041,888 B |
| 89 MB sibling (`segcosim/ab`, `port-pin1`) | 89,394,500 B | 88,914,100 B | 445,344 B |

Same `ff3_headless` target, same flags (`-O3 -DNDEBUG`, `-ffp-contract=off` at
`port/CMakeLists.txt:156`), byte-identical `link.txt`; the `js` wrapper differs
by 7 bytes. The `CODE` section — the compiled guest — accounts for **43.4 MB of
the 48.0 MB difference** (90%); `DATA` for 4.6 MB; the rest is the function-index
count, the `ELEM` table and a 7-byte `TYPE` difference.

### 5.2 Answer: yes, and the growth is code-dominated

**Module size grows with compiled coverage, and the growth is almost entirely
`CODE` bytes.** The correlation that matters is between emitted code bytes and
module size — not between manifest node counts and module size, which runs
backwards.

| Tree | `aot_eligible` | `lle_only` | nodes | Generated C | `CODE` |
|---|---:|---:|---:|---:|---:|
| wasmscale (`emit = all`, `ctrl2`) | 11,346 | 2,474 | 13,820 | 596,664,014 B | 132.3 MB |
| `segcosim/ab` | 12,013 | 2,268 | 14,281 | 621,816,800 B | 88.9 MB |

The **smaller** module has the **higher** node count and the higher source-byte
count, so the manifest node count is not a predictor of module size at all, and
using it as one gives the wrong sign. (`build/segcosim/ab` is a
different-generation tree carrying the 2026-12-05 `$43`/`$C3` regression — the
~556 missing `aot_eligible` nodes live in `$43`/`$C3`, which is where the
118 KB `CODE` difference sits, and it also shows in the source bytes. So both
candidate metrics move together in the wrong direction for a naive story.)

**Planning note for `docs/plan/phases.md:105`:** plan a second edition's cost
against its *emitted code bytes*, not against the whole module, and do not use
manifest node counts as the proxy. Vanilla's code section is 132.3 MB of a
131 MiB module (96.5%) and its data section is 5 MB.

### 5.3 Code per emitted routine

15,910 distinct `bank_<bank>_<addr>` routine symbols compile to 132,330,024 B of
wasm `CODE` = **8,317 B per routine**; the same 15,910 routines (the identical
set natively) compile to 119.5 MiB of `.text` = 7,557 B. The **1.10× backend
ratio** comes with the same 401 generated units and the same 226 part-named
source files on both sides — identical work, different emission. A
`code_bytes` term in any coverage model is therefore backend-specific, never an
absolute.

The committed `build/authority-cfg-aot/*.cfg` carries 2,439 `func` symbol
entries — the named-alias set, not the routine count — so `func` lines and
module size do not move together and must not be used as the same unit.

## 6. What each test proves, and what none of them prove

| Risk | Test that covers it | Status |
|---|---|---|
| Toolchain boundary differs (FP contraction, i64/shift/div semantics, endianness, struct layout, `long` width) | headless native ↔ wasm over the same generated sources | **covered** — §7 |
| Multi-architecture identity (x86-64 ↔ ARM64 ↔ wasm32), phase 5.2b | one run per architecture on the same movie, compared pairwise | **in progress** — no three-way tool exists (`tools/idcmp.py` compares two files at a time). The only ARM64 capture on disk (`build/headless-arm64.txt`, 11 records to f=6,600) is from a *different input*, and that is now proved rather than inferred: its stderr records `ff3-input: 465 events from erokky_72k.input.txt` where the native and wasm legs replay `erokky_full.input.txt` with 8,976 events, both at offset 212 on the 2026-12-01 tree. The two therefore share only the input-free opening — the capture and `run-native-full.out` agree at f=600 and differ from f=1200 on — so a checkpoint comparison against it reports a false mismatch, and f=600 alone a false match. That capture also holds the repo's only ARM64 timing, `arm64 total wall 757.03 s` for its 6,600 frames, a qemu figure that must never be quoted as native. A correct ARM64 leg is building and will run on an ARM build host (`ffvi-arm64/leg3.sh`, `rom.sfc <frames> 600 <abs input.txt> 212` at 6,600 / 100,000 / 885,173 frames, `erokky_full` staged there); a detached collector pulls the outputs to `build/arm64` and writes the pairwise `idcmp.py` result against `run-native-full.out` and `run-wasm-885k.out` there |
| Same sources, same compiler, same result (run-to-run determinism) | two independent native processes, 439,800 frames shared | **covered**, 733/733 — §8.1 |
| Generated AOT code is faithful to the game | lockstep co-sim vs the all-LLE reference (20 `bank_*` symbols, 27 MB binary) | **not covered here** — separate gate |
| 12 ms/frame in the actual product | browser + WebGL2 measurement | **not measured** — 10.09 ms is a Node host number |
| Module fits the download budget with two editions | — | Vanilla measured; Enhanced emission unmeasured |

Two backends of one generated program compile to near-identical code — the
native `.text` (119.5 MiB) versus the wasm `CODE` (132.3 MiB) is a 1.10× ratio
for the same 15,910 routines. The wasm side is larger per routine simply
because it is wasm. That ratio is a property of the backend, not of the
coverage model.

## 7. Result 1 — wasm↔native backend identity

The identity comparison, at whatever extent both sides reach:

**Native 885,173 frames ↔ wasm 885,173 frames, 1,475 checkpoints, module md5
`731bbf184ac99f28`** (the module used by every wasm run in this document —
`run-wasm.out`, `run-wasm-703k.out`, `run-wasm-885k.out`; its bytes have not
changed since 19:22:47). **Note on where that module lives:** it is *not* the module in the repo's
`port/build-wasm/` today — that directory holds a later sibling (the `segcosim/ab` build), so the
gated module is only reachable through `build/wasmscale/`, where these runs live; a reader who
rebuilds into `port/build-wasm/` will not obtain the md5 above.

Fill in with:

```bash
python3 tools/idcmp.py build/wasmscale/run-wasm-885k.out \
                        build/wasmscale/run-native-full.out
```

The report prints both record counts, the compared extent, and the first
mismatching frame — **and if there is one, the checkpoint immediately before
it**, because the last matching frame is the only part of a divergence report
that is usable. Record both: `last_match=f=…, first_diff=f=…`.

**Completed and re-verified 2026-12-06: 1,475 of 1,475 checkpoints compared, 0 mismatches, through the last checkpoint f=885,000** — the whole movie. Both files report 1,475 valid records on a contiguous 600-frame grid, `compared=1475`, `mismatched=0`. The handover reading was 964 of 1,475 through f=578,400; the chained run finished, so §8.2's "over 1,475 checkpoints" is now true of §7 as well rather than ahead of it.

## 8. Result 2 — native↔native determinism

### 8.1 The measurement

Two independent native processes, started at different times, produce identical
hash records for all 439,800 shared frames:

```bash
diff <(grep -E '^hash f=[0-9]+ wram=[0-9a-f]{16} fb=[0-9a-f]{16}$' \
        build/wasmscale/run-native.out) \
     <(grep -E '^hash f=[0-9]+ wram=[0-9a-f]{16} fb=[0-9a-f]{16}$' \
        build/wasmscale/run-native-full.out | head -733)
# (empty)
```

733 checkpoints, 0 differences. The 166-checkpoint result at 100k frames
re-verified against the *complete* native file: 166/166 identical.

### 8.2 Why it is the precondition

Without it, "wasm matches native over 1,475 checkpoints" could be luck of a
shared start state or a shared fixed-input artifact. Two native processes that
agree with each other across 439,800 frames, and a wasm process that agrees
with one of them across the compared extent, is the argument that the agreement
is a property of the code path rather than of the run.

## 9. Reproduction

```bash
# the positive-pattern record test and the extent/first-mismatch report
python3 tools/idcmp.py build/wasmscale/run-wasm-885k.out \
                        build/wasmscale/run-native-full.out

# 166-checkpoint claim, re-verified against the complete native file
python3 tools/idcmp.py build/wasmscale/run-wasm.out \
                        build/wasmscale/run-native-full.out

# section sizes of a module
docker run --rm -v $PWD/build/wasmscale/port/build-wasm:/w:ro emscripten/emsdk:4.0.6 \
  /emsdk/upstream/bin/llvm-objdump -h /w/ff3_headless.wasm

# routine symbol counts of a binary
objdump -t build/wasmscale/native/ff3_headless | grep ' bank_' | awk '{print $NF}' \
  | sed 's/\.part\..*//;s/\.[0-9]*$//' | sort -u | wc -l
```

## 10. Staged next steps

```bash
# Full-movie wasm run — already started and chained behind the 703,200-frame
# run so the claim comes from one process and one module with no mid-flight
# kill. Launcher: wasm885k.sh (an external scratch script), identical in shape to run-wasm.sh /
# run-wasm-703k.sh:
/usr/bin/time -v node build/wasmscale/port/build-wasm/ff3_headless.js \
  vanilla/ff3_us_v1.1.sfc 885173 600 \
  build/playthrough/erokky_full.input.txt 212 \
  > build/wasmscale/run-wasm-885k.out 2> build/wasmscale/run-wasm-885k.err
```

One guest process at a time; the priority co-sim keeps available memory above its threshold and
a second native run would only ever start after the wasm run finishes.

## 11. The interpreted share over the whole movie: 1.0781%

**Headline, with population and build named.** Of the 40,299,683,195 CPU cycles
in the full 885,173-frame movie, **1.0781% are still executed by the
interpreter** — 434,475,866 cycles and 117,764,640 instructions. ADR 0001
(cited in the code comment at `game_rtl.c:55-58`) requires that share to be
**zero** over the corpus. The gate criterion is **unmet**, and 1.0781% is not
a rounding away from zero.

```
interp-stats exit f=885173 insns=117764640 cycles=434475866 of 40299683195 (1.0781% interpreted)
```

### 11.1 The population rule, because this number got crossed with others

The coverage figures published earlier in this phase — 2.0511%, 2.2640%, the
55-save corpus baseline — are the **corpus** number: 55 short saves. The 1.0781%
is the **whole-movie** number. They are not in conflict and neither is wrong;
they are different populations. The movie's number being *lower* than the
corpus's is the shape that says the corpus under-covers the compiled paths
rather than that the compiled paths are slow. **Never quote an interpreted
share without naming the population**; this document's number is the movie's.

### 11.2 Two runs, two counters, and the 669-instruction difference

Two full-playthrough `interp-stats` lines exist:

| Source | insns | cycles | of total | % |
|---|---:|---:|---:|---:|
| `build/wasmscale/native/ff3_headless` (this doc) | 117,764,640 | 434,475,866 | 40,299,683,195 | 1.0781 |
| `build/port-ctrl/build/last_run_report.json`, same values in `pt3/stderr.log` | 117,765,309 | 434,478,171 | 40,299,681,072 | 1.0781 |

Δinsns = 669, Δcycles = 2,305, Δtotal = 2,123 (0.000005% of the total). Both
round to the same percentage, so the ADR 0001 verdict — **unmet** — does not
depend on which harness produced it.

The two numbers come from two different executables: a headless hash driver
and a desktop host. The honest statement is in §11.3; what this document does
**not** claim is build nondeterminism, because different programs with
different counters and different cycle totals do not establish that one
program builds differently on a second run.

### 11.3 Build identity, and the mechanism of the difference

Two percentages are comparable **only** if they name the build. House rule:
`<share> of <population>, binary <md5>, manifest <md5>` — or it is not a
repeatable claim.

| Run | binary | md5 | manifest |
|---|---|---|---|
| This doc's headline | `build/wasmscale/native/ff3_headless` | `5320d35e5f6e7b02` | `0cd0ed91002bde67` |
| `pt3` / `last_run_report.json` | `build/port-ctrl/build/FinalFantasyIiiSNESRecomp` | `ebb9322d036fdd7f` | `0cd0ed91002bde67` |

**The two figures come from different executables.** The first is the headless
hash driver (`port/CMakeLists.txt:136`); the second is the desktop host build
with SDL/OpenGL/audio/window translation units linked in. The generation input
was identical — both trees' `program_manifest.json` hash to `0cd0ed91002bde67`,
tag `ctrl2`, `emit = all`, written 14:54:25 — so the **generation** step was
reproducible across 14:54 and 18:56, which is a positive result on its own.

**The mechanism of the difference, checked against the source by a peer agent
rather than inferred here:**

- **The numerator is identical.** `interp816_insns` and `interp816_cycles`
  increment only at `interp816.c:360-361`, and both binaries compile the same
  `interp816.c` object with the same flags. It is one definition, one
  translation unit, in both builds.
- **The denominator is the harness.** The `of …` figure is `g_cpu.cycles`,
  which includes `cpu_add_aot_master_cycles` (`cpu_state.c:784`) — called only
  by the AOT path — and the desktop binary links further translation units
  (SDL, OpenGL, audio, window) that the headless driver does not. The static
  layout shifts, and with it the AOT master-cycle bookkeeping on cold-start
  frames.
- **No loop-count difference.** The desktop host's only "turbo"
  (`g_audio_fast_forward`, `common_rtl.c:2681-2729`) affects audio buffer
  priming, not the CPU loop; the headless driver calls `RtlRunFrame(0)`
  exactly once per iteration (`ff3_headless.c:71-73`). The guest's frame count
  is 1:1 in both, which is *why* the 1,172 shared checkpoint hashes match.

So the correct label is **harness-dependent, numerator identical, denominator
differs by code layout / link closure** — not "different counter definition"
and not "different loop count".

The obvious guess this document also does not make: that the headless driver's
small `RssFile` during its run means it "isn't touching its generated code".
Both binaries contain the same 226 generated translation units, and both
`.text` sections are ~119 MiB (`0x72b7be2` headless vs `0x72ee8e2` desktop,
0.2% apart), so the two are running the same compiled guest and the earlier
`RssFile` observation explains nothing about the counter difference.

### 11.4 The like-for-like test, which this document does not run

The table above **cannot** answer "does this target build reproducibly?",
because it compares two different programs. The experiment that can, sketched
and not run:

```bash
cmake -S port -B rb1 -DCMAKE_BUILD_TYPE=Release -DFF3_HEADLESS=ON -DFF3_HEADLESS_ONLY=ON
cmake --build rb1 --target ff3_headless -jN
cp rb1/ff3_headless rb1.exe
cmake -S port -B rb2 -DCMAKE_BUILD_TYPE=Release -DFF3_HEADLESS=ON -DFF3_HEADLESS_ONLY=ON
cmake --build rb2 --target ff3_headless -jN
md5sum rb1.exe rb2.exe   # equal => reproducible for this target
```

## 12. Open questions

| Gap | State |
|---|---|
| `interp-stats` in the **wasm** build | not measurable: the counter lives in `port/src/game_rtl.c:59-66`, so only the native build prints it. The native figure is not a wasm measurement — a wasm run with the env var set prints nothing |
| 703,200-frame identity | `run-wasm-703k.out` (392 checkpoints through f=235,200 at handover) is chained into the full run; its 79% claim is filled from the file |
| Build reproducibility of the headless target | **not run** — the correct experiment is sketched in §11.4; the table in §11.3 cannot answer it because it compares two different executables |
| Two-edition module size | Vanilla measured; Enhanced never emitted |
| ARM64 on real hardware | `qemu-aarch64` is not a throughput reference |
| Browser / WebGL2 budget | unmeasured; the 10.09 ms figure is a Node host number |
| Chrome memory overhead | not included in the 639 MiB figure |
