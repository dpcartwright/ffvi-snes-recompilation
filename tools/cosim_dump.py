#!/usr/bin/env python3
"""Step both co-sim sides in lockstep to a checkpoint, then dump and byte-diff their WRAM.

  cosim_dump.py --a-cmd "..." --b-cmd "..." --at N [--every K] [--env KEY=VAL ...] [--out build/cosim-dump]

Localises a divergence reported by tools/cosim.sh ("first divergence at cp N"): writes
A/B WRAM at checkpoint N (and every K checkpoints before it, if --every is given) and prints the
differing offsets plus each side's `cpu` and `sub` replies. Uses the framework coordinator's Side
class (external/snesrecomp/tools/snes_cosim.py), so the processes start exactly as in a gate run.
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "external/snesrecomp/tools"))
import snes_cosim as sc  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a-cmd", required=True)
    ap.add_argument("--b-cmd", required=True)
    ap.add_argument("--at", type=int, required=True)
    ap.add_argument("--every", type=int, default=0)
    ap.add_argument("--env", action="append", default=[])
    ap.add_argument("--out", default=str(ROOT / "build/cosim-dump"))
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    A = sc.Side("A", 4500, a.a_cmd, 1, 0, a.env)
    B = sc.Side("B", 4501, a.b_cmd, 1, 0, a.env)
    A.connect(); B.connect()
    try:
        for cp in range(1, a.at + 1):
            A.cmd("step 1")
            B.cmd("step 1")
            if cp == a.at or (a.every and cp % a.every == 0):
                pa, pb = out / f"A_{cp:06d}.bin", out / f"B_{cp:06d}.bin"
                A.cmd(f"dumpram {sc._host_path(str(pa))}")
                B.cmd(f"dumpram {sc._host_path(str(pb))}")
                da, db = pa.read_bytes(), pb.read_bytes()
                diffs = [i for i in range(min(len(da), len(db))) if da[i] != db[i]]
                print(f"cp {cp}: {len(diffs)} WRAM bytes differ: "
                      + " ".join(f"{i:05X}:{da[i]:02X}/{db[i]:02X}" for i in diffs[:24]))
        print("A cpu:", A.cmd("cpu"))
        print("B cpu:", B.cmd("cpu"))
    finally:
        A.close()
        B.close()


if __name__ == "__main__":
    main()
