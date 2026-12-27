# docs/

| Path | What |
|---|---|
| `CONVENTIONS.md` | The working rules behind the tools, each stated with the failure it prevents |
| `decisions/0001-static-recompilation-on-snesrecomp.md` | Why static recompilation on snesrecomp, C as the core language, the disassembly as the authority, and an emulator only as a test oracle |
| `decisions/0029-capture-derived-build-inputs.md` | Why the development tree commits capture-derived directives, including the WRAM code snapshots this public tree removes |
| `decisions/0033-close-the-residual-by-measurement.md` | How the interpreted residual is ranked and attacked: measure first, roots at entries, dispatch tables from the manifest's demands |
| `research/59-residual-152-accounting.md` | The last 152 interpreted guest cycles of the 885,173-frame playthrough, per address |
| `reviews/2026-12-06-measurement-practice.md` | A review of the project's own instrumentation practice: what a probe may do to the machine it measures, and the gates that follow |

These are dated records of the development tree, kept as written apart from
the removal of private host and repository names. They describe the
development configuration, which carries the WRAM code snapshots this tree
does not (see `port/README.md`).

Comments in the code and these notes often cite other development notes:
`docs/status/<date>-….md`, `docs/research/<NN>-….md`, `docs/plan/…`,
`docs/STATUS.md`, and decisions 0002, 0030-0032 and 0034. Those working notes
are not published (several carry byte dumps, host details or work on a second,
patched edition outside this release); the findings that matter are summarised
in the files above, in the tool headers and in TESTING.md. Citations of
`docs/CONTENT_VARIANTS.md`, `docs/FRAME_MODEL_HOSTS.md`, `docs/IDLE_POLL.md` and
`docs/MOD_PACKAGES.md` refer to the framework's documentation in
`external/snesrecomp/docs/`.

Paths under `build/` (for example `build/cov-*`, `build/manifests/`) and
`authority/` that appear in tool headers are local outputs: they are created by
the tools when you run them and are ignored by git. A few tool comments also
mention the development tree's CI configuration and its model-assisted survey
tools; neither is part of this repository, and nothing here depends on them.
