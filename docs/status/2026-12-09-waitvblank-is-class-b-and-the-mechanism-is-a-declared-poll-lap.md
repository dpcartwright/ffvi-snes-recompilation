# WaitVblank is class (b), and the mid-extent mechanism is a declared poll lap

Measured 2026-12-09, four independent bodies of evidence. This settles whether `hle_func` can work on the
largest single routine share, and it identifies the mechanism behind the dominant residual class.

## The entry arrival class: (b), both instances

`$C00564` and `$C11A24` are entered from **compiled callers** — class (b), which `hle_func` covers — on:

1. **Discovery rows**: of the opening-window capture's 1,085,783 `call_gap`/`goto_gap` rows, **zero** involve
   the wait PCs (`$C00564/66/68/6A/6C`, `$C11A24/26/28/2A`) as either site or target.
2. **Manifest inbound demands** (program `b8926465`): `C00564:M1X0` has **9** `direct_call`/`aot_exact`
   inbound demands (sites at `0xC000AA`, `0xC0C102`, from callers `C00019/C00085/C000AA/C000E5/C000F0/
   C0010D/C0C62B/C0C0EF`); `C11A24:M1X0` has **7** (`0xC101FD`, `0xC1022C`, `0xC14725`, `C14734/4/45`).
   The generated caller is exactly class-(b) machinery: frame push, `hrv=2`, a case-2 direct
   `sub_C00564_M1X0` call, and other mode cases through `interp_tier_run_call_frame`.
3. **Playthrough capture** (program `5dede0b5`): zero wait-PC discoveries, cost rows M1X0-only, and
   **zero cost rows at either entry** — cost appears only at the interpreted lap interiors.
4. **Mirror banks** `$80`/`$BF` never appear as targets.

So `hle_func` at the entry covers all 16 interior PCs, and the phase-1 proof (four variants materialised
plus a dispatch row) applies directly.

## The mechanism: compiled-replay exclusion, not a missing entry

**`port/src/game_rtl.c:281` `bridge_in_idle_poll_lap` excludes a compiled resume from entering a declared
idle-poll lap**, and the in-file note near line 10,669 names "the WaitVblank beq". The declaration set is
`game_rtl.c:201-207` (8 PCs, including `$C00566`). That is why these PCs are interpreted despite being
`aot_eligible` with compiled bodies: **the bridge deliberately refuses compiled resume into the lap.**

Two consequences worth stating plainly:

- **The declaration set is a lever in both directions.** Declaring a poll PC *adds* interpreted work by
  refusing compiled resume; what it buys in exchange is timing/state fidelity for the lap. So the trade is
  explicit: fidelity versus interpreted share. Whether the remainder of the mid-extent class is the same
  mechanism or a different one is being investigated separately against the census's 87.65 % / 95.31 %
  split — this finding covers the declared-poll subset measured here, and should not be inflated beyond it.
- **The cost split sets the order.** `$C0` spin costs 17.52 M + 17.80 M cycles; `$C1` spin costs 5.69 M +
  5.74 M — about a quarter. Porting `$C1` first would polish the smaller half.

## Three port-shape hazards found before building

1. `INC $47` at `$C11A24` has **no generated `D.l` guard**: the static charge folds it in, so any caller
   other than the capture-observed zero-`D.l` caller mis-prices the lap and a bit-exact replay fails. The
   `$C0` block does guard (`if (cpu->D & 0xFF)`, `bankc0_part00_v2.c:11056/73/89`). Both instances must be
   pinned to `D.l == 0` or the `+1`/`+6` charge replicated explicitly.
2. `$C1`'s first opcode is a read-modify-write whose data address the emitter guards against MMIO
   (`bankc1_part00_v2.c:68270`); a hand helper must test `D+47` for MMIO itself or lap pricing diverges.
3. The `$C0` wait's cost comes from the `D.l` `+1`/`+6` dynamic charge, so a "wait semantics" helper must
   reproduce that add exactly.

A helper that is semantically right but charge-wrong is worse than none, because it changes timing silently
for other callers.

## Plan effect

The WaitVblank port proceeds, `$C0` first, under the standing acceptance (corpus byte-identical, 885k share
below iter4's 1.5657 %, `of` exactly 40,302,065,620). The mechanism finding is passed to the mid-extent
investigation to be tested rather than assumed, and the declaration set's two-way trade is recorded as a
plan-level question: it decides whether the fix for this class is a hand port or the host-side fast-forward.
