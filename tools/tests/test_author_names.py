"""tools/author_names.py naming rules, on synthetic code (no game bytes, no captured ROM).

These tests exercise the five authoring rules (§4 of docs/research/56) on hand-built
authority/manifest/symbols inputs so they run anywhere without a ROM. The real ROM is
never opened here — the tool's own byte scan is exercised against synthetic 65816 code.

The tool under test is loaded by path (same pattern as the other tools/tests/ files); a
small synthetic authority (one bank $C0) and manifest give each rule a positive and a
negative case.
"""
import importlib.util
import json
import pathlib
import re
import sys

import pytest

TOOL = pathlib.Path(__file__).resolve().parents[1] / "author_names.py"


def _load():
    spec = importlib.util.spec_from_file_location("author_names", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AUTH = _load()


# ---- synthetic 65816 bytes (bank $C0) ------------------------------------
# $C0:8000 8D 00 21      STA $2100 (bright)          -- io_write, one store
# $C0:8003 8D 10 21      STA $2110 (bg2vofs)
# $C0:8006 60            RTS
IO_WRITE = [(0x8000, [0x8D, 0x00, 0x21]),
            (0x8003, [0x8D, 0x10, 0x21]),
            (0x8006, [0x60])]

# $C0:8100 AD 37 21      LDA $2137 (slhv)
# $C0:8103 60            RTS
IO_READ = [(0x8100, [0xAD, 0x37, 0x21]),
           (0x8103, [0x60])]

# $C0:8200 20 79 68      JSR $6879 (same bank C0)
# $C0:8203 6B            RTL
CALL_ONLY = [(0x8200, [0x20, 0x79, 0x68]),
             (0x8203, [0x6B])]

# $C0:8300 D0 FE         BNE loop (backward branch only, no register/callee)
# $C0:8302 60            RTS
LOOP_ONLY = [(0x8300, [0xD0, 0xFE]),
             (0x8302, [0x60])]

# $C0:8400 8D 15 21      STA $2115 (vmainc)
# $C0:8403 BD 18 21      LDA $2118,x (vmdatal)
# $C0:8406 60            RTS
IO_MIXED = [(0x8400, [0x8D, 0x15, 0x21]),
            (0x8403, [0xBD, 0x18, 0x21]),
            (0x8406, [0x60])]

# A dispatcher: many distinct register stores + many callees + many branches.
# (the $C00008-$C0000B shape the parent flagged: 92 regs / 1711 branches / 100s callees)
DISPATCH = []
pc = 0x8600
for r in (0x2100, 0x2101, 0x2105, 0x2107, 0x2110, 0x2115, 0x2116, 0x2118):
    DISPATCH.append((pc, [0x8D, r & 0xFF, r >> 8]))
    pc += 3
for i in range(4):
    DISPATCH.append((pc, [0x20, (0x58 + i) & 0xFF, 0x00]))   # JSR $5800+
    pc += 3
for i in range(6):
    DISPATCH.append((pc, [0xD0, 0xFE]))                      # branches
    pc += 2
DISPATCH.append((pc, [0x60]))


def _authority(rows):
    """Build a synthetic authority JSON from a flat [(pc24, bytes)] list."""
    ins = []
    for pc, b in rows:
        ins.append({"pc24": "0x%06X" % pc, "bytes": "".join("%02x" % x for x in b),
                    "source": "synthetic:test"})
    return {"schema": "test", "instructions": ins,
            "data_regions": [], "unknown_source_spans": [], "provenance": {}}


def _manifest(entries):
    """entries: {pc24: {"m":, "x":, "min":, "max":, "count":}} -> nodes dict."""
    nodes = {}
    for pc, e in entries.items():
        key = {"m": e["m"], "pc24": pc, "x": e["x"]}
        nodes["%06X:M%dX%d" % (pc, e["m"], e["x"])] = {
            "key": key, "min_pc24": e["min"], "max_pc24": e["max"],
            "instruction_count": e["count"], "digest": "native",
            "disposition": "aot_eligible", "demands": [], "reasons": []}
    return {"nodes": nodes, "roots": [], "exit_modes": {}, "exit_mode_sets": {},
            "format_version": 3}


def _symbols(entries):
    """{pc24: {"bank":, "addr":, "entry_m":, "entry_x":, "emit":}} -> symbols.toml text."""
    return "\n".join(
        '[[func]]\nname = "sub_%06X"\naddr = "%04x"\nbank = 0xc0\nemit = %s\nentry_m = %d\nentry_x = %d\n'
        % (pc, pc & 0xFFFF, "true" if e.get("emit", True) else "false",
           e["entry_m"], e["entry_x"])
        for pc, e in entries.items()) + "\n"


def _run(bank, blocks, entries, symbols, dbg_words=None, notes=None, **kw):
    """Run the tool's authoring core against synthetic inputs and return (records, rejected).

    Entries/symbols/rows are given in raw bank-relative addresses (0x8000 etc.); the
    helper places them in bank $C0. Records/rejected are keyed by the raw address too
    (& 0xFFFF) so a test can assert on 0x8000, matching how it declared the routine.
    """
    c0 = 0xC0 << 16
    rows = [(c0 | pc, bytes(b)) for pc, b in blocks]
    auth = _authority(rows)
    manifest = _manifest({(c0 | pc): dict(e, min=c0 | e["min"], max=c0 | e["max"])
                          for pc, e in entries.items()})
    sym_txt = _symbols({(c0 | pc): e for pc, e in symbols.items()})
    import tempfile, tomllib
    with tempfile.TemporaryDirectory() as td:
        td = pathlib.Path(td)
        a_path, s_path, m_path = td / "auth.json", td / "symbols.toml", td / "m.json"
        a_path.write_text(json.dumps(auth))
        s_path.write_text(sym_txt)
        m_path.write_text(json.dumps(manifest))
        dbg = td / "empty.dbg"
        dbg.write_text("")
        notes_path = td / "empty.asm"
        notes_path.write_text("")
        mod = AUTH
        b, src, all_starts = mod.load_authority(a_path)
        starts = sorted(all_starts)
        nodes, roots = mod.load_manifest(m_path)
        syms = mod.load_symbols(s_path)
        entries_by_pc = {}
        for k, n in nodes.items():
            entries_by_pc.setdefault(n["key"]["pc24"], []).append(n)
        dw = {w.lower() for w in (dbg_words or set())}
        nw = {w.lower() for w in (notes or set())}
        records, rejected = [], {}
        for entry_pc in sorted(entries_by_pc):
            if (entry_pc >> 16) & 0xFF != 0xC0:
                continue
            rec = auth_one_(mod, entry_pc, entries_by_pc[entry_pc], b, starts,
                            syms.get(entry_pc), kw.get("capture", {}))
            raw = entry_pc & 0xFFFF
            if rec is None:
                rejected[raw] = "not nameable"
                continue
            stem = rec["name"].split("_$")[0]
            tokens = [t for t in stem.split("_") if not re.fullmatch(r"[0-9a-f]{6}", t)]
            reason = mod.validate(rec["name"], tokens, dw, nw, rec["shape"])
            if reason:
                rejected[raw] = reason
                continue
            records.append(rec)
        return records, rejected


def auth_one_(mod, entry_pc, nodes_at, b, starts, sym, capture):
    # vendor of author_one that tolerates the in-test manifest grouping
    return mod.author_one(entry_pc, nodes_at, b, starts, sym, sym, capture)


def _entry(lo, hi, m=1, x=0, count=3):
    return {"m": m, "x": x, "min": lo, "max": hi, "count": count}


# ---- the five rules ------------------------------------------------------
def test_io_write_shape_and_register_word():
    """An abs store to $2100 authors a store_ name carrying the register word."""
    entries = {0x8000: _entry(0x8000, 0x8006, count=3)}
    syms = {0x8000: {"entry_m": 1, "entry_x": 0}}
    records, _ = _run(0xC0, IO_WRITE, entries, syms)
    assert len(records) == 1
    n = records[0]
    assert n["shape"] == "io_write"
    assert n["registers"] == ["2100", "2110"]
    assert "store_" in n["name"] and "_bright_" in n["name"]
    assert n["name"].endswith("_$c08000")
    # the address suffix never collides with a .dbg label shape
    assert re.search(r"_\$[0-9a-f]{6}$", n["name"])


def test_io_read_shape():
    records, _ = _run(0xC0, IO_READ, {0x8100: _entry(0x8100, 0x8103, count=2)},
                      {0x8100: {"entry_m": 1, "entry_x": 0}})
    assert records and records[0]["shape"] == "io_read"
    assert "_slhv_" in records[0]["name"]


def test_call_only_names_from_callee_address():
    records, _ = _run(0xC0, CALL_ONLY, {0x8200: _entry(0x8200, 0x8203, count=2)},
                      {0x8200: {"entry_m": 1, "entry_x": 0}})
    assert records and records[0]["shape"] == "call_only"
    assert records[0]["name"].startswith("call_to_c06879_$")
    assert records[0]["calls"] == ["C06879"]


def test_io_mixed_gets_store_load():
    records, _ = _run(0xC0, IO_MIXED, {0x8400: _entry(0x8400, 0x8406, count=3)},
                      {0x8400: {"entry_m": 1, "entry_x": 0}})
    assert records and records[0]["shape"] == "io_mixed"
    assert records[0]["name"].startswith("store_load_")


def test_loop_only_is_not_named_R5():
    """A branch-only routine has no honest non-colliding verb -> no name (R5)."""
    records, rejected = _run(0xC0, LOOP_ONLY, {0x8300: _entry(0x8300, 0x8302, count=2)},
                             {0x8300: {"entry_m": 1, "entry_x": 0}})
    assert records == []
    assert 0x8300 in rejected


def test_not_in_symbols_toml_is_not_named():
    """An entry with byte evidence but no committed [[func]] gets no name."""
    records, rejected = _run(0xC0, IO_WRITE, {0x8000: _entry(0x8000, 0x8006, count=3)}, {})
    assert records == []
    assert 0x8000 in rejected


def test_r4_rejects_a_gpl_word_in_the_name():
    """If a register word is (hypothetically) a GPL label, the name is rejected."""
    # Give $2110 the word 'bg2vofs'; make 'bg2vofs' a 'GPL' word to force R4.
    records, rejected = _run(0xC0, IO_WRITE, {0x8000: _entry(0x8000, 0x8006, count=3)},
                             {0x8000: {"entry_m": 1, "entry_x": 0}},
                             dbg_words={"bg2vofs"})
    assert records == []
    assert any("R4" in v for v in rejected.values())


def test_generic_verb_not_enough():
    """A name must NOT be a single generic verb; the address suffix is required."""
    # the tool always appends _$hex, so construct the worst case manually
    n = AUTH.build_name("call_only", {}, [0xC06879], 0xC00000)
    assert n.endswith("_$c00000")
    stem = n.split("_$")[0]
    assert stem.lower() not in AUTH.GENERIC  # 'call' alone would fail R3


def test_evidence_line_carries_the_derivation():
    records, _ = _run(0xC0, IO_WRITE, {0x8000: _entry(0x8000, 0x8006, count=3)},
                      {0x8000: {"entry_m": 1, "entry_x": 0}})
    ev = records[0]["evidence"]
    assert "shape=io_write" in ev
    assert "regs=2100:w" in ev and "2110:w" in ev
    # the evidence is a literal reproduction of the name, not a reference to a label
    assert "menu" not in ev.lower() and "waitvblank" not in ev.lower()


def test_dispatcher_is_not_named_by_minority_shape():
    """A routine reaching many registers/callees/branches is a dispatcher/init; it must
    NOT be named after 2 of its registers (the $C00008 defect). It earns no name."""
    lo, hi = DISPATCH[0][0], DISPATCH[-1][0]
    entries = {0x8600: {"m": 1, "x": 0, "min": lo, "max": hi,
                        "count": len(DISPATCH)}}
    records, rejected = _run(0xC0, DISPATCH, entries,
                             {0x8600: {"entry_m": 1, "entry_x": 0}})
    assert records == []
    assert 0x8600 in rejected          # dispatcher earns no minority-shape name


def test_emitted_toml_is_type_consistent():
    """Every register in the emitted TOML is a quoted uppercase-hex string; no mixed
    numeric/string arrays (TOML rejects them). Calls the same."""
    records, _ = _run(0xC0, IO_WRITE, {0x8000: _entry(0x8000, 0x8006, count=3)},
                      {0x8000: {"entry_m": 1, "entry_x": 0}})
    import tempfile, pathlib, tomllib
    with tempfile.TemporaryDirectory() as td:
        out = pathlib.Path(td) / "staged.toml"
        AUTH.emit_toml(records, out)
        doc = tomllib.loads(out.read_text())          # must parse as valid TOML
        reg = doc["name"][0]["registers"]
        assert isinstance(reg, list) and len(reg) >= 2
        assert all(isinstance(x, str) and x == x.upper() and not x.startswith("0x")
                   for x in reg), reg
        calls = doc["name"][0]["calls"]
        assert all(isinstance(x, str) for x in calls)


def test_emit_uses_the_gate_invisible_name_channel():
    """The staged file is [[name]] records (names.toml format), never `symbol`/`func`."""
    records, _ = _run(0xC0, IO_WRITE, {0x8000: _entry(0x8000, 0x8006, count=3)},
                      {0x8000: {"entry_m": 1, "entry_x": 0}})
    import tempfile, pathlib, tomllib
    with tempfile.TemporaryDirectory() as td:
        out = pathlib.Path(td) / "staged.toml"
        AUTH.emit_toml(records, out, with_lines=True)
        text = out.read_text()
        assert "[[name]]" in text and 'name = "store_' in text
        assert any(l.startswith("[[name]]") for l in text.splitlines())
        assert not any(l.startswith(("symbol ", "func ")) for l in text.splitlines())
        # the emitted file must be valid TOML
        tomllib.loads(text)
        handles = AUTH.emit_toml(records, pathlib.Path(td) / "x.toml", with_lines=True)
        assert handles == len(records)
