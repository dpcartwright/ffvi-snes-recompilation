#!/usr/bin/env python3
"""Convert a Snes9x .smv movie (v1, Snes9x 1.43 era) to snesref's frame-exact input format.

  smv_to_input.py info  <movie.smv>
  smv_to_input.py convert <movie.smv> <out.txt> [--controller 1] [--max-frames N] [--offset K]

Output: one `start-frame:duration:hex-mask` event per line (tools/snesref/README.md), mask in the
runner/snesref bit order (B=0x001 Y=0x002 Select=0x004 Start=0x008 Up=0x010 Down=0x020 Left=0x040
Right=0x080 A=0x100 X=0x200 L=0x400 R=0x800). Frames are 1-based snesref retro_run counts; --offset
shifts them. The movie file is untrusted data: it is parsed with struct only, never executed.
"""
import struct
import sys

# Snes9x joypad word -> runner/snesref bit
SNES9X_TO_RUNNER = [(0x8000, 0x001), (0x4000, 0x002), (0x2000, 0x004), (0x1000, 0x008),
                    (0x0800, 0x010), (0x0400, 0x020), (0x0200, 0x040), (0x0100, 0x080),
                    (0x0080, 0x100), (0x0040, 0x200), (0x0020, 0x400), (0x0010, 0x800)]


def header(data):
    if data[:4] != b"SMV\x1a":
        raise ValueError("not an SMV movie")
    version, uid, rerecords, frames = struct.unpack_from("<IIII", data, 4)
    ctrl_mask, opts, sync1, sync2 = struct.unpack_from("<BBBB", data, 0x14)
    state_off, input_off = struct.unpack_from("<II", data, 0x18)
    n_ctrl = bin(ctrl_mask & 0x1F).count("1")
    return dict(version=version, rerecords=rerecords, frames=frames, ctrl_mask=ctrl_mask,
                n_ctrl=n_ctrl, from_reset=bool(opts & 1), pal=bool(opts & 2), opts=opts,
                sync=(sync1, sync2), state_off=state_off, input_off=input_off)


def frames_masks(data, h, controller=1):
    per_frame = 2 * h["n_ctrl"]
    # index of the requested controller among the enabled ones
    enabled = [i + 1 for i in range(5) if h["ctrl_mask"] & (1 << i)]
    if controller not in enabled:
        raise ValueError(f"controller {controller} not in movie (enabled {enabled})")
    slot = enabled.index(controller)
    off = h["input_off"]
    out = []
    for f in range(h["frames"] + 1):            # SMV stores frames+1 samples
        p = off + f * per_frame + 2 * slot
        if p + 2 > len(data):
            break
        w = struct.unpack_from("<H", data, p)[0]
        m = 0
        for s, r in SNES9X_TO_RUNNER:
            if w & s:
                m |= r
        out.append(m)
    return out


def main():
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == "info":
        d = open(a[1], "rb").read()
        print(header(d))
    elif len(a) >= 3 and a[0] == "convert":
        d = open(a[1], "rb").read()
        h = header(d)
        ctrl, maxf, offset = 1, None, 0
        if "--controller" in a: ctrl = int(a[a.index("--controller") + 1])
        if "--max-frames" in a: maxf = int(a[a.index("--max-frames") + 1])
        if "--offset" in a: offset = int(a[a.index("--offset") + 1])
        masks = frames_masks(d, h, ctrl)
        if maxf: masks = masks[:maxf]
        lines, f = [], 0
        while f < len(masks):
            m = masks[f]
            g = f
            while g < len(masks) and masks[g] == m:
                g += 1
            if m:
                lines.append(f"{f + 1 + offset}:{g - f}:{m:03x}")
            f = g
        open(a[2], "w").write(f"# converted from {a[1].rsplit('/', 1)[-1]} ({len(masks)} frames)\n"
                              + "\n".join(lines) + "\n")
        print(f"{len(masks)} frames, {len(lines)} input events -> {a[2]}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
