#!/usr/bin/env bash
# Read the runout tools/c3var-assert.sh `# 3b` describes, and apply the
# sanity gate the parent set: the generation is only interpretable if the
# private tree's root and node counts are near the committed control's.
#
# Read-only; reads only the two manifests. Never touches the shared overlay.
#
# Usage: tools/c3var-manifest-gate.sh [trial-manifest] [control-manifest]
#   defaults: build/c3var/src/gen/program_manifest.json, port/src/gen/program_manifest.json
set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TRIAL="${1:-$ROOT/build/c3var/src/gen/program_manifest.json}"
CONTROL="${2:-$ROOT/port/src/gen/program_manifest.json}"
# Roots/AOT/nodes must be within this fraction of the control's before we read
# anything. 1% is deliberately generous: the emit trap is the thing that kills
# a run (36 roots vs 6,873), and a small node-count difference is exactly what
# the experiment is for — so the gate is a *smell* test, not a verdict.
TOL="${TOL:-0.01}"

[ -f "$TRIAL" ]   || { echo "no trial manifest: $TRIAL"; exit 2; }
[ -f "$CONTROL" ] || { echo "no control manifest: $CONTROL"; exit 2; }

export TRIAL CONTROL TOL
python3 - <<'PYEOF'
import json, os, collections

def load(p):
    return json.load(open(p, encoding="utf-8"))

trial, control = load(os.environ["TRIAL"]), load(os.environ["CONTROL"])
tol = float(os.environ["TOL"])

def counts(m):
    nodes = m.get("nodes") or {}
    roots = m.get("roots") or []
    disp = collections.Counter(n.get("disposition") for n in nodes.values())
    return {"roots": len(roots), "nodes": len(nodes),
            "aot": disp.get("aot_eligible", 0), "lle": disp.get("lle_only", 0)}

t, c = counts(trial), counts(control)
print(f"control : roots {c['roots']:,}  nodes {c['nodes']:,}  aot {c['aot']:,}  lle {c['lle']:,}")
print(f"trial   : roots {t['roots']:,}  nodes {t['nodes']:,}  aot {t['aot']:,}  lle {t['lle']:,}")

def near(a, b):
    return abs(a - b) <= tol * max(b, 1)
gate = near(t["roots"], c["roots"]) and near(t["nodes"], c["nodes"])
print(f"gate    : roots/nodes within {tol:.0%} of control? {'YES' if gate else 'NO'}")

# --- the readout: per-pc variant presence, before and after -----------------
targets = (0xC30012, 0xC30000)

def by_pc(m):
    out = collections.defaultdict(dict)
    for k, n in (m.get("nodes") or {}).items():
        pc = k.split(":")[0]
        try:
            p = int(pc, 16)
        except ValueError:
            continue
        if p in targets:
            out[p][k.split(":", 1)[1]] = (n.get("disposition"),
                                          n.get("insns") or n.get("instruction_count"))
    return out

tb, cb = by_pc(trial), by_pc(control)
print("\n=== `# 3b` readout (c30000 control first: if it moves, nothing else is readable) ===")
for p in (0xC30000, 0xC30012):
    print(f"  {hex(p)}")
    for w in sorted(set(tb.get(p, {})) | set(cb.get(p, {}))):
        a, b = cb.get(p, {}).get(w), tb.get(p, {}).get(w)
        if a is None:
            verdict = "NEW"
        elif b is None:
            verdict = "REMOVED  <-- the broadcast was manufacturing this variant"
        elif a == b:
            verdict = "same"
        else:
            verdict = f"CHANGED {a} -> {b}"
        print(f"    {w:6s} control={a}  trial={b}  {verdict}")

# the only two things the experiment can report
def deltas(m1, m2):
    d = {}
    for k in set(m1) | set(m2):
        if m1.get(k) != m2.get(k):
            d[k] = (m1.get(k), m2.get(k))
    return d

moved = deltas(control.get("nodes", {}), trial.get("nodes", {}))
print(f"\n=== nodes whose fields differ: {len(moved):,} ===")
for k in sorted(moved)[:40]:
    a, b = moved[k]
    print(f"  {k}")
    if a is None or b is None:
        print(f"    present in {'trial' if a is None else 'control'} only")
        continue
    for f in ("disposition", "reasons"):
        if a.get(f) != b.get(f):
            print(f"    {f}: {a.get(f)} -> {b.get(f)}")

# the control's own zero-movement requirement, isolated
ctrl = {k: v for k, v in moved.items() if k.startswith(("C30000", "430000"))}
print(f"\n=== c30000 control moved {len(ctrl)} node(s); must be 0 ===")
for k in sorted(ctrl):
    print(f"  {k}")

print("\nVERDICT:", "interpretable" if gate and not ctrl else "NOT USABLE")
raise SystemExit(0 if gate and not ctrl else 1)
PYEOF
