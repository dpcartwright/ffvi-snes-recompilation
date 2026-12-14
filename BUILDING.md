# BUILDING

This is the build and run guide for a third party building this port from
source on their own machine. It assumes you have a legally owned copy of the
game, that you will point the build at it yourself, and that you are starting
from a clean clone. Everything here is Linux-first; macOS and Windows are not
officially supported by the recompiler build, though the framework underneath is
portable.

The project is **ROM-gated**: the recompiled C is produced by a recompiler that
reads your own copy of the game image, and the build cannot be completed without
it. The generated C is a derivative work of that image, so it is never committed
and never shipped — you always generate it on your own machine. The build does
link the framework's mod-package loader; see *Known limits* at the end for what
that does and does not give you.

## 0. What you need

- **A legally owned cartridge image** (a dump of your own hardware). This port
  targets exactly one image:

  | | |
  |---|---|
  | Title | Final Fantasy III (USA), Revision 1 |
  | Filename (typical) | `ff3_us_v1.1.sfc` |
  | SHA-256 | `10eccc5d2fab81346dd759f6be478dcb682eef981e8d3d662da176e1f9a996bc` |
  | CRC32 | `c0fa0464` |
  | Size | 3,145,728 bytes (headerless) |
  | Mapping | HiROM |

  If your image does not match those digests, stop and verify — the recompiler
  will refuse it, and that refusal is the only thing that tells you it's the right
  image. The published tree targets **v1.1**; other revisions are not supported.

- **A Linux environment** (Debian/Ubuntu or a compatible one). The build has been
  tested on Ubuntu 24.04; other distros can be made to work but are not tested.
  Windows and macOS are not tested and are not guaranteed to work.

- **A modern toolchain:** CMake (**≥ 3.24** — Ubuntu 22.04 ships 3.22, which the
  tree's `recomp-persistence-core/CMakeLists.txt` refuses), a recent GCC/Clang,
  Python 3 (≥ 3.10), git, `curl`, `ccache` (optional but highly recommended for
  rebuilds), `make`.

- **A Rust toolchain**, because step 3 builds the recompiler's native analyzer
  from the framework's Rust crate (`external/snesrecomp/recompiler-rs`) with
  `cargo` on first use. The crate pins its toolchain with
  `rust-toolchain.toml` (channel `1.97.1`, `profile = "minimal"`, `clippy` +
  `rustfmt`), so `rustup` is the recommended installer; `tools/install-deps.sh`
  does not install Rust. The analyzer itself is not a downloaded binary and is
  not shipped with the framework. If you would rather not build it, point
  `SNESRECOMP_NATIVE_ANALYZER` at a release binary built from the same crate
  sources (`recompiler-rs/target/release/snesrecomp-analyze` is the framework's
  default location, and a named path is never rebuilt).

- **Desktop build only:** SDL 2 or SDL 3 (the framework autodetects and can build
  SDL from source if neither is present), OpenGL 3.3-capable GL, audio via
  ALSA/Pulse/JACK/PipeWire. The desktop host needs a display; the headless driver
  (used by the regression gates) does not. The WASM target is separate and not
  covered here.

## 1. Install host libraries

```sh
bash tools/install-deps.sh
```

`install-deps.sh` detects apt/dnf/pacman, prints what it would install, and
requires root (or a configured `sudo`/`doas`) to proceed. If it refuses to run as
a normal user, that is expected. On a minimal image it installs a C/C++
compiler, the development packages for X11, Wayland, OpenGL/EGL,
ALSA/Pulse/JACK/PipeWire, and SDL2. It does not install Rust (§0) — the
recompiler's analyzer is Rust, so install that yourself or point
`SNESRECOMP_NATIVE_ANALYZER` at a prebuilt binary.

### SDL from source (optional)

The port finds SDL through `find_package` (`SDL3 CONFIG`, else SDL2) and only
builds SDL from a pinned tarball when there is no system package to find —
`SNESRECOMP_SDL_BACKEND` (`SDL3` default, `SDL2`) and `SNESRECOMP_SDL3_FETCH`
(ON by default, version 3.4.10) control that. When a source build does run, SDL's
own options `-DSDL_X11_XSCRNSAVER=OFF -DSDL_X11_XTEST=OFF` have historically been
the fix on a minimal image. They are SDL's options, not the port's — the port
never declares them — and `tools/install-deps.sh` installs both headers, so on a
box where step 1 succeeded you should not need to pass them at all.

## 2. Fetch the framework

The recompiler engine, emulator core, and desktop host live in a separate
repository (the *framework*) which this port pulls in as a dependency. Fetch it
with the pinned revision:

```sh
python3 tools/fetch-sources.sh
```

This clones the framework into `external/snesrecomp` at the pinned revision,
initialises the framework's own nested submodules, and creates
`port/snesrecomp -> ../external/snesrecomp` — the path the build resolves.
`external/` is a git-ignored working directory; nothing under it is committed or
published. Fetching also builds more than the port needs — by default it
includes the co-simulation oracle (a patched snes9x core plus a reference
emulator); `--oracle-skip` stops after the port's own inputs — but the port's
build only reads the framework checkout. The script applies this port's local
framework patches from `patches/snesrecomp/*.patch`, idempotently, right after
the pinned revision is checked out: they carry the ROM-identity and
content-variant changes that the port's `ff-edition.c` and the recompiler's
`rom_identity.py` are written against, so the framework in use is the pinned
revision **plus** those patches, and a build that skipped them is not the build
described here. `tools/fetch-sources.sh` never touches a ROM
— every input it reads comes from git.

(If you would rather use the framework as a Git submodule directly, use the
`.gitmodules` entry, but note that the URL in it is a placeholder to be replaced
before the mirror is made public — see `README.md`. The pin file in
`external.pins` is the authoritative source of the revision either way.) If that
host is unreachable, fetch the framework from any mirror of it yourself and point
`SNESRECOMP_ROOT` (port/CMakeLists.txt) at that checkout, or edit the `url` in
`.gitmodules` before the initialisation step.

## 3. Generate the recompiled C

The recompiler reads your ROM and emits the C program — `tools/gen-lock.sh
--print` reports the reference build for this title as 92 generated `.c` files,
in a `port/src/gen` tree of 94 files totalling 309,947,934 bytes (~295 MB); the
two extras are the program manifest and the recompiler's cache. `cmake` prints
the same translation-unit count when it configures. This is the step that makes a developer's machine
unique: the output is derived from your copy of the game and is never checked in.

```sh
bash port/tools/regen.sh --rom /path/to/ff3_us_v1.1.sfc
```

`regen.sh` resolves the ROM first: `--rom`, else `SNESRECOMP_ROM`, else a known
filename in `port/` (the project root the resolver is given), else the path in
`rom.cfg` there (the one the setup wizard writes). It then verifies the image against the expected digests in
`port/rom_identity.txt` — read through the framework's own parser, not a copy —
and only then drives the recompiler in `external/snesrecomp` and writes
`port/src/gen/**`. The first such run builds the recompiler's native analyzer — a
Rust crate — with `cargo`, so Rust must be installed (§0); if the analyzer is
stale against the framework sources and `cargo` is absent, generation aborts
rather than analyse with the wrong revision. This is the only step that touches
your ROM; nothing else in the build reads the image except the built program,
which verifies it at runtime.

`--no-verify` skips the digest check, for a revision this project has not been
pinned to yet; expect the generated C to differ and the built game to refuse the
image at runtime anyway.

If `regen.sh` fails with `ROM verification failed`, your image has the wrong
digest. That is the *only* way this build will accept a ROM; a runnable game cannot
be built against a different image, because the generated program embeds its
digest and the executable re-checks it on every start.

If you change the analysis configuration (e.g. the set of compiled functions)
after regenerating, re-run `regen.sh` before rebuilding; CMake will not know a
config-level change should force regeneration.

## 4. Configure and build

```sh
cmake --preset release        # or: cmake -S port -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j$(nproc)
```

The preset sets `CMAKE_BUILD_TYPE=Release` (plus the two SDL flags of step 1,
which only matter for a source-built SDL). Plain CMake works if you pass the
same flags yourself — but note one thing the preset does *not* carry:
`tools/port-build.sh` (published with this tree) drives generate-and-build and
adds `-DSDL_UNIX_CONSOLE_BUILD=ON` unless you set `SDL_CONSOLE=0`, because on a
host whose X11 or Wayland development libraries SDL cannot find, the framework's
source build of SDL 3 refuses to configure with

    SDL could not find X11 or Wayland development libraries

Adding `-DSDL_UNIX_CONSOLE_BUILD=ON` to your configure gets a console-only
build; install the desktop development packages instead if you want a window
(and then you may omit the flag). Measure the rest as it is: the headless driver
below needs no display either way.

The build is mostly the compile of the generated C, so it is slow and `ccache`
is what makes rebuilds bearable — it keys off the flags, so building into a fresh
directory costs the world again. The binary lands in `build/`, named
`FinalFantasyIiiSNESRecomp`.

## 5. Run

The executable accepts `--rom` (or a bare path argument), and if you give it
none it looks for `ff3_us_v1.1.sfc` beside the executable and then in the current
directory, then for the `rom.cfg` cache file beside the executable — the
one-line path the on-screen picker writes after its first selection, and the
build copies `port/rom.cfg` into place if you put one there. Every route checks
the dump against the digests the code was generated for, so a renamed copy of the
wrong revision is still refused. If nothing is found, run the program once and
follow the on-screen prompt to select the cartridge; it remembers.

```sh
./build/FinalFantasyIiiSNESRecomp --rom /path/to/ff3_us_v1.1.sfc
```

The headless target (`ff3_headless` under `build/`) is not built by default —
`FF3_HEADLESS` is `OFF` (`port/CMakeLists.txt:145`) — so pass
`-DFF3_HEADLESS=ON` to configure it. It takes the ROM path and a frame count, and
prints per-checkpoint hashes with no window.

## Running the test gates

These scripts need a ROM, a built tree, and a movie/corpus. If you are porting
this to a different ROM or you have a movie file, they are how we validate
correctness; they are not part of a standard local build. See `AGENTS.md` for
details. The main ones:

- `tools/tas-run.sh <build dir> <out dir> [frames]` — replays a movie and
  compares per-frame state.
- `tools/save-corpus-run.sh <exe dir> <out dir>` — replays a corpus of
  story-point save states.
- `tools/cosim.sh` — differential co-simulation against the interpreted
  reference, checkpoint by checkpoint.

`tools/tas-run.sh` and `tools/save-corpus-run.sh` also need the movie /
`.srm` corpus they replay, which are ROM-derived and not in this tree, so they
only run if you supply your own.

## Known limits

**This build cannot be regenerated byte-identically from the committed
configuration.** Two different regenerations of the same tree, with the same
framework revision and the same recompiled C directives, may produce
`src/gen/` trees that differ. This has several practical consequences:

- **Don't diff the generated C against a reference copy to verify a build.** It
  will differ even for a "clean" build. The program's behaviour and state hashes
  are what gate correctness, not source identity.
- **Don't blame it on your tools.** `regen.sh` is deterministic *for a given set
  of build inputs* (framework revision, directive inputs, ROM), and a
  third-party reproducer who follows the steps above gets a program with the
  same emitted-program manifest digest — but a different tree from an earlier
  `regen.sh` in your checkout is *not* a sign of corruption.
- **Check it instead of guessing.** `tools/gen-lock.sh --print` prints a lock over
  the generated program on disk — manifest digest, file and byte counts, the
  directive-file digests, the framework revision that emitted it — and
  `tools/gen-lock-check.sh` compares a recorded lock against what is now on disk.
  That is the honest way to answer "did this build use the program the tree says
  it used?", and it says so without the source diff against a copy that cannot
  tell you.
- **The structural gate catches it before the compiler does.** Deleting a
  `ram_routine` directive from `port/recomp/*.cfg` while leaving the generated
  tree behind is the error to avoid: `tools/directives-check.sh` reports *"no
  committed ram_routine directive, but N guard row(s) and M body(ies) in the
  generated tree — a body needs a blob to guard"*. The check is what stops a
  directive edit from producing a generated tree that guards code it no longer
  has a blob for.

- The main known contributor is the recompiler's use of timestamped temporary
  directories and module hashes that depend on the build path. It is not a
  correctness defect; correctness is proved by the co-sim and corpus gates, not
  by reproducible byte-for-byte artifacts.

**No modding *documentation* exists.** The build force-enables the framework's
`.snesmod` loader (`SNESRECOMP_ENABLE_MODS` is `FORCE ON` in
`port/CMakeLists.txt`, because the launcher's Mods page, the loader, the
trusted-plugin registry and netplay's mod-set gate all hang off that one switch)
and stages `port/mods/preloaded` beside the executable, so the binary does accept
mod packages and can install `.snesmod` archives through the launcher's Mods
page. The catalog it stages is tracked but empty (`mods/preloaded/packages/`
holds only `.gitkeep`), and apart from the framework's own
`docs/MOD_PACKAGES.md` nothing here documents a package format; this port ships
no content-loading plugin API of its own and no guide to replacing the game's
assets at runtime. If you need to change the ROM's data at build time, you are
expected to patch the image and regenerate `src/gen/` from your own ROM — and you
cannot redistribute that generated code.

**The Enhanced edition is wired into this build but no Enhanced tree ships here.**
`src/gen-enhanced` is an OPTIONAL second program module (`port/CMakeLists.txt`),
so the framework's multiple-modules-in-one-binary support *is* used by this port:
Vanilla and Enhanced sit beside each other and the edition is chosen at game
start (ADR 0002), with the Enhanced image resolved by `port/src/ff-edition.c` —
from `FF3_ENHANCED_ROM` if you set it, and a module that reports absent is
reported, not hidden (`port/src/ff-edition.c:58`). `port/rom_identity.txt` carries
the Enhanced digests. Because the generated Enhanced tree is absent here, a clean
clone builds Vanilla only. The port's build comment names the generator
invocation (`v2_emit ... --module-id enhanced --module-prefix enh
--no-link-closure-check` into `src/gen-enhanced`) if you want to generate it; the
Enhanced ROM it gates on is a patched image you must supply, exactly as for
Vanilla.

Other limits of this public snapshot:

- **Desktop host is Linux-only.** The framework supports Windows and macOS; this
  port's build scripts are Linux-first and untested elsewhere. The headless
  driver (used by the regression gates) may work on other platforms.
- **No WASM build here.** The web build is separate and not included.
- **No packaging.** There is no `.deb`, Flatpak, AppImage, or installer.
