# 21 — Declared idle polls across the 55-save corpus, with the interpreted-step denominator

Run: `SNESRECOMP_IDLE_POLL_STATS=1 tools/save-corpus-run.sh build/port-refusal/build build/saverun/v3corpus build/saves/corpus 16`
(launcher PID 1073741833, coordinator 26604; 16 workers, 16 emulator processes at peak, no other
build run, with memory headroom the whole way; `build/memwatch.log` stayed `ok` at every sample, swap 0%, no CRIT).

## Headline 1 — the control check: the instrumentation did NOT change the run

`tools/corpus-summary.py build/saverun/v3corpus/summary.tsv build/saverun/ctrl/summary.tsv`:

    build/saverun/v3corpus: 55 saves, mean 2.2640% interpreted, cycle-weighted 2.2587%, interpreted insns 322,800,773
    baseline build/saverun/ctrl: 55 saves, mean 2.2640%
    shared 55: mean 2.2640% -> 2.2640% (+0.0000 points); cycle-weighted 2.2587% -> 2.2587%; interpreted insns 322,800,773 -> 322,800,773 (+0.0%)
      no save regresses

So `SNESRECOMP_IDLE_POLL_STATS=1` is free at the corpus level. Two independent confirmations
beyond the summary: every poll block in `build/saverun/v3corpus/*/stderr.log` says `declines=0`
(316 non-zero-step rows, 14 zero-step rows), and the per-frame cycle trace `fclk.txt` for one
save is byte-identical to `build/saverun/ctrl/ff3_save01-s1/fclk.txt` (19,999 lines, `cmp` clean).
Anything below is therefore a description of the committed state, not an artifact of the probe.

## Headline 2 — nothing is refused; the remaining interpreted cost is never even *seen* by the replay gate

Across all 55 saves, **0 declines and 0 recorded refusal reasons** on all 6 declared polls.
The instrumented gate is in `build/port-refusal/snesrecomp/runner/src/snes/interp_bridge.c`;
the reasons it could name (`no-deadline`, `repeats-below-threshold`, `period-out-of-range`,
`irq-armed-or-i-clear`, `hdma-into-wram-port`, `no-poll-pc-in-cycle`, …) never fire even once.

| PC | class | steps_interpreted (corpus) | laps_saved | guest_cycles_saved | % of corpus total (322,800,773) |
|---|---|---:|---:|---:|---:|
| `$400566` | partial | 24,302,962 | 269,290 | 10,233,020 | 7.53% |
| `$4500A3` | never-engaged | 11,082,775 | 0 | 0 | 3.43% |
| `$411A26` | never-engaged | 1,202,455 | 0 | 0 | 0.37% |
| `$4501B5` | partial | 771,439 | 11,605 | 487,410 | 0.24% |
| `$4506AF` | partial | 291,462 | 540 | 22,680 | 0.09% |
| `$7E7206` | partial | 153,938 | 20,477 | 941,942 | 0.05% |
| **total** | | **37,805,031** | 301,912 | 11,685,052 | **11.71%** |

Classification (per the tool's own reading: `refused` = declines>0, `solved` = laps>0 & steps~0,
`partial` = laps>0 & steps large, `never-engaged` = laps=0 & steps large):

- **`refused`: nothing.** Every PC has `declines=0`, so there is no dominant guard to name and
  no per-reason fix list to work down. That is the point of this run: the earlier
  `declines=0` reading was ambiguous between "never refused" and "never considered"; the
  `steps_interpreted` column shows it is mostly the latter.
- **`solved`: nothing.** No PC has steps≈0; the replay is never free.
- **`partial` — `$400566` (WaitVblank, `$C0:0566`), `$4501B5` / `$4506AF` / `$7E7206`.**
  The replay works on the laps it sees: `guest_cycles_saved` totals 11,685,052 (10.23 M / 487 K /
  23 K / 942 K, plus the two small ones).
  But `$400566` gets 269,290 laps from 24.30 M interpreted steps, i.e. **90 interpreted steps
  per accepted lap on average**, and its per-save ratio is remarkably uniform (87–117 steps/lap; e.g.
  `ff3_save01-s1` 350,000/3,020, `ff6save26Perfect_EbotsRock-s1` 953,771/13,614). The
  instrumented step counter (`interp_bridge.c:4062-4064`, `idle_poll_step_slot`) is a
  step-per-step increment over the same 64-slot ring the replay gate reads, so 101 steps
  between accepted laps is not a counter artifact — it is **99% of the stepping at the
  WaitVblank never forming the two consecutive stable states that the candidate gate requires
  (interp_bridge.c:3217–3226)**, well inside the 256-step / 32-step period limits. The gate
  simply never sees the state it wants to match, rather than rejecting a state it saw.
- **`never-engaged` — `$4500A3` (sound-driver ACK wait, `$C5:00A3`).** 11,082,775 steps,
  0 laps, 0 cycles saved, **and it is exactly 201,505 steps in every single one of the 55
  saves** — the single most suspicious number in this report. Same for `$4501B5` and
  `$4506AF` at 13,995 / 13,995 / 14,064 / 14,133 per save, while `$400566` varies
  (18 … 1,106,099) and `$411A26` is 0 in 14 of 55 saves.
- **`$411A26` (battle vblank wait, `$C1:1A26`): classified `never-engaged` (laps=0), but with
  a real caveat** — 20,477 laps at `$7E7206` (the same wait in WRAM, which the
  `interp_bridge.c:281-284` comment marks "safe to declare"), and 14/55 saves where it is 0.
  1.20 M steps is only 0.37% of the corpus, so it is the cheapest of the four gap PCs.

## What is waiting, in corpus terms

- `partial` (the four replay-working PCs): **25,519,801 steps = 7.91%** of 322,800,773.
- `never-engaged` (`$4500A3` + `$411A26`): **12,285,230 steps = 3.81%**.
- Combined: **37,805,031 steps = 11.71% of the corpus's 322,800,773 interpreted instructions
  (≈2.01% of the full 2.2640% corpus mean)** sits at a declared poll that the replay gate
  does not act on.

`steps_interpreted` counts interpreted *steps*, while `interp-stats` counts interpreted
*instructions*; the two are the same unit here (interp816 is 1 opcode / 1 step / 1 counted
instruction). One caution: the replay charge loop (`interp_bridge.c:3275-3281`) advances
`cpu->master_cycles` and the beam with no per-step step counter, so the 11.69 M guest cycles
saved by the laps never appear in the 322,800,773. That is why 11.71% is a share of the
*remaining* interpreted count, not of total guest work.

## The `$4500A3` constant is where the next step goes

`$4500A3` is a sound-driver acknowledgement wait (`cmp $2140 / bne`, declared alongside the
other two SPC ACK waits at `port/src/game_rtl.c:195-197`), which means it polls the APU port.
The port read is a volatile read, and every volatile read bumps `s_interp_volatile_read_epoch`
(`interp_bridge.c:715`) — the very term the gate compares between the two candidate
states (`interp_bridge.c:3219-3221`); a device poll is admitted only via the
`device_poll` exception, which requires `poll_reads > 0` in the lap
(`interp_bridge.c:3229-3231`), and that counter is fed only by the *replay* side.
A never-replayed lap can therefore never raise itself: `$4500A3` cannot self-admit.

Two candidate reasons, both cheap to settle and I did not run them (they are the
`refused` / `solved` story of the next phase, and the first is a live-code question, not
a static one):

1. **The step counter counts the poll PC *or its branch* (`interp_bridge.c:293-299`), but not
   the lap.** If the SPC never answers at a fixed 201,505 iterations, we are looking at a
   bounded, idempotent-but-never-answered retry, not a spin. That is a claim about the
   host's SPC port model; it needs a targeted run, not this corpus.
2. **`$4500A3` may be the same code reached through a different bank path each save**, in which
   case the 201,505 is one shared driver executing the same way everywhere — which is
   exactly what the identical `$4501B5` / `$4506AF` values (same driver, different waits)
   also suggest, though those two do manage 11,605 and 540 laps somewhere.

## Parent verification and two corrections (2026-12-05, run re-checked independently)

Re-ran the aggregation and the control myself rather than taking the report:

- **Control confirmed.** `build/saverun/v3corpus` vs `build/saverun/ctrl`: mean 2.2640% → 2.2640%
  (+0.0000), cycle-weighted 2.2587% both, interpreted instructions 322,800,773 → 322,800,773, no save
  regresses. The instrument is observation-safe at corpus scale, which is the claim that had to be
  proven before any of the table below could be trusted.
- **Table confirmed** by `tools/idle_poll_stats.py` on the same logs: `declines = 0` for all six declared
  PCs across 55/55 saves; step/lap/cycle columns reproduce exactly.
- **The 201,505 is literal.** `grep`+`uniq -c` over all 55 logs: 55 × `steps_interpreted=201505` at
  `$4500A3`, no other value. ~10.08 interpreted steps per frame, identical from a boot save to the
  Albrook save. Consistent with a per-frame SPC-port handshake executing a fixed retry count; the
  volatile-read epoch is one of the gate's own state-match terms, so a poll whose cycle contains a
  volatile read cannot self-admit. That makes it a *design* question for the detector, not a bug in it.

**Correction 1 — units.** This section's earlier draft said the 37,805,031 wait steps are "≈2.01 points
of the 2.2640% mean". That is wrong by ~7.6×. 11.71% is a share of interpreted *instructions*. Using the
corpus's own average of 3.545 cycles per interpreted instruction as a proxy, those steps are ≈134.0M of
the 1,144,345,046 interpreted cycles — still 11.71% of interpreted cycles, which converts to
**≈0.265 points** of the 2.2587% cycle-weighted mean, not 2.01.

**Correction 2 — what this means strategically, which the draft left implicit.** Waits are about **12% of
the interpreted gap; ~88% of it is real uncompiled work.** So the tempting reading — "the remaining
2.26% is mostly the metric counting waiting, redefine the gate and it mostly goes away" — is **false**, and
the coverage levers (the decoder live-(M,X) class, the `$C3` exit-fact recovery, the long tail) remain
where the work is. The single largest wait item is `$400566` (WaitVblank) at 24,302,962 steps = 7.53% of
interpreted instructions, classified `partial`: the replay does engage (269,290 laps) but the overwhelming
majority of its stepping never becomes a candidate.

## Files

- `build/saverun/v3corpus-report/idle_poll_table.txt`, `idle_poll_table.json`,
  `idle_poll_sorted.txt` — the three aggregated outputs (tool: `tools/idle_poll_stats.py`,
  55 logs / 55 with dumps, 6 declared PCs, `saves reporting: 55/55`).
- `build/saverun/v3corpus/summary.tsv` + `build/saverun/v3corpus/*/stderr.log` — the run itself.
- No other tree, build, or config was touched; no generation, no `tools/cosim.sh`.

## 7. Parent verification: converting 11.71% of *instructions* into the headline's *cycles*

The table above is a share of interpreted **instructions**; the project's headline metric
(2.2587%) is weighted by interpreted **guest cycles**, so the two are not interchangeable and the
table cannot be read straight off as "11.71 points of the headline are waits". I checked this
directly rather than trusting the unit.

**The obvious join does not exist.** I tried to look the poll sites up in the tier-2 captures,
which carry per-site `interpreted_instructions` **and** `guest_cycles`:
`build/cov-disp/finalfantasyiii/*.json`, `costs[]` rows keyed by `target_pc24`. All six poll
labels matched **zero rows**. That is not a formatting accident — `tools/idle_polls.inc` declares
**polled addresses**, not code addresses: `$400566` is the hi-BRAM mirror of WRAM `$7E0566`,
`$4500A3` of `$7E10A3`, and the other entries I saw in the same table (`$00FF00`, `$00FF10`) are
the `I_RESET` / `I_NMI` **vectors** (`port/recomp/bank00.cfg:11-13`). So `poll_pc` labels the
*poll site / event source*, while `steps_interpreted` counts the loop's instructions at some other
PC. Reading those labels as instruction addresses would have produced a confidently wrong "waits
cost nothing" result.

**Estimate instead, from the measured mean cost.** Corpus totals over the 55 `cov-disp` captures:
306,702,480 interpreted instructions and 1,081,362,859 interpreted guest cycles, i.e. **3.526
cycles per interpreted instruction**. Applying that mean:

```
37,805,031 steps x 3.526 = ~133.3M cycles = 12.33% of interpreted guest cycles
2.2587% -> ~1.980%   (delta ~0.28 points)
2.2640% -> ~1.985%   (delta ~0.28 points)
```

Caveats, stated rather than hidden: the mean cost is drawn from `cov-disp` (the `disp` generation,
306.7M instructions) while the step totals come from the `v3corpus` run of the committed state
(322.8M instructions) — a ~5% generational mismatch, immaterial to a share estimate. And spin loops
of the `LDA abs / CMP / BEQ` shape are plausibly *cheaper* than the corpus mean, which would move
the share down (half the mean → 6.2%, two-thirds → 8.2%), not up. So the honest statement is
**waits are on the order of 6-12% of interpreted cycles, roughly a quarter to a third of a point of
the headline.**

**Conclusion, and it overturns something I had asserted.** Before this run I argued in the
incident/replan notes that the residual interpreted percentage might be largely *the metric's
construction* — charging for the game waiting on hardware that the reference loop models exactly —
and that redefining the gate might make much of the gap disappear. **It does not.** The polls
account for ~12%, not ~90%; ~88% of the interpreted work is real game code that is not compiled.
The coverage levers (decoder live-(M,X), the `$C3` exit facts, the long tail) stay exactly
where the work is, and restructuring the headline metric around waits is not worth doing.

## 8. Parent correction, same evening: §7 was wrong in three ways, and the waits are smaller than I said

`ResumeMidExtent` (`docs/research/24`) checked whether the mid-extent class was a resume bug and, in the
process, invalidated parts of §7. I re-measured everything it implied rather than accepting either side.

**(a) `tools/idle_polls.inc` does not exist.** `find . -name 'idle_polls*'` returns nothing. I cited it as
the source of the poll list and used it to explain a zero-row join. That citation was fabricated from
memory, and it is the kind of specifics-shaped claim I have to stop making without checking.

**(b) The poll labels are poll-loop PCs, not polled data addresses.** The declarations are
`interp_bridge_set_idle_poll(...)` calls in `port/src/game_rtl.c:191-197`, with **code** addresses:
`0xC00566`, `0x7E7206`, `0xC11A26`, `0xC501B5`, `0xC506AF`, `0xC500A3`. My "`$400566` is the hi-BRAM
mirror of WRAM `$7E0566`" story was wrong twice: the addresses are code, and the `$40xxxx` vs `$C0xxxx`
difference is a bank-mirror rendering, not a code/data distinction.

**(c) §7's zero-row join was my own bug, three times over.** The captures *do* contain all six sites; the
lookup failed because I compared `'0XC00566'` (from `%06X`, uppercase X) against `'0xC00566'`. Integer
comparison, all six found:

| poll PC | interpreted insns | guest cycles | cyc/insn |
|---|---:|---:|---:|
| `$C00566` | 11,766,327 | 35,298,981 | 3.00 |
| `$C500A3` | 5,541,360 | 22,165,440 | 4.00 |
| `$C501B5` | 385,685 | 1,542,740 | 4.00 |
| `$C11A26` | 341,006 | 1,023,018 | 3.00 |
| `$C506AF` | 142,852 | 571,408 | 4.00 |
| `$7E7206` | 61,431 | 184,293 | 3.00 |
| **total** | **18,238,661** | **60,785,880** | |

So the six **declared** poll sites are **5.95% of interpreted instructions and 5.62% of interpreted
guest cycles**, and exempting them moves the headline **2.2587% → 2.1317% — 0.127 points**, measured on
the captures rather than estimated.

**§7's 12.3% / 0.28 points was about twice too high**, and the reason is instructive: the instrument's
`steps_interpreted` counts every step taken while a poll window is open, which spans the *paired*
instructions of each loop (`$C00568` next to `$C00566`, `$C500A6` next to `$C500A3`) and other work inside
the window — 37.8M steps against 18.2M instructions actually recorded at the declared PCs. The loop bodies
are also cheaper than the corpus mean (3.0–4.0 cycles/instruction), so scaling steps by the 3.526 mean
over-counted on both axes. The conclusion of §7 survives — **waits are a small minority of the gap, and the
gate must not be restructured around them** — but the size is half what I published, and the correction came
from a subagent noticing that the C for these sites exists and is deliberately not entered.

One thing §7 got right and should keep: `declines = 0` at all six polls across 55/55 saves. The replay gate
never *refuses* these polls; it accepts and replays them, which is exactly why the compiled
`WaitVblank_M1X0` / `InitSound_ext_M1X0` symbols sit in the binary unused.

## 9. And §8's own correction was too narrow — the loops, not the entry PCs

§8 declared that "§7's 12.3% was about twice too high" and published **5.95% insns / 5.62% cycles** as the
measured poll share. That measurement counted only the **six declared entry PCs**. A poll loop is not one
address: `$C0:0566` (`lda`) is paired with `$C0:0568` (`beq`), and `$C5:00A3` with `$C5:00A6`, and those
partners carry most of the loop's executed work. Counting the loops (8 PCs) rather than the declared
entries:

| tree | 6 declared entry PCs | whole poll loops (8 PCs) |
|---|---:|---:|
| corpus (306,702,480 insns / 1,081,362,859 cyc) | 5.95% insns · 5.62% cyc | **11.70% insns · 10.42% cyc** |
| full playthrough (117,765,309 insns / 434,478,171 cyc) | 6.66% insns · 5.44% cyc | **11.84% insns · 9.60% cyc** |

So **§7's 12.3% estimate was right in magnitude** (~10.4% of interpreted cycles, headline 2.2587% →
**2.024%**, about **0.235 points**) even though its derivation — scaling instrument steps by the corpus
mean cost — was the wrong method, and **my §8 "correction" understated it by half by measuring the wrong
set of addresses.** Two wrongs, differently: a right answer from bad arithmetic, and a precise answer to
the wrong question.

What actually survives all three attempts, and is the reason this is settled rather than argued: the
poll-loop share is **almost identical on the corpus (11.70%) and on the whole game (11.84% of
instructions)**. Of everything I measured today, this is the only class that did not move with scale —
which is what a designed behaviour looks like, and it is why the decision stands unchanged: **waits are
about a tenth of the interpreted gap, and the gate is not restructured around them.**

## 10. Region census of the remaining interpreted work (2026-12-06)

§§7-9 settled what the polls cost (~10% of interpreted cycles) but not what the other ~90% *is*. This is
that census, computed directly from the same 55 captures (`build/cov-disp/**/*.json`, `costs[]` keyed by
`target_pc24`, fields `interpreted_instructions`, `guest_cycles`, `entry_mx`). Totals **306,702,480
interpreted instructions / 1,081,362,859 interpreted cycles** — the same corpus figures §9 used.

| region of `target_pc24` | interpreted cycles | share |
|---|---:|---:|
| ROM `$C0-$FF` | 772,237,952 | **71.41%** |
| **WRAM `$7E`** | 296,766,709 | **27.44%** |
| bank `$00` | 12,358,198 | 1.14% |

Two things follow, and the second is the surprise:

1. **The gap is not a flat tail.** ROM `$C0-$FF` is dominated by the poll loops §9 already priced
   (`$C00566`/`$C00568` = 6.58% of interpreted cycles, `$C500A3`/`$C500A6` = 3.52%) plus a long `call_gap`
   remainder.
2. **A quarter of all interpreted work executes from WRAM.** The top sites are `0x7E7528` 1.45%,
   `0x7E7699` 1.28%, `0x7E7857` 1.09%, `0x7E7A21` 0.88%, `0x7E7A26` 0.75%, `0x7E7551`/`0x7E7554` 0.73%
   each — four near-identical clusters at `$7E:75xx`, `$7E:76xx`, `$7E:78xx`, `$7E:7Axx`. These are
   **code** targets, not mislabelled data: `0x7E7206`, one of the six declared poll PCs
   (`port/src/game_rtl.c:191-197`), sits in the same page range and the gate treats it as code.

   **It is a fixed per-run cost, not gameplay load.** 50 of the 55 captures report the *identical* WRAM
   cycle total, **4,966,617** — only six distinct per-capture values across all 55 — over **2,036 distinct
   WRAM PCs**, whose top-8 (`$7E7528` 5.30%, `$7E7699` 4.67%, `$7E7857` 3.98%, `$7E7A21` 3.19%, `$7E7A26`
   2.73%, `$7E7551` 2.65%, `$7E7554` 2.64%, `$7E752B` 2.62%) carry 27.8% of the block. The per-capture
   share varies (17.05%..49.81%) only because the fixed numerator is divided by a varying game load. That
   is consistent with the decompressed cutscene/title program named at `port/src/game_rtl.c:183-186`, and it
   makes the WRAM block a single regular target rather than a diffuse tail.

The fallback mechanisms the captures name are only two — `missing_entry` (1,098,912 observed hits) and
`missing_exact_variant` (886,579) — delivered as `call_gap` (1,826,996) and `goto_gap` (158,495), with
`indirect_dispatch` exactly **0**. The lever is entry/exit facts, not dispatch tables.

**Consequence for the plan:** the remaining coverage work is (a) the WRAM-executed quarter — is one routine
copied into RAM four times, and can it be recognised and dispatched to a compiled body? — and (b) the ROM
`call_gap` tail. The declared polls, at ~10%, are not where the remaining points are.

Caveat: shares are of interpreted *cycles* over the `disp` generation (306.7M instructions), ~5% different
from the `v3corpus` generation (322.8M); immaterial to a regional share. Region is classified by the top
byte of `target_pc24`; `$40-$7D`/`$80-$BF` mirrors do not appear because dispatch targets are canonical
`$C0-$FF`/`$7E` addresses.

## 11. Composition of the ROM tail (2026-12-06)

§10 fixed the two regions. This is the tail *inside* the ROM one, with the four priced poll PCs removed;
computed from the same 55 `cov-disp` captures and independently re-summed to the same totals.

| | interpreted cycles | share of interpreted |
|---|---:|---:|
| ROM `$C0-$FF` | 772,237,952 | 71.41% |
| — of which the four poll PCs (`$C00566`/`$C00568`/`$C500A3`/`$C500A6`) | 109,307,629 | 10.11% |
| **ROM tail (the rest)** | **662,930,323** | **61.30%** |
| WRAM `$7E` | 296,766,709 | 27.44% |
| bank `$00` | 12,358,198 | 1.14% |

The ROM tail is **bank-concentrated**: `$C0` 35.55%, `$EE` 16.99%, `$C5` 2.86%, `$C2` 2.44%, `$C1` 2.20%,
`$C3` 1.27% of all interpreted cycles (those six banks *are* the tail, to 99.9%). It spans **5,446 distinct
target PCs** and is **not one width class** — M1X0 61.5%, M0X0 23.3%, M0X1 9.95%, M1X1 5.2% — and the
clusters differ by class (`$EE` 71% M0X1, the `$C2` block 100% M1X1), so no single mechanism explains it.

**Structural finding: the tail is reached by unrecorded fall-through, not by missing calls.** The `$EE`
clusters (158.3M cycles) have zero inbound `discoveries[]` rows; 5,002 of the 5,446 sites sit inside a node
extent, but only the pinned/declared ones have a node *entry* — the same mid-extent/fall-through mechanism
as `docs/research/24` and `38`, at whole-image scale.

**Largest single block** is `$C0:0019-0298` (~294M cycles, ~27% of interpreted): a fall-through /
mid-extent-resume problem, not directive-fixable, on the parked `c3gap` channel.

**The one directive-fixable item** is the `CheckEntrances` pair `$C0:18E4`/`$C0:1A77`, which
`docs/research/18` §5 endorses as a directive-gated experiment — `force_variant_at` on the caller site or
an `exit_mx` fact on the callee, *"either would clear the node with no decoder change, and the corpus run
is the only gate needed."* Its size is best read two ways, and they differ by design:

| | value | share |
|---|---:|---:|
| own-PC instructions (doc 18 §5) | 498,186 | 0.16% of interpreted insns = 46% of the width class |
| **interpreted cycles (measured here)** | **55,509,887** | **5.13% of interpreted cycles** |

The 18E4 node `[18E4,1A2A)` is 20,142,371 cycles (**1.86%**) and the 1A77 node `[1A77,1B7B)` is
35,367,516 cycles (**3.27%**) — 2,527 distinct PCs. Both figures are the **charged cost of a missing
body**, not a property of the routine: the records are the tier-2 `call_gap` charge
(`runner/src/snes/interp_bridge.c:4968`, written at `:4063` under `!has_body`, with
`has_body = cpu_dispatch_has_entry(...)` at `:3811`). So the instruction/cycle ratio is a property of the
charge and says nothing about the body's shape; the corpus-relevant quantity is the **cycle** share, which
is what the gate removes if the nodes ever emit. That is why the directive is worth a run under the
cycle-weighted metric while the whole width-class engine change (0.35% of *instructions* ceiling, and
`docs/research/18` §5's own "not worth it at the current corpus") is not.

**Caveat on §5's premise (added 2026-12-06):** the pair's nodes are `lle_only` for
`authority_conflict` + `structural_poison`, pinned to *internal* addresses (`C018E4:M1X0` at `$C01973`
reached from `$C0196F`, 140 insns; `C01A77:M1X0` at `$C01ABA` from `$C01AB6`, 108 insns;
`demands=[]` — `port/src/gen/program_manifest.json`). The blocker is **inside the body**, so an
entry-width directive of the §5 form cannot be expected to clear it. The experiment therefore runs with a
**pins-removed, no-directive control** so the directive's effect is measured apart from the pin removal's
(cf. the `c018a3` lesson: removing a pin regressed 2.0511% → 2.2640%).

**Result (2026-12-06): the directive is a codegen no-op, and the class closes.** The variant tree
(`build/port-variant` = the committed `port/` with `force_lle c018e4` and `force_lle c01a77` deleted and
`force_variant_at c018dd 1 0` / `force_variant_at c018e0 1 0` added at the two caller sites) was regenerated
and compared **file by file** against the committed `port/src/gen`: **403 of 404 generated sources are
byte-identical**, and the single difference is `module_v2.c`'s `build_digest` string — an input hash, not
code. Every `bankc0_part*` is identical. So the pair's nodes stay unelected (exactly as their internal
`authority_conflict`/`structural_poison` reasons require), no body is emitted, and the interpreted work
cannot move: **the corpus gate for this experiment is unnecessary, and the two `force_lle` pins on the pair
are inert** — removing them changes nothing, so they were never covering anything the emitter would
otherwise take. Doc 18 §5 allowed exactly this outcome ("if it does not [move], the 46% was never a width
problem and the class is closed"), so the width class closes on its own terms. What remains is §14
(WRAM/`region_pacing`) and §15 (no-node boundaries via `func`), and both are captured in the map above.

## 12. Interpreted cost by manifest disposition (2026-12-06)

§10/§11 map the work by address region; this maps the *same* 1,081,362,859 interpreted cycles onto
`port/src/gen/program_manifest.json`'s own verdicts. Method: each `target_pc24` from the 55 `cov-disp`
captures is attributed to the **smallest containing node extent**, then grouped by that node's
`disposition` and primary `reason`. The method is self-validating: it reproduces the CheckEntrances pair's
`authority_conflict` nodes at 3.27% + 1.86% = 5.13%, exactly the independent §11 measurement.

| disposition of the containing node | interpreted cycles | share |
|---|---:|---:|
| `aot_eligible` | 650,959,760 | **60.20%** |
| `lle_only` | 190,797,206 | **17.64%** |
| **no declared node** (outside every extent) | 239,605,893 | **22.16%** |

Inside the 17.64% `lle_only` mass, by primary reason:

| reason | interpreted cycles | share |
|---|---:|---:|
| `brk_at_7E74F9` | 54,683,295 | 5.06% |
| `truncated_call_continuation` | 43,085,385 | 3.98% |
| `authority_conflict_at_C01ABA_m1x0_from_1AB6` (pair, 1A77 node) | 35,367,516 | 3.27% |
| `authority_conflict_at_C01973_m1x0_from_196F` (pair, 18E4 node) | 20,142,371 | 1.86% |
| `brk_at_7E741D` | 16,946,058 | 1.57% |
| `authority_conflict_at_EE43D3_m1x1_from_43D2` | 16,617,840 | 1.54% |
| `brk_at_7E75AA` / `has_lle_suppressed_call_edge` / `brk_at_7E76E6` | 1,493,726 / 1,310,528 / 324,906 | 0.14 / 0.12 / 0.03% |

**The finding is the first row.** 60.20% of the remaining interpreted work lies inside nodes the manifest
itself calls **`aot_eligible`** — code for which a body exists and is *not entered*. The dominant residual
is therefore **not missing codegen but unreachable entries / unrecorded fall-through**, which is the same
mechanism §11 names at the site level (5,002 of 5,446 sites inside an extent with no node entry) and the
same one behind the largest block `$C0:0019-0298`. Emitting more bodies cannot move that 60%; making the
fall-through path dispatch into the body that already exists can.

Second, 22.16% is not inside any declared extent at all — boundary coverage, not disposition.

Third, the `brk_at_7E74xx`/`7E75xx`/`7E76xx` family is ~6.8% of interpreted work: WRAM routines terminated
by a `BRK` (the $7E region §10 already identifies), a nameable `ram_routine`-route candidate and the
largest single `lle_only` group after the pair.

### 12.1 Where the two big buckets are

Clustering the same attribution by contiguous address (`aot_eligible` = 650,959,760 cycles, `no node` =
239,605,893):

| `aot_eligible`, unentered | cycles | of interpreted |
|---|---:|---:|
| `$C00019-$C00298` | 294,303,671 | **27.22%** |
| `$EE4606-$EE47E2` | 88,469,002 | 8.18% |
| `$C00566-$C0056C` (the §11 poll PCs) | 74,746,600 | 6.91% |
| `$C50075-$C5012F` | 61,501,660 | 5.69% |
| `$7E768F-$7E76A1` | 44,125,075 | 4.08% |
| `$C20019-$C201D8` | 25,479,764 | 2.36% |

banks: `$C0` 57.5%, `$EE` 14.3%, `$C5` 10.6%, `$7E` 6.9%, `$C2` 4.0%.

| no declared node | cycles | of interpreted |
|---|---:|---:|
| `$EEA509-$EEA94C` | 73,761,068 | **6.82%** |
| `$7E75AB-$7E76A3` | 49,340,677 | 4.56% |
| `$7E78FA-$7E7A5B` | 42,182,080 | 3.90% |
| `$7E76E8-$7E7896` | 32,655,816 | 3.02% |
| `$7E7203-$7E73C1` | 16,482,335 | 1.52% |
| `$7E61FF-$7E63B3` | 9,059,630 | 0.84% |

banks: **`$7E` 66.6%**, `$EE` 30.8%, `$00` 2.6%.

Two conclusions follow. (1) The `no node` third is **~97% WRAM + `$EE`** — its work is not in any declared
extent at all, which is precisely the shape the `ram_routine` route (`docs/research/13`:38) exists to
cover, and it is ~14.7% of interpreted work inside `$7E` alone. (2) The largest single item anywhere in the
map is `$C00019-$C00298` at 27.22%, in an `aot_eligible` node, unentered — the parked `c3gap` channel, and
the only bucket whose size would change the headline materially.

## 13. Generator provenance: the resume path is live and a regen reproduces the program (2026-12-06)

Checked because the directive experiment's attribution depends on it. `--aot-resume` is **not** dead code:
the active driver `recompiler/v2/program_emit.py` imports `emit_bank` (`:38`) and calls it (`:1171`), and
`emit_bank.py:31` imports `emit_function`, which is the sole writer of the `/* aot-resume $PC mXxY */`
resume cases (`emit_function.py:2403-2469`); `program_emit.py` only harvests those comments into
`g_aot_resume_table` (`:872-909`). The mechanism is default-on and visible in the committed output
(`port/src/gen/bank7e_v2.c`: 72 resume comments, 45 `_aot_resume` uses, e.g. `case 0x1DA64u: goto
L_7699_M0X0;`). The live consequence is `emit_function.py:2403`'s `and not has_lle_memory_poll` gate: a
poll-shaped node really does lose its resume case.

Verified stronger, because attribution needs it: four independently regenerated trees — `build/port-lle`
(2026-12-06 09:08), `build/wasmscale/port`, `build/port-refusal`, `build/wramsize/ctrl` — each carry
`src/gen/bank7e_v2.c` **byte-identical** to the committed `port/src/gen/bank7e_v2.c`. A regen therefore
reproduces the committed program, and every bank a branch does not touch must come out byte-identical; any
tree that fails that is a regen confound, not a result. Note `tools/gen-lock-check.sh` (14/14) compares the
lock against the on-disk tree, not against a fresh regen, so this byte test is the independent one.

## 14. The WRAM 27.44% is compiled-but-floor-billed, not missing (2026-12-06)

The 296,766,709 WRAM cycles (86,939,318 instructions, 27.44% of interpreted) are **exec-from-RAM of the
game's own decompressed overlay**, not ROM code copied to RAM, so no entry/exit-fact change reaches them.
Concentration is extreme: 8 pages carry 97% (`$7E76` 35.60%, `$7E75` 21.15%, `$7E7A` 14.21%, `$7E78`
10.10%) and the four tight clusters are **56.08%**. It is deterministic per run — 50/55 captures report
exactly 4,966,617 cycles (six distinct values), the 17–50% share spread being only the denominator.

Edges are unavailable from `costs[]`: the emitter hardcodes `"site_pc24":0` (`tier2_capture.c:347`, verified
here); callers must come from `discoveries[]`/`ram_routines[]`.

The mechanism, against the committed tree (`port/src/gen/bank7e_v2.c`):

- **3 of the 4 hot routines are one-instruction stubs.** `bank_7E_755C_M1X0` (definition at `:1413`) runs a
  few instructions then `return interp_tier_dispatch_tail(cpu, … 0x755Cu …)` at **`:1464`**, commented
  `/* unmodeled region-paced instruction */` — verified here. The loop behind it is 11–19% of WRAM *within
  a single capture*.
- **The one fully compiled loop is still billed to the floor.** `$768F` is emitted with the
  `goto L_7699_M0X0` back-edge (`:1594`, `:1750`) and even has resume cases (`:1511`,
  `case 0x1DA64u: … /* aot-resume $7E7699 m0x0 */`), yet `$7E7699` alone is 1.28% of interpreted (4.67% of
  the WRAM block) because the body re-enters the interpreter at its own loop PC. Extent truncation
  (`ram_routines_from_capture.py` emits only the first executed return) is real but secondary;
  `$7E784F` (7.0% of WRAM) is never committed at all (its only capture hit has `hits=1`) and needs a
  directive.
- The earlier "resume-miss" theory is **falsified**: `$7699` (70.4% of its loop) and `$7551` (~99%) carry
  nonzero interpreted instructions, so the interpreter really ran them.

**Fix direction: an emitter change**, not a capture-pass change — make the AOT body continue across an
`interp_tier_dispatch_tail` whose target is the loop's own continuation, instead of leaving the body.
The two emitter sites are distinct and should not be conflated. The one-instruction stubs come from
`emit_function.py:2544-2556`: the paced emitter asks `v2.region_pacing.plan(...)`, and when it returns
`None` the block becomes `return interp_tier_dispatch_tail(...) /* unmodeled region-paced instruction */`
keyed on the block's own `pc24`. So it is **not** a general decoder gap: `plan()` refuses at a handful of
sites (`region_pacing.py:82` MVN/MVP, `:85-92` when `data_bytes(insn)` is `None`, when `live_operand` is set,
or when the cycle accounting does not reconcile) and the paced path also only attempts `plan` for a
single-instruction block. Extending that planner is a much narrower change than "model the instruction",
and it is the highest-value one available. The loop-continuation case lives in `codegen.py`'s ~12
`interp_tier_dispatch_tail` emission sites (`:1618`, `:1634`, `:1726`, `:1773`, `:1833`, `:1891`, `:1954`,
`:1986`, `:2200`, `:2323`, `:2352`). Priority `$7699` (1.28% of interpreted), `$750F`/`$755C`, `$7A18`,
then the uncommitted `$784F`. This is a frozen-tree (fork) change and would be an MR to
`<forg/>snesrecomp` (89581274).

Two record corrections. (1) The "`w0b-gen-verified` is a later generation with 14 more labels / stale tree"
claim was an arithmetic error on a token diff: both trees have the same 9 bodies
(`5280 55A0 55B2 55C8 55EB 7324 755C 768F 76EB`) and identical token sets, confirmed six ways; there is no
stale-tree problem and no regeneration is needed for these clusters. (2) This is §12's `aot_eligible`-
unentered bucket at WRAM scale — the same finding by a different route, which is the strongest evidence for
it.

## 15. The `no node` third is a missing-boundary bucket, not a missing-facts bucket (2026-12-06)

§12's 22.16% bucket has two halves with different routes, and the ROM half is fixable port-side. Evidence
from its largest cluster, `$EEA509-$EEA94C` (6.82% of interpreted):

- the capture-derived authority **already has the instruction facts**: `build/authority-cfg-aot/bankee.cfg`
  carries `authority_insn A509 08`, `A50A 8b`, `A50B c220`, `A510 da` (`:14021-14026`), part of 108 rows in
  `A5xx`;
- `program_manifest.json` contains **zero** nodes overlapping `$EEA509-$EEA94C`;
- the committed `port/recomp/bankee.cfg` declares no symbol there (97 `symbol` rows, none at `a5xx`).

So the PC never became a node and is interpreted *despite known facts* — a declared-boundary gap, not a
knowledge gap. The promoting directive is **`func <name> <hex_pc> [end:<hex_end>] [entry_mx:M,X]`**
(`cfg_loader.py:24`), **not** `symbol`: `symbol` is explicitly *non-promoting* — "never creates an emit
entry or funcs.h declaration; it only names an address if analysis reaches it through real code flow"
(`cfg_loader.py:32-34`). So the experiment is a `func` entry at the cluster head, optionally with
`entry_mx` / `end_at` to pin the width and the extent — which is the shape of the project's **parked `c3gap3`
`[[func]]`** channel, not a new route, and it is port-side with the corpus as the only gate. (The `symbol`
rows alongside the pinned nodes in `bankc0.cfg` are labels, not boundaries; those nodes exist because they
are call targets.)

The WRAM half (66.6% of this bucket) has no counterpart route — WRAM has no ROM authority facts — and
belongs to §14's `ram_routine` / pacing-planner work.

## 16. Where the coverage work stream stands (2026-12-06)

Denominator: **322,800,773 interpreted instructions / 2.2640% cycle-weighted** over 55 saves
(`build/saverun/v3corpus`), with the current build `a6aa1f7b` proven to reproduce it exactly (50/50, zero
delta).

**Measured and closed** (each a negative, recorded so it is not re-opened):

| lever | verdict | evidence |
|---|---|---|
| per-PC poll/refusal table | instrument artifact, not coverage | 2.06× overcount at `$C0:0566` (§9) |
| `force_lle` pins (2,438) | not a lever; the pair's two are **inert** | best candidates ~0.0006% (doc 15 App. 2); §11 |
| `missing_exact_variant` | single-capture artifact, 44% width-conflict | corpus 0.0859%, not 0.715% |
| `$4500A3`/`$411A26` | already emitted and in the authority | `bankc5.cfg:72`, `bankc1.cfg:3566` |
| CheckEntrances directive (`$C0:18E4`/`$C0:1A77`) | **codegen no-op**; width class closes | §11 |

**Mapped** (§10–§15): ROM 71.41% / WRAM 27.44% of interpreted cycles; residual by manifest disposition
**60.20% `aot_eligible`-unentered**, **22.16% no declared node**, 17.64% `lle_only`; largest single item
`$C00019-$C00298` at **27.22%**.

**Open, and by whose hand:**

- `$C00019-$C00298` (27.22%, `aot_eligible`, unentered — mid-extent resume): the parked `c3gap` channel.
- no-node ROM half (~7% of interpreted, `$EEA509` and friends): a `func` entry at each cluster head —
  **the parked `c3gap3 [[func]]` channel**, port-side, corpus-gated.
- WRAM 27.44%: exec-from-RAM; the hot routines are stubs or re-entrant bodies, fixed by the pacing
  planner (`region_pacing.plan`) — a **frozen-tree change, deferred as a fork MR** to
  `<forg/>snesrecomp` (89581274) — plus the `ram_routine` route (docs/research/13:38).

So no lever that is neither parked nor fork-side moves this denominator: the honest summary is that Phase 3
coverage is now *mapped* and its reachable portion is *exhausted for this pass*, with the remaining mass
behind two parked channels and one deferred fork MR.

## 17. The `cfg` entry lever is bounded at ~0.79% — what makes it work is a handback, not a PC (2026-12-06)

The `ee` gate is the measurement that reframes everything above it. A tree (`build/port-ee`) declared 17
`func` roots covering 92.7% of `$EEA509-$EEA94C`, to which the capture attributes 73,845,837 cycles across 39
of 55 saves. The change was verified present in the binary — a real `dispatch_v2.c` entry, 358 `EEA5/EEA7/EEA9`
dispatch references against the baseline's 39, 3,376 `L_*_M*X*` bodies, fresh logs — and the corpus gate
returned **2.230914% → 2.214202%, zero change on 52 of 52 valid saves**.

Three candidate causes were tested; two were refuted by measurement:

- **Width is not the cause.** Across all 55 captures the band runs M1X0 for 55,249,840 guest cycles (75.3% of
  the band) and M0X0 for 18,031,908; the `ee` entry was declared M1X0. A variant mismatch would have cleared
  ~55 M cycles had the band been entered.
- **The dispatch table is not dead.** `g_dispatch_table` is the engine's live table (`cpu_state.c:1055`
  `ACTIVE_DISPATCH`); the hand-written array at `setup_host_dispatch.c:30` is the overridden fallback.
- **The band is never dispatched into.** With the resume log live, the `ee` and baseline runs are *identical*
  (140,026 resume-log lines, 40,045 takes, the same 1,136 distinct take PCs, identical order) and there are
  **zero takes anywhere in `$EEA509-$EEA94C`**; the nearest take is **`$EEA502`** (13 takes, `entry_mx=2` =
  M1X0) and the next one *above* it is **`$EEAABF`**.

The mechanism, read from the frozen engine: the interpreter's per-instruction route is the **resume** table,
`g_aot_resume_table` (`cpu_state.c:1409-1422`, reached from `interp_bridge.c:1352`'s `cpu_aot_resume_fn`),
while a cfg `func` root lands in the **dispatch** table, `g_dispatch_table`, which is consulted **only at
RTS/RTL trampoline handbacks** (`cpu_state.c:896`, `:996` "records every cpu_dispatch_pc_from (RTS/RTL
trampoline)", `:1222`, `:1289`). The two tables are disjoint, so a cfg root can matter only at a PC where the
interpreter actually *hands back* — and the entire band runs inside the single `$EEA502` walk.

**The handback set is the discriminator.** `build/bisect/handback-pcs.txt` holds the 1,136 distinct take PCs
from one save (`ff6save28Perfect_KefkasTower-s1`); its bank histogram is `$C0` 52, `$C1` 543, `$C2` 104,
`$C3` 128, `$C5` 49, `$7E` 1, `$EE` 259. Against it:

- `$EEA502` **in**, `$EEA509`/`$EEA94C`/`$EEA94D` **out**, `$EEAABF` **in** — the `ee` roots are provably
  interior, not merely "never entered".
- **0 of the 55** `gap` targets proposed in §15 are handbacks; their width check is also 0/55 mismatches, so
  that tree's inertness is doubly established.
- The no-node bucket holds **4,138 distinct PCs / 353,858,247 cycles**, of which **31 PCs / 2,116,145 cycles
  (0.60%)** are handbacks.

**Hard ceiling, on the corpus-wide set (2026-12-06).** `build/bisect/handback-pcs-corpus.txt` unions the take
sets of all 55 saves: **5,366 distinct PCs** (`$C0` 1114, `$C1` 2154, `$C2` 821, `$C3` 616, `$EE` 522, `$C5`
134, others 5). The `ee` and unmodified baselines produce **identical** sets — 5,366 PCs, 55/55 saves
contributing, 1,373,010 take-at lines both — so the handback set is a property of the *game's call graph*, not
of any build, and is fixed input for later work. (An earlier one-save set of 1,136 PCs gave 0.606%; it stands
only as a lower bound.)

Summing `cov-current`'s costs over the 55 captures gives 1,253,098,209 interpreted cycles; cycles at handback
PCs total **9,039,731 = 0.721% of interpreted, 0.790% of the gate baseline**. The no-node bucket's handback
share is **92 of 4,138 PCs / 3,146,969 cycles = 0.89%** of that bucket. So the cfg-entry approach, run
perfectly, cannot take the gate below roughly **315.5 M** interpreted. All 55 `gap` targets remain outside the
set even against the corpus-complete union, so §15's tree is inert without caveat. For scale: the emitted
`g_dispatch_table` of `build/port-gap` carries 11,589 entry PCs, and about nine tenths of it is never
consulted.

**Consequences.**

1. §16's "no-node ROM half (~7%): a `func` entry at each cluster head — the parked `c3gap3 [[func]]` channel"
   is **withdrawn**. That channel cannot move more than 0.61% of interpreted, and its 55-target
   instantiation is measured inert (0/55 handbacks). The `$EEA509` cluster head sits 7 bytes below a handback,
   not at one.
2. The reachable cfg mass is the **128 handback PCs on the bill** (7.6 M cycles). A root at a handback is
   still worth testing, because its emitted body may *end by dispatching onward* into the interior walk — the
   `$EEA502` case would, if it works, convert the 73.8 M-cycle `$EE` band. `build/port-handback` tests exactly
   that.
3. Everything else in the residual is **interior by construction** and therefore belongs to the emitter leg
   (§14), not to any `*.cfg` — the same conclusion `SliceWramNoNode` (0 roots, 0 nodes) and `SlicePacingPlan`
   (stub count 4 → 4) reached by measurement from the other side.

Method note: both the width and "dead table" hypotheses were mine and both were refuted before being recorded,
as was a lexical-range caveat on the handback set. What survives is the handback rule, the 0.61% ceiling, and
the withdrawal of the `c3gap3` route. The fuller working record, with the same evidence, is
`build/bisect/coverage-mechanism.md` — gitignored with the rest of `build/`, hence this tracked summary.

## 18. The interpreted bill, fully classified (2026-12-06)

Joining `cov-current`'s `costs[]` to the **smallest containing** manifest node (the repo's own join, §12) gives
the complete partition of the 1,253,098,209-cycle capture total — and it puts `mid_or_entry` at the top, not
any refusal class:

| bucket | cycles | % | sites |
|---|---:|---:|---:|
| `mid_or_entry` | 822,446,728 | 65.63% | 5,403 |
| `uncovered` (no containing node) | 239,692,582 | 19.13% | 2,259 |
| `truncated_call_continuation` | 99,255,133 | 7.92% | 329 |
| `authority_conflict` | 72,197,117 | 5.76% | 209 |
| `structural_poison` | 19,505,194 | 1.56% | 76 |

`mid_or_entry` is not a refusal — it is normal interpreter operation *inside a resumed walk*, precisely what
§17's handback mechanism predicts for the largest share of the bill. The two analyses are one finding.

Origins, each checkable:

- **`structural_poison`** is set only at `recompiler-rs/src/bin/analyze.rs:839`, from `poison_reasons` filled at
  `:684` for the `BRK` mnemonic (`:679`). The `empty_decode` branch (`:836`) carries its own token and zero
  nodes do; the authority branch (`:817`) emits `authority_conflict`. Every `structural_poison`-only node is a
  BRK-site refusal, concentrated in the `brk_at_7E7*` WRAM family; largest root `$7E750F:M1X0` at 54,113,378
  cycles (4.32%).
- **`authority_conflict`** is set at `recompiler-rs/src/decoder.rs:1140-1152` when the byte length from
  `decode_insn(..., key.m, key.x)` disagrees with the authority record: lengths come from the *entry* (M,X),
  and the live-width helper `post_state` (`:287-322`) is never consulted for that decision. The authority
  records are not at fault — zero `authority_insn` rows in every `port/recomp/bank*.cfg`.
- **Neither is cfg-reachable**: the generator emits no body for a refused node, and the `ee` tree's added
  `func` entries left all three largest roots `lle_only` with identical reasons.

Correction to §12/§16's refusal weighting: the figures there (structural_poison 11.66%, authority ~11.5%) charge
each cycle to *every* containing `lle` node; the table above charges it to the smallest, which is the join the
corpus gate actually measures.

Fork-side levers, ranked by what they bound: the emitter's region-pacing extent (§14, §17.3) for `mid_or_entry`
and `uncovered`; the decoder live-(M,X) length rule for `authority_conflict` (docs/research/18 §5 bounded that
change at 0.05–0.2% and declined it); and the exit-fact pipeline for `truncated_call_continuation`, whose
`c018a3` pin is separately measured as load-bearing — deleting it regressed 2.0511% → 2.2640%.

## 19. The corpus runner serialises a wedge (2026-12-06)

The `handback` gate was found at 58 minutes with no `summary.tsv`, having completed 53 of 55 saves by 14:24 and
then stopped. The cause was not the tree under test: `tools/save-corpus-run.sh` runs each save as
`timeout 7200 … <emulator>` under a *shared per-worker* `flock` (`build/saverun/<tag>/w<N>.lock`), so a single
save that fails to terminate pins its worker for up to two hours and every save queued on that worker blocks
behind it. Observed: worker `w12` held `ff3_save04-s3` for 56 minutes with two further saves already queued on
the same lock, while the run's other 23 workers sat idle. Killing the wedged emulator and its `timeout` wrapper
by exact PID released the queue immediately and the run completed within minutes.

Two consequences for this document's measurement claims:

- **`timeout 7200` bounds one save, not the run, only in a runner that can lose a worker.** The present runner
  cannot: one hang converts a 20-minute gate into a two-hour one and serialises a 24-core box for that time.
  The `ff3_save04-s3` non-termination is the same class of event as the two FF6 hangs previously reported and
  refuted (§17's correction to that refutation stands — those two saves exit 0 under both binaries on the same
  frame budget; this is a different save, and it did *not* complete).
- **Hang-robustness belongs in the runner, not in the gate's interpretation.** A per-save timeout inside the
  run's own budget (minutes, not hours) plus per-save work directories would make a hang cost one save rather
  than the run's tail — which the remaining trees need before they can be gated serially.

## 20. The `$EEA502` handback root is measured: the rule works, at ~0.3% (2026-12-06)

§17.2 left one open question: does a `func` root placed *at* a handback PC convert the downstream interpreted
walk, or is it just the 7.6 M cycles sitting on the handback itself? `build/port-handback` answers it. That tree
is `build/port-ee` plus exactly one cfg line — `func ee_entry_handback eea502 entry_mx:1,0` — so
`recomp/bankee.cfg` is 222 lines in the `ee` tree and 223 here, nothing else differs.

Measured on the corpus gate, 53 of 55 saves (two missing: `ff3_save04-s3`, which wedged the run and was killed,
and `ff6save11Perfect_Vector-s1`, still in flight; see §19):

| comparison | result |
|---|---|
| `handback` vs `v3corpus` baseline, 53 shared saves | **11 saves differ, all improvements, none regresses**; total **−992,992 interpreted instructions = −0.32%**; cycle-weighted 2.2758% → 2.2687% |
| `ee` vs `v3corpus`, same 53 saves | **0 saves differ** (the one apparent difference, `ff3_save02-s3`, is an `f=1` abort in the `ee` run — a corrupt measurement, not a result) |

Because the `ee` roots change nothing, **the whole −992,992-instruction effect is attributable to the single
`$EEA502` line.** Largest single save: `ff6save18Perfect_Maranda-s1`, −488,999 instructions (−0.187 points). The
remaining ten range −135,831 down to −15,208.

**What this settles, and what it refines.**

- **The handback rule is proven, not just plausible.** A cfg root at a handback PC does convert interpreted work
  beyond the handback itself — the prediction in the earlier plan (~1e-3%, possibly zero) was wrong by roughly
  two orders of magnitude. §17.2's "still worth testing" is now "tested and positive".
- **The magnitude refutes §17.2's generosity, not its mechanism.** The speculation there was that a working
  `$EEA502` root "would convert the 73.8 M-cycle `$EE` band". It converts **0.32% of interpreted**, i.e. on the
  order of three million cycles — a fraction of that band, not the band. The root reaches downstream code; it
  does not swallow it.
- **The ceiling framing needs the mechanism, not just the endpoint.** §17 computed the bound as *cycles at
  handback PCs* (0.79% of the gate). That is the right order of magnitude but the wrong causal statement: the
  measured effect (~0.32%) comes from *downstream* conversion at 11 sites, not from the handback PCs' own cycles.
  The practical conclusion stands — the cfg lever is small — but it is small because downstream conversion is
  thin, not because only handback cycles are reachable.
- **Nothing regresses**, on either comparison, so the change is safe to keep in the tree.

**Generalisability.** 128 handback PCs appear on the interpreted bill (§17). One of them is worth ~0.32% across 11
saves. Whether that rate holds for other handback PCs is *not* measured here and must not be assumed — the next
step is to place roots at a handful of the remaining bill handbacks and re-measure, not to extrapolate 0.32% ×
128. The measurement, not the arithmetic, is the claim.

Method note: the 53-vs-55 gap is a runner defect (§19), not a property of the tree; both runs are compared
against the same `v3corpus` baseline and the same 53 saves, and the `ee` run's single difference was traced to a
frame-1 abort before being discarded.

## 21. Why the interpreter owns the 56.6% bucket: the tables are consulted only at handbacks (2026-12-06)

The bill's largest bucket (56.56% of capture cycles at PCs inside `aot_eligible` nodes with `reasons: []`) was
assumed to be a missing-body or missing-entry problem. It is neither. Every claim below was verified against the
frozen source and the published generated code, not inferred.

**The resume table is complete.** `g_aot_resume_table` is collected from every emitted variant's resume switch,
**one row per instruction** (`emit_function.py:2403`, `:2462-2469`; `program_emit.py:876-921`); the `ee` tree's
table carries **288,791 entries** (`dispatch_v2.c:322738`) and has rows at the hot interior PCs themselves — e.g.
`dispatch_v2.c:201290` `{ 0xC00566u, 2, WaitVblank_M1X0, 2 }` and the sibling row at `$C00568`. So "the table is
missing interior PCs" is false, and widening the table is not a lever.

**What is missing is the consult.** The interpreter reaches the AOT machinery at exactly two places: a suspended
frame's hand-back (`g_aot_resume_table`, keyed by resume PC — `interp_bridge.c:3495-3556`) and a per-instruction
call-site check (`cpu_dispatch_pc_paired`, `cpu_state.c:1404-1422`). `g_dispatch_table` is consulted only from an
**AOT body's** RTS/RTL tail (`cpu_state.c:1040`/`:1094`), never from the interpreter. A compiled body is therefore
never entered at an interior PC while the walk is interpreting — the tables are not consulted there at all.

**Two deliberate guards refuse the consult where a row does exist.**
- **WRAM.** `cpu_aot_resume_fn` returns NULL for banks `0x7E`/`0x7F` (`cpu_state.c:1433`, comment: "The generated
  resume table belongs only to the stock program"). This covers the `$7E7699` loop (`bank_7E_768F_M0X0`, 13.9M
  cycles) even though its resume rows (`$7E768F`/`7691`/`7693`/`7696`/`7699`) exist.
- **The idle-poll lap.** The resume is gated on `!bridge_in_idle_poll_lap(pc_before)` (`interp_bridge.c:281`,
  tested at `:3515` and `:3548`), because "resuming at it again would hand it back again, forever" and resuming
  the compiled vblank lap desyncs the beam (`docs/IDLE_POLL.md`). This covers `$C00566`/`$C00568`
  (`WaitVblank_M1X0`, ~36M cycles each) with the rows present and the take refused.

**A third condition makes interior entry impossible before the resume switch.** Every region-paced body's first
prologue branch returns `interp_tier_dispatch_tail` when the guest stack sits in the MMIO/ROM window
(`emit_function.py:2418`: `if (cpu->emulation || (cpu->S >= 0x1FFBu && cpu->S < 0x6005u))`). It fires **before**
the resume switch, so a hand-back taken there cannot be resumed in place.

**Per-cluster classification.**
- `$C00566`/`$C00568`: **deliberate** — idle-poll-lap guard.
- `$7E7699`: **deliberate** (WRAM guard) plus an emitter-side continuation gap.
- `$C311xx` (~113M cycles, `ExecTasks_M1X0`): the hot PCs have **only `m0x0` rows** in the resume table
  (`$C311C0-$311FB`), which never match the runtime `M1X0` state, and `$C311B0` is not in the 5,366-PC handback
  set, so the declared root there is dead from the interpreter's side. Needs an interior-consult mechanism.
- `$C500A3`/`$C500A6` (`InitSound_ext`/`ExecSound_ext`): rows exist for `m1x1` but **no `m1x0` row**, and the
  body's own first decision is the `interp_tier_dispatch_tail` hand-back at `bankc5_v2.c:2584`.

**Consequence.** No cfg root, and no widening of the resume table, can move this bucket: the elected PCs are
interior work reached by fall-through, where no consult happens. Moving it requires either (i) a new interior
consult mechanism, or (ii) removing a deliberate guard by making the compiled timing model equivalent to the
reference's. The `$C0` poll loop and the `$7E` WRAM loop together account for a large, deliberate share of the
bucket — they are the same class of event as §20's handback rule and they are *by design*, not gaps.

Corroboration for the method: an earlier reading of `build/resume-btl4.txt` claimed 18,806 takes at `$C0056x`; a
precise recount gives 707 distinct take PCs and **zero at `$566`/`$568`**, which is the guard's expected signature
(a refused resume logs nothing). The correction is recorded here because the first reading was mine.

## 22. The frontier is a floor: no measured reduction below 322,800,773 is clean (2026-12-06)

Every `build/saverun/*/summary.tsv` and its f20000 dumps were compared against the `v3corpus` baseline, per
save, with the accepted mask (`tools/cosim.sh:33` = `0x15D0-0x15FC,0x0630-0x0632,0xF230-0xF232`; ADR 0030).

| tag | interpreted insns | total cycles | clean | div | ppu/fb diff |
|---|---:|---:|---:|---:|---|
| `v3corpus` / `ctrl` / `pin1` / `refusal` | 322,800,773 | 50,663,722,232 | 55/55 | 0 | no |
| `c7` | 357,778,663 | 50,663,710,523 | 55/55 | 0 | no |
| `handback` | **321,807,781** (55-save) | — | 55/55 | 0 | no |
| `ev1` / `disp` / `disp2` | 306,689,585 / 306,702,480 | 50,664,677,105 | 53/53 | **2** | yes |
| `paced` / `ram` / `roots` | 290,347,825 | 50,664,677,105 | 53/53 | **2** | yes |

**No sub-baseline run is clean, and none is in-mask-only.** The two diverging saves are always the same
(`ff3_save02-s3`, `ff6save23Perfect_TriangleIsland-s1`), the first differing WRAM byte is **outside** the
accepted mask, and the PPU/DMA register snapshot, VRAM/CGRAM/OAM and the framebuffer all differ. That is real
consumed state and a rendered-frame difference — not the beam-only timing observable the mask was derived for.

**The split is by mechanism, not by size.** A 357.8M run is clean, a 322.8M run is clean and a 312.0M run is
clean, while the −5% (`ev1`/`disp`) and −10% (`paced`/`ram`/`roots`) families both diverge. The clean set is
exactly the runs whose generation carries no DP/zero-page + PPU generator difference; the divergent set is the
2025-12-05 12:00–13:12 build, and the 290.3M and 306.7M families are one mechanism 13,107 instructions apart.

**Consequences.**
- **`handback` is a clean reduction and the only one on the board: 321,807,781 vs 322,800,773 = −992,992
  (−0.308%), clean on all 55 saves.** Its delta is exactly the two saves missing from its first summary, which
  have now been run (0 out-of-mask, 0 PPU, 0 framebuffer); the 53 existing rows already matched baseline
  byte-for-byte. It is the same tree as §20's −0.32% single-root measurement, and its only difference from the
  committed tree is **18 `func` lines in `bankee.cfg`** (the `$EE` band, `eea502` … `eea94c`; `bankee.cfg` goes
  from 0 to 18 `func` lines, generating exactly **+72 roots / +72 nodes**, i.e. 4 variant nodes per entry). It is
  therefore a **shipping candidate**, not a measurement artifact.
- The floor for any *large* change is still **322,800,773**: the campaign cannot start from the 290.3M or 306.7M
  builds; they are wrong, not "reduced but tolerable".
- The lever for anything beyond −0.3% is the **divergence mechanism**, not the count: something in the compiled
  path changes consumed DP state and the PPU/DMA snapshot on those two saves. That is the same class as §21's
  timing findings and it is the prerequisite for every coverage increase the campaign is considering.

**Independent verification (2026-12-06).** Re-done as a strict md5 comparison of the six recorded f20000 dump
files per save — no mask logic, no comparator — so a "clean" verdict here means *byte-identical*, which is
stronger than in-mask equality:

| tree | full-6 equal | differ | differing saves |
|---|---:|---:|---|
| `ctrl` | 55 | 0 | — |
| `refusal` | 55 | 0 | — |
| `handback` | 53 | 0 | — |
| `ev1` | 53 | 2 | `ff3_save02-s3`, `ff6save23Perfect_TriangleIsland-s1` |
| `paced` | 53 | 2 | same two |

This confirms the frontier's shape and `handback`'s 0 differing saves, and establishes a fact the table above
could not: **the clean saves are byte-identical, not merely in-mask-equal — the accepted mask is doing no work
for these trees.** `handback`'s missing 2 are the rows the failed gate killed (exit 143/137; see the runner note
above), not differing rows.

**Provenance of the divergent binary (2026-12-06).** `build/pt2/FinalFantasyIiiSNESRecomp` (md5
`c4cb64edf48da681`, mtime 12-05 13:12) — the binary behind `paced`/`ram`/`roots`/`ev1`/`disp` — was built from
**`port/` itself**: `build/pt2/CMakeCache.txt` records `CMAKE_HOME_DIRECTORY=…/port` and
`CMAKE_CACHEFILE_DIR=…/port/build`. So the divergent runs are not a cfg variant; they are an **older regeneration
of the committed tree** (`port/src/gen` as of ~13:04 on 12-05).

Two consequences that bound the whole divergence question:

- **That generation is unrecoverable.** `git ls-files port/src/gen` is empty — generated code is untracked — and
  `port/src/gen` has since been regenerated (mtime 12-06 12:12). `build/cfg-archive/` begins 2026-12-06T004211Z,
  so no 12-05 snapshot exists. Only the binary survives, so "regenerate the divergent tree" is not available;
  the question must be settled by re-running the binary.
- **The AOT cycle model is adequate in general.** The baseline is byte-identical on 53 of 55 saves, so whatever
  the divergence is, it is a property of that one generation — not a general deficiency of the compiled clock.
  Any claim of the form "compiled timing is approximate everywhere" is refuted by the 53.

## 23. Where a cfg variant must be authored, and the capture-pass truncation trap (2026-12-06)

**Correction.** An earlier version of this section claimed a 475-root batch "reached the analyzer zero times"
and that writing to the staging dirs changes nothing. Both were wrong, and the error came from reading a staging
file that had already been overwritten. The verified mechanism is below.

**Where a variant must be authored: the tree's own `recomp/`.** From `tools/aot-trial.sh`:

- `:44-45` — `rm -rf "$RECDIR"; cp -r "$PORT/recomp" "$RECDIR"`. `RECDIR` is a fresh copy of the tree's cfg, so
  authoring into `RECDIR` directly is a no-op (it is deleted first).
- `:57` — `ingest_disassembly_authority.py --cfg-dir "$RECDIR" --out-dir "$AUTHDIR"`; the exit-width, dispatch
  and `ram_routine` passes act on `$AUTHDIR`.
- `:103` — `generate --cfg-dir "$ROOT/$AUTHDIR"`. **`AUTHDIR` is the generator's input, and hand-authored roots
  from the tree's cfg do reach it.** Verified: a 405-root batch appears in
  `build/authority-cfg-aot-hbbatch/bankc0.cfg` (37), `bankc1.cfg` (203), `bankc2.cfg` (37), `bankc5.cfg` (98)
  and `bankee.cfg` (30).

**The trap: two passes rewrite their cfg file from the head only.** `tools/dispatch_from_capture.py` (:119) and
`tools/ram_routines_from_capture.py` (:191) both do `open(path, "w")` and write `head + BEGIN…END`, where `head`
is the text **before** their BEGIN marker. Every line *below* the marker therefore disappears on the next
generation — silently, with no warning. In the 475-root batch this cost exactly 70 roots (bankc3 67, bank7e 3,
which are the two files those passes own); the other 405 survived and the tree is a real 405-root experiment,
with 406 nodes at the declared PCs, all `aot_eligible` and `reasons: []`.

**Rule.** Author roots in the tree's own `recomp/bankXX.cfg`, and if that file carries a
`# >>> BEGIN capture …` block, place them **above** the marker (or use a bank whose cfg has no such block). Then
verify by grepping **`AUTHDIR`**, not the tree and not the staging copies. Corollary: a manifest is evidence
about a variant only if its mtime postdates the regen, and counts must be read from that file.

## 24. The Rust-analyzer levers are closed (2026-12-06)

A read-only map of the three generator-refusal classes, with the settlement of each. The baseline against which
the bounds below are stated is `build/saverun/v3corpus/summary.tsv` = 322,800,773 insns / 1,144,345,046 cycles
= 2.2587%; §18's 1,253,098,209-cycle denominator is the **capture** total, which over-counts, so §18's
percentages are capture shares and must not be read as corpus shares.

| class | nodes | setter | bound | verdict |
|---|---:|---|---|---|
| `authority_conflict` | 486 | `decoder.rs:1140-1152` | 0.05–0.2% of interpreted | **closed** |
| `structural_poison` (BRK) | 146 | `analyze.rs:681-684` | **empty** | **closed** |
| `truncated_call_continuation` / `unproven_callee_exit` | 1,833 / 1,433 | `decoder.rs:965-971` | ~0.126% corpus movement | **closed** |

- **`authority_conflict` is self-contradicting.** The condition (`decoder.rs:1140`) compares the reassembly
  against the entry-width decode; the authority byte is exactly the byte the body must preserve, so accepting a
  different width means emitting a body from a width the authority does not assert. The §13 experiment
  (`force_variant_at` at both caller sites, pins removed) produced **403/404 byte-identical generated sources —
  0 movement**: the conflict lives *inside* the node body and cannot be cleared from outside.
- **`brk` is empty, not merely risky.** The 146 poison nodes sit on 138 distinct sites — 126 in the
  `$03/$43/$83/$C3` mirror quartet (one physical ROM site set) and 20 in `$7E`. `brk_rti`'s first clause
  (`v2/brk_rti.py:24`, byte at the site == `0x00`) fails for all but one: the sites carry a byte != `0x00`. The
  single `0x00` site (`$43921F`/`$C3921F`) fails the second clause instead — the native BRK vector read is a dead
  `0xFFFF`, not a bare `RTI`. So **nothing reaches `brk_rti`** and the lever converts no site. (An earlier note in
  this campaign that the `brk_at_7E7*` family is "WRAM code terminated by BRK" was wrong and is retracted; the
  WRAM sites are refused by a different mechanism.)
- **The exit-fact pipeline is already largely worked.** 1,833 nodes and 14.65% of ROM bytes look like headroom,
  but the corpus-visible asks are dominated by zero-cost entries (43 asks / 42 zero-cost for c3), and the
  recorded results are nulls (`c3var`, `c3gap`, `exitvar2`; `docs/research/38` §4). A wrong exit fact is also
  the one proven reversal: the `c018a3` pin deletion moved the corpus from 2.0511% to 2.2640%.

**Consequence: no Rust-analyzer change is worth building.** The analysis-blocked class is work-RAM, and its
blocker is the *emission* path (`ram_routine` / `region_pacing` / handback), not the refusal rule. Combined with
§21 (the dispatch tables are complete and consulted only at hand-backs) and §22 (no sub-baseline run is clean),
the campaign's remaining levers are all in emission and timing — not in analysis.

## 25. The emitter refusal surface is also closed (2026-12-06)

Full map: `build/bisect/emitter-refusal-surface.md` (S1–S6, git-ignored).

- **`plan()`'s `actual == count` guard (`region_pacing.py:91`) refuses nothing measurable.** It is a
  lowering-shape tripwire (0, or 2+, bus calls from generated code), not a WRAM blocker: the emitted WRAM
  `ram_routine` bodies pass it, and a paced WRAM body can satisfy it today.
- **What refuses WRAM execution is the runner, not the emitter.** `interp_bridge.c:3494`'s `is_call` gate bounces
  only JSR/JSL landings and NMI, never the WRAM jump table; `cpu_state.c:1433` excludes banks `$7E`/`$7F` from
  resume. The 23 unemitted WRAM blobs are refused by the analyzer's `exit_pass` reasons. **A `region_pacing.py`
  change cannot move the WRAM lever (2.18% of the game).**
- **Marker census corrected:** `unmodeled region-paced instruction` is **131** sites tree-wide across all 404
  generated files (an earlier count of 82 from a single tree was stale); the class is ~0.03% of interpreted work.
  `interp_tier_dispatch_balanced` call sites in the shipped `port/src/gen/` = **0**; `/* native-mode pacing only */`
  = 0. The `region_pointers.py` class is empty in this build (0 `_rp_` recipes).
- **The one large guard class is the 1,753 S-window hand-backs** (`emit_function.py:2418-2426`: if the guest stack
  is inside `$1FFB–$6005`, the body returns to the interpreter before the resume switch). That is the same guard
  §21 identifies on the `C50004`/`C311xx`/`C00564` node heads (`MMIO remains authoritative LLE`), and it is a
  runtime predicate with no emitted marker, so its cycle share is not measurable statically.

**Consequence: the emitter owns nothing large.** Both named large classes — idle-poll replay and analysis
disposition — are outside it. With §24 (analysis closed) and §22 (no clean large reduction), every remaining
lever for the campaign is the timing/divergence question, plus the single clean cfg win of §22.

## 26. The −5% and −10% reductions are real, complete, and share ONE divergence (2026-12-06)

A prior note treated the 290,347,825 figure as a mis-recorded run that "never reproduced". That is wrong, and
the correction changes the campaign's position from *no large reduction is shippable* to *one divergence
blocks two large reductions*. The three runs below are each a complete 55-save corpus pass whose own
`summary.tsv` sums as shown (fields: `interp-stats exit f=20000 insns=N cycles=C of T`, per
`build/saverun/<run>/summary.tsv`; share is the cycle-weighted `sum(C)/sum(T)`, per §22's units rule).

| run | binary md5 | interpreted insns | cycles | share | delta | divergent saves |
|---|---|---|---|---|---|---|
| `v3corpus` (baseline) | `d5569638cdda5d14` | 322,800,773 | 1,144,345,046 | 2.2587% | — | 0 |
| `disp` | `c8d43650c5706a98` | 306,702,480 | 1,081,362,859 | 2.1344% | **−4.99%** | 2 |
| `paced` | `c4cb64edf48da681` | 290,347,825 | 1,036,798,868 | 2.0464% | **−10.05%** | 2 |
| `handback` | `04735fafda35e27a` | 321,807,781 (53 rows) | — | — | −0.31% | 0 |

Two facts that had been confused with each other:

- **The divergent dumps are reproducible, not stale.** A fresh run of the divergent binary
  (`build/saverun/paced/w1/FinalFantasyIiiSNESRecomp`, identical bytes to `build/pt1/` and `build/pt2/`,
  md5 `c4cb64edf48da6817aa7751285802131`) on `ff3_save02-s3` at frame 20000 gives `f20000.wram.bin` md5
  `e150cf6c970f975e1ac24bc77a41a49f` — byte-for-byte the recorded divergent value — while the baseline gives
  `6d56e79e7c5ec4cefc6450cf2632af4c`. Two further binaries (`disp`, and the very same `c4cb64ed`) reproduce
  it independently.
- **`disp` diverges on the same two saves** (`ff3_save02-s3`, `ff6save23Perfect_TriangleIsland-s1`), verified
  by `tools/dump-diff.py` over all 71 save-dirs present in both trees: 69 CLEAN, 2 DIVERGENT. Any record of
  `disp` as clean is wrong.

**The divergent program is not regenerable.** `build/pt1/` and `build/pt2/` are install copies (a binary plus
build stubs) with no `src/gen`; `build/port-pace` — the tree named for the `paced` variant — now builds to the
*control* binary (`a6aa1f7b`), and all ten of its `recomp/*.cfg` carry 0 `func` lines, so the `paced` variant
was flag-driven (`--region-paced`), not cfg-driven, and no surviving tree emits it. The only artifacts of that
program are the binaries.

**Consequence for the campaign.** The reductions are not the problem; their single shared divergence is. One
root cause, on two saves, in two independent region-level reductions (different binary md5s, identical
divergent output) is the whole of the blocker — and the baseline's 53 byte-identical saves prove the compiled
clock model is sound in general. Localising that one divergence converts −5% and −10% from measurements into
shippable builds, and is the prerequisite for the wasm goal.

## 27. The divergence is localised: a WRAM value at frames 15000–17500 (2026-12-06)

`tools/dump-diff.py`'s frame companion (`build/divcheck/ladder.py`, written for the purpose) runs both binaries
on one save with an identical dump ladder and md5-compares every state artifact per rung. On `ff3_save02-s3`,
baseline (`d5569638`) vs the divergent `paced` binary (`c4cb64ed`):

| frame | wram | vram | cgram | oam |
|---|---|---|---|---|
| 10000 | same | same | same | same |
| 12500 | same | same | same | same |
| 15000 | same | same | same | same |
| **17500** | **diff** | same | same | same |
| 20000 | diff | diff | diff | diff |

`FIRST_DIVERGING_FRAME=17500` on a 2500-frame grid; a 100-frame grid inside it narrows to
**`FIRST_DIVERGING_FRAME=17200`** (17100 same, 17200 diff; `build/divcheck/lad3.log`). Three things this settles
and one it does not:

- **It is not a decode error.** A mis-decoded body corrupts at its first execution, and the guest state is
  byte-identical for 17,200 frames under two builds with substantially different promoted-body sets.
- **It is independent of how much is compiled away.** Two different binaries with different interpreted
  populations — `paced` (2.4780% at f20000) and `disp` (2.5666%) — land on the *same* divergent state
  (`e150cf6c970f`), so the divergence is not a property of any one promoted body.
- **Do not read the WRAM-only rungs as "not a beam/PPU-timing event".** The ladder compares whole-file md5s,
  not offsets: at 17200 it says *some* WRAM byte differs and the PPU artifacts do not yet — which is exactly the
  signature of a divergent `$7E:0630`-family byte, i.e. of the **write-only PPU beam latch** itself. An offset
  dump is required to settle it, and `tools/dump-diff.py --frame f17200` supplies it.
- **What it does NOT establish:** which byte. Per `docs/research/48`, the first divergence from boot *is* `$7E:0630`
  — the field loop's own beam measurement, write-only, no consumer, and **inside** the accepted mask — so this
  window very likely contains that same observable rather than a new one. See doc 42 §24.7 for the per-byte onset
  family this belongs to, and §24.24 for why the charge-ledger track closed without attribution.

`sram`, `dma.tsv` and `ppuw.tsv` never differ at any rung.

**Two limits on the above, so it is not over-read (delegated check, 2026-12-06).**

1. **This is a generation-vs-generation comparison, not AOT-vs-reference.** Both sides are builds of the same
   committed tree under two different generations (`paced` `c4cb64ed` vs baseline `d5569638`); neither has been
   compared to the all-LLE reference at these frames. So the run establishes that the two builds differ, not
   which one is right — a state difference is shown, not a defect.
2. **Frame 17,200 is a corpus-only onset and matches nothing recorded.** The recorded onset set lives in
   `build/bisect/dumps_*`, and doc 42 §24.8a establishes those windows are the **no-input idle-boot** corpus —
   not this movie-driven story save. Within the 15,000–17,500 window those artifacts differ only at `$0F230`
   (chronic, and in the mask) and `$000E0` (a 40-frame cadence); neither is `0x0023` or the dump-offset `0x000E`,
   and doc 46 §4/§8.2 already settled that `0x000E` and `$000E0` are distinct bytes. Their grids are stride-50,
   which cannot resolve a 1-byte, 1-of-50-save event anyway. Identity of the 17,200 byte is therefore **open**;
   pinning it to ±10 frames is one more ladder run (`17100..17200` step 10) over the same two binaries.

  **Update (2026-12-06 over<notes>) — that run is done; onset is `f17105`, and it is a cycle-timing event.**
  A fine ladder (15000…17200 by 500/100/50/5) over clean `d5569638` vs divergent `f37a0418` gives
  `FIRST_DIVERGING_FRAME=17105` (17100 same, 17105 diff). The master-clock offset is **0 at every frame up to
  17100**, then nonzero and oscillating from the fade onset (17105 Δ+2, 17110 Δ+8, 17150 Δ+6, 17200 Δ+4). The
  two trajectories are byte-identical until the fade/beam routine engages, so the divergence is a **compiled
  body whose emulated master-clock charge is wrong from the fade onset** — not a decode error, not a
  generation-vs-generation state wobble, and not the 29 ROM-alias blocks. The force-LLE(29) runtime test (7
  merged ranges armed via `SNESRECOMP_FORCE_LLE`, movie channel) left the f17200 dump **byte-identical to the
  unforced divergent** (+2295 interp insns over the whole movie), falsifying the 29-as-mechanism hypothesis; the
  zone this window "very likely contains" is the doc-50 clock-read surface, not `$0630`. Record:
  `docs/status/2026-12-06-way-forward.md` §11.

## 28. DECISIVE: the baseline matches the all-LLE reference at frame 17200; the −10% build does not (2026-12-06)

§27's first limit is now closed, and it resolves the direction of the whole campaign. The all-LLE reference
(`build/port-lle/build-cosim`, md5 `bb9bce9a772d13cf`, 93.7406% interpreted) was run on the same corpus save
with the same input and offset and dumped at frame 17200 (`build/divcheck/lle`). Comparing each AOT build to it:

| pair at frame 17200 | verdict |
|---|---|
| **baseline `v3corpus` (`d5569638`) vs reference** | **CLEAN — all seven artifacts byte-identical** |
| **`paced` (`c4cb64ed`, −10.05%) vs reference** | **DIVERGENT** — `inidisp` 1 vs 15; wram 15 bytes, 0 in mask, 15 outside, first `0x0023` (0D vs 08); 120,317 framebuffer bytes |

Three things follow, and they change the plan:

1. **The baseline is correct.** A 2.2587%-interpreted AOT build reproduces the all-LLE reference exactly at the
   divergence frame — strong evidence for the baseline and for the compiled path in general, and further
   support for the 53/55 byte-identical result of §22.
2. **The −10% reduction is genuinely defective**, in **consumed** state, with **zero** bytes inside the mask.
   So this divergence is *not* the write-only `$7E:0630` latch of doc 48 — that one cannot propagate and is
   masked; this one changes the display register and a third of the frame. The two must not be conflated again,
   and the benign reading of the reduced builds does not survive this measurement.
3. **The −5% and −10% builds are therefore not shippable** until this is attributed and fixed. The campaign's
   remaining work is not "find a reduction" but "make a measured reduction correct" — which is also the
   prerequisite for the wasm goal.

Method notes: same corpus save (`ff3_save02-s3`), same `TAS_INPUT`/`TAS_SRAM`, `FF3_INPUT_OFFSET=0`, same frame
count on all three runs, one emulator process at a time. `inidisp` is reported as 1 vs 15 in one direction and
15 vs 1 in the other depending on argument order — the pair is the fact, the order is the argument order.

### 28.1 The complete differing-byte list at frame 17200, and what it suggests

All 15 WRAM bytes that differ between baseline and `paced` at the onset frame, with the all-LLE reference's
value beside them (the baseline equals the reference on every one — the reference column exists to show that):

| offset | baseline | `paced` | reference | note |
|---|---|---|---|---|
| `$00023` | 08 | 0D | 08 | |
| `$00026`–`$00027` | 43 43 | 7D 7D | 43 43 | one 16-bit value, both bytes |
| `$00044` | 0F | 01 | 0F | **equals `inidisp`, in value and direction** |
| `$000CF` | 88 | 8D | 88 | |
| `$00200` | 00 | 04 | 00 | |
| `$0021E` | 37 | 3C | 37 | |
| `$033CA` | 00 | FF | 00 | |
| `$036EA`–`$036F6` | 0C ×7 | 06 ×7 | 0C ×7 | seven entries, stride 2, every one **halved** |

Observations, not conclusions: `$00044` matches `inidisp` exactly (0x0F vs 0x01), and the seven-entry
stride-2 table at `$036EA` is uniformly halved (0x0C → 0x06). Together with the 120,317 differing framebuffer
bytes and the display register, the shape is a **screen-brightness / fade-state** divergence rather than a
random memory corruption — the reduced build is at a different point in (or a different rate of) a fade. That
is a hypothesis for the next instrument to test, not a finding; the decisive experiment is still doc 50's
clock-read trace, with the force-LLE range (Track B item 1) as the bisection tool.

Zero of the 15 are inside the accepted mask, so no mask setting forgives any of this.

## 29. The runtime force-LLE range works (verified 2026-12-06)

`SNESRECOMP_FORCE_LLE=lo-hi` forces an address range back to the interpreter at each of the bridge's four
AOT-bounce sites (stop-pc dispatch, compiled resume, NMI landing, is_call/`bounce_ok`). Implemented in the
fork as branch `ffvi/force-lle-range` on the framework fork; Top Gear's `TG_PORT_SKIP`
(`docs/research/41` item 1). This is the runtime bisection `docs/research/42` §24.24 records as impossible
today: it is what lets us ask *which* AOT region a divergence requires, rather than recompiling to find out.

Verified on the standalone 64-bit build of the fork (reconfigured `SNES_COSIM=OFF`, relinked in 44 s), save
`ff3_save02-s3`, input+SRAM from `build/saves/corpus`, `FF3_INPUT_OFFSET=0`, 500 frames, `tools/tas-run.sh`:

| build | insns | cycles | share |
|---|---|---|---|
| unarmed | **1,043,246** | 3,692,016 | 13.9547% |
| `SNESRECOMP_FORCE_LLE=0xC00000-0xC0FFFF` | **1,469,420** | 5,110,933 | 19.3178% |

Both acceptance outcomes hold: (1) unset is **byte-for-byte the published control** — 1,043,246 / 3,692,016,
identical to `build/flerun/fleA` and to the recorded v3corpus row, so the switch is inert when off; and (2)
armed with a range that really does contain live code the count **rises by 426,174 instructions (+40.9%)**,
and the run prints `[force_lle] 1 range(s) armed from 0xC00000-0xC0FFFF`. It does not silently do nothing.

Caveat, stated because it bounds what this proves: the rise is evidence the hook *engages*, not yet evidence
that it names a region correctly in a divergent build. That use — arming it in the `paced` tree and watching
whether the frame-17200 divergence disappears — is the next experiment and is unrun. The two earlier armed
attempts failed for a reason worth keeping: the first used a **cosim** build (the wrong class; it runs LLE
frames and waits for a peer, and its 500-frame count is 1,276,386, not 1,043,246), and its binary was
mis-identified.

## 30. The reproduction trap: a relative TAS_INPUT plays no input (fixed, 2026-12-06)

**Symptom.** A fresh run of the recorded baseline binary did not reproduce the recorded trajectory, and the
disagreement looked structural rather than clerical. At f=9999: master clock identical (`3573629534` vs
`3573629546`, the beam boundary is fixed at 357,398 master/frame) but `g_cpu.cycles` 441,252,695 against the
recorded 454,230,538 (2.9% low), drifting from roughly frame 500 and separating the guest state before frame
10000. Because the master clock agreed and only the CPU-cycle sum did not, the natural reading was a
provenance or timing-accounting defect — across three different binaries, including the recorded one.

**Cause.** `tools/tas-run.sh` passed `TAS_INPUT` through verbatim as `FF3_INPUT_FILE`, and the host runs with
**cwd = its own exe dir**. A relative `TAS_INPUT` therefore resolved inside the run directory, the host logged
`ff3-input: cannot open <path>`, and the movie never loaded — while `fclk` and `interp-stats` still printed, so
the run looked like a valid measurement. With **no controller input** the guest takes a different path from
early on; per frame it executes ~1% fewer guest cycles, and the fixed beam boundary keeps the master clock
aligned. Nothing in the output said "input missing" unless you read stderr for it.

This is the *second* occurrence: the 2026-12-05 playthrough coverage dataset was destroyed the same way (a
4-hour run that looked complete and captured nothing). The lesson was recorded then for `FF3_INPUT_FILE` and
`SNESRECOMP_COVERAGE_DIR`, but not enforced in the script for `TAS_INPUT`/`TAS_SRAM`.

**Fix** (`tools/tas-run.sh`, commit `c5c8b59`): `readlink -f` both `TAS_INPUT` and `TAS_SRAM` before use, as the
script already did for `SNESRECOMP_COVERAGE_DIR`, and after the run exit 3 if stderr contains
`ff3-input: cannot open`, so the corpus runner marks the save failed instead of recording a number.

**Verified corrections.** With absolute paths the recorded trajectory reproduces exactly — `fclk f=9999
master=3573629534 cycles=454230538`, `ff3-input: 1440 events from /abs/path`, and at f10000 the `regs.json` and
`sram.bin` dumps are byte-identical to the record. Re-run with the movie loading:

| run | frames | insns | share | vs reference |
|---|---|---|---|---|
| baseline tree (`port-fle` standalone) | 17200 | 7,073,051 | 3.24% | **CLEAN** (T=777,158,067, the record) |
| same, input-less (the bug) | 17200 | 40,798,555 | 19.95% | DIVERGENT |
| force-LLE unarmed @500 | 500 | 1,043,246 | 13.9547% | the published control |
| force-LLE armed `0xC00000-0xC0FFFF` @500 | 500 | 1,469,420 | 19.3178% | +40.9%, marker printed |

The §29 force-LLE result survives unchanged (both arms now verified with the movie loading). The lesson for
the campaign: a run that prints `fclk` and `interp-stats` is **not** evidence that it read its input; check the
`ff3-input:` line, and let the script fail loudly when it is missing.
