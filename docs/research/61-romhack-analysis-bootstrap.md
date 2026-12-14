# 61 — Romhack analysis bootstrap (goal 4, second work package)

Status: **measured and verified 2026-12-12** on the x86-64 build host (`romhack-exp/analysis1/`).

The question: how much of the vanilla FF3 analysis genuinely transfers to the owner's romhack
(`vanilla/ffvi_snes_advance_v1.7.sfc`, 4 MiB, `3c128e41…`) when each entry is re-tested at
**code-region** granularity instead of 4 KiB-block granularity? Answer: from the 371/435-node
skeleton to **6,124 nodes** (recommended tier t6) and **8,689** (t7, weakest evidence included) —
**55.9 % of the 15,545-node vanilla reference**, on an image where only ~1 % of the old seeds landed
on identical blocks.

**Parent verification (not just the agent's word).** Read back on the build host by the parent: the two control
rungs reproduce the published baselines exactly (`t0 = 371`, `t1 = 435`), so the rest of the ladder is
comparable; the rung ladder, the relocation geometry (24 distinct displacement values, 675 relocated,
one group of **170** routines at exactly **+1 byte**), and the per-bank node/instruction tables are
all in the produced `stats.txt` / `summary.txt`. Every symbol in `symbols_hack.toml` carries its
evidence class and the bytes behind it, and `tools/spotproof.py` re-reads the ROMs to print them.

**Caveats (recorded, not buried).** Byte identity is not behavioural proof — nothing ran the hack here.
88 of 1,134 `E2` envelopes are ≤7 bytes (for those the claim is only "the entry instruction is
identical"); 867 are ≥16 bytes. t7's 397 `E8` (moved *and* edited) entries are reported as a
measurement, not recommended. One deviation applies to every run: the 121 `ram_routine` lines were
dropped from `bank7e.cfg` because this analyzer build aborts on them (a `$400000` blob outside the
cart ROM window) and they are runtime WRAM snapshots no ROM test could justify. Separately, running
the *emitter* on the vanilla config crashes in a vanilla node
(`AssertionError: address $03:0000 is not in a HiROM ROM window`) while both hack rungs emit fine —
a vanilla-side defect worth its own ticket.

The rest of this document is the agent's own write-up, copied verbatim (section markers below); the
raw files live under `analysis1/` on the build host.


---

## Appendix A — `WORKLOG.md`

# analysis1 — pushing the romhack's own analysis past the 435-node skeleton

Goal 4, second work package. The question: how much of the vanilla FF3 analysis
genuinely transfers to `vanilla/ffvi_snes_advance_v1.7.sfc`, when its entry
addresses are re-tested at code-region granularity instead of 4 KiB-block
granularity? The answer, measured on the build host: **2,569 entry points and 8,689 program
nodes**, against the 371 / 435 baselines, with a link-closed generated tree.

Everything below was produced by the scripts in `tools/` on this host and is
reproducible with the commands in §9. Every count is read back out of a file in
this directory, and every symbol in `symbols_hack.toml` carries the byte evidence
that justifies it.

## 1. Bottom line

| rung | what it allows | func lines | **nodes** | roots | AOT | LLE-only | node banks |
|---|---|---|---|---|---|---|---|
| t0 | minimal cfg (regression check) | 0 | **371** | 9 | 357 | 14 | 9 |
| t1 | 4 KiB block identical (rung-2 rule) | 30 | **435** | 93 | 421 | 14 | 13 |
| t2 | + whole decoded routine region identical | 811 | **2,340** | 1,806 | 2,117 | 223 | 22 |
| t3 | + ≥64 B identical head, declared seeds only | 891 | 2,604 | 1,972 | 2,267 | 337 | 23 |
| t4 | + every proven entry (call targets, analyzer nodes) | 1,335 | 3,583 | 2,921 | 3,049 | 534 | 25 |
| t5 | + ≥16 B identical head | 1,497 | 3,929 | 3,255 | 3,254 | 675 | 29 |
| **t6** | + relocated bodies (≥32 B matched uniquely) | **2,172** | **6,124** | 5,441 | 5,364 | 760 | 36 |
| **t7** | + moved-and-edited bodies (24–48 B head matched uniquely) | **2,569** | **8,689** | 6,706 | 7,451 | 1,238 | 39 |

`summary.txt` holds the same table machine-readably; `manifests/t*.json` hold the
programs themselves. The "node banks" column counts distinct physical banks that
appear as nodes; the emitted trees shard differently, so rung t6 publishes 40 bank
files as 224 translation units and rung t7 43 bank files as 234.

* t6 is **14.1× rung 2** (6,124 vs 435) and 39.4 % of the vanilla reference.
* t7 is **20.0× rung 2** (8,689) and **55.9 % of the vanilla reference** (15,545
  nodes, `vanilla_control_manifest.json`, same analyzer, same flags).
* Recommended surface to build on: **rung t6** (`recomp_t6/`, 2,172 entries). Rung
  t7's extra 397 entries are measured but carry weaker evidence (§7).
* Both emitted trees link-close: `check_link_closure.py` reports
  `224 TU(s), 5364 variant definition(s), 5364 called, 0 dangling` for t6 and
  `234 TU(s), 7451 variant definition(s), 7451 called, 0 dangling` for t7
  (`logs/link_closure_t6.txt`, `logs/link_closure_t7.txt`).
* Two regression checks pin the measurement path to the published baselines:
  t0 reproduces **371** and t1 reproduces **435** exactly; and the manifests the
  emitter published (`emit_t6/program_manifest.json`, `emit_t7/...`) contain the
  same 6,124 / 8,689 nodes as the analysis-only manifests.

## 2. Inputs (all digests re-taken here)

```
$ sha256sum <tree>/vanilla/ff3_us_v1.1.sfc <tree>/romhack-1.7.sfc
10eccc5d2fab81346dd759f6be478dcb682eef981e8d3d662da176e1f9a996bc
3c128e41751686d25d3199eae24a1f8179169a9910e18eeab6339e915c88017f
$ sha256sum bin/snesrecomp-analyze recomp/bank00.cfg tools/xfer.py tools/run_tiers.sh tools/report.py tools/spotproof.py
a8e4f5f6eecbd55fa8d66ce4bcf48dd17e70097488fe294f9e5360a17d48f134  bin/snesrecomp-analyze
560f5d6790b2e974a338c3b67f1e8922bf9ba426a38341cac473c86853943f36  recomp/bank00.cfg
57c65cc48a2f9bd9192a66ecb46fd56838d34f0a983fc3eaf8d9213b6408adb7  analysis1/tools/xfer.py
```

* Vanilla analysis surface transferred *from*: `vanilla_cfg/` — a copy of the
  repo's `port/recomp` (2,867 `func` lines across 10 bank cfgs, 2,484
  `[[func]]` symbols, 1,041 authored names). `repo_inputs/port/recomp` was left
  byte-identical (re-checked: `7800fc5fc8ef bankc0.cfg`, `da8676621764
  symbols.toml`, `d8073901dedd names.toml`); the emitter's `sync_symbols` step
  only ever wrote into my copy.
* Base vector cfg: `recomp/bank00.cfg` (3 lines: `bank = 0`, `auto_vectors`,
  `tier_down_stubs`) copied verbatim into every rung, so all deltas come from the
  seed set and nothing else. It is the same file the 371-node first rung used
  (`560f5d67`).
* Program reference: `vanilla_control_manifest.json`, 15,545 nodes / 7,819 roots,
  produced by the same analyzer binary with `--all-cfg-roots`.

**One deviation from the repo's vanilla cfg, applied to every run here:** the 121
`ram_routine` lines of `bank7e.cfg` were removed (`vanilla_cfg/bank7e.cfg`
records it in its header). Reason, verbatim from `logs/vanilla_control.log`:

```
native analyzer exited 101: ... load cfgs: "ram_routine 7E72D5: appended blob at
ROM offset 0x400000 is outside the cart mapping's ROM window"
```

They are runtime WRAM snapshots, so no ROM byte test can justify moving them to
the hack anyway. The vanilla reference therefore sits ~121 WRAM-routine entries
below the project's own latest number, in both directions of comparison.

## 3. Address model

The fork's own HiROM mapping (`snes65816.rom_offset()`, HiROM branch):

```
phys(bank, addr) = (((bank & 0x7F) & 0x3F) << 16) | addr
```

so `$C0`, `$40`, `$80`, `$00` are four aliases of one 64 KiB physical bank. Every
candidate is normalised to `idx = (bank & 0x7F) & 0x3F` and re-emitted under the
canonical logical bank `0xC0 | idx`. Node counts inherit the analyzer's alias
expansion (one seed materialises as up to four node keys), exactly as in the 371
and 435 baselines — that is why comparing rung to rung is valid and comparing a
rung to a *seed count* is not.

Only the low 3 MiB is comparable: the hack is 4 MiB, so anything above physical
offset `0x2FFFFF` has no vanilla counterpart (4 candidates, class `X_outside`,
all dropped).

## 4. Method chosen, and what was rejected

**Chosen.** For every address that the vanilla analysis treats as an entry point,
ask a byte question of the two images, ranked strongest-weakest (E1 … E8 in §5).
Two facts make this much richer than the 4 KiB test: (a) a routine's decoded
region is small compared with a block, and the patch edits are concentrated, so
most code *around* an edit is untouched; (b) the vanilla analyzer's own manifest
records the address envelope of every node, which gives a per-routine region to
test rather than a guess. Three origins feed the candidate list: declared `func`
lines, call targets of nodes whose own region survived, and every variant the
vanilla analyzer proved to be a code entry.

Rejected, with reasons:

1. **Matching routine bodies against the `everything8215/ff6` disassembly.** The
   repo lists it as "reference input, not vendored" (`README.md:46`) and it is not
   on the build host, so it would mean a download. A text-disassembly correspondence is
   strictly weaker evidence than matching the ROM's own bytes, which is what E7/E8
   do; and it would put an outside authority inside a measurement whose whole
   value is being byte-derived. Not used.
2. **Carrying the vanilla seeds over wholesale** (the naive transfer, with
   `emit = true`). Measured against here: 2,988 of 4,602 candidate addresses have
   their **entry bytes changed within the first 4 bytes** in the hack. Emitting
   those compiles the hack's bytes under a good vanilla name and calls it a known
   routine — the exact silent failure `docs/research/58` §5 risk 2 warns about.
   None carried.
3. **Keeping the 4 KiB rule as the only test.** Retained as rung t1 purely so the
   delta is attributable, but it is far too strict: 30 entries versus 1,497 that
   pass a same-address byte test (§6).
4. **Reusing the vanilla auxiliary directives.** Counted in the vanilla cfg set:
   5,892 `exit_mx_variant`, 124 `indirect_dispatch`, 39 `exit_mx_set`, 8
   `exit_mx_at`, 38 `symbol`, 121 `ram_routine`. **None** were carried: an exit
   fact or a dispatch-table fact is about bytes I have not proven for the hack, and
   a wrong exit fact corrupts the *caller's* decode. Carrying only the ones whose
   callee address is proven is the obvious next step and is deliberately not done
   here, so no rung in this table depends on an unproven ABI fact.
5. **`interrupt = true` four-width rooting** (the vanilla symbols.toml has 16).
   It needs `symbols.toml` inside the cfg directory, which `v2_analyze.py` does not
   read; the rung cfgs stay cfg-only so that the measurement path is identical to
   the one that produced 371 and 435 (proved by t0/t1 reproducing them).
6. **Behavioural validation** (co-sim, replay). Out of scope: byte identity proves
   the bytes, not that the game still enters these routines. See §8.

## 5. Evidence ladder

Per (address, decode width); the chosen width is the declared one when the vanilla
analysis materialised a node at it, otherwise the width that carries the best
evidence. Classes are also the `ev=` tag on every line of `symbols_hack.toml` and
the comment above every `func` line in `recomp_t*/bank*.cfg`.

| tag | claim | addresses |
|---|---|---|
| `E1_chunk` | the 4 KiB block containing the entry is byte-identical (the rung-2 rule) | 32 |
| `E2_envelope` | block differs, but the vanilla node's decoded envelope `[min_pc24, max_pc24+4)` is byte-identical (4 = longest 65816 instruction) | 1,134 |
| `E3_head64` | envelope dirty, ≥ 64 identical bytes from the entry: the routine's head decodes the same at the same address, the hack edited it later | 169 |
| `E4_head16` | ≥ 16 identical bytes from the entry | 162 |
| `E5_head4` | ≥ 4 identical bytes (one instruction) — not emitted on its own | 113 |
| `E6_broken` | the entry bytes differ within the first 4 — not emitted on its own | 2,988 |
| `E7_relocated` | broken in place, but ≥ 32 B (up to 128 B) of the vanilla body occur **exactly once** anywhere in the 4 MiB hack, elsewhere: re-anchored there | 675 placed |
| `E8_reloc_head` | moved *and* edited: only a 48/32/24 B head matches uniquely | 397 placed |
| `X_outside` | outside the 3 MiB both images share | 4 |
| (no tag) | no evidence found at any length: dropped, not emitted | 2,029 |

Origins of a candidate (`org=` on every emitted line): `S_seed` = declared `func`
line in a vanilla bank cfg (2,867 addresses), `C_call` = target of a direct
call/tail-call demanded by a node whose own envelope is identical (807), `N_node`
= a variant the vanilla analyzer proved to be an entry (4,596). Total candidate
addresses, deduplicated by physical offset: **4,602**.

## 6. Per-bank transfer, the brief's question

From `per_bank_transfer.tsv`. `seeds` = declared vanilla `func` entries whose
address folds into that physical bank; the class columns are how those seeds
behave byte-wise in the hack; `relocated_unique` = seeds broken in place whose
body was found intact elsewhere; `placed_t6/t7` = entry points this analysis puts
in that bank's cfg after re-anchoring.

| phys | vanilla banks | changed 4 KiB of 16 | seeds | E1 | E2 | E3 | E4 | E5 | E6 | relocated | all cand. | placed t6 | placed t7 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 00 | 00,c0 | 14 | 416 | 18 | 273 | 9 | 41 | 18 | 57 | 22 | 614 | 461 | 523 |
| 01 | c1 | 16 (wholly rewritten) | 733 | 0 | 276 | 53 | 49 | 35 | 320 | 69 | 1,283 | 715 | 829 |
| 02 | c2 | 15 | 434 | 0 | 214 | 15 | 31 | 19 | 155 | 52 | 907 | 631 | 660 |
| 03 | c3 | 16 (wholly rewritten) | 1,149 | 0 | 0 | 0 | 0 | 4 | 1,145 | 215 | 1,530 | 247 | 391 |
| 05 | c5 | 4 | 7 | 0 | 3 | 0 | 3 | 1 | 0 | 0 | 9 | 7 | 7 |
| 14 | d4 | 3 | 12 | 12 | 0 | 0 | 0 | 0 | 0 | 0 | 12 | 12 | 12 |
| 16 | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 1 |
| 25 | e5 | 1 | 10 | 0 | 0 | 0 | 0 | 0 | 10 | 6 | 15 | 7 | 12 |
| 2e | ee | 12 | 106 | 0 | 15 | 3 | 6 | 2 | 80 | 50 | 227 | 91 | 133 |
| 3f | — | outside-overlap | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |

Reading:

* **At the level of the 2,867 declared vanilla seeds:** 30 are chunk-identical
  (the old rule), 781 more are identical over their whole decoded region, 80 have
  ≥ 64 identical bytes from the entry and 130 have ≥ 16 — so **1,021 of 2,867 seeds
  (35.6 %) are still valid where vanilla put them**, 28.3× what the 4 KiB rule
  allowed. Of the remaining 1,846, 414 were found intact at another address (E7),
  223 by a unique head match (E8), and **1,209 have no evidence at any length and
  were dropped.**
* **$C1 and $C2 transfer well even though their blocks differ.** $C1: 378 of 733
  seeds (52 %) are still byte-identical over their decoded region or a ≥16 B head;
  another 69 moved intact elsewhere. $C2: 260 of 434 (60 %) in place, 52 moved.
  The 4 KiB rule saw 0 in both banks — the patch edits routines in place, it does
  not touch most of the block.
* **$C3 is the real rewrite.** 1,149 seeds, and **nothing survives at its own
  address** (E1–E4 all 0; 1,145 have different entry bytes). 215 of its routines
  were re-anchored intact and 115 by a unique head match, leaving **819 seeds with
  no evidence at all** — the single biggest hole in the transfer. Those re-anchors
  are how bank $C3 goes from 0 valid seeds to 247 entries and 722 nodes in t6
  (1,537 in t7).
* **$EE is a relocation story**: 106 seeds, only 24 still valid in place, 50 found
  intact at other addresses.
* **$D4 is the only bank where the old rule was already complete** (12/12 chunk
  identical), exactly as `docs/research/58` §3 found.
* The 28 untouched banks contribute almost nothing here because the vanilla
  analysis declares no entries in them — 32 chunk-identical addresses in total.

`per_bank_nodes.tsv` adds node and instruction totals per bank for vanilla, t6 and
t7. Warning about that file: the instruction column is a sum over nodes *including*
the ×4 alias expansion and overlapping nodes, so it describes shape, not program
size — e.g. vanilla bank 00 shows 1.72 M instruction-node units against t7's 157 k
because the hack's edited bank-0 routines terminate their blocks much earlier.

## 7. The re-anchoring, and why its matches are real

32 B-or-longer byte strings from broken vanilla entries were searched across the
whole 4 MiB hack image; a hit is only accepted when it occurs **exactly once**
(2 cases were rejected as ambiguous, 2,424 as absent). The result is systematic,
not noise (`stats.txt` §3): only **24 distinct displacement values**, and the
landing bank equals the source bank in every case.

```
delta (hack_offset - vanilla_offset)   count   vanilla range            coverage
        +1                              x170   $025723-$034732
       -82                              x142   $01c9a2-$01fcac
       +13                               x76   $00a03a-$00d4cc
        +2                               x67   $2e20b3-$2eae75
       +95                               x32   $0351b9-$0378fa
      +144                               x32   $039d5e-$03b145
      +150                               x31   $03b3c6-$03ef21
       +33                               x30   $02bbb4-$02e806
source physical bank: {'00': 76, '01': 202, '02': 77, '03': 247, '25': 6, '2e': 67}
landing physical bank: {'00': 76, '01': 202, '02': 77, '03': 247, '25': 6, '2e': 67}
```

A hundred and seventy routines sitting exactly one byte later than vanilla, inside
one contiguous span, is the signature of a single byte inserted early in that
region — a block shift, which is what a patch assembler does when it grows code in
place. Same for the −82 and +13 groups.

Two verbatim checks, re-read from the ROMs by `tools/spotproof.py` (output saved
to `spotproof.txt`, which covers all seven classes):

```
[E7_relocated] sub_C0A047  vanilla $c0:a03a  origins=N_node  run=0B  chunk=differs
  vanilla @ 0x00a03a: [bytes removed]
  hack    @ 0x00a03a: [bytes removed; equal over the match length]
  relocated to $C0:a047 = offset 0x00a047, 128 B matched uniquely
  vanilla body: [bytes removed]
  hack    body: [bytes removed; equal over the match length]
  equal over the match length: True   occurrences of that string in the hack: 1
```

The vanilla entry bytes at `$C0:A03A` are different code; the whole 128-byte body
lives 13 bytes later and nowhere else in the image.

```
[E8_reloc_head] sub_C0D6BC  vanilla $c0:7fbf  origins=N_node+S_seed  run=0B  chunk=differs
  vanilla head: [bytes removed]
  hack    head: [bytes removed; equal over the head]
  equal over the head: True  occurrences of that head in the hack: 1  equal over 64 B: False
```

That is the moved-*and*-edited case the E8 tag exists for: 32 bytes of head match
uniquely at `$C0:D6BC`, and the body past the head does not match — which is why
t7 is reported separately instead of being folded into the recommended surface.

## 8. Honest limits

* **Node counts are not proof of correctness.** Nothing here ran the game. Byte
  identity proves the bytes at an address are the vanilla bytes; it does not prove
  the hack still calls them, nor that the vanilla ABI facts (entry/exit widths)
  still hold where the *callers* changed. A rung built on this must still pass the
  co-sim gate before it means anything behavioural.
* **`E2_envelope` is not uniformly strong.** Envelope lengths: min 4, p25 16,
  median 35, p75 72, max 995 bytes; 88 of the 1,134 are ≤ 7 bytes (a one-instruction
  node plus the 4-byte tail slack), i.e. for those 88 the claim reduces to "the
  entry instruction is identical". 867 of 1,134 have ≥ 16 bytes.
* **E5/E6 without a unique match are dropped, not forgiven** (2,029 addresses,
  of which 1,209 are declared vanilla seeds — 819 of them in bank $C3). They are
  the honest "uncertain" bucket the brief asked for and they are listed in
  `transfer_table.tsv` with their byte numbers.
* **t7's 397 `E8_reloc_head` entries are a measurement, not a recommendation.**
  A 24-byte match is enough to be interesting and not enough to be safe; they are
  in `symbols_hack.toml` under one tag so they can be filtered out in one pass.
* **No ABI/dispatch facts, no WRAM routines, no interrupt four-width rooting**
  (§4 items 4 and 5). The 435→8,689 growth therefore comes from entry points only.
* **Both emitted trees were generated with `--no-link-closure-check`** (the emitter
  flag the first rung used). Closure was verified afterwards with the standalone
  checker and is clean (§1), so the flag hid nothing.
* **The vanilla reference is analysis-only.** Running the *emitter* on the vanilla
  cfg set crashes on the analyzer —
  `AssertionError: address $03:0000 is not in a HiROM ROM window`
  (`logs/vanilla_control.log`) — in a vanilla node, not in anything this analysis
  produced; the hack rungs t6/t7 emit clean. That looks like a genuine
  vanilla-side emitter defect worth its own ticket.
* 5 of the 2,172 t6 entries carry a human name; the rest are the repo's
  `sub_<BANK><ADDR>` mint, because nearly all vanilla symbol names are themselves
  of that form. Relocated entries are named after their *hack* address and keep
  the vanilla address in the evidence comment.

## 9. Exact commands (reproduce from scratch, ~2 min)

```bash
cd <tree>
export SNESRECOMP_NATIVE_ANALYZER=<tree>/romhack-exp/bin/snesrecomp-analyze
A=<tree>/romhack-exp/analysis1

# 1. vanilla analysis reference (repo cfg minus its 121 ram_routine lines)
#    this is the exact strip + annotated header that vanilla_cfg/bank7e.cfg now carries
mkdir -p $A/vanilla_cfg && cp romhack-exp/repo_inputs/port/recomp/* $A/vanilla_cfg/
grep -v '^[[:space:]]*ram_routine' $A/vanilla_cfg/bank7e.cfg > $A/vanilla_cfg/b7.tmp
{ printf '%s\n' \
  '# analysis1 deviation: the 121 `ram_routine` lines of the repo bank7e.cfg were' \
  '# removed for every run in this directory (vanilla control and hack tiers).' \
  '# Reason: the native analyzer on <build-host> aborts on them - "load cfgs: ram_routine' \
  "# 7E72D5: appended blob at ROM offset 0x400000 is outside the cart mapping's ROM" \
  '# window" (logs/vanilla_control.log). They are runtime WRAM snapshots, so no ROM' \
  '# byte test can justify transferring them to the hack either.' ; \
  cat $A/vanilla_cfg/b7.tmp ; } > $A/vanilla_cfg/bank7e.cfg
rm $A/vanilla_cfg/b7.tmp
python3 external/snesrecomp/tools/v2_analyze.py --rom vanilla/ff3_us_v1.1.sfc \
  --cfg-dir $A/vanilla_cfg --manifest $A/vanilla_control_manifest.json --all-cfg-roots
#   -> analysis: 7819 roots -> 15545 exact variants, 244442 edges

# 2. classify every vanilla entry against the hack's bytes, write the rung cfgs
python3 $A/tools/xfer.py            # -> transfer_table.tsv, per_bank_transfer.tsv,
                                    #    evidence_summary.tsv, symbols_hack.toml, recomp_t1..t7

# 3. measure every rung (t0 = minimal cfg, plus the rung cfgs)
bash $A/tools/run_tiers.sh          # -> manifests/t*.json, summary.txt

# 4. quality reports
python3 $A/tools/report.py          # -> stats.txt, per_bank_nodes.tsv
python3 $A/tools/spotproof.py       # -> spotproof.txt (verbatim bytes)

# 5. generate the program with the v2 emitter and check it links
python3 external/snesrecomp/tools/v2_emit.py --rom romhack-1.7.sfc \
  --cfg-dir $A/recomp_t6 --out-dir $A/emit_t6 \
  --cfg-roots --instruction-blocks --region-paced --aot-resume --no-link-closure-check
python3 external/snesrecomp/tools/check_link_closure.py $A/emit_t6
#   (same two commands with t7 for the weak-relocation rung)
```

`logs/` keeps each command's own stdout/stderr, including
`logs/rung2_recheck.log`, which shows `v2_analyze.py` reproducing the published
435-node rung-2 result from `romhack-exp/rung2/recomp` — the check that makes this
table and that one comparable.

## 10. Files

| file | contents |
|---|---|
| `WORKLOG.md` | this record |
| `recomp_t1/` … `recomp_t7/` | the hack cfgs; every `func` line preceded by its evidence comment |
| `recomp_t*/classes.tsv` | entries per evidence class, per rung |
| `symbols_hack.toml` | 2,569 transferred symbols (rung t7), one `note = "ev=…"` per entry |
| `transfer_table.tsv` | 4,602 candidate addresses × class, run length, envelope, origins, relocation, name, source cfg line |
| `per_bank_transfer.tsv` | the §6 table |
| `per_bank_nodes.tsv` | nodes/instructions per bank: vanilla vs t6 vs t7 |
| `evidence_summary.tsv` | candidate, class, origin, relocation and rung counts |
| `stats.txt` | envelope distribution, placement coverage, relocation geometry, t7 node attribution |
| `spotproof.txt` | verbatim byte comparisons for all seven classes |
| `summary.txt` | rung ladder with measured node counts |
| `manifests/t*.json` | the measured programs (analyzer manifest, same contract the emitter publishes) |
| `emit_t6/`, `emit_t7/` | generated C trees (224 / 234 translation units, 0 dangling) |
| `vanilla_cfg/`, `vanilla_control_manifest.json` | the vanilla analysis this transfers from |
| `tools/xfer.py` `run_tiers.sh` `report.py` `spotproof.py` | the pipeline |
| `logs/` | stdout/stderr of every step, including the two failures described above |

## 11. Next rung, in the order that pays

1. Carry the vanilla ABI facts whose callee address is now proven (`exit_mx_*`,
   `indirect_dispatch` where the table bytes are identical) — the largest known
   correctness gap in t6 and a prerequisite for trusting the emitted code, not just
   its size.
2. Re-derive $C3 from the hack itself: 1,149 dead seeds and one wholly rewritten
   bank is where no amount of transfer will reach, and its 247 entries came only
   from relocation. Its own entry points need a fresh pass (the analyzer's
   `--all-cfg-roots` output over $C3 gives the candidate set).
3. The 2,029 unproven addresses: try anchored re-anchoring — match a vanilla body
   against the hack *allowing* an interior edit (anchor on the call-site bytes of
   proven callers instead of the body).
4. Interrupt handlers at four widths, once the rung is fed through `symbols.toml`
   like the project's own regen path.
5. Only then: co-sim a rung-t6 build against the interpreter and see whether the
   interpreted share behaves the way 55.9 % of vanilla coverage suggests.

---

## Appendix B — `summary.txt` (rung ladder)

rung	func_lines	nodes	roots	aot_eligible	lle_only	banks
t0	0	371	9	357	14	9
t1	30	435	93	421	14	13
t2	811	2340	1806	2117	223	22
t3	891	2604	1972	2267	337	23
t4	1335	3583	2921	3049	534	25
t5	1497	3929	3255	3254	675	29
t6	2172	6124	5441	5364	760	36
t7	2569	8689	6706	7451	1238	39

---

## Appendix C — `stats.txt`

== 1. envelope lengths behind the E2_envelope class (bytes, incl. the 4-byte tail slack)
  E2 addresses with a recorded envelope: 1134
  min 4  p25 16  median 35  p75 72  max 995
  envelope     0..7     B :    88
  envelope     8..15    B :   179
  envelope    16..63    B :   543
  envelope    64..255   B :   271
  envelope   256..4095  B :    53
  envelope  4096..1073741823 B :     0

== 2. do transferred entries materialise as nodes? (rung t6 and t7 manifests)
  E1_chunk       addresses    32   materialised as a node: rung t6    32 (100.0 %), rung t7    32 (100.0 %)
  E2_envelope    addresses  1134   materialised as a node: rung t6  1134 (100.0 %), rung t7  1134 (100.0 %)
  E3_head64      addresses   169   materialised as a node: rung t6   169 (100.0 %), rung t7   169 (100.0 %)
  E4_head16      addresses   162   materialised as a node: rung t6   162 (100.0 %), rung t7   162 (100.0 %)
  E5_head4       addresses   109   materialised as a node: rung t6    46 (42.2 %), rung t7    48 (44.0 %)
  E6_broken      addresses  2317   materialised as a node: rung t6    33 (1.4 %), rung t7   424 (18.3 %)
  E7_relocated   addresses   675   materialised as a node: rung t6   675 (100.0 %), rung t7   675 (100.0 %)
  X_outside      addresses     4   materialised as a node: rung t6     0 (0.0 %), rung t7     0 (0.0 %)
  t6 manifest: 6124 nodes, 5441 roots
  t7 manifest: 8689 nodes, 6706 roots

== 3. relocation geometry (unique 32+ byte body matches)
  distinct delta values: 24; total relocated: 675
  top deltas (hack_offset - vanilla_offset):
           +1  x170  vanilla range $025723-034732  (span 61456 B, 0 % of the range)
          -82  x142  vanilla range $01c9a2-01fcac  (span 13067 B, 1 % of the range)
          +13  x76  vanilla range $00a03a-00d4cc  (span 13459 B, 1 % of the range)
           +2  x67  vanilla range $2e20b3-2eae75  (span 36291 B, 0 % of the range)
          +95  x32  vanilla range $0351b9-0378fa  (span 10050 B, 0 % of the range)
         +144  x32  vanilla range $039d5e-03b145  (span 5096 B, 1 % of the range)
         +150  x31  vanilla range $03b3c6-03ef21  (span 15196 B, 0 % of the range)
          +33  x30  vanilla range $02bbb4-02e806  (span 11347 B, 0 % of the range)
          -91  x23  vanilla range $016b44-018d73  (span 8752 B, 0 % of the range)
          -42  x17  vanilla range $0194a7-019c9b  (span 2037 B, 1 % of the range)
         -129  x8  vanilla range $01ab64-01b681  (span 2846 B, 0 % of the range)
         +164  x8  vanilla range $02e9d6-02faa5  (span 4304 B, 0 % of the range)
  source physical bank: {'00': 76, '01': 202, '02': 77, '03': 247, '25': 6, '2e': 67}
  landing physical bank: {'00': 76, '01': 202, '02': 77, '03': 247, '25': 6, '2e': 67}
  landed in the hack's extra MiB (idx >= 48): 0

== 4. rung t7 node attribution by the evidence class of the seed that produced it
  E2_envelope                  2606 nodes
  E7_relocated                 2291 nodes
  (discovered, no seed)        1684 nodes
  E8_reloc_head                1285 nodes
  E3_head64                     388 nodes
  E4_head16                     345 nodes
  E1_chunk                       90 nodes

== 5. rung ladder
  t0     nodes    371 roots     9
  t1     nodes    435 roots    93
  t2     nodes   2340 roots  1806
  t3     nodes   2604 roots  1972
  t4     nodes   3583 roots  2921
  t5     nodes   3929 roots  3255
  t6     nodes   6124 roots  5441
  t7     nodes   8689 roots  6706
  vanilla reference (same analyzer, the repo's own cfg, no ram_routine lines):
  vanilla nodes 15545 roots 7819

== 6. program size per physical bank (nodes / variants, AOT instructions)
  phys_idx	van_nodes	t6_nodes	t7_nodes	van_insns	t6_insns	t7_insns	t7_over_van_%
  00	1757	1259	1505	1723253	118215	156885	9.1
  01	4500	1968	3210	148708	50294	88454	59.5
  02	2954	1704	1852	69033	40722	45045	65.3
  03	5527	722	1537	97051	10968	28024	28.9
  05	23	16	16	2303	1190	1190	51.7
  14	55	48	48	1664	1440	1440	86.5
  16	1	2	2	1	2	2	200.0
  25	57	56	56	2705	3916	3916	144.8
  2e	671	313	401	68866	27465	36588	53.1
  30	0	1	6	0	69	168	-
  34	0	0	4	0	0	72	-
  35	0	2	10	0	85	368	-
  36	0	9	11	0	363	429	-
  3f	0	24	31	0	487	622	-
  ALL	15545	6124	8689	2113584	255216	363203	17.2
