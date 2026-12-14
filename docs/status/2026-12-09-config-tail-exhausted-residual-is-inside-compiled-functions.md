# The config tail is exhausted for the hot owners: the residual is inside compiled functions

Measured 2026-12-09 by joining the hot-owner ranking to the current program's manifest state
(the config-tail owner-shares and why_lle evidence). This is the P0 verdict, and it
redirects the plan.

## The finding

Of the fourteen hot owners, **five already have a committed `[[func]]` entry *and* a compiled body**, and
they are `aot_eligible` with no recorded blocking reasons — yet they still carry roughly **35 %** of the
playthrough capture's interpreted instructions:

| routine | address | playthrough share | committed entry | manifest node | state |
|---|---|---|---|---|---|
| WaitVblank | `0xC00564` | 10.41 % | yes | `C00564:M1X0` | aot_eligible, body present |
| MenuNMI | `0xC31387` | 15.94 % | yes | `C31387:M1X0` | aot_eligible |
| MenuLoop | `0xC301BA` | 5.74 % | yes | `C301BA:M1X0` | aot_eligible |
| CheckEntrances | `0xC018A3` | 4.30 % | yes | `C018A3:M1X0` | aot_eligible |
| WaitVblank (2nd) | `0xC11A24` | 3.35 % | yes | `C11A24:M1X0`, `M1X1` | both aot_eligible |

A new config row cannot promote code that is already compiled and already eligible. So for these five the
interpreted share is **not** a missing root — it is resume-at-interior, caller-side ABI, or a frame-state
fact inside an otherwise compiled routine. **The config tail is not the lever for the hot targets.**

This reconciles with what was already recorded: the dominant residual class is mid-extent (inside compiled
functions), with the top sites being deliberate idle-poll replay and the `$7E`/`$7F` WRAM resume refusal.
The three big buckets that remain are therefore (i) hand-porting hot compiled routines, (ii) the pace/idle
class, and (iii) whatever else makes a compiled body still interpret.

## The other seven carry no node at all

`DoneScroll 0xC00204`, `FieldIRQ 0xC00262`, `FieldNMI 0xC00182`, `BattleLoop 0xC20019`,
`UpdateSpriteAnim 0xEE468E`, `InitSound 0xC50034`, `WorldNMI 0xEEA728` have **no manifest node**. A `[[func]]`
row can only seed analysis from an entry, and its `entry_m`/`entry_x` must be *proven* — widths come from
`tools/infer_entry_widths.py` over roots whose ca65 instruction lengths agree across all paths. The
derivation was not completed, so no row was emitted: a guessed width is exactly what the standing rule
forbids.

`NoMapLoad 0xC000AA` is the awkward case: it *has* a node but is `lle_only` with three blocking reasons
(`truncated_call_continuation`, `unproven_call_at_C0009E_to_C00397_m1x0`, `unproven_callee_exit`), two of
which are unproven callee exit widths. An `entry_mx` row does not prove exit widths, so the row would be
**inert** — it would look like progress and change nothing.

## The tool says the same thing

`tools/callgap_from_capture.py:283-304` emits **zero directive lines** and documents itself with "the honest
result is an empty candidate file". The repo's own pre-screen tool cannot, today, verify the frame facts
that would make such rows safe. That is the strongest single piece of evidence against padding a batch.

## Consequences for the plan

- **P0 is done, by exhaustion rather than by completion.** The cheap rows that would have helped have all
  been added in earlier iterations; what remains hot is either already compiled or unprovable from here.
- **P3 (`hle_func` / hand-port) is the main road**, exactly as the plan's thesis said, and its first target
  is now doubly justified: `WaitVblank` is *both* the largest single line item in the capture it comes from
  (~13.8 % across its two instances) *and* already compiled, so replacing it with hand-written C is the only
  lever that moves it.
  - **Denominator warning for the table above**: the 10.41 % / 3.35 % figures are an
    **interpreted-instruction** share of **one capture's interpreter total** (build `cov-playthrough2`,
    program `5dede0b5…`, exe `cabec55f…` — *not* the current program), computed per-cpu. They are **not**
    cycles and **not** the 885k denominator behind the 1.5657 % headline, so the two sets of shares have
    different numerators and denominators and must not be subtracted from each other.
- **The seven nodeless owners are a derivation task, not a config task**: run `infer_entry_widths.py`
  against a scratch symbols table seeded with candidate entries and keep only the rows whose width is
  proven. Rows without one are dropped, never guessed.
- **A new question enters the plan**: what makes an `aot_eligible` compiled routine still interpret? That
  is where ~35 % of the playthrough residual lives, and it is the same question the arrival-kind census is
  already answering from the other direction.

Build identity for the shares: playthrough capture program digest
`5dede0b5e6ee506fb2fad50a1074cca3ddc3a5ec049bc352762498465642f102`, 117,765,309 interpreted instructions;
corpus capture digest `96660eaa8912…`, 357,778,663. **Both are capture totals, not the 885k denominator
(172,764,962)** — shares are shares of a capture and comparable only within an axis. ROM sha256
`10eccc5d2fab…`. No executable sha256 is quoted because no build or measurement was performed for this
analysis.
