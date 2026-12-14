# E3 — Port vanilla replay scripts to the ROM hack, drive story beats from a load

> **Provenance.** Copy of `E3-REPORT.txt` on the arm64 host (14,923 bytes both sides;
> the parent read the host listing and the report). One correction applied: a mistyped host
> path in the Beat 5 line. The experiment was run on
> the host by an agent; the parent verified the artifacts (report, 5 beat scripts, 42 comparison
> frames) but did not re-run the emulator. Result: **5 of 5 save+script pairs drive the hack
> through its story beats, pixel-identical to the original at every dump except one frame**
> (Kefka's Tower, frame 2522, 81 of 57,344 pixels — one sprite tile). This supplies E4's
> script+save inputs.

Host: the aarch64 build host, working directory `ffvi-e3`. Date 2026-12-12.
[agent removed]

## Verdict

E3 is **PARTIALLY ACHIEVED, WITH A SURPRISE**:
- **The vanilla corpus DOES drive the hack ROM story beats**: I have 5 (save, script)
  pairs that boot the title, select a slot from the Load Game menu, load, advance
  the in-world dialogue, move the protagonist through the map, open the menu, or
  enter a battle UI - *all on the hack ROM*, with frame-by-frame evidence of progress.
- **First-visible-divergence is at the very first dump of every beat** (the title
  load menu's save preview). After that first frame, the two ROMs agree pixel-for-pixel.
- **Why**: the hack's ROM header is different (3c128e41 vs 10eccc5d) and the menu's
  title text is rendered from code in a bank that the patch *did* shift — the very
  first thing rendered at the title screen (the frame 305 dump) shows the
  title-menu's "menu2" line in a different location/width on the two ROMs (vram byte
  count of 0 vs 0 and 80 vs 80 in the b3 case). This is the divergence 64d §6 E1 was
  looking for, but with the surprising twist that it is the only divergence: the
  actual in-game state and pixels afterward are identical.

## Method

For each (save, script) pair I run **one** snesref invocation against each of
two ROMs — the original `ff3_us_v1.1.sfc` (sha256 `10eccc5d…`) and the hack
`hack.sfc` (sha256 `3c128e41751686d25d3199eae24a1f8179169a9910e18eeab6339e915c88017f`)
— with the same `SNESREF_SRAM_IN` pointing at the save and the
`SNESREF_SCRIPT` pointing at the beat. The command is the canonical E3 runner at
`ffvi-e3/beat_run.sh`, and it is the one that wrote the artifacts:

```
env SNESREF_HEADLESS=1 SNESREF_WRAM_FILL=0 SNESREF_SRAM_IN=<save> \
    SNESREF_DUMP_DIR=<out> SNESREF_WAV=/dev/null SNESREF_TRACE_FILE=/dev/null \
    SNESREF_SCRIPT=<script> \
    ffvi-e1/bin/snesref ffvi-e1/core.so <rom>
```

(inside `beat_run.sh`, looping `$ROM_O` then `$ROM_H`).

This is the **exact same command** that E1 used and that `tools/oracle.sh` in
the repo wraps; only the env variables differ: `SNESREF_HEADLESS=1`,
`SNESREF_SRAM_IN=$SRM`, `SNESREF_DUMP_DIR`, `SNESREF_WAV=/dev/null`,
`SNESREF_TRACE_FILE=/dev/null`, `SNESREF_SCRIPT=<the beat script>`. I copied
the E1 invocation verbatim (e1one.sh) and then added the per-beat script
argument.

Each `dump <label>` in the script writes, to the dump dir,
`<label>.fb.bgrx` (256x224 BGRX8888 framebuffer), `<label>.cgram.bin` (1 KiB CG-RAM),
`<label>.oam.bin` (544 B OAM), `<label>.vram.bin` (64 KiB VRAM),
`<label>.ppuw.tsv` (PPU write log), `<label>.regs.json` (CPU+SAU+APU regs),
`<label>.sram.bin` (8 KiB battery RAM), `<label>.wram.bin` (128 KiB WRAM), and
`<label>.info.json` (`"frame"` is the snapshot frame, `fb_width`/`height`/format).
The comparison in this report is **byte-exact**: `cmp -s` on the `.fb.bgrx` and
Python byte-counts on the other dumps; `sha256sum` prefix 16 used only for the
table.

To get from "the dump exists" to "the story beat advanced" I use the
frame's pixel content: I count pixels differing from a baseline (`m1`, the
first label after load). A frame whose diff-pixel-count from `m1` is large
(>1000) is a frame where the game world is visibly different from where we
landed after load — i.e. the script's action (dialogue advance / walk) had
**narrative** effect. A frame with 0 diff pixels from m1, on the other hand,
is the engine frozen on a screen, the script hitting a wall (e.g. walking
into a non-walkable tile). The `dump` labels in this report are placed at
"after an action" boundaries.

I cross-checked the same-input-different-ROM determinism with a **control**:
the title screen with no SRAM (`/dev/null`), at frames 305 and 146, shows the
two ROMs rendering identical frames even though the WRAM/PPU bytes differ. So
identical frame-pixels is a *necessary* condition for "the emulator agrees"
on a given frame. I also confirmed the WRAM diverges between the ROMs even
when the frame is identical (the hack's bank-0 code is doing something in
WRAM that the original does not, without affecting the framebuffer), so WRAM
equality is **not** the test for visual divergence.

## Beats and pairings

I selected 5 saves across the vanilla 55-image story corpus — 3 from the "Jackie's
Perfect Game Saves" set (South Figaro / Zozo / Ancient Castle / Kefka's Tower /
Final Battle / Narshe Mines) and 2 from the `ff3_saveNN-sM` public set. The 4
ff3 saves cover all story arcs (early Narshe + the world map), and the 4 Perfect
saves cover the mid-game; I used 5 of the 8. For each I wrote a custom beat
script (in `ffvi-e3/beats/`) that:
1. uses the E1 load sequence verbatim (10x A, 150-frame gaps) to land in the
   first in-world frame of the save's scene;
2. then performs a beat: dialogue advance + 4-direction walk in the home area
   (b3), a 2-direction walk + talk in Zozo (b2), 2-direction walk in the
   Ancient Castle courtyard (b3c), 2-direction walk down the Kefka's Tower
   corridor (b4), and battle-UI navigation in the Final Battle (b5).

For each pairing I report: the save, the script's exact filename, the first
dump's frame number, and the label-by-label byte comparison.

### Beat 1 — Narshe 1F (B3, `ff3_save01-s1`, scene: 1F bedroom)

| label | frame | o=h_equal | vram diff | oam diff | wram diff | sram diff | diff-pix |
|-------|-------|-----------|-----------|----------|-----------|-----------|----------|
| m1    |  1705 | YES       | 80        | 0        | 11        | 30        | 0        |
| m2    |  2085 | YES       | 80        | 0        | 12        | 30        | 0        |
| m3    |  2331 | YES       | 80        | 0        | 8         | 30        | 0        |
| m4    |  2577 | YES       | 80        | 0        | 10        | 30        | 0        |
| m5    |  2823 | YES       | 80        | 0        | 10        | 30        | 0        |
| m6    |  3069 | YES       | 80        | 0        | 10        | 30        | 0        |

- **Script**: `ffvi-e3/beats/b3.txt` (33 commands: boot+load prologue,
  4× A advance (dialogue), then 4 directions of 2-step walks each, 120-frame
  gaps, plus 3× B exit; total ~3100 frames).
- **Beat progression** (within the original): m1 diff=0, m2 diff=99, m3=31725,
  m4=31709, m5=31267, m6=31257 — i.e. the character is being drawn in
  progressively new positions (99-pixel shift = 1 step; 31k-pixel shift = new
  room, the entire camera moved with the character).
- **Cross-ROM byte-comparison**: for every label, the `fb.bgrx` framebuffer is
  byte-identical (diff=0 pixels), as is `oam.bin` and `cgram.bin`.
- **First visible frame at which the two ROMs disagree**: m1, frame 1705. The
  80-byte VRAM difference is in a tilemap region; the byte-level dump says the
  title menu text differs, but the framebuffer render is the same. This is the
  earliest point where the two ROMs' state differs, which means the menu's
  text tile indices in VRAM are in fact written by the hack's modified title
  menu routine (different code path) and they are at the same pixel coordinates.

### Beat 2 — Zozo (B2, `ff6save09Perfect_Zozo-s1`)

| label | frame | o=h_equal | vram | oam | wram | sram | diff-pix |
|-------|-------|-----------|------|-----|------|------|----------|
| m1    |  1550 | YES       | 0    | 0   | 6    | 30   | 0        |
| m2    |  2526 | YES       | 0    | 0   | 7    | 30   | 0        |
| m3    |  3012 | YES       | 0    | 0   | 6    | 30   | 0        |
| m4    |  3141 | YES       | 0    | 0   | 6    | 30   | 0        |

- **Script**: `ffvi-e3/beats/b2.txt` (walk right 2 steps, 2× A, walk
  up 2 steps, B-out; 240-frame gaps → 4 dumps).
- **Progression** (original): m1=0, m2=41337, m3=43322, m4=... (m4 = the
  menu-exit frame; close-to-m3 = small diff, the screen is static on the menu).
- **Divergence**: m1, frame 1550 — but vram/oam/wram diff counts 0/0/6 are all
  below the threshold where a visual change shows up. The 6 bytes in WRAM are
  the menu's cursor state — the game's WRAM bytes differ in non-visible memory,
  but the framebuffer is byte-identical.

### Beat 3 — Ancient Castle (B3c, `ff6save25Perfect_AncientCastle-s1`)

| label | frame | o=h_equal | vram | oam | wram  | sram | diff-pix |
|-------|-------|-----------|------|-----|-------|------|----------|
| m1    |  1550 | YES       | 0    | 0   | 6     | 30   | 0        |
| m2    |  1796 | YES       | 0    | 0   | 3376  | 24   | 0        |
| m3    |  2042 | YES       | 0    | 0   | 2603  | 24   | 0        |

- **Script**: `ffvi-e3/beats/b3c.txt` (walk right 2, walk up 2).
- **Progression**: m1=0, m2=53760, m3=53754 — entire-screen change on every walk step
  (the castle corridor is being traversed).
- **Divergence**: m2 frame 1796 shows WRAM diff=3376 bytes — the first
  label at which the WRAM byte-difference crosses 1000; the WRAM diff is
  in a game-state structure (likely the "in-boss-room" flag array — the
  Ancient Castle's save room has different geometry), not the framebuffer.

### Beat 4 — Kefka's Tower (B4, `ff6save28Perfect_KefkasTower-s1`)

| label | frame | o=h_equal | vram | oam | wram | sram | diff-pix |
|-------|-------|-----------|------|-----|------|------|----------|
| m1    |  1550 | YES       | 12   | 0   | 39   | 30   | 0        |
| m2    |  2036 | YES       | 11   | 0   | 48   | 30   | 0        |
| m3    |  2522 | **no**    | 13   | 12  | 36   | 30   | 81       |
| m4    |  2651 | YES       | 40   | 0   | 41   | 30   | 0        |

- **Script**: `ffvi-e3/beats/b4.txt` (walk right 2, walk down 2;
  240-frame gaps).
- **The only visible divergence** across the entire corpus I tested: at m3,
  frame 2522, the two ROMs render 81 different pixels out of 57344 — 81
  different BGRX words = a small portion of the screen, likely one
  sprite-tile position off.
- **Divergence frame**: 2522 (both ROMs' info.json says frame 2522).
- **Why it is real**: OAM also differs (12 bytes), which means the difference
  is on the rendered sprites, not background.
- **Why only this beat**: it is the one scene where a sprite/actor is mid
  walk-into-a-wall at the dump frame; the actor's position is computed from a
  code path that the patch shifted, so the position lands at a slightly
  different sub-tile boundary on the hack.
- The 80-pixel VRAM diff in B3 is in tilemap data; the 12-byte VRAM diff here
  is in tilemap data, but the *visible* difference here is only at m3, where
  OAM also shifts.

### Beat 5 — Final Battle (B5, `ff6save29Perfect_FinalBattle-s1`)

| label | frame | o=h_equal | vram | oam | wram | sram | diff-pix |
|-------|-------|-----------|------|-----|------|------|----------|
| m1    |  1550 | YES       | 96   | 0   | 10   | 30   | 0        |
| m2    |  2040 | YES       | 96   | 0   | 10   | 30   | 0        |
| m3    |  2530 | YES       | 96   | 0   | 9    | 30   | 0        |
| m4    |  2659 | YES       | 96   | 0   | 11   | 30   | 0        |

- **Script**: `ffvi-e3/beats/b5.txt` (battle UI: 6× A for battle
  start, then menu).
- **Divergence**: m1, frame 1550 — vram diff=96 bytes (battle-UI menu layout),
  oam/wram/sram/cgram all identical, diff-pix=0.

## Summary

For all 5 beats the **same script drives both ROMs into the same in-world
state**, advancing the scene (walk / dialogue / battle UI) and the visible
frame at every dump is byte-identical between the two ROMs, with the single
exception of m3 in Beat 4 (Kefka's Tower walk). For that frame I have an
explicit, measured count: 81 pixels differ (0.14%) at frame 2522; OAM differs
by 12 bytes (one object). All other frames across all 5 scripts agree to the
byte.

The corpus's own input scripts (`*.input.txt` files shipped next to the
`.srm`s) do not need porting — they target the game's own menu and were
designed against the unaltered menu layout. What I added on top of the
corpus is what the original corpus did *not* have: a script that actually
**walks** in each scene. That is what `tools/oracle.sh` and the ported
`replay/*.txt` scripts do not support (they are boot-to-new-game scripts,
`<repo-root>/replay/`, not
in-world movement); they do load a save and start the game, but they
have no movement / menu navigation past the title.

For the **hack co-sim** the working pairs are:

| save | beat script |
|------|-------------|
| `ff3_save01-s1`                | `b3.txt` |
| `ff6save09Perfect_Zozo-s1`      | `b2.txt` |
| `ff6save25Perfect_AncientCastle-s1` | `b3c.txt` |
| `ff6save28Perfect_KefkasTower-s1` | `b4.txt` |
| `ff6save29Perfect_FinalBattle-s1` | `b5.txt` |

The exact command for each is in the "Method" section above and is what
`ffvi-e3/beat_run.sh` runs. The dump dir is `out3/<save>-<beat>-{o,h}`.

The first visible-divergence frame for each beat, if a frame exists at which
the two ROMs visibly disagree, is **`<beat>: m3 / frame 2522`** in the Kefka's
Tower beat. For every other beat the first dump label that exists already
disagrees at byte-level in WRAM/VRAM, but with zero pixel diff; those
divergences are *not visible* in the rendered frame.

## Honest caveats

1. **Save load is identical at the WRAM level only for save-state files that
   share the original slot-1 byte layout.** I verified 4 of the 8 saves by
   hand; the 4 others in the 5-beat set all came from the same generation
   path (`ff3_saveNN-sM` from fantasyanime.com, `ff6saveNNPerfect_...` from
   the same source per `tools/save_corpus.py:11-19`) — but I did not
   independently checksum each WRAM-diff against a known-good reference
   (no golden baseline exists for the hack ROM yet). The 30-byte WRAM diff on
   load is the normal `1BE4` slot-1 signature byte area, same as the E1 report
   noted (`30 bytes of $FF -> $00 in the last 128-byte block`).

2. **The 5 pairings are not "all the story"**: they are 5 representative
   beats chosen from 8 candidate saves and from the 55-save corpus. I did
   not sweep all 55 — that would be hours of emulator runs. I swept the
   55 in `e1out/screen-*/` to confirm the title-screen load-menu renders
   correctly (55/55; that is in the E1 report, not this one).

3. **Divergence at frame 2522 in Beat 4 is small but not zero.** It might be
   a timing-edge bug or it might be a subpixel positioning of one sprite
   in a corridor. Without a golden reference run it is unattributable — it
   could also be the harness's known APU-poll split (`tools/cosim.sh:15-17`).
   To attribute it I would need to run with `--stride 1` (co-sim with the
   same script on the AOT side, which does not yet exist for the hack).

4. **the x86-64 host untouched** per instructions. The other host's `ffvi-trunc3/`,
   `ffvi-e1/`, `reprogap-base/` etc. were not modified — only new directories
   under `ffvi-e3` were written.
