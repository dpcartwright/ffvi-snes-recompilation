#!/usr/bin/env python3
"""Bundle the SNES Advance package's docs + shipped asm into one local-lane brief (doc 02, loop 4).

usage: hack_inventory.py <hack-package-dir> <out.jsonl>
De-duplicates identical files, skips credits/third-party readmes and legacy patches.
The reply is a draft inventory; every address it cites is re-checked by Claude against
tools/rom_delta.py output before anything lands in docs/research/.
"""
import hashlib
import json
import sys
from pathlib import Path

SKIP_PARTS = {"Credits", "Sayans", "Legacy_Upgrade_to_v1.6.12", "Practice Saves"}
EXTS = {".txt", ".asm", ".md"}

PROMPT = """You are reviewing the documentation and partial assembly source shipped with
"Final Fantasy VI: SNES Advance v1.7", a ROM hack of Final Fantasy III (USA) for the SNES
(HiROM, expanded from 3 MiB to 4 MiB; new banks $F0-$FB and $FF).

We are statically recompiling the hacked ROM to C, so we need a map of WHAT CODE the hack
adds or changes and WHERE. From the files below, produce a markdown report with:

1. Feature list (Regular edition only; mark features that belong to optional editions such
   as MoleMan, TWUE, ROSE, GBA Presentation, MultiFont, Bestiary, Dancing Mad/MSU-1).
2. Every ROM address, bank, `org`/`.org`/`*=` origin, hook, or patched vanilla location
   the files mention, as a table: address | file | what it is | edition. Copy addresses
   exactly; do not compute or guess any.
3. SRAM / save-format changes and RAM ($7E/$7F) usage the files mention.
4. Hardware features used (MSU-1, HDMA, Mode 7, IRQ changes, SRAM size) and any timing
   notes (e.g. portrait wait frames).
5. Open questions: anything the docs imply but do not locate.

Say "not stated" rather than guessing. Files follow.

{files}
"""


def main(pkg, out):
    pkg = Path(pkg)
    seen, parts, total = set(), [], 0
    for f in sorted(pkg.rglob("*")):
        if not f.is_file() or f.suffix.lower() not in EXTS:
            continue
        if SKIP_PARTS & set(f.relative_to(pkg).parts):
            continue
        data = f.read_bytes()
        h = hashlib.sha256(data).hexdigest()
        if h in seen:
            continue
        seen.add(h)
        text = data.decode("utf-8", "replace")
        parts.append(f"===== FILE: {f.relative_to(pkg)} =====\n{text}\n")
        total += len(text)
    with open(out, "w") as o:
        o.write(json.dumps({"id": "hack-inventory", "prompt": PROMPT.format(files="".join(parts))}) + "\n")
    print(f"{len(parts)} unique files, {total} chars (~{total // 4} tokens) -> {out}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
