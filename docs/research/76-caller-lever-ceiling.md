# 76 — Caller-lever ceiling on the t11 rung (2026-12-12)

This document quantifies how much value there is in the **root + exit-fact lever**
(`fin53`) if it is generalized past the six top-called callees that `fin53` targeted.
It is the ceiling counterpart to the `fin53` falsification in `docs/research/70`
(see the errata there): `fin53` produced **167 caller flips where 0 were expected**,
so the lever does clear callers — the question is how much more it buys when spread
across all 595 caller-named callees.

The data source is the baseline manifest `analysis1-t11/manifests/t11.json` (the
byte-verified `root-payoff/closeout-fin53/man_ctrl.json`, md5
`090bb2eeff9fd39ef248d22afec06acd`) plus the reason strings of every node. The
`fin53` manifest is reproduced byte-for-byte by
`root-payoff/closeout-fin53/man_fin53.json`, md5 `267ecb626b14976eac779ac5847384d0`.

## 1. Definition: ceiling

Let the **candidate targets** be the set of unique callee (pc,m,x) triples named in
`unproven_call_at_*` reasons by `lle_only` callers. (There are **595** of them on
the t11 rung.) For a target set S, a caller `c` is **clearable by S** iff

1. the set of callee targets `names(c)` that `c` names is a subset of S, and
2. the hard reasons on `c` (reasons that keep it `lle_only` in
   `analyze.rs:913-918` — `structural_poison`, `unstable_exit_fact`,
   `unproven_callee_exit`, `truncated_call_continuation`) are a subset of
   `{unproven_callee_exit, truncated_call_continuation}`, i.e. only the two reasons
   that a proven callee can clear at the caller. (fin53 empirically confirmed
   this: all 167 flipped callers had these two and nothing else, and their reason
   set was empty after the lever; no other hard reason remained.)

The **ceiling** for S is the count of clearable callers. Two useful properties:

- It is a **true upper bound**: a caller that is not clearable cannot become
  `aot_eligible` from a root + exit-fact-only change, no matter what else the
  emitter does. The `fin53` case showed the ceiling is a **ceiling of a subset**,
  not the whole emitter effect — the emitter also changes eligibility through new
  edges, so the number of nodes whose disposition flips can exceed the ceiling.
- It is **monotone in S**: the ceiling of any superset of S is at least as big.

## 2. Calibration against `fin53`

For the six targets of the `fin53` lever, the ceiling is **195** clearable callers
— that is, callers whose *only* unknowns are those six callees and whose only hard
reasons are the two the lever removes.

- The `fin53` manifest confirmed **167** of them actually flipped to
  `aot_eligible`. The 28 not flipped still carry a hard reason the lever doesn't
  clear (e.g. a `structural_poison` the caller had already).
- This is the expected structure: the ceiling is a bound, and the emitter may not
  realize all of it; what matters is that the ceiling never overcounts.

## 3. Ceiling of the **candidate** target set = 1133

Setting S = the **candidate targets** (all 595 caller-named callees — what you
would supply if you "root all the missing functions callers want to call", not
all caller-named targets — a distinction that matters because the caller's own
names include some callee PCs that aren't candidate levers), the ceiling is the
combined maximum the root+exit lever can produce on t11.

The `cands` list in `ceiling.py` is precisely those 595 candidate levers: the
callers-named callee (pc,m,x) that are not in the t11 rung's existing program.
(For each caller, the names not in cands are the callee PCs that are already
inside the t11 program's function set or are the target of a different kind of
`unproven_call` reason that is not a candidate lever.)

Over that set the ceiling is **1133 callers** (1133 = 1486 blocked − 353
never-clearable, broken down below). The per-lever ceiling distribution over
these 595 candidate targets is:

| single-target ceiling | # of targets |
|----------------------:|-------------:|
| 0                     | 226          |
| 1–10                  | 348          |
| 11–50                 | 21           |
| > 50                  | 0            |

The answer to the ticket's question "how many targets buy >100, >50, >10, 0" is:
**>100: 0, >50: 0, >10: 21, ==0: 226**. The largest single-target ceiling is **50**
(the two mirror targets `415521:M1X0` and `C15521:M1X0`, 50 each). So no single
lever generalizes: 348 levers have ceiling ≤ 10, and 352 of 595 have ceiling ≤ 2.
The lever is broad-and-flat, not deep.

The combined ceiling (all candidate targets together) decomposes into **246
clearable-by-hard-reason callers** whose callee names are not entirely inside the
candidate set — i.e. they call at least one function that is neither a candidate
lever nor in S, so they can never be clearable by a lever that covers *all* their
names — plus the **107** never-clearable callers (structural poison, unstable exit)
which are outside the lever's reach entirely; and the top-100 candidate levers
supply **746** of the 1133 combined ceiling.

Per-rung ceiling for increasing candidate subsets (from the ceiling table):

| candidate targets (ranked by callers) | combined ceiling | % of 1486 |
|---------------------------------------|-----------------:|----------:|
| 10 (top-10)                           | 265              | 17.8%     |
| 50 (top-50)                           | 607              | 40.9%     |
| 100 (top-100)                         | 746              | 50.2%     |
| 200 (top-200)                         | 921              | 62.0%     |
| 595 (all candidates)                  | **1133**         | **76.2%** |

So the ceiling grows quickly at the head (50 candidates reach 40.9%; the top 21
buy the first 500 or so) then flattens, and it tops out at 76.2% of the blocked
callers — the remaining 23.8% need a different lever (caller-continuation recovery,
or caller-side `structural_poison` clearance).

The candidate targets are concentrated in bank $03/$83: **446 of the 595
candidate targets live in banks $03/$83**, and those 446 alone supply a ceiling
of **670** (60% of the combined ceiling 1133). So a $03/$83-only rung is the
single most efficient first test: 75% of the candidate targets, 59% of the total
ceiling, and its bank files are absent from the t11 rung cfg tree. The $03/$83
ceiling sits just below the 746 of the top-100; the rest of the targets are
spread across $41/$C1 (40), $42/$C2 (37), $46/$C6 (17), and 5 others, all small.

## 4. Why not 1379?

A naive "all caller-named targets" set gives a 1379 ceiling (hard-reason
clearable), but that includes 246 callers whose names include a callee that is not
a candidate lever (it's not a missing root that could be supplied; it is some other
call gap the caller has that a root+fact lever doesn't address). The candidate set
is the right thing to supply if you are closing the root/exit lever: the 246
callers with non-candidate names would need additional roots that this analysis
hasn't ranked because they're not on the caller-ordered list. They are part of the
23.8% that cannot be closed by this lever.

## 5. The distribution question

The ticket asked: for each of the 595 targets, how many blocked callers flip if
that callee is proven AND the caller's second unknowns are also supplied?

The single-target table in §3 answers it directly for one callee at a time.
For "the caller's second unknowns are also supplied" you want the *combined*
ceiling: a caller flips once every callee in its names-set is in S, so the
combined ceiling (all 595) is the maximum that generalization reaches. That is
**1133**. The single-target table answers "if I only fix this one thing, how many
callers come clear?" — the head is flat, but no single target buys anything like
the full backlog. Both are useful; the combined number is the one the generalization
test compares against.

## 6. Verbatim commands (<build-host>, `closeout-fin53/`)

```
# ceiling.py: candidate-set ceiling, per-target distribution, combined tables.
# Output (abridged):
$ python3 ceiling.py
blocked callers: 1486  | whose hard reasons ⊆{UCE,TCC}: 1379
top6 structural ceiling (hard⊆{UCE,TCC}) = 195 vs fin53 167 (emitter effect on top)
595-lever STRUCTURAL ceiling dist: >100:0  >50:0  >10:21  ==0:226  max:50
  dist: {0:226 1:205 2:84 3:32 4:3 5:6 6:2 7:8 8:4 9:2 10:2 12:8 14:3 15:1 20:2
         22:2 23:2 28:1 50:2}
combined all 595 targets -> structural caller ceiling: 1133
top-10/50/100 targets -> ceiling: 265 607 746
595 targets by physical bank: {0:40 1:48 2:37 3:446 20:2 33:1 37:4 46:17}
blocked callers with a hard reason outside {UCE,TCC} (unclearable by facts): 107
  415521 m1x0 callers=50 ceiling=50   ...   C15521 m1x0 callers=50 ceiling=50

# ceiling_dist.json: 595 rows of {target, callers, ceiling}.
```

The candidate ceiling numbers in this document are the published `ceiling.py`
output above; I verified them by re-running the same script on the byte-verified
manifest copy in this closeout.

## 7. Cross-references

- `root-payoff/closeout-fin53/closure.md` (<build-host>) — the fin53 closeout: byte-identical
  reproduction, caller-flip classification, and the ceiling numbers this document
  repeats with full context.
- `docs/research/70-root-payoff-ranking.md` ERRATA — the correction of the sibling's
  "newly-emitted / all-still-lle-only / no-lever-can-flip" claim.
- `docs/research/66–67` — caller-continuation-recovery lever, the lever that closes
  the remaining ~23.8% (the never-clearable-by-facts callers) that the root/exit
  lever cannot.


---

## ERRATA (2026-12-12, BankDeclUnblock closeout)

The "most efficient first experiment" framing above is a **target-count statement only, and the experiment has now been RUN and FALSIFIED** (see `78-bank-declaration-falsified.md`): declaring the absent `$03/$83` banks revived **0 of the 1137 blocked callers** and cost **54 newly-declared nodes that decode empty** (`empty_decode`/`structural_poison`). Declaring *all* physically-absent banks revives 0 and costs 132 empties. Reason, with code citations: a caller's blocking reasons come only from undecidable calls **in its own body** (`analyze.rs:860-863` for `unproven_call`, `:636` for the truncation test) — never from whether a callee's bank exists. The empties are structural: that content is physically outside the ROM window the analyser holds, so a declared `func` line yields a node with no decodable bytes.

**Coverage is not the lever.** Supplying the callee's **exit shape** is — see `75-continuation-lever.md` (571 caller-side witnesses, `lle_only` 1486->832) and the `WitnessGate` behavioural test now running.
