#!/usr/bin/env python3
"""Answer "why is this address still interpreted?" in one command.

  why_lle.py <pc24> [pc24…] [--manifest PATH] [--check] [--json]

Accepts any number of 24-bit addresses (`0xC018A3`, `C018A3`, `0xc00566`).
For each address it reports, with file:line citations:

  1. committed state — the `[[func]]` in `port/recomp/symbols.toml` (emit /
     entry_m / entry_x and the line numbers) and the `symbol` + `force_lle`
     lines it generated into the bank cfg between the
     `>>> BEGIN symbols.toml` / `<<< END symbols.toml` markers;
  2. overlay state — directive lines naming it in the build's
     `build/authority-cfg-aot/` (`func` / `force_lle` / `exit_mx*` /
     `indirect_dispatch` / `authority_insn` / …);
  3. analyzer state — the manifest nodes and variants, their disposition,
     reason strings, and the demands from other functions that name it;
  4. generated code — how many times the bank's generated C refers to the
     address (file + count only, never a code excerpt);
  5. the fix — each reason mapped through the normative table in
     `docs/research/05-analyzer-lle-reasons.md`, quoted as the source, with
     concrete directive syntax for this address.

The header of every run names the manifest actually read and its mtime, so a
stale capture cannot be mistaken for the current build — a wrong-build ranking
cost a session to catch. The manifest is generated and may be absent (a
regeneration in progress); the tool then reports `analyzer: manifest absent`
and still answers the other four questions, exit 0. The code column always
reads the committed tree under `port/src/gen/`, which is the only tree a
non-default manifest can be compared against.

Freshness is a claim, not a fact the tool can compute cheaply — it is the
build log at `build/gen-*.log` that records the counts, and the on-disk
manifest can be compared only with the log of the run whose publication
target is `port/src/`. A wrong-build ranking from a stale capture cost a
session; the printed path/mtime/size is the handle for that check. A fresh
manifest of another build is *not* the one that produced the code tree in
`port/src/gen/` unless it was written by the run that published that tree.

The address is only *known* to be compiled when the analyzer proves an AOT
variant (`disposition: aot_eligible`). A bare text hit in the generated C is
not proof of compiled code: the same generated file contains the interpreter
hand-back (`interp_tier_run_call_frame(... <pc16> ...)`) and AOT-resume
`goto L_<pc16>_MmXn` labels that *point at* interpreted functions, so the
code column is reported as reference counts only and the verdict comes from
the analyzer node.

The 65 MB manifest is parsed once per run no matter how many addresses are
given; the code grep reads only `port/src/gen/bank*_v2.c` of the address's
bank (that is the committed generated tree, the only one a query should be
answered against). The reason-to-fix table is embedded from
`docs/research/05-analyzer-lle-reasons.md` and must be kept in sync with that
document.
"""
import argparse
import glob
import json
import os
import re
import sys
import time
from collections import defaultdict

# Repository root = parent of this script's directory.
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SYMBOLS = os.path.join(REPO, "port", "recomp", "symbols.toml")
RECOMP_DIR = os.path.join(REPO, "port", "recomp")
OVERLAY_DIR = os.path.join(REPO, "build", "authority-cfg-aot")
GEN_DIR = os.path.join(REPO, "port", "src", "gen")
DEFAULT_MANIFEST = os.path.join(GEN_DIR, "program_manifest.json")

# ---------------------------------------------------------------------------
# Reason -> directive table, embedded from docs/research/05-analyzer-lle-reasons.md
# (the normative mapping). `source` quotes the table row verbatim; `entry`
# explains why the reason attaches to *this* address; `other` gives the exact
# directive syntax. Placeholders {PC16}, {PC24}, {BANK} are substituted.
# ---------------------------------------------------------------------------
FIXES = {
    "unproven_call_at_": {
        "source": ("`unproven_call_at_…` | `summarize()`: `graph.unknown_callee_exit_sites` "
                   "entry not in `poisoned`; per-site detail string emitted | "
                   "`exit_mx_at <pc24> <m> <x>` / `exit_mx_variant <24> <em> <ex> <xm> <xx>` / "
                   "`exit_mx_set <24> <MmXn> <X1>,<X2>…` on the **target** | "
                   "Wrong exit width mis-decodes every caller's post-call bytes → phantom branches, mid-insn operands"),
        "entry": ("this node calls a callee whose exit width is not proven, so the caller cannot "
                  "decode past the call; the target below is named in the reason"),
        "other": ("# on the target named in the reason:\n"
                  "exit_mx_at <target_pc24> <m> <x>\n"
                  "exit_mx_variant <target_pc24> <em> <ex> <xm> <xx>\n"
                  "exit_mx_set <target_pc24> <MmXn> <X1>,<X2>…\n"
                  "# or keep the target interpreter-only:\n"
                  "force_lle <target_pc24>"),
    },
    "unproven_callee_exit": {
        "source": ("`unproven_callee_exit` | `summarize()`: `unknown` (filtered "
                   "`unknown_callee_exit_sites`) is non-empty; parent category | "
                   "Same as `unproven_call_at_…` above; also `force_lle <pc24>` on target keeps "
                   "it LLE (no exit to prove) | Declaring an exit when the callee actually "
                   "changes M/X silently corrupts every caller's operand decode"),
        "entry": "this node has a callee whose exit width is not proven",
        "other": ("exit_mx_at <target_pc24> <m> <x>\n"
                  "exit_mx_variant <target_pc24> <em> <ex> <xm> <xx>\n"
                  "exit_mx_set <target_pc24> <MmXn> <X1>,<X2>…\n"
                  "force_lle <target_pc24>   # keep the boundary interpreted"),
    },
    "truncated_call_continuation": {
        "source": ("`truncated_call_continuation` | `has_truncated_call_continuation()` in "
                   "`summarize()`: any JSR/JSL with `!terminal_jsr` and "
                   "`successors.is_empty()` (callee exit unknown → no post-call continuation) | "
                   "`terminal_jsr <site_pc16>` / `noreturn_jsr <site_pc16>` on the **call-site**, "
                   "or `exit_mx_*` on the **target** so the decoder can resume the caller | "
                   "Mislabeling a returning call as terminal/noreturn severs real control flow → "
                   "lost code paths"),
        "entry": ("this node is a callee whose exit is unknown, so callers cannot decode past "
                  "their call into it; declare this node's exit (or mark its call-sites)"),
        "other": ("# on this address, when the exit width is known:\n"
                  "exit_mx_at {PC24} <m> <x>\n"
                  "exit_mx_variant {PC24} <em> <ex> <xm> <xx>\n"
                  "exit_mx_set {PC24} <MmXn> <X1>,<X2>…\n"
                  "# or on the call-site instead:\n"
                  "terminal_jsr <site_pc16>   # or noreturn_jsr <site_pc16>"),
    },
    "has_lle_indirect_edge": {
        "source": ("`has_lle_indirect_edge` | `summarize()`: `!graph.unresolved_indirects.is_empty()` | "
                   "`indirect_dispatch <site> <count> idx:<X|Y> [tables:<lo>[,<hi>[,<b>]]]` or "
                   "`indirect_dispatch <site> <count> ptrcall targets:<t1,t2,…>` | "
                   "Wrong table base/count → decoder never registers the real targets → those "
                   "callees are never promoted to AOT"),
        "entry": "this node contains an unresolved indirect jump/pointer table",
        "other": ("indirect_dispatch <site_pc16> <count> idx:<X|Y> [tables:<lo>[,<hi>[,<b>]]]\n"
                  "indirect_dispatch <site_pc16> <count> ptrcall targets:<t1,t2,…>\n"
                  "# tools/dispatch_from_capture.py emits these from a tier-2 capture"),
    },
    "authority_conflict": {
        "source": ("`authority_conflict` | `summarize()`: `graph.authority_conflict` true "
                   "(decoded byte ≠ `authority_insn` declaration at that PC) | "
                   "Fix/remove the conflicting `authority_insn <pc16> <hex>`; or `authority_data "
                   "<start> <end>` to mark region as data; or `exclude_range` | Conflicting "
                   "authority makes the decoder skip the byte → entire function poisoned to LLE"),
        "entry": None,
        "other": ("authority_insn {PC16} <hexbytes>   # fix the declared bytes\n"
                  "authority_data <start> <end>      # or mark the region as data\n"
                  "exclude_range <s> <e>"),
    },
    "structural_poison": {
        "source": ("`structural_poison` | `summarize()`: set when (a) `authority_conflict`, "
                   "(b) `graph.is_empty()`, (c) an un-`brk_rti`-declared BRK is decoded | "
                   "`brk_rti <site_pc16>` (validates byte==0x00, vector→bare RTI=0x40); "
                   "`authority_insn` to un-poison; `end_at`/`func` to fix empty; "
                   "`force_lle <pc24>` | Falsely declaring `brk_rti` on a real interrupt BRK "
                   "skips the 7-byte stack push → stack corruption"),
        "entry": None,
        "other": ("brk_rti <site_pc16>                  # if the cause is a BRK round-trip\n"
                  "authority_insn {PC16} <hexbytes>      # if the cause is an authority conflict\n"
                  "end_at {PC16} <end>                   # if the cause is an empty decode\n"
                  "func <name> {PC16}                    # or declare the entry, to fix an empty decode\n"
                  "force_lle {PC24}                      # keep the boundary interpreted"),
    },
    "empty_decode": {
        "source": ("`empty_decode` | `summarize()`: `graph.is_empty()` (zero instructions "
                   "decoded at entry) | `end_at <pc16> <end>` to set boundary; "
                   "`authority_insn <pc16> <bytes>` to seed first insn; `entry_mx_at <pc16> <m> <x>` "
                   "to fix width; `data_region <bank> <s> <e>` to mark non-code | Wrong `end` "
                   "truncates a real function; wrong `entry_mx` makes the first byte decode as "
                   "an invalid opcode"),
        "entry": "the entry point decodes zero instructions",
        "other": ("end_at {PC16} <end>\n"
                  "authority_insn {PC16} <hexbytes>\n"
                  "entry_mx_at {PC16} <m> <x>\n"
                  "data_region {BANK} <s> <e>"),
    },
    "missing_entry": {
        "source": ("`missing_entry` | `func`-equivalent: the capture's transfer "
                   "`target_pc24` has no declared entry (fallback_reason of a `goto_gap`/"
                   "`call_gap` row in the coverage manifest) | declare `func <name> <pc> …` "
                   "(symbols.toml `[[func]]` with `emit = true`) [UNVERIFIED — row is inferred "
                   "from the capture schema, not from analyze.rs] | the transfer keeps "
                   "falling back to the interpreter"),
        "entry": "this address is a transfer target with no declared function entry",
        "other": ("# declare it as a function entry:\n"
                  "func <name> {PC16} entry_mx:<m>,<x>\n"
                  "# or, in symbols.toml: [[func]] name/addr/bank with emit = true, then tools/regen.sh"),
    },
    "missing_exact_variant": {
        "source": ("`missing_exact_variant` | `func`-equivalent: the capture's transfer falls "
                   "back because no variant of the target matches the caller's (m,x) "
                   "(fallback_reason of a capture row) | `force_variant_at <pc24> <m> <x>` on "
                   "the site, or declare the missing variant's exit/entry on the target "
                   "[UNVERIFIED — row is inferred from the capture schema, not from analyze.rs] | "
                   "the site keeps using the interpreter"),
        "entry": "the address is demanded in a variant the analyzer has not proved",
        "other": ("force_variant_at <site_pc24> <m> <x>\n"
                  "exit_mx_at {PC24} <m> <x>   # declare the variant the caller needs"),
    },
    "declared_boundary": {
        "source": ("`declared_boundary` | `func`-equivalent: the demand's `detail` is "
                   "`declared_boundary`, i.e. the caller's call resolves to this address as a "
                   "committed `symbol`/`force_lle` boundary [UNVERIFIED — inferred from the "
                   "manifest's `demands[].detail`, not from analyze.rs] | the callee stays "
                   "interpreted by declaration"),
        "entry": ("this address is a committed interpreter-only boundary: callers dispatch "
                  "into it through the interpreter"),
        "other": ("# commit it to AOT: symbols.toml [[func]] {NAME} with emit = true, then\n"
                  "# tools/regen.sh — but only for widths the analyzer proves safe"),
    },
    "lle_exact": {
        "source": ("`lle_exact` demand resolution | `func`-equivalent: a caller's direct call "
                   "resolves to this address's exact (m,x) variant as an LLE call "
                   "[UNVERIFIED — read from the manifest, not analyze.rs] | "
                   "the callee stays interpreted"),
        "entry": "a caller's direct call resolves to this address as an exact (m,x) LLE call",
        "other": ("# prove the exit so the caller can decode the callee:\n"
                  "exit_mx_at {PC24} <m> <x>   # or exit_mx_variant {PC24} <em> <ex> <xm> <xx>"),
    },
}

# Manifest `demands[].resolution` values that describe *why this address stays
# interpreted* when the address is a demand target rather than the reason-holder.
RESOLUTION_FIX = {
    "lle_exact": "lle_exact",
    "missing_entry": "missing_entry",
    "missing_exact_variant": "missing_exact_variant",
    "declared_boundary": "declared_boundary",
}


def parse_addr(s):
    """`0xC018A3` / `C018A3` -> 24-bit int. Exactly six digits.

    A banked SNES address has no safe short form: `0xC11B5` would otherwise read as bank `$0C`
    and return a confident answer about the wrong bank, which is worse than an error."""
    t = s.strip().lower().replace("_", "").replace("$", "")
    if t.startswith("0x"):
        t = t[2:]
    if not re.fullmatch(r"[0-9a-f]{6}", t):
        raise ValueError(f"{s!r} is not a 24-bit address (want six hex digits, e.g. 0xC00566)")
    return int(t, 16)


def read_lines(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()
    except OSError:
        return None


def rel(path):
    return os.path.relpath(path, REPO)


# `authority_insn <pc> <bytes>` carries literal ROM bytes. The directive and the address are the
# useful part of a line like that, so the payload is masked on the way out: this keeps the tool's
# output safe to read on a cloud lane, which docs/research/02 requires.
INSN_BYTES = re.compile(r"(authority_insn\s+[0-9A-Fa-f]{4,8})\s+([0-9A-Fa-f]{2,})")


def scrub(line):
    return INSN_BYTES.sub(lambda m: f"{m.group(1)} <{(len(m.group(2)) + 1) // 2} bytes masked>",
                          line)


# ---------------------------------------------------------------------------
# 1. committed state
# ---------------------------------------------------------------------------

def symbols_entries():
    """Parse port/recomp/symbols.toml by hand (stdlib-only; no tomllib)."""
    entries = []
    cur = None
    for ln, text in enumerate(read_lines(SYMBOLS) or [], 1):
        if text.startswith("[[func]]"):
            cur = {"name": None, "addr": None, "bank": None, "emit": None,
                   "entry_m": None, "entry_x": None, "start_ln": ln}
            entries.append(cur)
        elif cur is not None:
            m = re.match(r"\s*([A-Za-z_]+)\s*=\s*(.+?)\s*$", text)
            if not m:
                continue
            key, val = m.group(1), m.group(2)
            if key == "name":
                cur["name"] = val.strip('"')
            elif key == "addr":
                cur["addr"] = val.strip('"')
            elif key == "bank":
                cur["bank"] = int(val, 0)
            elif key == "emit":
                cur["emit"] = (val == "true")
            elif key == "entry_m":
                cur["entry_m"] = int(val)
            elif key == "entry_x":
                cur["entry_x"] = int(val)
    return entries


def entry_forms(e):
    """24-bit forms an entry can name: bank-local 16-bit addr is composed
    with the entry's bank; a 6-digit addr is already absolute."""
    if e["addr"] is None:
        return set()
    v = int(e["addr"], 16)
    if len(e["addr"]) <= 4 and e["bank"] is not None:
        return {(e["bank"] << 16) | v}
    return {v}


def commit_matches(pc, entries):
    """[(entry, line_of_addr)] where the entry is *this exact 24-bit*
    address. `addr = "566"` with `bank = 0xc0` is `0xC00566`, not `0x566`."""
    out = []
    for e in entries:
        for form in entry_forms(e):
            if form == pc:
                out.append(e)
                break
    return out


def gen_block_lines(pc):
    """[(file, lineno, text)] cfg lines of the *committed* bank cfg that
    name the address, plus the block markers, so the caller can show the
    whole generated block the address lives in."""
    path = os.path.join(RECOMP_DIR, f"bank{pc >> 16:02x}.cfg")
    lines = read_lines(path)
    if lines is None:
        return None, []
    hits = [(i, t) for i, t in enumerate(lines, 1) if cfg_names(t, pc)]
    return path, hits


def cfg_tokens(text):
    return text.replace(":", " ").split()


def cfg_names(text, pc):
    """True when a cfg directive line carries an address equal to this
    address (24-bit or bank-local 16-bit form) — or, for bank-scoped
    directives like `data_region`, the address's bank."""
    if not text.strip() or text.lstrip().startswith("#"):
        return False
    toks = cfg_tokens(text)
    if not toks:
        return False
    for tok in toks[1:]:
        tok = tok.strip(",")
        if tok in (f"{pc:06x}", f"{pc:06X}", f"{pc:x}", f"{pc:X}",
                   f"{pc & 0xFFFF:04x}", f"{pc & 0xFFFF:04X}",
                   f"{pc & 0xFFFF:x}", f"{pc & 0xFFFF:X}"):
            return True
        if re.fullmatch(r"[0-9a-fA-F]{4}", tok) and (int(tok, 16) == pc & 0xFFFF):
            return True
    return False


# ---------------------------------------------------------------------------
# 2. overlay state
# ---------------------------------------------------------------------------

def overlay_lines(pc):
    out = []
    path = os.path.join(OVERLAY_DIR, f"bank{pc >> 16:02x}.cfg")
    lines = read_lines(path)
    if lines is None:
        return out
    for i, text in enumerate(lines, 1):
        if cfg_names(text, pc):
            out.append((path, i, text))
    return out


# ---------------------------------------------------------------------------
# 3. analyzer state (manifest parsed once)
# ---------------------------------------------------------------------------

def manifest_index(manifest):
    """{pc24: {nodes, exit_modes, exit_sets, demanders}}; one pass."""
    idx = defaultdict(lambda: {"nodes": [], "exit_modes": [], "exit_sets": [],
                               "demanders": []})
    for key, node in manifest.get("nodes", {}).items():
        pc = node.get("key", {}).get("pc24")
        if pc is None:
            continue
        idx[pc]["nodes"].append((key, node))
    for key in manifest.get("exit_modes", {}):
        idx[int(key.split(":")[0], 16)]["exit_modes"].append(key)
    for key in manifest.get("exit_mode_sets", {}):
        idx[int(key.split(":")[0], 16)]["exit_sets"].append(key)
    for key, node in manifest.get("nodes", {}).items():
        for d in node.get("demands", []):
            if not isinstance(d, dict):
                continue
            tgt = d.get("target")
            if isinstance(tgt, dict) and tgt.get("pc24") is not None:
                idx[tgt["pc24"]]["demanders"].append((key, d))
    return idx


def self_reasons(node):
    """(category, raw) pairs for every reason string on one node."""
    out = []
    for r in node.get("reasons", []):
        if not isinstance(r, str):
            continue
        m = re.match(r"(unproven_call_at)_", r)
        if m:
            out.append(("unproven_call_at_", r))
            continue
        m = re.match(r"(authority_conflict_at)_", r)
        if m:
            out.append(("authority_conflict", r))
            continue
        out.append((r, r))
    return out


def fix_lines(kind, pc, entry, sub):
    """Render one FIXES entry into report lines with the placeholders bound.
    `sub` maps extra placeholders (e.g. `<target_pc24>`) to concrete text."""
    f = FIXES[kind]
    out = [f"source (docs/research/05): {f['source']}"]
    if f.get("entry"):
        out.append(f"why: {f['entry']}")
    body = f["other"]
    if entry is not None:
        body = body.replace("{NAME}", entry["name"] or f"sub_{pc:06X}")
    for k, v in {"{PC16}": f"{pc & 0xFFFF:04x}", "{PC24}": f"{pc:06x}",
                 "{BANK}": f"{pc >> 16:02x}"}.items():
        body = body.replace(k, v)
    for k, v in (sub or {}).items():
        body = body.replace(k, v)
    out.extend(body.splitlines())
    return out


# ---------------------------------------------------------------------------
# 4. generated code (counts only)
# ---------------------------------------------------------------------------

def gen_files(pc, code_dir):
    bank = f"{pc >> 16:02x}"
    return sorted(glob.glob(os.path.join(code_dir, f"bank{bank}*_*v2.c")) +
                  glob.glob(os.path.join(code_dir, f"bank{bank}_v2.c")))


def gen_scan(pc, files):
    """{file: occurrences} of the address's 16-bit and 24-bit forms in the
    generated C of that bank. A reference is a hit on the address text, in
    any case, with or without a `L_` label prefix or a `0x…` literal — it
    says the generated code *names* the address, which a call-site hand-back
    and a compiled body both do, so it is never evidence of a compiled body.
    No file content is retained."""
    forms = [f"{pc & 0xFFFF:04x}", f"{pc & 0xFFFF:04X}",
             f"{pc:06x}", f"{pc:06X}"]
    out = {}
    for path in files:
        n = 0
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                for form in forms:
                    if form in line:
                        n += line.count(form)
        if n:
            out[os.path.basename(path)] = n
    return out


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------

def report(pc, entries, idx, manifest_state, MANIFEST_PATH):
    """(info dict, report lines) for one address. `manifest_state` is "ok",
    "absent" or "unreadable"; the analyzer and fix sections degrade to that
    fact without failing, because the manifest is a generated artifact."""
    R = []
    P = R.append
    info = {"pc": f"0x{pc:06X}", "bank": f"0x{pc >> 16:02x}",
            "manifest": None, "committed": None, "overlay": [],
            "manifest_state": manifest_state, "generated": None, "fix": []}
    P(f"\n=== {pc:#08X} (bank 0x{pc >> 16:02x}, offset 0x{pc & 0xFFFF:04x}) ===")

    # --- 1. committed state -------------------------------------------------
    hits = commit_matches(pc, entries)
    P("  committed:")
    if hits:
        for e in hits:
            P(f"    {rel(SYMBOLS)}:{e['start_ln']}: name={e['name']} "
              f"addr={e['addr']} bank=0x{e['bank']:02x} "
              f"emit={str(e['emit']).lower()} "
              f"entry_m={e['entry_m']} entry_x={e['entry_x']}")
            info["committed"] = {"name": e["name"], "emit": e["emit"],
                                  "entry_m": e["entry_m"], "entry_x": e["entry_x"],
                                  "line": e["start_ln"]}
        cfg, cfg_hits = gen_block_lines(pc)
        if cfg is None:
            P(f"    (no {rel(RECOMP_DIR)}/bank{pc >> 16:02x}.cfg)")
        elif not cfg_hits:
            P(f"    {rel(cfg)}: no generated line names this address")
        else:
            for ln, text in cfg_hits:
                P(f"    {rel(cfg)}:{ln}: {text.strip()}")
                info["committed"].setdefault("cfg", []).append(
                    {"file": rel(cfg), "line": ln, "text": text.strip()})
    else:
        P(f"    no [[func]] for {pc:#08X} in {rel(SYMBOLS)}")

    # --- 2. overlay state -------------------------------------------------
    P("  overlay:")
    ol = overlay_lines(pc)
    if ol:
        for path, ln, text in ol:
            P(f"    {rel(path)}:{ln}: {text.strip()}")
            info["overlay"].append({"file": rel(path), "line": ln, "text": text.strip()})
    else:
        P(f"    none in {rel(OVERLAY_DIR)}/bank{pc >> 16:02x}.cfg")

    # --- 3. analyzer state ------------------------------------------------
    P("  analyzer:")
    e = None
    if manifest_state == "absent":
        P(f"    manifest absent ({rel(MANIFEST_PATH)}) — analyzer facts unavailable")
    elif manifest_state == "unreadable":
        P(f"    manifest unreadable ({rel(MANIFEST_PATH)}) — analyzer facts unavailable")
    else:
        e = idx.get(pc)
        if e is None or not e["nodes"]:
            P(f"    not a node in {rel(MANIFEST_PATH)}")
        else:
            P(f"    {len(e['nodes'])} node(s) in {rel(MANIFEST_PATH)}")
            variants = []
            for key, node in sorted(e["nodes"]):
                P(f"    {key}: {node['disposition']} ({node.get('instruction_count')} insns) "
                  f"reasons={node.get('reasons') or '[]'}")
                variants.append({"key": key, "disposition": node["disposition"],
                                 "reasons": node.get("reasons", [])})
            if e["exit_modes"]:
                P(f"    exit_modes: {', '.join(e['exit_modes'])}")
            if e["exit_sets"]:
                P(f"    exit_mode_sets: {', '.join(e['exit_sets'])}")
            if e["demanders"]:
                groups = defaultdict(list)
                for key, d in e["demanders"]:
                    k = (d.get("kind"), d.get("resolution"), d.get("detail"))
                    groups[k].append(key)
                P(f"    demanded by {len(e['demanders'])} demand(s):")
                for (kind, res, det) in sorted(groups):
                    keys = groups[(kind, res, det)]
                    P(f"      {kind}/{res}{' ' + det if det else ''}: "
                      f"{len(keys)} caller(s) [{', '.join(keys[:3])}"
                      f"{'…' if len(keys) > 3 else ''}]")
            info["manifest"] = {"nodes": variants, "exit_modes": e["exit_modes"],
                                "exit_mode_sets": e["exit_sets"],
                                "demanders": len(e["demanders"])}

    # --- 4. generated code ------------------------------------------------
    files = gen_files(pc, GEN_DIR)
    counts = gen_scan(pc, files)
    total = sum(counts.values())
    if not files:
        P(f"  code: no {rel(GEN_DIR)}/bank{pc >> 16:02x}* v2 files to search")
    else:
        P(f"  code: {total} reference(s) naming the address across "
          f"{len(counts)} file(s) of {rel(GEN_DIR)}/bank{pc >> 16:02x}*"
          " — a reference names the address (call-site hand-back, resume label "
          "or body); it is not proof the address is compiled")
        for name in sorted(counts):
            P(f"    {name}: {counts[name]}")
    info["generated"] = {"total_refs": total, "code_dir": rel(GEN_DIR),
                         "files": {k: counts[k] for k in sorted(counts)}}

    # --- 5. the fix -------------------------------------------------------
    P("  fix:")
    if manifest_state == "absent":
        P("    analyzer manifest absent — no reason to map; "
          "no claim of LLE or AOT is made")
        return info, R
    if manifest_state == "unreadable":
        P("    analyzer manifest unreadable — no reason to map; "
          "no claim of LLE or AOT is made")
        return info, R
    kinds = {}  # category -> source (reason string that produced it)
    aot = False
    if e is not None:
        for _key, node in e["nodes"]:
            if node.get("disposition") == "aot_eligible":
                aot = True
            for cat, raw in self_reasons(node):
                kinds.setdefault(cat, raw)
        for dkey, d in e["demanders"]:
            res = d.get("resolution")
            if res in RESOLUTION_FIX:
                cat = RESOLUTION_FIX[res]
                detail = d.get("detail") or ""
                if detail == "declared_boundary":
                    cat = "declared_boundary"
                kinds.setdefault(cat, f"{res} (from demand of {dkey})")
    if e is None or not e["nodes"]:
        P("    (address not in the analyzer manifest — no reason to map)")
    elif aot and not kinds:
        info["manifest"]["aot"] = True
        info["fix"].append("already compiled — every variant aot_eligible, no reasons recorded")
        P("    already compiled: every variant of this address is aot_eligible and no reasons "
          "are recorded; nothing to clear.")
    elif aot:
        # MIXED VARIANTS. The wording here used to be "already compiled — all variants AOT;
        # nothing to clear", which was false and cost a work cycle: it short-circuited past the
        # reasons of the *other* variant(s). $C3:11B0 is the proved case (M1X0 aot_eligible,
        # M1X1 lle_only via authority_conflict at $C3:11B5) — see docs/research/12.
        info["manifest"]["aot"] = True
        info["manifest"]["mixed_variants"] = True
        P("    MIXED VARIANTS: at least one variant is aot_eligible AND at least one is "
          "lle_only. The reason rows below belong to the non-AOT variant(s): the interpreter "
          "still owns those, so this is NOT 'nothing to clear'. For a width-polymorphic "
          "routine (one entry, several (M,X) states) no directive clears it — the decoder "
          "sizes width-dependent instructions from the ENTRY flags only (decoder.rs:1004-1006,"
          "1156-1157). See docs/research/12 before choosing a lever.")
        info["fix"].append("mixed variants: one variant AOT, another lle_only — read the reason "
                           "rows below; a clearing directive may not exist")
    elif not kinds:
        info["manifest"]["aot"] = False
        P("    no reasons recorded and no LLE-only node found [UNVERIFIED]")
    if kinds:
        # Printed for the lle_only case AND for mixed variants (previously the else-branch of
        # the chain above, so mixed addresses never reached it).
        info["manifest"].setdefault("aot", False)
        entry = hits[0] if hits else None
        for cat in sorted(kinds):
            if cat not in FIXES:
                P(f"    {cat}: no row in docs/research/05 — [UNVERIFIED]")
                continue
            raw = kinds[cat]
            # Name the target the reason points at, so the directive below is
            # concrete rather than a template.
            sub = {}
            m = re.search(r"_to_([0-9a-fA-F]{6})_m", raw or "")
            if m:
                sub["<target_pc24>"] = m.group(1).lower()
            P(f"    {cat}:")
            for line in fix_lines(cat, pc, entry, sub):
                P(f"      {line}")
            P(f"      (raw reason: {raw})")
            info["fix"].append({"reason": cat, "source": FIXES[cat]["source"],
                                "raw": raw})
    return info, R


def manifest_header(mpath, missing, unreadable, n_entries):
    """Name the manifest actually read and its mtime, so a stale capture is
    identifiable at a glance (a wrong-build ranking cost a session)."""
    try:
        st = os.stat(mpath)
        mtime = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime))
        size = st.st_size
    except OSError:
        mtime, size = "n/a", 0
    tag = "ABSENT" if missing else ("UNREADABLE" if unreadable else "read")
    # Which BUILD produced this manifest? `tools/aot-trial.sh` defaults to --emit all, which
    # promotes every symbol, so its node dispositions describe a trial rather than the
    # committed configuration. Two agents have read a promoted manifest as committed state and
    # concluded that all 1,035 bankc3 pins "look promotable". Say it before the data does.
    prov = ""
    try:
        with open(mpath + ".provenance.json") as f:
            d = json.load(f)
        emit = str(d.get("emit", ""))
        if emit == "all":
            prov = (f"\n           WARNING: provenance emit=all (tag {d.get('tag')}, "
                    f"port {d.get('port')}, {d.get('written')}) — every symbol promoted. "
                    f"Dispositions below describe that TRIAL, not the committed build; "
                    f"regenerate with the committed config before acting on a node.")
        else:
            prov = (f"\n           provenance: emit={emit} tag={d.get('tag')} "
                    f"written={d.get('written')}")
    except (OSError, ValueError):
        prov = ("\n           provenance: NONE (manifest predates the provenance sidecar) — "
                "treat its build state as unknown, in particular whether symbols were promoted")
    return (f"why_lle: manifest {rel(mpath)}  [{tag}]\n"
            f"           mtime {mtime}  size {size} bytes  "
            f"addresses {n_entries}  — a stale manifest gives a wrong answer" + prov)


def main(argv):
    ap = argparse.ArgumentParser(
        prog="why_lle.py",
        description="Explain why an address is still interpreted (symbols.toml, "
                    "bank cfgs, AOT overlay, program manifest, generated code).")
    ap.add_argument("addresses", nargs="+",
                    help="24-bit addresses, e.g. 0xC018A3 0xC00566")
    ap.add_argument("--manifest", default=DEFAULT_MANIFEST,
                    help="program_manifest.json to read (default: "
                         "port/src/gen/program_manifest.json)")
    ap.add_argument("--check", action="store_true",
                    help="exit non-zero if any address is not proven compiled "
                         "(an aot_eligible variant); for regression gates")
    ap.add_argument("--json", action="store_true",
                    help="emit the same facts as JSON instead of a report")
    a = ap.parse_args(argv[1:])
    try:
        addrs = [parse_addr(x) for x in a.addresses]
    except ValueError as exc:
        print(f"why_lle.py: bad address {exc.args[0]!r}", file=sys.stderr)
        return 2

    mpath = os.path.abspath(a.manifest)
    idx, missing, unreadable = {}, False, False
    if not os.path.exists(mpath):
        missing = True
    else:
        try:
            with open(mpath, encoding="utf-8") as f:
                idx = manifest_index(json.load(f))
        except (ValueError, OSError):
            unreadable = True
            idx = {}

    entries = symbols_entries()
    results, out = [], []
    if not a.json:
        out.append(manifest_header(mpath, missing, unreadable, len(idx)))
    for pc in addrs:
        info, block = report(pc, entries, idx,
                             "absent" if missing else
                             ("unreadable" if unreadable else "ok"),
                             mpath)
        results.append(info)
        out.extend(block)
    if a.json:
        print(INSN_BYTES.sub(lambda m: f"{m.group(1)} <{(len(m.group(2)) + 1) // 2} bytes masked>",
                             json.dumps(results, indent=1)))
    else:
        print("\n".join(scrub(line) for line in out))
    if a.check:
        return 0 if all(r["manifest"] and r["manifest"].get("aot")
                        for r in results) else 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
