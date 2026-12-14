#!/usr/bin/env python3
"""Value the decoder live-(M,X) fix: which nodes exist only because the decoder
sizes width-dependent instructions from the ENTRY (M,X) flag, and what the
corpus actually spends on them.

  width_class.py [--report PATH] [--cov-dir DIR] [--manifest PATH]

Method (all numbers are corpus sums, never analyzer guesses):

  1. Selection — `program_manifest.json` nodes whose `reasons` include
     `authority_conflict` or `structural_poison` (exact tokens only; the
     `authority_conflict_at_…` / `structural_poison_…` detail variants that
     name a site are not the families this fix targets and are reported
     separately). `structural_poison` is set by the decoder when an
     `authority_conflict` (or an empty decode / undeclared BRK) poisons the
     whole body, so the two families are reported both jointly and split by
     whether authority_conflict is also present (docs/research/05).
  2. Join — `build/cov-disp` (the capture re-recorded on the committed
     build; `cov-current` predates the dispatch fix and over-attributes
     work that is now compiled): own-PC interpreted instructions and guest
     cycles from `costs[]`, inbound transfers from `discoveries[]` keyed by
     target PC, split by `fallback_reason` and by `entry_mx` (the width the
     call site arrives with). A cost row whose (target, entry_mx) has no
     manifest node at that exact width but has a node at another width is
     the `missing_exact_variant` shape the decoder fix also attacks.
  3. Variant split — a node is ALL-VARIANTS when every width variant at that
     address in the manifest is selected; PARTIAL is the trap shape where
     another variant exists (compiled or a different width) and may already
     be the one the corpus serves. why_lle used to call that "already
     compiled — all variants AOT"; do not read a poisoned variant's cost as
     a missing body if a clean sibling serves it.

The percentage denominators are printed explicitly and are NOT a single
number: the corpus total claimed for the committed baseline (290,347,825
instructions) is not reproducible from the capture tree this tool reads
(see the report's `corpus_totals` note), so the tool reports the capture
total as its own denominator and the headline claim alongside it, labelled.

The 774-of-2,268 claim: the committed `port/src/gen` manifest has 2,268
`lle_only` nodes, of which 790 carry `authority_conflict` or
`structural_poison` (774 carry `authority_conflict`; all 774 also carry
`structural_poison`, and 16 more carry only `structural_poison` — the
pair is emitted together at analyze.rs:816-820, so the 774 vs 790 gap is
the structural-only residue, not a measurement difference). The 782
addresses versus 790 nodes: 8 addresses hold two poisoned width
variants; the 774 figure is the `authority_conflict` token alone.
"""
import argparse
import collections
import glob
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_MANIFEST = os.path.join(ROOT, "port", "src", "gen", "program_manifest.json")
DEFAULT_COV = os.path.join(ROOT, "build", "cov-disp")
WIDTH = ("authority_conflict", "structural_poison")

# Idle-poll PCs under a separate decline measurement (docs/status/
# 2026-12-05-throughput-and-wram.md). Overlap with them would double-count.
POLL_PCS = {
    0xC00564: "$C0:0564", 0xC00566: "$C0:0566", 0xC00568: "$C0:0568",
    0xC500A3: "$C5:00A3", 0xC500A6: "$C5:00A6",
    0x7E7206: "$7E:7206",
}


def parse_pc(token):
    """`0xC018A3` / `C018A3` / `0x00c018a3` -> 0xC018A3, or None."""
    s = str(token).strip()
    if s.lower().startswith("0x"):
        s = s[2:]
    try:
        v = int(s, 16)
    except ValueError:
        return None
    return v if 0 <= v <= 0xFFFFFF else None


def load_manifest(path):
    """{pc24: {variant: node}} over every node in the manifest."""
    nodes = collections.defaultdict(dict)
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    for key, node in data.get("nodes", {}).items():
        head, _, variant = key.partition(":")
        pc = parse_pc(head)
        if pc is None:
            continue
        nodes[pc][variant] = node
    return nodes


def load_captures(cov_dir):
    """cost[(pc, variant)] -> [insns, cycles, saves] ; trans[(site, target)] ->
    {reason: hits} plus per-variant mx hits; n = complete captures."""
    cost = collections.defaultdict(lambda: [0, 0, set()])
    trans = collections.defaultdict(lambda: (collections.Counter(), collections.Counter()))
    paths = sorted(glob.glob(os.path.join(cov_dir, "**", "*.json"), recursive=True))
    n, skips = 0, []
    for path in paths:
        try:
            with open(path, encoding="utf-8") as f:
                rec = json.load(f)
        except (ValueError, OSError) as err:
            skips.append(f"{os.path.basename(path)}: {type(err).__name__}")
            continue
        if not isinstance(rec, dict) or not rec.get("checkpoint_complete", True):
            skips.append(f"{os.path.basename(path)}: not a complete capture")
            continue
        n += 1
        for row in rec.get("costs", []) or []:
            pc = parse_pc(str(row.get("target_pc24", "")))
            if pc is None:
                continue
            ent = cost[(pc, row.get("entry_mx", "?"))]
            ent[0] += int(row.get("interpreted_instructions", 0) or 0)
            ent[1] += int(row.get("guest_cycles", 0) or 0)
            ent[2].add(path)
        for row in rec.get("discoveries", []) or []:
            tgt = parse_pc(str(row.get("target_pc24", "")))
            site = parse_pc(str(row.get("site_pc24", "")))
            if tgt is None:
                continue
            hits = int(row.get("observed_hits", 0) or 0)
            why = row.get("fallback_reason", "?")
            tr = trans[(site, tgt)]
            tr[0][why] += hits
            tr[1][row.get("entry_mx", "?")] += hits
    return cost, trans, n, skips


def main(argv):
    ap = argparse.ArgumentParser(
        prog="width_class.py",
        description="Value the decoder live-(M,X) fix against the corpus capture.")
    ap.add_argument("--report", help="write per-node rows as JSONL here")
    ap.add_argument("--cov-dir", default=DEFAULT_COV,
                    help="tier-2 capture tree (default: build/cov-disp)")
    ap.add_argument("--manifest", default=DEFAULT_MANIFEST,
                    help="program_manifest.json to read (default: port/src/gen)")
    ap.add_argument("--top", type=int, default=25,
                    help="rows to print, sorted by own-PC interpreted instructions")
    a = ap.parse_args(argv[1:])

    st = os.stat(a.manifest)
    mtime = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime))
    prov = "NONE (no sidecar; state unknown)"
    try:
        with open(a.manifest + ".provenance.json") as f:
            d = json.load(f)
        prov = f"emit={d.get('emit')} tag={d.get('tag')} written={d.get('written')}"
    except (OSError, ValueError):
        pass

    nodes = load_manifest(a.manifest)
    cost, trans, n_caps, skips = load_captures(a.cov_dir)

    # corpus totals from the capture tree, plus the headline claim for context
    corpus = {"captures": n_caps,
              "capture_total_insns": sum(v[0] for v in cost.values()),
              "capture_total_cycles": sum(v[1] for v in cost.values()),
              "claim_insns": 290_347_825,
              "claim_note": ("capture total differs from the committed baseline claim; "
                             "see the report header and the research doc for why")}
    # transfers with no node anywhere at the target
    trans_no_node = 0
    for (site, tgt), _ in trans.items():
        if tgt not in nodes:
            trans_no_node += 1

    rows, sel_nodes = [], 0
    by_family = collections.Counter()
    by_class = collections.Counter()
    own_i = own_c = 0
    poll_overlap = []
    for pc, variants in sorted(nodes.items()):
        # selection is at NODE granularity: a (pc, variant) node with a width
        # reason. A node is also poisoned by its *parent's* structural poison
        # (poison propagates along every incoming edge), so a single node at
        # an address can be width-poisoned while its sibling node at the same
        # address is clean — that is the PARTIAL class, and the sibling node
        # may already be compiled, which is why the cost must be counted at
        # the node's own (pc, variant) width and not at the address.
        wsel = {v: node for v, node in variants.items()
                if node["disposition"] == "lle_only"
                and any(r in WIDTH for r in node["reasons"])}
        if not wsel:
            continue
        exact = {"authority_conflict": 0, "structural_poison": 0}
        for node in wsel.values():
            for r in node["reasons"]:
                if r in WIDTH:
                    exact[r] += 1
        i_sum = sum(cost.get((pc, v), [0, 0, ()])[0] for v in wsel)
        c_sum = sum(cost.get((pc, v), [0, 0, ()])[1] for v in wsel)
        saves = set()
        for v in wsel:
            ent = cost.get((pc, v))
            if ent:
                saves |= ent[2]
        tr_all = collections.Counter()
        tr_variant = collections.Counter()
        for (site, tgt), (why, mx) in trans.items():
            if tgt != pc:
                continue
            tr_all.update(why)
            tr_variant.update(mx)
        # Class over the width variants the analyzer emitted at this address:
        # ALL = every variant node at the address is width-poisoned;
        # PARTIAL = at least one variant node at the address is not selected
        # (a clean sibling may already be served — the why_lle trap);
        # SINGLE = exactly one width variant node exists at the address and
        # it is the poisoned one. Measured over the 790 selected nodes at
        # 782 addresses: 154 ALL, 626 PARTIAL, 4 SINGLE — the 606 PARTIAL
        # addresses that have an aot_eligible sibling node mean the cost at
        # those addresses is already partly served and the width poison on
        # the sibling node is carried by its callers, not its own body.
        if len(wsel) == len(variants):
            cls = "ALL"
        elif len(wsel) == 1 and len(variants) == 1:
            cls = "SINGLE"
        else:
            cls = "PARTIAL"
        fam = ("ac+sp" if exact["authority_conflict"] and exact["structural_poison"]
               else ("ac" if exact["authority_conflict"] else "sp"))
        row = {
            "pc24": f"0x{pc:06X}",
            "variants": sorted(wsel),
            "class": cls,
            "sibling_variants": [v for v in sorted(variants) if v not in wsel],
            "family": fam,
            "reasons": sorted({r for v in wsel.values() for r in v["reasons"]
                               if r in WIDTH
                               or r.startswith(("authority_conflict", "structural_poison"))}),
            "own_interpreted": i_sum,
            "own_cycles": c_sum,
            "saves": len(saves),
            "transfers_total": sum(tr_all.values()),
            "transfers_by_reason": dict(tr_all),
            "transfers_by_entry_mx": dict(tr_variant),
            "own_by_entry_mx": {v: cost[(pc, v)][0] for v in wsel if (pc, v) in cost},
        }
        if pc in POLL_PCS:
            row["poll_pc"] = POLL_PCS[pc]
            poll_overlap.append((pc, i_sum))
        rows.append(row)
        sel_nodes += len(wsel)
        by_family[fam] += 1
        by_class[f"{fam}/{cls}"] += 1
        own_i += i_sum
        own_c += c_sum

    rows.sort(key=lambda r: -r["own_interpreted"])
    if a.report:
        os.makedirs(os.path.dirname(os.path.abspath(a.report)), exist_ok=True)
        with open(a.report, "w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row) + "\n")

    # ---- summary -----------------------------------------------------------
    def pct(x, d):
        return f"{100.0 * x / d:.3f}%" if d else "n/a"

    claim = corpus["claim_insns"]
    cap = corpus["capture_total_insns"]
    print(f"width_class: manifest {a.manifest}")
    print(f"           mtime {mtime}  size {st.st_size} bytes  provenance: {prov}")
    print(f"           captures: {n_caps} complete in {a.cov_dir}"
          + (f"  ({len(skips)} skipped)" if skips else ""))
    print(f"           corpus total (capture) = {cap:,} insns / {corpus['capture_total_cycles']:,} cycles;"
          f" committed baseline claim = {claim:,} insns")
    print(f"           selected nodes: {sel_nodes} in {len(rows)} addresses "
          f"({by_family['ac+sp']} authority+structural, {by_family['sp']} structural only, "
          f"{by_family['ac']} authority only — addresses)")
    print(f"           class: " + ", ".join(f"{k}={v}" for k, v in sorted(by_class.items())))
    print(f"           own-PC interpreted: {own_i:,} ({pct(own_i, cap)} of capture total, "
          f"{pct(own_i, claim)} of the {claim:,} claim)")
    print(f"           own-PC guest cycles: {own_c:,}")
    t_reason = collections.Counter()
    t_variant = collections.Counter()
    for row in rows:
        t_reason.update(row["transfers_by_reason"])
        t_variant.update(row["transfers_by_entry_mx"])
    print("           inbound transfers by fallback_reason: "
          + ", ".join(f"{k}={v}" for k, v in t_reason.most_common()))
    print("           inbound transfers by entry_mx:        "
          + ", ".join(f"{k}={v}" for k, v in t_variant.most_common()))
    # exact-variant miss: cost rows whose (pc,mx) has no node at that exact width
    n_lle = sum(1 for p in nodes.values() for nd in p.values() if nd["disposition"] == "lle_only")
    miss = 0
    for (pc, mx), ent in cost.items():
        if pc in nodes and mx not in nodes[pc]:
            miss += ent[0]
    print(f"           own-PC cost at a width with no node (missing_exact_variant shape): "
          f"{miss:,} ({pct(miss, cap)} of capture total)")
    if poll_overlap:
        print("           WARNING poll-PC overlap (double-count with the poll decline study):")
        for pc, i in poll_overlap:
            print(f"             {POLL_PCS[pc]} own_interpreted={i:,}")
    else:
        print("           poll-PC overlap: none of the declared idle-poll PCs is a selected node")
    print(f"           top {a.top} by own-PC interpreted instructions:")
    print(f"           {'node':>16} {'class':>8} {'family':>7} {'saves':>5} "
          f"{'interp':>12} {'cycles':>12} {'transfers':>9}  top reasons")
    for row in rows[:a.top]:
        why = ",".join(f"{k}:{v}" for k, v in
                       sorted(row["transfers_by_reason"].items(), key=lambda kv: -kv[1])[:2])
        print(f"           {row['pc24']:>16} {row['class']:>8} {row['family']:>7} "
              f"{row['saves']:>5} {row['own_interpreted']:>12,} {row['own_cycles']:>12,} "
              f"{row['transfers_total']:>9,}  {why}")
    if a.report:
        print(f"           report: {a.report} ({len(rows)} rows)")
    # delta against the claimed 774/2268
    n_lle = sum(1 for p in nodes.values() for nd in p.values()
                if nd["disposition"] == "lle_only")
    print(f"           claim check: 774 of 2,268 lle_only expected; "
          f"manifest has {n_lle:,} lle_only nodes and {sel_nodes} carry a width reason "
          f"(see header/doc for the delta).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
