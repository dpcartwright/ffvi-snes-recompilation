# 23 — How much is converted, and what "converted" has to mean for the WASM goal

Prompt: "where are we in percentage terms for having the entire codebase converted to C", clarified by the
the project to mean **converted so that we can recompile to WASM reliably** — the stated ultimate goal. This
document checks that against the plan/ADRs rather than against the headline number, then gives the
percentage on every defensible denominator, because they differ by an order of magnitude.

Measured 2026-12-05 against the committed tree. Inputs: `port/src/gen/program_manifest.json` (15:14
generation, the state that reproduces 2.2640%), `nm` on `build/port-ctrl/build/FinalFantasyIiiSNESRecomp`
(the clean committed-state host), and the 55 tier-2 captures in `build/cov-disp/finalfantasyiii/`.

## 1. What the docs actually commit to

- `README.md:5`: the product is native (SDL/OpenGL) **and WebAssembly/WebGL2**. `docs/decisions/0001`: the
  core language is C *because it is proven native↔wasm*; requirements are one build per target architecture
  (x86-64, ARM64, wasm32) producing **identical state and pixel hashes** (`0001:29-37`).
- `docs/plan/phases.md:11` (project decisions): frame budget **≤ 4 ms/frame native, ≤ 12 ms/frame wasm**; that
  budget is itself an exit gate, `3.x.c`.
- `phases.md:85-86`: **5.2** wasm build reusing a sibling hosting project's toolchain, gate = native↔wasm
  bit-identical state and pixel hashes over the replay corpus; **5.2b** multi-arch gate, x86-64 == ARM64 ==
  wasm32 on the same generated C.
- `phases.md:66-68`, Phase 3 overall exit: full-playthrough replay with **zero co-sim divergences, a snesref
  match at checkpoints, and zero 65816 instructions executed by the interpreter**. The interpreter may stay
  linked only as a fail-loud safety net.
- `docs/decisions/0002:43`: every gate — replay corpus, co-sim, zero-interpreter, native↔wasm — runs **per
  edition**.

**So the docs make WASM reliability a determinism-and-budget property, not a coverage property.** The
interpreter is C, so it compiles to WASM and runs there; nothing about wasm32 requires the AOT share to be
100%. Zero-interpretation is a separate product claim ("all game code runs as AOT-compiled native C") plus
the thing that buys the frame budget.

## 2. The WASM gate already passes — at segment scale, with interpretation live

`docs/status/2026-12-01-phase0-1.md:403-427`: `ff3_headless` (deterministic driver, same runner sources,
generated C and `game_rtl.c`, no window/audio/threads, `-ffp-contract=off` because clang FMA contraction
breaks bit identity) built through `tools/build-wasm.sh` in `emscripten/emsdk:4.0.6`:

- **6,600 TAS frames, 11 checkpoints, WRAM and framebuffer hashes identical between native x86-64 and
  WASM (Node 20)**; WASM ran at **about 125 fps** (8 ms/frame, inside the 12 ms budget).
- ARM64 (Debian aarch64 toolchain, run under user-mode `qemu-aarch64`) **also bit-identical**.
- **Phase 5.2b gate: PASS, x86-64 == ARM64 == wasm32.**

That run happened when the story corpus was ~2% interpreted, i.e. **the interpreter was in the WASM binary
and executing guest instructions**, and the hashes still matched bit-for-bit. The mechanism is proven.
What is *not* proven is scale and coverage: 6,600 frames is 0.75% of the 885,173-frame playthrough, and the
budget measurement is from 2026-12-01, before the current coverage state.

## 3. The percentages, per denominator

| Denominator | Converted | What it means |
|---|---:|---|
| **Runtime executed guest instructions** (story corpus) | **97.74%** | 2.2640% interpreted (cycle-weighted 2.2587%). This is the number the corpus gate prints. |
| **Discovered program, by node** | **82.1%** | 11,346 `aot_eligible` of 13,820 nodes; 2,474 `lle_only`. |
| **Discovered program, by instruction count** | **62.7%** | 1,273,393 of 2,030,740 discovered guest instructions. |
| **AOT-eligible nodes with C actually emitted** | **80.4%** | 9,126 of 11,346 by symbol match (incl. 723 bank-mirror names). |
| **WASM build + multi-arch bit-identity** | **gate PASS** | at 6,600-frame scale; not yet re-run over the full playthrough. |
| **Readable hand-written C (`hle_func`, Phase 6.1)** | **0%** | open-ended, and explicitly separate from correctness. |

Generated core today: 404 `bank*_part*_v2.c` files, **11,197,999 lines**, 8,403 emitted
`bank_<bank>_<addr>_<MxXx>` routine symbols, 6,873 roots, 31 banks with nodes.

**The two facts that matter most are the 62.7% and the 97.74%.** Most of the *discovered* program is never
compiled and that is fine: those routines are cold. The compiled/uncompiled split is weighted by execution,
and execution is 97.74% compiled. Phase 3's zero-interpretation gate is therefore about the last 2.26%, not
about the 37% of discovered instructions that `lle_only` marks.

**No percentage on ROM bytes is honest — but a bound is computable.** A 3 MB cartridge is mostly graphics,
music, script and text data, so "percent of the ROM converted" has no meaning; and the analyzer's summed
node extent is 9.65 MB because bank mirrors and `(M,X)` variants double-count the same physical bytes. What
*is* computable is how much physical cart space we have **attributed to code** — and the answer depends
entirely on using the framework's own mapping rather than a remembered one.

> **My first attempt at this number was wrong by ~2.3×, and the correction is the useful part.** I folded
> `$80-$BF → $00-$3F` and `$C0-$FF → $40-$7F` while keeping `$00-$3F` distinct from `$40-$7F`, giving
> 621,641 bytes / 19.76%. The authoritative mapping is in `external/snesrecomp/runner/src/snes/cart.c:182-187`:
>
> ```c
> case CART_HIROM: {
>   uint8_t canonical = bank & 0x7f;
>   if (adr < 0x8000 && canonical < 0x40) return NULL;
>   off = ((uint32_t)(canonical & 0x3f) << 16) | adr;
> ```
>
> `(canonical & 0x3F)` aliases `$00`/`$40`/`$80`/`$C0` to the **same** bytes, so my union counted every site
> present under two representations twice.

Recomputed with the cart's rule — extents split at 64 KB bank boundaries before folding, the non-ROM half
excluded per `cart.c:184`, WRAM banks `$7E`/`$7F` excluded (RAM, not cart: 525 bytes here, immaterial but
required for the denominator to mean anything), offsets wrapped to the ROM size: **96 contiguous ranges,
268,825 physical bytes = 8.55% of the 3 MB cart.** An independent projection by another agent, using a
*different and individually wrong* rule (a `low15` mask that merges two distinct 32 KB pages, on a 12-02
manifest), landed at 269,334 — within 0.2%. Two wrong rules agreeing that closely is luck, not
corroboration; the number to cite is 8.55% **with the `cart.c` rule named**.

Two limits, stated because it will be quoted: an extent union is an **upper bound on attributed code** (a
node's `min..max` can straddle data between code islands), and it is **not coverage of the code** — it
measures what we attributed, not what exists. How much code the cart holds that we have never
attributed at all remains **unmeasured**; `docs/research/29` evaluates an external tool whose ledger
discipline (every byte either justified or on an explicit unknown list, enforced by a publish gate) is the
right way to close that gap on our own manifest.

## 4. What the remaining 2.26% is actually made of — **corrected: my first containment rule was buggy**

> **Retraction.** The table I originally published here said mid-extent **48.2%**, uncovered **32.0%**,
> `lle_only` **19.2%**. Those numbers were computed with a broken lookup: for each interpreted address I
> took only the node with the **greatest `min_pc24 ≤ addr`** and asked whether it covered the site.
> Extents overlap, so a long node starting earlier — e.g. `C30003:M1X0`, extent `$C3:0003–$C3:A53C` — was
> never consulted, and everything it actually covers was counted as **uncovered**. That both understated
> mid-extent by ~20 points and invented a large "never discovered" class. I asserted the discrepancy was
> the *other* side's rule and a manifest difference; I checked by running both rules on the **same
> byte-identical manifest**, and it was mine.

Corrected containment — test **all** nodes whose extent spans the address, AOT winning over `lle_only` —
against `port/src/gen/program_manifest.json`, 306,702,480 interpreted instructions / 1,081,362,859
interpreted guest cycles, and now also against the full-playthrough capture:

| Cause | corpus insns | corpus cycles | playthrough insns | playthrough cycles |
|---|---:|---:|---:|---:|
| **MID-EXTENT of an `aot_eligible` node** — we have C covering this address and execution is not in it | **68.99%** | ~68.5% | **95.26%** | 95.21% |
| **UNCOVERED** — no node extent covers the address | 20.75% | ~21% | **2.41%** | 2.46% |
| **Inside an `lle_only` node** — blocked analysis | 9.31% | ~9% | 0.69% | 0.76% |
| At node entry (emitted or not) | 0.95% | ~0.9% | 1.63% | 1.69% |

Independent agreement: the frontier agent's tool, same manifest, gives corpus **68.49 / 20.75 / 9.88 /
0.88** and playthrough **95.13 / 2.41 / 0.76 / 1.69** — within half a point of my corrected run, which is
what agreement should look like. The `lle_only`/entry tie-break differs slightly between the two tools.

**The corrected reading is the opposite of the one I published.** It is not "roughly half the gap is not
an analysis failure"; at game scale it is **95% of interpreted work sitting inside code the analyzer
already deems compilable**. The "we never discovered it" class is **2.4%**, not 32% — and note what
`lle_only` becomes with correct containment: **0.00% of ROM sites**. Every interpreted ROM address that
falls inside a blocked node also falls inside an eligible one, so the blocked-analysis class is *entirely
work-RAM*. Two levers I framed as analysis problems are therefore not analysis problems at game scale.

What that leaves, in order of measured size on the game rather than on the corpus:

1. **`$C3:1380–$C3:13CF`** — 41 PCs, 18,770,907 instructions = **15.94%** of the playthrough's interpreted
   work. Mid-extent of `aot_eligible` node `C30003:M1X0`. Caveat before anyone schedules it: the same PCs
   also sit inside `C3000F:M1X1`, which is `lle_only` (`truncated_call_continuation`,
   `unproven_call_at_C31506_to_C319D1_m1x1`), so the blocker may be that pinned sibling rather than
   dispatch. The block is anonymous — `nm` has no symbol anywhere in `$C3:0000–$C3:2000`.
2. **Declared idle-poll replay** — the six poll entry PCs plus their paired loop instructions total
   35,892,925 corpus / 13,947,249 playthrough instructions: **11.70% of corpus and 11.84% of game**
   interpreted instructions. That share is essentially **scale-invariant**, unlike everything else in this
   table, which is the strongest argument yet that it is by design and not a bug to chase.
3. **Work-RAM code** — 28.35% of the corpus but **2.18%** of the game; see §7 and `docs/research/30`.

And the mechanism story I attached to the mid-extent class — "the host dropped to the interpreter at an
MMIO access and never resumed", from the 2026-12-01 heading — was refuted separately by
`docs/research/24`: resume is on by default, MMIO reads run compiled under `paced_mmio = "all"`, and the
top sites are deliberate poll replay. So the honest summary at game scale is: **we have the C for almost
all of the remaining interpreted work, and we do not enter it for reasons that are mostly not yet
understood.** That is a dispatch/resume question with a 95% target on it, which is a far better position
than the discovery grind I described an hour ago — and it is only visible because the containment bug was
fixed and the game was measured instead of the corpus.

### Levers closed by measurement today (so nobody re-opens them)

`$C3` exit facts (`docs/research/20`: 0 of 217 targets in the corpus cost set) · the width class
(`docs/research/18`: identical in both reproducible manifests) · the `exit_pass.check` guard
(`docs/research/22`: the 193 `unverified flag the callee may change` rejections split 0 total / 4 never /
27 genuinely-conditional / 162 unprovable, and the whole recoverable set is worth **348 interpreted
instructions, 0.0001%** — the guard is doing its job). None of these appear in the table above, which is
why the table is the useful artefact: it is the first measurement that sized the gap by cause.

## 5. Difficulty, testing, and what is left for the WASM goal specifically

For **reliable WASM**, in order:

1. Re-run the 5.2/5.2b gates **over the full playthrough**, not 6,600 frames, and re-measure the 12 ms/frame
   budget at current coverage. Cheap, already scripted, currently unmeasured at scale. **This is the actual
   WASM risk register**, and it is nearly independent of Phase 3's remaining 2.26%.
2. Module size for **two editions in one binary** (`phases.md:105`: roughly doubles generated code, build
   time and wasm download; fallback is loading Enhanced as a second module). 11.2M lines of generated C for
   Vanilla alone; the Enhanced delta is 241,517 changed + 217,464 new bytes.
3. Per-edition native↔wasm gates (ADR 0002:43) once Phase 4 exists.

For **Phase 3's zero-interpretation exit**, by class:

| Class | Share | Difficulty | Gate |
|---|---:|---|---|
| Mid-extent resume (`--aot-resume` correctness, MMIO tiering) | 48% | Medium: bug is localised in the fork, but it is upstream review + a behaviour change in the host's control flow | co-sim on the full playthrough + corpus must stay bit-clean |
| Undiscovered (no extent) | 32% | Medium, but methodical: dispatch tables, root discovery, boundary work per bank (plan `3.x.a`) | analyzer reports 0 unresolved dispatch for the bank, or listed exceptions with a reason |
| `lle_only` blocked analysis | 19% | Hard: needs the decoder to model live (M,X) — a 65816 decoder change (`docs/research/12`: 774 of 2,268 nodes carried `authority_conflict`/`structural_poison`) | co-sim clean + no corpus regression |
| Emission/entry gaps | 0.6% | Small, findable: 2,217 eligible nodes in banks `C0`–`C5`/`EE`/`C3` with no direct symbol (723 more are mirror-named, and `$00FFxx` vector-page nodes are not meant to have one) | symbol/manifest cross-check |
| Declared idle polls (waits) | ~12% of cycles, overlapping the classes above | Not a lever: `docs/research/21` §7 | — |

Gates available: 55-save corpus (~40 min at 16 workers), full-playthrough co-sim (~3 h at 2.49 s per
200-frame checkpoint, `--ref lle` only — `interp816` is unsound, `docs/research/16`), multi-arch bit-identity
(native + wasm + arm64 under qemu, ~13 min), `tools/replay.sh`, snesref oracle checkpoints, fork unit tests
(549). The plan's own estimate for Phase 3 is "months; the long pole", and the exit gate as written is
literally zero interpreted instructions over a full playthrough.

## 7. Correction the same evening: the mid-extent class is **not** a resume bug, and the real axis is ROM vs WRAM

`ResumeMidExtent` (`docs/research/24`) did the check §4 invited — take the top mid-extent sites, confirm the
emitted C covers the address, and find out why the interpreter runs it anyway. **My causal story was wrong.**

- Resume is **on by default** in the tested binary (`aot_resume_on()`, `interp_bridge.c:1425-1437`;
  `g_aot_resume_count = 286403`), so "resume is disabled" was never the situation.
- The 2026-12-01 heading *"paced emission tiers down at every hardware-register access"* does **not** describe
  this build: with `paced_mmio = "all"`, MMIO loads/stores run **compiled** through `cpu_read8_paced` /
  `cpu_write8_paced` → `is_hw_reg` (`cpu_state.c:271,799,848`) → `g_cpu_aot_hw_access_begin/end`
  (`interp_bridge.c:1649,1673`). The `cpu->S >= 0x1FFBu && cpu->S < 0x6005u` test at 1,753 sites is an
  **S-watermark** guard, not a register check.
- **Four of the five top sites are deliberate idle-poll replay**: `game_rtl.c:191-197` declares `0xC00566`
  and `0xC500A3` (and four more), and `interp_bridge.c:2889-2997` replays the lap in the interpreter until
  the polled value flips. The compiled body — `WaitVblank_M1X0`, `InitSound_ext_M1X0`, both present in the
  binary — is *intentionally* never entered.
- The fifth, `$7E769F`, is WRAM code and `cpu_aot_resume_fn` **refuses banks `$7E`/`$7F`** (`cpu_state.c:1429-1433`).
- Resume's total measured value historically is **0.75 points**, not 48% (`2026-12-01-phase0-1.md:703`).

So the mid-extent row is a mix of by-design poll replay, a bank-refusal rule, and a remainder that static
analysis cannot separate. My "one bug, half the gap" claim is withdrawn. The poll figure in §5 also needed
correcting — see `docs/research/21` §8: measured on the captures, the six declared poll sites are **5.95% of
interpreted instructions / 5.62% of interpreted cycles**, about half the 12.3% I first estimated.

### The cross-tab that should drive prioritisation instead

Two independent axes, measured with the **corrected** containment (see §4's retraction) on both trees:

| | corpus insns | corpus cycles | playthrough insns | playthrough cycles |
|---|---:|---:|---:|---:|
| ROM / mid-extent of an eligible node | **64.59%** | **65.16%** | **96.89%** | **96.93%** |
| ROM / uncovered | 7.06% | 7.39% | 0.93% | 1.00% |
| ROM / `lle_only` | **0.00%** | 0.00% | **0.00%** | 0.00% |
| **WRAM** / uncovered | 13.69% | 14.77% | 1.49% | 1.45% |
| **WRAM** / `lle_only` | 9.30% | 8.53% | 0.69% | 0.61% |
| **WRAM** / mid-extent of an eligible node | 5.35% | 4.14% | 0.01% | 0.01% |

The WRAM cells barely moved under the rule fix (13.72→13.69 etc.) because work-RAM sites are uncovered
under either rule; the error was concentrated in the ROM rows, where I had reported mid-extent 43.41% and
`lle_only` 9.94% instead of 64.59% and 0.00%. **`ROM / lle_only` being exactly zero is the substantive
finding:** every interpreted ROM address that lies inside a blocked node also lies inside an eligible one,
so the analysis-blocked class is entirely work-RAM, and the decoder live-(M,X) lever I have been calling a
coverage priority is 9.30% of the corpus and **0.69% of the game**.

**Location matters as much as cause.** WRAM-executed code (`$7E`/`$7F`) is **28.35% of interpreted
instructions and 27.44% of interpreted cycles across 2,036 distinct sites on the corpus** — but only
**2.18% on the playthrough** (§7 below and `docs/research/30`), so most of that share is a save-state
artifact rather than the game. The blocker is not what I first wrote: the `$7E`/`$7F` resume refusal
(`cpu_state.c:1429-1433`) is real but is not the gate; the emission path is, with 23 of the 32 committed
`ram_routine` directives producing no body at all (`docs/research/30`).

**Amendment, same evening, from `tools/rom-gap-ledger.py`: the `ROM / uncovered` row above is not ROM, and the WRAM share is understated.** The playthrough's `ROM/uncovered` 0.93% is **exactly two addresses** — `$00:1500` (883,365 insns) and `$00:1504` (207,129) — which `cart.c:184` reports as non-ROM (`adr < 0x8000 && (bank & 0x7F) < 0x40`) and which the framework then services from **work RAM** (`cart.c:263`, `:413`: `(adr & 0x1FFF)` indexed into `cart->ram`). They are bank-$00-mirror WRAM, and `$7E:1500`/`$7E:1504` **never appear in the capture** — the game reaches that RAM only through the mirror. Every WRAM figure in this section and in `docs/research/30` keys on banks `$7E`/`$7F` alone, so it classified this class as ROM and missed it. Corrected WRAM-executed share for the movie: **2.18% + 0.93% ≈ 3.11%** of interpreted instructions — a **43% understatement** of the class. The `docs/research/30` mechanism (entry gate, not emission) is unaffected; its size is not. Uncharacterised: 1,090,494 instructions across 885,173 frames is ~1.23 per frame, which looks like a per-frame RAM-resident stub or wait loop rather than a routine — open question, not a conclusion. **Classification rule going forward: WRAM is `adr < 0x2000` in banks `$00–$3F` *and* banks `$7E`/`$7F`; banks alone are never sufficient.**

**What would actually settle the mid-extent class:** the instrumented resume counters — push-vs-take counts under
`SNESRECOMP_AOT_RESUME_LOG=1` (`interp_bridge.c:1559`) over a corpus save. If pushes substantially exceed
takes, there is a real un-resumed tail worth attacking; if they roughly match, the mid-extent row is
entirely design (poll replay plus refusal) and the work is WRAM coverage and the `lle_only` classes.

### Correction to this section: the WRAM blocker is the emission path, not the resume refusal

I wrote above that WRAM is capped by `cpu_aot_resume_fn` refusing `$7E`/`$7F`. The refusal is real
(`cpu_state.c:1429-1433`, and its comment reads *"The generated resume table belongs only to the stock
program"* — no self-modifying-RAM reasoning), but `docs/research/30` measured the bucket and it is **not the
gate**: WRAM rows are present in `g_aot_resume_table` (72 of 286,403) and are refused only at runtime. The
actual breakdown of the 28.35%:

- **~55% — the emission path.** Of the 32 committed `ram_routine` directives, **only 9 produced a body**;
  23 are all-`NULL` dispatch rows with no guard, because the analyzer marked them `lle_only`
  (`unproven_callee_exit` 9, `truncated_call_continuation` 13, `has_lle_indirect` 5, plus
  `brk_at_*`/`structural_poison`). So "already compiled but not used" is ~20% of the bucket, not ~75%.
- **~15% — the capture cap.** `RAM_ROUTINE_MAX = 64` (`interp_bridge.c:4452`, overflow counter `:4505`).
  The playthrough capture saturates at exactly **64** entries with `ram_routines_overflow = 1029`; summed
  over the 55 corpus captures the overflow is **9,250** (5 files non-zero). Those entries were never
  captured, not lost.
- **~12% — the blob budget**, which is one blob per `$8000`-aligned synthetic bank (`analyze.rs:528-538`),
  32 slots used, 1,288 bytes. Its cost was overstated because the `--max` cap ranks by *hits*: those 32
  directives cover 99.8% of entry hits and **1.6% of cost**.
- **~20% — cause unidentified** (guard mismatch vs handback vs never-dispatched).

Shape of the bucket: 2,036 addresses with cost, but only **92 routine entries**, and the **top 10 entries
carry 92.7%** of WRAM instructions. Captures use only the `$7E` representation ($7F/$FE/$DE/$1E never
appear). The "unreachable by design" hypothesis is **false** — all 28 undiscovered entries have real
inbound edges, so ~85% is convertible.

A tooling hole this exposed and which matters beyond WRAM: `tools/directives-check.sh` compares the
`ram_routine` blobs by **count, never content** — so if the committed blob bytes go stale relative to the
RAM the game actually executes, no gate sees it. That is the same silent-drift class as the overlay loss,
in the one directive type where the payload is a byte image.
## 8. Reproduction

```
python3 tools/corpus-summary.py build/saverun/ctrl/summary.tsv          # 2.2640% / 2.2587% / 322,800,773
python3 - <<'PY'   # cause split (this document's table 4)
# manifest: port/src/gen/program_manifest.json  (nodes dict: disposition, reasons, min/max_pc24,
# instruction_count, key{pc24,m,x});  symbols: nm build/port-ctrl/build/FinalFantasyIiiSNESRecomp
# matching bank_%02X_%04X_M%dX%d ;  costs: build/cov-disp/finalfantasyiii/*.json costs[] rows
# with record_kind=="instruction" (fields target_pc24, entry_mx, emulation, interpreted_instructions,
# guest_cycles).  "emulation" is the 65816 native/emulation mode bit (cpu->emulation), NOT an AOT/LLE flag.
PY
```
Two caveats recorded so this is not re-litigated: the captures are the `disp` generation while the manifest
is the 15:14 reanchor, so the shares are approximate at the site level (pt3, in flight, is the
same-generation playthrough capture that will tighten this); and a site counted "mid-extent" is inside a node
whose *entry* it is not, which is the definition that matters for the resume argument.
