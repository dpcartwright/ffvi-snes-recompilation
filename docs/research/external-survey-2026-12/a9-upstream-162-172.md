# A9 — Upstream #162/#172 (ptrcall PHP/PLP width fix) vs our fork at 21fd2a24

Verdict: the defect class the survey describes is **#162 (issue) fixed by #172 (PR)**. We already
carry it — #172 is an ancestor of our merge base f970cbfb, which the fork imported wholesale as the
T-18 snapshot 640242dd. **There is nothing to cherry-pick: the four hunks are already in our tree,
and the patch does not apply to HEAD or to f970cbfb.** The survey's "#162 (PR merged)" is wrong:
#162 is an OPENED BUG ISSUE (closed by #172, no patch exists). Distinct from `cpu_width_guard_continue`
(21fd2a24), which is a runtime recovery mechanism, not the static-proof fix.

## 1. What #162/#172 actually change (quoted from fetched patches)

**#162 is an issue, not a PR.** `https://github.com/RetroPortingToolKit/snesrecomp/pull/162.patch`
and its `patch-diff` mirror both serve the Issue-#162 HTML page (`<title>ptrcall continuation drops
the PHP stack: a PLP after the return yields a wrong single exit width (silent miscompile in
callers) · Issue #162`); no patch exists under that number. The API confirms it
(`https://api.github.com/repos/RetroPortingToolKit/snesrecomp/issues/162`: no `pull_request` key;
state closed, 1 comment). The issue text names the cause: the continuation after a ptrcall is
created with an **empty PHP stack** — `recompiler-rs/src/decoder.rs:1417 DecodeKey::new(...)`,
`recompiler/v2/decoder.py:2533/:2587 DecodeKey(..., ())` (verified at base `b4e2e0a4`: both sites
present; the Rust continuation is `DecodeKey::new(addr24(bank, next_pc), site_m, site_x)`; the
handler-import loop lacks the `!auth.ptr_call` guard) — so at the `PLP`, `post_state` "finds
nothing recorded and keeps the current widths" and the dispatcher's exit is the dispatch width.
Suggested fix quoted there: `DecodeKey::with_stack(... key.p_stack.clone())` /
`DecodeKey(..., key.p_stack)`.

**#172 is the PR** (`https://github.com/RetroPortingToolKit/snesrecomp/pull/172.patch`,
commits `fd693964` "Fix ptrcall exit proofs and continuation widths", `cb75eae9` formatting;
merge `b59a837e`, merged 2026-10-15 into base `b4e2e0a4`). Six files, +355/−22. Body: "Ptrcall
dispatchers can lose their saved PHP status, import handler returns into their own exit proof, and
decode code after a handler at the dispatch width… an 8-bit dispatch whose handler returns with a
16-bit accumulator compiled `LDA #$12` instead of `LDA #$EA12`… These correctness changes apply by
default." Hunks:
- `recompiler/v2/decoder.py @@ -2530,14 +2530,38 @@`: replaces `nxt_key = DecodeKey(addr24(bank,
  nxt), site_m, site_x, ()); succ = [nxt_key]` with a loop over the entries looking up
  `_lookup_exit_mx_mode_set(...)`, then `succ = [DecodeKey(addr24(bank, nxt), m, x, key.p_stack)
  for m, x in sorted(return_modes)]` + comment "Candidate handlers are cross-function call demands,
  not CFG successors of the enclosing caller…". `@@ -2584,7 +2608,7 @@`: pushed-call branch
  `nxt_key = DecodeKey(addr24(bank, nxt), site_m, site_x, key.p_stack)`.
- `recompiler-rs/src/decoder.rs @@ -1389,18 @@`: wraps the entry-import loop in `if !auth.ptr_call`
  — "Ptrcall handlers are separate call demands. Importing their RTSes contaminates this routine's
  exit widths."; `@@ -1414,9 @@`: continuation becomes `DecodeKey::with_stack(addr24(bank,
  next_pc), m, x, key.p_stack.clone())` per proven handler exit mode; `@@ -3330,7 @@`: cache deps
  (`compute_deps`) carry the dispatch handler targets, so a handler's exit facts invalidate the
  caller.
- `recompiler/v2/emit_function.py @@ -1954,7 @@`: multi-successor post-call `switch
  (((cpu->m_flag & 1) << 1) | (cpu->x_flag & 1))` also when the last insn is a dispatch call:
  `or getattr(pairs[-1][0], 'dispatch_call', False)`.
- `recompiler-rs/src/bin/analyze.rs @@ -1103,7 @@` (`solve_exit_equation_sccs`):
  `modes.is_some_and(|modes| { /* A proven non-returning call cannot violate a preservation
  assumption about its continuation. */ modes.is_empty() || modes == BTreeSet::from([(m & 1, x & 1)]) })`.
- New tests `tests/v2/test_ptrcall_return_widths.py`, `tests/v2/test_native_ptrcall_dispatch_exits.py`.

## 2. Do we carry the defect?

No. Three fork baselines — `e98dc63b` (2026-11-08, upstream PR #218, T-18's diff source), tag
`omp-2026-11-28` = `143ecdbe`, and tag `omp-2026-11-29` = `640242dd` (T-18), all ancestors of
HEAD — plus f970cbfb and HEAD carry every fix marker; counts verified via `git show
<rev>:<path> | grep -c`:
- `recompiler/v2/decoder.py`: `nxt), site_m, site_x, ())` count 0 at HEAD/f970cbfb (was 2 at PR
  base b4e2e0a4); the handler comment and `key.p_stack` continuation present (HEAD lines 2660 and
  2714).
- `recompiler-rs/src/decoder.rs`: `Ptrcall handlers are separate call demands` = 1 (HEAD ~1500);
  `extra_succs.iter().map` construct count 2 at fd693964/f970cbfb vs 1 at base.
- `recompiler/v2/emit_function.py`: `getattr(pairs[-1][0], 'dispatch_call', False)` present at HEAD
  lines 1051 (`width_next` for dispatch calls) and 2192 (merge-base).
- `recompiler-rs/src/bin/analyze.rs`: fix comment + `exit_equation_solver_accepts_noreturn_in_
  preservation_cycle` test present (HEAD 1308, 2372); both new test files exist under `tests/v2/`.

## 3. Why it is already inside our tree

`git merge-base HEAD cb75eae9` = **cb75eae9 itself**: the PR-172 tip is an ancestor of the merge
base `f970cbfb` (2026-11-28), which is upstream PR #343's merge, and which the fork imported as a
whole-tree snapshot: `640242dd upstream: port the fork divergence onto snesrecomp HEAD f970cbfb
(T-18)` — message: "This tree is upstream HEAD's tree plus the re-applied divergence". The
divergence (13 resolved conflicts per its message) was computed as `git diff e98dc63b 143ecdbe`
and never touched the #172 hunks: f970cbfb's four files already read as fixed. Our fork then added
more ptrcall work of its own on top: `1a72d846` (recompiler/v2/codegen.py default-arm interp call
for unlisted ptrcall pointers), `51f6e6a8`+21fd2a24 (width-guard continue), `4407e93c` (post-call
width guard), `527da97c` (post-PLP width guard).

## 4. Patch applicability: nothing to apply

`git apply --check` of `fd693964` against f970cbfb's tree fails on all four files ("patch failed:
recompiler-rs/src/bin/analyze.rs:1103 … recompiler/v2/decoder.py:2530") because the hunks' context
is the PR base b4e2e0a4, 480 upstream commits of the `feat/exit-report-execution-share`,
`mod_hook_barrier`, HiROM-dispatch and `brk_rti` series that sit between b4e2e0a4 and f970cbfb
(10 of them touching `recompiler/v2/decoder.py`). But #172's **changes are already inside
f970cbfb** — T-18 imported upstream's post-#172 tree; `git show 640242dd:recompiler/v2/decoder.py`
is byte-identical to `git show f970cbfb:recompiler/v2/decoder.py` — so a `git cherry-pick -n
fd693964` onto the current tree is vacuous or reverting, never a useful patch. Against our HEAD,
re-applying the hunks would conflict or revert fork work: `diff` of HEAD vs PR-tip (`cb75eae9`)
files is 163/369/514/663 changed lines in decoder.py / decoder.rs / emit_function.py /
analyze.rs, all fork features (mod_hook barriers, HiROM near-dispatch, BRK traps, live_operand,
`undecodable_successors`, the width-guard emitter). The #172 fixes themselves are identifiable in
our tree by their markers: Python `for m, x in sorted(return_modes)` + `key.p_stack` continuation
(both ptrcall branches, HEAD 2660/2714), Rust `for (m, x) in modes` with `with_stack(…
key.p_stack.clone())` (HEAD 1568), the `if !auth.ptr_call` import guard (HEAD ~1500), the emit
`'dispatch_call'` switch (HEAD 2278, merge-base 2192 — base b4e2e0a4 had only
`('JSR','JSL')` at its 1956), and the solver line `modes.is_empty() ||` (HEAD 1308) with its test
(HEAD 2372).

## 5. Proof criteria (run in ffvi-snes-recompilation)

No code change ⇒ the proof is that the fix is *live in the gate binaries*, i.e. the analyzer we
build already contains it. Run, in this order:
1. Regenerate the program and assert the compiled program manifest exists; grep the manifest for
   ptrcall dispatcher variants (Metal-Marines-shape `exit_modes` on callers of `ptrcall` sites);
   count `truncated_call_continuation` via `tools/why_lle.py` — expect no increase vs snapshot
   `build/trunc-continuation/manifest-snapshot-current.json`; this count MUST NOT rise.
2. 55-save corpus: `tools/save-corpus-run.sh` candidate binary pinned by sha256 + program_manifest
   digest; assert `of` equality with the recorded baseline (identical denominator = same program).
3. 885k x86 + arm64 playthroughs: interpreted residual unchanged vs the c9pk29 gate (833 cycles,
   same six clusters); `truncated_call_continuation` count dropped-or-equal.
4. Two co-sims (segment-parallel, reference side paced) over the same input: zero diverence.
If a future merge ever *loses* the fix (e.g. a bad rebase onto upstream), the fastest trip is the
two shipped tests: `pytest tests/v2/test_ptrcall_return_widths.py
tests/v2/test_native_ptrcall_dispatch_exits.py` — the wrong-width case explicitly requires AOT
eligibility, so silent LLE fallback cannot fake a pass.

## 6. Risk

Near-zero for "taking it": there is nothing to take. Risk exists only if someone re-applies the
raw patch anyway — it would either fail outright (context mismatch) or, applied with fuzz/3-way
over our fork's additions, re-introduce the empty-stack continuation at decoder.py/decoder.rs sites
and delete the `width_guard`/`dispatch_call` emission in emit_function.py — i.e. a silent
miscompile class returning. Corollary risk: if a future fork-wide re-import targets an upstream
revision older than b59a837e, the defect class would reappear; pin ≥ cb75eae9 during re-imports,
and keep the shipped tests in CI.

