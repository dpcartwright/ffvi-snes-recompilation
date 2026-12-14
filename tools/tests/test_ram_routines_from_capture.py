"""tools/ram_routines_from_capture.py on a synthetic capture (no game bytes).

Covers what the c9pk1 landing relied on: a jump out of a snapshot yields a derived entry, a committed body
wins over a fresh capture of the same entry, hand-written directives after the generated block survive,
and a second run over its own output is byte-identical.
"""
import importlib.util
import json
import pathlib
import subprocess
import sys

TOOL = pathlib.Path(__file__).resolve().parents[1] / "ram_routines_from_capture.py"


def _load():
    spec = importlib.util.spec_from_file_location("rrfc", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# $7E:1000: JSR $1010 ; JMP $1020   (the JMP target has no tracked entry)
# $7E:1010: LDA #$01 ; RTS
# $7E:1020: LDA #$02 ; RTS          (only reachable through the JMP)
WINDOW = bytes([0x20, 0x10, 0x10, 0x4C, 0x20, 0x10] + [0xEA] * 10 +
               [0xA9, 0x01, 0x60] + [0xEA] * 13 + [0xA9, 0x02, 0x60])


def _capture(tmp_path):
    def cost(pc, mx="M1X0"):
        return {"record_kind": "instruction", "target_pc24": f"0x7E{pc:04X}", "entry_mx": mx,
                "guest_cycles": 10}
    rec = {"checkpoint_complete": True,
           "ram_routines": [
               {"entry_pc24": "0x7E1000", "entry_mx": "M1X0", "bytes": WINDOW.hex(), "hits": 5,
                "first_caller": "0xC00010"},
               {"entry_pc24": "0x7E1010", "entry_mx": "M1X0", "bytes": WINDOW[0x10:].hex(), "hits": 9,
                "first_caller": "0x7E1000"}],
           "costs": [cost(0x1000), cost(0x1003), cost(0x1010), cost(0x1012), cost(0x1020),
                     cost(0x1022)]}
    d = tmp_path / "cov" / "finalfantasyiii"
    d.mkdir(parents=True)
    (d / "a.json").write_text(json.dumps(rec))
    return d


def _run(cov, cfg):
    r = subprocess.run([sys.executable, str(TOOL), str(cov), str(cfg)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def test_derived_jump_target(tmp_path):
    mod = _load()
    blobs, executed, _n, widths = mod.collect(str(_capture(tmp_path)))
    out = []
    for b in blobs.values():
        got = mod.extent(b, executed[0x7E])
        out.append((b,) + got)
    derived = mod.derived_targets(out, blobs, executed, widths)
    assert [(d["entry"], d["mx"], n) for d, n, _k, _pc in derived] == [(0x7E1020, "M1X0", 3)]
    assert derived[0][0]["bytes"][:3] == bytes([0xA9, 0x02, 0x60])


def test_committed_wins_tail_survives_and_idempotent(tmp_path):
    cov = _capture(tmp_path)
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    (cfg / "bank7e.cfg").write_text(
        "bank = 7e\n\n"
        "# >>> BEGIN capture ram_routines (tools/ram_routines_from_capture.py — do not edit)\n"
        "# $1010 M1X0 committed by hand\n"
        "ram_routine 7e1010 M1X0 a90160\n"
        "# <<< END capture ram_routines\n\n"
        "# hand-written\n"
        "exit_mx_variant 7e1010 1 0 1 0\n")
    _run(cov, cfg)
    first = (cfg / "bank7e.cfg").read_text()
    lines = [l for l in first.splitlines() if l.startswith("ram_routine")]
    assert lines[0] == "ram_routine 7e1010 M1X0 a90160"          # committed body, first, unchanged
    assert "# $1010 M1X0 committed by hand" in first              # its comment kept
    assert any(l.startswith("ram_routine 7e1000 ") for l in lines)
    assert "ram_routine 7e1020 M1X0 a90260" in lines              # derived from the JMP
    assert first.rstrip().endswith("exit_mx_variant 7e1010 1 0 1 0")
    _run(cov, cfg)
    assert (cfg / "bank7e.cfg").read_text() == first


def test_most_entered_width_wins(tmp_path):
    """One entry seen at two widths (an interrupt handler arrives with whatever widths it interrupted):
    the body is declared at the width the corpus enters most, not the last one ranked."""
    body = bytes([0x08, 0xC2, 0x30, 0x28, 0x40])                  # PHP ; REP #$30 ; PLP ; RTI
    rows = [{"entry_pc24": "0x7E2000", "entry_mx": mx, "bytes": body.hex(), "hits": hits,
             "first_caller": "0x001500"} for mx, hits in (("M1X0", 500), ("M1X1", 2))]
    costs = [{"record_kind": "instruction", "target_pc24": f"0x7E{pc:04X}", "entry_mx": "M1X0",
              "guest_cycles": 10} for pc in (0x2000, 0x2001, 0x2003, 0x2004)]
    d = tmp_path / "cov" / "finalfantasyiii"
    d.mkdir(parents=True)
    (d / "a.json").write_text(json.dumps({"checkpoint_complete": True, "ram_routines": rows,
                                          "costs": costs}))
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    _run(d, cfg)
    lines = [l for l in (cfg / "bank7e.cfg").read_text().splitlines() if l.startswith("ram_routine")]
    assert lines == ["ram_routine 7e2000 M1X0 08c2302840"]
