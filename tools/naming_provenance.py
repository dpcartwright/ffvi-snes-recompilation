#!/usr/bin/env python3
"""Provenance schema for authored symbol names (documents research/04, A15/A16/A29).

Single source of truth for the closed vocabularies, the "proven requires evidence"
rule, and the two derived values `tools/gen-lock.sh --print` emits beside `emit_counts`:

    symbol_names_digest       = sha256 over the sorted list of provenance-bearing
                                records that are NOT plain placeholders (see below)
    symbol_confidence_counts  = proven:N/indicated:N/tentative:N/placeholder:N

A [[func]]/[[symbol]] record in port/recomp/symbols.toml MAY carry, additively:

    kind       : func|jtbl|jtbl_label|label|alabel        (closed, splat-style)
    owner      : free text — which container/segment owns this address (splat `segment`)
    how        : vector|jump|table|capture|lle|manual     (closed)
    confidence : proven|indicated|tentative|placeholder   (closed; placeholder default)
    evidence   : [list of tokens] citing the capture/record/config that grounds the name
    revisit    : free text — when a non-proven name should be re-examined

Rules (mirroring what splat/MM/OoT enforce, docs/research/04 "Adopt first" #1):
  - `how`/`confidence`/`kind` are CLOSED vocabularies; an unknown value is an ERROR.
  - `confidence = "proven"` REQUIRES at least one non-empty `evidence` token.
  - `placeholder` is the default; it needs no evidence.
  - Every existing record is left untouched: the fields are optional and additive, so
    the current symbols.toml parses and regenerates identically.

The audit gate (tools/naming_audit.py) uses the same helpers: for each record with
`how ∈ {jump, table}` an entry fact (root / node / demand target) must exist for that
address in the generated overlay `program_manifest.json`, and every `placeholder`
name must equal `sub_<6 hex>` for its address+bank.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import tomllib
from pathlib import Path

# --------------------------------------------------------------------------
# Closed vocabularies
# --------------------------------------------------------------------------
HOW = frozenset({"vector", "jump", "table", "capture", "lle", "manual"})
CONFIDENCE = frozenset({"proven", "indicated", "tentative", "placeholder"})
KIND = frozenset({"func", "jtbl", "jtbl_label", "label", "alabel"})

# Order used for the counts key.
CONFIDENCE_ORDER = ("proven", "indicated", "tentative", "placeholder")


# --------------------------------------------------------------------------
# Record-level validation
# --------------------------------------------------------------------------
def record_pc24(rec):
    """The 24-bit address of a [[func]]/[[symbol]] record, as an int."""
    bank = rec.get("bank", 0)
    if isinstance(bank, str):
        bank = int(bank, 0)
    addr = rec.get("addr")
    if addr is None:
        return None
    if isinstance(addr, str):
        addr = int(addr, 16)
    return (bank << 16) | (addr & 0xFFFF)


def record_issues(rec):
    """Return a (possibly empty) list of `issue` strings for one record.

    An `issue` is a human sentence naming the record and why it fails; it is what
    tools/naming_audit.py reports. Empty vocabulary value / proven-without-evidence
    are errors for the record regardless of how, so the audit and gen-lock both
    surface them the same way.
    """
    name = rec.get("name", "<unnamed>")
    pc24 = record_pc24(rec)
    where = "%s @ %s" % (name, "$%06X" % pc24) if pc24 is not None else str(name)
    issues = []

    how = rec.get("how")
    if how is not None and how not in HOW:
        issues.append("record %s has unknown `how = %r` (not one of %s)"
                      % (where, how, ", ".join(sorted(HOW))))
    conf = rec.get("confidence", "placeholder")
    if conf not in CONFIDENCE:
        issues.append("record %s has unknown `confidence = %r` (not one of %s)"
                      % (where, conf, ", ".join(sorted(CONFIDENCE))))
    kind = rec.get("kind")
    if kind is not None and kind not in KIND:
        issues.append("record %s has unknown `kind = %r` (not one of %s)"
                      % (where, kind, ", ".join(sorted(KIND))))
    if conf == "proven":
        ev = rec.get("evidence")
        toks = ev if isinstance(ev, list) else ([ev] if ev else [])
        toks = [t for t in toks if isinstance(t, str) and t.strip()]
        if not toks:
            issues.append("record %s is `confidence = \"proven\"` but has no non-empty "
                          "`evidence` token (proven requires at least one)" % where)
    return issues


def validate_symbols(doc):
    """Validate every [[func]]/[[symbol]]; return ({pc24: [issues]}, [rows]).

    `rows` are the raw records (in file order) for consumers that need per-row data.
    Records without addr/pc24 are validated for vocabulary but excluded from the
    audit (nothing entry-address to check).
    """
    rows = []
    for table in ("func", "symbol"):
        rows.extend(doc.get(table, []) if isinstance(doc.get(table, []), list) else [])
    by_pc = {}
    for rec in rows:
        pc24 = record_pc24(rec)
        if pc24 is not None:
            by_pc.setdefault(pc24, []).append(rec)
    issues = {}
    for pc24, recs in by_pc.items():
        for rec in recs:
            problems = record_issues(rec)
            if problems:
                issues.setdefault(pc24, []).extend(problems)
    return issues, rows


# --------------------------------------------------------------------------
# Derived values for gen.lock
# --------------------------------------------------------------------------
def confidence_counts(doc):
    """Return a 'proven:N/indicated:N/tentative:N/placeholder:N' string."""
    from collections import Counter
    _, rows = validate_symbols(doc)
    c = Counter(rec.get("confidence", "placeholder") for rec in rows)
    return "/".join("%s:%d" % (k, c.get(k, 0)) for k in CONFIDENCE_ORDER)


def symbols_names_digest(doc):
    """sha256 over the sorted list of provenance-bearing (non-placeholder) records.

    `placeholder` records are exactly `sub_<6 hex>` derived from their own address,
    so they carry no name information beyond what `symbols_toml_digest` already
    captures. A name or provenance change on any audible record moves this digest;
    adding a bare placeholder record does not (matching the rule in the survey:
    a placeholder needs no evidence and is not a "name" yet).
    """
    h = hashlib.sha256()
    _, rows = validate_symbols(doc)
    for rec in sorted(rows, key=_sort_key):
        if rec.get("confidence", "placeholder") == "placeholder":
            continue
        h.update(("%s\0%s\0%s\0%s\0%s\n" % (
            rec.get("name", ""),
            _fmt_pc(record_pc24(rec)),
            rec.get("kind", "func"),
            rec.get("how", ""),
            rec.get("confidence", "placeholder"),
        )).encode("utf-8"))
    return h.hexdigest()


def _sort_key(rec):
    pc24 = record_pc24(rec) or 0
    return (pc24, rec.get("name", ""), rec.get("how", ""), rec.get("confidence", ""))


def _fmt_pc(pc24):
    return "$%06X" % pc24 if pc24 is not None else ""


# --------------------------------------------------------------------------
# Name<->program audit (docs/research/04 "Adopt first" #2, OoT sentence pattern)
# --------------------------------------------------------------------------
_SUB_RE = re.compile(r"^sub_[0-9A-Fa-f]{6}$")


def audit_record(rec, overlay_addrs):
    """Return (ok, [issue strings]) for one record against the overlay address set.

    overlay_addrs: the set of 24-bit addresses that have an "entry fact" in the
    generated program — the union of root pc24, node-key pc24, and demand-target
    pc24 from program_manifest.json (the overlay manifest).

    Rules (per the brief and research/04 #2):
      - `how ∈ {jump, table}` MUST have an entry fact for its address in the overlay.
      - `confidence == "placeholder"` MUST have `name == sub_<6hex>` for address+bank
        (the regex tools/local_names.py already uses). Framework vectors
        `I_RESET|...` are the two committed, non-sub_ keep-names (bank 0) and are the
        explicit exception carried through from check-no-rom.sh.
      - vocabulary/provenance errors from record_issues are audit failures too.
    """
    issues = list(record_issues(rec))
    pc24 = record_pc24(rec)

    how = rec.get("how")
    if how in ("jump", "table"):
        if pc24 is None or pc24 not in overlay_addrs:
            issues.append("record %s is `how = %r` but the generated program has no "
                          "entry fact at that address in program_manifest.json; were "
                          "they renamed and the generated program not regenerated? "
                          "(or is the lock out of date?)"
                          % (_rec_label(rec), how))

    if rec.get("confidence", "placeholder") == "placeholder":
        name = rec.get("name", "")
        if not _SUB_RE.match(name):
            if name in ("I_RESET", "I_NMI", "I_IRQ", "I_COP", "I_BRK", "I_ABORT"):
                pass  # framework vectors keep their names (bank-0 exceptions)
            else:
                issues.append("record %s is `confidence = \"placeholder\"` but `name = "
                              "%r` is not `sub_<6 hex>` for its address+bank; leave "
                              "placeholder names address-derived."
                              % (_rec_label(rec), name))

    return not issues, issues


def _rec_label(rec):
    name = rec.get("name", "<unnamed>")
    pc24 = record_pc24(rec)
    return "%s @ $%06X" % (name, pc24) if pc24 is not None else str(name)


def audit_symbols(doc, overlay, allow_missing_overlay=False):
    """Run the full audit over a symbols doc + overlay manifest doc.

    Returns (failures, checked) where `failures` is a list of `issue` strings and
    `checked` is the number of records examined. When the overlay is missing and
    allow_missing_overlay is False, `jump`/`table` records fail (the audit cannot
    prove their entry fact).
    """
    _, rows = validate_symbols(doc)
    overlay_addrs = overlay_entry_addresses(overlay) if overlay is not None else set()
    failures = []
    checked = 0
    for rec in rows:
        checked += 1
        ok, issues = audit_record(rec, overlay_addrs)
        if not ok:
            failures.extend(issues)
    return failures, checked


def overlay_entry_addresses(manifest_doc):
    """The set of 24-bit addresses with an entry fact in program_manifest.json.

    A symbol address "exists in the program" if it is a root (an analysed entry),
    the key of a node (a compiled block), or the target of a demand edge (called or
    dispatched into by another node). Union of the three is the entry-fact set.
    """
    addrs = set()
    for r in manifest_doc.get("roots", []):
        addrs.add(r["pc24"])
    for n in manifest_doc.get("nodes", {}).values():
        addrs.add(n["key"]["pc24"])
        for d in n.get("demands", []):
            t = d.get("target")
            if isinstance(t, dict):
                addrs.add(t["pc24"])
    return addrs


# --------------------------------------------------------------------------
# Loaders shared by the audit CLI
# --------------------------------------------------------------------------
def load_symbols_doc(path):
    with open(path, "rb") as fh:
        return tomllib.load(fh)


def load_overlay_doc(path):
    with open(path, "rb") as fh:
        return json.load(fh)


# --------------------------------------------------------------------------
# CLI (consumed by tools/gen-lock.sh --print and by hand)
# --------------------------------------------------------------------------
def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--print-lock-values", metavar="SYMBOLS.TOML", type=Path, default=None,
                   help="print `digest <sha>  counts <proven:N/...>` for a symbols.toml, "
                        "the two additive keys tools/gen-lock.sh emits beside emit_counts")
    args = p.parse_args(argv)

    if args.print_lock_values is not None:
        try:
            doc = load_symbols_doc(args.print_lock_values)
        except Exception as exc:
            print("naming-provenance: could not parse %s: %s"
                  % (args.print_lock_values, exc), file=sys.stderr)
            return 2
        # Advisory only, and deliberately so: the lock must not fail because the schema is
        # still growing, but a vocabulary error or a `proven` without evidence must never be
        # silent here. tools/naming_audit.py is where the same records are a hard failure.
        issues, _ = validate_symbols(doc)
        for pc24, problems in sorted(issues.items()):
            for problem in problems:
                print("naming-provenance: %s: %s" % (_fmt_pc(pc24), problem), file=sys.stderr)
        print("digest %s  counts %s" % (symbols_names_digest(doc),
                                        confidence_counts(doc)))
        return 0

    p.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
