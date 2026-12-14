#!/usr/bin/env python3
"""Phase 2.2 gate helper: compare recomp framedump BMPs with snesref BGRX frames.

  compare_frames.py <recomp_dir with frame_NNNNNN.bmp> <snesref_dir with *.bgrx|raw> [--max-offset 120]

Finds the constant frame offset that best aligns the two runs (boot timing differs by a few
frames between hosts), then reports per-frame exact-match and pixel-difference statistics.
Needs numpy (use .venv312/bin/python).
"""
import argparse
import re
import sys
from pathlib import Path

import numpy as np

W, H = 256, 224


def load_bmp(p):
    b = p.read_bytes()
    off = int.from_bytes(b[10:14], "little")
    w = int.from_bytes(b[18:22], "little", signed=True)
    h = int.from_bytes(b[22:26], "little", signed=True)
    bpp = int.from_bytes(b[28:30], "little")
    px = np.frombuffer(b, np.uint8, offset=off, count=abs(w) * abs(h) * (bpp // 8))
    img = px.reshape(abs(h), abs(w), bpp // 8)[..., :3]
    if h > 0:
        img = img[::-1]
    return img


def load_raw(p):
    a = np.frombuffer(p.read_bytes(), np.uint8)
    return a.reshape(H, -1, 4)[:, :W, :3]


def frames(d, pattern, loader):
    out = {}
    for p in Path(d).iterdir():
        m = re.search(pattern, p.name)
        if m:
            out[int(m.group(1))] = p
    return out, loader


def crop(img):
    # recomp may render widescreen/extra columns; compare the centred 256x224 window
    h, w = img.shape[:2]
    x0 = max(0, (w - W) // 2)
    y0 = max(0, (h - H) // 2)
    return img[y0:y0 + H, x0:x0 + W]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("recomp")
    ap.add_argument("oracle")
    ap.add_argument("--max-offset", type=int, default=120)
    a = ap.parse_args()
    rf, _ = frames(a.recomp, r"frame_(\d+)\.bmp$", load_bmp)
    of, _ = frames(a.oracle, r"(\d+)\.(?:bgrx|raw)$", load_raw)
    if not rf or not of:
        sys.exit(f"no frames: recomp {len(rf)}, oracle {len(of)}")
    rc = {k: crop(load_bmp(v)) for k, v in rf.items()}
    oc = {k: load_raw(v) for k, v in of.items()}
    sample = sorted(rc)[len(rc) // 4::max(1, len(rc) // 40)]
    best = None
    for d in range(-a.max_offset, a.max_offset + 1):
        pairs = [(rc[k], oc[k + d]) for k in sample if k + d in oc]
        if not pairs or len(pairs) < len(sample) // 2:
            continue
        score = sum(int((x != y).any(axis=2).sum()) for x, y in pairs) / len(pairs)
        if best is None or score < best[1]:
            best = (d, score)
    if best is None:
        sys.exit("no frame offset with enough overlapping frames")
    d = best[0]
    exact = diffs = n = 0
    worst = []
    for k in sorted(rc):
        if k + d not in oc:
            continue
        x, y = rc[k], oc[k + d]
        if x.shape != y.shape:
            sys.exit(f"shape mismatch {x.shape} vs {y.shape}")
        bad = int((x != y).any(axis=2).sum())
        n += 1
        exact += bad == 0
        diffs += bad
        worst.append((bad, k))
    worst.sort(reverse=True)
    print(f"offset oracle = recomp {d:+d}; frames compared {n}; pixel-exact {exact} ({100 * exact / n:.1f}%); "
          f"mean differing pixels/frame {diffs / n:.1f} of {W * H}")
    print("worst frames (differing pixels, recomp frame):", worst[:8])


if __name__ == "__main__":
    main()
