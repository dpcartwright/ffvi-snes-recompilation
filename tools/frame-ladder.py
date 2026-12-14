#!/usr/bin/env python3
"""Frame ladder: run one save under two port builds on an identical dump ladder and
report the first frame whose guest state differs.

    tools/frame-ladder.py <base-exe-dir> <cand-exe-dir> <out-dir> <frames> [saves]

`frames` is a comma-separated list, e.g. "10000,12500,15000,17500,20000"; `saves` is a comma-separated
list of corpus save ids (default: the two the campaign's divergence is known on). Each rung md5-compares
wram/vram/cgram/oam between the two builds, so "diff" is exact and no mask is applied — a mask-level
comparison is `tools/dump-diff.py`'s job, not this one.

Both runs use tools/tas-run.sh with the story-point corpus (TAS_SRAM/TAS_INPUT/FF3_INPUT_OFFSET=0), which
is the documented way to run one corpus save deterministically. Runs are sequential, one process at a time.

    tools/frame-ladder.py build/saverun/v3corpus/w1 build/saverun/paced/w1 /tmp/lad 10000,15000,17500
"""
import os, subprocess, sys, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_EXE, CAND_EXE, OUT, FRAMES = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
SAVES = sys.argv[5].split(",") if len(sys.argv) > 5 else ["ff3_save02-s3", "ff6save23Perfect_TriangleIsland-s1"]
FR = 20000


def md5(p):
    if not os.path.isfile(p):
        return None
    h = hashlib.md5()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def run(exe_dir, out, save, frames):
    wd = os.path.join(out, "w-" + save)
    os.makedirs(wd, exist_ok=True)
    for f in ("FinalFantasyIiiSNESRecomp", "config.ini", "keybinds.ini", "rom.cfg"):
        src = os.path.join(exe_dir, f)
        if os.path.isfile(src):
            dst = os.path.join(wd, f)
            if not os.path.exists(dst) or md5(dst) != md5(src):
                subprocess.run(["cp", src, dst], check=True)
    if os.path.isdir(os.path.join(exe_dir, "Configs")):
        subprocess.run(["cp", "-r", os.path.join(exe_dir, "Configs"), wd + "/"], check=True)
    env = dict(os.environ,
               TAS_SRAM=os.path.join(ROOT, "build/saves/corpus", save + ".srm"),
               TAS_INPUT=os.path.join(ROOT, "build/saves/corpus", save + ".input.txt"),
               FF3_INPUT_OFFSET="0")
    # tas-run.sh writes the script itself from the trailing frame list: turbo on, wait to each frame, dump.
    rc = subprocess.run([os.path.join(ROOT, "tools/tas-run.sh"), wd, os.path.join(out, save),
                         str(FR)] + [str(f) for f in sorted(set(frames))],
                        env=env, stdout=open(os.path.join(out, save + ".run.log"), "w"),
                        stderr=subprocess.STDOUT).returncode
    return rc


def cmp_frame(out, save, f):
    res = {}
    for a in ("wram", "vram", "cgram", "oam"):
        hb = md5(os.path.join(out, "base", save, f"f{f}.{a}.bin"))
        hc = md5(os.path.join(out, "cand", save, f"f{f}.{a}.bin"))
        res[a] = "missing" if hb is None or hc is None else ("same" if hb == hc else "diff")
    return res


def main():
    frames = [int(x) for x in FRAMES.split(",")]
    for s in SAVES:
        print(f"=== {s} ===", flush=True)
        rb = run(BASE_EXE, os.path.join(OUT, "base"), s, frames)
        rc = run(CAND_EXE, os.path.join(OUT, "cand"), s, frames)
        print(f"  base rc={rb} cand rc={rc}", flush=True)
        first = None
        for f in frames:
            r = cmp_frame(OUT, s, f)
            print(f"  f{f}: " + " ".join(f"{k}={v}" for k, v in r.items()), flush=True)
            if first is None and any(v == "diff" for v in r.values()):
                first = f
        print(f"  FIRST_DIVERGING_FRAME={first}", flush=True)


if __name__ == "__main__":
    main()
