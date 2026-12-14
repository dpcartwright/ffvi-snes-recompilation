"""tools/add_dispatches.py table extents, on synthetic code (no game bytes).

A pointer table is read until its data region ends, a target is not an instruction start, or
(given the ca65 debug file) the next named label: adjacent tables share one data region, so
without the label bound a table runs on into the next (FF III's AICmdTbl into AICmdSizeTbl).
"""
import importlib.util
import json
import pathlib

TOOL = pathlib.Path(__file__).resolve().parents[1] / "add_dispatches.py"


def _load():
    spec = importlib.util.spec_from_file_location("add_dispatches", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _fixture(tmp_path):
    # $C0:8000 JMP ($9000,X); handlers at $8100, $8200, $8300 (RTS); one data region
    # $9000-$9008 holding two tables: Tbl ($8100, $8200) and NextTbl ($8300, $8100).
    rom = bytearray(0x10000)
    rom[0x9000:0x9008] = bytes([0x00, 0x81, 0x00, 0x82, 0x00, 0x83, 0x00, 0x81])
    insns = [{"pc24": "0xC08000", "bytes": "7c0090"}] + \
        [{"pc24": f"0xC0{h:04X}", "bytes": "60"} for h in (0x8100, 0x8200, 0x8300)]
    auth = tmp_path / "auth.json"
    auth.write_text(json.dumps({"instructions": insns,
                                "data_regions": [{"start_pc24": "0xC09000", "end_pc24": "0xC09008"}]}))
    (tmp_path / "rom.sfc").write_bytes(bytes(rom))
    dbg = tmp_path / "rom.dbg"
    dbg.write_text(
        'sym\tid=1,name="Tbl",addrsize=absolute,scope=0,def=1,val=0xC09000,seg=1,type=lab\n'
        'sym\tid=2,name="@9002",addrsize=absolute,size=2,parent=1,def=2,val=0xC09002,seg=1,type=lab\n'
        'sym\tid=3,name="NextTbl",addrsize=absolute,scope=0,def=3,val=0xC09004,seg=1,type=lab\n')
    return auth, tmp_path / "rom.sfc", dbg


def _targets(out):
    (d,) = json.loads(out.read_text())["dispatches"]
    return d["targets"]


def test_without_labels_the_table_runs_to_the_region_end(tmp_path):
    auth, rom, _ = _fixture(tmp_path)
    out = tmp_path / "out.json"
    _load().main(str(auth), str(rom), str(out))
    assert _targets(out) == ["0xC08100", "0xC08200", "0xC08300", "0xC08100"]


def test_named_label_ends_the_table_local_label_does_not(tmp_path):
    auth, rom, dbg = _fixture(tmp_path)
    out = tmp_path / "out.json"
    _load().main(str(auth), str(rom), str(out), str(dbg))
    assert _targets(out) == ["0xC08100", "0xC08200"]
