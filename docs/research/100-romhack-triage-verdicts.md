# Doc 100 - Three romhack residuals triaged: all guest-side

Date 2026-12-13. Reports on <build-host>: `romhack-exp/handoff-width/RESULT-southfigaro.md` (15,632 B),
`romhack-exp/RESULT-pheonix.md` (52 lines, written by me from `PheonixCaveTriage-2`'s verified report),
`romhack-exp/RESULT-vector.md` (19,321 B). Every number below was re-read from the host before citing.

Common shape: the romhack's failures are **guest-side**, not recompiler defects. In all three the width /
carry / frame census counters read zero disagreement on the faulting leg, so the recompiler mechanisms
under suspicion (carry pairing, frame-half handoff, width repair) are excluded **by measurement on the
very leg that fails** - not by argument.

## Pheonix Cave (`$C1:6159`, 496,334 rounds) - GUEST-SIDE

A 16-bit shift + ROR byte-serializer at `$C1:6147-$C1:617E`; the counter word `$0018` is this save's own
data. The loop exits (rc=0). `interp-stats ... 15.0391% interpreted`; `width_handoff ... mismatch=0
applied=0 would_apply=0`; the only recomp-side artefact is the harness step-budget print
`[interp_cap] entry=$00FF10 last=$C1615A op=$66 m=0`. No other save reaches this routine. (From clean
`exe-w6`, recorded source `9818bd3b7957c5f1`.)

## South Figaro (`$C2:A40E`) - GUEST-SIDE

The `$00` at `$C2:A40E` is one of a 7-byte-stride run of zero data separators (`$A3F6, $A3FE, $A407,
$A40E`, all `$00`) - doc 85's/<doc>'s data table. The guest reached it through its **own `JSR $C229B1`
-> `$C2A40C`**, i.e. it called a subroutine into the middle of a table and then faulted on the next fetched
byte; there is no code at `$C2A40C` to return to. All census counters on the faulting leg read zero
disagreement (`mismatch=0 desync=0 unwind_gap=0 unwind_applied=0 stranded=0 stale=0 nested=0 applied=0
would_apply=0`), and the one `unwind=`-tagged frame event is `unwind=off`. No recompiler mechanism
implicated. The subsequent storm is after the fault and has no bearing on it.

## Vector (`$C1:7A07`) - GUEST-SIDE, save-specific

The walk at `$C1:7A07` is called and returns 1:1 every time (call=return=99,969). It is the container at
`$C1:7B80` that re-calls it forever: the container's real exit (`$7BAD-$7BB1`) is **gated by `LDA $05` /
`AND #$08`** at `$7B85`/`$7BA9`, and bit 3 of `$05` is always clear in this save, so the gate never opens.
Verdict rests on ROM bytes + a WRAM dump + the r9 log lines - no instrumented binary was needed.

## One correction to the failure set

`RESULT-vector` also reports that a stuck-loop shape - not just the single `$C2:A40E` BRK the ticket named -
**appears in 19 of 44 legs**, so the corpus has multiple independent stuck-loop failures. This is consistent
with what I measured directly in `out/r9-full/summary.tsv` (doc 99: 10 clean pass, 17 `rc=4`, 1 timeout,
26 never terminated, of 54 entries). The ticket's "1 of 55 / 11 passing" framing is wrong on both counts.

## Correction, 2026-12-13 — "never terminated" mostly means "never run", not "hangs"

The counts above are correct and stand. What needs correcting is the *reading* of the final
bucket. Measured by the parent directly on <build-host> on 2026-12-13, from `out/r9-full/summary.tsv`
and the directory tree:

- `r9-full/summary.tsv` holds **55 rows**: 28 with a real result, 27 reading verbatim
  `MISSING -1 0 0` (`frames = -1`).
- Of those 27, **26 have no run directory at all** — including `ff3_save03-s1`, whose sibling
  `ff3_save03-s2` does have 31 files. Exactly one, `ff6save09Perfect_Zozo-s1`, has a directory
  and a storm (18 files, 124 frames logged, `brk=8 cap=96`).

A row reading `MISSING -1 0 0` with no directory means the **runner never produced a run**, not
that an emulator hung. Of the final 8 never-terminated entries, 7 are of that kind; **only Zozo
was actually observed storming**. So keep quoting the count (8 never-terminated), but do not
describe it as eight saves that hang the emulator — most were never started. Closing that gap is
a corpus-coverage task, not a recompiler fix, and any pass/fail *rate* should not be quoted until
the coverage gap is closed.

Evidence: `<tree>/romhack-exp/nonterm/<doc>.md` (subagent, claim re-verified), with the
parent's own re-measurement 2026-12-13 (`awk -F'\t'` over `summary.tsv` plus a per-save `find`).

## What remains open

The one residual with **no cause yet** is the vanilla DomaCastle divergence (doc 98 / <doc>): LLE reaches
`$C2:6A95` 17x at m=1 with no storm, AOT arrives at m=0, and the carry A/B is behaviour-neutral - so the
divergence is upstream of the interrupt-frame push. That is the next real target.
