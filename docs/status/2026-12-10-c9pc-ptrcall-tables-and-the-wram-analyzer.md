# c9pc — the withheld ptrcall tables, and two analyzer bugs in the WRAM routines

2026-12-10, 00:15–02:00 UTC. Follows `2026-12-10-c9p-the-proven-exit-facts-were-never-committed.md` (c9p,
885k 0.8558 %, now live). Program identities are manifest digests; binaries are named by sha256 prefix.

## 1. Variants and the 885k ruler

| variant | content | manifest | 885k interpreted (x86) | per-segment `of` vs c9p |
|---|---|---|---:|---|
| c9p | shipped (`0f18f22`) | `0f0dded0` | 0.8558 % | — |
| c9pc | c9p + the 40 JSR (abs,X) `ptrcall` tables + prover rerun (+1,573 variants) | `7d1c01f4` | **0.6793 %** | seg 1 +37,550, seg 2 +40,294, seg 5 −1,563, rest equal |
| c9pct | c9pc + the authority `ptrtail` tables unioned in | `78b2a2e7` | 0.6712 % | — |
| c9pr | c9p on the reloc-fixed analyzer (fork `28b21207`) | `5827c3f2` | 0.9302 % | **seg 1 −113,543,204** (movie desync) |
| c9pcr2 | c9pc on fork `3515c8d7` (both analyzer fixes) | `560760f8` | **0.6744 %** | all 8 equal to c9pc |
| c9pcr3 | c9pcr2 on fork `556cfc79` (unresolved goto → interpreter tail) | `836c666d` | **0.6743 %** | all 8 equal; seg 1 −60,677 interpreted cycles vs c9pcr2 |
| c9pcr4 | c9pcr3 + `exit_mx_variant 7e755c 1 0 1 0` (§7) | `8759f230` | **0.6741 %** | all 8 equal; seg 1 −68,718 interpreted cycles vs c9pcr3 |

Every row's final `of` is 40,302,065,620. That is not enough: each segment starts from a shared boundary
state, so the final line only certifies segment 8. c9pr passes the final-line check and still desyncs the
movie in segment 1 (§3). **Read the per-segment `of` column** (`grep -E 'seg +[0-9]+ f=' l885-<v>.log`,
field 7) before calling the ruler exact.

c9pc: x86 (the x86 host `0d5de6b9…`) and arm64 (the ARM host `ffa3d5d2…`) agree on every segment's `of` and cycles. Its
segment shifts are ppm-scale (7.6 ppm on segment 1) — the corpus drift class of the 2026-12-09 note §5, not a
desync, which moves a segment by percent. Interpreted cycles fall on every segment (seg 1 69.3 M → 45.4 M).

c9pct buys 1.2 % over c9pc for +113 MB of generated C (gen 297 MB vs 184 MB); it is not a landing candidate.

### Corpus, 55 entries, c9pc vs c9p

`tools/corpus-compare.py --expect 55 fx/merged-c9p.tsv fx/merged-c9pc.tsv`: **0 regressions**, interpreted
cycles **−27.49 %**, mean share 2.3729 % → 1.7273 %, `of` equal on 14/55.

## 2. The co-sim chain had a stale-build hole

The other ARM host's co-sim chains copied each variant in (preserving mtimes) and rebuilt incrementally. Preserved mtimes mean the
generation-time mtimes, so a variant generated *before* the previous build looked older than that build's
objects and make skipped it. c9i failed to link (`sub_C36A41_M0X1` undefined: a stale `dispatch_v2.c.o`
from c9p); a mixed binary that happened to link would have been gated silently. Corpus and 885k builds were
never exposed (`cjob.sh` copies with `rsync -rc`, which gives changed files a fresh mtime).

c9p's own co-sim was sound (its gen, 22:50, post-dates the previous build). c8's was not provably sound, so
it was rerun with every gen source touched (`fx/cosim-fix.sh`, all 93 gen objects compiled, A `f07af8bb…`):
stride-100 × 60 GATE PASS (1 transient at cp 59, 8 masked) and New Game 6,370 GATE PASS (8 transients at
cps 1167/1835/1837/4053/1846/2731/2745/2758) — the original verdicts exactly. Production c8, and so the
c9p deploy built on it, stand.

Also learned while repairing the chain: killing the chain's shell leaves its `cmake --build` running, and an
orphaned make in the same build tree races the next one. Stop a `setsid` job by its process group
(`kill -- -<pgid>`), and delete the `-o` objects of any compiler killed mid-write.

## 3. The analyzer judged every WRAM routine from the wrong bytes

Fork `28b21207` (fork MR 39). Each `ram_routine` blob is appended to the ROM image at a $8000-aligned offset and
a synthetic reloc region redirects the WRAM entry onto it. The region's ROM side was a LoROM-style
(offset/$8000, $8000) pair; FF III is HiROM, where (0x60, $8000) is offset 0x208000, not 0x300000. The
Python emitter registers absolute offsets, so the emitted bodies were right and only the analyzer's
dispositions were wrong. With the fix: WRAM nodes 9 eligible / 23 `lle_only` → 27 / 5, and three phantom
nodes reached through misread bytes (0D8C47, 0DF4FD, 86B6C1) disappear.

That made c9pr worse (0.9302 %), and the cause is a second bug the first one hid. Frame clocks
(`fx/fclk-c9pr.sh`, ff3_save02-s1) part at f=366; the per-instruction watch (`SNESRECOMP_CYC_WATCH`,
`fx/cw-c9pr.sh`) shows identical clocks up to `$7E:74F8 BNE`, after which the interpreted run goes to
`$74FF` and the compiled run returns to its caller at `$74DF`. The snapshot holds only executed bytes and
ends at the `RTS` at `$74FE`; the branch's taken arm is the byte after it. The decoder skips a PC that is
neither ROM nor relocated without a trace, the function looked complete, and the emitter lowered the branch
as an unresolved goto — `cpu_unresolved_abandon_balanced`, which drops the transfer and returns. c9pr hit it
at `$7E74F8` and `$7E72AD` (`JMP $72D5`, also one byte past its snapshot) on all 27 the x86 host corpus entries
and on the 885k.

Fork `3515c8d7` records such edges in the decoder and keeps the function `lle_only`
(`undecodable_successor_at_<site>_to_<target>`), except a JMP/BRA/BRL outside a reloc region, which the
analyzer already turns into an `lle_exact` tail-call demand (the HiROM `JMP $1000` test). Inside a snapshot
the emitter drops that exit too, so there every edge counts. Result on c9pc: WRAM 21 eligible / 11 `lle_only`,
no ROM node changes, **no unresolved-goto drop left in generated WRAM code**. Rust 133 passed; fork pytest
10 failed / 1,161 passed, the same failure set as `cc3e809a`.

**Production note.** The shipped c9p (and c8) carry four such drops in WRAM nodes the old analyzer called
eligible (`$7E55B4`, `$7E55F0`, `$7E55F4`, `$7E76EF`). No run reached one: no `[unresolved-abandon]` line
in any c8/c9p corpus or 885k stderr (the only matches are the format string inside the binary). They are
latent, not hit, and c9pcr2 removes them.

## 4. Gates for c9pcr2 (landing candidate)

Run 01:31–02:28 UTC on all three hosts (`fx/c9pcr2-*.sh`), co-sim on the other ARM host after c9pc's (`fx/cosim-next.sh`).
**Landed:** fork MR 39 merged as `2dcb4919` (tree identical to `3515c8d7`), re-pinned; `port/src/gen` regenerates
byte-identical to the measured variant (`diff -rq` against `vgen/c9pcr2` clean), gen-lock / directives-check /
check-no-rom green.

| gate | c9pc | c9pcr2 |
|---|---|---|
| 885k `of`, per segment | final exact; ppm shifts on seg 1/2/5; x86 = arm64 | ✔ every segment equal to c9pc; x86 (the x86 host `14e18450…`) = arm64 (the ARM host `ba86ac4e…`), interpreted cycles included |
| corpus 55, no regression | ✔ −27.49 %, 0 regress | ✔ −7.68 % vs c9pc, 0 regress, `of` equal 51/55, mean share 1.7273 % → 1.5950 % (§6) |
| co-sim stride-100 | ✔ GATE PASS (A `675f2d48…`, full rebuild; 1 transient cp 59, 8 masked) | ✔ GATE PASS (A `8c6285b0…`, gen `560760f8`; 1 transient cp 59, 8 masked) |
| co-sim New Game 6,370 | ✔ GATE PASS (8 transients at c9p's checkpoints) | ✔ GATE PASS (the same 8 transient checkpoints) |

c9pc passed every gate on the pinned fork, so it landed on its own: the cfg rows are copied verbatim from the
measured variant and `port/src/gen` regenerates byte-identical to it (manifest `7d1c01f4…`, `diff -rq` clean);
`tools/add_dispatches.py` now emits JSR (abs,X) tables as `ptrcall` (its output is byte-identical to the
authority c9pc was proved against) and no longer cites ADR 0032, which is the enhanced-cartridge mechanism,
for the `$4301CA` divergence. How the rows were made: the dispatch authority's 40 `ptrcall` sites appended as
`indirect_dispatch <pc16> <n> ptrcall targets:<sorted distinct pc24>` (sites already present skipped), then
`tools/prove_exit_widths.py authority/ff3_us_v1.1.dispatch.json port/recomp` over the result.

## 5. c9pcr3: no transfer is dropped any more

c9pcr3 (fork `556cfc79`, branch `ffvi/unresolved-goto-lle-tail`, stacked on MR 39): the emitter lowers an
   unresolvable goto with a static target as an interpreter tail (`interp_tier_dispatch_tail`) instead of
   `cpu_unresolved_abandon_balanced`, and the analyzer makes an undecodable successor an `lle_exact`
   `direct_tail_call` demand instead of `lle_only`. On FF6: WRAM 27 eligible / 5 `lle_only` (c9pcr2 21 / 11),
   8 new demands, all in bank 7E, no ROM node changes; **no abandon site left anywhere** — the bank-00 ones were
   the NMI vector stub's `JML $001500` (`I_NMI` at `$00FF10`/`$00FF14`, 8 variants), now an interpreter tail.
   Rust 133 passed; fork pytest the same 10-failure set.

| gate | c9pcr3 |
|---|---|
| 885k `of`, per segment | ✔ all 8 equal to c9pcr2, x86 (the x86 host `6a68ca5b…`) = arm64 (the ARM host `68896adb…`) incl. interpreted cycles; 0.6744 % → **0.6743 %** |
| corpus 55, no regression | ✔ −0.27 % vs c9pcr2, 0 regressions; the four entries whose `of` moved by tens of cycles c9pc → c9pcr2 (`ff3_save07-s3` +26, `ff6save01…NarsheMine-s1` −24, `…GodMode-s1` +5, `ff6save22…YetisCave-s1` +41) move back exactly, so c9pcr3's `of` equals c9pc's on all 55 |
| co-sim stride-100 | ✔ GATE PASS (A `6a0a9838…`, full rebuild of 92 gen objects; 1 transient cp 59, 8 masked) |
| co-sim New Game 6,370 | ✔ GATE PASS (the same 8 transient checkpoints) |

**Landed:** fork MR 40 merged as `ad3fca41` (tree identical to `556cfc79`), re-pinned. `port/src/gen` regenerates
with manifest `836c666d…` and all 92 bank files byte-identical to the measured variant; only `module_v2.c`'s
`build_digest` string and the cache keys differ, because the variant was generated before the branch's last
rustfmt/test edit changed the generator digest (the same class as the `cc3e809a` re-pin).

## 5a. Next

1. ~~Deploy c9pcr3 to the web build.~~ **Live 04:09 UTC.** the web platform's pin `b4f067894` moves both pins:
   tree 0ca0aa2, fork ad3fca41. The core fingerprint was measured unchanged (`a125d663f186`) from a pristine
   fetch, at 0d086b9 + 2dcb4919 and again at 0ca0aa2 + ad3fca41.
   - The c9pc (3178045472) and c9pcr2 (3178146469) FF3 pipelines were cancelled before publish, each
     superseded by the next landing.
   - the FF3 pipeline passed test:deploying, test:identity, test:saves and test:snapshot-parity
     before the publish job was played. Package `<date>-<sha>`.
   - Deployed by job 18827292506 (image `b4f06789`).
   - Verified by digest in the London container: `session-host.ff3` `80cef054…` = provenance
     `host.sha256`; the served FF3 `sim.wasm` `94274c5d…` = the package's; package `content.tar.gz`
     `f3b28a2a…` = provenance `content.sha256`. Container healthy, site 200.
2. Lap-resume experiment (`SNESRECOMP_LAP_RESUME`, fork worktree `snesrecomp-lapresume`): the idle-poll-lap
   resume veto and the boundary beam-event sync landed in one commit (`30195ead`) and were measured together,
   so whether the veto is still needed was never isolated. One binary, 885k off vs on, per-segment `of`.
3. The residual on the 885k after c9pcr2 is almost entirely inside eligible nodes (c8 885k capture, owners by
   c9pcr2 extents): `$C0:0566 LDA $55 / BEQ` (vblank flag wait) and `$C3:06FA LDA $4212 / AND #$40 / BEQ`
   (h-blank poll) lead. That is the recompiler-side wait intrinsic of
   `2026-12-09-the-verdict-the-residual-is-legitimately-interpreted.md`; the compiled body already yields at
   the master deadline (`interp_bridge_lle_yield_unwind`) and the compiled-resume veto
   (`bridge_in_idle_poll_lap`, `interp_bridge.c:281`) keeps the rest of the wait in the interpreter's replay.
4. Per-object WRAM dispatcher `$7E:750F` → `$7E:755C JMP ($001B)` (4.5 % of the c9p corpus residual): the
   capture has 8 handler targets; an `indirect_dispatch` in `bank7e.cfg` is not consumed today, and half the
   targets have no snapshot.

## 6. A stale object in an incremental corpus build

the other ARM host's c9pcr2 shard was built incrementally (760 s, against the ARM host's clean 1,138 s) in the tree whose c9pcr build
had been stopped with `kill -- -<pgid>`. Its binary (`e1c42f6a…`) differs from the ARM host's (`ba86ac4e…`, same arch,
same compiler, same manifest), and all 15 of its entries kept `of` but interpreted 13,866–131,299 cycles
*fewer* than the clean x86 build on the same saves (`fx/the other ARM host-c9pcr2.tsv` vs `fx/the x86 host-rerun-the other ARM host-c9pcr2.tsv`).
Fewer interpreted cycles is the signature of compiled code from the previous program (c9pcr, whose WRAM nodes
c9pcr2 sends back to the interpreter): an orphaned compiler outlived the kill, wrote its object after the
next `rsync -rc`, and the object was newer than its source, so make kept it. `of` alone would have accepted
the mixed binary. The 15 entries were rerun on the x86 host's clean build (`fx/the x86 host-rerun-the other ARM host-c9pcr2.tsv`), and the
gate row above uses those. `build/trunc-exp3/cjob.sh` now exits before syncing when any process still names `$STAGE/port/src/`
or `$STAGE/port/build/`, and the c9pcr3 the other ARM host job touches every generated source once to flush the tree.
The overlap check that caught it: one save (`ff3_save01-s1`) ran on all three hosts, and every earlier variant
agreed on it to the cycle.

## 7. c9pcr4: the per-object scan at `$7E:750F` compiles

The c9pcr3 corpus capture (the ARM host, all 55 entries, a capture tree) ranks the scan loop of `$7E:750F` among
the largest interpreted sites: `$7528–$7554`, the 128-slot `LDA $3200,X / BEQ / … / INX INX / CPX #$0100 /
BNE`, about 7 % of interpreted instructions. The node was `lle_only` (`unproven_call_at_7E7539_to_7E755C_m1x0`).
The callee `$7E:755C` is `JMP ($001B)`, which dispatches to the handler the loop loaded from `$3200,X`. Those
handlers are in WRAM and mostly have no snapshot, so `tools/prove_exit_widths.py` cannot prove their exit
widths from code.

c9pcr4 adds one row, `exit_mx_variant 7e755c 1 0 1 0`, in `bank7e.cfg`. Its evidence is the capture, and it is
safe because of a guard: every single-continuation call is followed by a live-width check that hands back
to the interpreter (`$7E:753C`: "callee returned widths this continuation was not compiled for"). A handler
that returns other widths therefore costs a hand-back, never a miscompile. Exactly one node changes,
`7E750F:M1X0` → `aot_eligible`.

The gain is small: the 885k segment 1 loses 68,718 interpreted cycles, and the corpus moves −0.19 %. Most
of the loop's interpreted laps are the post-deadline kind the poll-lap veto kept interpreted
(`2026-12-10-the-poll-lap-resume-veto-was-redundant.md`), not the node's disposition.

| gate | c9pcr4 |
|---|---|
| 885k `of`, per segment | ✔ all 8 equal to c9pcr3; x86 = arm64 (the ARM host and the other ARM host clean builds `822ec9f0…` identical) |
| corpus 55, no regression | ✔ `of` equal 55/55, 0 regressions, −0.19 %, mean share 1.5906 % → 1.5877 % |
| co-sim stride-100 | ✔ GATE PASS (A `2871b44c…`, 92 gen objects; 1 transient cp 59, 8 masked) |
| co-sim New Game 6,370 | ✔ GATE PASS (the same 8 transient checkpoints) |

`port/src/gen` regenerates byte-identical to the measured variant, `module_v2.c` included.
