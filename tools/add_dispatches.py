#!/usr/bin/env python3
"""Add jump-table dispatch evidence to an authority JSON (Phase 3: authorize dispatch sites).

  add_dispatches.py <authority.json> <rom.sfc> <out.json> [<ca65.dbg>]

For every verified JMP (abs,X) [7C] and JSR (abs,X) [FC] instruction, the table lives in the
program bank at the operand address. Entries are read as 16-bit little-endian pointers while:
  * the entry bytes lie inside ONE authority data region (the table's own region), and
  * every target is a verified instruction start in the same bank, and
  * (with the ca65 debug file) the entry starts before the next named label after the table.
The first entry that fails ends the table. The label bound (2026-12-11): the exporter merges
adjacent data into one region, so a table ran on into the tables after it. FF III's AICmdTbl
($C2:1D8F, 16 entries, the index masked by `AND #$0F`) was read as 20, the last four from the
bytes of AICmdSizeTbl: "handlers" at $C2:0204/0304/0404, mid-routine, whose PLP left the AI
command loop with no exit-width proof (tools/prove_exit_widths.py), so ExecAI ($C2:1A2F) and its
callers stayed LLE-only. AICondTbl ($C2:1D55, 29 = AI_COND::COUNT) was read as 49. A local label
(`@xxxx`, ca65's per-line labels) does not end a table. An index past the bound still runs: an
unlisted runtime target falls back to the interpreter. A table with no valid entry is reported, not
emitted.

JMP (abs,X) is emitted as `ptrtail`, JSR (abs,X) [FC] as `ptrcall` (the ingest turns it into
`indirect_dispatch … ptrcall`; the decoder stamps the JSR with `dispatch_entries` and the program
compiles the pointer-call). Until 2026-12-10 the JSR tables were withheld: a compiled ptrcall once
charged +4 master over the interpreter at its first execution, the `$4301CA` divergence
(docs/status/2026-12-06-way-forward.md §11-13). Fork !37 (`00a70f41`) made every indexed dispatch
charge its table-entry read, and c9pc compiled all 40 FF3 tables with the 885k `of` exact on x86 and
arm64, the corpus 0 regressions and both co-sims passing
(docs/status/2026-12-10-c9pc-ptrcall-tables-and-the-wram-analyzer.md).

Staged pointers: a JMP (abs) [6C] whose pointer was just stored from a ROM table,
  LDA long,X [BF] ; STA dp|abs [85/8D] (the JMP operand) ; ... ; JMP (ptr)
within the preceding 6 contiguous instructions, uses the LDA's operand as the table (16-bit
entries, targets in the site's bank) and is emitted as ptrtail (FF3: the event-command and
object-action dispatchers). A runtime pointer outside the list still falls back to the interpreter.
"""
import bisect
import json
import sys


def named_labels(dbg_path):
    """Addresses of the named (non-local) code and data labels in a ca65 debug file."""
    out = set()
    for line in open(dbg_path):
        if not line.startswith("sym\t") or "type=lab" not in line or "seg=" not in line:
            continue
        f = dict(kv.split("=", 1) for kv in line.rstrip("\n").split("\t", 1)[1].split(","))
        if not f["name"].strip('"').startswith("@"):
            out.add(int(f["val"], 16))
    return sorted(out)


def main(auth_path, rom_path, out_path, dbg_path=None):
    a = json.load(open(auth_path))
    labels = named_labels(dbg_path) if dbg_path else []
    rom = open(rom_path, "rb").read()
    starts = {int(i["pc24"], 16) for i in a["instructions"]}
    regions = sorted((int(r["start_pc24"], 16), int(r["end_pc24"], 16)) for r in a["data_regions"])
    rstarts = [s for s, _ in regions]

    def region_of(pc):
        i = bisect.bisect_right(rstarts, pc) - 1
        if i >= 0 and regions[i][0] <= pc < regions[i][1]:
            return regions[i]
        return None

    by_pc = {int(i["pc24"], 16): i for i in a["instructions"]}

    def staged_table(site, ptr):
        """Table address for a JMP (ptr) fed by LDA long,X ; STA ptr just before it, else None."""
        chain, pc = [], site
        for _ in range(6):
            prev = next((p for p in range(pc - 1, pc - 5, -1)
                         if p in by_pc and p + len(bytes.fromhex(by_pc[p]["bytes"])) == pc), None)
            if prev is None:
                return None
            chain.append(bytes.fromhex(by_pc[prev]["bytes"])); pc = prev
            if len(chain) >= 2 and chain[-1][0] == 0xBF and chain[-2][0] in (0x85, 0x8D):
                st = chain[-2]
                if (st[1] if st[0] == 0x85 else st[1] | st[2] << 8) == ptr:
                    lda = chain[-1]
                    return lda[1] | lda[2] << 8 | lda[3] << 16
        return None

    dispatches, empty = [], []
    for ins in a["instructions"]:
        b = bytes.fromhex(ins["bytes"])
        site = int(ins["pc24"], 16)
        bank = site & 0xFF0000
        if b[0] == 0x6C and len(b) == 3:
            tbl = staged_table(site, b[1] | b[2] << 8)
            if tbl is None:
                continue
        elif b[0] in (0x7C, 0xFC) and len(b) == 3:
            tbl = bank | b[1] | b[2] << 8
        else:
            continue
        def read_table(start):
            reg = region_of(start)
            found = []
            p = start
            i = bisect.bisect_right(labels, start)
            end = min(reg[1], labels[i]) if reg and i < len(labels) else (reg[1] if reg else 0)
            while reg and p + 2 <= end and (p & 0xFF0000) == (start & 0xFF0000):
                off = p - 0xC00000
                t = bank | rom[off] | rom[off + 1] << 8
                if t not in starts:
                    break
                found.append(t)
                p += 2
            return found

        targets = read_table(tbl)
        if not targets and b[0] in (0x7C, 0xFC):
            # `JMP (Tbl-2,X)`: an index that starts at 2 (FF III's CheckBattleEnd at $C2:47F8,
            # X = event number * 2). The operand is two bytes before the table, which begins a
            # data region of its own; slot 0 is never taken. Targets are matched by value, so the
            # list needs no placeholder for it.
            reg = region_of(tbl + 2)
            if reg and reg[0] == tbl + 2:
                targets = read_table(tbl + 2)
        if targets:
            dispatches.append({"site_pc24": f"0x{site:06X}", "kind": "ptrcall" if b[0] == 0xFC else "ptrtail",
                               "targets": [f"0x{t:06X}" for t in targets], "table_pc24": f"0x{tbl:06X}",
                               "source": ins.get("source")})
        else:
            empty.append((f"{site:06X}", f"{tbl:06X}", ins.get("source")))
    a["dispatches"] = dispatches
    json.dump(a, open(out_path, "w"), indent=1)
    n = sum(len(d["targets"]) for d in dispatches)
    print(f"{len(dispatches)} dispatch sites, {n} targets; {len(empty)} sites with no verifiable table")
    for e in empty[:15]:
        print("  unresolved site", *e)


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5):
        sys.exit(__doc__)
    main(*sys.argv[1:])
