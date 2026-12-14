#!/usr/bin/env python3
"""Apply a BPS patch, verifying source, target and patch CRC32s (beat BPS v1 format).

usage: bps_apply.py <source.sfc> <patch.bps> <target.sfc>
"""
import sys
import zlib


def _num(buf, pos):
    data, shift = 0, 1
    while True:
        x = buf[pos]
        pos += 1
        data += (x & 0x7F) * shift
        if x & 0x80:
            return data, pos
        shift <<= 7
        data += shift


def apply(src, patch):
    if patch[:4] != b"BPS1":
        raise ValueError("not a BPS1 patch")
    tail = patch[-12:]
    src_crc, dst_crc, patch_crc = (int.from_bytes(tail[i:i + 4], "little") for i in (0, 4, 8))
    if zlib.crc32(patch[:-4]) != patch_crc:
        raise ValueError("patch CRC mismatch (corrupt patch)")
    if zlib.crc32(src) != src_crc:
        raise ValueError(f"source CRC {zlib.crc32(src):08x} != expected {src_crc:08x}")
    pos = 4
    src_size, pos = _num(patch, pos)
    dst_size, pos = _num(patch, pos)
    meta_size, pos = _num(patch, pos)
    pos += meta_size
    if src_size != len(src):
        raise ValueError("source size mismatch")
    out = bytearray(dst_size)
    out_off = src_rel = dst_rel = 0
    end = len(patch) - 12
    while pos < end:
        cmd, pos = _num(patch, pos)
        action, length = cmd & 3, (cmd >> 2) + 1
        if action == 0:  # SourceRead
            out[out_off:out_off + length] = src[out_off:out_off + length]
            out_off += length
        elif action == 1:  # TargetRead
            out[out_off:out_off + length] = patch[pos:pos + length]
            pos += length
            out_off += length
        else:
            d, pos = _num(patch, pos)
            delta = -(d >> 1) if d & 1 else d >> 1
            if action == 2:  # SourceCopy
                src_rel += delta
                out[out_off:out_off + length] = src[src_rel:src_rel + length]
                src_rel += length
                out_off += length
            else:  # TargetCopy (may overlap: byte by byte)
                dst_rel += delta
                for _ in range(length):
                    out[out_off] = out[dst_rel]
                    out_off += 1
                    dst_rel += 1
    if zlib.crc32(out) != dst_crc:
        raise ValueError("target CRC mismatch")
    return bytes(out)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    with open(sys.argv[1], "rb") as f:
        s = f.read()
    with open(sys.argv[2], "rb") as f:
        p = f.read()
    t = apply(s, p)
    with open(sys.argv[3], "wb") as f:
        f.write(t)
    print(f"ok: {len(t)} bytes, crc32 {zlib.crc32(t):08x}")
