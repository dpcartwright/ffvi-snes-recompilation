# 22 — Are the 193 `unverified flag the callee may change` rejections recoverable?

**No — the guard is doing its job here, and I recommend against a gated experiment on
this lever.** Of the 193 rejections in `build/aot-trial-port.log`, **0** are provably
total (the guard's premise is false nowhere), **4** are provably never (the only
recoverable ones, and their corpus cost is 0 instructions), 27 are genuinely
conditional, and **162** the current prover cannot settle at all. Expected corpus
movement from any guard-widening of this class: **~0.0000 %** of the corpus's
322,800,773 interpreted instructions — well below the noise of a single gate.

All numbers below are reproducible with `tools/exitguard_diag.py`
(read-only; it imports `exit_pass` / `prove_exit_widths` unmodified and writes only
a git-ignored pickle) — a replay of `exit_pass.check`'s rejection logic over
`build/fleet/exit.all.results.jsonl` + `build/fleet/exit.prompts.jsonl` +
`authority/ff3_us_v1.1.authority.json`, then a per-flag classification with
`prove_exit_widths.Prover`. No generation, build, corpus run or game run was
performed.

## 1. The 193 set

Reproduced exactly: **193** rejections `unverified flag the callee may change`
(the guard at `tools/fleet/exit_pass.py:147-149`), same counter as the log
(`accepted 1272; rejected {… 193, contradicts 36, no single answer 340}`).

Per the `check` source the 193 are **prompt replies, not callees** — `check`
iterates the results file, so one callee can be rejected twice (two prompts, e.g.
two caller sites with different `meta`). The 193 cover **161 distinct callee
addresses**; duplicates (e.g. `C39032`, `C3906A`, `C3A73D`… 10 of them) are
re-prompted callees. By bank, the 193 sit in `$C0` 12 · `$C1` 40 · `$C2` 46 ·
`$C3` 76 · `$C5` 4 · `$CE5` 2 · `$CEE` 13. The trigger is the X flag in 97
records and the M flag in 96.

The guard rejects a reply when the callee *may* change (`cm`/`cx` via
`infer_exit_widths.flags_changed`) a flag the caller never observed. The premise
under test is: does that flag actually change, on every path, no path, or
conditionally? I asked the prover, per record, on the triggering flag, over all
four entry `(m,x)` pairs:

- `total` — the flag changes at every entry (like `$C3:04E0` `HexToDec3`'s
  `sep`/`rep`): the pass's claim is *forced* and caller-invisible ⇒ premise false,
  recoverable by widening the guard;
- `never` — the flag changes at no entry (the `flags_changed` conservative
  over-approximation is what rejected it): the fact is safe and the guard was
  over-strict;
- `conditional` — changes for some entries and not others: the guard is right, the
  callee is width-polymorphic;
- `unprovable` — the prover cannot answer for that entry (refuses: `REFUSE` ops,
  `PLP`, nested unproven callee, missing authority byte, stack-rewriting,
  unaligned return).

## 2. The four-way split (193 records)

| class | count | recoverable? |
|---|---|---|
| provably **total** (guard premise false) | **0** | yes — by widening the guard |
| provably **never** (guard over-strict) | **4** | yes — different reason |
| genuinely **conditional** | **27** | no — guard is doing its job |
| **unprovable** with the current prover | **162** | unknown — not recoverable today |

Per-trigger flag totals: 4 `never`, 27 `conditional`, 162 `unprovable`.
The 162 `unprovable` are 162 of the 161 distinct PCs (some PCs appear twice),
so the prover's silence is the whole story: **there is no
provably-total callee at all** in the set, and the `HexToDec3`-style shape the
hypothesis expected (unconditional `sep`/`rep`, caller-blind) does not occur in
the 193. The `never` 4 are `C2:372F`, `C2:63B4`, and `C5:0374` twice (one
duplicate-prompt callee).

The `conditional` 27 are the width-polymorphic menu/graphics kernels — the `C0E`
bank alone holds 8 of them (`CEE1998/1B9A/34D5/3A80/3E51/427C/4302` plus a
duplicate) — and the guard is correct on every one of them.

## 3. Cost join against `build/cov-disp` (55 saves)

The corpus's `costs` records (`record_kind=instruction`) are aggregated at
**interpreter-loop heads** (e.g. `C0:0275`, `7E720D`, `C3:13BB–13C6`), not at
callee addresses: a callee called from an AOT-compiled body is *inside* an
already-emitted AOT region, and its interpreted cost is accounted at the loop
head, not the callee. That is why the join is 0 for the `never` class (and also
for the 27 `conditional`):

| class | interpreted instr | guest cycles |
|---|---|---|
| total (0 callees) | 0 | 0 |
| never (4) | **0** | 0 |
| conditional (27) | 0 | 0 |
| unprovable (162) | 348 | 1,364 |

The 348-instruction hit in the `unprovable` row is a handful of callees whose
addresses do appear as cost heads (348 of 306,702,480 cost-record instructions,
0.0001 %). For the 4 recoverable ones the number is literally zero: their bodies
are never interpreted in the corpus, because their callers are AOT-compiled, so
they execute inside the caller's AOT region.

## 4. Verdict

- **No recoverable corpus movement** from this guard: 0 total + 4 never, total
  0 instructions. The guard is doing its job on all 193.
- Do **not** widen the guard on the "width-polymorphic callee" theory — that
  theory is falsified here: there is no provably-total callee among the 193.
- The real lever is the **162 `unprovable`** — the prover's refusal surface — and
  that is a different, much bigger project (the `REFUSE` list, `PLP`, `RTI`,
  stack-relative stores, unproven nested callees in `prove_exit_widths.py`).
  Nothing in the 193 says any of those 162 would *clear* it if relaxed; they say
  only that the current prover cannot answer, and the 162 that are
  `conditional`-adjacent in shape are the ones the guard most plausibly rejects
  for good reason.
- This is exactly the negative result §4 of `docs/research/20` wanted: a count
  with a mechanism behind it, and the mechanism says *no* to the guard-widening
  experiment. No gated experiment is warranted.
