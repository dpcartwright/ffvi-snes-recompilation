#!/usr/bin/env python3
"""Apply readable routine names locally, at build time, from the fetched disassembly.

  local_names.py strip  <symbols.toml>                           # rewrite names to sub_BBAAAA in place
  local_names.py apply  <symbols.toml> <ff6.dbg> <out.toml>      # write a copy with disassembly names

Why: the readable names come from everything8215/ff6 (GPL-3.0). Under owner decision 2026-12-02
(GPL option 2), git holds only addresses, register widths and `sub_BBAAAA` names; the names are
regenerated on each machine from the locally fetched disassembly into build/ (git-ignored), so no
GPL-derived name map is committed or distributed. Names that are not `sub_BBAAAA` (the scaffold's
I_RESET / I_NMI vector names) are left alone in both directions.
"""
import re
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from import_symbols import dbg_labels  # noqa: E402

FUNC = re.compile(r'(\[\[func\]\]\nname = ")([^"]+)("\naddr = "([0-9a-fA-F]{4})"\nbank = (0x[0-9a-fA-F]{2}|\d+)\n)')
SUB = re.compile(r"^sub_[0-9A-F]{6}$")
KEEP = {"I_RESET", "I_NMI"}


def pc_of(m):
    return (int(m.group(5), 0) << 16) | int(m.group(4), 16)


def strip(path):
    text = Path(path).read_text()
    n = 0

    def repl(m):
        nonlocal n
        if m.group(2) in KEEP or SUB.match(m.group(2)):
            return m.group(0)
        n += 1
        return f'{m.group(1)}sub_{pc_of(m):06X}{m.group(3)}'
    text = FUNC.sub(repl, text)
    text = text.replace("(2,405 named from the disassembly", "(names applied locally by tools/local_names.py")
    Path(path).write_text(text)
    tomllib.loads(text)                     # still valid TOML
    print(f"stripped {n} names to sub_BBAAAA in {path}")


def apply(path, dbg, out):
    labels = dbg_labels(dbg)
    text = Path(path).read_text()
    used = set(re.findall(r'name = "([^"]+)"', text))
    n = 0

    def repl(m):
        nonlocal n
        if not SUB.match(m.group(2)):
            return m.group(0)
        cands = sorted(set(labels.get(pc_of(m), [])), key=lambda s: (s.startswith("_"), len(s), s))
        if not cands:
            return m.group(0)
        name = cands[0] if cands[0] not in used else f"{cands[0]}_{pc_of(m):06X}"
        used.add(name)
        n += 1
        return f"{m.group(1)}{name}{m.group(3)}"
    text = FUNC.sub(repl, text)
    tomllib.loads(text)
    Path(out).write_text(text)
    print(f"applied {n} local names -> {out}")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "strip":
        strip(sys.argv[2])
    elif len(sys.argv) == 5 and sys.argv[1] == "apply":
        apply(*sys.argv[2:])
    else:
        sys.exit(__doc__)
