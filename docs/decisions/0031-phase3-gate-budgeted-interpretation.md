# 0031 — Phase 3 exit gate: budgeted interpretation with an explicit raster-admission list

Status: **accepted** (owner, 2026-12-06) · Deciders: owner
Relates to: ADR 0001 (multi-target bit-identity), ADR 0002 (per-edition gates), `docs/research/23`
(wasm is a determinism-and-budget property), `docs/research/25` (multi-arch gate at 100k frames),
`docs/research/40` (Top Gear: the raster admission rule), `docs/status/2026-12-06-way-forward.md`.

## Context

The Phase 3 overall exit gate (`docs/plan/phases.md:63-66`) requires **zero 65816 instructions
executed by the interpreter** over a full playthrough, with the interpreter linked only as a
fail-loud safety net.

Three measured facts make that gate the wrong one to block on:

1. **wasm does not require it.** `docs/research/23` §1: wasm reliability is a *determinism-and-budget*
   property, not a coverage property — the interpreter is C, compiles to wasm32 and runs there.
   `docs/research/25` measures the multi-architecture gate passing at 100,000 frames / 166
   checkpoints with **x86 == wasm32 == ARM64 bit-identical and the interpreter live**, at
   ≈8 ms/frame against the 12 ms wasm budget.
2. **It is blocked on one bug.** The zero gate cannot be met while the reduced builds diverge on
   2 of 55 saves; that divergence is unattributed and its source tree no longer exists on disk.
3. **A precedent exists for the alternative.** `docs/research/40`: the Top Gear PC port compiles a
   stage **only if its writes do not depend on the write's dot**, and leaves the dot-critical stage
   interpreted by rule, calling it from the compiled code. That is a *policy*, not a failure.

## Decision

1. **The Phase 3 exit gate is budgeted interpretation, not zero.** It becomes, all measured on the
   full-playthrough replay and **per edition** (ADR 0002):
   - **zero co-sim divergences** and a snesref match at the checkpoints — unchanged;
   - **frame budget met**: ≤ 4 ms/frame native on the build host, ≤ 12 ms/frame wasm — unchanged
     (`phases.md:10-11`, `:61`);
   - **the interpreted share is reported per build** and must fit the budget. The ceiling is
     *derived by measurement, never assumed*: the only measurement on record is ≈8 ms/frame wasm at
     2.26% interpreted, i.e. roughly 1.5× headroom at that point, and it must be re-measured against
     each build that changes the share.
2. **The interpreted set is explicit and justified — the raster-admission list.** Guest regions whose
   observable behaviour depends on raster/beam position may be declared interpreted **by rule**. The
   mechanism already exists: a `force_lle` pin in the region config is exactly "this code stays
   interpreted". The list is therefore a **curated, documented subset of `force_lle` pins**, held as a
   build input and reviewed like code. Each entry must carry:
   - the region, and the reason it is raster/beam-dependent;
   - the co-sim evidence that including it removes the divergence it accounts for;
   - its measured cost against the frame budget.
   An entry without evidence of harm from compiling it does not belong on the list (the campaign has
   already regressed the corpus once by deleting an unpinned pin on a static argument alone —
   `docs/research/21` §29).
3. **Zero interpreted remains the aspirational end state**, pursued opportunistically and reported,
   but it no longer blocks Phase 4 or Phase 5.
4. **The interpreter is a declared, bounded component**, not a safety net: it runs the regions on the
   list and nothing else. Any interpreted instruction *off* the list is still a bug to fix.

## Consequences

- **The frame-17200 divergence is defused by construction** if the region it depends on is admitted
  to the list: an interpreted region is the reference, so it cannot diverge from it. The divergence
  stops being a blocker and becomes a *list candidate* — which is testable with the `SNESRECOMP_FORCE_LLE`
  instrument already verified for this corpus.
- **The product claim changes wording**: "all game code runs as AOT-compiled native C" becomes "all
  game code runs native except a documented, bounded set of raster-critical regions". This is the
  honest claim and it is what the Top Gear precedent supports.
- **The 2026-12-05 freeze loses one of its two reasons.** `phases.md:19-22` paused Phases 4 and 5
  "until the Phase 3 zero-interpreter gate is met"; that gate is now met by budget. The *other*
  reason stands and is untouched by this ADR: the one-binary/two-cartridge shape rests on framework
  machinery `CONTENT_VARIANTS.md` marks deprecated, and Enhanced cannot boot today
  (`docs/status/2026-12-05-phase4-readiness.md`). Phase 4 restarts when that is settled by its own ADR,
  not by this one.
- **The list is an output of measurement, not a guess.** Enumeration is done with the force-LLE
  bisector, and every entry is gated by the two verification habits adopted this session
  (dead-register poisoning; a 30-frame exact picture-hash window for any coverage change).
- Distribution and licensing are unchanged: the list names generated regions, holds no ROM material.

## Alternatives considered

- **Keep zero as the gate.** Rejected: unbounded on a single unattributed bug, and unnecessary for the
  wasm requirement (fact 1).
- **Budget only, no written list.** Rejected: leaves an open-ended hunt where the decision calls for a
  finite, documented, testable set.
- **Adopt the Top Gear *implementation* (hand-port + embedded emulator + read-replay).** Rejected:
  their deliverable keeps a live reference by design, and the registry/contract model does not scale to
  13,820 generated nodes (`docs/research/40`). Their *diagnosis* and admission rule are adopted; their
  architecture is not.
