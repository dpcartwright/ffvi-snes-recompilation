#!/usr/bin/env python3
"""Per-site cause split (mid / uncovered / lle / at-entry) for one capture tree,
plus the WRAM (bank $7E) share of interpreted cost.

The join is the docs/research/23 §6 recipe: an interpreted site is classified by
the node whose *extent* contains its PC, so an `aot_eligible` node entered from
the middle is a distinct fault from one never discovered. Symbol presence is
checked against the capture-generating host's own `nm` output, with the two
naming forms the host emits (`bank_%02X_%04X_M%dX%d` and a named routine that
keeps its own symbol, e.g. `WaitVblank_C11A24_M1X0`) and the `$03<->83` /
`$43<->C3` / `$80<->C0` / `$00<->40` bank-mirror forms.

Usage:
  playthrough_cause_split.py <cov-dir> <manifest.json> <host-binary> [interp-log]
"""
import argparse
import collections
import glob
import json
import os
import re
import subprocess
import sys


def parse_pc(tok):
    if tok is None:
        return None
    s = str(tok).strip().lstrip("$").strip()
    if s.lower().startswith("0x"):
        s = s[2:]
    try:
        v = int(s, 16)
    except ValueError:
        return None
    return v if 0 <= v <= 0xFFFFFF else None


def fmt(pc):
    return f"${(pc >> 16) & 0xFF:02X}:{pc & 0xFFFF:04X}"


def load_symbols(binary):
    """Defined symbol names of the host binary. Both the `bank_…` form and a
    named routine's own symbol (`WaitVblank_C11A24_M1X0`, `…part.0`) exist."""
    try:
        out = subprocess.run(["nm", "--defined-only", binary], capture_output=True,
                             text=True, check=True).stdout
    except (OSError, subprocess.SubprocessError) as e:
        print(f"warning: nm failed: {e}", file=sys.stderr)
        return set()
    return {line.split()[-1] for line in out.splitlines() if len(line.split()) >= 3}


def extents_for(manifest):
    """[(min, max, disposition, reasons), ...] sorted by min, for bisect."""
    with open(manifest, encoding="utf-8") as f:
        nodes = json.load(f).get("nodes", {})
    ext = sorted(((v.get("min_pc24", 0), v.get("max_pc24", 0), v.get("disposition"),
                   v.get("reasons") or []) for v in nodes.values()))
    return ext


def classify(pc, ext):
    """First extent containing pc, or None. Extent list is sorted by min, so
    we scan until we pass the target — fine for the ~13k-node manifest."""
    for s, e, d, r in ext:
        if s > pc:
            break
        if s <= pc <= e:
            return (d, r)
    return None


def symbol_for(pc, sym):
    """True if the host emitted a symbol for this PC, in any of its naming
    forms."""
    bank = (pc >> 16) & 0xFF
    low = pc & 0xFFFF
    for b in (bank, bank ^ 0x40, bank ^ 0x80, bank ^ 0xC0):
        for name in (f"bank_{b:02X}_{low:04X}_M1X0", f"bank_{b:02X}_{low:04X}_M1X1",
                     f"bank_{b:02X}_{low:04X}_M0X0", f"bank_{b:02X}_{low:04X}_M0X1"):
            if name in sym:
                return name
        # named routines: the address part of the name uses the bank-mirror too
        for name in sym:
            if name.endswith(f"_{b:02X}{low:04X}_M1X0") or name.endswith(f"_{b:02X}{low:04X}_M1X1"):
                return name
            if f"_{b:02X}{low:04X}_" in name:
                return name
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cov_dir")
    ap.add_argument("manifest")
    ap.add_argument("host_binary")
    ap.add_argument("interp_log", nargs="?", default=None)
    ap.add_argument("--top", type=int, default=12)
    args = ap.parse_args()

    # per-site aggregated cost, and the cost rows that named a symbol, if any
    per = {}
    n_files = 0
    for p in sorted(glob.glob(os.path.join(args.cov_dir, "**", "*.json"), recursive=True)):
        try:
            d = json.load(open(p, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(d, dict) or not d.get("checkpoint_complete", True):
            continue
        n_files += 1
        for r in d.get("costs", []) or []:
            if r.get("record_kind") != "instruction":
                continue
            pc = parse_pc(r.get("target_pc24"))
            if pc is None:
                continue
            e = per.setdefault(pc, [0, 0])
            e[0] += int(r.get("interpreted_instructions", 0) or 0)
            e[1] += int(r.get("guest_cycles", 0) or 0)

    ext = extents_for(args.manifest)
    syms = load_symbols(args.host_binary)
    entry_of = set()
    with open(args.manifest, encoding="utf-8") as f:
        for k, v in json.load(f).get("nodes", {}).items():
            e = (v.get("key") or {}).get("pc24")
            if isinstance(e, int):
                entry_of.add(e)

    tot_ins = sum(v[0] for v in per.values())
    tot_cyc = sum(v[1] for v in per.values())

    buckets = collections.defaultdict(lambda: [0, 0, 0])  # ins, cyc, sites
    wram_ins = wram_cyc = wram_sites = 0
    top = collections.defaultdict(list)
    for pc, (ins, cyc) in per.items():
        hit = classify(pc, ext)
        if hit is None:
            key = "uncovered"
        elif hit[0] == "lle_only":
            reason = next((x for x in ("truncated_call_continuation", "authority_conflict",
                                       "structural_poison") if x in hit[1]), "other")
            key = f"lle:{reason}"
        elif pc in entry_of:
            key = "at_entry:with_symbol" if symbol_for(pc, syms) else "at_entry:no_symbol"
        else:
            key = "mid_extent"
        b = buckets[key]
        b[0] += ins
        b[1] += cyc
        b[2] += 1
        top[key].append((pc, ins, cyc))
        if (pc >> 16) & 0xFF == 0x7E:
            wram_ins += ins
            wram_cyc += cyc
            wram_sites += 1

    if args.interp_log:
        try:
            size = os.path.getsize(args.interp_log)
            with open(args.interp_log, "rb") as f:
                f.seek(max(0, size - 200000))
                tail = f.read().decode("utf-8", "replace")
            for m in re.finditer(r"interp-stats exit f=(\d+) insns=(\d+) cycles=(\d+) of (\d+) \(([\d.]+)% interpreted\)", tail):
                print(f"interp exit: frames={m.group(1)} insns={int(m.group(2)):,} "
                      f"cyc={int(m.group(3)):,} of {int(m.group(4)):,} ({m.group(5)}%)")
        except OSError as e:
            print(f"warning: {e}", file=sys.stderr)

    print(f"tree: {args.cov_dir}")
    print(f"files: {n_files}   distinct sites: {len(per)}   "
          f"total: {tot_ins:,} ins / {tot_cyc:,} cyc")
    print(f"WRAM (bank $7E): {wram_sites} sites / {wram_ins:,} ins ({100*wram_ins/tot_ins:.2f}%) / "
          f"{wram_cyc:,} cyc ({100*wram_cyc/tot_cyc:.2f}%)")
    print()
    print(f"{'bucket':<26} {'sites':>8} {'%':>6} {'insns':>14} {'%':>6} {'cyc':>14} {'%':>6}")
    order = ["mid_extent", "uncovered", "lle:truncated_call_continuation",
             "lle:authority_conflict", "lle:structural_poison", "lle:other",
             "at_entry:with_symbol"]
    keys = [k for k in order if k in buckets] + [k for k in buckets if k not in order]
    for k in keys:
        ins, cyc, sites = buckets[k]
        print(f"{k:<26} {sites:>8} {100*sites/len(per):>5.2f}% {ins:>14,} {100*ins/tot_ins:>5.2f}% "
              f"{cyc:>14,} {100*cyc/tot_cyc:>5.2f}%")
    print()
    for k in keys:
        rows = sorted(top[k], key=lambda t: -t[1])[:args.top]
        print(f"top {args.top} in {k}:")
        for pc, ins, cyc in rows:
            print(f"   {fmt(pc)}  {ins:,} ins / {cyc:,} cyc")


if __name__ == "__main__":
    main()
