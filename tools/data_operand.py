#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""data_operand.py — recover the DATA-OPERAND signal: what a routine walks.

docs/research/85 established the ceiling: call graph (fan_in), loop shape and mmio
purpose are the only name signals, and a row whose only fact is a caller count says
nothing about *what the routine does*.  85 named the residual lever as the routine's
own DATA OPERAND — for a table/index/list walker the most informative facts are its
base, the index register that walks it, the element layout, the bound, and the stride.
This tool recovers what the ROM bytes *actually* support and *declines the rest with
an explicit reason*.  A wrong name misleads a reader; an absent one never does — so
this tool never infers what the bytes don't show.

Three structural ceilings, stated up front (these are *why* we decline a lot):

  1. FULL 24-BIT LINEAR BASE.  65816 forms a table address as a *16-bit page* plus
     an 8-bit data-bank register; the bank is in no committed artifact (authority =
     per-instruction bytes only; the node keys carry a start-state M/X but no bank;
     the captures are entry edges, not register traces).  We name only the *16-bit
     page*, and say so — and we name that *only* for the op modes whose 2 operand
     bytes ARE the address in both the 8- and 16-bit accumulator modes (abs,X and
     abs,Y).  The immediate and zero-page-indexed forms are excluded.

  2. ELEMENT WIDTH.  The element size is set by the accumulator flag M, never
     recorded per instruction.  The operand bytes of an `LDA abs,X` *are* the address,
     never a width clue.  We emit a width *only* for an immediate op (`LDA/STA/STA-
     imm` `#imm`) whose operand length encodes M (imm8 = 2 bytes = acc 8; imm16 =
     3 bytes = acc 16) *and only when every immediate in the body agrees*.  Never
     inferred from the mode.  Most rows decline width.

  3. STRIDE / BOUND.  The ISA has no stride/bound field; those are *shapes* we read
     from index arithmetic and compare-against-literal-then-branch.  A bound only
     exists if a *literal* `CPX/CPY #imm` controls a branch in the body, and only if
     the *index* width matches — an acc-16 `CMP #imm16` tells nothing about the
     16-bit index; we decline that.  A `DEX;BNE` carries no count and no bound, so
     it is declined, not reported as if it named one.

A `TableFacts` row carries base + index *only* when a 16-bit-base *index-scaled* data
op (`LDA/STA/INC/DEC abs,X` / `abs,Y`) exists in the body.  Width and bound use the
direct-markers above; stride and element *layout* are declined by rule.  Every omitted
field has an entry in `declines` naming the reason.  A reviewer reads one row and
sees what was *absent* vs *unprovable by our rule*.

The 65816 tables are ISA-derived (6502.org family manual) and *validated* by a
separate capstone cross-check in tools/tests/test_data_operand.py: every opcode we
label 16-bit-base index-scaled is checked against capstone's own operand *widths*
(a 2-operand 16-bit-indexed op has capstone size 3 in both 6502 and 65816 modes;
a 1-operand immediate has size 2 or 3 depending on acc).  We never open a name source
(.asm/.dbg/.map never read) — only bytes.
"""
from __future__ import annotations

import argparse
import bisect
import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import author_names as A5  # reuse the 56 loader (authority bytes + names)

# ============================================================================
# 65816 opcode tables (ISA-derived; the capstone test cross-checks widths).
#
# A 16-bit *base* (the 2 operand bytes literally are an address, in both the 8- and
# 16-bit accumulator modes) exists for exactly these opcodes:
#   abs,X  : low nibble 0xD **and odd high nibble**      (LDA abs,X, STA abs,X …)
#   abs,Y  : low nibble 0x9 **and odd high nibble**      (LDA abs,Y, STA abs,Y …)
#   abs,X store/RMW: low nibble 0xE **and odd high nibble**  (STX, INC, DEC abs,X)
# For all three the 2 operand bytes are the base — no accumulator-mode ambiguity.
#
# *Excluded*, with the reason in a `decline` entry, because the 2 operand bytes are
# NOT an address: low nibble 0xD or 0x9 with an **even** high nibble is abs (no index)
# or an *immediate* (0x89 = BIT abs, 0xA9 = LDA #imm); an *indexed-by-0/1-byte*
# form (dir,X/dir,Y/[$dir],Y) has a 1-byte zero-page base — too small to name as a
# table base honestly.  Long 24-bit forms (low nibble 0xF, 4 bytes) are excluded too;
# the 24-bit-linear issue is ceiling 1 in the docstring.
# ============================================================================

def _abs_idx(low):
    """abs,X/Y opcodes: low nibble `low`, ODD high nibble (even = abs/imm)."""
    return frozenset(op for op in range(256) if (op & 0xF) == low and (op >> 4) & 1)

_X1 = _abs_idx(0xD)           # LDA/STA/… abs,X   (8 ops)
_Y1 = _abs_idx(0x9)            # LDA/… abs,Y       (8 ops)
_X1_RMW = _abs_idx(0xE)        # ASL/ROL/LSR/ROR/STX/DEC/INC abs,X  (8 ops)
# 0x??C is NOT a uniform family: low-nibble C with an *odd* high nibble is mostly
# 65C02 abs (no-index) ops (0x1C/0x3C TRB/TSB, 0x9C/0xDC/0xFC).  Only two are
# 65816 abs,X: 0xBC (LDY abs,X) and 0x9C (STY abs,X).  They are added explicitly —
# a low-nibble rule would silently include 6 non-indexed ops.
_X1 = _X1 | frozenset({0xBC, 0x9C})
_INDEX16 = _X1 | _Y1 | _X1_RMW

# stores among 16-bit-base index-scaled ops, by 65816 ISA (capstone-6502 mnemonic
# verified): STA abs,X 0x9D, STA abs,Y 0x99, STX abs,X 0x9E, STY abs,X 0x9C,
# DEC abs,X 0xDE, INC abs,X 0xFE.  Each is in _INDEX16 above.
_STORE16 = frozenset({0x9D, 0x99, 0x9E, 0x9C, 0xDE, 0xFE})




def _mode(op):
    """(base_width_bytes, index_reg, is_store) for a 16-bit-base index-scaled data
    op, else (None, None, None).  base_width 2 == the 2 operand bytes *are* a 16-bit
    base (the abs-index modes above)."""
    if op in _INDEX16:
        return (2, "X" if op in (_X1 | _X1_RMW) else "Y", op in _STORE16)
    return (None, None, None)



# --- width rule: only *direct immediate* markers prove accumulator width. ---
_WIDTH_PROVERS = frozenset({0xA9, 0xC9})   # LDA #imm, CMP #imm (acc size = element)


# --- branch ops, for the loop + bound tests ---------------------------------
_BRANCH = frozenset({0x10, 0x30, 0x50, 0x70, 0x90, 0xB0, 0xD0, 0xF0, 0x44, 0x64, 0x80, 0x82})  # public-ok: 65816 branch opcode set
_BACK_LONG = 0x82          # BRL (long rel)


def _iter_body(b, starts, lo, hi):
    i = bisect.bisect_left(starts, lo)
    while i < len(starts) and starts[i] <= hi:
        yield i, starts[i], b[starts[i]]
        i += 1


def _next_is_branch(b, starts, i):
    j = i + 1
    return j < len(starts) and b[starts[j]][0] in _BRANCH


# ============================================================================
class TableFacts:
    """Per-routine data-operand facts.  None + a `declines` entry per omission."""

    def __init__(self):
        self.base = None
        self.idx = None
        self.width = None          # 1 | 2 (element bytes), direct marker only
        self.bound = None          # int, literal bound-control op only
        self.bound_pc = None
        self.has_loop = False
        self.declines = []
        self.n_index_ops = 0
        self.fam = None

    def decline(self, field_, why):
        self.declines.append([field_, why])

    def token(self):
        seg = []
        if self.base is not None:
            seg.append("base%04X" % self.base)
        if self.idx:
            seg.append("walk" + self.idx.lower())
        if self.width:
            seg.append("w%d" % self.width)
        if self.bound is not None:
            seg.append("bnd%d" % self.bound)
        return "_".join(seg)

    def to_dict(self):
        return dict(base=self.base, idx=self.idx, width=self.width, bound=self.bound,
                    bound_pc=self.bound_pc, has_loop=self.has_loop,
                    declines=self.declines, token=self.token(), fam=self.fam,
                    n_index_ops=self.n_index_ops)


# ============================================================================
def scan(b, starts, lo, hi):
    """Scan [lo,hi] for data operands; return TableFacts.  Every field is byte-derived
    or declined with a reason naming what the ROM does *not* carry."""
    f = TableFacts()

    # 1. 16-bit-base index-scaled data ops in the body
    ops = []        # (pc, base, idx, is_store)
    for _i, p, bb in _iter_body(b, starts, lo, hi):
        base_b, idx, is_store = _mode(bb[0])
        if base_b == 2 and len(bb) >= 3:
            ops.append((p, bb[1] | (bb[2] << 8), idx, is_store))

    if not ops:
        f.decline("all", "no 16-bit-base index-scaled load/store in body")
        return f


    f.n_index_ops = len(ops)

    # 2. backward loop (short or long rel)
    for _i, p, bb in _iter_body(b, starts, lo, hi):
        op = bb[0]
        if op in _BRANCH and len(bb) >= 2:
            if op == _BACK_LONG and len(bb) >= 3:
                disp = (bb[1] | (bb[2] << 8)) - (0x10000 if bb[2] & 0x80 else 0)
            else:
                disp = bb[1] - 256 if bb[1] & 0x80 else bb[1]
            if ((p + 2 + disp) & 0xFFFFFF) < p:
                f.has_loop = True
                break

    # 3. base = most-frequent 16-bit base (prefer stores; ties -> smallest base).
    # Long (24-bit) ops are *excluded* by _mode(); their 3rd operand byte is a bank,
    # not a *data* bank — ceiling 1.
    cnt = collections.Counter(base for (_p, base, _i, s) in ops if s)
    if not cnt:
        cnt = collections.Counter(base for (_p, base, _i, s) in ops)
    f.base = min(cnt.items(), key=lambda kv: (-kv[1], kv[0]))[0]

    # 4. index = the register walking the chosen base
    f.idx = next((i for (_p, bs, i, _s) in ops if bs == f.base and i), None)

    # 5. family tag: whether the base's op was a store/RMW or a load.
    f.fam = "abs-rmw" if any(s for (_p, bs, i, s) in ops if bs == f.base) else "abs"


    # 6. width: only from a *literal* immediate whose *own* length encodes the
    # accumulator size, and only when every immediate in the body agrees.
    acc = set()
    for _i, p, bb in _iter_body(b, starts, lo, hi):
        if bb[0] in _WIDTH_PROVERS:
            if len(bb) == 3:
                acc.add(2)     # imm16 => acc 16
            elif len(bb) == 2:
                acc.add(1)     # imm8 => acc 8
    if len(acc) == 1:
        f.width = next(iter(acc))
    elif acc:
        f.decline("width", "body mixes acc8 and acc16 immediates")
    else:
        f.decline("width", "no direct immediate accumulator-size marker in body")

    # 7. bound: literal CPX/CPY *#imm8* (0xE0/0xC0) whose next op is a branch.
    # These are 2-byte opcodes with a 1-byte immediate in the 65816; an
    # acc-16 `CMP #imm16` is 3 bytes and tells nothing about the 16-bit index, so
    # it is declined — ceiling 3.
    for _i, p, bb in _iter_body(b, starts, lo, hi):
        if bb[0] in (0xE0, 0xC0) and len(bb) == 2 and _next_is_branch(b, starts, _i):
            f.bound = bb[1]
            f.bound_pc = p
            break
    if f.bound is None:
        f.decline("bound", "no literal 1-byte compare-against-index controlling a branch")

    # 8. stride: declined by rule — see docs/research/87 (the 65816 ISA has no
    # stride; INX/DEY would mean "element width", not a *different* step).
    f.decline("stride", "ISA has no stride; INX/DEY mean width, not a distinct step")

    # 9. element layout & 24-bit base (ceiling 1&2)
    f.decline("layout", "needs element width + split; body rarely proves a split")
    f.decline("base24", "24-bit base needs the $00 data bank; not in authority")
    return f


# ============================================================================
# inputs (identical to author_names_v2's; no name source opened)
# ============================================================================
def load_names(path):
    import tomllib
    doc = tomllib.load(open(path, "rb"))
    return {int(r["pc24"], 16): r for r in doc.get("name", [])}


def load_manifest_nodes(path):
    doc = json.load(open(path, encoding="utf-8"))
    ent_of = collections.defaultdict(list)
    for k, n in doc["nodes"].items():
        m = re.match(r"^([0-9A-Fa-f]{6}):M(\d)X(\d)$", k)
        if m:
            ent_of[int(m.group(1), 16)].append(n)
    return ent_of


# ============================================================================
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--authority", default="authority/ff3_us_v1.1.authority.json")
    ap.add_argument("--names", default="port/recomp/names.toml")
    ap.add_argument("--manifest", default="port/src/gen/program_manifest.json")
    ap.add_argument("--out", default="build/naming/data-operand.jsonl")
    ap.add_argument("--all", action="store_true", help="all rows (default: top N)")
    ap.add_argument("--top", type=int, default=30)
    ap.add_argument("--pc", default="", help="comma hex pcs")
    args = ap.parse_args(argv)

    b, _src, _as_ = A5.load_authority(str(ROOT / args.authority))
    starts = sorted(b)
    names = load_names(ROOT / args.names)
    ent_of = load_manifest_nodes(ROOT / args.manifest)

    pcs = ([int(x, 16) for x in args.pc.split(",") if x] if args.pc
           else sorted(names) if args.all else sorted(names)[: args.top])

    rows = []
    for pc in pcs:
        ks = ent_of.get(pc)
        if not ks:
            continue
        lo = min(k["min_pc24"] for k in ks)
        hi = max(k["max_pc24"] for k in ks)
        f = scan(b, starts, lo, hi)
        f._name = names[pc]["name"]
        f._pc = pc
        rows.append(f)

    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w") as fh:
        for f in rows:
            d = f.to_dict()
            d["name"] = f._name
            fh.write(json.dumps(d, sort_keys=True) + "\n")

    n_tok = sum(1 for f in rows if f.token())
    print("wrote %s: %d rows; %d with token" % (out, len(rows), n_tok), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
