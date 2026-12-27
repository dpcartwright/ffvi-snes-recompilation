# FinalFantasyIIISNESRecomp

A static recompilation of *Final Fantasy III* for the Super NES (the North
American release of *Final Fantasy VI*) to C, built as a native program. It runs
the US cartridge, revision 1 (v1.1), and nothing else.

It is built on [snesrecomp](https://github.com/RetroPortingToolKit/snesrecomp):
the recompiler turns the game's 65816 code into C, and the framework's runtime
provides the SNES hardware around it, with an interpreter for any code the
compiled program does not cover. This repository holds the game layer: the
recompiler configuration, the host code, our framework patch, and the tools that
measure how much of the game still runs interpreted and check the compiled
program against an all-interpreted build of itself.

> **You need your own copy of the game.** No ROM, no patch, no save and no
> generated C is in this repository or its releases. The build reads your
> cartridge image and refuses any other.

## Status

Figures below are the development tree's records (the dated notes are not
published; see [docs/README.md](docs/README.md)). They were measured **with** the
captured WRAM code bodies this public tree does not carry (see *What differs in
this tree*), so they describe the development configuration, not a build of this
tree.

- The game builds and runs natively from the owner's cartridge image.
- Over the 885,173-frame input of TASVideos movie 549M, the compiled program left
  43 instructions (152 guest cycles) to the interpreter out of 40,302,065,620 guest
  cycles, with the same figures on x86-64 and arm64. The residual is accounted per
  address in [docs/research/59-residual-152-accounting.md](docs/research/59-residual-152-accounting.md).
- The compiled build agrees with the all-interpreted build of the same program in
  the framework's co-simulation: 60 checkpoints at a 100-frame stride, and 6,370
  checkpoints over a scripted New Game. See [TESTING.md](TESTING.md).
- `port/recomp/names.toml` carries 1,041 routine names we derived from our own
  evidence (call shape, registers touched), and the recompiler applies them to the
  generated C.

## What differs in this tree

The development configuration compiles 121 routines the game copies into WRAM and
runs from there. The recompiler can only compile such a routine from a snapshot of
its bytes, so the development tree commits those snapshots in
`port/recomp/bank7e.cfg` (`ram_routine` directives). They are the game's own code,
so they were removed from this tree; the comments that describe each one remain.
The framework checks every WRAM routine against its snapshot at run time and hands
anything without a matching snapshot to the interpreter, so a build of this tree
should run those 121 routines interpreted. That has not been measured yet, and
neither has a build from a clean clone of this repository: treat both as open.

## The cartridge

| Edition | What you supply | Size | SHA-256 |
|---|---|---|---|
| US, revision 1 (v1.1) | *Final Fantasy III (USA) (Rev 1)*, headerless | 3,145,728 bytes | `10eccc5d2fab81346dd759f6be478dcb682eef981e8d3d662da176e1f9a996bc` |

CRC32 `c0fa0464`. A copier header is stripped before use. Details and the other
digests: [`rom/README.md`](rom/README.md).

## Quick start

```sh
tools/fetch-sources.sh --oracle-skip                  # framework at the pinned commit + our patch
cp rom/<your image> vanilla/ff3_us_v1.1.sfc            # headerless; see rom/README.md
bash port/tools/regen.sh --rom vanilla/ff3_us_v1.1.sfc # writes port/src/gen (never commit it)
cmake -S port -B port/build -DCMAKE_BUILD_TYPE=Release
cmake --build port/build -j4
port/build/FinalFantasyIiiSNESRecomp vanilla/ff3_us_v1.1.sfc
```

The full recipe, including the Rust toolchain the recompiler's analyzer needs and
the console-only SDL option, is in [BUILDING.md](BUILDING.md).

## Repository map

| Path | What it is |
|---|---|
| `port/` | The game layer: `recomp/` configuration (bank configs, symbols, authored names, generation recipe), `src/` host code, `headless/` and `cosim/` drivers, CMake |
| `patches/snesrecomp/` | Our patch over the pinned framework, applied by `tools/fetch-sources.sh` |
| `tools/` | Fetch, build and gate scripts, the measurement and diagnosis tools, and their unit tests |
| `replay/` | Scripted input timelines for the reference emulator and the port (`*.port.txt`) |
| `docs/` | Decisions and research notes that explain the method, and the project conventions |

## Licence

Our code is under the PolyForm Noncommercial License 1.0.0 ([LICENSE](LICENSE)).
Third-party components and their licences are listed in
[THIRD_PARTY.md](THIRD_PARTY.md). The game, its content and anything generated
from it belong to their rights holders; this repository grants no rights to them.

*Final Fantasy* is a trademark of Square Enix. This is a fan project, not
affiliated with or endorsed by Square Enix or Nintendo.
