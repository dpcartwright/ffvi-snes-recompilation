#!/usr/bin/env python3
"""Per-entry-variant exit widths on a LOCAL lane (Phase 3: clear remaining unproven_call reasons).

  exit_variant_pass.py make  <program_manifest.json> <overlay-dir> <ff6.dbg> <ff6-src-root> <out.jsonl>
  exit_variant_pass.py check <prompts.jsonl> <results.jsonl> <overlay-dir> <authority.json>

`make`: collect (callee, entry m, entry x) from manifest reasons
`unproven_call_at_<site>_to_<callee>_m<M>x<X>` for callees in banks $C0-$FF that have no exit_mx_at /
exit_mx_variant in the overlay yet, and ask for the exit widths of that entry variant.
`check`: accept replies that say all exits agree and give 0/1 for both flags; append
`exit_mx_variant <callee> <M> <X> <exit_m> <exit_x>` to the overlay. There is no caller cross-check
for these, so the accepted set MUST pass the frame-identity and co-sim gates before it is kept.
A reply that changes a flag the callee provably cannot change (infer_exit_widths.flags_changed) is
rejected (2026-12-04: $C2:D81E M1X0 -> M1X1 for a routine that never touches X).
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_ca65_authority import parse_dbg  # noqa: E402
import exit_pass                              # noqa: E402

REASON = re.compile(r"unproven_call_at_[0-9A-F]{6}_to_([0-9A-F]{6})_m(\d)x(\d)")
PROMPT = """Routine at ${pc:06X}, ENTERED with m={m}, x={x} (m=1: 8-bit A, x=1: 8-bit index).

```asm
{text}
```

Given exactly those entry widths, what widths are in force at EVERY rts/rtl exit of this routine?
Reply: {{"exits_agree": true|false, "m": 0|1|null, "x": 0|1|null, "evidence": "<=25 words"}}"""


def declared(overlay):
    have = set()
    for cfg in Path(overlay).glob("bank*.cfg"):
        for line in cfg.read_text().splitlines():
            t = line.split()
            if t and t[0] in ("exit_mx_at", "exit_mx_variant", "exit_mx_set") and len(t) > 1:
                have.add(int(t[1], 16))
    return have


def make(manifest, overlay, dbg, src_root, out):
    m = json.load(open(manifest))
    want = set()
    for node in m["nodes"].values():
        for r in node["reasons"]:
            mm = REASON.match(r)
            if mm:
                callee = int(mm.group(1), 16)
                if callee >= 0xC00000:
                    want.add((callee, int(mm.group(2)), int(mm.group(3))))
    have = declared(overlay)
    want = sorted(w for w in want if w[0] not in have)
    files, segs, spans, lines = parse_dbg(dbg)
    pcs = {w[0] for w in want}
    where = {}
    for fid, n, ltype, sids in lines:
        if ltype == 2:
            continue
        for sid in sids:
            seg, start, size, _ = spans[sid]
            pc = segs.get(seg, 0) + start
            if pc in pcs and pc not in where:
                where[pc] = (files[fid], n)
    cache, count = {}, 0
    with open(out, "w") as o:
        for pc, em, ex in want:
            if pc not in where:
                continue
            rel, n = where[pc]
            if rel not in cache:
                p = Path(src_root) / rel
                cache[rel] = p.read_text(errors="replace").splitlines() if p.is_file() else []
            src = cache[rel]
            start = max(0, n - 2)
            body = []
            for i in range(start, min(len(src), start + 160)):
                body.append(src[i])
                if i > start + 1 and re.match(r"^\s*\.(endproc|proc)\b", src[i]):
                    break
            o.write(json.dumps({"id": f"{pc:06X}:{em}{ex}", "prompt": PROMPT.format(
                pc=pc, m=em, x=ex, text="\n".join(body))}) + "\n")
            count += 1
    print(f"{count} (callee, entry variant) prompts -> {out}")


def check(prompts, results, overlay, auth_path):
    import infer_exit_widths as iew
    a = json.load(open(auth_path))
    insns = {int(i["pc24"], 16): bytes.fromhex(i["bytes"]) for i in a["instructions"]}
    memo = {}
    acc, rej = defaultdict(list), defaultdict(int)
    for line in open(results):
        r = json.loads(line)
        rid = r.get("id") or ""
        if ":" not in rid:
            continue
        raw = re.sub(r"^```(?:json)?|```$", "", (r.get("content") or "").strip(), flags=re.M).strip()
        try:
            j = json.loads(raw)
        except json.JSONDecodeError:
            rej["bad json"] += 1
            continue
        xm, xx = j.get("m"), j.get("x")
        if not j.get("exits_agree") or xm not in (0, 1) or xx not in (0, 1):
            rej["no single answer"] += 1
            continue
        pc_s, mx = rid.split(":")
        pc = int(pc_s, 16)
        cm, cx = iew.flags_changed(insns, pc, memo)
        if (not cm and xm != int(mx[0])) or (not cx and xx != int(mx[1])):
            rej["changes a flag the callee cannot change"] += 1
            continue
        acc[pc >> 16].append(f"exit_mx_variant {pc:06x} {mx[0]} {mx[1]} {xm} {xx}")
    n = 0
    for bank, ls in acc.items():
        cfg = Path(overlay) / f"bank{bank:02x}.cfg"
        new = not cfg.exists() or cfg.stat().st_size == 0
        with open(cfg, "a") as f:
            if new:
                f.write(f"bank = {bank:x}\n")
            f.write("\n# --- per-variant exit widths: local-lane survey, gate-verified only "
                    "(tools/fleet/exit_variant_pass.py) ---\n" + "\n".join(ls) + "\n")
        n += len(ls)
    print(f"accepted {n}; rejected {dict(rej)}")


if __name__ == "__main__":
    if len(sys.argv) == 7 and sys.argv[1] == "make":
        make(*sys.argv[2:])
    elif len(sys.argv) == 6 and sys.argv[1] == "check":
        check(*sys.argv[2:])
    else:
        sys.exit(__doc__)
