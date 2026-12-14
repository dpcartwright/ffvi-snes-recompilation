# Where the interpreted work is: a handful of named routines

Measured 2026-12-09 by joining each capture's per-site instruction costs to the routine owner (the
`.dbg` label at or below the site). Artifacts: `build/name-overlay/join-top100.tsv`,
`dbg-labels.json`, `harness-*.txt`, and the report at `build/name-overlay/REPORT.md`.

## Provenance (this is the part that matters)

| axis | capture | interpreted insns | `rom_sha256` | `program_digest` |
|---|---|---|---|---|
| playthrough | `build/cov-playthrough2` | **117,765,309** | `10eccc5d2fab…` (vanilla ff3) | `5dede0b5e6ee` |
| corpus (55 saves) | `build/cov-current` | 357,778,663 | `10eccc5d2fab…` | `96660eaa8912` |

**Caveat, stated up front:** the playthrough capture's 117.8 M is *not* the 885k measurement's
172,764,962 — the capture covers a subset of the run. **These shares are shares of that capture**, not
of the full 885k denominator, and the two axes are not comparable to each other. What they are good for
is *ranking*: which routines dominate the interpreted work, in a fixed, digest-tagged artifact.

## The ranking (playthrough capture; share of that axis)

| routine | address | share | a committed `[[func]]` entry? |
|---|---|---|---|
| MenuNMI | `0xC31387` | **15.94 %** | no |
| NoMapLoad | `0xC000AA` | **12.33 %** | no |
| **WaitVblank** | `0xC00564` | **10.41 %** | **yes** |
| DoneScroll | `0xC00204` | 7.21 % | no |
| MenuLoop | `0xC301BA` | 5.74 % | no |
| FieldIRQ | `0xC00262` | 5.72 % | no |
| FieldNMI | `0xC00182` | 5.28 % | no |
| CheckEntrances | `0xC018A3` | 4.30 % | **yes** |
| BattleLoop | `0xC20019` | 3.97 % | no |
| WaitVblank (second instance) | `0xC11A24` | 3.35 % | **yes** |

Corpus capture, for contrast: `ExecTasks` `0xC311B0` 11.93 % (in table), `UpdateSpriteAnim`
`0xEE468E` 7.60 %, `NoMapLoad` 7.58 %, `WaitVblank` 6.90 %, `InitSound` `0xC50034` 5.02 %,
`WorldNMI` `0xEEA728` 4.78 %.

## What this means for the plan

1. **Roughly ten named routines carry most of the interpreted work.** That is the P1 map, and it turns
   P3 from "port routines" into a short, ordered, evidence-backed list.
2. **The largest single target is already table-resident and call-reachable**: `WaitVblank` at
   `0xC00564` plus its `0xC11A24` instance is ≈13.8 % of the capture's interpreted instructions (build
   `cov-playthrough2`, program `5dede0b5…` — **not** the current program; an **instruction** share of that
   capture's interpreter total, *not* cycles and *not* the 885k denominator behind the 1.5657 % headline,
   so the two shares must not be subtracted), and both
   addresses already carry a committed entry — so `hle_func` applies to them today, with no new config.
   Its sites (`0xC00566`, `0xC00568`) are the NMI wait loop, and `$C00566`/`$C11A26` are already declared
   idle polls, which is why the loop is visible here at all.
3. **Most of the rest are named but not in our symbol table** (`MenuNMI`, `NoMapLoad`, `DoneScroll`,
   `MenuLoop`, `FieldIRQ`, `FieldNMI`, `BattleLoop`, `WorldNMI`, `InitSound`, `UpdateSpriteAnim`). Naming
   them in the committed tree is a licence question (below), but *porting* them needs only new `[[func]]`
   entries, which is a config action. `--cfg-roots` is not the tool: it was measured on 2026-12-09 to
   take roots 2509→7019 and AOT-eligible 3510→10920 with a regeneration cost, and is documented as
   not to be used.

## The naming gate, answered honestly

`tools/check-no-rom.sh:44-52` rejects any committed name that is not `sub_BBAAAA` or a framework vector
name. The reason is a licence decision, not ROM derivation: the `.dbg` labels come from
`everything8215/ff6` (**GPL-3**), and **owner decision 2026-12-02 (GPL option 2)** keeps them out of the
committed tree (documented at `tools/local_names.py:6-11`). The gate is therefore **right**, and neither
the plan's earlier "amend the gate" framing nor this document's predecessor should stand: there is no
neutral amendment that admits `.dbg` names.

What *is* available, and it is enough for the owner's goal:

- **Locally, today, no policy change.** `tools/local_names.py apply port/recomp/symbols.toml
  external/ff6/build/en/rom/ff6-en.dbg <out>` — exercised: **2422 readable names over 2470 entries**;
  and `tools/import_symbols.py --with-names` regenerates 2413 readable from the `.dbg` alone. A developer
  who wants to read `WaitVblank`/`Decompress`/`LoadWorldMap` instead of `sub_C00564` can have it now.
- **Committing names requires names that are ours.** GPL-derived labels cannot be committed under the
  2026-12-02 decision; LLM- or human-authored names are not GPL-derived and are a different question, with
  the survey's accepted claims (a 4,177-entry generated list) as the obvious
  candidate source. That is an owner call, not a tooling gap.
- **`strip` is destructive to any overlay**: exercised end to end — a 2406-readable candidate survives
  `apply` (which adds 0 and passes non-`sub_` names through) but `strip` rewrites all 2406 to `sub_*`
  (`tools/local_names.py:34-40,52-58`). So there is no overlay that survives the commit path; only an
  allow-list can, which is the same licence decision seen from the other side.
