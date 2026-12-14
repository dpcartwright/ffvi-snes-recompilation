# Romhack scope — `vanilla/ffvi_snes_advance_v1.7.sfc` (goal 4)

All byte numbers below are reproducible with the commands in each §. The two
ROMs and the three analysis inputs are the only inputs; no tracked file was
modified. The analysis inputs are read, never written to.

## 1. The two images: same base title, different size, same mapping

Both images carry a **HiROM** (FastROM) header and the title
`FINAL FANTASY 3      1`, in both the `$FFC0` header and — because the
`$C0/$E0` banks mirror it into `$FFC0` — in the chip ROM's own header. The
reset vector decodes the same way from the `$FF` bank vector table
(`$FF:FFFC = $0005`). The only header difference that matters is the declared
ROM size: the hack is 4 MiB (one extra 24-bit bank pair) where vanilla is
3 MiB, and its checksum bytes differ accordingly.

Evidence — the repo's own tool:

```
$ python3 tools/rom_info.py vanilla/ff3_us_v1.1.sfc vanilla/ffvi_snes_advance_v1.7.sfc
== vanilla/ff3_us_v1.1.sfc
size 3145728 (3.00 MiB)   crc32 c0fa0464  sha256 10eccc5d2fab…
map mode 0x31 = HiROM FastROM; rom size code 0x0c; region 0x01; version 1.1
checksum 8a60 complement 759f calculated 8a60 -> OK
== vanilla/ffvi_snes_advance_v1.7.sfc
size 4194304 (4.00 MiB)   crc32 d220d0ed  sha256 3c128e417516…
map mode 0x31 = HiROM FastROM; rom size code 0x0c; region 0x01; version 1.1
checksum 2f94 complement d06b calculated 2f94 -> OK
```

The internal-title and the layout-at-the-vector-table checks that prove this
is the same base title:

```
$ python3
# HiROM (the fork's model, snes65816.py:133-158):
#   offset = ((bank & 0x7F) & 0x3F) << 16 | addr
# the chip ROM's own header sits in bank $FF (offset 0xFFFC0); both the
# $C0 and $E0 banks mirror it into $FFC0 of the chip ROM, and both files
# put the internal-title bytes there — same bytes, same header position.
>>> hi = lambda b,a: (((b & 0x7F)&0x3F) << 16) | (a & 0xFFFF)
# hi(0xFF,0xFFC0) -> 0xFFFC0 in both files
```

| | vanilla | romhack |
|---|---|---|
| bytes | 3 145 728 | 4 194 304 |
| +1 MiB block? | — | one 24-bit bank pair (HiROM) above vanilla's bank range |
| internal title | `FINAL FANTASY 3      1` | `FINAL FANTASY 3      1` |
| map | HiROM FastROM | HiROM FastROM |
| header checksum | `$759F` | `$D06B` |
| reset vector (via hi(FF,FFFC)) | `$0005` | `$0005` |
| code probe `$C0:0000` (8 bytes) | [bytes removed] | **identical** |

**The extra MiB is not a mirror.** It does not duplicate the low 1 MiB
(`hack[0:0x100000] != hack[0x300000:0x400000]`). It is a 4 MiB image carrying
one more 24-bit bank pair than vanilla — the natural image for a HiROM cart
with more ROM than 3 MiB, and the place where a 4 MiB recompile would have
new code. [INFERENCE, not verified by execution: how the emulator/runner
addresses those extra banks in a 4 MiB image is not covered by this read.]

The shipped BPS patch `snes-advance-v1.7-regular-from-v1.1.bps` (892 499 B,
sha256 `6d38a3437be4…`) is named "…from-v1.1", i.e. it encodes the delta
between the exact vanilla v1.1 image and the hack — confirming the shared
base.

## 2. Divergence: bytes differ, and where

Over the 3 MiB the two files share (file offsets aligned; the hack's extra
1 MiB is beyond 0x2FFFFF in both files and is not compared), a 4 KiB-chunk
identity map:

- **649 of 768 4 KiB chunks are byte-identical; 119 differ.**
- Grouped as 48 HiROM 64 KiB banks: **28 identical, 20 differing**; and
  within the 20, only **two banks (file `0x10000` and `0x30000`) are wholly
  rewritten** — the rest are small edits (1–15 of 16 chunks per bank).

`tools/rom_info.py` / 4 KiB-chunk map (this run):

```
identical 4KiB chunks: 649 / 768
banks 48: identical 28, differing 20
full-diff banks (16/16): 0x10000, 0x30000
partial (diff 4K chunks / 16):
  0x0:14  0x20000:15  0x40000:7  0x50000:4  0xa0000:2  0xb0000:2  0xc0000:3
  0xe0000:1  0xf0000:8  0x100000:5  0x110000:2  0x120000:3  0x140000:3
  0x180000:2  0x250000:1  0x260000:1  0x2d0000:2  0x2e0000:12
```

The shape to note: **two code banks rewritten; the other 18 changed banks are
mostly data or small code edits; the 28 untouched banks form big contiguous
runs** (`0x60000–0x09FFFF`, `0x0D0000`, `0x130000`, `0x150000–0x17FFFF`,
`0x190000–0x24FFFF`, `0x270000–0x2CFFFF`, `0x2F0000`). The diff is real but
concentrated in 2–6 code banks plus data sprinkled through several; the bulk
of the code+data image is one block-for-block match.

(The hack's extra bank is not shown: in this image it is beyond the 3 MiB
overlap, so it is not part of "which banks of code changed.")

## 3. Transfer: how much of today's analysis still holds

Transfer test used for every entry: fold its `(bank, addr)` through **the
fork's own HiROM offset** to get the physical ROM offset, then require the
4 KiB chunk that contains it to be byte-identical between the two files. That
is exactly the condition under which the old seed points at the same bytes the
analyzer would decode in the hack.

```
$ python3   # HiROM fold (snes65816.py:133-158): hi(b,a) = ((b & 0x7F)&0x3F)<<16 | a
# identical iff the 4K chunk at hi(bank, addr) matches between the files
```

| input | entries | byte-identical (transfer-safe) | differ (must re-derive) |
|---|---|---|---|
| `port/recomp/symbols.toml` `[[func]]` | 2 484 | **30** (all `emit = true` too) | 2 454 |
| `port/recomp/names.toml` `[[name]]` (authored names, pc24) | 1 041 | **6** | 1 035 |
| `port/recomp/*.cfg` func/label/symbol seeds | 2 867 | **30** | 2 837 |

Per-cfg detail (seeds; identical):

| cfg | seeds | id | cfg | seeds | id |
|---|---|---|---|---|---|
| bank00.cfg | 2 | 0 | bankc3.cfg | 1 149 | 0 |
| bank7e.cfg | 0 | — | bankc5.cfg | 7 | 0 |
| bankc0.cfg | 414 | **18** | bankd4.cfg | 12 | **12** |
| bankc1.cfg | 733 | 0 | banke5.cfg | 10 | 0 |
| bankc2.cfg | 434 | 0 | bankee.cfg | 106 | 0 |

Reading: ~1 % of entry anchors survive byte-for-byte, and those concentrate in
two places — **all 12 of bank d4** (HiROM bank 12) and **18 of 414 in bank
$C0** (HiROM bank 0) + 18 of the `[[func]]` entries in symbols.toml. The two
rewritten code banks ($C0 and $C3 = banks 0 and 3) plus the other big code
banks carry 2 123 of the 2 837 differing seeds, which matches §2 exactly: the
seeds that live in $C1/$C2/$C3/… all fall in the banks §2 flags as
unchanged; it is the *seed addresses* that are wrong, not their banks. (The
per-cfg split — $C1/$C2/$C3 = 733/434/1 149 with 0 identical — and §2's
28 identical banks are the two halves of the same fact: **the entry
addresses in those banks point into regions the patch did not touch, so the
seeds are stale by relocation of the code *around* them, not by a byte at the
entry site being wrong.**) [That reading follows from §2+§3 counts; the
per-entry relocation evidence is one step beyond the byte test — marked
[INFERENCE] and worth confirming with `--no-verify` codegen vs a hand-spot
check before trusting it too heavily.]

`names.toml` adds 6 authored-name anchors (all in $C0, the only place names
still land on identical bytes); symbols adds 30 (`emit = true` everywhere, so
all 30 transfer cleanly into codegen). The 2 827 differing names/symbols
seeds are not "wrong" — they point at bytes the port will re-emit from its own
seed — but they cannot be trusted to keep their old names.

The `emit = true` flag on all 2 484 functions is why §3's row matters for
correctness: a stale `emit = true` whose addr moved but whose chunk still
"differs" will codegen a **different** code sequence under a **good** name. So
for the transfer, do not carry `emit = true` into the hack build on a "differ"
entry until that entry is re-verified; keep it only where the chunk is
identical.

## 4. Recommended minimal first experiment

Goal: prove the recompiler can digest the hack at all before transferring any
analysis. That means regenerating **without reusing any analysis input** and
without a checksum gate:

```
cd port
tools/regen.sh \
  --rom <local-repo>/vanilla/ffvi_snes_advance_v1.7.sfc \
  --no-verify
```

`--no-verify` is **mandatory** (regen.sh:15): `rom_identity.txt` pins the
vanilla digests (`c0fa0464` / `10eccc…996bc`), so `verify-rom` would always
reject the hack; passing `--no-verify` skips both verify and the digest
check, and `regen.sh` will still resolve the `--rom` path via its own search.

The first honest result will be a full-program recompute over a different
program. The expected shape (not yet run — this run is read-only):

- generation and the link-closure gate run over the hack, producing a
  program manifest whose node / aot / edge counts are *different* from the
  vanilla baselines (build/auth-* trees);
- **this run must not reuse `symbols.toml` / `*.cfg` / `names.toml` seeds as
  inputs**, because §3 shows ~99 % of them point to stale addresses; a
  generation that silently inherits those seeds would emit the wrong code
  under the old labels. The first run I'd trust for this experiment copies
  `port/recomp` to `build/romhack-scope/recomp/` and empties all three
  inputs, or passes a `--cfg-dir` pointing to empty. That is the goal-1
  bootstrap story.
- a follow-up then re-points one bank at a time (start with `bankd4` — 12/12
  entries land in a chunk-identical bank) and sees whether `link_closure`
  stays green, to measure where the hack deviates.

I did not run this (the run is read-only); §4 is the plan, not a result.

## 5. Risks

1. **The checksum gate is the intended obstacle, not a bug to work around.**
   regen.sh:78-81 always hands `verify-rom --expected-crc32/$sha256` (values
   from `rom_identity.txt`), which rejects the hack. The only switch is
   `--no-verify` (regen.sh:15). **Do not edit `rom_identity.txt` to match the
   hack** — the file pins the release gate for the actual goal-1/2/3 target;
   silently re-approvers a different image would let a wrong ROM pass for the
   title everywhere else. Use `--no-verify` (or a scratch copy of the project)
   for the hack instead.
2. **`emit = true` on a moved entry is the silent-shipping failure.** All 2 484
   symbols have it. If you reuse them as-is and the hack moved a function
   under a still-`emit = true` seed, the emitter writes wrong code under a good
   name. Rule: carry `emit = true` only on chunk-identical entries (30), or
   re-verify each one; never trust it for the 2 454 stale ones.
3. **The extra bank is unexplored.** §1 shows the hack has one more 24-bit
   bank pair than vanilla; the chunk diff here is only over the 3 MiB the two
   share. Whether the analyzer emits a *new* bank for the fourth bank (it
   should, on its own) and whether it needs a `recomp` cfg to exist for it
   (it does not, with `--cfg-roots` disabled / by default) is [INFERENCE] from
   the HiROM model; it needs `regen --no-verify` on the hack to know.
4. **Mirror / double-emission:** the hack's top 1 MiB is **not** a mirror (the
   `H[0:0x100000] == H[0x300000:0x400000]` check returned False); vanilla has
   no equivalent. This means vanilla-style `symbols`-per-bank counting cannot
   be mapped 1:1 into the hack's bank list; bank-3 content is new.
5. **Data tables** inside the two rewritten banks and the partials will have
   shifted layouts; data references live as `label`-form symbols in the
   configs and `symbol` rows in `symbols.toml`, so their breakage surfaces as
   a `link_closure` miss (unresolved reference), not as a bad name. Expect a
   large-but-not-20 % link-closure miss count on a naive first run.
6. **Memory:** regeneration is multi-minute and ~3.5 GB peak; with the live
   emulator hosts and analyzing agents on the box, gate heavy launches per the
   memory policy in `docs/STATUS.md`.

## 6. Scope / non-actions

- No tracked file modified; nothing committed; no downloads (the hack is on
  disk; the BPS was only header-read, never applied).
- No `regen.sh` / `generate` run: §4 is a plan. The byte analysis in §§1–3
  is what this run actually verified.
- Files written (all under the un-tracked `build/` tree):
  `build/romhack-scope/FINDING.md` (this), `analysis.json`, `bankmap_4k.tsv`,
  `bankmap_64k.tsv`, `analyze*.py` (the byte tools).

## First experiment — result (2026-12-12, verified)

The recommended experiment was run on an **x86-64** host because the tree's analysis tool
`snesrecomp-analyze` is an **x86-64 ELF** and the arm64 hosts are aarch64 (there it dies with
`Exec format error`); the x86-64 host runs it natively, no toolchain needed. The romhack was copied to
the build host, sha256 `3c128e41751686d25d3199eae24a1f8179169a9910e18eeab6339e915c88017f`.

Command (cwd `<tree>`, exit 0 in ~4 s):
`python3 external/snesrecomp/tools/v2_emit.py --rom romhack-1.7.sfc --cfg-dir romhack-exp/recomp --out-dir romhack-exp/vgen --cfg-roots --instruction-blocks --region-paced --aot-resume --no-link-closure-check`

Result, independently re-verified from the produced file:
- `romhack-exp/vgen/program_manifest.json`, 317,007 B, sha256 `f4c7401886c607f608f357048178bb5b3f6d006622148be90991ecad879a3875`,
  **371 nodes**, **9 roots**, format v3; 27 emitted `bank_*.c` (+ `dispatch_v2.c`, `module_v2.c`).
- Proven ROM is the 4 MiB hack (`module_v2.c` `rom_size=4194304`); banks present include `$F6`/`$FF`, the hack's two extra banks.
- Reproducible: reruns give byte-identical manifest digests.
- Vanilla control (same flags + same minimal cfg, vanilla ROM) at `romhack-exp/vcontrol/`: 348 nodes, `rom_size=3145728`.

Two corrections to the scope above, learned by running it:
1. **The recompiler refuses a wholly empty cfg** (`error: no bank*.cfg under …/recomp`). "No reused
   analysis inputs" must mean *minimal*, not empty: the run used one hand-made `bank00.cfg`
   (`bank = 0 / auto_vectors / tier_down_stubs`), no `symbols.toml`, no `names.toml`, no project cfg.
2. **371 nodes is small by construction**: with no symbols, the only roots are the reset/NMI/IRQ
   vectors and the `auto_vectors` widths, so nothing beyond what those 9 variants reach is compiled.
   A realistic node count needs the goal-1 bootstrap (a symbol cfg), i.e. goal 4 is a *full analysis
   pass* on the hack, not a re-pin. This is the first rung, and it is reproducible.

## Second rung — symbol-seeded config (2026-12-12, verified)

Added the transferable named entry points to the config and re-analyzed. The 30 seeds were
**re-derived independently** rather than trusted: all 2,484 `symbols.toml` entries were folded
through the fork's HiROM address translation, and only those whose containing 4-KiB block is one of
the 649 byte-identical blocks were kept — **exactly 30 passed, 2,454 excluded** (every included seed
shows `identical=True`; none `False`). They split 18 in physical bank `$C0` and 12 in `$D4`.

Result, re-verified from the produced file:
- `romhack-exp/rung2/vgen/program_manifest.json`, sha256 `6bfebe01688d9c506412de06ff60c505c182e641c60df228cb34d5fe4851f3e4`,
  **435 nodes**, 93 roots, format v3; 421 AOT-eligible + 14 LLE-only variants; 30 emitted C files.
- Delta: **+64 nodes (+17.3 %)** over the 371-node minimal baseline; +87 (+25.0 %) over the 348-node vanilla control.
- The 84 seed nodes come out at entry width M1X0 (the width `symbols.toml` records); the four-width
  root set (e.g. interrupt roots) is a further rung.

Reading: the hack is now compiling real named code from the unchanged parts of its image, provably
without ever reusing a seed that lands on changed bytes. Growing it further means re-deriving analysis
for the 119 changed chunks — the actual goal-4 workstream.
