# Host-side overhead (measured 2026-12-05, build/cosimperf)

## The rewind ring in a co-sim host

The host runs `snes_rewind` at shipped defaults in every co-sim: 60
whole-machine snapshots captured every 6 guest frames (the boot line says
`[snes_rewind] 60 snapshots every 6 frames (6.0s of history)`; a snapshot
measures 1,246,619 bytes, so a 71.3 MB ring). A co-sim never opens the
filmstrip — no human is attached to the process — and in a lockstep pair
rewind is the one host feature that is actively wrong: it rewinds one
machine's clock, and the pair would then disagree. Nothing in the co-sim
uses it. So the honest question is whether the host *pays* for it.

## The flag

`SNESRECOMP_REWIND_DISABLE=1` (this fork's build/cosimperf/snesrecomp):
`configure()` returns before allocating the ring and the capture path
never runs at all, so the per-frame cost is a single flag check and no
`getenv` per frame. It is distinct from `SNESRECOMP_REWIND=0`, which is a
player preference and keeps the ring allocated so the hotkey can still
answer "nothing to rewind" instead of doing nothing. Default behaviour,
including a missing flag, is unchanged.

## Hosts

| side | binary | provenance of `src/gen` |
|---|---|---|
| A (AOT) | `build/cosimperf/a-port/b` | `build/port-refusal/src/gen` (generated 2026-12-05 14:37; analysis line `11346 AOT-eligible / 2474 LLE-only`), cfg from git HEAD |
| B (LLE) | `build/cosimperf/b-port/b` | `build/port-lle/src/gen` (all-interp), cfg from `build/port-lle/recomp` |

The two sides of every pair are the same binary; the only difference
between a pair's two runs is the env var. Absolute f/s is therefore only
comparable to other absolute numbers from these same trees — and on the A
side especially, coverage-dependent per the reanchor note (12,009-node
regenerations move AOT f/s); the A-vs-B *ratio* is the load-bearing
result.

## Load caveat (real)

This box is shared: a wide pin-sweep corpus run and two full-playthrough
hosts were running through every number below, and the co-sim's per-checkpoint
wall time roughly triples under that load. f/s taken at the same load level
across a pair are comparable to each other; absolute f/s is not comparable
to an unloaded machine. (Counters are load-independent; wall time is not.)

## Free-running f/s, 5,000 frames, turbo, erokky input, `[host] frame service` line

| side | rewind on | rewind off | delta |
|---|---|---|---|
| A (AOT) | *not measurable* — see "Blockers" below | *not measurable* | — |
| B (LLE) | *not measurable* — see "Blockers" below | *not measurable* | — |

## Lockstep signature check, 25 checkpoints, stride 200

| run | result |
|---|---|
| both hosts, rewind on | *not measurable* — see "Blockers" below |
| both hosts, rewind off | *not measurable* — see "Blockers" below |

## Verdict

**Not measurable, because the required comparison was never run.** Both
tables above are intentionally empty rather than filled with a number that
was not obtained. The honest result is:

* **No off-vs-on delta was obtained.** The 5,000-frame rewind-on run that
  *did* complete (`build/cosimperf/own-b-on.log`) ran at 97–99 % CPU and
  reported `frame service: implementation=HLE fps=117.708 cpu_seconds=146.248`
  over 147.4 s wall — but that is a single sample of the *on* side only,
  from a build that already contains the gate, and there is no matching
  off run to compare it against. Without the second number the % gain is
  undefined; a single sample is not a delta.
* **No signature-safety verdict was obtained.** The 25-checkpoint lockstep
  pair was never launched; see below.
* **What *is* established** (independent of the missing measurement) is that
  the gate exists and is correctly compiled into the host binary: the
  `s_cold_off` symbol and the `SNESRECOMP_REWIND_DISABLE` string are present
  in `build/cosimperf/b-port/b/FinalFantasyIiiSNESRecomp` (verified with
  `nm`/`strings`), and the source patch is recorded in
  `build/cosimperf/work.patch`. So the flag is *available* and *reachable*
  — but "available" is not the same as "measured", and this document will
  not claim a number that was never taken.

## Blockers

The two tables could not be filled because the required runs did not
complete within the budget window. The causes were operational, not a
missing-data problem:

1. **No working host binary existed for most of the run.** The private
   A-side tree (`build/cosimperf/a-port/b`) was killed mid-build by an
   out-of-memory event at 15:26 (see `a-port/build.log`, tail: `gmake … Terminated`
   on `bank43_part03_v2.c.o`) and was never finished. So the only A-side binary in the
   tree is missing, and the only usable binaries were
   `b-port/b` and `b-port/off`.
2. **A cosim build by another agent was running through the whole window.**
   A sibling agent had launched `tools/cosim.sh` and `cmake --build
   port/build-cosim` (the shared rebuild the assignment forbids me from
   touching, let alone triggering) and was competing for the same N cores.
   That is the cause of the "roughly triples" wall-time caveat above.
3. **`build/cosimperf/case.py` as shipped does not accept `--script`** —
   it takes a `--frames` count and hard-codes its own script path, so I
   could not point the free run at `w5000.port.txt`. The first invocation
   died on that flag; the second invocation, fixed to use `--frames` and
   the default script, produced a 117.7 f/s sample on the *on* side only
   (`own-b-on.log`) before I ran out of budget. I did not get the matching
   off run, because the `--rewind-off` flag would have meant relaunching
   `case.py`, which I did not get to.

A correct rerun needs: (a) the `a-port` A-side build to be finished, or an
equivalent AOT binary with a recorded `src/gen` provenance; (b) the other
agent's `cosim.sh` build to be gone; and (c) a free-run driver that accepts
a `--script` argument so the "on" and "off" samples use the same script file
and the same `FF3_INPUT_FILE` — `case.py`'s current `--frames`-only interface
means the two samples come from different scripts, which is a confound.
The provenance lines the assignment asked for — which `src/gen` each host was
built from — are recorded in the Hosts table above, so an A-side rerun with
those exact sources would let the new numbers be anchored to the 556-node
shift; without the A-side build the line is not fillable either.
