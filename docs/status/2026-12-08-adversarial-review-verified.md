# 2026-12-08 — the adversarial review, re-verified

Three adversarial reviews (numbers, goal, provenance) and one
reconciliation pass attacked the numbers. Every claim below was re-derived by the parent
against the raw logs on disk; a delegated verdict is treated as a hypothesis, not a result.

## This win, re-verified on identical denominators

Re-summed from every `stderr.log` under each run directory (`interp-stats exit` lines):

| program | n | interpreted cycles | `of` | share |
|---|---|---|---|---|
| emit=all | 55 | 9,283,849,251 | 50,677,523,584 | 18.3195 % |
| this commit (`eeeb541`) | 55 | 8,042,689,579 | **50,677,523,584** | **15.8703 %** |
| ship | 55 | 24,138,519,071 | 53,255,054,471 | 45.3262 % |

The two rows that are compared share a **byte-identical denominator**, so the comparison is
apples-to-apples: **55/55 saves improve, 0 regress**. The playthrough axis is separately 2.0543 % on
`of = 40,302,065,620` (unchanged through the change, which is the comparability criterion).

## Confirmed findings (real, actioned)

1. **The promotion's corpus ratio mixes trajectories.** The ship corpus executes
   `of = 53,255,054,471` while the emit=all corpus executes `50,677,523,584` — a 5.1 %
   difference driven by the f=739 stall. The direction is right (the ship interprets 24.14 billion cycles against
   emit=all's 9.28-billion-cycle scale), but 45.3262 % → 18.3195 % should not be quoted as one ratio. Quote the
   same-trajectory pair.
2. **The share is a per-build diagnostic, not a program identifier.** Two different binaries
   (`ef931935`, `a3e68316`) print the same `39.3083 %` on save01, and corpus state dumps differ 92/92
   across programs while re-runs reproduce byte-exactly. Never use the share to identify what ran.
3. **The state-dump gate line was an off-by-one label artifact.** Dumps are labelled one frame ahead
   (`f10000.info.json.master_clock == fclk[9999]`). Re-anchored at the true frame, emit vs control is
   295/330 files byte-identical. The control-anchored comparison is the valid one; comparing against
   the post-stall ship was a wrong reference.
4. **Open, not resolved:** WRAM differs 26/55 between emit and control at f20000 (31/55 at f10000),
   which the single post-f738 stall does not explain; and the control binary carries a program digest
   (`c1846ad0…`) that no published verdict names. Both need a dedicated pass.

   **Both now closed by the parent's own comparison.** Comparing `f*.wram.bin` (128 KiB) directly for
   three saves at both frames: save01 is byte-identical at f10000 and f20000; save02-s3 differs by 16
   bytes at f10000 (0 bytes at f20000); save05-s1 by 2 bytes at f10000 and 1 at f20000. **Every
   differing byte lies inside the co-sim `--ram-mask`** (`0x0630`, `0xF230`, `0x15D0-0x15FC`), and those
   regions are documented: `0x0630` is the beam-latch CPU-load profiler (`docs/research/41` §7.1) and
   `0xF230` is the world-map save copy (`tools/cosim.sh:29-31`). So the WRAM difference is a masked,
   benign sub-frame-timing split, not an emulation defect — the mask was chosen well. And the control
   digest `c1846ad0` is the **245-symbol emit program** (`emit_counts true:245/false:2194`, symbols
   digest `4348e166`), i.e. a valid control, not a rogue binary.


## Refuted (the parent's re-verification)

- **"Strip the stall and the ship corpus is 5.18 %."** No. At f=739 the master counter moves
  +41,581,548 while interpreted cycles move +6,445,103 (median frame 357,368), and the ship
  denominator exceeds the candidate's by exactly that stall delta. Removing it still leaves ≈315 M
  interpreted cycles against emit=all's 83 M on that save. The corpus improvement is real, not a
  stall artifact.
- **"`of` is program-independent, therefore the metric is mislabelled and the snapshot restore may be
  broken."** No. `g_cpu.cycles` is incremented by both tiers (emitted code, `debug_server.c:8802`) and
  zeroed in `CpuReset` (`cpu_state.c:1513`) — it is the guest-cycle ruler by construction, and
  `game_rtl.c:55-60` prints it as such. Identical `of` is precisely the evidence that the guest
  trajectory did not change, which is why it is the cross-machine acceptance key.
- **"The tree is dirty: gen.lock true:2439 vs tree true:2469, gen-lock-check FAILs."** No. On the ship
  tree `tools/gen-lock-check.sh` reports *"14 fields compared, all match"*; the lock's
  `emit_counts = true:2470` equals the tree. The 2439 figure belongs to the **scratch parity tree**
  (`build/port-parity/gen.lock`). The +217 rows are the promotion's (`3bd5417`), not a stray edit;
  `eeeb541` is the last commit touching `symbols.toml`.
- **"10 of 55 saves invert."** Not reproduced on the same-trajectory pair: 55/55 improve, 0 regress.

## Where the reviewers are right about the objective

`adv-goal` re-derived the assignment against prior art (zelda3, DKC1Recomp, snesrecomp, Top Gear,
matching-decomp) and found the objective correct: the family optimises for native execution, and this
repository's ADR 0031 has already converted "zero" from a gate into a report with a browser-budget and
raster-admission list. Its recommendation — keep the objective, but headline browser-budget headroom
and full-playthrough bit-identity, and quote the interpreted share with its axis and no more than two
decimals — is consistent with the reconciliation pass's per-save-vector gate re-basing.

## The correctness argument for the *previous* promotion, audited

`adv-correctness` audited the gate independently, and its verdict distinguishes the instrument from
the published claim. The instrument survives: the state comparison at a frame boundary is sound, the
AOT-vs-LLE oracle is sound by design, and the mask machinery is per-occurrence byte-verified rather
than a blind waiver. The **claim** does not:

- No on-disk gate log exists for the 12-08 promotion (no run matching the flags, and no
  `mask-absorbed: TOTAL absorbed=0` line, which must print since `f2f3ff51`).
- The promotion's commit text states counts `4029 / 2478 / 3228 / 801`; the measured analysis is
  `4086 / 2509 / 3259 / 827`. The measured values are the ones this document quotes, so the gate
  describes a program, just not the one the message names.
- The corpus screen compares against **ship**, which the project's own commit calls a timing outlier,
  rather than the control (`build/saverun/ctrl-pure` exists on disk and was never compared).
- The gate is x86-only; the deployed product is ARM64, so no published gate covers the shipping
  architecture.

Two things this document relies on are confirmed rather than undermined: the deployed ARM64 binary is
the promotion binary (`9ee605db`, provenance matches), and the emit=all measurement is independent of
the gate. This commit's own gate is logged (`the log`, 60 checkpoints, 54 masked divergences
byte-verified), which is the gap the audit identifies in the earlier one.

