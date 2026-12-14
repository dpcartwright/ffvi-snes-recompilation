# 0034 — Keep the GPL-3.0 routine name map in a companion repo, consumed at build time

Status: **accepted** (2026-12-13; owner veto window per `docs/plan/phases.md` "gates are
self-accepted: the runner runs the gate and reports, the owner can veto") · Deciders: owner (ADR 0002)
Relates to: ADR 0029 (capture-derived build inputs as the one committed exception),
`tools/fetch-sources.sh` / `external.pins` (the pin and fetch mechanism this extends),
`tools/local_names.py` (`apply`/`strip`, the consumer of the name map),
`tools/check-no-rom.sh` (enforces no committed disassembly names), README "Legal posture".

## Context

The game repo is under the PolyForm Noncommercial 1.0.0 licence. Its readable routine names come
from the everything8215/ff6 disassembly, which is GPL-3.0, so the disassembly is fetched at build
time into the git-ignored `external/ff6/` and never vendored — only address-only names (`sub_BBAAAA`,
framework vectors) may sit in committed symbol files, and `tools/local_names.py apply` injects the
real names at build time.

We now have a derived artifact — a small, filtered name map (43,974 lines: 43,973 `sym` records plus
the version header) — that is a *derivative work* of that GPL-3.0 disassembly and therefore carries
the GPL-3.0 itself. PolyForm Noncommercial 1.0.0 is not a free licence (it forbids commercial
use), and GPL-3.0 cannot be combined with it in a single combined work: each component of such a
work would have to satisfy both licences, and no one can grant permission to keep a name map both
free (GPL) and non-commercial (PolyForm). They may only be distributed as separate works, each
under its own licence.

The map now lives in its own repository, a companion repo, published under GPL-3.0
with its own LICENSE, `labels/ff6-en.dbg`, `labels/names.tsv`, `tools/export_labels.py` and README.
This decision records that split and how the game repo consumes it without ever copying GPL-3.0 text
into the game repo's own history.

## Decision

1. **The name map never enters the game repo.** No label name and no assembly from the map is ever
   committed to the PolyForm repo — neither in `external/` (which is git-ignored anyway) nor in a
   tracked file. The game repo references the companion by URL only. `tools/check-no-rom.sh` stays
   the standing guard that no disassembly name reaches a committed symbol file.
2. **It is fetched, pinned and never vendored**, exactly like every other `external/` input. The
   companion is cloned by `tools/fetch-sources.sh` into `external/ff6-labels-gpl/` from
   the companion repository URL and checked out at the SHA in
   `external.pins` (`ff6_labels_gpl =
   a companion repo commit (59764740…)`,
   5976474), so the fetch is reproducible just like `snesrecomp`, `ff6`, `cc65`, `snes9x` and `sdl2`.
3. **It is the same artifact `tools/local_names.py apply` consumes.** `apply` reads its `.dbg` label
   file from the command line; pointed at `external/ff6-labels-gpl/labels/ff6-en.dbg` it produces the
   same output as pointed at the full upstream
   `external/ff6/build/en/rom/ff6-en.dbg`. Equivalence was proven before this split was adopted: both
   print `applied 2436 local names` and the named `symbols.toml` comes out byte-identical, sha256
   `a88abe44029ff40df219db3e890e00ef645bede81c709791f98f8ea8f2bdf781`. So the companion is not a
   second source of names — it is a filtered subset that resolves to the identical build.

## Consequences

- `tools/fetch-sources.sh` gains one fetch block (after the `ff6` block) and `external.pins` one
  line; `.gitignore` already covers `external/`, so nothing else changes in the committed tree. No
  `external/` content is committed, so `tools/check-no-rom.sh` is unaffected.
- The full-playthrough and corpus gates are unaffected: the build's name map is byte-identical
  whether it is applied from `external/ff6/...` or from `external/ff6-labels-gpl/labels/...` (the
  equivalence proof above), so `of` and every derived gate carry over unchanged.
- **Residual open item — the companion is currently PRIVATE.** A third party who clones the game
  repo and runs `tools/fetch-sources.sh` will fail to clone `ff6-labels-gpl` (it is not yet
  publicly readable) and therefore cannot reproduce the named build; only `external/ff6` (the
  public upstream) can be fetched today. This is a deliberate, recorded open item, not an error: the
  split is in place now so the game repo has no GPL-3.0 text, and the companion can be published
  (or an equivalent public mirror added to `external.pins`) whenever the owner chooses. Until then the
  private companion is only a build-time convenience, exactly like a private package registry.

## Update 2026-12-13 (owner decision)

- **The companion repo stays PRIVATE, deliberately, for now.** The open item recorded above (third
  parties cannot clone it to reproduce a named build) is therefore an accepted limitation, not a
  defect awaiting a fix. Consequence: knowledge-sharing with `everything8215/ff6` currently runs in
  the inbound direction only (we consume their names; our measurements are not yet publishable
  through this repo). Flip visibility if and when we decide to publish our coverage data.
- **No relicensing.** The core stays PolyForm Noncommercial 1.0.0 and the companion stays GPL-3.0.
  Both are unchanged, and the split documented above remains the boundary.
