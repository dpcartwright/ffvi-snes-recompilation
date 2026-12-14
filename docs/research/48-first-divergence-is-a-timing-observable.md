# 48. The first A/B divergence is a write-only PPU-beam timing observable

**Finding.** The first byte to differ between our AOT build and the all-LLE reference — `$7E:0630`, at frame 5,191,
in every run from boot — is the field loop's own measurement of *where the PPU beam was when the frame's work
finished*. `external/ff6/src/field/reset.asm:153-168` (the tail of the field main loop, once per frame) latches
`$2137`, reads the beam registers `$213C`/`$213E`, and stores the horizontal position in `$0630`, the vertical
position in `$0631`, and the maximum vertical position since the last reset in `$0632` (zeroed when the vblank
counter `$46` wraps, every 256 frames).

**Read/write audit of the whole disassembly source.**

| address | writes | reads |
|---|---|---|
| `$0630` | `reset.asm:158`, every frame | **none** |
| `$0631` | `reset.asm:161`, every frame | `reset.asm:165` — the high-water comparison only |
| `$0632` | `reset.asm:155` (`stz`, every 256 frames), `:168` | `reset.asm:166`; `debug.asm:491` (**debug only**) |

`event/npc_prop.asm:515`'s `$0632` is a data operand in an NPC property record, not a read of this byte, and
`event/event_main.asm`'s matches are `$0636/$0637/$0639/$063A`. So in a release build the trio is **write-only**.

**What it means.**

1. The onset is a **timing measurement, not corrupted state**: the measured delta is **+3 H-counter units**
   (report it with `dV = 0` beside it). The earlier "(≈12 master cycles)" parenthetical is **withdrawn**: it
   assumed 4 masters per dot and the jitter figures imply another ratio, so quote H-counter units and do not
   convert until that ratio is measured (doc 42 §24.x). The same value reproduces in all five windows that
   straddle frame 5,191 (item1, var0, ref40, sc400, ref60k), with later samples at `-3`/`-11` H units, and is
   exactly equal *and constant* for 252 consecutive frames at ≈37,600. A = the AOT side, so our field loop's
   stored latch is *later* than the reference's from that frame on.
2. **It cannot propagate** — nothing consumes it — so the later onsets are independent *as propagation*, and each
   still needs its own cause: `$F230` (14,426), `$000E0` (14,776), the `$15DC` writer phases (10,000-13,000),
   `$0000A` (37,738). One qualification has been added since (doc 42 §24.18): they may nevertheless share **one**
   mechanism. The field-loop tail is emitted *and* every emitted block polls an LLE yield-deadline predicate at
   its instruction boundary (`interp_bridge.c:1738-1743`), so a clock offset can move *which* tier executes an
   instruction — changing the phase **inside** a frame while leaving the frame's total master unchanged, which is
   the shape measured here (+3 H units, dV = 0, no consumer, equal totals). Whether the emitted tail actually
   hands back at a deadline is the pending `SNESRECOMP_TRAP_YIELD=C00140-C00180` test; until it fires this is a
   hypothesis, not an established cause.
3. The mask on `$0630-$0632` now has an **evidence-backed ADR sentence**: *write-only PPU-beam timing observables;
   no release code reads them; they are equal between two builds only if both are cycle-identical in the field
   loop, which Phase 3 does not require.* This replaces the refuted "dead stack" premise for this range.
4. **Free instrument**: `$0630`'s A−B delta series *is* a per-frame intra-frame timing-skew trace of the two
   builds, and the gate already prints it as an ordinary WRAM divergence. A cycle-exact field loop shows `$0630`
   identical every frame.

Related records: doc 45 (mask-range writers), doc 46 (zero-page diverging addresses), doc 47 (the masked-event
counter). Measured detail, the writer table and the timing-vs-state pattern are doc 42 §24.8/§24.10, with the
corpus-provenance caveat in §24.8a (those windows are the *no-input* family). Tools: `build/bisect/onset_timeline.py`,
`offset_series.py`, `trace_diff.py`.
