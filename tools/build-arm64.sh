#!/usr/bin/env bash
# Phase 5: cross-build the headless hash driver for ARM64 (aarch64 Linux) in a throwaway Debian
# container, and optionally run it under user-mode qemu-aarch64 (no binfmt / root on the host).
#
#   tools/build-arm64.sh                       -> port/build-arm64/ff3_headless (aarch64 ELF)
#   tools/build-arm64.sh run <args...>         -> also runs it: qemu-aarch64 ff3_headless <args...>
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; cd "$ROOT"
RUN_ARGS=""; if [ "${1:-}" = run ]; then shift; RUN_ARGS="$*"; fi
docker run --rm -e UIDGID="$(id -u):$(id -g)" -e RUN_ARGS="$RUN_ARGS" -v "$ROOT:/w" -w /w debian:bookworm-slim bash -c '
  set -e
  export DEBIAN_FRONTEND=noninteractive
  dpkg --add-architecture arm64
  apt-get update -qq >/dev/null
  apt-get install -y -qq cmake make python3 git gcc-aarch64-linux-gnu g++-aarch64-linux-gnu \
      qemu-user zlib1g-dev:arm64 >/dev/null
  cat > /tmp/aarch64.cmake <<TC
set(CMAKE_SYSTEM_NAME Linux)
set(CMAKE_SYSTEM_PROCESSOR aarch64)
set(CMAKE_C_COMPILER aarch64-linux-gnu-gcc)
set(CMAKE_CXX_COMPILER aarch64-linux-gnu-g++)
set(CMAKE_FIND_ROOT_PATH /usr/aarch64-linux-gnu /usr/lib/aarch64-linux-gnu)
set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
TC
  cmake -S port -B port/build-arm64 -DCMAKE_TOOLCHAIN_FILE=/tmp/aarch64.cmake -DCMAKE_BUILD_TYPE=Release \
      -DFF3_HEADLESS=ON -DFF3_HEADLESS_ONLY=ON -DSDL_UNIX_CONSOLE_BUILD=ON \
      -DZLIB_INCLUDE_DIR=/usr/include -DZLIB_LIBRARY=/usr/lib/aarch64-linux-gnu/libz.a >/w/build/arm64-cmake.log 2>&1
  cmake --build port/build-arm64 --target ff3_headless -j"$(nproc)" >/w/build/arm64-build.log 2>&1
  file port/build-arm64/ff3_headless 2>/dev/null || ls -la port/build-arm64/ff3_headless
  if [ -n "$RUN_ARGS" ]; then qemu-aarch64 -L /usr/aarch64-linux-gnu port/build-arm64/ff3_headless $RUN_ARGS; fi
  chown -R "$UIDGID" port/build-arm64
'
