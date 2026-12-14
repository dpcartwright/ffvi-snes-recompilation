# 45. Who writes the masked WRAM ranges — and the value-level proof that settles `$15FB`

Read-only investigation delegated to a scout, with **every load-bearing line
re-verified by me** as marked below. It corrected two of my own published claims, both recorded here rather
than quietly fixed.

## 0. The root, and a correction to my method

The 65816 assembly our docs cite is the vendored reference disassembly at
`external/ff6` (everything8215/ff6), pinned by
`external.pins:18`. **Verified by me:** `git -C external/ff6 rev-parse HEAD` =
`813013276c952fdd27edcf7b8b86f17291542cbf`, exactly the pinned commit.

**My false negative.** Decision `docs/decisions/0030` asserted that `$F230–$F232` "carries no stated
justification anywhere in the repo". **That is wrong.** `tools/cosim.sh:28-30` justifies it explicitly, including
the incident that motivated it (a story-point co-sim splitting *there and nowhere else*, cp 924, 2026-12-04).
I had grepped for `MASK`/`ram-mask` and read `:6-16`, never the comment block at `:20-32` — **a pattern search
substituted for reading the region, which is exactly the failure I police everyone else for.** The same block
also carries a specific mechanism claim for `$15FB` that I had dismissed as uncited (§3).

**The citation everyone was repeating is wrong.** `common/reset.asm:150-168` appears in four files (39, 41,
0030, and the 2026-12-05 status doc). **There is no `common/reset.asm`** in the tree. The latch block is
**`external/ff6/src/field/reset.asm:154-168`**; the line numbers themselves (`155/158/161/168`) were correct.

## 1. `$7E:0630–$0632` — beam latches / the game's CPU-load meter. **Qualifies.**

`external/ff6/src/field/reset.asm`, inside the field main loop (verified by me, mnemonics and lines):
`:155` `stz $0632`; `:156` `lda hSLHV` (latch); `:157` `lda hOPHCT`; **`:158` `sta $0630`**; `:160` `lda hOPVCT`;
**`:161` `sta $0631`**; `:162` `lda hOPVCT`, and `:168` `sta $0632` for the max-since-reset meter. The authority
maps `pc24 C00150→:155`, `C00159→:158`, `C00162→:161`, `C00170→:168`. Runs **once per field frame**.

Why masking is legitimate: the stored values are copies of PPU beam-latch reads, so they encode **sub-frame
scanning phase**, not guest-visible state. **Corroborated by measurement** — the deltas I derived in
`docs/research/42` §8 at this offset are `+3, +3, −3, −7, −5, +4` over six consecutive checkpoints, with values
spread over 36…241. Small, sign-alternating, in-range-for-a-scanline. That is phase jitter, not corruption.

## 2. `$7E:F230–$F232` — the Mode-7 save/restore copy of the *same* profiler bytes. **Qualifies.**

`external/ff6/src/world/init.asm:1411-1423`, `PushMode7Vars` (entry `EE908C`): `ldx #$0520` (source),
`ldy #$f120` (dest), `lda #$06df` (size `$06E0`), `:1420` `mvn #$00,#$7e`; the inverse at `:1436`
`PopMode7Vars`. So `$00:0520–$0BFF → $7E:F120–$F7FF`, and `$F120 + ($0630 − $0520) = $F230`: **the masked bytes
are the copy of `$0630–$0632`.** Only those two MVN/MVP sites in the whole tree target the region (pattern
sweep), which is also why a literal-operand scan finds nothing — the address hides in Y.

## 3. `$7E:15D0–$15FC` — two explanations collide, and the measured values pick the winner

**The wrapper's claim (`tools/cosim.sh:24-27`)**, which I had wrongly called uncited: the region is the CPU
stack below `SP = $15FF` (`field/reset.asm:16-17` `ldx #$15ff / txs`); e.g. **`$15FB` holds the low PC byte the
NMI pushes from the WaitVblank poll loop (`$C0:0566 lda` / `$C0:0568 beq`)** — which of the two instructions got
interrupted is an execution-model phase detail, popped by RTI and never read.

**The scout's counter-evidence (verified by me):** `external/ff6/src/battle/equip.asm` treats `$15DB+X` as a
live per-actor attribute block — `:30` `lda $15db,x` (actor number), `:54` `lda $15f5,x`, **`:62` `lda $15fb,x`
commented "equipment"**, `:68/:74` `lda/sta $15ed,x` (**MP high byte**), `:75/:81` `lda/sta $15e9,x` (**HP high
byte**), with a 37-byte stride so only **actor slot 0** overlaps the mask. Authority confirms the two stores
(`C20F01→:74`, `C20F12→:81`). No explicit store exists for `$15D0–$15D8` (pattern sweep).

**How the values settle it.** From my own `cmp -l` derivation (`docs/research/42` §8), `$15FB` is **102 in one
model and 104 in the other**, alternating. **102 = `0x66`, 104 = `0x68` — precisely the low bytes of
`$C0:0566` and `$C0:0568`, the two instructions of the WaitVblank poll loop named above.** If the byte held
equipment or HP/MP data, two execution models running the same input would agree; if it holds the PC pushed by
an NMI that landed one instruction apart, the only possible values are `0x66` and `0x68`. That is the
wrapper's mechanism, confirmed at value level, and it is why `$15FB` diverging is *expected* rather than
alarming.

## 4. Conclusions, and the one thing that must change

1. **All three ranges qualify** under decision 0030's rule 4, so the mask is not widened by error — but for
   different reasons than any of us had written down: `0630–0632` latch phase, `F230–F232` the copy of those
   same bytes, `15D0–15FC` stack residue **specifically at `15FB`**. *(§5 and §6, added later, downgrade parts of
   that claim: `$F230–$F232` is a stale echo rather than a live copy, and the `15D0–15E8` residue is written by
   guest code we have not yet located, so that band is masked on pattern evidence rather than on a citation.)*
2. **The blanket label is what is wrong, not the mask.** The upper band `$15E9–$15FC` is *also* actor-0's live
   attribute block, and **`$15E9`/`$15ED` are HP and MP high bytes — guest-visible state.** Masking them under a
   "dead residue" label means a future divergence that lands there (rather than at `15FB`) would be silently
   waived as phase noise while being a real bug.
3. **Therefore: split the range, don't delete it.** Mask `$15D0–$15E8` (stack band, no explicit writer) and
   `0x15FB` (PC residue, value-proven) **individually**, and take `$15E9/$15ED/$15F5` out of the mask so
   HP/MP/attribute divergences fail the gate. This is a gate change and must wait for a window with no run in
   flight, and it should land together with the mask-absorbed counter decision 0030 point 2 requires, so we can
   see what starts halting.
4. **Method note kept on purpose:** the address of a diverging byte is not evidence about its role. The scout
   found a live guest writer at `0x15FB` and I had found the values pinned at 102/104; only putting them
   together — plus the poll-loop PCs from a comment I had failed to read — decided which story was right.

## 5. Measured correlation between the two masked ranges (2026-12-06) — §2's justification is weaker than it reads

§2 calls `$7E:F230–$F232` "the Mode-7 save/restore copy of the *same* profiler bytes" and treats that as carrying
over `$0630–$0632`'s justification. Comparing two build pairs shows the ranges are **not synchronised**, which that
wording hides:

| corpus | build pair | sampling | `$0630–$0632` differs | `$F230–$F232` differs |
|---|---|---|---:|---:|
| `build/tas/aot60` vs `lle60` | 2026-12-02 AOT vs all-LLE | 60 checkpoints, ~3,600-frame spacing, frames 0–215,857 | **58/60** | **0/60** |
| `build/bisect/dumps_phase38k` | to<notes>'s pinned pair | 252 **consecutive** frames, 37,600–37,850 | **0/252** | **252/252** |

Each range diverges constantly in one corpus and never in the other. "It is a copy, so it inherits the original's
excuse" predicts the two move together; they demonstrably do not.

What rescues the copy model is that it is a **frozen snapshot**: `mvn` copies `$0630–$0632` into `$F230–$F232` at
Mode-7 entry, so the copy holds whatever the originals were *at copy time*. If the originals differed then and
agree now, the copy differs while the source is equal (to<notes>'s `phase38k`); if the originals agreed at copy time
and differ now, the copy stays equal while the source churns (the 2026-12-02 pair, which never enters Mode-7 —
the first 216,000 frames of this movie do not reach the world map).

**So §2's qualification has to be stated, not implied:** masking `$F230–$F232` waives a *stale echo*, and the
presence of a `$F230` divergence is evidence about **an earlier frame** — the last moment the models disagreed
about `$0630–$0632` — not about the frame being sampled. That is exactly how `docs/research/42` §13.4 came to
report "a difference at every one of 252 frames" while the actual beam latches agreed at every one of them.
`$F230` is a fossil, not a live signal, and quoting it as one would be wrong.

## 6. Correction to §3's mechanism (2026-12-06): the bytes are not CPU pushes — and that is *better* for us

§3 accepted the wrapper's wording: `SP = $15FF`, so the NMI's `PHA/PHB/PHX/PHY/PHK` land at `$15FB`. **That
mechanism is mechanically impossible on the 65816.** The stack pointer is 8 bits; `field/reset.asm:17-18`'s
`ldx #$15ff / txs` sets only `SP = $FF`, and the hardware stack therefore lives at `$DB:0100–$01FF`, never at
`$15xx`.

Measured, on twelve field-mode A-side dumps from `build/bisect/dumps_ref43k_s50`:

| region | bytes sampled | in `0xC0–0xCF` (return-address banks) | zero |
|---|---:|---:|---:|
| `$7E:0100–$01FF` — where the hardware stack actually is | 3,072 | 0 (0.0%) | **3,072 (100%)** |
| `$7E:15D0–$15FC` — the masked range | 540 | 0 (0.0%) | 261 (48%) |

The stack page is completely untouched in our captures, while the masked range is half-populated and *changes
between frames*. So the "CPU stack" label in `notes/field-ram.txt:879-881` / `notes/battle-ram.txt:407-411` is
almost certainly a documentation artifact of that same `ldx #$15ff` line — and the two RAM maps are therefore
**not** a writer citation.

**What this does NOT touch: the value-level verdict.** `$15FB` measured 102 in one model and 104 in the other,
and `102/104 = 0x66/0x68` are the low bytes of the two WaitVblank poll-loop instructions (`$C0:0566`, `$C0:0568`).
That is a measurement, and no mechanism story overrides it. What changes is *who wrote it*: **guest code stored
those bytes there explicitly**, as part of a software save area (`$1500–$1507` are the NMI/IRQ jump-code slots —
the game installs RAM trampolines), not the CPU's implicit push. §4's recommendation is unchanged and arguably
strengthened: `$15E9`/`$15ED`/`$15F5` come out of the mask.

**Why the correction is worth making, in one sentence:** a CPU push can never be enumerated, but a software
writer can — so `$15D0–$15E8` is now a range with a *findable* writer set, and decision 0030 rule 4 ("mask
membership requires a writer citation") becomes satisfiable there instead of permanently waived on faith.

**Two things now open, both cheap and neither needing a build:**
1. Find the guest code that writes the `PC`-shaped bytes into `$15FB` (and the `$15D0–$15E8` band generally):
   the NMI trampoline installed via the `$1500–$1507` jump-code slots is the place to look. Until then the band
   is masked on *pattern* evidence, not a citation.
2. `$15E3` — the persistent `+2` the `writes` variant carries (`docs/research/42` §12) — is **not** in a stack
   band at all under the corrected reading: with `battle/equip.asm:24-30` computing `X = charnum × 0x25` from a
   `$15DB` base, `$15E3` is **character record 0, offset +8**, in the same block as `:59` `+0x10` status 1,
   `:62` `+0x20` equipment, `:68` `+0x12` MP high, `:75` `+0x0E` HP high (line numbers from a fresh grep; §3
   cites some of them 3 lines lower). Its name is still unknown — no commented access to `+8` exists in the
   source — but a `+2` on a per-character field is a far more interesting bug than a `+2` on dead residue, and
   it should be identified from the dumps we already have before any further variant build.

**Contested (2026-12-06):** this section's central mechanical claim — that the 65816 stack pointer is 8 bits and the hardware stack therefore lives at `$DB:0100-$01FF` — does not hold against the instruction it cites. `field/reset.asm` clears emulation mode (`clc` / `xce`) with `longi` before `ldx #$15ff` / `txs`, so S is 16-bit and takes the full `$15FF`, placing the stack page at `$15` — inside the masked band — and the hardware stack is always bank `$00`, so `$DB:0100-$01FF` is not a stack address at all. The measurement above (`$7E:0100-$01FF` reads 100% zero) therefore tests the wrong page. The value-level verdict is unaffected, and the `$15E3` / `$15DB` finding in item 2 above stands on source rather than on this mechanism. Counter-evidence and the discriminating test are recorded in `docs/decisions/0030-ram-mask-gate-scope.md`.

## 7. Provenance of this note

Scout's search surface: `read external.pins:18`; globs over `external/ff6/src/**`; `read` of
`field/reset.asm:{1-43,110-172,759-843}`, `world/init.asm:1399-1448`, `battle/equip.asm:{1-33,54-98}`;
tree-wide greps for `mvn|mvp` and for stores into `$15D0–$15D9`; authority jq queries over
`C00150/159/162/170`, `C20F01/F12`, `C00560..C00573`. "Checked by pattern": the MVN sweep and the `$15D0–$15D8`
store grep. "Read directly": every cited line. **My re-verification:** `cosim.sh:20-32` read in full,
`common/reset.asm` absence, `field/reset.asm:155-168` mnemonics, `battle/equip.asm:30/54/62/68/74/75/81`,
`external/ff6` HEAD vs pin, and the `0x66/0x68 ↔ 102/104` arithmetic from my own dump comparison.
