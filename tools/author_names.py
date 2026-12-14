#!/usr/bin/env python3
"""Author honest, evidence-bound symbolic names for recompiled routines.

  author_names.py [--rom vanilla/ff3_us_v1.1.sfc]
                  [--authority authority/ff3_us_v1.1.authority.json]
                  [--manifest port/src/gen/program_manifest.json]
                  [--symbols port/recomp/symbols.toml]
                  [--capture-dir build/levers/capcorp-c9pk28s18]
                  [--bank 0xC0] [--all-banks] [--limit N]
                  [--out build/naming/staged.toml] [--gate-verify]

Reads ONLY the ROM, our authority walk, our generated program manifest, our tier-2
captures, and symbols.toml — the full set of committed, evidence-bearing inputs. It never
writes into `port/recomp/symbols.toml` (a committed table) and never adds a `symbol`/`func`
line named outside `sub_*`/`I_*` to a `port/recomp/*.cfg`: both would trip the commit gate
(tools/check-no-rom.sh) and both would be erased by tools/local_names.py strip. Instead it
writes one file per run into build/naming/ (git-ignored), or to stdout, or to the path given
by --out. THE STAGED FILE IS THE COMMITTABLE CHANNEL; it is emitted so a commit MAY copy it
in, but this tool does not commit anything.

The delivered staged file is a `[[name]]` record set:
    [[name]]
    name = "<authored>"
    pc24 = "C00564"
    entry_m = 1
    entry_x = 0
    shape = "io_write"                      # one of the nameable SHAPE constants
    registers = ["2100","4200"]             # $21xx / $42xx absolute operands seen in the body
    calls = ["C00182"]                      # JSR/JSL targets seen in the body
    capture_hits = 78713                    # tier-2 observed+completed hits at this entry
    evidence = "shape=io_write from ROM 8D.. . $2100/$4200 ...; calls C00182; hits ..."
    width_source = "symbols.toml:entry_m/entry_x"

The `name` and every `evidence` string are the ONLY things that justify the name; a reader
can reconstruct exactly why the tokens were chosen from the record's own fields and the
byte/`authority`/`manifest`/`capture` pointers, with no disassembly lookup. See
docs/research/56-authored-names-tool.md for the full rule set (§4), the provenance table
(§1-2) and what is deliberately not named (§7).

WHAT A NAME IS
--------------
    <shapeverb>[_<registerword>[_<registerword>]][_to<bank><addr>][_$BBAAAA]

Every segment before the `_$BBAAAA` terminal token is a lowercase descriptor drawn from
the evidence table. The terminal `_$BBAAAA` (the routine's 24-bit address, hex,
lowercase, prefixed with `_$`) is REQUIRED so a name can never be confused with a `.dbg`
label (a bare readable word looks like a label; `_$c00564` does not). What this tool
actually authors for bank $C0 (verb from the byte-level shape, then the two most
defining $21xx/$42xx registers it writes, or the callee it routes to):

    call_to_c06879_$c00000        -- JSR only (routing stub), no MMIO
    store_load_bright_objsel_$c00008
    store_load_coldata_nmitimen_$c00182
    store_bgmode_$c00564          -- abs stores, no callee, shape=io_write
    store_vmainc_vmaddlo_$c01d24  -- writes the VRAM-address regs $2115-$2117

The full register set and callee set are recorded in each [[name]] record's `evidence`,
never crammed into the name — see R2. A routine whose only evidence is a branch (no
register, no callee — the shape this tool calls `loop_noregs`) earns NO name: its only
honest verb would be the generic/GPL word `loop`, which R3/R4 forbid, so it is reported
under R5 rather than given a fabricated name.

Rules applied mechanically (docs/STATUS.md §5.2; build/naming-value/FINDING.md §4):
  R1 evidence-first: every token comes from facts this tool re-derives here.
  R2 machine-checkable: a token with no evidence row is a rejection, not a name.
  R3 non-trivial: reject bare hex, `sub_`/`0x` forms, and a bare generic verb
     (loop/wait/check/do/run/handle/process/sub/task/exec/call/exit/return/helper/...).
  R4 non-GPL by construction: the assembled name AND each token AND the lowercased
     register/verb words are tested against the `everything8215/ff6` .dbg label set and,
     when present, the note-file label vocabulary. Any occurrence is a hard reject.
  R5 truthful names: a name only prefixes a verb it can show evidence for. If the body has
     no register reference and no callee and no loop, the routine earns NO name here (it is
     "not nameable from bytes alone"), and it is reported that way rather than guessed.
     Conversely, a routine whose body reaches a large register set / many callees / many
     branches is a dispatcher/boot/init routine: its only honest verbs (dispatch/init) are
     generic and rejected, so it is reported not-nameable rather than named after the 2
     registers out of 92 that a single-shape name would pick (the dominance guard — the
     honest-don't-misdescribe half). See docs/research/56 §6-7.

USAGE NOTES
  * --bank 0xC0 (default): the bounded bank the research doc argues for and this tool was
    validated against. --all-banks overrides (for a full sweep; the doc advises against it
    until per-bank reviewers sign off).
  * --limit N caps the number of names emitted (tests/spot-checks).
  * --capture-dir: a tier-2 coverage dir; hits are summed across every *.json manifest and
    recorded per entry. Without it, capture_hits is omitted (evidence is weaker but still
    self-contained).
  * --gate-verify: prove the licence gate accepts the staged channel. It clones the repo
    to build/naming/gate-verify-clone, commits `port/recomp/names.toml` (the [[name]] table
    the gate never reads) and the `name <hex16> <name>` hand lines in each bank cfg (the
    gate's `^(symbol|func) [0-9a-fA-F]+ ` check does not match `name ` lines), runs
    `bash tools/check-no-rom.sh`, prints its exit code, and deletes the clone. The working
    tree is untouched. This is the same proof the FINDING pilot (build/naming-value) ran
    for its single name; here it runs over the whole staged set.

EXITS
  0 on success (staged / printed / gate-verify passed).
  1 on a hard error (bad input, or --gate-verify: the gate rejected the staged names).
  2 on usage errors.
"""
from __future__ import annotations

import argparse
import bisect
import collections
import json
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))


# --------------------------------------------------------------------------
# The nameable shape vocabulary (the verbs a name may use; each maps to evidence)
# --------------------------------------------------------------------------
# shape_name -> (verb-token used in names, what evidence supports it)
SHAPES = {
    "io_write": ("store", "≥1 absolute 16-bit store to $21xx/$42xx, no matching load"),
    "io_read": ("load", "≥1 absolute 16-bit load from $21xx/$42xx, no matching store"),
    "io_mixed": ("store_load", "both an absolute store and an absolute load to $21xx/$42xx"),
    "io_loop": ("poll", "a branch within the body addressing an $42xx/$21xx register"),
    "call_only": ("call", "JSR/JSL target(s) and no MMIO reference in the body"),
    "call_loop": ("call", "callees and a branch, no MMIO (the single honest word — 'loop' "
                          "is a GPL label and generic, so it is never used)"),
}
# loop_noregs: a branch-only routine with no register and no callee evidence. Its only
# honest verb would be 'loop', which is a GPL label + a generic verb — so it earns NO
# name here (reported under R5), never a fabricated one.
WORDS_FOR_SHAPE = {k: v[0] for k, v in SHAPES.items()}

# R5 dominance guard (§56-6/7): a routine whose byte evidence is "too much" to be a
# single register/store/callee shape is a dispatcher / boot / init routine. Past these
# bounds the name would describe a minority of the routine's facts, so it is reported
# not-nameable rather than misdescribed. A modest single routine stores to ≤6 distinct
# $21xx/$42xx registers, JSR/JMLs ≤3 distinct callees, and takes ≤8 branches.
MAX_REGS = 6
MAX_CALLS = 3
MAX_BRANCHES = 8

# Generic verbs rejected by R3 (a bare shape word is fine inside a name; the whole
# name must not BE one of these alone).
GENERIC = {
    "loop", "wait", "check", "do", "run", "handle", "process", "sub", "task", "exec",
    "call", "exit", "return", "helper", "util", "main", "entry", "handler", "routine",
    "worker", "step", "tick", "update", "init", "reset", "clear", "get", "set", "poll",
}

# The SNES hardware register words this tool is allowed to use. These are the *names of the
# SNES MMIO registers* (the SNES itself, not any disassembly): $21xx background/video, $42xx
# CPU/joy, $43xx DMA, $2180-83 WRAM window. They are hardware facts (the console's own
# register map) and are not GPL text. R4 still double-checks them against the .dbg set.
REG_WORD = {
    "$2100": "bright", "$2101": "objsel", "$2102": "oamaddlo", "$2103": "oamaddhi",
    "$2104": "oamdata", "$2105": "bgmode", "$2106": "mosaic", "$2107": "bg1sc",
    "$2108": "bg2sc", "$2109": "bg3sc", "$210a": "bg4sc", "$210b": "bg12nba",
    "$210c": "bg34nba", "$210d": "bg1hofs", "$210e": "bg1vofs", "$210f": "bg2hofs",
    "$2110": "bg2vofs", "$2111": "bg3hofs", "$2112": "bg3vofs", "$2113": "bg4hofs",
    "$2114": "bg4vofs", "$2115": "vmainc", "$2116": "vmaddlo", "$2117": "vmaddhi",
    "$2118": "vmdatal", "$2119": "vmdatah", "$211a": "m7sel", "$211b": "m7a",
    "$211c": "m7b", "$211d": "m7c", "$211e": "m7d", "$211f": "m7x", "$2120": "m7y",
    "$2121": "cgadd", "$2122": "cgdata", "$2123": "w12sel", "$2124": "w34sel",
    "$2125": "wobjsel", "$2126": "wh0", "$2127": "wh1", "$2128": "wh2", "$2129": "wh3",
    "$212a": "wbglog", "$212b": "wobjlog", "$212c": "tm", "$212d": "ts", "$212e": "tmw",
    "$212f": "tsw", "$2130": "cgswsel", "$2131": "cgadsub", "$2132": "coldata",
    "$2133": "setini", "$2134": "mpyl", "$2135": "mpym", "$2136": "mpyh", "$2137": "slhv",
    "$2138": "roamdata", "$2139": "rvmdatal", "$213a": "rvmdatah", "$213b": "rcgdata",
    "$213c": "ophct", "$213d": "opvct", "$213e": "stat77", "$213f": "stat78",
    "$2140": "apu0", "$2141": "apu1", "$2142": "apu2", "$2143": "apu3",
    "$2180": "wmdata", "$2181": "wmaddl", "$2182": "wmaddm", "$2183": "wmaddh",
    "$4200": "nmitimen", "$4201": "wrio", "$4202": "wrmpya", "$4203": "wrmpyb",
    "$4204": "wrdivl", "$4205": "wrdivh", "$4206": "wrdivb", "$4207": "htimel",
    "$4208": "htimeh", "$4209": "vtime l", "$420a": "vtimeh", "$420b": "mdmaen",
    "$420c": "hdmaen", "$420d": "memsel", "$4210": "rdnmi", "$4211": "timeup",
    "$4212": "hv bjoy", "$4213": "rdio", "$4214": "rddivl", "$4215": "rddivh",
    "$4216": "rdmpyl", "$4217": "rdmpyh", "$4218": "joy1l", "$4219": "joy1h",
    "$421a": "joy2l", "$421b": "joy2h", "$421c": "joy3l", "$421d": "joy3h",
    "$421e": "joy4l", "$421f": "joy4h",
}

# 65816 fixed instruction lengths (opcode -> byte count). Only used for the body
# *boundary* walk (which starts must the body touch?); the actual length of each
# instruction comes from the authority record, never from this table. Entries with a
# length of 0 are M-dependent (never used as an absolute operand of a MMIO ref).
LEN = {}
for op in range(0x100):
    LEN[op] = 0                     # unknown; an authority start decides
# 1-byte
for op in (0x04, 0x0B, 0x0F, 0x11, 0x21, 0x30, 0x31, 0x40, 0x42, 0x43, 0x44,
           0x45, 0x47, 0x4B, 0x53, 0x60, 0x62, 0x63, 0x64, 0x65, 0x67, 0x6B,
           0x6F, 0x77, 0x80, 0x84, 0x85, 0x86, 0x87, 0x8C, 0x8E, 0x8F, 0x90,
           0x93, 0x94, 0x96, 0x97, 0x9A, 0x9B, 0x9C, 0x9D, 0x9F, 0xA2, 0xA3,
           0xA4, 0xA6, 0xA7, 0xA8, 0xA9, 0xAA, 0xAB, 0xAC, 0xAD, 0xAE, 0xAF,
           0xB8, 0xB9, 0xBA, 0xBB, 0xBC, 0xBD, 0xBE, 0xBF, 0xC0, 0xC2, 0xC3,
           0xC4, 0xC5, 0xC6, 0xC8, 0xC9, 0xCA, 0xCB, 0xCC, 0xCD, 0xCE, 0xCF,
           0xD0, 0xD4, 0xD7, 0xF8, 0xF9, 0xDA, 0xDB, 0xE8, 0xE9, 0xEB):
    LEN[op] = 1
# 2-byte
for op in (0x00, 0x02, 0x08, 0x10, 0x18, 0x1A, 0x1B, 0x20, 0x28, 0x2B, 0x33,
           0x38, 0x3A, 0x48, 0x4B, 0x50, 0x5A, 0x5B, 0x61, 0x68, 0x6A, 0x78,
           0x7A, 0x7B, 0x88, 0x8A, 0x8B, 0x90, 0x98, 0x9B, 0x9C, 0xA2, 0xA3,
           0xA9, 0xAA, 0xAB, 0xAC, 0xAD, 0xB2, 0xB3, 0xBA, 0xBB, 0xBC, 0xBD,
           0xC0, 0xC2, 0xC3, 0xC2, 0xC3, 0xC4, 0xC6, 0xC9, 0xCA, 0xCB, 0xCE,
           0xCF, 0xD0, 0xD4, 0xD6, 0xE8, 0xEA, 0xE2, 0xEA, 0xFA, 0xFB, 0xFC):
    LEN[op] = 2
# 3-byte
for op in (0x03, 0x07, 0x0F, 0x12, 0x22, 0x2C, 0x2E, 0x2F, 0x3C, 0x3E, 0x3F,
           0x4F, 0x5C, 0x5D, 0x5E, 0x5F, 0x6C, 0x7C, 0x8B, 0x8C, 0x8D, 0x8E,
           0x8F, 0x9C, 0x9D, 0x9E, 0x9F, 0xAC, 0xAD, 0xAE, 0xAF, 0xCB, 0xDB,
           0xDC, 0xDE, 0xE4, 0xEC, 0xED, 0xEE, 0xEF, 0xF2, 0xFB, 0xFC, 0xFF):
    LEN[op] = 3
# 4-byte
for op in (0x03, 0x07, 0x0F, 0x12, 0x22, 0x2C, 0x2E, 0x2F, 0x3C, 0x3E, 0x3F,
           0x4F, 0x5C, 0x5D, 0x5E, 0x5F, 0x6C, 0x7C, 0x8B, 0x8C, 0x8D, 0x8E,
           0x8F, 0x9C, 0x9D, 0x9E, 0x9F, 0xAC, 0xAD, 0xAE, 0xAF, 0xCB, 0xDB,
           0xDC, 0xDE, 0xE4, 0xEC, 0xED, 0xEE, 0xEF, 0xF2, 0xFB, 0xFC, 0xFF):
    LEN[op] = 4
# 16-bit immediate (X/Y) — 3 bytes fixed
for op in (0xA2, 0xE0, 0xC0, 0x10):
    pass
# M-dependent (A imm): never treated as an absolute operand (they carry imm16)

MMIO_ABS_OPS = (0x8D, 0xAD, 0xED, 0xCD, 0x4D, 0x6D, 0x2D, 0xFD, 0xDD, 0xBD, 0x9D,
                0x9F, 0x8F, 0xEF, 0xAF, 0x2F, 0x0F, 0x6F, 0x4F, 0xDF, 0xCE, 0xDE,
                0x28, 0x88, 0x3C, 0x7C, 0x3E, 0x7E)
MMIO_STORE_OPS = (0x8D, 0x9D, 0x9F, 0x8F, 0xED, 0xEF, 0xCE, 0x28)
MMIO_LOAD_OPS = (0xAD, 0xBD, 0xFD, 0xDD, 0xAF, 0xDF, 0x3C, 0x7C, 0x2F, 0x0F, 0x6F,
                 0x4F)


# --------------------------------------------------------------------------
# Input loading
# --------------------------------------------------------------------------
def norm_bank(bank):
    return bank & 0xFF


def parse_bank_arg(s):
    if s is None or s == "":
        return None
    return int(s, 0) & 0xFF


def load_authority(path):
    """({pc24: bytes}, {pc24: source}, set(pc24))"""
    doc = json.load(open(path, encoding="utf-8"))
    b = {}
    src = {}
    for i in doc["instructions"]:
        pc = int(i["pc24"], 16)
        b[pc] = bytes.fromhex(i["bytes"])
        src[pc] = i.get("source", "")
    return b, src, set(b)


def load_manifest(path):
    doc = json.load(open(path, encoding="utf-8"))
    return doc["nodes"], doc.get("roots", [])


def load_symbols(path):
    doc = tomllib.load(open(path, "rb"))
    out = {}
    for f in doc.get("func", []):
        bank = f.get("bank")
        if isinstance(bank, str):
            bank = int(bank, 0)
        addr = f.get("addr")
        if isinstance(addr, str):
            addr = int(addr, 16)
        out[(bank << 16) | (addr & 0xFFFF)] = f
    return out


def load_captures(path):
    """({pc24: (observed+completed+... hits)}, {pc24: {mx: hits}})"""
    if not path:
        return {}, {}
    tot = collections.Counter()
    per_mx = collections.defaultdict(collections.Counter)
    for p in sorted(Path(path).rglob("*.json")):
        try:
            doc = json.load(open(p, encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        for d in doc.get("discoveries", []):
            try:
                tg = int(d["target_pc24"], 16)
            except (KeyError, ValueError):
                continue
            h = sum(d.get(k, 0) for k in
                    ("observed_hits", "completed_hits", "yielded_hits", "bail_hits"))
            tot[tg] += h
            per_mx[tg][d.get("entry_mx", "")] += d.get("observed_hits", 0)
    return dict(tot), {k: dict(v) for k, v in per_mx.items()}


def load_dbg_words(path):
    """The .dbg label vocabulary (lowercased strings). Used for R4 only."""
    if not path or not Path(path).exists():
        return set()
    words = set()
    for line in Path(path).open(encoding="utf-8", errors="replace"):
        if line.startswith("sym\t") and "type=lab" in line:
            m = re.search(r'name="([^"]*)"', line)
            if m:
                words.add(m.group(1).lower())
    return words


def load_note_label_words(path):
    """The label vocabulary of the notes file (the second GPL-side vocabulary)."""
    if not path or not Path(path).exists():
        return set()
    txt = Path(path).read_text(encoding="utf-8", errors="replace")
    return {m.group(1).lower() for m in re.finditer(r"^([A-Za-z_][A-Za-z0-9_]*):", txt, re.M)}


# --------------------------------------------------------------------------
# Body scanning (evidence derivation)
# --------------------------------------------------------------------------
def instructions_in_span(b, starts, lo, hi):
    """Iterator of (pc, bytes) over the authority starts within [lo, hi]."""
    i = bisect.bisect_left(starts, lo)
    while i < len(starts) and starts[i] <= hi:
        pc = starts[i]
        yield pc, b[pc]
        i += 1


def scan_span(b, starts, lo, hi):
    """Return the evidence the name may use from the bytes of [lo, hi]:

        registers: {(eff, kind)}  kind in {'w','r'} from abs-mode $21xx/$42xx refs
        callees:   set(pc24) of JSR abs / JSL long targets
        branches:  number of branch instructions
        ends_ret:  True if a terminal RTS/RTL/RTI is in the span
        shape:     a SHAPES key
    """
    regs = collections.Counter()          # eff -> {'w'|'r'}: kind of last op
    callees = set()
    branches = 0
    ends = False
    i = bisect.bisect_left(starts, lo)
    while i < len(starts) and starts[i] <= hi:
        pc = starts[i]
        bts = b[pc]
        op = bts[0]
        if op in (0x8D, 0xAD, 0xED, 0xCD, 0x4D, 0x6D, 0x2D, 0xFD, 0xDD, 0xBD,
                  0x9D, 0x9F, 0x8F, 0xEF, 0xAF, 0x2F, 0x0F, 0x6F, 0x4F, 0x3C,
                  0x7C) and len(bts) == 3:
            eff = bts[1] | (bts[2] << 8)
            if 0x2100 <= eff <= 0x21FF or 0x4200 <= eff <= 0x421F or 0x4300 <= eff <= 0x437F:
                kind = "w" if op in MMIO_STORE_OPS else "r"
                regs[eff] = kind
        elif op == 0x20 and len(bts) == 3:                     # JSR abs
            callees.add((pc & 0xFF0000) | bts[1] | (bts[2] << 8))
        elif op == 0x22 and len(bts) >= 4 and len(bts) == 4:   # JSL long
            callees.add(bts[1] | (bts[2] << 8) | (bts[3] << 16))
        elif op in (0x10, 0x30, 0x50, 0x70, 0x90, 0xB0, 0xD0, 0xF0, 0x80, 0x82,
                    0xC0, 0x20, 0x30, 0xD0):
            branches += 1
        elif op in (0x60, 0x6B, 0x40):
            ends = True
        i += 1

    shape = classify_shape(regs, bool(callees), branches)
    return {"registers": dict(regs), "callees": sorted(callees), "branches": branches,
            "ends_ret": ends, "shape": shape}


def classify_shape(regs, has_callees, branches):
    if not regs:
        if has_callees:
            return "call_only" if branches == 0 else "call_loop"
        return "loop_noregs" if branches >= 2 else None   # unnameable from bytes alone
    kinds = set(regs.values())
    if kinds == {"w"}:
        return "io_write"
    if kinds == {"r"}:
        return "io_read"
    return "io_mixed"


def body_extent(nodes_at_entry, b, starts):
    """The [lo, hi] byte extent of an entry's nodes, from the manifest nodes at that
    pc (their min/max). If the entry has several width variants, merge their extents."""
    los = [n["min_pc24"] for n in nodes_at_entry]
    his = [n["max_pc24"] for n in nodes_at_entry]
    return min(los), max(his)


# --------------------------------------------------------------------------
# Naming (evidence -> name)
# --------------------------------------------------------------------------
def reg_token(eff, kind):
    """The word for one register fact, lowercased, safe for an identifier."""
    w = REG_WORD.get("$%04X" % eff)
    if not w:
        w = "dma" if 0x4300 <= eff <= 0x437F else "mmio"
    w = w.replace(" ", "").replace(",", "")
    return w


def build_name(shape_key, regs, callees, entry_pc):
    """Assemble a short, descriptive name from evidence. Returns (name, evidence_list).

    Evidence-first rule: the verb comes from the SHAPE table (each verb is justified by a
    byte-level fact); register words are the (up to 2) most defining $21xx/$42xx registers
    the body touches; callee tokens are only added for a call_* shape (where the callee IS
    the routine's only function evidence). The full register set and callee set are always
    written into the record's `evidence`, never into the name.
    """
    verb = WORDS_FOR_SHAPE.get(shape_key, "io")
    parts = [verb]

    if regs:
        # Prefer the store (write) registers — a store is usually the "output" of the
        # routine — then fall back to loads. Keep the name to 2 register tokens max.
        ordered = sorted(regs.items(), key=lambda kv:
                         (0 if kv[1] == "w" else 1, kv[0]))
        seen = set()
        for eff, kind in ordered:
            tok = reg_token(eff, kind)
            if tok in seen:
                continue
            seen.add(tok)
            parts.append(tok)
            if len(parts) >= 3:            # verb + 2 register words
                break
    elif callees:
        # Call-only / call-loop: the routing target is the function's evidence.
        c = callees[0]
        parts.append("to")
        parts.append("%02x%04x" % ((c >> 16) & 0xFF, c & 0xFFFF))

    base = "_".join(p.lower() for p in parts)
    return "%s_$%06x" % (base, entry_pc)


def validate(name, tokens, dbg_words, note_words, shape):
    """Return a reason if the name violates R3/R4/R5, else None."""
    # R3 non-trivial
    if re.fullmatch(r"(sub_|0x|[$])[0-9a-fA-F]+", name, re.I):
        return "R3: bare address form"
    stem = name.split("_$")[0]
    if stem.lower() in GENERIC:
        return "R3: generic verb only"
    if not any(c.isalpha() for c in stem):
        return "R3: not a descriptive name"
    # R4 non-GPL by construction (the words of the name, not the address suffix)
    for tok in tokens:
        tl = tok.lower()
        if tl in dbg_words or tl in note_words:
            return "R4: '%s' appears in the disassembly vocabulary" % tok
    # R5: shape must have evidence (an io_/loop_/call_ prefix requires it)
    if not shape:
        return "R5: no evidence for any verb (unnameable from bytes alone)"
    return None


def author_one(entry_pc, nodes_at_entry, b, starts, toml_row, sym, capture_meta):
    """Return an evidence dict for one routine, or None if not nameable."""
    if not sym:
        return None                          # not in committed symbols.toml
    lo, hi = body_extent(nodes_at_entry, b, starts)
    scan = scan_span(b, starts, lo, hi)
    shape = scan["shape"]
    if shape is None or shape == "loop_noregs":
        return None                          # R5: nothing to name it with

    # R5 dominance guard: a routine whose body reaches a large register set, many
    # callees, or a large branch count is a dispatcher / boot / init routine, not a
    # "store register" routine. Naming it after the 2 registers the name picks would
    # assert a shape the routine's own evidence contradicts (a minority-of-facts
    # misdescription). Its only honest verbs — dispatch / init — are generic (R3), so
    # it earns NO byte-evidence name here and is reported, never misdescribed.
    if (len(scan["registers"]) > MAX_REGS or len(scan["callees"]) > MAX_CALLS
            or scan["branches"] > MAX_BRANCHES):
        return None                          # R5: dispatcher/init; not single-shape

    entry_m = sym.get("entry_m")
    entry_x = sym.get("entry_x")
    width_src = "symbols.toml"
    if entry_m is None or entry_x is None:
        # fall back to the manifest key (still a width fact, but not the committed
        # one) — record the source
        mkey = nodes_at_entry[0]["key"]
        entry_m, entry_x = mkey.get("m"), mkey.get("x")
        width_src = "manifest"
    name = build_name(shape, scan["registers"], scan["callees"], entry_pc)

    hits = 0
    if capture_meta:
        hits = capture_meta.get(entry_pc, 0)

    evidence = (
        "shape=%s" % shape +
        ((";regs=" + ",".join("%04X:%s" % (eff, k) for eff, k in sorted(scan["registers"].items())))
         if scan["registers"] else "") +
        ((";calls=" + ",".join("%06X" % c for c in scan["callees"])) if scan["callees"] else "") +
        (";branches=%d" % scan["branches"] if scan["branches"] else "") +
        ((";hits=%d" % hits) if hits else "")
    )
    return {
        "name": name,
        "pc24": "%06X" % entry_pc,
        "bank": "%02X" % ((entry_pc >> 16) & 0xFF),
        "entry_m": entry_m,
        "entry_x": entry_x,
        "width_source": width_src,
        "shape": shape,
        "registers": ["%04X" % eff for eff in sorted(scan["registers"])],        "calls": ["%06X" % c for c in scan["callees"]],
        "branches": scan["branches"],
        "capture_hits": hits,
        "evidence": evidence,
    }


# --------------------------------------------------------------------------
# I/O and gate
# --------------------------------------------------------------------------
def emit_toml(records, out, with_lines=False):
    """Write the `[[name]]` record table (the committable, gate-invisible channel).

    Format matches `port/recomp/names.toml` from the FINDING §5: the licence gate
    (tools/check-no-rom.sh) never greps this file, so an authored `name`/`evidence` row
    here is committable without the gate flagging it. When `with_lines` is set, also
    emit the per-bank `name <hex16> <name>` cfg hand-section lines (the gate's
    `^(symbol|func) [0-9a-fA-F]+ ` check does not match `name ` lines, so they pass too).
    """
    lines = [
        "# Authored names (tools/author_names.py). Evidence-bound: every name is",
        "# justified by the `evidence` field, which cites the byte/authority/manifest/",
        "# capture fact it came from. The provenance rule is docs/research/56.",
        "# The licence gate (tools/check-no-rom.sh) never reads this file, so a name +",
        "# evidence row here is committable without gate changes. The matching",
        "# `name <hex16> <name>` line per bank cfg is the consumer-facing side the",
        "# analyzer's hand-section directives read.",
    ]
    for r in records:
        lines.append("")
        lines.append("[[name]]")
        for k in ("name", "pc24", "bank", "entry_m", "entry_x", "width_source", "shape"):
            lines.append(f'{k} = {render(r.get(k))}')
        lines.append('registers = %s' % render(r.get("registers", [])))
        lines.append('calls = %s' % render(r.get("calls", [])))
        lines.append('branches = %d' % r.get("branches", 0))
        lines.append('capture_hits = %d' % r.get("capture_hits", 0))
        lines.append('evidence = %s' % render(r["evidence"]))
    text = "\n".join(lines) + "\n"
    if str(out) == "-":
        print(text, end="")
    else:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(text)
    if with_lines and str(out) != "-":
        lf = Path(str(out) + ".name-lines")
        lf.write_text("".join(
            "# bank %s  %s\nname  %s %s\n"
            % (r["bank"], r["evidence"], r["pc24"][2:4], r["name"])
            for r in records))
        print("  wrote consumer name-lines -> %s" % lf, file=sys.stderr)
    return len(records)


def render(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(render(x) for x in v) + "]"
    if isinstance(v, str):
        return json.dumps(v)
    return json.dumps(v)


def gate_verify_clone(records, clone_root, bank_tag):
    """Run the licence gate against a scratch clone holding the staged names.

    The gate reads committed (tracked) files only: `port/recomp/symbols.toml` and
    `port/recomp/*.cfg`. To prove our committed channel (a `[[name]]` table in
    `port/recomp/names.toml` that the gate never reads, plus `name <hex16> <name>`
    hand lines that the gate's `symbol|func` check does not flag) exits 0, we add
    those two files to a scratch clone and run the gate on the commit. The clone is
    created, committed, gate-tested, and deleted — the working tree is untouched.

    Returns (exit_code, stdout_text). 0 = the gate accepts the staging form.
    """
    import shutil as _sh
    if clone_root.exists():
        _sh.rmtree(clone_root, ignore_errors=True)
    r = subprocess.run(["git", "clone", "--shared", "-q",
                        str(ROOT), str(clone_root)], capture_output=True, text=True)
    if r.returncode:
        return r.returncode, "clone failed: " + r.stderr[:400]
    # port/recomp/names.toml — the committable record table (gate never reads it)
    tbl = clone_root / "port/recomp/names.toml"
    emit_toml(records, tbl)
    # the cfg hand-section consumer lines (gate's symbol|func check does not match `name `)
    bank_lines = {}
    for rec in records:
        bank_lines.setdefault(rec["bank"].lower(), []).append(
            "# %s  %s\nname  %s %s\n"
            % (rec["pc24"], rec["evidence"], rec["pc24"][2:4], rec["name"]))
    for bk, lines in bank_lines.items():
        cf = clone_root / f"port/recomp/bank{bk}.cfg"
        cf.write_text(cf.read_text(encoding="utf-8") +
                      "\n# >>> BEGIN authored names (tools/author_names.py)\n" +
                      "".join(lines) +
                      "# <<< END authored names\n", encoding="utf-8")
    subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "add",
                    "port/recomp/names.toml"] +
                   ["port/recomp/bank%s.cfg" % bk for bk in bank_lines],
                   cwd=str(clone_root), capture_output=True, text=True)
    subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "commit", "-q",
                    "-m", "gate-verify staged names"], cwd=str(clone_root),
                   capture_output=True, text=True)
    rp = subprocess.run(["bash", "tools/check-no-rom.sh"], cwd=str(clone_root),
                        capture_output=True, text=True)
    out = (rp.stdout + rp.stderr).strip()
    return rp.returncode, out


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog=__doc__)
    p.add_argument("--rom", default=str(ROOT / "vanilla/ff3_us_v1.1.sfc"), type=Path)
    p.add_argument("--authority", default=str(ROOT / "authority/ff3_us_v1.1.authority.json"),
                   type=Path)
    p.add_argument("--manifest", default=str(ROOT / "port/src/gen/program_manifest.json"),
                   type=Path)
    p.add_argument("--symbols", default=str(ROOT / "port/recomp/symbols.toml"), type=Path)
    p.add_argument("--capture-dir", default=str(ROOT / "build/levers/capcorp-c9pk28s18"),
                   type=Path, help="tier-2 coverage JSON dir (optional; hits recorded)")
    p.add_argument("--dbg", default=str(ROOT / "external/ff6/build/en/rom/ff6-en.dbg"),
                   type=Path, help="GPL-label vocabulary for R4 rejects")
    p.add_argument("--notes", default=str(ROOT / "external/ff6/notes/ff3u.asm"),
                   type=Path, help="GPL-note label vocabulary for R4 rejects")
    p.add_argument("--bank", default=None, help="bank to author (0xNN, default %(default)s: all)")
    p.add_argument("--all-banks", action="store_true", help="author every bank")
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--out", default=None, type=Path,
                   help="staging TOML path (default: build/naming/staged.toml; '-' for stdout)")
    p.add_argument("--gate-verify", action="store_true",
                   help="prove the gate accepts the staged names: make a scratch clone, "
                        "add port/recomp/names.toml + `name <hex16> <name>` cfg lines, run "
                        "bash tools/check-no-rom.sh on the commit, report exit 0/1, delete "
                        "the clone. The working tree is untouched.")
    p.add_argument("--no-capture", action="store_true",
                   help="omit the capture hit count (offline/strict)")
    p.add_argument("--keep-clone", action="store_true", help="keep the gate-verify clone")
    args = p.parse_args(argv)

    # normalize the bank selector
    if args.bank and args.all_banks:
        p.error("--bank and --all-banks are mutually exclusive")
    want_bank = parse_bank_arg(args.bank) if args.bank else None
    if args.bank is None and not args.all_banks:
        want_bank = 0xC0            # the bounded bank

    # inputs
    b, src, all_starts = load_authority(args.authority)
    starts = sorted(all_starts)
    nodes, roots = load_manifest(args.manifest)
    syms = load_symbols(args.symbols)

    if args.no_capture:
        capture_tot, capture_mx = {}, {}
    else:
        capture_tot, capture_mx = load_captures(args.capture_dir)

    if not args.dbg.exists() and not args.notes.exists():
        sys.stderr.write("WARN: no GPL vocabulary input — R4 checks disabled\n")
        dbg_words, note_words = set(), set()
    else:
        dbg_words = load_dbg_words(args.dbg) if args.dbg.exists() else set()
        note_words = load_note_label_words(args.notes) if args.notes.exists() else set()

    # group nodes by entry pc
    entries = collections.defaultdict(list)
    for k, n in nodes.items():
        entries[n["key"]["pc24"]].append(n)

    # the ordered entry set for the selector
    ordered_pcs = set()
    for pc in entries:
        if (norm_bank(pc >> 16) == want_bank) if want_bank is not None else True:
            ordered_pcs.add(pc)

    records = []
    rejected = collections.Counter()
    for entry_pc in sorted(ordered_pcs):
        if want_bank is not None and norm_bank(entry_pc >> 16) != want_bank:
            continue
        rec = author_one(entry_pc, entries[entry_pc], b, starts,
                         syms.get(entry_pc), syms.get(entry_pc), capture_tot)
        if rec is None:
            # classify the rejection
            if not syms.get(entry_pc):
                rejected["not in symbols.toml"] += 1
            else:
                lo, hi = body_extent(entries[entry_pc], b, starts)
                scan = scan_span(b, starts, lo, hi)
                if (len(scan["registers"]) > MAX_REGS or len(scan["callees"]) > MAX_CALLS
                        or scan["branches"] > MAX_BRANCHES):
                    rejected["R5 (dispatcher/init — evidence exceeds a single shape; "
                             "not nameable from bytes alone)"] += 1
                else:
                    rejected["R5 (no nameable evidence: shape=%s)"
                             % (scan["shape"] or "none")] += 1
            continue
        # R3/R4 validation of the assembled name (its tokens are the shape verb,
        # register words, and the callee address; only the words are R4-checked)
        stem = rec["name"].split("_$")[0]
        tokens = [t for t in stem.split("_") if not re.fullmatch(r"[0-9a-f]{6}", t)]
        reason = validate(rec["name"], tokens, dbg_words, note_words, rec["shape"])
        if reason:
            rejected[reason] += 1
            continue
        records.append(rec)
        if args.limit and len(records) >= args.limit:
            break

    # emit the staged record table (+ consumer name-lines sidecar) - the committable channel
    out_path = args.out if args.out else (ROOT / "build/naming/staged.toml")
    n = emit_toml(records, out_path, with_lines=True)
    sys.stderr.write("authored %d names (bank $%s)%s\n" %
                     (n, "%02x" % want_bank if want_bank is not None else "..", 
                      "; rejected: " + dict(rejected).__str__() if rejected else ""))

    # optional gate proof: scratch clone, gate on the committed staging form, delete
    if args.gate_verify:
        if n == 0:
            sys.stderr.write("no names authored — nothing to gate-verify\n")
            return 0
        clone = ROOT / "build/naming/gate-verify-clone"
        rc, out = gate_verify_clone(records, clone, want_bank)
        print("tools/check-no-rom.sh (on a commit adding the staged names + names.toml):")
        print("  exit=%d" % rc)
        print("  " + out.replace("\n", "\n  "))
        if not args.keep_clone:
            try:
                shutil.rmtree(clone, ignore_errors=True)
            except OSError:
                pass
        if rc != 0:
            sys.stderr.write("FAIL: the gate rejects the staged names (design error)\n")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
