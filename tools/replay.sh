#!/usr/bin/env bash
# Run one scene script on the AOT port, the all-interpreter port and the snes9x oracle IN PARALLEL,
# then compare WRAM at every `dump` checkpoint.
#
#   tools/replay.sh <name> [out-dir]      # uses replay/<name>.txt (oracle) + replay/<name>.port.txt
#
# Port scripts start with `turbo on` (unpaced; state is identical to paced runs, verified
# 2026-12-02). All runs start from the same zero SRAM. Outputs stay under build/ (never the cwd).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; cd "$ROOT"
NAME="$1"; OUT="${2:-build/replay/$NAME}"
ROM="$ROOT/vanilla/ff3_us_v1.1.sfc"; SRAM="$ROOT/build/replay/sram_zero.bin"
[ -f "$SRAM" ] || head -c 8192 /dev/zero > "$SRAM"
rm -rf "$OUT"; mkdir -p "$OUT"/{aot,lle,oracle}
run_port() { # exe-dir tag
  cp "$SRAM" "$1/saves/save.srm" 2>/dev/null || { mkdir -p "$1/saves"; cp "$SRAM" "$1/saves/save.srm"; }
  SNESRECOMP_DUMP_DIR="$ROOT/$OUT/$2" SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
    timeout 3600 "$1/FinalFantasyIiiSNESRecomp" --no-launcher --script "$ROOT/replay/$NAME.port.txt" "$ROM" \
    > "$OUT/$2.log" 2>&1 || true
}
run_port port/build aot &
[ -x build/port-lle/build/FinalFantasyIiiSNESRecomp ] && run_port build/port-lle/build lle &
tools/oracle.sh "$OUT/oracle" "replay/$NAME.txt" > "$OUT/oracle.log" 2>&1 || true &
wait
python3 -I - "$OUT" <<'PY'
import os, sys
out = sys.argv[1]
eq = lambda x, y: 100 * sum(p == q for p, q in zip(x, y)) / len(x)
tags = sorted(f[:-9] for f in os.listdir(f"{out}/oracle") if f.endswith(".wram.bin"))
for t in tags:
    r = {s: open(f"{out}/{s}/{t}.wram.bin", "rb").read() for s in ("aot", "lle", "oracle")
         if os.path.exists(f"{out}/{s}/{t}.wram.bin")}
    row = [f"{t:16s}"]
    if "aot" in r and "lle" in r: row.append(f"AOT~LLE {eq(r['aot'], r['lle']):6.2f}%")
    if "aot" in r and "oracle" in r: row.append(f"AOT~oracle {eq(r['aot'], r['oracle']):6.2f}%")
    if "lle" in r and "oracle" in r: row.append(f"LLE~oracle {eq(r['lle'], r['oracle']):6.2f}%")
    print("  ".join(row))
PY
