#!/usr/bin/env bash
# Fail if a ROM image is tracked by git. The ROM is a build-time input supplied to the
# build environment only; committing it would publish copyrighted data (docs/research/06, 18).
#
# Modes:
#   default         ROM-image pass + shape pass, with the shape pass reporting (exit 0).
#   --strict        publication mode: every match is FAIL, the exclusion list is ignored.
#   --shapes        shape pass only.
#   --shapes --strict  the same, reported as FAIL; used by the assembly gate.
#   --shapes-baseline  regenerate tools/no-rom-shapes-excluded and exit 0 even if clean.
#   --shapes-baseline --check  list-only mode for CI, never writes.
#
# ROM-image pass and its exit codes are unchanged: FAIL, and exit 1, exactly as before.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

STRICT=0
SHAPES_ONLY=0
BASELINE=0
BASELINE_CHECK=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --strict) STRICT=1 ;;
    --shapes) SHAPES_ONLY=1 ;;
    --shapes-baseline) BASELINE=1 ;;
    --check) BASELINE_CHECK=1 ;;
    *) echo "usage: $0 [--strict] [--shapes] [--shapes-baseline] [--check]" >&2; exit 2 ;;
  esac
  shift
done
if [ "$BASELINE_CHECK" = 1 ] && [ "$BASELINE" != 1 ]; then
  echo "--check only applies with --shapes-baseline" >&2
  exit 2
fi

# ---------------------------------------------------------------------------
# ROM-image pass: tracked by name or by SNES-image size, tracked emulator dumps.
# ---------------------------------------------------------------------------
if [ "$SHAPES_ONLY" != 1 ]; then
fail=0
while IFS= read -r -d '' f; do
  case "${f,,}" in
    *.sfc|*.smc|*.swc|*.fig|*.bs|*.st|rom.cfg)
      echo "FAIL: ROM-like file is tracked: $f" >&2
      fail=1
      ;;
    # Emulator/host dumps are ROM-derived (frames, VRAM/WRAM/CGRAM/OAM/SRAM images, audio,
    # traces, APU/DMA logs). snesref and the host write them to the cwd by default.
    *.bgrx|*.wav|*.srm|*.vram.bin|*.wram.bin|*.cgram.bin|*.oam.bin|*.sram.bin|*.ppuw.tsv|*.apu.tsv|*.dma.tsv|snesref_*|cosim_maskchk_*|*/frame_[0-9]*.bmp|frame_[0-9]*.bmp|*.fb.bmp)
      echo "FAIL: emulator/host dump (ROM-derived) is tracked: $f" >&2
      fail=1
      ;;
  esac
  # any binary blob at the repo root is suspect: dumps land there when no dump dir is set
  case "$f" in
    */*) ;;
    *.bin|*.bmp|*.jsonl|*.tsv) echo "FAIL: binary/dump-like file at repo root is tracked: $f" >&2; fail=1 ;;
  esac
  if [ -f "$f" ]; then
    size=$(stat -c %s "$f")
    # SNES image sizes: 512 KiB + optional 512-byte copier header, up to 8 MiB
    # (FF VI hacks are commonly expanded to 4 MiB HiROM or 6/8 MiB ExHiROM).
    for base in 524288 1048576 1572864 2097152 2621440 3145728 4194304 5242880 6291456 8388608; do
      if [ "$size" -eq "$base" ] || [ "$size" -eq $((base + 512)) ]; then
        case "${f,,}" in
          *.md|*.c|*.h|*.ts|*.js|*.json|*.wasm|*.zip|*.gz) ;;
          *) echo "WARN: tracked file has a SNES image size ($size bytes): $f" >&2 ;;
        esac
      fi
    done
  fi
done < <(git ls-files -z)

# GPL-3 disassembly names stay local (decision: address-only names in git, tools/local_names.py).
# Committed symbol files may name an address only as sub_BBAAAA, plus the framework vector names.
named=$(git grep -hE '^(symbol|func) [0-9a-fA-F]+ ' -- 'port/recomp/*.cfg' \
          | awk '$3 !~ /^sub_[0-9A-Fa-f]+$/ && $3 !~ /^I_(RESET|NMI|IRQ|COP|BRK|ABORT)/' | head -3 || true)
named+=$(git grep -hE '^name = ' -- port/recomp/symbols.toml \
          | grep -vE '"(sub_[0-9A-Fa-f]+|I_(RESET|NMI|IRQ|COP|BRK|ABORT)[A-Za-z_]*)"' | head -3 || true)
if [ -n "$named" ]; then
  echo "FAIL: disassembly-derived names in committed symbol files (run tools/local_names.py strip):" >&2
  echo "$named" >&2
  fail=1
fi
fi  # end ROM-image pass

# ---------------------------------------------------------------------------
# Shape pass: byte dumps written as prose. See the python driver for the rules.
#   strict: FAIL exit 1 | default: WARN exit 0 (commits proceed) | shapes-only: same.
# ---------------------------------------------------------------------------
shapes_rc=0
scanner="$(git rev-parse --show-toplevel)/tools/rom-shape-scan.py"
scan_args=()
[ "$STRICT" = 1 ] && scan_args+=(--strict)
[ "$BASELINE" = 1 ] && scan_args+=(--baseline)
[ "$BASELINE_CHECK" = 1 ] && scan_args+=(--check)
if ! python3 "$scanner" "${scan_args[@]}"; then shapes_rc=1; fi

if [ "$SHAPES_ONLY" = 1 ]; then
  [ "$shapes_rc" = 0 ] && exit 0
  [ "$STRICT" = 1 ] && { echo "Remove the dumps from the tracked tree before publishing." >&2; exit 1; }
  exit 0
fi
if [ "$fail" -ne 0 ]; then
  echo "Remove the file from git history before pushing." >&2
  exit 1
fi
if [ "$STRICT" = 1 ] && [ "$shapes_rc" != 0 ]; then
  echo "ROM byte dumps by shape block publication." >&2
  exit 1
fi
if [ "$shapes_rc" != 0 ]; then
  echo "WARN: ROM byte dumps by shape in prose (see above)." >&2
  echo "      Private-tree commits proceed; the release gate (--strict) does not." >&2
fi
echo "ok: no ROM image tracked"
