# 0030 — What the co-sim's `--ram-mask` does and does not license a gate to claim

Status: accepted, 2026-12-06. Engineering decision by the session; not an owner ruling. Supersedes no earlier
record — before this, the mask's semantics were assumed rather than written down, and the assumption was wrong.

## Context

The lockstep co-sim compares guest state every checkpoint. `tools/cosim.sh` passes
`--ram-mask 0x0630,0x0631,0x0632` (and neighbours), on the long-standing belief that those bytes are dead
stack. Three findings, all measured 2026-12-05/06, broke that belief:

1. **Those bytes are live.** `$7E:0630–0632` are the PPU beam latches (`hSLHV`/`hOPHCT`/`hOPVCT`), written
   every field frame by the game's own CPU-load profiler at `$C0:0150/0159/0162/0170`
   (`external/ff6/src/field/reset.asm:154-168`; `docs/research/41` §7 and §14; `docs/research/45` corrects the
   `common/reset.asm` path this record originally used — that file does not exist). The mask actually applied by our wrapper is
   `MASK=0x15D0-0x15FC,0x0630-0x0632,0xF230-0xF232` (`tools/cosim.sh:33`, passed as `--ram-mask "$MASK"` at
   `:100`). **This record's first revision claimed `$F230–$F232` "carries no stated justification anywhere in
   the repo"; that was false.** The wrapper justifies both bands in detail — `$15D0–$15FC` as field-stack
   residue below `S` with `$15FB` named specifically as the low PC byte the NMI pushes from the WaitVblank poll
   loop (`tools/cosim.sh:24-27`), and `$F230–$F232` as the world map's `mvn` save/restore of `$0520–$0BFF`,
   which split there and nowhere else at cp 924 on 2026-12-04 (`:28-30`). I reached that false negative by
   grepping for `MASK` and reading `:6-16` rather than reading `:20-32` — pattern-search-instead-of-reading,
   the failure mode this project keeps meeting. The wrapper is still loose in two ways: `:12` and `:17` describe
   `$15D0-$15DF` while the value runs to `$15FC`, and both call the band uniformly "dead" when its upper bytes
   are actor-0's live HP/MP/equipment (`docs/research/45`).
2. **The mask absorbed at least 2,000 divergence events** on the 885k-frame run whose tally line never
   printed because the run halted (`docs/research/39`). A waived class of that size was invisible.
3. **The mask is not a hash mask.** The `ram` hash always covers the full 128 KiB (`cosim_state.c:120`);
   the mask only affects the classification helper, and `ram_divergence_masked()` returns False unless the
   split set is exactly `["ram"]` (`snes_cosim.py:176`). So on the frame-673,600 failure the mask was **never
   consulted at all**, while everyone believed it was doing the forgiving.

And the mask's first byte is the earliest symptom of the bug still open: the deterministic reproducer's first
differing byte at guest frame 5,191 **is `0x00630`** (`docs/research/42`, and the stride-perturbation control
that proves the frame is real).

## Options considered

- **Remove the mask entirely** — every run halts on beam-latch skew, including runs whose guest state is
  otherwise identical. Diagnosis gains a second symptom; the gate becomes unusable, and we would lose the
  885k-frame validation runs that are the actual acceptance criterion.
- **Keep masking and say nothing** — what we had. Produces sentences like "guest state agreed for 964
  checkpoints" that are true only inside a range nobody had defined, and lets a mask silently waive the
  class of divergence it was invented to excuse.
- **Keep the mask, but make it visible and bounded** — the mask stays a gate policy, and every event it
  absorbs is counted, named by byte range, and printed; the verdict sentence states its scope. Chosen.

## Decision

1. **The mask is a gate policy, not a truth function.** It exists because beam-latch values encode
   sub-frame sampling phase, not guest-visible state. A co-sim "PASS" therefore asserts: *guest state
   agrees at every checkpoint outside the masked ranges.* It never asserts sub-frame timing agreement.
2. **A mask may never waive a class silently.** Masked-range divergences must be counted and printed with
   their byte ranges and frames, in every run's output, so "2,000 events waived" is a number in the report
   rather than an inference from an absence.
3. **Diagnostic runs are unmasked.** Any run whose purpose is to find or confirm a divergence — including
   the frame-5,191 reproducer ladder — must not be allowed to call a masked comparison a correctness result.
   Narrowing `--compare` or widening `--ram-mask` is experimental bookkeeping only.
4. **Mask membership requires a writer citation.** A byte range enters the mask only with a `file:line`
   showing what writes it and why the value is not guest-visible. **Judged against that standard after
   `docs/research/45`, all three ranges qualify — for different reasons, and only one of them under the label
   the wrapper uses.** `$0630–$0632` = beam latches (`external/ff6/src/field/reset.asm:154-168`; authority
   `C00150/159/162/170`); `$F230–$F232` = the Mode-7 `mvn` copy of those same bytes
   (`external/ff6/src/world/init.asm:1411-1423`, justification already written at `tools/cosim.sh:29-31` — an
   earlier revision of this record claimed there was none, which was a grep-for-pattern failure, not the
   repo's); `$15D0–$15FC` = stack below `SP=$15FF`, **proved at value level for `$15FB`**: it diverges as
   102 vs 104, i.e. `0x66`/`0x68`, the two low PC bytes of the WaitVblank poll loop at `$C0:0566`/`$C0:0568`
   that the NMI pushes (`tools/cosim.sh:25-28`).
   **But the blanket label is wrong and dangerous:** `external/ff6/src/battle/equip.asm` uses `$15DB+X` as
   actor slot 0's live attribute block, with stores at `:74` (**MP high**) and `:81` (**HP high**) and a read
   at `:62`. `$15E9/$15ED/$15F5` are guest-visible. **Action:** split the mask — keep `$15D0–$15E8` and
   `0x15FB` individually, remove `$15E9/$15ED/$15F5` so an HP/MP divergence fails the gate instead of being
   waived as "dead residue". Gate change: only in a window with no run in flight, together with the absorbed
   counter required by point 2.

## Consequences

- Every gate row in the README and every co-sim report needs the scope sentence; "zero interpreted work
  diverging" is a claim about masked state, and must be written that way.
- The merged coordinator's first-mismatch subsystem table helps here: it names which subsystem split, so a
  `ram`-only split inside the mask reads differently from a `ram`+`ppu` split outside it.
- **Not yet implemented:** point 2 needs host-side work — an enumeration of masked-range mismatches
  (a `--mask-report`-style output) in the fork. Until it lands, the requirement is met by parsing the
  per-checkpoint mismatch records and counting them against the mask ranges ourselves, which is what the
  ≥2,000 figure came from. Tracked as follow-up; no code exists yet.
- If the open divergence turns out to be genuine guest-visible state (not latch phase), the mask ranges
  come under review again — they are currently where the symptom first appears, which is exactly why they
  cannot be treated as inert.

## Verification

The code facts are cited, not remembered: `tools/cosim.sh:33` (the mask default `0x15D0-0x15FC,0x0630-0x0632,
0xF230-0xF232`) and `:100` (passed as `--ram-mask`), `:12` (its prose justification, which covers less than
the value), `external/snesrecomp/tools/snes_cosim.py:273` (`--ram-mask` requires `--compare`, so the mask is
only live because `COMPARE=ram,ppu,cart` by default), `:291`/`:309` (where `ram_divergence_masked` is
consulted), `cosim_state.c:120` (full-128 KiB hash), `snes_cosim.py:176` (`ram_divergence_masked` returns
False unless the split set is exactly `["ram"]`), `field/reset.asm:154-168`
(the latch writers), `docs/research/41` §7/§14 (writer proof and the `27×2+3=57` cluster arithmetic),
`docs/research/39` §17 (scope sentence), `docs/research/42` (frame-5,191 first differing byte is `0x00630`).

What is **not** verified: any claim that a masked run's pass implies sub-frame timing agreement — that is the
thing this record forbids.

## Status update (2026-12-06): the mask no longer satisfies this decision's own rule 4

Two of the three masked ranges were justified on evidence that has since been measured:

| range | the claim this record inherited | status now | citation |
|---|---|---|---|
| `$0630–$0632` | beam-latch phase, writers cited | **holds, now audited** — writer *and* reader audit below | `docs/research/45` §1, `docs/research/48` |
| `$F230–$F232` | Mode-7 `mvn` copy of those same bytes | **holds, with a caveat** — it is a frozen snapshot, so its divergence is evidence about an *earlier* frame, not the sampled one (`docs/research/45` §5) | `docs/research/45` §2, §5 |
| `$15D0–$15FC` | "CPU stack below `SP = $15FF`" — dead residue | **does not hold** | `docs/research/45` §6, `docs/research/42` §15.1 |

The stack reading is mechanically impossible: the 65816 stack pointer is 8 bits, so `ldx #$15ff / txs` places the
stack at `$DB:0100–$01FF` — which measures **3,072 of 3,072 bytes zero** in our field captures — while the masked
band is half non-zero and changes frame to frame. Nothing in `external/ff6/src/**` writes `$15D0–$15E8` in any form
(literal, long `$7e15xx`, pointer-indirect, or block move), and a change-signature scan over 252 consecutive
stride-1 frames finds **no block-copy partner** for any byte in it. Two incompatible live readings cover parts of
the band — the battle character block at `$15DB + 0x25·char` (`battle/equip.asm:24-30`) and per-object arrays
addressed `base + slot` (fork `debug_server.c:4645-4662`) — and neither is authority for the whole span.

**Consequence for the gate.** Rule 4 is now unsatisfied for `$15D0–$15E8`, and `$15E9`/`$15ED`/`$15F5`/`$15FB` are
documented live state. **A run that passes today under this mask does not license the claim it is being used to
make.** The split recommended in `docs/research/45` §4.3 becomes required before any further pass claim, and the
instrument that can close the remaining gap — naming the writer of the unidentified band — is the interpreter
write-watchpoint on the fork (branch `ffvi/interp-write-watch`, in flight as of this commit).

Also corrected in the Verification list above: it cited `common/reset.asm:150-168`, a path that does not exist in
the disassembly; the latch writers are at `field/reset.asm:154-168`.

## Progress since (2026-12-06 morning)

| this decision demands | state |
|---|---|
| the false justification removed from the gate | **done** — `tools/cosim.sh:24-27` no longer claims dead stack; it names the live writers (`battle/equip.asm` references exactly `$15db,$15e9,$15eb,$15ed,$15f5,$15fb`) and states that a pass does **not** assert full RAM equality. Compressed to four lines so `MASK` stays on **line 33**: a longer note would have shifted it and silently invalidated ~25 `cosim.sh:33` citations across `0030` itself, docs 31/39b/40/41/45 and three status notes |
| quantify what the mask absorbs (item 2) | **a fork MR, open,** on the fork (`ffvi/mask-absorbed-ledger`, spec = `docs/research/47`): per-range `compared`/`absorbed`/earliest-absorbing-checkpoint plus a TOTAL, printed at run end **and every halt, including a green run**. Pure observability — reads only the diffs the mask path already byte-verified, no new host I/O, no verdict change, silent when `--ram-mask` is unset. Reviewed by the parent and mutation-tested four ways (no range filter → 3 failures; last-wins `first_cp` → earliest-not-last fails; flat counter → per-range independence fails with `[2,2] == [2,0]`; ignoring resume → the `first-frame` test fails printing the lie `first-frame=600`) |
| the instrument to name the `$15D0–$15E8` writer | **merged and pinned** — `ffvi/interp-write-watch` landed as `8f8bf2a8c642`, `external.pins` and the vendored tree are on it, `port/gen.lock` re-recorded (14/14). First host build containing it is compiling now (`build/port-watch`, interpreter-only); every binary dated before 2026-12-06 06:40 predates the watch, so no existing result could have used it |
| the split itself | **still pending, deliberately** — unmasking `$15D0–$15E8` today would turn the gate red on bytes we cannot yet explain, which is pressure without information. The order is: writer PC from the watch → decide per byte → split |

One correction to the table above: `$15DF` was listed here as having an identified live writer via
`field/menu_ram.inc:60`. That citation is wrong — the file is `menu/menu_ram.inc` and line 60 is `z45`, and **no
reference to `$15DF` exists anywhere in `external/ff6/src`**. `$15DF` belongs with `$15D0–$15E8` under *no writer
cited*, which widens that unresolved span by one byte rather than narrowing the live-state list.

### Rule 4's instrument now exists: the contiguous band, pinned

Rule 4 asks for `$15D0–$15FC` — 45 contiguous bytes — to be watched, and the 8-slot exact table cannot do it: a
45-slot request rejects at slot 9 with `table full`, which is a vacuous pass in a different costume (the run looks
armed, watches almost nothing, and reports nothing). a fork MR in the `snesrecomp` project added a contiguous band
entry beside the exact table and merged as `e4239cf574fab2e2b2a53dfdd358362b4a809364`; `external.pins` and the
vendored checkout are on that commit and `port/gen.lock` is re-recorded (`tools/gen-lock-check.sh`, 14/14).

| this decision demands | state |
|---|---|
| an instrument that can watch the whole band in one launch | **merged and pinned** — `SNESRECOMP_WATCH_BAND=0x15D0-0x15FC`; the band is its own entry, so the exact table's 8-slot cap and per-scan cost are untouched, and a band hit consumes no slot |
| the band's own run, which produces the writer PCs | **not yet run** — 20,000 frames with writers mapped by `build/bisect/pc_map.py`, plus the armed/unarmed purity control in band mode, both needing a binary built from the merge |
| the split itself | **still pending, deliberately**, for the reason in the row above: writer PC from the watch → decide per byte → split. Unmasking on today's evidence is still pressure without information |

Two clauses above are now superseded. "First host build containing it is compiling now" — that build landed and
has been exercised: the tier test and the trap-yield probe both ran on it, establishing that the field-loop tail
is emitted and never yields (`docs/research/42` §24.19, §24.22). And the instrument row named the write-watch
(`8f8bf2a8c642`) alone; rule 4's *range* needs the band, which is the later pin.

### The band's writers, statically — and one inherited claim that is contested

A static operand scan over the authority (`build/bisect/band_static_writers.md`; the load-bearing lines re-verified here against the disassembly) gives the band its first writer evidence:

- **Two concrete stores**, both HP/MP high bytes: `$15E9` (`battle/equip.asm:81 sta $15e9,x`) and `$15ED` (`:74 sta $15ed,x`).
- **Indexed reads, no store**: `$15DB` (`:30 lda $15db,x`, actor number), `$15EB` (`:59`, current status 1), `$15F5` (`:54`), `$15FB` (`:62`, equipment).
- `$15DF` has **zero** references in `external/ff6/src` (re-verified, 0 hits).
- **30 of the 45 bytes have no 16-bit-operand candidate at all**, so they are UNCHECKED and must not be called write-only: the scan cannot see DP-relative, `(dp),y`, slot-indexed-in-Y, or `$7E/$7F`-resident forms.

**The contested claim.** Both doc 45 §6 and the earlier status block above assert the stack cannot be in the band because "the 65816 stack pointer is 8 bits", placing the hardware stack at `$DB:0100-$01FF`. That does not survive the instruction it cites. `field/reset.asm:16-17` is `ldx #$15ff` / `txs`, and the code reaches it through `clc` / `xce` — which clears the emulation flag — with `longi` before it, so the S register is 16-bit and takes the full `$15FF`. The stack then lives at page `$15` in bank `$00`, which means `$15D0-$15FF` *is* the stack page; and `$DB:0100-$01FF` is not an address the stack can occupy at all, since the hardware stack is always bank `$00`. The measurement that `$7E:0100-$01FF` reads 100% zero therefore tests the wrong page and is consistent with either reading. What stands independently of this, because it is source-cited rather than mechanism-cited, is doc 45 §6's other finding: `$15E3` — and the `$15DB` block it sits in — is per-character record 0 at offset `+8`, not residue.

**Why the band run settles it.** If bytes in `$15D0-$15E8` are written by CPU pushes (`PHA/PHX/PHY/PHK`), a watch that hooks the interpreter's store helper will not see them, which is exactly the shape of the 30 UNCHECKED bytes — so "no writer from the scan" is not evidence of "no writer". The band run logs storing PCs, so a byte that provably changes will either yield a guest PC (an explicit store) or none (a push), and that is the discriminator. This is a hypothesis about the instrument, not a conclusion.

## Measured, not estimated (2026-12-06, `build/bisect/mask_absorbed_count.py`)

The waiver's real size, computed offline from dump pairs already captured (each A/B 128 KiB compared, every
differing byte sorted inside or outside the committed mask):

| corpus | pairs | every diff masked | absorbed byte-events | `$0630` | `$15D0–$15FC` | `$F230` |
|---|---|---|---|---|---|---|
| field scroll, stride 1 (`dumps_phase38k`) | 252 | **208 = 82.5%** | 311 | 0 | 59 | **252 (every frame)** |
| all-LLE reference, stride 50 (`dumps_ref17k_s50`) | 340 | **210 = 61.8%** | 325 | 171 | 100 | 54 |
| resumed pair, stride 1 (`menu2_pdumps_onset`) | 2,700 | 0 | 0 | 0 | 0 | 0 |

Two things follow. **The waiver, not agreement, is producing most "clean" results in windows with live state** —
in the first corpus every checkpoint differed and 4 of 5 would print `0 unmasked divergences`. And the third row
is what makes that credible: a control run where nothing differs at all prints 0, so the counter is not noise.
The inversion between rows 1 and 2 (`$F230` moving at 100% of frames there, `$0630` silent; reversed here) is
further evidence these are live bytes rather than uninitialised residue.

These totals are also the **acceptance oracle for the fork MR**: on the same corpora the ledger must print
`compared=45/3/3` and `absorbed=311` / `325` / `0`. If the two disagree, one of them is wrong and the disagreement
is the finding. Full write-up: `docs/research/42` §23.

## Verified (2026-12-06, evening): the two beam-latch ranges audited, and `$000E0` is not of their class

`docs/research/48` and `docs/research/42` §24.8b/§24.10 close the mechanism behind the first split, and with it the
justification for two of the three ranges.

**The writer, cited.** `external/ff6/src/field/reset.asm:153-168` — the tail of the field main loop, once per
frame: latch `$2137`, read the beam (`$213C`/`$213E`), and store the horizontal position in `$7E:0630`, the
vertical in `$7E:0631`, and the maximum vertical since the last zero in `$7E:0632` (zeroed every 256 frames when
the vblank counter `$46` wraps). The frame-resolved writer log puts exactly **one write per frame** on `$0630`
across 10,698 frames from a single PC, plus two one-offs.

**The reader audit, release only.** `$0630` is read NOWHERE in `external/ff6/src`; `$0631` only by the high-water
comparison at `:165`; `$0632` only by that comparison and by `debug.asm:491` (debug builds only). Two independent
methods agree — a source scan over every addressing form, and an instruction-operand scan of the authority JSON.
**Write-only, therefore unable to propagate.**

**`$F230–$F232` is the same three bytes by copy.** The MVN pair moves low RAM `$0520–$0BFF` to `$7E:F120–$F7FF`
(`world/init.asm:1420`, inverse `:1436`), which lands `$0630` at `$F230` by offset; `$00:0630` and `$7E:0630` are
one physical byte through the SNES low-RAM mirror, so this is arithmetic and not analogy. Neither scan finds a
reader: `$F23x` appears in no addressing form, and the operand scan returns zero candidates. Its divergence is a
**frozen echo** of an earlier frame — §5's caveat, now with the reader side closed too.

**What the split actually measures.** The onset delta is `+3` dots (≈12 master cycles) in all five windows that
straddle frame 5,191, later samples `−3`/`−11` (`docs/research/42` §24.7): the AOT field loop finishes a few dots
after the all-LLE reference from that frame on, and the guest's own latch records it. `$0630`'s A−B delta per frame
**is** the per-frame timing-skew metric the gate already prints.

**And the byte that is not of this class.** `$000E0`, target of a later onset in the same family (14,776), has
**339 operand candidates, 179 of them indexed reads**: it heads a table, it is consumed, and its divergence is a
real state difference whose cause is still open. `$000E1` mirrors it. The retired claim (that `$000E0` is a
direct-page alias of `$0000A`) is refuted twice over — disjoint writer PC sets apart from one shared site with 4
events, and zero dump pairs in which both differ.

**The hedge this section needs** after `docs/research/42` §24.13/§24.14: the byte cannot propagate, so it is not a
link in any chain — but the *schedule* difference it records is still a candidate **common** cause of the later,
consumed-state onsets. So "one cause per byte" is one of two readings; the other is one codegen cycle-cost
difference with one fingerprint. The static diff that reading called for has now been run (§24.15) and came back
negative on both branches — the two tiers share one `cpu_region_speed` table and the AOT path does not bypass
pacing. What remains is therefore an untested *runtime* difference in how many transfers the generated tail emits,
and the test for it is specified but blocked: it needs the AOT build, which the host memory floor holds. Until it runs,
neither reading may be stated as established, and the onsets below are all still open.

**The sentence these two ranges earn:** *`$0630–$0632` are the field loop's own once-per-frame PPU-beam samples
and `$F230–$F232` is the block copy of the same three bytes; no release-build code reads either; two builds agree
on them only if they are cycle-identical in the field loop — which Phase 3 neither requires nor claims.*

**The rest of the family, classified the same way** (operand scan over the 109,824-instruction authority, which is
sound but lossy — it sees 16-bit-operand forms only):

| byte | class | evidence |
|---|---|---|
| `$000E0`/`$000E1` | **consumed state** | 339/98 candidates including 179/39 indexed **reads** — a table base |
| `$000A` | **consumed state** | 293 candidates, 16 reads, 289 indexed; plus doc 46's five-instruction store set |
| `$15D0`–`$15E0` | **consumed state**, reached only through non-16-bit forms | zero candidates: no instruction computes these offsets as an operand, yet doc 45 §6 measured them live and half non-zero — so the writer is a DP-relative, `(dp),y` or slot-addressed form the scan cannot model |
| `$0629`/`$062A` | dead stores in the same page (one write each, no reader) — not in the family, noted for completeness | 1 direct write, 0 reads |

Two consequences. **The mask now contains only proven non-propagating observables**: both beam ranges are audited
write-only, and everything the gate can still see diverging (`$000E0`, `$000A`, `$15D0`–`$15E8`) is consumed
state. **And `$15D0`–`$15E8` must be attributed with a PC-level instrument, not a source scan** — precisely what
the interpreter write-watch reports — because no operand-form scan can reach its writer; that is the remaining
unsatisfied item of rule 4, now with a reason.

**One more distinction, measured on the corpus** (`docs/research/42` §24.12): the two masked ranges do not fail the
same way. In the stride-1 window (252 consecutive checkpoints at ≈37,600) `$F230` differs in **all 252 pairs while
holding a single value in each build** (`A_chg = 0`), and `$0630` is equal *and constant* in that same window. So a
`$F230` difference is a **fossil** — a frozen echo of the instant its copy last ran — while a `$0630` difference is
the live sub-frame timing signal itself. Both are waived for the same audited reason (no release reader) and
neither licenses any claim about sub-frame agreement; but only `$0630` has per-frame resolution, and only at
transitions, since a deterministic loop reaches the same beam phase every frame. The `+3` dots measured around
frame 5,191 is therefore a *transient* cost over a bounded stretch: by ≈37,600 the two field loops are back in
cycle lockstep (equal and constant for 252 frames).

## The runtime test this hedge was waiting for: run, and it excludes the tail (2026-12-06, later)

The AOT build was available after all — the throttle that the section above calls blocking had lifted — so the test
was run on both binaries, same movie (`offset 212`, `SNES_COSIM_OFF=1`), window 10000–10030, and it comes back
negative at the site the hedge named:

- `SNESRECOMP_CYC_WATCH=C0014C-C00170` fires on **both** sides, and the field-loop tail's own per-frame charge is
  **identical**: 12 records summing 280 master clocks and 13 summing 300, alternating, with the same PCs and the
  same per-record `master_delta` values. The "untested runtime difference in how many transfers the generated tail
  emits" is therefore tested and **absent** — no charge disagreement lives in the tail.
- What differs is a *clock* difference sampled at the same instruction (frame 10000, first tail record:
  3573737840 reference against 3573737828 AOT) — and the follow-up series shows that sample is **not** a
  constant: over 20 frames (B−A) at that landmark swings −58…+58 with mean ≈ 0 and both signs. So there is no
  constant per-frame surplus here, the per-frame total stays the wrong metric (frames align at the checkpoints
  by construction), and the clock at a guest PC is not a stable quantity.

Two statements in this record now need care.

1. **The direction of the +3 dots cannot be settled from a clock, and this record is where it was asserted.**
   "The AOT field loop finishes a few dots *after* the all-LLE reference" came from the dot delta alone, and the
   attempt to corroborate it from one frame's clock difference assumed that difference had a direction — over 20
   frames it does not. The stable quantity is the *stored latch byte* itself: +3 H-counter units in 5 of 5
   windows at 5,191, and exactly equal for 252 consecutive frames at ≈37,600. Its direction is settled by a scan
   of the dump pair rather than by a clock: A is the AOT side in this driver family
   (`build/bisect/w0_bracket.sh:43` copies the AOT binary to `build/snapprobe/a`;
   `build/bisect/menu2_PROGRESS.md:129` anchors `aot60`→`port/build`) and A−B = +3 at frame 5,191.4 in a run
   *independent* of the one §24.10 used, so the AOT latch is later and the onset reproduces. The clock cannot
   corroborate that sign - it has no direction. One scale check belongs here: H wraps every scanline while `$0631`
   counts scanlines, and across the stride-50/200 corpora `$0630` differs by up to ~250 H units while `$0631`
   differs by at most 1, which places the real difference under one scanline (tens to low hundreds of masters).
   And no dot→master
   conversion should be quoted while the ratio is unmeasured: the jitter figures imply a different
   masters-per-dot ratio than the 4 assumed here, and the H counter is gated besides. Quote the H-counter delta
   at the frames where it is non-zero.
2. **The hedge's reading A survives, but not at this location.** "One codegen cycle-cost difference with one
   fingerprint" remains open — the measurement places it **upstream of the latch**, in the frame's earlier work,
   not in the tail. The next steps are a frame bisect by guest landmark and, first, deciding whether `[cyc]` is
   tier-agnostic at all: this block may be bridged on both sides, which identical per-record values would explain
   trivially, and a `0xC0014Cu`-shaped dispatch label proves only that a PC is a dispatch *entry*. Until that is
   settled, `[pace]` is the only instrument proven to see emitted code.

Nothing here changes the mask split: `$0630–$0632` and `$F230–$F232` remain audited write-only observables with no
release reader, and `$15D0–$15E8` remains rule 4's unsatisfied item, with the interpreter write-watch as its
instrument.
