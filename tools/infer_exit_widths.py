#!/usr/bin/env python3
"""Infer callee exit widths from verified caller continuations (Phase 3: clear unproven_call).

  infer_exit_widths.py <authority.json> <cfg-overlay-dir>

For every verified JSR abs / JSL long call site, walk the caller's straight-line code from the
return address (site + length) until each of M and X is revealed by a sized immediate (length
proves the width) or overwritten by REP/SEP. Those widths are the callee's EXIT widths as the
assembler saw them. A callee gets `exit_mx_at <addr24> <m> <x>` only when every observing caller
agrees on both flags and at least one caller proves each flag. Conflicting callers (exit
depends on the entry variant) are skipped and reported. Lines are appended to the overlay's
bank cfg files (git-ignored build output), outside the generated symbols block.

The callers only show the exit widths for the entry widths THEY call with, so a flag is asserted
only if the callee can change it (REP/SEP of that bit, PLP, RTI, XCE, or an unresolved jump or call
on a path from its entry). A flag the callee never touches is the entry width, whatever the
callers saw: a callee that sets one flag, or none, gets `exit_mx_variant` lines (one per entry
variant) that pass the untouched flags through. (2026-12-03:
`exit_mx_at c22861 1 0` on InvertEvade, which never touches X, made the X=8 variant of
UpdateEquipBattle continue as X=16 and pull 16-bit values -- the AOT-resume split at hour-TAS
frame 67,668.)
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

M_IMM = {0x09, 0x29, 0x49, 0x69, 0x89, 0xA9, 0xC9, 0xE9}
X_IMM = {0xA0, 0xA2, 0xC0, 0xE0}
STOP = {0x40, 0x60, 0x6B, 0x4C, 0x5C, 0x6C, 0x7C, 0xDC, 0x80, 0x82, 0x28, 0xFB, 0x00, 0x02,  # public-ok: 65816 stop-opcode set
        0x20, 0x22, 0xFC}   # also stop at the next call: its callee may change widths


def walk(insns, order, idx, start):
    m = x = None
    m_done = x_done = False
    i = idx.get(start)
    steps = 0
    while i is not None and steps < 48 and not (m_done and x_done):
        pc = order[i]
        b = insns[pc]
        op = b[0]
        if op in M_IMM and not m_done:
            m, m_done = (1 if len(b) == 2 else 0), True
        elif op in X_IMM and not x_done:
            x, x_done = (1 if len(b) == 2 else 0), True
        elif op in (0xC2, 0xE2) and len(b) == 2:
            if b[1] & 0x20: m_done = True
            if b[1] & 0x10: x_done = True
        if op in STOP:
            break
        if i + 1 >= len(order) or order[i + 1] != pc + len(b):
            break
        i, steps = i + 1, steps + 1
    return m, x


BRANCH = {0x10, 0x30, 0x50, 0x70, 0x90, 0xB0, 0xD0, 0xF0, 0x80}
UNKNOWN = {0x6C, 0x7C, 0xDC, 0xFC, 0x5C, 0x00, 0x02, 0xDB, 0xCB}   # indirect/long jumps, BRK/COP, STP/WAI
BOTH = {0x28, 0x40, 0xFB}                                        # PLP, RTI, XCE


def call_target(pc, b):
    if b[0] in (0x20,) and len(b) == 3:
        return (pc & 0xFF0000) | b[1] | b[2] << 8
    if b[0] == 0x22 and len(b) == 4:
        t = b[1] | b[2] << 8 | b[3] << 16
        if t < 0xC00000 and 0x40 <= (t >> 16) < 0x7E:
            t |= 0x800000                      # $40-$7D HiROM mirror -> $C0-$FD
        return t
    return None


def flags_changed(insns, entry, memo, active=frozenset()):
    """(m, x): may the routine at `entry` return with that flag different from its entry width?
    Conservative: anything not followed (unknown code, indirect control flow, recursion) is True."""
    if entry in memo:
        return memo[entry]
    if entry in active:
        return (True, True)
    active = active | {entry}
    m = x = False
    seen, work = set(), [entry]
    while work and not (m and x):
        pc = work.pop()
        if pc in seen:
            continue
        seen.add(pc)
        b = insns.get(pc)
        if b is None:
            m = x = True
            break
        op = b[0]
        nxt = pc + len(b)
        if op in (0x60, 0x6B):                 # RTS/RTL: a return of this routine
            continue
        if op in BOTH or op in UNKNOWN:
            m = x = True
            break
        if op in (0xC2, 0xE2) and len(b) == 2:
            m |= bool(b[1] & 0x20); x |= bool(b[1] & 0x10)
        t = call_target(pc, b)
        if t is not None:
            cm, cx = flags_changed(insns, t, memo, active)
            m |= cm; x |= cx
        if op in BRANCH and len(b) == 2:
            work.append((pc & 0xFF0000) | ((nxt + (b[1] - 256 if b[1] & 0x80 else b[1])) & 0xFFFF))
            if op == 0x80:
                continue
        elif op == 0x82 and len(b) == 3:
            work.append((pc & 0xFF0000) | ((nxt + int.from_bytes(b[1:3], "little", signed=True)) & 0xFFFF))
            continue
        elif op == 0x4C and len(b) == 3:
            work.append((pc & 0xFF0000) | b[1] | b[2] << 8)
            continue
        work.append(nxt)
    memo[entry] = (m, x)
    return memo[entry]


def main(auth_path, overlay):
    a = json.load(open(auth_path))
    insns = {int(i["pc24"], 16): bytes.fromhex(i["bytes"]) for i in a["instructions"]}
    order = sorted(insns)
    idx = {pc: n for n, pc in enumerate(order)}
    obs = defaultdict(lambda: {"m": set(), "x": set()})
    for pc, b in insns.items():
        if b[0] == 0x20 and len(b) == 3:
            t = (pc & 0xFF0000) | b[1] | b[2] << 8
        elif b[0] == 0x22 and len(b) == 4:
            t = b[1] | b[2] << 8 | b[3] << 16
            if t < 0xC00000 and 0x40 <= (t >> 16) < 0x7E:
                t |= 0x800000                      # $40-$7D HiROM mirror -> $C0-$FD
        else:
            continue
        if t not in insns:
            continue
        m, x = walk(insns, order, idx, pc + len(b))
        if m is not None: obs[t]["m"].add(m)
        if x is not None: obs[t]["x"].add(x)
    per_bank = defaultdict(list)
    conflicts = partial = transparent = 0
    memo = {}
    for t, o in sorted(obs.items()):
        if len(o["m"]) > 1 or len(o["x"]) > 1:
            conflicts += 1
            continue
        if len(o["m"]) != 1 or len(o["x"]) != 1:
            partial += 1
            continue
        om, ox = next(iter(o['m'])), next(iter(o['x']))
        cm, cx = flags_changed(insns, t, memo)
        if cm and cx:
            per_bank[t >> 16].append(f"exit_mx_at {t:06x} {om} {ox}")
        else:
            transparent += not cm and not cx
            per_bank[t >> 16].extend(
                f"exit_mx_variant {t:06x} {em} {ex} {om if cm else em} {ox if cx else ex}"
                for em in (0, 1) for ex in (0, 1))
    for bank, lines in per_bank.items():
        cfg = Path(overlay) / f"bank{bank:02x}.cfg"
        with open(cfg, "a") as f:
            if cfg.stat().st_size == 0:
                f.write(f"bank = {bank:x}\n")
            f.write("\n# --- exit widths inferred from verified caller continuations "
                    "(tools/infer_exit_widths.py) ---\n" + "\n".join(lines) + "\n")
    whole = sum(ln.startswith("exit_mx_at") for ls in per_bank.values() for ln in ls)
    var = sum(ln.startswith("exit_mx_variant") for ls in per_bank.values() for ln in ls) // 4
    print(f"exit widths: {whole} callees set both flags (exit_mx_at), {var - transparent} set one and "
          f"{transparent} neither (exit_mx_variant pass-through); {conflicts} with conflicting callers, "
          f"{partial} only partly observable (skipped)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
