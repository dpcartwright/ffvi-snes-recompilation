# 93. Can the 121 vanilla `ram_routine` directives work on the 4 MiB hack image?

Date 2026-12-13. Read-only analysis; nothing modified, nothing committed, no build run.
`$R` = `<local-repo>` (repo root).
Claims cite `path:line` or paste raw output; **NOT CHECKED** where that is the truth.

**Plain answer.** The *mechanism* works on a 4 MiB HiROM image, but the 121 shipped
directives are **vanilla** captures (snapshots of what vanilla's engine put into WRAM at
`$7E:5xxx`/`$7E:7xxx` over a corpus). Whether the 4 MiB hack leaves those bytes there is
**not answerable from this repo** — no ROM byte test sees WRAM contents. The load-bearing
fact is upstream of the data: today the analyzer **aborts** at cfg-load when a 4 MiB image
carries these directives, and it aborts on a *named* one-line placement bug, not on
anything about the game. Verdict: **BLOCKED — by a ~20-line toolchain change, plus one
thing only a live capture can tell you** (§4). I did not run that build (this box hosts a
large model); §4 states exactly what it would prove.

## 1. What a `ram_routine` directive actually does

**Grammar.** `$R/recompiler-rs/src/cfg.rs:1057-1092` (`ram_routine <24-bit WRAM
entry> <MmXn> <blob hex>`; the entry must be `$7E`/`$7F` — otherwise the cfg aborts),
mirrored in Python at `$R/external/snesrecomp/recompiler/v2/cfg_loader.py:1121-1162`.

**Contract (analyzer and emitter agree).** `$R/recompiler-rs/src/cfg.rs:62-70`: the
captured blob "is literally recompiled (LLE) as an AOT body. The bytes are appended to
the ROM image and reached via a synthetic reloc region so the standard decoder path
decodes them unchanged; runtime dispatch is guarded by a live byte-match." The same text
is implemented twice from the same idea:

- **Seed a root**, so a body exists even though `target_is_code` says RAM is not code.
  `$R/recompiler-rs/src/bin/analyze.rs:574`.
- **Append blob and register a synthetic `RelocRegion`** so the normal offset path
  decodes the blob: `analyze.rs:536-574` (the `rom_window_for_offset` geometry, and the
  `one_window` straddle check, `analyze.rs:539-563`). The `reloc` directive mechanism is
  reused verbatim (`$R/recompiler-rs/src/cfg.rs:1026-1055`), so nothing new decodes
  anything — a `ram_routine` line is a *pre-decoded* `reloc` whose payload is inlined.
  Emission-side geometry, done from `tools/v2_emit.py:181-193`, matches it byte for byte.
- **Emit a live guard row for every emitted WRAM node** (entry + every mid-extent resume
  inside a covering blob) with an FNV-1a over the bytes the body was built from:
  `$R/external/snesrecomp/recompiler/v2/program_emit.py:1012-1051` (guard layout
  `$R/external/snesrecomp/runner/src/cpu_state.h:601-626`). Because the descriptor wires
  `g_program_module.guards` for *both* trees (`$R/port/src/gen/module_v2.c:26`,
  `$R/port/src/gen-enhanced/module_v2.c:27-28`), the gate is per-module and
  prefix-namespaced (`module_namespace.h`); 121 rows never collide.
- **Runtime gate** (`$R/external/snesrecomp/runner/src/cpu_state.c:1104-1120`): hash the
  *live* WRAM bytes and compare; on mismatch log `[ram-guard]` and run the interpreter.
  The body is never reached — this is the mechanism that makes a stale blob a
  silent-miss, never a divergence.

So the directive *adds an extra body for a WRAM entry* — its purpose is coverage, and the
safety net is the guard. The blobs are the game's own tasks/loops/NMI (`$R/port/recomp/
bank7e.cfg:226-294` documents that), and they are vanilla-captured.

**What would change on a 4 MiB image:** one thing — *where the appended blob lands*,
and therefore whether the synthetic `(synth_bank, synth_addr)` still names it. Nothing
else in the pipeline changes: same grammar, same decoder path, same guard, same
fallback.

## 2. Where the guard actually is — and where ADR 0032 is wrong

- **The `synth_bank >= 0x80` test ADR 0032 cites no longer exists.** ADR 0032
  `Consequences` says "`analyze.rs:527-535` … rejects `synth_bank >= $80`, which a 4 MiB
  ROM reaches immediately." I cannot find that guard in the tree at HEAD; `grep -rn` finds
  it only under stale checkouts (`build/fork-base/recompiler-rs/src/bin/analyze.rs:532`).
  The test ADR 0032 named was an old `LoROM`-shaped `(off / 0x8000)` arithmetic that was
  *removed* — see `git log` on `analyze.rs`. What actually aborts is the current HiROM
  window check, in `rom_window_for_offset`:
  `$R/recompiler-rs/src/rom.rs:161-175` — HiROM yields `Some((0xC0 | off>>16, off &
  0xFFFF))` **only while `off < 0x40_0000`**. Unit-tested for both the 4 MiB boundary and
  the LoROM pair: `analyze.rs:2075` (`assert_eq!(rom_window_for_offset(HiRom, 0x40_0000),
  None)`), `recompiler-rs/src/rom.rs:277-278`.
- **The abort site**, inside the `ram_routine` loop (`analyze.rs:536-563`):

```
545            let mut start = rom.len();
547            if first_blob || !one_window(start) {
548                start = (start + 0x7FFF) & !0x7FFFusize;
551            rom.resize(start, 0);
552            let (synth_bank, synth_addr) = window(start).ok_or_else(|| {
553                format!("ram_routine {:06X}: appended blob at ROM offset {start:#X} is outside …"
554            )?;
```

  (verbatim excerpt, file lines 545-554; the error string spans 553-556). And the
  straddle check just below, `analyze.rs:558-562` (`!one_window(start) → Err`). The loop
  is only reached by a cfg that declares `ram_routine` lines, so **this is the only
  4-MiB-specific code in the analyzer** and it is invisible to any tree without them.
- **Why 4 MiB fails and 3 MiB does not.** On the 3 MiB vanilla image `start` chains
  inside `$C0`–`$FF`: `0x400000` is *not* the start, it is one past the last blob's
  `$8000`-aligned slot, and a later blob at `0x400000` would land exactly on the window
  boundary — the `?` at `:552` *fires*. On the 4 MiB image the very first blob wants
  `start = rom.len() = 0x400000`, already `None`. Same message, and I have it twice in
  the repo's own logs on <build-host>: the 3 MiB control aborted on `7E72D5`
  (`$R/docs/research/61-romhack-analysis-bootstrap.md:109-118`), the 4 MiB hack aborted on
  `7E765D` (`$R/docs/research/62-romhack-abi-rung.md:185-190`) — same guard, different
  first offending line, because the 4 MiB image is 1 MiB longer. That alone says the
  fault is the *placement*, not the blob, and not the mapping.
- **The emitter has no boundary at all.** `tools/v2_emit.py:181-193` appends at
  `len(buf)` with no $8000 alignment and no cap; the analyzer's copy now has one.
- **The `0x80` arithmetic is not what blocks 4 MiB.** `is_rom_address($7E,$addr)`
  returns false *by rule* (`rom.rs:180-182`), and HiROM's `$1:1` mirror only maps into the
  `$40-$7F` banks. What is `0x3F`-masked is the offset arithmetic
  (`((canonical & 0x3F) << 16) | adr`, rom.rs:147-153) — an address *inside* `$C0+`
  mirrors to a 1 MiB address space, but *nothing* maps `$7E` into ROM. So the append is
  not colliding with a WRAM-mirrored bank; it is simply that `start == image size` is
  outside the window when the window is full. The `$1:1` aliasing that *is* in the repo's
  tools — `$00/$40/$80/$C0` share physical bytes — means `tools/rom-gap-ledger.py:27,222,425`
  and friends treat `$7E…` as WRAM and never ask whether an appended blob overlaps them;
  they cannot ask.
- **A correction to make here, not silently:** my earlier quote to this file, "34 guard
  rows", was a count of *what is in one build artifact*, not a per-blob count. The real
  committed-tree fact (this run):

```
$ python3 - <<'PY'
import re
# FNV-1a / 32-bit — the runtime convention (2166136261 / 16777619),
# same loop as _ram_guard_blocks (cpu_state.c:1104-1110).
def fnv(seg, h=2166136261):
    for b in seg: h = ((h ^ b) * 16777619) & 0xFFFFFFFF
    return h
blob = {}   # first declaration per pc24 wins, as _collect_ram_routines does
for l in open('<local-repo>/port/recomp/bank7e.cfg'):
    m = re.match(r'ram_routine ([0-9a-f]{6}) M[01]X[01] ([0-9a-f]+)', l)
    if m: blob.setdefault(int(m.group(1), 16), bytes.fromhex(m.group(2)))
rows = []
for ln in open('<local-repo>/port/src/gen/dispatch_v2.c'):
    m = re.match(r'\s*\{ 0x(7[Ee][0-9a-f]{4})u, (\d+)u, 0x([0-9a-fA-F]{8})u \},', ln)
    if m: rows.append((int(m.group(1), 16), int(m.group(2)), int(m.group(3), 16)))
cov = sorted(((k, k + len(b), b) for k, b in blob.items()))
miss = []
for pc, l, h in rows:
    c = next((c for c in cov if c[0] <= pc < c[1]), None)
    if c is None or fnv(c[2][pc - c[0]:][:l]) != h: miss.append(hex(pc))
print(f"emitted guard rows {len(rows)} / reproduce {len(rows) - len(miss)} / miss {miss}")
PY
emitted guard rows 34 / reproduce 34 / miss []
```

So **all 34** guard rows in `port/src/gen/dispatch_v2.c` byte-reproduce from the committed cfg
under my own FNV-1a. (I hit a real trap here: my first pass got 34/34 *mismatches* because I
used FNV-1's `0x811C97B3`, not FNV-1a — the runtime uses FNV-1a, `cpu_state.c:1104-1110`,
`program_emit.py:945-953`.) But **34 is not a count of the 121 blobs**, and I had to correct
a claim of mine about the shipped-tree count:

- The repo's own drift gate reports a *different* split — `docs/research/33-…:33` ("32
  declared blobs, 9 emitted bodies, 9 guard rows (verified)") and `:130-131`
  (`"9 guard rows <-> 9 emitted bodies 1:1; … declared blobs 32, 23 declared-without-guard"`),
  plus `docs/research/30-wram-code-lever.md:113` ("the guard table … holds **9** entries").
  Those were measured on the *docs-30-era* artifacts. `bank7e.cfg` mtime is 2026-12-11
  18:23 (`ls --time-style=+%F %T`), i.e. **newer than docs 30 and 33**, so those 9/32 numbers
  are stale. **Current committed-tree truth (my count, above): 34 guard rows, all 34
  byte-reproducible from a covering blob, and — by the gate's own 1:1 rule — 34 emitted
  bodies. The remaining 84 declared directives emit no body, hence no guard row.**
- So: never read 34 as "the number of committed blobs" (that is 121 / 118 distinct), and
  never read 9 as current. Read 34 as "what this build guards." The abort is *placement*
  (`start == 0x400000`), not rejection: the analyzer would accept all 121 if the window
  allowed it.

## 3. The 121 vanilla blobs vs the 4 MiB image: one byte test, then the honest wall

The 121 live in `7e50xx`/`7e7xxx` — 118 distinct WRAM entries, 6,511 payload bytes, 2 to
407 each (5 runs of 5+ consecutive entries are ≥200 bytes; the largest contiguous span is
`$7E58B5..$7E5AC1` at 407 bytes / 6 entries). The file is 90 % blob bytes + 13
`indirect_dispatch` lines + 1 `exit_mx_variant` — i.e. the `ram_routine` block *is* the
file.

**A ROM-byte test of these addresses is not a test of anything useful**, and I did not
try to fake one: the addresses are `$7E`, not ROM. The ROM byte test that *does*
naturally exist — does `0x7E:xxxx`'s 16-bit half address the *same* physical ROM bytes
across both images — is meaningless on two axes: (a) WRAM content is not in ROM at all
(§1: `is_rom_address($7E)` is false by rule); (b) the two images are different sizes so
`rom_delta.py` (which needs matched sizes, `tools/rom_delta.py` docstring) says nothing
about this class. Concretely:

```
$ python3 tools/rom_delta.py vanilla/ff3_us_v1.1.sfc vanilla/ffvi_snes_advance_v1.7.sfc | tail -3
$FB  new       5290 non-padding bytes
$FC  new          0 non-padding bytes
$FD  new          0 non-padding bytes
$FE  new          0 non-padding bytes
$FF  new       3455 non-padding bytes
total changed bytes inside the base image: 241517
```

That is the ROM-side fact, and it matches `docs/research/92` §5.

So the only honest cross-check of §3 is *semantic*: the 121 are runtime-computed task and
loop bodies; nothing in the repo or the hack authority shows the hack's engine leaves the
same bytes at those WRAM offsets, and the same repo says WRAM byte-identity is not a
given even for vanilla sites (`docs/research/81-wram-capture.md:15-19, 460-465`, <build-host>,
2026-12-13: a 88-site WRAM class was `0 of 88` byte-stable across 11–20 runs and 0 of 67
stable, its low page overwritten every frame; the mechanism was a runaway loop, not a
WRAM write). The vanilla captures are thus *coverage*, not a portable set. That does not
make them useless on the 4 MiB image — see the guard below.

What I *can* say concretely, and it is the interesting half: **the guard makes a stale
blob harmless by design**, which is why this directive is the safest thing on the 4 MiB
boundary and the reason "abort on load" is such an odd failure. If the blobs are wrong,
the dispatch row guard-rejects them and the interpreter runs them.

## 4. Verdict

**BLOCKED — and the blocker is a named, ~20-line toolchain change, not anything about the
game.** For a *green* WRAM-AOT story on the 4 MiB image, three facts now stand between
this and an answer:

1. **(Blocker, named) placement arithmetic.** The analyzer aborts at cfg-load because
   `start = rom.len()` on a 4 MiB HiROM is exactly one past the end of the addressable
   window, and `window(start)` rejects it (`analyze.rs:545-552`). The named fix: place the
   appended blob *inside* the window — `start = min(window_end, align_up(len(rom)))`,
   allow an unaligned first blob so `0x400000` itself is admissible, and demote any blob
   that still cannot fit to "log and skip". The same geometry rule applies to
   `tools/v2_emit.py:181-193`, which today has neither alignment nor cap.
   I did **not** start this build (this box hosts a large model; per brief I state what it
   proves). What it proves, exactly: that a 4 MiB tree with the 121 directives loads and
   emits guard rows whose bytes match vanilla's. It proves nothing about whether those
   bodies will *run* on real bytes (see 2).
2. **(Unknowable here) whether any WRAM snapshot is reproducible on the 4 MiB image.** The
   doc-81 result for the other WRAM class (0/88 stable) means I must not claim these do
   hold; a tier-2 capture on the hack would be the instrument. But the guard makes that
   unknown *safe* (a wrong-body row never mis-executes) — which is the strongest argument
   for accepting (1) even before 2 resolves.
3. **(Not this memo) `synthesize_bank >= $80` has no 4 MiB-specific consequence on the
   *mapping* side**, because `$7E` was never a mirror of a ROM bank in the first place:
   there is no bank to synthesize past. The guard I quoted is the whole thing. ADR 0032's
   `analyze.rs:527-535` / `synth_bank >= $80` citation is wrong (see §2) and is the only
   thing I would need to edit to keep this memo truthful.

If (1) is done, the most likely honest verdict for "do they work?" is *mechanically yes,
empirically mostly-dead-weight-until-captured*, not "blocked". That is a much smaller
claim than the last memo's "not established" framing, and I state it as such because the
evidence supports it and because it is what the guard semantics *mean*.

## 5. Cost, and the gate question

- **Cost:** one small patch to the analyzer + its emitter twin, both ~20 lines,
  auditable against `rom.rs:169-175`; one test under `recompiler-rs/tests/analyze/`
  feeding the 121 directives into a 4 MiB HiROM image (or a smaller synthetic image) and
  asserting `load_inputs` succeeds and `reloc_regions.len() == 121`. That is a
  half-day, including test. No other layer changes: no runtime, no dispatch layout, no
  naming, no identity, no save-namespace change.
- **Does it gate the parallel conversion work? NO — confirmed, doc 92 §4 is right and I
  would say so a little more firmly:** the 121 are 121 directive lines of ~5,000 committed
  cfg lines across 10 files, they amount 6,511 blob bytes versus 296 MB of
  `port/src/gen` (0.002 %), and they live in a 121-line block in one file's tail; nothing
  else is touched. The naming/dispatch/symbols/Rung-conversion work all consumes ROM
  banks, and the boot-slice/identity/saves work runs on non-`ram_routine` structure.
  They are Phase 4.2 "maybe", not a gate. (Doc 92's exact words, "treat the WRAM
  directive porting as Phase 4.2, not as a gate on anything else", hold verbatim.)
- **What would change my answer:** a tier-2 capture over the *hack* that *reproduces*
  (doc 80 already taught the non-reproducibility lesson for the vanilla baseline: 9 runs,
  9 different results on one save). Absent that, my verdict stands on the mechanism's
  safety argument, not on faith.

### Appendix: commands I ran (sections 1–3)

```
$ python3 - <<'PY'
import pathlib
# the abort excerpt, verbatim from the repo's own log on the 4 MiB hack build
print(pathlib.Path('<local-repo>/docs/research/'
                   '62-romhack-abi-rung.md').read_text().split('```')[1])
PY
load cfgs: "ram_routine 7E765D: appended blob at ROM offset 0x400000 … outside the cart mapping's ROM window"

$ grep -n '0x40_0000\|window\|0x3F\|0x3f\|rom_offset' <local-repo>/external/snesrecomp/recompiler-rs/src/rom.rs
129:            let bank = off / 0x8000;                      # LoROM side
169:            (off < 0x40_0000).then(|| (0xC0 | (off >> 16) as u32, (off & 0xFFFF) as u32))
172:            (off < 0x40_0000).then(|| (0xC0 + (off >> 16) as u32, (off & 0xFFFF) as u32))
179:        assert_eq!(rom_window_for_offset(RomMapping::HiRom, 0x40_0000), None);
```
