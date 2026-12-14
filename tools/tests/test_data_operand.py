#!/usr/bin/env python3
"""ISA + behavior checks for tools/data_operand.py (capstone cross-check).

The ISA table is *validated against capstone 5.0.9*: every opcode we claim is a
16-bit-base index-scaled data op must decode, in capstone's 6502 mode, as a
3-byte op with ", x"/", y".  capstone has no 65816 mode, so the 65816-only ops
(RMW 0x??E, STY abs,X 0x9C) are checked by ISA rule only (odd-high-nibble family
+ explicit store list).  The width/bound rules are checked against synthetic
bodies; the real-body token check lives in the parent's one-off verifier.
"""
from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import data_operand as D  # noqa: E402


def _has_capstone():
    try:
        import capstone  # noqa: F401
        return True
    except ImportError:
        return False


@unittest.skipUnless(_has_capstone(), "capstone not installed")
class CapstoneCross(unittest.TestCase):
    def test_abs_index_ops_are_3_byte_indexed_in_capstone(self):
        from capstone import Cs, CS_ARCH_MOS65XX
        md = Cs(CS_ARCH_MOS65XX, 0)
        for op in sorted(D._INDEX16):
            # 65816-only ops (RMW 0x??E, STY abs,X 0x9C) do not decode in 6502 mode.
            r = list(md.disasm(bytes([op]) + b"\x34\x12\x56", 0))
            if not r:
                self.assertIn(op, set(D._X1_RMW) | {0x9C})
                continue
            self.assertEqual(r[0].size, 3, (hex(op), r[0].op_str))
            self.assertTrue(r[0].op_str.endswith(", x") or r[0].op_str.endswith(", y"),
                            (hex(op), r[0].op_str))

    def test_no_abs_or_imm_is_indexed(self):
        # 0x8D STA abs, 0xA9 LDA #imm, 0x89 BIT abs: even high nibble with low 9/D.
        for op in (0x8D, 0xA9, 0x89, 0x29, 0x2D, 0x4D, 0x6D):
            self.assertIsNone(D._mode(op)[0], hex(op))

    def test_stores_subset(self):
        self.assertTrue(set(D._STORE16) <= set(D._INDEX16))
        # STA abs,X 0x9D, STA abs,Y 0x99, STX abs,X 0x9E, DEC 0xDE, INC 0xFE, STY 0x9C
        for op in (0x9D, 0x99, 0x9E, 0x9C, 0xDE, 0xFE):
            self.assertIn(op, D._STORE16)

    def test_mode_matches_membership(self):
        for op in range(256):
            w, _idx, _st = D._mode(op)
            self.assertEqual(w == 2, op in D._INDEX16, hex(op))


class ScanBehavior(unittest.TestCase):
    """Synthetic bodies: abs-index loads/stores; branch-back loop; bound op."""

    @staticmethod
    def _authority(pairs):
        # pairs: [(pc, bytes)]
        return {pc: bytes(b) for pc, b in pairs}, {}, set()

    def test_bound_loop_and_rmw_base(self):
        # C00000: INC abs,X (FE 2000) ; CPX #imm (E0 10) ; BNE back (-4 -> D0 F9)
        b, _, _ = self._authority([
            (0xC00000, bytes([0xFE, 0x20, 0x00])),
            (0xC00003, bytes([0xE0, 0x10])),
            (0xC00005, bytes([0xD0, 0xF9])),
        ])
        f = D.scan(b, [0xC00000, 0xC00003, 0xC00005], 0xC00000, 0xC00007)
        self.assertEqual(f.base, 0x0020)
        self.assertEqual(f.idx, "X")
        self.assertEqual(f.bound, 0x10)
        self.assertTrue(f.has_loop)
        # 2300 (abs-only STA) must NOT be treated as a base: its 2 op-bytes are the
        # *address*, but the opcode has no index — mode() must be None.
        for op in (0x8D, 0x29, 0xA9, 0x89):
            self.assertIsNone(D._mode(op)[0], hex(op))


    def test_declines_when_no_indexed_op(self):
        b, _, starts = self._authority([(0xC00000, bytes([0xEA])), (0xC00001, bytes([0x60]))])
        f = D.scan(b, sorted(starts), 0, 0xFFFFFF)
        self.assertEqual(f.base, None)
        self.assertEqual(f.declines[0][0], "all")


class NoRomGate(unittest.TestCase):
    def test_check_no_rom(self):
        env = dict(os.environ, PATH=os.environ["PATH"])
        r = subprocess.run(["bash", "tools/check-no-rom.sh"], cwd=ROOT,
                           capture_output=True, env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
