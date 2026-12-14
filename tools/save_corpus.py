#!/usr/bin/env python3
"""Build the story-point corpus: one single-slot SRAM image and one input movie per saved game.

  save_corpus.py build <extracted-saves-dir> <out-dir> [--frames N]

The corpus stands in for a full-playthrough replay (Phase 3 exit, docs/plan/phases.md): the erokky TAS
syncs on snes9x but leaves the port by minute 4-5, so late-game code (World of Ruin, Kefka's Tower, the
final battle) is reached from public SNES saves instead. Sources (fetched 2026-12-04, not in git, see
docs/status): fantasyanime.com "Jackie's Perfect Game Saves" (30 points, slot 1) and the site's own
casual set (8 files x 3 slots). Each input directory holds one save's files (*.srm + ReadMe).

Checks per slot: 0xA00-byte slot, 16-bit sum of bytes 0..0x9FD stored little-endian at 0x9FE, slot not
blank. A valid slot k becomes its own 8 KiB image: slot k's bytes in slot 1, slots 2-3 zero, the tail
($1E00-$1FFF: last-slot byte $1FF0, signature 1BE4 at $1FF8) kept, $1FF0 set to 1. The game then opens
the load screen on slot 1 and every entry loads with the same presses.

Input movie (tools/smv_to_input.py format, frames 1-based, offset 0 because nothing replays against
snes9x): A every 60 frames from 300 to 840 (title -> load screen -> slot 1 -> load, measured on the port
2026-12-04), then seeded exploration until --frames: held directions with A pulses (walks, talks,
fights: A on the battle menu is Fight), A bursts, a menu round-trip (X, cursor, A, then B out), B taps
and idle stretches for scenes. The seed is the entry id, so a movie is the same on every run.

Saves are untrusted data: read as bytes, nothing executed. Outputs (*.srm, movies) are game-derived and
stay under build/ (tools/check-no-rom.sh).
"""
import hashlib
import json
import pathlib
import random
import re
import sys

SLOT, SLOTS, SUM_LEN, SRAM_LEN = 0xA00, 3, 0x9FE, 0x2000
B, Y, SELECT, START, UP, DOWN, LEFT, RIGHT, A, X = 0x001, 0x002, 0x004, 0x008, 0x010, 0x020, 0x040, 0x080, 0x100, 0x200
LOAD_PRESSES = range(300, 841, 60)
EXPLORE_FROM = 900


def slot_ok(img, k):
    blk = img[k * SLOT:(k + 1) * SLOT]
    return any(blk[:SUM_LEN]) and (sum(blk[:SUM_LEN]) & 0xFFFF) == (blk[SUM_LEN] | blk[SUM_LEN + 1] << 8)


def single_slot(img, k):
    out = bytearray(SRAM_LEN)
    out[0:SLOT] = img[k * SLOT:(k + 1) * SLOT]
    out[SLOTS * SLOT:] = img[SLOTS * SLOT:]
    out[0x1FF0] = 1
    return bytes(out)


def readme_slots(d):
    """Slot descriptions from the casual set's ReadMe ('- Slot #n -' paragraphs); {} if none."""
    for p in d.iterdir():
        if p.name.lower() == "readme.txt":
            t = p.read_bytes().decode("latin-1").replace("\r", "")
            return {int(m.group(1)): " ".join(m.group(2).split())[:160]
                    for m in re.finditer(r"- Slot #(\d) -\n(.*?)(?=\n\s*\n|\n- Slot)", t, re.S)}
    return {}


def movie(seed, frames):
    rng = random.Random(seed)
    ev = [(f, 4, A) for f in LOAD_PRESSES]
    t = EXPLORE_FROM

    def press(mask, dur=4, gap=8):
        nonlocal t
        ev.append((t, dur, mask)); t += dur + gap

    while t < frames:
        r = rng.random()
        if r < 0.55:                                    # walk, with A pulses (talk, open, fight)
            d = rng.choice((UP, DOWN, LEFT, RIGHT))
            for _ in range(rng.randint(1, 5)):
                ev.append((t, rng.randint(12, 20), d)); t += ev[-1][1]
                ev.append((t, 4, d | A)); t += 4
        elif r < 0.70:                                  # A burst (dialogue, battle turns)
            for _ in range(rng.randint(4, 12)):
                press(A)
        elif r < 0.80:                                  # menu round-trip
            press(X, gap=30)
            for _ in range(rng.randint(0, 5)):
                press(rng.choice((DOWN, UP, RIGHT, LEFT)))
            press(A, gap=40)
            for _ in range(6):
                press(B, gap=16)
        elif r < 0.90:
            press(B, gap=rng.randint(8, 30))
        else:                                           # idle: scenes, battle animations
            t += rng.randint(30, 120)
    return [e for e in ev if e[0] < frames]


def build(src, out, frames):
    out.mkdir(parents=True, exist_ok=True)
    manifest = []
    for d in sorted(p for p in src.iterdir() if p.is_dir()):
        srms = [p for p in d.iterdir() if p.suffix.lower() == ".srm"]
        if len(srms) != 1:
            print(f"skip {d.name}: {len(srms)} .srm files", file=sys.stderr)
            continue
        img = srms[0].read_bytes()
        if len(img) != SRAM_LEN:
            print(f"skip {d.name}: {len(img)} bytes", file=sys.stderr)
            continue
        notes = readme_slots(d)
        for k in range(SLOTS):
            if not slot_ok(img, k):
                continue
            eid = f"{d.name}-s{k + 1}"
            sram = single_slot(img, k)
            (out / f"{eid}.srm").write_bytes(sram)
            ev = movie(eid, frames)
            (out / f"{eid}.input.txt").write_text(
                f"# save_corpus.py: {eid}, {frames} frames, seed = entry id\n"
                + "".join(f"{a}:{n}:{m:x}\n" for a, n, m in ev))
            manifest.append(dict(id=eid, source=f"{d.name}/{srms[0].name}", slot=k + 1,
                                 note=notes.get(k + 1, srms[0].stem), frames=frames,
                                 sram_sha256=hashlib.sha256(sram).hexdigest()))
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"{len(manifest)} entries -> {out}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 3 or a[0] != "build":
        sys.exit(__doc__)
    n = int(a[a.index("--frames") + 1]) if "--frames" in a else 20000
    build(pathlib.Path(a[1]), pathlib.Path(a[2]), n)
