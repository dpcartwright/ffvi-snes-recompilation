#!/usr/bin/env python3
"""Declare captured WRAM routines as `ram_routine` AOT bodies (Phase 3: the WRAM bucket).

  ram_routines_from_capture.py <cov-dir> <cfg-dir> [--min-hits N] [--max N] [--dry-run]

Code the game builds or decompresses into WRAM ($7E/$7F) is not in ROM, so the analyzer never sees
it and it can only ever run interpreted. The tier-2 capture records those routines
(`ram_routines[]`: entry, entry widths, a 512-byte snapshot, a determinism verdict) and
`analyze.rs` can compile them literally via `ram_routine <pc24> <MmXn> <hexbytes>` — a synthetic
ROM bank holds the blob and a **live byte-match guard** (`g_ram_routine_guards`) decides at runtime
whether the compiled body may run. Wrong bytes therefore fall back to the interpreter rather than
diverge, which is what makes this safe to generate mechanically.

The tracker does not decide extent: `interp_bridge.c:4478-4491` captures 512 bytes and leaves
`likely_len = 0` with the comment "extent deliberately unknown until decoded offline; a
return-shaped operand must never truncate code". So extent is this pass's job, and it is answered
from evidence rather than from a disassembler: the same capture lists every WRAM instruction the
corpus actually executed (`costs[].target_pc24`). Those addresses are real instruction boundaries.
The extent is therefore the first executed PC at or after the entry whose captured opcode is a
return (`RTS`/`RTL`/`RTI`), plus that byte — a window the CPU demonstrably ran through, ending on
an instruction that demonstrably returns.

Two honest limitations, both covered by the gate: a routine whose returns were never executed in
the corpus is skipped (no evidence, no directive), and a routine with paths the corpus never took
gets a body whose uncovered edges still hand back to the interpreter. Bytes are never printed: they
are read from the capture and written straight into the (git-ignored) cfg overlay.
"""
import collections
import glob
import json
import os
import sys

BEGIN = "# >>> BEGIN capture ram_routines (tools/ram_routines_from_capture.py — do not edit)"
END = "# <<< END capture ram_routines"
RETURNS = {0x60: "RTS", 0x6B: "RTL", 0x40: "RTI"}
WRAM = (0x7E, 0x7F)


def collect(cov_dir):
    """(blobs, executed): blobs keyed by (entry24, mx) -> row with summed hits;
    executed maps WRAM bank -> set of instruction addresses the corpus really ran."""
    blobs, executed, n = {}, collections.defaultdict(set), 0
    widths = collections.defaultdict(collections.Counter)   # (bank, pc) -> Counter of "MmXx"
    for path in glob.glob(os.path.join(cov_dir, "**", "*.json"), recursive=True):
        try:
            rec = json.load(open(path))
        except (ValueError, OSError):
            continue
        if not rec.get("checkpoint_complete", True):
            continue
        n += 1
        for row in rec.get("ram_routines", []):
            try:
                entry = int(row["entry_pc24"], 16)
            except (KeyError, ValueError):
                continue
            if row.get("nondeterministic"):
                continue
            key = (entry, row.get("entry_mx", "M1X1"))
            seen = blobs.get(key)
            if seen is None:
                seen = blobs[key] = {"entry": entry, "mx": row.get("entry_mx", "M1X1"),
                                     "bytes": bytes.fromhex(row["bytes"]),
                                     "hits": 0, "caller": row.get("first_caller"),
                                     "manifests": 0}
            seen["hits"] += row.get("hits", 0)
            seen["manifests"] += 1
        for c in rec.get("costs", []):
            if c.get("record_kind") != "instruction":
                continue
            t = c.get("target_pc24")
            t = int(t, 16) if isinstance(t, str) else t
            if (t >> 16) & 0xFF in WRAM:
                executed[(t >> 16) & 0xFF].add(t & 0xFFFF)
                widths[((t >> 16) & 0xFF, t & 0xFFFF)][c.get("entry_mx", "M1X1")] += c.get("guest_cycles", 1)
    return blobs, executed, n, widths


JUMPS = {0x20: "JSR", 0x4C: "JMP"}


def derived_targets(out, blobs, executed, widths):
    """Entries the capture's tracker never saw: a `JSR`/`JMP abs` inside a declared routine that the
    corpus executed, to a WRAM address outside that routine which the corpus also executed. The
    tracker records only transfers that reach a dispatch chokepoint, so a jump made while the
    interpreter runs the caller (Final Fantasy III's `$7E:758D` is `JSR $7593 / JMP $75DA`) is never
    snapshotted. Its bytes are already in a deterministic snapshot whose 512-byte window covers it;
    the entry widths are the ones the corpus ran it with. Repeats until no new target appears."""
    known = {b["entry"] for b, _, _, _ in out} | {b["entry"] for b in blobs.values()}
    windows = [b for b in blobs.values()]
    found, todo = [], list(out)
    while todo:
        nxt = []
        for b, ln, _kind, _pc in todo:
            bank, base = (b["entry"] >> 16) & 0xFF, b["entry"] & 0xFFFF
            for off in range(min(ln, len(b["bytes"]) - 2)):
                if base + off not in executed.get(bank, ()) or b["bytes"][off] not in JUMPS:
                    continue
                t = b["bytes"][off + 1] | (b["bytes"][off + 2] << 8)
                t24 = (bank << 16) | t
                if base <= t < base + ln or t24 in known or t not in executed.get(bank, ()):
                    continue
                src = next((w for w in windows if (w["entry"] >> 16) & 0xFF == bank
                            and (w["entry"] & 0xFFFF) <= t < (w["entry"] & 0xFFFF) + len(w["bytes"])),
                           None)
                if src is None or not widths[(bank, t)]:
                    continue
                d = {"entry": t24, "mx": widths[(bank, t)].most_common(1)[0][0],
                     "bytes": src["bytes"][t - (src["entry"] & 0xFFFF):], "hits": 0,
                     "caller": f"0x{(bank << 16) | (base + off):06X} {JUMPS[b['bytes'][off]]}",
                     "manifests": 0}
                got = extent(d, executed.get(bank, set()))
                known.add(t24)
                if got is None or got[0] < 2:
                    continue
                found.append((d,) + got)
                nxt.append((d,) + got)
        todo = nxt
    return found


def extent(blob, executed_in_bank):
    """First executed return at/after the entry, as a byte length; None without evidence."""
    entry = blob["entry"] & 0xFFFF
    for off in range(0, len(blob["bytes"])):
        pc = entry + off
        if pc not in executed_in_bank:
            continue                      # not a boundary the corpus demonstrated
        op = blob["bytes"][off]
        if op in RETURNS:
            return off + 1, RETURNS[op], pc
    return None


def parse_existing(path):
    """{entry: (mx, bytes, comment)} from a committed block. Committed bodies are proven by the gates that
    landed them, so a later capture must never drop them — and a capture of a build that already
    compiles these routines records nothing, so a naive rewrite would undo the win in silence."""
    have = {}
    if not os.path.exists(path):
        return have
    prev = ""
    for line in open(path, encoding="utf-8").read().splitlines():
        parts = line.split()
        if len(parts) == 4 and parts[0] == "ram_routine":
            try:
                # the provenance comment written above it, kept as it was
                have[int(parts[1], 16)] = (parts[2], bytes.fromhex(parts[3]),
                                           prev if prev.startswith("# $") else None)
            except ValueError:
                continue
        prev = line
    return have


def main(argv):
    if len(argv) < 3:
        raise SystemExit(__doc__)
    cov_dir, cfg_dir = argv[1], argv[2]
    opts = argv[3:]
    dry = "--dry-run" in opts
    min_hits = int(opts[opts.index("--min-hits") + 1]) if "--min-hits" in opts else 1
    # The analyzer packs blobs into the ROM window (fork b584667b); it used to give each its own
    # $8000 slot, which held a 3 MiB HiROM image to 32. --max N still caps the count; 0 (the
    # default) keeps every routine with executed-return evidence.
    max_n = int(opts[opts.index("--max") + 1]) if "--max" in opts else 0

    blobs, executed, manifests, widths = collect(cov_dir)
    rows = [b for b in blobs.values() if b["hits"] >= min_hits]
    rows.sort(key=lambda b: -b["hits"])
    out, skipped = [], []
    for b in rows:
        bank = (b["entry"] >> 16) & 0xFF
        got = extent(b, executed.get(bank, set()))
        if got is None:
            skipped.append(b)
            continue
        ln, kind, pc = got
        if ln < 2:
            skipped.append(b)
            continue
        out.append((b, ln, kind, pc))
    derived = derived_targets(out, blobs, executed, widths)
    out += derived
    replace = "--replace" in opts

    print(f"captures: {manifests} manifests; {len(blobs)} deterministic ram_routine blobs, "
          f"{len(rows)} at >= {min_hits} hits")
    total = 0
    for b, ln, kind, pc in out:
        total += b["hits"]
        print(f"  ${ (b['entry']>>16)&0xFF:02X}:{b['entry']&0xFFFF:04X} {b['mx']} "
              f"len={ln:4d} ends {kind}@${pc:04X} hits={b['hits']:,} "
              f"(seen in {b['manifests']}/55 saves)")
    print(f"emitting {len(out)} ram_routine directives covering {total:,} entry hits "
          f"({len(derived)} derived from jumps out of a snapshot); "
          f"{len(skipped)} blobs without executed-return evidence")
    if dry:
        return 0

    per_bank = collections.defaultdict(dict)
    for b, ln, kind, pc in out:
        bank = (b["entry"] >> 16) & 0xFF
        # One body per entry. `out` is hit-ranked, so the first width seen is the one the corpus
        # enters most (FF III's title NMI $7E:7233: M1X0 10,169 hits, the interrupted widths M0X0,
        # M0X1, M1X1 a handful); a later, rarer width must not replace it.
        if b["entry"] in per_bank[bank]:
            continue
        per_bank[bank][b["entry"]] = {"mx": b["mx"], "bytes": b["bytes"][:ln], "hits": b["hits"],
                                      "note": f"{kind}@+{ln - 1}", "caller": b["caller"],
                                      "committed": False}
    # Committed bodies rank first and are never dropped: a capture of a build that already compiles
    # them records nothing at those addresses.
    for bank in (0x7E, 0x7F):
        path = os.path.join(cfg_dir, f"bank{bank:02x}.cfg")
        if replace:
            continue
        # A committed body also wins over a fresh capture of the same entry: once it is compiled, the
        # interpreter no longer runs its first return, so the capture's extent grows past it.
        for entry, e in parse_existing(path).items():
            per_bank[bank].pop(entry, None)          # re-insert, so committed keep file order
            per_bank[bank][entry] = {"mx": e[0], "bytes": e[1], "hits": 0, "note": "committed",
                                     "caller": None, "committed": True, "comment": e[2]}

    for bank in sorted(per_bank):
        ranked = sorted(per_bank[bank].items(),
                        key=lambda kv: (0 if kv[1]["committed"] else 1, -kv[1]["hits"]))
        chosen = ranked[:max_n] if max_n else ranked
        path = os.path.join(cfg_dir, f"bank{bank:02x}.cfg")
        text = open(path, encoding="utf-8").read() if os.path.exists(path) else f"bank = {bank:02x}"
        head = text.split(BEGIN)[0].rstrip()
        # Hand-written directives after the block (e.g. an exit_mx_variant) survive a rewrite.
        tail = text.split(END, 1)[1].strip("\n") if END in text else ""
        lines = [BEGIN,
                 "# Extent comes from the corpus's own executed-instruction addresses. The runtime",
                 "# byte-match guard (cpu_state.c:1108-1126) hashes exactly this extent, so a changed",
                 "# WRAM payload falls back to the interpreter; it does NOT prove the extent is the",
                 "# whole routine — uncovered edges hand back, and divergence is the co-sim's to catch.",
                 "# Committed under ADR 0029 so a clone or CI build reproduces this coverage without",
                 "# a capture. Committed bodies are listed first."]
        n_committed = 0
        for entry, e in chosen:
            n_committed += 1 if e["committed"] else 0
            lines.append(e.get("comment") or
                         f"# ${entry & 0xFFFF:04X} {e['mx']} "
                         + (f"via {e['caller']} " if e["caller"] else "")
                         + f"{e['note']} hits={e['hits']:,}")
            lines.append(f"ram_routine {entry & 0xFFFFFF:06x} {e['mx']} {e['bytes'].hex()}")
        lines.append(END)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write((head + "\n\n" if head else "") + "\n".join(lines) + "\n"
                     + ("\n" + tail + "\n" if tail else ""))
        print(f"  wrote {path}: {len(chosen)} routines ({len(chosen) - n_committed} from this "
              f"capture, {n_committed} already committed)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
