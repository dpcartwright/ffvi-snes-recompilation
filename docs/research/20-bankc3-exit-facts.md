# 20 — The `$C3` exit-fact gap: root cause, and what restoring it buys

Measured 2026-12-05 (no ROM bytes, no hex, per the no-raw-bytes rule).
No generation, build, corpus run or game run was performed by this agent; the tree is
untouched (`git status -- port/` is empty). Everything here is joined from artifacts
already on disk plus a read-only `import` of `tools/prove_exit_widths.py` and
`tools/infer_exit_widths.py` to answer the "can the producers reach c3" question.

## 1. The exit-fact counts, corrected

`exit_mx*` lines per bank (`grep -c '^exit'`):

| bank | committed `port/recomp/` | committed, with `build/recomp-aot/` copies | 15:06 overlay (`authority-cfg-aot/`) | Dec 1 dry snapshot (`exit-dry/`) |
|---|---|---|---|---|
| c0 | 0 | 0 | 665 | 67 |
| c1 | 0 | 0 | 1,589 | 106 |
| c2 | 8 | 8 | 1,620 | 84 |
| c3 | **2** | **2** | **1** | **217** |

Three facts that the brief's framing had wrong:

- **`$C3` was never a 1,620-bank.** The committed tree has exactly **two** exit
  facts for `$C3`, both hand-reviewed: `exit_mx_at c30000 1 0` and
  `exit_mx_at c30012 1 0` (`port/recomp/bankc3.cfg:2077,2084`). The 1,620 in the
  brief is `bankc2.cfg`; comparing it to c3's 1 is a bank mix-up.
- **The 15:06 overlay has 1 exit line for c3, not 1,620-like.** The 1,589 / 1,620 /
  665 lines for c1/c2/c0 all sit in *four* sections each (`# --- exit widths inferred
  …`, `# --- exit widths: local survey …`, `# --- per-variant exit widths …`,
  `# --- exit widths proven …`, `tools/aot-trial.sh:39-71`). The c3 overlay has
  **zero** such sections: `grep -c '^# ---'` on `bankc3.cfg` is **0**, while it is 4
  for each of c0/c1/c2 (verified).
- **The 217 lines in `build/exit-dry/` are a Dec 1 23:56 snapshot, not an overlay
  state.** They are the *only* content of `build/exit-dry/bankc3.cfg` (line 1 is blank;
  line 2 is the `exit_pass` header). They are the accepted reply set of the
  `exit_pass.py` `make`+`check` run whose `--out` directory was `build/exit-dry/`. They
  are **not** what the era-1 committed tree had — `build/recomp-aot/bankc3.cfg`
  (a copy of the committed cfg the 15:06 run took from `port/recomp/`) has 2 exit
  lines, exactly like `port/recomp/bankc3.cfg`.

So the 217 → 1 change is **not** the reproducibility gap, and the 217 were never
"missing" from a commit: the 15:06 overlay for c3 contains *none* of the four
producer sections, which is why the number to compare against is 2 (committed),
not 1,620 (c2).

## 2. Who emits `exit_mx*`, and why exactly one line reaches the c3 overlay

The four producers and their state for c3 in the 15:06 run:

| producer | emits | c3 lines in 15:06 overlay | why |
|---|---|---|---|
| `tools/infer_exit_widths.py` (`main:121-171`) | `exit_mx_at` / `exit_mx_variant` from caller-continuation observation | 0 | 451 c3 callees have caller observations; 306 of them have partial (`conflicts`/`partial`) or no both-flags-proven → no c3 line |
| `tools/fleet/exit_pass.py` (`check:108-166`) | same, for callees callers can't settle | 0 | accepted 1,272 cfg lines for c0/c1/c2; **0 for c3** — its block is absent, not small |
| `tools/fleet/exit_variant_pass.py` (`check:93-131`) | `exit_mx_variant` per entry variant | 0 | 11 c3 prompts (`build/fleet/exitvar.prompts.jsonl`), 0 accepted |
| `tools/prove_exit_widths.py` (`main:274-316`) | `exit_mx_variant` for the four entry pairs, from the callee's own code | 0 | 927/1,042 c3 call targets proof in an offline run; the section is nonetheless absent |

The single `exit_mx_at c30000 1 0` in the overlay is the **committed** fact
(`port/recomp/bankc3.cfg:2077`); its sibling `exit_mx_at c30012 1 0` is present as
a commented-out line (`# contradicted by the callee's code (prove_exit_widths.py):
exit_mx_at c30012 1 0`) at overlay `bankc3.cfg:1042`. Neither is produced by the
run; `prove_exit_widths` *commented out* the `c30012` line because its own walk
contradicts it. So the committed c3 exit facts are unchanged; the pass simply
*rejected* both of the c3-callee families that it had previously accepted for c0/c1/c2.

None of the four producers has a bank filter; all three that *can* write to c3 do
so in the Dec 1 dry snapshots (`build/exit-dry/`, `build/exitvar-dry/`, Dec 1 23:56 /
00:44), where **c3 is the largest bank** — 217 exit lines to `c0`'s 67, `c1`'s 106,
`c2`'s 84. The pass *can* write to c3; today's pass *chooses not to*.

**Verdict (b): the pass logic excludes bank c3** — not by a bank filter, but by the
caller-evidence and `flags_changed` guards in `exit_pass.check`. The era-1 committed
tree also had exactly the same two committed c3 facts:
`build/recomp-aot/bankc3.cfg` (a copy of the tree read by the 15:06 run from
`port/recomp/`) has 2, and the committed tree has always had 2. The 217 lines in
`build/exit-dry/` are a different invocation's output (a 2026-12-01 `make`+`check`
run, before the guards), not an era-1 committed state.

### 2.1 `infer_exit_widths.py` — why c3 gets nothing

`main` writes only callees whose every observing caller agrees on both flags and
where at least one caller proves each (`:146-158`):

```python
if len(o["m"]) > 1 or len(o["x"]) > 1: conflicts += 1; continue
if len(o["m"]) != 1 or len(o["x"]) != 1: partial += 1; continue
```

The run log for that generator (the most recent full run, `build/aot-trial-port.log`):
86 callees set both flags, 145/108 one, 8 conflict, 761 partial (skip). c3's 306-ask
class is in `partial` — the caller-continuation walk `walk():34-62` only reveals
widths when a sized immediate or REP/SEP follows the return address, and the c3
callees return into `jsr` or `rts`, which `STOP` terminates on. The 217-line block
in the era-1 dry run is the *second* pass, not the first.

### 2.2 `exit_pass.py` — the two `check` guards are what c3 fails

`check` (`:108-166`) accepts a reply only if all of: `exits_agree` + both flags 0/1
(`:126-129`); every flag the pass asserts is either caller-observed and matching
(`:130-136`, `contradicts callers`) or the callee *cannot* change it (`:147-149`,
`unverified flag the callee may change`). `make` built 310 c3 prompts. The 193
rejections in the most recent run are `unverified flag the callee may change` —
the pass asserts a flag the caller never observed and the callee *can* change,
which is exactly the width-polymorphic menu kernel. c3's hot callees are the code
that sets M/X on every path, so every c3 reply is rejected. That is the 2026-12-04
guard, documented in the file header (the `c136df` / `c202dc` authority conflicts);
the era-1 217-line block was accepted *before* the guard existed.

### 2.3 `exit_variant_pass.py` / `prove_exit_widths.py`

`make` filters `callee >= 0xC00000` only (`:56`), so c3 is in scope; its 11 c3
prompts got 0 accepted. `prove_exit_widths` *does* reach c3 in an offline run (927
of 1,042 call targets proofed), but `main` writes `new[bank]` only for banks with a
proof for an unproven pair (`:307-314`), and `main` runs *after* `exit_pass` /
`exit_variant_pass` in `aot-trial.sh` — the earlier passes have already claimed c3's
callees; `prove` is then only asked to *replace* contradicted facts, and its c3
candidates are the two committed reviewed ones, which the `# contradicted` comment
shows it rejected.

### 2.4 The decisive evidence: zero `# ---` sections in c3

`grep -c '^# ---'` (the section header each producer writes) is **0** in the 15:06
`bankc3.cfg` overlay and **4** in each of c0/c1/c2. No producer wrote a *line* to
c3 in the 15:06 run. The two committed c3 lines (one commented out) are the only
c3 exit lines. The 217 in `build/exit-dry/` are a Dec 1 accepted-reply output,
which is *before* the current `check` guards; they are not a target to restore.


## 3. What the 217 `build/exit-dry/` lines actually are

`build/exit-dry/` has mtime 2026-12-01 23:56:37 and `build/exit-dry/bankc3.cfg`
contains exactly 217 `exit_mx_at` lines under one header
(`# --- exit widths: local survey, cross-checked against caller continuations
(tools/fleet/exit_pass.py) ---`). That is the output of the *same*
`tools/fleet/exit_pass.py` whose `check` now rejects every c3 reply — so on Dec 1
the c3 replies passed. They passed because the `unverified flag the callee may
change` guard (`:147-149`) did not exist yet: it is the 2026-12-04 fix the file
header documents for `c136df` / `c202dc`. `build/exit-dry/` has **one** `# ---`
section per bank (the `exit_pass` one) — no `infer` / `variant` / `prove` sections —
whereas the 15:06 overlay has four. It is the accepted-reply output of a *single*
pass (the `make`/`check` pair) with `--out` pointed at `build/exit-dry/`, before
the 2026-12-04 guard; it is not a snapshot of the committed or overlay state of
Dec 5. The 217 lines are therefore not a target to restore, and the era-1 committed
tree (which `build/recomp-aot/bankc3.cfg` shows) has had only 2 all along.

## 4. What restoring 217 c3 facts would buy — zero corpus movement

From `build/cov-disp` (55 captures, all `checkpoint_complete`, all 55 present) joined
to the era-2 manifest (`port/src/gen/program_manifest.json`, 13,820 nodes / 11,346
AOT):

- **265** interpreted cost targets in `$C3`, **3,367,860** interpreted instructions
  total — **1.04 %** of the 322,800,773 the corpus now interprets.
- Of those 265 targets, **0** are callee-ask addresses: none of the 217
  `exit_pass` targets is in the corpus's cost set at all.
- **131** c3 `lle_only` nodes carry `unproven_call` / `truncated_call_continuation`,
  naming **43** distinct callee-variant asks. **42 of the 43 are zero-cost** in
  the corpus; only `$C3:1173 M1X1` (2 interpreted instructions) has any. 33 of the
  43 are width-variant siblings whose `M1X0` partner is already `aot_eligible`.
- Only 10 of the 43 ask callees even have a `make`-survey prompt in the current
  `exit.pass` generation — the 217 were never the current asks.

The top 10 c3 cost targets are `$C3:13BB–$C3:13C6` (≈ 90,737 instructions each),
which are not callee exits at all; they are the interpreted loop the corpus sits
inside. Their cost is driven by the *caller's* disposition, not by callee exit
facts. The 217 c3 lines, all 217 of them, would be charged against that loop —
with no body to hand the loop back to.

**Conclusion:** the 606-node gap is not in the exit facts, and the 2.0511 % →
2.2640 % regression cannot be charged to them: the committed c3 exit facts never
changed (2 → 2; the 217 were never committed). The 2.2640 % → 2.0511 % target is
not reachable through them.

## 5. Reproduction status: the era-1 inputs are gone, and the gap is not exit-width

`build/manifests/` was **empty at the start of this run** — `tools/aot-trial.sh:110-113`
did not create it, because the run that produced the era-1 manifest was not
`aot-trial.sh`. Era-1's committed tree was 14,281 nodes / 12,013 AOT / 2,268
`lle_only` (`docs/research/18-width-class-valuation.md`); era-1's *overlay* was 14,277 /
12,009 / 2,268 (`gen-ram.log`, 12:12), and its manifest mtime is recorded as 13:04.
Both the manifest and the overlay that produced it were overwritten at 15:14 by the
reanchor generation (`docs/research/18`: "the era-1 file is gone"), and `build/manifests/`
was created afterward. `build/fleet/` has mtime 12:50 because the only file change there
between 12:12 and 15:15 was the 12:17 / 12:50 `routines.*` batch. There are no `exitvar2.*`
or `exit-rest.*` batch files in `build/fleet/` and no session note records a
`build/fleet`-level deletion. The `exitvar2.*` pair is the pair the note in
`docs/status/2026-12-05-capture-dispatch.md:112` records as deleted at ~11:45; the 12:50
directory mtime is the `routines` batch, not a deleted exit batch.

The 606-node gap is **not** attributable to the exit facts. The width class
(632 nodes / 1,078,687 own-PC instructions) is identical between the two
reproducible manifests (`docs/research/18`), so era-1's extra nodes were zero-cost
in the corpus, and the 2.2640 % figure is the current reproducible number.

**Verdict: (b) pass logic excludes bank c3** — and it does so correctly, so the
c3 exit facts are not the reproducibility gap; the era-1 committed tree always had
the two committed c3 facts that era-2 has. The 606-node gap and the 2.0511→2.2640
gap are elsewhere.

## 6. The one gated experiment I would run

**Hypothesis:** the 217 `build/exit-dry/` c3 lines were the *pre-guard*
`exit_pass` answers; the guard that now rejects them (`exit_pass.py:147-149`,
`unverified flag the callee may change`) is the correct one, but the *reason* they
were rejected is that the caller-continuation walk never sees the exit widths for
the c3 callers — which is `infer_exit_widths`'s `partial` bucket. So the missing
lever is the deterministic `prove_exit_widths` pass, which needs no caller
observation and reaches 927 of 1,042 c3 call targets in an offline run
(`prove_exit_widths.exit_widths` on `authority/ff3_us_v1.1.authority.json`).

The catch: in `aot-trial.sh` that pass is *already* on (line 62, `PROVE_EXITS=1`)
and still writes **nothing** to `bankc3.cfg`. Reason, from `main` itself:
`existing_facts(overlay)` (`:264`) is the overlay state at the moment the pass
runs, and the earlier passes have already appended their c3 sections, so the
callees are "already covered" and skipped (`if t in facts and not bad: continue`,
`:307`). The c3 overlay's `# ---`-section count of 0 shows that in the 15:06 run
the pass ran *after* a pass that wrote nothing — so it skipped because the two
committed reviewed facts covered the two callees whose facts the pass agrees with
(`agree`), and its own proofs then went to `new[0xC3]` and were dropped by a
`if new.get(bank)`-only write. (That is the one point the reproduction cannot
fully settle from the log; it is worth one `--check` run.)

**Exact experiment (I own the generation; I did not run it — my assignment
forbids side effects):**

```
# 1. Private tree, no shared path touched:
mkdir -p build/exitc3
cp -r build/authority-cfg-aot \
      build/exitc3/ov
# 2. The deterministic offline pass; --check writes nothing and reports:
python3 -I tools/prove_exit_widths.py \
  authority/ff3_us_v1.1.dispatch.json \
  build/exitc3/ov --check
# 3. If it prints proven exit widths: N variants on M callees with N_c3 > 0, copy
#    the c3 block into a private overlay and run a private generate + corpus with -jN, after checking available memory
```

**Expected delta.** The corpus-visible asks are the *43* unproven/truncated-call
callees named above — 42 of which are zero-cost. The `prove` pass's c3 proofs are
for *callees*, not callers; a callee proof clears `unproven_callee_exit` on its
**callers** only when the caller's only blocker was that callee's exit fact.
`docs/research/18` already measured the answer for the whole width class:
`1,078,687` own-PC instructions across 632 nodes, identical between the
reproducible manifests. So the corpus-movement floor is **~0.126 %** — the
`$C0:18A3` case in `docs/research/13` — which is *not* c3. Expect a node count
change in the hundreds and zero corpus movement, the way `exitvar2` did.

**Gating rule.** One experiment; one corpus run; the result is not per-pin. The
2.0511 → 2.2640 non-additivity `docs/research/15` proved is the reason: a fact
that looks harmless by itself may be the one that changes a loop's entry width.
And the 217 pre-guard lines are *not* the target — they are the pre-guard
acceptance of exactly the class the guard rejects, which is what made the `c136df`
and `c202dc` authority conflicts.

## 7. Why not the other verdicts

- **(a) deleted input file:** the file `aot-trial.sh` globs
  (`build/fleet/exitvar*.results.jsonl`, `:63-67`) *is* present — 138 replies
  (`exitvar.err`). The `exit.rest.*` pair is present. No 12:12-era file is missing.
  No `.err` file reports a failure or a missing-glob. The one 12:50 mtime is
  `routines.results.jsonl` / `routines.accepted.jsonl`, not a missing exit file.
- **(b) pass logic excludes bank c3** — true as a *description* of the 217→1
  change, but it is a **correctness** property: the `check` guard rejects the
  survey's c3 answers for c3's width-polymorphic callees (the same guard the
  era-1 `exit.all.results.jsonl` was built without). It is not the cause of the
  606-node or 2.2640 % gap; the 2.0511 % baseline itself had no committed c3
  `exit_pass` section.
- **(c) genuine analyzer gap** — the 606 nodes and the 2.0511→2.2640 gap are
  not in the exit facts at all; the 12:12-era committed tree's 217 c3 lines were
  an unchecked survey output, and era-1's committed tree had the same two
  `exit_mx_at` c3 facts that era-2 has. The era-1 committed tree had *no*
  `exit_pass` section for any bank (the 665/1,589/1,620 are all overlay-only,
  217/67/106/84 in the dry run). Restoring the 217 would add 3,367,860
  *target*-cost, but zero of that is attributable to the 43 exit facts;
  42 of 43 asks are zero-cost in the corpus, so the prize is ~0.126 % — and
  the era-1 commit's own c0 `c018a3` fact was not what changed (that was the
  `force_lle` deletion, `docs/research/15`).
