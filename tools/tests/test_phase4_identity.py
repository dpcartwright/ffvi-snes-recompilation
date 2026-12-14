"""Phase 4.1 identity bridges: authority→layout, and the descriptor that names the second cartridge.

These live in the project, not in the pinned framework checkout: they exercise `tools/` here. The
framework is consumed at a SHA (`external.pins`), so a test of our own code must not be smuggled
into it. Every fixture is synthetic — the real ROM is never opened — and the strongest assertions
compare against the framework's own functions (`export_layout`, `emit_module_descriptor`) rather
than restating their output, so if the contract moves the test says so instead of agreeing with a
guess.

Gate:  python3 -m pytest tools/tests -q
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
sys.path.insert(0, str(ROOT / "port" / "snesrecomp" / "recompiler"))
sys.path.insert(0, str(ROOT / "port" / "snesrecomp" / "tools"))
sys.path.insert(0, str(TOOLS))

import disassembly_layout  # noqa: E402  (the consumer of authority_to_layout's output)
from v2 import program_emit  # noqa: E402  (the emitter hack_module_descriptor defers to)
import authority_to_layout  # noqa: E402

IMAGE_SIZE = 4096


@pytest.fixture()
def image(tmp_path):
    """A synthetic image: deterministic, non-ROM, big enough to prove streaming and digesting."""
    p = tmp_path / "patched.sfc"
    p.write_bytes(bytes(range(256)) * (IMAGE_SIZE // 256))
    return p


@pytest.fixture()
def authority(tmp_path):
    """A minimal authority-v1 document in the shape the real ones use."""
    doc = {
        "schema": "snesrecomp disassembly authority v1",
        "rom_sha256": hashlib.sha256(b"fixture").hexdigest(),
        "provenance": {"source": "test"},
        "instructions": [
            {"pc24": "0xC00010", "bytes": "A900"},
            {"pc24": "0xC00012", "bytes": "60"},
            {"pc24": "0xC10A00", "bytes": "20 00 00".replace(" ", "")},
        ],
        "data_regions": [{"start_pc24": "0xC08000", "end_pc24": "0xC08100"}],
        "entries": [{"pc24": "0xC00010", "name": "entry"}],
        "dispatches": [],
    }
    p = tmp_path / "authority.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    return doc, p


def run(tool, *args):
    """Run a tools/ script as a CLI, so the tested contract is the one operators use."""
    proc = subprocess.run([sys.executable, str(TOOLS / tool), *[str(a) for a in args]],
                          capture_output=True, text=True)
    assert proc.returncode == 0, f"{tool} failed: {proc.stderr}"
    return proc.stdout


def run_fail(tool, *args):
    proc = subprocess.run([sys.executable, str(TOOLS / tool), *[str(a) for a in args]],
                          capture_output=True, text=True)
    assert proc.returncode != 0, f"{tool} unexpectedly succeeded: {proc.stdout}"
    return proc.stderr


# ── authority_to_layout ────────────────────────────────────────────────────────────────────────

def test_layout_matches_the_frameworks_own_export(authority):
    """The bridge must produce what `disassembly_layout` would have produced, byte for byte."""
    doc, _ = authority
    assert authority_to_layout.to_layout(doc) == disassembly_layout.export_layout(doc)


def test_layout_carries_the_identity_the_ingest_checks(authority):
    """`configured_authority` refuses a digest mismatch before anything else, so the sha must pass
    through unchanged — a layout that silently re-hashes would be rejected downstream."""
    doc, _ = authority
    layout = authority_to_layout.to_layout(doc)
    assert layout["schema"] == disassembly_layout.SCHEMA
    assert layout["rom_sha256"] == doc["rom_sha256"]


def test_layout_instructs_the_decoder_with_lengths_not_bytes(authority):
    """Instructions become [pc, length] pairs: no ROM bytes enter the layout."""
    doc, _ = authority
    layout = authority_to_layout.to_layout(doc)
    assert [list(p) for p in layout["instructions"]] == [
        ["0xC00010", 2], ["0xC00012", 1], ["0xC10A00", 3]]
    # Lengths travel; payload bytes never do. This is the no-ROM rule enforced by construction.
    assert "A900" not in json.dumps(layout).upper()


def test_layout_rejects_a_foreign_schema():
    with pytest.raises(ValueError):
        authority_to_layout.to_layout({"schema": "something else"})


def test_layout_cli_writes_parsable_output(authority, tmp_path):
    _, path = authority
    out = tmp_path / "disassembly-layout.json"
    run("authority_to_layout.py", path, out)
    written = json.loads(out.read_text(encoding="utf-8"))
    assert written["schema"] == disassembly_layout.SCHEMA
    assert len(written["instructions"]) == 3


# ── hack_module_descriptor ─────────────────────────────────────────────────────────────────────

def test_descriptor_defers_entirely_to_the_emitter(image, tmp_path):
    """The descriptor's format belongs to the framework; the tool must not restate any of it."""
    out = tmp_path / "module_v2.c"
    run("hack_module_descriptor.py", "--rom", image, "--out", out)
    digest = hashlib.sha256(image.read_bytes()).hexdigest()
    assert out.read_text(encoding="utf-8") == program_emit.emit_module_descriptor(
        "enhanced", "enhanced", IMAGE_SIZE, digest)


def test_descriptor_is_byte_stable(image, tmp_path):
    """Two runs must agree exactly — the same fixed-point rule the framework's regen test applies."""
    a, b = tmp_path / "a.c", tmp_path / "b.c"
    run("hack_module_descriptor.py", "--rom", image, "--out", a)
    run("hack_module_descriptor.py", "--rom", image, "--out", b)
    assert a.read_bytes() == b.read_bytes()


def test_descriptor_digest_tracks_the_image(image, tmp_path):
    """A different payload has to produce a different descriptor, or identity is theatre."""
    other = tmp_path / "other.sfc"
    data = bytearray(image.read_bytes())
    data[1234] ^= 0xA5          # flip a byte that is not already the target value
    other.write_bytes(bytes(data))
    assert other.stat().st_size == image.stat().st_size
    a, b = tmp_path / "a.c", tmp_path / "b.c"
    run("hack_module_descriptor.py", "--rom", image, "--out", a)
    run("hack_module_descriptor.py", "--rom", other, "--out", b)
    assert a.read_bytes() != b.read_bytes()


def test_descriptor_rejects_an_illegal_prefix(image, tmp_path):
    """The module identity contract is validated here, not left for the build to discover."""
    err = run_fail("hack_module_descriptor.py", "--rom", image, "--prefix", "9bad",
                   "--out", tmp_path / "m.c")
    assert "prefix" in err.lower() or "module" in err.lower()


def test_descriptor_allows_an_empty_prefix(image, tmp_path):
    """Some trees are emitted unprefixed; the tool has to be able to name those too."""
    out = tmp_path / "module_v2.c"
    run("hack_module_descriptor.py", "--rom", image, "--prefix", "", "--out", out)
    digest = hashlib.sha256(image.read_bytes()).hexdigest()
    assert out.read_text(encoding="utf-8") == program_emit.emit_module_descriptor(
        "enhanced", None, IMAGE_SIZE, digest)


def test_descriptor_needs_the_image_it_cannot_name(image, tmp_path):
    """No silent default at the ROM argument: the identity of a missing file is not a guess."""
    missing = tmp_path / "absent.sfc"
    assert not missing.exists()
    run_fail("hack_module_descriptor.py", "--rom", missing, "--out", tmp_path / "m.c")
