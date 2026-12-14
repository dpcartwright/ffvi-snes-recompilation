#!/usr/bin/env python3
"""Turn tier-2 capture `goto_gap` discoveries into `indirect_dispatch` directives.

  dispatch_from_capture.py <cov-dir> <cfg-dir> [--min-hits N] [--dry-run]

A computed jump the analyzer cannot resolve does not just leave its *target*
interpreted: `has_lle_indirect_edge` (docs/research/05) keeps the whole
containing function interpreter-only, so one unmarked table costs the cost of
the dispatcher's own body as well. The capture already knows the truth — every
transfer it observed at that site — so the observed target set is emitted as

    indirect_dispatch <site16> <count> ptrtail targets:<t1,t2,…>

`ptrtail` is value-matched: a pointer outside the emitted list still falls back
to the interpreter, so an incomplete capture can only under-cover, never
diverge. Only `missing_entry`/`goto_gap` rows are used; `call_gap` sites push a
return frame the directive would have to model (`ptrcall`), which this pass does
not attempt.

Sites are emitted into the cfg of the bank they live in (`bankXX.cfg`, created
with a `bank = xx` header when absent); targets keep their full 24-bit form,
which the loader preserves, so a cross-bank target is not truncated to a local
one. The block is delimited so a re-run replaces it instead of stacking copies.

**Add-only against committed content.** These directives are committed (ADR 0029) so a clone or CI
build reproduces the compiled coverage without a capture on disk. A capture of an already-fixed build
sees no gaps at those sites, so a naive rewrite would delete the committed directives and silently
undo the win; the pass therefore merges the committed block with whatever it discovers and never
drops an existing target. `--replace` opts out when the block must be rebuilt from scratch.

ROM banks only: a WRAM site (`$7E`/`$7F`) has no bank cfg, and recompiling a
RAM-resident chain is the `ram_routine` route, not this one.
"""
import collections
import glob
import json
import os
import sys

BEGIN = "# >>> BEGIN capture dispatches (tools/dispatch_from_capture.py — do not edit)"
END = "# <<< END capture dispatches"
WRAM = (0x7E, 0x7F)


def collect(cov_dir):
    """({(site24, target24): hits} over every complete manifest's goto_gap rows,
    the same for `indirect_dispatch` fallbacks to a target outside the site's list,
    manifest count)."""
    hits = collections.Counter()
    outside = collections.Counter()
    n = 0
    for path in glob.glob(os.path.join(cov_dir, "**", "*.json"), recursive=True):
        try:
            rec = json.load(open(path))
        except (ValueError, OSError):
            continue
        if not rec.get("checkpoint_complete", True):
            continue
        n += 1
        for row in rec.get("discoveries", []):
            if row.get("fallback_reason") != "missing_entry":
                continue
            kind = row.get("site_kind")
            if kind not in ("goto_gap", "indirect_dispatch"):
                continue
            try:
                site = int(row["site_pc24"], 16)
                target = int(row["target_pc24"], 16)
            except (KeyError, ValueError):
                continue
            if kind == "goto_gap":
                hits[(site, target)] += row.get("observed_hits", 0)
            elif site != target:
                # A committed site's pointer outside its listed targets: the value-matched
                # default fell back. Only merged into a site that already has a directive.
                outside[(site, target)] += sum(row.get(k, 0) for k in
                                               ("observed_hits", "completed_hits",
                                                "yielded_hits", "bail_hits"))
    return hits, outside, n


def directives(hits, min_hits):
    """[(bank, site16, [targets…])] with >= 2 targets and enough observed hits."""
    by_site = collections.defaultdict(dict)
    for (site, target), h in hits.items():
        by_site[site][target] = max(by_site[site].get(target, 0), h)
    out = []
    for site, targets in by_site.items():
        if (site >> 16) & 0xFF in WRAM:
            continue
        if len(targets) < 2:
            continue
        if sum(targets.values()) < min_hits:
            continue
        # Value-matched dispatch orders by address; the capture's own hit counts
        # are recorded in the comment so a later run can see what is load-bearing.
        ordered = sorted(targets)
        out.append(((site >> 16) & 0xFF, site & 0xFFFF, ordered, targets))
    return sorted(out)


def parse_existing(text):
    """{site16: [targets…]} from a committed block, so regeneration can only ADD coverage.
    Without this, a capture of an already-fixed build sees no gaps and would rewrite the
    committed directives out of existence — losing the win in silence."""
    have = {}
    for line in (text or "").splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[0] == "indirect_dispatch" and "ptrtail" in parts:
            try:
                site = int(parts[1], 16)
                targets = [int(t, 16) for t in parts[-1][len("targets:"):].split(",") if t]
            except ValueError:
                continue
            have[site] = targets
    return have


def patch(path, blocks):
    """Replace the single delimited block, preserving everything above and below it
    (later sections -- funcs, proven exit facts -- follow the block in several banks).
    A missing file gets the bank header the loader requires."""
    tail = ""
    if os.path.exists(path):
        text = open(path).read()
        head = text.split(BEGIN)[0].rstrip()
        if BEGIN in text and END in text:
            tail = text.split(END, 1)[1].lstrip("\n")
    else:
        head = f"bank = {os.path.basename(path)[4:-4]}"
    lines = [BEGIN]
    for b in blocks:
        lines.extend(b)
    lines.append(END)
    open(path, "w").write((head + "\n\n" if head else "") + "\n".join(lines) + "\n" +
                          ("\n" + tail if tail else ""))


def main(argv):
    if len(argv) < 3:
        raise SystemExit(__doc__)
    cov_dir, cfg_dir = argv[1], argv[2]
    opts = argv[3:]
    dry = "--dry-run" in opts
    replace = "--replace" in opts
    min_hits = 1
    if "--min-hits" in opts:
        min_hits = int(opts[opts.index("--min-hits") + 1])

    hits, outside, manifests = collect(cov_dir)
    dirs = directives(hits, min_hits)
    total = sum(sum(c.values()) for _, _, _, c in dirs)
    print(f"captures: {manifests} manifests, {len(hits)} distinct (site,target) goto_gap transfers")
    for bank, site16, targets, counts in dirs:
        print(f"  ${bank:02X}:{site16:04X}  {len(targets)} targets  hits {sum(counts.values()):,}")
    print(f"emitting {len(dirs)} dispatch directives covering {total:,} observed transfers")

    per_bank = collections.defaultdict(lambda: collections.defaultdict(dict))
    committed = collections.defaultdict(set)
    for p in glob.glob(os.path.join(cfg_dir, "bank*.cfg")):
        try:
            bank = int(os.path.basename(p)[4:-4], 16)
        except ValueError:
            continue
        for site16, tgts in parse_existing(open(p, encoding="utf-8").read()).items():
            committed[bank].add(site16)
            if not replace:
                for t in tgts:
                    per_bank[bank][site16][t] = 0      # committed; capture hits unknown here
    # Targets a committed site's dispatch fell back on (outside its list), merged into it.
    ext = [((s >> 16) & 0xFF, s & 0xFFFF, t, h) for (s, t), h in sorted(outside.items())
           if (s >> 16) & 0xFF not in WRAM and (s & 0xFFFF) in committed[(s >> 16) & 0xFF]
           and h >= min_hits]
    for bank, site16, t, h in ext:
        print(f"  ${bank:02X}:{site16:04X}  + target ${t & 0xFFFFFF:06X} outside its list  hits {h:,}")
    print(f"extending {len({(b, s) for b, s, _, _ in ext})} committed sites by {len(ext)} targets")
    if dry or not (dirs or ext):
        return 0
    for bank, site16, targets, counts in dirs:
        per_bank[bank][site16].update(counts)
    for bank, site16, t, h in ext:
        per_bank[bank][site16][t] = per_bank[bank][site16].get(t, 0) + h

    for bank in sorted(per_bank):
        blocks, n_new = [], 0
        for site16 in sorted(per_bank[bank]):
            counts = per_bank[bank][site16]
            tgts = sorted(counts)
            seen = " ".join(f"{t & 0xFFFFFF:06X}={counts[t] or 'committed'}" for t in tgts)
            hexes = ",".join(f"{t & 0xFFFFFF:06x}" for t in tgts)
            blocks.append([f"# ${site16:04X} observed transfers: {seen}",
                           f"indirect_dispatch {site16:04x} {len(tgts)} ptrtail targets:{hexes}"])
            n_new += int(site16 in {s for b, s, *_ in dirs if b == bank} |
                          {s for b, s, _, _ in ext if b == bank})
        path = os.path.join(cfg_dir, f"bank{bank:02x}.cfg")
        patch(path, blocks)
        print(f"  wrote {path}: {len(blocks)} sites ({n_new} from this capture, "
              f"{len(blocks) - n_new} already committed)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
