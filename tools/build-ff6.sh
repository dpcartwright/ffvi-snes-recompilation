#!/usr/bin/env bash
# Phase 1.1 gate: rip assets from the owner's ROM and rebuild the pinned FF6 disassembly,
# then require a byte-identical image.
#
#   tools/build-ff6.sh            # US v1.1 (ROM_VERSION=1), compared with vanilla/ff3_us_v1.1.sfc
#
# PYTHON 3.12 IS REQUIRED. Under Python 3.14 the disassembly's rip/re-encode round trip
# silently produces different text and graphics data (measured 2026-12-01: 867,565 bytes
# differ, all in data segments). The venv is .venv312 (git-ignored).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FF6="$ROOT/external/ff6"
ROM="$ROOT/vanilla/ff3_us_v1.1.sfc"
VENV="$ROOT/.venv312"

if [ ! -x "$VENV/bin/python" ]; then
  python3.12 -m venv "$VENV"
  "$VENV/bin/pip" install -q numpy pillow
fi
"$VENV/bin/python" -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))' || { echo "FAIL: $VENV is not Python 3.12" >&2; exit 1; }
[ -x "$ROOT/external/cc65/bin/ca65" ] || { echo "run tools/fetch-sources.sh first" >&2; exit 1; }
[ -f "$ROM" ] || { echo "missing $ROM (Phase 0.2 intake)" >&2; exit 1; }

export PATH="$ROOT/external/cc65/bin:$VENV/bin:$PATH"
cp -n "$ROM" "$FF6/vanilla/" 2>/dev/null || true
make -C "$FF6" rip >/dev/null
make -C "$FF6" ROM_VERSION=1 >/dev/null
OUT="$FF6/build/en/rom/ff6-en.sfc"
if cmp -s "$OUT" "$ROM"; then
  echo "PASS: $OUT is byte-identical to $(basename "$ROM")"
  echo "      symbols: $FF6/build/en/rom/ff6-en.dbg  map: $FF6/build/en/rom/ff6-en.map"
else
  echo "FAIL: built image differs from $(basename "$ROM")" >&2
  python3 -I "$ROOT/tools/first_diff.py" "$OUT" "$ROM" "$FF6/build/en/rom/ff6-en.map" 10 >&2
  exit 1
fi
