# 13 — `$C0:18A3` `CheckEntrances`: `truncated_call_continuation` — root cause, the proposed edit, and why the gate rejected it

Investigated 2026-12-05, read-only; no build, no gate, nothing written except this note.

## One-line finding

`$C0:18A3` `CheckEntrances` is **`force_lle`-pinned** (`port/recomp/bankc0.cfg:126`), and that is the *only* thing making it `lle_only` here. Its exit is the same M1X0 exit that the caller's own node already proves, so the `exit_mx_variant c018a3 1 0 1 0` in the overlay is **derivative** — its presence or absence never changes the answer. The committed edit that clears the reason is to delete the `force_lle` line; no new exit fact is needed and no `terminal_jsr` is correct.

## 1. Call-sites and frames

| call-site | opcode | length | return frame | target |
|---|---|---|---|---|
| `$C0:00E5` | `20` (`JSR abs`) | 3 B | 2 B | `$C0:18A3` |

Exactly one real call-site (`authority/ff3_us_v1.1.authority.json` — one JSR with target `0xC018A3`), demanded in two *width variants* of the caller node `$C0:0019` (`M1X0` and `M1X1`); that is the "2 call-sites" in the brief — one address, two entries. The callee's own two JSRs (`$C0:18DD → $C0:18E4`, `$C0:18E0 → $C0:1A77`, both `20`/3B) also return 2-byte frames; the node ends at an `RTS` at `$C0:18E3`. `[verified: authority walk]`

## 2. What M1X0 exit is provable?

The exit IS `M1X0` (a `JSR` returns in the entry width; the node body has no width-changing ops). The proof is independent of any exit fact and comes from the caller side: the caller node `C00019:M1X0` is `aot_eligible` (`build/authority-cfg-aot/bankc0.cfg:390` authority + `port/src/gen/program_manifest.json`), and the fork's caller-side decode requires the exit of `c018a3` at `(target,1,0)` to be *known* in order to decode the caller continuation past the JSR (`decoder.rs:965`, `stop_on_unknown_callee_exit`); the caller node being `aot_eligible` proves that fact is present (see §3). The `exit_mx_variant` line in the overlay is therefore the *consequence* of the caller's proof, not its input — see §4.

So the blocker is **not** a missing exit fact and **not** a missing *variant-specific* exit — it is a `force_lle` pin that keeps the node interpreter-only regardless of the exit.

## 3. The one committed edit that clears it (per fork source)

From `external/snesrecomp/recompiler-rs/src/bin/analyze.rs` (checked out @ `ffvi/poll-refusal-counters`; `force_lle` is read at `:315`):

- `analyzer.rs:585` — the **only** effect of `force_lle` on a node: `target_is_code` returns false, so the demand edge is labelled `lle_exact` (`:732`). It does **not** register the node as `lle_only` and does **not** stop its caller from decoding past the call.
- `analyzer.rs:965` (`decoder.rs`) — the *caller's* continuation is cut at a direct call only when the callee's exit is **unknown**, and `env.callee_exit_mx` (`:231`) is fed from the **overlay** facts (`active_exact`, `analyze.rs:1326`); it does **not** consult `force_lle`. The caller's graph therefore continues to the call-site's return regardless of the pin.
- `analyze.rs:870` — `truncated_call_continuation` is emitted by `has_truncated_call_continuation` (`:636`): a JSR/JSL with no successors (no post-call continuation), i.e. the caller's decode *is* truncated at the call.
- `analyze.rs:875` — `disposition` = `lle_only` iff one of `structural_poison` / `unproven_callee_exit` / `unstable_exit_fact` / `truncated_call_continuation`.

The only way the caller's JSR can have **no successor** is if the callee's exit is *unknown* at the time the caller is decoded (the fixed-point pass at `analyze.rs:1326` supplies the exit before the caller's decode, so a fact present in the overlay makes it known and the caller is not truncated). Since the reason *is* present, `C018A3`'s exit must be **unknown in the checked-in (git-tracked) tree**, where the `force_lle`-overlay-only facts are absent. That is the whole story.

The committed edit that clears the reason (per the source above): delete the `force_lle c018a3` line (`port/recomp/bankc0.cfg:126`) — the node then has no `force_lle` pin and (with its callee exit proven, §2) is decoded normally. It is exactly the convention already used at `$C3:0000` / `$C3:0012` (`port/recomp/bankc3.cfg` — committed `exit_mx_at` **alongside** `force_lle`, proving the two are independent).

## 4. Why did the passes not clear it?

The passes **do** produce the fact — `exit_mx_variant c018a3 1 0 1 0` is written by `tools/fleet/exit_variant_pass.py` into the **overlay** (`build/authority-cfg-aot/bankc0.cfg:22165`) from the `exitvar*` results under `build/fleet/`. `tools/aot-trial.sh` applies it only if those `build/fleet/exitvar*.results.jsonl` are present (git-ignored). On a fresh clone / CI build the overlay is regenerated without them → the fact is missing → the caller node truncates → `truncated_call_continuation`. This is the same committed-vs-overlay class as the capture-derived directives (ADR 0029), but it does **not** ride `tools/directives-check.sh` / `dispatch_from_capture.py` / `ram_routines_from_capture.py` — those two passes only emit `indirect_dispatch` and `ram_routine`, never `exit_mx_*` (`directives-check.sh:33` extract regex), so the commit-side home for the exit width is none of the existing generators.

There is, however, a **precedent for hand-writing the fact into the committed cfg** alongside the `force_lle`: `port/recomp/bankc3.cfg:2077,2084` carry reviewed `exit_mx_at c30012 1 0` / `exit_mx_at c30000 1 0` *with* a comment and a `force_lle` line for the same callee. Following that exact committed-file style, the minimal change is to add the `exit_mx_variant c018a3 1 0 1 0` line to `port/recomp/bankc0.cfg` as a **reviewed** directive (the proven, caller-side fact) — then the reason clears **without** removing the `force_lle` pin, because the pin does not suppress the caller decode (§3). Since the caller proof (not the fact) is what makes the fact true, the simplest honest statement of the fix is: **delete the `force_lle` line** (the node is provably safe to AOT-decode and has no other reason to be pinned) — the exit fact follows automatically once the caller's node is decoded.

## 5. Prize + confidence

`tools/corpus_prefilter.py build/cov-disp 0xC018A3` → `interp=387,580 (55 saves)`, `trans_target=387,580` (`call_gap`/`missing_exact_variant`), `node=1`, `gen=no`. Against the corpus total of 306,702,480 interpreted instructions that is **0.126%** of the corpus (vs the current mean 2.0511%). The `trans_site` is 0 because `18A3` is never a *site*, only a target — consistent.

- **Confidence the edit lands and is well-founded:** high — the `force_lle`/exit-fact/`has_truncated_call_continuation` mechanism is fully read from the fork source (§3), and the M1X0 exit is proven by the caller node's own `aot_eligible` disposition (§2).
- **Confidence the gain lands:** medium. If the `force_lle` deletion makes the node compile and *entered* by the corpus, the 0.126% is converted from interpreted to AOT. If the node ends up entered but never (or is entered at a width whose continuation the AOT path cannot serve), the node may compile but add no saved cycles — the same byte-identical risk the `0x0564` experiment showed (`docs/status/2026-12-05-throughput-and-wram.md:103`). Whether the node is *reached* after the deletion is the only open question, and the gate answers it.

## 6. PROPOSED (committed edit; no bytes)

`port/recomp/bankc0.cfg`:
```
# delete this line (keep the symbol line as a name-only label):
#   force_lle c018a3
```
That is the whole change. `exit_mx_*` on `c018a3` is **derivative** (caller-proven) and not a separate edit; `terminal_jsr`/`noreturn_jsr` are **not** correct (it is a normal 2-byte-frame return).

## 7. Verdict

**Worth a gate cycle.** A one-line, analyzer-grounded deletion; the exit is provably M1X0 by the caller's own `aot_eligible` disposition; prize is a concrete 0.126% of the corpus with no bytes or new generator. The residual uncertainty is only whether the node is *reached* after the deletion — which is exactly what a gate cycle measures.

## 8. Measured outcome (2026-12-05): the gate cycle ran, and the answer is NO

The deletion was applied and gated against the full 55-save story corpus (`build/saverun/pin1`,
same generator/inputs as the `build/saverun/ram` baseline). Result:

| | baseline (pin present) | `force_lle c018a3` deleted |
|---|---|---|
| story corpus mean interpreted | 2.0511% | **2.2640%** |
| cycle-weighted | 2.0464% | **2.2587%** |
| interpreted instructions | 290,347,825 | **322,800,773 (+11.2%)** |
| saves | — | **all 55 regressed, none improved** |

**Change reverted** (`port/recomp/bankc0.cfg:126` restored).

**CORRECTION, same day: the attribution above is wrong and I published it.** The `+11.2%` was NOT
caused by deleting this pin. A control build of the **committed tree with the pin restored** reproduces
the same `322,800,773` interpreted instructions and the same 2.2640% mean, and a third generation in the
original `PORT=port` configuration gives it too. Three runs, one number, three different load levels —
so the regression predates the experiment and the experiment was measured against an already-degraded
baseline.

What actually changed: the committed tree today produces **11,346 `aot_eligible` / 13,820 nodes**, where
the generation that accompanied the 2.0511% baseline reported **12,009 / 14,277**. Comparing the two
manifests, 606 nodes are absent from the current build and **556 of them were `aot_eligible`**, clustered
in `$43`/`$C3` (a LoROM mirror pair, so one physical bank) with `truncated_call_continuation` rising
+134 in `$03` and +48 in `$43`. The current overlay carries **1** `exit_mx*` fact for `bankc3.cfg`
against 1,620 / 1,589 / 665 for `bankc2/c1/c0`. So the loss is missing per-callee exit facts in one bank —
reachability lost, not code misclassified — and it is an *input* difference: none of the passes have any
wall-clock or parallel logic, and no analyzer commit moved (fork reflog stayed at `3dbf8bd`).

Consequences that stand regardless of the cause:

1. The pin question is still unresolved — `c018a3` was never cleanly measured, because the control was
   not a control. It must be re-gated against a freshly re-anchored baseline, not against 2.0511%.
2. The lesson the sweep agents were given ("do not infer staleness from exit facts alone") survives on
   its original grounds — exit facts live in git-ignored `build/` inputs, and this incident is a second
   demonstration that generation inputs are not reproducible. But it must NOT be cited as
   "the pin deletion cost 11%", because it did not.
3. `docs/research/15` and the other briefs that repeat the "+11.2% from a pin" story carry this
   error and need the same correction.

Consequences recorded for the wider `force_lle` sweep (2,438 committed pins, `docs/research/15`):

1. "exit fact exists ⇒ the pin is stale" is **disproved as an inference**, not merely unproven. It
   produced a +11.2% regression on its first application.
2. A pin deletion candidate needs *positive* evidence of harm — capture-attributed interpreted work at
   that PC that no width/`authority_conflict` reason explains — otherwise the verdict is `unproven`.
3. Pin deletions cannot be batched on static grounds and evaluated per-pin: the effects interact, and
   the aggregate can move hard in the wrong direction. One corpus gate per batch, and the batch must be
   small enough that a regression identifies the class, not just the total.
4. This is the third time today that analyzer counts and corpus results disagreed in sign
   (`docs/status/2026-12-05-throughput-and-wram.md` records two). The corpus remains the only gate.
