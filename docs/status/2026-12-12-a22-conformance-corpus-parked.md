# 2026-12-12 — A22 per-instruction conformance corpus: operand defect fixed, five classes left

Status: **operand defect fixed; 5 classes still to adjudicate.** First written when the runner
reported `genuine=1294` and none of it was trusted. The defect diagnosed below was then fixed
properly and the count fell to `genuine=194`, all of it now in five named classes. Recorded here so
the next person starts from evidence instead of repeating six delegated-run rounds.

### Update — operand fix landed, 1294 → 194

The cause diagnosed in this document was fixed: the case row now carries its own instruction bytes
and length (`gen/cells.py` `body()` builds the ROM and the emitted block from one source;
`gen_cases.py` emits `g_gen_code_<variant>[]` + `code`/`clen`; `conformance.c` plants
`memcpy(&RAM/RAM2[0x8000], gc->code, gc->clen)` with the case's OWN length, exactly as
`cpu_diff.c:140` did). A **positive control** was required first and passed: each case's own bytes
planted → `LDA #42` gives `A == $0042` on BOTH arms at both widths, matching the hand answer.

Result, parent-verified by running it:

```
==== 35796 checks, 194 failures, 1884 cells ====
  A 8  X 8  Y 8  S 110  PB 20  C 4  I 16  P 20   (genuine)
  emu 856 structural (e=1 tag)
genuine=194 classified=856 cyc_witness_out_of_band=8
```

Buckets that collapsed, confirming the diagnosis: **Z 148→0, N 163→0, V 8→0, DB 12→0, Xf 8→0**
(operand-dependent, all gone), and **A 328→8, C 78→4, P 358→20**. The survivors are no longer a
scatter — they cluster into five classes, each a place where the harness's *stub model* differs from
the runtime, not a codegen question:

| class | opcodes | fields |
|---|---|---|
| BRK / COP | `opc-00`, `opc-02` | I, S, P |
| control transfers | `[bytes removed]` | S (frame accounting) |
| block moves MVP/MVN | `[bytes removed]` | A, X, Y, P |
| RTI | `40` | PB |
| XCE (e=1) | `fb` | C |

Named example: the new `stubs.inc:46-47` `cpu_dispatch_call_pc` returns without pushing the 2-byte
JSR frame that `runner/src/cpu_state.c:1317` pushes — the stated cause of the `S 110` bucket, and a
stub bug rather than a divergence. (`S` rose 102→110 on the fix, which is honest and expected: the
fix routed `JSR (abs,X)` through that stub for the first time.) Green throughout: `corpus_closure.py`
`missing=0 extra=0 parse_errors=0`, `golden.py --check` re-blessed and verified, `test_sync_surface.py`
failing by name then passing. The old `golden ok: 1884 cases` figure was measured under the old
inputs and never described the operand-planting run.

**Each of the five classes is now settled as (b) genuinely divergent, declared model difference —
none is (a) a codegen bug and none is left (c) unexplained.** Citations are to the emitter and the
oracle, read, not guessed:

| class | verdict (b) — mechanism | citation |
|---|---|---|
| BRK / COP (`00`,`02`; I,S,P) | oracle **vectors**: sets I, pushes a 4-byte frame; the emitted body enters by direct call and runs no vectoring, so I is never forced | `interp816.c:1074` (BRK) / `:1095` (COP), frame `:1070-1072` |
| control transfers (`[bytes removed]`; S) | whole block-frames at four widths; `JMP`/`RTS` touch no stack yet still get the concessionary RTS pop; `JSL-22` is +3 because the oracle pushes a bank byte + word | `interp816.c:1275`, `:1288-1289` |
| MVP/MVN (`44`,`54`; A,X,Y,P) | the emitter runs `do … while (A != 0xFFFF)` to exhaustion; the oracle steps one byte | `codegen.py:2796-2828` vs `interp816.c:1494-1500` |
| RTI (`40`; S,PB) + RTL/JMP-long PB | the oracle reloads K from the vectoring handler; the emitted block never writes PB, so `0` survives | `interp816.c:1475`, `:1471-1476` |
| XCE (`fb`, e=1; C) | the oracle's `setFlags` **refuses** the resulting state (clamps `mf=xf=true`, forces S into `$01xx`); the emitter swaps and truncates instead | `interp816.c:2636-2641` + `:440-442`; `codegen.py:1055-1065` |

That last citation corrects an earlier note here, which named `interp816.h:442-446` — a file that has
no such line (it is 109 lines); the code is in the `.c`. Two honest caveats carried forward: the BRK
`S` delta is arithmetically exact from the oracle side but has **no line-level emitter citation** (the
`$00`/`$02` bodies emit no frame at all), and `JSR (abs,X)` `$FC`'s 8 `S` rows *disappeared* when the
massaging line was removed rather than being fixed — the underlying `$FC` frame divergence is still
there, unmatched, and is explicitly not claimed as resolved.

**Decision: the harness is a working diagnostic instrument, not a CI gate, and is deliberately not
wired into `run_c_tests.sh`.** It has twice proven it can separate an operand-feed fault from a
codegen fault (474 → 194 with the operand fix; 1294 → 194 across the two). But 194 failures against
856 declared structural rows is a characterised *measurement*, not a pass/fail line, and a gate that
tolerates 194 known differences is not a gate. It stays a tool until (if ever) the five classes are
either fixed in the emitter or given declared, separately-counted tags the way the cycle witness is.
The `emu 856` structural tag remains: `ip->e` is not synced to the arm, and forcing it breaks the
golden.

Goldens: `golden.jsonl` re-blessed, `golden.sha256` = `250e49ee4f31f3f0fc5a70ca714195a302d0e1fb65277a7418ff09254495c0ff`,
`sha256sum -c` OK, `golden.py --check` `golden ok: 1884 cases`. (An earlier note reported a different
`golden.sha256` value; the file and the digest agree now, verified directly.)

## What A22 was for

The external survey's one item aimed at making a *codegen* change cheap to check: a per-instruction
65816 conformance corpus, one case per `(opcode, mode, m, x, e)` cell, three-way compared
(compiled vs the interpreter oracle vs a committed golden). Design:
`docs/research/external-survey-2026-12/a1-instr-corpus-design.md`; adopt entry A22 in
`00-SYNTHESIS.md`. Rationale was that every remaining lever (P3's emitter fix, A18's dispatch table)
is a codegen change, and today the only verdict available is a multi-hour corpus + 885k + co-sim run.

**That rationale has not been delivered.** Everything below is in the fork
the rampack worktree @ `563e870b`, path
`tests/cpu_conformance/`, and is **untracked** (nothing committed).

## What genuinely works (verified by the parent, not by a delegated-run report)

| check | exact observed result |
|---|---|
| `python3 tests/cpu_conformance/gen_cases.py` | `cases=1884 variants=1024`, deterministic |
| `python3 tests/cpu_conformance/tools/corpus_closure.py` | `legal(e=0)=1024 emitted(e=0)=1024` / `legal(e=1)=860 emitted(e=1)=860` / `legal=1884 emitted=1884 cases=1884 ids=1884 missing=0 extra=0 parse_errors=0`, exit 0 |
| `python3 tests/cpu_conformance/test_sync_surface.py --red` | `FAIL: cpu_diff 15-field set lacks ['I', 'PB', 'emu'] (bridge syncs them)` — fails **by name**, as required |
| `python3 tests/cpu_conformance/test_sync_surface.py` | `PASS: conformance.c compare list has I, PB, emulation and the rest of the sync pairs` |
| `python3 tests/cpu_conformance/golden.py --check` | `golden ok: 1884 cases` |
| `./build/instr_conformance` | builds, runs, exit 1, `==== 35796 checks, 1294 failures, 1884 cells ====` |

Also real: the emitted C compiles for all 256 opcodes with zero `UNHANDLED` markers, and the
`stubs.inc` bus is properly `mapa`-canonicalised (`stubs.inc:7-23`) — the dp/WRAM mirror is handled.

## Why the failure count is not a verdict

The runner reports `1294` "genuine" divergences spread over A 328, P 358, N 163, Z 148, S 102, C 78,
PB 32, Y 24, X 20, I 16, DB 12, V 8. Four separate hypotheses were tested and **refuted**:

1. **Harness bus/dp canonicalisation missing.** FALSE — `stubs.inc` has `mapa` and every accessor
   routes through it (`conformance.c:29` includes it). (The parent first mis-read this by grepping
   `conformance.c` alone and missing the include.)
2. **Oracle bypassing the bus via its optional word hooks** (`interp816.h:54-56`, consumed at
   `interp816.c:492-507`). FALSE, and proven with a control: supplying the hooks moves the count
   **1294 → 1622**, and a hook that claims the pair but consumes one byte moves it to **2440** — so
   the hooks *are* on the executed path, and with them NULL a 16-bit oracle access is already two
   calls through the harness's `mapa`-ed byte callbacks (`interp816.c:77-107`). Bus corrections
   cannot move these rows. Experiment was built in `/tmp`; the tree was left byte-identical
   (`sha256sum -c` over 9 entries, all OK).
3. **"Operand-vector defect"** (first retry's claim, dismissed by the second). — **THIS ONE IS REAL,
   and it is the cause.** See below.
4. **The failures being genuine codegen/oracle disagreements.** Not supported: the end-to-end
   evidence points the other way (885k and the 55-save corpus pass with byte-identical `of`; both
   co-sims GATE PASS; the game plays), so 1294 independent codegen bugs is implausible.

### The cause, stated with evidence

`gen_cases.py` emits each case row as `{ mnem, op, mode, e, m, x, modestr, &fn, 0x11, 0x22, 0x33,
0x1FF, 0, 0, 0, 0, id }` — **initial registers only. The row carries no operand bytes.** So the
runner cannot plant a case's operands into either bus; instead it does
`memcpy(&RAM[0x8000], body, 5)` / `memcpy(&RAM2[0x8000], body, 5)` (`conformance.c:153-154`), using
the *emitted body* with a hard-coded length. `cpu_diff.c:140` instead planted the **case's own**
code with the **case's own** length (`op->code`, `op->len`).

The decisive symptom, needing no addressing model at all:

```
DIVERGE id=opc-a9-02-m0x0e0-v000  LDA-A9 e=0 m=0 x=0   recomp A=8192 oracle A=4112
```

`LDA #imm` is an immediate: there is no memory read and no width question — the operand **is** the
data. The compiled arm produces `$2000` (8192) and the oracle `$1010` (4112): **two different
constants.** So for this class the two arms are being fed different operands and the comparison is
meaningless by construction. Any bucket dominated by operand-dependent fields (A, N, Z, C, V, P) is
therefore contaminated.

Not yet adjudicated separately: the `BRK` rows (`recomp I=0/1 oracle=1` — the compiled arm does not
set I, and `S` differs by 2) and the `Xf 8 mixed` bucket (`interp816.c:442-446`, oracle forbids `x=0`
under `e=1`). Those may be real; they are small and must be settled individually.

## What the gate needs before it can be trusted

1. **Put the operands in the case table and plant them in both buses** — the case's code bytes and
   its length, exactly as `cpu_diff.c:140` did, so both arms provably execute the same bytes at the
   same address. Until this is done the failure count means nothing.
2. **Positive control first**: assert a trivial case (`LDA #$42` → `A=$42`) passes, and that
   `cpu_diff`'s existing passing set still passes under the new runner. A harness that cannot pass a
   case whose answer is known by hand is not a gate.
3. Then re-adjudicate the remainder, one class at a time (BRK/COP, the `e=1` width rules, the
   `Xf` bucket), each with a named cause or an explicit "unexplained".
4. Then wire the section into `tests/run_c_tests.sh`. **There is no `SECTIONS` mechanism in that
   file** (the design doc's §4 wiring claim is wrong) — it is plain sequential `echo`/build/run under
   `set -euo pipefail`, so a nonzero exit from a new section *is* the gate failure.
5. `tests/cpu_diff/` is still present and untouched; it is the live reference for the stub list and
   the planting convention. Delete it only at cutover.

## Consequence for the plan

A22 was to be the instrument that made P3 and A18 cheap to validate. It is not that yet. P3 (the
`PHP`/`PLP` width continuation) is therefore **deferred**, and if it is taken it must be validated by
the existing six gates (corpus `of` equality on three hosts, 885k on x86 and arm64, both co-sims) —
the full cost the corpus was meant to avoid. A18 was already ranked behind P3 and is robustness, not
a lever on the 152-cycle residual.

## Processes

Four delegated-run rounds, ~80 minutes, ~1.4 M tokens, no committed artifact. The first delivered nothing
(it deleted the working-tree `tests/cpu_diff/` and left a half-staged `git mv`; both were restored
from git and the tree verified back to `563e870b` content). The later runs produced the working
`cells.py`/`gen_cases.py`/`conformance.c`/`golden` set above and, importantly, three correctly
*refuted* hypotheses. The lesson worth keeping: for this workload, a brief must fix the *incremental*
shape (one module, run it, then widen) and require a positive control before any failure count is
believed — a count of unclassified failures is not a result, and every one of the four runs was
willing to report one.
