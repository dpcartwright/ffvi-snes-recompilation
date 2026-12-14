# Doc 96 - First mid-game scene-coverage measurement (and why a save state is not enough)

Date: 2026-12-13. Host: <build-host>. Tree: `<tree>/port/build-instr` (instrumented vanilla
binary, `routines=1041`), ROM `<tree>/vanilla-ff3.sfc`.

## Why this doc exists

Doc 94 gave the first coverage number, from a **cold boot**: 56 of 1041 routines, 55 of them
hardware-accessor stubs. A boot trace says nothing about game logic, so the trigger point had to move
into gameplay. A delegated attempt (`MidGameCoverage`) reported that this was **impossible**
on <build-host> - `--save-state-at` is `#ifdef SNES_COSIM`-gated in every build cache, and "no in-field `.sav`
exists anywhere on <build-host>". **That blocker was wrong.**

## The mid-game states exist

`<state-dir>/` on <build-host> holds seven `RtlLoadSnapshot` blobs - the 885k playthrough's
segment-entry states: `b110648.sav b221295.sav b331942.sav b442589.sav b553236.sav b663883.sav
b774530.sav` (1,246,619 bytes each). The same set is on <hostA> at
a scratch states dir. They load through the **un-gated** `--load-state`
(`runner/src/desktop/host_main.c:4937-4941`; flag parsed at `host_args.c:155/167`).

## The measurement

```
cd <tree>/port/build-instr
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy SNESRECOMP_NMI_LANDING=0 \
  SNESRECOMP_SCENECOV_OUT=<tree>/scene-mg/midgame.tsv \
  ./FinalFantasyIiiSNESRecomp --rom <tree>/vanilla-ff3.sfc \
    --load-state <state-dir>/b553236.sav --exit-at-frame 554136
```

Log: `<tree>/scene-mg/midgame.log`. Counters: `<tree>/scene-mg/midgame.tsv`.

- `[host +0.243s] load state loaded: <state-dir>/b553236.sav` - the state **did** load.
- `[host +150.305s] exit: SDL_QUIT event after 8993 frames` - the run exited after **8993 frames**, not
  at the requested 554136. Whatever governs the exit, it was not `--exit-at-frame` here.
- Counters header: `# scenecov v1 routines=1041 executed=18 total_entries=166370`.

**Executed: 18 of 1041 routines (1.73%).**

Top rows (verbatim; every count is 8993 = the frame count, i.e. once per frame):

```
17985  call_to_c31368_$c3134d     <- ~2/frame
 8993  store_mmio_m7y_$c3d263
 8993  store_mmio_dma_$c314ac
 8993  store_mmio_dma_$c31488
 8993  store_mmio_dma_$c31463
 8993  store_load_mmio_mpyl_$c306f6
 8993  store_load_mmio_mpyl_$c30677
 8993  store_cgadd_mmio_$c314d2
 8993  load_joy1l_$c3a483
 8993  call_to_c3a581_$c3a541
 8993  call_to_c31263_$c31227
 8993  call_to_c3118b_$c311b0
 8993  call_to_c3072d_$c37d4a
 8993  call_to_c30630_$c30640
 8993  call_to_c304f9_$c304e0
 8993  call_to_c304e0_$c38339
 8993  call_to_c0bb24_$c00015
 4497  call_to_c3a94f_$c3a8b1        <- 0.5/frame
```

## Reading

- **Still stub-dominated, and worse than the boot trace: 18 routines, not 56.** Every entry fires
  exactly once per frame (8993 = frame count), which is the signature of a **vblank/NMI chain and its
  callees** - the guest is in a wait state, not running field or battle logic.
- Of the top 18, 8 are `store_*`/`load_*` hardware accessors and the remaining 10 are `call_to_*`
  raw-address callees with no semantic name. **0 are identifiable field or battle routines.**
- So the delegated agent's *conclusion* ("this instrument cannot rank game routines from that state")
  was right, but its *reason* was wrong: a genuine mid-game state **does** exist and **does** load - and
  a state alone is still not enough. The state that was captured sits in a wait loop.

## Finding

Scene coverage from a load-state is **not** automatically coverage of gameplay: the count only reflects
what the AOT executes between load and stop, and if the guest is waiting (for input, for vblank), the
instrument sees the wait loop. **The trigger point must be a BUSY moment**, which means either live
input during the run (the corpus scripts supply this: `turbo on / wait N / quit`) or a state captured
mid-action. Boot was not representative; an idle mid-game state is not representative either.

## Open

- Why the run exited at 8993 frames despite `--exit-at-frame 554136` - not yet explained.
- Next: re-run from a state **with an input script**, so the guest actually plays, and take the
  counters over an input-driven window.

---

## Blocker found: the instrument aborts on real gameplay (over-strict BGMODE assert)

The story corpus exists and is the right entry point after all - it is **55 entries** at
`<tree>/build/saves/corpus/` (`<id>.srm` + `<id>.input.txt` + `manifest.json`), each a vanilla
save plus a 20,000-frame input movie, driven by `tools/tas-run.sh` with `TAS_SRAM`/`TAS_INPUT`/
`FF3_INPUT_OFFSET=0`. (This corrects this document's earlier reading: the 885k "segments" are
`turbo on / wait N / quit` runs with **no input**, which is why loading one gave a wait loop; the *story*
corpus is the input-driven one.)

Running the instrument from `ff3_save01-s1` (Narshe's cave) loads the input (`ff3-input: 1377 events`)
and then **aborts**:

```
ppu.c:4215: ppu_write: Assertion `(val & 0xf0) == 0' failed.
*** CRASH (signal 6) in recomp func: sub_C194E2_M1X0 ***
  Recomp call stack: [0] sub_C194E2_M1X0  [1] interp@$C11A26
```

The assertion is on **`BGMODE` (`$2105`)**:

```c
case BGMODE & 0xff:
  assert((val & 0xf0) == 0);
  ppu->bgmode = val;
```

Bits 4-7 of `$2105` are unused on real hardware and ignored - so the guest's write is benign and the
**assertion is over-strict**. Release builds compile `assert()` out and survive the same saves (the
corpus gate passes with them); the instrumented build was not built with `NDEBUG`, so it dies. The
two entries tested (`ff3_save01-s1`, `ff3_save01-s2`) both abort the same way.

**Consequence:** no input-driven coverage number exists yet, and it is blocked only by build flags, not by
the instrument or the corpus. Fix: build the instrument in release mode (`-DNDEBUG`) - dispatched as
`VanillaInstrRelease`.

### Confirmed: assertion-only, and the release build completes

The release binary `<other-tree>/port/build/FinalFantasyIiiSNESRecomp` (no scenecov symbols, 45,631,000 bytes,
dated 2026-12-09) runs the **same** entry to completion:

```
ff3-input: 1377 events from <tree>/build/saves/corpus/ff3_save01-s1.input.txt (offset 0)
interp-stats exit f=20000 insns=11090204 cycles=39568580 of 912561696 (4.3360% interpreted)
```

No crash, no assertion. Combined with `CMAKE_BUILD_TYPE` being **empty** in `build-instr` (so `-DNDEBUG` is not
applied and `assert()` is live), the diagnosis is settled: **the instrument aborts only because its build has
assertions on**. Nothing else is wrong with the instrument, the corpus, or the ROM.

Side data point: a story-corpus entry at f=20000 is **4.3360% interpreted** (`insns=11,090,204` of
`912,561,696` cycles) - far above the ~0% of the full boot playthrough (goal 2). A story save boots into a state
that exercises the interpreted path much more heavily, which is expected given the resume-refusal and idle-poll
replay sites, and is the right regime to measure coverage in. Not to be quoted as a goal-4 number: it is vanilla,
one entry, 20,000 frames.
