#!/usr/bin/env python3
"""Compare two per-save snapshot dump directories produced by tools/save-corpus-run.sh.

Usage:
    python3 tools/dump-diff.py <dirA> <dirB> [--frame f20000] [--mask 0x15D0-0x15FC,...]

Both directories hold the dump set for one save run (f<frame>.regs.json, f<frame>.wram.bin,
f<frame>.vram.bin, f<frame>.cgram.bin, f<frame>.oam.bin, f<frame>.fb.bmp, f<frame>.fb.bgrx).
The default frame token is f20000 (f10000 dumps also exist).

WRAM bytes inside the mask (default: the accepted mask from tools/cosim.sh:25-33) are waived
from the divergence verdict; they are still counted and reported. A differing byte inside any
masked range is NOT a divergence; everything outside it is compared byte-for-byte.
regs.json is compared key by key; any differing key is a divergence.

Exit codes: 0 = CLEAN, 1 = DIVERGENT, 2 = usage error / missing dirs.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Files compared for the selected frame, in report order (frame token prefixed to each).
COMPARE_FILES = ("regs.json", "wram.bin", "vram.bin", "cgram.bin", "oam.bin", "fb.bmp", "fb.bgrx")

# Accepted mask from tools/cosim.sh:25-33 ($15D0-$15FC stack-adjacent band, $0630-$0632,
# $F230-$F232 world-map save copy). Inclusive 16-bit WRAM offsets.
DEFAULT_MASK = "0x15D0-0x15FC,0x0630-0x0632,0xF230-0xF232"


def resolve_dir(path: str) -> str:
    """Resolve a dump directory: absolute as-is; a relative path is tried against the repo
    root first, then against the current directory (so `build/...` works from any cwd)."""
    if os.path.isabs(path):
        return path
    candidate = os.path.join(REPO_ROOT, path)
    if os.path.isdir(candidate):
        return candidate
    return path


def parse_mask(spec: str) -> list[tuple[int, int]]:
    """Parse '0x15D0-0x15FC,0x0630-0x0632' into inclusive (lo, hi) byte ranges."""
    ranges: list[tuple[int, int]] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        lo_s, sep, hi_s = part.partition("-")
        if not sep:
            raise ValueError(f"bad mask range: {part!r}")
        lo = int(lo_s, 0)
        hi = int(hi_s, 0)
        if lo > hi:
            raise ValueError(f"mask range reversed: {part!r}")
        ranges.append((lo, hi))
    if not ranges:
        raise ValueError("mask is empty")
    return ranges


def diff_offsets(a_bytes: bytes, b_bytes: bytes) -> list[int]:
    """Offsets of differing bytes; empty when the blobs are equal-length and equal."""
    if len(a_bytes) != len(b_bytes):
        # Size mismatch: every byte past the shorter side also "differs".
        n = min(len(a_bytes), len(b_bytes))
        offs = [i for i in range(n) if a_bytes[i] != b_bytes[i]]
        offs.extend(range(n, max(len(a_bytes), len(b_bytes))))
        return offs
    return [i for i in range(len(a_bytes)) if a_bytes[i] != b_bytes[i]]


def split_masked(offsets: list[int], mask: list[tuple[int, int]]) -> tuple[list[int], list[int]]:
    """Split differing offsets into (inside-mask, outside-mask)."""
    inside, outside = [], []
    for off in offsets:
        if any(lo <= off <= hi for lo, hi in mask):
            inside.append(off)
        else:
            outside.append(off)
    return inside, outside


def hex_off(off: int) -> str:
    return f"0x{off:04X}"


def value_pair(a_bytes: bytes, b_bytes: bytes, off: int) -> str:
    va = f"{a_bytes[off]:02X}" if off < len(a_bytes) else "absent"
    vb = f"{b_bytes[off]:02X}" if off < len(b_bytes) else "absent"
    return f"{va} vs {vb}"


def diff_regs(a: dict, b: dict, prefix: str = "") -> list[str]:
    """Diff two parsed regs.json values recursively; return human-readable differing keys."""
    out: list[str] = []
    for key in sorted(set(a) | set(b), key=str):
        path = f"{prefix}{key}"
        if key not in a:
            out.append(f"{path}: only in B")
            continue
        if key not in b:
            out.append(f"{path}: only in A")
            continue
        av, bv = a[key], b[key]
        if isinstance(av, dict) and isinstance(bv, dict):
            out.extend(diff_regs(av, bv, prefix=f"{path}."))
        elif isinstance(av, list) and isinstance(bv, list):
            if len(av) != len(bv):
                out.append(f"{path}: list length {len(av)} vs {len(bv)}")
            else:
                for i, (x, y) in enumerate(zip(av, bv)):
                    if isinstance(x, dict) and isinstance(y, dict):
                        out.extend(diff_regs(x, y, prefix=f"{path}[{i}]."))
                    elif x != y:
                        out.append(f"{path}[{i}]: {x!r} vs {y!r}")
        elif av != bv:
            out.append(f"{path}: {av!r} vs {bv!r}")
    return out


def compare_file(name: str, path_a: str | None, path_b: str | None,
                 mask: list[tuple[int, int]]) -> bool:
    """Compare one logical file across the two dirs. Returns True when the file is equal."""
    if path_a is None and path_b is None:
        print(f"  {name:<14} MISSING  (absent in both)")
        return True
    if path_a is None:
        print(f"  {name:<14} MISSING  (absent in A: {name})")
        return False
    if path_b is None:
        print(f"  {name:<14} MISSING  (absent in B: {name})")
        return False
    with open(path_a, "rb") as fa, open(path_b, "rb") as fb:
        a_bytes, b_bytes = fa.read(), fb.read()

    if name == "regs.json":
        try:
            diffs = diff_regs(json.loads(a_bytes), json.loads(b_bytes))
        except json.JSONDecodeError as exc:
            print(f"  {name:<14} DIFFER   (unparseable JSON: {exc})")
            return False
        if not diffs:
            print(f"  {name:<14} EQUAL")
            return True
        print(f"  {name:<14} DIFFER   ({len(diffs)} differing key(s))")
        for d in diffs:
            print(f"      {d}")
        return False

    if len(a_bytes) != len(b_bytes):
        print(f"  {name:<14} DIFFER   (size {len(a_bytes)} vs {len(b_bytes)})")
        return False

    offs = diff_offsets(a_bytes, b_bytes)
    if not offs:
        print(f"  {name:<14} EQUAL")
        return True

    if name == "wram.bin":
        inside, outside = split_masked(offs, mask)
        first = (f"; first out-of-mask {hex_off(outside[0])} "
                 f"({value_pair(a_bytes, b_bytes, outside[0])})" if outside else "")
        print(f"  {name:<14} {'DIFFER' if outside else 'EQUAL'}   "
              f"{len(offs)} differing byte(s): {len(inside)} inside mask, {len(outside)} outside{first}")
        return not outside
    print(f"  {name:<14} DIFFER   ({len(offs)} differing byte(s); "
          f"first {hex_off(offs[0])} ({value_pair(a_bytes, b_bytes, offs[0])})")
    return False


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(
        prog="dump-diff.py",
        description="Compare two per-save snapshot dump directories (save-corpus-run.sh output).")
    ap.add_argument("dirA", help="first dump directory (per-save dir)")
    ap.add_argument("dirB", help="second dump directory (per-save dir)")
    ap.add_argument("--frame", default="f20000",
                    help="frame token of the dump files (default: f20000)")
    ap.add_argument("--mask", default=DEFAULT_MASK,
                    help=f"comma-separated 16-bit WRAM ranges allowed to differ (default: {DEFAULT_MASK})")
    args = ap.parse_args(argv)

    frame = args.frame
    if frame.lower().startswith("0x"):
        frame = "0x" + frame[2:].lstrip("0") or "0"
    elif not frame.startswith("f"):
        frame = "f" + frame

    try:
        mask = parse_mask(args.mask)
    except ValueError as exc:
        print(f"usage: bad --mask: {exc}", file=sys.stderr)
        return 2

    dir_a, dir_b = resolve_dir(args.dirA), resolve_dir(args.dirB)
    for label, d in (("dirA", dir_a), ("dirB", dir_b)):
        if not os.path.isdir(d):
            print(f"usage: {label} is not a directory: {d}", file=sys.stderr)
            return 2

    def path(d: str, name: str) -> str | None:
        p = os.path.join(d, f"{frame}.{name}")
        return p if os.path.isfile(p) else None

    print(f"dump-diff: {dir_a} vs {dir_b} (frame {frame})")

    all_equal = True
    for name in COMPARE_FILES:
        eq = compare_file(name, path(dir_a, name), path(dir_b, name), mask)
        all_equal = all_equal and eq

    print(f"VERDICT: {'CLEAN' if all_equal else 'DIVERGENT'}")
    return 0 if all_equal else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
