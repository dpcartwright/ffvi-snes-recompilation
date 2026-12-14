#!/usr/bin/env bash
# Generate C from the owner's ROM and build the native host for port/ (Phase 2).
#
#   tools/port-build.sh            # vanilla US v1.1
#
# Needs: tools/fetch-sources.sh (framework in external/snesrecomp), Rust in ~/.cargo (native
# analyzer), CMake. SDL3 is built from source in console-only mode because X11/Wayland
# development headers are not installed on this host (see docs/status); set SDL_CONSOLE=0
# once they are, to get a window.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT="$ROOT/port"
ROM="${SNESRECOMP_ROM:-$ROOT/vanilla/ff3_us_v1.1.sfc}"
export PATH="$HOME/.cargo/bin:$PATH"

[ -e "$PORT/snesrecomp" ] || ln -sfn ../external/snesrecomp "$PORT/snesrecomp"
[ -f "$PORT/snesrecomp/snesrecomp_cli.py" ] || { echo "run tools/fetch-sources.sh first" >&2; exit 1; }

cd "$PORT"
SNESRECOMP_ROOT="$PORT/snesrecomp" bash tools/regen.sh --rom "$ROM"

CMAKE_ARGS=(-DCMAKE_BUILD_TYPE=Release)
if [ "${SDL_CONSOLE:-1}" = 1 ]; then CMAKE_ARGS+=(-DSDL_UNIX_CONSOLE_BUILD=ON); fi
cmake -S . -B build "${CMAKE_ARGS[@]}" >/dev/null
cmake --build build -j"$(nproc)" >/dev/null
echo "built: $PORT/build/FinalFantasyIiiSNESRecomp"
