#!/usr/bin/env python3
"""The playthrough's own interpreted-cost frontier, and how it reorders the story corpus.

    playthrough_frontier.py [--cov-dir DIR] [--corpus-dir DIR] [--interp-log LOG] [--top N]

The lever list today was built on `build/cov-disp` — the 55 story saves. That
corpus is a proxy for the whole game; the question this tool answers is whether
the proxy is the game: does the playthrough's own tier-2 capture (the erokky
885,173-frame run, `build/cov-playthrough`) put the same sites at the top, and
in the same order?

All numbers come from the capture files themselves — `costs[]` (own-PC
interpreted instructions and guest cycles) and `discoveries[]` (inbound fallback
reasons, keyed by target PC) — aggregated per `target_pc24`, exactly as
`corpus_prefilter.py` and `width_class.py` do. Nothing is inferred from the
analyzer; the capture is the evidence. The cross-check uses the `interp-stats
exit` host line (the run's own totals), parsed from `pt1`'s log by default.

Reported
--------
1. Playthrough totals: interpreted instructions, interpreted guest cycles,
   total CPU cycles, interpreted share, frames, distinct PCs, captures.
2. The 30 hottest sites by interpreted instructions and by interpreted guest
   cycles (they differ), each with `entry_mx` and the inbound `fallback_reason`
   mix (from `discoveries[]`).
3. The reordering comparison against the corpus: which playthrough-top-30
   sites are NOT in the corpus top-30 and vice versa. That is the deliverable —
   it says whether today's lever list is built on an unrepresentative corpus.
4. The cross-check itself: capture totals vs `interp-stats exit`. The two are
   the same run's records in two places; a mismatch is a capture bug (records
   dropped or not flushed), not a modelling difference.

Use
---
    tools/playthrough_frontier.py                    # defaults
    tools/playthrough_frontier.py --top 20
    tools/playthrough_frontier.py --interp-log build/playthrough/pt2/stderr.log

The `--interp-log` default is the pt1 log; it is the same playthrough, same
totals. `--cov-dir` must be the capture tree; `--corpus-dir` the story corpus.

Exit codes: 0 = frontier computed; 2 = the playthrough capture is absent or
empty (there is nothing to analyze; do not regenerate it from here); 3 = the
corpus tree is missing, which makes the reordering comparison impossible.
"""
import argparse
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from corpus_prefilter import parse_pc  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_COV = os.path.join(ROOT, "build", "cov-playthrough")
DEFAULT_CORPUS = os.path.join(ROOT, "build", "cov-disp")
DEFAULT_INTERP = os.path.join(ROOT, "build", "playthrough", "pt1", "stderr.log")
INTERP_EXIT = re.compile(
    r"interp-stats exit f=(\d+) insns=(\d+) cycles=(\d+) of (\d+) \(([\d.]+)% interpreted\)")
TOP = 30

# The idle-poll account sites (docs/status/2026-12-05-throughput-and-wram.md);
# listed so their weight is legible and not silently re-explained as a lever.
POLL_PCS = {0xC00564, 0xC00566, 0xC00568, 0xC500A3, 0xC500A6, 0x7E7206}


def scan_capture_tree(cov_dir):
    """Read the tier-2 captures once and aggregate the three views the frontier needs.

    Returns a dict with: captures, skipped, insns, cycles, pcs (set), per_pc
    ({pc: [insns, cycles, saves_seen]}), mx ({pc: {entry_mx: rows}}), reasons
    ({pc: {fallback_reason: hits}}), dropped_cost_samples, total_tier_hits,
    distinct_sites. A file that cannot be read/parsed, or that says
    `checkpoint_complete: false`, is counted as skipped and never aggregated.
    """
    per_pc, mx, reasons = {}, {}, {}
    insns = cycles = caps = dropped = tier_hits = distinct = 0
    skipped = []
    for path in sorted(glob.glob(os.path.join(cov_dir, "**", "*.json"), recursive=True)):
        try:
            with open(path, encoding="utf-8") as f:
                rec = json.load(f)
        except (OSError, ValueError) as err:
            skipped.append(f"{os.path.basename(path)}: {type(err).__name__}")
            continue
        if not isinstance(rec, dict):
            skipped.append(f"{os.path.basename(path)}: not a capture object")
            continue
        if not rec.get("checkpoint_complete", True):
            skipped.append(f"{os.path.basename(path)}: not a complete capture")
            continue
        caps += 1
        dropped += int(rec.get("dropped_cost_samples", 0) or 0)
        tier_hits += int(rec.get("total_tier_hits", 0) or 0)
        distinct += int(rec.get("distinct_sites", 0) or 0)
        for row in rec.get("costs", []) or []:
            pc = parse_pc(row.get("target_pc24"))
            if pc is None:
                continue
            ent = per_pc.setdefault(pc, [0, 0, set()])
            ent[0] += int(row.get("interpreted_instructions", 0) or 0)
            ent[1] += int(row.get("guest_cycles", 0) or 0)
            ent[2].add(path)
            insns += int(row.get("interpreted_instructions", 0) or 0)
            cycles += int(row.get("guest_cycles", 0) or 0)
            k = row.get("entry_mx", "?")
            mx.setdefault(pc, {})[k] = mx.setdefault(pc, {}).get(k, 0) + 1
        for row in rec.get("discoveries", []) or []:
            tgt = parse_pc(row.get("target_pc24"))
            if tgt is None:
                continue
            why = row.get("fallback_reason", "?")
            hits = int(row.get("observed_hits", 0) or 0)
            reasons.setdefault(tgt, {})[why] = reasons.setdefault(tgt, {}).get(why, 0) + hits
    return dict(captures=caps, skipped=skipped, insns=insns, cycles=cycles,
                pcs=set(per_pc), per_pc=per_pc, mx=mx, reasons=reasons,
                dropped_cost_samples=dropped, total_tier_hits=tier_hits,
                distinct_sites=distinct)


def tail_read(log, keep=200000):
    """The last `keep` bytes of a log as text. Host logs are per-frame and tens
    of MB; the summaries this tool needs are at the tail."""
    size = os.path.getsize(log)
    with open(log, "rb") as f:
        f.seek(max(0, size - keep))
        return f.read().decode("utf-8", "replace")


def interp_exit(log):
    """The last `interp-stats exit` line in a host log, or None."""
    m = None
    for m in INTERP_EXIT.finditer(tail_read(log, 200000)):
        pass
    return m


def fmt_pc(pc):
    return f"$ {(pc >> 16) & 0xFF:02X}:{pc & 0xFFFF:04X}"


def fmt_int(n):
    return f"{n:,}"


def fmt_mx(mx):
    return " ".join(f"{k}={v}" for k, v in sorted(mx.items(), key=lambda kv: -kv[1])) if mx else "-"


def fmt_reasons(r):
    if not r:
        return "-"
    total = sum(r.values())
    return " ".join(f"{k}={v * 100 // total}%" for k, v in sorted(r.items(), key=lambda kv: -kv[1]))


def ranking(per_pc, key, top):
    """The `top` PCs by `key` (0 = insns, 1 = cycles)."""
    return [pc for pc, _ in sorted(per_pc.items(), key=lambda kv: -kv[1][key])[:top]]


def report(name, t, top):
    """One tree's totals + top tables, as markdown lines."""
    out = [f"## {name}", ""]
    if not t["per_pc"]:
        out.append(f"- no records in {name} (empty or absent)")
        return out
    out.append(f"- captures: {t['captures']} complete; {len(t['skipped'])} skipped")
    out.append(f"- distinct interpreted PCs: {len(t['pcs'])}")
    out.append(f"- interpreted instructions: {fmt_int(t['insns'])}")
    out.append(f"- interpreted guest cycles: {fmt_int(t['cycles'])}")
    out.append(f"- total_tier_hits (host counter): {fmt_int(t['total_tier_hits'])}")
    if t["dropped_cost_samples"]:
        out.append(f"- WARN dropped_cost_samples: {fmt_int(t['dropped_cost_samples'])} — "
                   "the capture table overflowed and dropped records")
    out.append("")
    for key, label in ((0, "interpreted instructions"), (1, "interpreted guest cycles")):
        out.append(f"### top {top} by {label}")
        out.append("")
        out.append("| # | PC | insns | cyc | entry_mx | fallback mix (target-side) |")
        out.append("|---|----|------:|----:|----------|--------------------------|")
        for i, pc in enumerate(ranking(t["per_pc"], key, top), 1):
            ins, cyc, _sv = t["per_pc"][pc]
            mark = " (poll)" if pc in POLL_PCS else ""
            out.append(f"| {i} | {fmt_pc(pc)}{mark} | {fmt_int(ins)} | {fmt_int(cyc)} | "
                       f"{fmt_mx(t['mx'].get(pc, {}))} | {fmt_reasons(t['reasons'].get(pc, {}))} |")
        out.append("")
    return out


def reorder(name_pt, top_pt, name_corp, top_corp, t_pt, t_corp, key):
    """The set difference of the two top-N lists, each side's cost paired with
    whether the other tree sees the site at all."""
    key_ix = 0 if key == "insns" else 1
    out = [f"### {name_pt} vs {name_corp}: {key} top-{len(top_pt)}", ""]
    pt_set, cor_set = set(top_pt), set(top_corp)
    only_pt = sorted(pt_set - cor_set, key=lambda pc: -t_pt["per_pc"][pc][key_ix])
    only_corp = sorted(cor_set - pt_set, key=lambda pc: -t_corp["per_pc"][pc][key_ix])
    out.append(f"- in {name_pt} top, NOT in {name_corp} top: **{len(only_pt)}**")
    for pc in only_pt:
        ins, cyc, _ = t_pt["per_pc"][pc]
        why = "never in the corpus tree" if pc not in t_corp["per_pc"] else "in the corpus tree, but below its top"
        out.append(f"  - `{fmt_pc(pc)}`: {fmt_int(ins)} insns / {fmt_int(cyc)} cyc — {why}")
    out.append(f"- in {name_corp} top, NOT in {name_pt} top: **{len(only_corp)}**")
    for pc in only_corp:
        ins, cyc, _ = t_corp["per_pc"][pc]
        why = "never in the playthrough tree" if pc not in t_pt["per_pc"] else "in the playthrough tree, but below its top"
        out.append(f"  - `{fmt_pc(pc)}`: {fmt_int(ins)} insns / {fmt_int(cyc)} cyc — {why}")
    out.append("")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="playthrough_frontier.py", description=__doc__.splitlines()[0])
    ap.add_argument("--cov-dir", default=DEFAULT_COV, help="playthrough tier-2 capture tree")
    ap.add_argument("--corpus-dir", default=DEFAULT_CORPUS, help="story-corpus tier-2 capture tree")
    ap.add_argument("--interp-log", default=DEFAULT_INTERP,
                    help="host log whose `interp-stats exit` line cross-checks the capture totals")
    ap.add_argument("--top", type=int, default=TOP, help="rows per ranking")
    args = ap.parse_args(argv)

    if not os.path.isdir(args.cov_dir) or not glob.glob(os.path.join(args.cov_dir, "**", "*.json"), recursive=True):
        print(f"ERROR: {args.cov_dir} has no tier-2 capture JSON; nothing to analyze.", file=sys.stderr)
        print("       The frontier dataset is produced by the full-playthrough run with", file=sys.stderr)
        print("       SNESRECOMP_COVERAGE_DIR set (see docs). This tool does not regenerate captures.", file=sys.stderr)
        return 2
    if not os.path.isdir(args.corpus_dir) or not glob.glob(os.path.join(args.corpus_dir, "**", "*.json"), recursive=True):
        print(f"ERROR: {args.corpus_dir} has no tier-2 capture JSON; the reordering comparison is impossible.", file=sys.stderr)
        return 3

    pt = scan_capture_tree(args.cov_dir)
    cor = scan_capture_tree(args.corpus_dir)
    interp = interp_exit(args.interp_log) if os.path.isfile(args.interp_log) else None

    out = ["# Playthrough frontier vs the story-corpus frontier", ""]
    out += report("playthrough capture", pt, args.top)
    out += report("story corpus (build/cov-disp)", cor, args.top)

    out.append("## cross-check: capture totals vs `interp-stats exit`")
    out.append("")
    if interp is None:
        out.append(f"- no `interp-stats exit` line found in `{args.interp_log}`; the capture share "
                   "cannot be validated against the host totals.")
    elif os.path.abspath(args.cov_dir) != DEFAULT_COV:
        # the tree under analysis is not the run the host log describes, so a
        # difference in totals is a coverage ratio, not record loss — but the
        # ratio itself is the number worth reporting either way.
        i = int(interp.group(2)); c = int(interp.group(3))
        out.append(f"- `{args.cov_dir}` is not the playthrough tree; the host totals below are "
                   f"`pt1`'s, so this is a coverage ratio: capture {fmt_int(pt['insns'])} insns / "
                   f"{fmt_int(pt['cycles'])} cyc vs host {fmt_int(i)} insns / {fmt_int(c)} cyc "
                   f"= {100.0 * pt['insns'] / i:.1f}% of the playthrough's instructions, "
                   f"{100.0 * pt['cycles'] / c:.1f}% of its cycles.")
    else:
        f, i, c, allc, pct = (int(interp.group(1)), int(interp.group(2)), int(interp.group(3)),
                             int(interp.group(4)), float(interp.group(5)))
        out.append(f"- host: `{f}` frames, {fmt_int(i)} interpreted insns, {fmt_int(c)} interpreted cycles "
                   f"of {fmt_int(allc)} total ({pct}%).")
        out.append(f"- capture: {fmt_int(pt['insns'])} insns, {fmt_int(pt['cycles'])} cyc.")
        agree_i = pt["insns"] == i
        agree_c = pt["cycles"] == c
        out.append(f"- insns agree: {agree_i}; cycles agree: {agree_c}.")
        if not agree_i or not agree_c:
            out.append(f"- the capture is missing {fmt_int(i - pt['insns'])} insns / {fmt_int(c - pt['cycles'])} cyc "
                       "of interpreter records — the table above is an undercount of the frontier.")
    out.append("")

    out.append("## reordering comparison")
    out.append("")
    out.append(f"Same capture format, two corpora; `top = {args.top}`.")
    out.append("")
    out += reorder("playthrough", ranking(pt["per_pc"], 0, args.top),
                   "corpus", ranking(cor["per_pc"], 0, args.top), pt, cor, "insns")
    out += reorder("playthrough", ranking(pt["per_pc"], 1, args.top),
                   "corpus", ranking(cor["per_pc"], 1, args.top), pt, cor, "cycles")

    seen = [pc for pc in pt["per_pc"] if pc in cor["per_pc"]]
    seen_cyc = sum(pt["per_pc"][pc][1] for pc in seen)
    out.append("## verdict")
    out.append("")
    out.append(f"- playthrough interpreted cycles: {fmt_int(pt['cycles'])} across {len(pt['per_pc'])} distinct PCs")
    out.append(f"- of those, PCs the corpus tree also saw: {len(seen)}, "
               f"{fmt_int(seen_cyc)} cyc ({100.0 * seen_cyc / pt['cycles']:.2f}%)")
    miss = len(pt["per_pc"]) - len(seen)
    out.append(f"- the corpus never sees {miss} PCs carrying {fmt_int(pt['cycles'] - seen_cyc)} cyc "
               f"({100.0 * (pt['cycles'] - seen_cyc) / pt['cycles']:.2f}%) of the playthrough's interpreted cost")
    return "\n".join(out)


if __name__ == "__main__":
    sys.exit(main())
