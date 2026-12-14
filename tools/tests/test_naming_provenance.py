"""Provenance schema + name<->program audit for symbol names (A15/A16/A29).

These exercise tools/naming_provenance.py on synthetic symbols.toml and
program_manifest.json documents (no game bytes, no captured ROM), covering:

  - the closed vocabularies (`how`/`confidence`/`kind`): an unknown value is an ERROR,
  - `confidence = "proven"` REQUIRES at least one non-empty `evidence` token,
  - `placeholder` is the default and needs none,
  - the confidence counts string `proven:N/indicated:N/tentative:N/placeholder:N`,
  - the symbol-names digest (sha256, over non-placeholder records),
  - the name<->program audit: `how ∈ {jump, table}` needs an overlay entry fact,
    and every `placeholder` name must be `sub_<6 hex>` for its address+bank,
  - one MUST-fail case per rule (the audit reports it and a caller exits nonzero).

The module under test is loaded by path (same pattern as the other tools/tests/ files).
"""
import importlib.util
import pathlib

import pytest

TOOL = pathlib.Path(__file__).resolve().parents[1] / "naming_provenance.py"


def _load():
    spec = importlib.util.spec_from_file_location("naming_provenance", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


NP = _load()


# --------------------------------------------------------------------------
# Synthetic fixtures
# --------------------------------------------------------------------------
def _rec(pc24, name=None, how=None, confidence=None, evidence=None, kind=None, bank=None,
         addr=None):
    """A [[func]] record dict. pc24 is the int address; name/addr/bank derive unless given."""
    if bank is None:
        bank = (pc24 >> 16) & 0xFF
    if addr is None:
        addr = pc24 & 0xFFFF
    if name is None:
        name = "sub_%06X" % pc24
    r = {"name": name, "addr": "%04x" % (addr & 0xFFFF), "bank": bank, "emit": True}
    if how is not None:
        r["how"] = how
    if confidence is not None:
        r["confidence"] = confidence
    if evidence is not None:
        r["evidence"] = evidence
    if kind is not None:
        r["kind"] = kind
    return r


def _doc(recs):
    """A symbols.toml-parsed doc dict holding the given [[func]] records."""
    return {"func": recs}


def _overlay(roots=None, nodes=None, demands=None):
    """A program_manifest.json-parsed doc with roots/nodes/demands."""
    roots = roots or []
    nodes = nodes or {}
    for n in nodes.values():
        n.setdefault("demands", [])
    if demands:
        for pc24, kind in demands:
            tgt = {"m": 1, "pc24": pc24, "x": 0}
            target = next(iter(nodes.values()), None)
            if target is None:
                target = {"key": {"m": 1, "pc24": 0x000000, "x": 0}, "demands": []}
                nodes["000000:M1X0"] = target
            target["demands"].append({"kind": kind, "resolution": "aot_exact",
                                      "site_pc24": 0, "target": tgt})
    return {"nodes": nodes, "roots": roots, "exit_modes": {}, "exit_mode_sets": {},
            "format_version": 3}


# --------------------------------------------------------------------------
# Closed vocabularies + proven-requires-evidence
# --------------------------------------------------------------------------
def test_unknown_how_is_an_error():
    rec = _rec(0xC00000, how="story", confidence="proven", evidence=["t2:1"])
    issues = NP.record_issues(rec)
    assert any("unknown `how" in i for i in issues)


def test_unknown_confidence_is_an_error():
    rec = _rec(0xC00000, confidence="known")
    issues = NP.record_issues(rec)
    assert any("unknown `confidence" in i for i in issues)


def test_unknown_kind_is_an_error():
    rec = _rec(0xC00000, kind="weird")
    issues = NP.record_issues(rec)
    assert any("unknown `kind" in i for i in issues)


def test_proven_without_evidence_is_an_error():
    rec = _rec(0xC00000, confidence="proven")           # no evidence token
    issues = NP.record_issues(rec)
    assert any('"proven"' in i and "evidence" in i for i in issues)


def test_proven_with_empty_evidence_still_an_error():
    rec = _rec(0xC00000, confidence="proven", evidence=[""])
    issues = NP.record_issues(rec)
    assert any('"proven"' in i and "evidence" in i for i in issues)


def test_proven_with_evidence_passes():
    rec = _rec(0xC00000, confidence="proven", evidence=["t2:2026-12-10:c9pk14"])
    assert NP.record_issues(rec) == []


def test_placeholder_needs_no_evidence():
    rec = _rec(0xC00000, confidence="placeholder")      # default
    assert NP.record_issues(rec) == []
    rec2 = _rec(0xC00001, confidence="indicated")       # non-proven, non-placeholder
    assert NP.record_issues(rec2) == []


def test_placeholder_is_the_default():
    rec = _rec(0xC00000)                                # no confidence key at all
    assert rec.get("confidence", "placeholder") == "placeholder"
    assert NP.record_issues(rec) == []


def test_validate_all_closed_values_pass():
    for how in NP.HOW:
        for conf in NP.CONFIDENCE:
            rec = _rec(0xC00000, how=how, confidence=conf,
                       evidence=["e1"] if conf == "proven" else None)
            assert NP.record_issues(rec) == [], "%s/%s" % (how, conf)


# --------------------------------------------------------------------------
# Confidence counts
# --------------------------------------------------------------------------
def test_confidence_counts_order_and_defaults():
    doc = _doc([_rec(0xC10000, how="capture", confidence="proven", evidence=["e"]),
                _rec(0xC10001, how="capture", confidence="indicated"),
                _rec(0xC10002, how="capture", confidence="tentative"),
                _rec(0xC10003)])                          # placeholder (default)
    assert NP.confidence_counts(doc) == "proven:1/indicated:1/tentative:1/placeholder:1"


def test_confidence_counts_reports_missing_as_placeholder():
    doc = _doc([_rec(0xC00000), _rec(0xC00001), _rec(0xC00002, confidence="placeholder")])
    assert NP.confidence_counts(doc) == "proven:0/indicated:0/tentative:0/placeholder:3"


def test_symbol_names_digest_changes_when_a_name_changes():
    base = _doc([_rec(0xC00000, name="sub_C00000", confidence="proven",
                     evidence=["e"], how="capture")])
    renamed = _doc([_rec(0xC00000, name="MenuDecide", confidence="proven",
                         evidence=["e"], how="capture")])
    assert NP.symbols_names_digest(base) != NP.symbols_names_digest(renamed)


def test_symbol_names_digest_ignores_placeholders():
    ph = _doc([_rec(0xC10000), _rec(0xC10001)])
    only_one_ph = _doc([_rec(0xC10000)])
    # placeholders carry no name info -> the digest stays the empty-hash for both
    assert NP.symbols_names_digest(ph) == NP.symbols_names_digest(only_one_ph)
    assert NP.symbols_names_digest(ph) == \
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def test_gen_lock_values_roundtrip():
    doc = _doc([_rec(0xC00000, name="MenuStart", confidence="proven", evidence=["e"],
                     how="capture")])
    digest = NP.symbols_names_digest(doc)
    counts = NP.confidence_counts(doc)
    assert "digest %s  counts %s" % (digest, counts) == \
        "digest %s  counts proven:1/indicated:0/tentative:0/placeholder:0" % digest


# --------------------------------------------------------------------------
# Name<->program audit
# --------------------------------------------------------------------------
def test_jump_record_with_entry_fact_passes():
    rec = _rec(0xC00000, how="jump")
    overlay = _overlay(roots=[{"m": 1, "pc24": 0xC00000, "x": 1}])
    ok, issues = NP.audit_record(rec, NP.overlay_entry_addresses(overlay))
    assert ok and issues == []


def test_jump_record_with_demand_target_entry_fact_passes():
    rec = _rec(0xC00000, how="jump")
    overlay = _overlay(demands=[(0xC00000, "static_dispatch")])
    ok, issues = NP.audit_record(rec, NP.overlay_entry_addresses(overlay))
    assert ok and issues == []


def test_table_record_with_node_key_entry_fact_passes():
    rec = _rec(0xC00000, how="table")
    overlay = _overlay(nodes={"C00000:M1X0": {"key": {"m": 1, "pc24": 0xC00000, "x": 0}}})
    ok, issues = NP.audit_record(rec, NP.overlay_entry_addresses(overlay))
    assert ok and issues == []


def test_jump_record_without_entry_fact_must_fail():
    """MUST-fail case: `how = "jump"` with no overlay entry fact at that address."""
    rec = _rec(0xC09999, how="jump")
    overlay = _overlay()                                  # empty program
    ok, issues = NP.audit_record(rec, NP.overlay_entry_addresses(overlay))
    assert not ok
    assert any("no entry fact" in i for i in issues)
    assert "were they renamed" in issues[0]               # OoT sentence pattern


def test_placeholder_name_must_match_sub_hex():
    ok, issues = NP.audit_record(_rec(0xC00000, confidence="placeholder"),
                                 NP.overlay_entry_addresses(_overlay()))
    assert ok and issues == []


def test_placeholder_with_human_name_must_fail():
    """MUST-fail case: placeholder but a human (non-sub_) name."""
    rec = _rec(0xC00000, name="MenuDecide", confidence="placeholder")
    ok, issues = NP.audit_record(rec, NP.overlay_entry_addresses(_overlay()))
    assert not ok
    assert any('placeholder' in i and "not `sub_" in i for i in issues)


def test_vector_placeholder_names_are_excepted():
    # I_RESET / I_NMI are the two committed non-sub_ names (bank 0), as check-no-rom.sh allows
    for name in ("I_RESET", "I_NMI"):
        rec = _rec(0x00FF00, name=name, confidence="placeholder", bank=0, addr=0xFF00)
        ok, issues = NP.audit_record(rec, NP.overlay_entry_addresses(_overlay()))
        assert ok, issues


def test_audit_reports_proven_without_evidence():
    doc = _doc([_rec(0xC00000, name="sub_C00000", confidence="proven")])
    failures, checked = NP.audit_symbols(doc, _overlay())
    assert checked == 1
    assert any('"proven"' in f and "evidence" in f for f in failures)


def test_audit_full_pass_on_committed_shape():
    """The committed symbols.toml shape (all sub_ placeholders) audits clean."""
    doc = _doc([_rec(0xC00000), _rec(0xC00001), _rec(0xC20000, how="jump")])
    overlay = _overlay(roots=[{"m": 1, "pc24": 0xC20000, "x": 1}])
    failures, checked = NP.audit_symbols(doc, overlay)
    assert failures == [] and checked == 3


# --------------------------------------------------------------------------
# CLI: --print-lock-values — advisory warning, never a lock failure
# --------------------------------------------------------------------------
def test_cli_warns_on_stderr_but_still_succeeds(tmp_path, capsys):
    """A vocabulary error or `proven` without evidence must be LOUD here but not fatal:
    tools/gen-lock.sh --print has to keep emitting the lock while the schema grows, and
    the hard failure lives in tools/naming_audit.py."""
    bad = tmp_path / "symbols.toml"
    bad.write_text(
        "[[func]]\n"
        'name = "sub_123456"\n'
        'addr = "123456"\n'
        "bank = 0xc1\n"
        'confidence = "proven"\n'
    )
    rc = NP.main(["--print-lock-values", str(bad)])
    out, err = capsys.readouterr()
    assert rc == 0, "the lock must not fail just because a new key or rule appeared"
    assert out.startswith("digest ") and "counts proven:1" in out
    assert "evidence" in err and "naming-provenance:" in err


def test_cli_is_silent_on_a_valid_file(tmp_path, capsys):
    good = tmp_path / "symbols.toml"
    good.write_text(
        "[[func]]\n"
        'name = "MenuStart"\n'
        'addr = "123456"\n'
        "bank = 0xc1\n"
        'how = "capture"\n'
        'confidence = "proven"\n'
        'evidence = ["tier2:x"]\n'
    )
    assert NP.main(["--print-lock-values", str(good)]) == 0
    out, err = capsys.readouterr()
    assert err == ""
    assert "counts proven:1" in out
