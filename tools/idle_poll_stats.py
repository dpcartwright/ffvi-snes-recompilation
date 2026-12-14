#!/usr/bin/env python3
"""Aggregate SNESRECOMP_IDLE_POLL_STATS refusal dumps across a replay corpus.

  idle_poll_stats.py <dir> [<dir> ...] [--sort declines|cycles|pc] [--json]

Every `save-corpus-run.sh` worker leaves the host's stderr at <out>/<save>/stderr.log, and the
instrumented bridge prints one block at exit:

  [idle_poll_stats] 3 declared poll(s)
    $008904 declines=67423 reasons=[irq-armed-or-i-clear=33712 period-out-of-range=33711] steps_interpreted=181244 laps_saved=0 guest_cycles_saved=0

`reasons=[...]` lists every non-zero reason; the older `top3=[...]` form is still parsed, but then a
reason that was not in a given save's top three is MISSING, so totals computed from mixed-format logs
are a floor -- the tool says so when it sees the truncated form. `steps_interpreted=` was added later
and is optional, so both formats parse.

What this answers: the corpus metric counts interpreted cycles, and a declared idle poll that the
bridge declines is counted as interpreted work. Declines per (PC, reason) is the only way to tell
"uncompiled code" apart from "a wait the replay refused to shortcut", and which guard refused it.

`steps_interpreted` is the denominator that makes the rest meaningful. Read the three together:
  declines>0        -> a named guard is refusing the replay; that is fixable per reason.
  declines=0, laps>0, steps~0  -> the poll is replayed and the wait costs nothing. FIXED.
  declines=0, laps>0, steps BIG -> the replay works on the cycles it SEES, but most stepping
                                  never became a candidate at the detector. The cost is NOT a
                                  refusal; look upstream (how the wait is entered, whether the
                                  containing body runs interpreted, whether the state recurs).
  declines=0, laps=0, steps BIG -> the poll machinery never engaged for this PC at all.
"""

import argparse
import collections
import glob
import json
import os
import re
import sys

BLOCK = re.compile(r"^\s+\$([0-9A-Fa-f]{6})\s+declines=(\d+)\s+(top3|reasons)=\[([^\]]*)\]"
                   r"(?:\s+steps_interpreted=(\d+))?\s+laps_saved=(\d+)\s+guest_cycles_saved=(\d+)")
KV = re.compile(r"([A-Za-z0-9_-]+)=(\d+)")


def parse(path):
    """Yield (pc, declines, {reason: n}, steps, laps, cycles, truncated) per dump line.

    `steps_interpreted` is optional so logs from a host built before it was added still parse
    (they report 0, and the table then says so rather than implying no stepping happened)."""
    with open(path, "r", errors="replace") as f:
        for line in f:
            m = BLOCK.match(line)
            if not m:
                continue
            pc = int(m.group(1), 16)
            declines = int(m.group(2))
            truncated = m.group(3) == "top3"
            reasons = {k: int(v) for k, v in KV.findall(m.group(4))}
            steps = int(m.group(5)) if m.group(5) is not None else 0
            yield pc, declines, reasons, steps, int(m.group(6)), int(m.group(7)), truncated


def reading(declines, steps, laps):
    """One-line diagnosis from the three numbers, per the module docstring."""
    if declines:
        return "a named guard is refusing the replay -> fixable per reason"
    if laps and not steps:
        return "replayed; this wait costs nothing"
    if laps and steps:
        return "replay works on what it sees; most stepping never became a candidate"
    if steps:
        return "poll machinery never engaged for this PC"
    return "no activity recorded"


def main(argv):
    ap = argparse.ArgumentParser(prog="idle_poll_stats.py")
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--sort", choices=["declines", "steps", "cycles", "pc"], default="steps")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    files = []
    for d in args.dirs:
        if os.path.isfile(d):
            files.append(d)
            continue
        files.extend(sorted(glob.glob(os.path.join(d, "**", "stderr.log"), recursive=True)))
    if not files:
        print(f"idle_poll_stats: no stderr.log under {' '.join(args.dirs)}", file=sys.stderr)
        return 2

    seen_saves = set()
    any_stats = False
    truncated_seen = False
    pc_declines = collections.Counter()
    pc_laps = collections.Counter()
    pc_cycles = collections.Counter()
    pc_steps = collections.Counter()
    reason_totals = collections.Counter()
    pc_reason = collections.defaultdict(collections.Counter)
    per_save = collections.defaultdict(collections.Counter)

    for path in files:
        save = path.split(os.sep)[-2] if os.sep in path else path
        had = False
        for pc, declines, reasons, steps, laps, cycles, trunc in parse(path):
            had = any_stats = True
            truncated_seen = truncated_seen or trunc
            pc_declines[pc] += declines
            pc_laps[pc] += laps
            pc_cycles[pc] += cycles
            pc_steps[pc] += steps
            for r, n in reasons.items():
                reason_totals[r] += n
                pc_reason[pc][r] += n
            per_save[save][pc] += declines
        if had:
            seen_saves.add(save)

    order = {"declines": lambda p: -pc_declines[p],
             "steps": lambda p: -pc_steps[p],
             "cycles": lambda p: -pc_cycles[p],
             "pc": lambda p: p}[args.sort]
    pcs = sorted(pc_declines, key=order)

    if args.json:
        out = {"logs_scanned": len(files), "logs_with_stats": len(seen_saves),
               "reason_totals": dict(reason_totals),
               "polls": [{"pc": f"${pc:06X}", "declines": pc_declines[pc],
                          "steps_interpreted": pc_steps[pc],
                          "laps_saved": pc_laps[pc], "guest_cycles_saved": pc_cycles[pc],
                          "reading": reading(pc_declines[pc], pc_steps[pc], pc_laps[pc]),
                          "reasons": dict(pc_reason[pc].most_common())} for pc in pcs]}
        print(json.dumps(out, indent=1))
        return 0

    if not any_stats:
        print(f"idle_poll_stats: {len(files)} log(s) scanned, NO refusal dumps found.")
        print("  the run must have SNESRECOMP_IDLE_POLL_STATS=1 in its environment")
        return 1

    print(f"idle_poll_stats: {len(files)} log(s), {len(seen_saves)} with dumps, "
          f"{len(pc_declines)} declared poll PC(s)")
    print(f"  declines by reason (corpus total):")
    for r, n in reason_totals.most_common():
        print(f"    {r:<34} {n:>12,}")
    print(f"  per declared PC:")
    print(f"    {'pc':<10} {'steps_interp':>13} {'declines':>10} {'laps_saved':>11} "
          f"{'cycles_saved':>14}  reading")
    for pc in pcs:
        tops = ", ".join(f"{r}={n:,}" for r, n in pc_reason[pc].most_common(3))
        rd = reading(pc_declines[pc], pc_steps[pc], pc_laps[pc])
        print(f"    ${pc:06X} {pc_steps[pc]:>13,} {pc_declines[pc]:>10,} {pc_laps[pc]:>11,} "
              f"{pc_cycles[pc]:>14,}  {rd}" + (f"  [{tops}]" if tops else ""))
    if not any(pc_steps.values()):
        print("  NOTE: steps_interpreted is zero everywhere -- these logs come from a host built "
              "before that counter existed, so 'no declines' cannot yet be read as 'the detector "
              "never declined'; it may mean the detector never saw these cycles.")
    saves_with = len(seen_saves)
    print(f"  saves reporting: {saves_with}/{len(files)}")
    if truncated_seen:
        print("  NOTE: at least one log used the truncated `top3=` form, so reason totals are a "
              "FLOOR, not the whole population.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
