# 42. The pacing coupling: why runtime-only bisection is impossible across `42fcc219`, and the bisect map

Evidence from the 2026-12-06 over<notes> bisect. Counts and greps in this document were re-run by me against
the real trees, not carried over from the investigating agent's report; where the two disagreed, the
correction is noted in place.

## 1. The first-parent chain

`git log --first-parent --format="%h %s"` in the fork, plus `git rev-parse <sha>^` for each parent link, plus
the merge-request numbers read from the forge API (`state=merged`, matched on `merge_commit_sha`) — the API
disagreed with our earlier working notes on four rows, so the numbers below are the API's.

| SHA | MR | subject (verbatim) | first parent |
|---|---|---|---|
| `42fcc219` | **MR-23** | paced MMIO: compiled hardware loads and stores timed like the interpreter | `ad6acbc2` |
| `ad6acbc2` | MR-22 | emitter: width check after every call; bridge: keep handback resume across run ends | `26e7db2c` |
| `26e7db2c` | MR-21 | emitter: check live widths after PLP | `1ba5ebac` |
| `1ba5ebac` | **MR-16** | region pacing: MVN/MVP paced one instruction per byte | `19aab8d5` |
| `19aab8d5` | **MR-20** | bridge: compiled code goes on after an instruction it handed back | `bdd66cf7` |
| `bdd66cf7` | **MR-19** | bridge: enter compiled NMI handlers reached by a jump | `0e350efc` |
| `0e350efc` | **MR-18** | bridge: beam events at the first instruction boundary in both tiers; resume skips declared poll laps | `e2839d14` |
| `e2839d14` | **MR-17** | region pacing: APU-port stores stay interpreted under `paced_mmio=writes` | `8ef5a883` |
| `8ef5a883` | **MR-15** | raster: keep the PPU write counters out of the snapshot (snesrecomp#3) | — |
| `bc260acf` | *(none in the first 60 merged MRs)* | paced DMA trigger | — |

**Boundary fact, verified by first-parent rather than by inference: `8ef5a883` (one merge request) is the ancestor of
`e2839d14` (one merge request).** A program regenerated at `8ef5a883` therefore excludes both the APU-port-store change
(one merge request) and the beam-event/idle-poll change (one merge request). `bdd66cf7` and `0e350efc`, which earlier notes proposed as
that boundary, are **newer** than both merges and exclude nothing — they would have produced a variant that
looks like a control and is not one.

## 2. The coupling

| | `42fcc219` | `ad6acbc2` |
|---|---|---|
| `cpu_add_aot_internal_cycles` **definition** | `runner/src/cpu_state.c:791` | absent |
| `g_cpu_aot_hw_access_begin` / `_end` hook pointers | declared `runner/src/cpu_state.h:451-452`, defined `cpu_state.c:796-797`, installed by the bridge at `runner/src/snes/interp_bridge.c:4143-4144` | absent |
| the symbol anywhere in its tree | 10+ hits, all in `runner/src/cpu_state.{c,h}`, `snes/interp_bridge.c`, `tests/interp816/bridge_test.c` | **0 hits, exit 1** |

The grep used on both sides, from the fork clone, no worktree required:

```
git -C <fork> grep -nE "cpu_add_aot_internal_cycles|g_cpu_aot_hw_access_(begin|end)" <sha> -- '*.c' '*.h'
```

**How deep the coupling is** — measured on the committed emitted program (`port/src/gen`):

```
grep -rl  "cpu_add_aot_internal_cycles" port/src/gen/*.c | wc -l   ->  239      # translation units
grep -rho "cpu_add_aot_internal_cycles(" port/src/gen/*.c | wc -l   ->  283,598  # call sites
```

An earlier note recorded "239 call sites". That was a file count read as a call count: **239 of the TUs
contain the symbol, and they contain 283,598 calls** (every occurrence is call-shaped). Pacing accounting is
therefore wired into essentially every compiled memory access in the program, not into a handful of spots.
No link-time workaround — weak symbol, stub library, `-z undefs` — is a serious option against 284k call
sites, and a shim would defeat the entire purpose of the test by changing the thing being measured.

## 3. Conclusion: Route 2 is structurally impossible across this commit

Route 2 was "freeze the generated program, swap only the fork runtime" — attractive because it skips
regeneration, and regeneration is where this repo's reproducibility defect bites (the fork's Python
recompiler cannot emit our program at all: `recompiler/snes65816.py:153` asserts on a mirror-WRAM address).

**It cannot cross `42fcc219` in either direction.** The frozen program calls a symbol that exists only from
`42fcc219` onward, so it will not link against any ancestor runtime; and an ancestor-emitted program will
not contain the pacing calls the current runtime expects to be there. Emitted program and runtime are
**coupled at `42fcc219`**, so any bisect across that commit must move *both*, i.e. regenerate:

> **Route 1 (regenerate the program under the variant's emitter, build that variant's runtime, pair them) is
> the only valid bisect across this commit.** A runtime-only bisect is not merely imprecise — the link fails.

A negative result from Route 2 would have been a false "not the runtime", and the reason is now recorded
rather than discovered again by the next person to try it.

## 4. Route 1 — the bisect that *is* possible, and its order

Identity triple per variant: **(fork SHA, emit-recipe digest, generated-program digest)**. Variants must
share the recipe digest; the program digest legitimately differs when the commit touched the emitter. Record
all three before running anything (`tools/gen-lock.sh` prints them; per-variant output goes to
`build/bisect/<tag>.gen.lock`, never over the committed `port/gen.lock`).

- **(a) Route-1 baseline — regenerate at the current fork SHA.** Must reproduce the known signature: first
  differing byte `0x00630` at guest frame **5,191**, ruler `1,858,263,136`, offset **+10**, `0x015FB`
  joining by ~5,790. Without this, a negative at (b) is uninterpretable, because Route 1 is itself a new
  build path. Report the regen wall time here — it sets how many variants fit in a <notes>.
- **(b) The test — regenerate at `ad6acbc2` (one merge request)**: emitter and runtime both immediately predating the
  pacing merge. Report offset magnitude, first byte, first frame, join frame. **A moved split or a smaller
  offset is a dose–response signal, not a null**; only "identical +10 at identical frame" is a clean negative.
- **(c) The chain cut — regenerate at `8ef5a883` (one merge request)**, verified boundary for `MR-17` + `MR-18`.
- **(d) Single-knob isolation, if (b)/(c) are ambiguous:** `port/recomp/generate.toml:21` `paced_mmio`
  (`"all"` committed → `"writes"` / `"none"`) at one fixed fork SHA. Same axis as (b), one variable.

## 5. Reframing: `42fcc219` is not the only pacing suspect on this chain

The chain contains **four** pacing- or raster-timing merges, not one: `MR-23` (paced MMIO loads/stores),
`MR-16` (region pacing: MVN/MVP one instruction per byte), `MR-17` (region pacing: APU-port stores interpreted),
`MR-15` (raster: PPU write counters out of the snapshot). Our program was generated with
**`--instruction-blocks --region-paced`** (recorded in `port/gen.lock` → `generated_by`), so the region-pacing
merges are live on the path under test, and `MR-15` touches *exactly* the counter state our symptom lives near
(the first differing bytes are the PPU beam latches at `$7E:0630-0632`). Bisect must treat "the pacing axis"
as a family; concluding "the pacing commit" from a single revert would be over-reach.

## 6. Corrections made to earlier notes, with evidence

| earlier statement | verified state |
|---|---|
| "239 call sites of `cpu_add_aot_internal_cycles`" | 239 **TUs**; **283,598** call sites |
| "V3 = `bdd66cf7`" / "`0e350efc`" as the boundary before the `MR-17`/`MR-18` chain | **`8ef5a883`** (`e2839d14`'s first parent); the two candidates are *newer* than the chain |
| MR column `MR-20/MR-19/MR-14/MR-16/MR-14` for `1ba5ebac/19aab8d5/bdd66cf7/8ef5a883/bc260acf` | **`MR-16/MR-20/MR-19/MR-15/(none)`** — forge API, matched on merge SHA |
| "`tools/aot-trial.sh` documents `paced_mmio = "writes"`" | that comment (`:25`) is **stale**; committed `port/recomp/generate.toml:21` is **`paced_mmio = "all"`**, and `42fcc219` is the merge that changed it |
| "`port/src/gen` = 406 files" | 406 entries at the top level, **407 files** (one entry is a directory) |
| committed `symbols.toml` has 2,440 `emit = false` | **2,439** `emit = false`, **0** `emit = true` (both re-counted) |

## 7. Variant 0 passed: the frozen route is a valid instrument — and the split self-heals by cp 32

Variant 0 rebuilt the AOT side through the Route 2 path (committed `port/src/gen` + runtime at `028049fa`,
private tree) and bracketed it against the same all-LLE reference. **I compared the two logs row by row
myself** (`build/bisect/item1.out` vs `build/bisect/var0.out`), not on the agent's report:

| | reference | Variant 0 |
|---|---|---|
| checkpoints compared | cp 3..32 (30) | cp 3..32 (30) |
| rows differing in ruler **or** verdict | — | **none** |
| first split | cp 26, ruler `1,858,263,136`, frame **5,191** | identical |
| split checkpoints | 26, 27, 28, 29, 30, 31 | identical |
| byte counts 26→31 | (hashes only) | 1, 1, 1, 2, 2, 2 |
| **cp 32 (frame 6,389)** | **MATCH** | **MATCH** |

The instrument is therefore not the suspect: a fresh tree, a different binary (md5 `36691094…`, 513,676,800 B
vs the committed A-side `ebb9322d…`, 513,661,512 B — **Δ 15,288 B**, same 17,091 `bank_*` symbols), and the
same 30/30 checkpoint trace.

**Two things this settles, and one gap.**

1. **The episode is transient.** The divergence appears at cp 26, grows from 1 to 2 bytes at cp 29, and is
   **gone by cp 32** — a ~1,200-frame episode that our own gate (`--transient-grace 200` = far longer than
   6 checkpoints) would classify and forgive as a transient. That is a fact about the bug's shape, not about
   the harness, and it sharpens the open question: the cp-3368 episode at frame 673,600 **halted the run**, so
   either the same mechanism eventually stops recovering, or these are two different defects with the same
   first symptom. Nothing in to<notes>'s evidence decides between those, and the honest label is still
   *same class, identity unproven*.
   **⚠ CORRECTED IN §12: this is a windowing artifact.** Run 8 checkpoints further, the committed build splits
   again. "Transient" was an artifact of stopping at cp 32; the episode is chronic with intermittent
   reconvergence.
2. **The "heal at cp 32" is not new information.** It was present in the reference bracket the whole time
   (`item1.out` cp 32 = MATCH); it had simply never been read. Recorded here so it is not re-discovered.
3. **Gap to close for every later variant:** `var0.out` records byte **counts** per checkpoint, not offsets,
   so "the 1 byte is the `0x00630` latch" is inherited from the reference rather than measured on the variant.
   Each Route 1 variant must name the differing offsets itself — `--divergence-report` from the merged
   coordinator, or per-checkpoint `dumpram` with absolute paths as `run_item1.sh` does. A variant that reports
   "2 bytes" is not yet comparable to a reference that says "`0x00630` and `0x15FB`".

## 8. Byte-level deltas, and the "+10 cycles" characterisation is wrong for this episode

Variant 0 left a dump pair per checkpoint (`build/bisect/dumps_var0/`, 62 files of 131,072 B). I derived the
differing bytes myself with `cmp -l` — **and `cmp -l` prints octal byte values, so the printed column is not
hex**; the table below is converted to decimal.

| ruler | guest frame | offset | A | B | Δ(A−B) |
|---|---:|---|---:|---:|---:|
| 1,858,263,136 | 5,191 | `0x0630` | 241 | 238 | **+3** |
| 1,929,736,734 | 5,391 | `0x0630` | 40 | 37 | **+3** |
| 2,001,210,338 | 5,590 | `0x0630` | 36 | 39 | **−3** |
| 2,072,683,944 | 5,790 | `0x0630` | 203 | 210 | **−7** |
|  |  | `0x15fb` | 102 | 104 | **−2** |
| 2,144,157,550 | 5,990 | `0x0630` | 108 | 113 | **−5** |
|  |  | `0x15fb` | 104 | 102 | **+2** |
| 2,215,631,142 | 6,189 | `0x0630` | 212 | 208 | **+4** |
|  |  | `0x15fb` | 102 | 104 | **−2** |

Two conclusions, and one correction to a number I have been repeating all <notes>:

1. **The character of the difference is phase-like, not a constant offset.** The magnitudes are 2–7 and the
   **sign alternates** on both bytes (`+3, +3, −3, −7, −5, +4` and `−2, +2, −2`). `0x15fb` sits pinned between
   102 and 104. That is what a beam-relative counter looks like when two models sample at slightly different
   sub-frame positions — **not** the "+10 cycles" carried in earlier notes, which came from the cp-3368
   episode's ruler arithmetic and does **not** describe this split. Future variants are compared against this
   measured table; the "+10" is retired for the frame-5,191 reproducer.
2. **Determinism is stronger than "same verdict".** `cmp -s` shows the reference run's and Variant 0's dumps
   are **byte-identical on both sides** at ruler `1,858,263,136` — the same 128 KiB A-side image and the same
   128 KiB B-side image, produced by **different binaries** (Δ 15,288 B). Two independent builds of a
   generated program land on the same divergent guest state, byte for byte. If a later variant's dump differs
   from Variant 0's at a checkpoint both reached, that is a fact about the variant, never noise.

`0x15fb` is masked today as part of `$15D0–$15FC` under an uncited "dead residue" claim (`docs/decisions/0030`
point 4); a byte oscillating between 102 and 104 in lockstep with a beam latch is not dead residue, and the
writer hunt is delegated separately. **Resolved in `docs/research/45`: `0x15fb` is exactly the NMI-pushed PC
residue the wrapper claims — 102 = `0x66` and 104 = `0x68` are the low bytes of the WaitVblank poll loop at
`$C0:0566`/`$C0:0568`.**

## 9. The cause candidate is our own commit: `76fc2d3` (2026-12-05 01:52) set `paced_mmio = "all"`

Two results arrived together at 00:42.

**(a) Every Route 1 variant below `42fcc219` is unbuildable from the committed recipe.** The delegated variant
build at `ad6acbc2` died in **6 s** at the recipe loader with a single log line, `unsupported recipe emitter
options`. Verified by me on both sides of the fork:

```
ad6acbc2:tools/generation_recipe.py:125   ... not in ("off", "writes")
028049fa:tools/generation_recipe.py:125   ... not in ("off", "writes", "all")   -> raises at :126
```

and `git log -S` attributes **both** the widened guard and the `paced_mmio == 'all'` branch in
`recompiler/v2/emit_function.py` to **`c5b1c787`** — the branch commit inside an upstream merge request (`42fcc219` is its merge).
So `"all"` is a **feature introduced by that merge request**, not an alternate spelling of an existing option: the recipe is
coupled to `42fcc219` in exactly the way the emitted program is (§2–3). Bisecting below that commit requires
the recipe to move with it, i.e. `paced_mmio = "writes"`.

**(b) `paced_mmio = "all"` is a change we ourselves made.** `git log -S` on our repo:

| commit | date | value |
|---|---|---|
| `ed1442a` | 2026-12-02 | `paced_mmio = "writes"` — *"port: paced MMIO stores via generate.toml [emitter] paced_mmio"* |
| **`76fc2d3`** | **2026-12-05** | **`paced_mmio = "all"`** — *"Compile MMIO reads: paced_mmio = "all", pin snesrecomp 42fcc21 (one merge request)"* |

The committed program carries `generate_toml_digest = aa938cf2…`, i.e. the `"all"` recipe (`port/gen.lock`).
To<notes>'s first hard divergence appeared in a run of that program.

**Why the mechanism now hangs together.** The two diverging bytes are the game's own copies of the PPU beam
latches, written in `external/ff6/src/field/reset.asm:154-168` from **hardware reads** of `hSLHV` / `hOPHCT` /
`hOPVCT` (§8, `docs/research/45` §1). `76fc2d3` is precisely the commit that began pacing compiled MMIO
**reads**. A sign-alternating ±3-to-7 difference in values latched from beam-position registers is what you
would predict if the AOT and interpreted models charge those reads differently: the guest reads the beam at
slightly different emulated times, so it stores slightly different scanline numbers. That is a hypothesis with
a one-line cause, a named mechanism, and byte-level symptoms — which is more than we had an hour ago.

**The test that decides it** (`w0`, dispatched): regenerate at the **current** fork SHA `028049fa` with a
private copy whose `generate.toml` says `paced_mmio = "writes"`, everything else identical to the validated
Variant 0, then bracket against the same all-LLE reference. Single variable, no old fork needed (the MR-23
emitter accepts both spellings). Outcomes: **split gone** → the flip to `"all"` makes compiled MMIO reads
diverge, and the fix is a choice between modelling them correctly and reverting to `writes`; **split
unchanged** → config alone is insufficient and the MR-23 code is implicated, next cut `42fcc219` + `writes`;
**split moved / different byte** → dose–response, reported as such.

The delegated worker stopped rather than editing committed inputs, and integrity held through the failed attempt
(`emit = true` 0 / `emit = false` 2439, `program_manifest.json` sha256 still `5dede0b5…`, `gen-lock-check.sh`
exit 0, zero hosts) — which is the behaviour the fencing rules were written to produce.

**Corroborating timeline, with its limit stated.** `76fc2d3` is timestamped **2026-12-05 01:52:41 +0000**. The
newest `GATE PASS` artifact on this box is `build/cosim-dev-ng.log` at **2026-12-02 20:06** (the other is
`build/cosim-gate-fix.log`, 2026-12-02 00:39; the Dec-04 `trial-exitw-resume.log` is a feature trial, not a
gate). So **no green gate we hold on disk post-dates the flip**, and the first hard divergence lands three
hours after it. The limit is honest and important: everything after the flip was a *longer* run — the 885k-frame
playthrough is the first thing with enough frames to reach 673,600 at all — so run length is confounded with
the config change, and this timeline can raise confidence but cannot close the question. That is exactly what
`w0` decides, because it changes the config and nothing else.

## 10. What `paced_mmio` actually does to the emitted program — measured, with the equality that proves it

Two `"writes"` regenerations of the **same** fork SHA (`028049fa`) as the committed `"all"` program, compared
on emitted C. Counts below were produced by the delegated worker and **re-measured by me** with the same
one-liners:

| metric (`grep -rho … | wc -l`, `du -sb`) | committed `"all"` | `w0b` `"writes"` | Δ |
|---|---:|---:|---:|
| `MMIO remains authoritative LLE` guard comments | 49,194 | 196,551 | **+147,357** |
| `interp_tier_dispatch_tail(` | 331,777 | 479,134 | **+147,357** |
| `cpu_add_aot_internal_cycles(` | 283,598 | 283,598 | **0** |
| `RecompStackPop(` | — | +147,357 sites (212 in one sampled file) | — |
| tree bytes | 660,708,243 | 734,909,880 | **+74,201,637** |
| `.c` files / files differing | 404 | 404 / **235** | — |
| `program_manifest.json` sha256 | `5dede0b5…` | `5dede0b5…` | **identical** |

**The two deltas are exactly equal**, which is the mechanism showing itself in the data: each emitted MMIO
guard contributes precisely one tier hand-back and nothing else moves.

**Why the direction looks backwards and isn't** (`recompiler/v2/emit_function.py`, fork `028049fa`, ~:2569-2580):

```python
if paced_mmio == 'all' and plain_mmio_access(_insn):
    _guard = None                                    # compile the access in place, inside the paced helpers
elif paced_mmio in ('writes', 'all') and _is_store:
    _guard = apu_port_guard(_insn)
else:
    _guard = mmio_guard(_insn)                       # hand this access back to the interpreter tier
```

So the guard metric counts **hand-backs**, not paced sites: `"all"` paces *more* access types and therefore
hands back *fewer*. `"writes"` leaves plain MMIO **reads** unpaced, and they exit compiled code through
`interp_tier_dispatch_tail`. The fork's own comment above that block states why the feature exists at all:

> *"The paced helpers bracket each hardware access so devices see the interpreter's clock and access offset
> (`cpu_state.h g_cpu_aot_hw_access_begin`): status, counter and APU-port reads are cycle-sensitive, and
> **compiling them without that put Final Fantasy III one frame out of step**. RMW and pointer-mode loads stay
> interpreted."*

That sentence is the closest thing we have to a statement of intent for `MR-23`, and it is about *this* symptom
family: cycle-sensitive **status/counter reads**, which is exactly what the beam-latch bytes in §8 are copied
from.

**Three method rules that came out of getting this wrong in both directions:**

1. **`program_manifest.json` is the analysis manifest and is invariant to the emit option** — byte-identical
   `5dede0b5…` on both trees. **Digest equality proves nothing about whether the knob took effect.** (The fork
   test `tests/v2/test_paced_mmio_cache_identity.py` pins the *cache-key* behaviour: `"off"` leaves the analysis
   digest alone, `"writes"` changes it — which is not the same object as the manifest file.)
2. **The right discriminators are emitted-C properties**: `du -sb`, `.c`-only content digest, guard-comment
   count, `interp_tier_dispatch_tail(` count. `cpu_add_aot_internal_cycles(` is **not** a discriminator — identical
   on both, and a stop-rule built on it nearly halted a valid variant at 00:57.
3. **`run_variant.sh` cannot be used for any regenerated variant.** Its side-A branch is
   `[ ! -d "$A/build-cosim/CMakeCache.txt" ]` — testing a **file** with `-d`, so the condition is always true,
   the "fresh" branch always runs, and it replaces `$A/src/gen` with the committed program. Observed
   consequence: `w0`'s completed 6-minute regeneration (`Generate complete`, atomically published at 00:48)
   was gone by 00:49, replaced by the committed tree with its original mtimes. **Variant 0's result stands** —
   it was deliberately a frozen-program build — but every Route 1 variant must be built directly and bracketed
   with a private driver whose protocol block is provably identical (`build/bisect/w0_bracket.sh`,
   `diff`-verified against `run_variant.sh:119-215`).

Because `"writes"` routes unpaced reads *through the interpreter*, a vanished split will **not** mean "reads are
innocent". It will mean the divergence lives in the compiled-and-paced handling of hardware reads — their cycle
model, or their interaction with tier boundaries — since the alternative being tested is executing those same
reads in the interpreter.

## 11. Generation is deterministic — the risk that would have invalidated every bisect result is closed

The determinism pair (`w0b`, `w0c`: same fork SHA `028049fa`, same `"writes"` recipe, same `--emit all`, run at
00:53–00:55 and 00:57–01:01):

| | `w0b` | `w0c` |
|---|---|---|
| `.c` files | 404 | 404 |
| emitted tree bytes | 734,909,880 | 734,909,880 |
| `cat *.c \| sha256sum` | `a5e6a4e8cd759e9aadff…` | **`a5e6a4e8cd759e9aadff…`** |

**Byte-identical output from two independent regenerations.** This was ranked above the bug itself, because if
emission were non-deterministic, "variant X differs from variant Y" would be uninterpretable and the whole
bisect method would have to be rebuilt around captured artifacts. It isn't, so:

- The `(fork SHA, emit-recipe digest, generated-program digest)` identity triple is sound — the program digest
  is a property of the inputs, not of the run.
- `docs/research/44`'s "second digest scheme" worry is moot in practice: content digests over `src/gen/*.c`
  compare cleanly across trees. **Note the method must be stated** — a plain `cat *.c | sha256sum` is glob-order
  dependent and a name-sorted per-file digest gives a different value for the same tree (`e55760af…` vs
  `a5e6a4e8…` above are the *same tree*, two methods). Name the command with every digest, always.
- Re-running generation costs ~6–7 minutes (emit ~200 s, analysis 67–89 s, ingest before that), which is cheap
  next to the 20–22 minute compile. A <notes> of variants is therefore gated by **compiles**, not generation.

## 12. `writes` is not better — and the frame-5,191 episode is chronic, not transient

Both configurations bracketed over the **same 38 checkpoints** (guest frames 598 → 7,986, stride 200), against
the same all-LLE reference (`268af073…`, verified at launch). Differences derived by me from the per-checkpoint
128 KiB dump pairs with `cmp -l` (octal → decimal converted), so masking plays no part in what follows.

| | committed `"all"` (`ref40`) | variant `"writes"` (`w0b`) |
|---|---|---|
| A binary | `ebb9322d…` (committed) | `231674b4…`, 17,199 `bank_*` |
| entry ruler equality A vs B | `142,896,746 = 142,896,746` | same |
| first split | frame **5,191** | frame **5,191** |
| checkpoints with differences | **13 / 38** | **15 / 38** |
| offsets ever differing | `0x630` (×13), `0x15fb` (×6) | `0x630` (×8), `0x15fb` (×4), `0x632` (×1), **`0x15e3` (×14)** |
| `0x630` deltas | +3 +3 −3 −7 −5 +4 **+20** +7 −7 −12 −8 +9 +11 | −2 −3 −6 +7 −5 −4 −3 +9 |
| `0x15fb` deltas | ±2 | ±2 |
| **`0x15e3`** | **never differs** | **+2 at every one of its 14 checkpoints, frames 5,391 → 7,987, never once equal** |

### The two conclusions

**1. "It heals at cp 32" was an artifact of where we stopped looking.** Extending the committed build to cp 40:
cp 32 MATCH, then **cp 33 SPLIT, cp 34 SPLIT**, cp 35 MATCH, cp 36–40 SPLIT. The episode is **chronic with
intermittent reconvergence**, not a ~1,200-frame transient — and §7's "transient, and therefore inside what the
gate forgives" reading is retracted. The reconvergences are real (whole 128 KiB identical at cp 32 and cp 35)
which is why a grace window can forgive an individual episode; it cannot make the divergence stop coming. My
own earlier claim that the earliest symptom was safely inside the transient window was wrong, and it was wrong
because I read a bracket that ended at exactly the checkpoint where luck looked good.

**2. `paced_mmio = "writes"` is not the fix — it adds a persistent difference the committed build does not
have.** `"all"` diverges only at the two phase-flavoured bytes (`0x630` beam latch, `0x15fb` NMI-pushed PC
residue — both explained in `docs/research/45`). `"writes"` diverges at those *and* at **`0x15e3`, exactly +2,
from frame 5,391 to the end of the window, never once equal, and absent from every checkpoint of the `"all"`
build.** So the `"all"` flip in `76fc2d3` is **not** the source of a persistent state difference; if anything
the `"writes"` configuration is the worse of the two on this evidence.

**What `+2 frozen for 2,600 frames` means.** `0x15E3` sits inside actor slot 0's 37-byte block (`$15DB+X`,
`battle/equip.asm`) and inside the masked band `$15D0–$15FC`. A *live* counter or HP/MP field would drift
further than exactly +2 across 2,600 frames of gameplay; a byte that changes once and then never again is the
signature of **stale stack** — which is precisely what the mask claims for this region. The leading reading is a
16-bit value (a return address or a code offset) whose **low** byte differs by 2 while its high byte matches:
two instructions 2 bytes apart, left on the stack by the interrupted path. If that is right, `0x15e3` is not a
corruption to fix but a **pointer to a place where the two models execute different instructions** in the
`"writes"` configuration — the hand-back path itself is the obvious candidate, since that is the code the two
builds disagree about existing.

**And the uncomfortable methodological point:** *every* byte in this table is inside `--ram-mask`. So the
frame-5,191 "reproducer" reproduces **masked, phase-flavoured** divergences — it has not yet been shown to
reproduce the unmasked bug (the `$7E:9849` text-scroll HDMA table at frame 673,600). It is a valid instrument
for a family of sub-frame timing differences, and possibly a *different* family from the one that halted the
playthrough. The pending question "same bug as cp 3368?" now has a sharper form: **does the pair ever diverge
outside the mask on a short window at all?** A 60,000-frame unmasked search of the committed pair is running to
answer exactly that; if it comes back with only masked bytes, the reproducer cannot decide the identity
question and the diagnostic ladder has to move to a later scene — the item-menu window around frame 673,600 —
even though that costs hours rather than minutes.

## 13. The 60,000-frame unmasked search: divergence outside the mask at **frame 14,376**

Committed `"all"` build (`ebb9322d…`) against the all-LLE reference (`268af073…`), **stride 200, 300 requested
checkpoints, 298 compared**, guest frames 598 → 59,902. Differences derived by me from every 128 KiB dump pair
(`cmp -l`, octal→decimal), classified against the mask ranges `$15D0–$15FC`, `$0630–$0632`, `$F230–$F232`.

**266 of 298 checkpoints differ.** The mask's own bytes dominate:

| offset | checkpoints | first seen | character |
|---|---:|---|---|
| `$F230` | **228** | 14,576 | **frozen** at a constant delta (−11 for ~11,000 frames, then −3, −6) |
| `$0630` | 175 | 5,191 | jitter, −252 … +61; a constant −11 stretch across 21,564–26,157 |
| `$15E3` | 71 | 26,556 | constant +2, later −2 |
| `$15FB` | 61 | 5,790 | always ±2 (`0x66`/`0x68`, the poll-loop PCs) |
| `$15D0/$15D2/$15D4/$15D5/$15D8` | 22–24 each | 21,964 | a settled stack band; one checkpoint at 26,357 lights up 14 bytes at once (`$15CF…$15DA`) |

**And outside the mask — the first thing we have ever seen there on a short window:**

| offset | checkpoints | notes |
|---|---:|---|
| **`$00EF`** | 1 | **frame 14,376, delta −16 — the first out-of-mask divergence** |
| `$00E0` | **20** | from frame 14,776; large swings (+223, −216, −203, +153, −133 …) |
| `$000A` | 14 | frames 37,738–42,330, delta ±1 |
| `$00E1`, `$00E8` | 1 each | frames 35,542 and 35,542 |

**What this changes.** The claim I closed §12 on — that the short-window reproducer only touches masked bytes —
is **refuted by running it longer**: unmasked, live-address divergence appears at **frame 14,376**, which costs
**about 100 seconds** at the measured 150 f/s with turbo on, not hours. The reproducer ladder is viable after
all; it just needed to reach ~cp 72 instead of cp 26. A 50-frame-resolution run (`ref17k_s50`) is pinning the
exact first frame now.

**A second, independent confirmation of `docs/research/45`.** `$F230` is the Mode-7 `mvn` **copy** of `$0630`
(`world/init.asm:1411-1423`). In the data, `$0630` holds a constant `−11` delta across frames 21,564–26,157
while `$F230` has already been frozen at **−11 since frame 14,576** and keeps that value for thousands of
frames *after* `$0630` returns to jittering — exactly what a one-time save/restore copy should do: it captured
the divergent value at world-map entry and never refreshed it. The mechanism, the offset arithmetic
(`$F120 + ($0630 − $0520) = $F230`) and the observed time-series agree.

**But the gate-blindness conclusion stands, and is worse than stated.** 266/298 checkpoints differ and the mask
covers essentially all of it, so a run could report "state agreed" across 59,902 frames while the two models
disagreed at 228 of them on `$F230` alone. `$00E0` differing at 20 checkpoints with swings of ±200 is *not*
phase noise and *is* outside the mask — the next job is to name what those five addresses hold (they are **not
labelled** in the pinned RAM notes: `field-ram.txt` documents `$062E–$0632` fine but has no `$00E0`/`$00EF`
entry, and my first grep matched constants *equal* to those values, which is not the same question), then to
determine whether the `$00EF`/`$00E0` pair at frames 14,376–14,776 is the same mechanism as the `$7E:9849`
text-scroll divergence at frame 673,600 — the identity question, now approachable in minutes.

### 13.1 Correction and refinement: persistence is the discriminator, not occurrence

Re-running the same comparison at **stride 50** (340 checkpoints, frames to 17,000) moved the *first* out-of-mask
divergence from 14,376 to **frame 5,241, `$131E`, Δ +1** — so "first unmasked frame" is only meaningful
**relative to a stride**, and the 14,376 figure above is a sampling boundary, exactly the mistake the
stride-perturbation control in §7 was designed to prevent. At stride 50 the out-of-mask set is: `$131E` (+1,
5,241), `$001B` (+1, 5,890), `$00FE` (−1, 14,326), `$00EF` (−16, 14,376), `$00E0` (5 isolated events,
14,776–16,373) — **9 events in 17,000 frames.**

What separates a real state bug from sub-frame sampling is **persistence**, so both runs were re-analysed by
event structure rather than by occurrence:

| offset | events | structure | deltas | reading |
|---|---:|---|---|---|
| **`$000A`** | 14 | **3 contiguous bursts**, frames 37,738–39,136+ | alternating **−1, +1** | ⚠ **re-read in §13.2**: at stride 50 these events are *not* contiguous; the "permanently off by one" reading was aliasing |
| `$00E0` | 20 | 7 bursts, 14,776–59,502 | +83, −118, +63, +153, −133, −78, +223, −2, −203, +37 | large value differences in bursts — a derived/sampled quantity, but recurring |
| `$00E1`, `$00E8` | 1 each | single | +23, +1 | one-shot, same checkpoint (35,542) |
| `$00EF` | 1 | single | −16 | one-shot |
| `$131E`, `$001B`, `$00FE` | 1 each | single | +1, +1, −1 | one-shot, ±1 — consistent with a counter sampled one tick apart |
| `$15CF` | 1 | single, inside the 26,357 burst | −114 | **not masked — see below** |

**`$000A` is the lead.** A byte differing by exactly ±1 over many *consecutive* checkpoints is not sampled at a
different moment — it has desynchronised and stayed there. That is the shape of "one frame out of step", which
is the `MR-23` author's own description of what un-paced compiled hardware accesses do. Naming `$7E:000A` is now
the top static task (`docs/research/46`, delegated).

**The mask's edge is one byte too tight.** `$15CF` diverged by −114 and is **outside** `$15D0–$15FC` — it is the
byte immediately below the range, and it lit up as part of a 14-byte block (`$15CF…$15DA`) at frame 26,357, i.e.
an interrupt frame pushed at a different instant. Whatever mechanism justifies masking `$15D0–$15FC` also covers
`$15CF`; as written, the mask misses its own boundary. That belongs with the mask-split change already recorded
for decision 0030 — and it cuts both ways: `$15E9/$15ED/$15F5` are live HP/MP and should come **out**, while
`$15CF` may legitimately belong **in**.

### 13.2 Stride 50 across 43,000 frames: 86% of checkpoints differ, `$000A` is not continuous, and a five-byte block appears at `$7E:1F9BB`

`ref43k_s50`: same committed `"all"` pair, **860 checkpoints, stride 50**, guest frames to 42,980.
**739 of 860 checkpoints differ (86%).** Eighteen out-of-mask offsets:

| offset | events | frames | notes |
|---|---:|---|---|
| `$00E0` | **59** | 14,776–42,380 in 33 bursts | 20 events at stride 200 → **59 at stride 50**: a genuinely noisy scratch byte, ~7% of samples |
| `$000A` | 14 | **37,738; 37,938; 38,137; 38,337; 38,537; 38,736; 38,936; 39,136; 39,535; 39,735; 40,533; 41,132; 42,131; 42,330** | deltas −1/−1/−1/+1/+1/+1/+1/−1/−1/−1/+1/−1/+1/−1 |
| `$1F9BB`–`$1F9BF` | 1 each | **all at 35,492** | **+178, +219, +178, −33, −77 — five consecutive bytes** |
| `$15CF` | 3 | 26,257–26,357 | constant **−114** |
| `$00FE` | 2 | 14,326; 35,492 | −1, +5 |
| `$002D`, `$00E1`, `$00E2`, `$00E8`, `$00EF`, `$00F9`, `$00FF`, `$131E`, `$001B` | 1 each | 5,241–35,891 | single shots |

**Correction to §13.1, again by sampling finer.** I called `$000A` "3 contiguous bursts → a counter permanently
off by one tick". At stride 50 the events are **spaced ~200 frames apart** — 37,738 then 37,938, not every 50
frames — so the difference is **not** continuous. If it were a stuck off-by-one, stride 50 would have found
roughly four times as many events; it found exactly the same 14. The coarse grid aliased a phenomenon that
recurs on a period near the stride I had chosen, and I read the alias as a mechanism. **Unresolved question,
recorded rather than guessed:** why the recurrence lands on a ~200-frame period. The next measurement is a
narrow window (stride 25 across frames 37,600–38,400) to see the real pattern before any further theory.

**What did not change under finer sampling, and is therefore solid:**

1. **`$00E0` is far more active than the coarse grid showed** (20 → 59 events). It is the menu subsystem's most
   written scratch byte (`docs/research/46` §4 counts 142 direct-page stores to `$00E0/$00E1`), it self-heals,
   and it carries no persistent residue. Correct use: a **canary**, not a target.
2. **A five-byte block `$7E:1F9BB…$1F9BF` differs at exactly one checkpoint, 35,492**, alongside `$00F9` and
   `$00FF` at the same frame and `$00E1`/`$00E8` fifty frames later. That is the most **structured** unmasked
   difference found all <notes> — five consecutive bytes with large deltas is a data record, not a phase
   artifact.
3. **`$15CF` is constant −114 across three checkpoints** (26,257–26,357), reinforcing that the mask's lower edge
   sits outside its own footprint.

**Address semantics verified rather than assumed:** the dump is the host's flat `g_ram[0x20000]`, hashed whole at
`external/snesrecomp/runner/src/cosim_state.c:120` and written whole at `:166`, with the address probe rejecting
`addr >= 0x20000` at `:211`. So **a dump offset is the 17-bit WRAM index**, and `$7E:1F9BB` is a real address in
WRAM's second 64 KiB bank — which, importantly, **is not documented in the pinned disassembly's notes**
(`field-ram.txt`/`battle-ram.txt` stop at `$1FFF`; greps for `$7E1xxxx`/`$1Exxx`/`$1Fxxx` rows return only ROM
map entries like `D1F9AB-D1F9B2` and the unrelated `$11F9`). Naming that block needs a write-site search in the
authority for 24-bit stores reaching `$7E:1F9BB`, which is a static job, not a run.

### 13.3 `$7E:1F9BB` is a magitek train graphics staging buffer — and the two mistranslation candidates were already interpreted

Delegated static search (`a delegated agent`), every load-bearing line re-verified by me.

**The address resolves.** Offset `0x1F9BB` is byte `0x3A3` inside the region documented at
`external/ff6/notes/world-ram.txt:334` (verified): *"`$7F9618-$7FE617` magitek train ride graphics buffer
(80 * 256 bytes each); only the first 80 bytes are used."* So the five-byte block is **live tile graphics
staged for a DMA to VRAM**, not saved state and not a record.

**Who writes it.** `UpdateTrainGfx`, `pc24 EE9F14` (`src/world/train_update.asm`), which each invocation (a)
clears the buffer with an indexed `stz` loop stepping `$0100` under `DBR = $7F`, covering
`$7F:9618 → $7F:E618`, and (b) redraws the 11 train tiles through the WRAM write port (`hWMADDL`/`hWMDATA`)
using a pointer table. It runs **once every 4 frames** from `src/world/world_start.asm:561`, reached via
`MagitekTrain` (`EE8C48`) from event command `$AE`. **No literal operand anywhere in the ROM names the
address**: authority byte-pattern scans for `bb9f`, `bb9f7f`, `bbf9`, `bbf901` return 0 hits (by pattern), and
the source grep for the same digits finds only unrelated ROM code labels. This is `docs/research/45` §2's
lesson a second time — the destination disappears into a register.

**What that means for the bug.** A difference in a buffer that is cleared and redrawn every 4 frames is
**another canary**, not the defect — the most structured signal of the <notes> demotes to a phase artifact. But
it is a *useful* one: divergence in a 4-frame-cadence buffer is what you see when the two models sit at
**different points in that 4-frame cycle**, i.e. they are some small number of frames apart. That is testable
directly, and the test is running: a **stride-1 bracket** across frames 37,600–37,850 comparing A's frame *f*
against B's frame *f + k* for `k ∈ −3..+3` (`phase38k`). If some non-zero `k` makes the whole 128 KiB equal,
the models are not computing different state — they are **one run out of step in frame alignment**, which is a
different bug, and a much better-scoped one.

**The important negative, and why verification precedes dispatch.** The `$000A` lead suggested pinning the
menu auto-repeat routines to the interpreter to see whether AOT translation of `menu/ctrl.asm` was at fault.
**Those routines are already interpreted on the AOT side:** `port/recomp/bankc3.cfg:1406` `force_lle c3a4bd`
and `:1408` `force_lle c3a4f6` (verified directly), and `UpdateTrainGfx` is likewise already pinned at
`port/recomp/bankee.cfg:174`. So the `$000A` Right-bit difference is produced by code that runs in the
**interpreter on both sides of the pair** — which means it cannot be an AOT mistranslation of that routine. It
has to come from **when** the routine runs, or from state it observed between our samples.

That closes the mistranslation hypothesis for both candidate sites and saves a 22-minute build. Third time
to<notes> that a proposed `force_lle` experiment was already in effect — consistent with the standing lesson
that these pins are load-bearing and usually already present. The remaining live hypothesis is therefore
**frame/interrupt cadence alignment**, and §13.4 (the `phase38k` result) is the experiment that decides it.

### 13.4 The frame-phase test is negative — and no window we have measured touches the real bug at all

`phase38k`: committed pair at **stride 1**, 252 consecutive guest frames (37,600–37,850), comparing A's step *i*
against B's step *i + k*. Ruler deltas confirm true single-frame stepping (`357,370 / 357,354 / 357,370 / 357,400
/ 357,388` ≈ 1.00 frame each).

| k (frames) | −4 | −3 | −2 | −1 | 0 | +1 | +2 | +3 | +4 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| identical 128 KiB images | 0/248 | 0/249 | 0/250 | 0/251 | 0/252 | 0/251 | 0/250 | 0/249 | 0/248 |

**No shift rescues the comparison.** The two models are **not** "one frame out of step" in the sense of the same
state sequence sampled at an offset: whatever they differ in, they differ in *at every step*, and shifting B by up
to ±4 frames never produces equality. **Not one of 252 consecutive frames is byte-identical.** What differs, over
those 252 frames:

| offset | frames (of 252) | reading |
|---|---:|---|
| **`$F230`** | **252 — every frame** | the frozen Mode-7 copy of the profiler byte; persistent inside a window |
| `$15E0`, `$15DC`, `$15DE`, `$15D9`, `$15DA` | 43, 5, 5, 2, 2 | stack band, intermittent |
| `$00E0` | 39 | menu scratch |
| `$000A` | 5 | the controller repeat-state word (`zRepCtrlState`, `menu/menu_ram.inc:22`) — **2% of frames**, i.e. a flicker, not a stuck difference |

**And the finding that reframes the whole evening.** I re-scanned **every dump set saved to<notes>**
(`ref60k`, `ref43k_s50`, `ref17k_s50`, `phase38k`, `var0`, `dumps_item1`) for differences anywhere in
`$7E:9800–$7E:9900`:

> **0 divergences.** Across ~1,400 checkpoints and 60,000 guest frames, the `$7E:9849` item-menu text-scroll HDMA
> table — the region that actually broke the playthrough at frame 673,600 — **never differs once**.

So the reproducer ladder I have been climbing all <notes> reproduces a **masked, sub-frame family** (beam latches,
NMI-pushed PC residue, stack residue, scratch, the Mode-7 copy) and **does not reach the real bug at all**. Every
"chronic / 86% of checkpoints / no-heal" statement above is true about *that* family and says nothing about the
`$9849` failure. The two must not be conflated, and §7's "same class, identity unproven" now has a concrete
negative datum attached: within 60,000 frames the classes never co-occur.

**What the real bug needs.** `UpdateTextScroll` runs when the item list is actually scrolling (`z46` bit 5, with
`WaitFrame` masking input while `zWaitCounter ≠ 0`). The movie we replay simply doesn't scroll an item list
inside the first 60k frames, so the accumulating table is never accumulating. The mechanism is reachable early in
the game — the item menu exists within the first scene or two — so the decisive window is a **scripted** one:
drive a new game to a party inventory, hold a direction so the item list scrolls for a few hundred frames, and
bracket *that* at fine stride, probing `0x9849–0x98B3` plus `$z46/$zWaitCounter/$zTextScrollRate` as mechanism
witnesses. Reaching that state is minutes of stepping, not the 102 minutes the 666,666-frame entry would cost.

## 14. Tooling facts from the scripted-window attempt — including a silent-failure mode in my own driver

A delegated attempt to script the item-menu window (`a delegated agent`, 50 min) did not reach a menu, but
produced five facts that change how the next attempt is built. All verified by me.

1. **A divergence lower bound we did not have before.** Its bracket covers guest frames **74 → 1,048**, and I
   re-compared all 41 dump pairs myself: **41/41 byte-identical, every file exactly 131,072 B.** So the AOT and
   all-LLE builds agree completely through the first ~1,000 frames, and the first observed split is 5,191. The
   window where the mechanism starts is bounded on both ends.
2. **A real silent-failure mode in my own driver: the vacuous MATCH.** The comparison line was
   `a = open(da).read() if ok_a else b""` and then `st = "MATCH" if a == b else "SPLIT"` — so **if `dumpram`
   failed on both sides, two empty buffers compared equal and the checkpoint reported MATCH**. "No evidence"
   became "the two sides agree", which is the worst possible direction for a gate to fail. Guarded in
   `build/bisect/long_bracket.sh`: a missing reply or a short file now prints `ERROR no-dump` / `ERROR short-dump`
   and is counted separately, never as a match. (This run's 41 matches were verified genuine — the hazard is
   latent, not exercised.)
3. **Why its probes kept failing:** `serve_until_step` (`external/snesrecomp/runner/src/cosim.c:159-175`) services
   **`step`, `status`, `chain`** and ignores everything else, so a `dumpram` sent anywhere other than
   immediately after a `parked` reply is never answered. Every `KeyError: 'frame'` it hit was that, not a guest bug.
4. **The instrument that was missing, now found:** the host's script vocabulary has
   **`until <addr> <op> <hex> [timeout]` and `until16` (`host_main.c:1023-1024`)**, `savestate N` (`:1015`), a
   non-modal `save_state` entry flag (`:872`), and **`g_script_failed` → exit 3 when an `until` times out** (`:891`).
   That converts "did we reach the scene?" from an assumption into a hard, self-reporting gate — the thing whose
   absence made the last attempt unverifiable. Also confirmed: **`turbo` skips renders, not guest frames**
   (`:5464`), so it buys wall-clock only.
5. **The vendored dependency was stale, and it was hiding a feature.** `external/snesrecomp` sat at `0f5707af`
   while `external.pins` said `028049fa`, and I found it the hard way: grepping the vendored coordinator for
   load-state support returned **0 matches** — the mid-movie resume we merged in `MR-26` was simply not present
   locally. With the box idle I refreshed it to the pin (`git … checkout --detach 028049fa…`; the tree is
   gitignored via `external/`, so this is a local operation, not a repo change), the coordinator now carries
   **17** load-state references, and `port/gen.lock` has been re-recorded: **no `MISMATCH` line**, the <notes>ly
   drift warning this lock was built to surface is finally quiet, `gen-lock-check.sh` still exits 0, and the
   program digest is unchanged at `5dede0b5…` — as it must be, since nothing was regenerated.

## 15. Three offline results from the saved dumps — including the cleanest signal found all <notes>

All of this came from re-reading dumps already on disk (`build/bisect/mirror_scan.py` plus short python), with
**no emulator running**, while a worker held both host slots.

### 15.1 The masked `$15D0–$15E8` band has no writer and no mirror partner

`battle/equip.asm` explains `$15E9`/`$15ED` (HP/MP high) and `$15FB` (equipment). Nothing else in
`external/ff6/src/**` writes into `$15D0–$15E8`: not a literal store, not a long `$7e15xx` form, not a
pointer-indirect `sta ($15xx),y`, not an `mvn`. And `docs/research/45` §6 has already shown it is not the
hardware stack. So the bytes we waive there have **no identified writer at all**.

I tested the remaining innocent explanation — that they are a *copy* of something, the way `$7E:F230` is the
Mode-7 `mvn` copy of `$7E:0630` — by comparing change signatures across all 252 stride-1 dumps: for every
offset, the (frame set, delta sequence) pair. **No partner exists** for `$15DC`, `$15DE` or `$15E0`, either
identical-in-detail or even identical-frame-set-only. They are written independently.

Their change structure fits a **byte-per-slot array being poked slot by slot**: of 252 consecutive frames, 44
have a band divergence — 34 with exactly **one** offset changed, 9 with two, and a single frame (index 35) with
seven. Suggestive, and consistent with the fork's own debug overlay, which treats `0x1540 / 0x1558 / 0x157c /
0x1588 / 0x15b8 / 0x15dc` as per-object fields addressed `base + slot`
(`external/snesrecomp/runner/src/debug_server.c:4645-4662`). Under that reading `$15E0` is `0x15DC + 4`. I am
labelling this **fork-internal evidence, not authority**: it says what one of our own tools uses the region for,
not what the disassembly says. It does kill the "dead residue" framing — a per-object array is live, on-screen
state.

### 15.2 `$7E:000A` diverges on a **40-frame clock**, and only that byte does
*(Named `zRepCtrlState` below on the strength of `menu/menu_ram.inc`; §15.6 retracts that label — the behaviour
described here is measured and stands, the name is contested.)*

Over 252 consecutive frames, the five `$000A` divergences sit at window indices **18, 58, 98, 138, 178** —
gaps **40, 40, 40, 40**. Deltas `+1, −1, +2, −1, +2`. This is not noise: it is a phase-locked slip at a fixed
cadence, the kind of thing a *rate* difference produces and a random race does not.

Two further measurements pin down what kind of quantity it is:

- **Both sides change this byte on every single frame** (251/251 transitions on each side), alternating
  `V, 0, V, 0` with the same values; the per-frame delta histograms are near-identical (`A`: 94×72, 93×184,
  18×176, 18×80; `B`: 94, 93, **20**, **20**, 6, 6). So it is not stuck, and the two models are doing the same
  dance — they disagree only about phase, five times per 252 frames.
- **The other controller words are identical.** `$0004` `zRawCtrlState`, `$0006` `zCurrCtrlState`, `$0008`
  `zNewCtrlState`, `$000C` `zPrevCtrlState` never differ; only `$000A` does.

The layout is confirmed by the source rather than by inference: `menu/menu_ram.inc:4` opens `ram_org $00`, and
the words run `zZero $00, z02 $02, zRawCtrlState $04, zCurrCtrlState $06, zNewCtrlState $08, zRepCtrlState $0A,
zPrevCtrlState $0C`, with the source's own `; $0e` comment on `zSpritePtr` landing exactly where the walk puts it.
So `$7E:000A` is **`zRepCtrlState_L` — "controller state with repeating buttons"** — and the read sites test
Up/Down/Start out of its `_H` byte.

**What that localises.** Input *capture* is identical on both sides — Raw, Curr, New and Prev agree byte for
byte. The disagreement is confined to the **auto-repeat derivation**, and it fires on a fixed 40-frame cycle.
That is a much sharper statement than anything in §13: not "state sometimes differs", but "the two execution
models tick the repeat logic differently once every 40 frames, then re-converge immediately". It also refines my
own note in `docs/research/46`, which recorded the off-by-one and its bursts but not the period — at stride 50 a
40-frame period is invisible by construction, which is the second time to<notes> that unstated stride has hidden a
result.

### 15.3 Every dump set, re-sampled in frames: one **40-frame** clock, and the aliasing that hides it

The checkpoint-index view above is not comparable across runs — the sets have different strides. Re-deriving each
set's event positions in **guest frames** (`round(ruler / 357,954)` — divisor wrong, see §18; every conclusion in
this section is index-based and survives) gives one consistent story:

| dump set | stride | pairs | `$000A` events | frame gaps |
|---|---:|---:|---:|---|
| `phase38k` | 1 | 252 | 5 | **40, 40, 40, 40** (37,618 → 37,778) |
| `ref43k_s50` | 50 | 860 | 14 | 200, 199, 200, 200, 199, 200, 200, **399**, 200, **798**, **599**, **999**, 199 |
| `ref60k` | 200 | 298 | 14 | *identical list, frame for frame* |
| `ref17k_s50` | 50 | 340 | **0** | — (overlapping frames!) |
| `w0b` (`writes`) | 50 | 38 | 0 | — (different window: 5,391–7,987) |
| `var0` (frozen route) | 50 | 30 | 0 | — (same: 5,191–7,987) |

**This is a single 40-frame clock seen at three sampling phases, and the arithmetic matches exactly.** Event
frames are `≡ 18 (mod 40)` in all three sets that see them (37,618 and 37,738 both satisfy it). `ref43k_s50`
samples frames `≡ 38 (mod 50)`; the intersection condition `50k + 38 ≡ 18 (mod 40)` reduces to `10k ≡ 20 (mod 40)`,
i.e. **k ≡ 2 (mod 4) — one hit every four checkpoints, 200 frames** — which is precisely the observed 200-frame
cadence (the 199/200 alternation is the host's own per-frame cycle jitter — σ ≈ 17.5 cycles around 357,364 c/f,
§18 — not a dot-clock half-cycle). `ref17k_s50` covers overlapping frames at a
*different* phase and therefore sees **nothing at all**, which is the mechanism behind the "3 contiguous bursts"
description in `docs/research/46`: that was aliasing, and this is its proof.

Two consequences, and the second one is the important one:

1. **The clock is not unbroken.** From 37,738 to 42,330 the sampled intersections should number ~24 and only 14
   fire, so the 40-frame train runs in episodes with gaps (399/599/798/999-frame silences). A fixed-period signal
   that switches on and off is a *conditional* one — something in the game state gates it.
2. **Any experiment on this signal MUST use stride 1.** `ref17k_s50` is the counterexample: a 340-checkpoint run
   spanning the very frames where the effect is strongest, reporting zero. The scored loop below is therefore a
   stride-1 loop only — a coarser stride can miss the entire phenomenon and report a clean window.

### 15.4 Why this matters operationally

`$000A` is **outside** the mask, so it is gate-visible today. It gives us, for the first time, a cheap *scored*
signal: replay **the same window** — the `phase38k` entry point, guest frames ≈37,600–37,850 — at **stride 1**
(never coarser, per §15.3) against the all-LLE reference and count how many of the five baseline events appear — 5 = unchanged, 0 = fixed, a different period = changed but not fixed. One experiment is
~2 minutes of stepping and needs no new build: the `writes` variant binary is already on disk
(`build/bisect/w0b/port/build-cosim/FinalFantasyIiiSNESRecomp`, md5 `231674b4…`), and `paced_mmio = "off"` is the
third value available in `port/recomp/generate.toml`. That is a real bisect loop rather than a 6-hour
playthrough, and it is the next thing I would run.

### 15.5 At the event frames, nothing else is different — which rules out the repeat routine and points at the pad latch
*(§15.7 withdraws the pad-latch hypothesis and the controller naming this section leaned on; the offset census and
the force_lle exoneration are measurement and stand.)*

Dumping the full offset list for each of the five event frames in `phase38k`:

| frame idx | offsets that differ | `Rep` A / B |
|---|---|---|
| 18 | **only** `$7E:000A`, `$7E:F230` | 177 / 176 |
| 58 | same two | 176 / 177 |
| 98 | same two | 178 / 176 |
| 138 | same two | 177 / 178 |
| 178 | same two | 178 / 176 |

(`$F230` differs on all 252 frames anyway, per §13.4 — so on these five frames `Rep` is the **only** additional
byte out of 131,072.) And every variable the auto-repeat logic reads is identical on **all 252** frames:

`zRawCtrlState $0004`, `zCurrCtrlState $0006`, `zNewCtrlState $0008`, `zPrevCtrlState $000C`,
`r0225/r0226/r0227/r0228/r0229/r022A` (the repeat delay + interval counters), `ze0 $00E0`, `zWaitCounter $0020`.

**`menu/ctrl.asm:118-172` is the repeat derivation**, and it kills the obvious explanations:

- The two stores are `@a4d4 … sty zRepCtrlState` (`Rep := zCurr`) and `@a4f1 … sty zRepCtrlState`
  (`Rep := zNew`). At the event frames **`zCurr` and `zNew` are both 0**, while `Rep` holds 176–178 — so neither
  store produced the sampled value. `Rep` is holding something latched **earlier in the frame**.
- The `tsb zRepCtrlState_L` path (`@a506`, which ORs a button bit into `Rep`) is gated by `r0225`/`r0226`, and
  those counters are equal on both sides at every sampled frame. The delay/interval counters `r0227`/`r0228` are
  likewise 0/0 on both sides.
- **Code generation cannot be the cause here**: both routines that write `Rep` are already pinned to the
  interpreter — `port/recomp/bankc3.cfg:1406` `force_lle c3a4bd`, `:1408` `force_lle c3a4f6` (checked earlier
  to<notes>, §13.4) — so both models run *the same* interpreted code over *the same* RAM.

What is left is the value that got latched. `177 = 0xB1` vs `176 = 0xB0` is **one bit**, and the sign flips
between events (`+1, −1, +2, −1, +2`), so each model occasionally latches a direction bit the other does not —
with `Curr`/`New`/`Raw` all showing 0 by the time we sample. That is the signature of a **sub-frame pad-latch
difference**: the game strobes the controller and shifts 16 bits in over a short window, and if the two models
execute that strobe at a slightly different point in the frame's cycle budget, a bit can land differently. It
leaves no trace in `Raw`/`Curr`/`New` because those are re-derived later in the same frame — which is exactly why
`$000A`, the byte that *retains* the latched value, is the only place it shows.

The structure of the window supports "mid-update sampling" too: `Rep` is non-zero only on **alternate** frames
(with `zPrevCtrlState` 27 vs 32, `ze0` 160/240 vs 0 and `$0023` 2 vs 3), i.e. the frame boundary falls inside the
input handler on every other frame.

**The discriminator is cheap and already planned (§15.4)**: if the 5-events-per-252-frames signature changes with
`paced_mmio` — `"all"` (committed) vs `"writes"` (`build/bisect/w0b`, md5 `231674b4…`) vs `"off"` — then it is
the MMIO-read pacing, which is the mechanism `docs/research/42` §10 shows changes the *number of interpreter
hand-backs* (331,777 → 479,134). If the signature is identical across all three, pacing is excluded for this
family and the search moves to the pad-emulation itself (`runner/src/snes.c:1001`, `joypad.c:187`). Either answer
is a first: to<notes> every hypothesis about this family has been unfalsifiable because there was no scored signal
to falsify it with.

### 15.6 Retracted label: `$7E:000A` is *not* confidently `zRepCtrlState` — three maps, two answers

I called `$000A` `zRepCtrlState` in §15.2 on the authority of `menu/menu_ram.inc`. That was a single source, and
checking it broke the naming:

| source | `$04` | `$06` | `$08` | `$0A` | `$0C` | `$0E` |
|---|---|---|---|---|---|---|
| `menu/menu_ram.inc:4` (`ram_org $00`) | `zRawCtrlState` | `zCurrCtrlState` | `zNewCtrlState` | **`zRepCtrlState`** | `zPrevCtrlState` | `zSpritePtr` `; $0e` |
| `btlgfx/btlgfx_ram.inc:72` (`ram_org $00`) | **repeat** "current controller state with repeating buttons (all other input)" | "current state (L/R scrolling)" | "newly pressed (B cancel)" | **"unmapped controller state (blitz input, L+R running)"** | "previous (never used)" | **"frame counter (stops when game paused)"** |
| `notes/battle-ram.txt:5-10` | "Buttons in Repeat Mode" | "pressed this frame, mapped" | "pressed, not last frame" | **"unmodified pressed this frame"** | "pressed last frame" | "Frame counter" |

The battle-GFX map and the prose notes agree with each other and put the repeat state at `$04`; the *menu* map
puts it at `$0A`, and their `$0E` entries (`zSpritePtr` vs frame counter) are mutually exclusive. There is also a
**third** controller implementation for the mode we are in: `field/reset.asm:790` `UpdateCtrl` calls
`UpdateCtrlField_ext`, distinct from `btlgfx/ctrl.asm:5`.

What the measurements say about the *behaviour*, independent of naming: `$04`, `$06`, `$08` read **0** on these
frames while `$0C` reads `0x0520`/`0x051B` and `$0E` a constant `0x0280` — which fits *none* of the three maps'
controller-word semantics (a "previous frame" word cannot be non-zero while "this frame" is zero on a game where
nothing is pressed). So in the mode these frames were captured, this direct-page block is not holding what any of
the three maps describe. **The behavioural finding is unaffected** — `$000A` is a real, gate-visible, 40-frame
periodic one-bit divergence in the direct-page controller block — but the label is not, and I am not going to keep
a name I found contradicted by two of three sources.

One genuine mechanism did fall out of the btlgfx map, and it explains the alternate-frame structure precisely:
`btlgfx/ctrl.asm:13-20`'s `UpdateCtrl` **swaps `$04` and `$0A` every frame** (`ldx z04 / phx / ldx z0a / stx z04 /
plx / stx z0a`, with the disassembly's own comment "swap buttons pressed and buttons in repeat mode"). A byte that
is non-zero on alternate frames is exactly what a per-frame swap between a live slot and a slot the current mode
keeps at zero produces. That also means **`$000A` and `$0004` are the same logical quantity seen on opposite
phases**, so a stride-2 sample of one is a stride-2 sample of the other — and any experiment must state both its
stride *and* its frame parity, which is a refinement of §15.3's rule.

### 15.7 The swap mechanism is refuted too — and so is the "pad latch" framing of §15.5

Testing §15.6's swap claim against the same 252 frames kills it outright:

| quantity | observation over 252 consecutive frames |
|---|---|
| `$7E:0004` | **zero on 252/252 frames** |
| `$7E:0006` | zero on 252/252 frames |
| `$7E:000C` | non-zero on 252/252 frames (`0x0520`/`0x051B`) |
| `$7E:000E` | non-zero on 252/252 frames, constant `0x0280` |
| `$7E:000A` | zero on **exactly 126** frames; otherwise `168×94, 176×18, 172×3, 177×3, 178×2` |

A per-frame `$04 ⇄ $0A` swap would force `$0A` to be 0 on *every* frame, because `$04` never holds anything else.
`$0A` is instead non-zero on exactly half the frames — strict parity, 126 = 252/2. So the btlgfx `UpdateCtrl` swap
does **not** run in this mode (which is consistent with `field/reset.asm:790` dispatching to
`UpdateCtrlField_ext` instead), and my "explains the alternate-frame structure precisely" sentence in §15.6 is
wrong. Left as written so the reasoning chain is visible, refuted here.

**What that takes down with it.** §15.5's closing hypothesis — a sub-frame **pad-latch** difference — was inference
from the address being a controller byte. Since no map's semantics for this block match the observed values (a
"buttons pressed last frame" word cannot be non-zero while "this frame" is zero on a game with nothing pressed),
that framing is withdrawn too. What §15.5 still establishes on measurement alone, naming-independent: the two
models agree on 131,071 of 131,072 bytes at those frames except the chronic `$F230`, the divergence is a one-bit
difference confined to bits 0–1, its sign alternates, and its clock is 40 frames.

**What `$0A` actually looks like**, from the same dumps: as a 16-bit little-endian word it runs `0x04B1`–`0x0500`
with `$0C` at `0x051B`–`0x0520` and `$0E` fixed at `0x0280` — two adjacent word slots in a narrow band, i.e.
pointers or counters, not button masks. Together with doc 46's finding that `$00E0/$00E1/$00E8/$00EF` are per-mode
aliased direct-page scratch, the working description is: **`$000A` sits in heavily reused direct-page scratch whose
role in this mode is unidentified.**

**So the next step changes shape.** Identifying it cannot come from the RAM maps — they disagree and none fits —
so it must come from the writer. Static search is exhausted for literal forms (§15.1 method, and the
`z0a`-name sweep returns only btlgfx/menu users that do not run in field mode), and the host has no
`break`/`watch`/`trace` verb (checked: `grep -nE '"(break|watch|bp|trap|trace)"' desktop/host_main.c` → nothing),
so the direct route is a **write trap in the fork** on `WRAM[0x000A]` printing the guest PC — a small,
well-scoped fork change of exactly the kind the project has authorised authoring and merging. Cheaper
interim alternative: a stride-1 differential over a *longer* window to see whether the 40-frame clock's phase
tracks a known periodic (the `#$20`-ish delay constants at `menu/ctrl.asm:151-152`, or NMI cadence), which needs
no new code.

## 16. A live item-menu scroll where the two builds **agree** — the mechanism is necessary, not sufficient

While chasing the frame-673,600 window, another worker surfaced a comparison already on disk that I had never
analysed: `build/tas/aot60/` vs `build/tas/lle60/` — 60 matched checkpoints of **one AOT build against one
all-LLE build, same ROM, same movie** (the first 216,000 frames of the erokky TAS), swept to frame 215,857. I
re-ran the comparison myself over all 60 WRAM pairs rather than trusting the sweep:

| checkpoint | witnesses | band `0x9849–0x98B8` | whole-image diffs |
|---|---|---|---|
| **t56 = frame 201,812** | `zWaitCounter=3`, **`zTextScrollRate=+4`**, `z46=0xE3` (bit 5 set), **`$98B5=0x1E`**, **30/30 records loaded** | **identical, 0 bytes** | **1 byte: `$7E:0630`** |
| t01, t04, t32, t52 | `z46` bit 5 set but `zTextScrollRate=0`, `$98B5=0`, 0/30 records | identical | 2 bytes: `$7E:0630`, `$7E:15FB` |
| t33, t51 | same, not live | identical | 2 and 1 bytes: `$7E:0630` (±`$0632`) |
| the other ~52 | not live | identical | 0–7 bytes, never in the band |

**This is a labelled null with the mechanism provably running.** The item-menu text scroll is live at frame
201,812 — the updater is engaged, the table is fully loaded (30 of 30 records, terminator `0x1E`), the scroll
rate is non-zero — and the AOT and all-LLE models produce **byte-identical HDMA tables**, with the entire
128 KiB difference being the one masked beam-latch byte at `$7E:0630`.

Three consequences, and the first one is a narrowing we did not have an hour ago:

1. **A live scroll is necessary but not sufficient.** "AOT accumulates `+0x80` into `$7E:9849`" was established
   at checkpoint 3368 (guest frame ≈673,600). Here is the same mechanism, the same two-build comparison, and no
   divergence at all. So the failure needs something *besides* scrolling — a longer scroll, a specific item or
   list length, a table that crosses a record-count boundary, or state specific to that scene. The frame-672,000
   snapshot is now the **only** route to a reproducing window; no early-menu shortcut will do it, which retires
   that whole branch of the plan.
2. **The masked family is old and build-independent.** `$7E:0630` (and `$7E:15FB`) diverge in these
   2026-12-02 builds exactly as they do in to<notes>'s, in a pair that has nothing to do with to<notes>'s binaries.
   That is further evidence for the §13.4 conclusion that the beam-latch/DP-scratch family is a separate,
   chronic line of work — and note it shows up even at checkpoints where *nothing else* differs.
3. **Provenance caveat, stated rather than buried:** these dumps are dated 2026-12-02 14:02/14:07 and identify
   the executable as `Final Fantasy III 0.1.0`, built from `port/build` and `build/port-lle/build` — **not**
   to<notes>'s `port/build-cosim` pair (`ebb9322d…` / `268af073…`). The null is therefore about "an AOT build vs an
   all-LLE build of this port in 2026-12-02", which is the right shape of claim but not the same two binaries.
   The frame-672,000 pair run will use to<notes>'s pinned pair, so the comparison gets upgraded, not assumed.

The other thing this sweep buys is a cheap anchor: the shared movie's **first** item-menu session is guest frame
≈188,500–217,000 (the movie's port-1 X at host 188,528). A snapshot at 187,500 makes that session replayable in
seconds, so once the 673k window shows *what* differs, the 187k window is where a fix can be tested cheaply —
same mechanism, known-clean baseline.

## 17. Re-deriving cp 3368 from the surviving dumps: it is **one bit**, replicated — not thirty divergences

`cosim_maskchk_A.bin` / `cosim_maskchk_B.bin` (repo root, 131,072 B each, 2026-12-05 21:21) are the original
checkpoint-3368 pair, and I re-ran the comparison myself field by field instead of inheriting the summary.

Census: **65 bytes differ** — 2 inside `$15D0–$15FC`, **0** in `$0630–$0632`, **0** in `$F230–$F232`, and **57 in
`$7E:98xx`**. Over the 37 `{u8 scanline; s16 vscroll}` records at `$7E:9849`:

| records | vscroll low byte | vscroll high byte | scanline count |
|---|---|---|---|
| **0–5** | **identical** (`128, 0, 4, 8, 128, 0`) | identical `0x00` | identical |
| **6–35** | differ in **bit 7 only**: A `0x5C` B `0xDC`; `0x60`/`0xE0`; `0x64`/`0xE4` … `0x7C`/`0xFC`; then `0x80`/`0x00` | A always `0x00`; **B `0xFF` wherever its own low byte has bit 7 set** | identical in all 37 |
| 36 | identical (`0`) | identical | identical |

Both sides advance **+4 per group of three records**, identically; B is A offset by exactly `0x80 (mod 0x100)` at
every one of those records. Three readings follow, and the first two retire things we had written down:

1. **This is one difference, not thirty.** The head (0–5) was written before the flip, the tail (6–35) after it, by
   an accumulator loop that rewrites every record from the same running value. A stable `0x80` offset replicated into
   every record the loop touched is exactly what "the divergence grew to 30 of 30 fields" was measuring. The earlier
   framing invited a per-field search for a per-field cause; the cause is upstream of all thirty.
2. **Bit 7 is legitimately usable — this is not a masking artifact.** Record 0 holds `0x80` on **both** sides, so the
   field is not clamped and bit 7 is not a flag we are stripping.
3. **The sign-extension asymmetry is the sharpest clue.** The reference's high byte is precisely the two's-complement
   extension of its own low byte (`0xFF` iff bit 7 set); ours is always `0x00`. So one model is treating the
   accumulated value as a **signed byte promoted to a word** and the other is not — a byte→word sign extension, or an
   `N`-flag-driven branch, at a quantity crossing `0x7F/0x80`. The writer is `UpdateTextScroll` (`$C3:8105` → emitted
   `bank_43_8105_M1X0`, `docs/research/41` §7), and §16 has already excluded it being compiled-wrong *at frame
   201,812*, where the same table is live and byte-identical.

**Where it can be, and how to get it.** Combining §16 and §17: the flip is absent at 201,812 (band identical, mechanism
live) and present by 673,600, so the onset lies in `(201,812 , 673,600]`. The window at 672,000 cannot explain it — a
replicated offset reproducing at entry says nothing about mechanism. The decisive experiment is therefore **one long
pair run from boot with the co-sim's own first-mismatch report**: `$98xx` is unmasked, so the coordinator names the
onset frame directly. At stride ~50 to ≈675,000 frames that is ~13,500 checkpoints, no per-checkpoint dumps (128 KiB
dumps at stride 5 over that span), and at the measured turbo-pair rate of ~166 f/s it costs **~65–70
minutes**. Then a few hundred frames around the reported onset at stride 1 with full dumps, analysed as
`(low & 0x80, high, high == sign_extend(low))` rather than as s16 deltas — because the `+128` framing hides the only
structural fact that matters here, which is a single bit and a sign-extension policy.

Method note, deliberately kept: every quantity above is 37 rows of field values, not a hex dump, and the whole
analysis is reproducible with a nine-line script over the two files that are already on disk. The insight came from
re-deriving a conclusion **I had accepted second-hand** — the "+0x80 on 30/30 fields" summary was true but shaped the
search wrongly for two days.

## 18. The cycles-per-frame divisor I have been using all <notes> is wrong: **357,364, not 357,954**

A pair run aborted on its own anchor guard — `FATAL: entry ruler 240154819218 = frame 670909.7 is not the 672000
anchor` — while both sides reported the **identical** entry ruler. The guard was doing its job; the constant inside it
was not. Measuring directly from 252 *consecutive* stride-1 dumps (`dumps_phase38k`, 251 ruler deltas):

> **357,364 master cycles per guest frame** — mean 357,368, median 357,364, min 357,300, max 357,430, **σ 17.5**.

Cross-validated against an independent clock: the snapshot whose ruler is `240,154,819,218` was written when the host
logged `script f=672002`. Divided by the measured constant that is **672,017.4** — agreement with the host's own frame
counter to **15 frames in 672,000 (0.002 %)**. Divided by 357,954 it is **670,909.7**, off by **1,108 frames**, and
that discrepancy is what killed the run.

So the host does not tick at the NTSC dot clock, and every frame number I converted with `round(ruler / 357,954)`
to<notes> is **0.165 % low**:

| published | actual at 357,364 | offset |
|---|---:|---:|
| 37,618 / 37,738 (the `$000A` events) | 37,680 / 37,800 | +62 |
| 201,812 (the live-scroll checkpoint) | 202,145 | +333 |
| 215,857 (the sweep's last checkpoint) | 216,213 | +356 |

**What survives, and why.** None of to<notes>'s conclusions depend on the divisor, because all of them are stated in
*indices*: §15.2/§15.3's clock is "every 40 consecutive stride-1 dumps" and "every 4 checkpoints at stride 50" —
both pure counts. §16's null is "at the t56 checkpoint", and §17 is entirely stride-indexed (cp 3368 × stride 200).
The only thing the error changes is the label on the onset bracket, and it makes it slightly **wider**: the live
clean checkpoint is ≈202,145 rather than 201,812, so the flip in §17 lies in **(≈202,145 , 673,600]**.

**The rules this puts on the project**, because this cost a worker a run:
1. **Quote the ruler first, frames second, with the divisor stated**: `ruler=240154819218 (frame 672,017 @ 357,364 c/f)`.
   A bare frame number is not reproducible across tools.
2. Any driver that asserts an anchor frame must use `CPF=357364` (the worker's `menu2_pair.sh` already parameterises it)
   and must assert **A == B at entry**, which is the part that actually protects a result — that check is what proved
   the snapshot was fine and the assertion was not.
3. `tools/` is clean: it never divides by a frame constant (`grep -nE '357[0-9]{3}|cpf' tools/` → nothing), so
   co-sim gate output is ruler-only and no published *verdict* was ever computed with the bad divisor. The error
   lived only in my prose conversions.

## 19. Why nothing reproduced "the real bug": the failing run had **no input movie**, and every window to<notes> replayed a different run

The stride-1 pair from the proved snapshot finished: **2,700 consecutive frames (672,009 → 674,710), both sides
resumed from the same `save@672000.sav`, full 128 KiB dump at every checkpoint.** Verified from the dumps, not the
verdict line:

- the scroll mechanism was **live inside the pair**: 240 checkpoints, **frames 673,184–673,631**, with
  `zTextScrollRate=+4`, `z46=0xF2` bit 5 set, `$98B5=0x1E`;
- **band `0x9849–0x98B8`: 0 differing bytes at all 2,700 checkpoints; bit-7 flips: 0**;
- at frame 673,184 the **whole 128 KiB is identical**, including `$0630`, `$15xx` and `$F230` — the "chronic" family
  that differed at 86 % of checkpoints earlier to<notes> is absent entirely.

That looked like a null on the real bug, so I checked whether the pair was even in the original's state. **It is
not, and not by a time offset:** to<notes>'s A at frame 673,600 differs from `cosim_maskchk_A.bin` by **16,187 bytes
(12.4 % of WRAM) spread over whole 256-byte pages**, and the *minimum* distance across all 2,700 checkpoints is
**15,040 bytes** — the two trajectories never approach each other.

Three things were then verified rather than assumed:

1. **`--load-state` is faithful.** The *unresumed* stage3 run — the one that produced the snapshot — sits at
   **16,193 / 16,193 / 16,190** bytes from `maskchk_A` at frames 673,402/673,403/673,405, and the *resumed* pair
   sits at **16,187 / 16,194** at the same frames. Resume reproduces the trajectory to within a handful of bytes of
   WRAM. Whatever is wrong, it is not the snapshot path we merged in `MR-26`.
2. **The movie reader is frame-indexed, so it survives resume.** `port/src/game_rtl.c:95-105` (`ff3_input_apply`)
   computes `frame = snes_frame_counter + 1` and advances the cursor while
   `s_inp[i].start + s_inp[i].dur <= frame` — a fresh process resuming at frame 672,000 fast-forwards to the event
   covering 672,001. No stream position is lost, because there is no stream position.
3. **The B side is not a variable.** `build/port-lle/build-cosim/…` (the original's B) and `build/snapprobe/b/…`
   (to<notes>'s) have the **same md5 `268af073…`**; to<notes>'s A (`build/snapprobe/a`, `ebb9322d…`) matches the
   original log's `cosim: A=2026-12-05 18:03:28` file exactly.

**The cause of the mismatch is in the original log.** `build/playthrough/cosim-full.log` shows its only script was
`build/playthrough/turbo.port.txt` (`script: loaded 1 entries`, `script f=0 turbo on`) and there is **no
`ff3-input:` line anywhere** — the host prints that unconditionally when a movie loads, so **the failing
playthrough ran with no input movie at all**. Same binary, same SRAM treatment, radically different run: an
*idle* boot, where FF6's auto-playing, text-heavy opening drives the text-window HDMA table by itself.

Two of my own framings die here:

- §13.4's "the movie we replay never scrolls an item list inside the first 60k frames" was true but beside the
  point — **the movie is not in the failing run at all.** Six hours of "reproduce the failure with the movie" was
  chasing a different program execution.
- The original divergence frame moves: consecutive checkpoint rulers in that log differ by **71,473,608 cycles =
  200 × 357,368**, independently confirming §18's measured cycles/frame from the 2026-12-05 run itself; cp 3368 is
  ruler `240,723,032,734` = **frame 673,700**, not 673,600.

**The experiment now running** (`build/bisect/logs/repro.out`, driver `build/bisect/repro_bracket.sh` — a copy of
`phase_bracket.sh` with `wait 720000`): AOT vs all-LLE, **`turbo on` and nothing else**, SRAM zeroed from
`build/replay/sram_zero.bin` on both sides, **stride 50, 13,800 checkpoints (~690,000 frames, ~75 min)**, dumps
gated to frames **668,000–676,000** (160 checkpoints × 2 sides ≈ 41 MB). The driver compares raw images and does
not abort on split, so the chronic family will produce `SPLIT` lines from early on — **the criterion is the band**,
scored per record as `(low & 0x80)`, `high`, `high == sign_extend(low)`, with the pre-673,700 checkpoints as the
baseline. If bit 7 flips there, we have the onset frame in an idle boot that any future window can re-enter from a
snapshot; if it does not, then the cp-3368 pair was produced by a configuration still other than what its own log
records, and that is the next thing to chase.

## 20. The idle replication: a **vacuous** clean band, and the cp-3368 artifact's configuration does not explain the artifact

The turbo-only replication of the original configuration ran to ~690,000 frames (AOT `ebb9322d…` vs all-LLE
`268af073…`, SRAM zeroed both sides, entry ruler identical). Result across the 161 dumped checkpoints
(668,000–677,000):

- band `0x9849–0x98B8`: **0 differing bytes** — and **this is meaningless**, because
  **`table_records_loaded = 0/37` and `$98B5 = 0x00` at every single checkpoint**. The table is never populated in
  an idle boot. A clean band over an empty table is exactly the vacuous-null failure mode I have now hit three
  times to<notes>.
- the pair does differ, from the first dumped checkpoint onward: 40 bytes at 668,004, rising to ~610 by 675,000 —
  the chronic family, not the band.
- my earlier "live" criterion ( `zTextScrollRate ≠ 0` ∧ `z46` bit 5) fired at **112/161** checkpoints *with the
  table empty*, so it is too weak on its own. **Liveness for this region must require the table markers too**
  (`$98B5 = 0x1E` and non-zero records), not just the rate/gate bytes.

**Where the maskchk dumps come from.** `cosim_maskchk_A.bin`/`_B.bin` are written by the coordinator itself —
`external/snesrecomp/tools/snes_cosim.py:201-207`, the mask-check that runs when a split is detected — and
`build/playthrough/cosim-full.log` is the run that produced them: its closing line is *"halted at cp 3568 after
9043.8 s (first divergence at cp 3368, no reconvergence within grace 200)"* and its mtime matches the dumps
(21:21). In that log **both hosts loaded only `turbo.port.txt` and there is no `ff3-input:` line at all**, so the
recorded configuration is an idle boot.

**But the artifact contradicts that**: the dumps contain a fully loaded item page (37 records, `$98B5=0x1E`), which
our idle reconstruction never produces in 690,000 frames. So the configuration the log records does not explain
the dumps it produced. Candidates I could test, all ruled out:

| candidate | verdict |
|---|---|
| different key bindings → phantom input | **no** — `keybinds.ini` md5 `3c402ffa…` is identical in `port/build-cosim`, `build/port-lle/build-cosim` and `build/snapprobe/a` |
| a real saved game in SRAM | **no** — 8,192 B with **1** non-zero byte in both original trees |
| different binaries | **no** — A `ebb9322d…` is the very file the log timestamps 18:03:28; B is md5-identical between `port-lle` and `snapprobe` |
| phase skew (A and B dumped at different moments) | **no** — only 65 bytes differ between them; 100 frames apart would differ by thousands |
| my own reconstruction drifting | **no** — resume is faithful (§19) and the movie reader is frame-indexed (§19) |

**What this costs us.** The sentence *"cause named: `UpdateTextScroll` / item-menu text-scroll HDMA table
`$7E:9849`, AOT `0x80` higher, 30/30 fields"* rests on **one pair of dumps we cannot currently regenerate**, while
every configuration we *can* regenerate says the opposite: AOT and all-LLE are byte-identical with the mechanism
live (aot60 t56 ≈ frame 202,145; the resumed pair at 673,184–673,631, whole 128 KiB equal). That does not make the
artifact wrong — it makes it **unreproducible**, and until it is reproducible it cannot be used as the Phase-3
blocker it is currently recorded as.

**One more integrity finding from the same directory.** `build/playthrough/pt1/stderr.log` and `pt2/stderr.log` both
begin `ff3-input: cannot open build/playthrough/erokky_full.input.txt` — a **relative** path, which the host cannot
resolve after it anchors its config dir, so those two "playthrough" runs **replayed no input at all** and compared
idle boots. Only **pt3** (absolute path, `ff3-input: 8975 events from erokky_full.input.txt`, exit at `f=885173`,
`1.0781% interpreted`) is a valid playthrough. Any number quoted from pt1/pt2 is void.

**Now running** (`build/bisect/logs/repro200.out`, launcher pid 1958840, watcher armed): the same replication at
**stride 200** — the one visible parameter I had changed, and itself a suspect, since step boundaries interact
with the deadline/hand-back path. cp-1 delta **71,473,588** against the original's **71,473,608** confirms the
stride matches; dumps span 666,000–678,000 and the watcher now reports band status *together with*
`table_records_loaded` and `$98B5`, so a clean band can never again be read as a null without the table being
loaded. If this run loads the table and flips bit 7, we have a reproducible failure at a known ruler. If it does
not, the cp-3368 artifact is retired from the gate and Phase 3's "one known blocker" must be re-derived
from a configuration we can rebuild on demand.

## 21. Stride ruled out; the cp-3368 artifact is retired from gate status

The replication was re-run at the original's **stride 200** (`build/bisect/logs/repro200.out`, launcher verified
with cp-1 delta `71,473,588` against the original's `71,473,608`, entry ruler identical on both sides). Same
outcome at all 161 dumped checkpoints across 666,000–678,000:

> **`table_records_loaded = 0/37` and `$98B5 = 0x00` everywhere. No band split. The item page never opens.**

So step-boundary granularity was **not** the missing variable. Between §20 and §21 the following have all been
tested and eliminated as explanations of the maskchk pair: binaries (md5), SRAM contents, key bindings, phase
skew, stride, snapshot resume, and the movie reader's position. The idle-boot configuration that the run's own log
records cannot produce the dumps that the run's own harness wrote.

**The evidence hierarchy, stated plainly.** Configurations we *can* rebuild on demand say our compiled build and
the reference agree where it matters:

| configuration | item page open? | scrolling live? | band `0x9849–0x98B8` | whole 128 KiB |
|---|---|---|---|---|
| from-boot movie pair, 60 min, 60 checkpoints (`aot60`/`lle60`) | yes (t56) | yes at t56 (`rate=+4`, bit 5, `$98B5=0x1E`, 37/37) | **identical at all 60** | 0–7 bytes differ, never in the band |
| resumed pair from `save@672000.sav`, stride 1, 2,700 frames | yes | yes, 240 checkpoints (673,184–673,631) | **identical at all 2,700** | **identical** at the sampled frame |
| idle boot (turbo only), stride 50 and 200 | **never** | n/a | vacuous (empty table) | 40–620 bytes, chronic family |
| `cosim_maskchk_A/B.bin` (provenance unresolved) | yes (37 records) | — | **57 bytes differ, bit-7 pattern** | 65 bytes differ |

**Decision, recorded here rather than left implicit.** The cp-3368 pair is **withdrawn as gate evidence** and kept
as an artifact with a warning: it is precise, internally consistent, and currently **unreproducible**, and Phase 3's
"one known blocker — `UpdateTextScroll`, AOT `0x80` higher on 30/30 fields" inherits its status from it. Until a
rebuildable configuration reproduces that split, the honest Phase-3 statement is *"no reproduced
blocker divergence in the text-scroll region"*, not *"one known cause"*. Nothing is deleted: docs 39, 39b, 41 and
the two `.bin` files stay, annotated, because the analysis they contain is sound *as analysis of those bytes*.

**What this unblocks.** With the band off the critical path, the real gate problems are the ones this <notes>
established: (1) `docs/decisions/0030` — the mask waives `$15D0–$15E8` on a "dead stack" claim that is mechanically
false and has no writer citation, so a passing co-sim currently over-claims; (2) the chronic family (`$0630`,
`$F230` echoes, `$15xx`, `$000A`) is the only reproducible divergence, and it is **not** yet attributed; (3) the
merged interpreter write-watchpoint (`8f8bf2a8`, vendored tree refreshed, `external.pins` bumped, `port/gen.lock`
re-recorded 14/14) is the instrument that can attribute it by guest PC — which no binary on disk could do until a
rebuild, since every existing binary predates the merge.

**Provenance note that matters for every number in this doc:** all binaries on disk before 2026-12-06 06:40 UTC
were generated and built against fork `028049fa`, not the new pin. `port/gen.lock` reports the *current* vendored
checkout by design; the program itself is pinned by its digests (`manifest_digest 5dede0b5…`, unchanged).

## 22. Three instrument failures found this morning, and the ceiling on the mask's waiver

Every conclusion above rests on tools. Three of them were wrong in ways that could manufacture exactly the failure
mode this <notes> is about — a clean reading that means nothing.

**1. `tools/host-count.sh` was blind to a host running a superseded binary.** Discovered by accident:
`build/memwatch.log` logged a CRIT naming `build/bisect/menu_a/FinalFantasyIiiSNESRecomp` with
`ELAPSED 04:14:02` and `TIME 04:14:37` — **~100% of a core for 4¼ hours**, the process's own parent reparented to `systemd --user`,
no `snes_cosim.py` coordinator alive. The guard I consult before every launch, and the one wired into gates,
reported `hosts=0` the whole time. Cause, measured: once the binary is overwritten after launch,
`/proc/<pid>/exe` reads back as `…FinalFantasyIiiSNESRecomp (deleted)`; the basename test missed and the loop
skipped. **Every variant rebuild creates precisely that condition.** A first fix swapped `readlink -f` for plain
`readlink` on the theory that `-f` failed outright — a probe disproved that (`-f` exits 0 and returns the suffixed
path), so the fix is a suffix strip, plus an `ORPHAN(no coordinator)` flag with the parent-process PID. Proven against a
compiled stand-in with the real name: old script → `hosts=0`; new → `hosts=1` with `exe=…(deleted)` and `--quiet`
returning 1; the process's systemd parent → flagged; a live `bash` parent → not flagged. (Two harness attempts were themselves
invalid and are recorded rather than hidden: `/bin/sleep` here is a multi-call coreutils that dispatches on
`argv[0]` and dies when renamed, and one "live parent" case blocked on its own wrapper, so the child really *was*
reparented.)

*Effect on this document's conclusions:* none of the state verdicts — co-sim compares guest state, which is
deterministic, and a stalled host aborts loudly on the socket rather than reporting a false mismatch. But **every
frames/second figure taken after ~02:37 is an underestimate**, including the paced-pair numbers in §19.

**2. `build/bisect/run_variant.sh:83` tested a file with `-d`.** `[ ! -d "$A/build-cosim/CMakeCache.txt" ]` is
always true, so the cached-relink branch was dead code and **every variant paid a full 403-TU rebuild**. Correctness
unaffected (both branches install the same committed program), cost entirely avoidable. Fixed to `-f`; verified
against three real caches (old → fresh, new → cached).

**3. A gate number that was quietly wrong in my own brief, caught by the worker that refused to copy it.** The
mask-status table I wrote cites `$15DF` as live state via `field/menu_ram.inc:60`. There is no such file — it is
`menu/menu_ram.inc`, and line 60 is `z45` — and **no reference to `$15DF` exists anywhere in
`external/ff6/src`**. `$15DF` therefore belongs to the unresolved *no-writer* span, not the live-state list;
ADR 0030 is corrected. The worker also corrected the coordinator line numbers I supplied (the vendored
`tools/snes_cosim.py` is 500 lines with `parse_ram_mask` at `:177`, not the `:500-510`/`:1218-1246` I quoted, which
describe a larger tree), and I verified both corrections myself.

**The waiver now has a number on it.** `tools/cosim.sh:33` masks three ranges whose sizes are fixed and known:
`$15D0–$15FC` = 45 bytes, `$0630–$0632` = 3, `$F230–$F232` = 3 — **a ceiling of 51 byte-differences per
checkpoint**, which over a 4,426-checkpoint playthrough is up to ~226k absorbed byte-events while a gate prints
"0 unmasked divergences". That is the unbounded-waiver problem of §"the mask is not a mask" (doc 39) made
concrete. Fork **an upstream merge request** (`ffvi/mask-absorbed-ledger`, spec `docs/research/47`) closes the "unbounded" half by
printing, per range, `compared`/`absorbed`/earliest-absorbing-checkpoint plus a TOTAL, **at run end and at every
halt, including a fully green run** — pure observability, silent when `--ram-mask` is unset. Reviewed by me and
mutation-tested four ways, because a counter nobody has seen fail is worth nothing: dropping the range filter
fails 3 tests, last-wins `first_cp` fails earliest-not-last, a flat counter fails per-range independence
(`[2,2] == [2,0]`), and ignoring resume fails the frame test by printing the lie `first-frame=600`.

## 23. The waiver, measured: 82.5% of one corpus's comparisons printed "clean" while RAM differed

§22 gave the *ceiling* on what `tools/cosim.sh:33` can absorb (51 bytes × checkpoints). The actual figure is now
measured, offline, from dump pairs already on disk — `build/bisect/mask_absorbed_count.py`, which diffs each A/B
128 KiB pair and sorts every differing byte inside or outside the committed mask. No guest, no compile: pure
arithmetic over bytes we already captured.

| corpus | pairs | pairs with **any** diff | pairs where **every** diff is masked | absorbed byte-events | `$0630–0632` | `$15D0–$15FC` | `$F230–$F232` |
|---|---|---|---|---|---|---|---|
| `dumps_phase38k` (stride 1, field scroll) | 252 | 252 (100%) | **208 — 82.5%** | 311 | 0 | 59 | 252 |
| `dumps_ref17k_s50` (all-LLE ref, stride 50) | 340 | 219 | **210 — 61.8%** | 325 | 171 | 100 | 54 |
| `menu2_pdumps_onset` (resumed pair, stride 1) | 2,700 | **0** | 0 | 0 | 0 | 0 | 0 |

**What this settles.**

1. **ADR 0030's complaint is now numeric, not rhetorical.** In `phase38k` *every* checkpoint differed and 82.5% of
   those comparisons would report `0 unmasked divergences`. That is the "declared-but-unbounded waiver" of doc 39
   with a bound on it — and the bound says the waiver, not the emulator, is doing most of the work in that window.
2. **The masked bytes are live guest state, again and independently.** `$F230–$F232` differs at **252 of 252**
   consecutive frames in `phase38k` while `$0630–$0632` is silent there, and the pattern **inverts** in
   `ref17k_s50` (`$0630` 171, `$F230` 54). Bytes that were "dead residue below the stack" do not change at
   100% of frames in one window and switch which of them moves in another.
3. **The third row is the control that makes the first two credible.** The resumed pair's 2,700 comparisons are
   genuinely zero-difference across the whole 128 KiB, so the counter is not simply reporting noise: when the two
   sides agree, it says so, and when they don't, the mask is what says "pass".
4. **This is the oracle for an upstream merge request.** The ledger must reproduce these totals on the same corpora —
   `absorbed=311` for `phase38k`, `absorbed=325` for `ref17k_s50`, and `0` with the ranges still printed for the
   resumed pair — and `compared` must be 45 / 3 / 3 per range. A ledger that disagrees with the offline script is
   wrong in one of the two, and either way the disagreement is the finding.

One caveat stated plainly: these pairs were captured by different drivers at different strides, so the percentages
are per-corpus, not a global "the gate lies 82% of the time" claim. What generalises is the mechanism and the fact
that the absorbed counts are **non-zero and large** in every window that has live menu or field state.

## 24. The watchpoint's first real run: the matcher works, the attribution does not

an upstream merge request's write watch finally produced a log from a real run — 7,835 frames simulated, the movie genuinely driving
it (`ff3-input: 8975 events from …/erokky_full.input.txt`), 7,072 records, binary
`build/port-watch/build/FinalFantasyIiiSNESRecomp` md5 `8103820cefd6ace017cf5972c219461b` 27,770,408 B,
`nm | grep -c interp_watch` = 15. The activation line is present, so this is not a vacuous null. **Its attribution
fields are nonetheless unusable, and this is recorded before anyone builds a writer table on them.**

Aggregated with the independent parser `build/bisect/watch_analyze.py --all` (exit 0, `unparsed=0`):

- `7072 = 884 × 8`: **every** armed offset has exactly 884 hits. Real guest stores to eight addresses in four
  unrelated regions do not arrive in equal numbers.
- The hits form **one fixed 8-cycle** — order `15DF,15DE,15DD,15DC,0631,0630,000A,F230`, repeated 884 times, the
  only ordering present in the file — the signature of a *single* code path touching all eight watched bytes in one
  descending pass, not eight independent writers.
- `pc=000005` on 7,065 lines and `pc=000007` on 7. Neither is a plausible 24-bit guest PC.
- `f=0` on every line, and the cause is static: **`g_interp_watch_frame` is never assigned anywhere in the fork** —
  `grep` finds only its definition at `interp_watch.c:59`. Only `g_interp_watch_pc24` and `g_interp_watch_db` have
  assignments (`interp816.c:371-372`). The frame field is dead code as merged.
- The matcher is *not* at fault: `interp_watch_record` matches one slot and returns, and `_pcb` at
  `interp816.c:367` is the correct-looking `(cpu->k<<16)|(cpu->pc-1)`. The defect is that the matched store is not
  attributed to the CPU that performed it, or the publish line is skipped for the opcode class that performs it.

**The acceptance anchor that makes the repair self-validating.** `$0630–$0632` is written by the beam-latch code
the authority places at `reset.asm:153-170`, whose `pc24` values are **`$C0014C`–`$C00176`** (bank `$C0`;
`authority/ff3_us_v1.1.authority.json`, `instructions[].source` = `basename:line`). A corrected instrument watching
`$0630` must print PCs inside that window. If it does not, it is still broken and **no** writer table — and no mask
split justified by one — may be published. This is the ground-truth test the watch should have shipped with.

*Effect:* the mask split of doc 45 §4.3 waits. A table whose PC column reads `000005` says nothing about which code
writes those bytes. The session's instrument-failure count is now four, and — as with the other three — the fix is
only worth its claim once something has been seen to fail.

### 24.1 A third defect, and this one changes the machine

The PC and frame fields are *misleading*. The pre-store read is *harmful*, which is a different class of bug and the
reason nothing measured with this instrument armed can be trusted yet.

`interp816_write` (`interp816.c:101-104`) reads the old value whenever **any** watch is armed — for **every** store
the interpreter executes, armed address or not — because it needs the pre-store byte to print `old->new`. Through
`cpu->read` that read reaches the host's memory map, and this core's read handlers are not all side-effect-free:

- `$2180` (WMDATA): `snes_readBBus` does `ret = snes->ram[snes->ramAdr++]; snes->ramAdr &= 0x1ffff;`
  (`snes.c:498-501`) — a **read advances the WRAM data-port address**. The matching write (`snes.c:508-530`, case
  `0x80`) advances it again. So one `STA $2180` becomes *read then write* = **two** increments: the byte lands one
  address later and the transfer alternates addresses thereafter.
- `$2140-$217F` (APU ports): the read takes `RtlApuLock()`, calls `rtl_sync_apu_for_access_locked()` to synchronise
  the SPC to the guest timestamp, and logs through `rtl_port_log_cpu`/`audio_trace_on_cpu_port_read`
  (`snes.c:480-492`).
- `$2100-$213F` (PPU): the read goes to `ppu_read`, which latches on `$2137`/`$213C`/`$213D`.

FF6 uses `$2180` for essentially every WRAM-port transfer — the boot decompressor (`field/reset.asm:670`), map
setup (`field/map.asm:1710`), object buffers (`field/obj.asm:744`), text gfx (`field/text.asm:64`) and battle
decompression (`btlgfx/decomp.asm:42`) — so an armed run corrupts the guest from very early on. That is a
sufficient explanation of a run that dies and then loops, and it makes the 884×8 pattern an artefact of wherever
that loop writes, not a writer's fingerprint.

**Settled, and it is the watch.** The armed-vs-unarmed control (`build/bisect/watch_verify.sh`; the **same binary**,
`--exit-at-frame 4000`, `SNES_COSIM_OFF=1`, free-run, only `SNESRECOMP_WATCH` differing) gives:

| run | frames | crash markers | fps |
|---|---|---|---|
| unarmed | 4,000 | **0** | 59.9 |
| armed | 4,000 | **9** | 36.2 |

Armed shows `[brk] architectural BRK at $7E:5000` followed by a `$00:0007` loop with SP walking `$15FA→$15DE`, and
3,584 watch records = **448 × 8** — the same 8-cycle fingerprint as the 7,835-frame run (884 cycles there, 448 at
4,000 frames: the same rate). The unarmed run replays the movie (`ff3-input: 8975 events`) and reaches 4,000 frames
clean, so the build and the movie are sound and the watch is the cause.

The fix has to test armed-ness *before* reading, and treat only WRAM-class addresses as watchable: matching on
`adr24 & 0x1FFFF` alone would also match a bank-`$00` store at `$F230` (ROM space) against the armed WRAM offset
`$F230`. Note this is invisible to the harness that passes 48/48 — its synthetic memory read has no side effects,
which is exactly the blind spot of a test that cannot fail this way.

### 24.2 The driver that appeared to produce all of this never ran

Every run discussed above was launched by a script that passes `--cosim --cosim-port N`. **Neither flag exists.**
Invoking the binary with them prints `unknown option: --cosim` and the usage text, then exits — verified twice
(both attempts ended in `SOCKET NEVER LISTENED` with the usage dump in the host log). `run2.sh` and `run3.sh` both
pass those flags, so neither can ever have driven a host.

The mode is not a flag at all. `common_rtl.c:960-968` calls `cosim_init()` unconditionally in a `SNES_COSIM` build
unless `SNES_COSIM_OFF` is set; `cosim.c:111-140` takes `SNES_COSIM_PORT` (coordinator default 4500) and
`SNES_COSIM_STRIDE` from the **environment**, binds loopback, prints
`[cosim] listening on loopback:%d (stride=%llu frames) — waiting for coordinator`, and then **blocks in
`accept()`**. A host therefore does one of exactly three things: becomes a lockstep slave to a coordinator,
free-runs when `SNES_COSIM_OFF=1`, or free-runs **by accident** when someone else already holds the port.

The last of those is what happened. The 7,835-frame run whose 7,072 records §24 analyses opens with
`[cosim] bind(4500) failed` (`build/port-watch-run.log:22`) — a stale host held 4500 — so it fell through to
free-run, paced at ~35.97 fps with no turbo, and was killed at 7,835 frames by SDL_QUIT. The records are real and
came from that run; what is false is the attribution to a socket-driven driver, which would have exited instantly.

The free-run path that works is the host's own bound — **`--exit-at-frame N`** ("stop after N simulated frames"),
with `SNES_COSIM_OFF=1`, an absolute `FF3_INPUT_FILE`, and a cwd holding `save.srm`. `build/bisect/watch_verify.sh`
is that recipe, armed or unarmed. The `--script` timeline is **not** a bound: `run_watch.sh`'s 07:12 attempt
(`turbo on` + `wait N`) produced no log at all, and a later run of the same shape sat past twelve minutes without
terminating on `wait 6000`. End runs on the frame counter, not on the script.

For the record, the socket verbs (`cosim.c:160-253`): `step N` (checkpoints; reply `frame= cp= ruler= parked=1`),
`chain`, `sub`, `cpu`, `dev`, `window N`, `dumpram <path>`, `dumpfb`, `watch <hex>` / `watch16 <hex>` /
`unwatch` / `watched`, `inject ram|reg`, `manifest <path>`, `itrace <path> [n]`. `watch` arms a byte **at runtime**,
which is the better tool than the launch environment: the guest is not perturbed before the arming point, and the
arming is then part of the run's record.

### 24.3 A false alarm worth recording: the all-LLE reference is small by design

The worker that repaired defects 1–3 reported a second, independent error of its own: its private tree had been built
from `build/port-lle/src/gen`, which it read as a truncated copy of the real program (**39 files / 232,921 bytes**),
because it had compared against a reference it believed to be **175 MB with 2,687 `bank_*` symbols**. On that
reading, every armed run would conflate two variables — the watch and a binary missing most of the game — and it
would not run anything until that was settled.

There is no such reference. Measured directly on this box:

| artifact | size | `bank_*` |
|---|---|---|
| `build/port-lle/build-cosim/FinalFantasyIiiSNESRecomp` (the gate's `--ref lle`) | 27,089 KB | 21 |
| `build/port-watch/build/FinalFantasyIiiSNESRecomp` (the worker's) | 27,119 KB | 21 |
| `build/transients/b-cosim/FinalFantasyIiiSNESRecomp` (B side of a pair) | 27,089 KB | 21 |
| `build/port-refusal/build/FinalFantasyIiiSNESRecomp` (AOT family) | 147,438 KB | 24,172 |
| `build/transients/a-cosim/FinalFantasyIiiSNESRecomp` (A side of a pair) | 501,622 KB | 17,092 |

The all-LLE program is small **by design**: it is the `emit=false` recipe — 39 files of stubs that hand every
routine to the interpreter — and the two `src/gen/program_manifest.json` digests are identical
(`bbdb49b7c039252a…`). The 175 MB / 2,687-symbol figure belongs to the AOT family. The armed/unarmed result in
§24.1 is therefore not confounded. Two general points: a size comparison is only evidence if it names the artifact
*and* the family it belongs to; and an artifact is identified by its manifest digest, not by how big it looks.

### 24.4 The anchor's expectation was incomplete, not the instrument (20,000 frames)

The repaired binary, armed, 20,000 frames: `simulations=20000`, **0 crash markers**, 256,860 records, 0 cap notices.
At 4,000 frames the fixed build's armed and unarmed sides are now identical in health (both **0** markers, 57.8 vs
59.6 fps) where the pre-fix armed side died at frame 61 with 9 markers. The perturbation fix holds at ten times the
distance.

The `$0630` anchor then **failed** at 20,000 frames: three PCs outside `$C0014C–$C00176`, not one. Each was
classified from its own bytes in the authority, and none of them is an instrument defect:

| PC | authority source | what the instruction is |
|---|---|---|
| `C00159` | `reset.asm:158` | direct store, operand `$0630` (the documented writer; `C00162` → `$0631`) |
| `EE3F3B` | `world/rotate.asm:921` | store `abs,Y` from base `$05BC`; `$05BC+$74 = $0630` |
| `EE90AC` | `world/init.asm:1436` | block copy (MVN/MVP) into `$0630/$0631` |
| `EE9099` | `world/init.asm:1420` | block copy, the only `$F230` writer the run saw |

So the documented writer list was **incomplete**, and the PC column is right — including for the block moves, whose
records carry the copy instruction's own address, which is what a per-byte store inside one opcode must report.

A static cross-check over all 109,824 authority instructions settles why no closed list exists: `$0630`/`$0631` each
have **one** direct store and `$0632` **two** (`reset.asm:155/:158/:161/:168`), plus **38** `abs,X/Y` candidate
sites and **35** block-copy sites in banks `$C1`, `$C2`, `$EE`; `$F230`, `$15DC` and `$15E0` have **no direct or
indexed writer at all** — only block copies reach them. A writer list built from direct stores alone was therefore
never going to be complete, and "no writer citation" is not a property of any of these offsets.

Two consequences.

1. **The anchor is a citation table, not a range.** `build/bisect/watch_analyze.py --anchor` now checks each observed
   PC against a *cited writer set* per offset, and an offset with no complete citation list is `UNCHECKED`, never a
   pass. Re-run: the 20,000-frame log is **PASS (rc=0)**, the 4,000-frame log **PASS (rc=0)**, and the pre-fix log
   **FAIL (rc=4)** on the BRK-vector PCs `$000005`/`$000007` — so the check kept its discriminating power while
   losing an expectation that was wrong. The lesson generalises: a known-answer test needs the answer to be
   *complete*, not merely *correct*.
2. **The mask's premise is refuted a third time.** `$0630–$0632` and `$F230` are not writerless: `$0630/$0631` are
   written by the boot init, by an indexed store in the world-map rotator and by block copies; `$F232` is written by
   two direct stores. Masking any of them can only be justified by a measured absorption count per byte and by the
   ADR — never by the absence of writers.

Still open in this instrument: the `f=` column is 0 even in the fixed build, because the frame setter is called on
the script path, which `--exit-at-frame` does not take; and one T10 assertion (the `$00F230`/`$7EF230`
classification pair) fails on the test's flat bus, i.e. it cannot fail for the right reason and must be fixed or
removed. Neither affects the anchor, which is PC-only.

### 24.5 Which routine writes each watched byte (20,000-frame armed log, 256,860 records)

Every recorded PC was resolved against the authority's instruction list, so each masked or tracked offset now has
writers with names rather than a count. Counts of *writes*, not of distinct values.

| offset | writes | dominant writers |
|---|---|---|
| `$0630` / `$0631` | 10,698 each | `reset.asm:158` / `:161` × 10,696 each; `world/rotate.asm:921` × 1; `world/init.asm:1436` × 1 |
| `$F230` | 1 | `world/init.asm:1420` (block copy) — the only `$F230` write in 20,000 frames |
| `$000A` | 50,173 | `menu/ctrl.asm:20` and `:163` × 7,757 each, plus four PCs in bank `$7E` (`$7E:7646/7648/764E/7650`) × 6,583 each |
| `$15DC` | 52,315 | bank `$C1` `gfx_cmd.asm:679/:685/:2619/:2632/:2729` × 4,736–6,880; `interrupt.asm:1068` × 4,927; 245 PCs in total |
| `$15E0` | 0 | never written in this window |

Four readings, in order of how much they change the plan:

1. **`$0630`'s documented writer is not boot-only — it is the frame loop.** `reset.asm:158/:161` account for
   10,696 of 10,698 writes, and the frame-resolved run (§24.8b) shows they are **one write per frame, every frame
   from 911 to 14,808** (`C00159`, gap = 1 for 10,687 of them); the byte is not written after 14,808. The
   "≈0.53 per frame" this item first carried was an artefact of dividing a 13,900-frame run by 20,000 frames.
   Whatever `$0630–$0632` is, it is maintained every frame, so a divergence there is a *value* symptom that can
   appear at any frame — not a one-off boot difference, and not a write event either.
2. **`$15D0–$15FC` is graphics-command and NMI staging, not dead stack.** Its dominant writers are `gfx_cmd.asm`
   and `interrupt.asm`. That is the fourth independent refutation of the mask's founding premise, and it lands on
   the region the doc-41 "named cause" (the item-menu text-scroll HDMA table) lives in — i.e. the mask waives
   exactly the bytes whose writers are the prime suspects. Any mask on this range needs the absorption count per
   byte *and* an ADR sentence saying what the range is.
3. **`$000A` has menu-controller writers.** `menu/ctrl.asm` declares segment `menu_code`, and the two
   `menu/ctrl.asm` sites are its top writers. This is consistent with the identity note in §15.7 (not a controller
   word by any of the three maps) being about a *derived* input/clock state in the menu controller rather than an
   unclassified scratch byte — and it makes the SCORED CLOCK TEST's target a byte whose writers are menu input code.
   `[INFERENCE]` — the routine bodies were not read line by line; the claim is the writer's identity, not the byte's.
4. **Bank `$7E` PCs are code space by the port's own definition, not a defect — but the routine is unnamed.**
   Four PCs in bank `$7E` (`$7E:764x`) write `$000A` 26,332 times and 1,138 `$15DC` writes also come from bank `$7E`.
   The port itself treats those banks as executable: `dbg_pc_is_code_space` returns 1 for `$7E`/`$7F`
   (`debug_server.c:2895-2898`), `cpu_state.c:1089-1093` guards RAM routine entries and returns early for anything
   else with the comment "ROM target: never guarded", and `interp_bridge.c:4480+` is a RAM-routine snapshot
   recorder whose comment insists only the dedicated WRAM banks satisfy its contract. So RAM-resident guest code is
   a modelled phenomenon here, and the four PCs are code. What stays open is only *which* routine it is: neither
   `port/recomp/symbols.toml` nor the ca65 debug file has any entry in `$7E:7000-$7E:7FFF`. The steady
   6,583-per-PC count argues for a real loop rather than a mis-set bank register; the frame column that would have
   settled it is the `f=0` item above, so the table below should quote those four PCs as `$7E:764x` (unknown
   routine in RAM code space) and not as named writers.

### 24.6 What the mask actually absorbs, byte by byte, across the whole captured corpus

Offline over every A/B dump pair on disk (2,149 pairs in 12 windows, no host used). The counter now prints a
per-offset breakdown; as a check it still reproduces the two numbers previously recorded from it (phase38k 311,
ref17k_s50 325 absorbed byte-diffs), so the breakdown is a refinement, not a different measurement.

| window | pairs | any diff | fully equal | masked-only | mixed | byte-diffs | absorbed | top masked bytes | top unmasked offsets |
|---|---|---|---|---|---|---|---|---|---|
| `menu` | 41 | 0 | 41 | 0 | 0 | 0 | 0 | — | — |
| `item1` | 30 | 6 | 24 | 6 | 0 | 9 | 9 | `$0630` 6 | — |
| `ref40` | 38 | 13 | 25 | 13 | 0 | 19 | 19 | `$0630` 13 | — |
| `var0` | 30 | 6 | 24 | 6 | 0 | 9 | 9 | `$0630` 6, `$15FB` 3 | — |
| `w0b` | 38 | 15 | 23 | 15 | 0 | 27 | 27 | `$15E3` 14, `$0630` 8 | — |
| `sc400` | 1 | 1 | 0 | 1 | 0 | 1 | 1 | `$0630` 1 | — |
| `phase38k` | 252 | 252 | 0 | 208 | 44 | 355 | 311 | `$F230` 252, `$15E0` 43 | `$000E0` 39, `$0000A` 5 |
| `ref17k_s50` | 340 | 219 | 121 | 210 | 9 | 334 | 325 | — | — |
| `ref43k_s50` | 860 | 739 | 121 | 657 | 82 | 1,925 | 1,833 | `$0630` 444, `$15DC`-range 783 | `$000E0` 59, `$0000A` 14 |
| `ref60k` | 298 | 266 | 32 | 230 | 36 | 729 | 691 | `$F230` 228, `$0630` 175 | `$000E0` 20, `$0000A` 14 |
| `repro` | 161 | 161 | 0 | 0 | 161 | 77,921 | 1,355 | (irrelevant) | 5,787 offsets, top `$010D1`/`$01245`/`$01246` 161/161 |
| `repro200` | 60 | 60 | 0 | 0 | 60 | 24,672 | 485 | (irrelevant) | 3,065 offsets, same leaders 60/60 |

Six readings.

1. **Equality is achievable and was achieved.** `menu` is 41/41 pairs byte-identical across all 128 KiB, and the
   early windows are mostly equal (item1 24/30, ref40 25/38, var0 24/30). So a clean comparison is not an artefact
   of a weak diff — it is what these two builds do until the divergence starts.
2. **The divergence starts as exactly one byte, and it is masked.** Six from-boot windows put their first absorbed
   event at ruler `1,858,263,136` — frame 5,191 (§2) — and `sc400`, the single pair covering it, has **one**
   differing byte in the whole image: `$7E:0630`, inside the mask. So the first split printed clean. **§24.10 now
   identifies that byte: it is a write-only PPU-beam timing observable, so the onset is a timing measurement (a
   ~3-dot field-loop skew), not a state divergence, and it has no consumer to propagate through.** Measured
   first-absorbed rulers: item1, ref40, var0, sc400 and ref60k `1,858,263,136`; w0b `1,858,263,138`. The two
   **stride-50** windows label it `1,840,394,750` — exactly one stride earlier (17,868,386 cycles ÷ 357,954 =
   49.91 frames), which is the labelling a coarse sampler must produce: the first pair that *shows* the
   difference is the one whose 50-frame window contains the onset, not the one that starts on it. The windows that
   enter mid-movie, `phase38k` (`13,459,143,160`, frame ≈37,600) and `repro`/`repro200`
   (`239,114,878,350`/`238,435,879,140`, frame ≈666k), show it in their first pair, as they must.
3. **While the two sides stay coherent, the unmasked divergences are `$000E0` first and `$0000A` second, by
   2–4×**: 39 vs 5 in `phase38k`, 59 vs 14 in `ref43k_s50`, 20 vs 14 in `ref60k`. Everything else is one-off
   (`$000FE` 2; `$0001B`, `$0002D`, `$000E1`, `$000E2`, `$000E8`, `$000EF`, `$000F9`, `$000FF`, `$015CF` 1 each).
4. ~~**`$000E0` and `$0000A` are probably one logical byte.**~~ **Refuted by the per-pair timeline (§24.7 item 3):**
   `$000E0 − $0000A = $000D6` and the two instructions the armed run saw writing `$0000A` (`menu/ctrl.asm:20` at
   `C11BA0`, `menu/ctrl.asm:163` at `C3A524`) are both two-byte direct-page stores, so with direct page `$00D6`
   they would write `$000E0` — but measured per pair the two offsets **never differ together** (0 pairs of 112),
   and their onsets are 23,000 frames apart. They are not one variable, and neither may be scored for the other.
5. **The mask absorbs 61–100% of the comparisons in the coherent windows** (`phase38k` 311/355, `ref43k_s50`
   1,833/1,925, `ref60k` 691/729) — so it is doing real work, not cosmetic — and it is **irrelevant** where the two
   sides have fully diverged: `repro` differs in 77,921 bytes over 5,787 distinct offsets with only 1,355 masked
   (1.7%), `repro200` 24,672 over 3,065. Those two windows are the cp-3368 window (§20), where the pair is in
   different game states and no mask of this shape can help.
6. **Correction to §15.** "`$7E:000A` … is the ONLY byte differing besides chronic F230" is false at this
   sampling; it was `$000A`-in-scope, not `$000A`-only. The SCORED CLOCK TEST as specified would score the
   minority byte, and the *onset* byte (`$0630`, masked) is invisible to every version of the current gate.

### 24.7 The onset order of the divergence family, byte by byte (offline)

`build/bisect/onset_timeline.py` reads the same dump pairs and prints, per window and per offset, the **first**
ruler at which the pair differs and the number of pairs that differ. The ruler is the guest `master_cycles` the
co-sim itself records, so in every from-boot run it is the same absolute clock (÷357,954 = frame); the
earliest-per-offset column below is the union over the eight from-boot windows, hence an upper bound on each
byte's onset. Addresses in the table are guest addresses; `$7E:0000-$7E:00FF` is the direct-page window FF6
mirrors at `$00:xxxx`.

| guest address | first differs at frame | differing pairs | masked? |
|---|---|---|---|
| `$7E:0630` | **5,191** | 814 of ≈1,676 | yes |
| `$7E:0632` | **5,191** | 40 | yes |
| `$7E:0131E` | 5,241 (transient) | 2 | no |
| `$7E:0001B` | 5,890 (transient) | 2 | no |
| `$7E:0631` | 6,639 | 27 | yes |
| `$7E:000FE` | 14,326 | 3 | no |
| `$7E:000EF` | 14,376 | 3 | no |
| `$7E:F230` | 14,426 | 856 | yes |
| `$7E:000E0` | **14,776** | 84 | no |
| `$7E:0002D`, `$7E:015CF` | 26,257 | 1, 4 | no |
| `$7E:000F9`, `$7E:000FF`, `$7F:0F9BB-$7F:0F9BF` | 35,492 | 1 each | no |
| `$7E:000E1`, `$7E:000E8` | 35,542 | 2, 2 | no |
| `$7E:000E2` | 35,891 | 1 | no |
| `$7E:0000A` | **37,738** | 28 | no |

Three readings.

1. **A staircase, not a split.** A new byte joins every few thousand frames from 5,191 to 37,738, and the
   unmasked members are nearly all **zero-page variables**. Onset order and persistence are different questions:
   `$0630` (814 pairs) and `$F230` (856) behave chronically once started, while `$000E0` appears in 84 pairs
   (≈5%) — so the family shares an onset order but not a persistence pattern.
2. **The clock test's byte arrives last.** `$7E:0000A` first differs at frame **37,738** — 23,000 frames after the
   first unmasked byte (`$000E0`, 14,776) and 32,500 after the onset byte (`$0630`, 5,191). Scoring `$0000A`
   alone measures the tail of the family; `$000E0` is the byte to add.
3. **`$000E0` and `$0000A` are not one byte.** Measured per pair, `ref43k_s50`: only-`$0000A` = 14, only-`$000E0`
   = 59, **both = 0**; `ref60k`: 14 / 20 / **0**. In 112 pairs where either differs they never differ together,
   and their onsets are 23,000 frames apart. Whatever couples them (`$000E0 − $0000A = $000D6`, both reachable by
   the same direct-page stores under different DP) is not a storage identity, so neither may be scored for the
   other. `[INFERENCE]` this disjointness is exactly what the two-direct-page-bases story predicts, since one
   execution writes one address; the armed-both run decides the mechanism but cannot make them one variable.

Caveats: the windows have different strides (1, 50, ≈200, 400), so a divergence lasting only a few frames can
fall between coarse samples — `$0131E` (2 pairs) and `$0001B` (2 pairs) are the visible instances; and "first
differs" is an upper bound on onset, never a lower one.

### 24.8 The frame-resolved 20k run; and what the corpus's runs were actually driven by

Two corrections and one piece of provenance that changes how §24.6/§24.7 must be read. The provenance first,
because it bounds what any of this can be claimed for.

**(a) The corpus is the no-input corpus.** A driver audit settles it: of the scripts that produced these windows,
`run_item1.sh`, `run_stride_control.sh` (sc100/sc400), `run_variant.sh` (var0), `w0_bracket.sh` (w0b),
`phase_bracket.sh` (phase38k), `repro_bracket.sh` (repro/repro200), `long_bracket.sh`, `sweep.sh` and
`route_bracket.sh` contain **no `FF3_INPUT` wiring at all**, while only the menu2 family does (`menu2_pair.sh:30`
`USE_MOVIE=1`, `menu2_run_pair.sh:26/:41`, recorded in `menu2_PROGRESS.md:122` — "the pair runs are driven by
`FF3_INPUT_FILE` (USE_MOVIE=1), not by the generated script"). `menu2_PROGRESS.md:118-120` also measures what the
two drives do to each other: at the same nominal frame the WRAM differs by **41,528 bytes**. So the 2,149 pairs
behind §24.6/§24.7 are idle boots, and they describe the divergence's onset order *without input*, not the gate's
drive. Three consequences:

- the measured facts stand as facts about *that* corpus;
- the onset survives the drive change — the movie-driven menu2 family first-splits at the same ruler
  `1,858,263,136` (frame 5,191, its cp 26) on the same byte `$0630`, with `$15FB` alongside (§2 and its table);
- anything that ships (mask split, clock test) must be re-measured on a movie-driven pair, and every future dump
  run must capture the side's **stderr** into the run dir. The corpus's own side logs are stdout-only, which is
  why this audit had to go through the driver scripts instead of each run's activation line.

**(b) The writers, frame-resolved.** Worker run `rf_f20k`, movie drive, 20,000 frames, 376,689 records, 0 crash
markers, 19,252 distinct frames, `f` max 19,999 and **zero records at `f=0`** — the frame-stamp fix is now
confirmed at run scale, not only in the unit test.

| byte | writes | frame shape | writers |
|---|---|---|---|
| `$0000A` | 8,334 of 20,000 frames | gap = 1 for 8,324 of 8,333 gaps; exactly one gap of 40 | 12 PCs: `$7E:7646/48/4E/50`, `$7E:7512`, `C3A524`/`C3A4F3`/`C3A4E1`, `C11BA0`, `C0051B`, `C2D450`, `D4CE07` |
| `$0630` | 10,696 | gap = 1 for 10,687; every frame **911 → 14,808** | `C00159` (`reset.asm:158`), plus two one-offs: `EE3F3B` at **8,985** and `EE90AC` at **9,017** |
| `$000E0` | 18,582 × 2 dominant PCs | gap = 1, every frame **from frame 48** | dominated by `C3A4A0`/`C3A52A`; `$7E:75FB/7619/7663/7383/6322/6342/637B`, `C33B32`/`C33B5D`/`C36933` |
| `$15DC` | 52,315 (§24.5) | three **disjoint** phases | 4 PCs end at 499; 20 PCs live 500–10,000; 220 PCs start at **10,703** (207 first appear in 10,000–13,000); no PC spans two phases |

2. **No 40-frame clock in the writers.** `$0000A` is written every frame and its gap histogram has exactly one
   gap of 40 in 20,000 frames. §15's 40-frame periodicity came from the *positions of divergence* in phase38k's
   stride-1 pairs — a statement about the two sides' values, not about any writer's cadence. The two structures
   must not be quoted for each other.

   A 2026-12-06 inventory of all 68 files under `docs/` found 27 formulations of the 40-frame structure. Every one of them reads as a statement about divergence *positions* except doc 46 §10, the only place that asserted a writer period, and that was corrected in place (its `32 + 8 = 40` is a resemblance between two button-reaction delay constants, not a store period). §15.2's two lines above (`:683`, `:685`) stand unedited as superseded text on the house convention: they are the origin of the conflation, and this item is the re-statement that answers them. `docs/reviews/2026-12-06-measurement-practice.md:131` cites §15 as *recording* the clock, which it does.
3. **`$000E0` and `$0000A` are two variables**, on two independent lines: their writer PC sets are disjoint apart
   from a single PC (`C0051B`, 4 events), and the dump pairs in which each diverges are disjoint (0 of 112,
   §24.7 item 3). §24.6 item 4's direct-page-base hypothesis is struck twice over. It also explains `$000E0`'s
   dominance in the divergence counts: its dominant writers run every frame from frame 48.
4. **The strongest structural lead is the `$15DC` phase change at 10,000–13,000, not frame 5,191.** Its 245
   writers divide into three phases with no PC spanning two — the signature of a scene/mode change rather than
   drift — and the corpus's next four onsets land after it: `$000FE` 14,326, `$000EF` 14,376, `$F230` 14,426,
   `$000E0` 14,776, with `C00159`'s per-frame run *ending* at 14,808. `[INFERENCE]` that cluster is where a
   reference-side timing difference would first have new code to show up in; it is a correlation between a
   movie-driven run's writer phases and the no-input corpus's onsets, so it needs one movie-driven dump pair
   across 10,000–15,000 to become a fact, which is the window §24.9's trace pair should cover.

### 24.8c The consumed-class writers, by routine

The §24.8b writer sets resolved through the authority (`build/bisect/pc_map.py`, 2026-12-06). These are
interpreter PCs on the B side; the writer is a guest instruction and so tier-independent, while *how* it runs
is not.

| byte | writer PCs | routines |
|---|---|---|
| `$0000A` | `C3A524`, `C3A4F3`, `C3A4E1`, `C11BA0` | `ctrl.asm:163/136/129/20` |
| | `C0051B`, `C2D450`, `D4CE07` | `reset.asm:748`, `interrupt_2.asm:368`, `menu_init_2.asm:499` |
| | `$7E:7646/7648/764E/7650/7512` | not in the authority (WRAM — see below) |
| `$000E0` | `C3A4A0`, `C3A52A` (dominant) | `ctrl.asm:95/173` |
| | `C33B32`, `C33B5D`, `C36933` | `config.asm:510/538`, `menu_init.asm:45` |
| | `$7E:75FB/7619/7663/7383/6322/6342/637B` | not in the authority (WRAM) |
| `$0630` | `C00159` | `reset.asm:158` |

Two consequences.

1. **`$0630`'s only real writer is `reset.asm:158`** — the same unit as the confirmed root cause,
   `reset.asm:153-168` (§24.16). The observable and the code whose beam read is under suspicion are one and the
   same routine, so a timing difference there and a divergent latch are a single story, not a correlation.
2. **Roughly half the consumed-class writer PCs are not statically mappable.** `pc_map.py` refuses bank `$7E`
   because the authority covers `$C0-$C3`, `$C5`, `$D4`, `$E5`, `$EE` only, and `$7E:2000-$7FFF` is WRAM —
   code executed *from RAM*, not from the ROM image. Those writers need a dynamic route (log the copy that
   populates the block, or disassemble the extracted region), not the authority. A per-byte "our codegen or the
   reference's" verdict on `$0000A`/`$000E0` therefore has to name the side it was measured on: the identity of
   the writer does not discriminate tiers.

`$0000A`'s set is a frame-cadence line — `interrupt_2.asm:368` (the interrupt handler), `ctrl.asm`, one
`reset.asm` entry — matching §24.8b's gap-1-every-frame shape. `$000E0`'s dominant writers are `ctrl.asm:95`
and `:173`, a separate control-state line; the two sets share only `C0051B`, as §24.8b item 3 requires.

**`$15DC`'s writers resolve the phase change by name** (244 distinct writer PCs in the `rf_f20k` report, mapped
2026-12-06; full per-PC table in the run's `15dc_writers_by_phase.md`):

| phase, by first frame | PCs | where they live |
|---|---|---|
| ends before frame 500 | 2 | `sound_main.asm` |
| alive 500–10,000 | 20 | 10 `sound_main.asm`, 5 `reset.asm`, 5 bank `$7E` (unmappable) |
| first seen at or after 10,703 | 220 | 78 `menu.asm`, 59 `gfx_cmd.asm`, 24 `main.asm`, 10 `anim_cmd.asm`, 8 `atb.asm`, 6 `vram.asm`, 5 `interrupt.asm`, … |

So §24.8b item 4's structural lead is not drift: before frame 10,000 this byte is written by the **sound driver**
and after it by the **menu/graphics/battle** set — a mode change identified by routine, not inferred from
cadence. Two PCs (`$7E:72A7`, `$7E:72AA`; frames 367–9,017, 563 events each) fit none of the three windows and are
listed rather than forced; `[INFERENCE]` they are why §24.8b item 1 counts 4 PCs in the first phase where a strict
last-frame rule gives 2.

It also settles the oldest label on that band. `$15DC` is written by `sound_main.asm`, `menu.asm` and
`gfx_cmd.asm` — live guest state of named subsystems, not stack residue — which is what decision 0030's demotion
of the `$15D0–$15FC` "stack below `SP`" reading already required, now with owners attached. And the band run's
"writer PCs mapped with `pc_map.py`" step is answered in advance for this offset: the run only has to confirm
which of the 244 are active in its window.

**The rest of the watched family, same treatment.** `build/bisect/rf_f20k/other_offsets_writers.md` (845 rows
over the seven other watched offsets, verified by re-summing per-PC `hits` to the report's own 376,689 records):

| offset | writer PCs | refused (bank `$7E`, WRAM-executed) |
|---|---:|---:|
| `$0000A` | 12 | 5 |
| `$000E0` | 13 | 7 |
| `$000E1` | 15 | 4 |
| `$0630` | 3 | 0 |
| `$15DD` | 267 | 5 |
| `$15DE` | 273 | 6 |
| `$15DF` | 262 | 4 |

Two consequences. `$0630`'s three writers are `reset.asm:158` plus the two one-offs §24.8b already recorded, so
that observable's writer set is closed and tiny. And the refusals are not incidental: between a quarter and a
half of each offset's writers are bank `$7E` — code executed out of WRAM, which the authority does not
disassemble — so "which game code writes this" is answerable for the ROM-resident writers but needs a dynamic
route for the WRAM-resident ones. The `$15DC–$15DF` siblings carry the same order of magnitude of writers
(244–273), consistent with the single menu/graphics population §24.8c found for `$15DC`.

**One remembered site is retired.** `$C00386`, carried in a memory note as a site worth checking, is
`reset.asm:513` inside `.proc EnableInterrupts` (`reset.asm:512`), whose record spans `$C00386-$C00388` — a *read*
of the joypad register at `$4210`, not a store. It appears zero times in `build/bisect/rf_f20k/report.txt` and in
`other_offsets_writers.md`, which is what a pure read should do. It is not a writer of any watched offset, so the
note's claim is withdrawn rather than carried forward. (Within the same region, the tail's own `$C00159` remains
`$0630`'s real writer, `hits=10696`, `first=911`, `last=14808` — §24.8c, unchanged.) The same census also shows
that `$F230-$F232` is outside the eight offsets those tables cover, so the mask's third range still rests on its
own audit.

### 24.9 Next experiment: a per-frame `(f, value)` trace pair, one host at a time

Why: §24.8b item 1 — the first-split byte is written every frame by the same instruction on both sides, so a
write-count comparison cannot localise it. The difference is in the *value*, and only a value trace can name the
frame and the writer that produce it.

Design, deliberately shaped to the project throttle (≤1 emulator host, at most two concurrent builds, no concurrent heavy jobs):

1. Same drive on both sides: absolute `FF3_INPUT_FILE` (`build/playthrough/erokky_full.input.txt`),
   `FF3_INPUT_OFFSET=212`, `SNES_COSIM_OFF=1`, `--exit-at-frame 20000`, and the same watch set
   `SNESRECOMP_WATCH=0x0630-0x0632,0x000A,0x000E0-0x000E1`.
2. **Sequentially, never concurrently**: side B (all-LLE) then side A (AOT), each with the activation line
   (`ff3-input: N events from /abs/path`) captured to its own run dir — stdout *and* stderr, which is the gap
   §24.8a found in the corpus.
3. B's trace already exists (`rf_f20k`: 376,689 records, 0 crash markers, 0 records at `f=0`). A's trace needs the
   AOT host rebuilt against the re-pinned fork `d8599fb8`, i.e. the **deferred 403-TU rebuild** — not to be
   started while the throttle stands. So the deliverable order is: tooling first (offline), run when permitted.
4. Compare with `build/bisect/trace_diff.py`, which prints **no values** — per offset it reports the first frame
   where the two sides' values differ, the writer PC on each side at that frame, how many frames differ, and any
   per-frame write-count mismatch.

Acceptance: the diff names the first frame where a watched byte's value differs and the PC that wrote it on each
side, and reports zero differing frames before it. If a byte differs before frame 5,191, the dump-based onset in
§24.6/§24.7 is wrong for that byte and the trace is the authority. The same pair, dumped over 10,000-15,000,
also supplies the movie-driven window that §24.8b item 4 needs and that is missing from disk entirely.

### 24.10 The first divergence is an unconsumed PPU-beam timing observable

The onset byte's identity is now settled, and it is not storage the game uses.

`external/ff6/src/field/reset.asm:153-168` is the tail of the field the lead loop, executed once per frame: it
latches the H/V counters (`$2137`), reads the PPU beam registers (`$213C`, `$213E`), and stores the **horizontal
beam position in `$7E:0630`**, the **vertical position in `$7E:0631`**, and the **maximum vertical position since
the last reset in `$7E:0632`** (zeroed when the vblank counter `$46` wraps, i.e. every 256 frames).

Read/write audit over the whole disassembly source:

| address | writes | reads |
|---|---|---|
| `$0630` | `reset.asm:158`, every frame | **none anywhere** |
| `$0631` | `reset.asm:161`, every frame | `reset.asm:165` — the high-water comparison only |
| `$0632` | `reset.asm:155` (`stz`, every 256 frames), `:168` (high-water update) | `reset.asm:166` (comparison), `debug.asm:491` (**debug builds only**) |

So in a release build the trio is **write-only**: the beam samples are stored, compared against a running maximum,
and never consumed. The `$0632` appearing in `event/npc_prop.asm:515` is a data operand in an NPC property record,
not a read of this byte, and `event/event_main.asm`'s matches are `$0636/$0637/$0639/$063A` — different bytes.

Four consequences.

1. **The first divergence in every run is a timing measurement, not state corruption.** `$0630` holds *where the
   PPU beam was when the field loop finished its per-frame work*. The measured onset delta is **+3** in all five
   windows that straddle frame 5,191 (item1, var0, ref40, sc400, ref60k), i.e. our AOT build's field loop completes
   about **3 dots** (≈12 master cycles) later than the reference at that instant, and the later deltas in ref60k
   sit at `-3`/`-11` dots. §24.12 gives it its shape: in the stride-1 window at ≈37,600 the same byte is equal *and
   constant* across all 252 checkpoints, so this is a transient cost over a bounded stretch of the run, not a
   standing per-frame difference. That is the smallest fidelity statement available about the two builds: a sub-scanline
   intra-frame scheduling difference, first visible at frame 5,191.
2. **It cannot propagate**, because nothing consumes it. The rest of the staircase therefore has separate causes:
   `$F230` (14,426), `$000E0` (14,776), the `$15DC` writer phases (10,000-13,000) and `$0000A` (37,738) each need
   their own. That is a real simplification of the Phase-3 divergence question.
3. **The mask on `$0630-$0632` is justified on evidence, not on the refuted dead-stack premise.** The ADR sentence
   for this range: *write-only PPU-beam timing observables; no release code reads them; they are equal between two
   builds only if the builds are cycle-identical in the field loop, which Phase 3 does not require.* That is the
   line docs/decisions/0030's mask split needs, and it is the opposite kind of argument from "no writer citation".
4. **The guest is a free cycle-accuracy probe.** `$0630`'s A−B delta series *is* a per-frame intra-frame
   timing-skew trace between the two builds, and the emulator already prints it as an ordinary WRAM divergence. A
   build that is cycle-exact in the field loop would show `$0630` identical every frame; the `--ram-mask`
   absorption count for this range is therefore a timing number, not a waiver count. `[INFERENCE]` the frame-5,191
   onset means the two builds are cycle-identical in the field loop until that frame and differ by a few dots from
   then on; the §24.9 trace pair would name the instruction that first costs the cycles.

### 24.11 Per-byte classification of the family, from an operand-form scan

`build/bisect/wram_audit.py` (an operand-form scan: it decodes every instruction in the authority's 109,824 records
and computes the 24-bit effective address wherever one is statically known) was run over the rest of the family. It
is **sound but lossy** — it sees 16-bit-operand forms (direct, absolute, absolute,X/Y, long, and their indexed
variants) and nothing that depends on a runtime DP or a block move — so **zero candidates means "no statically
known operand reaches this offset", not "nothing accesses it"**. Read with that caveat, the family splits four ways:

| byte | class | evidence |
|---|---|---|
| `$0630`–`$0632` | write-only PPU-beam timing observable | writer `field/reset.asm:153-168`; readers 0 / 1 (high-water compare) / 2 (that one plus `debug.asm:491`, debug only) |
| `$F230`–`$F232` | write-only; block copy of the same bytes | `world/init.asm:1420` MVN; 0 readers by the scan and 0 references in `src` |
| `$000E0` / `$000E1` | **consumed state** | 339 / 98 candidates, of which 179 / 39 are indexed **reads** — a table base |
| `$000A` | **consumed state** | 293 candidates, 16 reads, 289 indexed; doc 46's five-instruction store set agrees |
| `$15D0`–`$15E0` | **consumed state**, reachable only through non-16-bit forms | **0 candidates for every offset**, yet doc 45 §6 measures the band live and half non-zero |
| `$0629` / `$062A` | dead stores in the latch's own page (1 write, 0 reads each) — not in the family; noted for completeness | same scan |

Two consequences.

1. **Two of the family's onsets are timing artifacts, three are real state.** `$0630` (5,191) and `$F230` (14,426)
   cannot propagate and need no cause beyond §24.10's field-loop timing. `$000E0` (14,776), the `$15DC` phases
   (10,000-13,000) and `$000A` (37,738) are consumed and each needs its own attribution. This is the per-byte
   verdict the re-scoped plan asked for.
2. **The gate's mask holds exactly the audited observables.** `$0630-$0632` and `$F230-$F232` are the two write-only
   rows, and every byte the family puts in the consumed class is unmasked and gate-visible. The one unsatisfied
   item left is `$15D0-$15E8`, still masked with no writer and now shown to be *live* state whose writer no operand
   scan can reach (DP-relative or block form) — which is precisely why the interpreter write-watch's PC report, not
   a source or operand scan, is the instrument that settles it.

### 24.12 Fossils and live bytes, measured on the dump corpora

`build/bisect/offset_equality_scan.py` (new: per offset, the number of pairs where A and B differ, per-build change
counts across consecutive checkpoints, and the number of distinct values build A takes) over the three corpora with
A/B pairs on disk:

| corpus | `$0630` A!=B / A_chg / distinct | `$F230` | `$000A` | `$000E0` | `$15DC` |
|---|---|---|---|---|---|
| `dumps_phase38k`, stride 1, 252 pairs | 0 / 0 / **1** | **252 / 0 / 1** | 5 / 251 / 7 | 39 / 225 / 125 | 5 / 238 / 7 |
| `dumps_ref17k_s50`, stride 50, 340 pairs | 161 / 186 / 118 | 54 / 1 / 2 | 0 / 39 / 12 | 5 / 99 / 70 | 1 / 6 / 5 |
| `dumps_ref60k`, stride 50, 298 pairs | 175 / 141 / 98 | 228 / 3 / 4 | 14 / 33 / 11 | 20 / 135 / 84 | 1 / 11 / 5 |

Three readings, all of them measurements rather than inferences.

**`$F230` is a fossil, and now measured as one.** In the stride-1 window it differs in **all 252 pairs while taking a
single value in each build** (`A_chg = 0`, one distinct value per side). So the difference is frozen — an artifact of
the instant the copy last ran — and it is not a live disagreement. In that same window the live source `$0630` is
*equal and constant*. That is doc 45 §5's "stale echo" caveat upgraded from inference to measurement, and it
explains the apparent inversion in decision 0030's table: the window reading "`$F230` differs every frame" is a
window in which the fossil carries the entire difference while the live bytes agree.

**The `+3` dots is a transient, not a standing offset.** In the stride-1 window at ≈37,600 the two builds' latch
byte is equal in all 252 checkpoints, and a constant per-frame cost could not produce that — a build that finished
the field loop 3 dots later *every* frame would differ every frame there too. So the extra ≈12 master cycles our
AOT build pays is a **bounded stretch of the run around frame 5,191**, after which the two field loops are back in
cycle lockstep. That is the signature of one code path costing a few more cycles per frame while it is active, which
is what §24.9's trace pair is meant to name.

**And it bounds §24.10 item 4's instrument claim.** In steady state the latch byte is *constant* — one distinct
value over 252 consecutive frames — because a deterministic loop reaches the same point at the same beam phase
every frame. So `$0630`'s A−B series has resolution at *transitions* only: a zero series means agreement and says
nothing about the loop's cost. The §24.9 trace pair therefore has to sit on a transition — around frame 5,191, or
around an event that changes the loop's per-frame work — and the two stride-50 rows show what that looks like when
the window does straddle one (161/340 and 175/298 pairs differing, with the byte genuinely moving).

**Which also corrects how the waiver counter must be read.** The absorbed-event counter (decision 0030 item 2,
an upstream merge request) counts per-pair byte hits, so `$F230`'s 252 hits in this window are 252 counts of **one** historical
disagreement — 81% of that window's 311 absorbed events. Treating the total as "live divergence volume" therefore
overstates it whenever a masked byte is frozen, and the `A_chg` column measured here is the discriminator: a high
`A!=B` with `A_chg = 0` is one fossil counted many times.

### 24.13 Writer attribution: which routine writes each consumed byte

Every writer PC in the 20,000-frame log was mapped to its enclosing routine through the authority's routine
boundaries (`build/bisect/pc_map.py`; the WRAM banks `$7E`/`$7F` are not disassembled, so PCs there stay
unresolved). Routines, `file:line` and counts only.

| byte | writers by routine | reading |
|---|---|---|
| `$000E0` | `ctrl.asm:95` and `:173` — 18,582 events each, from frame 48 = 96% of writes — plus four `$7E` runtime PCs (349/349/349/82) and the event-script set | The 179 indexed *reads* belong to the event script's own writers (`event.asm:109/122/311/371/2285`), which read the base in order to write an indexed entry. So the shape is: `ctrl.asm` writes the header, the event script reads it and walks entries. **Gameplay-side, not a loader.** |
| `$000E1` | the same `ctrl.asm` pair, the event-script set, `config.asm:510`/`:538` | consumed, same owner |
| `$000A` | `ctrl.asm:129/136/163/20` (7,757/7,757/5,466/2,291 of 10,785 events) from frame 10,785; four `$7E` runtime PCs from frame 366; `reset.asm:748`, `interrupt_2.asm:368`, `menu_init_2.asm:499` | doc 46 §2's predicted store set, now cited from the writer's own log. The byte's *first* writer changes character mid-run: WRAM-resident code first, control code from 10,785 |
| `$15DC` | three disjoint phases — early (2 PCs, frames 270-288) = `sound_main.asm:505`/`:523`; mid (22 PCs, 366-9,017) = four `$7E` runtime PCs with a 349-frame signature plus `reset.asm:189`/`:313`; late (220 PCs, from 10,786) = `interrupt.asm:1066-1068` (three adjacent writes, ≈4,927 events each — the VBlank writer), `main.asm:349-353` (five consecutive stores, the command dispatcher), `gfx_cmd.asm:679/685/2619/2632`, `anim_cmd.asm:2699`, `menu.asm:7366/7367` | the late phase is a formatter/command-interpreter copy path. That is the first place in the family where our own emitted code is a plausible difference: those routines are DMA- and command-heavy |

**Caveat worth keeping:** every `$7E` writer is unmapped (WRAM-resident runtime code is not in the authority), and
one 349-event signature over frames 366-9,017 appears across `$000A`, `$000E0` and `$15DC`, so those are probably a
single runtime routine touching several tables — which routine cannot be derived from this data.

### 24.14 One cycle-accounting difference is the leading hypothesis for the whole family

§24.10 established that the latch byte cannot propagate. That is still true — but the byte is a *measurement of a
schedule difference*, and §24.13 puts the consumed-state onsets (14,326/14,376/14,426/14,776) *inside* the stretch
where §24.7 still measures that difference (`-3`/`-11` dots) and immediately after `$15DC`'s late
command-dispatcher phase begins at 10,786. So there is a candidate *single* cause that never travels through the
byte's value:

`[INFERENCE]` our AOT-emitted code charges a different number of cycles than the interpreter on a code path active
from about frame 5,191. The size is 3 dots ≈ 12 master cycles ≈ **2 CPU cycles** at the field loop's tail, and it is
constant in all five windows that straddle 5,191 — consistent with a fixed cost difference rather than a drift. If
so, the family has one fingerprint (a per-frame timing offset, visible only because the guest latches it) and its
later, state-visible members appear when a path whose behaviour depends on interrupt phase becomes active — the
command dispatcher and the `gfx_cmd`/`anim_cmd` formatters that begin at 10,786.

**And it is checkable statically, offline.** The field loop's tail is MMIO-heavy (`$2137` latch, `$213C`/`$213E`
reads), which is exactly the access class the `paced_mmio` recipe governs; an AOT fast path that bypasses a paced
accessor, or charges a different cost for it, would show up as a per-frame offset and nowhere else. The authority
carries no cycle column (`pc24`, `bytes`, `source` only), so the two models to diff are the generator's emitted
cost and `interp816.c`'s path — per opcode and addressing mode, with the field loop's opcodes as the first place
to look. A mismatch there is a mechanism for the entire family; no mismatch kills the hypothesis cheaply, which is
why it is worth running before any further host work.

This does not weaken §24.10's operational conclusion — the byte is not a link in any chain — but it replaces "the
family is N independent bugs" with "one schedule difference with one measurable fingerprint, whose later effects
still each need proving".

### 24.15 The cycle-model audit: two negatives, and the one test left

The static diff §24.14 asked for was run, and it produced a negative on both of its branches — which is worth as
much as a positive, because both were the leading mechanisms.

**The two tiers price transfers identically, by construction.** `bridge_region_speed` is a one-line wrapper around
`cpu_region_speed` whose own comment says so (`interp_bridge.c:197-202`; table at `cpu_state.c:356-370`), so the AOT
tier and the interpreter cannot disagree on the price of a transfer. The interpreter's charge falls out of
`interp_bridge.c:3652-3656`: per transfer, one bus cycle (6 master clocks) plus `region_speed(adr)`, with
`cyclesPerOpcode` covering the rest — i.e. master cost per instruction = `cyclesPerOpcode × 6 + Σ region_speed(adr)`.

**The fast-path bypass does not exist.** The AOT memory access goes through `cpu_read8/16_paced` and
`cpu_write8/16_paced` (`cpu_state.c:799-865`), each of which charges `cpu_region_speed(adr)` unconditionally before
touching memory, and MMIO additionally takes the `hw_access_begin/end` bracket. There is no raw read of the MMIO
region on that path. And the sign rules it out independently: an unpaced read would *undercharge* by 8-12 master
clocks per access, which would make the AOT side finish *earlier*; the measurement is the AOT side sampling the
beam *later*.  **Any candidate mechanism must charge more on the AOT side.**

**What is left is the number and order of transfers, and it is not statically checkable here.** Granted identical
per-transfer prices, the only place a difference can live is *which* transfers the generator emits and how it
splits them — e.g. the beam pair read as one 16-bit access on the AOT side against the interpreter's per-byte path,
or an extra operand cycle. Nothing on this disk can test it: the run whose log we have was built with the
non-emitting recipe (all-LLE — its PC values are guest PCs from the LLE bridge, so §24.13's attribution is
unaffected, but it says nothing about AOT timing), and `build/recomp-aot` holds generation *inputs* only
(`bank*.cfg`, `generate.toml`, `symbols.toml`, `funcs.h`), with no emitted `.c` anywhere under it.

**The test that settles it, specified but not run** (it needs the AOT build — the deferred 403-TU job, and the build host
just lost more memory to another container, so it stays deferred): `SNESRECOMP_PACELOG=1` on the AOT side
(`cpu_state.c:806-815`) against `SNESRECOMP_CYC_WATCH=lo-hi` on the LLE side (`interp_bridge.c:3700+`), both over
the 15-instruction tail of `field/reset.asm:153-168`, one host. Identical masters per frame on the two sides kills
the hypothesis — the 3 dots then live elsewhere (HLE, DMA, VBlank or IRQ) and every onset needs a cause of its own.
A difference names the access, and the fix is in the generator.

One useful aside from the same sweep: the co-sim's checkpoint **ruler axis is master cycles**
(`build/bisect/item1.analysis.log:62`), so a cycle-level delta is already expressible in the artifact format the
harness produces — no new instrument is needed to carry this number once the AOT side can be run.

### 24.16 The two sides charge cycles through *different code*, and that is statically checkable

§24.15's audit was right about pricing and wrong about the shape of the risk, because it looked at the
non-emitting tree. The pinned generated tree — `port/src/gen`, 406 files, `gen_bytes_total` 660,708,243 — does
compile bank C0 (`bankc0_part00_v2.c` … `part07`), and the field loop's tail is in it: `C0014C`, `C00150`,
`C0015F`, `C00170` and `C00176` each appear in the generated sources. (`build/recomp-aot` is generation *config*
— `bank*.cfg`, `generate.toml`, `symbols.toml` — which is why a search there finds no bodies and why `emit=false`
runs say nothing about the AOT side.)

And the generated code charges time **explicitly, per instruction**: 403,882 calls to `cpu_add_aot_master_cycles`
and 283,598 to `cpu_add_aot_internal_cycles` (plus 403,921 occurrences of `master_cycles` in total) across the
tree. So the two tiers do not share one accounting path after all:

| tier | how a guest instruction is charged |
|---|---|
| interpreter (B) | per transfer: one bus cycle (6 master) + `region_speed(adr)`; the remainder via `cyclesPerOpcode` (`interp_bridge.c:3652-3656`) |
| AOT (A) | emitted per instruction: `cpu_add_aot_master_cycles(...)` / `cpu_add_aot_internal_cycles(...)` |

What §24.15 proved is only that the *price of a bus transfer* is shared (`bridge_region_speed` wrapping
`cpu_region_speed`). The *number of charging sites and their split* is a different code path on each side, so a
disagreement remains possible and is **statically diffable**: the emitted charge per instruction versus the
interpreter's `transfers × 6 + Σ region_speed(adr) + cyclesPerOpcode × 6` for the same instruction form, in the
fork where both implementations live. The tail of `field/reset.asm:153-168` is the first place to look. The
reference side's charge for it is the `[cyc]` trace itself — 245 records over 20 frames on the all-LLE build,
i.e. ~14 per frame for this block — and that trace also corrects an earlier arithmetic estimate of "372 master
clocks per frame", which was mine and is withdrawn; the trace shows the *instruction fetch* priced as a transfer
too (`bus_xfers` 3 on a 2-byte op, `internal` 0), so a matching AOT charge has to reproduce fetch transfers as
well as operand accesses. There is no independent 372.

The shape of it: `bankc0_part00_v2.c` carries dispatch labels of the form `0xC0014Cu` for all five tail PCs
(`C0014C`, `C00150`, `C0015F`, `C00170`, `C00176`) and `dispatch_v2.c` for two of them, in a file containing
22,124 per-instruction charge calls; bank C0 is emitted as twelve part files from 16 KB to 26 MB. Whether the
emitted body actually *runs* this block on the AOT binary is settled empirically and in one run:
`SNESRECOMP_CYC_WATCH` is a bridge-only hook, so on the AOT build it fires for this block **only if the block is
being interpreted** — 0 records means emitted, ~14/frame means bridged.

The second site in the project's memory note maps too, and it is closer than expected: `$C0:0386` is
`reset.asm:513` — the *same unit* as the divergence's root cause (`reset.asm:153-168`). So the note's "LLE adds
1,364 clocks in a `$C0:0386` lap, state identical" is a tier clock difference measured inside the field module,
i.e. inside the very emitted bodies this section says to compare, and the lap gives a loop-scale number that is
directly comparable between tiers without the frame distribution. The address is confirmed present in this tree
(`build/bisect/pc_map.py C00386` → `reset.asm:513`); the ±18 frame-clocks and 1,364-per-lap figures that come
with it are from 2026-12-05 and still need re-measuring before they carry weight.

**Measured, and the tail is out.** Both sides ran the discriminator (`SNESRECOMP_CYC_WATCH=C0014C-C00170`,
frames 10000-10030, movie offset 212, `SNES_COSIM_OFF=1`): the tail's own per-frame charge is **identical on the
two sides** — alternating 12 records summing 280 masters and 13 summing 300, the same PCs and the same
`master_delta` values — so no charge disagreement lives in the tail. What does differ is a *clock* difference sampled at the same instruction (f=10000 first record: 3573737840
reference against 3573737828 AOT) — but the 20-frame series below shows that sample is not a constant. So the
tail is excluded as a charge site, the per-frame total stays the wrong metric, and the clock at a guest PC turns
out not to be a constant quantity either.

**Scan of every existing dump corpus (2026-12-06, deltas A−B, A = the AOT side).** The latch series is not just
available, it is already large in the data on disk:

| corpus | stride | frames | `$0630` (H) differing | max abs dH | `$0631` (V) max abs | `$F230` max abs |
|---|---|---|---|---|---|---|
| menu | 25 | 75–1,048 | 0/41 | 0 | 0 | 0 |
| ref17k_s50 | 50 | 150–17,072 | 161/340 | 251 | **1** | 11 |
| ref60k | 200 | 599–59,902 | 175/298 | 252 | **1** | 11 |
| repro | 50 | 668,004–675,991 | 49/161 | 224 | 75 | 18 |
| repro200 | 200 | 666,108–677,888 | 25/60 | 190 | 30 | 18 |
| sc400 | 1 pair | 5,191.4 | 1/1 | 3 | 0 | 0 |
| phase38k | 1 | 37,600–37,850 | 0/252 | 0 | 0 | 252 |

The H figures look wild until V is read against them: H wraps once per scanline (≈341 units) while V counts
scanlines, and two corpora show max abs dH of 251–252 with max abs dV of **1**. So the sampling instant differs
by *under one scanline* and the large H values are that same difference taken modulo the scanline. That is a
coherent **sub-scanline phase difference of tens to low hundreds of masters** — the order a cycle-accounting
difference should have — and it is why the pair must be reported as (dV, dH) with the master figure derived,
never as dH alone.

**And the onset is now measured twice.** `dumps_sc400` is a *different run* from the one §24.7/§24.10 used, at the
same frame 5,191.4, and it gives the same **+3 H units with dV = 0**. With A = the AOT side (driver citation
above), that settles the direction this section had left open: **the AOT build's latch is later than the
reference's at the onset** — §24.10's original reading, and the "clock says earlier" reading was the log artifact.

**The clock has no fixed direction, so it cannot settle a sign.** The reading that followed from that single
frame — a *lower* clock on the AOT side meaning fewer masters spent and therefore an *earlier* beam sample, i.e.
a negative dot delta against §24.10's +3 — assumed the clock difference had a direction. Over 20 frames it does
not: it swings −58…+58 with mean ≈ 0 and both signs. The reconciliation is therefore moot as framed, and the
only quantity here with a stable value is the *stored latch byte* (+3 H-counter units in 5 of 5 windows at 5,191;
exactly equal for 252 consecutive frames at ≈37,600) — and its direction is settled by the scan above, not by a
clock: A is the AOT side in this driver family and A−B = +3, so the AOT latch is *later* at the onset. What the
clock cannot do is corroborate that sign, because its series has no direction at all. And no dot→master
conversion should be used at all: the H counter is gated and quantised and the jitter figures imply a different
masters-per-dot ratio than the 4 assumed here, so the ruler is the stored latch value at a checkpoint.

**Follow-up measurement, and a framing error of mine to fix.** The +3 the paragraphs above reason from was measured
**at the latch**: the stored `$7E:0630` bytes compared A against B at checkpoints in stride-1 dump windows
(`build/bisect/dumps_phase38k` and the five windows straddling frame 5,191), stable at +3 H-counter units in 5 of
5 windows there, and equal *and constant* for 252 consecutive frames at ≈37,600. It was never measured at the
tail's clock, and calling the tail "the site" was a framing error of mine, not a measurement. The two quantities
are different and were taken over different frames.

At the tail, over frames 10000–10019, the clock difference (B−A) at the first tail record is **not constant**: it
swings −58…+58 with mean ≈ 0, both signs, and no growth with frame index. So there is no constant per-frame
surplus for the frame-end wait to absorb, and any reading of this section that treated the 12 as a constant is
withdrawn. That does **not** touch the latch measurements: a value stable at +3 in 5 of 5 windows, and exactly
equal for 252 consecutive frames, is not what jitter looks like.

**The ±58 is not yet established as host pacing.** It could be (a) an artifact of how the log assigns frames to
records — in which case the guest's own stored bytes are unaffected at those frames — or (b) a real within-frame
phase difference — in which case they are affected. One experiment decides it, and it is cheaper than any bisect:
run **one** binary twice over the same window and diff the two clock series. A wall-clock-dependent quantity does
not reproduce run to run; a deterministic difference does. If it reproduces, the difference is real and a
per-landmark bisect becomes worth running; if it does not, the quantity is pacing-contaminated and should leave
the evidence — the latch, a stored guest byte in a dump, is immune to that contamination.

**The dot→master conversion is not established either.** "12 masters" was this section's conversion of 3 H units
at an assumed 4 masters per dot; the jitter figures imply on the order of 13 masters per dot instead. Until the
ratio is measured, quote latch deltas in H-counter units and do not convert them.

**The instrument is not yet validated for emitted code.** `[cyc]` firing for this block on the AOT side does not
prove the hook is tier-agnostic — this block may be bridged on both sides, which is what the measured firing
actually suggests, since identical per-record `master_delta` values would then follow trivially. The
`0xC0014Cu`-shaped dispatch labels in `bankc0_part00_v2.c` are dispatch *entries* and never proved an emitted
body (entry can mean "call the bridge"). Validate the hook on a PC that a `[pace]` line proves emitted before
bisecting the frame by guest landmarks.

### 24.17 The tail *is* emitted as a body — and any emitted body can yield to LLE at a master or IRQ deadline

Two corrections to §24.16's last paragraph. Both are static, from this tree, 2026-12-06.

**The tail is not merely a dispatch entry.** `port/src/gen/bankc0_part00_v2.c` carries real blocks for the tail
PCs — `L_014C_M1X0`, `L_014E_M1X0`, `L_0150_M1X0`, `L_0153_M1X0`, `L_0156_M1X0`, … `L_0170_M1X0` — each opening
with `cpu_trace_block(cpu, 0xC0014C)` and continuing with the instruction body itself: `cpu_aot_insn_begin`,
`cpu->cycles += 3`, `cpu_add_aot_master_cycles(...)`, and at `L_014C` a *paced* read
(`cpu_read8_paced(cpu, 0x00, cpu->D + 0x0046)`) — the beam-latch `lda`. `port/gen.lock` agrees:
`emit_mode = all`, `emit_counts = true:2439/false:0`. So "the labels might only mean 'call the bridge'" is
withdrawn: an emitted body exists for this code.

**But an emitted body does not have to stay emitted.** Every generated block polls
`interp_bridge_lle_master_deadline_reached(cpu)` at its instruction boundary (region pacing emits that poll at
each boundary, `recompiler/v2/region_pacing.py:189-193`), and on a hit it runs `RecompStackPopYield(); return
interp_bridge_lle_yield_unwind(cpu, resume_pc24)` — abandoning the emitted body and continuing in the LLE
interpreter. The predicate, from `runner/src/snes/interp_bridge.c:1738-1743`:

    reached = cpu && s_lle_sched_depth > 0 && s_interp_bounce_owner_depth > 0 &&
              ((s_lle_master_deadline != 0 && cpu->master_cycles >= s_lle_master_deadline) ||
               irq_deadline_hit(cpu));

so it fires on a **master-cycle deadline** or an **IRQ deadline**, and only while the emitted code runs as a
bounce the LLE scheduler owns. `recompiler/v2/emit_function.py:2342` states the purpose: deliver NMI/IRQ without
discarding the already-pushed guest return frame.

**So §24.16's last paragraph refuses the right inference for the wrong reason.** A `[cyc]` identity at an
already-divergent pair is consistent with emitted-vs-emitted, bridged-vs-bridged *and* emitted-vs-bridged, so it
cannot show which happened — but the firing is no longer explained by "the tail is bridged on both sides",
because the emitted body is on disk and the branch that would bridge it is a *runtime* deadline test.

**[INFERENCE] That branch is a path by which a small clock difference becomes a *phase* difference.** The
predicate compares `cpu->master_cycles` against a deadline, so a 12-master offset — the magnitude §24.16 left
unexplained at the first tail record — can flip one instruction boundary from emitted to bridged and move the
instant the beam read is serviced. A +3 H-unit latch difference is a sub-scanline sampling difference (§24.16),
which is what a shifted beam read looks like. Hypothesis consistent with the measurements, not yet a result.

**The test is cheap and needs no rebuild, because both instruments predate the watch.** `SNESRECOMP_TRAP_YIELD=
<lo>-<hi>` (hex pc24 range) prints every LLE yield unwind whose resume PC falls in the range, with the live guest
`S` and the yielding function; `SNESRECOMP_DEADLINE_DIAG=1` reports a firing *and* a suppressed deadline. One
AOT-side run with `SNESRECOMP_TRAP_YIELD=C00140-C00180` over the onset window answers "does the tail ever
bridge?" with a single count — the tier question that has to be answered before any charge in §24.16 can be read.

### 24.18 The tier question is answered dynamically, and the deadline gate is observed to fire

§24.17 settled emission from the generated C. This adds the dynamic half and retires a test that was closed on a
premise that is false.

**The tail emits no `[cyc]` records, therefore it is emitted code.** `build/bisect/cyc_A/host.log` is a stride-1
free-run of `port/build-cosim/FinalFantasyIiiSNESRecomp` with `SNESRECOMP_CYC_WATCH=C0014C-C00170` over frames
10,000–10,030. It contains **no `[cyc]` records at all** — only `[pace]` per-access lines. The same window on the
all-LLE reference (`build/bisect/cyc_B/host.log`, `build/port-lle/build-cosim/…`) carries 12–15 `[cyc]` records
per frame naming the tail's instructions and their `master_delta`. The `[cyc]` hook fires only for instructions the
bridge interprets, so zero records over 30 frames of a path that runs once per frame is the emission evidence, now
now measured rather than read: **the tail is AOT-compiled on the build the gate and the corpora use.**

The emission finding therefore rests on three independent sources: the generated bodies and `port/gen.lock`'s
`emit_mode = all` (§24.17, static), the zero `[cyc]` records over a stride-1 window (measured), and the authority
itself — it holds a per-instruction `pc24` record for every PC of the tail, `$C0014C-$C00173`, fifteen
consecutive records rendered as `reset.asm:153-170`, plain sequential instruction records rather than a dispatch
marker. Three sources agreeing that disagree in method is a different kind of statement from one source read
three ways.

**Which retires `build/bisect/cyc_compare.sh`'s premise, and its comparison.** That driver's header asserts the
tail "runs through the LLE bridge and emits `[cyc]` lines there too", and its extraction sums `master_delta` per
frame on *both* sides. On the real logs the A-side sum is empty, so what it prints cannot be a cycle-model verdict:
it is zero against the reference's total. Any reading of that test as "the two sides charge identically, so the
cycle model is dead" is void — the test never compared the two tiers, because one side does not execute the block
interpretively.

**And the gate is not theoretical: it fires in an ordinary run.** A free-run of an AOT-side binary with
`SNESRECOMP_DEADLINE_DIAG=1` (`build/bisect/tier_A/tier.log`, first frame) reports
`master=306906 deadline=306900 sched=1 bounce=1` — the master deadline is crossed, the instruction boundary that
notices it is 6 master clocks past, and the bounce is one the LLE scheduler owns, which is exactly the
precondition §24.17's predicate names. The check is boundary-sampled, as the emitter implies. (The same line
prints the guest register context; it is not reproduced here.)

**What the mechanism can and cannot explain.** It can move *within-frame* phase while leaving the frame's total
master unchanged, because it changes only *which* tier executes an instruction — not what a transfer costs.
`interp_bridge.c:207-219` documents that price as the "single C implementation shared with the AOT paced accessors
(`cpu_state.c` `cpu_region_speed`) so both tiers price transfers identically", and `bridge_timing_bus` charges
through it. `$0630` is a within-frame quantity — where the beam was when the tail ran — so a frame with an equal
total but a different partition stores a different latch, which is the shape measured: +3 H units with dV = 0. It
cannot explain a difference in a frame's *total* master; that would require the tiers to price a transfer
differently, which the shared function rules out.

**The tail is re-enterable at instruction granularity, which is what a yield needs.** The dispatch table in the
same file carries the tail's PCs as *resume* targets — `case 0x532u: goto L_014C_M1X0;  /* aot-resume $C0014C
m1x0 */` through `case 0x5CEu: goto L_0173_M1X0;  /* aot-resume $C00173 m1x0 */` — and each of those blocks opens
with the poll and yields via `interp_bridge_lle_yield_unwind(cpu, (PB << 16) | 0xc1xx)`. So a deadline hit inside
the tail does not abandon the frame's field work: it hands back at an instruction boundary and the LLE scheduler
can re-enter the emitted body at that same PC. That is the mechanism's second precondition, and it is visible in
the generated source rather than inferred.

**The one-line test, on a binary whose tier is now known.** `SNESRECOMP_TRAP_YIELD=C00140-C00180` on
`port/build-cosim/FinalFantasyIiiSNESRecomp` over the onset window. Fires: the emitted tail really does hand back
to LLE at a deadline, and the mechanism's premise holds. Silent: the tail keeps the emitted path through the
onset and the phase needs another origin.

### 24.19 The gate fires about once per frame in bank `$C0` — but not at the tail

That test has now been run: `build/bisect/trap_yield/host.log`, `port/build-cosim` (the pinned tree), frames
0–5,300, free-running, with the input drive verified in the log (`ff3-input: 8975 events from <absolute path>`).
It splits §24.18's hypothesis in two.

**The premise holds.** `SNESRECOMP_DEADLINE_DIAG=1` reports four firings — masters 306,906 / 7,454,264 / 7,833,176
/ 8,169,014, i.e. frames ≈ 0.9, 20.9, 21.9, 22.9 — and the last three are `PB=C0` with `sched=1 bounce=1`. The
gaps are 378,912 and 335,838 masters against a 357,364-master frame, so **the deadline gate fires about once per
frame inside the field code**, not once at boot. The emitted field code does hand back to the LLE scheduler during
ordinary frames. (Four is the report cap; no `suppressed` line appeared.)

**The tail is not where it hands back.** `SNESRECOMP_TRAP_YIELD=C00140-C00180` over the same 5,300 frames printed
nothing, and the instrument is live in that binary: the literal is in it, and the path at `interp_bridge.c:1772-1799`
fires on *every* unwind whose resume PC falls in the range. So no yielding block in that window resumes in the
tail. The tail is emitted and re-enterable (§24.18) — it simply is not the block that yields.

**What stands, and what is withdrawn.** Withdrawn: "the +3 H-unit latch difference is the tail handing back at a
deadline". Standing: the partition between emitted and bridged code moves through the frame with the clock, at
whichever block the deadline lands on, and it lands about once per frame — so the share of the frame running on
each tier is clock-dependent.

**But that does not by itself touch a guest read.** A tier switch is guest-equivalent unless the two tiers sample
a hardware register at different instants *inside* an instruction. The interpreter has an explicit sample model for
exactly this — `bridge_note_access`, master clocks from the instruction's start to 2 clocks into the access's own
bus cycle (`interp_bridge.c:~225-240`) — while the AOT's paced path brackets hardware reads with its own hooks
(`g_cpu_aot_hw_access_begin/end`, `snes_set_cpu_read_clocked`). Whether those hooks answer the read at the same
instant is the open question, and it is host-free: a small constant sampling-instant difference, plus jitter,
is what a +3 H-unit, dV = 0 difference stable in 5 of 5 windows looks like — **answered in §24.22: they do answer at the same instant, so this is not the cause.**

### 24.20 What the trace-diff tool reports, and what it does not

`build/bisect/trace_diff.py` is the reader for the A-side trace of §24.9, so its contract is recorded here rather than in the git-ignored `build/` tree. It was self-tested on 2026-12-06 against a synthetic known-answer pair whose expected output was written **before** any run: every field of three runs matched, and the no-values contract held (no byte value and no `xx->yy` pattern in its output). Report: `build/bisect/trace_diff_selftest.md`.

**It reports**, per offset: the first frame whose values differ, the writer PC on each side at that frame, the count of differing frames, the worst per-frame write-count mismatch, and whether each side has a watch activation line. Per frame it takes the *last* record per byte, i.e. it compares end-of-frame values.

**It does not report the following, and each one changes how the A-side trace must be read.**
- A difference that appears and settles back inside one frame is invisible: the onset it names is the first frame whose *last* value differs. On the watched set this is benign where a byte is written once per frame at the tail — verified for `$0630` and under audit for `$F230`, which the census of §24.8c does not cover — but the tool cannot date a transient.
- A pure write-*count* difference with equal values prints on the value line as "identical"; the only signal is the trailing count field. That field is evidence of extra or missing writes and must be read, not skipped.
- "left/right N writes" counts distinct frames, not records.
- Exit status is 0 for a normal run *including* one that finds divergence — finding divergence is the tool's purpose. Argument and input errors exit 2 (`--offset` with no argument, an unparsable offset, a third positional). A requested offset present in no input prints `UNCHECKED`, never a pass.

**The defect, fixed and verified.** The tool did not import `os`, so its activation-line fallback raised `NameError` for any input lacking an `ff3-input:` line — which killed the `host.log` fallback (§24.8a's mechanism) before it could run. The fix has landed (`import os`; the requested offsets joined to the iteration union; `UNCHECKED` for an offset present in no input; exit 2 for a missing or unparsable `--offset` and for a third positional) and was checked here rather than taken on report:

- **No format drift.** The expectation files' mtimes (09:57:24) precede the tool's edit (10:01:58), and the fixed output is byte-identical to them on all three pairs (`cmp` empty) — as is the *pre-fix* output, so the only new line kind is `UNCHECKED`. Those fixtures carry their own `ff3-input:` lines, which is why the `NameError` never fired on them; the fallback needed a real log.
- **The fallback runs.** On the real `build/bisect/rf_f20k/run/interp-watch.log` passed twice, both activation lines resolve to the sibling `host.log` with the `[from host.log]` marker: exit 0, empty stderr, 3.2 s.
- **The contract holds.** `--offset 0x1234` on an empty pair prints `UNCHECKED`, exit 0; an absent offset alongside a present one prints both the divergence line and `UNCHECKED`; a nonexistent input path raises loudly and exits 1 (documented, not a false pass); all five bad-argument forms exit 2 with empty stdout.

**What the real R side carries, which corrects the A-side plan.** That log holds exactly eight offsets, all identical with zero count mismatch: `$0000A` 8334 frames, `$000E0` 19002, `$000E1` 18977, `$00630` 10698, `$015DC` 7194, `$015DD` 7192, `$015DE` 7100, `$015DF` 6990. Two consequences for the A-side watch set: it must be the **union** — the planned `0x0630-0x0632,0x000A,0x000E0-0x000E1` omits `0x15DC-0x15DF`, which the R side has — and `$F230-$F232` is absent from the R side entirely, so comparing the mask's third range needs an R-side re-run or reads `UNCHECKED` by construction. `$00630`'s 10698 frames is itself a cross-check: it equals `$C00159`'s 10696 writer hits plus the two one-off writers §24.8c found.

### 24.21 The band branch: rebased onto the pin, and its guard read back

Decision 0030's rule 4 needs `$15D0-$15FC` — 45 contiguous bytes — watched, which the 8-slot exact table rejects at slot 9. That rejection is a *vacuous* pass rather than a failure, because the run looks armed, watches almost nothing, and reports nothing. The branch adds one contiguous band entry beside the table. Its rebase is now `623f50fd` on `d8599fb8` — the merge-base is `d8599fb8` exactly, so the pin's own work is underneath it — on branch `ffvi/interp-watch-band-v2`, where the suite reports **82/82** (the earlier `T10` test-id and the `62/62`/`65-check` counts were wrong and are retracted).

**The guard, read back from the rebased diff rather than from the description.** `runner/src/snes/interp816.c` now tests

```
if ((g_interp_watch_count || g_interp_watch_band_size) &&
    (interp_watch_matches(adr) || interp_watch_band_hit(adr))) { … old = cpu->read(…) … }
```

so the old value is still read only *after* a match returns true — the property MR-31 established, and the reason it exists: on the host bus a read is never free (WMDATA `$2180` moves the WRAM port, the PPU latches move, the APU path takes a lock), so a read spent on a non-matching store corrupts the very thing being watched. `interp_watch_band_hit` classifies through `interp_watch_wram_off`, the same WRAM scoping the slot test uses, and touches no bus, so an MMIO address whose low bits fall inside the window is not a match. `interp_watch_band_set` rejects a window crossing the WRAM cap and *keeps the previous window*, so the arm never half-applies; a band hit returns before the slot loop, so it consumes no slot; `interp_watch_reset` clears the band. The guard does gain one load (`|| g_interp_watch_band_size`), which the description should say rather than deny.

**Text the description must correct before it goes up.** Its "the band extends the match condition, never the state guard" is literally false against its own diff; what is true is that the guard gains one load while the read stays post-match, both classifiers being bus-free. It adds "T10", but the pin already carries T10 and T11 and the branch's own file runs T1..T12, so the added test is T12. Its "Suite 62/62" is also wrong: the count observed on the rebased tree is **82/82**, and that is the number the description should carry. The rebase diff also drops two of the pin's comments — the single-load rationale for a non-`volatile` flag, and the hit-line format — not blocking, but worth saying or keeping.

**Merged, re-pinned, and locked.** an upstream merge request in the `snesrecomp` project took `ffvi/interp-watch-band-v2` (`623f50fd`, rebased exactly on `d8599fb8`) into `the lead` as merge commit `e4239cf574fab2e2b2a53dfdd358362b4a809364`, with the description corrected as above before it went up. `external.pins` is re-pinned to that merge commit and `port/gen.lock` regenerated; `tools/gen-lock-check.sh` now reports 14/14 fields matching, and the progression was observed rather than assumed — one field differing after the pin edit, two after the vendored checkout moved, none after regeneration, with the lock diff carrying only the two fork fields and the stamp. The band still has **no real-game run**: that run and the armed/unarmed purity control in band mode are what answer decision 0030's rule 4, and both need a binary built from the merge. Note for anyone reusing binaries built before this point: `port/build-cosim` and `build/port-lle/build-cosim` predate the re-pin, so they are self-consistent with each other but no longer describe the pinned revision — `external.pins` carries the same warning about checking a binary's fork provenance directly.

### 24.22 The sample instant is identical in both tiers — the hypothesis is refuted

§24.19 left one host-free question open: whether the AOT's paced hardware read answers a beam read at the same instant as the bridge's sample model, which would have made the stable +3 H-unit, dV = 0 latch offset a code-level cause. The answer is no, and the reason is structural rather than empirical.

**The two paths are arithmetically the same, for the same instruction.** The AOT's paced accessor does charge the transfer's region speed to `cpu->master_cycles` before the hardware branch (`cpu_state.c:800-801`), so at the instant of the read `master_cycles` holds the instruction's start plus that transfer plus everything the emitter already charged within the instruction. But the access is bracketed by two hooks: `begin` (`interp_bridge.c:1649-1672`) resets `cpu->master_cycles` to `s_aot_insn_start_master` for the read's duration (`:1661`), publishing `lead = bus_before + 2` where `bus_before = charged − internal − sl − sh` (`:1656-1658`), and `end` (`:1673-1680`) re-applies the difference afterwards. The bridge instead banks per-transfer charges in its own ledger (`interp_bridge.c:215-219`) and adds them to `master_cycles` only after the whole instruction (`:3650-3656`), so its read also runs at the instruction's start. Both publish the same `lead` shape (`bridge_note_access`, `interp_bridge.c:227-234` — the bus charges banked before this access, minus this access's own, plus 2, the MesenCE sample point), and the PPU samples at `rtl_cpu_master_now() + lead` (`snes.c:179-188`) in both. The hooks are installed unconditionally on every interpreter run (`interp_bridge.c:4246-4247`, inside `interp_bridge_run_ex2`, through which every entry point routes), so the NULL-fallback branch at `cpu_state.c:812` is unreachable in this build; both tiers also price an address through the same shared `cpu_region_speed` (`interp_bridge.c:198-203`). **Offset: 0 master clocks.**

**What remains, and where the search moves.** The equality is a precondition, not the conclusion: it holds *given that the two ledgers' contents agree*. If the emitter charges a fetch, operand, internal or transfer amount the bridge does not, `charged` and the bridge's banked total diverge and the AOT's lead is wrong by that amount — bounded at roughly 24–36 masters for a 3-byte opcode with no internal cycles. That is the charge-total audit's question, and its direction would match the measured offset. It also sharpens §24.19: the +3 H-unit offset is *not* a sample-point artefact, which would scale with the instruction's fetch and data size — as a ~3-bit difference it is a single-unit H-clock or H-tick phenomenon, not a sampling offset. The masters-per-H-unit ratio remains unmeasured here, so the two quantities are reported side by side and never converted into each other.

**Why this mechanism is trustworthy, from the code itself.** The comment above `begin` records why the bracketing exists: compiling MMIO reads without it "put Final Fantasy III one frame out of step (frame counters `$47`/`$48`, 2026-12-02)". So it is not speculative machinery — it was added to fix an observed one-frame desync, and it is doing its job. It is also not a candidate cause of the offset, because it is already the fix for a different one, and a sampling offset would be proportional to the instruction's size rather than a small constant.

### 24.23 The tail-charge audit: the instrument was comparing LLE with LLE, so §24.20 is withdrawn

The charge-total audit that §24.22 asked for ran the pair with `SNESRECOMP_CYC_WATCH` armed on both builds (`build/bisect/cyc_A/host.log` AOT, `build/bisect/cyc_B/host.log` all-LLE), and its first result invalidates the instrument §24.20 leaned on.

**`[cyc]` is the LLE tier's ledger in *both* logs.** The `[cyc]` emitter is in the LLE interpreter (`interp_bridge.c:3696-3700`), and the emitted AOT bodies carry none — `grep -c 'cyc='` over `port/src/gen/bankc0_part00_v2.c` is `0`. In the shared window 10000-10019 the two logs' `[cyc]` records are identical field-for-field (my own `diff`, after dropping `now=`, is empty except for A's ten extra frames — 366 vs 245 records). That is not the tiers agreeing; it is the AOT build running the tail **through the LLE tier** whenever the watch arms the deadline. So §24.20's "the tail's per-frame charge is identical on the two sides (280/300)" compared LLE with LLE and says nothing about the AOT tier — **withdrawn**.

**The AOT ledger does not contain the tail.** `[pace]` is the only emitter-side instrument (`cpu_state.c:799`/`:848`). Across the whole 66.7M-line A log the tail's addresses are absent from the window: `0` hits for `$0630`/`$0631`/`$0632`/`$2137`/`$213C`/`$213D` in frames 10000-10029, while the loop marker `r8 b=$00 a=$0046` fires throughout. The handful of `$063x`/`$213x` paced lines that do exist are in other frames and mostly other banks (f=46…9026). The negative is therefore the real result of the AOT bodies not executing the tail, not a coverage gap.

**The static number, and why it is not yet the attribution.** Summing the emitted bodies' `cpu_add_aot_master_cycles` calls gives **408** masters/frame at memsel 0 and **330** at memsel 1; against the reference model's 372/326 that is **+36/+4**. The named constant is the ROM-fetch price — the bodies price `$C0` operand fetches through `cpu_region_speed` (`cpu_state.c:360`, `bank >= 0xc0 → g_memsel ? 6 : 8`), i.e. **8** at memsel 0, where the reference model used 6. Two things stop this being called the cause. First, `cpu_region_speed` is one shared C function whose own header says the LLE and AOT tiers "price transfers identically", so a constant inside it cannot by itself produce an offset *between* the two builds — the +36 is emitted-vs-analytic-model, not emitted-vs-B. Second, the arithmetic does not fit the observation: a stable **+3 H-unit, dV = 0** latch offset is a *fixed* difference, and a per-frame +36-master charge would accumulate frame over frame rather than stay put.

**The test that settles it, and needs one host.** Re-run the pair with `SNESRECOMP_CYC_WATCH` **disabled**, so the tail executes through the AOT bodies and `[pace]` covers it; then the two tiers' tail charges can be compared empirically, in the same frame, at the same PC. Until that run exists, the tail's AOT charge is unmeasured.

### 24.24 The tail is a fixed 280 and is not the +3; what is missing is the trace, not the charge (2026-12-06)

Follow-up to §24.23, and the run it asked for. A clean pair ran with the AOT side carrying `SNESRECOMP_PACELOG` only (no `CYC_WATCH`, which §24.23 showed forces the tail through LLE) and the LLE side with `SNESRECOMP_CYC_WATCH=0xC0014C-0xC00170`; activation proved by `ff3-input: 8975 events`, `host-count` 0 before and after, one host at a time.

**The tail is a fixed, stable charge — it is not the +3.** The 12 rows sum to 280 masters in every one of the 41 frames (5180–5220): `24×5 + 26×4 + 20 + 18×2 = 280`. Twelve distinct PCs, one pass per frame, no loop; the row set is identical at `f=5180` and `f=5220`.

**The `now` stamps are not contiguous, but the ledger is.** On 17 of 41 frames one internal gap between two rows is 260/258 (a +234/232 extra over that row's `master_delta`) or 64/66 (a +40/38 extra), while the ledger still sums to 280. The extra is not a row: it is a transfer-level gap at a store-to-load boundary — bus-model cost that the ledger's `master_delta` does not itself carry. So the tail's ledger is fixed while its block's *instant* moves by up to 234 masters.

**Correction to this section's first draft: the emitter *does* charge per-PC.** The AOT bodies label the rows (`bankc0_part00_v2.c`, `L_014C_M1X0`…`L_0170_M1X0`) and each row's charge is `cpu_add_aot_master_cycles(Σ cpu_region_speed(PC+i))` over its operand bytes, with the operand addresses visible at the call; the operand byte-counts match the reference ledger's 12 rows **exactly**, and the `$0046`-relative read and the `$0632` write appear inside the bodies (`:8035-8037`, `:8072`). So the tail does run emitted on the AOT side, and the per-PC charge exists today. What is missing is the **trace**, not the charge: `[pace]` (`cpu_state.c:799`/`:848`) carries no PC field, and `cyc=` is LLE-only. The 5180–5220 window sums to 2,494,124 masters over the whole frame, so the 12 rows cannot be lifted out of it. A PC field on the pace record is a fork-side instrument change of the same class as the deferred `qring`/`idle_cost` fix — not a coverage lever; recorded, not scheduled.

**Withdrawn:** the `cyc_compare.sh` premise (the tail is emitted, so it prints no `[cyc]` record), and the "emitted then yielded" reading (`trap_yield` shows zero yields in the tail).

**State of the attribution:** the tail is exact, stable, and **not the +3**; its per-PC charge is emitted and byte-count-equal to the reference, and only its *trace* is unlabelled. The worker closes here rather than being chased further.
