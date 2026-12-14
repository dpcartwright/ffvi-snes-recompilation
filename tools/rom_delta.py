#!/usr/bin/env python3
"""Summarise how a patched HiROM image differs from its base, per 64 KiB bank.

usage: rom_delta.py <base.sfc> <patched.sfc>
Banks are labelled by their $C0-$FF HiROM address. Banks beyond the base image are
reported as "new" with a count of bytes that are not $00/$FF padding.
"""
import sys


def main(base_path, patched_path):
    a = open(base_path, "rb").read()
    b = open(patched_path, "rb").read()
    print(f"base {len(a)} bytes, patched {len(b)} bytes")
    total = 0
    for bank in range(len(b) // 0x10000):
        o = bank * 0x10000
        label = f"${0xC0 + bank:02X}"
        if o < len(a):
            changed = sum(1 for i in range(o, o + 0x10000) if a[i] != b[i])
            total += changed
            if changed:
                print(f"{label}  changed {changed:6d}")
        else:
            seg = b[o:o + 0x10000]
            used = sum(1 for x in seg if x not in (0x00, 0xFF))
            print(f"{label}  new     {used:6d} non-padding bytes")
    print(f"total changed bytes inside the base image: {total}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
