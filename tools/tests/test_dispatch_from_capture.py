"""tools/dispatch_from_capture.py: add-only merge, the sections after the block survive,
and a committed site's fallbacks to pointers outside its list extend it."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import dispatch_from_capture as dfc  # noqa: E402


def capture(tmp, rows):
    d = tmp / "cov" / "game"
    d.mkdir(parents=True)
    (d / "cap_s1.json").write_text(json.dumps({"checkpoint_complete": True, "discoveries": rows}))
    return str(tmp / "cov")


def row(kind, site, target, hits):
    return {"site_kind": kind, "fallback_reason": "missing_entry", "site_pc24": f"0x{site:06X}",
            "target_pc24": f"0x{target:06X}", "observed_hits": hits, "completed_hits": 0,
            "yielded_hits": 0, "bail_hits": 0}


CFG = """bank = c3

{begin}
# $1203 observed transfers: C307B8=committed C307FF=committed
indirect_dispatch 1203 2 ptrtail targets:c307b8,c307ff
{end}

func sub_C301BA 01ba entry_mx:1,0
exit_mx_variant c3620b 1 0 1 0
""".format(begin=dfc.BEGIN, end=dfc.END)


def directive(text, site16):
    for line in text.splitlines():
        p = line.split()
        if p[:2] == ["indirect_dispatch", site16]:
            return p[-1][len("targets:"):].split(",")
    return None


def test_outside_target_extends_committed_site_and_tail_survives(tmp_path):
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    (cfg / "bankc3.cfg").write_text(CFG)
    cov = capture(tmp_path, [row("indirect_dispatch", 0xC31203, 0xC38183, 0),
                             row("indirect_dispatch", 0xC382E2, 0xC382E2, 0)])
    # yielded hits count too (the dispatch fell back and the run ended in it)
    data = json.loads(open(os.path.join(cov, "game", "cap_s1.json")).read())
    data["discoveries"][0]["yielded_hits"] = 7
    open(os.path.join(cov, "game", "cap_s1.json"), "w").write(json.dumps(data))
    assert dfc.main(["x", cov, str(cfg)]) == 0
    text = (cfg / "bankc3.cfg").read_text()
    assert directive(text, "1203") == ["c307b8", "c307ff", "c38183"]
    assert "C38183=7" in text
    # a self-dispatch (site == target) is not a table target
    assert directive(text, "82e2") is None
    # everything after the block is kept
    assert "func sub_C301BA 01ba entry_mx:1,0" in text
    assert "exit_mx_variant c3620b 1 0 1 0" in text
    assert text.index(dfc.END) < text.index("func sub_C301BA")


def test_outside_target_of_uncommitted_site_is_ignored(tmp_path):
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    (cfg / "bankc3.cfg").write_text(CFG)
    before = (cfg / "bankc3.cfg").read_text()
    cov = capture(tmp_path, [row("indirect_dispatch", 0xC34000, 0xC34100, 5)])
    assert dfc.main(["x", cov, str(cfg)]) == 0
    assert (cfg / "bankc3.cfg").read_text() == before


def test_goto_gap_site_still_emitted_and_tail_survives(tmp_path):
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    (cfg / "bankc3.cfg").write_text(CFG)
    cov = capture(tmp_path, [row("goto_gap", 0xC38184, 0xC3819C, 3),
                             row("goto_gap", 0xC38184, 0xC381B0, 9)])
    assert dfc.main(["x", cov, str(cfg)]) == 0
    text = (cfg / "bankc3.cfg").read_text()
    assert directive(text, "8184") == ["c3819c", "c381b0"]
    assert directive(text, "1203") == ["c307b8", "c307ff"]
    assert "exit_mx_variant c3620b 1 0 1 0" in text
