# Third-party components

Nothing third-party is vendored in this repository. These are fetched or
supplied at build time:

| Component | Licence | How it is used |
|---|---|---|
| [snesrecomp](https://github.com/RetroPortingToolKit/snesrecomp) (recompiler and runtime) and its submodules (recomp-net, rbengine, the recomp shared cores) | PolyForm Noncommercial 1.0.0; its own `THIRD_PARTY_ATTRIBUTION.md` lists its components | Fetched by `tools/fetch-sources.sh` into `external/` at the commit in `external.pins`; our patch in `patches/snesrecomp/` modifies it |
| [everything8215/ff6](https://github.com/everything8215/ff6) disassembly | GPL-3.0 | Fetched by `tools/fetch-sources.sh` as a reference only. `tools/build-ff6.sh` rebuilds it from your cartridge; `tools/export_ca65_authority.py`, `tools/import_symbols.py` and `tools/local_names.py` read its build output locally. None of its code is committed here and the committed symbol names are our own; comments in `port/`, `tools/` and `docs/` cite its file names, line numbers and some of its labels so a reader can find the code being described |
| [cc65](https://github.com/cc65/cc65) V2.19 | zlib | Fetched and built by `tools/fetch-sources.sh`; assembles the disassembly |
| [snes9x](https://github.com/snes9xgit/snes9x) | snes9x licence (non-commercial) | Fetched, patched with the framework's `snesref` patch and built by `tools/fetch-sources.sh` for the test harness only; never linked into or shipped with the port |
| [SDL](https://github.com/libsdl-org/SDL) | zlib | SDL 2 is built by `tools/fetch-sources.sh` for `snesref`; the game links SDL 3 or SDL 2 from your system or the framework's pinned source build |
| Rust toolchain, Emscripten SDK (Docker image), CMake, a C/C++ compiler | their own licences | Toolchains installed by you |
| TAS 549M by erokky | TASVideos' terms | You download it from TASVideos; it is never redistributed here |

The game itself, and everything generated from it (`port/src/gen*`, builds,
dumps, recordings), belongs to its rights holders.
