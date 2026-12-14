# 51 — Static block-set diff of the two existing binaries: the divergent generation compiles bank `$03` and `$C3`

Status: **measured, 2026-12-06.** Method: `nm --defined-only -j` on the two binaries that already exist on
disk, extracting `bank_*` symbols. No build, no regeneration, no emulator, no memory pressure.

Inputs (both verified by md5 first):

| run | binary | md5 | ROM digest (`rom.cfg`) |
|---|---|---|---|
| baseline | `build/bisect/b/w1/FinalFantasyIiiSNESRecomp` | `d5569638` | `5aac4396` |
| divergent (`paced`) | `build/bisect/d/w1/FinalFantasyIiiSNESRecomp` | `c4cb64ed` | `5aac4396` |

**Both ran the same ROM** — the divergence is not a ROM mismatch.

## Result

| | blocks |
|---|---:|
| baseline | 24,171 |
| divergent | 26,049 |
| common | 23,940 |
| **only in divergent** | **2,109** |
| only in baseline | 231 |

The 2,109 divergent-only blocks are **not scattered**. By bank:

| bank | new blocks | distinct ROM offsets |
|---|---:|---:|
| `$43` | 814 | 310 |
| `$C3` | 509 | 168 |
| `$83` | 390 | 131 |
| `$03` | 390 | 131 |
| `$45` / `$40` | 3 / 3 | — |

Two structural facts fall out:

- **`$03` and `$83` carry an *identical* offset set (131 each).** That is exactly what LoROM mirroring
  predicts: banks `$00–$3F` and `$80–$BF` both map ROM at `$8000+`, so `$03:$841B` and `$83:$841B` are the
  same ROM byte and a correct emitter that covers one covers the other. Their identical sets are a
  *consistency check that passes*.
- **`$43` and `$C3` differ from `$03` (310 and 168 offsets), as they should** — LoROM maps those banks'
  windows differently, so they are genuinely distinct emission targets, not mirrors of `$03`.

**The three known compiled clock-read sites are present and identical in both binaries** —
`bank_C5_0180_M1X0`, `bank_C3_096A_M1X0`, `bank_C3_094F_M1X0` each appear once in each set. The divergence is
therefore **not** accompanied by any change to the compiled clock-read surface.

## What this means, and what it does not

**Inference (stated as such):** the difference between the clean baseline generation and the defective
generation is a **coverage change in bank `$03` (with its `$43`/`$83`/`$C3` mappings)** — the divergent build
compiles ~1,600 blocks of bank-`$03` code and ~500 of bank-`$C3` code that the baseline leaves interpreted.
That is the shape of a *reduction*: it lowered the interpreted count by compiling more. It also means the
search for the guilty emitter change now has a target much narrower than "the generator": **whatever commit
made bank `$03`/`$C3` emit.**

**What this does not establish.** A symbol-name diff bounds the *coverage* difference, not the *body*
difference: a block present in both sets can still have different emitted code, and the `_M0X0`/`_M1X0`/`_M1X1`
and `.part.N` suffixes mean two names at one offset are two different emissions. So this does not prove the
divergence originates in bank `$03` — it shows that the two generations differ *there*, and nowhere else in
the compiled-block inventory. A body-level comparison is the next step.

## Why this is worth more than the timing hypothesis right now

The campaign's leading hypothesis for the divergence has been (a): a clock-dependent read inside a compiled
body whose charged clock differs (doc 40, doc 50). This diff **weakens** that: the compiled clock-read surface
is byte-identical between the two builds, yet one diverges. It **strengthens** a mis-translation reading: a
bank of code newly compiled, diverging in DP state and a stride-2 table.

Reproduce:

```
nm --defined-only -j build/bisect/b/w1/FinalFantasyIiiSNESRecomp | grep '^bank_' | sort -u > base.txt
nm --defined-only -j build/bisect/d/w1/FinalFantasyIiiSNESRecomp | grep '^bank_' | sort -u > div.txt
comm -13 base.txt div.txt | wc -l # 2109
```

## Correction (2026-12-06, same evening): it is mostly a *mode* change, not a coverage change

The first reading above ("the divergent build compiles bank-`$03` code") overstates it. Comparing **offsets
ignoring the mode suffix**:

| bank | baseline offsets | divergent offsets | newly covered | dropped |
|---|---:|---:|---:|---:|
| `$03` | 291 | 417 | 126 | 0 |
| `$43` | 1187 | 1387 | 204 | 4 |
| `$83` | 291 | 417 | 126 | 0 |
| `$C3` | 201 | 351 | 161 | 11 |

Across **all** banks: baseline covers 7,507 distinct `bank:offset`, divergent 8,111 — **619 newly covered and
15 dropped**. So of the 2,109 new symbols, only 619 are new coverage; the remaining ~1,490 are **the same
offset under a different mode name** (`_M0X0`/`_M1X0`/`_M1X1`, `.part.N`).

**Two changes, then, not one:**

1. a **mode/body change** across ~1,490 blocks — the emitted variants for a given offset differ; and
2. **619 genuinely new `bank:offset` pairs**, concentrated the same way (`$43` 204, `$C3` 161, `$83`/`$03` 126
   each).

Change (1) is the shape the **paced-MMIO** commit would make (`c5b1c78`, merge `42fcc21`: "time compiled
hardware accesses as the interpreter does"), which alters how compiled hardware accesses are emitted. Change
(2) is the shape a coverage change makes. The finding therefore **does not** by itself distinguish them, and
the earlier "weakens hypothesis (a)" conclusion is **withdrawn** — a paced-MMIO body change is exactly a
timing change. Both readings stay open; body-level inspection is the next step.
