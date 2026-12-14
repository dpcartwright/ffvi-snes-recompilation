#!/usr/bin/env python3
"""Export "snesrecomp disassembly authority v1" JSON from a ca65/ld65 debug file (Phase 1.2).

  export_ca65_authority.py --dbg ff6-en.dbg --rom vanilla.sfc --assembled-rom ff6-en.sfc \
      --assembler external/cc65/bin/ca65 --source-root external/ff6 --source-commit SHA --out F

Same schema as snesrecomp's tools/export_disassembly_authority.py (asar/usdasm adapters), for
ca65 sources. Classification uses only the debug file and source text, never the decoder
being audited:
  * a line whose text starts with a 65816 mnemonic, with one span of 1-4 bytes -> instruction
  * a span carrying a ca65 data type, or a data directive line                  -> data
  * macro-expansion lines (type=2) classify from their own text; a macro invocation line is
    skipped when its expansion lines cover the bytes
  * an unclassified macro span whose bytes decode to whole instructions, between code -> instructions
  * anything else, or a byte claimed with conflicting kinds                     -> unknown
HiROM only (banks $C0-$FF; offset = pc24 - $C00000). The ROM never enters this repository.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

MNEMONICS = set("""adc and asl bcc bcs beq bit bmi bne bpl bra brk brl bvc bvs clc cld cli clv cmp
cop cpx cpy dec dex dey eor inc inx iny jml jmp jsl jsr lda ldx ldy lsr mvn mvp nop ora pea pei
per pha phb phd phk php phx phy pla plb pld plp plx ply rep rol ror rti rtl rts sbc sec sed sei
sep sta stp stx sty stz tax tay tcd tcs tdc trb tsb tsc tsx txa txs txy tya tyx wai wdm xba
xce""".split())
DATA_DIRECTIVES = {".byte", ".byt", ".word", ".addr", ".faraddr", ".dword", ".res", ".incbin",
                   ".lobytes", ".hibytes", ".bankbytes", ".dbyt", ".asciiz", ".tag"}
IMPLIED_1BYTE = {0xE8: "inx", 0xC8: "iny", 0xCA: "dex", 0x88: "dey", 0x0A: "asl", 0x4A: "lsr",
                 0x2A: "rol", 0x6A: "ror", 0xEA: "nop", 0x1A: "inc", 0x3A: "dec"}
# 65816 instruction length by opcode, independent of the framework decoder: "M"/"X" = immediate
# sized by the accumulator / index width (2 or 3 bytes). Used only for macro spans (below).
_LEN = {}
for _op in range(256):
    lo, hi = _op & 0xF, _op >> 4
    if lo == 0:
        _LEN[_op] = {0x0: 2, 0x2: 3, 0x4: 1, 0x6: 1, 0x8: 2, 0xA: "X", 0xC: "X", 0xE: "X"}.get(hi, 2)
    elif lo == 2:
        _LEN[_op] = {0x2: 4, 0x6: 3, 0x8: 3, 0xA: "X"}.get(hi, 2)
    elif lo == 4:
        _LEN[_op] = 3 if hi in (0x4, 0x5, 0xF) else 2
    elif lo == 8 or lo == 0xA or lo == 0xB:
        _LEN[_op] = 1
    elif lo == 9:
        _LEN[_op] = 3 if hi & 1 else "M"
    elif lo == 0xC:
        _LEN[_op] = 4 if _op == 0x5C else 3
    elif lo in (0xD, 0xE):
        _LEN[_op] = 3
    elif lo == 0xF:
        _LEN[_op] = 4
    else:                       # 1, 3, 5, 6, 7: direct-page / stack-relative / indirect forms
        _LEN[_op] = 2
REPEAT_MACRO = re.compile(r"^(inx|iny|dex|dey|asl|lsr|rol|ror|nop|inc|dec)\d+$")
REC = re.compile(r"^(\w+)\t(.*)$")
LABEL = re.compile(r"^\s*(?:[@\w.]+:|:)\s*")


def parse_dbg(path):
    files, segs, spans, lines = {}, {}, {}, []
    for raw in open(path, encoding="utf-8", errors="replace"):
        m = REC.match(raw.rstrip("\n"))
        if not m:
            continue
        kind, body = m.groups()
        if kind not in ("file", "seg", "span", "line"):
            continue
        kv = dict(re.findall(r'(\w+)=("[^"]*"|[^,]*)', body))
        if kind == "file":
            files[int(kv["id"])] = kv["name"].strip('"')
        elif kind == "seg":
            segs[int(kv["id"])] = int(kv["start"], 0)
        elif kind == "span":
            spans[int(kv["id"])] = (int(kv["seg"]), int(kv["start"]), int(kv["size"]), "type" in kv)
        elif "span" in kv:
            lines.append((int(kv["file"]), int(kv["line"]), int(kv.get("type", "0")),
                          [int(s) for s in kv["span"].split("+")]))
    return files, segs, spans, lines


class Sources:
    def __init__(self, root):
        self.root, self.cache = Path(root), {}

    def text(self, rel, n):
        if rel not in self.cache:
            p = self.root / rel
            self.cache[rel] = p.read_text(encoding="utf-8", errors="replace").splitlines() if p.is_file() else []
        lines = self.cache[rel]
        if not 1 <= n <= len(lines):
            return ""
        t = lines[n - 1].split(";", 1)[0]
        return LABEL.sub("", t).strip()


def macro_insns(chunk):
    """Instruction lengths if `chunk` (a macro span's bytes) is a whole run of instructions,
    else None. A width-sized immediate is accepted only as the span's single instruction (its
    width is then the span size the assembler emitted)."""
    n = _LEN[chunk[0]]
    if n in ("M", "X"):
        return [len(chunk)] if len(chunk) in (2, 3) else None
    out, o = [], 0
    while o < len(chunk):
        n = _LEN[chunk[o]]
        if n in ("M", "X") or o + n > len(chunk):
            return None
        out.append(n)
        o += n
    return out


def head(text):
    return text.split(None, 1)[0].lower() if text else ""


def export(a):
    rom = a.rom.read_bytes()
    asm = a.assembled_rom.read_bytes()
    if len(asm) == len(rom) + 512:
        asm = asm[512:]
    if asm != rom:
        sys.exit("FAIL: assembled image does not reproduce the ROM byte for byte")
    files, segs, spans, lines = parse_dbg(a.dbg)
    src = Sources(a.source_root)
    kind = {}            # rom offset -> "code" | "data" | "unknown"
    insn = {}            # pc24 -> (size, source)
    unknown = []
    weak = []

    def claim(off, size, k):
        for o in range(off, off + size):
            prev = kind.get(o)
            kind[o] = k if prev in (None, k) else "unknown"

    for fid, n, ltype, sids in lines:
        rel = files.get(fid, "")
        text = src.text(rel, n)
        h = head(text)
        where = f"{Path(rel).name}:{n}"
        for sid in sids:
            seg, start, size, typed = spans[sid]
            pc = segs.get(seg, 0) + start
            if pc < 0xC00000 or size == 0:
                continue  # not ROM (WRAM, SPC RAM, zero page...)
            off = pc - 0xC00000
            if off + size > len(rom):
                continue
            if typed or h in DATA_DIRECTIVES:
                claim(off, size, "data")
            elif h in MNEMONICS and 1 <= size <= 4:
                claim(off, size, "code")
                insn[pc] = (size, where)
            else:
                # weak: a macro invocation or other line; its expansion lines usually
                # classify these bytes. Counts only for bytes nobody else claims.
                weak.append((off, size, pc, where, text))

    rest = []
    for off, size, pc, where, text in weak:
        free = [o for o in range(off, off + size) if o not in kind]
        # repeat macros (inx2, asl4, lsr3, .endrep bodies...) emit runs of ONE implied
        # single-byte opcode; accept them only when the macro name says so and every
        # byte of the run is that same implied opcode (as the framework's "repeat" rule).
        m = REPEAT_MACRO.match(head(text))
        if free and len(free) == size and (m or head(text) == ".endrep") and \
                len(set(rom[off:off + size])) == 1 and rom[off] in IMPLIED_1BYTE and \
                (m is None or IMPLIED_1BYTE[rom[off]] == m.group(1)):
            for o in free:
                kind[o] = "code"
                insn[0xC00000 + o] = (1, where)
            continue
        rest.append((off, size, pc, where, text))

    # single-instruction macros (andflg, ldx_pos, op, prefix ... expand through a macro parameter
    # standing for the mnemonic, so no line names one) and short .endrep bodies: each run of
    # unclaimed bytes in such a span is code when it decodes to whole instructions filling it
    # exactly and is bounded by code on both sides, directly or through neighbouring runs that
    # qualify the same way (consecutive macros). 2026-12-04: 296 such spans left holes in the
    # menu and battle code (`ldy_pos` at $C3:44C4, `bitflg` at $C2:15DA) that stopped every walk.
    cand = {}                                   # run start offset -> (end, lens, source)
    for off, size, pc, where, text in rest:
        o = off
        while o < off + size:
            if o in kind:
                o += 1
                continue
            e = o
            while e < off + size and e not in kind:
                e += 1
            lens = macro_insns(rom[o:e]) if e - o <= 16 else None
            if lens:
                cand[o] = (e, lens, where)
            o = e
    ends = {e: o for o, (e, _, _) in cand.items()}
    changed = True
    while changed:                              # drop runs not bounded by code / kept runs
        changed = False
        for o in list(cand):
            e = cand[o][0]
            if not ((kind.get(o - 1) == "code" or (o in ends and ends[o] in cand)) and
                    (kind.get(e) == "code" or e in cand)):
                del cand[o]
                changed = True
    for o, (e, lens, where) in cand.items():
        for n in lens:
            for b in range(o, o + n):
                kind[b] = "code"
            insn[0xC00000 + o] = (n, where)
            o += n
    for off, size, pc, where, text in rest:
        free = [o for o in range(off, off + size) if o not in kind]
        if free:
            for o in free:
                kind[o] = "unknown"
            unknown.append([f"{pc:06X}", size, {"source": where, "text": text[:80],
                                                "why": "unclassified span"}])

    instructions = []
    for pc in sorted(insn):
        size, where = insn[pc]
        off = pc - 0xC00000
        if all(kind.get(o) == "code" for o in range(off, off + size)):
            instructions.append({"pc24": f"0x{pc:06X}", "bytes": rom[off:off + size].hex(), "source": where})
        else:
            unknown.append([f"{pc:06X}", size, {"source": where, "why": "conflicting claims"}])
    data_regions, run = [], None
    for off in sorted(o for o, k in kind.items() if k == "data"):
        pc = 0xC00000 + off
        if run and run[1] == pc and (run[0] >> 16) == (pc >> 16):
            run[1] = pc + 1
        else:
            if run:
                data_regions.append(run)
            run = [pc, pc + 1]
    if run:
        data_regions.append(run)

    h = hashlib.sha256()
    for p in sorted(Path(a.source_root, "src").rglob("*")):
        if p.is_file() and p.suffix in (".asm", ".inc", ".mac"):
            h.update(p.relative_to(a.source_root).as_posix().encode() + b"\0" + p.read_bytes())
    out = {
        "schema": "snesrecomp disassembly authority v1",
        "rom_sha256": hashlib.sha256(rom).hexdigest(),
        "instructions": instructions,
        "data_regions": [{"start_pc24": f"0x{s:06X}", "end_pc24": f"0x{e:06X}"} for s, e in data_regions],
        "unknown_source_spans": unknown,
        "provenance": {
            "source_commit": a.source_commit, "source_asm_sha256": h.hexdigest(),
            "assembled_sha256": hashlib.sha256(asm).hexdigest(),
            "assembler_sha256": hashlib.sha256(a.assembler.read_bytes()).hexdigest(),
            "dbg_sha256": hashlib.sha256(a.dbg.read_bytes()).hexdigest(), "format": "ca65dbg"},
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, indent=1) + "\n")
    covered = sum(1 for k in kind.values() if k != "unknown")
    code_b = sum(1 for k in kind.values() if k == "code")
    print(f"{len(instructions)} instructions ({code_b} code bytes), {len(data_regions)} data regions, "
          f"{len(unknown)} unknown spans; classified {covered}/{len(rom)} ROM bytes "
          f"({100 * covered / len(rom):.1f}%)")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("dbg", "rom", "assembled-rom", "assembler", "source-root", "out"):
        p.add_argument("--" + name, required=True, type=Path)
    p.add_argument("--source-commit", required=True)
    a = p.parse_args()
    if a.out.exists():
        p.error("--out exists; keep the previous authority evidence")
    export(a)


if __name__ == "__main__":
    main()
