# 2026-12-11 — c9pk29p12: enter the reset vector compiled, and resume a snapshot compiled

**Runtime-only change** (fork `ffvi/entry-landing-and-1byte-handback`, commit `563e870b`) on the
unchanged c9pk29 generated program (`473c59f4…`). No regen, no `gen.lock` change — which is why the
`of` gate is the entire proof: the semantics cannot move if the game graph did not.

## 1. What the residual actually was

All 833 interpreted cycles of the 885k harness were **entry routing**, not missing code:

| cluster | cycles | mechanism |
|---|---|---|
| `$C00000–$C0017F` (seg1, cold boot) | 510 | one-shot; the rest of a compiled body ran interpreted after a 1-byte handback |
| `$C30370–$C3039A`, `$C38EF0–$C38F20`, `$C0C640–$C0C660`, `$C200CA–$C200CB`, `$00FF00–$00FF20` | 323 | seven `--load-state` snapshot resumes, each entering with no resume record and no frame note |

Both mechanisms are in `runner/src/snes/interp_bridge.c`, so both are fixable with no
generated-program change.

## 2. The two changes

**P1 — a 1-byte handback advances its resume record** (`interp_bridge.c:~3901`).
The advance after a handed-back instruction tested `(uint16_t)(next_pc - pc_before) >= 2u`, written
for the 2–4-byte MMIO ops the handback serves. FF III's `XCE` at `$C0:001B` (cold boot) and
`$00:FF02` fell through by **1**; the test rejected the advance, the record stopped matching, and the
rest of the body ran interpreted. The window becomes 1–4 with **the take's own lookup as the probe**
(`cpu_aot_resume_fn(cpu, next_pc, r->entry_mx) != NULL`), so a record is never advanced onto a
boundary with no continuation, which would discard it. Verified before building: `$C0001C` has resume
rows at both widths (`{0xC0001C, 2/3, bank_C0_0019_M1X0/M1X1}`) and the body's resume switch contains
`case 0x73u: goto L_001C_M1X1`. The handed-back instruction still runs interpreted exactly once
(`s_aot_resume_skip` untouched). `SNESRECOMP_HANDBACK_CONTINUE=0` restores the old window.

**P2 — the start landing is its own decision** (arming `~2545`; block before the jump landing).
`jump_landing` carried both mechanisms, so a run's **one-step window** was consumed by its first
instruction; the reset vector runs in emulation mode and **cannot land at all**, so the entry PC's own
compiled body never ran. The start landing is now armed separately and tried at the first step the
guards **accept**: one attempt, native mode, frameless, on the same contract `loop`/`nmi` landings
already use. This is the only route to compiled code for a `--load-state` resume (no record, no frame
note). `SNESRECOMP_ENTRY_LANDING=0` disables it.

## 3. Gates

| gate | host | result |
|---|---|---|
| corpus `of` | x86 27 | **equal 27/27**, no save worse; insns 7247→1626 (−77.6 %), cycles 28267→5978 (−78.8 %) |
| corpus `of` | the ARM host 15 | **equal 15/15**, no save worse; −60.19 % |
| corpus `of` | the other ARM host 15 | **equal 15/15**, no save worse; −78.76 % |
| 885k x86 | x86 | `insns=43 cycles=152 of=40,302,065,620`; **all 8 segments' `of` byte-identical** to c9pk29 |
| 885k arm64 | the ARM host | `insns=43 cycles=152 of=40,302,065,620`; **identical to x86**, every segment's `of` equal |
| co-sim stride-100 | the other ARM host | **GATE PASS** — no unmasked persistent divergence in 60 checkpoints; 1 transient `[ram,apu,sio,dsp,spc,pace]` @cp59; 8 masked ram divergences byte-verified |
| co-sim New Game 6,370 | the other ARM host | **GATE PASS** — no unmasked persistent divergence in 6,370 checkpoints; 8 transients `[cpu,ram,apu,sio,dsp,spc,pace]`; 5,164 masked ram divergences byte-verified |

Per-segment 885k (baseline → candidate, cycles): seg1 **550→26**, seg2 10→6, seg3 0→0, seg4 **87→48**,
seg5 25→21, seg6 0→0, seg7 15→15, seg8 **146→36**.

**833 → 152 cycles (−81.7 %), 219 → 43 instructions (−80.4 %)**, every `of` unchanged. The corpus
figures are per-save interpreted totals over 20,000 frames each; `cmp.sh` asserts `of` equality per
entry *and* flags any entry whose interpreted share rose by more than 2 % — none did, on any host.

## 4. Identity

- fork: `563e870b` on `ffvi/entry-landing-and-1byte-handback`; runtime sha256 prefix `e42e8bafca482660`
  (pristine fork file `e886f882d214776a`).
- generated program: `473c59f46ba6ee23835ec775c601f501b97f43e0e13f20510b10cab0872c9123` — **unchanged**.
- candidate exe: x86 `f5e20d1818a5bcf5` (the x86 host); arm64 `f42b36237071e511` (the ARM host and the other ARM host).

## 5. What is left, and why

152 cycles remain, in five places, all still entry/handback routing:

- **`$C200CA`/`$C200CB` (~38 predicted, P3) — the predicted fix does not exist.** The continuation
  block is compiled only at M1X1 (`bankc2_part00_v2.c:369087` "callee returned widths this continuation
  was not compiled for"; `:369112` "PLP restored widths this path was not compiled for"). After the
  `PLP` restores M1X0 the guard hands back and `cpu_aot_resume_fn(cpu, 0xC200CB, -1)` resolves
  `emx = mx = M1X0`, but the resume table has only `{0xC200CB, 3, sub_CC24833_M1X1, 3}`.
  C2 proposed fixing this with `tools/prove_exit_widths.py` over the `PHP…PLP` bracket. **Measured:
  that tool has nothing to say here** — `--check` reports "proven exit widths: 0 facts on 0 callees;
  5,892 existing facts agree", and `$C26411` already carries all four by-identity
  `exit_mx_variant` lines (`port/recomp/bankc2.cfg:1070-1073`). So this is not a missing cfg fact:
  the M1X0 variant of the *continuation* is never emitted. **The real shape:** the enclosing body
  `sub_CC24833` (entry `$C24833`) has **only an `_M1X1` variant** — `grep -c sub_CC24833_M1X0` is 0
  across the generated banks — so when the `PLP` inside it restores M1X0 there is no M1X0 body to land
  in, at any entry. **Why, at the emitter level:** `emit_function.py:1044-1062` builds `width_next`
  from a *single* successor with a fixed `DecodeKey`, and `_width_guard` compares the live widths
  against `((nxt.m&1)<<1)|(nxt.x&1)` — so a `PLP` whose successor was lowered at M1X1 emits a guard
  rather than a second variant. The comment there says a call with *several* continuations gets "the
  switch on the live widths after the block"; a `PLP`'s restored widths are a runtime value, so the
  emitter cannot choose. Closing this means tracking the `PHP` that pushes the `P` this `PLP` pulls
  (the width-tracking walk in `tools/prove_exit_widths.py` already does exactly that for callees) and
  lowering the continuation for that width. That is an emitter enhancement, not the one-line cfg edit
  C2 predicted — and not something to guess-and-regen. Left as a recorded follow-up.
- **The E=1 reset prologue (`00FF00–00FF20`, ~6 irreducible + ~4 recoverable)** — three mechanisms
  each refuse an emulation-mode entry (`landing_ctx` requires `!in.e`, `cpu_aot_resume_fn` refuses
  `cpu->emulation`, and the generated prologue is native-mode pacing only). Landing in E=1 would need
  a deliberate decision, not a bug fix.
- The rest is one-shot cold-boot residue that a continuous power-on playthrough would count once.

## 6. Environment switches added

`SNESRECOMP_HANDBACK_CONTINUE=0` (restore P1's old 2–4-byte window) and `SNESRECOMP_ENTRY_LANDING=0`
(disable P2) both default **on**; each makes the change bisectable in one run.

## 7. Landing plan

This is a **runtime** change, so it lands by moving a pin, not by regenerating:

1. merge `ffvi/entry-landing-and-1byte-handback` into the fork's `main` (the branch is pushed and its
   head is `563e870b`);
2. bump `external/snesrecomp` in the game repo from `21fd2a24` to the merge commit — **no regen**: the
   generated program is unchanged (`473c59f4…`), and `tools/gen-lock-check.sh` stays green because
   `gen.lock` records generation inputs, not the runtime;
3. bump `snesrecomp = …#<merge>` in `the web platform/external.ff3.pins` **and re-record
   `platform/core/core-fingerprint.ff3.txt` in the same change** — a runtime change builds a different
   binary, so the pinned core fingerprint that the deploy and its tests compare against necessarily
   moves. (Title 1's pin is an ancestor and is unaffected by this branch.)

Nothing in this change touches `port/recomp/*.cfg` or `port/src/gen/`, which is why no gate below is a
formality on a regenerated tree.

