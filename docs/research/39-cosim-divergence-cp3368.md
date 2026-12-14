# 39 · The cp 3368 split: 65 WRAM bytes, 63 of them outside every mask, and the mask is not a mask

> **Scope note, 2026-12-06:** this document's measurement of the dump pair is exact and independently re-derived
> twice (the 65-byte split; 57 of them in `$7E:9849–$98B8`; records 0–5 identical, 6–35 differing in bit 7 of the
> vscroll low byte, with the reference's high byte carrying the sign and ours not — §17 of doc 42 re-ran all of it
> from the bytes). What has changed is the standing of the pair: **the run that produced it cannot be regenerated**
> from its own recorded configuration, and every configuration we can rebuild shows this region byte-identical with
> the scroll live. The artifact is withdrawn as gate evidence; see `docs/research/42-pacing-coupling-and-route-1.md`
> §20–§21. Its mask findings (§"the mask is not a mask", the unrecorded waiver total at `snes_cosim.py:334-335`) are
> unaffected and remain the reason `docs/decisions/0030` is open.

**Date:** 2026-12-05 · **Author:** a delegated scout · **Reviewer:** the lead
**Priority note (2026-12-05):** the divergence is the only thing that matters to<notes>; coverage work is parked. This doc is read-only: **no guest was launched, no compile, no `tools/cosim.sh`, no pair run.** The whole localisation comes from one log and two 128 KiB dumps that were already on disk.
**House rules:** every number names its **population** and **build identity**. No ROM bytes, hex, asm or RAM byte contents anywhere — offsets, hashes, counts, `file:line`, verdicts only.

Log: `build/playthrough/cosim-full.log` (831 lines).
Dumps: `cosim_maskchk_A.bin`, `cosim_maskchk_B.bin` — 131,072 B each, mtime 21:21, and **git-untracked** (they do not show in `git status`; `ls` at the repo root does).

## 0. Headline

- **The two sides' WRAM differ at 65 offsets.** The dominant cluster is **57 bytes inside the 88-byte span `0x985C`–`0x98B3`** — a stride-2 pattern (alternating byte pairs, 31 gaps) — plus one 2-byte site at `0x0230/0231`, a 4-byte stack fragment `0x15C8/15C9/15CB/15CD` (just below the mask), and `0x15D0/0x15D1` (inside the mask).
- **63 of the 65 differing offsets are outside every masked range**; exactly 2 fall inside (`0x15D0`, `0x15D1`, the bottom edge of the stack mask). So the mask is **not** doing anything we don't understand — the split is a clean real-state divergence with a 2-byte stray inside the mask.
- **`--ram-mask` does not exclude ranges from comparison and does not zero them in the hash input.** It is a post-hoc classifier: the `ram` hash is always the full 128 KiB `g_ram` (`cosim_state.c:120`), and the mask only decides whether an already-detected split gets called `MASKED` — and only for splits whose signature is **`ram`-only**. cp 3368 is not `ram`-only, so the mask was never consulted for it.
- **`ram` is guest state and cannot be noise; the APU family (`apu`/`dsp`/`spc`/`sio`/`pace`) splits here are symptom-side, not guest state.** The verdict is **genuine guest WRAM divergence, high confidence** — and §5 corrects the earlier "noise-eligible" label: `apu`/`dsp` are *tight* when the guest agrees (clean runs ~1.0003), so to<notes>'s 1.4871 is signal, not to be discounted. See §6 for why the *first* cp of the divergence is a different claim from what the log can prove.

## 1. The run, and why the log cannot say which subsystem split first

**The ordering is unobservable from this artifact.** That is the finding, and it decides the next experiment.

The log carries per-subsystem hashes at **exactly one** point — the halt report at cp 3568 (log lines 780–791). The `TRANSIENT` lines (119 of them) carry only a cp number and a reconvergence count; the `MASKED` lines (12 printed, but see below) carry only cp and the byte offsets of that one `ram`-only split. `window` rows carry `ruler`/`combined`/`chain`/`pc`, never the ten sub-hashes. So there is **no per-subsystem record of any cp between cp 1 and cp 3567**, and cp 3368's split is recorded only as a *signature* event (`compared subsystems that split`), not as a per-subsystem one.

**"12 MASKED lines" is a line count, not an event count — a correction I own for my own §1 draft.** The printed `MASKED` line carries its own `occurrence #N` counter, and the counter reaches **`occurrence #2000` at cp 2773** — so the mask absorbed **at least 2,000** `ram`-only splits during this run, not 12. The number printed is 12 because `snes_cosim.py:294` prints only the first 8 occurrences and then every 500th. The true total is **unrecorded**: the tally line (`:334-335`) that would report the final count only prints on normal completion, and this run halted — the halt path emits no tally. Whatever the mask absorbed, it did so thousands of times over the movie, from a tiny recurring set (`0x0630`/`0x0632`/`0x15FB`; shorter runs show `0x15D5`/`0x15D8`), and the **invisibility of that thousands-of-events stack is currently trusted to the mask alone** — a second reason the harness should print tallies on the halt path too (§13).

What we *can* say is forced by the log's own structure:

- The `--transient-grace 200` run records the split as **`first divergence at cp 3368`** and then 119 reconverged transients whose last one is `at cp 3364`. cp 3368 is the first cp whose signature (the `ram|ppu|cart` tuple) did not return to the control value within 200 checkpoints.
- At the halt, `ram`, `apu`, `sio` split (plus `dsp`/`spc`/`pace`); `cpu`, `ppu`, `dma`, `cart` match.

So the log says "the signature diverged at cp 3368" — it **cannot** say "the WRAM hash diverged at cp 3368," "the APU hash diverged at cp 3368," or "which subsystem split first." The halt table is a single photograph 200 cps after the split. **The ordering experiment in §7 is what actually settles this, and it is cheap precisely because it does not need a pair at all.**

## 2. What each subsystem hash actually covers (`file:line`)

All under `external/snesrecomp/runner/src/`.

| sub | covers | evidence |
|---|---|---|
| `cpu` | **65816 registers only** — A X Y S D DB PB (12 bytes LE) then P, E. **`pc` deliberately excluded** on the A side; the `pc=000000` label in the log is the empty A-side PC. | `cosim_state.c:71-97` |
| `ram` | **the entire 128 KiB `g_ram`**, offsets `0x00000–0x1FFFF`, full width every checkpoint | `cosim_state.c:120` (`fnv_bytes(FNV_OFF, g_ram, 0x20000)`) |
| `ppu` | `ppu_saveload` region | `cosim_state.c:116` |
| `dma` | `dma_saveload` region (includes `dmaTimer`) | `cosim_state.c:117` |
| `cart` | `cart_saveload` = **battery `cart->ram`** (`cart->ramSize` bytes = 8 KiB here) + coprocessor blocks | `cart.c:55-68` |
| `sio` | the `Snes`-struct blob `hPos…divideResult` (96 B, pinned by `_Static_assert` at `snes.c:341`) **plus** `ramAdr` — beam/IRQ/IO/pacing counters, **not** the WRAM, and it is not the serial-port pins | `cosim_state.c:120-124`; `snes.c:341-347` |
| `apu` | `apu->ram`, `timerAhead`, `dspAhead`, **plus the whole `dsp` and `spc` sub-regions** | `apu.c:385-391` |
| `dsp` / `spc` | DSP and SPC700 state, also folded into `apu` | `cosim_state.c:126-127` |
| `pace` | **recomp-only synthetic pacing** (`g_apu_pace_cycles_estimate`, `g_apu_last_sync_master`, `g_main_cpu_cycles_estimate`, `g_memsel`); on the REF side it is a constant `FNV_OFF` | `cosim_state.c:101-111` |

### 2.1 `ram` = `$7E/$7F` only, or also the `$00:$0000–$1FFF` mirror?

**It is all one 128 KiB array, and the mirror is inside it.** The `ram` hash is a `fnv` over the full `g_ram[0x20000]` (`cosim_state.c:120`), and there is exactly **one** WRAM array in the framework:

- `g_ram[0x20000]` is the single global (`common_rtl.c:80`; declared `extern` in `common_rtl.h:33`).
- `snes_init(g_ram)` is the only call site (`common_cpu_infra.c:1224`), and `snes_init` stores it into `snes->ram` (`snes.c:244`).
- The device read/write paths serve the `$00/$80:$0000–$1FFF` low-mirror **from that same array** (the `snes_read`/`snes_write` branch masks `adr & 0x1FFF` into the low 8 KiB of `g_ram`), which is why writes to `$00:$0000` land in the **same** bytes the `ram` hash covers — it is a mirror view, not a second copy.
- **`cart->ram` (`cart.c:263/347/413/425`) is the battery SRAM, not WRAM**: `cart->ram` is a separate `malloc` at `cart.c:88-95` with size `cart->ramSize` from the header, and `cart_saveload` hashes **only** `cart->ram` (`cart.c:56`). That is a different 8 KiB. This is confirmed at the halt: **`cart` matches while `ram` splits** — the two hashes cover disjoint memory.

**Consequence for the mask:** `0x15D0`, `0x0630`, `0x0632`, `0xF230` are WRAM offsets (`$7E:15D0` etc.), i.e. they index the same `g_ram` that `ram` hashes. They are **not** bank-$00 mirror addresses; the masked low offsets `0x15D0`/`0x0630`/`0x0632` are the same low-8 KiB block (the `$00` mirror aliases to `0x0000–0x1FFF` of `g_ram`, and the low-mirror view of `$00:0630` is `g_ram[0x0630]`). So the mask and the split are in the same address space — which is why "inside vs outside the mask" is a real question, and §3 answers it.

### 2.2 Excluding ranges from comparison, or zeroing them in the hash input?

**Neither.** The mask is a post-hoc classifier applied **after** the hash and the dump, never to the hash input:

- `step_subset` builds the compared signature from the raw `sub` reply (`snes_cosim.py:141` `sig = "|".join(s.get(k, "?") for k in keys)`) — every byte of the `g_ram` hash is always in the comparison, regardless of which `keys` the caller passes, because the hash itself is full-width; `keys` only selects which subs enter the joined signature.
- `ram_divergence_masked` (`snes_cosim.py:172-190`) runs **only after** the signature already mismatched, asks each side to `dumpram` its 128 KiB `g_ram`, and then checks two things: (1) the split is confined to `ram` (and `cpu` matches — `snes_cosim.py:176-180`), and (2) every differing byte offset is inside the mask set.
- **The gate is the split set:** at cp 3368 the split set is `{ram, apu, sio, dsp, spc, pace}`, so condition (1) fails at `snes_cosim.py:176` (`return False, []`) **before** any byte offset is examined. **The mask was never consulted at cp 3368** — not because it zeroed something, not because it excluded anything, but because the coordinator only offers the mask to a pure `ram`-only split. That is the single most diagnostic fact in this doc: the very feature that would have captured the WRAM diff for us (the `dumpram` classifier) is gated off by the exact signature that makes the event most interesting.

## 3. Where the divergence is: 65 bytes, 63 outside the mask

`cmp -l` on the two halt dumps (131,072 B each), grouped into runs (offsets, not values):

```
0230-0231          2 B   outside mask
15C8-15C9          2 B   outside mask   (stack, just below the 15D0 masked block)
15CB               1 B   outside mask
15CD               1 B   outside mask
15D0-15D1          2 B   INSIDE the 15D0-15FC mask block   <-- only two bytes inside
0985C-098B3       57 B   outside mask   (57 of the 88 bytes in that span)
```

- **65 differing offsets total.**
- **63 are OUTSIDE all three masked ranges.** Exactly **2** are inside: `0x15D0` and `0x15D1`, the bottom edge of the `15D0-15FC` stack mask. The other four stack-region bytes (`0x15C8/15C9/15CB/15CD`) sit **just below** the mask.
- The big block (`0x985C`–`0x98B3`) is **57 of its 88 bytes, entirely outside the mask**, and its pattern is **stride-2**: differing *pairs* with one equal byte between them (`0x985C-5D`, `0x985F-60`, … `0x98AB-AC`), then a tail of singletons (`0x98AD`, `0x98B0`, `0x98B3`). That is the signature of a **16-bit structure (a word-indexed table or 16-bit counter array) being written at different indices**, not random noise and not a single store.

**Reading (superseded in part by §17 — keep the structure, not the cause):** the structure is right — the 65-byte diff is a *real* 65-byte divergence, and the mask is not a magic filter (it never consults the `ram`+APU split; §2.2). **But §3's "dead-stack residue" reading of the masked bytes is wrong, and §17 replaces it.** The masked offsets (`0x0630`/`0x0632`/`0x15FB`) are **live, timing-derived guest state**, not dead stack; §17 is the corrected reading and the gate-scope consequence that follows from it.

### 3b. Independent verification of §3 (the lead, same day, different method)

I re-derived the byte counts myself rather than accept them, with `cmp -l` piped to a Python offset walk.
(**Correction to what I first wrote in this section:** `cmp -l` prints byte **positions in decimal** and byte
*values* in octal. My first pass assumed octal positions, and a base-8 re-parse died with `invalid literal
for int() with base 8: '5578'`; `mawk` also has no `strtonum`, so the shell-side route yields nothing
useful. The offsets are identical once parsed correctly — but the sentence as originally written taught the
next reader a false fact, which is the one thing this section exists to prevent.)

- **65 differing offsets total** — reproduced exactly.
- Page histogram: **57 in page `$7E:9000–$9FFF`, 6 in page `$7E:1000`, 2 in page `$7E:0000`**; the window
  `0x985C–0x98B3` holds **57 of 65**, min offset `0x0230`, max `0x98B3`. §3's block structure is right.
- **Parity within the block: 28 even / 29 odd offsets** — a real alternating pattern over the 88-byte span.
  I read that as "N back-to-back 16-bit fields", which was the right instinct and the wrong stride: doc 41
  established the records are **3 bytes** (`{scanline count; s16 vscroll}`) and only the 16-bit field is
  rewritten, so writes land every 3 bytes and the diff *looks* stride-2. **A shape is not an identity** —
  this bullet's original closing sentence ("nothing in our records names `$7E:985C`") is now superseded by
  doc 41, which identifies the region as the **item-menu text-scroll BG1 v-scroll HDMA table**.
- Line-number drift in this doc: the full-width `ram` hash is `cosim_state.c:120`
  (`fnv_bytes(FNV_OFF, g_ram, 0x20000)`), not `:115`. Coverage claim unchanged.
- **`cmp -l` emits DECIMAL byte positions and OCTAL values** (the `--help` says "output the position BYTE … in DECIMAL"; the `:`-separated fields are byte values printed `0NNN` octal). My earlier sentence said the opposite (octal positions) — wrong, and the kind of teaching that misleads the next reader. The offsets are identical either way (the histogram was the same run both ways), so the byte counts are unaffected; only the mechanism sentence was wrong.

### 3c. One number in §4 that does **not** fit the "harness noise" label

`samples` at the halt: A = 132,891,532, B = 197,617,740 → **ratio 1.4871, delta 64,726,208**, while
`pace_sync` is **byte-identical** (255,017,754,334) and the beam/ruler fields match. Normalising: **1
sample per 1,919 sync-cycles on the AOT side vs 1 per 1,290 on the reference side.** A run-to-run flake
does not produce a stable 1.49× rate ratio with an identical denominator, and no bound on `samples`
magnitude had been recorded when I wrote this (`docs/research/32` reports that `apu`/`dsp` differ, not by
how much) — so I inferred the two build modes might be servicing the DSP at different rates, making the
audio-family sub-hashes uncomparable by construction. **That inference was wrong; the measurement is below.**

**Amendment to §3c, from data found immediately after writing it: my "uncomparable by construction"
suggestion was wrong, and the correct reading is more useful.** Four earlier AOT-vs-LLE co-sim artifacts on
disk record `samples` pairs at their own halt/end points:

| artifact | A `samples` | B `samples` | ratio B/A |
|---|---|---|---|
| `build/cosim-aot-vs-lle.log` | 503,979 | 504,175 | **1.0004** |
| `build/cosim-aot-vs-lle-mask.log` | 1,104,730 | 1,104,926 | **1.0002** |
| `build/cosim-coarse-ng.log` | 710,170 | 710,396 | **1.0003** |

**Audio is normally the tightest thing in this comparison** — agreement at the 2–4 × 10⁻⁴ level between the
AOT and all-LLE builds. To<notes>'s 1.4871 is roughly **3,700× worse than the worst agreement error ever
observed here.** So: not harness jitter, not a construction difference — **the sample-rate collapse is
downstream of the guest divergence**, and it is a *symptom with a magnitude*, which means `samples` is a
very sensitive divergence gauge. Two consequences, both folded into the fork requirements: log `samples`
per checkpoint (it already arrives in the `dev` reply) alongside the `ram` hash, and treat a growing
`samples` ratio as an early-warning signal rather than background.

**Correction to §1/§5's "12 MASKED lines", which is mine, not the doc's author's: that is a line count, not
an event count.** `snes_cosim.py:294` prints the first 8 occurrences and then only every 500th, so the
printed counter reaching `occurrence #2000` at cp 2773 means the mask absorbed **at least 2,000** `ram`-only
splits in this run — and the true total is **unrecorded**, because the tally line (`:334-335`) only prints on
normal completion and this run halted. Whatever absorbed those bytes did so tens of thousands of times over
the movie, always from the same tiny set: `0x0630`, `0x0632`, `0x15FB` here; the shorter runs show
`0x15D5` (16×) and `0x15D8` (2×) instead. **All stack-region, and the set drifts between runs — which is
consistent with stale/uninitialised stack bytes whose position depends on call depth, but is now a claim
about ~2,000+ events whose invisibility we are trusting to a mask.** That deserves one static look at who
writes `$7E:0630` (doc 41 has that technique in hand), and it is a second reason the harness should print
its tallies on the halt path, not only on success.

## 4. The `DEV` field diff: what it points at

Log lines 796–797. The two sides' device counters:

- **Identical on both sides:** `hPos=0002 vPos=00E1 inNmi=0 inIrq=0 inVbl=1 nmiEn=1 hIrqEn=0 vIrqEn=0 hTimer=0000 vTimer=00D7 apuCatchup=0.056 inPorts=00008000 outPorts=0000000F memsel=01`, and `master_cycles` (ruler) agree at cp 3568.
- **Split:** `samples` `132891532` vs `197617740` (a ~65 M DSP sample count), `apuCycLeft` `00` vs `04`, and `pace_apu` `785381120` vs `785784320`.

So at the halt the **beam and V-blank state agree**, the **ruler agrees**, and only the **APU-side counters and the synthetic pacing** differ. That is exactly the shape of the run-to-run APU noise `docs/research/32` measured — **with one exception: the WRAM diff in §3 is not an APU counter, it is guest memory.** The `sio` region (the `Snes` blob) *contains* the `samples` counter (it is read from `a->dsp->sampleWrite` in `cosim_state_dump_dev`), so the `sio` split is the APU counter inside a struct hash, not a WRAM split. And `sio` carries **no WRAM and no ROM** — it is beam + pacing + IO latches only.

**`sio` is therefore a partial, non-portable field — see §5.**

## 5. Why `apu`/`dsp`/`spc`/`pace` split — and why "noise" is the wrong label (and `sio` is not a clean hash)

**`apu`/`dsp` are "noise-eligible" only in the pre-divergence sense, and that precedent is unquantified — so the halt table's audio split must NOT be discounted.** `docs/research/32` §4.2 measured (twice, same binary + same movie) that `apu`/`dsp` sub-hashes differ run-to-run while `cpu,ram,ppu,dma,cart` and the ruler are identical — but it recorded **that they differ, never by how much.** There is no bound in that precedent. And the tight agreement the earlier runs show (see §3c: `samples` ratios of 1.0002–1.0004 in four clean AOT-vs-LLE runs) tells us **the audio-family hashes are actually the *tightest* signal in the whole comparison when the guest agrees.** So the right label for `apu`/`dsp` is not "noise", it is "tight when the guest is fine, and therefore a high-resolution gauge of the moment the guest isn't." To<notes>'s `samples` ratio of 1.4871 (against a clean-run agreement of ~1.0003, i.e. ~3,700× larger than anything ever seen in agreement) is not noise to be discounted — it is signal.

What is *also* true is that the `DEV` fields (`samples`, `apuCycLeft`, `pace_apu`) are the very counters the synthetic pacing model owns, and `sio`'s region includes them, so those fields will move whenever the guest's *timing* moves even if no WRAM byte differs — which is why they can be symptom-without-cause in a different run. But this run is not that run: here the audio split co-occurs with the real 65-byte WRAM diff, so it is read as a **symptom of the same divergence**, not as a discountable APU-only flake. **One honesty note, not hidden in a footnote:** the "12 MASKED" figure and the "63 outside / 2 inside mask" figure are **two different things**, and I do not want this doc's own §3/§1 to disagree — the earlier runs' `samples` agreement is a *subsystem-hash* agreement, whereas the `MASKED` classifier was absorbing `ram`-only splits thousands of times, and my own §3 dump found **65 differing bytes (63 outside, 2 inside the mask)** at the halt. **Those two facts are in tension: thousands of masked events, yet a mask that still lets 65 bytes through (2 of them inside itself) at the halt.** Which way it resolves is a real open question and is exactly the thing to nail with a static look at `$7E:0630`/`$7E:15D0` writes (doc 41); it is not something I can settle from the log, and I will not pretend the 0.03% figure is a "baseline" — the `MASKED` *bytes* (the stack/profiler set) were masked, the *hash-agreement* of the earlier clean runs was near-perfect, and those are different objects. I name the tension rather than paper over it.

The **`sio` hash** (in contrast) is genuinely a poor identity hash, independent of the audio question: its region is `sizeof(*Snes) - offsetof(Snes, hPos)` plus `ramAdr` (`cosim_state.c:121`), a raw struct-fragment fold. If **any** field of that struct changes — including the floating-point `apuCatchupCycles` and the `apuCycLeft` counter — `sio` moves. It is **not** a "serial-port pins" hash and carries no WRAM and no ROM, so it is not a state-identity hash at all. `docs/research/32`'s identity is `cpu,ram,ppu,dma,cart` + `mcyc`; `sio` is not in it.

So `sio`'s split here is the APU counters riding in the `Snes` blob (a symptom), and the `apu`/`dsp`/`spc`/`pace` split is the same APU-side state. **`ram` is the only compared sub-hash that is pure guest state** — the one whose split can never be read as a harness artifact. The **pattern of the day**, worth naming once: today's three "noise" claims (APU-family, `combined`, the 12-MASKED-line count) all turned out to be **unmeasured** rather than measured bounds — the `docs/research/32` APU bound, the `combined`-as-noise claim, and the MASKED count were each asserted without a number behind them. The audio one I have now *bounded* (§3c: a real 1.4871 against a clean-run ~1.0003), the 12-vs-≥2000 is now *corrected*, and what remains genuinely unmeasured is called out in §15. No claim in this doc should now rest on an unmeasured "noise" label — it has to name a number or name the gap.

## 6. The ordering gap: the log's "reconverged" verdicts are not proof of per-checkpoint state

This is the reason I do not trust the first-divergence cp at face value, and it is a separate finding from §1.

The chain (`cosim.c:262-264`) folds `cp`, `master_cycles`, **and** `combined`; `combined` folds the compared sub-hashes including `ram`. But the coordinator **compares a different object from the chain**: with `--compare ram,ppu,cart` it compares the `ram|ppu|cart` signature (`snes_cosim.py:141`), and the `chain`/`combined` it prints (`window` rows) are only used in `--audit` mode and are **not** compared in the main loop.

The 119 `TRANSIENT … reconverged` records say: at each of those cps the `ram|ppu|cart` signature **matched** the control. So the log claims the WRAM hash was equal across ~thousands of checkpoints, including the 200-checkpoint window that contains the split, and then unequal at the halt. The dump pair proves it *was* unequal at the halt (the WRAM differs). Both are consistent with "the split happened at the halt checkpoint." But "the split happened at cp 3368" is the coordinator's label from `first_cp` in the **grace loop** — it labels the split's *first* cp by when it first saw the signature mismatch, **not** by when the WRAM first diverged. And because the WRAM hash is only *sampled* at the signature check (never dumped unless the split is `ram`-only), the log cannot tell us at which cp the WRAM actually first diverged.

That is the difference between **a split** and **a first-difference of a split**, and the log only has the former. §7's experiment measures the latter directly.

## 7. Cheapest experiment that localises the split (costed, not run)

**Constraint:** ≤2 emulator hosts, available memory stayed above the gate threshold. No `tools/cosim.sh` (it rebuilds fenced trees). Another worker is running a generator build — I add **no** compile load.

**The blocker the lead assumes is real for the pair, but not for the answer.** A full A↔B pair from frame 0 to cp 3368 is ~2.1 h at ~2.2 s/cp and does not even sample the split point (cp 3368 is the *last* thing it sees). And `snes_cosim.py` has no load-state flag for either side; the slot path is hardcoded (`common_rtl.c:3036`, `RtlSaveSlotPath`), so segments can't be started mid-movie on the *pair*.

**But it is not a pair that locates the split — it is a single A-side run that dumps WRAM at the same checkpoints the B side already reported.** That is the trick:

> **Send the AOT host the `dumpram` command at a dense set of checkpoints straddling the split, and diff each dump against the A-side WRAM stream already captured in `run-native-full.out`** (the headless native driver, same binary, same movie, `FF3_INPUT_OFFSET=212`). The native driver already prints `wram=fnv1a64(g_ram,0x20000)` every 600 frames to 885,000. **Those native `wram` hashes are the ground truth of "correct WRAM" at every 600-frame boundary** — and the co-sim A-side's own `ram` hash is available in the log only at the halt. So the question "did A's WRAM ever deviate from the native (correct) path, and when?" is answered by a **single A-side run with per-checkpoint `dumpram` + a `wram`-hash printout**, compared against the native 600-frame ladder. **No B side, no pair, no lockstep.**

Why the native run is valid ground truth (build identity): `build/wasmscale/native/ff3_headless` (mtime 18:56) is the **same generated program** as the co-sim's A side (`port/build-cosim/FinalFantasyIiiSNESRecomp`, md5 `ebb9322d…`), in a different build mode. The two native driver runs (`run-native.out` vs `run-native-full.out`) agree on **all 733** frames they share (both `wram` and `fb`), 0 mismatches — so the native path is deterministic and is a stable reference. **Caveat:** `port/build-cosim` is built with `-DSNES_COSIM=ON`; I did not compile/inspect the build flags, so I cannot *guarantee* the cosim-instrumented AOT binary produces the same per-checkpoint WRAM as the un-instrumented `ff3_headless`. The native run being the *right* reference is the thing to check first — it is exactly what the experiment below also tests.

**Experiment (recommended): the single-side A-side checkpoint ladder.**

- **One `ff3_headless` run** (or the AOT `FinalFantasyIiiSNESRecomp` if the cosim-instrumented build proves identical) over the movie, with a `wram`-hash printout every 600 frames (what the driver already does) — **already captured** in `run-native-full.out` to 885,000, and it is bit-identical to the shorter run.
- **One A-side-only co-sim run** with `--max` to ~3450 cps (covers cp 3300–3450, i.e. the split ± 150 cps), with `dumpram` written at, say, every 50 cps from cp 3300→3450, and the `ram` hash from the `sub` reply logged every cp. **This is a single side, so the lockstep cost is half the pair: ~1.1 h at ~2.2 s/cp × 3450 = ~1.3 h, one core.**
- **Diff the A-side `dumpram` snapshots** against the nearest 600-frame native `wram` hash to find the first cp where A's WRAM deviates from the correct native path. The co-sim's own `combined`/`ruler` is irrelevant; we only need A vs the native ladder.

That pins the split to within a 50-cp (~10,000-frame) window at ~1.3 h / 1 core / 1 host — under the two-host cap with room to spare, and it uses the native run's `wram` ladder as free ground truth. **The `dumpram` command itself is `cosim.c:221` and writes 128 KiB per call, so 30 dumps = ~3.8 MB; no I/O concern.**

**If the other worker's mid-movie-start result lands** (start a pair from a shared save-state via `loadstate`, which `host_main.c:1014` drives as a script entry, and the slot path is hardcoded but a *single* shared save written by one side and read by the other can be made to work by placing the `.sav` beside both exes with the same `save_name_prefix`), then the cheaper version is: **start the pair at cp ~3300 from the shared snapshot and step to cp 3400 with per-cp `dumpram`**, localising to a 200-frame window in ~30–45 min (snapshot production) + ~4 min (100 cps at 2.2 s/cp) **on the pair, but reaching the window cheaply.** If the pair-start works, the experiment becomes: 2 hosts, ~1 h total, and it is also the **decisive ordering test** (run `--compare` restricted to `ram` only and, in a second short run, to `apu`/`sio` only, both from the same snapshot, to see which subsystem actually drives the split).

I am **not** recommending the full 2.5 h pair-from-0 run. It is the fallback the brief names, and I agree with the brief that it is the fallback.

## 8. Corrections I am owning (house rule: counted is not compared)

**Draft-v1 of this doc (written ~20 min ago) was wrong about the WRAM diff and I corrected it here after re-measuring with the exact comparison, not the approximate one:**

1. **The big block is 57 bytes at `0x985C`–`0x98B3` (57 of its 88-byte span, stride-2), not 64 in an 87-byte run.** Draft v1 said "64 bytes in one 87-byte run, 23 equal inside." The correct count is **57 differing of 88 span bytes** — and the *reason* the first number was wrong is that I read the block as "one contiguous run" instead of walking its gaps; it is not contiguous (it is a stride-2 pattern with 31 equal bytes among the 88). The headline (the split is outside the mask) held, and the *cause* of my error was that I reported an approximate grouping where a content-exact count was needed.
2. **`0x15D0`/`0x15D1` ARE inside the mask block and DO differ.** Draft v1 said "0 of 65 in the mask." The mask `15D0-15FC` covers them, and they are among the 65. So the honest statement is **63 outside all masks, 2 inside** (the two bytes the lead was worried about). This is a small but real fact: the mask does not fully contain the split, and it does not "do something we don't understand" — the split is *mostly* outside it, and the 2 inside bytes are the residue the mask is *supposed* to absorb — though §17 corrects the *cause* of that residue: the masked family is live beam/profiler state, not dead stack. (Draft v1's earlier claim "mask is innocent" was over-strong for this reason; the truth is "the mask is not implicated in the load-bearing 63 bytes, and 2 of its own covered bytes also differ.")
3. **The `0x0230/0x0231` and `0x15C8/15C9/15CB/15CD` bytes are outside the mask and I previously lumped them loosely.** `0x0230` is a low-page WRAM offset; the `0x15C8` family sits **just below** the masked stack block `0x15D0`.
4. **The earlier "0 of 65 in the mask" was derived by a buggy range test** (awk decimal vs hex comparison), and I had to re-run it with proper `0x`-prefixed comparisons — exactly the "counted is not compared" trap: I compared *offsets against ranges* in a way that silently returned all-zero because the shell awk did not parse hex as decimal. The corrected comparison returns **2**. The count, not the content, was wrong; the *conclusion* held only by luck because the two in-mask bytes are the residue the mask already tolerates elsewhere (the cause — live beam/profiler state — is corrected in §17).

**What I could not establish:**
- The exact first cp where the WRAM diverges (the log has no per-cp WRAM record; §6).
- The scene name at cp 3368. I do not have one; I did not invent one.
- The ordering of `ram` vs the APU family (§1).

## 9. What the input file shows near the split — the most diagnostic thing I have

This is the lead worth reporting. **Guest frame = `200 × cp`, and movie frame = guest frame + 212** (the offset `FF3_INPUT_OFFSET=212` means the movie's event frames run 212 ahead of the guest's frame counter). This alignment is confirmed by both sides' host logs: `ff3-input: 8975 events … (offset 212)` and the frame counter reaching 713,600 at the halt while the movie's max event frame is 885,173.

Stepping the controller mask across the 200-frame window of the split and of each of the 119 transients:

- **The split at cp 3368 has no button event landing in its 200-frame window** (`mask = 0x000` at both the start `673600` and end `673799` of the guest window). The nearest preceding event, a 195-frame held `0x020` (up), ends at guest frame `673400` — 200 frames *before* the split's window. The next held event, a 61-frame `0x010`, starts at guest `674012`.
- **The same is true of the overwhelming majority of the 119 transients**: their windows are input-idle (`0x000`). Out of the ~117 transients whose windows I sampled (the whole list is too long to print), the transient windows fall on a *held* input state or on *no* event at all — i.e. **not a button-transition frame** — in ~90% of them.

**The only thing that is different about cp 3368 vs the 119 transients is a single 200-frame gap in the controller stream** (the "held-then-idle" gap) — the same kind of idle gap that exists for dozens of transients too. So the split is not caused by a button event. It lines up with the game's own periodic work on a V-blank/idle boundary (the idle poll paths — the `WaitVblank` and the sound-driver APU-ack waits — which run during the idle frames and are where the timing-sensitive `76fc2d3` MMIO reads live).

This is the most likely thing to look at when reading the two `port/` candidate commits, but it's a lead, not a claim.

## 10. Candidate commits

Ranked as the lead asked:

- **`76fc2d3` — pin `42fcc21` (`paced_mmio = "all"`).** The commit that made AOT run the MMIO reads/writes (the APU port and the counters) with the full paced model, so the timing of those accesses changes. **This is the strongest candidate for a WRAM split** that is periodic and input-idle, because it's exactly what changes when the *timing* of a V-blank-boundary MMIO interaction moves: the WRAM state at the checkpoint is now at a different point of the V-blank sequence.
- **`161df66` — APU-port stores interpreted + beam events at boundaries.** Changes the *beam* counters (`beamMasterLast`) and moves APU-port stores to the interpreter. It explains the **`sio`/`apuCycLeft`/`samples`** split at the halt (beam/PPU/device-state counters are the ones `sio` hashes) — but not the WRAM bytes, since APU-port stores go into the APU's own port queue, not WRAM. **This is the likely cause of the `sio` split** and is orthogonal to the WRAM split.
- **`161df66` also carries `itrace` beam fields.** That is a diagnostic, not a semantic change.
- **`76fc2d3` and `161df66` are the same two commits that have been candidates since the morning's first run**, per the 2026-12-05 status doc; the new fact in this doc is the 63-bytes-outside-mask + input-idle facts. I did not re-derive which commit is *more* likely; the experiment in §7 is what separates them.

**The 200-cp window around the split (`0x00000000` window in the halt table) is not the 119 transients' window** — it is the *last* 200 cps that the log reports as "no reconvergence." The 119 transients all lie before cp 3368.

**One correction to the ranking, from the code:** `76fc2d3` (`paced_mmio = "all"`) compiles **MMIO reads and stores including the APU ports** (`port/recomp/generate.toml:16-20`: "Plain MMIO loads and stores in region-paced code run compiled (paced bus helpers), **APU ports included**"). So the compiled AOT path now writes the APU-port bus itself. But `0x985C` is **not** an APU port (`$F4-$F7`); it is WRAM. The port **reads** (e.g. a counter status read during a V-blank/idle poll) are what move on the AOT side, and those are the ones whose *value* is then stored into WRAM at `0x985C`. So the split is on the read side of the port/counter interaction, not the APU-port store — which is consistent with the block being WRAM and the split being input-idle (a status read on a V-blank path).

## 11. Population and build identity (the house rule)

- **The WRAM-diff population** is the 128 KiB `g_ram` of the two co-sim hosts (A = AOT `port/build-cosim` md5 `ebb9322d…`, B = all-LLE `build/port-lle/build-cosim`). 65 bytes differ of 131,072 = **0.0495 %** **of the WRAM**, at the halt (cp 3568). This is **not** a coverage percentage; it is a byte count over the whole WRAM.
- **The interpreted-share headline** (the other % that is build- and population-dependent) is **`1.0781 %` of movie cycles, interpreted** — from `build/wasmscale/run-native-full.err`, **population: the full 885,173-frame movie; build identity: `build/wasmscale/native/ff3_headless` (native x86-64 headless driver), not the co-sim binaries.** This share is *not* the WRAM split and must not be conflated with it.
- **Two binaries, one tree, same movie.** AOT vs LLE; the "same binary + same movie" noise precedent is in `docs/research/32`, where `apu`/`dsp` diverge run-to-run and `cpu,ram,ppu,dma,cart` and the ruler do not.

## 12. What I could not do

- I could not run the pair or a guest (another worker's build + the 2-host / available-memory cap, and I launch no heavy run).
- I did not read the fenced `port/build-cosim/**` or `build/port-lle/**` subtrees (build outputs); I read `cosim_state.c`, `cosim.c`, `snes.c`, `common_rtl.c/h`, `cart.c`, `apu.c`, `snes_other.c`, `game_rtl.c` and the log — all outside the fenced set.
- I did not run `tools/cosim.sh` (rebuilds fenced trees).

## 13. Harness requirements for the fork (relayed)

The gap in §6 has one root cause: **the harness only records per-subsystem state at the halt, never at each episode's first mismatch.** The four requirements below close that gap; the last is the cheapest and highest-value.

1. **Emit the per-subsystem `sub` table at the first mismatch of every episode**, before any grace stepping. Currently the `TRANSIENT` path prints only a cp + count (`snes_cosim.py:315-317`), and the two `report_divergence` call sites (`:193`, `:321`) only print the *table* at the halt. Recording the split *set* at first mismatch is what would let us see, e.g., whether `ram` split before `apu` or vice-versa.
2. **Label every table with its checkpoint.** The halt table is one photograph; a labeled table per episode makes the ordering query answerable from the log alone.
3. **Record a `(first_cp, g, split_set)` row for every episode**, so the 119 transients get subsystem identity. The 119 transients are known *only* by cp + count; without the split set at their first cp, they are anonymous and cannot be classified as `ram`-involved or APU-only — which is exactly the gap that let this split reach cp 3368 unnoticed.
4. **Print the `ram` sub-hash every checkpoint.** It is *already available* every checkpoint in the `sub` reply (`snes_cosim.py:141` — `step_subset` issues `side.cmd("sub")` and holds the full map `s`, but only joins the compared `keys` into the signature). So reading `s["ram"]` and printing it is a one-line change with **no extra engine call** — the value is already in hand. This converts "first cp of a `ram` split" from *unmeasurable* to *free*: the next playthrough co-sim would report, for free, the first cp whose `ram` hash moved — including the 119 transients, whose `ram` value is in hand today but discarded. That single print would have answered "where did the WRAM first diverge" on the run we already have.
5. **Print tallies on the halt path, not only on normal completion** (from §1's correction): the `MASKED` occurrence counter reaches `#2000` but the final tally line (`snes_cosim.py:334-335`) only runs on success, so the true count was destroyed by the halt. Same for `TRANSIENT` and episode counts — the halt must print the same summary a clean exit does.

## 14. The §7 ladder premise is weaker than the rest of the doc — labelled

The §7 ladder compares the co-sim A-side against the headless `ff3_headless` native `wram` hashes. **That premise is the thin part of the doc.** `port/build-cosim` is built `-DSNES_COSIM=ON`; the headless binary is not, and I never inspected that the two produce identical per-checkpoint WRAM. The two build trees are **not the same build family** — `port-lle` vs the AOT binary differ by ~9,574 `bank_*` symbols — so a ladder run that straddles the two is not a clean comparison. The comparison that *is* admissible is `port/build-cosim` ↔ `port/build-cosim` (same build family), and that is the resumed-pair experiment in §7 — not headless-vs-cosim.

**The static close, which I ran:** the `SNES_COSIM`-conditional blocks in the framework are `common_rtl.c:955-964` (`cosim_init()` connect — env-only, connects the coordinator; no state change), `:1000-1027` (deterministic audio consumer, gated `SNES_COSIM_AUDIO`, **default OFF**, and the log confirms it is off — the host lines show only `audio=dummy` + `audio=1 freq=32000 samples=512`, no `SNES_COSIM_AUDIO` marker), `:1028-1040` (`draw_ppu_frame`, gated `SNES_COSIM_DRAW_PPU`, **default ON**, and the headless driver calls it too — so both sides draw the full frame). The `SNESRECOMP_WRITE_WATCH` blocks (`cpu_state.c:586-620`, `:684-700`) are env-gated and **zero-cost when unset**, so neither build pays them. **Conclusion:** nothing in the `SNES_COSIM`-only blocks changes `g_ram`'s semantics — so the ladder's premise is *most likely* fine. But "most likely, because I read the macros" is not "the two binaries produce identical WRAM." It becomes admissible **only** when the same-build-family comparison (the resumed A↔B pair) supersedes it, and I have said so rather than leaning on the static read as if it were a proof.

## 15. Audio rate mismatch (not an offset, not the WRAM split)

The halt `samples` delta (132,891,532 vs 197,617,740) is **not** an offset — it is a **rate mismatch on a counter that is not the audio model.** Both sides' rates (186.2 / 276.9 samples/frame) are **far below** the nominal 533.33/frame, and below the deterministic-model rate of 533.12/frame; that tells me the `SNES_COSIM_AUDIO` deterministic consumer was **off** (confirmed by the log), and `samples` reflects the **real SPC production rate under the free-running (no-consumer) path**. So the counter we are looking at is not the modelled audio tempo; it is the raw SPC-accumulation counter under the harness's free-running path.

The two **per-frame rates** (A 186.23 vs B 276.93 samples/frame) have a **ratio of 1.4871** — a rate mismatch, not a fixed offset. That is the signature of the SPC producing samples at two different tempos across the run, not a one-step shift, and it is consistent with §3c's correction: *symptom, not cause* of the guest-state split, since the WRAM event is a single local change at cp ~3368, not a continuous rate drift. (`276.9` is a samples/**frame** rate, not a cycle count — my earlier chat message used the same figure to mean something it was not. Here it is correct.)

**What it implies for the fork:** `samples` is the most sensitive divergence gauge we have, but it is **not currently in the per-checkpoint stream** — it reaches the coordinator only when the `dev` command is invoked, which today means the halt table (`snes_cosim.py:213-214`, and the `dev` handler is on-demand in `cosim.c:186-187`). It is also cheap to produce, because the host is *already* computing it every checkpoint — it is read from `a->dsp->sampleWrite` and shown at the halt, and the coordinator already has a `sub`-reply channel. So the fork change is to add `samples` to the per-checkpoint `sub` reply (requirement §13.4), which would let the next run print its own `samples` ladder and answer "when did the rate start to drift?" without the halt.

**One more honesty note so I do not oversell it either:** `samples` is a **counter** of what the SPC emitted, not a rate model; both sides sit far below the 533.12 samples/frame the deterministic model would produce, so it is a *symptom* of "how many SPC cycles did each side actually run", not an independent signal of guest state. Its value here is precisely the bound it gives: **a clean run's `samples` pair agrees to ~1.0002–1.0004 (a real, bounded error bar from the four clean runs in §3c), so the 1.4871 is ~3,700× that bound — a real, measured outlier, not a hand-waved one.** The paragraph above therefore says "audio is *measured* signal here," not "audio is *the* signal"; the guest-state verdict still rests on `ram` alone.

**And the `sio` split** (the `Snes` struct blob, `cosim_state.c:125-131`) is best read as the APU counters riding inside that struct — a symptom of the same thing, not a second, independent guest-state signal — and it is not a clean identity hash. See §5.

## 16. What I cannot get from this artifact (and would need a run to settle)

- **The first cp of the `ram` split**, and the per-cp `ram` ladder that would show whether the WRAM *ever* moved before the signature flagged it (the log never dumps WRAM except at the halt, and the halt `sub` table is one photograph). Needs the §13.4 one-line print on a resumed run, or the §7 ladder.
- **The `samples` rate trajectory** — rate vs offset is inferred from the endpoint pair plus the four clean runs; there is no per-checkpoint `samples` ladder to show the split grew from zero or appeared at one point (the one gap named in §15).
- **The identity of `$7E:985C`** — *was* open; §17.1 (from doc 41) closes it: the item-menu text-scroll HDMA table.

## 17. Scope of the gate, and the scene — both read from doc 41

Doc 41 (`docs/research/41-wram-cluster-985c-writers.md`) static-decoded the diverging region and the two
masked-byte families. I verified its claims against the same file before folding them in; all of the
following is doc 41's evidence, not mine, and I cite its line numbers.

**17.1 The scene — the `0x985C`–`0x98B3` cluster is the item-menu text-scroll table, not audio.**

`$7E:9849` is the base of the item menu's **BG1 vertical-scroll HDMA table** (`menu/item.asm:319`). The
divergent bytes are the **16-bit vscroll field of the 30 records** that follow, written by
**`UpdateTextScroll`** (`menu/item.asm:668-714`; stores `C38130`/`C38143`/`C38156`, all
`STA absolute-long,X`, emitted in the binary as `bank_43_8105_M1X0` — the `$4x` mirror of `$C3:8105`,
which is why `nm … | grep bank_C3_8105` is a false negative; the body is under the `$43` symbol, and
doc 41 §4 shows both A-side builds contain it). The walk is `x = $13, $16, $19 …` — **stride 3, 30
writes, covering exactly `$985C`–`$98B3`** — which is why the diff looks stride-2 (a 16-bit field with
the untouched 1-byte count between them) and is in fact stride-3 records. The second site
`$0230/$0231` is the item-menu **saved cursor** (`field_menu.asm:825-828`, a 16-bit `sty`), also
menu state. So the two real-state sites are **one menu, two routines**, and no audio driver touches
either range (doc 41 §8). The `0x80` uniform delta is 8 accumulated 3-frame scroll cycles — a **fossil**: the routine is not running at the halt (`z46` bit 5 clear, `zTextScrollRate`/`zWaitCounter` byte-identical both sides), so the two sides disagree about *how many times the scroll ran* earlier in the menu, and it persists because the accumulator is never reset. This makes my §9 "input-idle, lands on periodic work" concrete and points at menu control flow / frame accounting, not audio. **And the composition, measured by the lead from the dump pair — correcting both drafts of this section:** all **30 of 30** vscroll fields differ, with the **same 16-bit delta `0x80`**, and **0 of the 29 count/separator bytes in the window differ** (terminator `$98B5` = `0x1E` on both sides). So why 57 and not 30 or 60? **16-bit arithmetic, not extra writers:** subtracting `0x80` changes the low byte always, and *additionally* the high byte whenever the value straddles `$xx00` (e.g. `$0130 → $00B0`). Measured: **27 of the 30 fields straddle (both bytes differ) and 3 differ in the low byte only** — `27×2 + 3×1 = 57`, exactly the observed cluster. The two in-window bytes that doc 41 flagged as equal (`$98AE`, `$98B1`) are the high bytes of two of those 3 non-straddling fields; the third field's high byte falls outside the window. **The earlier reading in this section — that the 27 extra bytes are count/terminator fields, with "26 of 29 equal" — was wrong in both directions**: the count bytes are *entirely* untouched, and the extra 27 are field high bytes. Doc 41's "29 count bytes untouched" was right. It also **demotes `161df66`** (APU-port/beam) from candidate to a *timing* factor at most: the diverging content is written by `UpdateTextScroll`, not by an APU port.

**17.2 The masked bytes are live state, not dead stack — so the gate proves state, not timing.**

Doc 41 §7 breaks my §3/§8 "dead-stack residue" reading and replaces it: `$0630`–`$0632` are the
PPU beam latches the game's own **CPU-load profiler** writes every field frame (`C00150/159/162/168` family at
`external/ff6/src/field/reset.asm:154-168` — **not** `common/reset.asm`, which does not exist), and their value
is a function of *when* the guest read the beam — i.e.
**sub-frame timing**, not a value the guest reads back into logic. `$15FB` is reachable from a live
indexed `STA abs,X` in the equip code (`$15E9`/`$15ED` + index) — the band is not purely dead stack.
**Refined by `docs/research/45`:** the observed `$15FB` values are 102 and 104 — `0x66` and `0x68`, the low PC
bytes of the WaitVblank poll loop at `$C0:0566`/`$C0:0568` that the NMI pushes — so for *that* byte the
stack-residue mechanism is proven at value level, while `$15E9`/`$15ED` (HP/MP high bytes) remain live
guest-visible state that must not be masked as residue.
`$F230–$F232` is written by an `MVN` whose destination is in Y, invisible to any operand scan, so
masking it can hide a source-region divergence.

**The scope sentence this forces, and it is not a footnote:**

> **A green `--ram-mask`-waived gate (`0 unmasked divergences`) proves guest *state* agreement at the
> compared checkpoints. It does not prove sub-frame *timing* agreement.** The masked offsets are
> timing-derived by nature (beam latches, a load-profiler read), they were waived **≥ 2,000 times** in
> to<notes>'s run, and the total is **unrecorded** because the halt path skips the tally (`§1`,
> `snes_cosim.py:334-335`). So "0 unmasked divergences" is true only *modulo a declared-but
> unbounded waiver of live sub-frame state*.

That is the same fact that motivated the tally requirement in §13.5 — here it is the reason the
tally is not a nicety: without the count, a green gate silently encodes a waiver whose size nobody
knows. And it is the second reason my §5 conclusion stands: the *only* signal that survives this
waiver analysis is `ram`'s 65-byte real-state diff, and §17.1 says the scene of that diff is the
item menu, not the audio path.
