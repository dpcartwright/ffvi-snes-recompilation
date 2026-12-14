# 55. Closing the interpreted residual: the decomposition, the levers, and the gates

Status: working strategy, 2026-12-08. Companion to `docs/research/54-external-prior-art-and-corrections.md`
(which cites this file's §4) and to `docs/status/2026-12-08-interpreted-residual-census-and-fixes.md`
(the point-in-time checkpoint). Numbers here are either **measured** (with their axis) or explicitly
labelled **predicted**.

## 1. The target

Interpreted cycles as a share of all cycles. Two axes, never one:

| build | 55-save corpus | 885,173-frame playthrough |
|---|---|---|
| ship `2a980e5b` | 45.3262 % | 29.5984 % |
| emit=all, live (`3bd5417`) | 18.3195 % | **3.2527 %** = 1,310,897,913 / 40,302,065,620, `insns = 350,268,133` |

The playthrough number is the headline; the corpus number is the gate. They differ ~5.6× because
the corpus is many short windows that each pay startup cost the continuous run does not — so a
change must be judged on both, and neither alone is a verdict.

## 2. The residual decomposed (measured)

From a live tier-2 census over the whole playthrough in eight segments, each reproducing its
published `interp-stats` exactly (`dropped=0 overflow=0`, pooled `insns` = the harness's own):

| class | addresses | share of the residual |
|---|---|---|
| inside **no manifest node at all** | 8,826 | **35.15 %** |
| inside an `aot_eligible` body, still interpreted | 3,787 | **34.30 %** |
| inside a non-aot node only | 4,167 | remainder |

The first class groups into **419 contiguous runs** (gap ≤ 8 bytes); the top 10 run heads are
**26.7 %** of the residual and the top 50 are **34.4 %**. By bank: C1 49.6 %, C3 26.4 %, C0 15.4 %,
C2 7.0 %, `$7E` 0.73 %, `$00` 0.62 %.

## 3. Why a hotspot is still interpreted: five mechanisms, all citable

1. **Region-paced hand-back.** Only 70 instructions reach `emit_function.py:2551-2554`. The cost is
   in `interp_bridge.c:3615-3624`: the resume record advances only when the hand-back falls through
   2–4 bytes in the same bank, so a handed-back **branch** parks it and the tail plus everything it
   calls runs interpreted.
2. **Jump arrivals are never bounced** (`interp_bridge.c:3779-3786`). A direct `JMP` from
   interpreted code into a compiled entry stays interpreted and leaves no discovery record.
3. **Missing entry width.** A `call_gap` is recorded when the live `(m,x)` has no variant
   (`interp_bridge.c:4063`); `symbols.toml` may omit `entry_x` and `cfg_loader.py:922` then defaults
   to `(1,1)`. The capture reports **574 distinct (site, target) groups / 3,338,904 hits**, of which
   **112 groups / 549,494 hits are frame-verified** as exactly this defect.
4. **Declared idle-poll replay** (`game_rtl.c:201-207`) — deliberate; keep.
5. **`lle_only` nodes** — `brk_at_*` desyncs and `unproven_callee_exit`; need an `exit_mx` fact.

## 4. Is the residual irreducible? No — and the earlier wording was wrong

Earlier write-ups called the residual "largely irreducible … deliberate mechanism … at its practical
floor". That is true only **relative to the current mechanism**. `docs/research/54` records public
siblings doing what we called impossible: exact bit-identical wait-loop fast-forward
(Thorhax/ChaotixRecompiled, lockstep-verified) and RAM-resident code compiled from images with a
per-byte write-watch (mstan/nesrecomp, reporting **100.0 %** of ROM CPU cycles recompiled). The
honest claim is: the residual is an **engineering backlog**, bounded below by mechanism 4's
measured ceiling (a **0.118 pt** improvement available from the entire declared-poll lap set), not
by design.

## 5. The levers, ranked by evidence

| # | lever | evidence | value |
|---|---|---|---|
| 1 | **Authorised dispatch tables** at `$C3:A95A` (9 `aot_eligible` handlers) and `$C1:27B2` (DrawSprites), plus a root at `$C127B9` | manifest `static_dispatch` demands; capture `goto_gap` 101,278 hits | **predicted −0.61 pts** (−0.3314 from the first, −0.2815 from the second) |
| 2 | **Entry-width family** — 112 frame-verified groups | `tools/callgap_from_capture.py` report | predicted ≥ −0.5 pts for the whole family; the four already-`aot_eligible` targets are landed |
| 3 | **Gap roots** — 419 runs, top 10 = 26.7 % of the residual | census → `seed_runs.py` | predicted ≤ −0.87 pts; **root alone insufficient** (see §6) |
| 4 | **Jump-arrival bounce** (mechanism 2) | `interp_bridge.c:3779-3786`; the `C30640/48` island (0.21 pts) is the worked example | structural; unlocks the class-2 half |
| 5 | **`lle_only` reason fixes** — the 75 remaining verified targets plus the class-2 remainder | `tools/why_lle.py <pc24>` prints the reason and the suggested line | unknown, enumerated |
| 6 | **WRAM image route** | `docs/research/30`; nesrecomp precedent | ≤ 0.73 % of cycles — not worth it alone; shares blockers with lever 2 |
| — | **MMIO / stack-watermark guard** | measured: per-block guard `if (cpu->S >= 0x1FFBu && cpu->S < 0x6005u)` (`bankc0_part00_v2.c:307`) **can never fire** — native-mode stack wraps inside `$0000–$FFFF` with `cpu->S = 0x01FF`, so the window is always false for FF3's frame; the emulation-mode prologue gate never applies because FF3 never enters emulation mode | **closed**: causal share ≈ 0, not "<1 %". Every top site attributed to it is elsewhere-accounted (no-`S`-test blocks, `unmodeled region-paced instruction`, WRAM-mirror resume refusal, the declared-poll RTS). The address-overlap upper bounds (5.0 %/10.9 % of instructions on two trees) are over-counts, not causal |
| — | idle-poll fast-forward | measured ceiling | **unmeasured** (the metric is blind to the replay — see `docs/research/54` §5); do not spend the budget here until the one diagnostic line is added |

## 6. The method, and its one hard lesson

`census → classify against the manifest → derive a listing → regen → gate → deploy`.

The hard lesson, learned twice today: **a root must be placed where code is *entered*, not where
instructions are counted.** The largest island (`$C12894..$C1297B`, 9.70 % of the residual) is
reachable only through an unauthorised dispatch at `$C1:27B2`; a root placed mid-island
(`sub_C12894`) compiled to `lle_only` and recovered nothing. The census supplies the seed *list*;
the entry graph supplies the seed *addresses*.

## 7. Gates, and what each can and cannot see

Every change passes, in order:

1. **885 k K=8 measurement.** Accept only if the `of=` total is **40,302,065,620** (the segment
   ladder changes the total — `--segments 1107` gave 39,164,910,928 on identical input). Gate on the
   **binary sha**, not the `program manifest` line: that line is read from `gen.lock` and
   `program_manifest.json`, not the binary, so a stale build can print the new manifest.
2. **55-save corpus** at a worker count no higher than the previous run's (fewer silently drops saves).
3. **Co-sim against the all-LLE reference** for bit-exactness.
4. Deployment, with **no `[deploy]` anywhere in a commit message** unless the deploy is intended, and
   the publish job run *before* any `[deploy]` commit (the deploy job downloads the newest package).

Invariants: no ROM bytes to a cloud model lane; one build at a time; exact PIDs only for kills
 memory-available ≥ 20 GB (the rule: 30 GB).

## 8. What would falsify this

- If the entry-width family's verified groups change nothing when added, mechanism 3 is a
  measurement artefact, not a defect — and the class-2 half of the residual would then need the
  mechanism-2 bounce alone.
- If the dispatch tables' added lines cause any co-sim divergence, the `ptrtail` fallback assumption
  is wrong and every such line must be withdrawn.
- If the 885 k `of=` total moves away from 40,302,065,620, the ladder is not comparable and the
  measurement must be rerun rather than interpreted.

## 9. What the two axes actually are (reconciled)

Both axes measure the same quantity — `interp-stats` divides interpreted cycles by `g_cpu.cycles`,
the unit both tiers charge (`debug_server.c:6616-6621`) — so the ~5.6× gap between them is **pure
workload, not instrumentation**:

| run | frames | interpreted / total cycles | share |
|---|---|---|---|
| corpus, emit=all | 55 × 20 k | 9,283,849,251 / 50,677,523,584 | 18.319461 % |
| corpus, ship | same | 24,138,519,071 / 53,255,054,471 | 45.326250 % |
| playthrough, emit=all | 885,173 | 1,310,897,913 / 40,302,065,620 | 3.2527 % |
| playthrough, ship | 885,173 | 7,834,001,956 / 38,887,290,370 | 20.1454 % |

The corpus is **not** uniform (emit=all: mean 18.02 %, median 10.84 %, max 72.44 %) and it is
**tail-driven**: its first-10 k window is a near-constant 14.10 % ± 0.16 across saves and programs,
while the 10 k–20 k tail averages 21.92 % — the corpus restarts the cold decay 55 times, so it
samples cold + mid-game, whereas the playthrough mostly measures compiled late-game.

**Gate re-basing adopted:** the playthrough axis is the player-facing headline; the corpus stays the
cheap unit-deterministic gate but should be compared as a **per-save vector** (a >1 pt move on any row
is a cleaner signal than the aggregate), plus a cold-window invariant (W0 ≈ 14.10 ± 0.16 pp/save). The
playthrough must never be a gate: the K=1107 ladder drifts 40.30 G vs 39.16 G on identical inputs
(0.0025 %/hop), which would swallow a 1 pt signal.

## 10. The operating loop, with measured stage costs

Every stage was timed this session on the emit=all program (`e620e9b6`):

| stage | cost | notes |
|---|---|---|
| regen | ~4 min | 131 MB of generated C, 94 files |
| build | 203 s (x86-64 host A), 243 s (host B), 2,810 s (arm64 host, constrained) | one at a time; memory-available ≥ 30 GB |
| 885 k measure, K=8 | 355 s (host B), 376 s (x86-64 host A), 825 s (arm64 host) | all reproducing `insns=350268133 … of 40302065620` |
| 55-save corpus | 795 s control / 378–641 s ship | the spread is the concurrency tax |
| co-sim, 2,400 checkpoints | 308–313 s | cost is **per checkpoint**, not per frame |
| full gate script | **307 s** | reproduce + corpus + a 276-file identity sweep |

So a candidate has a verdict in **~15 minutes**: regen (4) → build (4) → the 20 k tier-2 window
(1 min at 346 f/s, which answers "did the mechanism change?" far sooner than the full ladder) →
sharded corpus (6–8) → the 885 k ladder (6–14) → a sharded co-sim over<notes>.

Sharding is proven, not hoped for: the co-sim pairs already run in parallel via `--port-base`, and
`snes_cosim.py` carries `--a-load-state/--b-load-state` with a ruler-equality assertion, so a long
run can be split without changing what it asserts. The corpus shards per save.

## 11. The authority-overlay ceiling, measured

The trial path (`tools/aot-trial.sh`) generates from `build/authority-cfg-aot`, which carries three
fact classes the shipping recipe does not: 85,880 `authority_insn`, 3,153 `exit_mx_variant` and 155
`indirect_dispatch` (the ship tree has 0, 4 and 16). Assembling this repository's `symbols.toml`
(2,470 emit-true, every root) against that overlay and regenerating with `--cfg-roots`:

| | ship recipe | + authority overlay |
|---|---|---|
| roots | 2,509 | **7,019** |
| exact variants | 4,086 | **13,779** |
| edges | 8,417 | **226,337** |
| AOT-eligible | 3,259 | **10,920** |
| LLE-only | 1,146 | 2,859 |

So the analysis ceiling is ~3.3× the shipping configuration. Generation then **asserts** —
`address $03:0000 is not in a HiROM ROM window`: the `authority_insn` facts carry addresses in banks
that map below `$8000`, which are not ROM. Neither `symbols.toml` contains a non-ROM root, so the bad
address is analysis-derived, not seeded.

Two consequences. (a) The overlay is a research input, not a drop-in generation input; the
`authority_insn` class needs curation before anything built on it can ship. (b) **10,920 AOT-eligible
routines is not a shippable number**: the web target carries 16 % of wasm-size headroom, and 3.3× the
compiled coverage would blow it. Any parity win has to be taken selectively — the 3,153 exit-width
facts, which discharge the frame-mismatch class — not wholesale.

**Stripping `authority_insn` does not fix it.** With those 85,880 lines removed and `exit_mx_variant`
(3,153), `indirect_dispatch` (155) and `exit_mx_at` (51) kept, the analysis grows *again* (11,238
AOT-eligible, 13,879 variants) and generation still asserts on `$03:0000`.

**The assertion is an emitter bug, not a property of these cfgs.** Traced to
`recompiler/v2/emit_function.py:2582` → `recompiler/snes65816.py:153`; the Rust `rom.rs:151` check is
that function's twin, not the raising site. The analyzer itself is clean: run per overlay and scanned
for the exact class the assert names (`bank < 0x40 && addr < 0x8000`) across nodes, exit-mode facts and
roots, five overlays (`c-ind` 1077, `full` 13879, `nind` 11601, `nmxv` 13671, `nmxat` 13690) report
**zero**. No `bank03.cfg` exists, no `indirect_dispatch` target lies below `$C00000`, and no
`exit_mx_*` line names a `$00–$3F` bank. In HiROM `$03` aliases `$00`, and `emit_function.py:2582`
computes `rom_offset(bank, (_insn.addr + len - 1) & 0xFFFF)`, so a low-16 of `$0000` under an alias
bank produces exactly the address the assert rejects — i.e. the emitter is handed an alias bank rather
than the manifest's `$C0`-family key. Localising the call path that supplies it needs a `rom_offset`
frame trace under the exact `regen.sh` environment (a replay without `--project-root` does not
reproduce the assert, which is itself unexplained), and that is the one measurement left.

Consequence unchanged: the overlay is a research input; the shipping recipe does not depend on it.


## 12. Which call-gap classes are fixable, and how

`tools/callgap_from_capture.py` separates them by the observed fallback reason, and the separation
matters more than the size ordering:

| class | test in the tool | size | fixable by |
|---|---|---|---|
| `direct-call-needs-func` | reasons == `{missing_exact_variant}` | 112 groups / **549,494 hits** | supplying the exact-variant fact |
| `frame-mismatch-unsafe` | the target's body does not end in the frame the site expects | 3 top groups / 742,000 hits | nothing local — the mismatch is real |
| `evidence-missing` | mixed or absent fallback reasons | — | more capture |

The class with the largest hits is therefore the **wrong** one to attack: `frame-mismatch-unsafe`
groups are genuine mismatch, and their raw size is what makes them look attractive. The lever is the
class one rank below — 549,494 hits whose pushed frame and expected frame already agree, and whose
only defect is a missing exact-variant fact. The ship tree carries almost no such facts (`$C1`: 0,
`$C2`: 4, `$C3`: 0), the authority overlay has none for `$C3` where these groups live, and the overlay
cannot be used wholesale — so the facts have to be derived from the capture itself.




