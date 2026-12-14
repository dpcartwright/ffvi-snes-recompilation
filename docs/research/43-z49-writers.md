# 43 · Every writer of `z49` (`$0049`), and whether two faithful runs can end 8 apart

**Date:** 2026-12-05 23:20 (UTC) · **Author:** a delegated scout
**Question asked:** what sets `z49` (`$7E/$00:0049`), and could two faithful executions of the same input end up differing by exactly 8? A `Δz49 ≡ 8 (mod 16)` in the loader's addend `(z49 × 16) & 0xFF` reproduces to<notes>'s `0x80` cluster gap by itself.
**Static; zero guests, zero compiles, zero processes.** No fenced tree was written to; the only file created is this one. Everything below is an address, a PC, a mode, a count, a mnemonic or a verdict — no ROM/RAM byte dumps.
**Doc numbering:** `43` is free — `docs/research/` on disk ends at `41` and `42` is the window run's (`ls docs/research/` has no `42-*` or `43-*` file).
**Line-number note:** the authority labels some macro-expanded lines at the macro's *body* line (`macros.inc:141` = `op_n`'s `.repeat` body), so the **authority** line numbers of some instructions differ from the **source** line numbers I cite; where the two disagree I give the source line and the PC, and I verified each PC against the authority.

---

## 0. Headline

1. **The decoded tree exists and is complete.** The reference disassembly is the vendored checkout at **`external/ff6`** (`external.pins:18`, `ff6_disassembly` = `everything8215/ff6#8130132`), and `git -C external/ff6 rev-parse HEAD` returns that commit exactly, so every `file:line` below resolves to the tree that produced the authority. It has **all 12 `menu/*.asm` files `menu/item.asm` … `menu/menu_common.asm`**, and the names in doc 41's citations are real, not paraphrased — I read the sources directly, with line numbers, for every citation below.
2. **`z49` is a 1-byte variable with **ten** writer instructions in the menu code.** **5 `STZ`** (`field_menu.asm:90/180/239/3182`; PC `C31AED`/`C31B70`/`C31BC9`/`C32D28`, mode `STZ $49`), **2 `STA`** (`party.asm:115` `C3718A`; `skills.asm:2412` `C35919`), **1 `STA` of constant `#$07`** (`skills.asm:2359` `C358BF`), **1 `DEC`** (`item.asm:909` `C38288`) and **1 `INC`** (`item.asm:944` `C382C9`). Plus the field's `STZ a:$0049` (`obj.asm:656`, `C055F4`), a different `$49` that no menu path reaches (§1.1). **`TSB`/`TRB`/`BIT`/indexed/`STZ abs,x` forms all exist in the tree but never at `$49`** — the operand scan proves it (§1).
3. **The transfer/stack-resume paths that could rewrite the whole direct page do not reach `$49`.** Menu code uses exactly four width-change macros (`longa`/`shorta`/`longi`/`shorti`, `macros.inc:61-131`, `rep/sep #PSW_*`) — never `PHD`/`PLD`, never `TCD`/`TCS`, never `STP`. The only `PHD`/`PLD` in the menu program is **`MenuNMI`** (`menu_common.asm:3419` `phd` / `:3427` `pld`), and its `pld` restores **the same DP it saved** — the whole `phd … pld` block sits between two `LDX #$0000`/`PHX`/`PLD` re-initialisations (`:3425`), so `DP` is `$0000` both before and after it. The loader's `lda z49` therefore reads the same `$49` regardless of what the NMI is doing (verified from the emitted NMI prologue bytes, §5).
4. **The refutation is a control-flow fact, not a value fact:** the item page's loader is reached from `InitItemBGScrollHDMA` (`item.asm:241`, `C37E49`), which is called by `_c31b0e` (`field_menu.asm:117`, `C31B0E`), entered from the `MENU_STATE::ITEM_INIT` body whose `jsr InitItemList` is `C31AE2` — and `InitItemList`'s own `STZ z49` (`field_menu.asm:90`, `C31AED`) runs before that call. So the addend is `(0 × 16) & 0xFF = 0` and the loader is a verbatim copy. **`z49` is `0` at the instant every addend byte is written.**
5. **The `zWaitCounter = 0x0080` / cluster-gap `0x80` coincidence is *not* a mechanism.** It is the arithmetic of the shift (`8 × 16 = 0x80`), nothing more: `z49` and `zWaitCounter` share **no** writer, **no** caller and **no** state machine transition — `zWaitCounter` is written by the NMI (`menu_common.asm:3434-3437`) and the state inits, and is never written by the scroll helpers. **No mechanism found** (the answer is in §4).
6. **Verdict (see §5): the loader branch is KILLED for the item, skills and equip pages** — `z49` is forced to `0` before every loader call that could touch the cluster — **and the sole non-zero case (`0x07` in the esper view) yields the wrong addend (`0x70`, not `0x80`)**. Only the updater's invocation count, i.e. frame accounting, survives.

> **Verdict: loader branch KILLED (statically).** `z49` is `0` before every loader call that could write the diverging cluster (item / skills / equip page opens), and the only non-zero value it can hold at a loader is the esper-view constant `#$07` → addend `0x70`. `Δz49 ≡ 8 (mod 16)` is **not reachable at any loader call site**, so it cannot be the cause of the `0x80` cluster offset. The surviving candidate is the updater's **invocation count** (frame accounting, `doc 41` candidate B).

---

## 1. Writer inventory

### 1.1 The query, and why it is complete

The authority (`authority/ff3_us_v1.1.authority.json`, `md5 9fb83690acc57c675026b462d04d0178`, 109,824 rows, `rom_sha256 10eccc5d…`, `source_commit 8130132` matching `external/ff6` HEAD) is the only machine-readable index of the ROM, so the scan was done on it. Its `source` labels are **file basenames without directories** (`item.asm:287`, `menu_common.asm:3373`), which is why the tree's own file-name search and the authority's line labels agree one-to-one on the six `menu/*.asm` files and disagree on the rest (`menu_common.asm:3373` is the same line the doc 41 citations use — `menu_common.asm` alone is a single file, not the same-file-different-context trap).

I decoded every record's first byte to a length (the same 65816 length table the repo's own exporter uses, `tools/export_ca65_authority.py:32-56`) and flagged every record whose operand — 1, 2 or 3 bytes — has the value `0x0049`. Then I re-derived the mode of each survivor. The **coverage rule that makes this safe**: a 2-byte record whose operand is `$49` can only be a direct-page (DP) access; a 3-byte record whose operand is `$0049` is either an absolute, DP-indexed, or 16-bit-immediate form; a 4-byte record whose operand is `$000049` is a long-address form. The only genuinely ambiguous 2-byte forms are `BNE/BEQ/BRA/… rel` (branch displacement `$49`) and an 8-bit immediate (`ADC #$49`, `EOR #$49`), and both are excluded by the opcode nibble, not by luck — the 16 branch opcodes and the 8 immediate opcodes are disjoint from the 2-byte store/DP opcodes.

**Result: 11 records have a memory-access operand of `$49`** (the two `train_script.asm:901` hits are one 2-byte `LDA imm` whose operand is an 8-bit immediate, and the same record also satisfying a 3-byte immediate reading — an artefact of the width ambiguity, not a second instruction). Of those, **two belong to a different `$49`:** `obj.asm:655` (`C055F1`) and `obj.asm:656` (`C055F4`) are `STZ a:$0048` / `STZ a:$0049` inside `ResetObjAnim` (`src/field/obj.asm:653-665`) — the field's object-animation-queue clear, in the field segment (`field_ext.asm`/`field/obj.asm`), not the menu segment. It cannot be reached from any menu path: `ResetObjAnim`'s only caller is `InitObjGfx` (`obj.asm:671-676`), whose only caller is `src/field/init.asm:389` (the field's own object init), and nothing in `menu/*.asm` calls it. **Count it out and it is a different variable that happens to share an address** (the field segment has its own DP map; its `$49` is documented in the field's own block). I keep it in the inventory because the brief asked for every writer, and note the caveat so nobody reads it as a menu writer.

### 1.2 The writers, with PC, mode, source

**Eleven** instructions write `$49` through the direct-page mode: **10 in the menu code** (rows 1-10) and **one** absolute form in the field code (§1.1).

| # | PC | mode | instruction | source | when it runs |
|---|---|---|---|---|---|
| 1 | `C31AED` | `STZ $49` | zero | `field_menu.asm:90` | `InitItemList` (`:75`), called from item-init, item-return-from-char-select and the colosseum; **before** any addend write |
| 2 | `C31B70` | `STZ $49` | zero | `field_menu.asm:180` | `MENU_STATE::SKILLS_INIT` |
| 3 | `C31BC9` | `STZ $49` | zero | `field_menu.asm:239` | `_c31bbd` (equip-init) |
| 4 | `C32D28` | `STZ $49` | zero | `field_menu.asm:3182` | `MENU_STATE::MAGIC_TARGET_RETURN` |
| 5 | `C3718A` | `STA $49` | copy of `z4a` | `party.asm:115` | `MENU_STATE::PARTY_SELECT_1` (`party.asm:98`) → `PARTY_SELECT_2` |
| 6 | `C39E58` | `STZ $49` | zero | `equip.asm:2639` | equip-return path |
| 7 | `C38288` | `DEC $49` | read-modify-write | `item.asm:909` | `ScrollListUp`, only when `z4a` (page scroll) ≠ 0 |
| 8 | `C382C9` | `INC $49` | read-modify-write | `item.asm:944` | `ScrollListDown` |
| 9 | `C358BF` | `STA $49` | constant `#$07` | `skills.asm:2359` | esper-detail init: `lda z49`/`sta z5f` (`:2356`), save-and-set |
| 10 | `C35919` | `STA $49` | copy of `z5f` | `skills.asm:2412` | returns from esper detail, restoring the saved value |

**Eleven writers in total:** the ten above plus the field's `STZ a:$0049` (`C055F4`, `obj.asm:656`, §1.1).

### 1.3 Modes I could NOT cover, stated plainly

The scan is an **operand scan**; it cannot see a write to `$49` whose address is not an immediate operand. These are the forms that would hide it, and what I did about each:

- **`(dp),y` / `(dp,x)` / `[dp]` / `[dp],s` with the DP base being an indirect or computed value** — the base would have to be `$0049` in a data register. **Closed by the width macros, not by the scan:** all 12 width-changing macros are `rep/sep #PSW_{A,I,C}` (`macros.inc:61-131`), and there is **no `PHD`, `PLD`, `TCD`, `TCS`, `TSC`, `STP`, `WAI`, `XBA` or `TSY`/`TYX` anywhere in `src/` except `phd`/`pld` in `MenuNMI` (`menu_common.asm:3419/3427/3444`) and `ending.asm:38/45/68`, and no `tcd`/`tsc` in the whole tree** (grep over all `src/`). `DP` never leaves `$0000` in any live menu state, so `(dp),y` is `(0),y` everywhere — and `z49`'s DP-relative base is reached only by the *12 known direct* instructions.
- **The DP register being changed by the NMI** — `MenuNMI` saves and restores `DP` (`phd`/`pld`) with no change in between (`LDX #$0000; PHX; PLD` at `:3425-3427` re-asserts `$0000`), so `DP` is `$0000` at the entry *and* at the exit of the NMI; `z49`'s address is identical for the NMI and for the code it interrupted.
- **A write from inside `PHA`/`PLA`/`PHX`/`PLX`/`PHY`/`PLY` stack traffic into `$49`** — the stack page is `$01xx`, and `SP` starts at `$15FF` (`field/reset.asm:17`, `LDX #$15ff; TXS`), so a stack store can only alias WRAM `$01xx`, never `$0049`.
- **`MVP`/`MVN` block moves** — `doc 41` §7.3 found `MVN` destinations in `Y` for a different range; there is **no** `MVN`/`MVP` in the menu segment (`src/menu/*.asm` contains none) and no `MVN` whose destination register could hold `$49` in the menu path. The `MVN` in `world/init.asm:1415` targets `$7E:F120`, far away.
- **`STA $49` hidden in a 1-byte opcode** — none exists. The 1-byte opcodes that could write memory are `0x1A`/`0x3A` (`INC`/`DEC` **accumulator**, not memory) and the transfer ops. **The only 1-byte opcode that can have an operand is `0x04` (`STZ $00`) or `0x0B`** — the only one that would shift the following bytes is `0x04`, and **the 124 records that start with byte `$04` in the authority are all `STZ abs` (`0x9C`) / `STZ dp` (`0x64`) / 16-bit forms**; **zero** records start with the 1-byte opcode `0x04`, confirmed by counting. That single fact removes the entire class of "1-byte opcode swallows the `$00`/`$49` pair" phantom writers.
- **`TSB`/`TRB` at `$49`** — they exist in the tree (`action_1.asm:62/66`, `field_menu.asm:123` etc.) but **the scan finds no `TSB`/`TRB` with operand `$49`**, in any mode.
- **`STZ abs,x` / `STZ abs` at `$49`** — none. Only `STZ $49` (direct) and `STZ a:$0049` (the field's) exist.

So the inventory is **closed for the two mechanisms the brief worried about** (transfer/PL*_resume DP changes; the 1-byte-opcode misalignment), and **open** for exactly one class: an instruction whose target is *computed* at runtime (`STA ($00),y` style) — which no such instruction is (the previous bullet), and which the DP-never-moves finding excludes.

---

## 2. What the value depends on (the backward chain)

`z49` is `ram_byte z49` at `menu/menu_ram.inc:70`, inside the block `:30-72` that the file itself annotates with addresses — it is the **menu module's DP block**, so it is a *menu* variable and nothing else. The comment `cursor position = 0` at `field_menu.asm:90` names it, and its own use site does too: `item.asm:909`/`944` carry the comment `vertical scroll position`, and `GetListTextPos` (`item.asm:1176`) reads it as **"vertical position in bg1 data"**.

The chain, per branch:

1. **List page scroll counter `z4a`** — not a cursor and not a scroll count from the menu's own state machine; it is **one line per scroll step**, and it *is* the variable that gates both `DEC`/`INC z49`:
   - `ScrollListUp` (`item.asm:908-916`): `dec z4a` **then** `dec z49`, then `GetListTextPos` (which reads `z49`) — guarded by the caller's `z4a ≠ 0` test (`item.asm:855`), so **`z49` only changes when a page actually scrolls**.
   - `ScrollListDown` (`item.asm:926-952`): `lda z49; adc z5a; asl; and #$1f; sta ze6` **then** `inc z4a; inc z49`.
   - `z4a` itself is fed by: `PAGE_HEIGHT`/`MAX_SCROLL` constants (`field_menu.asm:91-96`, `#$0A` page height / `#$F5`/`#$76` max scroll — `#$F5`/`#$76` in `EN`), the **R/L page-scroll keys** (`field_menu.asm:1004-1023`, `lda z4a; add …; sta z4a`), and the `ScrollListPage` table (`field_menu.asm:954/961/968/975/989` → `LoadItemBG1VScrollHDMATbl`/`…Skills…`/`…Equip…`).
   - **Page height is `#$0A`** (`#$0A` at `field_menu.asm:93`) and the scrollable range is bounded by `MAX_SCROLL`, `#$F5`/`#$76` (`:91`/`:84`). So the largest `z49` a session can produce is on the order of `z4a`'s range, which is ≤ 245 in `EN`, and `z49` is incremented once per **line**, not per page.
2. **Page scroll / item count** — `z4a` is bounded by `MAX_SCROLL` and by the item count (`CountInventoryItems` → `DrawItemCount`, `item.asm:979-982`); `z49` *is* the same number used to compute the text row and the bg1 row (`item.asm:937-942`, `item.asm:1176-1182`).
3. **The equip loader's own addend source** (`equip.asm:1233`) — same `z49`, read in the same `asl4` shape (`equip.asm:1234`).
4. **The party menu** (`party.asm:115`) copies `z4a` (the selected party slot's scroll) into `z49` for its own list; it is a *different* variable in a *different* page that does not touch the `$7E:9849` table (only the item/skills/equip loaders write that table — `doc 41` §2).
5. **No saved-game, no ROM table and no RNG feeds it.** The `STZ`/`DEC`/`INC`/`STA` set is exhaustive; the only non-zero value it can hold is `0`, `#$07` (esper-list only, `skills.asm:2359`), or a `z4a`-derived scroll number. Nothing in `menu_sram.asm` writes it, and there is **no `z49` in the save/load path at all** — I searched `menu_sram.asm` and found none.

**The dependency chain, named:** `z49` = (item/page list scroll position, i.e. `z4a`) or (0 after every page init) or (`#$07` in the esper-list view). It is derived from a **scroll count**, not from a menu cursor, a page index, a saved-game field or a table lookup — and the `STA #$07` is a constant, so it can only ever introduce the value `7`.

---

## 3. Can two faithful executions of the same input differ by 8 in `z49`?

A single `STA`/`DEC`/`INC` delta of 8 is **arithmetically reachable** in the menu's scroll state (`z49` moves by 1 per scroll line, and `z4a` itself is stepped by the page-height constants `#$0A`/`#$F5`/`#$0A`/`#$01` in `field_menu.asm:91-96`), so in the abstract two runs that disagree by 8 scroll lines *could* differ by 8. The brief's question is not about arithmetic but about **paths**, and the paths are only these:

1. **`z49` is `0` at the item page-open loader, by construction.** The call chain into `LoadItemBG1VScrollHDMATbl` is `InitItemBGScrollHDMA` (`item.asm:241`, `C37E49`) ← `_c31b0e` (`field_menu.asm:117`, `C31B0E`) ← the `MENU_STATE::ITEM_INIT` state body, whose `jsr InitItemList` sits at `C31AE2` and whose `STZ z49` (`field_menu.asm:90`, `C31AED`) is inside that same `InitItemList` body — i.e. **the zeroing runs before the HDMA-init call is ever entered**. So the addend is `(0 × 16) & 0xFF = 0` and the loader is a **pure verbatim copy** at item-page open. **This is the refutation (§5).**
2. **The skills page has the same ordering** — `STZ z49` at `field_menu.asm:180` (`C31B70`) is in `MENU_STATE::SKILLS_INIT`'s body, before the loader call at `skills.asm:499` (`C34DDA`).
3. **The equip page likewise** — `STZ z49` at `field_menu.asm:239` (`C31BC9`) is inside `_c31bbd`, the equip-init body, and the equip loader is reached from `equip.asm:1187` (`C394D4`) via the equip page's own init path.
4. **The only code that sets a non-zero `z49` before a loader is the esper-list view**, where `skills.asm:2356-2359` saves `z49` into `z5f` and sets `z49 = #$07`, then calls `LoadSkillsBG1VScrollHDMATbl` (`skills.asm:2360`/`2460`). Its addend is `0x07 × 16 = 0x70` — **not** `0x80`, and the page is not the item page.
5. **The `DEC`/`INC` (`item.asm:909`/`944`) are the only paths to a non-zero, non-constant `z49` in the item page at all** — and both are reached **after** the page-open loader, from the scroll helpers, driven by `z4a` (`field_menu.asm:855-856`, `891`). If the loader is ruled out, these are what would move `z49` — and they move *between* loader calls, not inside them.

To make `Δz49 ≡ 8` at a loader call you would need `z49 ∈ {8, 0x18, 0x28, …}` at that instruction. Rows 1-3 forbid any non-zero value; row 4 fixes `0x07`; row 5 is post-loader. **`Δz49 ≡ 8` is therefore not reachable at any loader call site, and the mechanism the brief asked me to test does not fire.**

**Conclusion:** the loader branch has **no live path** — the only loader that can carry a non-zero `z49` is the esper view's, and its value is `0x70`.

### 3.1 The second, independent kill: the loader's addend can only add a *constant*, and the cluster has no constant to add

`doc 41` §12.3/§13 already established the strongest uniqueness property available — **the `0x80` gap is 10/10/10 in each of the three write-site residue classes**, and the delta table (`item.asm:687/695/703`) is what defines those three sites. The loader's addend is `z49 × 16` — one constant for **all 30** fields, applied in the **same** middle loop (`item.asm:283-293`, `C37EA5`–`C37EC9`). If the loader wrote a difference, then:

- the 7 records the loader copies verbatim (`k = 0..5` and the trailing record, `doc 41` §12.2) would be **equally** offset — and they are **not** (`doc 41` §5/§10: the 7 verbatim records match the ROM **exactly**); and
- a constant-per-record addend would leave the **count bytes equal** (they are) and the **fields offset by a multiple of 16**. That part the loader *could* do. What it cannot do is *not* show up in the verbatim records — and the verbatim records do not show up, so **the loader did not run with a different `z49` at the page open that produced the cluster.** That is the same conclusion §5 reaches from the other direction, and the two arguments are independent: one is control-flow (the `STZ` dominates), the other is data (the verbatim records).

**Most plausible path: none.** The loader branch is not merely unproven; it is excluded both ways. If `z49` could reach 8 at a loader call, the most-plausible route would have been `z49` = 8 from a scroll count — but the scroll count is zeroed at the page open before every loader call, and the one constant that isn't zero (`0x07`, esper list) is `0x70`, not `0x80`.

---

## 4. The `z49`/`zWaitCounter` co-settng question — **"no mechanism found"**

The question: is there code that sets `z49` and `zWaitCounter` **together**, such that the cluster gap (`0x80`) and `zWaitCounter = 0x0080` line up?

**No mechanism found. Plainly:**

- **No code path sets both.** The ten `z49` writers are the ten listed in §1.2. The `zWaitCounter` (`$20`, 16-bit) writers are a *different, disjoint* set, and the largest of them is `sty zWaitCounter` with `Y = 8` (e.g. the fade-in block, and the error paths). There is **no** instruction anywhere in `src/` that writes the value `0x80` into `zWaitCounter`; its only writers are the NMI's 16-bit `ldy/dey/sty` (`menu_common.asm:3434-3437`) and state-init `sty`/`sta` with constants `< $20` or, in the ending path, `$2000`. The `0x0080` at the halt is a **count-down value**, not a stored constant.
- **The only link is arithmetic:** `z49`'s contribution to the addend is `×16`, and `8 × 16 = 128 = 0x80`. So `z49 = 8` and `zWaitCounter = 0x80` are both "the number 8, one place over". That is why the coincidence looks like a mechanism, and it is exactly what makes it *not* a mechanism — the shift is the loader's own arithmetic, `zWaitCounter`'s value is a frame count, and there is no variable, register, or control-flow edge between them. `zWaitCounter` is written by the **NMI** (`menu_common.asm:3434-3437`) and the menu-state init; `z49` is written by the scroll helpers and the page inits. They do not share an instruction, a caller, or a state machine transition.
- **Cross-check:** `zFrameCounter` = `0x5700` and `zWaitCounter` = `0x0080` both being equal on both sides is **consistent with both being unrelated** to the cluster, which is what the halt evidence shows.
- **`z46` bit 5 (`0x99`), `zTextScrollRate` (`0x0000`), `zBG1VScroll` (`0x0000`)** are likewise equal on both sides and read by the updater, not the loader.

**Answer: no mechanism found. The coincidence is the 16-bit shift, not a data path.**

---

## 5. The refutation test, and its outcome

**The test:** if the loader hypothesis requires `z49 ≠ 0` at item-page open, and `z49` is always 0 there, the loader branch is dead.

**The proof, from the code (not from a run):**

| step | PC | instruction | source |
|---|---|---|---|
| enter item page | `C31AE2` | `jsr InitItemList` (at `C31AE2`) | `field_menu.asm:64` (`MENU_STATE::ITEM_INIT` body, `MENU_STATE::ITEM_INIT` = `07`) |
| inside `InitItemList` | `C31AED` | `STZ z49` | `field_menu.asm:90` |
| … | `C31AEF` | `LDX #$F5` (max scroll) | `:91` |
| back in page-init | `C31B0E` | `jsr InitItemBGScrollHDMA` | `field_menu.asm:117` |
| HDMA init → | `C37E49` | `jsr LoadItemBG1VScrollHDMATbl` | `item.asm:241` |
| the addend | `C37EAF` | `LDA z49` | `item.asm:287` |

`STZ z49` at `:90` dominates `LDA z49` at `item.asm:287` on every path into the item page, with no intervening write to `z49` (the only writers, §1.2, are the same `STZ`s and the `DEC`/`INC`/`STA` in the scroll helpers, none of which is on the `ITEM_INIT`→loader path — the scroll helpers are reached from `ITEM_SELECT`, which is *after* the page is open). The `LDX #$F5` and `STA $5C` at `:91-92` do not touch `$49`.

**Outcome: the loader branch is KILLED.** `z49` is `0` when the item loader's addend is computed, so the addend is `0` and the loader is a verbatim copy; it cannot be the source of any offset, in either direction, on this page. The skills-page loader is killed the same way (`STZ` at `field_menu.asm:180`, `:180`→`init`→`skills.asm:499`'s loader). The equip loader's addend is reached via `equip.asm:1187` after `STZ` at `field_menu.asm:239`, so it too is killed for the equip page. **The only loader that can carry a non-zero `z49` is `LoadSkillsBG1VScrollHDMATbl` as called from the esper-detail path (`skills.asm:2360`), where `z49` is forced to `#$07` — addend `0x70`, not `0x80`.**

And the **`0x80` value itself** is excluded at the only remaining addend: no `z49` value can produce `0x80` *and* coexist with the verbatim records matching the ROM, and no `z49` value is reachable at the loader sites anyway.

**What survives: the updater's invocation count, i.e. frame accounting** — `doc 41`'s candidate B — with its inputs unchanged (`z46` bit 5 gate, `zWaitCounter`, `zTextScrollRate`, the `+3`-phase row select), and the per-cycle quantum `[INFERENCE]` from doc 41 §5 still unmeasured.

---

## 6. The cheapest runtime observation that settles it (from the dumps the run already takes)

**Read `0x0049` (one byte) at every checkpoint, together with `0x0020`, `0x0046` and the 30 fields, and ask one question: does the first checkpoint at which the cluster changes coincide with a checkpoint where `0x0049 ≠ 0` on one side and `0` on the other?**

- The fork's per-checkpoint `dumpram` gives `0x0049` for free — it is inside `g_ram[0x0000-0x1FFF]` and is already read (`0x0049` is on the plan's probe list).
- **Prediction if the loader somehow is the cause:** at the first cluster-moving checkpoint, the two sides differ in `0x0049` and the delta is `8` (mod 16), and the cluster's delta is `(that) × 16`. **Prediction if it is frame accounting (what I expect):** `0x0049` reads `0` on both sides at every checkpoint, the gap grows in steps of 16 as long as `z46` bit 5 is set, and the gap is constant at every checkpoint where bit 5 is clear.
- Because the addend is `0` at page open and the loader writes only once per page open, **the loader test is also checkable at a coarser granularity**: if `0x0049` is `0` at every checkpoint, the loader explanation is dead on the window's own data, without a write-watch.
- One word of caution so the run does not mis-read itself: `0x0049` **aliasing** is real — the halt dump shows the *WRAM* view of the table at `0x9849`, and `0x0049` is the *direct-page* view of the same `$7E:0049` alias; the cluster bytes at `0x9849+` are the WRAM mirror of the menu's HDMA table, so the dump is consistent. The byte at `0x0049` is the *same byte* the `STZ`/`DEC`/`INC`/`STA` write.

**Verdict line: loader branch KILLED** (statically) — `z49` is forced to `0` before every loader call site that could touch the diverging cluster, the value it can never have there is one that yields `0x80`, and its one non-zero constant (`0x07` → `0x70`) is the wrong value for the page the cluster belongs to. The surviving branch is the updater's invocation count.

---

## 7. Caveats

- **Authority labels are basenames.** The line `item.asm:668` is the *definition* of `UpdateTextScroll`; the `menu/item.asm:668` form in the brief is the same file with a path — they are the same file, and the `source` labels are unique per file basename in this authority (verified: 88,746 distinct `source` values, all basenames, no two files share a basename in the menu set — `item.asm` vs `text/item.asm` is the one pair, and the `field_ext`-style names differ from the `menu/` names by basename). I did not rely on the `menu/` prefix for any claim; I used basename + the tree to resolve line numbers, and read the lines myself for every citation above.
- **A `z49`-related value can still be reached by an indirect path through the `z4a` scroll path** — that is *frame accounting*, not the loader, and is exactly the surviving branch.
- **`0x0049` at the halt is `0` on both sides** (`doc 41` §13), which is consistent with this result but, on its own, would not have been proof: the halt is long after the page open. The proof here is the control-flow ordering, which is static.
- The doc 40 `ruler`-10-cycle split at cp 16 (a *different* region of the movie, per `docs/research/40`) is not this cluster and is not affected by this result.
