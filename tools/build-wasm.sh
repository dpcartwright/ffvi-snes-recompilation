#!/usr/bin/env bash
# Phase 5: build the headless hash driver (port/headless) with Emscripten in the pinned emsdk image.
#
#   tools/build-wasm.sh            -> port/build-wasm/ff3_headless.{js,wasm}
#   run: docker run --rm -v $PWD:/w -w /w emscripten/emsdk:4.0.6 node port/build-wasm/ff3_headless.js \
#          /w/vanilla/ff3_us_v1.1.sfc 6600 600 [/w/input.txt 212]
#
# Notes: the image's CMake (3.22) is older than the shared-cores submodules need (3.24), so CMake
# 3.31.4 is pip-installed into the throwaway container. zlib comes from Emscripten's port, built
# in the same container run (embuilder ignores EM_CACHE, so its cache does not survive the run).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; cd "$ROOT"
IMAGE="${EMSDK_IMAGE:-emscripten/emsdk:4.0.6}"
docker run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp -v "$ROOT:/w" -w /w "$IMAGE" bash -c '
  set -e
  python3 -m pip install -q --target /tmp/cm cmake==3.31.4 >/dev/null 2>&1
  export PATH=/tmp/cm/bin:$PATH PYTHONPATH=/tmp/cm
  embuilder build zlib >/dev/null
  Z=/emsdk/upstream/emscripten/cache/sysroot
  emcmake cmake -S port -B port/build-wasm -DCMAKE_BUILD_TYPE=Release -DFF3_HEADLESS=ON -DFF3_HEADLESS_ONLY=ON \
    -DZLIB_INCLUDE_DIR=$Z/include -DZLIB_LIBRARY=$Z/lib/wasm32-emscripten/libz.a >/dev/null
  cmake --build port/build-wasm --target ff3_headless -j"$(nproc)" >/dev/null
  ls -la port/build-wasm/ff3_headless.wasm'
