# The continuation decision, and the poll family is not the mid-extent class

Status: finding, 2026-12-09. Deliverable: `build/midextent/FINDING.md` (git-ignored), with
`build/midextent/bucket_tightest.py` reproducing the bucket split. Read-only throughout: no build, no regen,
no emulator.

## Where the continuation decision actually lives

- **Analyzer**: `external/snesrecomp/recompiler-rs/src/bin/analyze.rs:636-655`
  (`has_truncated_call_continuation`: `JSR|JSL && !terminal_jsr && !tail_dispatch && successors.is_empty()`),
  set as reason `truncated_call_continuation` at `:870-871`, driving disposition `lle_only` at `:877`.
- **Emitter**: `_goto_or_return` at `emit_function.py:1456-1584` — compiled `goto` at `:1457-1458`, the
  `_lle_tail_stmt` hand-back at `:1504-1505`/`:1548-1552` (def `:1016-1024`); width guard from `width_next`
  (`:1044-1052`, applied `:1734-1737`/`:2260-2261`, 4,937 emitted: 4,670 post-call, 267 `PLP`); truncated-block
  tier-down at `:2291-2311`.
- **Runtime gates**: `interp_bridge.c:3506-3556` (resume, gate `:3515`), call bounce `:3792-3822`, deadline
  predicate `:1714-1723`.

## The wait's own resume is armed and then refused

For `$C0:0566/0568`: the manifest node `C00564:M1X0` is `aot_eligible` with `reasons:[]`; the generated body
**arms its own resume switch** (`bankc0_part00_v2.c:11033-11038`) and the resume table **has rows**
(`dispatch_v2.c:10647-10651`) — and the bridge gate (`interp_bridge.c:3515` plus `bridge_in_idle_poll_lap`
`:281-288`, with `$C00566` declaring the range `$0564-0568` and `$C11A26` declaring `$1A22-1A2A`) refuses it.
`$C1:1A26/1A28` share the shape. `$C3:03B5` (`sub_C303A3_M0X0`, JSR + width guard at
`bankc3_part00_v2.c:13042-13065`, resume switch at `:12985`) has its rows run interpreted via **lost resume
records** (`interp_bridge.c:1476` `pc=0`, consumed at `:3520`).

**Open reconciliation, flagged rather than resolved**: an earlier analyzer-side note held that the `$C0` wait's
direct callers are `lle_only` with **empty** dispatch entries so no compiled-frame resume record exists at all.
This read finds the wait's **own** resume switch armed with rows. Both may be true because they concern
different objects — the wait's own switch versus the *caller's* stack frame — but that reconciliation is
[INFERENCE]-grade here and must be settled by the cheap instrument below, not by argument.

## The scaling claim is refuted

Zero inbound jump/JSR reaches any poll PC; the manifest demands are call-only; the capture structurally cannot
record branch arrivals; the cost scales with wait duration. The poll family is **10.92 % of the playthrough**
against the mid-extent class's **95.31 %**, and the `0568 > 0566` asymmetry is exactly the declared-lap note at
`game_rtl.c:204-210`. So the mid-extent residual is **not** explained by the declared poll laps — the poll
family is a smaller, separate line item. Compare the two figures only within their own denominators.

## Ranked fix options, each with its falsifier

| # | option | falsifier / instrument |
|---|---|---|
| 1b | **record identity** — `SNESRECOMP_AOT_RESUME_LOG=1`, count pushes vs takes | **cheap and decisive**: a push with no take means the gate refuses; no push means no record. This settles the reconciliation above. |
| 1a | gate fix (allow the resume the body armed) | byte-identical frames; `of` unchanged |
| 2 | poll D-declaration (`$C00564`/`$C11A24`) | requires the 8-slot cap to move; fork edit |
| 3 | width guards | bounded by the width-evidence rule |
| 4 | bucket decomposition | analysis only |
| 5 | compiled/HLE wait | falsified unless co-sim byte-identical **and** `of` pinned |

Brief options (i)/(ii) are ruled out by `reasons:[]`. `unproven` items are listed in the finding's §6.

## Resolved by instrument: pushes happen, takes do not (FINDING §7)

Measured on the pinned `port/build` exe `e2c76c03…` (8,000-frame boot, erokky movie +212, zero SRAM, `nice 19`,
dummy video/audio; counters reproduce without `FF3_INTERP_STATS`; logs at `build/midextent/1blog/runA.stderr`,
`runB.stderr`). Identity is carried by the executable sha, per this project's rule; the run used the live
`port/build` and no private snapshot was made, so the sha is the binding identity rather than a frozen copy.

| quantity | count |
|---|---:|
| resume pushes | 9,877 |
| pushes on poll-PC frames (`$C0056x`) | 6,906 (70 %) |
| pushes with `pc=$000000` (outer-frame class) | 298 |
| **takes on poll-PC frames** | **0** |
| takes total (`fn=found` 528 + 1 miss) | 529 |
| takes at `rec.pc=$000000` | 300 |

**The reconciliation resolves to a third shape, not either of the two proposed.** Pushes *do* happen — 6,906 of
them on poll frames — but the poll frames die by ring pressure or by the gate short-circuit
(`interp_bridge.c:3515` evaluates **before** consulting the record), so **no wait resume is ever attempted** and
the take-side log names zero poll PCs. That also corrects this finding's own §0 mechanism-2: the `pc=0` outer
records are the mechanism for the **non-poll** hot loops (298 zero-PC pushes), not for the polls. `unproven`:
per-PC attribution of those 298 zero-PC records.

**Consequence for option 1a — it is not a new lever.** If the gate short-circuits before consulting the record,
then a "gate fix" means letting a resume through the gate that currently refuses it — i.e. **it is the veto
decision**, the correctness-critical one the verdict already closed on the strength of the source comment
(frame 10,669, beam-sync divergence). So option 1a collapses into that question rather than standing beside it,
and the bridge/host side remains without a lever on this class. That is a *confirmation* of the verdict arrived
at by measurement rather than by argument.

## Next

Nothing here needs dispatching. Option 1b is done; 1a is subsumed by the verdict's veto closure; options 2–5
stand ranked in the finding and I will pull from them only if conditions change.

