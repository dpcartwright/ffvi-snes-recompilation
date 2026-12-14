# `hle_func` is proven end to end: the recipe, the return contract, and the ABI hazard

Measured 2026-12-09. This is the enabling step for the plan's P3 (hand-port hot routines), and it removes
the last unknown between "we know which routines are hot" and "we can replace one".

## The mechanism, verified at each stage

A `hle_func <pc16> <c_name>` line in a bank config, placed **outside** the generated block, is:

- parsed identically by **both** implementations — `recompiler/v2/cfg_loader.py:469-487` and the Rust
  analyzer `recompiler-rs/src/cfg.rs:367-381`;
- emitted by `emit_function.py:736-754` as a **forwarding stub with no pop and no charge**, and by
  `program_emit.py:698-728` as **all four M/X variants forced plus a dispatch row**.

Applied as `hle_func c62b HleDelegCall` to target `$C0:C62B`, the effects were exactly those: the dispatch
row went from `{ 0xC0C62Bu, { NULL x4 } }` to all four `M0X0/M0X1/M1X0/M1X1` entries; four stubs appeared at
`$C0:C62B` **and at the `$00` mirror**; and **generated tail-call sites were rewired from
`interp_tier_dispatch_tail` to `sub_C0C62B_M1X0(cpu)`**. That last effect matters beyond this test: it is the
mechanism by which a compiled caller's tail arrival can stop entering the interpreter.

`$C0:C62B` itself is a tiny LLE-only node (`direct_call`/`direct_tail_call` demands in manifest
`b8926465…`) worth 1,164,468 interpreted cycles in the 55-capture corpus; the ROM chain is
`LDA $4A; BEQ; LDA $59; BEQ…`.

## Acceptance: byte-identical replay, earned directly

`tools/cosim.sh` did **not** pass — it aborts in its `gen.lock` pre-flight — so acceptance was earned by a
stronger, more direct route: two 60 s boot replays, one per binary, frames compared by guest `crc32_wram`.
**0 of 3,501 common frames differ, with no first-difference.** Tier-2 capture by executable digest then
showed the routine has *no* interpreted cost row in the base and exactly one (4 ins / 12 cycles, M1X0) in
the HLE binary — that row is the **delegation charge**, and a real `WaitVblank` reimplementation removes it
rather than moving it.

Build identity: base `d7e23739…` (program `b8926465…`, 4,360 nodes, regeneration reproduces byte-for-byte),
candidate `1b066665…` (program `46057977…`). Regen 30 s; builds 254 s and 1 s.

## Two hazards worth carrying forward

1. **The `funcs.h` / variant-call hazard is real, confirmed on a live node.** The `void` alias is defined
   *and* all four typed variants are **declared**, but only the alias and `M1X0` are **defined** — so an HLE
   helper that calls a typed variant for another mode link-fails. This is exactly the ladder stage 3 problem
   ("`funcs.h` declares five forms, `gen/` defines one ⇒ variant calls link-fail"), now with a concrete
   reproduction.
2. **The return contract is under-documented.** `interp_tier_run_call_frame` returns 1..3 as SKIP_N, and the
   arithmetic `return _r-1` is correct — **but `RECOMP_RETURN_LLE_UNWIND_BASE` (0x40000000) must be passed
   through, not decremented.** An HLE helper that treats every return as a small SKIP_N will corrupt the
   unwind path.

## What it unlocks, and what it does not

- **P3 is unblocked**: there is now a working recipe — parse, emit, dispatch, tail-rewire, return contract,
  build, and a byte-identical acceptance method.
- **P4's arrival door is partly solved**: compiled callers' tail arrivals can be rewired into compiled code.
  The interpreter's own `JMP`/`JML`/branch/fall-through arrivals still go through `interp_tier_dispatch_tail`
  and are untouched by this mechanism, so the known gap stands.
- **Reproducibility, for this tree, is closed**: the base regenerates byte-for-byte to program `b8926465…`
  with 4,360 nodes, matching the digest recorded earlier. The 114-of-404 divergence belongs to a sibling
  worktree, not here.
- **The next step is a real port, not another stub**: replace `WaitVblank` (`$C00564`, and its `$C11A24`
  instance) with hand-written C that actually performs the wait, then measure the 885k share and the corpus.

Tree state: restored (`port/recomp/bankc0.cfg`, `port/src/gen_stubs.c` checked out; `port/src/gen`
regenerated pristine). Artifacts, patches, helper, pinned binaries and logs are under the probe build dir.
The pre-existing `port/src/game_rtl.c` modification belongs to a parallel investigation.
