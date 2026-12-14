#!/usr/bin/env python3
"""Print size, hashes and the internal SNES header of one or more ROM images.

usage: rom_info.py <rom.sfc> [...]
Flags copier headers, identifies LoROM/HiROM/ExHiROM by header location and map mode,
and verifies the internal checksum using the SNES mirroring rule for non-power-of-two sizes.
"""
import hashlib
import sys
import zlib

MAP = {0x20: "LoROM", 0x21: "HiROM", 0x22: "LoROM+SDD1", 0x23: "LoROM+SA-1",
       0x25: "ExHiROM", 0x2A: "ExLoROM?"}


def snes_checksum(d):
    n = len(d)
    p = 1
    while p * 2 <= n:
        p *= 2
    if p == n:
        return sum(d) & 0xFFFF
    head, tail = d[:p], d[p:]
    rep = p // len(tail) if tail else 0
    return (sum(head) + sum(tail) * rep) & 0xFFFF


def score(d, base):
    if base + 0x20 > len(d):
        return -1, None
    h = d[base:base + 0x20]
    cc, ck = h[28] | h[29] << 8, h[30] | h[31] << 8
    s = 0
    if (cc ^ ck) == 0xFFFF:
        s += 4
    if all(0x20 <= c < 0x7F for c in h[:21]):
        s += 2
    if (h[21] & 0xEF) in MAP:
        s += 2
    return s, h


def info(path):
    d = open(path, "rb").read()
    hdr = len(d) % 0x8000 == 512
    if hdr:
        d = d[512:]
    print(f"== {path}")
    print(f"size {len(d)} ({len(d) / 1048576:.2f} MiB){'  [512-byte copier header stripped]' if hdr else ''}")
    print(f"crc32 {zlib.crc32(d):08x}  sha256 {hashlib.sha256(d).hexdigest()}")
    cands = {"LoROM@7FC0": 0x7FC0, "HiROM@FFC0": 0xFFC0, "ExHiROM@40FFC0": 0x40FFC0}
    best = max(cands.items(), key=lambda kv: score(d, kv[1])[0])
    sc, h = score(d, best[1])
    mm = h[21]
    print(f"header at {best[0]} (score {sc}): title {h[:21].decode('ascii', 'replace')!r}")
    print(f"map mode 0x{mm:02x} = {MAP.get(mm & 0xEF, 'unknown')}{' FastROM' if mm & 0x10 else ' SlowROM'}; "
          f"cart type 0x{h[22]:02x}; rom size code 0x{h[23]:02x} ({(1 << h[23]) // 1024} MiB declared); "
          f"sram code 0x{h[24]:02x} ({(1 << h[24]) if h[24] else 0} KiB); region 0x{h[25]:02x}; version 1.{h[27]}")
    cc, ck = h[28] | h[29] << 8, h[30] | h[31] << 8
    calc = snes_checksum(d)
    print(f"checksum {ck:04x} complement {cc:04x} calculated {calc:04x} -> "
          f"{'OK' if calc == ck and (cc ^ ck) == 0xFFFF else 'MISMATCH'}")
    for name, base in cands.items():
        if name != best[0] and score(d, base)[0] >= 6:
            print(f"note: plausible secondary header at {name}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for p in sys.argv[1:]:
        info(p)
