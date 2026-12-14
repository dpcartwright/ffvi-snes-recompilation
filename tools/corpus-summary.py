#!/usr/bin/env python3
"""Summarise a story-corpus run (tools/save-corpus-run.sh) and diff it against a baseline.

  corpus-summary.py <summary.tsv> [<baseline.tsv>]

Each summary row is `<id>\tinterp-stats exit f=… insns=<interpreted> cycles=<interpreted> of <total>
(<pct>% interpreted)`; a row with no stats is a run that never reached its exit, and is reported
rather than skipped.

Units matter and are easy to get wrong here: the host's percentage — and therefore the number
docs/status quotes — is **interpreted CPU cycles / all CPU cycles** (`port/src/game_rtl.c:59-64`,
`interp816_cycles_total() / g_cpu.cycles`). `insns=` is a separate count, not the percentage's
numerator, so the aggregate must combine cycles with cycles. Reporting `insns/total_cycles` mixes
units and is meaningless; both numbers below are kept strictly in kind.

Reports the two views the gate is quoted in: the **mean of the per-save percentages** (every save
counts once, whatever its length — the number comparable across runs of the same corpus) and the
**cycle-weighted aggregate** (a long save counts more). The interpreted instruction total is printed
as a count, never as a ratio against cycles.

With a baseline, prints the mean/aggregate shift and the saves that regressed — a rise is the thing
that must be explained before the change lands (docs/plan/phases.md 3.x.b).
"""
import re
import sys

ROW = re.compile(r"^(?P<id>\S+)\tinterp-stats exit f=\d+ insns=(?P<i>\d+) cycles=(?P<c>\d+) "
                 r"of (?P<t>\d+) \((?P<p>[\d.]+)% interpreted\)(?:\t(?P<rc>-?\d+))?\s*$")


def read(path):
    """{id: {'insns','cyc','all','pct'}} plus the ids with no parsable stats."""
    out, missing = {}, []
    for line in open(path):
        m = ROW.match(line.rstrip("\n"))
        if not m:
            ident = line.split("\t", 1)[0].strip()
            if ident:
                missing.append(ident)
            continue
        out[m["id"]] = {"insns": int(m["i"]), "cyc": int(m["c"]),
                        "all": int(m["t"]), "pct": float(m["p"])}
    return out, missing


def share(rows):
    """Cycle-weighted interpreted share over the given rows — cycles over cycles, never insns."""
    c = sum(r["cyc"] for r in rows)
    a = sum(r["all"] for r in rows)
    return c, a, (100.0 * c / a if a else 0.0)


def main(argv):
    if len(argv) < 2:
        raise SystemExit(__doc__)
    cur, miss = read(argv[1])
    if not cur:
        raise SystemExit(f"{argv[1]}: no parsable rows")
    rows = list(cur.values())
    c, a, s = share(rows)
    mean = sum(r["pct"] for r in rows) / len(rows)
    print(f"{argv[1]}: {len(cur)} saves, mean {mean:.4f}% interpreted, cycle-weighted "
          f"{c:,}/{a:,} = {s:.4f}%, interpreted insns {sum(r['insns'] for r in rows):,}")
    if miss:
        print(f"  NO STATS ({len(miss)}): " + " ".join(miss))

    if len(argv) < 3:
        return 0
    base, bmiss = read(argv[2])
    shared = sorted(set(cur) & set(base))
    brows = list(base.values())
    print(f"baseline {argv[2]}: {len(base)} saves, mean "
          f"{sum(r['pct'] for r in brows) / len(brows):.4f}%")
    if len(shared) != len(cur) or len(shared) != len(base):
        print(f"  WARNING: only {len(shared)} saves in common — compare like with like")
    bmean = sum(base[k]["pct"] for k in shared) / len(shared)
    cmean = sum(cur[k]["pct"] for k in shared) / len(shared)
    _, _, bshare = share([base[k] for k in shared])
    _, _, cshare = share([cur[k] for k in shared])
    bi = sum(base[k]["insns"] for k in shared)
    ci = sum(cur[k]["insns"] for k in shared)
    print(f"shared {len(shared)}: mean {bmean:.4f}% -> {cmean:.4f}% ({cmean - bmean:+.4f} points); "
          f"cycle-weighted {bshare:.4f}% -> {cshare:.4f}%; interpreted insns {bi:,} -> {ci:,} "
          f"({100.0 * (ci - bi) / bi:+.1f}%)")
    worse = sorted(((cur[k]["pct"] - base[k]["pct"], k) for k in shared), reverse=True)
    rises = [(d, k) for d, k in worse if d > 0.0005]
    if rises:
        print(f"  REGRESSED {len(rises)}:")
        for d, k in rises:
            print(f"    {k:44s} {base[k]['pct']:.3f}% -> {cur[k]['pct']:.3f}%  ({d:+.3f})")
    else:
        print("  no save regresses")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
