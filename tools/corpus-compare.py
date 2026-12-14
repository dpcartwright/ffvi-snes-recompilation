#!/usr/bin/env python3
"""
tools/corpus-compare.py - paired story-corpus comparison with a gate verdict.

Compare two story-corpus summary TSVs (baseline A vs candidate B) produced by
the save-corpus runner and print a pass/fail gate verdict.

The second column of each row holds a line of the form:

    interp-stats exit f=... insns=... cycles=<I> of <ALL> (<P>% interpreted)

with `<I>` interpreted guest cycles, `<ALL>` total guest cycles (``of``), and
`<P>` the interpreted share. A row whose second column is MISSING means the
runner never launched/finished that save (it was dropped or crashed), NOT that
the save is unrunnable.

`of` (all guest cycles) is deterministic for one program, but it can differ by a few ppm
BETWEEN two programs on some entries: the APU handshake poll at C5:01B5 spins a different
number of laps when the compiled/interpreted split moves the SPC catch-up points
(docs/status/2026-12-09-the-of-drift-is-an-emitter-undercharge.md). So per-entry `of`
equality is reported, never a pass criterion here. The `of` gate of record is the 885k
playthrough (ADR 0033), which must match exactly. What this tool gates on is the
interpreted-cycle count per entry.

A run is complete only with every entry: run the corpus with JOBS >= entries (AGENTS.md),
or sharded (build-time runner), and merge the shards before comparing.

Usage:
    tools/corpus-compare.py BASE.tsv CAND.tsv [--expect 55] [--tol-pct 0] [--show changed]

Exit codes:
    0  PASS   - exactly --expect entries parsed in each file, identical id
               sets, zero interpreted-cycle regressions.
    1  FAIL   - one or more entries regressed beyond --tol-pct.
    2  usage/parse error, or incomplete data (count != --expect, id sets
       differ, or a missing column / unreadable file).
"""

import argparse
import re
import sys

LINE_RE = re.compile(
    r"(\S+)\tinterp-stats exit f=\d+ insns=\d+ cycles=(\d+) of (\d+) \(([\d.]+)%"
)


def read_entries(path):
    """Parse path -> (id_to_row, skipped_count).

    Row is a dict with interpreted_cycles, all_cycles, share (floats) or
    row=None for a MISSING / unmatched row. Skipped counts malformed lines.
    """
    entries = {}
    skipped = 0
    try:
        handle = open(path, "r", encoding="utf-8", errors="replace")
    except OSError as exc:
        die("cannot read %s: %s" % (path, exc))
    try:
        for lineno, raw in enumerate(handle, 1):
            line = raw.rstrip("\n")
            if not line.strip():
                continue
            match = LINE_RE.search(line)
            if match is not None:
                ent_id = match.group(1)
                entries[ent_id] = {
                    "interpreted_cycles": float(match.group(2)),
                    "all_cycles": float(match.group(3)),
                    "share": float(match.group(4)),
                }
            elif "MISSING" in line:
                ent_id = line.split("\t", 1)[0].strip()
                if not ent_id:
                    ent_id = "line:%d" % lineno
                entries[ent_id] = None
            else:
                skipped += 1
    except OSError as exc:
        die("cannot read %s: %s" % (path, exc))
    finally:
        handle.close()
    return entries, skipped


def die(message, code=2):
    print(message, file=sys.stderr)
    sys.exit(code)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Compare two story-corpus summary TSVs and gate on regressions."
    )
    parser.add_argument("A", help="baseline summary TSV")
    parser.add_argument("B", help="candidate summary TSV")
    parser.add_argument("--expect", type=int, default=55, help="expected entry count")
    parser.add_argument(
        "--tol-pct",
        type=float,
        default=0.0,
        help="per-entry regression tolerance on interpreted cycles, percent",
    )
    parser.add_argument(
        "--show", choices=("all", "changed", "regress"), default="changed"
    )
    args = parser.parse_args(argv)

    entries_a, skipped_a = read_entries(args.A)
    entries_b, skipped_b = read_entries(args.B)
    if skipped_a:
        print("skipped %d malformed lines in %s" % (skipped_a, args.A), file=sys.stderr)
    if skipped_b:
        print("skipped %d malformed lines in %s" % (skipped_b, args.B), file=sys.stderr)

    complete = True

    def count_valid(entries):
        return sum(1 for row in entries.values() if row is not None)

    valid_a = count_valid(entries_a)
    valid_b = count_valid(entries_b)
    if valid_a != args.expect:
        print("entry count A=%d != --expect=%d" % (valid_a, args.expect))
        complete = False
    if valid_b != args.expect:
        print("entry count B=%d != --expect=%d" % (valid_b, args.expect))
        complete = False

    ids_a = set(entries_a)
    ids_b = set(entries_b)
    only_a = sorted(ids_a - ids_b)
    only_b = sorted(ids_b - ids_a)
    if only_a or only_b:
        complete = False
    if only_a:
        print("present only in A: " + ", ".join(only_a))
    if only_b:
        print("present only in B: " + ", ".join(only_b))

    common = sorted(ids_a & ids_b)
    common_rows = []      # ids present with valid rows in both A and B
    regressions = []      # common rows where B regressed beyond tolerance
    of_equal = 0
    sum_share_a = sum_share_b = 0.0
    total_ic_a = total_ic_b = 0.0
    for ent_id in common:
        row_a = entries_a[ent_id]
        row_b = entries_b[ent_id]
        if row_a is None or row_b is None:
            continue  # MISSING (or never-run) in one or both: not compared numerically
        ic_a = row_a["interpreted_cycles"]
        ic_b = row_b["interpreted_cycles"]
        share_a = row_a["share"]
        share_b = row_b["share"]
        ic_delta_pct = (ic_b - ic_a) / ic_a * 100.0 if ic_a else 0.0
        changed = (
            ic_a != ic_b
            or row_a["all_cycles"] != row_b["all_cycles"]
            or share_a != share_b
        )
        of_eq = row_a["all_cycles"] == row_b["all_cycles"]
        common_rows.append((ent_id, ic_a, ic_b, ic_delta_pct, row_a, row_b, changed))
        sum_share_a += share_a
        sum_share_b += share_b
        total_ic_a += ic_a
        total_ic_b += ic_b
        if of_eq:
            of_equal += 1
        if ic_b > ic_a * (1.0 + args.tol_pct / 100.0):
            regressions.append((ent_id, ic_delta_pct))

    for ent_id, ic_a, ic_b, ic_delta_pct, row_a, row_b, changed in common_rows:
        is_reg = ic_b > ic_a * (1.0 + args.tol_pct / 100.0)
        if args.show == "all":
            show = True
        elif args.show == "changed":
            show = changed
        else:  # regress
            show = is_reg
        if not show:
            continue
        print(
            "%s\td_of=%.0f\tshare %.4f%%->%.4f%%\tic-change %.4f%%%s"
            % (
                ent_id,
                row_b["all_cycles"] - row_a["all_cycles"],
                row_a["share"],
                row_b["share"],
                ic_delta_pct,
                "  REG" if is_reg else "",
            )
        )

    mean_share_a = sum_share_a / len(common_rows) if common_rows else 0.0
    mean_share_b = sum_share_b / len(common_rows) if common_rows else 0.0
    total_ic_delta_pct = (
        (total_ic_b - total_ic_a) / total_ic_a * 100.0 if total_ic_a else 0.0
    )
    missing_a = only_a + [i for i in sorted(ids_a & ids_b) if entries_a[i] is None]
    missing_b = only_b + [i for i in sorted(ids_a & ids_b) if entries_b[i] is None]
    print("common=%d of-equal=%d regressions=%d" % (len(common_rows), of_equal, len(regressions)))
    print("missing in A=%d missing in B=%d" % (len(missing_a), len(missing_b)))
    print("mean share %.4f%% -> %.4f%%" % (mean_share_a, mean_share_b))
    print("total interpreted-cycle change %.4f%%" % total_ic_delta_pct)

    if not complete:
        return 2
    if regressions:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
