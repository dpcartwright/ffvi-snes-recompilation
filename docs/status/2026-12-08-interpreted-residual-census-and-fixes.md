# 2026-12-08 — The interpreted residual, decomposed by measurement, and the first fixes

Status: checkpoint. Supersedes nothing; the emit=all promotion it builds
on is `docs/research/44-route1-regen-emit-all.md` and is live (see `docs/status/2026-12-07-aot-promotion-slices.md`).

## Where we started today

Two axes, both measured, both reproduced on three machines (`docs/research/49`):

| build | 55-save corpus | 885,173-frame playthrough |
|---|---|---|
| ship `2a980e5b` (280 emitted roots) | 45.3262 % | 29.5984 % (20 k) |
| **emit=all, live** (`3bd5417`, 2439 roots) | **18.3195 %** | **3.2527 %** = 1,310,897,913 / 40,302,065,620 cycles, `insns = 350,268,133` |

Both numbers are *interpreted cycles as a share of all cycles*. The playthrough axis is the
headline; the corpus axis is the gate that keeps per-run cost honest.

## The residual has a shape, and the shape is measurable

A live tier-2 census now exists over the whole playthrough in eight segments
(`build/.../sepcap/seg1..8.json`; each segment reproduces its published `interp-stats` exactly,
`dropped=0 overflow=0`, pooled `insns` equals the harness's 350,268,133). Classifying every
interpreted address against the program's own manifest:

| class | addresses | share of the 350,268,133 residual |
|---|---|---|
| executes inside **no manifest node at all** | 8,826 | **35.15 %** |
| executes inside an `aot_eligible` body, still interpreted | 3,787 | **34.30 %** |
| executes inside a non-aot node only | 4,167 | remainder |

So roughly **70 % of what is left is addressable**, and it splits into exactly two problems:
code with no compiled body, and compiled code that is never entered.

## Why a covered hot site still runs interpreted — five mechanisms

Established at file:line by a dedicated pass (`build/.../research/midbody.md`):

1. **Region-paced refusal is tiny.** Only 70 instructions in the whole program reach
   `emit_function.py:2551-2554` (the unmodeled-region hand-back). The reason it costs more than
   70 instructions is `interp_bridge.c:3615-3624`: the hand-back advances its resume record to the
   next PC only when the instruction falls through 2–4 bytes in the same bank. A handed-back
   **branch** parks the record, and the interpreter then runs the whole tail — and everything it
   calls — interpreted.
2. **Jump arrivals are never bounced.** `interp_bridge.c:3779-3786`: a direct `JMP` into compiled
   code from interpreted code enters interpreted, stays interpreted, and leaves **no discovery
   record**. This is why islands exist with compiled roots and zero `discoveries` rows.
3. **Missing entry width — the largest systematic defect.** `interp_bridge.c:4063` records a
   `call_gap` when the live `(m,x)` has no variant, and the callee's whole body then runs
   interpreted. `symbols.toml` may omit `entry_x`; `cfg_loader.py:922` then defaults the entry
   width to `(1,1)`. The capture-based report below finds **574 distinct `call_gap` (site, target)
   groups over 3,338,904 hits** in the eight segments, of which **112 groups (549,494 hits) are
   frame-verified** as "the frame is right, the callee is simply not compiled for the `(M,X)` it
   was entered with".
4. **Declared idle-poll replay** (`game_rtl.c:201-207`) — deliberate; keep. Its whole lap set is
   4.5417 % of the residual and its ceiling is a **0.118 pt** improvement; `FF3_NO_IDLE_POLL=1`
   measured *worse* (20 k window 9.3192 % → 13.0398 %).
5. **`lle_only` nodes** — `brk_at_*` desyncs and `unproven_callee_exit`; need an `exit_mx` fact.
   The verified call-gap targets in this class (`$C1369F`, `$C26411`, `$C22095` = 274 k hits between
   them) are all `force_lle`-pinned in the authority overlay
   (`build/authority-cfg-aot/`: the bankc1/bankc2 pins. Those pins are load-bearing:
   unpinning `c018a3` on a static hunch once regressed the corpus by 11 % (the pin was covering a
   real defect). This class needs a root-cause fix, not a pin edit.

## The biggest finding: the shipping recipe uses a fraction of the analysis

`port/tools/regen.sh` generates with `--cfg-dir recomp` and `--cfg-roots` **off by default**
(`CFG_ROOTS=0`; the flag is opt-in). `tools/aot-trial.sh:101-102` generates with
`--cfg-dir build/authority-cfg-aot --cfg-roots`. The two input sets are not comparable:

| input set | `authority_insn` | `indirect_dispatch` | `exit_mx_variant` | `exit_mx_at` |
|---|---:|---:|---:|---:|
| `build/authority-cfg-aot` (trial) | **85,880** | **155** | **3,153** | 51 |
| `port/recomp` (shipped) | **0** | 16 | **4** | 7 |

So the program we ship is generated with **no disassembly facts and four exit-width facts**, while
the analysis available carries 3,153 of the latter. That is a mechanical explanation for the
`truncated_call_continuation` / `unproven_callee_exit` class in the `lle_only` population above: the
facts that would discharge those reasons are not in the production input. Live corroboration: the 18
hand-authored roots committed at `port/recomp/bankee.cfg:112-129` produce **no nodes, no roots and
no dispatch rows** in the shipped program.

## Measured so far

| program | 885 k playthrough, K=8 | `of=` total | delta |
|---|---|---|---|
| emit=all (live) | **3.2527 %** | 40,302,065,620 | — |
| + 30 census gap roots | 3.1926 % | 40,302,065,620 | −0.060 pts (`insns` 350,268,133 → 344,125,411) |
| + dispatch tables, DrawSprites root, entry widths | **2.0543 %** | 40,302,065,620 | **−1.138 pts** (`insns` → 225,664,483) |

All three gates pass on that build: the playthrough above; the 55-save corpus at 15.8703 %; and the
co-sim against a genuine all-LLE reference (`A gen=3b05beadef54 emit=2470` vs `B gen=bbdb49b7c039
emit=0`, `dirty_gen_files=0`) — **GATE PASS**, no unmasked persistent divergence in 60 checkpoints,
with only the documented mask ranges diverging (54 masked, 130 byte-occurrences absorbed). That is
the first correctness gate this program has had (see the provenance audit below).

The second step is the proof that the mechanisms were the real defect: authorising the two dispatch
tables, seeding `$C127B9` (the island's entry), and adding four capture-derived entry widths cut the
headline by **35 % relative** — five times the size predicted for the dispatch lines alone. Segment 1
alone fell from 10.3436 % to 5.4778 %.

The 55-save corpus gate agrees, and by more: **15.8703 %** (sum of interpreted cycles over sum of all
cycles, 55/55 saves parsed) against the emit=all baseline of **18.3195 %** — **−2.45 pts**, with the
mean per-save figure 15.58 % and the median 7.89 %. Both axes moved the same direction, so the change
is not a playthrough-axis artefact.

The gap-root pass alone is small **by design of the experiment, not by accident**: 27 of the 30
seeds compiled to the wrong entry width (mostly `M1X1` while the live code enters `M1X0`), so the
control measures the size of the entry-width defect rather than the size of the gap. The run also
confirms the acceptance criterion — the `of=` total is unchanged, so the ladder is comparable.

## What was changed today, and what backs each change

All of these are model-derived listings and directives — no ROM bytes leave the machine.

1. **30 census-derived gap roots** in `port/recomp/symbols.toml` (the run heads of the
   "no node at all" class, grouped into 419 contiguous runs; top 10 = 26.7 % of the residual,
   top 30 = 32.4 %). Regenerated: 2439 → 2508 roots, 3228 → **3257 AOT-eligible** variants.
   *Caveat, measured:* a root alone is not enough — most of these came out `M1X1` while the live
   code enters `M1X0`, so the biggest (`sub_C12894`, 9.70 % of the residual) landed as
   `lle_only`. The root set is correct as *where the code is*; the entry width is the missing
   half, which is item 3.
2. **Two authorised dispatch tables**, in the hand-maintained tail of the bank cfgs (after
   `# <<< END symbols.toml`, where the regen does not overwrite):
   - `port/recomp/bankc3.cfg`: `indirect_dispatch a95a 9 ptrtail targets:…` — `$C3:A94F` ends at
     `$C3:A95A` on `JMP (abs,X)`; the nine handlers are the manifest's own `static_dispatch`
     demands and are all `aot_eligible`. The cfg authorised 14 other sites but not this one.
   - `port/recomp/bankc1.cfg`: `indirect_dispatch 27b2 1 ptrtail targets:c127b9` — `$C1:27B2` is
     `jmp (near DrawSpritesTbl,x)` (`sprite.asm:250`). Plus a root at `$C127B9` itself
     (`DrawSprites`), because **a dispatch line pointing at an unseeded address falls back to the
     interpreter**. This pair is what can open the `$C12894..$C1297B` island.
   The `ptrtail` form is value-matched with an interpreter fallback, so listing a subset of the
   observed targets cannot diverge.
3. **Entry-width fixes** for the frame-verified call-gap targets that are already `aot_eligible`
   in another mode (`$C180D8`, `$C18266`, `$C189BB`, `$C37D8C`): one `func … entry_mx:M,X` line
   each, which `emit_bank.py:255-266` merges into the existing alias as a second variant.
4. **A tool bug fixed:** `tools/callgap_from_capture.py:351` unpacked three values from
   `classify()`, which returned a 2-tuple on two of its `frame-mismatch-unsafe` paths. The pass
   crashed before emitting its report; it now completes and reports all 574 groups.

## Defects found along the way that are NOT yet fixed

- **`port/gen.lock` is not rewritten by `port/tools/regen.sh`.** After the gap-root regen it still
  reported `manifest_digest = e620e9b6…` and `manifest_bytes = 3749319` for a manifest that is now
  3,804,721 bytes with a different digest. Anything reading provenance from the lock — including
  the measurement harness's "program manifest" line — reports the *previous* program. The
  harness's own identity (`binary sha` + `sha256(program_manifest.json)`) is unaffected.
- **Seven addresses have a `symbols.toml` row and still no covering node** (`$C247ED`, `$C11800`,
  `$C1D9D4`, `$C19566`, `$C1C266`, `$C33A87`, `$C339EA`) — a distinct defect from "no row at all",
  and the reason a row can exist while the address executes interpreted.
- **`sub_C12894` was seeded mid-island.** The island's entry is `$C127B9`, reached only through the
  unauthorised dispatch above. "Add a root where instructions are counted" is the wrong idiom;
  "add a root where the code is *entered*" is the right one.

## External prior art contradicts our earlier "irreducible" framing

Saved verbatim under `build/.../research/external/`: **Thorhax/ChaotixRecompiled** does
bit-identical exact wait-loop fast-forward, lockstep-verified; **mstan/nesrecomp** reports
**100.0 % of ROM CPU cycles recompiled** and compiles RAM code from images plus a per-byte
write-watch; **JRickey/gba-recomp** ships exact function boundaries keyed by ROM SHA-256. Our
mechanisms 2 and 3 correspond to defects those projects do not have, which is consistent with the
residual being an engineering backlog rather than a floor. This is folded into
`docs/research/54-external-prior-art-and-corrections.md`.

## The correctness gate had two latent defects, both now fixed

Both were unreachable until this session's work, and both would have produced a **worthless PASS**
rather than an error if left alone:

1. **The all-LLE reference was not all-LLE.** `tools/cosim.sh:62` builds B by extracting the
   *working tree* of `port/` (`git ls-files | tar`), and since the emit=all promotion was committed
   (`3bd5417`) that tree carries `emit = true` everywhere — so B was the promoted program, and the
   pair compared the program with itself. The tool's own guard note (`:79-80`) says exactly this and
   adds **"Nothing strips a promotion from B"**. Fixed: strip `emit = true` in the copied tree before
   generating (`tools/cosim.sh:64-68`), restoring the documented intent ("B = the same port generated
   with every routine interpreted").
2. **The guard aborted whenever its condition was met correctly.** `EMIT_B=$(grep -c '^emit = true' …)`
   prints `0` *and exits 1* on zero matches, so under `set -e` the assignment terminated the script —
   precisely when the reference was correctly unpromoted. Fixed with `|| true` (`tools/cosim.sh:81-82`).

## Adversarial audit of our own provenance claims

An independent pass audited the campaign's headline claims. It **breaks two**:

- **The f739 stall fix's quoted numbers are wrong.** The commit's `37.10 %` / `43.7 M` pair comes
  solely from the `FF3_ITRACE`-perturbed arm; the clean control at the same label is `29.47 %` of
  `37.4 M` over the same window, so the real reduction is **~51 %, not ~66 %**. The fix itself
  survives (fully-interpreted arm 96.36 % vs 14.39 %), and no capture run exists at f745.
- **The promotion's correctness gate ran after the deploy, on the wrong program.** The
  `no divergence in 2399 checkpoints — GATE PASS` line was found 4.5 h after the deploy;
  it reports 2399 checkpoints where the run should have 2401, carries no entry-ruler or mask lines,
  and its reference is a **239-node** program. **The aarch64 binaries were never gated at all**,
  and the generated files have never been byte-hashed against the gate build.

It also confirms: the program identity (`4029` nodes / `e620e9b6` / 3228 AOT) is adequate; the corpus
`45.3262 % → 18.3195 %` recomputes from the 55 raw logs (`9,283,849,251 / 50,677,523,584`); the
`3.2527 %` playthrough number is the best-evidenced claim in the campaign (four binaries, four
machines, byte-identical ROM/movie hashes, and x86→arm64 state portability demonstrated); and the
live ship is genuinely the promoted program (the live `sim.wasm` = 25,006,057 B against the previous
384,680 B).

**Consequence adopted here:** gate **before** deploying, on the same program and the same
architecture family, and record the checkpoint count, the ruler and the mask in the log. The co-sim
run for this change is the first correctness gate this program has had.

## Next, in order

1. Measure the current tree (gap roots + two dispatch tables + entry-width lines) on the 885 k
   K=8 ladder; accept only if `of = 40,302,065,620` and the share drops. Then the 55-save corpus
   (a high parallelism setting) must be ≤ 18.3195 %, then the co-sim against the all-LLE reference.
2. Attack mechanism 2 (jump arrivals) and mechanism 5 (the `lle_only` reason fixes), whose
   population is enumerated by the same report.
3. Refresh `port/gen.lock` (`tools/gen-lock.sh`) in the same commit as the next program change,
   and refresh it as part of the regen, not after it.

Evidence, scripts and raw reports live on the workstation at `build/.../research/` and
`build/.../residual/`; nothing ROM-derived is committed.
