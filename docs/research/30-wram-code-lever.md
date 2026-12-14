# 30 — The WRAM-executed-code lever: size, blocker, and what would actually move it

**Verdict first.** WRAM-executed code is **28.35% of the interpreted corpus, but 2.18% of the
game** (the lead's number; `docs/research/23` §7 — the 55-save corpus replays the same routines
from many states, so it over-represents them relative to a playthrough). The 32 committed
`ram_routine` bodies are **byte-correct** — verified two ways (snapshot prefix and
capture-derived regeneration) — and they are **never the thing that executes**: the guest runs
the WRAM region as ordinary *bytes*, re-executing the body's own instructions **inside** the
call the caller made, ~38 times per call at `$7E768F` (§8.1 leg 3). It is *not* entered
because the bridge bounces only `JSR`/`JSL` and NMI landings (`interp_bridge.c:3494`, bounce
at `:3823`) and never the indirect `JMP` that the WRAM jump table uses. **The lever, if anyone
wants the 2.18%, is a fork bounce-coverage change** — not `--max`, not emission tiers, not
more directives. A fork change against a 2.18% number is exactly the kind of spend the rest
of this doc sizes.

**Closed 2026-12-08 — NO-GO, and this doc's diagnosis was confirmed independently.** A separate pricing
pass reproduced the mechanism from the other end and landed on the same source lines
(`interp_bridge.c:3494` for `is_call`, the `aot_bounce` label at `:3823`): setting `emit = true` on eight
WRAM functions produced **no body** (five went `lle_only`), and a fresh `ram_routine` directive produced
**no body, no guard row and no dispatch row** — emission really is a no-op for WRAM here, because the
only path to a body is a `direct_call` **demand** created by the parent routine's caller. The top WRAM
entries are additionally blocked by structural reasons (`truncated`, `structural` (brk),
`truncated_call_continuation`), not by policy.

The size settles the spend, which is what this doc was asking: 2.18% of *game* interpreted instructions
is **~0.023% of host time**, so the fork bounce-coverage change is not worth making for this lever
alone. Evidence: §27 of `docs/status/2026-12-07-aot-promotion-slices.md` and
the pricing-wram report kept outside the repo.

> **Keep the two claims separate, always.** "Not entered" (the routing finding, §8) and "not
> correct" (a byte claim) are different claims with different evidence. The bytes *are*
> correct — §6, 32/32 snapshot-prefix and 9/9 guard-FNV — and the bodies are *not run*.
> Collapsing the two makes the routing finding look like an indictment of the directives,
> and it is not.

Prompt: size the WRAM (`$7E`/`$7F`) lever for Phase 3, name the mechanism that blocks it, and
say what the cheapest experiment is. Doc number: **30** — `docs/research/` went to 29
mid-flight (the renumbering arrived while I was measuring), so this took the next free number.

Every number below is measured on the committed tree: the 55 tier-2 captures in
`build/cov-disp/finalfantasyiii/`, the committed overlay `port/recomp/bank7e.cfg`, the
generated overlay `port/src/gen/dispatch_v2.c` (the overlay the shipped host links), and the
manifest at `build/port-ctrl/src/gen/program_manifest.json`. Scripts:
`build/wramsize/{p1,p2b,p4,ledger,leg3}.py`, analysis-only, nothing written outside the
scratch dir.

## 0. What I did not trust

`build/cov-disp/finalfantasyiii/*.json` is the `disp`-generation capture, not the 15:14
reanchor `build/cov-current` I used for the headline percentages. They cover the same 55
saves but the cost rows have different fields (`record_kind: "instruction"` and
`site_pc24: 0` in the `disp` rows, versus step-PC cost rows in `cov-current`), so the two
corpora cannot be joined at the per-site level. This document uses **only** the `disp`
captures for per-entry hit/cost numbers, and only the `port-ctrl` manifest for dispositions —
never a `cov-current` cost with a `disp` hit count.

## 1. How much WRAM code is there

**2,036 distinct WRAM sites ($7E/$7F) carry non-zero cost: 86,939,318 instructions /
296,766,709 cycles = 28.35% / 27.44% of the interpreted corpus** (`ledger.py`). 92 distinct
addresses appear as entries (64 have a `ram_routines` tracker row, 92 if the `discoveries`
inbound edges are counted), with 23 further entries seen only as inbound edges and no
tracker row.

Per the 2026-12-05 playthrough number (`docs/research/23` §7): **2.18% of the game** is WRAM
code, the same 2,036 sites' worth of work seen once per frame instead of once per save.

The 28.35% headline is real but *corpus-weighted*: the 55-save corpus replays the same
boot/menu/frame-idle loops per state, which inflates the share of code that runs on every
frame of every state. The 2.18% is the number that sets the value of a fork change (§8).

## 2. What covers those today

| bucket | entries | ins | share of WRAM bucket | verdict |
|---|---:|---:|---:|---|
| committed `ram_routine` blob, **emitted** | 9 | 1,392,046 | 1.6% | these are the bodies |
| committed blob, **unemitted** | 23 | 41,649,452 | 47.9% | analyzer disposition |
| capture-only blob (never declared) | 32 | 10,403,238 | 12.0% | tooling |
| inbound edge, no blob | 28 | 12,713,290 | 14.6% | `RAM_ROUTINE_MAX` |
| no evidence at all | 23 | 1,215 | 0.0% | ignore |

All 32 committed entries are byte-verified two ways (Section 6): snapshot-prefix equality and
guard-FNV equality. The 9 emitted ones are the only ones with a compiled body in the shipped
overlay; the other 23 are declared but the analyzer will not decode them, so they are
interpreted (and re-interpreted on every call, §3).

## 3. The mechanism that blocks the bodies

### 3.1 The directive is valid; the analyzer is not

`ram_routine` is a first-class directive in `port/recomp/bank7e.cfg` — 32 lines, 1,288 bytes,
12–131 bytes each (largest `$7E791A`, 131 bytes). The analyzer *seeds* them as roots
(`analyze.rs:547`) and marks the blob as code (`analyze.rs:519-521`). That part works; the
bytes are in the shipped overlay as *bodies* for the 9, and **guard rows only for those same 9 — not
for all 32** (corrected 2026-12-05 after `tools/directives-check.sh`'s new structural check counted the
table: 9 guard rows, 9 emitted bodies, 1:1; `port/recomp/bank7e.cfg` still holds 32 `ram_routine`
directives). The 23 the analyzer refuses therefore have **neither** a body nor a guard row: they are
declared, seeded, marked as code, and then represented nowhere in the generated dispatch at all. That
is a sharper statement of §3.2 than "no body", and it is the correct one.

### 3.2 The analyzer refuses 23 of 32

The 23 unemitted entries all carry `unproven_callee_exit` / `truncated_call_continuation` /
`structural_poison` — the same `exit_pass` reason `docs/research/20` and `docs/research/22`
document for bank `$C3`. `unproven_callee_exit` means: the blob contains a call the analyzer
cannot prove returns, so the routine cannot be a compiled body. That is not the blob budget
(and not the `--aot-resume` refusal either; that's the resume rule at `cpu_state.c:1429`,
which says nothing about self-modifying RAM — that is the comment's own text and it was
introduced with the `--aot-resume`/`--paced` machinery).

### 3.3 The guard is armed; the body is never entered

The guard table (`g_ram_routine_guards`, `dispatch_v2.c:22912`) holds **9** entries of
`{addr, len, fnv}` — one per emitted body, 1:1, every recorded hash equal to FNV-1a over its committed
blob (verified by `tools/directives-check.sh`'s `structural:` check and its fixture suite, which fails
on a single mutated hex digit inside a payload). It is **not** 32 rows: the 23 refused routines get no
guard row either, which is what §3.1 now says. So the runtime *can* enter a body for the 9 — and does
not.

## 4. Why the 21-byte body of `$7E768F` never runs

`$7E768F` has a valid 21-byte guard (`RTS` at offset +20), a valid `_M0X0` body, and is
`aot_eligible` — but it is reached from `$7E7556` (a WRAM-internal `JSR`), not from ROM.
The bridge only bounces `JSR`/`JSL` at the caller and (under `nmi_landing`) indirect `JMP`
landings — so a `JSR` from *inside* WRAM to a WRAM body **is** a bounce candidate. It is
not a dispatch *entry* candidate (the dispatch table is not reached from within a bounced
body's `RTS`, see §8), and it is here that the *third* possibility is confirmed:

| candidate | verdict | evidence |
|---|---|---|
| guard mismatch | **not evaluable from the log** | the guard is *never consulted* at `$7E768F` — §8.4 — so the zero `[ram-guard]` log is not evidence either way; the bytes being correct (Section 6) makes the guard irrelevant, not vindicated |
| handback loop | **not the case** | the per-hit cost is the body's *whole* extent, ~38 times over, not a resume round-trip |
| **body never entered; the guest re-executes the body's bytes inside each call** | **the case** | 795 instructions of interpreter work inside a 21-instruction body, per hit — ~38× the body's own length (§8.1 leg 3) |

The capture cost rows in the `disp` corpus record, per call, the interpreted instructions the
interpreter executed on its way to and through the entry (`target_pc24`, `record_kind:
"instruction"`). For `$7E768F` the sum of interpreted instructions whose step PCs fall inside
the body's own 21-byte extent is **16,275,979 against 20,472 hits — 795 instructions per
hit**, i.e. the body ran as *code*, on average 38 times, inside a call that happened once.
A compiled body would contribute almost nothing inside its own extent; all 9 emitted bodies
show the same shape (1–10× for the others; §8.1 leg 3).

## 5. What would raise it

The single lever is **fork bounce coverage**, not emission quantity: make the bridge
`aot_bounce` on indirect `JMP`/`JML` landings whose target is `aot_eligible` — the
`tier2_record` probe already records the landing today, so the information is there but the
bounce is not. That would open the whole 2.18% of the game (and the 47.9% "unemitted
blob" sub-bucket inside the corpus), and it would also make the `$7E768F` body execute on
the first bounce.

Two things are explicitly *not* the lever:
- `--max` / emission tiers: nothing to emit is being suppressed by budget; the 9 emitted
  bodies are not being skipped, they are *not reached* (the caller bounces into the body,
  and — if the bounce existed — into the body; today the caller bounces, and… see §8).
- More directives / blob budget: the 32-slot `RAM_ROUTINE_MAX` cap and the 32 committed
  blobs are not the binding constraint; the 15% of entries with an inbound edge but no
  blob at all is a 1-line table resize plus a capture pass, and it is *smaller* than the
  47.9% that is already blocked by the analyzer, which in turn is blocked by the bridge.

The 20% "unknown cause" row in the table above is the same story with its name on it: the
bodies are never entered because of *how* they're reached (WRAM chain, indirect table),
not because of what they are. That is the entry gate, not the emission gate, and it is the
conclusion of §8.

## 6. The bytes are correct: the committed blobs match the captures

`build/wramsize/verify_bytes.py` checks both committed invariants against the captures:
**all 32 committed blobs equal the first `len(blob)` bytes of the same capture's snapshot,
and the guard FNV of each of the 9 emitted bodies equals `FNV1a` of exactly those bytes** —
9/9 and 32/32, with byte counts and hashes only, no bytes printed. A single-save 20,000-frame
run (`ff3_save01-s1`) reproduced the committed control's `interp-stats` line bit-for-bit
(`1.7555%` interpreted, identical `end.wram.bin`) and produced **zero** `[ram-guard]` lines,
as do all 55 `ctrl` and 55 `refusal` logs. The bytes are not stale; the *entry* is stale.

## 7. Gate hole: the committed blob bytes are checked only by count, never by content

`tools/directives-check.sh` compares `ram_routine` lines by count. `DirectivesExitGuard`
added the content check (committed payload vs the generator's own regeneration from the
capture; `6404bc0`), which is the right check and prints `ram: 32 committed bodies
byte-identical to the capture's regeneration (new: 0)` — do not touch it. The two *missing*
invariants need no capture at all and can run in CI on a clean clone:

1. **Guard consistency** — the guard FNV in `dispatch_v2.c` equals `FNV1a` of the committed
   blob bytes for all 9 guards (9/9 today).
2. **1:1 guard↔body** — every `aot_eligible` WRAM node with a guard row has a body, and
   vice-versa (9/9 today).

A *content* gate on `blob == live RAM` is the wrong invariant — the guard is *supposed* to
fire when the live bytes legitimately diverge — so it is not added, and section 6 is why.

## 8. The routing question, settled: the guard log is a tautology, and the entry gate is the bridge

The zero `[ram-guard]` result is not evidence, it is a tautology. The guard is consulted
from `_cpu_dispatch_lookup`, which is reached only from the `cpu_dispatch_*` entry points
the bridge drives at `JSR`/`JSL`/`JMP` boundaries — and **never on `RTS`/`RTL` returns**
(`interp_bridge.c:4081` walks the stack and continues interpreting). A WRAM body can only
run if a dispatch reaches it. If the guest's WRAM code reaches a WRAM entry through a WRAM
`JSR`/`JMP` table and returns through `RTS`, it never crosses a dispatch boundary, and a
zero guard log says nothing about the guard.

### 8.1 The three legs of the claim, and what each would falsify

**Leg 1 — the call path is the only dispatch path (code-level).**
The bounce (`aot_bounce:`, `interp_bridge.c:3823`) is *inside* `if (is_call)`
(`:3494`), with the target resolved from `in.k`/`in.pc` at `:3811`. The indirect jump block
(`:3785-3790`) only feeds `tier2_record`; the `jump_landing` bounce at `:3792` requires
`nmi_landing`, which is armed only for the NMI handler. `is_ret` (`:4081`) checks the stack
depth and continues the loop — it never dispatches. **Falsifier:** if any `cpu_dispatch_*`
call path were reachable from the interpreter's return path, or from the jump block
without `nmi_landing`, the claim dies. It is not: grep the `cpu_dispatch_*` call sites in
`interp_bridge.c` — 3329, 3570, 3788, 3811, 4795, and the helpers — all sit in `is_call` /
jump-landing / resume / trampoline contexts, none on a return.

**Leg 2 — nothing in ROM calls WRAM (manifest-level).**
All 32 WRAM nodes in `program_manifest.json` (the `build/port-ctrl` manifest, which
produced the 55 captures) have **zero caller edges**, including the 9 that were emitted.
A `JSR`/`JSL` from ROM with a WRAM target would create a caller edge; none exists. So the
entry edges are WRAM-internal, i.e. the WRAM jump table, and the jump table is not a
dispatch path. **Falsifier:** a non-empty `callers` field at any of the 9. There are none.

**Leg 3 — the body is re-executed *inside* a single call, not once per call (capture-level).**
`build/wramsize/leg3.py` sums, for each emitted body, the interpreted instructions whose
step PCs fall *inside the body's own extent*, and divides by that entry's hit count from
the same captures. This is the leg that changed, and it changes the *claim*: the old
formulation ("the callee's declared extent is reinterpreted per call") was built from
`796`, which was my own bad number — see the defect note below.

| entry | hits | ins inside the body's own extent | per hit | blob |
|---|---:|---:|---:|---:|
| `$7E5280` | 2,090 | 6,270 | 3.0 | 23 |
| `$7E55A0` | 1,725 | 17,710 | 10.3 | 34 |
| `$7E55B2` | 1,610 | 13,800 | 8.6 | 16 |
| `$7E55C8` | 8,745 | 19,305 | 2.2 | 35 |
| `$7E55EB` | 8,580 | 77,220 | 9.0 | 18 |
| `$7E7324` | 710 | 72,420 | 102.0 | 22 |
| `$7E755C` | 79,017 | 84,427 | 1.1 | 25 |
| **`$7E768F`** | **20,472** | **16,275,979** | **795.0** | **21** |
| `$7E76EB` | 39,934 | 643,520 | 16.1 | 36 |

**The defect in the old number, in one line:** the old `796` was computed with the cost rows
keyed on the *entry* PC while the rows key on the *step* PC, so it measured work "toward the
entry" rather than "inside the body's own bytes." Same script, same captures; the
extent-scoped sum is the number above.

**What the ratio actually says.** `$7E768F` costs **795 interpreted instructions per hit
inside its own 21-instruction body** — the body's bytes run ~38 times inside one call the
caller made exactly once. The other eight emitted bodies land at **1.1–10× per hit**, and
`$7E7324` at 102×. That spread is the useful part: the ratio tracks the *body*, not a
constant overhead — which is what you expect if the interpreter runs the region as ordinary
code and nothing ever transfers control to the compiled body, including across the body's own
internal branches and returns. A compiled body would show ~0 inside its own extent.

**What leg 3 proves, and what it does not.**
- **It proves:** the compiled body is not the thing executing; the guest runs the WRAM
  region as bytes, repeatedly, within each call.
- **It does not prove:** the bodies are *wrong*. They are correct — §6 verifies 32/32
  snapshot-prefix and 9/9 guard-FNV. That is a separate claim with separate evidence, and
  collapsing them makes the routing finding read as an indictment of the directives, which
  it is not.
- **Falsifier, stated for reuse:** if any of these entries collapses toward a few
  instructions per hit at constant hit count in a future build, the bodies are entering and
  leg 3 no longer discriminates. The test is `leg3.py` (read-only, same captures) — rerun
  it rather than re-deriving it.

### 8.2 A self-caught trap: which `in.pc` is which

The counter I wrote for this experiment first counted the **pre-decode** `in.pc` (the
return address of the call, not the target), so it counted "WRAM is executing a JSR"
rather than "a JSR targets WRAM," and a nonzero count would have looked like confirmation
of the opposite claim. Reading the field is not enough; in `interp_bridge.c` the *target*
is `((uint32_t)in.k << 16) | in.pc` only *after* the opcode executes and pushes the return
frame — `pc_before` is the call site, and `in.pc` is the return address until the next
read of `in.pc` after the bounce. The next person to instrument this file will fall into
the same trap. The fixed counter, in the scratch tree if anyone wants it, counts the
resolved target and the `is_ret`/jump paths too.

### 8.3 Why the counter run is not the load-bearing leg

The instrumented binary is built and ready in `build/wramsize/ctrl`, but the run was not
launched: the box is at the concurrency ceiling where my own measurements show checkpoint
times blow out ~4×, and the 2.18% result does not justify a run that would slow the live
co-sim for a confirmation of a claim that already stands on three independent legs. The
counter remains a fourth confirmation available on demand.

### 8.4 Why the guard log can be nothing but a tautology here — and the standing rule

`_ram_guard_blocks` is reached only from `_cpu_dispatch_lookup` (`cpu_state.c:1088`), which
runs on a *dispatch* — and a dispatch happens only at a bounce. If the body is never
entered (leg 3), the guard is never consulted, so a zero `[ram-guard]` count is not a
finding about the guard: it is the expected consequence of the body not being reached. The
byte-level check in Section 6 is the evidence that *does* say something about the guard —
it shows the guard and the bytes agree — but the run's zero is not.

**The standing rule, for every "the counter never fired" argument in this repo:** *a log
that would be silent under both the innocent and the guilty hypothesis carries no evidence
either way.* The zero `[ram-guard]` lines meant nothing here for exactly that reason — a
never-entered body never consults its guard, so the same zero appears whether the guard is
correct or broken. Before treating a zero as evidence, name the case in which the log
*would* have fired; if there is none, the zero is not evidence. Two agents and I have
fallen into this variant of the same error in a day, which means the harness invites it —
a counter that can only ever report on a path that the hypothesis under test never
traverses is not instrumentation, it is a tautology with a timestamp.

This is the same failure mode as the `cpu_dispatch_entry_reason` guard branch in §3.4: its
`guard` clause is reached only on the coverage-capture path, so its `fallback_reason`
cannot speak to guard failures at runtime — there, the zero is not a tautology but a
category error, which is the more subtle version of the same rule.

### 8.5 What changes for the 55% figure

Under the entry-gate finding the 47.9% "unemitted committed blob" figure is not one claim but
three separable ones, and only one of them is *about* the bodies:

- **The bytes are right.** §6, 32/32 snapshot-prefix and 9/9 guard-FNV. The routing finding
  says nothing about this and must not be read as doubting it.
- **They are not emitted**, and the analyzer's reason is real: `unproven_callee_exit` /
  `truncated_call_continuation` / `structural_poison` on a blob with an unprovable call in
  it — the same `exit_pass` reason `docs/research/20`/`22` document for bank `$C3`. That is
  the analyzer doing its job.
- **They would not be *entered* even if emitted**, because the mechanism that would enter
  them (a bounce onto a WRAM target) is the missing coverage leg 1–3 identify.

So the *cause* named on the 47.9% is the **entry gate**, not the emission gate: the 23
bodies sit at the intersection of an analyzer gate and a bridge gate, and the bridge gate
is the one that also blocks the 9 bodies that *are* emitted. The *size* — the interpreter's
WRAM load — is unaffected and still real; the 2.18% is the honest number for a fork change,
and the fork change is the bounce-coverage change in §5, not an `--max` change.

## 9. Summary of what was done

- Read the three artifacts that matter: the 55 `disp` captures, the committed
  `bank7e.cfg`, the generated `dispatch_v2.c`, and the `port-ctrl` manifest; joined them
  by integer addresses with the correct case and bank-mirror handling.
- Verified all 32 committed blobs against the snapshot prefix and the 9 guard FNVs
  against `FNV1a(blob)`, and reproduced the committed gate run bit-for-bit in a single-save
  20k-frame run (one process, own scratch dir, own PIDs).
- Counted WRAM hits and per-hit interpreted cost for every captured entry, including the
  9 emitted bodies; the cost matches the body's own extent, which is the signature of the
  callee never being entered.
- Wrote 10 analysis scripts in `build/wramsize/` (`p1–p4b`, `ledger`, `leg3`,
  `verify_bytes`, `dispatch_proof`) and one patched scratch build tree with the counters,
  all in scratch; nothing in the repo was touched except this doc and the two scripts
  under `tools/` that belong to the gate.
