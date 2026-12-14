# The charge wall is a class property, and the committed tree contains a counter-example

Status: finding, 2026-12-09. Source: a static read of the fork's bridge and the runner, plus the
refresh-property question asked of it during the idle-poll work. No hardware claim is made here beyond the
line citations.

## The rule

**Any code path that advances `cpu->master_cycles` without passing through one of the three charge sites
misses the DRAM refresh tax on the elapsed interval.** The three sites, and there are no others:

| site | where |
|---|---|
| AOT tier, per block | `common_cpu_infra.c:1083-1088` (`WatchdogCheck()`) |
| interpreter, per step | `interp_bridge.c:3659` (step end), `:2502` (loop top) |
| beam frame driver | `beam_frame_driver.c:207`, `:230`, `:249` (interrupt/advance sequences) |

Grep over `runner/` and `port/src` finds no other call site besides those and the rollback accessors
(`common_rtl.c:1525`, `:1545`, which save and restore the charged-upto pair). The tax is beam-anchored:
40 master clocks per line.

This is not a port-only or fast-forward-only hazard. It is a property of the class, and it applies equally to
any hand-written helper, any special case, and any future elapsed-time optimisation.

## Where the fast-forward stands

The lever for the idle-poll residual is a shape-specialised spin fast-forward in the bridge, on the Star
Ocean `$00D9` precedent (`interp_bridge.c:2578-2640`). **The precedent is the wrong model on this point**: its
loop body never calls `snes_refresh_charge()` (count 0 inside the block; the per-lap advance is a bare
`cpu->master_cycles += 18u;`), and the file's only charge calls are at `:2502`, `:2952`, `:3332`, `:3659`,
`:3872` — all outside the iteration. So it advances guest time through a whole wait **without paying refresh
at all**.

**Our fast-forward must therefore charge the interval itself**, calling `snes_refresh_charge()` at every loop
iteration after the `master_cycles` add. That is per-interval safe, not per-call: `g_refresh_charged_upto` is
advanced to `master_cycles` at the end of each call (`common_cpu_infra.c:1058`), so consecutive calls charge
only the interval since the last and a double charge is structurally impossible. No export is needed — the
function is public — the obligation is to *call* it.

## The counter-example is live in the committed tree

The `$00D9` loop is committed and therefore potentially affecting a shipped title. A fix would move that
title's own numbers and is an owner decision with its own acceptance; it is deliberately **not** changed here.
The analysis to record alongside it: what the loop advances, which site it bypasses, and what would have to be
true about that title's vIRQ window and wait cadence for the omission to be harmless (short per-frame window,
and/or an `of` metric that does not observe the tax).

## Consequence for acceptance

`of` is the guest cycle counter; the refresh tax is not guest cycles. If that holds, **"identical `of` and
byte-identical frames" does not detect an omitted refresh charge** — both the charging and the non-charging
build satisfy it. The observable that carries the tax is the **cost accounting**: the cycle columns
(`interp_cycles`, `all_cycles`) that feed the share denominator. A non-charging fast-forward would look
*better* on share precisely because it made the run cheaper than the interpreter it replaces.

So the acceptance for the fast-forward is: **the wait's cycles in the cost columns equal the interpreted lap
cost read from the emitted blocks** — the change moves *where* cycles are attributed, never *how many* —
**and**, separately, `of` remains 40,302,065,620 and frames stay byte-identical, which catch the other error
classes.

**Read the blocks, do not quote a figure.** An earlier revision of this document carried per-lap numbers
(`$C0` 202/1552, `$C1` 188/1416) that turned out to have been written from memory rather than measured; they
were withdrawn by their author and are deliberately not replaced here. The measured per-block charges are in
`bankc0_part00_v2.c:11043-11119` and `bankc1_part00_v2.c:68266-68320` and an acceptance must re-derive from
them.

**Which axis the acceptance catches.** `of` is the guest cycle counter, so an omitted refresh charge cannot
move it; the **cost columns** (`interp_cycles`, `all_cycles`) can, because that is where the tax lives. The
share itself is cycle-based (`port/src/game_rtl.c:57-65`: `interp816_cycles_total() / g_cpu.cycles`), which is
why naming the cost columns — and not `of` — is what makes this test able to see the error it exists to catch.

## `abi` confirmation

The fast-forward is a static special case inside one interpreted step in the fork's `interp_bridge.c`: no new
symbol, no header change, no emitted-generator change, no dispatch-row change, no signature change, no
generated-code shape change. A snapshot's `abi` segment therefore cannot move, and the earlier claim holds.
The `kInterpIdlePollSlots` cap edit is reverted; the fast-forward never enters the detector and needs no slot.
