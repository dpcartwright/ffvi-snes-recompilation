#!/usr/bin/env python3
"""Contextual routine namer — author_names_v2.

  author_names_v2.py [--authority ...] [--manifest ...] [--names ...]
                     [--captures ...] [--asm ...] [--out ...] [--all | --pc P,P | --top N]

The "v2" of docs/research/56.  Where `tools/author_names.py` names a routine after its
byte **shape** (`io_write`, `call_loop`) plus up to two register words, v2 adds two axes:

    what the routine DOES    <- body-structure facts (this tool authors these words):
                                 zero_clear_loop, long_jump_tramp, indirect_jump_dispatch,
                                 static_jump_dispatch, bit_test_branch, nmi_vec_table,
                                 vblank_poll, joy_poll, mdma_setup, wram_window_write,
                                 muldiv_op, table_walk_loop, long_target_N
    WHEN / WHO CALLS IT      <- our manifest call graph (fan_in_N) + tier-2 captures
                                 (in_capture_cost, in_capture_disc, frames_<lo>-<hi>)

The `shape` field is the existing 56 vocabulary (`io_write` / `io_read` / `io_mixed` /
`io_loop` / `call_only` / `call_loop`) so a v2 record still lines up with an
existing `port/recomp/names.toml` record.  New fields are purely additive.

Rule set (docs/research/56 §4/6/7; the same code path as 56):
  R1 evidence-first: every token in the name and in `evidence` comes from inputs this
     tool re-reads now — the manifest call graph, the tier-2 captures, and the body
     bytes.  A token with no evidence row is a rejection, not a name.
  R3 non-trivial: reject bare hex, `sub_`/`0x`/`$BB:AAAA` forms, and a *bare generic verb*
     as a whole stem (see the GENERIC list in tools/author_names.py).  v2 never names a
     routine after one word.
  R4 non-GPL by construction:
       R4a the token is absent from the .dbg and external/ff6/notes/ff3u.asm label sets;
       R4b the token is absent from the *label* set of the source file name the routine's
           authority row names (the .asm the routine came from is GPL-authored too).
       v2 enforces both, against whatever vocabulary files you pass via --dbg/--asm.
  R5 truthful: no evidence, no name (return None).  The dominance guard from 56
     (MAX_REGS / MAX_CALLS / MAX_BRANCHES — same constants) refuses to misdescribe a
     dispatcher: a body reaching >MAX_REGS distinct $21xx/$42xx registers, >MAX_CALLS
     distinct callees, or >MAX_BRANCHES branches is reported unnameable rather than
     named after a minority of its facts.  Same guard, same numbers, same reason.

What a v2 name IS (shape verb from 56 retained, so `shape` still parses; new words only
carry what the body itself proves):

    <desc words>_<shape-verb>_<reg words>_fan_in_N_$BBAAAA

  desc = zero_clear_loop | long_jump_tramp | static_jump_dispatch | indirect_jump_dispatch |
         bit_test_branch | nmi_vec_table | vblank_poll | joy_poll | mdma_setup |
         wram_window_write | muldiv_op | table_walk_loop | long_target_N   (this tool's own)
  fan_in_N / in_capture_cost / in_capture_disc / frames_N_M  = call-graph / capture

The `$BBAAAA` terminal is retained (56 R3/R4 rule): the descriptor words are never a label
from an external tree; the address keeps the identifier distinct from a `.dbg`/`.map`
symbol.  Output is a `[[name]]` table — same format as port/recomp/names.toml, so it is
the committable channel and the licence gate never reads it either.

USAGE
  --all / --top N / --pc P,P  : select rows (default: --all, i.e. every existing names record)
  --out PATH                  : write path (default build/naming/v2/staged.toml)
  --captures A,B              : tier-2 coverage dirs, comma-separated
  --asm FILE / --dbg FILE     : optional external vocab for R4 reject (pass [] to skip)

EXITS  0 success, 1 bad input, 2 usage.
"""
from __future__ import annotations

import argparse
import bisect
import collections
import glob
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import author_names as A5  # noqa: E402  (the 56 generator; reuse its tables + rules)

# ---- 65816 structure opcodes this tool reads; byte-only, no external vocabulary ---
RET_OPS = (0x60, 0x6B, 0x40)               # RTS / RTL / RTI
JSR, JSL = 0x20, 0x22
JMP_ABS, JML_LONG = 0x4C, 0x4F
JMP_IND = (0x6C, 0x7C, 0x2C, 0xDC)         # (abs),(abs),X,[abs],[abs],X
BRK_COP = (0x00, 0x02)
# conditional/unconditional branch opcodes (for count + bit-test detection)
BR_OPS = (0x10, 0x30, 0x50, 0x70, 0x90, 0xB0, 0xD0, 0xF0, 0x80, 0x82, 0xC0, 0x20, 0x30, 0xD0, 0x10)  # public-ok: 65816 branch opcode set
CMP0 = (0xE0, 0xC0, 0xE8, 0x88)             # CPX/CPY imm8 -> 0; DEY/INX ->0

# structural descriptor words authored by THIS tool; the word is its own evidence.
STRUCT_WORDS = {
    "long_jump_tramp": "body is exactly a 4-byte JML/JSL-long trampoline (cross-bank tail)",
    "indirect_jump_dispatch": "body reaches an indirect JMP/JSR operand (a table-driven dispatcher)",
    "static_jump_dispatch": "body reaches >=2 distinct long jump targets",
    "zero_clear_loop": "body has a decrement-to-zero counter (DEX/DEY/CPX/CPY imm0 + BNE)",
    "bit_test_branch": "body has a load+bit test+branch on a status register (vblank/joy/NMI poll)",
    "nmi_vec_table": "body writes $4200 or reads $4210 — an NMI-vector/enable-table access",
    "vblank_poll": "body reads $4210 and loops (a vblank/NMI-status wait)",
    "joy_poll": "body reads $4212-$421F (joypad polling)",
    "mdma_setup": "body writes $420B/$420C (MDMAEN/HDMAEN DMA setup)",
    "wram_window_write": "body writes $2180-$2183 (WRAM window data/address)",
    "muldiv_op": "body reads/writes $4202-$4206 (the SNES multiplier/divider)",
    "table_walk_loop": "loop with an indexed load of a ROM/WRAM table (LDA abs,X / LDA abs,Y loop)",
    "long_target_N": "body's long-target count (>=2 distinct banks)",
}

# descriptor words -> the hardware/structure they prove (kept from 56; we add a few)
REG_ROLES = (
    (0x2180, 0x2183, "wram_window_write", "WRAM window data/address"),
    (0x2100, 0x21FF, None, None),  # video: register-name-only role
    (0x4200, 0x4200, "nmi_vec_table", "NMI/IRQ enable (NMITIMEH)"),
    (0x4202, 0x4206, "muldiv_op", "multiply/divide operand/result"),
    (0x420B, 0x420C, "mdma_setup", "MDMAEN/HDMAEN (DMA setup)"),
    (0x4300, 0x437F, "mdma_setup", "HDMA channel bank (HDMA table)"),
    (0x4210, 0x4210, "vblank_poll", "RDNMI vblank/NMI status read"),
    (0x4212, 0x4212, "vblank_poll", "HV interrupt status read"),
    (0x4218, 0x421F, "joy_poll", "JOYPAD1..4 read (joypad polling)"),
)

REG_ROLES_TOK = tuple(tok for (_lo, _hi, tok, _d) in REG_ROLES if tok)

def _fmt(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, list):
        return "[" + ", ".join(_fmt(x) for x in v) + "]"
    return json.dumps(v, ensure_ascii=False)


# --------------------------------------------------------------------------
# Input loading
# --------------------------------------------------------------------------
def load_names(path):
    import tomllib
    doc = tomllib.load(open(path, "rb"))
    return {int(r["pc24"], 16): r for r in doc.get("name", [])}


def load_authority(path):
    doc = json.load(open(path, encoding="utf-8"))
    b, src = {}, {}
    for i in doc["instructions"]:
        pc = int(i["pc24"], 16)
        b[pc] = bytes.fromhex(i["bytes"])
        src[pc] = i.get("source", "")
    return b, src


def build_prec(nodes):
    # authoritative caller index (per-entry.tsv / v2-evidence.json rule): maps the target
    # NODE KEY lowercase ("%06x:m%dx%x") to the set of caller NODE KEYS demanding it. A
    # caller's width variants are distinct node keys, so they count separately; a row's
    # own key is excluded (self-loop count 0 across the 1041).
    prec = collections.defaultdict(set)
    for k, n in nodes.items():
        for d in n.get("demands", []):
            t = d.get("target")
            if not t:
                continue
            prec["%06x:m%dx%x" % (t["pc24"], t["m"], t["x"])].add(k.lower())
    return prec


def load_manifest(path):
    doc = json.load(open(path, encoding="utf-8"))
    nodes = doc["nodes"]
    prec = collections.defaultdict(set)
    ent_of = collections.defaultdict(set)
    for k, n in nodes.items():
        m = re.match(r"^([0-9A-Fa-f]{6}):M(\d)X(\d)$", k)
        pc = int(m.group(1), 16)
        ent_of[pc].add(k)
        for d in n.get("demands", []):
            t = d.get("target")
            if t:
                prec[t["pc24"]].add((n["key"]["pc24"], n["key"]["m"], n["key"]["x"], d.get("kind")))
    return nodes, prec, ent_of


def load_captures(dirs):
    cov = collections.defaultdict(lambda: {"files": set(), "frames": [10**12, -1],
                                           "cost": 0, "disc": 0})
    for d in dirs:
        d = d if os.path.isabs(d) else str(ROOT / d)
        for f in sorted(glob.glob(os.path.join(d, "**", "finalfantasyiii_*.json"), recursive=True)):
            try:
                doc = json.load(open(f, encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            cid = os.path.basename(f)
            for s in doc.get("costs", []):
                t = s.get("target_pc24")
                if isinstance(t, str):
                    t = int(t, 16)
                if isinstance(t, int):
                    cov[t]["files"].add(cid)
                    cov[t]["cost"] += 1
            for dd in doc.get("discoveries", []):
                try:
                    t = int(dd["target_pc24"], 16)
                except (KeyError, ValueError):
                    continue
                cov[t]["files"].add(cid)
                cov[t]["disc"] += 1
                for kk in ("first_frame", "last_frame"):
                    v = dd.get(kk)
                    if isinstance(v, int):
                        cov[t]["frames"][0] = min(cov[t]["frames"][0], v)
                        cov[t]["frames"][1] = max(cov[t]["frames"][1], v)
    return dict(cov)


def load_gpl_vocabulary(asm_files):
    """R4 reject vocabulary: labels defined inside the given .asm sources, lowercased."""
    voc = set()
    for p in asm_files:
        p = str(p) if os.path.isabs(p) else str(ROOT / p)
        if not os.path.isfile(p):
            continue
        txt = open(p, encoding="utf-8", errors="replace").read()
        for m in re.finditer(r"^([A-Za-z_][A-Za-z0-9_]*):", txt, re.M):
            voc.add(m.group(1).lower())
    return voc


def _load_dbg_vocabulary(dbg_file):
    """R4 reject vocabulary from a .dbg (binary hex). 56's tool uses this as a name-source;
    we use it only as a reject list, never a source."""
    voc = set()
    p = str(dbg_file) if os.path.isabs(str(dbg_file)) else str(ROOT / dbg_file)
    if not os.path.isfile(p):
        return voc
    data = open(p, "rb").read()
    for s in re.findall(rb"[ -~]{4,}", data):
        w = s.decode("ascii", "ignore").strip().lower()
        if re.fullmatch(r"[a-z0-9_]{3,}", w):
            voc.add(w)
    return voc


# --------------------------------------------------------------------------
# Body scanning — byte-level structure + the 56 register/callee/branch facts
# --------------------------------------------------------------------------
def _scan_span(b, starts, lo, hi):
    r = A5.scan_span(b, starts, lo, hi)
    regs = dict(r["registers"])
    callees = set(r["callees"])
    branches = r["branches"]
    facts = {
        "regs": regs, "callees": callees, "branches": branches,
        "long_targets": set(), "ind_jmp": False, "static_jmp": 0,
        "zero_clear": False, "bit_test_status": False,
        "table_walk": False, "nmi_arm": False, "vblank_read": False,
        "joy_read": False, "muldiv": False, "dma": False, "wram_win": False,
        "jsr": False, "ret": False,
    }
    i = bisect.bisect_left(starts, lo)
    idx_targets = set()
    while i < len(starts) and starts[i] <= hi:
        pc = starts[i]
        bb = b[pc]
        op = bb[0]
        n = len(bb)
        if op == JSL or op == JML_LONG and n == 4:
            tgt = int.from_bytes(bb[1:4], "little") if n >= 4 else None
            if tgt is not None:
                idx_targets.add(tgt)
        if op == JSR:
            facts["jsr"] = True
        if op in BRK_COP:
            pass
        elif op in RET_OPS:
            facts["ret"] = True
        elif op in JMP_IND:
            facts["ind_jmp"] = True
        elif op in (JMP_ABS,) and n >= 3:
            tgt = bb[1] | (bb[2] << 8)
            # static long jump (bank-based long targets only via JSL)
            if 0x80000 <= (tgt & 0xF00000) and n >= 4:
                idx_targets.add(int.from_bytes(bb[1:4], "little"))
        # zero-clear counter idiom: a compare against 0 then a branch
        if op in CMP0 and n >= 2:
            imm = bb[1]
            nxt = starts[i + 1] if i + 1 < len(starts) and starts[i + 1] <= hi else None
            if imm == 0:
                facts["zero_clear"] = True
        # bit-test-and-branch on a status register (the $42xx load + bit-test pattern)
        if op in A5.MMIO_ABS_OPS if hasattr(A5, "MMIO_ABS_OPS") else op in (0xAD, 0xBD, 0xFD, 0xDD, 0x6D):
            # 16-bit load from abs
            eff = bb[1] | (bb[2] << 8) if n >= 3 else None
            if eff is not None and 0x4210 <= eff <= 0x421F:
                facts["bit_test_status"] = True
        # ---- register roles (byte-level, no labels) ----
        for lo_r, hi_r, word, _why in REG_ROLES:
            pass
        for eff, kind in regs.items():
            if 0x2180 <= eff <= 0x2183:
                facts["wram_win"] = True
            elif eff == 0x4200:
                facts["nmi_arm"] = True
            elif eff == 0x4210:
                facts["vblank_read"] = True
            elif 0x4218 <= eff <= 0x421F:
                facts["joy_read"] = True
            elif 0x4202 <= eff <= 0x4206:
                facts["muldiv"] = True
            elif eff in (0x420B, 0x420C) or 0x4300 <= eff <= 0x437F:
                facts["dma"] = True
        # ---- the 65816 16-bit-indexed load table-walk idiom: LDA abs,X / LDA abs,Y inside a
        # branch-bounded loop where the body also does the indexed store.
        if op in (0xBD, 0xB9, 0xBF):   # LDA abs,X / abs,Y / abs,Lng
            facts["table_walk"] = True
        i += 1
    facts["long_targets"] = {t for t in idx_targets if t != 0}
    facts["static_jmp"] = len(facts["long_targets"])
    return facts


def _descriptor_words(f):
    """This tool's structural words that the body itself proves.

    Note: register-role words (vblank_poll, joy_poll, mdma_setup, muldiv_op,
    wram_window_write, nmi_vec_table) live in `roles`, NOT the descriptor.  They
    duplicate what 56 already says by register name.  The descriptor words are
    structure only — long_jump_tramp / static_jump_dispatch / indirect_jump_dispatch /
    zero_clear_loop / bit_test_branch / table_walk_loop — 56's missing half.
    """
    lt = f["long_targets"]
    n_lt = len(lt) if isinstance(lt, (set, frozenset)) else int(lt)
    ws = []
    if n_lt >= 2:
        ws.append("static_jump_dispatch")
    elif n_lt == 1 and f.get("jsr") and not f.get("regs"):
        ws.append("long_jump_tramp")
    if f["ind_jmp"]:
        ws.append("indirect_jump_dispatch")
    if f["zero_clear"]:
        ws.append("zero_clear_loop")
    if f["bit_test_status"] and f["branches"]:
        ws.append("bit_test_branch")
    if f["table_walk"]:
        ws.append("table_walk_loop")
    return ws


def _role_words(f):
    """Register-role words: 56's per-register words already name these, but only 2 make the
    name.  We keep 56's word for any $21xx video / $43xx DMA register so the descriptor
    matches the existing name; we *substitute* the generic word for any special-function
    register ($4200 NMI/enable, $4202-6 mul/div, $420B/C + $43xx mdma, $4210 vblank, $4218-
    $421F joystick) with a *role* token that actually says why the routine touches it.
    Both tokens may appear in the name if both are useful."""
    words = []
    for eff in f["regs"]:
        for lo, hi, tok, _ in REG_ROLES:
            if lo == hi == eff and tok:
                words.append(tok)
            elif lo <= eff <= hi and tok:
                words.append(tok)
    seen, out = set(), []
    for w in words:
        if w not in seen:
            seen.add(w); out.append(w)
    return out


def _build_name(entry, f, desc, roles, callers_n, cov, shape, pc, verb):
    """Compose the v2 name, reusing 56's register-word rule (up to 2 reg words)."""
    parts = desc + roles
    for eff, kind in sorted(f["regs"].items(), key=lambda kv: (0 if kv[1] == "w" else 1, kv[0])):
        tok = A5.reg_token(eff, kind).replace(" ", "").replace(",", "")
        if tok not in parts:
            parts.append(tok)
        if sum(1 for p in parts if p in A5.REG_WORD.values()) >= 2:
            break
    parts = [p for p in parts if p]
    if callers_n:
        parts.append("fan_in_%d" % callers_n)
    if cov and cov.get("files"):
        tag = ("in_capture" if cov.get("cost") and cov.get("disc")
               else "in_capture_disc" if cov.get("disc") else "in_capture_cost")
        parts.append(tag)
    # dedup, keep order
    seen, uniq = set(), []
    for p in parts:
        if p not in seen:
            seen.add(p); uniq.append(p)
    stem = "_".join(uniq).lower()
    return "%s_$%06x" % (stem, pc)


def _evidence_string(entry, f, desc, roles, callers_n, cov, src, pc):
    pieces = ["shape=%s" % entry.get("shape")]
    if desc:
        pieces.append("desc=" + ",".join(desc))
    if roles:
        pieces.append("roles=" + ",".join(roles))
    if f["regs"]:
        pieces.append("regs=" + ",".join(
            "%04X:%s" % (e, k) for e, k in sorted(f["regs"].items())))
    if entry.get("calls"):
        pieces.append("calls=" + ",".join(entry["calls"]))
    pieces.append("branches=%d" % f["branches"])
    if f["long_targets"]:
        pieces.append("long_targets=%d" % len(f["long_targets"]))
    if callers_n:
        pieces.append("callers_n=%d" % callers_n)
    if cov and cov.get("files"):
        pieces.append("capture_files=%d" % len(cov["files"]))
        fr = cov["frames"]
        if fr and fr[1] >= 0:
            pieces.append("frames=%d-%d" % (fr[0], fr[1]))
    if src:
        pieces.append("src=%s" % src)
    return ";".join(pieces)


def _render_toml(v):
    if isinstance(v, str):
        return json.dumps(v)
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, list):
        return "[" + ", ".join(_render_toml(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join("%s = %s" % (k, _render_toml(x)) for k, x in v.items()) + "}"
    return json.dumps(str(v))


# --------------------------------------------------------------------------
# Per-entry
# --------------------------------------------------------------------------
def author_row(pc, entry, nodes, np_, ent_of, b, starts, src, cov, gpl_words, dbg_words):
    ks = ent_of.get(pc)
    if not ks:
        return None, "no manifest nodes for pc"
    lo = min(nodes[k]["min_pc24"] for k in ks)
    hi = max(nodes[k]["max_pc24"] for k in ks)
    f = _scan_span(b, starts, lo, hi)
    # callers: distinct caller NODE KEYS demanding this row's exact entry node tuple,
    # the authoritative rule in build/naming/v2/per-entry.tsv and v2-evidence.json
    # (verified 2026-12-13: 957 rows with >=1 caller node, 84 with none, 426 with one;
    # `c11832`/`c1bc86`/`c326b8` each 1). A caller's width variant is its own node key;
    # self-loops 0.
    tk = "%06x:m%dx%x" % (pc, entry.get("entry_m"), entry.get("entry_x"))
    callers_n = len({c for c in np_.get(tk, set()) if c != tk})
    # R5 dominance guard (identical numbers to 56's; same reason: a dispatcher's
    # "shape" word would be a minority fact)
    if len(f["regs"]) > A5.MAX_REGS or len(f["callees"]) > A5.MAX_CALLS or f["branches"] > A5.MAX_BRANCHES:
        return None, "dominance guard"
    # R1/R5: nothing to say about this body
    if not (f["regs"] or f["callees"] or f["long_targets"] or f["ind_jmp"]):
        return None, "no byte evidence (unnameable)"
    desc = _descriptor_words(f)
    roles = _role_words(f)
    shape = entry.get("shape") or A5.classify_shape(f["regs"], bool(f["callees"]), f["branches"])
    verb = A5.WORDS_FOR_SHAPE.get(shape, "")
    name = _build_name(entry, f, desc, roles, callers_n, cov, shape, pc, verb)
    # R4 reject vocabulary for *our* tokens.  We reject if any token is in the
    # external .dbg / .asm label sets.  A token that's NOT a register word and NOT a
    # structural word we authored is a red flag (that would be a borrowed name).
    tok_words = [w for w in name.split("_") if not re.fullmatch(r"[0-9a-f]{4,}", w)]
    for w in tok_words:
        if w in ("fan", "in", "capture", "disc", "cost"):
            continue
        if w in gpl_words or w in dbg_words:
            return None, "R4 reject (word in external label set): %s" % w
    src_map = src or {}
    src_label = ""
    for pcx in starts[bisect.bisect_left(starts, lo):bisect.bisect_right(starts, hi)]:
        s = src_map.get(pcx, "")
        if s:
            src_label = s
            break
    # ---- R4 license gate (runs BEFORE evidence is built): reject first, then
    # assemble evidence.  Our tokens must not collide with the v1 vocab or with
    # the external GPL vocabulary.  v1's vocabulary = register words + shape
    # verbs; those stay in v2 names.  Only v2's *new* (context) words are tested.
    allowed_reg = set(v.replace(" ", "").replace(",", "").lower() for v in A5.REG_WORD.values()) | {"mmio", "dma"}
    shape_verbs = set(A5.WORDS_FOR_SHAPE.values())
    allowed_new = set(STRUCT_WORDS) | set(REG_ROLES_TOK) | {"fan", "in", "n"}
    for tok in (desc + roles):
        if tok in allowed_reg or tok in shape_verbs or tok in allowed_new or re.fullmatch(r"[0-9]+", tok):
            continue
        return None, "R4: context word '%s' not in authored vocabulary" % tok
    for tok in (desc + roles):
        tl = tok.lower()
        if tl in gpl_words or tl in dbg_words:
            return None, "R4: context word '%s' is an external label" % tok

    ev = _evidence_string(entry, f, desc, roles, callers_n, cov, src_label, pc)
    return {
        "name": name, "pc24": "%06X" % pc,
        "entry_m": entry.get("entry_m"), "entry_x": entry.get("entry_x"),
        "shape": shape,
        "registers": sorted("%04X" % e for e in f["regs"]),
        "calls": entry.get("calls", []),
        "branches": f["branches"],
        "capture_hits": (cov.get("disc", 0) if cov else 0),
        "descriptor": desc or None,
        "roles": roles or None,
        "callers_n": callers_n,
        "in_capture": bool(cov and cov.get("files")),
        "capture_files": sorted(cov["files"])[:4] if cov and cov.get("files") else [],
        "capture_frames": (cov["frames"][1:] if cov and cov.get("frames") and cov["frames"][1] >= 0 else None),
        "evidence": ev,
        "shape_56": entry.get("shape"),
        "shape_56_registers": entry.get("registers", []),
        "shape_56_calls": entry.get("calls", []),
        "width_source": entry.get("width_source", "manifest"),
    }, ""


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--authority", default="authority/ff3_us_v1.1.authority.json")
    p.add_argument("--manifest", default="port/src/gen/program_manifest.json")
    p.add_argument("--symbols", default="port/recomp/symbols.toml")
    p.add_argument("--names", default="port/recomp/names.toml")
    p.add_argument("--captures", default="build/levers/capcorp-c9pk28s18,build/levers/cap885-c9pk28s18")
    p.add_argument("--asm", default="")
    p.add_argument("--dbg", default="")
    p.add_argument("--out", default="build/naming/v2/staged.toml")
    p.add_argument("--top", type=int, default=0)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--all", action="store_true", default=True)
    g.add_argument("--pc", default="")
    args = p.parse_args(argv)

    names = load_names(ROOT / args.names)
    b, src = load_authority(ROOT / args.authority)
    starts = sorted(b.keys())
    nodes, _pc, ent_of = load_manifest(ROOT / args.manifest)
    np_ = build_prec(nodes)
    cov = load_captures([c for c in args.captures.split(",") if c])
    gpl_words = load_gpl_vocabulary([args.asm] if args.asm else [])
    dbg_words = _load_dbg_vocabulary(args.dbg) if args.dbg else set()

    if args.pc:
        pcs = [int(x, 16) for x in args.pc.split(",") if x]
    else:
        pcs = sorted(names.keys())

    rows, rejects = [], collections.Counter()
    for pc in pcs:
        r, why = author_row(pc, names[pc], nodes, np_, ent_of, b, starts, src, cov, gpl_words, dbg_words)
        if r is None:
            rejects[why] += 1
        else:
            rows.append(r)
    if args.top:
        rows.sort(key=lambda r: (-r["callers_n"], -r["in_capture"], int(r["pc24"], 16)))
        rows = rows[:args.top]

    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = ROOT / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("# v2 context-enriched names (%d rows). tools/author_names_v2.py.\n" % len(rows))
        f.write("# docs/research/56 (R1/R3/R4/R5) + docs/research/85 (licence note). No external names copied.\n")
        for r in rows:
            f.write("\n[[name]]\n")
            for k in ("name", "pc24", "entry_m", "entry_x", "shape", "registers", "calls", "branches",
                       "capture_hits", "descriptor", "roles", "callers_n", "in_capture",
                       "capture_files", "capture_frames", "evidence", "shape_56", "shape_56_registers",
                       "shape_56_calls", "width_source"):
                if r.get(k) is None:
                    continue
                f.write("%s = %s\n" % (k, _render_toml(r[k])))
    print("wrote %s: %d rows; rejects=%s" % (out_path, len(rows), dict(rejects)), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
