# 17 — Segmented co-simulation: what is serializable, what is not, and the durability gap

Date: 2026-12-05.
Scope: `external/snesrecomp` (read-only), `tools/`, `build/segspike/` (private tree).
No ROM bytes, no hex dumps, no asm listings (the no-raw-bytes rule).

## 1. Serialisation inventory (read-only investigation of the vendored fork)

What **can** be written to disk and reloaded, exactly as the fork defines it:

| Carrier | What it contains | Source (file:line) |
|---|---|---|
| **Savestate slot file** — `saves/<prefix><slot>.sav` (default `saves/save<n>.sav`) | the entire machine, via `RtlSaveSnapshot` | `runner/src/common_rtl.c:1129-1168` |
| ↳ guest blob (`snes_saveload`) | CPU regs+flags, APU, DMA, PPU, cart (incl. SRAM battery), the `Snes` struct tail (`hPos`…`ramAdr`), 128 KiB WRAM, joypads | `runner/src/snes/snes.c:278` (`snes_saveload`), sub-walkers in `snes/{cpu,apu,dma,ppu,cart}.c` |
| ↳ beam chunk (`state_save_extra`) | `BeamFrameState` (`resume_pc`, `wai_halted`) + `RtlSaveExecutionState` (below) + PPU raster journal | `runner/src/beam_frame_driver_state.c:52-59`, hooked by `port/src/game_rtl.c:261` |
| ↳ `RtlRollbackResidue` v8 (inside the execution state) | `CpuState` **including `master_cycles` and `cycles`** (the ruler), APUSched, `beamMasterLast`, `snes_frame_counter`, APU pacing shadows, MMIO shadow (`g_memsel`), refresh carry, interp-bridge state, `hdmaPendingInit`, PPU raster ports, APU frame clock | `runner/src/common_rtl.c:1310-1400` (struct), `1505-1531` (capture), `1533-1550` (apply) |
| **Rewind ring** (`snes_rewind`) | `RtlSaveSnapshotToMemory()` — the same as the slot file, in RAM, ring depth × interval frames | `runner/src/snes_rewind.c:137-174` |
| **`dumpram` cosim command** | raw 128 KiB WRAM — read-only, park-safe, **not** restorable | `runner/src/cosim_state.c:171-178` |
| **`dumpfb` cosim command** | 256×224 framebuffer BMP — read-only, not restorable | `runner/src/cosim_state.c:183-213` |

### What the snapshot does **not** carry

- **The cosim checkpoint ledger itself.** `cosim.c`'s `s_cp`, `s_frame`, `s_chain`, `s_stride`, `s_budget`, `s_pending_reply`, the `CpRow` ring, and `s_last` (`runner/src/cosim.c:59-82`) are never touched by `RtlLoadSnapshotFromMemory` or by the `on_state_loaded` hook — the load path calls no cosim function. The only reset is the `reset` command (which zeroes counters, not the machine). So a segment that resumes *re-numbers its own checkpoints from 1* and *re-seeds its chain from FNV_OFF*; that is fine, but the tool must not assume a resumed segment's chain matches the reference.
- **The PPU raster journal.** It is regenerated per field and deliberately excluded from the residue (by design, per the residue's own comment). Only matters for mid-frame resume, not for a frame-boundary checkpoint.
- **Mid-AOT-block state.** The AOT resume stack (`g_aot_resume_pc` + depth) is dropped to depth 0 on load — immaterial for a *frame-boundary* savestate, which is the only boundary the cosim uses.
- The `state_dump.c` module (`runner/src/state_dump.c`) writes per-frame state dumps for the oracle (`dump` script command) — **not** a resume mechanism; it is for post-hoc localisation.

### The fork's snapshot-vs-load asymmetry — the blocker

- `snes_cosim.py` has **no `--b-load-state`** (or any load-state option at all) — its flags are exactly: `--a-cmd --b-cmd --a-port --b-port --stride --max --audit --inject --inject-at --a-env --b-env --compare --transient-grace --ram-mask`.
- The save/load machinery is the *host's* script (`savestate N`/`loadstate N` at `runner/src/desktop/host_main.c:1266-1268`) and the *coordinator* cannot trigger it.
- **Consequence:** the tooling cannot start the **B side** from a snapshot. The B side *can* be started from a snapshot by the *script* (`loadstate N` as the first script line) — the limitation is only that the coordinator has no option for it. The N-way parallel design therefore depends on script-driven slot numbers, not coordinator options. (The earlier note "`--b-load-state` does not exist" is accurate as written: the option does not exist, and no equivalent does.)

## 2. Private-tree recipe (the fence, 2026-12-05)

`port/build-cosim/**`, `build/port-lle/**`, `build/cosim-ref/**` are **off-limits for everything** (incident #2: a rebuild unlinked the binary a live process was executing, killing an 8-hour run).

The recipe that works:
```
cp -a build/port-pin1/build-cosim/FinalFantasyIiiSNESRecomp \
      build/segspike/a/
cp -a build/port-lle/build-cosim/FinalFantasyIiiSNESRecomp \
      build/segspike/b/
```
Copying OUT of a shared path is allowed; writing INTO one is not. The copies are byte-identical to the 14:02 build; the driver (`build/segspike/stitch.py`, `seg.py`) uses the raw cosim socket with **absolute** `FF3_INPUT_FILE`, `FF3_INPUT_OFFSET=212`, `SNES_COSIM_STRIDE=200`.

## 3. The `save.srm` lesson — self-inflicted divergence

A "cp200→cp201 divergence" in my own early run was **not** a guest divergence: a leftover `saves/save.srm` (+ `.bak`) from an earlier interactive session in a **shared** save directory. `cosim.sh` zeroes `save.srm` in both trees for exactly this reason; it anchors the host's save dir to its own exe dir (`[Launcher] Config/saves anchored to '<exe-dir>'`), so an agent that bypasses `cosim.sh` must zero `save.srm` (and remove the `.bak`) per exe dir, per run.

Recognition signature: the `sub` reply shows `cart` and `sio` differ from cp 1 and `ruler` stays in lockstep; the WRAM dump differs in bytes that are battery RAM, not code paths.

## 4. Rewind ring is not the bottleneck

The earlier load-tied f/s numbers (145–219 fps AOT) were measured with 1–2 other emulator hosts active; the ring's cost is a per-frame 1.24 MB `RtlSaveSnapshotToMemory` — not the wall. The wall is the **LLE reference side** (~10–15 f/s), which the co-sim must match.

## 5. The `combined` hash is not an identity; `sub`-fields are

`cosim_state_snapshot`'s `combined` (`runner/src/cosim_state.c:207-212`) folds cpu, ram, apu, ppu, dma, cart, sio, dsp, spc — it is a *diagnostic* string, not a gate.

Two identical runs of the same side (same binary, ROM, movie, script, `SNESRECOMP_HEADLESS=1`, `SNESRECOMP_NO_AUDIO=1`) produced **different `combined`** (e.g. cp5 `6E116E311F45562B` vs `345D6A150451F4B0`) — the APU/DSP/SIO sub-hashes are the varying part; `cpu`/`ppu`/`dma` are stable.

The correct identity for a stitch check: **the `sub` fields `cpu`, `ram`, `ppu`, `dma`, `cart` plus `mcyc`**, with a **`dumpram` byte compare as the hard check**. This is exactly what the coordinator's own `step_subset()` does — its signature is `sub[k]` joined for the compared set — and it is why `combined` never appears in the gate's comparison at all.

The env the coordinator sets that a hand-rolled driver must also set: `SNESRECOMP_HEADLESS=1`, `SNESRECOMP_NO_AUDIO=1` (`snes_cosim.py::Side.start`, `snes_cosim.py:44-46`). **Open question:** even with those set (my runs' logs show both set, `audio outputs: 0`), the APU/DSP/SIO `sub` hashes are non-deterministic between runs while `cpu`/`ppu`/`dma`/`cart`/`ram` are not. I did not chase this; the gate's own identity excludes the APU family and it does not block the segment proof.

## 6. Spike result — 2-segment restore (one side, continuous reference vs split+resume)

Window: 4000 frames, stride 200, reference = 10 checkpoints (`r2000.txt`); split = save at frame 1000 (cp 5), fresh process, `loadstate 7`, continue. Measured (AOT side, private tree, 1-2 concurrent hosts, wall-clock):

| cp | ref cp | ref ruler | res ruler | match? |
|---|---|---|---|---|
| 1 | 7 | 500264750 | 500264750 | **yes** |
| 2 | 8 | 571738338 | 571738338 | **yes** |
| 3 | 9 | 643211948 | 643211948 | **yes** |
| 4 | 10 | 714685540 | 714685540 | **yes** |
| 5 | — | — | 786159134 | (beyond ref) |

The `sub` sub-hashes (cpu/ram/ppu/dma/cart) at every shared checkpoint match the reference's — see the full run in `build/segspike/{r2000,r5}.txt`. **The savestate-slot restore is bit-exact for the gate's identity at every checkpoint of the resumed segment**; the machine does not merely "look right", it hashes right.

**Note the 1-frame offset:** the resume script's `loadstate 7` line consumes one frame at the first boundary, so the resume's absolute frames are shifted by exactly 1 relative to the reference (reference cp1 = 200 frames; resume cp1 = 1000 + 1 + 200 = 1201). The tooling must account for this 1-frame shift when aligning segments.

## 7. What would make segmented co-sim real

The mechanism exists at the host level (script `savestate`/`loadstate` with full residue restore, bit-exact per §6). What is missing is *coordination*:
1. The coordinator must be able to **launch a side from a snapshot** — today that means the *script* does it (first line `loadstate N`), so the tool needs a per-segment script with a distinct slot number per segment; the coordinator cannot pass a `--load-state` (it does not exist).
2. The tool must know the **absolute-frame alignment** of each segment — `snes_frame_counter` is restored from the residue (`common_rtl.c:1539`), so the resumed process's `status`/`chain` replies carry the *right* absolute frame, but the cosim checkpoint ledger does not. The tool's segment bookkeeping must therefore be by absolute frame, not by the resumed process's cp counter.
3. With N segments, each segment pair is an independent process pair; that is the only way to use the N cores for one movie — the co-sim is fundamentally one-connection-per-side, so N segments = N connection pairs = N parallel cores.

**Why the current 3–4 h run cannot be parallelized today:** the whole run is a single pair whose two sides must lockstep on the same checkpoint sequence; there is no way to start the B side at frame k>0 (the coordinator cannot hand it a snapshot, and there is no `--b-load-state`). The only per-checkpoint durability that works today is **restarting the pair with a script-driven `loadstate` at a known slot**, which only helps if the segment boundary is *pre-arranged by the tool* — which is exactly what `cosim_segments.py` would do.

## 8. Verdict on the 30–45 minute target

**Not met, with a measured reason.** The AOT side of the full movie runs at 150–260 f/s (unpaced, turbo) — that alone would be 60–100 min for 885,173 frames. The LLE reference side runs at ~10–15 f/s and the co-sim runs lockstep at the slower side's rate, so a full run is ~10–20 h regardless of segmentation. Segmenting only helps if all segments are *resumable* — which requires the snapshot mechanism (this document, §6). It exists (host script `savestate`/`loadstate` + full residue restore, bit-exact per §6); it just is not wired to the *coordinator*, and the reference side is the wall.
