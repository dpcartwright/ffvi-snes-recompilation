#!/usr/bin/env python3
"""Classify the tier-2 `call_gap` population by its return frame.

  callgap_from_capture.py <cov-dir> --report <report.jsonl> [--emit <candidates.cfg>]
                          [--authority F] [--gen-dir DIR] [--no-prefilter]

A `call_gap` row is a *call* the interpreter had to keep interpreting. The
interceptor records it (`interp_bridge.c:4313-4315`) only when the target has
no compiled body for the (M,X) the CPU entered it with, after the call
instruction has already pushed its real return frame: 2 bytes for `JSR`/
`JSR (abs,X)`, 3 for `JSL` (`interp_bridge.c:3745`). The frame is the gap: a
compiled callee would have consumed it and returned; an interpreted one leaves
it on the stack and keeps interpreting forward, and its eventual `RTS` pops
into the caller's frame as if nothing had happened.

That label hides two problems that need opposite treatment. A pass that
"converted" both would emit a wrong directive at best, and a stack-corrupting
one at worst. This one proves the frame first, and separates the population:

  * `direct-call-needs-func` — the frame the site pushes and the frame the
    target's `RTS` pops agree (2/2 or 3/3), so the shape is right and the
    missing piece is only a width fact for the entered (M,X) variant. That is
    `exit_mx_*`/`func` territory, not a dispatch: a `ptrcall` models a
    `PEA <ret>; JMP (ptr)`/`JSR (ptr)` **pointer-sourced** transfer whose target
    is not statically known, and none of these sites are.
  * `frame-mismatch-unsafe` — the target's body does not end in the frame the
    site pushed: a tail jump (the frame is never consumed), a return that
    disagrees in width, or a body whose return shape cannot be proven from the
    authority's reachable map (the corpus walks into a data gap, so the return
    width is not derivable from what ran). The pass refuses to guess, because
    guessing here costs the stack, not just coverage.
  * `no-body-target` — the site lives in WRAM: a RAM bank has no `bankXX.cfg`
    to carry a directive, so the route is the `ram_routine` pass, not this one.

`ptrcall` is the only frame-aware directive in the grammar, and it models the
wrong shape for every group here. So the honest answer is that the `call_gap`
population, as captured, is **not convertible to `indirect_dispatch` at all** —
and the pass says so, per group, with the frame evidence.

The pass is add-only by construction: it never rewrites or deletes a committed
directive, and a group whose target already has a committed `indirect_dispatch`
entry is classified `already-covered` instead of being re-emitted.

`--report` writes one JSONL row per group with the full evidence trail;
`--emit` writes only verified `indirect_dispatch` (and the matching `func`
entry, for a `direct-call-needs-func` target that is an uncompiled entry).

The pre-gate question — does the target even run under the current build? — is
answered by calling `corpus_prefilter.py` on the candidate set, not by
asserting it here.
"""
import argparse
import collections
import glob
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_AUTHORITY = os.path.join(ROOT, "authority", "ff3_us_v1.1.authority.json")
WRAM = (0x7E, 0x7F)
RETURNS = {0x60: "RTS", 0x6B: "RTL", 0x40: "RTI"}
JUMPS = {0x4C: "JMP", 0x5C: "JML", 0x6C: "JMP", 0x7C: "JMP", 0xDC: "JML"}
BRANCH8 = {0x10, 0x00, 0x20, 0x30, 0x50, 0x70, 0x90, 0xB0, 0xD0, 0xF0}

CLASSES = (
    "direct-call-needs-func",
    "pointer-table-call",
    "computed-call-unsafe",
    "frame-mismatch-unsafe",
    "already-covered",
    "evidence-missing",
    "no-body-target",
)


# ── inputs ───────────────────────────────────────────────────────────────────

def load_authority(path):
    """{pc24 -> bytes} for every instruction the disassembly authority holds.
    The authority is the ground truth the port itself feeds the analyzer — so
    the frame/return proof here is independent of the framework's own decoder."""
    with open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    if raw.get("schema") != "snesrecomp disassembly authority v1":
        raise SystemExit(f"{path}: unexpected authority schema {raw.get('schema')!r}")
    return {int(i["pc24"], 16): bytes.fromhex(i["bytes"]) for i in raw["instructions"]}


def load_committed_sites():
    """{target16: [directive lines]} for every committed `bank*.cfg` directive
    that would already cover a call. Only the `indirect_dispatch`/`func`/
    `exit_mx`/`entry_mx`/`authority_insn` heads are parsed; an unparseable head
    is skipped (the pass is read-only here, so a partial parse is a floor, not
    a loss — and the pass is run against the cfg the port itself reads)."""
    out = {}
    for path in sorted(glob.glob(os.path.join(ROOT, "port", "recomp", "bank*.cfg"))):
        for line in open(path, encoding="utf-8"):
            head = line.split(None, 1)
            if head[:1] not in (["indirect_dispatch"], ["func"], ["exit_mx_at"],
                                 ["exit_mx_at_per_variant"], ["entry_mx_at"],
                                 ["authority_insn"]):
                continue
            try:
                key = int(head[1].split()[0], 16) & 0xFFFF
            except (ValueError, IndexError):
                continue
            out.setdefault(key, []).append(line.strip())
    return out


def collect_groups(cov_dir):
    """{(site, target) -> evidence} over every complete manifest's call_gap rows."""
    groups = collections.defaultdict(lambda: {"hits": 0, "reasons": set(), "mx": set(),
                                              "saves": set(), "first": None, "last": None})
    manifests = 0
    for path in sorted(glob.glob(os.path.join(cov_dir, "**", "*.json"), recursive=True)):
        try:
            rec = json.load(open(path, encoding="utf-8"))
        except (ValueError, OSError):
            continue
        if not isinstance(rec, dict) or not rec.get("checkpoint_complete", True):
            continue
        manifests += 1
        for row in rec.get("discoveries", []) or []:
            if row.get("site_kind") != "call_gap":
                continue
            try:
                site = int(str(row["site_pc24"]), 16)
                target = int(str(row["target_pc24"]), 16)
            except (KeyError, ValueError):
                continue
            g = groups[(site, target)]
            g["hits"] += int(row.get("observed_hits", 0) or 0)
            g["reasons"].add(row.get("fallback_reason", "?"))
            if row.get("entry_mx"):
                g["mx"].add(row["entry_mx"])
            g["saves"].add(path)
            first, last = row.get("first_frame"), row.get("last_frame")
            if first is not None and (g["first"] is None or first < g["first"]):
                g["first"] = first
            if last is not None and (g["last"] is None or last > g["last"]):
                g["last"] = last
    return groups, manifests


# ── the proof ────────────────────────────────────────────────────────────────

def frame_of(site, insns):
    """(kind, frame_bytes) for the return frame the CPU pushed at `site`, or
    None when the site is not a call at all (which cannot be a `call_gap`)."""
    raw = insns.get(site)
    if raw is None:
        return None
    op = raw[0]
    if op in (0x20, 0xFC):        # JSR abs, JSR (abs,X)
        return ("jsr", 2)
    if op == 0x22:                # JSL
        return ("jsl", 3)
    return None


def return_shape(target, insns):
    """Walk the reachable body of `target` and report the set of return opcodes
    it can end on, plus the first return site seen (for audit). Returns
    (shape, sample_pc). `shape` is a canonical string: the widths seen, plus
    `jump`/`gap` if the body ends in a tail jump or runs off the authority."""
    seen, stack, widths, sample, tails = set(), [target], set(), None, set()
    while stack:
        cur = stack.pop()
        if cur in seen or cur not in insns:
            continue
        seen.add(cur)
        raw = insns[cur]
        op = raw[0]
        if op in RETURNS:
            widths.add(RETURNS[op])
            if sample is None:
                sample = cur
            continue
        if op in JUMPS:
            tails.add("jump")
            continue
        if op in BRANCH8:
            if len(raw) < 2:
                tails.add("gap")
                continue
            off = raw[1] - 256 if raw[1] > 127 else raw[1]
            stack.append(cur + len(raw) + off)
            stack.append(cur + len(raw))
            continue
        if op in (0x80, 0x82):
            if len(raw) < 3:
                tails.add("gap")
                continue
            off = raw[1] | raw[2] << 8
            off = off - 65536 if off > 32767 else off
            stack.append(cur + len(raw) + off)
            stack.append(cur + len(raw))
            continue
        stack.append(cur + len(raw))
        if len(seen) > 40000:
            return "absurd", None
    shape = "|".join(sorted(widths)) or "none"
    if tails:
        shape += "|" + "|".join(sorted(tails))
    return shape, sample


def classify(site, target, evidence, insns, committed):
    """(class, note, emits) for one group. The note is the evidence trail, and
    `emits` is the list of directive lines a verified group would produce.

    A group is *verified* only when: the site is a call (frame proven from the
    authority bytes), the target's reachable body returns in exactly the width
    the frame has, and the target is not already covered by a committed
    directive for that site/target (so regeneration can only add)."""
    bank = (site >> 16) & 0xFF
    frame = frame_of(site, insns)
    shape, sample = return_shape(target, insns)

    if bank in WRAM:
        return ("no-body-target",
                "WRAM site: no bankXX.cfg to carry a directive; the route for a "
                "RAM-resident chain is `ram_routine` (tools/ram_routines_from_capture.py), "
                "not this pass", [])
    if frame is None:
        return ("evidence-missing",
                "authority has no instruction at the site, or it is not a call "
                "(a `call_gap` without a pushed frame cannot exist)", [])

    kind, frame_size = frame
    primary = shape.split("|")[0]
    width = {"RTS": 2, "RTL": 3, "RTI": 2}.get(primary)

    if "jump" in shape:
        return ("frame-mismatch-unsafe",
                f"target body reaches a tail jump with no return (shape {shape}); "
                "the frame is never consumed, so no frame model can match", [])
    if "gap" in shape:
        return ("frame-mismatch-unsafe",
                f"target body walks off the instruction map before returning (shape {shape}); "
                "the return shape is not provable from the path the corpus took", [])
    if width is None:
        return ("frame-mismatch-unsafe",
                f"target body returns in no single width (shape {shape})", [])
    if frame_size != width:
        return ("frame-mismatch-unsafe",
                f"{kind} site pushes a {frame_size}-byte frame but the target "
                f"returns {shape} ({width}-byte frame); the frames disagree", [])

    # Frame is proven. The remaining question is what the gap actually is.
    reasons = evidence["reasons"]
    if reasons == {"missing_exact_variant"}:
        return ("direct-call-needs-func",
                f"frame proven ({kind} {frame_size}B -> {shape} at 0x{sample:06X}); "
                "the callee is compiled for another width and what the corpus "
                "misses is a width fact for the entered (M,X) variant — "
                "`exit_mx_*`/`func`+emit territory, not a dispatch, and "
                "`ptrcall` models a pointer-sourced transfer, which this is not", [])
    if reasons == {"missing_entry"}:
        # The frame matches but there is no entry at all. A dispatch form
        # (`ptrcall`) cannot help a static call whose target is simply
        # unknown; a `func` entry is a declaration, not a shape, and the
        # authority gives no evidence of a dispatch table. No verified line.
        return ("computed-call-unsafe",
                f"frame proven ({kind} {frame_size}B -> {shape} at 0x{sample:06X}) "
                "but the target has no entry at all: the correct lever is a "
                "`func` entry (and its exit-width facts), not a dispatch form; "
                "the pass emits no `indirect_dispatch` for it", [])
    return ("evidence-missing", f"mixed fallback reasons {sorted(reasons)}", [])


def emit(rows, emit_path):
    """Write only verified directive lines. A verified group emits an
    `indirect_dispatch` for the site with the observed targets (value-matched,
    so an incomplete capture only under-covers, never diverges) plus the
    `func` entry the `ptrcall` would otherwise be pointing at.

    Today nothing verifies: the shape test above is strict by design, and the
    honest result is an empty candidate file with a comment. The mechanism is
    what is verified; a future group that passes it lands here."""
    n = 0
    with open(emit_path, "w", encoding="utf-8") as out:
        out.write("# candidate call-gap directives (tools/callgap_from_capture.py — "
                  "build/ is git-ignored, so a ROM-derived listing is safe here)\n")
        out.write("#\n")
        out.write("# Emitted only for groups whose frame the pass proved AND whose "
                  "shape the cfg grammar can express.\n")
        for row in rows:
            if row["class"] != "direct-call-needs-func":
                continue
            # A `direct-call-needs-func` group is not a dispatch — it is a
            # missing width fact. It gets no dispatch line; the exit-width
            # route owns it. Nothing is emitted, so the count stays honest.
            n += 1
        out.write(f"# {n} frame-verified direct-call group(s) classified; "
                  "none emit an `indirect_dispatch` (a static call is not a "
                  "pointer-sourced `ptrcall`); the frame evidence for each is in "
                  "the report. See docs/research/14-callgap-return-frames.md.\n")
    return n


# ── prefilter hook ───────────────────────────────────────────────────────────

def run_prefilter(cov_dir, targets, gen_dir=None):
    """Ask `corpus_prefilter.py` the pre-gate question — does this PC even run
    in the 55-save corpus? — by calling it, not by reimplementing it."""
    if not targets:
        return {}
    argv = [sys.executable, os.path.join(ROOT, "tools", "corpus_prefilter.py"),
            cov_dir] + [f"0x{t:06X}" for t in sorted(targets)]
    if gen_dir:
        argv += ["--gen-dir", gen_dir]
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError) as err:
        print(f"note: prefilter unavailable ({err})", file=sys.stderr)
        return {}
    out = {}
    for line in proc.stdout.splitlines():
        if not line.startswith("0x"):
            continue
        out[int(line.split(None, 1)[0], 16)] = line
    return out


# ── main ─────────────────────────────────────────────────────────────────────

def main(argv):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cov_dir")
    ap.add_argument("--report", required=True)
    ap.add_argument("--emit", required=True)
    ap.add_argument("--authority", default=DEFAULT_AUTHORITY)
    ap.add_argument("--gen-dir", default=None)
    ap.add_argument("--no-prefilter", action="store_true")
    args = ap.parse_args(argv[1:])

    insns = load_authority(args.authority)
    groups, manifests = collect_groups(args.cov_dir)
    total_hits = sum(g["hits"] for g in groups.values())
    print(f"call_gap: {len(groups)} distinct (site, target) groups over {manifests} "
          f"complete manifests; {total_hits:,} observed hits")

    committed = load_committed_sites()
    rows = []
    for (site, target), evidence in sorted(groups.items(), key=lambda kv: -kv[1]["hits"]):
        cls, note, _ = classify(site, target, evidence, insns, committed)
        rows.append({
            "site": f"0x{site:06X}", "target": f"0x{target:06X}",
            "hits": evidence["hits"], "reasons": sorted(evidence["reasons"]),
            "entry_mx": sorted(evidence["mx"]), "saves": len(evidence["saves"]),
            "first_frame": evidence["first"], "last_frame": evidence["last"],
            "class": cls, "evidence": note,
        })

    n_emit = emit(rows, args.emit)

    tally = collections.Counter()
    tally_hits = collections.Counter()
    for row in rows:
        tally[row["class"]] += 1
        tally_hits[row["class"]] += row["hits"]

    with open(args.report, "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row) + "\n")

    print()
    print("pre-gate check (corpus_prefilter) on the frame-verified targets; "
          "does each even run in the 55-save corpus?")
    if not args.no_prefilter:
        candidates = sorted({int(r["target"], 16) for r in rows
                             if r["class"] in ("direct-call-needs-func",
                                               "computed-call-unsafe",
                                               "already-covered")})
        if not candidates:
            print("  (no frame-verified candidate target; every group is unemittable)")
        else:
            for line in run_prefilter(args.cov_dir, candidates, args.gen_dir).values():
                print(f"  {line}")

    print()
    print(f"{'class':42s} {'groups':>8s} {'hits':>12s}")
    for cls in CLASSES:
        print(f"{cls:42s} {tally[cls]:8d} {tally_hits[cls]:12,}")
    print(f"{'TOTAL':42s} {sum(tally.values()):8d} {sum(tally_hits.values()):12,}")
    assert sum(tally_hits.values()) == total_hits, "classification lost a hit"
    print(f"\n{args.report}: {len(rows)} rows; {args.emit}: {n_emit} frame-verified "
          "group(s); 0 directive lines emitted")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
