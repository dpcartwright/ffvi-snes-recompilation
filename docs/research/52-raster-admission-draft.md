# 52. Raster-admission list — candidate draft for ADR 0031

Status: **draft (2026-12-06).** Feeds `docs/decisions/0031-phase3-gate-budgeted-interpretation.md`
(decision 2). No code changes; this document only assembles the candidate set from the repo's existing
records, names the missing evidence for each candidate, and makes explicit that **no entry is justifiable
yet** because the campaign has no reproducible diverging build against which a `force_lle` pin's harm-removal
can be measured.

The ADR's three required pieces of evidence per entry (0031, Decision 2):
(i) the region and why it is raster/beam-dependent;
(ii) co-sim evidence that pinning it removes the divergence it accounts for;
(iii) its measured cost against the frame budget.

Rule cited throughout: **an entry without evidence of harm from compiling it does not belong on the list**
(0031 Decision 2, second bullet; it names `docs/research/21` §29 as the precedent for regressing the corpus
on a static argument alone). Candidate status is therefore *not-yet-justified* unless all three pieces exist.

---

## 1. The traced clock-dependent read surface (`docs/research/50`)

`docs/research/50-clock-read-trace.md:34-43` (the table) is the literal starting set. It reflects the
runner's `ReadRegOpenBus` (`framework runner/src/common_rtl.c:2046`; the traced window is
`common_rtl.c:2025-2044` = `clkread_traced_reg`). Each register is time-dependent for the reason named in the
table's third column:

| register | current source | why it is time-dependent | doc 50 line |
|---|---|---|---|
| `$2137` | open bus (`common_rtl.c:2040`) | SLHV — the latch trigger itself | `50-clock-read-trace.md:39` |
| `$213C` | beam H | computed from `g_cpu.master_cycles` | `50-clock-read-trace.md:40` |
| `$213D` | beam V | same | `50-clock-read-trace.md:41` |
| `$213E` | PPU status | beam/IRQ state | `50-clock-read-trace.md:42` |
| `$2140-$2143` | APU ports | handshake progress | `50-clock-read-trace.md:43` |

The implementation windows are slightly wider than the doc's named set: `$2134-$213E` and `$2140-$214F`
(`docs/research/50a-clkread-impl-note.md`, "Read surface and insertion points": the first is the latch and
data bytes around the three named ones, the second the whole port). The trace build lives at framework build
`build/snesrecomp-clkread`, pinned at the snesrecomp commit `e4239cf` (`docs/research/50-clock-read-trace.md`,
"Run result" cites `ClkReadRun` trees `build/clkrun/{aot,lle}`).

The game's consumer of `$2137/$213C/$213D` is the field main loop tail:
`external/ff6/src/field/reset.asm:153-168`, which latches the H/V counters and stores the beam samples in
`$7E:0630-$0632` (`docs/research/50-clock-read-trace.md:46-47`). Register labels:
`external/ff6/src/common/hardware.inc:79` (`hSLHV := $2137`), `:84-85` (`hOPHCT := $213c`, `hOPVCT :=
$213d`).

## 2. The three sites the trace observed **compiled** — and what each would need to be a list entry

The trace run (`build/clkrun/run-aot/clkread-aot.txt`) was conclusive on one axis and inconclusive on the
one that matters; doc 50 records both (`docs/research/50-clock-read-trace.md:76-127`).

**The observed compiled surface is exactly three sites.** From the AOT-tier rows of
`build/clkrun/run-aot/clkread-aot.txt` (counts taken from the file):

| block symbol | pc | reg | count | what the register is |
|---|---|---|---|---|
| `bank_C5_0180_M1X0` | `C50180` | `$2140` | 5,130 | APU port 0 — the readiness/echo handshake |
| `bank_C3_096A_M1X0` | `C3096A` | `$2135` | 58 | Mode-7 multiply result (middle byte) |
| `bank_C3_094F_M1X0` | `C3094F` | `$2135` | 2 | Mode-7 multiply result (middle byte) |

(The `$2135` window byte is above the three registers the doc's table names, but inside the implemented
`$2134-$213E` trace window — `50a-clkread-impl-note.md`. Doc 50's table at its `:110-113` is verbatim the
source of the register name "Mode-7 multiply result (middle byte)" and the per-site counts, which match the
file: 5,130 + 58 + 2 = 5,190 AOT rows.)

**What each would have to satisfy to be a list entry.** Both the doc and the file agree these three sites
read the clock surface while compiled **with no divergence to show for it** — the trace run was on the clean
baseline, `ff3_save02-s3`, frames 1..6000, and the two sides' traces **agreed**:

- `docs/research/50-clock-read-trace.md:116-121`: "it is not yet a raster-admission entry. ADR 0031 requires
  *evidence of harm from compiling* a listed region; this build is the clean baseline, so these three sites
  reading the clock here demonstrably cause no divergence. The list needs a configuration that diverges — i.e.
  the next run must be on a build with the divergence, not on the baseline."
- The same run was also not decisive as a refutation, because the AOT side was 99.7% unexercised: 5,190
  `tier=AOT` rows against 1,855,237 `tier=LLE` (`50-clock-read-trace.md:92-93`); only 6000 of 17200 frames
  (`:97`); and the trace ring dropped records (212 `overflow=` rows summing 15,687, `:100`).

So for **each** of the three, the mandatory next step is identical and is **not yet done**: find the first
read whose *value* differs between a diverging build and the reference over a window that includes frame
17200 (`docs/research/50-clock-read-trace.md:122-127`, "the corrected experiment"). The composed list
therefore has **zero justified entries today**.

- `C50180` (`$2140`): primed — it is 99% of the compiled surface, and APU-port replay is one of the two
  channels Top Gear explicitly intercepts (`docs/research/40-topgear-lessons.md:21-23`). But reason (i) is
  only partly gathered: the *site-level* handshake is described in the runner's APU quirk comments
  (`common_rtl.c:2181-2188`: `$2141` hi-then-`$2140` lo ordering for the SPC IPL upload; `:2187-2190` the
  16-bit consistency read), but there is no captured evidence yet that *this* site's value is what a divergent
  build reads differently. Missing: (ii).
- `C3096A` / `C3094F` (`$2135`): the register is the Mode-7 multiply result (a clocked PPU/Math register,
  `common_rtl.c:2026` inside the traced `$2134-$213E` window). No captured reading has shown either site's
  value diverging (the busy-latch window at `$2134-$2135` answers how far the multiply progressed, which is
  exactly a readiness/beam-timing quantity). Missing: (i) site-level justification and (ii). Neither is
  pinned today, so neither is on any list yet.

## 3. The existing `force_lle` pins (the list must start from what is already there)

`grep -rn force_lle port/recomp/*.cfg` — **2,438 pins** total across the committed bank configs. These are
the *current* interpreted-by-directive set; ADR 0031 decision 2 says the raster-admission list is "a curated,
documented subset of `force_lle` pins". Counts by file (each pin's file and line; e.g. `bankc0.cfg:4` is the
first, `bankc3.cfg:4` the first of 1,035):

| file | pins | first pin |
|---|---|---|
| `bank00.cfg` | 2 | `:12` (`00ff00`), `:14` (`00ff10`) |
| `bank7e.cfg` | 0 | (WRAM capture blocks, generated `ram_routines`) |
| `bankc0.cfg` | 280 | `:4` (`c00000`) |
| `bankc1.cfg` | 572 | — |
| `bankc2.cfg` | 426 | — |
| `bankc3.cfg` | 1,035 | `:4` (`c30000`) |
| `bankc5.cfg` | 6 | `:4` (`c50000`) |
| `bankd4.cfg` | 12 | `:4` (`d4ca00`) |
| `banke5.cfg` | 8 | `:4` (`e5f98e`) |
| `bankee.cfg` | 97 | `:4` (`ee0000`) |

**These pins are generated, not authored one-by-one.** `port/recomp/README.md` ("recomp/" table): the block
between `>>> BEGIN symbols.toml` and `<<< END symbols.toml` in each bank cfg is rewritten from
`port/recomp/symbols.toml` on every regen, and `emit = false` (the default for a `symbol`) writes a `symbol`
label **and** a `force_lle` boundary. So the 2,438 pins are overwhelmingly the byproduct of `symbols.toml`
entries with `emit = false`, not deliberate per-site raster admissions. The ADR's "curated subset" therefore
cannot be read off the cfg dump directly; it must pick out the pins whose *reason* is raster/beam-dependence.

Two source facts bound this:

- **The `force_lle` pins that are raster-critical are already there, unlabelled.** The field-loop tail
  (`$C0014C-$C00176`, banks `$C0`) is emitted as bodies — `bankc0_part00_v2.c` carries `L_014C_M1X0` …
  `L_0170_M1X0` with the `$2137` latch read at `:8087` and the `$0630`/`$0631`/`$0632` stores at `:8126`,
  `:8180`, `:8072` (and again at `:12756`/`:12795`) — and these PCs are **not** in `symbols.toml` (grep of
  `port/recomp/symbols.toml` for `c0014c` is empty; the file's `c00000/c00008/c0000b/c00015` entries are the
  cartridge-header/vector region, `bankc0.cfg:4-12`). The tail is compiled, not pinned — and, per doc 42
  §24.22/§24.24, it is *exactly*, *stably* charged (280 masters/frame, `:2204`), so this is a pin whose
  absence is a measured quantity, not an oversight.
- **The three observed clock-read sites are also compiled (`bank_C5_0180_M1X0`, `bank_C3_094F_M1X0`,
  `bank_C3_096A_M1X0` present as symbols in both surviving binaries — `nm` of `build/bisect/{b,d}/w1`), and
  are not pinned.** `grep -n c501` in `port/recomp/bankc5.cfg` is empty; the bank's only pins are
  `c50000/c50004/c50374/c5061f/c50640/c506a9`. `bankc3.cfg` names `c3094f/c3096a` only in the generated
  `indirect_dispatch 0948` line (`bankc3.cfg:2092`), not as pins.

---

## 4. Proposed entry format and the evidence audit

### 4.1 Proposed entry format

For each candidate, the list entry (as it will eventually back a `force_lle` pin in `port/recomp/bank*.cfg`)
should carry exactly the ADR's three fields, plus provenance:

```
region: <bank:offset range, 24-bit hex>
directive: force_lle <pc24>            # or force_lle lo-hi via SNESRECOMP_FORCE_LLE
raster_reason: <why the observable depends on beam/clock position; cite record>
co-sim_evidence: <run id, md5s, save, window incl. 17200, statement of which divergence the pin removes>
cost: <interpreted-share delta and ms/frame vs budget; cite measurement>
provenance: <records this entry is derived from; file:line>
```

`SNESRECOMP_FORCE_LLE=lo-hi` is the runtime bisection instrument for gathering the co-sim evidence (it forces
an address range back to the interpreter at the bridge's four AOT-bounce sites), verified on the standalone
build at 500 frames (`docs/research/21-poll-refusal-corpus.md:1095-1102`, and the two acceptance arms at
`:1109-1114` — unset byte-for-byte identical to the published control; armed `0xC00000-0xC0FFFF` rises 40.9%
and prints `[force_lle] 1 range(s) armed`). Its engagement is proven; its *naming* of a region in a
diverging build is still unrun (`:1116-1118`).

### 4.2 The candidate set and its missing evidence

Candidate regions assembled from the records (doc 50's traced surface; doc 40 §1's Top Gear channels; doc 42
§24; cfg/traced-site facts above). For each: which of (i)/(ii)/(iii) is present and which is missing.

**A. Trace-compiled reads of the clock surface (partially enumerated, zero justified).**

| candidate | reason present? | co-sim (ii) | cost (iii) | verdict |
|---|---|---|---|---|
| `C50180` — `$2140` APU handshake (`bank_C5_0180_M1X0`) | partial: channel class well-evidenced (doc 40 `:21-23`), site-level reason not yet captured | **missing** — no diverging-build read shows its value differs (doc 50 `:116-121`) | missing | **not-yet-justified** |
| `C3096A` — `$2135` Mode-7 result (`bank_C3_096A_M1X0`) | **missing** (site-level; only the register class is named, doc 50 `:111`) | **missing** | missing | **not-yet-justified** |
| `C3094F` — `$2135` Mode-7 result (`bank_C3_094F_M1X0`) | **missing** (same) | **missing** | missing | **not-yet-justified** |

The one decisive fact for all three is recorded in doc 50: on the clean baseline, reading these three sites
compiled **demonstrably causes no divergence**, so none is a list entry until a *diverging* configuration
shows otherwise (`docs/research/50-clock-read-trace.md:116-121`).

**B. The field-loop tail `$C0014C-$C00176` (bank `$C0`) — the `$0630-$0632` beam-latch path.**

- Region: `external/ff6/src/field/reset.asm:153-168`, pc window `$C0014C-$C00176` (doc 42 §24.10:
  `:1241-1244`); emitted as `L_014C_M1X0`…`L_0170_M1X0` in `bankc0_part00_v2.c` (`:8087` latch read, `:8126`
  `$0630` store, `:8180` `$0631`, `:8072` `$0632`).
- Reason (i): **present and strong** — docs/research/48 ("write-only PPU-beam timing observable") and doc 42
  §24.10. The first A/B divergence in every run is `$7E:0630` at frame 5,191, the tail's own measurement of
  where the beam was when the frame's work finished; delta +3 H units (`docs/research/48`, "Finding"; doc 42
  `:1239-1289`). The trio is write-only in release builds (read audit at doc 48's table), so it is a timing
  probe, not corrupted state.
- Co-sim (ii): **present but negative-to-date** — the divergence it explains is *known not to propagate*
  (nothing consumes `$0630-$0632`, doc 42 §24.10 consequence 2), and the charged tail is measured *exact and
  stable at 280 masters/frame* across frames 5180-5220 (doc 42 §24.24 `:2204`), so pinning this region is
  *not yet shown* to remove any propagated divergence. This is the counterexample doc 41 §2 names: the
  `$0630`-class store is what a future `resume_ok` fact must keep dot-dependent (doc 41 §2, "the $0630 class
  of doc 48 is the counterexample").
- Cost (iii): **present but stale** — it is part of the ~2.26% interpreted share recorded at doc 23 §4 /
  doc 25 §3 (wasm 10.09 ms/frame, 16% under the 12 ms budget), but the ADR requires the *per-build* share be
  re-measured against each build that changes it (0031 decision 1, third bullet); no measurement exists of
  this region's incremental cost. **Not-yet-justified** (the propagation-negative evidence makes it
  ineligible under the "must remove a divergence" rule).

**C. The Top Gear channels from doc 40 §1 that are *not* the three traced sites.**

Doc 40 enumerates all channels by which CPU time reaches observable state: clock-dependent reads
(`:21-23`), clock-generated writes/HDMA B-bus (`:24`), DMA-as-effect (`:25`), coprocessor readiness (`:26`),
open bus (`:27`), waits (`:28`), frame pace (`:29`), raster admission (`:30`), differential abstention
(`:31`), handler-vs-routine writes (`:32`). Doc 40's suspicion order for the 2-of-55 divergence puts
(a) clock/beam-dependent read in a compiled body first, (b) peripheral readiness, (c) HDMA/open-bus replay
(`:62-66`). The frame-17200 onset (`$00023`, `inidisp`, 15 out-of-mask bytes; doc 21 §28 §28.1 `:1042-1092`)
is consistent with (a) (`:66`), but the doc is explicit none of these is a confirmed cause. **None of (b)/(c)
has even a traced site observed compiled in this campaign** — the trace enumerated only the $2140/$2135
surface. So (b) APU/co-proc readiness and (c) HDMA/open-bus are **candidate channels without a candidate
site**, and no entry can be authored until a site is observed diverging (missing (i) site, (ii), (iii)).
Also relevant: doc 41 §2's honest restatement — our architecture currently has *no* per-site admission rule
deciding whether a body may be compiled on dot-independence; the blanket resume refusal
`bridge_in_idle_poll_lap` (`interp_bridge.c:281-290`) is the only site-level guard (`docs/research/41` §2,
"What we have"). So "raster-admission list" here means a *curated pin list*, not a new rule — the mechanism is
already the `force_lle` pin.

**D. The mode/body change across ~1,490 blocks (doc 51).** Not a candidate for the *list* — it is the shape
the paced-MMIO commit makes, and the list is about *regions*, not build-level body variation. Recorded here
for completeness because it decides which binary the co-sim evidence must be measured against: the divergent
`paced` build (md5 `c4cb64ed`) adds 619 genuinely new `bank:offset` pairs (concentrated `$43` 204, `$C3` 161,
`$83`/`$03` 126 each) on top of ~1,490 mode renames; the frame-17200 divergence is *not* a ROM mismatch (both
md5 `5aac4396`) (`docs/research/51-block-set-diff-two-binaries.md` Result table; the §"Correction" mode/body
split at `:78-108`).

---

## 5. The standing blockers (why no entry is justified yet)

1. **No reproducible diverging build on disk.** The divergent tree no longer exists; only its binary
   survives at `build/bisect/d/w1/FinalFantasyIiiSNESRecomp` (doc 51, Inputs; context block). Every listed
   requirement (ii) and the doc-50 corrected experiment need a build that diverges to test against — doc 50
   §The corrected experiment names this as "the missing input".
2. **The runtime bisector is verified to engage, not to name.** `SNESRECOMP_FORCE_LLE` works (`doc 21` §29);
   its use to test whether a *pin* removes the frame-17200 divergence is unrun.
3. **The trace instrument cannot yet answer the site question** — the one run was short (6000 frames), its
   AOT side 99.7% unexercised, and the ring dropped records; the frame-17200 question was not reached (doc 50
   `:92-93`, `:97`, `:100`).
4. **Budget is per-build, not a fixed constant.** ADR 0031 decision 1: the interpreted ceiling is derived by
   measurement per build, and the only measurement on record is ~8 ms/frame wasm at 2.26% interpreted
   (0031 Context fact 1; doc 25 §3 `:52`).

## 6. Files

This document is a research note only — it does not edit `port/recomp/*.cfg`, `symbols.toml`, or any code.
Listed-line citations are as evidenced above; counts are from the cited files/commands.
