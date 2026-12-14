# 70 — Missing-root payoff ranking on the t11 rung (2026-12-12)

Computed by `RootPayoffRank` from the **baseline manifest only**
(`<tree>/romhack-exp/analysis1-t11/manifests/t11.json`, format_version 3,
9847 nodes / 7095 roots / 8361 aot_eligible / 1486 lle_only). No new pipeline runs.
Machine copies: `<tree>/romhack-exp/root-payoff/ranked.json` (595 entries)
and `ranked.md`.

## What the numbers mean

- **callers** — lle_only caller-nodes that name that callee in an `unproven_call_at_<site>_to_<pc>_m<m>x<x` reason.
- **flips** — callers for whom that target is the *only* unproven call and whose only hard reasons are `unproven_callee_exit` + `truncated_call_continuation`. This is an **upper bound**, see caveats.
- **extra1** — one hop deeper with the same profile: 0 everywhere on this rung (the reverse edge set is empty; `demands` has no parent back-edges and the reason strings are the only caller/callee link in this manifest).

Top 20 (full 595 in `ranked.json`):

| # | target | callers | flips | extra1 |
|---|---|---:|---:|---:|
| 1 | 415521 m1x0 | 50 | 50 | 0 |
| 2 | C15521 m1x0 | 50 | 50 | 0 |
| 3 | D4CED7 m0x0 | 28 | 28 | 0 |
| 4 | 03DCAA m1x0 | 23 | 23 | 0 |
| 5 | 83DCAA m1x0 | 23 | 23 | 0 |
| 6 | 031174 m1x0 | 23 | 22 | 0 |
| 7 | 831174 m1x0 | 23 | 22 | 0 |
| 8 | 40C6D7 m1x0 | 20 | 20 | 0 |
| 9 | C0C6D7 m1x0 | 20 | 20 | 0 |
| 10 | C0C14B m1x0 | 15 | 15 | 0 |
| 11 | 03E14F m1x0 | 14 | 14 | 0 |
| 12 | 40C14B m1x0 | 14 | 14 | 0 |
| 13 | 83E14F m1x0 | 14 | 14 | 0 |
| 14 | 4203E4 m0x1 | 13 | 12 | 0 |
| 15 | C203E4 m0x1 | 13 | 12 | 0 |
| 16 | 03E275 m1x0 | 12 | 12 | 0 |
| 17 | 03E1DB m1x0 | 12 | 12 | 0 |
| 18 | 4136DF m1x0 | 12 | 12 | 0 |
| 19 | 83E275 m1x0 | 12 | 12 | 0 |
| 20 | 83E1DB m1x0 | 12 | 12 | 0 |

Aggregate: 1412 `unproven_call` reasons over 1137 caller-nodes and 561 callee variants;
595 distinct callee PC+variant levers; 1042 of the 1137 callers are the sole-unknown kind.
By virtual bank the blocked callees sit in $03/$83 (354 targets), $43/$C3 (92), $C2/$42
(37), $00/$80 (36), $01/$81 (32) — every one of them is a target the rung never rooted.

## Why the payoff is a ceiling, not a count

The disposition rule (`analyze.rs:913-918`) keeps a node `lle_only` on **any** of
`structural_poison`, `unproven_callee_exit`, `unstable_exit_fact`, `truncated_call_continuation`.
All 1137 blocked callers carry `truncated_call_continuation` too (and 1121 carry nothing else hard),
so **no root or exit fact alone can flip a single caller**. Measured directly:

- Root-only experiment (`<work>/man_arA.json`, appended every callee as a func line):
  `lle_only` 1486 → 1429, and the 57 "improvements" were 133 newly-added nodes that decoded
  `empty_decode, structural_poison` — i.e. adding roots *adds* poison, it does not unblock callers.
  The exit-fact run the task brief quotes (+4 aot / 12-up-8-down) is the whole lever space today:
  the callee exits already in the fact set cover 4 of the 815 keys' callers and nothing else.
- Root **plus** exit fact for the top 6 callees (`<work>/man_fin53.json`, 220 flips): the count
  moves, but the flipped nodes are **newly-emitted** bodies, not blocked callers — and all 50
  of the 415521 callers are still `lle_only`. So even the paired lever cannot drain the backlog;
  the 220 are the emitter seeing the rooted callees, not the callers' reason sets changing.

Conclusion: the caller backlog is *not* a root/exit lever problem on t11. The lever that clears
`truncated_call_continuation` is the caller continuation — which is truncated precisely because
the callee body is absent (emitter emits `unresolved_goto_trap` for the target, per the t11 emit
source, e.g. `bank_03_E8E1_M1X0` → `L_1174_M1X0`). Until the continuation rule is recovered at the
caller (docs/67 M3), adding roots or facts has a payoff near zero on this rung.

## Experiment log (verbatim, on the build host)

```
python3 <work>/exp3.py                      # add-all-candidate-roots rung (cfg_newroots->cfg_arA)
  arA rc 0 OK ; base0 rc 0 OK              # control: identical handling, zero added lines
python3 <work>/fin53.py                     # root+exit on the top-6 callees
  fin53 rc 0 ; nodes 9910 lle_only 1287 flips 220
python3 <work>/fin68.py                     # fold/flip ceiling
  sum flips over folded targets 1042
python3 <work>/one.py                       # final artifact
  rows 595 flips-sum 1042 extra-sum 0
md5sum <tree>/romhack-exp/root-payoff/ranked.*
  08643845b38f5abb4e661934d1233790  ranked.json
  f2fb0a2f6094dc12d58a9aced8663d26  ranked.md
```

## What to capture for a better next ranking

1. **Per-reason `detail` / edge objects in the manifest** (`--manifest` currently omits them:
   `NodeSummary` publishes `reasons` as flat strings and `demands` as one-way callees with
   `lle_exact`, so caller<->callee is reconstructible only from the reason text and `demands[].target`
   after the fact). The manifest lacks: (a) which *site* in the caller the call sits at beyond the
   reason hex, (b) whether a call is truncated because the **caller's own extent** ends there or the
   callee's, (c) per-call `exit_mx_set` fork candidates the decoder skipped. Capturing them means
   writing the analyzer's `FunctionDecodeGraph` (`decoder.rs:155,824,2592-2615`) into the manifest:
   reason `detail` fields, `truncated_call_continuation` sites with their `min/max_pc24` delta, and
   the `unknown_callee_exit_sites` tuple list raw.
2. **A caller-side continuation probe**: run `tools/infer_exit_widths.py` (docs/67 M3) over the 1137
   callers' continuation bytes in the hack ROM — the one lever that can clear `truncated_call_continuation`
   and thereby turn any of these 595 levers from ceiling to real.
3. **Per-callee bank map**: 354 of the 595 targets are in $03/$83 where the rung has *no* bank file;
   the next rung needs its own `bank03/bank83` declarations (which is exactly the
   `missing_roots.json` list on the build host, 507 entries).

## Three concrete next actions

1. Run the M3 continuation observation over the 1137 blocked callers (1412 edges) and score which
   50/28/23-callee groups have a decodable continuation whose widths the caller asserts. This is the
   only lever that makes the ceiling above reachable.
2. Re-run the ranked top-20 list with the caller's `max_pc24` vs the callee's own `exit_mode_sets`
   after feeding the analyzer `func` + `exit_mx_variant` for the 6 ranked top-6 targets in one rung
   (already built at `<work>/cfg_fin53` on the build host) and re-count the blocked callers — expected zero,
   which would falsify the root/exit lever completely on this rung and force the continuation fix.
3. Emit `bank03/bank083`-style cfg files declaring the 507 truly-missing targets from
   `<tree>/romhack-exp/root-payoff/missing_roots.json` and measure once; if the resulting
   rung still shows 1486 `lle_only` with the same reasons, the conclusion is locked and the
   root-payoff ranking is dead-end data on this rung.

## ERRATA (2026-12-12, Fin53Closure)

`Fin53Closure` reproduced the fin53 config byte-for-byte in its own tree (fresh
copies of `recomp_t11`, same analyzer, ROM, flags as `run_t11.sh`) and measured the
disposition change directly. The reproduction's `man_fin53.json` hash is
`267ecb626b14976eac779ac5847384d0`, identical to `<work>/man_fin53.json` from the
fin53 run above; the control `man_ctrl.json` hash is
`090bb2eeff9fd39ef248d22afec06acd`, identical to `t11.json` — so both the run
and its baseline are byte-verified. Independent verification of these hashes plus
the FALSIFICATION line is in the handover. The classification line reads:

```
*** FALSIFICATION: 167 caller(s) flipped. ***
```

Three claims in this note are wrong:

1. **"the count moves, but the flipped nodes are newly-emitted bodies, not blocked
   callers"** — Wrong. Splitting the 220 by key-membership: 66 are new-body nodes
   (absent in baseline; 21 lle_only + 45 aot_eligible), while **220 pre-existing
   nodes changed disposition and 167 of those are previously-blocked callers** of the
   top-6 (functions whose `unproven_call_at_*_to_*` reasons name a top-6 callee). The
   197 blocked-caller denominator is verified to be a subset of the demand-graph
   caller set (0 phantoms); of these, 167 flipped and 30 stayed (with a reason set
   that still contains `truncated_call_continuation`). Full table in
   `root-payoff/closeout-fin53/classification.txt` and `closure.md` §3.
2. **"all 50 of the 415521 callers are still `lle_only`"** — Wrong for the fin53 run.
   All 50 are `lle_only → aot_eligible` in `man_fin53.json`, with their
   `truncated_call_continuation` and `unproven_callee_exit` both cleared (reason set
   becomes `[]`). The sibling's `fin53.py` prints the target disposition, never the
   caller dispositions; the "still lle_only" claim is a misread of its own output,
   not a claim about a different run. (The 1429 figure belongs to a *different* run,
   the root-only `arA`, so the two numbers coexist: arA is 1429, fin53 is 1287.)
3. **"no lever can flip callers by itself: ... no lever can clear
   `truncated_call_continuation` ... so the caller backlog is not a root/exit lever
   problem"** — Overstated and contradicted by the same fin53 manifest. The correct
   statement: **the root+exit lever flips callers exactly up to its static ceiling —
   the set of callers whose *named* callee set is a subset of the supplied target set
   and whose hard reasons reduce to `{unproven_callee_exit,
   truncated_call_continuation}`** (both of which the lever removes when the callee
   is proven). It just only covers the 6 of 595 targets its facts cover (fin53
   measured 167 of 197 top-6 callers, ceiling 195). The rest of the claim (the lever
   is *narrow*) still holds — see §7 of `closure.md` for the distribution:
   max single-target ceiling is 50, so no target alone solves the problem; the
   all-595 combined ceiling is 1133 of 1486 (76%), with the $03/$83 banks alone
   covering 446 of 595 targets (670-clearable ceiling).

The caller-continuation lever (docs/66–67 M3) remains the *only* lever that clears
`truncated_call_continuation` directly, but it is no longer necessary to unblock
*any* specific caller — a proven callee does that at the caller. The doc70 conclusion
"the caller backlog is not a root/exit lever problem" is wrong in general; it is
true only for the 6 of 595 targets the fin53 lever touched.
