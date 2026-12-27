# port/

The game layer, in the layout of the framework's game template:

| Path | What |
|---|---|
| `rom_identity.txt` | The cartridge digests the build and `tools/regen.sh` check |
| `framework_pins.txt`, `VERSION` | Template scaffolding; the framework pin that counts is `../external.pins` |
| `recomp/` | Recompiler configuration: `bank*.cfg` (function, exit-width and dispatch directives), `symbols.toml`, `names.toml` (our authored names), `generate.toml` (the generation recipe) |
| `src/` | Host code: `game_rtl.c` (frame driver and game-specific runtime glue, the movie input hook), `main.c`, `host_contract.c`, `ff-edition.c`, `customization.c`, `gen_stubs.c` |
| `headless/` | `ff3_headless`, the windowless hash driver (`-DFF3_HEADLESS=ON`) |
| `cosim/` | The framework's game-neutral interpreter reference, for `tools/cosim.sh --ref interp816` |
| `mods/preloaded/` | The (empty) mod catalog staged beside the executable |
| `tools/regen.sh` | Regenerates `src/gen/` and `recomp/funcs.h` from your image |
| `scripts/package_release.sh` | Drives the framework's packager (not part of the documented recipe) |
| `CMakeLists.txt` | Native build |

`snesrecomp` (a link to `../external/snesrecomp`), `src/gen/`, `recomp/funcs.h`,
`gen.lock` and the build directories are created locally and ignored by git.

## `recomp/bank7e.cfg` in this tree

In the development tree this file carries 121 `ram_routine` directives. Each
names a routine the game runs from WRAM, its entry register widths, and a
snapshot of its bytes captured from a run; the recompiler compiles the routine
from that snapshot and the runtime only enters the compiled copy while the live
WRAM bytes still match it. The snapshots are the game's own code, so every
`ram_routine` line was removed when this tree was assembled. The comment lines
that record each routine's address, widths, return offset and hit count are
kept, and so are the exit facts and WRAM dispatch tables that follow them.

Consequences: a build of this tree compiles none of those routines and runs them
in the interpreter, which costs speed and compiled coverage, not correctness. This
has not yet been confirmed by a build and run of this tree (TESTING.md §6).
`tools/ram_routines_from_capture.py` regenerates the directives from a tier-2
capture of your own runs (`SNESRECOMP_TIER2_CAPTURE=1`) if you want the coverage
back locally; do not commit the result.

See [../BUILDING.md](../BUILDING.md).
