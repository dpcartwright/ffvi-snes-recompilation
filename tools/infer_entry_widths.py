#!/usr/bin/env python3
"""Fill entry widths that symbols.toml leaves unset, from the assembler's own instruction lengths.

  infer_entry_widths.py <authority.json> <symbols.toml> [--check]

tools/import_symbols.py proves a root's entry M/X only from sized immediates on the straight line
from the entry (or from width directives at the label). A missing width defaults to 8-bit in
sync_symbols.py, so a routine assembled for 16-bit X whose first `CPX #imm` sits after a branch got
an M1X1 root, was refused (authority conflict at its 3-byte CPX), and had no compiled variant at all
(2026-12-04: UpdateSprites $C1:2769, UpdateMonsterSprites $C1:27BF and the battle NMI's other
callees ran interpreted every battle frame).

Here every path from the entry is followed (branches, BRA/BRL) until a return, any JMP (it often
lands in another routine's body, assembled for that routine's widths: CheckRunAway $C2:5C1B), or a
call to a callee that may change that flag (infer_exit_widths.flags_changed: REP/SEP of the bit, PLP,
RTI, XCE or unresolved control flow anywhere it can reach); a call to a callee that leaves the flag
alone is stepped over. Along a path, the first sized immediate for a flag is evidence of the entry width
(2-byte = 8-bit, 3-byte = 16-bit); REP/SEP of the flag, PLP, XCE or RTI end that flag's evidence on
that path. A width is filled only if all evidence agrees. Widths already in the file are never
changed. Edits the given file in place (use it on the build copy, never port/recomp/symbols.toml).
--check: compare against the widths already present and report disagreements; writes nothing.
"""
import json
import re
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from infer_exit_widths import call_target, flags_changed  # noqa: E402

M_IMM = {0x09, 0x29, 0x49, 0x69, 0x89, 0xA9, 0xC9, 0xE9}
X_IMM = {0xA0, 0xA2, 0xC0, 0xE0}
BRANCH = {0x10, 0x30, 0x50, 0x70, 0x90, 0xB0, 0xD0, 0xF0}
END = {0x60, 0x6B, 0x40, 0x6C, 0x7C, 0xDC, 0x5C, 0x00, 0x02, 0xDB, 0xCB}
CALL = {0x20, 0x22, 0xFC}
BOTH = {0x28, 0xFB}                    # PLP, XCE (RTI is in END)


def evidence(insns, entry, memo, limit=4000):
    """{'m': set of widths seen, 'x': set} over all paths from entry."""
    seen = {"m": set(), "x": set()}
    work = [(entry, True, True)]       # pc, still looking for m, still looking for x
    visited = set()
    while work and len(visited) < limit:
        pc, lm, lx = work.pop()
        if (pc, lm, lx) in visited or not (lm or lx):
            continue
        visited.add((pc, lm, lx))
        b = insns.get(pc)
        if b is None:
            continue
        op, nxt = b[0], pc + len(b)
        if lm and op in M_IMM:
            seen["m"].add(1 if len(b) == 2 else 0); lm = False
        if lx and op in X_IMM:
            seen["x"].add(1 if len(b) == 2 else 0); lx = False
        if op in (0xC2, 0xE2) and len(b) == 2:
            if b[1] & 0x20: lm = False
            if b[1] & 0x10: lx = False
        if op in BOTH or op in END or op == 0xFC:
            continue
        if op in CALL:
            t = call_target(pc, b)
            cm, cx = flags_changed(insns, t, memo) if t is not None else (True, True)
            lm, lx = lm and not cm, lx and not cx
            work.append((nxt, lm, lx))
            continue
        bank = pc & 0xFF0000
        if op in BRANCH and len(b) == 2:
            work.append((bank | ((nxt + (b[1] - 256 if b[1] & 0x80 else b[1])) & 0xFFFF), lm, lx))
        elif op == 0x80 and len(b) == 2:
            work.append((bank | ((nxt + (b[1] - 256 if b[1] & 0x80 else b[1])) & 0xFFFF), lm, lx)); continue
        elif op == 0x82 and len(b) == 3:
            work.append((bank | ((nxt + int.from_bytes(b[1:3], "little", signed=True)) & 0xFFFF), lm, lx)); continue
        elif op == 0x4C:
            continue                   # JMP abs often lands in another routine's body, assembled for its widths
        work.append((nxt, lm, lx))
    return seen


def main(auth_path, sym_path, check=False):
    a = json.load(open(auth_path))
    insns = {int(i["pc24"], 16): bytes.fromhex(i["bytes"]) for i in a["instructions"]}
    text = Path(sym_path).read_text()
    funcs = tomllib.loads(text).get("func", [])
    fills, agree, disagree, open_ = {}, 0, [], 0
    memo = {}
    for f in funcs:
        pc = (int(str(f["bank"]), 0) << 16) | int(f["addr"], 16)
        ev = evidence(insns, pc, memo)
        for flag, key in (("m", "entry_m"), ("x", "entry_x")):
            proven = next(iter(ev[flag])) if len(ev[flag]) == 1 else None
            if key in f:
                if proven is not None:
                    if proven == f[key]: agree += 1
                    else: disagree.append((f["name"], key, f[key], proven))
            elif proven is not None:
                fills.setdefault(f["name"], {})[key] = proven
            else:
                open_ += 1
    print(f"entry widths: filled {sum(len(v) for v in fills.values())} missing widths on {len(fills)} roots; "
          f"{open_} still unproven; existing widths: {agree} agree, {len(disagree)} disagree")
    for d in disagree[:20]:
        print("  disagree:", *d)
    if check:
        return
    out = []
    for block in re.split(r"(?=^\[\[func\]\]\n)", text, flags=re.M):
        mm = re.search(r'^name = "([^"]+)"\n', block, re.M)
        add = fills.get(mm.group(1)) if mm and block.startswith("[[func]]") else None
        if add:
            block = block.rstrip("\n") + "\n" + "".join(f"{k} = {v}\n" for k, v in sorted(add.items()))
            block += "\n" if not block.endswith("\n\n") else ""
        out.append(block)
    Path(sym_path).write_text("".join(out))


if __name__ == "__main__":
    args = [x for x in sys.argv[1:] if x != "--check"]
    if len(args) != 2:
        sys.exit(__doc__)
    main(*args, check="--check" in sys.argv)
