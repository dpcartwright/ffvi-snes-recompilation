#!/usr/bin/env python3
"""List differing byte ranges between two ROM images, labelled with ld65 map segments.

usage: first_diff.py <built.sfc> <reference.sfc> [ld65.map] [max_ranges]
HiROM addresses are shown as $C0:0000 + offset.
"""
import re
import sys


def segments(map_path):
    segs = []
    if not map_path:
        return segs
    in_list = False
    for line in open(map_path, errors="replace"):
        if line.startswith("Segment list:"):
            in_list = True
            continue
        if in_list:
            m = re.match(r"^(\S+)\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+([0-9A-F]{6})", line)
            if m:
                segs.append((int(m.group(2), 16), int(m.group(3), 16), m.group(1)))
            elif line.startswith("Exports list") or line.startswith("Imports list"):
                break
    return segs


def seg_for(segs, addr):
    for s, e, name in segs:
        if s <= addr <= e:
            return name
    return "?"


def main(a_path, b_path, map_path=None, max_ranges=20):
    a, b = open(a_path, "rb").read(), open(b_path, "rb").read()
    segs = segments(map_path)
    ranges, i, n = [], 0, min(len(a), len(b))
    while i < n:
        if a[i] != b[i]:
            j = i
            while j < n and (a[j] != b[j] or (j + 8 < n and a[j:j + 8] != b[j:j + 8])):
                j += 1
            ranges.append((i, j))
            i = j
        else:
            i += 1
    print(f"{len(ranges)} differing ranges, {sum(e - s for s, e in ranges)} bytes")
    for s, e in ranges[:int(max_ranges)]:
        addr = 0xC00000 + s
        print(f"  ${addr >> 16:02X}:{addr & 0xFFFF:04X}  len {e - s:6d}  seg {seg_for(segs, addr)}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
