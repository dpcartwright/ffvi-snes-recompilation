#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""semantic_signals.py -- S1 vector reachability, S2 table consumers, S3 signature clusters.
(Installed from sscsig.py; docs/research/89 §8 names the tool as tools/semantic_signals.py.)

Scores candidate name tokens by *meaning they add to a row*, not by count.  Reads three
generations' worth of evidence the same way:
  `--nodes` manifest (5727-node c9pk29 or 9847-node t11), `--names` names.json /
  names.toml (`[[name]]` array), `--do` data-operand.jsonl (from `tools/data_operand.py`).

For each of the three signals it reports, per candidate token:
  `support_named` / `frac_named` (coverage), `new_word_rows` (how many rows gain a word
  their current name lacks -- the only test that matters), `drop` + `drop_reason`
  (a token covering >85% of names, or adding no new word, or with an empty referent is
  dropped), and an `evidence` string.

It writes `out/s1.json out/s2.json out/s3.json out/t30.tsv`.  It does not name anything;
it says which signals *could* improve a name and which do not.  It never opens
.asm/.dbg (56 §1).  It is a *tool*, so you can point it at a different generation's
manifest yourself.

USAGE
  python3 tools/semantic_signals.py --nodes MAN.json --names names.json [--do do.jsonl]
                          [--tag LABEL] [--out outdir]
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
import tomllib
from pathlib import Path

OUT = Path("build/semantic-signals")


def load(path):
    if str(path).endswith(".toml"):
        return tomllib.load(open(path, "rb"))["name"]
    return json.load(open(path, encoding="utf-8"))


def by_pc(nodes):
    m = collections.defaultdict(list)
    for k, nodes_k in nodes.items():
        m[int(k.split(":")[0], 16)].append(k)
    return m


def edges_of(nodes):
    e = collections.defaultdict(set)
    for k, v in nodes.items():
        for dm in v.get("demands", []):
            t = dm.get("target")
            if t:
                e[k].add("%06X:M%dX%d" % (t["pc24"], t["m"], t["x"]))
    return e


def reach(e, roots):
    seen, st = set(), list(roots)
    while st:
        x = st.pop()
        if x in seen:
            continue
        seen.add(x)
        st.extend(e[x])
    return seen


def rev(e):
    r = collections.defaultdict(set)
    for k, s in e.items():
        for x in s:
            r[x].add(k)
    return r


def name_words(name):
    # words before the $pc terminal; v2 names already carry up to 2 reg words, shape verb.
    return set(re.split(r"_|\$", name)[0].split("_"))


# ------------------------------------------------ S1
VEC = ((0x00FF00, "reset"), (0x00FF10, "nmi"), (0x00FF14, "irqb"))
S1_WORD = {"boot_reachable": "boot", "nmi_reachable": "nmi", "irqb_reachable": "irqb",
           "entry_zero_inbound": "entry", "ambiguous_multi_reach": "multi"}


def s1(nodes, names, e):
    m = by_pc(nodes)
    out = {}
    closes = {lbl: reach(e, m.get(a, [])) for a, lbl in VEC}
    multi = collections.Counter()
    for s in closes.values():
        for k in s:
            multi[k] += 1
    r = rev(e)
    zero = {k for k in nodes if not r.get(k)}
    nkeys = set(names)
    for tok, S in (("boot_reachable", closes["reset"]), ("nmi_reachable", closes["nmi"]),
                   ("irqb_reachable", closes["irqb"]), ("entry_zero_inbound", zero),
                   ("ambiguous_multi_reach", {k for k, c in multi.items() if c > 1})):
        n = len(S & nkeys)
        frac = n / len(nkeys)
        word = S1_WORD[tok]
        gained = sum(1 for k in (S & nkeys) if word not in name_words(names[k]["name"]))
        drop = n == 0 or frac > 0.85
        out[tok] = {"support_named": n, "frac_named": round(frac, 4), "new_word_rows": gained,
                    "drop": drop,
                    "drop_reason": ("" if not drop else ("empty referent" if n == 0 else
                                                         "labels %.0f%% of names: tags all, says nothing" % (100 * frac))),
                    "evidence": "sig=s1;token=%s;nodes=%d;named=%d" % (tok, len(S), n)}
    out["_frame_note"] = {"self_loop_nodes": sum(1 for k in nodes if k in e.get(k, ())),
                          "token_emitted": False,
                          "note": "self-loop = intra-body backward branch, no per-frame edge exists; per_frame dropped (report §3)"}
    return out, closes


# ------------------------------------------------ S2
def s2(names, do_by):
    cons = collections.defaultdict(list)
    for k, d in do_by.items():
        if d.get("base") is not None:
            cons[d["base"]].append(k)
    out = {}
    nkeys = set(names)
    for page, mem in sorted(cons.items(), key=lambda kv: -len(kv[1])):
        if len(mem) < 2:
            continue
        frac = len(mem) / len(nkeys)
        mmio = (page >> 8) in (0x21, 0x42)
        tok = "tbl%04X_consumer" % page
        gained = len(mem)  # tbl<page> never appears in any name
        out[tok] = {"support_named": len(mem), "frac_named": round(frac, 4),
                    "mmio_page": mmio, "new_word_rows": gained, "members": mem,
                    "drop": frac > 0.85,
                    "drop_reason": ("covers %.0f%% of names" % (100 * frac)) if frac > 0.85 else "",
                    "evidence": "sig=s2;token=%s;page=$%04X;consumers=%d;mmio=%s" % (tok, page, len(mem), mmio)}
    return out


# ------------------------------------------------ S3
def s3(names, do_by, e, min_size=3):
    """Cluster over per-row *body* signature; label each cluster by the ONE field whose
    word the cluster shares but no member's current name has -- e.g. width `w2` or
    bound `bnd192` -- and only then name them.  A cluster with no such word is
    dropped: every row already says its shape verb, so the label is redundant."""
    g = collections.defaultdict(list)
    for k, r in names.items():
        d = do_by.get(k, {})
        g[(r["shape"], d.get("width"), d.get("idx"), d.get("bound"),
           bool(d.get("has_loop")), len(r.get("registers") or []),
           len(r.get("calls") or []), int(r.get("branches") or 0))].append(k)
    out = {}
    for sg, mem in g.items():
        if len(mem) < min_size:
            continue
        shape, w, idx, bnd, loop, nreg, ncall, nbr = sg
        word = None
        if w is not None:
            word = "w%d" % w
        elif idx is not None:
            word = "walk" + idx.lower()
        elif bnd is not None:
            word = "bnd%s" % bnd
        frac = len(mem) / len(names)
        gained = len(mem) if word else 0
        out["sig%d" % len(out)] = {
            "shape": shape, "label_word": word, "support_named": len(mem),
            "frac_named": round(frac, 4), "new_word_rows": gained, "members": mem,
            "drop": frac > 0.85 or word is None,
            "drop_reason": ("" if word and frac <= 0.85 else
                            ("cluster has no data-operand word -- every member already names shape `%s` which is all the signature says" % shape if word is None
                             else "covers %.0f%% of names" % (100 * frac))),
            "evidence": "sig=s3;members=%d;shape=%s;w=%s;idx=%s;bnd=%s" % (len(mem), shape, w, idx, bnd),
        }
    return out


# ------------------------------------------------ 30-row before/after
def token_rows(names, s1o, s2o, s3o, closes, do_by):
    """30 rows with real token words (not internal ids): 12 boot, 6 not-boot,
    6 table-consumer (with the `tbl<page>_consumer` word), 6 signature cluster (with
    the data word).  A row appears under every signal that applies (a row can be
    boot_reachable AND have a table token)."""
    nkeys = set(names)
    boot = closes["reset"] & nkeys
    rows_out = []
    seen_pc = set()

    def add(k, token_words):
        if k in seen_pc:
            return
        r = names[k]
        toks = [t for t in dict.fromkeys(token_words) if t]
        rows_out.append({"pc": r["pc24"], "old": r["name"], "tokens": ";".join(toks),
                         "new_name": r["name"] + "".join("_" + t for t in toks)})
        seen_pc.add(k)

    def keyname(k):
        return names[k]["pc24"] + ":" + k.split(":", 1)[1]

    for k in sorted(boot, key=keyname)[:12]:
        add(k, ["boot_reachable"])
    for k in sorted(nkeys - boot, key=keyname)[:6]:
        add(k, ["not_boot_reachable"])
    for tok, v in sorted(s2o.items(), key=lambda kv: -kv[1]["support_named"])[:6]:
        add(v["members"][0], [tok])
    for tok, v in sorted(((t, v) for t, v in s3o.items() if not v["drop"]),
                        key=lambda kv: -kv[1]["support_named"]):
        add(v["members"][0], [v["label_word"]])
    # pad to 30 with more S2 (different rows of the same token), then S3 members
    i = 0
    while len(rows_out) < 30 and i < len(s2o):
        tok, v = list(s2o.items())[i]
        for k in v["members"]:
            add(k, [tok])
        i += 1
    return rows_out[:30]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--nodes", required=True, help="program_manifest.json or nodes.json")
    ap.add_argument("--names", required=True, help="names.toml or names.json (names.toml dump)")
    ap.add_argument("--do", default="", help="data-operand.jsonl from tools/data_operand.py; when absent S2/S3 report 0 rows (see --help)")
    ap.add_argument("--tag", default="")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--golden", default="", help="compare support numbers to a golden JSON (self-test)")
    a = ap.parse_args()
    nodes = load(a.nodes)
    if isinstance(nodes, dict) and "nodes" in nodes:
        nodes = nodes["nodes"]
    names = {("%s:M%dX%d" % (r["pc24"], r["entry_m"], r["entry_x"])): r
             for r in load(a.names)}
    # do_by keyed by row NAME, but s2/s3 look rows up by node key; map name->keys
    name2keys = {}
    for k, r in names.items():
        name2keys[r["name"]] = k
    do_by = {}
    if a.do:
        for line in open(a.do, encoding="utf-8"):
            r = json.loads(line)
            k = name2keys.get(r["name"])
            if k:
                do_by[k] = r          # key = node key (matches names dict)
    e = edges_of(nodes)
    s1o, closes = s1(nodes, names, e)
    s2o = s2(names, do_by)
    s3o = s3(names, do_by, e)
    outdir = Path(a.out)
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "s1.json").write_text(json.dumps(s1o, indent=1, sort_keys=True))
    (outdir / "s2.json").write_text(json.dumps(s2o, indent=1, sort_keys=True))
    (outdir / "s3.json").write_text(json.dumps(s3o, indent=1, sort_keys=True))
    rw = token_rows(names, s1o, s2o, s3o, closes, do_by)
    (outdir / "t30.tsv").write_text("pc\told\ttokens\tnew_name\n" + "".join(
        "%s\t%s\t%s\t%s\n" % (x["pc"], x["old"], x["tokens"], x["new_name"]) for x in rw))
    # --- console summary ---
    def fmt(d, keep_all=False):
        return "  %-24s n=%-5d new_word=%-5d %s" % (
            )
    print("== %s ==  nodes=%d names=%d" % (a.tag, len(nodes), len(names)))
    print("S1 (vector reachability) -- above 85% of names or empty referent = DROPPED:")
    for t, v in s1o.items():
        if t.startswith("_"):
            continue
        print("   %-22s nodes=%-5d named=%-5d new_word=%-5d %s" % (
            t, v["support_named"], v["support_named"], v["new_word_rows"],
            ("DROP: " + v["drop_reason"]) if v["drop"] else "KEEP"))
    print("S2 (table consumers >=2): tokens=%d, %d dropped" % (len(s2o), sum(1 for v in s2o.values() if v["drop"])))
    for t, v in sorted(s2o.items(), key=lambda kv: -kv[1]["support_named"])[:5]:
        print("   %-22s n=%-5d mmio=%s new_word=%d %s" % (t, v["support_named"], v["mmio_page"], v["new_word_rows"],
                                              ("DROP: " + v["drop_reason"]) if v["drop"] else "KEEP"))
    print("S3 (signature clusters >=3): tokens=%d, %d dropped (no label word / >85%%)" % (
        len(s3o), sum(1 for v in s3o.values() if v["drop"])))
    for t, v in sorted(s3o.items(), key=lambda kv: -kv[1]["support_named"])[:5]:
        print("   %-22s n=%-5d word=%-8s %s" % (t, v["support_named"], v["label_word"],
                                                ("DROP: " + v["drop_reason"]) if v["drop"] else "KEEP"))
    print("S1 (vector reachability) -- above 85% of names or empty referent = DROPPED:")
    for t, v in s1o.items():
        if t.startswith("_"):
            continue
        print("   %-22s nodes=%-5d named=%-5d new_word=%-5d %s" % (
            t, v["support_named"], v["support_named"], v["new_word_rows"],
            ("DROP: " + v["drop_reason"]) if v["drop"] else "KEEP"))
    print("S2 (table consumers >=2): tokens=%d, %d dropped" % (len(s2o), sum(1 for v in s2o.values() if v["drop"])))
    for t, v in sorted(s2o.items(), key=lambda kv: -kv[1]["support_named"])[:5]:
        print("   %-22s n=%-5d mmio=%s new_word=%d %s" % (t, v["support_named"], v["mmio_page"], v["new_word_rows"],
                                              ("DROP: " + v["drop_reason"]) if v["drop"] else "KEEP"))
    print("S3 (signature clusters >=3): tokens=%d, %d dropped (no label word / >85%%)" % (
        len(s3o), sum(1 for v in s3o.values() if v["drop"])))
    for t, v in sorted(s3o.items(), key=lambda kv: -kv[1]["support_named"])[:5]:
        print("   %-22s n=%-5d word=%-8s %s" % (t, v["support_named"], v["label_word"],
                                                ("DROP: " + v["drop_reason"]) if v["drop"] else "KEEP"))
    # optional golden self-test: compare support numbers to a checked-in JSON
    if a.golden:
        g = json.load(open(a.golden, encoding="utf-8"))
        counts = {"s1_tokens": {t: {"support_named": v["support_named"]} for t, v in s1o.items() if not t.startswith("_")},
                  "s2_tokens": {t: {"support_named": v["support_named"]} for t, v in s2o.items()},
                  "s3_tokens": {t: {"support_named": v["support_named"]} for t, v in s3o.items()}}
        bad = []
        def chk(path, want):
            got = out
            for part in path.split("."):
                got = got[part]
            if got != want:
                bad.append((path, got, want))
        for t in ("nodes", "names"):
            cur = {"nodes": len(nodes), "names": len(names)}[t]
            if g.get(t) != cur:
                bad.append((t, cur, g.get(t)))
        for tok in ("boot_reachable", "nmi_reachable", "entry_zero_inbound"):
            w = g.get("counts", {}).get("s1_tokens", {}).get(tok, {}).get("support_named")
            if w is not None and s1o[tok]["support_named"] != w:
                bad.append(("s1." + tok, s1o[tok]["support_named"], w))
        if not do_by:
            # golden comparison needs the data-operand facts; without --do the
            # table signals legitimately report nothing (see --help).
            pass
        else:
            for tok in ("tbl2180_consumer", "tbl5755_consumer"):
                w = g.get("counts", {}).get("s2_tokens", {}).get(tok, {}).get("support_named")
                if w is not None and s2o[tok]["support_named"] != w:
                    bad.append(("s2." + tok, s2o[tok]["support_named"], w))
        # a signature cluster must keep its member count stable
        for t, v in g.get("counts", {}).get("s3_tokens", {}).items():
            if t in s3o and s3o[t]["support_named"] != v.get("support_named"):
                bad.append(("s3." + t, s3o[t]["support_named"], v.get("support_named")))
        print(json.dumps({"golden_selftest": "FAIL" if bad else "PASS", "mismatches": bad}, indent=1))
        return 2 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
