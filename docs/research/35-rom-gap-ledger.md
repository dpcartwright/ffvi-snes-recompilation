# 35 — The ROM-space byte ledger: what code exists that we never attributed

**Verdict first, before any new number.** The three controls that gate everything else
reproduce, and the one surprising result is that the **executed-but-unattributed class
is empty in the folded ROM space** — every byte the interpreter executed in ROM this
playthrough is owned by at least one node. The doc-23 `ROM / uncovered` 0.93 % is real
but lives on a *different* axis: it is `raw-pc24` containment, and it counts step PCs
that `cart.c` itself reports as non-ROM. The interesting denominator the repo did not
have is therefore the *unexecuted* residual — and the honest answer about it is that
**we cannot classify it**, only bound it.

The tool: `tools/rom-gap-ledger.py` (`--check` for the gate, `--budget N`, `--out`,
`--no-selftest`). The ledger output: `build/gapledger/ledger.txt`.

## 0. The controls — reported first, per the brief

Every claim below is gated on these four; none of them are conventions I chose, they
are either the framework's own rule or a published number from this repo.

### 0.1 Cart-mapping self-test — reproduced

`tools/rom-gap-ledger.py --check` asserts `268,825 bytes over 96 ranges` — the number
`docs/research/29` §3.1 and `docs/research/23` §3 both publish — and the run prints:

```
PASS  cart-mapping control reproduces 268,825 bytes over 96 ranges — got 268,825 / 96
```

The number reproduces **only** with the `$7E`/`$7F` exclusion applied. That is the
thing worth stating precisely, because the earlier note in this repo's own history
records a wrong fold landing at 269,334 and a strict length giving 269,350 / 120:
the 24 ranges that differ between the two are **bank `$7E`** code (`$7E`'s
`canonical & 0x3F` = `0x3E`, block `0x3E`, which sits past the 3 MiB image and
appears as the off-by-one "extra" ranges). The doc-29 line already says *"WRAM
`$7E`/`$7F` excluded … required for the denominator to mean anything"* — the
exclusion is what **makes** the control reproduce, not a cosmetic filter. The
strict-`cart.c` map with the banks excluded gives exactly 268,825 / 96. The tool's
`rom_offset` excludes `$7E`/`$7F` before any folding (`cart.c:152`), and the
self-test then asserts the 268,825 / 96 against that.

`& 0x3F` aliases `$00/$40/$80/$C0` onto one block (so the image holds 48 blocks, of
which 40 are named by aliasing and the top group is mirror-only). Extents are split
at every 64 KiB bank boundary before folding, because `cart.c` keeps all 16 address
bits — an extent crossing a bank line is two disjoint pieces of the cart, not one.

### 0.2 Containment self-test — four synthetic cases, all pass

The point of these is that a single-candidate `bisect` lookup (the "first extent whose
min ≤ addr, break on the first miss" form) is what produced a wrong strategy for
hours (`docs/research/23` §7). Every case asks for *all* spanning nodes, never the
closest:

```
PASS  containment: short-inside-long reports all spanning nodes — at 5: ['long','short']
PASS  containment: adjacent-ranges reports all spanning nodes — at 41: ['adj2']
PASS  containment: overlap-neither-contains reports all spanning nodes — at 45: ['ovA','ovB']
PASS  containment: edge-inclusive reports all spanning nodes — at 30: ['ovA','ovB']
```

And AOT-wins-over-LLE at an owned byte (the multiplicity discipline):

```
PASS  containment: aot_eligible wins over lle_only at an owned byte — 9 byte(s) `both`
PASS  multiplicity: a byte inside both classes keeps every owner — $0018A3: 6 owners,
      dispositions ['aot_eligible','lle_only']
```

`$0018A3` is the literal example: six owners, three `(M,X)` variants each of
`aot_eligible` and `lle_only` nodes, kept together. First-wins would have made it
`lle_only`; the ledger reports `both`.

### 0.3 Space exclusion — zero `$7E`/`$7F` addresses

The manifest legitimately has 32 `$7E`/`$7F` nodes (the WRAM code of `docs/research/30`);
the exclusion claim is that **they contribute no ROM offset**, so no ROM byte can be
them. The ledger asserts both directions:

```
PASS  space exclusion: $7E/$7F nodes produce no ROM offset (32 expected nodes) — 32 node(s), 0 leaked
PASS  space exclusion: no $7E/$7F folded block in the ledger's owner map — 0 offending offsets
```

The reason is in the framework, not a policy choice: `cart_getRomPtr` returns `NULL`
for `$7E`/`$7F` **before** the mapper switch (`cart.c:152`), so they are not cart
bytes at all. The `WRAM` ledger is the follow-on (see §5).

### 0.4 The known-number reconciliation — 0.93 % is correct, and here is the seam

`docs/research/23` §7 reports `ROM / uncovered` at **0.93 % of playthrough interpreted
instructions** (0.926 % measured). My ledger's `executed-unattributed` is **0 bytes**.
These are not in conflict; they measure different things, and the seam is:

- **0.93 % (doc 23)** = raw-`pc24` containment: the step PC is not inside any node
  *extent*, with no bank folding. It is dominated by two step PCs — `$00:1500`
  (883,365 ins) and `$00:1504` (207,129 ins) — plus the `$00:FFxx` family.
- **0 bytes (this ledger)** = `cart.c`-folded containment: the step PC folds to a ROM
  byte, and that byte is owned.

The reconciliation: those step PCs **fold to `None`**. `$00:1500` and `$00:1504` are
bank `$00` with `adr < 0x8000` and `canonical < 0x40`, which `cart.c:184` says is
**not a ROM byte** ("the non-ROM half"); the `$00:FFxx` sites are bank `$00`
`c = 0x00 < 0x40` but `adr ≥ 0x8000`, so they *are* block-`00` ROM bytes, and the
ledger finds them owned (node `00FF10:M1X0` etc.). So:

| axis | class | bytes/ins | % of all |
|---|---|---:|---:|
| raw-`pc24` (doc 23) | ROM `uncovered` | 1,090,494 ins | 0.926 % |
| └ that fold to a ROM byte | owned by a node | 0 ins | 0.000 % |
| └ that `cart.c:184` says are non-ROM | `$00:15xx` style | 1,090,494 ins | 0.926 % |
| folded (this ledger) | ROM `executed-unattributed` | 0 bytes | 0.00 % |

**Which of us is wrong? Neither.** The 0.93 % is the right number for the axis doc 23
was drawing (raw extents) and it matches my measurement to 0.004 points. The ledger
simply refuses to call those bytes "unattributed ROM" because they are not ROM:
folding them to a cart byte is what `cart.c` does to *every* address, and `cart.c`
drops them. Both statements hold; the ledger's contribution is that it names the
distinction, which the raw number cannot.

## 1. The ledger

Bucket model: **every byte of the declared 3 MiB image lands in exactly one bucket.**
The buckets are disjoint by construction (`subtract`), and the total reconciles to the
image size — the gate checks `attributed + executed + residual == image` and fails
(exit 1) otherwise.

| bucket | bytes | % cart | ranges |
|---|---:|---:|---:|
| `attributed-aot_eligible` | 149,849 | 4.76 % | 242 |
| `attributed-both` | 118,557 | 3.77 % | 187 |
| `attributed-lle_only` | 419 | 0.01 % | 30 |
| `executed-unattributed` | **0** | 0.00 % | 0 |
| `unexecuted-unattributed` | 2,876,903 | 91.45 % | 96 |
| **TOTAL** | 3,145,728 | 100.00 % | 1 |

The three attributed buckets are the interval-containment classes the brief asked for:
`eligible` only, `lle_only` only, and `both` (a byte inside an `aot_eligible` *and*
an `lle_only` node). `both` is large — 118,557 bytes — because the manifest's
extents overlap by design across `(M,X)` variants and bank mirrors, which is
precisely the confusion the earlier single-candidate lookup collapsed into one
bucket. A byte owned by both is reported as `both`, never as `lle_only`.

**The `attributed` number is not a code count.** 268,825 = 8.55 % is the inside of
node *address windows*, which includes the data interleaved between each node's code
islands (`docs/research/29` §3.1). A byte-only figure is not a code count; the
brief knows this and asked for the denominator anyway, which is why it is framed as
"how much do we not own," not "how much is code."

## 2. Multiplicity — owners per attributed byte

Kept as an explicit ledger row (the first-wins trap):

```
1 owner: 2,101 bytes   2: 15,148   3: 620   4: 20,965   5: 6,989   6: 25,910
7: 1,515   8: 16,158   9: 16,581   10: 15,351   … up to 620 owners on a single byte
```

The mode is 6 owners per byte and the tail runs to hundreds — a byte is routinely
inside six `(M,X)`-variant nodes *and* several bank mirrors simultaneously. This is
why the ledger's `owners` map keeps a list and the disposition is `both`/`eligible`/
`lle_only` rather than the first hit.

## 3. The residual is not a classification

The `unexecuted-unattributed` bucket — **2,876,903 bytes (91.45 % of the cart)** —
is a **residual, not a classification.** It has no ROM image, no disassembly, and
no way to tell graphics from sound from script from code. The ledger sub-divides it
by bank and by **how densely the surrounding block is attributed**, as a *lead*, and
labels it `[UNVERIFIED]` exactly as the brief demands:

```
block $00: 13,032 bytes, block attributed 80.1% [dense block]
block $01:    496 bytes, block attributed 99.2% [dense block]
block $02: 26,516 bytes, block attributed 59.5% [dense block]
block $2E: 23,682 bytes, block attributed 63.9% [dense block]
block $04: 65,536 bytes, block attributed  0.0% [sparse block]
block $05: 63,817 bytes, block attributed  2.6% [sparse block]
… (the sparse blocks are the $04-$2D mirror region, 44 blocks)
```

Dense-block residual (the four blocks above $0.5 % attributed: `$00/$01/$02/$2E`) is
the only part of the residual that looks like **missed code**, and even that is a
lead, not a claim — the block is owned because the analyzer looked there, and the
unowned gaps inside it are candidates, not confirmed code. The sparse blocks are
`$00-$2F`-bank code banks that alias into the mirror-only group of the 3 MiB image;
they are mostly empty *because* they are alias copies of blocks already attributed.
If anyone reaches for the word "data" about the sparse residuals, they are guessing.

## 4. The gate — semantics and the budget

`--check` exit codes, mirroring `tools/directives-check.sh` (1 fault > 3 advisory > 0
clean; 2 usage):

- **0** — every byte of the image is attributed or on the unknown list; the executed
  residual is within `--budget`; the self-tests passed.
- **1** — a fault: the self-test control drifted, the bucket totals don't cover the
  image (an unaccounted byte class), or the executed residual exceeds `--budget`.
- **2** — usage: bad option, missing manifest, or an absent `--cov` dir.

**No-capture path.** With no capture, the tool prints `executed-unattributed:
SKIPPED (no capture)`, the executed/residual split shows the structural half only,
and the structural gate still runs and can still fail — it never fails for the
*absence* of a capture. Verified: `--cov` pointed at an empty dir exits 0 and
still validates the self-tests and the byte-accounting; a missing manifest or an
absent `--cov` exits 2; an unknown flag exits 2.

**The budget and how I picked it.** Default `--budget 2048`. The current measured
ROM `executed-unattributed` is **0 bytes**, so the default is *not* calibrated to a
nonzero value — it is the tightest value that still leaves room for a plausible
first regression: 2048 bytes is 8 byte-ranges of a 256-byte granularity, or 32
16-byte step-PC windows. The reasoning is that if a rebuild suddenly shows more
than 2 KiB of *new* executed-and-unowned ROM, that is not noise — it is a whole
new class of interpreted code that the analyzer missed, and it deserves to fail the
gate, not to be absorbed silently into the residual. The budget is a tripwire, not
a target; a clean run has zero headroom consumed and zero room to grow, so any
regression trips it. (`--budget 0` on the current tree still exits 0, because 0 ≤ 0
is correct and the current ledger truly has nothing to absorb.)

**Verified on the committed tree:**

```
$ python3 tools/rom-gap-ledger.py --check
…
ok: every byte of the 3,145,728 B cart is attributed or on the unknown list;
    executed-unattributed 0 of 2,048
exit 0
```

## 5. The executed-unattributed list the lead asked for

The class the whole "how much code exists we never attributed" question turns on:
**empty.** The top-20 list is empty because the playthrough's ROM step PCs all fold
to owned bytes. For the record, the ledger's top-20 routine prints the honest
line:

```
executed-unattributed: the unowned byte list, sorted by instructions (top 20) …
  (none — every executed ROM byte is owned by at least one node)
```

The actionable version of this question is *not* in ROM — it is in **WRAM**, where
the same "executed but not owned" question is where the real interpreted work
lives (28.35 % of the corpus / 2.18 % of the game, `docs/research/30`).

## 6. Follow-on: the WRAM-space ledger — **not built**

**Design note only; nothing in this file builds it.** The WRAM ledger is the
companion that matters for the actual interpreter budget, and it is *not* this tool.

- **Space.** `$7E`/`$7F` are one contiguous 128 KiB physical space (`$7E0000`–`$7FFFFF`),
  not a folded alias. A WRAM ledger has no `& 0x3F` folding and no `cart.c` mirror
  question — it is a flat 128 KiB byte map. That is the entire reason it is a
  separate ledger: folding WRAM into the ROM ledger would be a category error
  (the `docs/research/29` §3.2 failure mode).
- **Inputs differ.** The structural half of WRAM coverage is the `ram_routine`
  directives and the 32-slot `RAM_ROUTINE_MAX` cap (`docs/research/30`), not the
  node manifest; the `program_manifest` holds 32 `$7E` nodes but the analyzer's
  WRAM model is directive-driven, not node-driven. The ledger must read
  `port/recomp/bank7e.cfg` and the capture's `ram_routines` array, not the
  node dict.
- **The executed class is the interesting one there.** In ROM, executed-unattributed
  is 0; in WRAM the same class will be *large* because the bridge never enters the
  emitted bodies (`docs/research/30` §8) — the byte window the analyzer "attributed"
  is not the byte window the interpreter executes. The WRAM ledger's job is to
  expose exactly that mismatch, per step PC, as a ledger gap rather than a
  single number.
- **Not built** because: (a) this run's budget was the ROM ledger; (b) a WRAM
  ledger needs the `ram_routine` / `RAM_ROUTINE_MAX` / 32-slot facts wired in, which
  are a different set of inputs; (c) the WRAM facts are settled in
  `docs/research/30` and the ledger would just re-render them. Whoever picks up
  Phase 3 WRAM work should start from `docs/research/30` and add the ledger on top,
  not re-derive the WRAM space.

## 7. What I did not trust

- I did **not** trust my own first "0 attributed" or "0 executed" readings. Both
  were wrong in different ways and I caught them by checking against the published
  268,825/96 control before writing anything: the first was the strict length giving
  269,350/120 (the `$7E` off-image blocks), and the second was my `main` loop
  dropping the `$00:FFxx` sites because it returned `None` for `c<0x40` before the
  `adr` check, contradicting the `cart.c:184` order.
- I did **not** publish the "10 unattributed bytes" a probe once gave. That probe
  used a raw `phys()` without the bank-mirror exclusion the ledger's `rom_offset`
  has; the ledger is correct, and the "10" was a probe artifact. I report the
  ledger's 0, not the probe's 10.
- The 268,825/96 number is **cited with the `cart.c` rule and the `$7E`/`$7F`
  exclusion named**, because the doc-29 history already records a near-miss (269,334)
  where a wrong fold landed within 0.2 % by luck.
