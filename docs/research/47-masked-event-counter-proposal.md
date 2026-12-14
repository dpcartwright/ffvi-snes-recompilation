# 47. Proposal: a masked-range absorption counter for the co-sim gate

Status: **IMPLEMENTED AND MERGED upstream — this status line was stale until 2026-12-06.** The change
landed in the `snesrecomp` fork as `f2f3ff5` ("cosim: masked-range absorption ledger (docs/research/47)") plus
`cd546db`, and is present in the current pin: `external/snesrecomp/tools/snes_cosim.py` is **583** lines (this
note describes the 500-line pre-change file), with `parse_ram_mask` returning `(offsets, ranges)` at `:177`,
`_build_mask_ledger` at `:251`, the `SNES_COSIM_MASK_LEDGER` off-switch at `:257`, and all four hooks at
`:504`, `:527`, `:542`, `:570`. **Verification status:** the static and unit checks pass (35/35 unit,
10/10 fork); this note's own co-sim checks 3 and 4 — counter-off-vs-on log identity, and mask-omitted
byte-identity — have still **not** been run, so the pure-observability claim is argued, not measured. Bumping
`external.pins` and re-recording `port/gen.lock` for this change are likewise still outstanding if the pin is
to move past `e4239cf`.

The original text follows, kept as the specification the implementation was measured against.

---


## Why this exists

`docs/decisions/0030-ram-mask-gate-scope.md`, Decision point 2: *"A mask may never waive a class silently.
Masked-range divergences must be counted and printed with their byte ranges and frames, in every run's
output, so '2,000 events waived' is a number in the report rather than an inference from an absence."* The
ADR's own Consequences block records this as **not yet implemented** and estimates the ≥2,000 figure by
parsing dumps after the fact (`docs/research/39` §17).

Today the coordinator prints only **how many checkpoints** were masked and a throttled per-occurrence line:

- `masked_cps` (a list of checkpoint indices) is appended at `:430` and summarised at `:485-487` — a count,
  with no range and no frame;
- the per-occurrence `MASKED ram divergence at cp … (bytes: […])` line at `:431-434` prints the byte list for
  the **first 8 and every 500th** occurrence only.

So a long run's output says "N MASKED occurrences" but never *which range* absorbed them or *when the first
one was*. That is the gap decision 0030 point 2 names.

## Where the mask is applied today (verified against this revision)

`external/snesrecomp/tools/snes_cosim.py` is **500 lines** in this checkout, not the ~1300 the ticket
assumed. Read and confirmed:

| site | lines | what it does |
|---|---|---|
| `parse_ram_mask(spec)` | 177–189 | `'0x02FF,0x1F00-0x1F0F'` → a **set** of WRAM offsets. Range identity is destroyed here. |
| `ram_divergence_masked(a,b,keys,siga,sigb,mask)` | 192–210 | the **single choke point**. On a `ram`-only split it `dumpram`s both sides into `cosim_maskchk_A.bin` / `cosim_maskchk_B.bin` (`:201-205`, paths via `_host_path`), byte-diffs them (`:207-209`), returns `(all diffs inside mask, diffs)`. |
| CLI help / guard | 328–337 / 376–378 | `--ram-mask` requires `--compare`; `ram_mask` parsed at `:376`. |
| main-loop call + MASKED print | 426–435 | `ok_mask, offs = ram_divergence_masked(...)`; on success appends `cpa` and prints the throttled line. |
| transient-grace call | 450–451 | `masked_now, _offs = ram_divergence_masked(...)` — **the offsets are discarded**. |
| halt path | 463–470 | `report_divergence(...)` then the `halted at cp …` line, `return 1`. |
| run-end summary | 484–492 | folds `masked_cps` into the notes and prints `… — GATE PASS`. |

**Correction to the ticket's map:** `--ram-mask` is **never sent to the hosts** in this revision. The only
host I/O on the mask path is the already-existing `dumpram` at `:203-204`. There is no `1218-1246` block
that passes the mask to the guest; that describes a different revision. This matters because it makes the
"pure observability" property trivial (below).

## The change

### 1. Keep the ranges, don't just flatten them

```python
def parse_ram_mask(spec):
    """'0x02FF,0x1F00-0x1F0F' -> (offsets: set[int], ranges: list[tuple[int,int]]).

    ranges preserves the operator's order; a single byte token becomes (x, x)."""
    offsets, ranges = set(), []
    for tok in spec.split(","):
        tok = tok.strip()
        if not tok:
            continue
        if "-" in tok:
            lo, hi = tok.split("-", 1)
            lo, hi = int(lo, 0), int(hi, 0)
        else:
            lo = hi = int(tok, 0)
        offsets.update(range(lo, hi + 1))
        ranges.append((lo, hi))
    return offsets, ranges
```

`offsets` keeps its current meaning (membership only — the two call sites pass it straight to
`ram_divergence_masked`). Call site `:376` becomes:

```python
ram_mask, mask_ranges = parse_ram_mask(args.ram_mask) if args.ram_mask else (None, [])
```

### 2. A ledger, fed the diffs the mask already computed

```python
class MaskLedger:
    """Pure accounting over diffs the mask has ALREADY byte-verified. No host I/O."""
    def __init__(self, ranges, stride):
        self.stride = stride
        self.rows = [dict(lo=lo, hi=hi, compared=hi - lo + 1, absorbed=0,
                          first_cp=None, first_ruler=None) for lo, hi in ranges]

    def record(self, cp, ruler, diffs):
        for o in diffs:
            for r in self.rows:
                if r["lo"] <= o <= r["hi"]:
                    r["absorbed"] += 1
                    if r["first_cp"] is None:
                        r["first_cp"], r["first_ruler"] = cp, ruler
                    break

    def total(self):
        return sum(r["absorbed"] for r in self.rows)

    def report(self, out=sys.stdout): ...   # format below
```

`record` is `O(|diffs| * |ranges|)` over an already-computed list of at most a few thousand offsets and 3
ranges; it allocates nothing host-side.

### 3. Hooks (four sites, no control-flow change)

- after `:376`: `ledger = MaskLedger(mask_ranges, args.stride) if ram_mask else None`
- `:431` (the `ok_mask` branch): `ledger.record(cpa, ma, offs)` — `offs` is already in hand.
- `:450-451`: rename `_offs` → `offs`, then `if masked_now: ledger.record(cpa, ma, offs)`.
- halt path, after `report_divergence(...)` at `:464`: `if ledger: ledger.report()`
- run end, before the summary at `:485`: `if ledger: ledger.report()`, and fold `ledger.total()` into the
  `masked_cps` note so the **verdict sentence itself** carries the number (0030's scope sentence).

The `continue` at `:435` and the `return 1` at `:470` are untouched.

### 4. Output format

One line per range, emitted at run end **and on every halt** (split):

```
mask-absorbed: 0x15D0-0x15FC compared=45 absorbed=0 first-frame=- (first-cp=- ruler=-)
mask-absorbed: 0x0630-0x0632 compared=3 absorbed=124 first-frame=5191 (first-cp=5191 ruler=1856126738)
mask-absorbed: 0xF230-0xF232 compared=3 absorbed=756 first-frame=37600 (first-cp=37600 ruler=...)
mask-absorbed: TOTAL absorbed=880 over 252 masked checkpoint(s)
```

- `compared` — the range's length in bytes. The `ram` hash always covers all 128 KiB
  (`cosim_state.c:120`), so every byte in every range is compared every checkpoint; this is constant.
- `absorbed` — count of byte-occurrences absorbed in that range over the run (summed across masked
  checkpoints, not distinct offsets).
- `first-frame` — `first_cp * stride`. **Exact only for a from-boot run.** On `--a-load-state` /
  `--b-load-state` the host `cp` restarts at 0 while the master-cycle ruler does not, so the exact datum is
  `first-ruler` — print both. Do **not** divide the ruler by a cycles-per-frame constant: the measured value
  is build-dependent (357,364 c/f measured on 2026-12-06, not the NTSC 357,954), and the repo rule is that a
  bare frame number is not reproducible.
- `TOTAL … over N masked checkpoint(s)` — `N` is `len(masked_cps)`, so the new line and the existing
  summary can be cross-checked against each other.

## Pure observability (the mask can be disabled and behaviour is identical)

- The ledger reads only `diffs`, which the existing per-occurrence `dumpram` already produced, and does local
  arithmetic. It issues **no** host command, requests **no** extra dump, and does not touch `ok_mask`,
  `masked_cps`, or any branch. Guest behaviour is therefore identical whether the ledger runs or not.
- With `--ram-mask` omitted, `ram_mask is None` → no ledger object and the path is never entered → the log is
  byte-identical to today's.
- Optional escape hatch `SNES_COSIM_MASK_LEDGER=0` (default on, and only when a mask is given) exists purely
  to make the "counter off vs on" diff in verification trivial; it must not alter any existing print.

## What must change and what must not

| | |
|---|---|
| **changes** | only new `mask-absorbed:` lines appear (run end + each halt) |
| **must not change** | the `MASKED ram divergence …` lines and their throttle, `TRANSIENT …`, `halted at cp …`, the `… — GATE PASS` verdict line, every cp index, every ruler, `len(masked_cps)`, and both guest logs |

## How to verify

**The two named drivers do not use `snes_cosim.py`.** `build/bisect/menu2_pair.sh` and
`build/bisect/repro_bracket.sh` each embed their own inline coordinator (a Python heredoc) that steps the two
hosts and counts **every** differing byte with **no mask** —
`n = sum(1 for x, y in zip(a, b) if x != y)` (`menu2_pair.sh:161`, `repro_bracket.sh:114`) — writing
`dumps_<ruler>A.bin` / `dumps_<ruler>B.bin`. They therefore cannot print the counter, but they are the
**unmasked oracle**: over the same binaries and the same window they give the ground truth to check the
counter against.

1. **Per-range agreement with the oracle.** Run the phase38k-style window through `menu2_pair.sh` (dumps land
   in `build/bisect/menu2_pdumps_$TAG`), then run the same window through the patched coordinator with the
   default mask. For the same checkpoint set, each range's `absorbed` must equal the number of differing
   offsets that fall in that range across the driver's dump pairs. `docs/research/45` §5 gives the expected
   signature on that corpus: `$0630-$0632` **absorbed=0**, `$F230-$F232` **absorbed=3 per dumped checkpoint**
   (252/252). If the ledger reports more absorbed than the oracle sees, the range walk is wrong.
2. **First-frame anchor.** `repro_bracket.sh` with `DLO`/`DHI` bracketing the frame-5,191 reproducer: the
   ledger's `first-frame` for `0x0630-0x0632` must be the frame whose first differing byte is `0x00630`
   (`docs/research/42`, `docs/research/45` → frame **5,191**), and its `absorbed` at that checkpoint must
   equal the in-range differing-byte count in that dump pair.
3. **Counter off vs on.** Run the identical coordinator command twice, once with `SNES_COSIM_MASK_LEDGER=0`;
   the two logs must differ **only** by `mask-absorbed:` lines.
4. **Mask disabled.** Run the identical command with `--ram-mask` omitted: no `mask-absorbed:` output, and the
   log byte-identical to the pre-patch run of the same command.

Acceptance for the fork change: (a) per-range totals equal the oracle counts for the same window; (b)
`first-frame` == 5,191 for `0x0630`; (c) checks 3 and 4 produce identical logs modulo the new lines; (d) the
verdict sentence carries the absorbed total, satisfying 0030 point 2.

## Non-goals

- **Changing `MASK`.** The mask stays as-is: splitting `$15E9/$15ED/$15F5` out of it (ADR `0030`, doc 45 §4)
  must wait for watchpoint attribution of the `$15D0-$15E8` writer (`docs/research/42` §21) and must land
  together with this counter.
- Any host-side or guest-side change. This is a coordinator-print change only.

## Provenance

Line numbers read directly from `external/snesrecomp/tools/snes_cosim.py` at vendored pin
`8f8bf2a8c642b89f11f694781584a41cd4d987c7` (500 lines). Governing records: `docs/decisions/0030` (Decision
point 2, Consequences "Not yet implemented"), `docs/research/39` §17, `docs/research/45` §5/§6.
