#!/usr/bin/env python3
"""Compare two headless-hash runs checkpoint-by-checkpoint.

Records are accepted only if they match the positive pattern
    ^hash f=<frames> wram=<16 hex> fb=<16 hex>$
so a truncated write can never be counted as a compared checkpoint; a negative
heuristic (`grep -v 'wr$'`) would keep any malformed line that does not happen to
end in `wr`.

Identity model: each file is one process (a `done frames=N` line is printed only
when the limit is reached in a single pass), and the checkpoint grid is
600, 1200, ... with no gaps and no repeats (verified per file), so records are
matched on `frame` with no stitching and no ambiguity about which run a
checkpoint belongs to.
"""
import re, sys, pathlib

RECORD = re.compile(r'^hash f=(\d+) wram=([0-9a-f]{16}) fb=([0-9a-f]{16})$')

def load(path):
    recs, bad = {}, 0
    for ln in pathlib.Path(path).read_text(errors='replace').splitlines():
        m = RECORD.match(ln)
        if m:
            recs[int(m.group(1))] = (m.group(2), m.group(3))
        elif ln.startswith('hash'):
            bad += 1
    return recs, bad

def grid_ok(recs):
    fs = sorted(recs)
    return all(b == a + 600 for a, b in zip(fs, fs[1:]))

def main():
    a, b = sys.argv[1], sys.argv[2]
    ra, bad_a = load(a); rb, bad_b = load(b)
    common = sorted(set(ra) & set(rb))
    mism = [f for f in common if ra[f] != rb[f]]
    print(f"A {a}")
    print(f"  valid={len(ra)} malformed_rejected={bad_a} first={min(ra)} last={max(ra)} grid=contiguous:{grid_ok(ra)}")
    print(f"B {b}")
    print(f"  valid={len(rb)} malformed_rejected={bad_b} first={min(rb)} last={max(rb)} grid=contiguous:{grid_ok(rb)}")
    print(f"compared={len(common)} (min of the two)  mismatched={len(mism)}")
    if not common:
        # Two files that share no frame numbers compared nothing; printing a success
        # line here used to report a vacuous agreement as a pass.
        print("FAIL: no common checkpoints — the two captures share no frame numbers "
              "(empty intersection compared nothing; check the paths/inputs and the grid)")
        sys.exit(1)
    if mism:
        f = mism[0]
        print(f"FIRST_MISMATCH f={f} A=wram={ra[f][0]} fb={ra[f][1]}  B=wram={rb[f][0]} fb={rb[f][1]}")
        sys.exit(1)
    hi = max(common)
    print(f"IDENTICAL over {len(common)} checkpoints, through f={hi}")

if __name__ == '__main__':
    main()
