#!/usr/bin/env python3
"""One-shot read-only diagnostic for docs/research/22.

Replays `exit_pass.check`'s rejection decision over the fleet survey results,
then classifies each rejected callee's triggering flag with the *deterministic*
prover from `tools/prove_exit_widths.py` (the only producer that needs no caller
observation). No writes anywhere except the sidecar pickle below.

Usage:  python3 -I tools/exitguard_diag.py [out.pickle]

Writes:
  - stdout: the split table (the numbers cited in docs/research/22)
  - out.pickle (default build/exitc3/u193.pkl): the 193 rejections with
    (pc, bank, trig, cls) per record — consumed by the report's cost join.
"""
import importlib.util
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build/exitc3/u193.pkl"


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def flag_class(prover, pc, flag):
    """How the callee treats one flag, over all four entry (m,x) pairs:
    'total' (changes at every entry) / 'never' (changes at none) /
    'conditional' (mixed) / 'unprovable' (some entry the prover refuses)."""
    vals = []
    for (m, x) in ((0, 0), (0, 1), (1, 0), (1, 1)):
        r = prover.exit_widths(pc, m, x)
        vals.append(None if r is None or r[flag] is None else r[flag] != m)
    if any(v is None for v in vals):
        return "unprovable"
    if all(vals):
        return "total"
    if not any(vals):
        return "never"
    return "conditional"


def main():
    ep = load("ep", "tools/fleet/exit_pass.py")
    ew = load("ew", "tools/prove_exit_widths.py")
    auth = json.load(open(ROOT / "authority/ff3_us_v1.1.authority.json"))
    insns = {int(i["pc24"], 16): bytes.fromhex(i["bytes"]) for i in auth["instructions"]}
    prover = ew.Prover(insns, dispatches=auth.get("dispatches", ()))
    meta = {json.loads(l)["id"]: json.loads(l)["meta"]
            for l in open(ROOT / "build/fleet/exit.prompts.jsonl")}

    rows = []
    for line in open(ROOT / "build/fleet/exit.all.results.jsonl"):
        r = json.loads(line)
        mt = meta.get(r.get("id"))
        if mt is None:
            continue
        raw = re.sub(r"^```(?:json)?|```$", "", (r.get("content") or "").strip(),
                     flags=re.M).strip()
        try:
            j = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if not j.get("exits_agree") or j.get("m") not in (0, 1) or j.get("x") not in (0, 1):
            continue
        m, x = j["m"], j["x"]
        checked = 0
        ok = True
        for flag, val in (("m_obs", m), ("x_obs", x)):
            if mt[flag]:
                checked += 1
                ok &= (len(mt[flag]) == 1 and mt[flag][0] == val)
        if not ok or checked == 0:
            continue
        pc = int(r["id"], 16)
        cm, cx = ep.iew.flags_changed(insns, pc, {})
        if not ((cm and not mt["m_obs"]) or (cx and not mt["x_obs"])):
            continue
        trig = []
        if cm and not mt["m_obs"]:
            trig.append(("m", flag_class(prover, pc, 0)))
        if cx and not mt["x_obs"]:
            trig.append(("x", flag_class(prover, pc, 1)))
        cls = sorted({c for _, c in trig})
        rows.append((pc, pc >> 16, tuple(trig), tuple(cls)))

    split = Counter(r[3][0] if len(r[3]) == 1 else "mixed" for r in rows)
    print(f"193 rejections: {len(rows)}")
    for k in ("total", "never", "conditional", "unprovable", "mixed"):
        if split.get(k):
            print(f"  {k:12s} {split[k]}")
    banks = Counter(f"C{r[1]:02X}" for r in rows)
    print("by bank:", dict(banks))
    # cost join (the only place build/cov-disp is read)
    cost = defaultdict(lambda: [0, 0])
    for f in sorted((ROOT / "build/cov-disp/finalfantasyiii").glob("*.json")):
        d = json.load(open(f))
        for c in d.get("costs", []):
            if c.get("record_kind") != "instruction":
                continue
            tpc = int(c["target_pc24"], 16)
            for pc, _, _, cls in rows:
                if tpc == pc:
                    k = cls[0] if len(cls) == 1 else "mixed"
                    cost[k][0] += c.get("interpreted_instructions", 0) or 0
                    cost[k][1] += c.get("guest_cycles", 0) or 0
    print("cost (interpreted instr / guest cyc):")
    for k in ("total", "never", "conditional", "unprovable", "mixed"):
        if cost.get(k):
            print(f"  {k:12s} {cost[k][0]} / {cost[k][1]}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    import pickle
    pickle.dump(rows, open(OUT, "wb"))
    print(f"rows written: {OUT}")


if __name__ == "__main__":
    main()
