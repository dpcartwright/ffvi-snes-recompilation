# 0033 — Close the interpreted residual by measurement: entry-first roots, authorised dispatches, capture-derived entry widths

Status: **accepted** (2026-12-08; owner veto window per `docs/plan/phases.md` "gates are
self-accepted: the runner runs the gate and reports, the owner can veto") · Deciders: owner (ADR 0002)
Relates to: `docs/research/55-closing-the-interpreted-residual.md` (the strategy and its numbers),
`docs/research/54-external-prior-art-and-corrections.md` (the correction to our own record),
`docs/status/2026-12-08-interpreted-residual-census-and-fixes.md` (the checkpoint),
`docs/research/44-route1-regen-emit-all.md` (the promotion this builds on),
ADR 0031 (phase-3 gate budgeted interpretation), ADR 0029 (capture-derived build inputs).

## Context

The emit=all promotion moved the headline from 29.5984 % to 3.2527 % on the 885,173-frame
playthrough (55-save corpus 45.3262 % → 18.3195 %). What remains had been described in earlier
write-ups as "largely irreducible … deliberate mechanism … at its practical floor".

A live tier-2 census over the whole playthrough, classified against the program's own manifest,
disproves that framing as a property of the machine: of the 350,268,133-instruction residual,
**35.15 % executes at addresses inside no manifest node at all** and **34.30 % executes inside an
`aot_eligible` body that was never entered**. Both are defects with populations, not design facts.
A dedicated mechanism pass then named five causes at file:line, and a capture pass turned one of
them (missing entry width) into an enumerated work list: 574 `call_gap` groups, 3,338,904 hits, of
which 112 groups / 549,494 hits are frame-verified as a width defect alone.

Two errors of method were made and corrected inside the same session, and both are decisions here:

1. **Roots were placed where instructions were counted, not where code is entered.** The largest
   island (`$C12894..$C1297B`, 9.70 % of the residual) is reachable only through an unauthorised
   `jmp` table at `$C1:27B2`; a root at `$C12894` compiled to `lle_only` and recovered nothing.
2. **`port/gen.lock` was not refreshed by `port/tools/regen.sh`.** After a regen it still described
   the previous program, so any provenance read from it — including the measurement harness's
   "program manifest" line — was stale.

## Decision

1. **Measure before ranking.** A lever's value is its measured share of the residual on the
   playthrough axis, cross-checked on the corpus axis. Narrative size ("the idle poll looks big")
   does not rank a lever; `pollreplay.md` measured the entire declared-poll lap set at 4.5417 % of
   the residual with a **0.118 pt** ceiling, and it is therefore ranked last despite being the most
   discussed.
2. **Place roots at entries.** Derive root addresses from the entry graph and the capture
   (`goto_gap`/`call_gap` sites and targets), not from an instruction-count map. A root whose
   address is not reachable in the live `(M,X)` recovers nothing.
3. **Authorise dispatch tables from the manifest's own demands.** Where a body ends on
   `JMP (abs,X)` and the manifest's `static_dispatch` demands enumerate the handlers, add the
   `indirect_dispatch … ptrtail` line in the bank cfg's hand-maintained tail (after
   `# <<< END symbols.toml`, which the regen does not overwrite). The `ptrtail` form is
   value-matched with an interpreter fallback, so a partial capture under-covers and cannot diverge.
4. **Fix entry widths from the capture, not from a default.** Where a frame-verified call-gap target
   is `aot_eligible` in another `(M,X)`, add the missing `entry_mx` as a second `func` line
   (`emit_bank.py:255-266` merges same-address lines into one alias). Do not rely on
   `cfg_loader.py:922`'s `(1,1)` default.
5. **Treat the residual as backlog, not floor.** Public siblings do exact, lockstep-verified
   fast-forward (Thorhax/ChaotixRecompiled) and compile RAM-resident code from images with a
   per-byte write-watch (mstan/nesrecomp, reporting 100.0 % of ROM CPU cycles recompiled). The
   correct standard for "irreducible" is a measurement, and we have one only for the poll.
6. **Gate every change on both axes plus bit-exactness**, and accept a change only when the 885 k
   K=8 ladder keeps `of = 40,302,065,620`; the corpus at a high parallelism setting does not regress; and the co-sim
   against the all-LLE reference agrees.

## Consequences

- `tools/callgap_from_capture.py` gains a fixed `classify()` arity bug (it crashed before emitting
  its report); its report is the standing entry-width work list.
- `port/gen.lock` must be refreshed (`tools/gen-lock.sh`) in the same commit as any program change,
  and, better, as part of the regen rather than after it.
- The census/classification scripts and their reports become the process's evidence base, kept on
  the git-ignored scratch tree, never committed (ROM-derived).
- No role change: this is measurement and model-derived listings; no ROM bytes reach a cloud model, and the outbound-action guard continues to apply to anything it touches.
