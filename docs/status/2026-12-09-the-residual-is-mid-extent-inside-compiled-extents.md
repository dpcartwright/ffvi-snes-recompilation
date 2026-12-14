# The residual is mid-extent: 87-95 % of it sits inside `aot_eligible` extents, reached mid-body

Measured 2026-12-09 across two capture windows.
This is the P1 answer, and it bounds every other lever in the plan.

## What the census measured

Per-PC classification of the interpreted residual, from the tier-2 capture's own records where they exist
and from manifest inbound demand edges otherwise.

| window | total | (c) mid-extent | no node | (b) measured | (a) entry | (c) tail | (c) measured goto_gap | a+b hle-addressable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| opening (segment 1) | 187,968,861 cyc | **87.65 %** | 5.20 % | — | — | — | 0.00 % | — |
| whole playthrough | 434,478,171 cyc | **95.31 %** | 1.45 % | 1.09 % | 1.01 % | 1.00 % | 0.07 % | **2.16 %** |

Kind (c) means: **a PC inside an `aot_eligible` extent, arrived mid-body by branch/fall-through.** That is
where the residual lives. In the whole-playthrough window the `hle_func`-addressable classes (a compiled
caller + b interpreter `JSR`/`JSL`/`JSR(abs,X)`) total 9,385,310 cycles = **2.16 %**.

Two structural facts make this trustworthy rather than a sampling artifact:

- **The capture can only record two arrival kinds.** `call_gap` (class b) records `$20`/`$FC`/`$22` call
  opcodes; `goto_gap` (class c, *indirect* only) records `$6C`/`$7C`/`$DC` because
  `interp_bridge.c:3786` records only `jump_abs_indirect`/`jump_far_abs_indirect`/`jump_indirect_x`. A
  direct `JMP` (`$4C`), a `JML` (`$5C`), a branch, or a fall-through leaves **no record at all**.
- Therefore measured-basis is **1.05 % (opening) / 1.17 % (playthrough) of cost cycles** — the floor of what
  a capture can say per-PC. Everything else is inferred from inbound demand edges and position within node
  extents, and is labelled as such.
- The two windows agree in shape (the 20k smoke capture gives c-inferred 81.5 %, b-measured 0.75 %), and
  `costs[]` sums exactly to the run's `interp-stats` line in both windows, so `costs[]` is the complete
  residual population.

## The mechanism the census names

The whole-playthrough aggregate is dominated by mid-extent idle-poll work: `$C0:0568` (17,796,597 cycles)
and `$C0:0566` (17,515,629) — the two wait-loop PCs already declared in `port/src/game_rtl.c:201-207`. The
report's explanation is the important part: that cost **"scales with the compiled-set's jump-continuation
choices on the AOT path, i.e. more AOT-jumping to the poll means more interpreted iterations."** If that
holds up under direct evidence, this class is a *pacing/continuation* problem, not an uncompiled-code
problem, and the lever is the host-side poll fast-forward rather than another config row.

WRAM (`$7E`/`$7F`) is 8,964,865 cycles — 4.77 % of the opening window, 2.06 % of the playthrough window,
identical in absolute terms on both, because the bridge snapshots those routine interiors by entry only and
records no arrival kind. `unknown_no_node` (5.20 % of opening) overlaps it heavily and is kept as its own
honest bucket.

## What this does and does not say about `hle_func`

The `hle_func_effective` column is a **per-PC** verdict and must not be read as a per-routine one.
`hle_func` acts on a routine's **entry** (`hle_func <pc16> <name>` forces all four M/X variants at that PC
and rewires generated tail-call sites to it); a routine whose entry is reached by `JSR` is therefore
replaceable in full, interior wait loop included, even though every one of its interior PCs shows
`hle_func_effective = 0`. The census's 2.16 % figure is the share of *PCs* that are hle-addressable, not the
share of *routines*, and the two differ exactly where a called routine spends its time in an interior loop.

Resolving that is the open question, and it is assigned: a routine-level rollup that aggregates the TSVs by
owning routine and classifies each **entry's** arrival class, so the decision table is per routine and the
WaitVblank port's reachability is settled by evidence rather than assumption.

## Consequences for the plan

- **Hand-porting is bounded until the rollup says otherwise.** If hot routines' entries are class (a)/(b),
  `hle_func` still covers them and P3 stands; if their entries are only reachable through (c), the lever for
  that shape is *compiling the continuation* or the poll fast-forward, and P3's ceiling is near 2 %.
- **The mid-extent class is the real target**: why does an `aot_eligible` extent contain interpreted interior
  PCs at all? That is the `truncated_call_continuation` / continuation-decision question already recorded in
  `docs/research/13` and the Phase 3 incident notes, and it is now the largest single line item in the plan.
- **The pace lever gains support**: the idle-poll class is the top of the playthrough aggregate, and the
  report's continuation-scaling explanation, if confirmed, makes it a schedule fix rather than a compile fix.

Identity: opening capture and playthrough capture are different generated programs and are never mixed
(opening `…p2500388_s1.json`; playthrough aggregate identity `cabec55f…` / `5dede0b5…` / 13,820 nodes); the
census takes its identity from the capture's own `identity` block, not a later on-disk hash. ROM sha256
`10eccc5d2fab…`.
