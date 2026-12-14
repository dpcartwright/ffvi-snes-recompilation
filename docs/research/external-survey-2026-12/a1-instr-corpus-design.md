# A1 — Per-instruction 65816 conformance corpus (design, not implementation)

Follow-up to `build/research/00-SYNTHESIS.md` §A1 (XenonRecomp: one `.s` per instruction with
`#_ REGISTER_IN` / `#_ REGISTER_OUT`, diffed against expected values). Read-only design pass: nothing
under `external/snesrecomp` was edited, built, or run. Every path below is the implementation brief.

## 0. What exists — build on it

`external/snesrecomp/tests/cpu_diff/` is already an Axis-1 translator differential:

* `gen_ops.py` builds a synthetic LoROM (`tests/v2/_helpers.make_lorom_bank0`) holding
  `<opcode bytes> + RTS` at `$00:8000` and calls the **real** emitter
  `v2.emit_function(…, bank=0, start=0x8000, entry_m, entry_x)`; the symbol is `<name>_M{m}X{x}`
  (`v2/naming.variant_suffix`).
* `cpu_diff.c` runs that compiled body and one `interp816_runOpcode()` from an identical CPU state on
  two buses and diffs registers/flags (+ a memory window for store/RMW).
* Recorded result (`docs/validation/accuracy-history.md` §Axis 1): 533 variants, 1.599 M checks, 0
  divergences — after it found three real codegen bugs (ADC/SBC ignored BCD; `BIT #imm` set N/V;
  `TDC`/`TSC` gated A on `m_flag`).

Gaps this closes (all verified in the files):

1. **Not a gate.** Only `run.ps1` (mingw/Windows) drives it; neither the fork's `tests:c` job (`gcc:13`,
   `bash tests/run_c_tests.sh`) nor the outer pipeline runs it, and `gen_ops.c` is uncommitted — so
   nothing in either repo proves it still passes.
2. **No committed expectations.** 3000 xorshift states/op from one global seed: adding a case
   reshuffles every later case's inputs, so coverage is neither reproducible nor reviewable.
3. **Compare surface narrower than the state.** It checks A,X,Y,S,D,DB,C,Z,V,N,Df,M,Xf — never **I, PB,
   the emulation flag, packed P, next-PC, or cycles** — while `interp_bridge.c:561-575`
   (`sync_cpu_to_interp`/`sync_interp_to_cpu`) maps exactly those in production (`PB↔k`, `emulation↔e`,
   `I`, `cpu_mirrors_to_p`).
4. **Opcode holes.** Covered: imm/implied/acc/transfer/flag/dp/abs/abs,X/abs,Y/(dp,X)/(dp)/(dp),Y/
   [dp]/[dp],Y/long/long,X + 13 push/pull. Absent: `STK` (8) and `STK_IY` (8), `(abs)`/`(abs,x)` (4),
   `REL`/`REL16` (11), `REP`/`SEP`/`XCE`, `TSB`/`TRB`/memory `BIT`, `PEA`/`PER`/`PEI`, `MVN`/`MVP`,
   `NOP`/`WDM`/`BRK`/`COP`/`WAI`/`STP`, `STZ dp,x`/`abs,x`, `LDX dp,y`, `LDY dp,x`, `CLI`/`SEI`,
   `RTL`/`RTS`/`RTI`.
5. **`e=0` only**: `g_cpu.emulation = 0` and `ip->e = false` are hardcoded.

Deliverable: `tests/cpu_conformance/` — `cpu_diff` hardened into a coverage-closed, deterministic,
CI-wired corpus with a committed golden. Not a second harness.

## 1. Case matrix

**Table of record:** `recompiler/snes65816._OPCODES` — 256 entries (every byte value defined; an
undecodable byte is a hard build error, `v2/decoder.py:1640`), 91 mnemonics, 22 modes. Measured
per-mode counts: imp 44, abs 27, dp 25, imm 19, dp,x 18, abs,x 17, long 10, rel 9, abs,y 9, (dp,x) 8,
(dp),y 8, [dp] 8, [dp],y 8, stk 8, (stk,S),y 8, long,x 8, acc 6, dp,y 2, rel16 2, (abs) 2, (abs,x) 2.
`recompiler-rs/src/insn.rs` ports the same table; its `Mode::index()` (0..21) is the mode numbering in
case ids.

A case is `(opcode, mode-from-table, m, x, e, state-vector)`, generated mechanically:

* **Width axis.** The compiled program's variant space is `(m,x)` alone — `variant_suffix(m,x)`,
  manifest nodes `BBAAAA:MxXx`. Every case runs at `m∈{1,0} × x∈{1,0}`; `imm` is the MDep/XDep length
  callable, so an `m=0` immediate case carries the 16-bit operand form and `LDX/LDY/CPX/CPY #` follows
  `x`.
* **`e` axis is per-class, not a cross product.** `cpu_state.c:1531` resets to `emulation=1` and the
  emitter *does* branch on it at runtime — XCE (`codegen.py:1059-1062`), RTI (`:2544`, pulls PB only
  when `!emulation`), BRK (`:2742`, native vector validated only) — but nothing else reads
  `emulation`: push/pull width and the stack page come from `m_flag`/`x_flag`/`S`. Therefore `e=1` is
  REQUIRED for XCE, RTI, BRK, PHP/PLP, the 13 push/pull ops, REP/SEP (must not clear M/X in emulation),
  TSX/TXS; and still GENERATED for every other opcode tagged `oracle-normative`, `production_reachable:
  false`, because the node key space has no `e` dimension (`v2/decoder.py:3372` notes RTI's emulation
  dependence is outside local analysis). A divergence there is filed, never silently skipped.
* **Illegal / undefined — named, not guessed.** Native-only under `e=1`: `TXY/TYX/TCD/TDC/TCS/TSC`,
  `PHX/PLX/PHY/PLY/PHB/PLB/PHD/PLD/PHK`, `PEA/PER/PEI`, `MVN/MVP`, `BRL/JML/JSL/RTL`, both `STK` and
  `STK_IY` — cases tagged `illegal-e1`. `$EB` is `XBA` in our table at both `e` while hardware aliases
  it to XCB when `e=1` [INFERENCE: datasheet, not repo-verified], so `(0xEB, e=1)` is a
  `known-divergent` case carrying that reason, making the alias visible instead of assumed. `WAI`/`STP`
  set `Interp816.waiting`/`.stopped` — compared, and the harness must not loop on them. `BRK`/`COP` are
  vector-vs-host-marker (`Interp816.brkHookEnabled`): one cell pins `false` (architectural vectoring),
  one pins `true` tagged `host-marker`, because the fallback tier historically uses BRK as a bridge
  marker. Word access at `$xx:FFFF` for dp/abs — `cpu_read16`/`cpu_write16` read physically-contiguous
  bytes and cross the bank (`accuracy-history` §Axis 1 "untested edges") — becomes a **positive** case
  (`dp+0xFF`, `abs=$00FF/$FFFF`) with the oracle as normative.
* **Dedupe.** Cases collapse when the emitted C is byte-identical and the vector set is identical:
  key `sha256(emitted_source) || opcode-bytes || m || x || e` (`CLC` → one body; `ADC #` → four).
  Collapsed cells are recorded as `collapsed_into` so closure stays provable.
* **Closure rule (the anti-hole).** `tools/corpus_closure.py` derives the legal cell set from
  `_OPCODES` (mode → operand shape; MDep/XDep → width axis; the native-only list → `e` axis) and
  asserts `emitted_cells == legal_cells`, printing both symmetric differences: a table entry with no
  cell fails the gate. This mirrors `tests/v2/test_lowering_coverage.py::
  test_every_mnemonic_in_opcode_table_is_dispatched`, which already covers the mnemonic half.
* **Vectors are targeted, not uniform-random.** Per class, edge sets: ALU/compare operands
  `{00,01,0F,7F,80,F0,FF}` × A `{00,01,7F,80,FF,99}` × `C∈{0,1}` × `D∈{0,1}` — the V sign-conflict and
  BCD nibble corners only arrive by construction, and BCD is where `codegen._emit_addsub`'s decimal
  branch lives (`:740-742`, "mirrors interp816's nibble-wise algorithm exactly"). Plus `D` low byte
  0/≠0 (the `dp_add` cycle term), index at `0x00/0xFF/0x100/0xFFFF` (page-cross, long,X bank carry),
  `S` at `0x01FF/0x0100/0x1FF` (push/pop wrap), `DB/PB ∈ {0,1}`, high-D (`D+dp ≥ $2000`). A random arm
  stays at 64 states with `seed = blake3(case_id)` so fuzzing continues without reshuffling others.

## 2. The oracle, and exactly what is compared

**Grounded claim:** the oracle is our own byte interpreter — `interp816_runOpcode()`
(`runner/src/snes/interp816.{c,h}`, vendored LakeSnes/MIT), the same function the production fallback
tier drives one instruction at a time in `interp_bridge.c:3890`. Not snes9x, not a hand table: the code
that executes the game's interpreted residual answers the corpus. Two consequences stated up front: a
bug shared with the interpreter is invisible here (§5), and a LakeSnes re-vendor must re-bless the
golden — that diff *is* the review surface.

* **Compiled arm.** `gen_cases.py` → `emit_function` on the synthetic image, body = `<case bytes>` +
  one `RTS`, `func_name = c_<opcode>_<mode>`; the emitted `_M{m}X{x}` variant is what a recompiled game
  calls. Convention inherited from `cpu_diff.c`: `host_return_valid = 0`, then `S -= 2` to undo the
  epilogue's frame pop so observed `S` is the opcode's own effect; `cpu_mirrors_to_p(&cpu)` after setup.
* **Oracle arm.** `interp816_init(bus, read, write)` + one `interp816_runOpcode()`, state loaded with
  the bridge's own field map (`a↔A, x↔X, y↔Y, sp↔S, dp↔D, db↔DB, k↔PB, c/z/v/n/i/d, mf↔m_flag,
  xf↔x_flag, e↔emulation` — `interp_bridge.c:561-567`).
* **Bus.** Two independent flat buses + `mapa()` low-WRAM canonicalisation (already in `cpu_diff.c`:
  the recomp routes dp/WRAM to `$7E`, interp fetches `$00` — one physical offset for both), a
  `$7E:0000-1FFF` window, a far `$C0-$C1` window for long modes, planted pointers for indirect modes.
  New: every write must land in a declared window; an out-of-window store is its own failure
  (`escapes-window @addr`) instead of corrupting the next case.
* **Three-way, cheaply.** The golden pins the *oracle's* answer, so one run checks compiled == oracle
  (live differential) **and** oracle == golden; a failure names which pair broke.
* **The bridge is out of the link, its contract is in.** `interp_bridge.c` needs `snes.h/apu.h/
  debug_server.h` and `<intrin.h>` (MSVC) across 5.5 k lines, so a standalone build is its own project.
  Instead `tests/cpu_conformance/test_sync_surface.py` parses the bodies of
  `sync_cpu_to_interp`/`sync_interp_to_cpu`, extracts the field pairs, and fails if any pair is absent
  from the corpus's compare list. The compare surface is then derived from production rather than
  chosen by hand, which closes gap 3 structurally.
* **Compared, in full:** `A, X, Y, S, D, DB, PB, m_flag, x_flag, emulation, C, Z, V, N, I, D(decimal),
  waiting, stopped`, packed `P`, `Δcycles`, the `RecompReturn` code, operand-fetch length, and a bounded
  memory diff over the declared windows for every writing class (store / RMW / push / block-move).
  `P` is compared after `cpu_mirrors_to_p`, masked to the defined bits — bits 5/4 (M/X in native, what
  the emulated byte reads) are copied verbatim from the oracle into the golden so the choice is visible.
  [INFERENCE: the exact mask is a decision to confirm against interp816's P packing at build time.]
* **Cycles.** `Δcpu->cycles` (the emitter charges a per-block constant, `emit_function.py:2595`) minus
  the charge of a **control function containing only `RTS`**, against the int `interp816_runOpcode()`
  returns. `snes_cycles.instr_cpu_cycles(op, m, x, e, …)` is printed as a third witness on failure —
  never the expected value, because the oracle is the interpreter, not the model. `master_cycles` is
  printed, not asserted: it is region-weighted (`cpu_add_aot_master_cycles`) and the harness has no region.
* **Next PC.** Transfer classes (`Bcc`, `BRA`, `BRL`, `JMP`, `JML`, `JSR`, `JSL`, `RTS`, `RTL`, `RTI`)
  end in a transfer, not a return, so they use a *seq epilogue*: body = `<opcode>` + `NOP` + `RTS`, the
  branch landing on the `NOP` (taken) or the `RTS` (not-taken), with flag vectors forcing both splits.
  What is compared is the observable next-PC delta and the taken-edge charge — `CpuState` has no `pc`
  field; advancement is the caller's `RecompReturn` `SKIP_n` contract (`cpu_state.h:117-124,236-241`),
  so the harness records the return code and its implied length. That is precisely what the 55-save
  corpus cannot localise.

## 3. How a case is written down, and where it lives

All in the fork `<fork-url>/snesrecomp` (the pin at `external.pins:102`), under
`tests/cpu_conformance/`:

| File | Role | Committed |
|---|---|---|
| `gen_cases.py` | Derive cells from `_OPCODES` + vectors, call `emit_function`, write `gen_cases.c` (bodies + `g_cases[]`). Successor of `cpu_diff/gen_ops.py`. | yes |
| `vectors/*.json` | Per-class state vectors + operand edge sets, hand-editable (`alu.json`, `shift.json`, `stack.json`, `branch.json`, …). | yes |
| `conformance.c/.h` | Runner: setup, two buses, three-way compare, reporter, exit 0/1. `Case` = `OpTest` + `e`, `illegal_e1`, `want_mem_window`, `class`, `seed`. | yes |
| `golden.jsonl` | **Committed expected values**: `{id, opcode, mode, m, x, e, seed, in{}, out{}, cycles, ret, mem_digest, status}`, `status ∈ pass | known-divergent | illegal-e1 | oracle-normative`, reason string mandatory. | yes |
| `golden.sha256` | Checked before the run, so a truncated golden cannot read as a pass. | yes |
| `tools/corpus_closure.py` | Cell-set closure vs `_OPCODES` (§1). | yes |
| `test_sync_surface.py`, `test_corpus_determinism.py` | compare list ⊇ bridge sync pairs; two `gen_cases.py` runs give byte-identical C and identical case ids. | yes |

Case id `opc-<opcode:02x>-<mode-index>-m<m>x<x>e<e>-v<n>`: stable, sortable, the unit of both the golden
and the failure message. Generated C stays **uncommitted** (derived, into `build/`); the **golden is
committed** — that is what makes the gate reviewable and an interpreter change loud. Modes: `--check`
(CI default), `--bless` (rewrite golden; the diff belongs in the MR), `--diff` (live three-way report, no
write). `tests/cpu_diff/` is **deleted at cutover**; `accuracy-history.md` §Axis 1 gains a pointer line.

## 4. Wiring it as a gate

* **Fork:** one new section in `tests/run_c_tests.sh` — `echo "=== instr-conformance ==="`, then
  `python3 tests/cpu_conformance/gen_cases.py`, then `gcc -std=c11 -Wall -Wextra -Werror -O1 -I
  runner/src -I runner/src/snes conformance.c build/gen_cases.c runner/src/snes/interp816.c -o
  $OUT/instr_conformance` and run it. It inherits the `tests:c` job (`gcc:13`, `tags:
  [<build-host>-docker]`, 45 m) and so the failure-set posture of `tools/ci_failure_set.py --format c`:
  sections are named, an unguarded abort is ABORTED, never a pass. A missing/stale `golden.sha256`, an
  absent `python3`, or uncompilable generated C is **exit 1** — not `(skipped: …)`.
* **Outer repo:** one job `gate:instr-conformance`, `extends: .rules-main-or-mr`, `tags:
  [<build-host>-docker]`, image `gcc:13` (the fork's `.c-base` proves that image compiles this code;
  `python:3.12-slim` has no compiler), running only that section against the **pinned** checkout
  (`SECTIONS=instr-conformance bash external/snesrecomp/tests/run_c_tests.sh`), artifact
  `instr-conformance.log`. Rationale: `external.pins` moves about weekly (last four bumps 2026-12-06 →
  2026-12-10) and a bump is currently validated only end-to-end; this fails the pin boundary on the
  first changed instruction semantics, in seconds, naming the opcode.
* **A failure names:** case id; opcode + mnemonic + mode string (`insn.Mode::as_str`); the arm's
  `m/x/e`; seed and input state; the mismatched field with both values (`recomp/oracle`), and for
  memory the address and both bytes; which arm pair broke; the return code and Δcycles from both sides;
  the escaped-window address if any. The log header carries run identity per `docs/COVERAGE_FEEDBACK.md`
  — fork HEAD, `gen_cases.c` sha256, harness binary sha256, `sha256` of the `_OPCODES` table,
  generator/recipe digest from `port/gen.lock`, gcc and python versions.
* **Budget:** 256 opcodes × mode-legal widths × `e` arms × ~32–96 vectors ≈ 40–70 k checks, under the
  existing 1.6 M; guard with `timeout 600`. [INFERENCE: wall time seen only via `run.ps1`, not re-timed.]

## 5. What it catches — and what it does not

**Catches**, localised to one opcode before any game runs: BCD/nibble and V-flag arithmetic in
`_emit_addsub`; width gating on transfers/ALU and index high-byte zeroing (`cpu_p_to_mirrors`);
effective-address arithmetic per mode incl. dp wrap, `(stk,S),Y`, long,X bank carry, the `$xx:FFFF`
contiguous-word choice; `P`-mirror sync after REP/SEP/PLP/RTI; stack page and push/pull width in both
`e` states; `SKIP_n`/transfer-length mistakes; a per-opcode cycle-model error; an IR op the emitter
silently drops (`codegen.emit_op` returns `/* UNHANDLED IR op … */`, so the corpus asserts no
`UNHANDLED` survives into `gen_cases.c`); drift in the bridge's field map; a LakeSnes re-vendor that
changes interpreted semantics, via the golden.

**Does not catch:** anything spanning two instructions — liveness/phis, block-constant cycle charging
(the `RTS` control subtracts it, so only a whole-body charge error survives), region pacing, the JSR/JSL
frame + `host_return_valid` ABI, trampoline/tail-call unwind, resume and AOT-continuation,
dispatch-table and `IndirectGoto` paths, an interrupt landing between two ops, LLE/HLE routines
(`ram_routine` blobs never reach the emitter), PPU/DMA/cart/MMIO — and nothing about *reachability*
(`program_manifest.json` dispositions, i.e. which code is compiled at all). It cannot catch a fault both
arms share, since the oracle is the interpreter: a wrong `interp816` rule surfaces only as an
`oracle-vs-golden` diff on a re-vendor, or via the end-to-end gates. Fused/peephole codegen across an
opcode pair is a genuine hole; its follow-up is a tier-3 `seq-` corpus on the same table (2-instruction
bodies, same three-way compare). Per §A1 this is **insurance for the compiled arithmetic**, not a lever
on the 885k residual — that residual is harness entry shape, and this gate does not move it.

## 6. Implementation order (no further decisions required)

1. Move `tests/cpu_diff/` → `tests/cpu_conformance/`; `OpTest` → `Case` with the §3 fields.
2. Land `test_sync_surface.py` first (it fails on I/PB/emulation — that is the point), then `e` and the
   full compare list; then the window-escape check, Δcycles via the `RTS`-only control, `ret`/next-PC.
3. Replace the hand-written op lists with cell derivation + `corpus_closure.py`; collapse by
   emitted-source hash; add `vectors/*.json`; seed the random arm from `blake3(case_id)`.
4. Extend `gen_cases.py` to branches/jumps (seq epilogue), `STK`/`STK_IY` (S-relative pointers),
   `MVN`/`MVP` (bounded `A` = `move_bytes`, bank-wrap cells).
5. `--bless` the golden + `golden.sha256`; adjudicate every non-`pass` line in the MR description.
6. Wire the `run_c_tests.sh` section and the outer job; delete `tests/cpu_diff/`; pointer line in
   `accuracy-history.md` §Axis 1.
