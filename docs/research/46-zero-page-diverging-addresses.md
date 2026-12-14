# 46 · The low-page WRAM addresses the co-sim now sees diverging outside the mask

Placed from a delegated read-only investigation, **re-verified line by
line against the tree**, with two corrections marked below. Static analysis only — no guest, no compile, no
process. Every `file:line` resolves against the pinned disassembly
`external/ff6` @ `813013276c952fdd27edcf7b8b86f17291542cbf`, the same commit recorded as `source_commit` in
`authority/ff3_us_v1.1.authority.json`, so citations match the binary that was run.

Addresses in question: `$7E:000A`, `$00E0`, `$00E1`, `$00E8`, `$00EF` — offsets in the 128 KiB WRAM dump image.
Context: `docs/research/42` §13/§13.1.

## 0. Method, and the trap that had to be avoided

`$00E0`, `$00EF` etc. appear all over the tree as **constant values** — `BLIZZAGA_SPRITE = $00e0`
(`src/btlgfx/attack_anim_script.inc:233`), `IFRIT_BG1 = $00ef` (`:248`), attack-animation command IDs,
`#224` immediates. **I fell into this myself first**: a substring grep for `$00e0` returns those and looks like
a hit. The only sound route is the RAM-equate mechanism (`ram_org` + `ram_word`/`ram_byte`/`ram_res` in
`src/common/ram_var.inc` and the per-subsystem `*_ram.inc`) plus the hand-written notes in `external/ff6/notes/`.
Everything below is an equate assignment or an operand reference, never a substring match.

## 1. Headline: these are not one structure — they are the per-mode aliased tail of the zero page

Documented meaning **depends on which subsystem's driver last owned the page**:

| addr | menu (`menu-ram.txt`) | battle (`battle-ram.txt`) | field (`field-ram.txt`) | world (`world-ram.txt`) |
|---|---|---|---|---|
| `$000A` | controller repeat state — `zRepCtrlState` (`menu_ram.inc:22`) | "Unmodified Buttons Pressed this Frame" (`:9`) | — | `-` unnamed (`:8`) |
| `$00E0` | scratchpad (`:212`) | scratchpad (`:161`) | "BG fixed color math end (x2)" (`:221`) | X position **MSB** of `$DF-$E0` (`:146`) |
| `$00E1` | scratchpad | scratchpad | event-wait flags `ofs-----` (`:222`) | Y position **LSB** of `$E1-$E2` (`:147`) |
| `$00E8` | scratchpad | `zScratch[0]` (`battle_ram.inc:43`) | "Event Stack Pointer" (`:229`) | world flags `atvz?lsm` (`:156`) |
| `$00EF` | scratchpad | `zScratch[7]`; damage-word low byte | byte 4 of the `$EB-$EF` Event Code Data (`:231`) | "movement distance/pause counter" (`:169`) |

`$E0–$FF` is explicitly labelled scratchpad in both the menu and battle maps, so **none of `$00E0/$00E1/$00E8/
$00EF` is persistent game state**: they are rewritten by whichever routine is live. `$00E0/$00E1` are *not* a
16-bit pair in menu/battle (two independent scratch bytes `ze0`/`ze1`, `menu_ram.inc:184/185`); in the world view
they belong to two **different** position words. `$00E8/$00EF` are not one table either.

**Verified by me:** `menu_ram.inc` opens `ram_org $00` (`:4`) and walks `zZero $00, z02 $02, zRawCtrlState $04,
zCurrCtrlState $06, zNewCtrlState $08, zRepCtrlState $0A, zPrevCtrlState $0C` (`:7,10,13,16,19,22,25`) — so
`$000A` really is `zRepCtrlState`. The authority resolves the writer PCs quoted below (`0xC3A4F3 → ctrl.asm:136`,
`0xC3A524 → ctrl.asm:163`, `0xC11BA0 → ctrl.asm:20`).

## 2. `$7E:000A` — the lead, and what it actually is

**Verdict: labelled — controller input state, with two competing conventions.**

- Menu driver: `zRepCtrlState` (`src/menu/menu_ram.inc:22`, `ram_word` at `$0A`), "controller state with
  repeating buttons".
- Battle-graphics driver: `z0a` (`src/btlgfx/btlgfx_ram.inc:90`, `ram_word`), "unmapped controller state (for
  blitz input, L+R running)"; `battle-ram.txt:9` calls it "Unmodified Buttons Pressed this Frame".
- The two conventions disagree about where repeat mode lives: the menu map has repeat state at `$0A`, while
  `battle-ram.txt:5` labels **`$04`** "Buttons in Repeat Mode". Same bytes, reskinned by the last driver run.

The complete store set for `$000A` — five instructions, which is why it is watchable:

| `pc24` | form | `file:line` | role |
|---|---|---|---|
| `0xC3A4E1` | `STY` dir,$0A | `src/menu/ctrl.asm:129` | copy `zCurrCtrlState` into repeat state after the descender times out |
| `0xC3A4F3` | `STY` dir,$0A | `src/menu/ctrl.asm:136` | copy `zNewCtrlState` into repeat state (normal path) |
| `0xC3A513` | `TSB` dir,$0A | `src/menu/ctrl.asm:156` | set the A-repeat bit after its 32-frame delay |
| `0xC3A524` | `STA` dir,$0A | `src/menu/ctrl.asm:163` | store `zNewCtrlState_L` (clears A repeat) |
| `0xC11BA0` | `STX` dir,$0A | `src/btlgfx/ctrl.asm:20` | battle-graphics `UpdateCtrl` |

Repeat-descender timers: `$0225–$022A` (`src/menu/ctrl.asm:14-31`; direction delay `$0229` = 8 frames, repeat
rate `$022A` = 3, A delay `$0225` = 32).

**Correction to the delegated draft.** It asserted *"bit-0 of the low byte is the Start button"*. **That is not
supported by the tree.** `battle-ram.txt:10-20` gives the flag layout as `axlr----` for the high byte and
**`bystudlr` for the low byte** — so low bit 0 is **`r` (Right)**, bit 1 `l`, bit 2 `d`, bit 3 `u`, bit 4 Start,
bit 5 Select, bit 6 Y, bit 7 B. A **±1** delta is therefore a disagreement about the **Right direction bit**, not
about Start. This matters: it points at direction auto-repeat handling rather than at a menu-acknowledge button.

## 3. The offline discriminator, run by me on existing dumps

The draft's next step needed a write-watch. Most of the answer is already in the per-checkpoint dumps, so I ran
it there — every checkpoint where `$000A` differs in `ref60k` (stride 200, 14 checkpoints, frames 37,738–42,330),
reading the whole controller block and the descender timers from both sides:

| byte | A vs B at all 14 checkpoints |
|---|---|
| `$0004` `zRawCtrlState` | **identical** |
| `$0006` `zCurrCtrlState` | **identical** |
| `$0008` `zNewCtrlState` | **identical** |
| `$000C` `zPrevCtrlState` | **identical** |
| **`$000A` `zRepCtrlState`** | **differs**, low byte `0xB0/0xB1/0xB2` (±1 ⇒ the Right bit), high byte `0x04` equal |
| `$0225–$022A` timers | **identical** at every sampled checkpoint (`20 03 00 00 08 03`) |

**That is a sharply localised result.** Input itself agrees — the raw, current, new and previous button words are
equal on both sides. The repeat timers agree at every sample. Only the byte produced *between* those words by
the auto-repeat path differs, in one direction bit. So the divergence is not "the movie replayed different
input" and not "a timer is visibly off"; it is generated **inside `menu/ctrl.asm`'s repeat logic**, or by that
logic executing with a different phase between two 200-frame samples.

**The cheap experiment that follows from it, and the one I would run next:** pin those two routines to the
interpreter (`force_lle` on the `_c3a4bd` / `_c3a4f6` region, `menu/ctrl.asm:129–163`) and re-bracket. If
`$000A` stops diverging while the beam-latch jitter remains, we have an **AOT translation or pacing defect in a
specific, tiny routine** rather than a global timing drift — the first candidate this close to a mistranslation.
Standing caution from `docs/research/36`/`docs/status` history: a `force_lle` change must be re-gated against
the 55-save corpus, because analyzer/eligibility reasoning has twice disagreed with the corpus in sign. A pin
here is a **diagnostic**, not a fix.

## 4. `$00E0` / `$00E1` — unlabelled but heavily written scratch

Menu `ze0`/`ze1` (`menu_ram.inc:184/185`); field "BG fixed color math end" / event-wait flags; world X-MSB /
Y-LSB. They are the two most-used scratch bytes in the menu subsystem: **142 direct-page `STA` instructions
targeting `$00E0`/`$00E1`** in the authority (pattern `^85e[01]`, **checked by pattern**, so it under-counts
indexed/absolute forms), spread across `big_text.asm`, `config.asm`, `ctrl.asm` (which pushes/restores `ze0`
alongside `ze7`/`zeb` at `menu/ctrl.asm:83,95,173`), `equip.asm`, `field_menu.asm`, `item.asm`,
`menu_common.asm`, `party.asm`, `shop.asm`, `skills.asm`, `status.asm`, `save.asm` and others.

Observed: 20 events / 7 bursts, deltas +223 to −216, self-healing. **The least informative of the five** —
a value recomputed per routine from a frame-dependent input; it leaves no residue and its meaning at frame N
can only be fixed by a write-watch that records the caller.

## 5. `$00E8` / `$00EF` — battle scratch, plus a documented world counter

Battle view owns them as `zScratch[0]`/`zScratch[7]` (`src/battle/battle_ram.inc:43-45`, `ram_res 24, zScratch`
at `ram_org $e8`). `$00E8` is the 24-bit multiply/ratio operand of `Mult24` (`src/battle/math.asm:45-59`, loads at
`0xC247BE`/`0xC247C7`, store-back `STA dir,$e8` at `0xC247CC`) and the damage-fraction multiplier in `MultDmg`;
`$00EF` (with `$EE`) forms a 16-bit damage word (`src/battle/attack.asm:495-519`, `calc_dmg.asm:279-280`).
Authority store counts: **58 to `$00E8`, 39 to `$00EF`** (patterns `^8[56]e8|^84e8|^64e8`,
`^85ef|^84ef|^86ef|^64ef`; **checked by pattern**). Field view: `$00E8` = Event Stack Pointer, whose only direct
non-indexed writer is `src/field/obj.asm:5005` (`STY a:$00E8`, `pc24 0xC07AF9`); `$00EF` = byte 4 of the
`$EB–$EF` Event Code Data. World view: `$00EF` is the only genuinely counter-like name in the page — "movement
distance/pause counter" (`world-ram.txt:169`).

Observed: `$00E8` +1 and `$00E1` +23 once, both at frame 35,542; `$00EF` −16 once at frame 14,376, stable across
both strides (so well anchored, not a sampling phantom). Single-shot, self-healing deltas on battle scratch are
the signature of the two sides' damage/RNG computation taking a different branch **once**, after which the next
combat overwrites the same scratch and reconverges. Whether frames 14.3k–14.8k fall in a specific scene (the
draft guessed the opening Narshe battle/fade) is **[INFERENCE — not verified]**; nothing in our data names the
scene.

## 6. The low page *is* documented (a negative I checked rather than assumed)

`battle-ram.txt:1-26` ("$0000-$00FF Direct Page", controller words through `$0E`), `world-ram.txt:1-103`,
`menu-ram.txt:211-212` (`$D2-$DF`, `$E0-$FF scratchpad`), `field-ram.txt:214-236` ("$DF-$EF Event Stuff",
"$F3-$FF Decompression Stuff"). All five addresses are nameable from those sections. What the notes do **not**
give is a single semantic owner per byte — the low page is per-mode aliased scratch, exactly as §1 shows.

## 7. Mask edge, folded in from `docs/research/42` §13.1

`$15CF` diverged by −114 at frame 26,357 inside a contiguous 14-byte burst (`$15CF…$15DA`), and it is **one byte
below** the mask range `$15D0–$15FC`. A contiguous block burst is the signature of an interrupt frame pushed at
a different instant — the mask's own rationale — so the exclusion is one byte too tight to cover its own
mechanism. Static analysis found no scanned writer base ≤ `$15CF` with a non-negative index landing on it (the
lowest live indexed base in the band is `$15E9`, `docs/research/41` §7.2). This cuts both ways against decision
0030's follow-up: `$15E9/$15ED/$15F5` are live HP/MP/attribute bytes and should come **out**; `$15CF` may
legitimately belong **in**.

## 8. What to instrument

1. **`$000A` with the five-site write-watch** (`0xC3A4E1/4F3/513/524`, `0xC11BA0`) logging
   `{frame, new low byte, storing PC}` on both sides. It is per-frame rewritten (so not a fossil *inside* a
   menu/battle), its writer set is closed and enumerable, and §3 already shows the other four controller words
   agree — so a watch answers "different byte written at the same frame" vs "same bytes, phase-shifted frame"
   directly.
2. **The `force_lle` pin on the repeat routines** as in §3 — cheaper than a watch and available today, with the
   corpus caveat attached.
3. For `$00E0/$00E1/$00E8/$00EF`, a write-watch is the **only** way to assign meaning, because the byte is
   mode-aliased; record the caller `source` alongside the frame.

## 9. Limits of this note

Store/reader sets for the four scratch bytes are **characterised, not exhaustive** — an exhaustive writer list is
not a property of scratch bytes. Store counts come from authority operand-byte patterns and **under-count**
indexed/indirect and absolute forms (the field `$00E8` event-stack writer is absolute, listed separately).
Static naming is verified fact; **which** meaning is live at a given frame is not, and is left to the watch.
No ROM bytes, hex dumps, asm listings or RAM byte contents appear here — addresses, pc24s, mnemonics in prose,
counts and `file:line` only.

## 10. Addendum (the lead, 2026-12-06): the 40-frame *divergence position* matches the repeat-delay arithmetic

`docs/research/42` §15 recorded `$7E:000A` diverging on a 40-frame cadence but left the period unexplained.
Two new measurements narrow it rather than close it: the cadence is a transient train rather than drift, and
the 40 is a property of the *positions of divergence*, not of any writer's cadence.

**The cadence is a transient train, not drift.** In the stride-1 window `dumps_phase38k` (252 consecutive
checkpoints, frames ≈37,600+), `build/bisect/offset_series.py` reports the difference pattern
`S18 D1 S39 D1 S39 D1 S39 D1 S39 D1 S73`: **five isolated single-checkpoint differences, exactly 40 checkpoints
apart**, deltas `±1`/`+2`. So the byte differs for one sampled instant per period and then re-agrees — the shape
of a phase difference in a state machine, not of diverged state.

**The 40 matches the repeat-delay arithmetic, and that is as far as it goes.** This note's §2 lists the
descender timers: direction delay `$0229` = 8 frames and A delay `$0225` = 32 frames
(`src/menu/ctrl.asm:14-31`) — **32 + 8 = 40**, exactly the measured spacing. The arithmetic is a resemblance
and not a mechanism: `$0225`/`$0229` are *button-reaction delay* constants, not a store period, and doc 42
§15.5:759 records their gates `r0225`/`r0226` as equal on both sides at every sampled frame, so the two sides
cannot differ through those delays. The `rf_f20k` writer gap histogram settles the other half: `$000A` is
written **every frame**, with exactly one gap of 40 in 20,000 frames (doc 42 §24.8b item 2). The 40-frame
structure therefore belongs to the *positions of divergence*, not to any writer's cadence. `[INFERENCE]` that
the divergence's *phase* is set by the repeat lattice stays open — §24.8b item 2 refutes the writer-period
version of that reading, not this one.

**What the byte is, from the writer's own log.** In the frame-resolved 20,000-frame run (movie drive, 376,689
records) `$000A` is written in 8,334 frames but takes only **26 distinct values with 139 value changes**, 98 of
them toggling bit 7 (`b` in the `bystudlr` layout §2 cites) — i.e. a controller-state byte that moves on button
edges and is otherwise re-stored unchanged every frame. That matches this note's reading: it is the repeat state,
not the raw input.

**What this adds to §3's experiment.** §3 already showed that at the diverging instants the four sibling
controller words (`$0004/$0006/$0008/$000C`) *and* the repeat timers `$0225-$022A` are identical on both sides.
Combined with the 40-frame phase-lock, the difference is inside the repeat logic's own phase — a candidate is a
one-frame difference in the decrement or the store order of the `$0225`/`$0229` counters — and the §3 `force_lle`
pin plus the five-site write-watch (with `frame` and storing PC on both sides) is still the experiment that
decides it.

