# WRAM routines past 32: 98 compiled bodies, corpus −15.1 %, playthrough 0.5330 %

Status: landed 2026-12-10. Fork MR 43 (merged as `30a69861`), program c9pcr4 → c9pk1 (manifest `85fb8c65…`).
Predecessor: `2026-12-10-the-poll-lap-resume-veto-was-redundant.md` (fork MR 41, MR 42, 0.5428 %).

## 1. Where the residual was

The c9pcr4L corpus capture (a capture tree, 55 saves, 658.8M interpreted cycles) put **13.4 % of
the residual in WRAM code that had no `ram_routine` snapshot**. The two largest pieces:

- `$7E:7857–785F`, a copy loop inside `$7E:784F`: 27.5M cycles. The capture had snapshotted `$7E:784F`,
  but `bank7e.cfg` held only the first 32 routines.
- `$7E:75DA–765C`, a loop over the object list that calls the compiled `$7E:765D`: about 40M cycles. No
  capture had ever recorded its entry.

## 2. Three causes, three fixes

1. **The 32 cap was the analyzer's layout, not a budget.** `analyze.rs` appended every blob at its own
   $8000-aligned offset, and a 3 MiB HiROM image has 1 MiB of ROM window left, so the 33rd blob failed with
   "outside the cart mapping's ROM window". The blobs average about 60 bytes. Fork `b584667b` packs them and
   moves to a new $8000 boundary only when a blob would straddle a bank window. Test: 40 routines on a
   3 MiB HiROM image all load; on the old analyzer the test fails at the 33rd. Invariance: regenerating
   c9pcr4 (32 routines) with the packing analyzer gives the same manifest, `8759f230`.
2. **A jump made while the interpreter runs the caller is invisible to the tracker.** `$7E:758D` is
   `JSR $7593 / JMP $75DA`. 758D, 7593 and 76EB were `lle_only`, because 7593 calls `$7E:75CA`, which had no
   snapshot, so its exit was unproven. The interpreter ran the whole chain, and `ram_routine_note` only sees
   transfers that reach a tier-2 dispatch chokepoint. Two changes:
   - Fork `d9260dd7` records a tail transfer that unwinds to the owning interpreter. Before it, that path
     ran its target outside every recorder.
   - `tools/ram_routines_from_capture.py` now derives entries from snapshotted code. When the corpus
     executed a `JSR`/`JMP abs` inside a declared routine, to a WRAM address outside it that the corpus
     also executed, the target is declared from the bytes of a deterministic snapshot whose window covers
     it, with the entry widths the corpus ran it with. This derived `$7E:75DA` (131 bytes, ending at the RTS
     at `$765C`) and `$7E:57F3`.
3. **The capture's table held 64 routines.** Once tails were recorded, every save filled it with the same
   first 64 entries and dropped 3,928 sightings (`ram_routines_overflow`). Fork `37dce809` raises it to 512.
   The table is only touched in capture mode, and costs about 280 KB of static storage.

Two corrections to the tool were needed for its output to be safe to commit:
- A committed body now wins over a fresh capture of the same entry. Once a routine is compiled, the
  interpreter never runs its first return, so the capture's extent for it grows past that return. The
  tool used to replace `$7E:755C`'s committed 24 bytes with a longer extent.
- Hand-written directives after the generated block (c9pcr4's `exit_mx_variant 7e755c 1 0 1 0`) now
  survive a rewrite. A second run over its own output is byte-identical.

Committed provenance comments are kept as written.

## 3. Program c9pk1

`bank7e.cfg`: 98 `ram_routine` bodies, the 32 committed ones first and unchanged, then 66 from the c9pcr4LRT2
capture (a capture tree, built with the MR 43 runtime). The analysis grows from 2,509 roots / 4,454
AOT / 555 LLE to **2,575 / 4,520 / 558**. 91 of the 98 WRAM nodes are `aot_eligible`. That includes 758D,
7593, 75CA, 75DA and 784F; the seven still `lle_only` are low-traffic nodes in the `$7E:5000` family.

## 4. Gates

The runtime on every stage was the merged fork's: `interp_bridge.c` `94256802…`, `cpu_state.c` `4a309b0e…`,
both restored afterwards. Scripts: `build/trunc-exp3/fx/c9pk1-*.sh`.

| gate | result |
|---|---|
| 885k `of`, per segment | ✔ all 8 equal to c9pcr4LR. x86 (the x86 host `f74a4065…`) = arm64 (the ARM host/the other ARM host `f2d44f7a…`), interpreted cycles included. Segment 1 −12.4 %, segments 2–8 unchanged; share 0.5428 % → **0.5330 %** |
| corpus 55, no regression | ✔ 55/55, `of` equal on all 55, 0 regressions. Interpreted cycles 572.9M → 486.3M (**−15.12 %**); mean per-entry share 1.1358 % → 0.9639 % (`fx/merged-c9pk1.tsv`). The overlap entry `ff3_save01-s1` gives the same result on all three hosts |
| co-sim stride-100 | ✔ the other ARM host, A `42943a27…`. Same verdict line as c9pcr4: 60 checkpoints, 1 transient at cp 59, 8 masked RAM. GATE PASS |
| co-sim New Game 6,370 | ✔ the same 8 transients at the same checkpoints as c9pcr4, 5,164 masked RAM. GATE PASS |

The landing regen ran on the ARM host, because the x86 host is under the contribution-rulebook memory floor while the long-held host service is resident. Its
`src/gen` is byte-identical to the gated variant's, `build_digest` included. `tools/gen-lock-check.sh`
matches on all 14 fields. `tools/directives-check.sh` is green: the 98 committed bodies are byte-identical
to the tool's regeneration.

## 5. What the playthrough says next

Segments 2–8 of the 885k run did not move with any of today's WRAM work (MR 42, MR 43): their 186.7M interpreted
cycles are elsewhere. The corpus saves sit mostly in the early-game object scan, and the playthrough does
not. The next ranking therefore comes from a capture of the 885k segments (the x86 host,
`the scratch dir`, taken on the c9pk1 binary), not from the corpus.
