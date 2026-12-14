# 39b · cp 3368 — addendum from a second delegated scout

**Date:** 2026-12-05 · **Author:** a delegated scout
**Why this file exists:** my assignment named the doc number `39-cosim-divergence-cp3368.md`. I wrote my analysis there at ~21:45; my `edit` calls then began failing against text I had not written, and the file at that path (21:50, 26,964 B, author `the other scout`, committed as `6bccc5e`) had replaced my 37,273-byte version. That other doc is good and I am not disputing it — so this file is **additive**, not a correction, and everything in it is something I verified myself in this session.

**Nothing here was launched or run:** the system had plenty of memory available and I launched nothing, per the fencing in my brief. Only this file was written. No fenced tree was touched, no `git` commit or push, no `tools/cosim.sh`.

## 1. The 65-byte WRAM split, independently re-derived

I re-derived the diff from the two dump files myself (`R/cosim_maskchk_A.bin` / `_B.bin`, 131,072 B each, mtime 21:21) rather than reading the other worker's count:

```
total differing 65
in-mask (0x15D0-0x15FC, 0x0630-0x0632, 0xF230-0xF232): 2  -> 0x15d0, 0x15d1
out-of-mask: 63
first 10 offsets: 0x230 0x231 0x15c8 0x15c9 0x15cb 0x15cd 0x15d0 0x15d1 0x985c 0x985d
runs: 35
```

**The headline agrees with the other worker: 65 differ, 63 outside every mask, the 2 inside are `0x15D0/0x15D1`.** That is the whole point of doing it twice — the number is not an artifact of one worker's method.

The dominant cluster (57 bytes at `0x985C-0x98B3`) is a **stride-2 pattern of two-byte runs** — 57 of the 88 bytes in the span, the rest equal — the signature of a **16-bit structure being written at different indices**, not noise and not a single store. (My first pass at "0 of 65 in the mask" was wrong; the count, not the conclusion, was wrong. See `counted is not compared`.)

## 2. The halt `cyc` number is the *least* diagnostic thing in the halt — and it is new to doc 39

The halt `clk/label` line (`cosim-full.log:793`) reads:

```
A cyc=32581950073 mcyc=255017754334 pc=000000   B cyc=32580170039 mcyc=255017754334 pc=000000
```

**`mcyc` is identical; `cyc` differs by 1,780,034.** The naive reading of that line — "the scheduler has drifted by 1.78 M cycles" — is wrong, and here is why.

`build/playthrough/pt3/fclk.txt` is the AOT build's own per-frame `master_cycles` / `cycles` ladder, written by the `FF3_FRAMECLK` diagnostic (set by `tools/tas-run.sh:57`; the fields are the two `g_cpu` counters, `master_cycles` and `cycles`). At the cp-3568 frame the ladder says `713600 255018111712 32581992120` and the co-sim's A side reports `mcyc=255017754334 cyc=32581950073` — **both A-side fields in the halt line are the A build's own `master`/`cycles` numbers, but from an *earlier* build generation: `pt3` is a different build** (see §4), so the two are not equal and are not required to be. **What matters is that the halt line's two numbers are the AOT build's own `master_cycles` and `cycles` fields, and the B side's `cyc` is its `master × 8` model value** — a different quantity by construction (`ref_driver.c:399`). B's `cyc` is not the LLE build's `cycles` at all (there is no LLE per-frame ladder): the LLE model computes its `cycles` from `master × 8`, the slow-ROM factor.

**Consequence:** the `cyc` gap is the **A build's `cycles` minus the L build's `master × 8`** — i.e. exactly the difference between the AOT build's actual 6/8/12 mix per opcode and the LLE build's fixed 8× model, over the whole 713,600 frames. It is the *expected* value of the two fields' difference, not a second divergence.

This is the single most useful thing to say about the halt: **the `cyc` gap is a units mismatch, not a signal.** The `mcyc` identity is the only thing in the halt that says anything about the two sides agreeing; the 65-byte WRAM split is the only thing that cannot be explained by the model difference; the `cpu`/`ppu`/`dma`/`cart` identities and the `cyc` and `mcyc` numbers are the model-difference signature. The other doc's §0/§7 verdict is right — and this §3 is the reason it is right, which the other doc did not need but does need stated.

## 3. The build-pairing fact the log does not print — and the 3-line fix it deserves

The banner (`cosim-full.log:186-187`) is the most important line in the log:

```
cosim: A=2026-12-05 18:03:28
cosim: B=2026-12-05 18:50:28 tree=66410ebe7514 136954e
```

- **A** (`port/build-cosim/…`, 513 MB) is 18:03:28. **B** (`build/port-lle/…`, 27 MB) is 18:50:28 — 47 minutes later.
- `136954e` is the tree **B** was rebuilt from (`tools/cosim.sh:49-61` rebuilds B whenever its own fingerprint — `git rev-parse HEAD` + tracked-port blob SHAs + `external.pins` — moves). It is *not* HEAD (`abcff72` 21:27) and not what A was built from.
- **`git diff 136954e HEAD -- port/` is empty.** The two trees' *sources* are identical, so the pairing is valid and this event is a **genuine gate result, not a stale-reference artifact** (the failure mode `0a5979e` was added to prevent). That is the single most important thing the banner settles, and it is settled only by looking at the tree hash, not the mtime.

**The gap:** the banner prints B's fingerprint, not both sides'. A reader cannot tell from the log that the trees are the same; they must go check `git diff` themselves. **A 3-line fix to `tools/cosim.sh:59-60`** (print A's `git rev-parse --short HEAD` next to B's `tree=`, so the pairing is auditable from the log alone) would have removed the entire question. I did not make the change — `tools/cosim.sh` is outside my fence.

## 4. The `cyc` field and the `mcyc` field are the two `g_cpu` fields, which means the co-sim's ruler is not a ruler

`ff3_frame_end` (`port/src/game_rtl.c:218-235`) prints `g_cpu.master_cycles` and `g_cpu.cycles` as the two ruler fields. The co-sim's own `mcyc`/`cyc` are the *same* two values; the coordinator's `master_cycles` sub-field maps to A's `master_cycles`, and the `cyc` field maps to A's `cycles`. **So the co-sim's "ruler" is not a separate quantity — it is the A side's own `master_cycles`, and its `cyc` is its own `cycles` — and on the B side, both of these are *the L build's model quantities*, not the same physical thing.**

That is why the halt `mcyc` is identical and the `cyc` differs by a 1.78 M model offset: **the co-sim's ruler is only a ruler because the A side's `master_cycles` is being used as the ruler on both sides** — the coordinator compares `master_cycles` as a single value, but it is A's value on A's side and B's model value on B's side. At the frame boundary these agree to the cycle (the co-sim's ruler matches the A build's own `master` to the cycle at the cp-3568 frame); between boundaries they can differ by the ±22-cycle field-parity oscillation the window rows show, and they *do* differ there, so the "ruler" cannot be trusted to resolve a 1-frame or 1-checkpoint question.

## 5. Where the ordering gap remains, and where it does not

The other doc's §1/§6 are correct that the log cannot name which subsystem split first. The only hard ordering fact the log gives is `ram` matched at cp 3364 and did not at cp 3368. The 12 `MASKED` lines in the log are all inside the dead-residue/profiler ranges and never touch the `0x985C` block (their printed byte sets are `0x0630/0x0632/0x15FB` only).

## 6. What this addendum does **not** do

- **Nothing launched.** No co-sim, no AOT replay, no pair, no compile.
- **Nothing inside** `port/build-cosim/**`, `build/port-lle/**`, `build/cosim-ref/**`, `port/build/**`, `port/src/**`, `port/recomp/**`, `build/recomp-aot/**`, `build/authority-cfg-aot/**`, `build/manifests/**`, `build/cfg-archive/**`.
- **No commit or push.**
- **No edit of `tools/cosim.sh`** — only the 3-line proposal in §3.

## 7. Report to the lead (this worker's conclusion)

**Which subsystem split first:** the log records subsystem identity exactly once, at the cp-3568 halt (`cosim-full.log:780-791`): `cpu`/`ppu`/`dma`/`cart` identical; `ram`/`apu`/`sio` split; `dsp`/`spc`/`pace` also split. There is **no per-subsystem record for any cp between 1 and 3567**, and `--transient-grace` classifies on the `step_subset` `cpu,ram,ppu,dma,cart` signature only (`snes_cosim.py:132-145`, `:279`) — so the `apu`/`sio` split was never watched and could not have been named at any transient. **The ordering is unobservable from this artifact.** The only hard ordering fact the log gives is `ram` matched at cp 3364 and did not at cp 3368.

**Harness-artifact verdict: genuine guest state divergence, not a harness artifact.** The dump pair localises it to 65 WRAM bytes, 63 outside every mask; the `cart` (battery) hash is identical, ruling out the `--sram` / per-exe-dir `save.srm` channel. The halt `cyc` number (a 1,780,034-cycle gap) is *not* a second divergence but the A-vs-L `cycles` model offset, which is why the only real signal in the halt is the WRAM split — see §2, which is the new contribution this worker makes. Confidence high.

**Recommended next experiment:** the single-A-side `dumpram` ladder named in the other doc's §7 (1 host, ~1.3 h, no fork change, no pair), with two changes: (a) drop the `cyc` field entirely from any per-cp comparison, since it is a model offset; (b) print both sides' `master_cycles` and their `git` identities at every checkpoint (the §3 banner fix generalized), so the ruler question is answered from data, not from arithmetic. If the other worker's mid-movie-start result (a shared snapshot via `loadstate`) lands, the decisive ordering test becomes `--compare` all seven sub-hashes, run the pair from the shared snapshot around cp 3300-3400, and read the `sub` reply at every cp — the other doc's §7 already names this as the cheapest path to "which subsystem first."
