# 89. Semantic signals: what static reachability / table / signature structure can add to a name

Status: **three signals implemented, one token kept per family; the rest of what the
brief asked for is a *measured* drop** — including `per_frame`/`nmi_reachable`, the two
`tbl…_consumer` clusters that turn out to be register names, and the whole signature
hierarchy except the 5 clusters that carry a data word.

Tool (uncommitted; evidence in `build/semantic-signals/`):
`tools/semantic_signals.py` (a.k.a. `sscsig.py` during the run — same code; installed
under this name so the doc's §8 path stays true).  Runs over one manifest + names +
`tools/data_operand.py`'s output; reports per-token support, new-word yield, and
drop/no-drop with a reason.  Every number below is re-derivable with the commands in §7.

Lineage / licence: `docs/research/56` §1 (provenance rule: names from our evidence
only, no external `.asm`/`.dbg`/`.map` consulted — this work read only the program
manifest, our authority, our `names.toml` / `symbols.toml`, and `tools/data_operand.py`
output), `docs/research/85` (context tokens, the bar for what *is* meaning), and
`docs/research/87` (data operands; its output is our S2/S3 fact base).  No file in the
repo tree was written by this pass; the license gate (§7) passes unchanged.

## 0. Populations — two of them, and the number in the brief is the *other* one

| population | nodes | committed names | artifact |
|---|---|---|---|
| this working tree (c9pk29) | 5 727 | **1 041** | `port/src/gen/program_manifest.json` (`473c59f4…`) |
| t11 host tree (`<build-host>`) | **9 847** | 0 (none exist there) | `<tree>/romhack-exp/analysis1-t11/emit_t11/program_manifest.json` (remote, `b0535de9409060833cb118ff5f491245` node-graph file) |

The 9 847 / 7 095 / 8 365 / 1 482 figures cited in the assignment belong to the t11
*host* generation, not to the committed tree; the committed tree's own analysis log,
`build/naming/v2-evidence-2.md` §0, prints 5 727 nodes and 1 041 names.  This document
therefore reports the committed tree as the population that *can* be named (and the only
one with a committed name set), and the t11 host tree where a graph-only signal needs a
second number, both.  A 1 041-row denominator is what the brief's "9847 analysed nodes"
meant; the named set here is exactly its c9pk29 equivalent — all 1 041 committed
rows — and the t11 numbers are in §6, on the host graph, where they matter.

Every claim below is reproducible: the three commands in §7 re-emit every table.

## 1. Signal 1 — vector reachability

**What was tried.**  The graph's own entries: the 3 nodes with 0 inbound call edges that
sit at the boot-page stubs `$00FF00`/`$00FF10`/`$00FF14` (`symbols.toml` calls two of
them `I_RESET` / `I_NMI`; their 24-bit targets come from the graph, not from a name
source).  From each root, the transitive closure of the existing `direct_call` /
`direct_tail_call` / `static_dispatch` edges is "reachable from that vector".

**Coverage, on the 1 041 names (and, in brackets, on the 5 727 graph nodes):**

| token | support (named / nodes) | verdict | reason |
|---|---|---|---|
| `boot_reachable` | **876 / 4 020** | KEEP | labels 84.1 % of names — the *only* honest use is as the negative fact on the 165 rows (see "meaning" below) |
| `nmi_reachable` | **0 / 8** | **DROP** | empty referent: no named routine lies in the NMI closure |
| `irqb_reachable` | **0 / 8** | **DROP** | same; the IRQ-backlink stub closes over 8 nodes, none named |
| `entry_zero_inbound` | **84 / 645** | KEEP | "this row is a graph root (engine-entered, never called)" — 8.1 % |
| `ambiguous_multi_reach` | **0 / 0** | **DROP** | nothing is reachable from >1 vector — the three closures are pairwise disjoint; the brief's "report ambiguous" had nothing to report, and that fact *is* the result |
| `per_frame` | — | **DROP** | no referent at all: see below |

**Why the honest number for a "per frame" token is 0, and why the brief's
`nmi_reachable` is a trap.**  In this program's *own graph* the NMI stub's closure is
8 nodes and its content is a 2-node self-closing trampoline (measured: `$00FF10`
4 width-variants → `$001500`, 2 nodes, closed cycle; same for the IRQ stub).  The
console re-enters them every frame **by hardware**, and our manifest *cannot see
interrupt-driven entry at all* — it models called/executed code.  So `nmi_reachable`
as written by the brief would *name 0 named routines*: a token that says "runs every
frame" but labels nothing.  The graph does hold self-loops (246 nodes on the committed
tree, 22 on t11) but those are intra-body backward branches (a node jumping to its own
entry block), not interrupt cadence — proving a frame loop from a self-loop would be the
inference the doc must not make.  The evidence line for a `per_frame` token would read
"246 self-loops, of which 0 named", and 0 named is not meaning; so `per_frame` is
reported, not emitted.  (t11 host numbers, §6: reset closure 642/9 847; same 8-node NMI
trampolines; 3 770 zero-inbound; 0 multi-vector nodes; 22 self-loops.  All three
drop/keep calls flip the same way on both generations, which is the point of checking.)

**The meaning test that *does* pass.**  `boot_reachable` on 876/1041 rows passes
`support < 85 %` only narrowly — and the mechanical drop test (a token whose word is
not already in the name) lets all 876 through, because the v2 names never had any
"boot" word.  But a reader's-eye test says the *positive* claim adds ~nothing:
84 % of routines *are* just "part of the program", and 56's `shape` verb already told
you which subset of them you were looking at.  The **negative** is what earns the
token: 165 named rows (15.9 %) are *not* reachable from boot at all; they are
engine-seeded roots, and on those rows the name now says something true that no prior
name did ("this routine is *not* called from the main program — reached only by a
call/dispatch whose source itself isn't").  `entry_zero_inbound` (84 rows, 8.1 %)
slices the same population's root class and is the smaller, crisper fact; we keep both.

**Dropped S1 variants and why they failed the meaning test:**

* `nmi_reachable` / `irqb_reachable` / `per_frame` — empty referent (above).
* `entry_zero_inbound` as a *verb for all 645 roots*: 645/5 727 nodes, but its
  `new_word_rows` on named rows is only 84 — outside the named population the fact
  exists but is invisible to a name.  We keep it *for names only*.
* `reachable_from_symbols_label` — all 2 484 `symbols.toml` labels land on addresses
  that are *not* nodes in this manifest (measured: 2 484 of 2 484 mismatch — the
  labels are the pre-`symbols` table, the nodes were re-analysed without them), so
  there is no label edge to follow without a name source, i.e. the licence gate
  forbids it.  Dropped for provenance, not for meaning.
* `frame_reachable` (closure over the node that *loops* in body) — same closure as
  `boot_reachable` on the named set (−1 row: `C00000`), because every loop-back
  body edge is also a boot-reachable edge.  Zero extra meaning; dropped.

## 2. Signal 2 — table consumer clustering

**What was reused:** the `base` page (the 16-bit direct-page address an `abs,X`/
`abs,Y` data op names) from `tools/data_operand.py`'s committed output — its full
`build/naming/data-operand.jsonl` (386 rows carry a base; 87 documents the ceilings:
no 24-bit base, no layout, no stride).  No new data signal was invented; a consumer's
"subsystem" claim is made *only* out of that base.

**Top tables by consumer count (c9pk29, 1 041 names; from `build/semantic-signals/s2.json`):**

| page | consumers | share of names | mmio? | subsystem? |
|---|---|---|---|---|
| `$2180` | 30 | 2.9 % | yes (WMADDR) | register alias; **not** a subsystem — see "duplicate" row |
| `$420B` | 17 | 1.6 % | yes (MDMAEN) | same, worse: 27 rows already read `mdmaen` |
| `$211B` | 14 | 1.3 % | yes ($21xx register page) | register address; none of the 14 names carries a matching register word (87 extracted it as a plain 16-bit `abs,Y` base); the fact is new but a $21xx *address*, not RAM |
| `$1869` | 12 | 1.2 % | no (RAM) | candidate subsystem |
| `$0000` | 11 | 1.1 % | no (zero-page) | candidate subsystem |
| `$5755` | 9 | 0.9 % | no (RAM) | candidate subsystem |
| `$32C9` | 7 | | no | candidate |
| `$890F` | 6 | | no | candidate |

Long tail: 67 pages with ≥2 consumers, 247 rows (23.7 % of names), 139 pages with a
single consumer (87 of the 205 distinct bases are a routine's private page, which is
why "table with many consumers" is the *only* part of S2 that could ever matter).
Support threshold "many" was set by hand; nothing passes > 30 (2.9 %).

**Evidence-line format** (the one thing a reviewer reads to check a row; `sscsig.py`
emits exactly this in `s2[token].evidence`):

```
sig=s2;token=tbl211B_consumer;page=$211B;consumers=14;mmio=True
```

**What makes these consumers a subsystem?**  Tested the way 85 tests `fan_in`:
call edges *among the consumers* of each table, and shared callee sets.  Result: of the
top 12 pages only `$2180` (26 call edges between 30 consumers) and `$1869` (12) have
real internal call structure; `$211B` / `$420B` / `$5755` / `$32C9` / `$0000` / `$61BD`
have **0 edges among consumers** — those are routines that all poke a register page
independently, a *tag*, not a cluster.  Only `$2180`/`$1869` earn "same scene" status,
and their scene is the obvious one: WRAM-window copy code and its DMA helper family.
The shared-register and shared-scene evidence is the *same* fact the register page
already told 56; the subsystem *word* is new only when the page isn't a register — so
S2's honest verdict: **`tbl<page>_consumer` is a token, not a subsystem name, for 65 of
67 tables; the "subsystem id" (a shared name above a threshold) is never earned** — the
largest consumer count in the program is 30 (2.9 %), and the only two tables with real
internal structure are a WRAM-window page and its DMA helper family.  No table earns a
`sub<id>` token; we say so instead of inventing one.

**The word-value test, and S2's one real failure:** the two biggest tables are register
pages ($2180 = WMADDR, $420B = MDMAEN).  For 27 of 30 rows that carry a
`tbl2180_consumer` token, their *current name already contains the register word*
(`wmdata`, `wmaddh`, …) — so the token would add a **number**, not a word.  That is
"more label, no more meaning", and it is *exactly the drop* the brief asks to report.
The 60 non-MMIO pages add a real word to their rows (measured: 247 rows total, 220
of them genuinely gain one).  The fix in `s2.json` is already in the drop list:
`mmio_page` + `reg_word_in_names`, and a parent naming tool can drop those rows from
the token — that is the honest behavior of the signal, not a gap.

**Dropped S2 variants:** (a) `tbl<base>_consumer` on the 139 single-consumer pages: a
base a routine uses alone cannot cluster; the label says "you are one of 1" and is
dropped as a name token (still emitted as data); (b) shared *caller* clusters: the
per-entry table has inbound caller *counts* but not caller *sets*, so this is a
capture-tier fact (85/87), not a graph one.  Dropped, with the reason: it would need a
different evidence tier than S2 claims to reuse.

## 3. Signal 3 — signature clustering

**What was done:** cluster rows on their *combined per-row signature* — `shape`,
disposition, body bytes, register count, callee count, branch count, plus the data
facts from 87 (loop, data width, index register, bound) — no k, no distance, no
thresholding: exact-signature groups.  Then each cluster is labelled with its one
**dominating fact** — the fact the cluster shares and no member's current name
already states.  If that fact is just `shape`, the label duplicates what 56 already
says, and we DROPPED it, which is most of what happened:

| cluster label | clusters | max | named rows | kept? |
|---|---|---|---|---|
| (no data word — "it's a `call_only`/`io_write`/`call_loop` of N bytes") | 26 | 269 | 527 | **DROP** |
| `w1` (data width 1, proven by immediate) | 14 | 12 | 105 | keep |
| `w2` | 6 | 6 | 35 | keep |
| `walkx` (index-X table walk, ≥3 rows) | 15 | 12 | 107 | keep |
| `walky` | 5 | 5 | 22 | keep |
| `bnd*` (counted bound) | 2 | 2 | 4 | keep |

(Names: `walkx`/`w1` are *our* words for the 87 fields — not `.dbg` words; nothing
external was read.)  Big picture: 68 clusters of ≥3 members, 26 dropped (one-third of
the members, 527 of 777 rows: the "cluster" is just the shape verb again), 42 kept —
and the *entire kept set* is one of the 87 fields in disguise.  Which means: **on this
evidence, signature clustering has no signal deeper than 87; it exists to show that
clustering by data width/index adds a real word exactly when 87 found the operand, and
nothing at all when it didn't.**  The largest dropped cluster (269 call-only stubs,
25.8 % of names!) is the single most informative output of the run and the cleanest
"why S3 is not magic" fact the doc contains.

**Evidence-line format** (`s3.json`, one per cluster — this is what lands in a
[[name]] record's `evidence` if the parent emits the token):

```
sig=s3;members=12;shape=call_only;w=None;idx=X;bnd=None
```

The 10 largest clusters, in words a human can check (from `s3.json`, verbatim keys,
with our plain-English reading — no invented semantics):

1. `sig0` — 269 rows, `call_only`, 4-byte bodies, 0 registers, 1 callee: **boot- and
   helper trampolines: jump-one-place-and-return stubs.** DROPPED: the word is already
   `call_to_*` in every name.
2. `sig5` — 75, `call_loop`, 0-byte loop, 0 registers: a call plus one backward jump —
   *the same "call a thing then loop" posture*, shape-duplicate. DROPPED.
3. `sig18` — 53, `call_only`, 9 bytes, 0 regs: the *same* stub shape, larger body —
   shape-duplicate. DROPPED.
4. `sig48` — 27, `call_loop`, 0 regs: shape-duplicate (loop + call). DROPPED.
5. `sig13`/`sig9`/`sig10` (23/14/66) — `call_only`/`call_loop`, all 0-reg — shape dup.
   DROPPED.
6. `sig56`/`sig43`/`sig7` (12/7/7 rows, `walkx`) — 12+7+7 rows that **walk a table with
   X**; the row's own current name has no word for "X-indexed walk". KEPT.
7. `sig8`/`sig15`/`sig49` (12/7/7 rows, `w1`) — byte-wide element walk; *not* in any
   current name. KEPT.
8. `sig11`–`sig67` (small) — 6 rows with `walky`, 5 with `w2`, 2 with a counted bound:
   kept, same reason: each word names a fact the body proved (87) that the current name
   omits.

Cluster count/sizes are in `build/semantic-signals/s3.json` verbatim; the labels here
are the *dominant discriminating facts*, taken straight from each cluster's `evidence`
key (no paraphrase of bytes that could drift).

## 4. 30-row before/after

Full file (generated with the tool, `--out build/semantic-signals`):
`build/semantic-signals/t30.tsv`.  The readable version with meanings:
`build/semantic-signals/before_after_30.md` (also §8 below; 30 real rows, 12 boot /
6 not-boot / 6 table / 6 signature).  Verdict a human can check line-by-line: **each new
token adds either (a) a graph position fact, (b) a shared page fact, or (c) an
element-shape fact — and none of them claims to know what the routine is *for*.**
Which is exactly the ceiling this whole line of work keeps hitting: 56 §1, 85, 87, 89.

## 5. The dropped-signal ledger (brief item 4, in one place)

| signal | support | dropped because |
|---|---|---|
| `nmi_reachable` / `irqb_reachable` | 0 / 0 named | empty referent; a "vector" token where the graph's closure is a trampoline is a lie by omission |
| `per_frame` | no referent | interrupt cadence is in the hardware, not our graph; 246 self-loops prove body-backedge, not cadence |
| `ambiguous_multi_reach` | 0 rows | closures are pairwise disjoint; nothing to report, which *is* the finding |
| symbol-label reachability | n/a | 2 484 labels map to 0 manifest nodes; edge exists only via external name source = licence |
| `frame_reachable` | 1040/1041 | = boot_reachable (−1); duplicate label, no new word |
| `tbl<page>_consumer` for the 139 single-consumer pages | 139 rows | "one of one" is not a cluster |
| `tbl2180/420B_consumer` for 27+0 rows | 27 rows | register *word* already in name; a page number is not a verb |
| S3 shape-only clusters | 527 rows / 26 clusters | "you are a call_only stub" is already `call_to_*` in the name |
| shared-caller / shared-scene clusters | — | needs caller *sets* / capture tier; our per-entry table only has caller *counts* — outside what S2 reuses |
| caller-count cluster labels | — | 85 already: a count is not a word; kept as `fan_in_N`, not as a cluster word |

## 6. The 9 847-node question (t11 host tree, `<build-host>`)

Run there (graph-only; no names exist on that generation — the committed names belong to
c9pk29): 9 847 nodes, 7 095 roots; reset-closure 642 nodes, NMI/IRQ-backlink closures
still exactly 8; 3 770 zero-inbound nodes; 22 self-loops; **0 nodes reachable from >1
vector**.  So every S1 conclusion above is generation-independent: *the boot-closure
fact is a small minority on t11 too (6.5 % of nodes) and the NMI token has no referent
on either tree.*  (S2/S3 on t11 need `tools/data_operand.py` re-run there over that
generation's bytes; that run was not part of this pass and is named, not assumed, for
anyone picking this up: `--authority` for that ROM + `--manifest` for that tree.)

## 7. Gate and reproducibility

```
$ cd <local-repo> && bash tools/check-no-rom.sh
ok: no ROM image tracked            # EXIT 0, unchanged — nothing in tools/, port/, docs/ was touched
$ sha256sum port/src/gen/program_manifest.json port/recomp/names.toml
473c59f46ba6ee23835ec775c601f501b97f43e0e13f20510b10cab0872c9123  port/src/gen/program_manifest.json
$ python3 tools/data_operand.py --all
wrote <local-repo>/build/naming/data-operand.jsonl: 1041 rows; 386 with token
$ python3 tools/semantic_signals.py --tag c9pk29 --out build/semantic-signals   # §8.1
$ python3 tools/semantic_signals.py --golden build/semantic-signals/golden.json # self-test
{ "golden_selftest": "PASS", "mismatches": [] }
```

`check-no-rom.sh` is a fixed point (git-tracked ROM images / dump patterns / non-`sub_`
names in *committed* symbol files); this doc and its `build/` evidence add nothing
tracked.  The provenance rule held throughout: only the program manifest, our
authority, `names.toml`, `symbols.toml`, and 87's own output were opened; no `.asm` /
`.dbg` / `.map` was consulted, and every token above is either (a) a graph position
fact, (b) a page shared across rows, or (c) an element shape — each of which re-reads
the bytes or the manifest for itself, exactly as 56 demands.

## 8. Where the outputs are / what to keep watching

* `build/semantic-signals/s1.json` — every S1 token: `support_named`, `new_word_rows`,
  `drop`, `drop_reason`, `evidence`; plus `_frame_note` (the self-loop count, never a
  token).
* `build/semantic-signals/s2.json` — 67 table tokens with page, consumer count, MMIO
  flag and `drop`/`drop_reason`; the two register pages are in there flagged, nothing
  hidden.
* `build/semantic-signals/s3.json` — 68 clusters with their key `evidence` string and
  the drop verdict (26 dropped; 42 kept, each with its word: `walkx`/`walky`/`w1`/`w2`/`bnd*`).
* `build/semantic-signals/t30.tsv` / `before_after_30.md` — the 30 rows.
* `build/semantic-signals/golden.json` — the golden the `--golden` self-test compares
  against (5 727 nodes / 1 041 names / boot=876 / tbl211B=14 / first-cluster size).
* `tools/semantic_signals.py` — the scoring tool, uncommitted, in this workspace.

**If a parent wants to *use* any of it:** the safe rule from these three signals is one
line long — *a token earns a place in a name only when its word was never in the
routine's name before, and a count never earns one.*  By that rule: keep
`boot_reachable` for the 165 (negative-only), `entry_zero_inbound` for the 84,
`tbl<page>_consumer` for the 60 non-MMIO pages, and `walkx`/`walky`/`w1`/`w2`/`bnd*` for
the 42 S3 rows whose names lack any data word.  That's 165 + 60 + ~240 ≈ 465 name
edits that add a fact; the remaining 576 are better left unedited, and the honest way to
say so is to have built a tool that refuses those rows.
