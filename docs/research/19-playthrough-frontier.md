## 10. Reconciliation addendum (2026-12-05, post-handoff)

Three things were asked for before any of §1–§8 is quoted into the README.
Two were the reviewer's to fix and are theirs; the third is pinned here, and I found one
error in my own text along the way.

### 10.1 The two corpus splits are two different manifests — both now measured

The 20-point gap in §4 is entirely the manifest, not the rule. Same
containment rule, same captures, two artifacts:

| manifest | corpus mid | corpus unc | corpus lle | corpus entry |
|---|---:|---:|---:|---:|
| `build/cov/program_manifest.json` (13,140 nodes, 2026-12-02) | **48.17 %** | 36.36 % | 14.67 % | 0.80 % |
| `build/port-ctrl/src/gen/program_manifest.json` (13,820 nodes, 2026-12-05) | **68.49 %** | 20.75 % | 9.88 % | 0.88 % |

His `48.8 / 32.0 / 19.2 / 0.6` in `docs/research/23` §4 is the **12-02
manifest** — closer to my 48.17/36.36 than to my 68.49, and the gap
between our two numbers is the six-week-old manifest, not a containment
difference. The containment rule I used is stated in the header of
`tools/playthrough_cause_split.py`: first extent (sorted by `min_pc24`)
whose `[min,max]` contains the site; an `aot_eligible` node whose *entry*
is the site goes to `at entry` (never `mid-extent`), and `lle_only` wins
over entry when the covering node is a `lle_only` node.

Which column the playthrough is comparable to: **the 13,820-node one**,
because that is the manifest the `pt3` binary was built from and the
capture-generating tree is `build/port-ctrl`. Comparing `pt3`'s 95.13 %
against a 48.17 % corpus figure is comparing across generations. Against
the same-manifest corpus (68.49 %), the playthrough's mid-extent share
rises from 68.5 % to 95.1 %, and the *uncovered* share collapses from
20.75 % to 2.41 % — which is the real story, and it survives on either
manifest: `pt3` on the 12-02 manifest gives 89.61 % mid / 3.33 % unc,
and `pt3` on the 12-05 one gives 95.13 / 2.41. **The direction is
manifest-independent; the magnitude is not.**

### 10.2 The `(49.5 %)` label in §6 was my error — corrected below

My own text says 6,001,230 / 117,765,309 = 5.1 %, not 49.5 %. There is
no denominator that makes that row a 49.5 %: it is a misstatement on my
part, not an unlabeled one. **The correct numbers:**

- `$C0:0568` alone = **5.10 %** of the playthrough's interpreted instructions.
- The poll pair `$C0:0566`+`$C0:0568` together = **10.05 %** (11,839,773).
- On the corpus the same pair is **7.79 %** (23,879,176 / 306,702,480).

The 49.5 % I wrote was almost certainly the **ratio of the pair's
playthrough cost to its corpus cost** (11.84 M / 23.88 M = 49.6 %), which
is a *comparison* figure, not a share of the game. It is now labeled as
such in §6 where it belongs, and the per-row percentages are shares of
the run's own total.

### 10.3 `$C5:00A3/A6` is the cleanest single illustration in the document

**201,505 instructions in the whole 885,173-frame game** (0.17 % of its
interpreted work), and **201,505 is the exact per-save mean of the
corpus** (11,082,775 / 55 = 201,505, to the instruction). The corpus
didn't over-estimate the poll by replaying it harder — it replayed it
*once per save*, so its 3.61 % headline is the whole game's cost times 55
divided by the game's smaller total. A poll that read like a 5.5 M
instruction lever per save is, over the whole game, a rounding error.
That is the corpus's failure mode in one line and belongs in §6.

### 10.4 `$C3:138x–13Cx`: bounds, per-PC, and the bucket

The bounded range is **`$C3:1380–$C3:13CF`** (41 PCs, 18,770,907 ins,
**15.94 %** of the playthrough), which agrees with the reviewer's own re-
measurement exactly. My "17.5 % / 41 PCs / 18,770,907" line in §6 carried
the right site count and cost but the wrong percentage — that percentage
was a ratio against a mid-extent subtotal, not the game total. My 17.5 %
claim is retracted; **15.94 % against the game total is the number**.
Per-PC: 36 PCs at 519,946 ins each, 6 PCs at 519,931, and 5 PCs at 61 or
26,379 — i.e. one 41-PC routine with a uniform per-instruction cost,
which is why it is one thing, not a family.

**Bucket: `mid-extent` of an `aot_eligible` node — it is NOT `lle_only`.**
The covering node is `C30003:M1X0` (`aot_eligible`, extent
`$C3:0003–$C3:A53C`, entry `$C3:0003`). The same 41 PCs are inside
`C3000F:M1X1` too, which *is* `lle_only` (reason
`truncated_call_continuation`, `unproven_call_at_C31506_to_C319D1_m1x1`),
which is why the extent-scan order matters and why the first answer is
mid-extent. So: **we have C for it and do not use it — an emission/resume
problem, not an analysis problem.** Two caveats the reviewer owns scheduling on:
(i) the extent is 41 KB long — one giant node, entry `$C3:0003`, which
means the resume is at `0xC313xx` inside an AOT'd function whose *entry*
is reached from somewhere else, and there may be a caller-side reason
`$C3:000F` in `M1X1` is pinned `lle_only`; and (ii) `docs/research/20` §4
already recorded `~90,737` ins each for `$C3:13BB-13C6` at *corpus*
scale, which is the same 20.3× ratio this routine shows corpus-vs-game.
The symbol test for this whole range returns nothing (see 10.5): the
`$C3:13xx` block is not named and not emitted as a routine, so its
emitted form is just the `bank_02_…` block of the giant node.

### 10.5 Named symbols in the whole `$C3:0000–$C3:2000` window

The host binary has **no named routine** in that window at all — `nm`
returns exactly two symbols there, both `bank_02_*` (part of a bank-02
mirror), so the `$C3:13xx` block is unnamed and the block's C lives in
the enclosing `C30003` node. If the project wants a name for it, the
disassembly naming pass in `docs/research/20` should adopt `$C3:138x–13Cx`
as the first candidate; it is 16 % of the game and anonymous.
