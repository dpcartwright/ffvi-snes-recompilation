#!/usr/bin/env python3
"""Routine survey of the FF6 disassembly on a local fleet lane (doc 02, loop 1).

  routine_pass.py make   <ff6-src-dir> <out.jsonl>      # chunk code modules into prompts
  routine_pass.py check  <prompts.jsonl> <results.jsonl> <accepted.jsonl> <rejected.jsonl>

`make` splits each code module at the disassembly's `; ----` separators into chunks of
<= MAX_LINES lines and writes one fleet prompt per chunk. `check` parses each worker reply,
then keeps only claims that can be checked against the chunk text: every routine label,
called label, RAM address and jump-table label must literally occur in the chunk. Rejected
claims are kept for review: they measure the lane's reliability (docs/status).

ROM-derived text goes to the local lanes only, never to a cloud lane.
"""
import json
import re
import sys
from pathlib import Path

MODULES = ["battle", "btlgfx", "field", "menu", "world", "cutscene", "sound"]
SKIP_FILES = {"event_main.asm", "npc_prop.asm"}  # script/data, not 65816 code
MAX_LINES = 180
SEP = re.compile(r"^; -{20,}")

SYSTEM = (
    "You are a 65816 (SNES) reverse-engineering assistant. You read ca65 assembly from a "
    "Final Fantasy VI disassembly. Answer ONLY with a JSON object. Never invent labels or "
    "addresses: copy them exactly as written in the chunk."
)

PROMPT = """Chunk {cid} from {path} (lines {start}-{end}):

```asm
{text}
```

For every routine that STARTS in this chunk (a `.proc NAME` or a column-0 label that is
called/jumped to as a subroutine), return:
{{"routines":[{{
 "label": exact label text as written (e.g. "InitPortrait" or "_c2a0b4"),
 "suggested_name": CamelCase name if the label is an address label, else same as label,
 "purpose": one sentence,
 "ram_reads": [up to 8 RAM/register operands exactly as written, e.g. "$0795", "$7e7300"],
 "ram_writes": [same format],
 "calls": [labels it jsr/jsl/jmp to, exactly as written],
 "dispatcher": true if it jumps through a table (jmp (tbl,x) / jsr (tbl,x) / pushed return
               address / rts-dispatch),
 "dispatch_table": the table label exactly as written, or null
}}]}}
If no routine starts in the chunk, return {{"routines":[]}}."""


def chunks(src_dir):
    for mod in MODULES:
        for f in sorted((Path(src_dir) / mod).glob("*.asm")):
            if f.name in SKIP_FILES:
                continue
            lines = f.read_text(errors="replace").splitlines()
            blocks, cur, cur_start = [], [], 1
            for i, line in enumerate(lines, 1):
                if SEP.match(line) and cur:
                    blocks.append((cur_start, cur))
                    cur, cur_start = [], i
                cur.append(line)
            if cur:
                blocks.append((cur_start, cur))
            # merge small blocks, split huge ones
            buf, buf_start = [], None
            for start, blk in blocks:
                while len(blk) > MAX_LINES:
                    if buf:
                        yield f, buf_start, buf
                        buf, buf_start = [], None
                    yield f, start, blk[:MAX_LINES]
                    start, blk = start + MAX_LINES, blk[MAX_LINES:]
                if buf and len(buf) + len(blk) > MAX_LINES:
                    yield f, buf_start, buf
                    buf, buf_start = [], None
                if buf_start is None:
                    buf_start = start
                buf.extend(blk)
            if buf:
                yield f, buf_start, buf


def make(src_dir, out):
    n = 0
    with open(out, "w") as o:
        for f, start, blk in chunks(src_dir):
            text = "\n".join(blk)
            if not re.search(r"^\s+(lda|sta|jsr|jsl|rts|rtl|jmp|ldx|ldy)\b", text, re.M):
                continue  # data-only chunk
            cid = f"{f.parent.name}/{f.name}:{start}"
            rel = f"src/{f.parent.name}/{f.name}"
            o.write(json.dumps({
                "id": cid,
                "prompt": PROMPT.format(cid=cid, path=rel, start=start,
                                        end=start + len(blk) - 1, text=text),
                "meta": {"path": rel, "start": start, "text": text},
            }) + "\n")
            n += 1
    print(f"{n} prompts -> {out}")


def _occurs(token, text):
    return isinstance(token, str) and token and token in text


def check(prompts, results, acc_path, rej_path):
    meta = {}
    for line in open(prompts):
        p = json.loads(line)
        meta[p["id"]] = p["meta"]
    acc = rej = bad_json = 0
    with open(acc_path, "w") as A, open(rej_path, "w") as R:
        for line in open(results):
            r = json.loads(line)
            m = meta.get(r.get("id"))
            if m is None:
                continue
            raw = (r.get("content") or "").strip()
            raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.M).strip()
            try:
                routines = json.loads(raw).get("routines", [])
            except (json.JSONDecodeError, AttributeError):
                bad_json += 1
                R.write(json.dumps({"id": r.get("id"), "reason": "bad json"}) + "\n")
                continue
            text = m["text"]
            for rt in routines:
                if not isinstance(rt, dict):
                    continue
                problems = []
                if not _occurs(rt.get("label"), text):
                    problems.append("label not in chunk")
                for key in ("ram_reads", "ram_writes", "calls"):
                    vals = rt.get(key) or []
                    keep = [v for v in vals if _occurs(v, text)]
                    if len(keep) != len(vals):
                        problems.append(f"{key}: dropped {len(vals) - len(keep)} invented")
                    rt[key] = keep
                tbl = rt.get("dispatch_table")
                if tbl and not _occurs(tbl, text):
                    problems.append("dispatch_table not in chunk")
                    rt["dispatch_table"] = None
                rt["source"] = f'{m["path"]}:{m["start"]}'
                rt["problems"] = problems
                if "label not in chunk" in problems:
                    rej += 1
                    R.write(json.dumps(rt) + "\n")
                else:
                    acc += 1
                    A.write(json.dumps(rt) + "\n")
    print(f"accepted {acc}, rejected {rej}, unparseable replies {bad_json}")


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "make" and len(sys.argv) == 4:
        make(sys.argv[2], sys.argv[3])
    elif len(sys.argv) >= 2 and sys.argv[1] == "check" and len(sys.argv) == 6:
        check(*sys.argv[2:])
    else:
        sys.exit(__doc__)
