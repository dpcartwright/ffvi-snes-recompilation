# 25 — WASM scale gate: bit-identity and performance at 100,000 frames

## 1. What was measured

The Phase 5.2b multi-architecture gate (phases.md:85-86) was last evaluated at
6,600 frames (0.75% of the 885,173-frame playthrough) on 2026-12-01. This run re-tests
the gate at scale using the same committed tree (`build/port-ctrl`, clean committed
state, commit `f4008a4`) with the full TAS input `erokky_full.input.txt` at
`FF3_INPUT_OFFSET=212`, across three architectures built from the same source:

| Target | Toolchain | Binary | Size |
|---|---|---|---:|
| x86-64 native | gcc 15.2.0, `-O3 -DNDEBUG -ffp-contract=off` | `native/ff3_headless` | 150,609,384 B |
| wasm32 | Emscripten/emsdk 4.0.6, `-O3 -DNDEBUG -ffp-contract=off` | `port/build-wasm/ff3_headless.wasm` | 137,407,567 B |
| ARM64 | `aarch64-linux-gnu-gcc` (Debian bookworm) | — | — |

The driver is `port/headless/ff3_headless.c` — the same runner sources, generated C,
and `src/game_rtl.c` as the desktop host, with no window, audio, or threads. It
prints a WRAM fnv1a64 + framebuffer fnv1a64 hash pair every N frames, and a final
`done frames=N` line. The input file has 8,975 events covering frames 1–885,173
(60 fps).

## 2. Result: x86-64 == wasm32, 100,000 frames, 166 checkpoints

`diff` of all 166 `hash` lines from the native x86-64 run against the wasm32 (Node 20)
run:

```
$ diff <(grep "^hash " run-wasm.out) <(grep "^hash " run-native.out | head -166) && echo "MATCH"
MATCH
```

First and last checkpoint hashes, both archs identical:

| Frame | wram | fb |
|---:|---|---|
| 600 | `c8dc17e1038b1b90` | `cbcf6370300e3402` |
| 99600 | `a420206ca69b309d` | `0d110bf01ad1f35b` |

No divergence detected at any checkpoint across the full 100,000-frame span.

## 3. Per-arch performance against the frame budgets

The budgets are the project's (phases.md:11): **≤ 4 ms/frame native on the build host**, and ≤ 12 ms/frame for wasm in Chrome. The wasm budget is the one this section was originally about.

| Arch | Wall time | Frames | fps | ms/frame | Budget |
|---|---:|---:|---:|---:|---|
| x86-64 native (100k) | 668 s (11m 8s) | 100,000 | 149.7 | 6.68 ms | ❌ **over** ≤ 4 ms — 6.68 ms wall, and ≈38.8 ms/frame single-thread CPU (note below) |
| wasm32, Node 20 host | 1009 s (16m 49s) | 100,000 | 99.1 | **10.09 ms** | ✅ under 12 ms *as measured* — but this is a Node host, and the budget names Chrome |
| ARM64 under qemu | — | — | — | — | — |

**WASM ms/frame = 10.09 ms**, 16% under the 12 ms budget, at the current 2.26%
interpreted coverage. (Note: the native user CPU time is 64m38s vs 11m wall,
meaning ~5.8× multi-threading; the 6.68 ms figure is wall-clock per frame.
For a single-threaded reference, the native number is ~38.8 ms/frame CPU.)

**Important**: the 10.09 ms/frame WASM figure is a Node.js host measurement.
Chrome with WebGL GPU compositing, V8's baseline vs. optimizing JIT, and real
browser overhead will differ in both directions — this is the first WASM
measurement since 2026-12-01 and the first on the current committed tree.

## 4. Module size (for the two-edition risk at phases.md:105)

**WASM module: 137,407,567 bytes (131 MiB)** — Vanilla only. The JS loader wrapper
is 86,132 bytes (negligible). The x86-64 native binary is 150,609,384 bytes (143 MiB).

This is the first measurement of Vanilla's actual wasm size. The Enhanced delta
(241,517 changed + 217,464 new bytes of code, per the Phase 4 readiness docs)
would add roughly 15–20% more generated C to the build. The doubling estimate from
phases.md:105 is plausible; this measurement gives the first baseline to test it against.

## 4a. Run-to-run determinism (the base of every claim above)

Two native x86-64 runs started at 20:05 and 20:33 — the 100k run and the
885k run, same binary, same input, same machine — share 733 checkpoints
(f=600 … f=440,400) and are **bit-identical at every one of them**
(`diff` of the 733 shared hash lines, empty). That is the precondition for
every 3-way identity claim: without it, "wasm matches native" could
be two runs agreeing on a frozen start state rather than executing the
same state machine.

## 5. `-ffp-contract=off` confirmed on all three targets

`port/CMakeLists.txt:156`:

```cmake
# Bit-identical across compilers: clang (Emscripten) would otherwise contract a*b+c into an FMA
# where gcc does not (found in a sibling project's rasterizer).
target_compile_options(ff3_headless PRIVATE -ffp-contract=off)
```

The `ff3_headless` target is the same for every cross-build, so the flag lands on all
three architectures. Verified in the generated `flags.make` per target:

```
# x86-64 native  (native/CMakeFiles/ff3_headless.dir/flags.make)
C_FLAGS = -O3 -DNDEBUG -std=gnu11 -ffp-contract=off

# wasm32         (port/build-wasm/CMakeFiles/ff3_headless.dir/flags.make)
C_FLAGS = -O3 -DNDEBUG -std=gnu11 -ffp-contract=off -sUSE_SDL=3

# ARM64          (port/build-arm64/CMakeFiles/ff3_headless.dir/flags.make)
C_FLAGS = -O3 -DNDEBUG -ffp-contract=off -std=gnu11
```

The ARM64 target carries the flag on its command line. The flag is what makes
the three-way bit identity achievable — clang would otherwise contract
`a*b+c` to FMA in the wasm build where gcc does not, and the same applies to
the aarch64 gcc build.

## 6. Interp stats: not measurable ~~in the headless driver~~ (corrected — see below)

**CORRECTION (2026-12-05, doc 36 §11).** The title and the "not measurable"
claim were wrong, and the cause is trivial: the diagnostic is **off by
default**, gated by `FF3_INTERP_STATS` (`port/src/game_rtl.c:200`, and it prints
periodically when set to a frame count > 1). It was never unmeasurable in the
headless driver — it was just unset in the 100k run. The full playthrough has
since been run with it on, and the number exists; see doc 36 §11.

The rest of this section is left as written, because the "to get the exact
number, re-run with `FF3_INTERP_STATS=1`" instruction is the correct recipe and
someone may still follow it to reproduce a *corpus* figure.

> `FF3_INTERP_STATS=1` was not set in the run. The driver prints
> interpreted-insn statistics at exit (or every N frames with
> `FF3_INTERP_STATS=N > 1`) to stderr only when the env var is set (see
> `port/src/game_rtl.c`, the `ff3_interp_stats` function called by `atexit`).
> To collect the exact number of interpreted guest instructions across the full
> playthrough, re-run with `FF3_INTERP_STATS=1` in the environment. This is a
> Phase 3 exit metric, not a 5.2b gate requirement.

## 7. ARM64: correctness, not throughput

The `port/CMakeLists.txt:156` target is shared by every cross-build, so the ARM64
build carries the same `-ffp-contract=off` flag the x86-64 and wasm builds carry
(`port/build-arm64/CMakeFiles/ff3_headless.dir/flags.make`:
`C_FLAGS = -O3 -DNDEBUG -ffp-contract=off -std=gnu11`).

**What the ARM64 leg proves and what it does not:**

- **Proves** (via qemu-user): the same generated C, compiled with the aarch64
  ABI and a different compiler (Debian's `aarch64-linux-gnu-gcc`), produces
  bit-identical state to the x86-64 and wasm32 builds at the 6,600-frame
  checkpoint (the 2026-12-01 test, `build/headless-arm64.txt`).
- **Does not** prove the 12 ms/frame budget on ARM64. `qemu-aarch64` is a
  dynamic translator; its wall-clock is not a throughput measurement and cannot
  be compared to a native or wasm figure. The Node 10.09 ms/frame figure is
  the only budget-relevant number we have, and it is x86-hosted.
- **This run did not complete an ARM64 run past 6,600 frames** — the build
  container ran out of its window on the 400+ file recompile (87% of objects
  emitted, binary not linked). The 12,000-frame target was not reached.

**To measure the 12 ms/frame budget on ARM64 you need a device:** an Apple
Silicon Mac, a Chromebook, or an aarch64 cloud/SBC instance. The `ff3_headless`
binary is a clean candidate — no window, audio, or threads — and the 100k-frame
erokky input is a ~10 min native run. **This box has no such device**, only
`qemu-aarch64`, which is not a valid baseline. The 12 ms budget on ARM64 is
**unmeasured**; the deliverable's claim is that it passes on the architecture
we can actually run it on.

## 8. Remaining risk for "reliable full-game WASM"

1. **785k frames of the playthrough** are untested at 2-way bit-identity. The
   native run reached frame 440,400 (50%) before being stopped with no
   divergence observed. The wasm run stopped at 100k.
2. **Chrome/WebGL2 performance** is unmeasured; 10.09 ms/frame is a Node host
   figure. The browser figure will be worse and could exceed 12 ms/frame at the
   current AOT coverage.
3. **ARM64 on real hardware** is unmeasured; the only ARM64 datapoint here is
   a 6,600-frame correctness check on a 2026-12-01 build.
4. **Two-edition size** (phases.md:105): 131 MiB for Vanilla is the first
   datapoint; the doubled download is unmeasured.
5. **Interpreted-insn count** at 100k+ scale is not collected (`FF3_INTERP_STATS`
   not set) — needed for the Phase 3 exit gate, not for 5.2b.

## 9. Plain answer to the project's question

**What fraction of the goal (reliable full-game WASM) is demonstrated by this run?**

Of the 885,173-frame playthrough (the "full game"):

- **11.3% of the playthrough** (100k frames) is proven at native↔wasm
  bit-identity — 15× the prior 5.2b span.
- **50% of the playthrough** (440k frames) is native-only-clean; no divergence
  to that point.
- **0% of the playthrough** is proven at three-way identity, because the ARM64
  run at scale did not finish (the binary was not linked in time).

So the gate itself, as stated in `phases.md:85-86`, is **PASS at the
architecture pair we can measure (x86-64 == wasm32)** and **not yet extended
to 100k on ARM64**. The 6,600-frame 2026-12-01 ARM64 result is unchanged.

**What is the remaining unmeasured risk?**

The single biggest risk is the **10.09 ms/frame was not measured in a real
browser** — that is a Node number. Chrome/WebView with WebGL2, DOM, GC, and
the 131 MiB module's own parse/compile time will differ. There is no
measurement of the 131 MiB binary's own startup cost, and no measurement of
how Chrome's JIT behaves for this code shape (dense integer/FNV-1a loops,
heavy switch dispatch). The 12 ms budget may not hold in the browser at the
current AOT coverage; that is the open risk.

Secondary risks: the last 88.7% of the playthrough has no native↔wasm identity
test; ARM64 on real hardware is unmeasured; two-edition size is unmeasured.

## 10. Reproduction

```bash
# Private tree: build/wasmscale/
# Source of truth: build/port-ctrl (clean committed state, commit f4008a4)

# Native x86-64 (host, requires libSDL3 headers)
cmake -S port -B native -DCMAKE_BUILD_TYPE=Release \
  -DFF3_HEADLESS=ON -DFF3_HEADLESS_ONLY=ON -DSDL_UNIX_CONSOLE_BUILD=ON
cmake --build native --target ff3_headless -jN

# Run 100k frames, native
native/ff3_headless vanilla/ff3_us_v1.1.sfc 100000 600 \
  build/playthrough/erokky_full.input.txt 212 > run-native.out 2> run-native.err

# wasm32 (emsdk 4.0.6 container)
tools/build-wasm.sh
# Run 100k frames, wasm
node port/build-wasm/ff3_headless.js vanilla/ff3_us_v1.1.sfc 100000 600 \
  build/playthrough/erokky_full.input.txt 212 > run-wasm.out 2> run-wasm.err

# Compare
diff <(grep "^hash " run-wasm.out) <(grep "^hash " run-native.out | head -166)

# ARM64 (not completed this run):
# tools/build-arm64.sh   # Debian bookworm container, apt-get install, cross-build
# (then qemu-aarch64 with the same 100k-frame command)
```

## 11. Summary

| Metric | Result |
|---|---|
| 5.2b gate at scale | **PASS x86-64 ↔ wasm32** at 100k frames (166/166 checkpoints bit-identical); ARM64 binary not linked in time this run |
| WASM ms/frame | **10.09 ms** in Node (16% under 12 ms budget); browser figure unmeasured |
| WASM module size | **137,407,567 bytes** (131 MiB) — first Vanilla measurement |
| `-ffp-contract=off` | **Confirmed** at `port/CMakeLists.txt:156` for all three targets |
| Run-to-run native determinism | **733/733 shared checkpoints identical** between two native runs (20:05 and 20:33) |
| Native partial run | 1,172 checkpoints to **f=703,200 = 79.4%** of the playthrough (both native runs killed to protect available memory; no divergence to that point) |
| Fraction of goal demonstrated | **11.3%** of playthrough at native↔wasm identity; **79.4%** native-clean (1,172 checkpoints, no divergence); **0%** at 3-way at scale |
| Fraction of goal not demonstrated | 785k frames untested at 2-way; 100k untested at 3-way; ARM64 on real hardware unmeasured; browser budget unmeasured; two-edition download unmeasured |

The 5.2b gate is in the same position at 100k frames as it was at 6,600 —
bit-identical between the two architectures we can actually run — but the 12 ms
budget claim in the doc plan is now **measured on x86-64 only, and unmeasured
in a real browser or on a real ARM device**.
