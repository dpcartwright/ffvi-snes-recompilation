# Fork: mid-movie co-sim entry + first-mismatch observability (2026-12-05)

## Merge status and re-pin

The branch `ffvi/cosim-mid-movie-load-state` (commit `0a798e09`) is pushed to
the fork. It is **not** merged into `main` yet: `main` is a protected branch, and
with the available git credentials (unauthenticated API; `glab` shows no token,
`401`) a direct push to `main` is blocked by the forge protect policy — a
fast-forward there would bypass the project's own review gate, so I did not
attempt it. The MR to open (or merge if the owner has the role): a fork MR against branch `ffvi/cosim-mid-movie-load-state` (URL redacted)

The branch also carries the per-command socket-timeout fix (from the prior
`ffvi/cosim-sock-timeout` branch), so it supersedes that branch — it can be
merged instead of merged-then-rebased. **Do not re-pin `external.pins` until
this MR is merged** — the pin names the pinned commit, not a branch. After it
lands, the owner re-pins `snesrecomp` to `main`'s new SHA; the vendored checkout
`external/snesrecomp` is then
refreshed (read-only now; do not rebuild during another concurrent run).

I could not merge without a forge token or a protected-push role. If the
owner wants the merge done from here, give me a forge token with the
`api`/`merge` scope (or set a GlSh token), and I will open and merge the MR;
the branch is ready and verified to compile cleanly.


## What the change does

1. **Mid-movie entry.** The host's `--load-state` (already present) loads an
   entry snapshot before the first frame; `--save-state-at N` (new) runs the
   frame loop to guest frame N and writes one snapshot to `--save-state-path`
   (default under the save root; `SNESRECOMP_SAVE_ROOT` moves the root), then
   exits. This is the inverse pair of `--load-state`: save, then resume. A
   debugging session that just failed at frame K produces the entry state at K
   in minutes instead of replaying 2.1 hours from frame 0.
2. **Ruler stitch, not cp.** The comparison keys on the **guest ruler**
   (`master_cycles`, the `mcyc` field in the `sub`/`step`/`chain` reply), not on
   the side's `cp` counter — `cp` restarts at 0 in a resumed process while the
   ruler (carried in the snapshot) continues from the entry frame. A resumed
   side stays aligned against a continuous one; a `cp` skew is still reported,
   but only as a harness-assertion signal, never as the match key. (The prior
   run proved single-side resume reproduces the next 5 checkpoints on
   `cpu,ram,ppu,dma,cart` with `master_cycles` continuing across resume; see
   docs/research/32.)
3. **First-mismatch observability (Main's priority).** The subsystem table was
   being read only at the decision checkpoint — after `--transient-grace`
   stepping — so a table printed for a divergence at cp K actually described
   cp K+grace. The table is now captured at the **first** mismatch of every
   episode, before any grace stepping (`capture_first_mismatch`), and printed
   as the decisive table labelled with its cp; the later decision table is
   printed only if it differs, labelled "decision". Transients record the
   first-mismatch split (`transients` is now `(first_cp, g, split)`); the
   summary groups by split, so a log names which subsystems flickered. The
   expensive `cpu`/`dev`/`window` dumps stay gated to the single-event fatal
   report, never per-episode. `--divergence-report FILE` persists every
   episode's first-mismatch table to a file.

### Branch fixes (Main's review, 2026-12-05)

`d65e131c` (supersedes `0a798e09`) addresses three things found in review:

1. **No mislabeled field in the artefact.** `capture_first_mismatch` no longer
   takes a `ruler` parameter — the print site passed `cp` twice, so the report's
   `ruler` field had the checkpoint index's value. The line is now
   `episode cp=<index> mcyc=<ruler>`, each field named for what it is.
2. **Entry-ruler assertion.** The coordinator now checks, at the first step,
   that the two sides' entry rulers (master_cycles) are equal and dies with a
   message naming both rulers and both state paths otherwise. A wrong snapshot
   path, a snapshot for the wrong frame, or a silently-failed load would
   otherwise make the pair compare different guest frames forever and halt at
   cp 1 with a mismatch that looks like a guest bug. `--allow-ruler-skew` is
   the only escape hatch.
3. **No no-op flag.** The coordinator's `--save-state-at` was a no-op
   (it only forwarded `--load-state`; the host had to be told `--save-state-at`
   itself). It is removed — a flag that exists to be typed twice is a trap. The
   host's `--save-state-at` is the only entry-snapshot producer, and the
   coordinator's `--a-load-state`/`--b-load-state` are the only mid-movie load
   path. The `--a-load-state` help now names the producer and the assertion.

## Load path and snapshot contents

The host's `--load-state` path already existed (the `args.load_state` block in
`runner/src/desktop/host_main.c`, calling `RtlLoadSnapshot` + `GameReset`). It
is a host CLI flag, not a new one, so **mid-movie resume works with the pinned
binaries as they are** — the AOT build at `3dbf8bd2` already takes
`--load-state`. Only `--save-state-at` (the entry-state producer) needs the
fork's rebuild. Both features are host-side and engine-agnostic (the all-LLE
reference is a host build too), so either side can load the entry state with
`--load-state`.

The snapshot the new `--save-state-at` writes is the ordinary `RtlSaveSnapshot`
blob — the same `snes_saveload` the in-game save slots use, so its contents
are verified against the game's own state, not a bespoke one. It is
**complete and closed**: `RtlSaveSnapshot` writes the file with `fopen`+`fclose`
(`common_rtl.c`), and the new teardown calls it **after** `state_trace` is
closed and before the loop's own `HostCleanup`/`return` (`host_main.c`,
`RtlSaveSnapshot(g_save_state_at_path)` in the post-loop teardown). It carries
the two ruler fields the stitch depends on:

- **`master_cycles`** — the `g_cpu.master_cycles` field, serialized by
  `cpu_saveload` (`cpu.c:53` — a byte range over the whole `Cpu` struct, so
  `master_cycles` is inside it). The loader re-derives `beamMasterLast` from it
  (`RtlLoadSnapshotFromMemory`, `g_snes->beamMasterLast = g_cpu.master_cycles`).
- **`snes_frame_counter`** — carried in the rollback residue that
  `RtlSaveSnapshot` writes for games that register the callback
  (`r->frame_counter = snes_frame_counter` in the residue capture); on load the
  game restores it via the `state_load_extra` chunk. `--save-state-at` is a
  `SNES_COSIM`-only path and the cosim game builds register the callback, so
  the counter is present exactly where the feature is used. (For a game that
  does *not* register it, the frame counter would restart from 0 on resume —
  the entry-ruler assertion would then fire on a resumed pair, which is the
  correct, non-cosmetic signal rather than a silent misalignment.)

So on the resumed side: the snapshot restores the guest frame (`pc`, all
registers, WRAM, the master clock) and the ruler continues; the new host
`GameReset()` runs `on_reset` (the game's own reset hook), not
`RtlReset`/`snes_frame_counter = 0`, so the frame counter carries over.
`master_cycles` is monotonic across a soft reset and is what the load path
re-derives from the restored `g_cpu`, so the resumed side continues the ruler
from the entry frame — exactly as the prior run proved for the save-slot
resume path.

## Scope caveat — do NOT trust the old table

`docs/status/2026-12-05-cosim-first-hard-divergence.md` published its
subsystem table for the first **hard** divergence at **cp 3368**, but the table
was captured at the **decision** checkpoint **cp 3568** — the transient-grace
loop (`--transient-grace 200`) walked the run 200 checkpoints (40 000 guest
frames, ~11 min) past 3368 before reading the table. The table is therefore
**cp-3568-scoped**, not a statement about the state at 3368. A CPU-visible
split at 3368 that reconverged while WRAM stayed dirty would look identical at
3568, so the old "CPU/PPU/DMA/cartridge identical" line does **not** exonerate
the CPU at 3368. The harness now captures the table at the first mismatch, so
the next run's table is genuinely at the divergence; re-derive any CPU/PPU
exoneration only from the corrected run (one-command proof:
`/tmp/cosim-mid-movie-validation.sh`).
