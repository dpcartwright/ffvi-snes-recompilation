# The verdict: the residual is legitimately interpreted, and the bridge side has no lever left

Status: conclusion, 2026-12-09. This closes the "drive the interpreted share to zero" question for the
current architecture. Sources: a static read of the fork's `interp_bridge.c` (lines cited inline),
ConfigTail's analyzer-side gate analysis, ArrivalCensus's kind stratification, and the iter4 production
measurement.

## The question

iter4 is live with interpreted share **1.5657 %** (down from 1.7918 %). The residual is **87.65 % kind (c)**:
a PC *inside* an `aot_eligible` extent, reached mid-body — overwhelmingly the declared idle-poll wait laps.
Three levers were proposed and all three are now closed by reading rather than by building:

| lever | verdict | why |
|---|---|---|
| declare the loop **heads** (`$0564`/`$1A24`) | inert | the replay cannot fire from a compiled entry at all |
| **spin fast-forward** in the bridge | impossible to do honestly | the share is **cycle**-based, so charging the wait's own cycles cannot lower it, and charging less would be a lie |
| relax the **compiled-resume veto** | correctness-critical | it is the divergence fix for this game |

## The arithmetic forecloses it, independently of the veto

`port/src/game_rtl.c:57-65` defines the share as `interp816_cycles_total() / g_cpu.cycles` — **cycles, not
instructions or steps**. A fast-forward that charges the wait's cycles honestly therefore **cannot lower the
share**; one that charges fewer cycles would make the run cheaper than the interpreter it replaces, which is
the forbidden direction. For a pure timer wait the guest's cycles *are* the wait's duration, so the only way
to reduce them is to change what the guest waits for or to exit the wait early — a cheat.

So there are **two independent reasons** the bridge side is exhausted, and they agree: the arithmetic forbids
an honest reduction, and the veto's beam-sync history (frame 10,669) shows what a dishonest one does to guest
timing. The metric question — "which axis does the headline track?" — is dissolved rather than answered: on
the axis that counts, this change has nowhere to win.

## Why the veto exists, in the repo's own words

`interp_bridge.c:273-279` is explicit that a resumed compiled lap is **wrong, not slow**. On branch `ffvi/dev`
the same comment names the incident:

> A resumed compiled lap spun to the deadline with the beam synced lazily instead, so the line's HDMA and
> refresh stalls landed on other instructions and the run parted from the interpreted one (**FF III hour TAS,
> frame 10,669: resume at the WaitVblank beq**).

So this is *this game's* history, not another title's, and the failure mode is beam-sync divergence: a compiled
lap spins to the deadline while the beam is synced lazily, so a line's HDMA and refresh stalls land on the
wrong instructions.

**No device answers either wait.** The `$C00564` spin polls a flag at `$0055+D` set by the field-interrupt
(NMI) handler; the `$C11A24` instance polls `$0047+D`, same family, same NMI path. There is therefore no
per-poll distinction to exploit — unlike the `$2140` sound-ack polls, which *are* device polls and have their
own replay path (`:2903`, `:2935`). A timer-relaxed lap is still a wrong-beam lap.

## The veto keeps the laps interpreted; the replay exploits that

**Corrected framing** — an earlier revision said the veto is *why the replay is possible*, which overclaims.
The accurate statement: **the veto is why the wait's laps run interpreted at all, and the replay exploits that
independently.** The veto does not enable the replay machinery; it keeps the laps in the tier the machinery
observes.

The veto keeps the **interpreter loop** the owner of the lap. Remove it and the resume-into-compiled path
(`:3526`) fires at `0566`/`0568`/`1A26`/`1A28`; the run has left the loop, and the compiled body's only exit
from a mid-lap resume is its deadline check, which yields `UNWIND` (`:1771`, `:4902-4906`) from a caller frame
it has already half-consumed — the body re-enters mid-lap without its entry book-keeping (`:3543
aot_frame_note` exists for exactly that repair).

So the residual is not an inefficiency; it is the price of the interpreted tier being the oracle. The veto's
own source comment is what carries the divergence argument — **it is a documented reproduction, and the floor
does not require it to be re-verified by experiment**, least of all by a short boot that cannot reach frame
10,669.

## The floor, stated

- The **bridge/host side** has **no remaining lever** on this class. The two candidates collapse to no-op or
  divergence, and the veto cannot be relaxed without reintroducing a reproduced beam-sync divergence.
- **A config-side lever does remain, and it is small and unquantified**: 9 of 9 inbound edges to `$C0:0564` are
  `direct_call` with `aot_exact` resolution, so the LLE-only interior-PC variants are a width-*evidence* gap
  rather than a dispatch gap. A committed `entry_mx` row for `$C0:0564` therefore promotes M0X0/M0X1/M1X1 nodes
  to AOT without touching the veto, the bridge, the declarations, the fork, the pin, the fingerprints or the
  `abi` segment. The honest expectation is bounded: the capture attributes the wait's cost to **M1X0 only**, so
  movement on the headline may be small or zero, and a flat screen closes it as a result. Being measured as
  `entry_mx` promotion, not asserted as a win.
- **A counterfactual to measure "veto off" was considered and is withdrawn**: the veto is not env-gated
  (`bridge_in_idle_poll_lap` inside `interp_bridge.c:3527`), so it needs a fork edit and a rebuild; and the
  divergence it guards against is documented at TAS frame 10,669, which a short boot could not reach.
  `SNESRECOMP_NO_POLLGATE`/`s_poll_gate` (`:2475-2484`, consumed `:3116`) gates the cooperative-loop **yield**
  and has nothing to do with the veto — an earlier note of ours conflated the two.

- The larger remaining lever is on the **recompiler's side**: a **deadline-aware wait intrinsic** — the recompiler
  recognising the guest's wait pattern *in the program* and emitting it as a call to an intrinsic that spins
  to the deadline, exactly what the fast-forward was approximating but as a program-level construct, with no
  veto removal and no fork ABI change.
- It is **not** a cheap flag, but it is cheaper than it first looks. The **runtime surface already exists and
  is public** in the fork's `interp_bridge.h` — `interp_bridge_set_lle_resume_pc`,
  `interp_bridge_lle_master_deadline_reached`, `interp_bridge_add_pre_opcode_hook` — so this is **one cfg line
  plus a port body** on the runtime side, *not* a fork commit. What is genuinely missing is the **emission**:
  the generated program does not call the intrinsic today, so a recompiler change is still required to
  recognise the wait pattern and emit it. Cost shape: emission change + port body, against a veto removal that
  is off the table.

## What this means for the two goals

- **Reducing the interpreted share**: the bridge-side well is dry. Any further reduction of this class is
  recompiler work, and the class is 87.65 % of a residual that is itself 1.5657 % of the playthrough — so the
  remaining upside is a second-order fraction, and it should be priced against a recompiler change before
  anyone starts.
- **Human-readable, modifiable C**: unaffected and unblocked. The `hle_func` mechanism is proven end to end,
  its addressable ceiling is measured at 2.57 % of segment 1 with opcode-verified call sites, and the
  readable-C goal is driven by the `hle_func`/ABI route rather than by this residual. P2/P3 proceed on their
  own evidence.
