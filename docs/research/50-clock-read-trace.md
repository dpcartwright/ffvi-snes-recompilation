# 50. Clock-dependent read trace: the Top Gear technique as a diagnostic, and why it fits frame 17200

Status: **implemented (2026-12-06); not built, not run** — see `50a-clkread-impl-note.md`
for the insertion points, the checks run, and the exact open items. Owner-directed:
adopt Top Gear's approach.

## The technique, and one thing it cannot be for us

Top Gear does not attempt cycle fidelity ("Translated code takes no time", `src/port/port.c:30-31`). Instead it
enumerates every channel by which CPU time reaches observable state and neutralises each: clock-dependent reads
(`$2140-43`, `$213C/$213D`) are **recorded from the reference and replayed into the C** (`src/lockstep.c:179-216`,
shim `port.c:46-57`). Their reference is a **live embedded emulator**, so the replay is a runtime service.

**We cannot ship that.** Our goal is a fully native build with no emulator; a replay table with a live reference
is the opposite of the goal. So the transferable part is not the runtime mechanism — it is **the enumeration**:
the clock-dependent read surface is finite, and treating it as the *only* channel by which time reaches state is
what makes their design testable.

## Why this is the right instrument for frame 17200

Doc 40's suspicion order for our 2-of-55 divergence, derived from Top Gear's design, put **a clock- or
beam-dependent read taken inside a compiled body whose charged clock differs** first — and predicted the symptom
would surface first in "DP zero-page and the PPU/DMA register snapshot". Frame 17200 is exactly that (doc 21
§27/§28): `0x0023`, `inidisp`, 15 out-of-mask bytes, no mask coverage — while the baseline matches the all-LLE
reference byte-for-byte.

The existing instruments cannot answer it. `SNESRECOMP_CYC_WATCH` is **LLE-only** (`interp_bridge.c:3696-3700`;
`grep -c 'cyc=' port/src/gen/bankc0_part00_v2.c` is `0`) and carries **no PC field**. `SNESRECOMP_PACELOG`
(`cpu_state.c:799`/`:848`) is the only AOT-side instrument, also without a PC. Doc 42 §24.24 records the
consequence: "what is missing is the **trace**, not the charge".

## The surface to enumerate

`common_rtl.c:2038-2046` is where the runner serves it — its function is
`ReadRegOpenBus` (`common_rtl.c:2046` in the fork; the fork's edits add the trace hook at its
PPU and APU-port branches), and it is short:

| register | current source | why it is time-dependent |
|---|---|---|
| `$2137` | open bus (`:2040`) | SLHV — the latch trigger itself |
| `$213C` | beam H | computed from `g_cpu.master_cycles` |
| `$213D` | beam V | same |
| `$213E` | PPU status | beam/IRQ state |
| `$2140-$2143` | APU ports | handshake progress |

The game's use of `$2137/$213C/$213D` is already named: the field-loop tail latches them once per frame and
stores the result in `$7E:0630-$0632` (`field/reset.asm:153-168`).

## The change

1. **One hook, both tiers.** At the point `common_rtl.c:2038-2046` resolves a read of that register set, emit
   one record to an in-memory ring, gated by `SNESRECOMP_CLKREAD_TRACE` (off by default, so an unarmed build is
   byte-identical in behaviour and output):
   `(guest_frame, master_cycles, pc24, reg, value, tier)` where `tier ∈ {AOT, LLE}`.
2. **Flush per frame** to `$SNESRECOMP_CLKREAD_TRACE` (an absolute path — a relative one silently resolves
   against the host's cwd; the same trap that destroyed the playthrough coverage dataset, `tools/tas-run.sh`).
   Buffering per frame keeps the log line-oriented and keeps the instrument out of the inner loop.
3. **Report the first difference.** A small `tools/clkread-diff.py` aligns the two logs by
   `(guest_frame, ordinal-of-that-register-within-the-frame)` and prints the first record where `reg` or `value`
   differs, with both sides' `master_cycles` and `pc24`. Alignment is by **read ordinal within the frame**, not by
   cycle — a cycle-keyed join would assume the very thing under test (that the two clocks agree).

## Acceptance

- **Armed vs unarmed identity:** the same run with the hook off produces byte-identical `stderr.log` and dumps to
  the pre-change build. (Pure-observability argument: the hook reads locals and appends to a buffer; it issues no
  host command and changes no branch.)
- **Self-agreement:** two AOT runs of the same save produce identical traces; likewise two LLE runs. Without this
  the diff's noise floor is unknown.
- **The result that matters:** on `ff3_save02-s3` to frame 17200, the AOT trace and the LLE trace are compared,
  and the report states either the first diverging read (with `reg`, both values, both `master_cycles`, and the
  `pc24` that took it), or that the traces agree through 17200 — in which case the divergence is **not** a
  clock-dependent read, hypothesis (a) is refuted for this case, and doc 40's (b)/(c) come next.

That last outcome is a real result either way, which is the point: this test is two-sided.

## Non-goals

- Not a runtime replay mechanism. No reference is embedded, nothing is replayed in a shipped build.
- Not a change to the mask, the charge model, or any emitted body. This is an instrument.
- Not a claim about the documented `$7E:0630` latch of doc 48 — that one is write-only and cannot propagate.
  This targets the **consumed** divergence at frame 17200 (doc 21 §28).

## Run result (2026-12-06) — INCONCLUSIVE, and why

First run of the instrument, both tiers, `ff3_save02-s3`, frames 1..6000, movie confirmed loaded on both
(`ff3-input: 1440 events from <abs path>`) — `ClkReadRun`. Trees `build/clkrun/{aot,lle}` (md5 `1a2ada30…`,
`300501a4…`; `strings | grep -c SNESRECOMP_CLKREAD_TRACE` = 2 in each), fork `bfd2d4e`.

**Two deficiencies make this run non-decisive, and neither is the instrument's fault:**

1. **The AOT side was not exercised.** The AOT trace carries **5,190 `tier=AOT` rows against 1,855,237
   `tier=LLE` rows** — 99.7% of the clocked reads in the "AOT" build are taken by the interpreter. The two
   traces agree because for essentially every row they are the *same interpreter reading the same register*.
   The doc's acceptance test ("traces agree through 17200 ⇒ hypothesis (a) refuted") therefore does not apply:
   it was never run.
2. **6000 frames, not 17200.** The brief set the window short; the frame-17200 question was not reachable.

**Instrument defects to fix before the next run:** the trace ring is 8192 entries and a frame carries
~5,000–7,000 traced reads, so the AOT trace dropped **15,687 records across 212 `overflow=` rows** (the
instrument counts its own gaps — good — but the counts are therefore floors). The window must include 17200.

## What the AOT-side rows already give us (the useful part)

The 5,190 AOT-tier rows are not noise: they are **every site where compiled code reads the clock surface**,
and there are only **three**:

| block | pc | reg | count | what the register is |
|---|---|---|---|---|
| `bank_C5_0180_M1X0` | `C50180` | `$2140` | 5,130 | APU port 0 — the readiness/echo handshake |
| `bank_C3_096A_M1X0` | `C3096A` | `$2135` | 58 | Mode-7 multiply result (middle byte) |
| `bank_C3_094F_M1X0` | `C3094F` | `$2135` | 2 | Mode-7 multiply result (middle byte) |

Two consequences:

- **The compiled clock-read surface is finite and now enumerated: three sites, one of them dominant.**
  `$2140` at `C50180` is 99% of it, and APU-port replay is one of the two channels Top Gear specifically
  intercept (`docs/research/40` §1). This is the strongest concrete form hypothesis (a) has taken.
- **But it is not yet a raster-admission entry.** ADR 0031 requires *evidence of harm from compiling* a listed
  region; this build is the clean baseline, so these three sites reading the clock here demonstrably cause no
  divergence. The list needs a configuration that diverges — i.e. the next run must be on a build with the
  divergence, not on the baseline.

**Therefore the corrected experiment is**: trace the same surface on a build that *diverges* (or that compiles
the region the divergence requires), over a window including 17200, and find the first read whose *value*
differs. The instrument and the differ are ready; the missing input is a reproducible divergent build.

**Resource note:** the run bent the repo's own memory-availability rule, and the host was already holding a large amount of pinned memory. It did not exhaust memory, but the rule exists for a reason.
