# 29 — Review of `weisserw/romatlas`: is anything here useful to us?

Numbered 29 by project instruction (27 and 28 were claimed by other agents while this
was being written; see `27-c30000-demand-edges.md`, `28-c3var-private-generation.md`).

**Verdict: steal the accounting *invariant* and the agent-stopping discipline;
import none of their code.**

ROMAtlas (tree `e743baafee396df9e74e5746fd39f4acb27b72d8`, 11 304 files — 10 453 are
published `atlas/` artifacts, 497 vendored emulators, **21 Rust files** in
`crates/romatlas-{core,map,disasm,agent,cli,analysis,snes,gb,nes,sms,genesis,pce}`
plus 104 Python scripts) is a Rust workspace for AI-agent-driven **disassembly →
high-level-Rust porting** of 8/16-bit carts, with an MIT port runtime and pinned
external assemblers as build tools. I read the SNES-relevant subset; I ran nothing
of theirs — no `setup.sh`, no build, no process.

Their disassembly loop is three sequential agent phases (*disassemble*,
*commenter*, *redirect*) under a hand-written `goal.md` coordinator in a per-ROM
workspace, terminating on "BLOCKED" (no leads) or 100 %.

---

## 1. What it actually is — implementation-cited, not README-claimed

1. **The map is a flat, non-overlapping physical-range list over the whole file —
   no bank/segment tree, no code/data substructure.** Fields
   `format`/`version`/`image_sha256`/`image_size`/`regions[]`/`next_id`, each region
   `{id, offset, length, kind, provenance, confidence, label, comment, evidence,
   views[]}` (`crates/romatlas-snes/src/mapping.rs:47-62`; region struct `:25-45`),
   and the kind vocabulary is six flat values `Code/Data/Text/Padding/Image/Unknown`
   (`crates/romatlas-core/src/lib.rs:16-23`).
2. **The invariant is losslessness + completeness of *attribution*, and it is a
   precondition to publishing** — not a report card. `Mapping::validate` enforces
   range order, non-overlap, label uniqueness, region cap (100 000), and that every
   `Code` region decodes end-to-end under its declared views (`mapping.rs:91-150`);
   `DisassemblyBackend::generate` assembles via Asar and publishes only after a
   byte-identical rebuild (`disassembly.rs:61-93`); `verify` re-assembles fresh
   every time (`disassembly.rs:95-104`). `Mapping::unknown()` returns the
   attributed complement — the unattributed ledger — in ~20 lines (`mapping.rs:173-193`).
3. **The map is not a code map and not a node map.** Nothing records which routine a
   range belongs to, which it is a tail of, or its return contract. The unit is "a
   byte range with one ASCII label" (`mapping.rs:195-200`). The 65816 decoder is
   stateful — `Context{e,m,x,carry,db,direct_page}` (`decode.rs:6-13`) — but the
   map only carries `cpu_address: u32` and ≤16 views per region, so `(pc24, M/X)`
   variants are invisible to the map (`mapping.rs:12-19`, `:134`).
4. **Bank mirrors are folded away, not modelled.** `mirror_offset` + the
   `translate` branches reduce `$C0`↔`$40` to canonical backing bytes
   (`image.rs:124-168` and `:217-223`), and `canonical_cpu` bakes in one specific
   HiROM/LoROM mapping (`image.rs:172-184`). There is **no ExHiROM and no
   ExHiROM-scale support** — the image gate is `0x8000..=0x400_200` bytes
   (`image.rs:41-47`), and FF VI's post-hack 4 MiB ExHiROM would be outside it.
5. **The one genuinely good idea here:** SPC-in-ROM code is modeled as *storage* vs
   *execution* — `uploaded: true` with an ARAM/WRAM execution view and the
   storage offset kept separate (`mapping.rs:12-19`, `docs/snes.md:198-201`). That
   is exactly our WRAM-executed-code problem (28.35 % of interpreted instructions,
   README "Next" row 4) and our `cpu_aot_resume_fn` refuses `$7E`/`$7F` outright.
   Their *representation* of the problem is worth copying; their machinery for it
   is 5 lines of map data.
6. **`romatlas-port` is an MIT native-runtime for *re-implemented* games**
   (`crates/romatlas-port/src/{browser,saves,settings}.rs`, `docs/porting.md`) —
   a different product from ours; nothing transfers.
7. **CI is a single job** (`ci.yml`): fmt, clippy `-D`, cargo test, plus Python
   regression scripts for each platform — no `verify`/`fidelity` loop in a tight
   cycle. Their harness is thinner than ours; ours is the thing that has caught
   every one of our own mistakes this week, so no advice here.
8. **Everything in the README's "promises" that I checked in the code, I list in
   §2; the ones that are NOT backed, I say so loudly.**

---

## 2. Verdict table against our open problems

| # | Our problem | Verdict | Reason (with file:line) |
|---|---|---|---|
| (1) | **32 % of interpreted work at addresses no extent covers** | **idea only, not the code** | Their `analysis.discover`/`analysis.pointers` are bounded static traversals producing *candidates*, and they explicitly "do not classify candidates just to create leads" (`scripts/workflow-template/redirect.txt:148`). Their `Mapping::unknown()` gives the ledger but over a flat byte model, not a node model. They have no code that finds undiscovered code. |
| (2) | **19 % blocked by conservative analysis** | **not applicable** | No node, variant, or width-contract vocabulary exists at all. `mapping.rs` has no field that could hold `structural_poison`/`authority_conflict`/`truncated_call_continuation`. |
| (3) | **No honest denominator for total ROM code** | **idea only — the invariant, and the fact that publishing is gated on it** | See §3. They have no number, formula, or published result for any cart; their honest line is "an archive can honestly retain unknown regions ... it does not thereby establish whole-ROM classification completion" (`docs/snes.md:228-229`). What they have is *that the number is computable at all* because every byte has an attributed kind or an explicit unknown entry — and that publishing a map requires it. |
| (4) | **Build-input directives drift silently** | **idea only — the invariant, not the code** | The map is **identity-bound**: `image_sha256` must equal the image it's validated against (`mapping.rs:96-99`), and `run.py` re-hashes the ROM on *every* command including `serve` (`scripts/disassemble.py:371-376`), so a stale map cannot be used by accident. The checkpoint runner re-derives verification (`validate → generate → verify` → `analysis/<name>-verification.json`, `disassemble.py:399-412`) rather than trusting a cached pass. That is the pattern `tools/directives-check.sh` has to be. |
| (W) | **WASM / determinism / bit-identity** | **not applicable** | Their WASM story is a Rust port that re-implements the game (`crates/romatlas-port/src/browser.rs`, `docs/porting.md`), not a bit-identical compile of the original code. No state-hash or pixel-hash discipline exists anywhere in their tree. |

---

## 3. Deep dive — the byte-accounting invariant, and what it actually measures for us

### 3.1 Their model, measured on our manifest

We do not have to take their word for the size of their model: our committed
manifest (`build/cov/program_manifest.json`, the 2026-12-02 clean-tree state,
13 140 nodes) *is* a map in a finer model, so I projected it through their flat
byte-range model to see what their map would hold for FF VI:

| projection | value |
|---|---|
| nodes in the 15:14 reanchor manifest (`port/src/gen/program_manifest.json`) | 13 820 (6 873 roots) |
| distinct `(entry, extent)` records (raw `pc24`) | 10 704 |
| distinct `(min_pc24, max_pc24)` ranges (raw `pc24`) | 10 831 |
| **distinct physical bytes covered by any node extent** (`cart.c:186` rule) | **268 825 = 8.55 % of the 3 MiB cart** |
| distinct physical byte ranges after merging (contiguous) | 96 |

The framework's own HiROM mapping settles the byte-identity question.
`external/snesrecomp/runner/src/snes/cart.c:182-187`:

```c
case CART_HIROM: {
  uint8_t canonical = bank & 0x7f;
  if (adr < 0x8000 && canonical < 0x40) return NULL;
  off = ((uint32_t)(canonical & 0x3f) << 16) | adr;
```

The **canonical physical byte** is `((bank & 0x7F) & 0x3F) << 16 | (adr & 0xFFFF)`, and the
non-ROM half (`adr < 0x8000 && canonical < 0x40`) returns `NULL`. Two consequences for any
byte-count of attributed work:

1. `& 0x3F` **aliases banks `$00`, `$40`, `$80`, `$C0` to the same physical block.** Any
   count that keeps `$00-$3F` distinct from `$40-$7F` (and from the `$80`/`$C0` mirrors)
   double-counts — which is why the earlier `bank & 0x3F`-only fold here was inflated.
   The runtime's own rule is the only honest one.
2. `adr` keeps all 16 bits, so `& 0xFFFF` is the offset *within* the (already 64 KiB-aliased)
   block — not the physical byte width.

I projected the 15:14 manifest under that rule — WRAM `$7E/$7F` excluded (RAM, not cart;
32 nodes, ~525 bytes, immaterial to the total but the exclusion is what makes the
denominator meaningful) and offsets folded modulo the 3 MiB ROM. **268 825 bytes = 8.55 %,
96 ranges.** The `$7E`/`$7F` exclusion matters for the *ledger*, not for this total: 28 %
of our interpreted work is WRAM-executed code (`README.md` "Next" row 4), so a real ledger
must track it in its own space, not fold it into the ROM byte count.

My first projection, taken on a different artifact (`build/cov/program_manifest.json`,
13 140 nodes / 6 839 roots — a 2026-12-02 tree, *not* the one that reproduces 2.2640 %),
and with a low15 offset and a `bank & 0x3F`-only fold, landed at **269 334 (8.57 %)** —
0.2 % off the framework's rule because two wrong rules cancel: the low15 mask collapses
two independent 32 KiB pages into one, and the `& 0x3F`-only fold keeps the `$80`/`$C0`
mirrors distinct from `$00`/`$40`. Both the number and the reason are recorded here so a
reader who reaches for the simpler projection understands why it is off.

**Both numbers are upper bounds, not coverage.** An extent's `min..max` straddles the
data interleaved between its code islands, so the byte count is how much is *inside* a
node's address window, not how much is code. And neither number is the fraction of the
cartridge that is code — that denominator needs a code/data classification of *every*
byte, which is what `docs/research/23` §3 says we do not have. A byte-only figure
(even the framework's) is *not* a code count.

**Does their map give us the denominator problem (3) asks for? No, and it never could.**
Their flat map is the same kind of byte-attribution ledger as ours, just coarser — it
loses the node *disposition* (the four causes in `docs/research/23` §4), the
`(pc24, M/X)` variant, and the node *entry* from the range it covers. The only thing in
their model that our accounting does not already have is *that they enforce the ledger*:
every byte either has an attributed kind *with a recorded justification* or is on an
explicit unknown ledger, and the map cannot be published (or `generate`d) unless both
hold and the rebuild is byte-identical. That is a *precondition* on publishing, not a
report — and we have the dispositions and reasons but no unknown ledger and no gate
that makes the two exhaustive.

### 3.2 What adopting just the *accounting* would cost

Two things, and only two:

1. **An `unknown` ledger in the manifest** — one row per unattributed byte range,
   plus the rule that a node's extent is *exactly* its own bytes and the complement
   of all extents is the ledger. Cheap: a key over a sorted byte list, a few
   thousand rows.

   The ledger must be **scoped to a physical space, not a global range list**, and
   the cart is only one of them. **`$7E`/`$7F`-executed code is the case that makes
   this non-negotiable.** `cart.c:182-187` maps WRAM banks to *no* ROM bytes, so
   `cart.c:186`'s offset cannot be applied to them at all; and about 2 000 addressed
   sites in our captures execute out of work RAM — the single largest block of
   executed code we have, which is why it sits in its own row of the `README.md`
   "Next" table. Any ledger that folds RAM-executed code into a ROM byte count
   will either double-count (the same logical byte reached through the ROM mirror
   and through RAM) or silently drop it (the `cart.c` rule returns `NULL`). The
   rule has to be: **a ledger row belongs to exactly one space — ROM, or WRAM —
   and is checked against that space's snapshot; a node with a WRAM view is not
   part of the cart's byte coverage, and the 8.55 % above deliberately says so by
   excluding it.** A future implementer who merges the two spaces "for tidiness"
   undoes the one thing that makes the number honest.
2. **A `check-no-gap` step** in `tools/directives-check.sh` and `aot-trial.sh`
   that asserts (a) the sum of extents + the ledger = the address space, and
   (b) no extent overlaps another *without* a declared reason. Our current
   10 831 distinct extents over 268 825 physical bytes are *overlapping by design*
   (most bytes are covered by several entries' extents, since `min..max` of one
   entry is not the extent of its neighbour); a flat map cannot represent
   that, but our node model can and the *gate* is what's missing.

The cost of *not* adopting their format: we keep our manifest. The cost of
adopting their format: we'd have to translate every node back into a flat byte
list, losing the variant and reason fields we just spent four weeks learning
to value.

---

## 4. Deep dive — agent-workflow engineering, compared honestly

**They are better than us** in five concrete practices, each with the file that
demonstrates it:

1. **Fixed-shape per-phase handoff** — `scripts/workflow-template/goal.md:17-19`
   (generated into each workspace): every phase's handoff must have
   *scope, checkpoint, verification, findings, unresolved questions, deferred
   work* and "link artifacts instead of copying logs". Our research notes are
   prose; their handoff is a row.
2. **Coordinator must inspect the worker's rejection review** —
   `scripts/workflow-template/evidence-policy.md:96-115` (the "Challenge a
   terminal decision" section, mirrored in `goal.md:123-129`): the worker's
   "no credible method remains" is explicitly not enough; the coordinator must
   check the decisive artifacts and the reasoning behind them. We do not have
   this.
3. **Explicit uncertainty artifact** — `scripts/disassemble.py:112` requires a
   durable record carrying "uncertainty and confirmation status" for the
   game/play research, and `scripts/archive.py:24` names
   `commentary/uncertainties.md` as a tracked editorial artifact. We keep
   uncertainty in prose; they keep it in a file.
4. **Identity binding at every access** — `disassemble.py:371-376` re-hashes
   the ROM on *every* command, including `serve`, so a stale workspace is
   caught before it can be used. Our `tools/directives-check.sh` does its
   best but only when run.
5. **`verification.json` as an *artifact*, not a claim** —
   `disassemble.py:399-412`: `run.py checkpoint` writes a `*-verification.json`
   per pass with `rom_sha256`, `map_sha256`, and a `verify` result.
   Our `aot-trial.sh` archives the manifest but the *byte-identical evidence*
   is asserted in prose.

**We are better than them** in the three things that actually keep us from
destroying ourselves:

- **Hard-fenced build paths** (we never touch `port/build-cosim/**`,
  `build/port-lle/**`, etc., and our subagent briefs forbid it). They do not
  have these paths at all; they have one `--out` and one `--generated` per
  command.
- **Memory budgets and kill-by-PID** (our `tools/memwatch.sh`, the
  "kill by PID only, never by name" rule learned after the 8-hour co-sim
  incident). Nothing in their workflow has a notion of machine load,
  because their unit of work is one ROM's `game.asm`, not a wide replay
  corpus on the same box.
- **Absolute paths in every subagent call** (learned after a cross-worktree
  write). Their scripts already use absolute paths; we were the one with the
  bug, and we fixed it.

**What is NOT better:** their CI (one job, no matrix, no `verify` in a tight
loop), their prompt budget policy (they explicitly note "no budget by
default"), their emulator harness (pinned jgenesis fork with GPLv3, which we
can't link).

---

## 5. Licence analysis

| Component | Licence | Vendorable into our repo? |
|---|---|---|
| Root `LICENSE` (Rust crates) | MIT | **No** — not because of compatibility, but because their model is wrong for us and their core crates have no code we want. |
| `vendor/jgenesis/**` | **GPL-3.0-or-later** | **No** — never. |
| `romatlas-port/**` | MIT | **No** — different product (re-implementation runtime). |
| `crates/romatlas-{core,map,disasm,agent,cli,analysis,snes,…}` | **MIT** | **Yes, technically, but pointless** — the code is wrong-model for us; the *schema* (the idea of the invariant) is what we want. |
| `atlas/**` | Published derived metadata (no ROM, no assets) | **No** — provenance and our own ROM-intake rule. |
| Asar 1.91 | **LGPL-3.0-or-later** | External build tool; we don't use Asar. |

`LICENSES.md` and `Cargo.lock` reveal no copyleft or non-commercial-restrictive
transitive surprises (the only non-MIT packages in the lockfile are the
vendored GPL/AGPL emulator cores). The only real risk is licensing *the whole
thing into a commercial product*, which we are not. **No code from this repo
needs to be vendored or re-implemented**; only the invariant and the practices
are worth copying, and those are not copyrightable code anyway.

---

## 6. Bottom line

1. **Worth stealing, not copying:** the byte-accounting *invariant* — every byte is
   either attributed with a recorded justification or sits on an explicit unknown
   ledger, and the map cannot be published unless both hold and the rebuild is
   byte-identical — and the agent-stopping discipline (fixed-shape handoffs,
   a coordinator that must inspect a worker's rejection review, an explicit
   uncertainties artifact).

2. **Not worth a line of code:** their analysis is a flat byte map, coarser in
   every dimension our problem lives in (no nodes, no variants, no exit/width
   contracts, no bit-identity), and their only vendorable pieces — the Rust
   crates and the `atlas/` tree — are the two we must not use under our
   PolyForm Noncommercial + no-ROM posture anyway.

3. **So:** read their prompts and map schema as a specification, then build our
   own unknown ledger on top of our manifest — which is the artifact
   `docs/research/23` §3 says we lack — rather than import any of their code,
   format, or tooling.
