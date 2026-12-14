# 41 · Who writes the `$7E:985C`–`$7E:98B3` cluster — the item menu's BG1-vscroll HDMA table

> **Scope note, 2026-12-06:** the dump pair this document analyses is **unreproducible** and the artifact has been
> withdrawn as gate evidence (`docs/research/42` §20–§21). What is *not* in question is the writer inventory — the
> four `STA absolute-long,X` sites at `$7E:9849`, the exact 30-field extent, and the demonstration that the static
> literal-operand scan cannot find that class of write. Those are structural facts about the ROM and about our
> emitted code, and they stand. What is in question is only whether the run that produced the 65 differing bytes
> ever happened as recorded: our faithful reproductions of its logged configuration (identical binaries, zeroed
> SRAM, identical key bindings, stride 50 and 200, 690k frames) never open the item page, and every reproducible
> configuration with the scroll live shows this region **byte-identical**.

**Date:** 2026-12-05 · **Author:** a delegated scout · **Trigger:** the cp 3368 persistent WRAM split, doc `39-cosim-divergence-cp3368.md` §3–§5 and doc `39b` .
**Discipline:** **static analysis only.** No guest launched, no compile, no `tools/cosim.sh`, no `tools/aot-trial.sh`, no process started. Reads only; the single file written is this one. Every number below is an **offset, count, PC (`bank:offset`), `file:line`, opcode mnemonic or verdict** — there are no ROM byte sequences, no hex dumps of ROM/RAM and no copied listings in this document; where the reasoning needed byte values, the comparison happened inside a throwaway script outside the repo and only the resulting addresses are reported.
**Doc numbering:** `docs/research/40-*` does **not** exist on disk (this tree's research docs stop at `39b`), so writing `41` collides with nothing. Confirmed with `find $R/docs -name "4[0-9]-*"` (empty).

### Build identity / population (house rule)

| thing | identity |
|---|---|
| corpus scanned | `authority/ff3_us_v1.1.authority.json`, 109,824 instructions, `rom_sha256 = 10eccc5d…`, `source_commit = 813013276c952fdd27edcf7b8b86f17291542cbf` — and `git -C external/ff6 rev-parse HEAD` returns **exactly** that commit, so every `file:line` in this doc resolves to the tree that produced the authority |
| dumps compared | `cosim_maskchk_A.bin` / `cosim_maskchk_B.bin`, 131,072 B each, mtime 21:21 (the pair doc 39 analysed); diff reproduced independently here |
| A side (AOT) | `port/build-cosim/FinalFantasyIiiSNESRecomp`, md5 `ebb9322d036fdd7f97c14c1d70fa4772`, mtime 18:03:28 |
| B side (all-LLE) | `build/port-lle/build-cosim/FinalFantasyIiiSNESRecomp`, mtime 18:50:28 — 10 `bank_%02X_%04X_M%dX%d` symbols, i.e. an interpreter (as doc 39 §11 says) |
| manifest | `port/src/gen/program_manifest.json`, 13,820 nodes, mtime 15:14 |

---

## 0. Headline

1. **The writers are found, and they are item-menu presentation code.** `$7E:9849` starts the **item menu's BG1 vertical-scroll HDMA table**. The diverging bytes are the **16-bit value field of 30 consecutive 3-byte HDMA records**, written by **`UpdateTextScroll`** (`external/ff6/src/menu/item.asm:668-714`, authority pc24 **`C38105`**–`C3815E`), which adds a per-frame delta to those fields while the menu text scrolls.
2. **The three store PCs are `C38130`, `C38143`, `C38156`** (all `STA absolute-long,X`, `item.asm:691/699/707`) — 16-bit stores at `$7E:9849+x` for `x = $13, $16, $19 …` i.e. `$985C, $985F, $9862 …`, **stride 3**, 3 stores per pass, 10 passes = **30 stores covering exactly `$985C`–`$98B3`+1**.
3. **No direct-address store to `$985C`–`$98B3` exists** in the whole authority — for any store or RMW opcode, in absolute, absolute-X, absolute-Y, absolute-long or absolute-long-X form (§2 states the query). **All four real writers reach the range only through `base + X`** (`base = $7E:9849`, X ≥ `$13`) — the class the brief said a literal operand scan cannot find. §2.3 lists the modes that remain unscannable.
4. **The divergence is not a value-corruption bug in those routines and not audio.** It is the *accumulated* scroll offset: every one of the 30 fields on the AOT side sits exactly **`0x80` above** the reference, and `0x80` is exactly **8 × the accumulator's own per-cycle quantum of 16** (§5). That is the signature of the accumulator having run a **different number of 3-frame scroll cycles**, i.e. a *guest frame-count / control-flow* difference in the menu session — not of a mistranslated instruction.
5. **Stride-2 is the wrong reading of the pattern; the real structure is stride 3 with a 2-byte written field.** §4 reconciles 57-of-88 byte-for-byte under the correct reading, with no residual.
6. **One mechanism, one subsystem: menu state.** The *other* WRAM site in the same diff, `$0230/$0231`, is also item-menu state — the **saved cursor** written when the B button opens the item option menu (§6). Both diverging sites are written by menu code, by two independent routines. The audio counters cannot be caused *by this cluster*: no audio driver touches either range.
7. **Mask audit (the extra target):** `$0630`–`$0632` **does** have live, direct-address writers — the field main loop, every field frame, from the PPU beam latches (§7.1). `$15D0`–`$15FC` has live *indexed* writers at `$15E9/$15ED` reachable to `$15FB` (§7.2). `$F230`–`$F232` has **zero** direct-address references — it is written by an **`MVN`** whose destination is in Y (§7.3), i.e. by construction invisible to an operand scan.

**Verdict on "one timing difference in the guest's audio-driver interaction explains both the WRAM cluster and the audio counters": NOT SUPPORTED — the writers are item-menu presentation code, not an audio driver.** Detail and the one static caveat in §8.

---

## 1. Method: data shape first

`authority/ff3_us_v1.1.authority.json` has `schema, rom_sha256, instructions[], data_regions[], unknown_source_spans[], provenance`. `instructions[]` rows are `{pc24 ("0x…" hex string), bytes (hex string), source ("file.asm:line")}`; `data_regions[]` is `{start_pc24,end_pc24}`; `unknown_source_spans[]` is `[[pc24, len, {source,text,why}], …]`.

Two throwaway scripts outside the repo did the work:

* `scan.py` — decode each instruction's opcode through a full 65816 table (mnemonic → addressing mode → length), then range-test the operand.
* `scan2.py` — same, over the **buffer window** `$981F`–`$9A1E` rather than the cluster window, which is what surfaced the writers as `base + X` stores.
* `nm` over the two built binaries for the emitted-node check.

All arithmetic used Python `int(x,16)` on the authority's hex strings — **no shell hex conversion anywhere**, so the `mawk`-without-`strtonum` trap that produced doc 39's §8.4 error cannot have bitten this doc. The dump diff was recomputed with a plain Python byte walk (65 differing offsets, matching doc 39/39b).

`$7E:9849` is **named**: it is the base of the item menu's BG1 vertical-scroll HDMA table (`external/ff6/src/menu/item.asm:319` `ItemBG1VScrollHDMATbl`, loaded to `$7e9849` by `LoadItemBG1VScrollHDMATbl`, `item.asm:276`). The disassembly gives the *buffer* only a base symbol (`w7e981f`, `ram_res $0200` at `btlgfx_ram.inc:1057`) — a second, unrelated structure that shares the window — so the region has two names in the tree and neither is the byte range the brief asked about. Doc 39's grep for `985C|98B3|0x985` (and mine, over `docs/ port/ tools/ README.md, the pin file and the specs directory`, case-insensitive) matching nothing is therefore *correct and expected*: **the range is genuinely unnamed; it is the interior of a named table whose base is `$9849`.** Notation alternatives also checked and also empty: `$7E:98xx`, flat-`0x0985C`, `w7e98*` (only `w7e981f` exists), and the ×4 cycle-scaled form the generated C uses (`cpu_region_speed(pc24<<16|adr)` emits values like `0x21854` for `$8615`).

---

## 2. The literal-operand search, and exactly what it does and does not cover

### 2.1 Query that produced the negative

For every one of the 109,824 authority instructions: decode the opcode; if its addressing mode is `absolute`, `absolute,X`, `absolute,Y`, `absolute-long` or `absolute-long,X`, take the little-endian 16-bit operand and test `0x985C ≤ operand ≤ 0x98B3` (and, for the long forms, also record the bank byte). This is a superset of the brief's suggested "look for the `5C 98` … `B3 98` operand pair", because it also catches the indexed forms whose base is in range.

**Result: 9 references, and not one of them is a store.**
* 7 × `JSR abs` and 1 × `JMP abs` (`C0BE7F`, `C19712`, `C19779`, `C197E8`, `C197F3`, `C1987A`, `C1987E`, `EE98E3`). **These are false positives and must be named as such:** for `JSR`/`JMP`/`PEA`/`JML`, the operand is a *code address* resolved with the program bank, so `JSR $989D` inside bank `$C1` calls `$C1:989D` — a ROM code location that merely *shares the number* with WRAM `$7E:989D`. They write no WRAM byte.
* 1 × `LDA absolute-long,X` (`C198B4`, bank `$C1`, `gfx_cmd.asm:1159`) — a **read**, in bank `$C1`, i.e. ROM, not WRAM.

Opcode mnemonics are given in the abstract; the store/RMW set covered was `STA, STX, STY, STZ` and `TSB, TRB, ASL, LSR, ROL, ROR, DEC, INC` in all five modes above.

### 2.2 Why that query would have found a direct writer

If any code wrote `$7E:985C` and up with an absolute-form store, its operand would be one of 88 values in `$985C…$98B3` and would have appeared as a store opcode in the list above. A raw ROM scan (all 3,145,728 bytes, every occurrence of the 16-bit pair for each of the 88 values = 2,098 hits) is consistent: none of the instruction-aligned hits in the cluster range is a store. So the negative is real, not an artefact of the disassembly being partial — the *un-aligned* hits are mid-instruction or data, and the *aligned* ones are the JSR/JMP/LDA rows already listed.

### 2.3 Modes that CANNOT be found by an operand scan — stated explicitly

The following can write `$7E:985C`–`$98B3` and are **not** covered by §2.1 (nor by any literal scan):
* `absolute,X` / `absolute,Y` / `absolute-long,X` with a **base outside the window** (indexed base + index) — **this is the class that actually contains all four writers** (§3). §2.1 catches an indexed store only when *its base* lands in the range.
* `direct page` forms (`STA dp`, `STA dp,X`, `STZ dp`, …) and `(dp,X)`, `(dp)`, `(dp),Y`, `[dp]`, `[dp],Y`, `sr,S`, `(sr,S),Y` — the address is in the direct page or behind a pointer, so nothing in the instruction names `$98xx`.
* stack forms — `PHA/PHX/PHY/PEA/PEI/JSR/RTS/PLA…` land at `$00:0100+S`; unreachable for a target above `$1FFF` in bank `$00`, but reachable in principle if D/S were abused, and in any case not scan-visible.
* **`MVN`/`MVP`** — the move instruction: source and destination addresses are in X and Y, and only the two *bank bytes* are operands. §7.3 shows a live example of exactly this (the `$F120` block). For completeness the whole authority contains **13** `MVN`/`MVP` with a `$7E` bank operand, and none of them targets the `$9849` table.
* indirect long (`JMP [abs]`, `JSL [abs]`) and computed JSR/JMP (`JSR (abs,X)`) — control flow, not data, but they can *reach* writers that themselves use the above forms.

The rest of this document therefore rests on the **second** search, which is the right one for this shape.

---

## 3. The writers, found through the indexed path

### 3.1 Query

Same decoder, but the window is the containing buffer `$981F`–`$9A1E`, and only kernel-store/RMW mnemonics are kept. 105 operand references; **all 27 bank-`$7E` long stores whose base can reach the cluster have base `$7E:9849` or `$7E:984A`** (a ±`0x200`-window scan around the cluster returns 21 sites; a wider `$965C`–`$985B` base scan returns the same set).

### 3.2 Writer PCs (the ones that write *inside* `$985C`–`$98B3`)

| PC (`bank:offset`) | opcode | base | asm `file:line` | routine |
|---|---|---|---|---|
| **`C38130`** | `STA absolute-long,X` | `$7E:9849` | `menu/item.asm:691` | `UpdateTextScroll` |
| **`C38143`** | `STA absolute-long,X` | `$7E:9849` | `menu/item.asm:699` | `UpdateTextScroll` |
| **`C38156`** | `STA absolute-long,X` | `$7E:9849` | `menu/item.asm:707` | `UpdateTextScroll` |
| `C37E9B` | `STA absolute-long,X` | `$7E:9849` | `menu/item.asm:279` | `LoadItemBG1VScrollHDMATbl` |
| `C37EA9` | `STA absolute-long,X` | `$7E:9849` | `menu/item.asm:284` | `LoadItemBG1VScrollHDMATbl` |
| `C37EBE` | `STA absolute-long,X` | `$7E:9849` | `menu/item.asm:293` | `LoadItemBG1VScrollHDMATbl` |
| `C37ECF` | `STA absolute-long,X` | `$7E:9849` | `menu/item.asm:299` | `LoadItemBG1VScrollHDMATbl` |
| `C34E33` | `STA absolute-long,X` | `$7E:9849` | `menu/skills.asm:545` | `LoadSkillsBG1VScrollHDMATbl` |
| `C34E41` | `STA absolute-long,X` | `$7E:9849` | `menu/skills.asm:550` | `LoadSkillsBG1VScrollHDMATbl` |
| `C34E56` | `STA absolute-long,X` | `$7E:9849` | `menu/skills.asm:559` | `LoadSkillsBG1VScrollHDMATbl` |
| `C34E67` | `STA absolute-long,X` | `$7E:9849` | `menu/skills.asm:569` | `LoadSkillsBG1VScrollHDMATbl` |
| `C39526` | `STA absolute-long,X` | `$7E:9849` | `menu/equip.asm:1225` | `LoadEquipBG1VScrollHDMATbl` |
| `C39534` | `STA absolute-long,X` | `$7E:9849` | `menu/equip.asm:1230` | `LoadEquipBG1VScrollHDMATbl` |
| `C39548` | `STA absolute-long,X` | `$7E:9849` | `menu/equip.asm:1238` | `LoadEquipBG1VScrollHDMATbl` |
| `C39559` | `STA absolute-long,X` | `$7E:9849` | `menu/equip.asm:1244` | `LoadEquipBG1VScrollHDMATbl` |
| `C3D0B0` `C3D0B6` `C3D0C1` `C3D0C7` `C3D0FA` `C3D105` | `STA absolute-long` (8-bit) | `$7E:9849`/`$984A` | `menu/ending.asm:1803/1805/1810/1812/1847/1852` | airship-jet-trail tile animation |

Per-opcode counts: **26** `STA absolute-long,X` (15 into the table + 11 into the neighbouring `$7E:9A09` main-screen buffer), **10** `STA absolute-long` in bank `$7E`, **0** `STZ/STX/STY absolute-long`. Reads from the same base: `item.asm:671` (`LDA absolute-long,X`) and `interrupt.asm:672`, `anim_cmd.asm:5117`, `init.asm:664-670`.

**Only the first three rows write inside the window at all.** The loaders (`LoadItem/Skills/Equip…`) write the *whole* table including the window, but at their own record offsets; the ending routine writes two single bytes at `$9849/$984A`, far below the cluster.

> **CORRECTION (added after reading the emitted loader body; see §12).** The next sentence of this section used to claim the loaders "cannot be the source of a cluster-only difference". **That was wrong and is struck.** `LoadItemBG1VScrollHDMATbl` does **not** add the `z49`-derived addend to every record: its middle loop runs over **x = `$12`…`$6B` only**, writing the byte at x and the 16-bit value at x+1 — i.e. the addend lands on **exactly `$985C + 3k` for k = 0…29, the same 30 fields** — while records 0-5 and the trailing record are copied **verbatim** (`item.asm:277-306`, phases `@7e97` / `@7ea5` / `@7ecb`). So "records 0-5 are equal" is **exactly what the loader's own structure predicts**, and it does *not* exclude the loader. The loader is a **co-equal candidate** for the uniform `0x80`, and the two candidates are distinguishable only by the run (§12.3).

### 3.3 Are they AOT or interpreted? (containment rule: test **all** extents; `aot_eligible` wins)

Applying the rule over `program_manifest.json` — for each writer PC, collect *every* node with `min_pc24 ≤ pc ≤ max_pc24` and let `aot_eligible` beat `lle_only`:

| writer PC | narrowest containing node | extent | disposition | verdict |
|---|---|---|---|---|
| `C38130/43/56` | `C38105:M1X0` | `$C38105-$C3815E` (89 B, 48 insn) | **aot_eligible** | **AOT** — this node *is* `UpdateTextScroll` (`item.asm:668`); it is the only node whose `min_pc24` is `$C38105` |
| `C37E9B/EA9/EBE/ECF` | `C37E95:M1X0` | `$C37E95-$C37ED9` (68 B) | **aot_eligible** | **AOT** (its sibling `C37E95:M1X1` is `lle_only` — the rule's discriminating case: taking the *greatest* `min_pc24 ≤ addr` would have picked the 13-byte `lle_only` M1X1 and called this row interpreted) |
| `C34E33/41/56/67` | `C34E2D:M1X0` | `$C34E2D-$C34E71` (68 B) | **aot_eligible** | **AOT** |
| `C39526/34/48/59` | `C39520:M1X0` | `$C39520-$C39563` (67 B) | **aot_eligible** | **AOT** |
| `C3D0B0…D105` | (no node starts at `$C3D0A8`/`$C3D0B0`; narrowest spanning extent is `C3E26E:M1X0`) | — | **aot_eligible** | **AOT** |

**Manifest is the plan; the binary is the truth — and they need the mirror resolved.** A naive symbol check is a trap here and I hit it before correcting it: `nm port/build-cosim/FinalFantasyIiiSNESRecomp | grep bank_C3_8105` returns **nothing**. That is *not* evidence of non-emission. `$C3:8105` and `$43:8105` map to the **same ROM offset** (`((bank & 0x7F) << 15) | (addr & 0x7FFF)` = `0x218105`, verified by comparing the ROM bytes at both), the manifest carries **all four bank mirrors** of this body (`038105:M1X0`, `438105:M1X0`, `838105:M1X0`, `C38105:M1X0`, 48 instructions each), and the emitter writes **one** of them. The binaries contain the body under the **`$4x`** mirror in both A-side builds:

```
port/build-cosim/FinalFantasyIiiSNESRecomp : bank_43_8105_M1X0  bank_43_7E95_M1X0  bank_43_4E2D_M1X0  bank_43_9520_M1X0
build/wasmscale/native/ff3_headless        : bank_43_8105_M1X0  bank_43_7E95_M1X0  bank_43_4E2D_M1X0  bank_43_9520_M1X0
```

So `UpdateTextScroll` and all three loaders **are compiled AOT bodies in the binary that ran to<notes>'s A side**, under the `$43` mirror pc24. *(Do not conclude "not compiled" from a `bank_C3_%04X` miss without checking `bank_43_%04X`; a global tally keyed on the authority's `$Cx` pc24 reports ~3,883 `aot_eligible` nodes "missing", which is mostly this mirror artefact, not a finding.)*

---

## 4. The shape: stride 2 is the wrong reading; 88 bytes reconcile exactly as 30 HDMA records

The cluster's structure is not "16-bit fields at stride 2". Read at byte level from the dump pair, the differing offsets are alternating **pairs with a single equal byte between them, at period 3**: the run list is `…5C-5D`, `…5F-60`, `…62-63`, … 27 pairs, then 3 singletons. Period-2/3/4 periodicity tests over the whole window all fail precisely because of those 3 singletons.

The true record layout — which the writer's own code dictates — is a **3-byte HDMA record**:

```
record = { byte scanline_count ; s16 vscroll }        (max = 0x04 scanlines × 30 bands + the frame bands)
written field = the s16 only, at stride 3
```

`UpdateTextScroll` walks `x = $12, $1B, $24 … $6C` (probes the record's count byte) and writes the 16-bit vscroll at `x+1`, `x+4`, `x+7`, then steps `x+2` — i.e. **`x+1 = $13, $16, $19 … $6A`, stride 3, 30 writes**, at `$7E:9849 + x` = `$985C, $985F, $9862 … $98B3`.

Reconciliation, byte for byte, with no residual:

| quantity | value | why |
|---|---|---|
| diff window | `$985C`–`$98B3` = **88** bytes | 30 records' fields + the count bytes between them |
| 16-bit stores inside the window | **30** → 59 bytes (`$98B4`, the last high byte, falls outside) | 10 passes × 3 store sites |
| count bytes inside the window, never written by this routine | **29** (`$985C+3k+2`) | they are loaded from ROM by the loader and are equal on both sides |
| written bytes that differ | **57** = 59 − 2 | the 2 equal ones are `$98AE` and `$98B1` — high bytes of the two penultimate records, where the AOT value is `0x0080` and the reference `0x0000`, so only the low byte differs |
| the last record `$98B3` | only its low byte differs | same reason; its high byte `$98B4` is outside the window |
| terminator | `$98B5` holds `0x1E` on **both** sides | `$98B5` = `$9849 + $6C` is the probe the loop stops on, and `0x1E` = 30 is the ROM table's trailing band — **the routine's termination address and the data agree**, which is the strongest single structural check available |

So the "2/3-byte stride" colloquialism is exactly this: **stride 3, 2 bytes written per record**. the lead's shape-1 reading (a queue head/tail word pair at the start plus payload behind it) is **ruled out**: the two lowest differing offsets `$985C/$985D` are adjacent because they are *the first 16-byte field the writer touches* (X starts at `$13`), not because they are an index pair — and the whole set is 30 field writes with a *fixed* stride and a *fixed* start, all of which the routine's code predicts. the lead's shape-2 reading — a table of per-item 16-bit values written over time by an indexed loop — **is the right shape**, with two refinements: the index is a *fixed* `inx3` walk (`$12 → $6C`), not a data-dependent one; and the divergence is in the *values*, not in which indices were touched.

---

## 5. What the divergence *is*: an accumulator offset of 8 scroll cycles, uniform over all 30 fields

`UpdateTextScroll` (`item.asm:668-714`) per pass reads `zWaitCounter` (`$00:0020`, member of the menu's direct-page block per `menu_ram.inc:36`), optionally adds 3 if `zTextScrollRate` is negative, doubles it, and uses the result as an index into `TextScrollPosTbl` (`item.asm:715-721`) — a **12-word table of three signed-delta rows of magnitude 4 and 8** — then `adc`'s the selected delta onto each of the three fields it writes that pass.

Two facts pin the observed difference:

1. **Each row's three-frame column sums are ±16.** Column sums of the three rows are `+16,+16,+16,-16,-16,-16`. Because the index advances by one column per frame (the routine's own comment: "moves 4 pixels per frame; takes 3 frames to scroll 1 line"), **every slot class gains exactly +16 (or −16) per completed 3-frame cycle**, and it gains it *uniformly*, regardless of which of the three store sites owns that slot. *(This is the explanation of the uniformity that no other reading provides. Marked [INFERENCE] at the level of "the counter advances by 1 per frame", which the source comment and the `asl` both support but which the dumps alone cannot show.)*
2. **The measured difference is a uniform `0x80`.** For all 30 fields: AOT value = reference value + `0x80`; AOT value = ROM table entry + `0xB0`; reference value = ROM table entry + `0x30`. `0xB0 − 0x30 = 0x80 = 8 × 0x10`.

**Therefore the divergence is a different number of accumulated scroll cycles — 8 net cycles, ≈24 frames — in the item menu's text scroll**, not a value-corruption bug in the writer.

**Verified against all 37 records, not fitted:** parsing the 37 `hdma_word` entries of `ItemBG1VScrollHDMATbl` (`item.asm:319-357`) and comparing each buffer record against them gives **37 of 37 exact matches** — count byte equal on both sides for every record, and value = ROM entry `+0xB0` (AOT) / `+0x30` (reference) for the **30 records the updater touches**, and value = ROM entry **exactly** for the **7 it must not touch** (`k=0..5` and the trailing `k=36`). *(Correction: this last fact does not rule the loader out — see §12.2; the loader writes those 7 records verbatim too, so their equality is a control on the loader's input, not a discriminator between the two routines.)*

Two corollaries, both of which match observations already on the record:

* **It explains persistence.** The accumulator is additive and nothing resets the table until a loader reloads it at the next menu open. A one-shot cycle-count difference therefore leaves a permanent offset in WRAM — exactly the "persistent split, did not reconverge at cp 3368" the pair log reports (the 119 `TRANSIENT … reconverged` rows were other events).
* **It explains why 63 of 65 bytes are outside the mask.** This is real, never-reset guest state, not stack residue.

**At the halt the routine is not running.** `z46` (`$00:0046`) is `0x99` and bit 5 is **clear** on both sides ⇒ `WaitFrame` (`menu/menu_common.asm:3377`, the *only* caller: `jsr UpdateTextScroll`) was not calling it; `zTextScrollRate` (`$00:0041`) is `0x0000` on both; `zWaitCounter` is `0x0080` on both; `z49` (`$00:0049`) is `0x00` on both. Every input the routine reads is **byte-identical at the halt**, so the cluster is a **fossil**: the two sides' menu sessions differed earlier and the frozen table carried the evidence to the checkpoint. This is also why nothing in the `dev` line moves for it.

---

## 6. The other WRAM site in the same diff: `$0230/$0231` is also item-menu state

Query: operand in `$0230`–`$0231`, all modes as §2.1. Result: **3 references — 1 store, 2 reads.**
* `C31F1C` `STA abs $0231`, `menu/field_menu.asm:828`.
* `C30DB5` `LDA abs $0231` (`menu_common.asm:2393`), `C3263B` `LDA abs $0231` (`field_menu.asm:2125`).

`field_menu.asm:825-828` is the B-button handler: `ldy z4f` / `sty r022f` / `lda z4a` / `sta r0231` — and **`sty` is a 16-bit store**, so `$0230` is the **high byte of the 16-bit variable `r022f`**, which is why `$0230` and `$0231` differ together. These are the **saved cursor coordinates latched when the item option menu opens** (`r022f`, `r0231`, `r0232`, `r0234` form a small save block). Both differ by the same amount on both bytes, i.e. the saved cursor sits at a *coherent* different position on the two sides.

So **both** diverging WRAM sites are item-menu state, written by menu code, in two independent variables. That coherence is why §8's "one timing difference in the audio-driver interaction" story is not just unsupported but *mis-aimed*: the WRAM side of to<notes>'s split is a menu-state divergence.

*(Not chased: `$15C8/$15C9/$15CB/$15CD/$15D0/$15D1`, `$0.8%` of the diff, sit in the `$15C8`–`$15D1` scratch/stack area. The lowest base that any scanned writer puts in that band is `$15E9`, so nothing in the scanned instruction set can write *below* `$15E9` with a positive index — consistent with stack residue, and with the mask's stated purpose for `$15D0`–`$15FC`. The 2-byte site at `$0230/$0231` is the only other real-state site and is explained above.)*

---

## 7. Mask-range audit (the extra target)

Same decoder, same operand discipline; the code comments in `tools/cosim.sh` are quoted because they are the mask's only written rationale.

### 7.1 `$0630`–`$0632` — live writers exist, and the mask's own comment already says what they are

**9 operand references, 4 of them stores, all direct absolute** — and none is indexed/indirect:
* `C00150` `STZ abs $0632`, `C00159` `STA abs $0630`, `C00162` `STA abs $0631`, `C00170` `STA abs $0632` — `external/ff6/src/field/reset.asm:155,158,161,168` (**not** `common/reset.asm`; that file does not exist in the pinned disassembly — corrected by `docs/research/45`), inside the **field main loop**'s `Reset` (it ends `jsr CheckMenu` / `jmp OpenMainMenu`), i.e. executed **every field frame**.
* reads at `C00168` (`LDA $0631`), `C0016B` (`CMP $0632`), and 3 × `JSR abs $0630` (`menu_common.asm:1101/1112/1125`) which are **code addresses in bank `$C3`**, false positives of the same kind as §2.1.

The code reads the PPU beam latches (`hSLHV`, `hOPHCT`, `hOPVCT`) and stores the result, and the game's own RAM map agrees: `notes/field-ram.txt:435-437` — *"$0630 Horizontal Scanline Position / $0631 Vertical Scanline Position / $0632 Max Vertical Scanline Position (can be used to watch CPU load)"*.

**Answer to the question:** yes, live code writes `$7E:0630`/`$7E:0632`, every field frame, **and** `tools/cosim.sh:12` already documents the range as *"the game's own debug CPU-load profiler"* — so the ≥2,000 masked `ram`-only splits at `0x0630/0x0632` are **not** silently waived: the exclusion is declared, and the values are a direct function of *when* the guest read the beam latch, so they are *expected* to differ under any sub-frame timing difference. Two consequences worth stating plainly: (a) their ≥2,000-occurrence count is not noise to be disbelieved — it is a **live witness** that the two sides' sub-frame/beam timing differs thousands of times per run; (b) any headline of the form "0 unmasked divergences" is true only *modulo a declared mask that excludes live timing-derived state*, and should be read that way. (`$0632` is also an accumulator — a max — so a single beam-timing excursion leaves a persistent offset, the same persistence mechanism as §5.)

### 7.2 `$15D0`–`$15FC` — mostly stack, but **not** empty of live indexed writers

16 operand references in that band: 8 × `JSR abs` (code addresses, false positives), 6 × `LDA abs,X`, **2 stores**:
* `C20F01` `STA abs,X $15ED` and `C20F12` `STA abs,X $15E9` — `battle/equip.asm:74,81`, reading/writing a character HP/stat array (`lda $15e9,x ; high byte of hp`, then the stat loop at `$11a1,x`).

With bases `$15E9`/`$15ED`, an index of `$12`/`$0E` reaches **`$15FB`** — which is exactly one of to<notes>'s observed masked offsets. So:
* **`0x15FB` is reachable from a live indexed writer with a plausible index** — the band is not exclusively dead stack, and `tools/cosim.sh:24`'s "dead field-stack residue" rationale does not cover this address. This is the one place where the mask waives an address a live path can write.
* **`0x15D5`/`0x15D8`** (the other runs' masked bytes) are **below every base found** (`$15E9` is the lowest writer base in the band), so no scanned instruction can produce them with a non-negative index. For those two the stack explanation survives.
* Caveat, stated because it is the point of the exercise: the finding for `$15FB` is *reachability*, not proof that the battle routine caused the observed diff. Discriminating that needs a write-watch (§9).

### 7.3 `$F230`–`$F232` — 0 references, and the writer is an `MVN`, which is *why*

**Zero** operand references anywhere in the authority has a value in `$F230`–`$F232` (the enclosing test `$F120`–`$F7FF` returns 181 references, of which 5 are stores, all with bases far from `$F230` and none reaching it). The writer is not address-scannable at all: `world/init.asm:1415-1421`, `PushMode7Vars`, does `mvn` with the destination address in **Y** and only bank bytes as operands — a `$06E0`-byte block move `$00:0520 → $7E:F120`, with `PC EE9099` and its `PopMode7Vars` counterpart (`init.asm:1433-1438`, `PC EE90AC`) reversing it. `tools/cosim.sh:28` documents the same thing. So: **the negative for `$F230` is a property of the addressing mode, not of the code** — if that range ever fires in the masked set, it means the *source* region `$00:0520`–`$0BFF` (mode-7 variables) diverged, and masking the destination only hides the copy.

---

## 8. Does the audio-counter link hold?

**It breaks.** No writer of `$7E:9849+` is audio code: the writers are the item/skills/equip **menu** BG1-vscroll HDMA-table loader/updater (`menu/item.asm`, `menu/skills.asm`, `menu/equip.asm`) and a `menu/ending.asm` tile animator. No audio driver routine appears in any scan of this range, and `$7E:985C` is not a port (`$F4`-`$F7`) — as doc 39 §10 already argues from the other side. the lead's four-legged counter-evidence (ratios 1.0004/1.0002/1.0003 elsewhere vs 1.4871 to<notes>) is independent and decisive; my finding says the same thing from the identity of the writers.

**But the honest static statement of the link is narrower than "unrelated".** The writer's *accumulator* is driven by:
* `zWaitCounter` (`$00:0020`) — the menu state-machine frame counter,
* `zTextScrollRate` (`$00:0041`) — its ±4 sign,
* `z46` (`$00:0046`) bit 5 — the "text is scrolling" flag, and the per-frame call site `WaitFrame` (`menu_common.asm:3371-3377`).

Any difference in *when/for how many frames* those were set produces the cluster **without touching the APU**, which is precisely the observation (8 extra 3-frame cycles, uniform `0x80`). Conversely, if the *same* frame/pacing difference that shifted the menu also shifted the guest's APU-port servicing, one upstream cause could still produce both — but that is **not** an "audio-driver interaction" explanation, and this doc does not establish it. What this doc *rules out* is the specific story in the brief as written ("one timing difference in the guest's **audio-driver** interaction explains both").

---

## 9. Verdict

> **The "one timing difference in the guest's audio-driver interaction" hypothesis is WEAKENED — effectively refuted as stated.** The `$7E:985C`–`$98B3` cluster is the **item menu's BG1 vertical-scroll HDMA table** (`$7E:9849` + 30 × 3-byte records), written by **`UpdateTextScroll`** (`menu/item.asm:668-714`, stores at `C38130`/`C38143`/`C38156`, all `aot_eligible` and emitted as `bank_43_8105_M1X0`), and the other WRAM site is the **item-menu saved cursor** (`$0230/$0231`, `field_menu.asm:825-828`). The divergence is a **uniform `0x80` = 8 accumulated 3-frame scroll cycles**, i.e. a guest frame-count/control-flow difference inside the menu session — a different subsystem from the audio counters, with no audio code in either writer. One upstream pacing/frame-count difference could still in principle drive both, but nothing static supports the audio-driver form of it.

**Single strongest piece of evidence:** the extent match is exact and it is *predictive, not fitted*. `UpdateTextScroll` writes 16-bit values at `$7E:9849 + $13 + 3k` for k = 0…29, stopping on the record whose count byte is `0x1E`. The dump pair's differing set is exactly those 30 fields (57 of their 59 in-window bytes), the 29 count bytes between them are untouched, and the byte `0x1E` that terminates the loop is present at `$98B5` on **both** sides. Nothing else in the tree writes that address set, and no store in the whole authority names the range directly.

**Cheapest runtime confirmation (≤5 lines, not built):** instrument nothing new — log `zWaitCounter` (`$00:0020`), `zTextScrollRate` (`$00:0041`), `z46` (`$00:0046`) and the selected `TextScrollPosTbl` index at each `UpdateTextScroll` entry on both sides, for the menu session before cp 3368. If those inputs differ, the divergence is control-flow/frame-count (the §5 reading) and the bisect target is the menu state machine; if they are identical while the written values differ, the writer's body is mistranslated and the target is node `C38105:M1X0` / `bank_43_8105_M1X0`. For the mask question, a write-watch on `$7E:0630`–`$0632` and `$7E:15E9`–`$15FB` would need new plumbing (the host's `dumpram` at `cosim.c:221` and `tools/idcmp.py`'s ladder comparison give before/after pictures, not write provenance) — the minimal version is a per-checkpoint `dumpram` plus "did this offset change since the last checkpoint", which the existing dump ladder already answers; **not built here.**

## 10. Independent verification of the central claim (the lead, same day)

I rebuilt the write-footprint prediction from the doc's own description — `0x9849 + 0x13 + 3k`, two bytes
per store, k = 0…29 — and compared it to the dump pair without looking at the other scout's numbers first:

| check | result |
|---|---|
| differing bytes inside `0x985C–0x98B3` | **57** |
| model writes inside that window | **59** |
| **cluster bytes the model fails to explain** | **0** |
| model writes that did **not** differ | **exactly `0x98AE`, `0x98B1`** — the two the doc named in advance |
| full accounting of all 65 diffs in the file | 57 model writes + the 8 non-cluster sites (`0x0230`, `0x0231`, `0x15C8/9/CB/CD/D0/D1`) — **no residual** |
| emitter-mirror trap | `nm -C port/build-cosim/FinalFantasyIiiSNESRecomp \| grep -c bank_C3_8105` → **0**; `bank_43_8105_M1X0` **present** |

A prediction that names the two bytes which *don't* differ, before anyone measures them, is the strongest
form of evidence available to us here. **I endorse the identification: the diverging WRAM is the item-menu
text-scroll HDMA table, written by `UpdateTextScroll`, and the delta is 8 quanta of its scroll accumulator.**
The failure is no longer "65 unknown bytes"; it is a named routine and a named variable.

**One thing this doc gives me that changes the next run's design, and it needs no plumbing at all:** the
control inputs are **zero-page** — `zWaitCounter` `$00:0020`, `zTextScrollRate `$00:0041`, `z46` `$00:0046`.
Zero-page aliases into `g_ram[0x0000–0x1FFF]`, which is *inside* the `dumpram` output, so a per-checkpoint
dump answers "did the value change" **and** "were the inputs different at that moment" from the same bytes.
The fork's per-episode observability work is still wanted, but the decisive window run can now be
self-interpreting without it.

**The 57-vs-30 reconciliation, measured by me (and it settles a disagreement between docs 39 and 41).** All **30 of 30** vscroll fields differ with the **same 16-bit delta**: AOT is **`0x80` higher** than the reference (equivalently B−A = `0xff80`), and **0 of the 29 count/separator bytes in the window differ** — so §4's "29 count bytes untouched" is confirmed, and doc 39 §17.1's "27 extra bytes are count fields, 26 equal" was wrong. The arithmetic that makes 57 correct: subtracting `0x80` always changes the low byte, and **also** changes the high byte when the value straddles `$xx00` (e.g. `$0130 → $00B0`). Measured split: **27 fields straddle (both bytes differ), 3 differ in the low byte only** → `27×2 + 3×1 = 57`. The two model writes that do not differ (`$98AE`, `$98B1`) are the high bytes of two of those 3 non-straddling fields; the third's high byte lies outside the window. **A uniform 16-bit delta does not imply a uniform byte count** — that's the trap in reading a `cmp` listing of a stride-3 table, and it is why the byte histogram looked like it might contain a second writer class when it contains none.

Still open in my reading: the quantum (16 per 3-frame cycle) is `[INFERENCE]` in §5, so `0x80` is "8 scroll
steps" **only if** that inference holds; the frame-time that fossil represents inherits the uncertainty. And
the reachability argument for closing the writer set (§2.3 + `cpx #$0070`) is explicitly an argument, not a
proof — I am endorsing the identification, not claiming the writer set is provably closed.



* No guest, no compile, no `cosim.sh`/`aot-trial.sh` (fenced trees read only; two hosts belong to another experiment).
* No indirect/pointer analysis: §2.3 lists what the operand scan structurally cannot see, and for the `$9849` table the reachable-index argument above (`X` bounded by the loader's own `cpx #$0070` bound) is what makes the writer set closed. It is an argument, not a proof — a base more than `0x200` below the cluster with a very large X would evade it, and no such site exists in the authority.
* The exact *value* of the per-cycle quantum (16) is derived from the delta table's column sums and the "3 frames to scroll 1 line" comment, not measured from a run — flagged [INFERENCE] in §5.
* I did not identify a cause for `$15C8`–`$15D1` beyond "below every writer base found ⇒ consistent with stack".

---

## 11. Visibility and blast radius

Added on request; still static (no guest, no compile). This section answers: is the `0x80` rendered, is the fossil re-initialised, and would a player see anything.

### 11.1 It is rendered — but only while a menu page is open

The same page-init routines that load the table also hand it to the PPU, and they do it the same way in all three pages:

* **item page** — `menu/item.asm:241-269`: the loader call at `:241`, then `hDMA7::CTRL = $02` ("one register, write twice"), `hDMA7::HREG = <hBG1VOFS` (`$210e`) at `:260`, `hDMA7::ADDR/ADDR_B = $7E:9849`, and `BIT_6 | BIT_7` set in `zEnableHDMA` at `:269`.
* **skills page** — `menu/skills.asm:499-526`, identical shape.
* **equip page** — `menu/equip.asm:1204-1215`, identical shape.

So **every scanline band's number in the table is written to BG1's vertical scroll register, per band, every frame, for as long as that page is open.** The HDMA walks the table until the `hdma_end` terminator (`hdma.inc:40-42`, a count-0 byte, which the item loader also rewrites at `$98B8`), so it reads *all* 37 records and therefore *does* read the diverging cluster. A different value set is a different BG1 vertical scroll profile = **different pixels**.

**Bounded to the menu session, three independent reasons:**
1. The menu's exit path turns HDMA off wholesale: `menu_common.asm:3505` `stz hHDMAEN`, then writes a *static* `hBG1VOFS` from `zBG1VScroll` (`:3511-3516`). The per-band table stops driving the register at that instant.
2. The field has **its own** BG1-scroll HDMA — channel 4, source table `$7E:7BF6` (`field/hdma.asm:46-54`) — and its channel 7 is `hMOSAIC`/VRAM-location, not BG1 scroll (`field/hdma.asm:35-44`). No field path points any channel at `$7E:9849`.
3. Nothing outside `menu/` references `$7E:9849` at all (complete reference set: `menu/item.asm`, `menu/skills.asm`, `menu/equip.asm`, `menu/ending.asm`).

**Corroboration already on the record:** the pair's `ppu` sub-hash **matched** at the halt while `ram` split (doc 39 §4). Since `ppu` includes the last drawn framebuffer, and the table is dormant at the halt (`z46` bit 5 clear ⇒ `UpdateTextScroll` not called; menu closed ⇒ `hHDMAEN` off), the fossil demonstrably was *not* driving pixels at the checkpoint.

**Falsifiable prediction for the dump-ladder window:** the two sub-hashes must move *together*. If a checkpoint lands inside an item/skills/equip session with the table differing, **`ram` and `ppu` must split at the same checkpoint**; if the table differs while `ppu` still matches, the HDMA is off at that checkpoint and the table is dormant there. That single bit of the window's own output tells us, per checkpoint, whether the fossil was live or frozen — no new instrumentation.

### 11.2 It is rewritten from ROM in full — the fossil does not leak

The item page's loader (`LoadItemBG1VScrollHDMATbl`, `menu/item.asm:276-306`) writes table bytes `0x00`–`0x6F` — loop bounds `#$0012`, `#$006c`, `#$0070` — i.e. **all 37 records including the terminator at `$98B8`, which covers the entire cluster `$9849`–`$98B3`**. It writes ROM values plus the `z49`-derived addend, so it is a *known base*, not an accumulation. `field_menu.asm:954-989` calls the appropriate loader on every page switch, and `item.asm:241` on item-page init.

Consequences:
* Re-opening the item menu **erases the divergence**. The fossil cannot survive into later gameplay.
* Bound on that statement: the skills/equip loaders have their *own*, shorter loop bounds and their tables their own end, so re-opening those pages can leave records beyond *their* last band stale — but such a tail is inert, because both the HDMA engine and `UpdateTextScroll` stop at the table's own terminator. It can still show up in a WRAM diff (as our fossil does) without ever rendering.
* Gameplay cannot consume it: no field/battle/world/menu-decision code reads the table except the page setups and the scroll updater.

### 11.3 The uniform offset is *not* a corruption

The offset is identical in all 30 fields (+`0x80` = 8 scroll cycles everywhere), so the *whole* BG1 scroll profile is shifted by one constant. That is the same class of difference as the menu being at a different scroll phase — the rendered screen stays internally coherent: no seam, no tear, no partial-band discontinuity. If the offset were applied to *some* bands it would be a visible glitch; being uniform, it is a valid menu at a different scroll position.

### 11.4 Severity

* **User-visible:** yes, during that menu session — the menu's BG1 background renders at a different vertical scroll. Nothing visible before it opens (the table is not rendered) or after it closes (`hHDMAEN` off, static scroll register written).
* **Gameplay / simulation:** none. Nothing outside the menu reads this table, and the next item-page open rewrites all of it.
* **Gate:** it is real, never-reset guest state during its window, so it *is* a legitimate gate failure and should **not** be masked — masking it would hide the very mechanism the run has now localised. But its *reach* is one menu session: it cannot corrupt later state, so the run's remaining budget is better spent on the *cause* (the frame-count/state divergence that produced the 8 extra cycles) than on the symptom.
* **Answering "must reach zero":** yes for the gate (full-WRAM comparison, and the value is genuinely wrong), but with the reach above — this is a **transient presentation divergence in a menu overlay**, not a simulation-state divergence, and it is exactly the case where the hash treats a transient as permanent.

---

## 12. Emitted-body audit of the two writer candidates

Static; no guest, no compile, no run. The generated sources are a read-only fenced tree and nothing was written there.

### 12.1 What was read

| body | file:lines | extent |
|---|---|---|
| `bank_43_8105_M1X0` — **`UpdateTextScroll`** (the updater) | `port/src/gen/bank43_part00_v2.c:362494-363721` | 48 IP blocks = the routine's 48 instructions, `$438105`-`$43815E` |
| `bank_43_7E95_M1X0` — **`LoadItemBG1VScrollHDMATbl`** (the loader) | `port/src/gen/bank43_part00_v2.c:354689-355453` | 32 IP blocks, `$437E95`-`$437ED9` |

Build-identity caveat: the gen dir is mtime 15:10/15:14 while the A-side binary is 18:03. I verified with `nm` that the binary contains both symbols, but I did **not** byte-match this C against that binary, so "the emitted text I read is the text that ran" is a high-confidence inference, not a measurement.

**Why the loader had to be read at all:** see the §3.2 correction. Its addend lands on exactly the same 30 fields, so it is a co-equal candidate — the earlier exclusion of it was wrong.

### 12.2 The four requested checks on the updater — all faithful

1. **Sign test on `zTextScrollRate`.** `$8119 ldy zTextScrollRate` is emitted as a **16-bit** load from `DP + $0041` with `_flag_N = ((_v6 & 0x8000) != 0)` — bit 15, not the low byte — and `$811B bmi` branches on `_flag_N == 1` (`fn.c:306-330`). No unsigned load, no low-byte-only test. **Correct.**
2. **`asl` and its carry.** `$8123 asl` emits `_v8 = (v7 & 0xFFFF) << 1`, `_flag_C = (v7 & 0x8000)`, then Z/N from the result, then writes A back (`fn.c:355-361`). C is taken from the pre-shift bit 15 and is set **before** the Z/N writes, so nothing can read a stale P. **Correct, in order.**
3. **`adc` carry-in and the straddle.** `$812B clc` sets `_flag_C = 0` (`fn.c:492-494`) immediately before `$812C adc long,X`, which reads the WRAM word at `$7E:9849 + X` and adds it as `+ cpu->_flag_C`, full 16-bit including the BCD branch, setting C/V/Z/N (`fn.c:505-530`). The loader's `adc` (`$7EBA`, `loader.c:430-465`) has the same shape with its own explicit `clc` at `$7EB9` (`loader.c:410-413`). **Correct.**
4. **Terminator / trip count.** `$810E cmp #$1e` compares the **byte read from the table** (`$810A` = an 8-bit paced read at `$7E:9849+X`) against the immediate in 8-bit mode with C/Z/N from the 8-bit difference (`fn.c:150-168`), and `$8110 beq` branches on `_flag_Z == 1` (`fn.c:186-188`). The stride is three explicit `inx` blocks `$8134/$8135/$8136` plus `$815A/$815B`, all emitted, with the 8-bit-X high-byte-zeroing contract on `inx` (`fn.c:210-218`). **No off-by-one on the stride, and the compare is on the count byte, not the field.**

The loader's addend path is equally faithful end to end: `lda z49` = 8-bit read of `DP + $0049` (`loader.c:280`); four separate 8-bit `asl`s at `$7EB1`-`$7EB4`, each with correct C/Z/N (`loader.c:299-345`); `and #$ff` (`loader.c:381-387`); `longa` `$7EB7`; `clc` `$7EB9`; `adc f:ItemBG1VScrollHDMATbl,x` at `$7EBA` reading **`$C37EE7 + X`** (`loader.c:441`) — the correct ROM base; `sta $7e9849,x` at `$7EBE` (`loader.c:468-484`). Its three loop bounds are 16-bit compares (`$7EA0 cpx #$0012` emitted as `_v4 = 0x12; (_v5 & 0xFFFF) - (_v4 & 0xFFFF)`, `loader.c:162-170`; same for `$006c` and `$0070`).

**Net: no defect found in either body.** On the emitted code's own evidence, **A (mistranslation) is not supported.**

### 12.3 The one uniqueness argument the emitted code *does* give

The updater's 30 stores come from **three different store sites reading three different delta rows** — `$C3815F`, `$C3816B` (+12), `$C38177` (+24) (`fn.c:428/666/904`, matching `item.asm:687/695/703`). Records are written in a fixed rotation through those sites, so record *k* is written by site *(k mod 3)*. Therefore **any per-site arithmetic, flag or index mistranslation would make the AOT-vs-reference gap differ between residue classes 0/1/2** — a period-3 signature in the *magnitude* of the difference.

Measured on the dump pair: the gap is **exactly `0x80` in all 30 fields and in each residue class separately (10/10/10)**.

⇒ **A per-site mistranslation in the updater is excluded.** Only a *global* difference survives there — how many times the loop ran. The loader's addend is the other global explanation, and it is uniformity-preserving by construction.

Two further consequences worth stating:
* A's other variant ("a different number of loop iterations") is **also** excluded: the trip count is *data*-determined (the loop stops on the table's own count byte), and those count bytes are **equal on both sides** — they are the 29 in-window bytes that never differ. Same data ⇒ same number of passes per invocation.
* So for the updater the only surviving mechanism is a different number of **invocations** — frame accounting, i.e. **B**.

### 12.4 Verdict, and the smallest runtime discriminator

> **A: not supported. B: supported — with one horse still live, the loader's `z49` input, which is itself a 1-byte guest-state difference (still B-class).**

The two survivors need no new plumbing to separate — the window run's own dump pair does it:

* If the two sides' fields **stay a constant `0x80` apart while both move**, the difference was written **once**, when the page opened ⇒ the loader's addend, and the required condition is `Δz49 ≡ 8 (mod 16)`. *A constant gap is a proof of the loader: the updater's deltas are equal on both sides, so a running updater could only widen the gap.*
* If the **gap grows by 16 per 3 frames** while `z46` bit 5 is set, the accumulation ran a different number of times ⇒ frame accounting.

Both readings come from the single region-plus-inputs dump the plan already takes; the only addition is to read the region at two consecutive checkpoints and subtract, and to carry `0x0049` alongside `0x0020`/`0x0041`/`0x0046`.

### 12.5 Probe addresses re-confirmed from the generated code

Independent of `menu_ram.inc`: `fn.c:264` `lda zWaitCounter` reads `DP + $0020`; `fn.c:306` `ldy zTextScrollRate` reads `DP + $0041`; `loader.c:280` `lda z49` reads `DP + $0049`. The ROM bases the generated code actually reads are `$C3815F` (delta table, `fn.c:428`) and `$C37EE7` (vscroll table, `loader.c:441`). The probe list the lead adopted is therefore confirmed from two independent directions.

---

## 13. the lead's independent check of §12, the halt probes, and a bit-5 predicate

**Relocated (text unchanged) so the numbering reads in order; written concurrently with §14.**

**The period-3 test, run by me against the dump pair:** I split the 30 fields by write site (`k mod 3`) and collected the 16-bit delta of each. **Site 0: 10/10, site 1: 10/10, site 2: 10/10 — each residue class carrying exactly one distinct delta value.** A per-site mistranslation has nowhere to hide, so §12's exclusion of candidate A is confirmed, not merely accepted. With the four faithful-emit checks and the equal count bytes, the surviving mechanisms are exactly the two §12 names: **the updater's invocation count, or the loader's `z49` addend.**

**Halt-state probes, read by me from the same dump pair** (`u16` little-endian unless noted): `zWaitCounter` `0x0080` **equal**; `zFrameCounter` `0x5700` **equal**; `zBG1VScroll` `0x0000` **equal**; `zTextScrollRate` `0x0000` **equal**, sign positive both; `z46` `0x99` **equal**, **bit 5 = 0 on both**; `z49` `0x0000` **equal**. Everything the updater reads agrees, and it is gated off — the fossil reading holds.

**One observation with no mechanism attached, recorded so nobody over-reads it:** at the halt `zWaitCounter` is `0x0080` on both sides and the cluster gap is `0x80`. I do not have a causal story for that and I am not going to construct one. Report it if it recurs in the window; do not build on it.

**A sharpening of §12's discriminator, which turns the trend test into a per-checkpoint predicate.** The updater's call site is gated by `z46` bit 5 (`menu_common.asm:3374-3377`) and the loader runs at **page open**. So for every checkpoint at which the cluster changes, read bit 5:

- **cluster changes with `z46` bit 5 CLEAR** ⇒ the updater was not running ⇒ **the loader wrote it**, and `Δz49 ≡ 8 (mod 16)` is the condition to chase. Extra falsifiable prediction: the change happens **once**, on the page-open checkpoint, and does not recur.
- **cluster changes with bit 5 SET and the gap widening by 16 per 3 frames** ⇒ invocation count, i.e. frame accounting.

This is more robust than the gap-constancy test across a page transition (where values move a lot in one step), and it costs one bit from a byte the plan already reads. Both tests should be reported; if they disagree, the disagreement is the finding.

**A note back to §14, added when relocating:** the §14 writer inventory closes the `z49` question in one respect that bears on the paragraph above — **no writer of `z49` reads `zWaitCounter`**, so the `0x80`/`0x80` coincidence has no code path to travel. Keep the observation, with that negative attached.

## 14. `z49`: who writes it, what it counts, and whether 8 is plausible

> **KILLED by `docs/research/43-z49-writers.md` (static, same day) — read this before using §14's conclusion.**
> The arithmetic in this section is sound but its consequence is not: **every item/skills/equip loader call site
> is preceded by a `STZ z49` in that page's own init body** (`InitItemList` → `field_menu.asm:90` / `$C3:1AED`,
> called from `$C3:1AE2`), so in practice the loader's addend is **0** and the loader is a verbatim ROM copy.
> The only non-zero value a loader can ever carry is `#$07` (esper view) → `0x70`, **not** `0x80`. So
> **`Δz49 ≡ 8 (mod 16)` is unreachable at a loader site**, and the observed `+0xB0` / `+0x30` above the ROM
> table are therefore **updater accumulation on both sides** (AOT 176 vs reference 48), not two loader addends.
> **Net effect on the investigation: the fork collapses to one branch — the updater ran a different number of
> times.** Doc 41 §12's per-site residue test had already excluded mistranslation; this excludes the loader.
> Independent corroboration already in this doc: the 7 verbatim control records match ROM exactly, which is what
> an addend of 0 predicts, not an addend difference. **Runtime settle, free from the existing dumps:** read
> `0x0049` per checkpoint — `0` on both sides everywhere kills the loader on the run's own data.
> Kept visible rather than deleted, because "the addend fits the data" was a plausible reading of arithmetic
> that the call sites had already ruled out: **fit is not reachability.**

Static; no guest, no compile. `z49` is at `DP $49` (`menu_ram.inc:70`), confirmed from the generated loader code (§12.5).

### 14.1 The writer set is closed — 10 sites, and none of them reads `zWaitCounter`

| PC-side site | form | file:line | condition |
|---|---|---|---|
| `stz z49` ×5 | reset to 0 | `field_menu.asm:90` (comment: *cursor position = 0*), `:180`, `:239`, `:3182`, `equip.asm:2639` | menu/page entry |
| `dec z49` | **−1 per accepted list-scroll step** | `menu/item.asm:909` (*decrement vertical scroll position*) | in `ScrollListUp`, immediately before the 3-frame scroll task is created |
| `inc z49` | **+1 per accepted list-scroll step** | `menu/item.asm:944` | in `ScrollListDown`, same position |
| `sta z49` | copy of `z4a` (the page scroll position) | `menu/party.asm:115` (`lda z4a` two lines above) | party-menu slot select |
| `sta z49` | **constant `7`** | `menu/skills.asm:2359` (`lda #$07` immediately above), with the previous value stashed in `z5f` at `:2355-2359` and restored at `:2412` | esper/genju detail screen, immediately **before** `jsr LoadSkillsBG1VScrollHDMATbl` |
| `sta z49` | restore from `z5f` | `menu/skills.asm:2412` | leaving that screen |

Readers: `item.asm:287` and `skills.asm:553` (the two loaders), `equip.asm:1233`, `item.asm:937`/`:1176`, `skills.asm:2356`, `party.asm:210/328/376/408` (`adc z49`). **No writer derives `z49` from `zWaitCounter`** — which is the clean negative on the halt coincidence in §14.5. (Aside: `bushido_name.asm:136/145` writes `zWaitCounter_L`, a low-byte alias of the same variable in another screen — a partial write, not a `z49` path.)

### 14.2 What it counts: **steps of a 16-deep scroll window**

Two independent facts fix the units:

* `GetListTextPos` (`item.asm:1176-1179`) does `lda z49` / `asl` / `and #$1f` / `sta ze6` — i.e. one `z49` step maps to **2 units of on-screen text position**, and the `& $1f` on the doubled value **wraps `z49` at 16**. So `z49 mod 16` is the position inside a 16-step window: the list window is 16 rows deep.
* The loader maps one step to **16 units of BG1 vertical scroll**: `((z49 << 4) & $FF)` = `(z49 mod 16) × 16`.

So the same counter drives the text at 2 units/step and the background at 16 units/step — the menu's parallax — and the loader's addend is **by construction a multiple of 16 in `0…$F0`**, wrapping at `z49 mod 16`.

**Check against the measured pair:** A's addend `0xB0` ⇒ `z49 ≡ 11 (mod 16)`; B's `0x30` ⇒ `z49 ≡ 3 (mod 16)`; **both 11 and 3 are valid window positions in `0…15`**, and `Δz49 = 8 (mod 16)` ⇒ `Δaddend = 8 × 16 = 0x80`, exactly the observed uniform gap. The `mod 16` wrap is not an assumption here — it is what the code's own `& $1f` on the doubled value and the loader's `& $ff` after `asl4` both produce.

### 14.3 The mechanism that makes a step-count difference likely: the step is gated by a frame counter

The scroll animation is a 3-frame state machine on the **same** `zWaitCounter` that indexes the delta table:

1. An accepted scroll input does `dec/inc z49` and creates `TextScrollTask` (`item.asm:907-912`, `:931-949`).
2. Its state 2 sets the task to state 3 **and sets `zWaitCounter = 3`** (`item.asm:766-772`).
3. While `zWaitCounter != 0` the task sets `z46` bit 5 (`item.asm:776-781`); `WaitFrame` then calls `UpdateTextScroll` **once per frame** (`menu_common.asm:3374-3377`) — and `UpdateTextScroll` uses `zWaitCounter` itself as its delta-table index. **Gate and index are the same variable.**
4. `zWaitCounter` is decremented **once per NMI** in `MenuNMI` (`menu_common.asm:3419-3424`, `ldy zWaitCounter / dey / sty zWaitCounter`), and `WaitFrame` **masks new and repeat controller state while it is nonzero** (`menu_common.asm:3378-3382`).

So one accepted step = 1 input frame + 3 wait frames, and **the number of steps over a held direction is a function of the frame interleaving between the NMI that decrements the counter and the main loop that samples and masks the controller.** A frame-accounting difference does not have to corrupt a value to change `z49` — it only has to change how many repeats survive the mask. `Δsteps = 8` over a session is a small, ordinary difference for that loop.

### 14.4 Does this answer "could it differ by 8 between two faithful executions of the same input" — yes, and it collapses the loader-vs-updater fork

**Yes.** `z49` moves ±1 per accepted step and nothing else moves it, so `Δz49 ≡ 8` *means* 8 more accepted list-scroll steps on one side.

And the two candidate writers **consume the same count**: the updater adds a fixed quantum per step (its per-frame contribution is fixed by the delta rows and its gate/index are `zWaitCounter`), and the loader's addend is `(z49 mod 16) × 16`. With `Δsteps = 8` both produce `0x80`:

* loader reading: `Δaddend = 8 × 16 = 0x80` — and the magnitudes land as `z49 = 11` vs `3`, both legal window positions;
* updater reading: 8 more 3-frame animations worth a fixed quantum each.

So the loader-vs-updater question is **which routine last wrote the bytes**, not *what diverged*. The divergence itself is a **menu list-scroll step-count difference of 8**, and that is a control-flow/frame-accounting fault, not a mistranslation — consistent with §12.

### 14.5 The `0x80` / `zWaitCounter = 0x0080` coincidence: recorded, unexplained, and one path ruled out

At the halt both sides agree on `zWaitCounter = 0x0080`, `zFrameCounter = 0x5700`, `zBG1VScroll = 0`, `zTextScrollRate = 0`, `z46 = 0x99` (bit 5 clear) and `z49 = 0`. The gap in the cluster is also `0x80`. **I have no mechanism for that and am not inventing one.** What I can state is the *negative*: the writer inventory in §14.1 is closed, and **not one writer of `z49` reads `zWaitCounter`** — so there is no code path by which `zWaitCounter` sets `z49`. The two `0x80`s share a value, not (so far as the code shows) a cause; note also that `0x80` is a common literal in this menu code as a *wait* count (`sty zWaitCounter` sites, and `cmp #$81 / sbc #$80` in the mask code), so the coincidence is cheap to produce. Recorded as an observation, unexplained.

### 14.6 The named target this yields

If the loader reading is right, the bisect target is **the menu list-scroll step count** — specifically the interleaving of `MenuNMI`'s `zWaitCounter` decrement (`menu_common.asm:3419-3424`) with `WaitFrame`'s controller masking (`:3378-3382`) and the per-state `lda zWaitCounter / bne` gates (e.g. `item.asm:1175-1177`) — with `z49` (`DP $49`) as the direct WRAM witness and `zWaitCounter` (`DP $20`) to compare at the same checkpoint. That is a specific, nameable control-flow target rather than "frame accounting" in general.



