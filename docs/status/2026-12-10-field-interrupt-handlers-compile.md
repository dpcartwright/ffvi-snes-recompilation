# The field NMI and IRQ handlers compile: playthrough 0.5330 % → 0.3098 %, corpus −34.8 %

Status: landed 2026-12-10. Fork MR 44 (merged as `f76722af`), program c9pk1 → c9pk2 (manifest `d7707a9b…`).
Predecessor: `2026-12-10-wram-routines-past-32.md` (fork MR 43, 0.5330 %).

## 1. Where the residual was

A tier-2 capture of the 885k playthrough on the c9pk1 binary (`build/cap885-c9pk1`, 8 segments,
214.8M interpreted cycles) ranks interpreted cycles per instruction PC. Bucketed by code region:

| region | interpreted cycles | share |
|---|---:|---:|
| field NMI handler `$C0:0182–0261` | 67.8M | 31.6 % |
| field main loop `$C0:0080–0181` | 64.2M | 29.9 % |
| bank `$C3` (menus) | 25.8M | 12.0 % |
| field IRQ handler `$C0:0262–0298` | 25.1M | 11.7 % |
| bank `$C2` (battle) | 17.4M | 8.1 % |
| vector trampolines `$00:FF10/FF14`, `$00:1500/1504` | 8.7M | 4.1 % |

Every instruction of both handlers ran interpreted on all 207,151 field frames. The handler entries were
entered M1X0 every time (one IRQ out of 207,129 was M0X1).

## 2. Two causes

1. **No body was emitted.** `$C0:0182` and `$C0:0262` appear in `bankc0.cfg` only as census `func` entry
   widths. A census width marks an entry inside a function the analyzer already emits; it does not make a
   root. Nothing JSRs to either handler: the vectors go `$00:FF10 → JML $001500 → JML $C0:0182` and
   `$00:FF14 → JML $001504 → JML $C0:0262`, through WRAM. So the analyzer never reached them, and
   `dispatch_v2.c` had no row for either. The battle NMI had the same problem and was fixed on 2026-12-04
   with a `symbols.toml` root (`sub_C10BA7`). c9pk2 adds `sub_C00182` and `sub_C00262` beside it,
   `entry_m = 1, entry_x = 0`.
2. **An IRQ could not land.** The bridge enters a compiled body at a jump landing (no host return frame;
   the body's RTI ends the run) only while `g_snes->inNmi`. The beam driver runs an IRQ as a host
   interrupt run (`interp_bridge_run_interrupt`, stop at RTI) with `inNmi` false. Fork `13280964` lets a
   host interrupt run land too.

   The first gate run aborted 10 of 27 corpus saves on the x86 host, with
   `[nmi_landing] $C157EB returned normally without its RTI`. The battle IRQ calls a subroutine that
   tail-JMPs to `$C1:57EB`, which ends in RTS. A frameless landing there has no RTI to end it. Fork
   `d700070a` lands an IRQ run's jump only while S is where the interrupt frame left it, i.e. the
   trampoline jump at the handler's own level. The NMI landing is unchanged.

`tests/interp816/bridge_test.c` covers four cases:
- an NMI host run lands;
- an IRQ host run lands;
- a plain run's jump stays interpreted;
- an IRQ run's nested tail JMP stays interpreted.

`origin/main` before MR 44 fails the IRQ case, and `13280964` fails the nested case. Fork CI (`tests:c`,
`tests:python`) passed.

## 3. Gates

All gates ran on the merged fork's runtime: `interp_bridge.c` `594274d5…` on every stage, restored
afterwards. Scripts are `build/trunc-exp3/fx/c9pk2-*.sh`. The rec3 runs (`13280964` alone) were stopped
and discarded once the abort was found.

| gate | result |
|---|---|
| 885k `of`, per segment | ✔ All 8 segments equal to c9pk1. x86 (the x86 host `f3138dfd…`) = arm64 (the ARM host/the other ARM host `050bee04…`), interpreted cycles included. Per segment: −23.8 %, −37.5 %, 0.0 %, −1.2 %, −53.3 %, 0.0 %, −51.0 %, −54.0 %. Share 0.5330 % → **0.3098 %** (214.8M → 124.9M cycles, −41.9 %) |
| corpus 55, no regression | ✔ `of` equal on all 55 entries, 0 regressions; changes range from −0.02 % to −53.1 %. Interpreted cycles 486.3M → 317.1M (**−34.78 %**). Mean per-entry share 0.9639 % → 0.6254 % (`fx/merged-c9pk2.tsv`). The overlap entry `ff3_save01-s1` gives the same result on all three hosts |
| co-sim stride-100 | ✔ the other ARM host, A `a93c33d7…`. Same verdict line as c9pk1: 60 checkpoints, 1 transient at cp 59, 8 masked RAM. GATE PASS |
| co-sim New Game 6,370 | ✔ Same 8 transients at the same checkpoints as c9pk1, 5,164 masked RAM. GATE PASS |

Segments 3 and 6 did not move. Their residual is elsewhere: battle and menu code (§4).

The landing regen ran on the ARM host (the x86 host is under the contribution-rulebook memory floor while the long-held host service is resident). Its `src/gen`
matches the gated variant's manifest `d7707a9b…`, and `tools/gen-lock-check.sh` matches on all 14 fields.
The regen also wrote two `symbol` lines into `bankc0.cfg`.

## 4. Next: main loops entered by a jump

The field main loop (`$C0:0085…$C0:0179`, 29.9 % of the c9pk1 residual, now about half of what is left)
and the menu loop (`$C3:01BD–01D6`, closed by `BRA`, about 5.6 %) have the same shape:
- a game enters them once, by a jump;
- they never return;
- they call compiled routines between interpreted instructions on every frame.

A jump arrival is never bounced, and only an interrupt handler's jump lands. So every scheduler slice
resumes them in the interpreter.

Fork branch `ffvi/loop-landing` (`9d2f4482`) extends the landing to scheduler runs: a JMP/JML/BRA/BRL onto
a compiled entry runs that body frameless. The obstacle was a landed body that returns by RTS at its own
level. Codegen's RTS without a host frame dispatches on the popped PC (`cpu_dispatch_pc_from`). A
mid-caller PC misses, and the miss returned NORMAL with that PC lost, so the bridge could only abort. The
miss now records the PC, and the scheduler run goes on interpreting there, as after an interpreted
return. Variant c9pk2L (c9pk2's program on that runtime) is gating.

Smaller items from the same capture:
- `$C3:13C6`, a bare RTI reached by JMP: 1.7 %.
- The `$00`/`$1500` vector trampolines: 4.1 %. These are interpreted until the host can enter a compiled
  vector.
