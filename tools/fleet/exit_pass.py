#!/usr/bin/env python3
"""Exit-width survey on a LOCAL lane for callees the caller evidence cannot fully prove.

  exit_pass.py make  <authority.json> <ff6.dbg> <ff6-src-root> <symbols.toml> <out.jsonl>
  exit_pass.py check <prompts.jsonl> <results.jsonl> <overlay-dir> <authority.json>

`make`: for each JSR/JSL target whose exit widths tools/infer_exit_widths.py could not settle,
send the routine's ca65 source (from its label to .endproc / next .proc, max 160 lines) and ask
for the M/X widths at every RTS/RTL.
`check`: accept a reply only if it says all exits agree, gives 0/1 for both flags, AND agrees
with every flag the caller continuations DID observe (at least one such flag is required: an
unverifiable answer is rejected), and a flag no caller observed is accepted only if the callee cannot
change it (then it passes through from entry). Accepted facts are appended to the overlay with the same callee-side
rule as infer_exit_widths.py: a flag the callee can change takes the surveyed width, an untouched
flag passes through from entry (both changeable: exit_mx_at; otherwise exit_mx_variant per entry). The surveyed source states the widths
the assembler assumed at entry, so a width-transparent routine "exits 16-bit" only when entered so.
Runtime truth is still the co-sim / frame gates.
"""
import json
import re
import sys
import tomllib
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import infer_exit_widths as iew            # noqa: E402
from export_ca65_authority import parse_dbg  # noqa: E402

SYSTEM = ("You are a 65816 (SNES) assembly expert reading a ca65 disassembly of Final Fantasy VI. "
          "Width flags: m=1 means 8-bit accumulator, m=0 16-bit; x=1 8-bit index, x=0 16-bit. "
          ".a8/.a16/.i8/.i16 directives and the macros shorta/longa/shorti/longi/shortai/longai "
          "(sep/rep #$20 / #$10 / #$30) change them. PLP restores pushed flags. Answer ONLY JSON.")

PROMPT = """Routine {label} at ${pc:06X} (entry widths: m={em}, x={ex}; "?" = unknown).

```asm
{text}
```

Determine the register widths in force at EVERY rts/rtl that exits this routine (ignore
jumps to other routines). Reply: {{"exits_agree": true|false, "m": 0|1|null, "x": 0|1|null,
"evidence": "<=25 words"}}"""


def observations(authority):
    insns = {int(i["pc24"], 16): bytes.fromhex(i["bytes"]) for i in authority["instructions"]}
    order = sorted(insns)
    idx = {pc: n for n, pc in enumerate(order)}
    obs = defaultdict(lambda: {"m": set(), "x": set()})
    for pc, b in insns.items():
        if b[0] == 0x20 and len(b) == 3:
            t = (pc & 0xFF0000) | b[1] | b[2] << 8
        elif b[0] == 0x22 and len(b) == 4:
            t = b[1] | b[2] << 8 | b[3] << 16
            if t < 0xC00000 and 0x40 <= (t >> 16) < 0x7E:
                t |= 0x800000
        else:
            continue
        if t not in insns:
            continue
        m, x = iew.walk(insns, order, idx, pc + len(b))
        if m is not None: obs[t]["m"].add(m)
        if x is not None: obs[t]["x"].add(x)
    return obs


def make(auth, dbg, src_root, symbols, out):
    authority = json.load(open(auth))
    obs = observations(authority)
    todo = {t: o for t, o in obs.items()
            if not (len(o["m"]) == 1 and len(o["x"]) == 1)}
    syms = {}
    for f in tomllib.loads(Path(symbols).read_text()).get("func", []):
        syms[(int(str(f["bank"]), 0) << 16) | int(f["addr"], 16)] = f
    files, segs, spans, lines = parse_dbg(dbg)
    where = {}
    for fid, n, ltype, sids in lines:
        if ltype == 2:
            continue
        for sid in sids:
            seg, start, size, _ = spans[sid]
            pc = segs.get(seg, 0) + start
            if pc in todo and pc not in where:
                where[pc] = (files[fid], n)
    cache, count = {}, 0
    with open(out, "w") as o:
        for pc, (rel, n) in sorted(where.items()):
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
            f = syms.get(pc, {})
            em, ex = f.get("entry_m", "?"), f.get("entry_x", "?")
            o.write(json.dumps({"id": f"{pc:06X}", "prompt": PROMPT.format(
                label=f.get("name", f"sub_{pc:06X}"), pc=pc, em=em, ex=ex, text="\n".join(body)),
                "meta": {"m_obs": sorted(todo[pc]["m"]), "x_obs": sorted(todo[pc]["x"])}}) + "\n")
            count += 1
    print(f"{count} exit-width prompts -> {out}")


def check(prompts, results, overlay, auth_path):
    a = json.load(open(auth_path))
    insns = {int(i["pc24"], 16): bytes.fromhex(i["bytes"]) for i in a["instructions"]}
    memo = {}
    meta = {json.loads(l)["id"]: json.loads(l)["meta"] for l in open(prompts)}
    acc, rej = defaultdict(list), defaultdict(int)
    for line in open(results):
        r = json.loads(line)
        mt = meta.get(r.get("id"))
        if mt is None:
            continue
        raw = re.sub(r"^```(?:json)?|```$", "", (r.get("content") or "").strip(), flags=re.M).strip()
        try:
            j = json.loads(raw)
        except json.JSONDecodeError:
            rej["bad json"] += 1
            continue
        m, x = j.get("m"), j.get("x")
        if not j.get("exits_agree") or m not in (0, 1) or x not in (0, 1):
            rej["no single answer"] += 1
            continue
        checked = 0
        ok = True
        for flag, val in (("m_obs", m), ("x_obs", x)):
            if mt[flag]:
                checked += 1
                ok &= (len(mt[flag]) == 1 and mt[flag][0] == val)
        if not ok:
            rej["contradicts callers"] += 1
            continue
        if checked == 0:
            rej["unverifiable"] += 1
            continue
        pc = int(r["id"], 16)
        cm, cx = iew.flags_changed(insns, pc, memo)
        # A flag no caller observed is only the lane's word: keep it only if the callee provably leaves
        # it alone (then it is the entry width, passed through). (2026-12-04: exit_mx_at c136df 1 1 had
        # x=1 from the lane alone; the routine never touches X, and the false X=8 exit made BattleNMI
        # fork into an impossible continuation and go LLE-only.)
        if (cm and not mt["m_obs"]) or (cx and not mt["x_obs"]):
            rej["unverified flag the callee may change"] += 1
            continue
        if cm and cx:
            acc[pc >> 16].append(f"exit_mx_at {pc:06x} {m} {x}")
        else:
            acc[pc >> 16].extend(f"exit_mx_variant {pc:06x} {em} {ex} {m if cm else em} {x if cx else ex}"
                                 for em in (0, 1) for ex in (0, 1))
    n = 0
    for bank, lines_ in acc.items():
        cfg = Path(overlay) / f"bank{bank:02x}.cfg"
        new = not cfg.exists() or cfg.stat().st_size == 0
        with open(cfg, "a") as f:
            if new:
                f.write(f"bank = {bank:x}\n")
            f.write("\n# --- exit widths: local-lane survey, cross-checked against caller "
                    "continuations (tools/fleet/exit_pass.py) ---\n" + "\n".join(lines_) + "\n")
        n += len(lines_)
    print(f"accepted (cfg lines) {n}; rejected {dict(rej)}")


if __name__ == "__main__":
    if len(sys.argv) == 7 and sys.argv[1] == "make":
        make(*sys.argv[2:])
    elif len(sys.argv) == 6 and sys.argv[1] == "check":
        check(*sys.argv[2:])
    else:
        sys.exit(__doc__)
