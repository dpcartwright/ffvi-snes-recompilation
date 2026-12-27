# Building

Everything here runs from the repository root on Linux (the development tree
was built on Ubuntu 24.04; other distributions may need different package
names). Windows and macOS are not tested. Network access is needed for step 2
and for the first `cargo` build of the recompiler's analyzer.

The project is **ROM-gated**: the recompiler reads your own copy of the game,
and the C it prints is derived from that copy, so it is never committed and
never shipped. You always generate it on your own machine.

**Tested from a clean clone** on 2026-12-26: steps 2-5 on Ubuntu 24.04 under WSL
(gcc 13.3, CMake 3.28, cargo 1.97.1), and the built program boots and runs.

## 1. Prerequisites

| For | Needs |
|---|---|
| Fetch | git, curl, make (the fetch also builds cc65 from source) |
| Regeneration | Python 3.10+ and a Rust toolchain: the recompiler's analyzer is a Rust crate (`external/snesrecomp/recompiler-rs`) that `cargo` builds on first use. The crate pins channel `1.97.1` in its `rust-toolchain.toml`, so `rustup` is the easy installer. Alternatively point `SNESRECOMP_NATIVE_ANALYZER` at a release binary built from the same crate |
| Native build | CMake 3.24+ (the framework's shared cores refuse older), a C/C++ compiler (gcc was used), SDL 3 or SDL 2, OpenGL 3.3, ALSA/Pulse/JACK/PipeWire development files; `ccache` is strongly recommended |
| Harness tools | Python 3.10+; `numpy` for `tools/compare_frames.py`; `pytest` for the unit tests; Python 3.12 with `numpy` and `pillow` for `tools/build-ff6.sh` |
| Optional cross builds | Docker, for `tools/build-wasm.sh` (pinned `emscripten/emsdk:4.0.6` image) and `tools/build-arm64.sh` (Debian bookworm with an aarch64 cross compiler and qemu-user) |

`tools/install-deps.sh` installs the distribution packages for the native build
(apt, dnf or pacman; it needs root, or `sudo`/`doas`, and prints what it will
install first). It does not install Rust.

## 2. Fetch the framework

```sh
tools/fetch-sources.sh --oracle-skip
```

This clones the framework named in `external.pins` into `external/snesrecomp`
(ignored by git), checks out the pinned commit, initialises the framework's own
submodules, creates the link `port/snesrecomp -> ../external/snesrecomp` that
the build resolves, and applies `patches/snesrecomp/*.patch`. It also fetches the
everything8215/ff6 disassembly (reference only; GPL-3.0, never vendored) and
builds cc65. Re-running it is safe: a checkout already at the pin is left alone
and an applied patch is skipped.

Without `--oracle-skip` it goes on to fetch and build the reference emulator used
by the test harness (a patched snes9x core, SDL2 and the framework's `snesref`
driver; see [TESTING.md](TESTING.md) §2). The game build never reads those.

The patch is required: the port's `src/ff-edition.c` and the recompiler's ROM
identity tool are written against it, so a framework without it is not the build
described here.

## 3. Prepare the cartridge image

Put a headerless image at `vanilla/ff3_us_v1.1.sfc` (ignored by git) and check
its digest. [`rom/README.md`](rom/README.md) lists the digests and shows how to
strip a copier header.

## 4. Regenerate the C

```sh
bash port/tools/regen.sh --rom vanilla/ff3_us_v1.1.sfc
```

`regen.sh` verifies the image against `port/rom_identity.txt` (through the
framework's own parser), builds the Rust analyzer on first use, and writes
`port/src/gen/` and `port/recomp/funcs.h`. It refuses an image with the wrong
digest; `--no-verify` skips the check, and the built program will still refuse
that image at run time. Without `--rom` it tries `SNESRECOMP_ROM`, then a known
file name in `port/`, then the path cached in `port/rom.cfg`.

`port/src/gen/` is generated from your cartridge and is ignored by git. Never
commit or share it. Re-run `regen.sh` after any change under `port/recomp/`:
CMake does not know a configuration change needs a new generation.

Then record what was generated, so the gates can check they run the program
you think they run:

```sh
tools/gen-lock.sh          # writes port/gen.lock
```

## 5. Native build

```sh
cmake -S port -B port/build -DCMAKE_BUILD_TYPE=Release
cmake --build port/build -j4
port/build/FinalFantasyIiiSNESRecomp vanilla/ff3_us_v1.1.sfc
```

If CMake builds SDL 3 from source and stops with *SDL could not find X11 or
Wayland development libraries*, either install those packages (step 1) or add
`-DSDL_UNIX_CONSOLE_BUILD=ON` for a build without a window; the headless gates
need no display either way. `tools/port-build.sh` runs steps 4 and 5 with that
option on (`SDL_CONSOLE=0` turns it off).

The compile is mostly the generated C and is slow. Keep `-j` modest: the
development notes record a desktop running out of memory when the whole tree
was compiled at full width next to running emulator hosts, which is why the
scripts default to `JOBS=4`.

The program also accepts `--rom PATH`. With no image named it looks for
`ff3_us_v1.1.sfc` beside the executable and in the current directory, then for
the `rom.cfg` it writes after you pick an image once. Every route checks the
digest.

The headless hash driver used by some gates is off by default: configure with
`-DFF3_HEADLESS=ON` to build `ff3_headless` beside the game.

## 6. Gate builds

The test harness builds two more programs itself; [TESTING.md](TESTING.md) §5
has the commands:

- `port/build-cosim/FinalFantasyIiiSNESRecomp`: the compiled build under test,
  with the co-simulation hooks (`-DSNES_COSIM=ON`).
- `build/port-lle/build-cosim/FinalFantasyIiiSNESRecomp`: the same port
  regenerated with every routine left to the interpreter, the reference.

## Known limits

- **Two regenerations can differ in bytes and still be the same program.** Do not
  verify a build by diffing generated C against someone else's copy. The
  program's identity is the generated `program_manifest.json` digest that
  `tools/gen-lock.sh` records, and correctness is what the gates in TESTING.md
  check.
- **Mods.** The build enables the framework's `.snesmod` loader
  (`SNESRECOMP_ENABLE_MODS`) and stages the empty catalog in
  `port/mods/preloaded/`. Apart from the framework's own
  `docs/MOD_PACKAGES.md` nothing here documents a package format.
- **No packaging and no browser build here.** `port/scripts/package_release.sh`
  drives the framework's packager; it is not part of the documented recipe.
