# Rules for contributors and AI assistants

1. Never commit a ROM, a ROM patch, generated C, a savestate, a save file, an
   input movie, a recorded session, a screenshot of the game, or a byte dump of
   the cartridge. Run `python3 tools/check-public.py --git` and
   `bash tools/check-no-rom.sh --strict` before every commit.
2. Never paste disassembly or generated C into an issue, a pull request or a
   chat with a hosted model. Addresses, register names and mnemonic names are
   fine; the code bytes are not.
3. Scripts find the repository root from their own path and keep scratch files
   under `build/` (ignored). No absolute paths, no host names.
4. A change to the framework is a patch in `patches/snesrecomp/`, applied by
   `tools/fetch-sources.sh` to every checkout. Only gated changes go in that
   directory, and a runtime behaviour change ships behind an environment lever
   that restores the old behaviour.
5. A change is done when the gates in TESTING.md pass and the results still
   match the expected-results table, or the table is updated with the reason.
   Say which gates you ran.

## This repository

- `port/src/gen/` is generated from the player's cartridge: never committed,
  never edited by hand. Fix the configuration or the framework and regenerate.
- `port/recomp/*.cfg` hold addresses, widths and symbols. A `ram_routine`
  directive carries a snapshot of guest code bytes and must never be committed
  here; the development tree's snapshots were removed from this tree on purpose
  (see `port/README.md`).
- `port/recomp/names.toml` holds names derived from our own evidence. Names
  copied from a third-party disassembly do not go into committed files;
  `tools/local_names.py` applies such names to a build copy only.
- After `port/tools/regen.sh`, run `tools/gen-lock.sh` so `port/gen.lock`
  describes the program on disk; `tools/cosim.sh` refuses to run otherwise.
- A change to compiled coverage must leave the playthrough's total guest cycles
  (`of`) unchanged and must pass both co-sim windows (TESTING.md §5). A change
  that moves `of` is a timing change and needs its own justification.
- Keep `JOBS` modest when building the generated tree next to running hosts.
- The working rules behind the tools, each with the failure it prevents, are in
  [docs/CONVENTIONS.md](docs/CONVENTIONS.md).
