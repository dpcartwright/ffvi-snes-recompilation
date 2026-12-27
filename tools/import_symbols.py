#!/usr/bin/env python3
"""Phase 1.3: name subroutine entry points in port/recomp/symbols.toml from the disassembly.

  import_symbols.py --authority authority/ff3_us_v1.1.authority.json \
                    --dbg external/ff6/build/en/rom/ff6-en.dbg --out port/recomp/symbols.toml

Entry points = every JSR abs (20 ll hh, same bank) and JSL long (22 ll hh bb) target found in the
authority's verified instructions, plus the reset/NMI/IRQ vectors already in the file. Each is
named from the ca65 debug symbols (a label whose value is that address); unnamed targets get
`sub_BBAAAA`. All entries are emit = false (labels + LLE boundaries only): promotion to AOT is a
Phase 3 decision. Existing entries in --out are preserved (their emit flag wins).
"""
import argparse
import json
import re
import tomllib
from collections import defaultdict
from pathlib import Path

IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def dbg_labels(path):
    """address -> list of label names (type=lab symbols with 24-bit ROM values)."""
    out = defaultdict(list)
    for line in open(path, encoding="utf-8", errors="replace"):
        if not line.startswith("sym\t") or "type=lab" not in line:
            continue
        kv = dict(re.findall(r'(\w+)=("[^"]*"|[^,]*)', line.split("\t", 1)[1]))
        name = kv.get("name", "").strip('"')
        try:
            val = int(kv.get("val", ""), 0)
        except ValueError:
            continue
        if val >= 0xC00000 and IDENT.match(name) and not name.startswith("LOCAL-"):
            out[val].append(name)
    return out


M_IMM = {0x09, 0x29, 0x49, 0x69, 0x89, 0xA9, 0xC9, 0xE9}   # A-sized immediates
X_IMM = {0xA0, 0xA2, 0xC0, 0xE0}                            # index-sized immediates
STOP = {0x40, 0x60, 0x6B, 0x4C, 0x5C, 0x6C, 0x7C, 0xDC, 0x80, 0x82, 0x28, 0xFB, 0x00, 0x02}  # public-ok: 65816 stop-opcode set


def entry_widths(insns, order, idx, entry):
    """Infer (m, x) at `entry` from verified instruction lengths, walking forward in address
    order until each flag is revealed by a sized immediate, changed by REP/SEP, or the
    straight-line path ends. None = not provable from this path."""
    m = x = None
    m_known = x_known = False
    i = idx.get(entry)
    steps = 0
    while i is not None and i < len(order) and steps < 64 and not (m_known and x_known):
        pc = order[i]
        b = insns[pc]
        op = b[0]
        if op in M_IMM and not m_known:
            m, m_known = (1 if len(b) == 2 else 0), True
        elif op in X_IMM and not x_known:
            x, x_known = (1 if len(b) == 2 else 0), True
        elif op in (0xC2, 0xE2) and len(b) == 2:            # REP / SEP: later bits say nothing about entry
            if b[1] & 0x20: m_known = True
            if b[1] & 0x10: x_known = True
        if op in STOP:
            break
        nxt = i + 1
        if nxt >= len(order) or order[nxt] != pc + len(b):
            break                                            # gap: data or another routine
        i, steps = nxt, steps + 1
    return m, x


WIDTH_OPS = {".a8": ("m", 1), ".a16": ("m", 0), ".i8": ("x", 1), ".i16": ("x", 0)}
WIDTH_MACROS = {"longa": {"m": 0}, "shorta": {"m": 1}, "shorta0": {"m": 1}, "longi": {"x": 0},
                "shorti": {"x": 1}, "longai": {"m": 0, "x": 0}, "shortai": {"m": 1, "x": 1},
                "longa_clc": {"m": 0}, "shorta_sec": {"m": 1}}


def source_widths(dbg_path, source_root, wanted):
    """pc24 -> (m, x) declared by the ca65 source at the line that emits `pc24` (the assembler
    state the disassembly author asserted there; needed for the byte-identical rebuild)."""
    import sys as _s
    _s.path.insert(0, str(Path(__file__).resolve().parent))
    from export_ca65_authority import parse_dbg
    files, segs, spans, lines = parse_dbg(dbg_path)
    where = {}
    for fid, n, ltype, sids in lines:
        if ltype == 2:
            continue
        for sid in sids:
            seg, start, size, _ = spans[sid]
            pc = segs.get(seg, 0) + start
            if pc in wanted and pc not in where:
                where[pc] = (files[fid], n)
    state_cache = {}
    out = {}
    for pc, (rel, n) in where.items():
        if rel not in state_cache:
            path = Path(source_root) / rel
            text = path.read_text(errors="replace").splitlines() if path.is_file() else []
            states, cur = [], {"m": None, "x": None}
            for line in text:
                tok = line.split(";", 1)[0].strip().split()
                if tok:
                    t = tok[0].lower()
                    if t.endswith(":") and len(tok) > 1:
                        t = tok[1].lower()
                    if t in WIDTH_OPS:
                        k, v = WIDTH_OPS[t]; cur = dict(cur, **{k: v})
                    elif t in WIDTH_MACROS:
                        cur = dict(cur, **WIDTH_MACROS[t])
                states.append(cur)
            state_cache[rel] = states
        st = state_cache[rel]
        if 1 <= n <= len(st):
            prev = st[n - 2] if n >= 2 else {"m": None, "x": None}
            out[pc] = (prev["m"], prev["x"])
    return out


def entry_points(authority):
    insns = {int(i["pc24"], 16): bytes.fromhex(i["bytes"]) for i in authority["instructions"]}
    starts = set(insns)
    targets = set()
    for pc, b in insns.items():
        if b[0] == 0x20 and len(b) == 3:                       # JSR abs: same bank
            targets.add((pc & 0xFF0000) | b[1] | b[2] << 8)
        elif b[0] == 0x22 and len(b) == 4:                     # JSL long
            t = b[1] | b[2] << 8 | b[3] << 16
            if t < 0xC00000 and 0x40 <= (t >> 16) < 0x7E:
                t |= 0x800000                                          # $40-$7D full mirror -> $C0-$FD
            elif t < 0xC00000 and (t >> 16) & 0x7F < 0x40 and (t & 0xFFFF) >= 0x8000:
                t = 0xC00000 | ((t >> 16) & 0x3F) << 16 | (t & 0xFFFF)  # upper-half mirror -> $C0+
            targets.add(t)
    return sorted(t for t in targets if t in starts), len(targets)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--authority", required=True, type=Path)
    p.add_argument("--dbg", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--source-root", type=Path, help="ca65 source tree (fallback: declared .a8/.i16 state)")
    p.add_argument("--with-names", action="store_true",
                   help="write disassembly (GPL-3) names; only into git-ignored output")
    a = p.parse_args()

    authority = json.loads(a.authority.read_text())
    labels = dbg_labels(a.dbg)
    eps, raw = entry_points(authority)
    insns = {int(i["pc24"], 16): bytes.fromhex(i["bytes"]) for i in authority["instructions"]}
    order = sorted(insns)
    idx = {pc: n for n, pc in enumerate(order)}

    declared = source_widths(a.dbg, a.source_root, set(eps)) if a.source_root else {}
    existing = tomllib.loads(a.out.read_text()).get("func", []) if a.out.exists() else []
    keep = {(int(str(f["bank"]), 0), int(f["addr"], 16)): f for f in existing}
    used = {f["name"] for f in existing}

    added = named = 0
    entries = []
    for t in eps:
        key = (t >> 16, t & 0xFFFF)
        if key in keep:
            continue
        cands = sorted(set(labels.get(t, [])), key=lambda n: (n.startswith("_"), len(n), n))
        # GPL option 2 (owner, 2026-12-02): committed names are address-only; readable names are
        # applied locally at build time by tools/local_names.py. --with-names writes them directly
        # (only for git-ignored output).
        name = cands[0] if (cands and a.with_names) else f"sub_{t:06X}"
        if cands:
            named += 1
        if name in used:
            name = f"{name}_{t:06X}"
        used.add(name)
        m, x = entry_widths(insns, order, idx, t)
        dm, dx = declared.get(t, (None, None))
        entries.append((t, name, (m if m is not None else dm, x if x is not None else dx)))
        added += 1

    lines = [a.out.read_text().rstrip() + "\n"] if a.out.exists() else []
    lines.append("\n# --- Phase 1.3: subroutine entry points from the ff6 disassembly "
                 "(tools/import_symbols.py). emit = false: labels/LLE boundaries only. ---\n")
    for t, name, (m, x) in entries:
        mx = (f"entry_m = {m}\n" if m is not None else "") + (f"entry_x = {x}\n" if x is not None else "")
        lines.append(f'\n[[func]]\nname = "{name}"\naddr = "{t & 0xFFFF:04x}"\nbank = 0x{t >> 16:02x}\nemit = false\n{mx}')
    a.out.write_text("".join(lines))
    km = sum(1 for e in entries if e[2][0] is not None); kx = sum(1 for e in entries if e[2][1] is not None)
    print(f"entry widths proven: m for {km}, x for {kx} of {len(entries)}")
    print(f"{raw} JSR/JSL targets, {len(eps)} land on verified instruction starts; "
          f"added {added} ({named} named from the disassembly, {added - named} sub_*) to {a.out}")


if __name__ == "__main__":
    main()
