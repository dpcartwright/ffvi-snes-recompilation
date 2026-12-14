# data_operand.py — the data-operand signal: what a routine walks

Status: **implemented**, gate `bash tools/check-no-rom.sh` passing; unit tests in
`tools/tests/test_data_operand.py`; run `python3 tools/data_operand.py --all`
(writes `build/naming/data-operand.jsonl`).

Follows [85-context-names.md](85-context-names.md), which established the ceiling
and named this lever.  85: "presence is not discriminating power" — the residual
572 rows carry no `descriptor`/`roles` token; their only signal is a caller count,
which says nothing about *what the routine does*.  This document records, honestly,
what the ROM bytes **do and do not** support for the remaining signal — the routine's
own data operands (what a table-walker iterates: base, index, element width, bound,
stride) — and states exactly where each field is unrecoverable and *why*, rather
than inventing it.  A wrong name misleads a reader; an absent one does not, so the
tool never infers what the bytes don't show.

Reads the **authority** (per-instruction ROM bytes + source tags) and nothing else.
No .asm/.dbg/.map was consulted (docs/research/56 §1 legal rule; owner decision
2026-12-02); provenance = our bytes + our facts only.  85's own license rule applies
unchanged here.

## 1. Population and headline numbers

The 1041 authored names in `port/recomp/names.toml`.  85 already split them: 469 got a
context token (`descriptor`/`roles`) from 85's run; the residual 572 have none.
We re-derive the residual from `build/naming/v2/staged.toml` (the rows whose evidence
line carries `desc=`/`roles=`), never from a hand-maintained count.

On the **full 1041**, this run emitted a `base…walk…` data token for **386** rows.
On the **residual 572** it emitted **62** — base+index in every one of them; of those,
**4** carry a bound, **22** a loop, **25** a width-1, **6** a width-2, 48 distinct
bases.  The remaining **510** are declined, every one the same reason: *no
16-bit-base index-scaled load/store in the body*.  (The 386-token figure above
includes the 469 context rows; the residual yield is 62.)

The 510 declines are the honest story and are the whole point: the routine's data
operand is **rarely recoverable from a bounded body** because the operand is *set
by a caller or an earlier instruction outside the node*, not written inside it.  The
bytes in the node, once the caller's value has already entered, contain only *uses*
of the base/index — not its assignment.  85 said captures are entry-edge only; the
same is true here for register state: there is **no** in-body assignment to read.

## 2. The three ceilings, and how each one *forces* a decline

### 2.1 24-bit linear base (ceiling 1)

The 65816 forms a table address as a **16-bit direct page** plus an 8-bit **data
bank** (`$00`); the full address is bank-page-page.  The *16-bit page* is in the
operand of every abs-indexed op; the **bank is not** — it is in no committed
artifact.  The authority carries per-instruction bytes; node keys carry a start-state
`M`/`X` but no bank; the tier-2 captures are entry edges, not register traces.  So
every 24-bit linear address we could name would be **half-guessed**: a real page with
an invented bank.  We therefore name only the 16-bit page and record
`base24: 24-bit base needs the $00 data bank; not in authority`.

This is why the most "famous" table walk in the set — the MDMA/HDMA DMA setup that
85 names `table_walk_loop` via a *shape* — still declines its full 24-bit address.
We can say `base2100`-class (a 16-bit DMA window); we cannot say which bank's
$2100.  Naming `base2100` without the bank is the honest half-claim.

### 2.2 Element width (ceiling 2)

The element size is the accumulator flag **M**, which is never recorded per
instruction.  Crucially: the *operand bytes of an `LDA abs,X` are the address, never
a width clue* — 3 bytes of opcode+address in *both* M=0 and M=1 (capstone-verified,
§3).  So the only marker that proves M is an **immediate** op: `LDA #imm` (0xA9) and
`CMP #imm` (0xC9) are 2 bytes when acc=8, 3 bytes when acc=16 (capstone's fixed
imm8 length is a 6502-mode artifact and *not* our source — the ROM byte-length is).
We set width **only** when the body's immediates exist *and all agree*; a body with
both is declined (`width: body mixes acc8 and acc16`), a body with none
(`width: no direct immediate accumulator-size marker in body`).  The width rule never
looks at the address-bearing abs-index op at all.

### 2.3 Stride and bound (ceiling 3)

The ISA has no stride/bound field; these are *shapes* we read from index arithmetic.
A `DEX;BNE` loop is a countdown-to-zero — it carries **no count**, so we decline
`bound`.  We emit a bound *only* for a **literal `CPX/CPY #imm8` whose next op is a
branch** — a 2-byte compare whose 1-byte immediate *is* the limit
(`bound: no literal 1-byte compare-against-index controlling a branch`).  The index
width matters: an acc-16 `CMP #imm16` is 3 bytes and tells nothing about the 16-bit
index, so the 2-byte guard is the rule, not a simplification.

We decline `stride` *always*: a stride would have to be `element_width × step`, but
`element_width` is itself ceiling 2 and `INX/DEY` would *imply* a fixed 1-element step
which the bytes don't distinguish from a multi-unit index advance.  Reporting a
stride would require guessing the *element size*, which we can't — so we decline it
and name the reason rather than multiply two unknowns.  `element_layout` (how fields
split inside an element) likewise needs a *proven split* (a load + a mask + a second
load), which bodies rarely carry end-to-end.

We emit `has_loop` (a backward branch) for all rows, but 85 already showed loop
presence alone is not discriminating power, so it is not a name token by itself.

## 3. capstone cross-check (ISA table validation)

`tools/tests/test_data_operand.py` cross-checks the abs-index table against
capstone 5.0.9 (the only arch with a 6502 decoder; no 65816 mode exists, so the
RMW family 0x??E and `STY abs,X` (0x9C) are ISA-rule-checked only).  We assert:

1. every op we label is 3 bytes with `, x`/`, y` in capstone's 6502 mode (the
   `abs,X`/`abs,Y` loads);
2. `0x8D` (STA abs), `0xA9` (LDA #imm), `0x89` (BIT abs) are **not** labeled — the
   even-high-nibble rule correctly keeps abs/imm out of the table;
3. `_STORE16 ⊆ _INDEX16`; 4. `_mode()[0]` says "16-bit base" **iff** the op is in
   the table.

**The key correction** the test caught: a naive *low-nibble* rule (`(op & 0xF) in
(9,0xD)`) silently labels `0x29 = ORA #imm` and `0x8D = STA abs` as abs-index —
because low-nibble 9 with an **even** high nibble is immediate, and 9 with an odd
high nibble is abs,Y; same for D vs abs.  `0x89` (BIT abs) and `0xA9` (LDA #imm) are
the classic false positives.  Our table requires an **odd high nibble** for the
16-bit-base claim, plus an explicit store list (STA/STX/STY/DEC/INC).  capstone
agrees with each labeled op; the test's `test_no_abs_or_imm_is_indexed` guards the
false-positive class forever.

`0x??C` (65C02 `BIT/TRB/TSB/STY abs`) is the one family where a low-nibble rule
*would* mislead: only `0xBC (LDY abs,X)` and `0x9C (STY abs,X)` are abs,X — the
other six 0x??C with an odd high nibble are zero/no-index.  We add 0xBC/0x9C by
name instead of by nibble; an ISA comment in the code says so.

`tools/check-no-rom.sh` passes unchanged (exits 0); it never reads `names.toml`
or our output.

## 4. The rule set in one place

A field is emitted **only** when *all* are byte-provable; otherwise declined with
a named reason:

| field | emit when | decline reason otherwise |
|---|---|---|
| base | ≥1 abs,X/abs,Y load/store in node | `no 16-bit-base index-scaled load/store in body` |
| width | ≥1 imm op **and** all same acc-size | `no direct immediate …` / `mixes acc8/acc16` |
| bound | literal `CPX/CPY #imm8` → branch | `no literal 1-byte compare … controlling a branch` |
| stride | **never** | `ISA has no stride; …` |
| layout | (none yet) | `no element-width / split evidence` |
| 24-bit base | **never** | `needs $00 data bank; not in authority` |

A row's token = `base%04X_walk{x,y}[_w1|_w2][_bnd<N>]`.  Absent segments = declined.

## 5. Before / after (30 rows; residual only)

Names below are the **current committed name** (85/v2).  The token is what this
tool's data signal *adds*; it is **not** a replacement — 85's context token and this
one are complementary (one names the *shape/IO role*, the other the *operand*).  A
`—` means the token carries no bound (so the walk length is unknown).  Sorted by bound
first; base-only rows follow to fill 30.  All declines in the tail are the single
`no 16-bit-base index-scaled load/store in body`.

| pc | current name (names.toml) | data token | missing |
|----|---------------------------|------------|---------|
| c15c08 | `call_to_c15a47_$c15c08` | `base4D83_walkx_w2_bnd192` | — |
| c15d12 | `call_to_c15a47_$c15d12` | `base4D83_walkx_bnd252` | — |
| c236d6 | `call_to_c25217_$c236d6` | `base3A84_walkx_bnd3` | — |
| c31114 | `call_to_c3114e_$c31114` | `base3249_walkx_bnd128` | — |
| c1995e | `call_to_c19949_$c1995e` | `baseE751_walkx_w2` | — |
| c19626 | `call_to_c19670_$c19626` | `base89B4_walkx_w1` | — |
| c1965c | `call_to_c1c387_$c1965c` | `base8996_walkx_w1` | — |
| c12299 | `call_to_c121fd_$c12299` | `base824D_walkx` | — |
| c1198d | `call_to_c1022a_$c1198d` | `base800A_walkx_w2` | — |
| c1196f | `call_to_c11a2b_$c1196f` | `base8000_walkx` | — |
| c15b11 | `call_to_c15ace_$c15b11` | `base7BD1_walkx` | — |
| c104ca | `call_to_c11a2b_$c104ca` | `base7BBB_walkx` | — |
| c14ab9 | `call_to_c14a94_$c14ab9` | `base7B9B_walkx` | — |
| c1f9fc | `call_to_c16c8e_$c1f9fc` | `base74D7_walkx` | — |
| c1b05c | `call_to_c1b04f_$c1b05c` | `base63B0_walkx` | — |
| c19134 | `call_to_c194e2_$c19134` | `base62D0_walkx` | — |
| c1b881 | `call_to_c19cb0_$c1b881` | `base62C0_walkx` | — |
| c191d9 | `call_to_c19253_$c191d9` | `base62BF_walkx_w1` | — |
| c1b3ad | `call_to_c1185b_$c1b3ad` | `base62B6_walkx` | — |
| c19121 | `call_to_c194e2_$c19121` | `base62B0_walkx` | — |
| c1b017 | `call_to_c1bc86_$c1b017` | `base61BD_walky_w1` | — |
| c1b868 | `call_to_c1bc86_$c1b868` | `base61AE_walkx` | — |
| c14a65 | `call_to_c14e57_$c14a65` | `base5D31_walkx` | — |
| c3352f | `store_bright_$c3352f` | `base4200_walkx_w1` | — |
| c23bd0 | `call_to_c24b65_$c23bd0` | `base3DE8_walky` | — |
| c20e21 | `call_to_c24b5a_$c20e21` | `base3DD4_walky_w1` | — |
| c209b4 | `call_to_c24b65_$c209b4` | `base3B05_walkx_w1` | — |
| c21211 | `call_to_c20b36_$c21211` | `base3B04_walkx_w1` | — |
| c361fb | `call_to_c30acc_$c361fb` | `base344A_walkx_w2` | — |
| c3089f | `call_to_c31173_$c3089f` | `base33CA_walky_w1` | — |
| c00000 | `call_to_c06879_$c00000` | *(none)* | no abs-index in body |
| c00015 | `call_to_c0bb24_$c00015` | *(none)* | no abs-index in body |

A note on what a reader should take from a token row: `base4D83_walkx_bnd252` says
"this routine walks the page at `$4D83`, indexing with X, with a loop that ends
around a compare to 252" — i.e. a ~256-entry table walk.  That is **substantively
more** than `call_to_c15a47` (which just names its caller).  That is the whole value
of the signal, and the declines (510/572) are the equally important result: for the
overwhelming majority, the operand is a caller argument, not a fact in the node.

## 6. What is and is not proven here

**Proven / emitted.** 16-bit direct-page base (the two operand bytes of an
abs,X/abs,Y op — verified against authority bytes in a one-off verifier over every
token row: 0 problems), index register, loop flag, a *literal* bound, element width
where an unambiguous immediate exists.  capstone cross-check in the unit tests.

**Not proven (declined, named):** 24-bit linear base (no `$00` bank anywhere in our
artifacts), element *layout* (needs a proven split), stride (needs the element width
first), and any value *assigned outside the node*.  We do not report a width/stride
we can't name, and we never silently substitute a guess.

**Ceiling of the signal.** A routine whose data operand is a **caller parameter** is
in Principle un-nameable from the node body — that is most of the 510 declines, and
it matches 85's finding that capture-derived data is capped: our capture tier logs
*entry* state, not per-instruction, and a body uses its base without defining it.
Future signal would need either the **node-entry register state** (a different
capture tier — not the current one) or a **whole-program** base-flow pass that
propagates the caller's base into the node; that is outside this tool (and outside
85's "own bytes + own facts" rule if done via the 65816 ELF emitter's caller maps).

## 7. Gate

`bash tools/check-no-rom.sh` → `ok: no ROM image tracked` (exit 0).  The tool
writes only to `build/` (git-ignored); it reads only the authority, the program
manifest (structural node bounds) and `names.toml` (pc list).  No `.asm/.dbg/.map`
opened (56 §1).  Unit tests: `tools/tests/test_data_operand.py` (ISA/capstone).
