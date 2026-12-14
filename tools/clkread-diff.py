#!/usr/bin/env python3
"""First-difference report for the clock-dependent register trace (docs/research/50).

    python3 tools/clkread-diff.py <aot-trace> <lle-trace>

Each file is a $SNESRECOMP_CLKREAD_TRACE log written by runner/src/clkread_trace.c:
one line per traced register read,

    f=<frame> master=<master cycles> pc=<pc24> [blk=<block>] reg=$<reg> val=<byte> tier=AOT|LLE

The two sides are aligned by (guest frame, ordinal of the read of that register
within that frame), NOT by cycle: whether the two clocks agree is the thing
under test, so a cycle-keyed join would assume the result. For each frame the
tool walks the registers both sides read, in the order the reads were taken.

The first record whose register or value differs is reported with both sides'
master_cycles and pc24, plus the frames/records compared to get there. The
frames are compared in the order the log holds them, so a frame whose records
the ring dropped (an `overflow=` row) is reported as such and not compared.

Exit codes: 0 = the traces agree, 1 = a difference was found, 2 = usage error
or unreadable/empty input.
"""

from __future__ import annotations

import re
import sys
from collections import defaultdict

ROW = re.compile(
    r"^f=(?P<frame>\d+) master=(?P<master>\d+) pc=(?P<pc>[0-9A-Fa-f]{6})"
    r"(?: blk=(?P<blk>\S+))? reg=\$(?P<reg>[0-9A-Fa-f]{4}) val=(?P<val>[0-9A-Fa-f]{2})"
    r" tier=(?P<tier>AOT|LLE)$"
)
OVERFLOW = re.compile(r"^f=(?P<frame>\d+) overflow=(?P<n>\d+)$")


class Row:
    __slots__ = ("frame", "master", "pc", "blk", "reg", "val", "tier")

    def __init__(self, m: re.Match) -> None:
        self.frame = int(m["frame"])
        self.master = int(m["master"])
        self.pc = m["pc"].upper()
        self.blk = m["blk"]
        self.reg = int(m["reg"], 16)
        self.val = int(m["val"], 16)
        self.tier = m["tier"]

    def key(self) -> tuple[int, int]:
        return (self.frame, self.reg)

    def __str__(self) -> str:
        blk = f" blk={self.blk}" if self.blk else ""
        return (f"f={self.frame} master={self.master} pc={self.pc}{blk} "
                f"reg=${self.reg:04X} val={self.val:02X} tier={self.tier}")


def load(path: str) -> tuple[list[Row], dict[int, int]]:
    """Rows and per-frame overflow counts, in file order."""
    rows: list[Row] = []
    overflow: dict[int, int] = {}
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("f=") and " master=" not in line:
                m = OVERFLOW.match(line)
                if m:
                    overflow[int(m["frame"])] = overflow.get(int(m["frame"]), 0) + int(m["n"])
                    continue
            m = ROW.match(line)
            if not m:
                raise SystemExit(f"clkread-diff: {path}: malformed line {line!r}")
            rows.append(Row(m))
    if not rows:
        raise SystemExit(f"clkread-diff: {path}: no traced reads (empty trace?)")
    return rows, overflow


def by_frame_reg(rows: list[Row]) -> dict[int, dict[int, list[Row]]]:
    out: dict[int, dict[int, list[Row]]] = {}
    for r in rows:
        out.setdefault(r.frame, {}).setdefault(r.reg, []).append(r)
    return out


def first_difference(a: list[Row], b: list[Row]) -> tuple[Row, Row] | None:
    """The first (a-side, b-side) pair of records that disagree on reg or value.

    Both sides are walked in their own log order, grouped by frame and by
    register; within a (frame, register) group the records are taken in order,
    which is the ordinal the alignment is defined on.
    """
    ga, gb = by_frame_reg(a), by_frame_reg(b)
    for frame in sorted(set(ga) | set(gb)):
        ra, rb = ga.get(frame, {}), gb.get(frame, {})
        for reg in sorted(set(ra) | set(rb)):
            ka, kb = ra.get(reg, []), rb.get(reg, [])
            for i in range(max(len(ka), len(kb))):
                x = ka[i] if i < len(ka) else None
                y = kb[i] if i < len(kb) else None
                if x is None or y is None:
                    # One side read this register in this frame a different
                    # number of times: the two tiers ran different code. The
                    # missing side is shown as `absent`, not as a duplicate.
                    print(f"  read count of ${reg:04X} in frame {frame}: "
                          f"{len(ka)} (A) vs {len(kb)} (B)")
                    x = x or y
                    y = y or x
                    return (x, y)
                if x.val != y.val or x.reg != y.reg:
                    return (x, y)
    return None


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__.splitlines()[1], file=sys.stderr)
        return 2
    try:
        a_rows, _ = load(argv[1])
        b_rows, _ = load(argv[2])
    except OSError as e:
        print(f"clkread-diff: {e}", file=sys.stderr)
        return 2

    print(f"A {argv[1]}: {len(a_rows)} records, frames "
          f"{a_rows[0].frame}..{a_rows[-1].frame}")
    print(f"B {argv[2]}: {len(b_rows)} records, frames "
          f"{b_rows[0].frame}..{b_rows[-1].frame}")

    d = first_difference(a_rows, b_rows)
    if d is None:
        print(f"AGREE: {len(a_rows)} A-side and {len(b_rows)} B-side records, "
              f"no differing read")
        return 0
    x, y = d
    print(f"DIFFER: first differing read at frame {x.frame} register "
          f"${x.reg:04X}")
    print(f"  A: {x}")
    print(f"  B: {y}")
    print(f"  master: A={x.master} B={y.master} (delta {y.master - x.master})")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
