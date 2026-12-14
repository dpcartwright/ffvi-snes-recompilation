# 2026-12-05 — the cp 3368 window run: exact plan, built from what we now know

**Status: superseded in part — see the revision below before launching anything.** Nothing here is run yet. This is the plan, not
a result — every claim it depends on is cited to `docs/research/39`, `39b`, `40` or the fork branch.

## REVISION after doc 40's final measurement (22:25) — the cost model was wrong, and a cheaper experiment appeared

**Read `docs/research/40-cross-build-snapshot-resume.md` §0 as rewritten.** What it now says, and what it took back:

- **The "13/13 checkpoints matched" claim is retracted, along with a placeholder ladder table and a bogus
  1,200-cycles-per-frame rate.** What is actually established: **9 checkpoints identical (cp 7–15)**, from a
  snapshot written by the AOT build and read by the all-LLE build, the two sides' snapshot files verified
  byte-identical by `md5sum`.
- **At cp 16 the pair split: `ruler` differs by +10 master cycles, and `ram`/`apu`/`sio` split** — at
  identical `vPos`/`vTimer`, differing in APU samples and `pace_apu`. That is the **same subsystem
  signature as the run's real failure**, 1,800 frames into a resumed run, in a totally different part of the
  movie.
- **Two readings, and they are not the same news:** (a) resume is faithful and this is the *same class of
  guest divergence* reachable cheaply; or (b) resume itself induces it, in which case resume cannot be
  trusted for the investigation. **The discriminator is a continuous pair run (no snapshot) over the same
  guest frames**: if it splits at the same place, the bug is reachable in **under two minutes of stepping**.
- **Cost, measured, replacing my estimates:** ~**1.2 s per 200-frame checkpoint** under turbo, resume→first
  checkpoint 4–8 s, and single-side replay to a 666,666-frame entry at **96 f/s ≈ 102 min**. **The "45-second
  repro" in my first draft was wrong** — the *window* part is tens of seconds; the *entry-state production*
  is ~1.7 h. Full-movie loop remains ~2.5 h, so resume is a 1.5× saving on a cold window, not 100× — the
  100× only materialises if reading (a) is true and we can debug in the early region instead.
- **Provenance caveat from the prior run:** its runs used the vendored checkout at `0f5707a`, not the re-pinned
  `028049fa`. Every co-sim binary on the build host predates the re-pin.

## Why this run is now cheap and decisive

The failure is no longer "65 unknown bytes". It is **a named routine writing a named structure**:

- The diverging region is the **item-menu text-scroll BG1 vertical-scroll HDMA table** at `$7E:9849`
  (37 × 3-byte records `{scanline count; s16 vscroll}`), written by **`UpdateTextScroll`** (entry
  `$C3:8105`, node `C38105:M1X0`, **AOT-compiled**, emitted as `bank_43_8105_M1X0` — the `$4x` mirror;
  grepping `bank_C3_8105` on the binary is a false negative). `docs/research/41` §9, my verification §10.
- **My independent check of its central prediction: exact.** 57 differing bytes in the window, 59 model
  writes, **0 cluster bytes unexplained**, and the only two model writes that do *not* differ are
  `0x98AE`/`0x98B1` — named by the doc before I measured them. `0x80` = **8 completed 3-frame cycles = 24
  guest frames of net accumulation** (quantum 16 per cycle is `[INFERENCE]`, not measured).
- **The accumulator is the table itself** (`adc $7e9849,x` / `sta $7e9849,x`, `item.asm:690-691` etc.), so
  no separate variable needs watching, and the control inputs are all **direct page with DP < $2000**, i.e.
  the **same `g_ram` offsets** the `dumpram` output already covers:
  `zWaitCounter` `0x0020` (16-bit), `zTextScrollRate` `0x0041` (16-bit signed; its **sign** selects the
  `+3` phase shift), `z46` `0x0046` (bit 5 gates the call site), `z49` `0x0049` (loaders, not the updater).
  **A single dump answers "did the value change" and "were the inputs different" together.**
- There is **no stored row index**: it is computed from `zWaitCounter` each pass, so those four probes plus
  the table are the complete readable state of the routine. `zBG1VScroll` `0x0037` and `zFrameCounter`
  `0x0023` are cross-checks — at the halt `zBG1VScroll` is **equal** on both sides while the table is not.

## What the log already pins, so the window is tiny

`snes_cosim.py` compares the `cpu,ram,ppu,dma,cart` signature **every** checkpoint, so we know the `ram`
hash matched at **cp 3364** and not at **cp 3368** (`docs/research/39b`). The table change is therefore
inside **cp 3365–3368 = guest frames 673,000–673,799**, a 800-frame window. `z46` bit 5 is **clear** at the
halt, i.e. the table had stopped moving by cp 3568 — a fossil, consistent with the above and not with an
earlier origin.

**This is why the run is short:** we do not need cp 3300–3450. We need **~cp 3355–3375** — and a resumed
pair stepping 20 checkpoints is **~45 seconds** at the measured lockstep rate, not 100.

## The run

Preconditions, all verifiable before launch:
1. `MammothLeech`'s verdict on cross-build snapshot resume (`docs/research/40`) — **if it fails, use the
   fallback below**, do not improvise a third path.
2. The fork branch `ffvi/cosim-mid-movie-load-state` coordinator available **outside the fenced vendored
   tree** — copy `tools/snes_cosim.py` to `build/window/cosim_coordinator.py`. **The pinned host binaries
   already accept `--load-state`** (verified independently on both sides, and by me with `--help`/`strings` on
   `port/build-cosim/FinalFantasyIiiSNESRecomp`), so **no rebuild is required for the resume path**. The
   host's own `--save-state-at` (fork branch, needs a rebuild) is **not needed either**: the entry state comes
   from the `savestate` **script command**, which the pinned binaries already run.
3. Hosts: an ample available-memory floor, a concurrency cap on hosts, ports ≥ 8930 (no collision with the running experiment).

Steps:
1. **Produce the entry state**: AOT host alone, turbo on, script `savestate 1` at frame **672,000** (cp
   3360), then `quit` **from the script** — closing the control socket makes the host exit look like a
   crash. Copy the `.sav` into the LLE host's slot path (per-exe `RtlSaveRoot`, `common_rtl.c:3036`).
2. **Run the window pair** with the fork coordinator: both sides `--load-state <same file>`,
   `--stride 200 --max 20`, `--compare ram,ppu,cart --transient-grace 5` (deliberately small — 200 is what
   absorbed the run's episode; a 5-checkpoint grace on a 20-checkpoint window is the point of the run),
   `--divergence-report build/window/divergence.txt`, and `dumpram` at **every** checkpoint.
   **Stitch and report on the ruler (`master_cycles`), never on `cp`** — a resumed process restarts `cp` at
   0; assert the two sides' entry rulers are equal or abort (the fork change adds this).
3. **Analyse locally**: first checkpoint where `0x9849–0x98B8` changes between A and B; at that checkpoint
   and the one before, read `0x0020`, `0x0041`, `0x0042` (sign), `0x0046`, `0x0049`, `0x0037`, `0x0023`.
   Step the 30 live words by **stride 3, base `+1`** (`0x985C, 0x985F, … 0x98B3`) — they are **not
   even-aligned**, so a 2-byte-stepping reader silently misparses half of them.
4. **Read the verdict off the fork in the road** (`docs/research/41` §9): inputs **differ** → menu control
   flow / frame accounting, and the bisect target is the menu state machine (start with `76fc2d3`
   `paced_mmio="all"`, then `161df66`). Inputs **identical while the written values differ** → the
   **mistranslation is inside `bank_43_8105_M1X0`** and the bisect target is the emitter, not the timing
   model. Those are different bugs with different owners; this run is what separates them, which is the
   entire reason to run it before touching either commit.

## Free controls already in the data

- Records **k=0..5 and k=36** are outside `UpdateTextScroll`'s write set — they must read **equal** on both
  sides and equal to the ROM table. If they differ, the writer identification is wrong and the run stops.
- The terminator probe byte at **`0x98B5`** (`0x1E` on both sides at the halt): if it moves during the
  window, the write *extent* changed, not just the values — that is a different failure than a count.
- 7 records the loaders write but the updater must not — a built-in negative control against confusing
  `UpdateTextScroll` with the item/skills/equip loaders (15 further `STA long,X` sites at the same base).

## Fallback if resume fails

Pair replay from frame 0 to the window: ~2.1 h at the measured ~2.2 s/checkpoint, `--transient-grace 5`,
`dumpram` every checkpoint from cp 3340. Costs 3 hours instead of ~1 h and still answers the fork in the
road — so a resume failure slows this down, it does not block it. **Do not write `tools/cosim_segments.py`
either way** (`docs/research/32`).

## Deferred by this plan

`--transient-grace 200` is retired for debugging runs (it absorbed the episode we are chasing). The gate's
scope sentence — **a green co-sim proves guest *state* agreement, not sub-frame *timing* agreement**, since
the mask absorbs ≥2,000 live beam-latch divergences and a halted run never prints its tally — belongs in
The contribution rulebook once the window run lands, so it is stated alongside a cause rather than as an
unexplained caveat.
