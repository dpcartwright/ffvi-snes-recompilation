#!/usr/bin/env python3
"""Rank interpreted sites by cost, and separate the promotable ones from the irreducible.

Reads tier-2 capture JSONs (one per run: they carry a `costs` list of
{target_pc24, entry_mx, interpreted_instructions, guest_cycles}) and totals the cost
per target site. That answers "what is the interpreter actually doing", which is the
question a coverage decision needs and a node count cannot answer.

The second half is the one that matters for promotion: a site is *promotable* when its
symbol is present in port/recomp/symbols.toml with `emit = false`. A site whose symbol
is already `emit = true`, or absent from symbols.toml entirely, cannot be fixed by
flipping a config row - it is irreducible by this lever and needs a mechanism change.

Usage:
  tools/rank-interp-sites.py CAPTURE_DIR [--top N] [--by-bank] [--promotable]
  tools/rank-interp-sites.py build/cov-playthrough2 --promotable --top 30

Every capture in one directory must describe one program: the script prints each
capture's program_digest and refuses to mix them silently, because that is exactly the
error that made the 2026-12-08 axis comparison meaningless.
"""
import argparse
import collections
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_captures(paths):
    """Yield (name, doc) for capture JSONs, skipping the .jsonl sidecars."""
    for p in paths:
        if p.endswith(".jsonl"):
            continue
        try:
            with open(p) as fh:
                doc = json.load(fh)
        except (OSError, ValueError) as exc:
            print("skip %s: %s" % (p, exc), file=sys.stderr)
            continue
        if "costs" not in doc:
            continue
        yield os.path.basename(p), doc


def _pc_key(p):
    """Normalise a capture pc24 to (int_pc, display_string) or (None, None).

    A tier-2 cost row carries `site_pc24` as an INTEGER and `target_pc24` as a HEX
    STRING ("0xC31370"); the discoveries[] sidecar rows are the hex form on both
    sides. Comparing the two forms as written never matches anything, which is how
    a hand-rolled analysis of these files reported "0 sites" instead of raising.
    Both sides are normalised here so a cost row, a discovery row and a
    symbols.toml row all meet on the same 24-bit integer.
    """
    if p is None or isinstance(p, bool):
        return None, None
    if isinstance(p, int):
        v = p
    elif isinstance(p, str):
        try:
            v = int(p, 16)
        except ValueError:
            return None, None
    else:
        return None, None
    return v, "0x%06X" % (v & 0xFFFFFF)


def _read_funcs(path):
    """Each `[[func]]` table body of symbols.toml, in file order.

    symbols.toml is a repeated-table document - one `[[func]]` header per function,
    each field on its own line:

        [[func]]
        name = "I_NMI"
        addr = "ff10"      # quoted hex, low 16 bits
        bank = 0           # int (decimal or 0x-prefixed)
        emit = false       # true -> compiled; false -> interpreted

    Splitting on the header line, rather than tracking a `cur` name across lines,
    is what the previous parser got wrong: it looked for `[symbols.<name>]` and
    `name = { emit = true }` forms that this file never writes, so it matched 0 of
    2,439 rows and every site looked like it had no symbol.
    """
    with open(path) as fh:
        text = fh.read()
    return re.split(r"^\[\[func\]\]\s*$", text, flags=re.M)[1:]


def _field(block, name):
    """Field value of one `[[func]]` body, or None; quoted strings unwrapped."""
    m = re.search(r"^%s\s*=\s*(.*?)\s*$" % name, block, re.M)
    if m is None:
        return None
    v = m.group(1)
    if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
        return v[1:-1]
    return v


def _emit_flag(block):
    """Row's emit flag, defaulting to False - the default of the config."""
    return (_field(block, "emit") or "false").strip().lower() == "true"


def _addr_list(block):
    """Every 16-bit address a row declares, as ints; [] when nothing is usable.

    Addresses are quoted 16-bit hex (`"0ba7"`). A row that declared several would
    name them as a TOML array (`addr = ["0ba7", "0bb3"]`), so all hex in the value
    is collected; no row in the committed file does today. A row with no usable
    address is skipped rather than crashing the run.
    """
    raw = _field(block, "addr")
    if raw is None:
        return []
    out = []
    for a in re.findall(r"[0-9A-Fa-f]{1,6}", raw):
        try:
            out.append(int(a, 16))
        except ValueError:
            continue
    return out


def _bank(block):
    """Row's 24-bit bank base ((bank & 0xFF) << 16), or None if absent/bad."""
    b = _field(block, "bank")
    if b is None:
        return None
    try:
        return (int(b, 0) & 0xFF) << 16
    except ValueError:
        return None


def symbols_emit_flags(path):
    """Map symbol name -> emit flag, from the repeated `[[func]]` tables.

    Name-keyed view; the annotation uses the address-keyed one in
    symbol_addr_flags(). A func missing `emit` is false, the default of the
    config; a func with no name is skipped, since a flag needs a name to hang on
    to. The file path may be missing entirely, which yields {}.
    """
    flags = {}
    try:
        blocks = _read_funcs(path)
    except OSError:
        return {}
    for block in blocks:
        name = _field(block, "name")
        if name is not None:
            flags[name] = _emit_flag(block)
    return flags


def symbol_addr_flags(path):
    """Map 24-bit function address -> emit flag, for the rows that declare one.

    A cost row's `target_pc24` is the entry point of the interpreted scope that ran
    the work, which is the address a `[[func]]` row declares when the row exists.
    Key = (bank & 0xFF) << 16 | addr, matching that form. Deciding promotion by
    address - rather than by a name suffix, as the old code did - is what makes the
    annotation honest: bank-qualified names collide across banks, the `I_*` vector
    rows carry a bank-0 base the old suffix test could not reach, and the
    `interp@$XXXXXX` name the runner synthesises is pushed once per scope ENTRY and
    says nothing about whether a row is compiled.
    Rows with no bank or no address are skipped: there is nothing to compare a site
    to.
    """
    by_addr = {}
    try:
        blocks = _read_funcs(path)
    except OSError:
        return by_addr
    for block in blocks:
        bank = _bank(block)
        addrs = _addr_list(block)
        if bank is None or not addrs:
            continue
        emit = _emit_flag(block)
        for a in addrs:
            by_addr[bank | a] = emit
    return by_addr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("capture_dir")
    ap.add_argument("--top", type=int, default=25)
    ap.add_argument("--by-bank", action="store_true")
    ap.add_argument("--promotable", action="store_true",
                    help="cross-reference symbols.toml emit flags")
    ap.add_argument("--symbols", default=os.path.join(ROOT, "port/recomp/symbols.toml"))
    args = ap.parse_args()

    paths = sorted(glob.glob(os.path.join(args.capture_dir, "**", "*.json"), recursive=True))
    if not paths:
        print("no capture JSONs under %s" % args.capture_dir, file=sys.stderr)
        return 2

    per_site = collections.Counter()      # display key -> interpreted instructions
    per_site_cyc = collections.Counter()
    per_bank = collections.Counter()
    per_reason = collections.Counter()
    digests = collections.Counter()
    sites_by_bank = collections.defaultdict(set)
    n_caps = 0

    for name, doc in load_captures(paths):
        n_caps += 1
        digests[(doc.get("identity") or {}).get("program_digest", "?")] += 1
        for c in doc.get("costs", []):
            tgt_i, tgt_k = _pc_key(c.get("target_pc24"))
            if tgt_i is None:
                continue
            ins = c.get("interpreted_instructions", 0) or 0
            cyc = c.get("guest_cycles", 0) or 0
            per_site[tgt_k] += ins
            per_site_cyc[tgt_k] += cyc
            per_bank[tgt_i >> 16] += ins
            sites_by_bank[tgt_i >> 16].add(tgt_k)
        for dv in doc.get("discoveries", []):
            per_reason[dv.get("fallback_reason") or "(none)"] += dv.get("observed_hits", 0) or 0

    total_ins = sum(per_site.values())
    total_cyc = sum(per_site_cyc.values())
    print("captures: %d   sites: %d" % (n_caps, len(per_site)))
    print("total interpreted: %d instructions / %d cycles" % (total_ins, total_cyc))
    if len(digests) > 1:
        print("\n!! MIXED PROGRAMS - these captures are not comparable:")
        for d, n in digests.most_common():
            print("   %s  in %d capture(s)" % (d[:16], n))
    else:
        print("program_digest: %s" % next(iter(digests))[:16])
    print()

    flags = symbols_emit_flags(args.symbols) if args.promotable else {}
    by_addr = symbol_addr_flags(args.symbols) if args.promotable else {}
    if args.promotable:
        print("symbols.toml: %d symbols, %d emit=true"
              % (len(flags), sum(1 for v in flags.values() if v is True)))
        print()

    def classify(pc):
        """The emit flag of the [[func]] declared AT this target's address.

        A cost row's `target_pc24` is a CALL TARGET - the address entered when the
        interpreted scope began - and a `[[func]]` row names such an address, so the
        row that could flip this site is the one whose bank+addr equal it. That is
        why the join is by address and not by a name suffix, as the old code did:
        bank-qualified names collide across banks, the `I_*` vector rows sit at a
        bank-0 base no suffix test reaches, and the `interp@$XXXXXX` name the runner
        synthesises is pushed once per scope ENTRY, so it counts entries, never work.

        So "(no symbol row)" is a claim about symbols.toml, not about the cost: the
        interpreter is paying this much work, but no declared function begins at
        that address, so there is no `emit` row here to flip - the work sits inside
        a larger declared scope, or inside none.
        """
        if not args.promotable:
            return ""
        emit = by_addr.get(int(pc, 16))
        if emit is None:
            return "  (no symbol row)"
        return "  emit=%s" % ("TRUE(already compiled)" if emit else "false <- PROMOTABLE")

    print("%-14s %14s %10s %s" % ("target", "interp insns", "share", "note" if args.promotable else ""))
    for pc, ins in per_site.most_common(args.top):
        print("%-14s %14d %9.3f%%%s" % (pc, ins, 100.0 * ins / total_ins if total_ins else 0, classify(pc)))

    if args.by_bank:
        print("\nby bank:")
        for bank, ins in per_bank.most_common(20):
            print("  $%02X  %14d  %6.2f%%  over %d site(s)"
                  % (bank, ins, 100.0 * ins / total_ins if total_ins else 0, len(sites_by_bank[bank])))

    if per_reason:
        print("\nfallback reasons (observed hits):")
        for r, n in per_reason.most_common(12):
            print("  %-24s %d" % (r, n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
