"""tools/prove_exit_widths.py recursion fixed point, on synthetic code (no game bytes).

A callee that calls itself has no proof from a plain walk (the recursive call's exit is unknown).
exit_widths_fixed assumes a candidate exit for the recursive call and accepts it only if the walk
then proves exactly that candidate.
"""
import importlib.util
import pathlib

TOOL = pathlib.Path(__file__).resolve().parents[1] / "prove_exit_widths.py"


def _load():
    spec = importlib.util.spec_from_file_location("pew", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _prover(code):
    mod = _load()
    return mod.Prover({0xC08000 + off: bytes(b) for off, b in code})


# $C0:8000 SEP #$20 ; LDA $00 ; BEQ $8009 ; JSR $8000 ; $8009 SEP #$30 ; RTS
SELF_THEN_SEP = [(0x0, [0xE2, 0x20]), (0x2, [0xA5, 0x00]), (0x4, [0xF0, 0x03]),
                 (0x6, [0x20, 0x00, 0x80]), (0x9, [0xE2, 0x30]), (0xB, [0x60])]

# $C0:8000 LDA $00 ; BEQ $8008 ; JSR $8000 ; RTS ; $8008 SEP #$20 ; RTS
# (the recursive path returns whatever the inner call returned: only (1, x) is a fixed point)
SELF_TAIL = [(0x0, [0xA5, 0x00]), (0x2, [0xF0, 0x04]), (0x4, [0x20, 0x00, 0x80]),
             (0x7, [0x60]), (0x8, [0xE2, 0x20]), (0xA, [0x60])]

# $C0:8000 LDA $00 ; BEQ $800A ; JSR $8000 ; SEP #$20 ; RTS ; $800A REP #$20 ; RTS
# (the two returns disagree under every assumption: no proof)
SELF_DISAGREE = [(0x0, [0xA5, 0x00]), (0x2, [0xF0, 0x06]), (0x4, [0x20, 0x00, 0x80]),
                 (0x7, [0xE2, 0x20]), (0x9, [0x60]), (0xA, [0xC2, 0x20]), (0xC, [0x60])]


def test_plain_walk_leaves_recursive_exit_unknown():
    # the recursive call's exit is unknown; a later SEP #$30 fixes both widths anyway
    assert _prover(SELF_THEN_SEP).exit_widths(0xC08000, 0, 0) == (1, 1, 0)
    assert _prover(SELF_TAIL).exit_widths(0xC08000, 0, 0) == (None, None, 0)


def test_fixed_point_proves_self_call():
    p = _prover(SELF_THEN_SEP)
    for m in (0, 1):
        for x in (0, 1):
            assert p.exit_widths_fixed(0xC08000, m, x) == (1, 1, 0)


def test_fixed_point_picks_the_consistent_candidate():
    p = _prover(SELF_TAIL)
    assert p.exit_widths_fixed(0xC08000, 0, 0) == (1, 0, 0)
    assert p.exit_widths_fixed(0xC08000, 0, 1) == (1, 1, 0)
    assert not p.assume


def test_fixed_point_refuses_disagreeing_returns():
    p = _prover(SELF_DISAGREE)
    plain = _prover(SELF_DISAGREE).exit_widths(0xC08000, 0, 0)
    assert plain is None or None in plain[:2]
    assert p.exit_widths_fixed(0xC08000, 0, 0) == plain
    assert not p.assume


# $C0:8000 JSR $8020 ; LDA #$01 (needs 8-bit A) ; RTS, and SELF_TAIL moved to $C0:8020
CALLER_FIRST = [(0x0, [0x20, 0x20, 0x80]), (0x3, [0xA9, 0x01]), (0x5, [0x60])] + \
    [(0x20 + off, [0x20, 0x20, 0x80] if b == [0x20, 0x00, 0x80] else b) for off, b in SELF_TAIL]


def test_settle_reproves_a_caller_walked_before_its_recursive_callee():
    p = _prover(CALLER_FIRST)
    assert p.exit_widths_fixed(0xC08000, 0, 0) is None      # the callee's fixed point is not run yet
    p = _prover(CALLER_FIRST)
    p.settle([0xC08000, 0xC08020])
    assert p.memo[(0xC08000, 0, 0)] == (1, 0, 0)
    assert p.memo[(0xC08020, 0, 0)] == (1, 0, 0)


def _nonlocal(tail, ret=0x60):
    # $C0:8000 LDA $00 ; BEQ $8009 ; <tail, 5 bytes> ; $8009 SEP #$30 ; RTS|RTL
    return [(0x0, [0xA5, 0x00]), (0x2, [0xF0, 0x05])] + tail + [(0x9, [0xE2, 0x30]), (0xB, [ret])]


PLA2_JMP = [(0x4, [0x68]), (0x5, [0x68]), (0x6, [0x4C, 0x00, 0x90])]
PLA2_BRA = [(0x4, [0x68]), (0x5, [0x68]), (0x6, [0x80, 0x10]), (0x8, [0xEA])]
PLA3_JMP = [(0x4, [0x68]), (0x5, [0x68]), (0x6, [0x68]), (0x7, [0x80, 0x10])]
PLA_PHA_JMP = [(0x4, [0x68]), (0x5, [0x48]), (0x6, [0x4C, 0x00, 0x90])]


def test_pulled_return_word_and_jump_is_a_non_local_exit():
    # CheckBattleEnd: `PLA PLA JMP TerminateBattle` never returns to the caller's continuation
    assert _prover(_nonlocal(PLA2_JMP)).exit_widths(0xC08000, 1, 1) == (1, 1, 0)
    assert _prover(_nonlocal(PLA2_BRA)).exit_widths(0xC08000, 1, 0) == (1, 1, 0)


def test_non_local_exit_needs_exactly_the_return_word():
    assert _prover(_nonlocal(PLA2_JMP)).exit_widths(0xC08000, 0, 0) is None    # 16-bit PLA: 4 bytes
    assert _prover(_nonlocal(PLA3_JMP)).exit_widths(0xC08000, 1, 1) is None    # 3 bytes, RTS
    assert _prover(_nonlocal(PLA_PHA_JMP)).exit_widths(0xC08000, 1, 1) is None  # depth back at 0
    assert _prover(_nonlocal(PLA2_JMP, ret=0x6B)).exit_widths(0xC08000, 1, 1) is None  # RTL frame
    assert _prover(_nonlocal(PLA3_JMP, ret=0x6B)).exit_widths(0xC08000, 1, 1) == (1, 1, 0)


# $C0:8000 LDA $00 ; BEQ $8007 ; REP #$20 ; RTS ; $8007 SEP #$20 ; RTS
# (two returns on the same stack, A 16 bits on one and 8 on the other: an exit set)
TWO_EXITS = [(0x0, [0xA5, 0x00]), (0x2, [0xF0, 0x03]), (0x4, [0xC2, 0x20]), (0x6, [0x60]),
             (0x7, [0xE2, 0x20]), (0x9, [0x60])]


def test_differing_returns_record_an_exit_set():
    p = _prover(TWO_EXITS)
    assert p.exit_widths_fixed(0xC08000, 1, 1) == (None, 1, 0)
    assert p.exit_sets[(0xC08000, 1, 1)] == {(0, 1), (1, 1)}


def test_exit_set_is_written_as_exit_mx_set(tmp_path):
    import json
    mod = _load()
    insns = [{"pc24": f"0x{0xC08000 + off:06X}", "bytes": bytes(b).hex()} for off, b in TWO_EXITS]
    insns.append({"pc24": "0xC09000", "bytes": "200080"})       # JSR $8000: makes it a callee
    auth = tmp_path / "auth.json"
    auth.write_text(json.dumps({"instructions": insns}))
    overlay = tmp_path / "cfg"
    overlay.mkdir()
    (overlay / "bankc0.cfg").write_text("")
    mod.main(str(auth), str(overlay))
    facts = [l for l in (overlay / "bankc0.cfg").read_text().splitlines() if l.startswith("exit_mx")]
    assert "exit_mx_set c08000 M1X1 M0X1,M1X1" in facts
    assert "exit_mx_set c08000 M0X0 M0X0,M1X0" in facts
    assert not [l for l in facts if l.startswith("exit_mx_variant")]
