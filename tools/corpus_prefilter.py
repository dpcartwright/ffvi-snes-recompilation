#!/usr/bin/env python3
"""Predict whether a candidate address can matter to the corpus before paying for a gate.

  corpus_prefilter.py <cov-dir> <pc24>[,<pc24>…]
  corpus_prefilter.py <cov-dir> --top N
  corpus_prefilter.py <cov-dir> --all
  … [--gen-dir DIR]      # default port/src/gen; point it at another build to compare

An experiment costs a full generate + build + 55-save corpus + co-sim cycle before
it can answer a question, and the answer has often been knowable in seconds from
data already on disk: the tier-2 captures already say whether the callee runs in
the corpus at all, and the analyzer's program manifest already says whether it is
compiled. A callee whose 13 accepted exit-width facts never fire because it
never executes in the corpus was precludable in milliseconds. This tool reads
that data and prints the verdict.

Columns (per requested address):
  interp  sum of `costs[].interpreted_instructions` across complete manifests —
          how much the interpreted tier spends on it over the whole corpus;
  saves   how many of the corpus captures (<= 55) saw it at all;
  trans.  as a `discoveries[].target_pc24`, the site_kind/fallback_reason with
          summed `observed_hits`; plus the transfer count when the address is
          the *site* of a transfer (a dispatcher body, typically).
  node    a node in program_manifest.json (keyed pc+variant): the analyzer
          emitted a body for it; `gen` says the literal 24-bit token appears in
          the bank's `bank*_v2.c` files, `dispatch` in the dispatch table.
  verdict NEVER-RUNS-IN-CORPUS / EXECUTES-INTERPRETED (no body at all) /
          EXECUTES-PARTLY (a body exists for another width variant — the
          `missing_exact_variant` case, still worth a gate) / AMBIGUOUS, plus the
          imperative call to make with it. Interpreted cost always outranks the
          node flag, for the reason above.

Verdicts are not policy: a zero here says "this build's capture sees nothing",
which is exactly what makes the experiment cheap to skip. A non-zero count says
"the corpus exercised it", not that a directive on it would help — that still
needs the analyzer-side reasoning in docs/research/05.

`--top N` lists the N hottest interpreted targets in <cov-dir> (same verdict
column), which is how the frontier gets re-checked without a single build;
`--all` does the same for every interpreted target that has any cost.

The 65 MB program manifest is parsed once and reduced to a {pc: variant-count}
map; a capture file that cannot be read or parsed is reported and skipped
(a missing save must not abort the run).
"""
import collections
import glob
import json
import os
import subprocess
import sys
import time

# Resolved from the script's own location so the tool works in any clone; --gen-dir overrides it.
# The manifest identity is printed on every run on purpose: a stale, wrong-build manifest produced
# a bogus frontier ranking once already (docs/status/2026-12-05-capture-dispatch.md).
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEN_DIR = os.path.join(ROOT, "port", "src", "gen")
PROGRAM_MANIFEST = os.path.join(GEN_DIR, "program_manifest.json")


def parse_pc(token):
    """`0xC018A3` / `C018A3` / `c018a3` / `0x00c018a3` -> 0xC018A3, or None."""
    s = token.strip()
    if s.lower().startswith("0x"):
        s = s[2:]
    try:
        v = int(s, 16)
    except ValueError:
        return None
    return v if 0 <= v <= 0xFFFFFF else None


def load_captures(cov_dir):
    """Scan the tier-2 manifests once, collecting the three views we need.

    Returns (cost, trans, site, skips, n) where cost is {pc: [instr, saves,
    hits]} for the interpreted tier, trans is {(site, target): [hits, kinds,
    saves]} and site is {site: [hits, kinds, saves]} for transfers observed at
    the address. A non-complete or unreadable capture is skipped, not fatal.
    """
    paths = sorted(glob.glob(os.path.join(cov_dir, "**", "*.json"), recursive=True))
    cost = collections.defaultdict(lambda: [0, set(), 0])
    trans = collections.defaultdict(lambda: [0, set(), set()])
    site = collections.defaultdict(lambda: [0, set(), set()])
    skips, n = [], 0
    for path in paths:
        try:
            rec = json.load(open(path, encoding="utf-8"))
        except (ValueError, OSError) as err:
            skips.append(f"{os.path.basename(path)}: {type(err).__name__}")
            continue
        if not isinstance(rec, dict):
            skips.append(f"{os.path.basename(path)}: not a capture object")
            continue
        if not rec.get("checkpoint_complete", True):
            skips.append(f"{os.path.basename(path)}: checkpoint not complete")
            continue
        n += 1
        for row in rec.get("costs", []) or []:
            pc = parse_pc(str(row.get("target_pc24", "")))
            if pc is None:
                continue
            ent = cost[pc]
            ent[0] += int(row.get("interpreted_instructions", 0) or 0)
            ent[1].add(path)
            ent[2] += 1
        for row in rec.get("discoveries", []) or []:
            tgt = parse_pc(str(row.get("target_pc24", "")))
            src = parse_pc(str(row.get("site_pc24", "")))
            kind = row.get("site_kind", "?")
            why = row.get("fallback_reason", "?")
            hits = int(row.get("observed_hits", 0) or 0)
            if tgt is not None:
                ent = trans[(src, tgt)]
                ent[0] += hits
                ent[1].add(f"{kind}/{why}")
                ent[2].add(path)
            if src is not None:
                ent = site[src]
                ent[0] += hits
                ent[1].add(f"{kind}/{why}")
                ent[2].add(path)
    return cost, trans, site, skips, n


def load_nodes(path):
    """{pc: variants} over every function node in the analyzer's program
    manifest. One pass over the 65 MB file; only the key PCs are kept, so
    memory stays flat regardless of manifest size."""
    try:
        data = json.load(open(path, encoding="utf-8"))
    except (ValueError, OSError) as err:
        print(f"note: program manifest unreadable ({err})", file=sys.stderr)
        return {}
    nodes = {}
    for key in data.get("nodes", {}):
        head = key.split(":", 1)[0]
        try:
            nodes[int(head, 16)] = nodes.get(int(head, 16), 0) + 1
        except ValueError:
            continue
    return nodes


def gen_evidence(pc, gen_cache):
    """Does the generated tree contain this address? The bank file(s) whose
    bank byte matches are the only candidates, so the grep is two small files
    rather than 657 MB; the result is cached per bank."""
    bank = f"{(pc >> 16) & 0xFF:02x}"
    if bank in gen_cache:
        return gen_cache[bank]
    token = f"0x{pc:06X}"
    files = sorted(glob.glob(os.path.join(GEN_DIR, f"bank{bank}_*_v2.c")))
    files = files or [os.path.join(GEN_DIR, f"bank{bank}_v2.c")]
    present = []
    for f in files:
        try:
            out = subprocess.run(["grep", "-l", "-F", token, f],
                                 capture_output=True, text=True)
            if out.stdout.strip():
                present.append(os.path.basename(f))
        except OSError:
            present = []
            break
    gen_cache[bank] = present
    return present


def fmt(n):
    return f"{n:,}"


def verdict(instr, saves, trans_hits, variants, gen):
    """One of the four verdicts, plus the sentence that goes with it.

    A node means the analyzer emitted a body for *some* width variant — which is
    not the same as the variant the corpus entered. `missing_exact_variant` is
    precisely "a node exists and the entered variant still ran interpreted", so a
    non-zero interpreted cost outranks the node flag: otherwise `--top` would
    silence the exact frontier it exists to list."""
    if instr == 0 and trans_hits == 0:
        extra = "; a compiled body exists that the corpus never reaches" if variants else ""
        return ("NEVER-RUNS-IN-CORPUS", f"do not spend a gate on this{extra}")
    if instr:
        why = f"worth a gate: {fmt(instr)} interpreted instructions over {saves} saves"
        why += (f"; {variants} compiled variant(s) exist, so the entered width is missing"
                if variants else "; no compiled body exists for it")
        if gen and not variants:
            why += " (token in generated C, but that is a trace/operand, not a body)"
        return ("EXECUTES-PARTLY" if variants else "EXECUTES-INTERPRETED", why)
    return ("AMBIGUOUS",
            f"transfer evidence ({fmt(trans_hits)}) with no interpreted cost of its own; "
            "confirm which side runs it before spending a gate")


def report(addr, cost, trans, site, nodes, gen_cache):
    """One row for one address, plus the transfer evidence under it."""
    instr, saves, hits = cost.get(addr, [0, set(), 0])
    saves = len(saves)
    tr = [v for (s, t), v in trans.items() if t == addr]
    tr_hits = sum(v[0] for v in tr)
    tr_kinds = sorted({k for v in tr for k in v[1]})
    tr_saves = len({p for v in tr for p in v[2]})
    sr = [v for s, v in site.items() if s == addr]
    sr_hits = sum(v[0] for v in sr)
    sr_kinds = sorted({k for v in sr for k in v[1]})
    sr_saves = len({p for v in sr for p in v[2]})
    variants = nodes.get(addr, 0)
    gen = gen_evidence(addr, gen_cache)
    name = f"0x{addr:06X}"
    verdict_name, why = verdict(instr, saves, tr_hits, variants, bool(gen))
    print(f"{name}  interp={fmt(instr)} ({saves} saves)  "
          f"trans_target={fmt(tr_hits)} ({tr_saves} saves) [{';'.join(tr_kinds) or '-'}]  "
          f"trans_site={fmt(sr_hits)} ({sr_saves} saves) [{';'.join(sr_kinds) or '-'}]  "
          f"node={variants}  gen={'yes' if gen else 'no'}")
    print(f"    -> {verdict_name}: {why}")
    if gen and not variants:
        # The address shows up as a token in the bank's C files, but the
        # manifest has no body for it: a PC in an operand or jump table, not
        # a compiled function. The capture cost says which one is running.
        print(f"    note: token present in {', '.join(gen)} but no node; "
              "it is not a compiled body")
    if tr:
        top = sorted(tr, key=lambda v: -v[0])[:3]
        seen = " ".join(f"{';'.join(v[1])}={fmt(v[0])}" for v in top)
        print(f"    transfer evidence: {seen} (of {len(tr)} rows)")
    return name, verdict_name, instr, saves, tr_hits, tr_saves, sr_hits, sr_saves, variants, gen


def main(argv):
    global GEN_DIR, PROGRAM_MANIFEST
    if len(argv) < 3:
        raise SystemExit(__doc__)
    cov_dir = argv[1]
    args = argv[2:]
    if not os.path.isdir(cov_dir):
        raise SystemExit(f"corpus_prefilter: {cov_dir} is not a directory")
    if "--gen-dir" in args:
        i = args.index("--gen-dir")
        if i + 1 >= len(args):
            raise SystemExit("corpus_prefilter: --gen-dir needs a directory")
        GEN_DIR = os.path.abspath(args[i + 1])
        PROGRAM_MANIFEST = os.path.join(GEN_DIR, "program_manifest.json")
        args = args[:i] + args[i + 2:]

    cost, trans, site, skips, n = load_captures(cov_dir)
    if skips:
        print(f"note: {len(skips)} capture file(s) skipped "
              f"({skips[0]}{'; …' if len(skips) > 1 else ''})", file=sys.stderr)
    nodes = load_nodes(PROGRAM_MANIFEST)
    stamp = (time.strftime("%Y-%m-%d %H:%M",
                           time.localtime(os.path.getmtime(PROGRAM_MANIFEST)))
             if os.path.exists(PROGRAM_MANIFEST) else "ABSENT")
    print(f"corpus_prefilter: {n} complete captures in {cov_dir}; manifest "
          f"{PROGRAM_MANIFEST} ({stamp}) — {len(nodes)} distinct PCs have a node")

    gen_cache = {}
    if args and args[0] in ("--top", "--all"):
        if args[0] == "--top":
            if len(args) < 2 or not args[1].isdigit():
                raise SystemExit("corpus_prefilter: --top needs a count")
            want = int(args[1])
        else:
            want = None
        rank = sorted(cost.items(), key=lambda kv: -kv[1][0])
        rank = rank[:want] if want else rank
        for pc, (instr, saves, _) in rank:
            report(pc, cost, trans, site, nodes, gen_cache)
        return 0

    addrs = []
    for token in args:
        for part in token.split(","):
            pc = parse_pc(part)
            if pc is None:
                raise SystemExit(f"corpus_prefilter: not a 24-bit address: {part!r}")
            addrs.append(pc)
    for addr in addrs:
        report(addr, cost, trans, site, nodes, gen_cache)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
