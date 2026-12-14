# 77. Witness gate: the 571 caller-side width witnesses are NOT correct (behavioural falsification)

*(Copied from <build-host> `root-payoff/witness-gate/gate-report.md` by Main while the queued follow-ups (`wg-gate4.sh`, `wg-gate5.sh`) were still running. Author: WitnessGate (<host-name>), 2026-12-12.)*

## Summary

The gate is a two-sided instrument and it FAILED the arm: two saves reached a different guest
state than baseline from the same save and inputs (`ff3_save04` badly - 46349/131072 WRAM bytes,
all SRAM, and the save file itself changed; `ff3_save05` by one byte at `$7E88D1`), while the
control save `ff3_save01` was identical in BOTH the cycle ruler and guest state with 618285
cycles moved out of the interpreter. So the test passes a good arm and fails a bad one.

Independently, the walk that produced the 571 is CIRCULAR, measured without any build: it infers
each return width from the length of an immediate decoded using that same width (26 of 60 edges
are pure echoes, 34 vary, 0 constant, 0 set by REP/SEP). The original walk also mis-decoded
opcode `0xF3` as `SEP` (`SEP` is `0xE2`); corrected, the both-width subset is 60 edges/32 lines,
not 56, and 4 of its lines contradict the 571 on the same key. A holdout AGAINST THE COMMITTED
VANILLA DIRECTIVE SET IS available after all: 14 exact-key agreements, 1 exact-key conflict
(`EE1998:M0X0`), 10 same-PC conflicts, 543 unrepresented.

Conclusion: do not land the 571. The caller-side walk is not sound as built (docs/75's own
caveat, now measured).

**Follow-up, 2026-12-13 (Main, from `docs/research/79-decoder-audit.md`).** The `0xF3` error named in this report was in **this report's own ad-hoc walk, never in the shipped decoder** - `insn.rs:345` is `(0xF3, "SBC", StkIy, 2)` (stack-relative indirect indexed, not immediate), matching cc65, the Python twin and the runtime; `SEP` is `0xE2`. So the walk was wrong twice over: circular in construction and wrong about the opcode. The doc-77 falsification of the *conclusion* stands unchanged (it rests on guest state, not on `0xF3`), and this only strengthens the lesson: an unaudited ad-hoc script is not evidence. The 79 audit separately exonerates the shipped decoder outright (248/256 exact vs cc65, 1024/1024 lengths vs the runtime interpreter, 41533/41533 vs the project's disassembly authority).

---

# 77 — Witness gate: the 571 caller-side width witnesses, tested against behaviour

Host `<build-host>` (<build-host-name>), directory `<tree>/romhack-exp/root-payoff/witness-gate`, agent `WitnessGate`, 2026-12-12. ROM `romhack-1.7.sfc` (sha256 `3c128e41751686d25d3199eae24a1f8179169a9910e18eeab6339e915c88017f`), analyzer `romhack-exp/bin/snesrecomp-analyze` (sha256 `a8e4f5f6eecbd55fa8d66ce4bcf48dd17e70097488fe294f9e5360a17d48f134`). Every number below came from a command listed in the appendix and was read back from the file it wrote on that host. docs/75 and docs/76 appear here only as claims under test.

## Answer

_Computed gate counters (the prose verdict is §5):_

| leg | arm | saves compared | `of` identical to baseline | `of` DIVERGING | rows present in one arm only | Δinterpreted work |
|---|---|---:|---:|---:|---:|---:|
## 1. Run C reproduced (brief step 1)

The 571 lines were re-derived in this tree from `root-payoff/continuation-measure.json` rather than copied, and the resulting file is **byte-identical** to the sibling `cfgC/bankc3.cfg`; the analyzer then reproduces run C node-for-node.

```
continuation-measure.json    sha256 240eecfe663c7c513609b2e5fdc9105ecc8b83f1f39529040cbdd9ad4d9f2afd
continuation-facts.json      sha256 a7fb2b780639a6d613e0b09fb969582781c1784f9924ee82bb6b7845c201c3d6
the 571-line fact set        sha256 ea38771f95b85026ba514fcfb319edc9c8f9166b3333b4d2ea5ddb4818ffc413
   width-preserving (exit == entry) 556 | width-changing 15
baseline cfgF/bankc3.cfg     sha256 9534bf97e7ed40d333a635b99c081f561df165e6a6a5837712bef0005ca84c9f
this tree cfgWG-C/bankc3.cfg sha256 b204a6d5b2ca9dc644b809df22c82d20516c74981c58a4605db7dcef1998d3de
sibling   cfgC/bankc3.cfg    sha256 b204a6d5b2ca9dc644b809df22c82d20516c74981c58a4605db7dcef1998d3de
added lines identical (sorted) True | whole file byte-identical True
```

```
--- arm F (0 fact lines added): v2_analyze.py --all-cfg-roots
analysis: 7095 roots -> 9847 exact variants, 24416 edges
analysis: 8361 AOT-eligible, 1486 LLE-only
analysis: wrote <tmp>/snesrecomp-native-analysis-priudmur.json in 12.830s
analysis: 7095 roots -> 9847 exact variants, 24416 edges
analysis: 8361 AOT-eligible, 1486 LLE-only; discovered 1 dispatch helpers and 0 inline-argument routines
analysis: wrote <tree>/romhack-exp/root-payoff/witness-gate/manifestWGF.json
--- arm C (571 fact lines added): v2_analyze.py --all-cfg-roots
analysis: 7095 roots -> 10174 exact variants, 27829 edges
analysis: 9342 AOT-eligible, 832 LLE-only
analysis: wrote <tmp>/snesrecomp-native-analysis-61uyqzwp.json in 14.753s
analysis: 7095 roots -> 10174 exact variants, 27829 edges
analysis: 9342 AOT-eligible, 832 LLE-only; discovered 1 dispatch helpers and 0 inline-argument routines
analysis: wrote <tree>/romhack-exp/root-payoff/witness-gate/manifestWGC.json
--- arm S (26 fact lines added): v2_analyze.py --all-cfg-roots
analysis: 7095 roots -> 9861 exact variants, 24580 edges
analysis: 8469 AOT-eligible, 1392 LLE-only
analysis: wrote <tmp>/snesrecomp-native-analysis-9w_4srvh.json in 15.152s
analysis: 7095 roots -> 9861 exact variants, 24580 edges
analysis: 8469 AOT-eligible, 1392 LLE-only; discovered 1 dispatch helpers and 0 inline-argument routines
analysis: wrote <tree>/romhack-exp/root-payoff/witness-gate/manifestWGS.json
--- arm S2 (32 fact lines added): v2_analyze.py --all-cfg-roots
analysis: 7095 roots -> 9883 exact variants, 24872 edges
analysis: 8701 AOT-eligible, 1182 LLE-only
analysis: wrote <tmp>/snesrecomp-native-analysis-e9p9qmfe.json in 12.587s
analysis: 7095 roots -> 9883 exact variants, 24872 edges
analysis: 8701 AOT-eligible, 1182 LLE-only; discovered 1 dispatch helpers and 0 inline-argument routines
analysis: wrote <tree>/romhack-exp/root-payoff/witness-gate/manifestWGS2.json
--- arm X (571 (20 widths inverted) fact lines added): v2_analyze.py --all-cfg-roots
analysis: 7095 roots -> 10136 exact variants, 26668 edges
analysis: 9144 AOT-eligible, 992 LLE-only
analysis: wrote <tmp>/snesrecomp-native-analysis-vbgngm2j.json in 14.664s
analysis: 7095 roots -> 10136 exact variants, 26668 edges
analysis: 9144 AOT-eligible, 992 LLE-only; discovered 1 dispatch helpers and 0 inline-argument routines
analysis: wrote <tree>/romhack-exp/root-payoff/witness-gate/manifestWNGX.json
```

The baseline arm **is** the committed rung: `manifestWGF.json` has the same 9847 keys and the same disposition for every one of them as `analysis1-t11/manifests/t11.json`. Arm C reproduces run C — 10174 keys, 9342 `aot_eligible`, **832 `lle_only`** — with its key set and disposition map equal to `root-payoff/manifestC.json` element-by-element.

Reason census per arm (the sibling published F and C; the S/S2/X columns are this run):

| arm | nodes | structural_poison nodes | truncated_call_continuation | unproven_callee_exit | unproven_call edges |
|---|---:|---:|---:|---:|---:|
| F | 9847 | 107 | 1387 | 1137 | 1412 |
| C | 10174 | 119 | 720 | 405 | 417 |
| S | 9861 | 107 | 1293 | 1029 | 1248 |
| S2 | 9883 | 107 | 1083 | 829 | 970 |

What the lever actually does, by key-set arithmetic — the net `1486 → 832` hides all of it:

| arm | fact lines | nodes | aot_eligible | lle_only | cleared lle→aot | regressed aot→lle | new nodes (aot) | node keys deleted |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| F baseline | 0 | 9847 | 8361 | 1486 | – | – | – | – |
| C | 571 | 10174 | 9342 | 832 | 742 | 6 | 336 (253) | 9 |
| S | 26 | 9861 | 8469 | 1392 | 106 | 6 | 20 (14) | 6 |
| S2 | 32 | 9883 | 8701 | 1182 | 308 | 0 | 36 (32) | 0 |
| X | 571 (20 widths inverted) | 10136 | 9144 | 992 | 605 | 32 | 332 (250) | 43 |

docs/75 published the net only. Run C also **regresses 6 nodes from `aot_eligible` to `lle_only`** (the `$43/$C3` `C967`, `CA63`, `CDAD` trio and their mirrors, each left with `truncated_call_continuation`) and **deletes 9 node keys the baseline had** — `$43/$C3` `DA2F/DA45/DA5B` (all `aot_eligible`, empty reason set), `$EE1998:M0X0`, `$EE412F:M1X0`, `$EE9431:M1X0`. A fact that makes a previously-clean caller disappear is not a coverage result. Per-node reasons: `inventory-tables.md`.

## 2. The high-confidence subset (brief step 2)

docs/75: 56 edges whose continuation reveals *both* widths — "**the fact is the walk's output — correct by construction**", worth ~45 nodes. Folding those edges onto the key a fact actually uses, `(pc24, entry_m, entry_x) → (exit_m, exit_x)`:

```
both-status edges            56
distinct callee variants     28
refused (sites disagree)     2
     031174:M1X0: sites ['03C29D', '03C6DA', '03E4DE'] reveal [[0, 0], [1, 0]]
     831174:M1X0: sites ['83C29D', '83C6DA', '83E4DE'] reveal [[0, 0], [1, 0]]
asserted lines (arm S)       26   sha256 1d11007b724f4be48b5397862c1d87587dbaa1d46488b697dea9c888e5c8769a
   also in the 571 set       22 (agree 20, contradict 2)
   width-changing vs entry  4
```

Arm S alone (those 26 lines on the baseline cfg) gives **`lle_only 1392`** (baseline 1486, −94) clearing 106 callers — so the "4 %" subset carries 106 of the 667 clearings, not ~45 — and it still regresses 6 nodes and deletes 6 keys.

### 2a. That subset is not an observation (measured here, no build needed)

The walk (`romhack-exp/cont/contmeasure.py`) starts the continuation at the callee's **entry** widths — taken from the caller's own `unproven_call_at_…_m<m>x<x` reason — and then "reveals" a width from the **length** of the first width-dependent immediate (`if op in X_IMM: xx = 0 if d["len"] == 3 else 1`). That length was produced by decoding the immediate under the very width being tested. Two defects follow, both measured:

```
defect 1  the walk treats opcode 0xF3 as `SEP #imm8`. 0xF3 is SBC #imm; SEP is 0xE2.
          sibling walk status counts:   {"stop:RTS": 340, "stop:JSR": 687, "stop:JMP": 103, "stop:BRA": 28, "both": 56, "stop:JSL": 24, "left_rom_window": 174}
          corrected walk status counts: {"stop:RTS": 340, "stop:JSR": 681, "stop:JMP": 107, "stop:BRA": 26, "both": 60, "stop:JSL": 24, "left_rom_window": 174}
          "both" edges after the fix:   60 (the sibling reported 56)
defect 2  circularity. Re-running every "both" walk from EACH of the four width states at
          the return point (echo-test.json): for all 60 edges the revealed pair depends on the
          state fed in — 26 of 60 are the pure echo (the reveal equals whichever state was
          assumed) and the other 34 vary with the assumption in a way that reads like evidence.
          Per width: M pinned by a REP/SEP in 8 of 60 and echoed in 52; X pinned in 2 and echoed in 58.
          0 of 60 have BOTH widths pinned by a REP/SEP — and a
          REP/SEP in the caller's continuation is the caller setting the width itself, which
          says nothing about what the callee returned.
```

So the "both widths from the caller continuation" class does not observe the callee: it re-states the assumption it was handed. Under the corrected decoder the subset is 32 lines (arm **S2**), and 4 of those contradict the 571 population witness on the same key (`0134A2:M1X0` strong M1X1 vs population M1X0; `03CBF5:M1X0` strong M1X0 vs population M0X0; `8134A2:M1X0` strong M1X1 vs population M1X0; `83CBF5:M1X0` strong M1X0 vs population M0X0). The two caller-side witness families disagree with each other and neither is independent of its own starting assumption — which is why only behaviour can arbitrate.

### 2b. The one independent analysis-side holdout that exists

Every asserted line was compared with the **committed vanilla directive set** (`port/recomp/bank*.cfg`: 5,892 `exit_mx_variant`, 39 `exit_mx_set`, 8 `exit_mx_at` — docs/66 §1.1), a source that did not produce these witnesses (`holdout-committed.json`, `holdout-committed.md`):

| arm | lines | same (pc,entry) key agrees | same key CONFLICTS | same pc, other entry, agrees | same pc, other entry, CONFLICTS | no committed fact |
|---|---:|---:|---:|---:|---:|---:|
| arm C (the 571) | 571 | 14 | **1** | 3 | 10 | 543 |
| arm S (sibling both-subset) | 26 | 0 | **0** | 0 | 0 | 26 |
| arm S2 (corrected both-subset) | 32 | 0 | **0** | 0 | 0 | 32 |
| arm X (power control) | 571 | 13 | **2** | 3 | 10 | 543 |

The single exact-key conflict in run C: **`EE1998:M0X0`** — the witness asserts the callee returns **M1X0** (preservation); the committed fact for that same key says **M0X1**. It is also one of the nine node keys run C deletes. Of the eleven flagged lines, **13 clear at least one caller** in run C, so they are the lines the behavioural gate is actually testing; the rest are inert on this rung. Caveat stated plainly: the committed facts describe the **vanilla** image, so a conflict is a flag on the direction of the assumption, not proof that the line is wrong for the hack.

### 2c. The callee side cannot check them either

The obvious independent test is to derive the width from the callee's own bytes — walk from its entry to its first architectural return tracking REP/SEP (docs/66 M1, the body-anchored method, applied to exactly the keys run C asserts; `wg-callee.py`, `callee-check.json`):

| arm | lines | corroborated by the body | REFUTED by the body | not provable (nested JSR/JMP/cap within the body) |
|---|---:|---:|---:|---:|
| arm C (the 571) | 571 | 4 | 0 | 567 |
| arm S (sibling both-subset) | 26 | 0 | 0 | 26 |
| arm S2 (corrected both-subset) | 32 | 0 | 0 | 32 |
| arm X (power control) | 571 | 4 | 0 | 567 |

567 of the 571 cannot be checked this way at all — the callee's first instruction is usually another call, so the straight-line walk stops before any return. Of the four it can prove, all four agree with the asserted width and none is refuted. So the analysis side has **no** independent evidence for the 571 in either direction: the behavioural gate is not one check among several, it is the only one.

## 3. Runnable builds (brief step 3)

```
--- emit F
v2_emit: 7095 roots, 8361 exact AOT variants, 1486 LLE variants
v2_emit: 41 bank(s) emitted, 0 reused in 62.46s
v2_emit: atomically published <tree>/romhack-exp/root-payoff/witness-gate/gen-F
closure: <tree>/romhack-exp/root-payoff/witness-gate/gen-F: 259 TU(s), 8361 variant definition(s), 8361 called, 0 dangling
--- emit C
v2_emit: 7095 roots, 9342 exact AOT variants, 832 LLE variants
v2_emit: 41 bank(s) emitted, 0 reused in 72.09s
v2_emit: atomically published <tree>/romhack-exp/root-payoff/witness-gate/gen-C
closure: <tree>/romhack-exp/root-payoff/witness-gate/gen-C: 259 TU(s), 9342 variant definition(s), 9342 called, 0 dangling
--- emit S
v2_emit: 7095 roots, 8469 exact AOT variants, 1392 LLE variants
v2_emit: 41 bank(s) emitted, 0 reused in 65.72s
v2_emit: atomically published <tree>/romhack-exp/root-payoff/witness-gate/gen-S
closure: <tree>/romhack-exp/root-payoff/witness-gate/gen-S: 259 TU(s), 8469 variant definition(s), 8469 called, 0 dangling
--- emit S2
v2_emit: 7095 roots, 8701 exact AOT variants, 1182 LLE variants
v2_emit: 0 bank(s) emitted, 41 reused in 1.10s
v2_emit: reused verified published output <tree>/romhack-exp/root-payoff/witness-gate/gen-S2
closure: <tree>/romhack-exp/root-payoff/witness-gate/gen-S2: 259 TU(s), 8701 variant definition(s), 8701 called, 0 dangling
--- emit X
v2_emit: 7095 roots, 9144 exact AOT variants, 992 LLE variants
v2_emit: 41 bank(s) emitted, 0 reused in 69.16s
v2_emit: atomically published <tree>/romhack-exp/root-payoff/witness-gate/gen-X
closure: <tree>/romhack-exp/root-payoff/witness-gate/gen-X: 258 TU(s), 9144 variant definition(s), 9144 called, 0 dangling
```

Staging follows `tools/enhanced-verify.sh` §3 (scratch port, `src/gen` symlinked to the emitted tree) with `port/rom_identity.txt` rewritten to the hack image, but builds the **desktop** host rather than `ff3_headless`: the headless driver starts SRAM zeroed (`port/headless/ff3_headless.c:14`) and the story corpus needs `saves/save.srm`. One CMake build dir per arm — with a shared dir arms 2 and 3 "build" in 3 s and republish arm 1's bytes, because the emitted trees carry older mtimes than the objects. That happened here and was caught only by hashing (`exe-C`/`exe-S` were byte-identical to `exe-F`, `5424d0e3…`, and the F-vs-C behaviour probe printed identical numbers to the cycle). Rebuilt with separate dirs:

```
5424d0e30a1ef8c875886dc49899efb2eb1f987dca46a749fd6113d6c0c87145  <tree>/romhack-exp/root-payoff/witness-gate/exe-F/FinalFantasyIiiSNESRecomp
52dc0d46d208b60436cf969f35bff57544e76040568a538cd788065089e64fc3  <tree>/romhack-exp/root-payoff/witness-gate/exe-C/FinalFantasyIiiSNESRecomp
a10b69f135f37e8d15da7c15fd451af47aa63b0d79876b21210f5737f501a1f3  <tree>/romhack-exp/root-payoff/witness-gate/exe-S/FinalFantasyIiiSNESRecomp
541c0bdfe64a8ad167f6f9921c0900aa8846c286f2b76b351835872a811aae7e  <tree>/romhack-exp/root-payoff/witness-gate/exe-S2/FinalFantasyIiiSNESRecomp
00a0d19b1a5e5ce7bc9190435f9878ba130295494cdb0447a843338a620ec275  <tree>/romhack-exp/root-payoff/witness-gate/exe-X/FinalFantasyIiiSNESRecomp
```

### 3a. The control build crashes on the hack at frame 48 without a runtime lever

```
[unresolved-abandon] first hit site=$00FF10 frame=48 entry_s=$15F9 hrv=0 (handler side effects SKIPPED — authorize this dispatch)
[nmi_landing] $00FF10 returned normally without its RTI (S=$15F9 entry S=$15F9); set SNESRECOMP_NMI_LANDING=0
*** CRASH (signal 6) in recomp func: interp@$00FF10 ***
```

The hack reaches its NMI handler through the `$00FF10` trampoline by `JML` — exactly the shape `nmi_landing` exists for (`interp_bridge.c:1478-1495`, which names FF III's `$00:FF10 -> JML $001500 -> JML $C1:0BA7`) — but on the hack the landed body returns without the RTI the check demands and the host aborts (SIGABRT, rc 134). `SNESRECOMP_NMI_LANDING=0`, the lever documented on that line, is set for **every** arm, so the comparison stays controlled; what it also says is that this rung's vector/NMI coverage of the hack is unverified and the run reports an unresolved dispatch abandon at `$00FF10` on every arm.

With the lever set, the control build loads the corpus save and plays (`smoke-F/nmi0`, `ff3_save01-s1`, 3000 frames):

```
interp-stats exit f=3000 insns=5609982 cycles=20945203 of 143671934 (14.5785% interpreted)
input .srm sha256 d7942b6285e509e0   SRAM dump at f3000 204528892a8fb155   bytes differing 25
diff offsets: 0x1ec0, 0x1ec1, 0x1ec2, 0x1ec3, 0x1ec4, 0x1ec5, 0x1ec6, 0x1ec7, 0x1ec8, 0x1eca, 0x1ecb, 0x1ecc, 0x1ece, 0x1ecf, 0x1ed0, 0x1ed2, 0x1ed4, 0x1ed5, 0x1ed6, 0x1ed8, 0x1ed9, 0x1eda, 0x1edc, 0x1edd, 0x1ff1
the differing bytes sit at $1EC0-$1EDD plus $1FF1 — the slot-3 signature area E1 measured on the
emulator side (docs/research/68: "30 bytes of $FF -> $00 in the last 128-byte block"). WRAM at
f3000 holds 59,408 non-zero bytes and consecutive framebuffers differ by 145,026 bytes, so the
run is gameplay, not a frozen reset screen.
```

# Emitter version on <build-host> vs the repo (changes how `of` must be read here)

    sha256sum <tree>/external/snesrecomp/recompiler/v2/codegen.py
    ffeb65f112593e602f7d61994e5a969eda46bc617ec21983b99c54cb2f6b271f   (mtime 2026-12-03 09:36:06, identical in every ffvi-* tree on this host)
    grep -c "_live_ptr" that file  ->  0

The repo copy on the workstation is `f5bd9c2c370c42b88aa6172f02508313f462987a260c9c00970e14719469b1eb`
with `_live_ptr` at lines 1912/1920/1930 — i.e. <build-host>'s framework predates commit `97601865`
"Charge the table-entry read on every indexed indirect dispatch." (2026-12-09), the fix for the
documented `of` drift (docs/status/2026-12-09-the-of-drift-is-an-emitter-undercharge.md: a compiled
`JSR (abs,X)` site was 12 master clocks cheap per visit because the table-pointer read was emitted
only on the cold arm).

Index-switch dispatch sites per emitted tree (`grep -h -c 'switch (_idx)' gen-<arm>/*.c`):

    gen-F 21 sites in 9 TUs     gen-C 23 sites in 11 TUs
    gen-S 21 in 9               gen-S2 21 in 9              gen-X 23 in 11

So run C newly compiles **2** indexed-dispatch sites that this pre-fix emitter undercharges: a
ppm-level `of` difference between arms on this host can be that accounting defect rather than a
wrong witness. `tools/corpus-compare.py:17-23` already refuses to treat per-entry `of` equality as a
pass criterion for exactly this reason ("the APU handshake poll at C5:01B5 spins a different number
of laps when the compiled/interpreted split moves").

Consequence for this gate: `of` is the headline the brief asks for, and it is reported per id; the
decision is taken together with the guest-state dumps (WRAM / framebuffer / SRAM / OAM / CGRAM at the
middle and last frame, `wg-state.py`). Identical state with a shifted `of` = accounting. Different
state = a witness falsified on that save.


Arm X inverts the widths of the 20 most-called targets in the 571 set; those 20 targets are the reason **292 of the 742 callers run C newly compiles** get a body at all, so the power control is not a token change — it re-decodes a fifth of the new code under a width the witness says is wrong. Attribution of the clearings (`attribution.json`, `power-reach.json`):

```
cleared callers in run C: 742; fully attributable to the 571 fact set: 674
cleared callers naming one of the 20 inverted targets (arm X): 292
cleared callers attributable to a line that conflicts with a committed vanilla fact: 13
```
## 4. THE GATE: per-save `of` against the baseline (brief step 4)

Harness: the repo's `tools/save-corpus-run.sh` and `tools/tas-run.sh`, copied into this directory as `hack-corpus-run.sh` / `hack-tas-run.sh`. Each copy has **one** substantive change — the ROM is `romhack-1.7.sfc` instead of `vanilla/ff3_us_v1.1.sfc` — and keeps the shipped input gate, absolute-path normalisation, the `ff3-input: cannot open` assertion, flocked worker dirs, the single serial retry, `build-identity.txt` and `summary.tsv`. Launched through `<build-host-tree>/run-guard/guarded-run.sh` (`SAVE_RUN_TIMEOUT=1500`).

`of` is the host's own all-guest-cycles figure (`interp-stats exit f=… insns=… cycles=<interpreted> of <ALL> (<P>% interpreted)`, `port/src/game_rtl.c:64`) — the project's ruler: one program reproduces it exactly, a behaviour change moves it. Pass condition: `of` identical to baseline for every id. Δinterp is printed beside it because it is the **power** measurement — arm C compiles 981 bodies the baseline does not, so if none of them executed, interpreted work could not move and a PASS would prove nothing.

The corpus on this host is the 55-entry story corpus (`build/saves/corpus`, 20000 frames per entry, its own `.srm` and movie, `FF3_INPUT_OFFSET=0`); the briefed 15 are a manifest of 5 `ff3_saveNN-s1` + 10 `ff6saveNNPerfect_*-s1` entries symlinked into `corpus15`.

**Scope cut, stated rather than hidden.** Measured here (the guard pins a job to a subset of cores), one 15-entry leg costs ~27 min and a 40-entry leg ~3.5 h, so the full plan — 5 arms over 15 entries, then 3 arms over the other 40 — could not finish inside the window. Two things were dropped, in this order of decreasing loss: the 40-entry extension (§4.2 stays empty and is reported as not run), and the runtime legs for arms **S** and **S2**. The second cut is the cheap one: §2a shows the walk that produced those subsets re-states its own starting assumption, so neither a pass nor a fail on them could arbitrate a width claim; their analysis-level effect (lle_only 1392 / 1182) is in §2. What is kept is the decisive pair — the candidate C against the deliberately-wrong control X, both over the briefed 15 — plus the state comparison in §4.3.

The baseline leg lost 4 of its 15 saves to the 1 500 s per-save timeout (`rc=124`) or never finished a worker (`rc=-1`): `ff6save11Perfect_Vector-s1`, `ff6save20Perfect_PheonixCave-s1`, `ff6save24Perfect_DomaCastle-s1`, `ff6save03Perfect_SouthFigaro-s1`. They are re-run on the baseline binary with a 3 600 s budget (`arm-F2`) and merged into `out/arm-F/summary.tsv`, whose pre-merge content is kept as `summary.tsv.pre-fixup`. C and X run with the same 3 600 s budget, so their row sets should match; any id present on one side only is reported as an asymmetry.

```
Power probe (3000 frames, ff3_save01-s1, SNESRECOMP_NMI_LANDING=0, turbo, exe-F vs fresh exe-C):
F rc=0 interp-stats exit f=3000 insns=5609982 cycles=20945203 of 143671934 (14.5785% interpreted)
C rc=0 interp-stats exit f=3000 insns=5426842 cycles=20347982 of 143671934 (14.1628% interpreted)
same exe hashes before the per-arm rebuild: exe-C == exe-F == exe-S (5424d0e3...), see wg-all.log
after the rebuild: exe-F 5424d0e3..., exe-C 52dc0d46...
```

**Three things established on the baseline leg, before any candidate is read.**

1. `of` is **not a frame constant**, so per-id equality is a real trajectory test. At the same 20 000-frame length the baseline ranges from `788,418,719` (`ff6save29Perfect_FinalBattle-s1`) to `27,983,635,502` (`ff6save09Perfect_Zozo-s1`, which executes 4.0 G instructions, 99.58 % of them interpreted).
2. `of` is charged per **executed instruction**, not per tier, so moving work between native and interpreted code leaves it unchanged when the stream is unchanged — that is what the 3 000-frame probe shows (`of 143,671,934` in both arms while interpreted cycles moved 20,945,203 → 20,347,982). So a row with `of` equal **and** the interpreted count moved is a tested row; a row with `of` equal and nothing moved is a row that never reached the new code.
3. A hazard, recorded because it nearly produced a wrong finding here: the harness writes `summary.tsv` **twice** (once after the parallel pass, once after its serial retry). A read taken mid-leg showed every save at the identical `of 788,418,719` — a file inconsistent with the same leg's own final summary. Only the file that exists after a leg's end marker is a result; every number in this section is read post-end, from the paths in the appendix.

### 4.1 The briefed 15-save gate

| id | frames | base `of` | base interp cyc | base % |  | rc base/ |
|---|---:|---:|---:|---:|---|
| `ff3_save01-s1` | 20000 | 847,981,368 | 692,333,584 | 81.6449 | 0 |
| `ff3_save02-s1` | 20000 | 835,003,580 | 715,184,498 | 85.6505 | 0 |
| `ff3_save03-s1` | 20000 | 833,346,624 | 737,074,922 | 88.4476 | 0 |
| `ff3_save04-s1` | 20000 | 892,885,979 | 702,619,808 | 78.6909 | 0 |
| `ff3_save05-s1` | 20000 | 940,744,819 | 713,380,868 | 75.8315 | 0 |
| `ff6save01Perfect_NarsheMines-GodMode-s1` | 20000 | 899,040,832 | 99,057,047 | 11.0181 | 0 |
| `ff6save09Perfect_Zozo-s1` | 20000 | 27,983,635,502 | 27,865,152,111 | 99.5766 | 0 |
| `ff6save11Perfect_Vector-s1` | - | MISSING | - | - | – |
| `ff6save14Perfect_Blackjack-s1` | 20000 | 908,083,852 | 112,531,912 | 12.3922 | 0 |
| `ff6save17Perfect_DarillsTomb-s1` | 20000 | 990,469,972 | 718,397,022 | 72.5309 | 0 |
| `ff6save20Perfect_PheonixCave-s1` | - | MISSING | - | - | – |
| `ff6save24Perfect_DomaCastle-s1` | - | MISSING | - | - | – |
| `ff6save28Perfect_KefkasTower-s1` | 20000 | 1,074,237,248 | 961,978,850 | 89.5499 | 0 |
| `ff6save29Perfect_FinalBattle-s1` | 20000 | 788,418,719 | 644,798,251 | 81.7837 | 0 |
| `ff6save03Perfect_SouthFigaro-s1` | - | MISSING | - | - | – |

```
F (baseline): runs=11 Σof=36,993,848,495 Σinterp=33,962,508,873 (91.8058% interpreted)
```

### 4.2 Extension — the other 40 story entries

_No rows for this leg yet._

### 4.3 Guest-state comparison (the criterion that can actually decide this on this host)

`of` equality is the project's ruler, but on **this** host it is not a clean signal by itself: <build-host>'s vendored emitter (`<tree>/external/snesrecomp`, `recompiler/v2/codegen.py` sha256 `ffeb65f1…`, dated 2026-12-03) predates the `JSR/JMP (abs,X)` pointer-read charge that the repo copy carries (`_live_ptr`, `codegen.py` sha256 `f5bd9c2c…`), and that undercharge is the documented reason a per-save `of` moves when the compiled/interpreted split moves even when nothing semantic changed (docs/status/2026-12-09-the-of-drift-is-an-emitter-undercharge.md; `tools/corpus-compare.py:17-23` says the same thing about the corpus: per-entry `of` equality is reported, never a pass criterion, and the `of` gate of record is the 885 k playthrough). So every leg also dumps WRAM, framebuffer, SRAM, OAM and CGRAM at the middle and last frame, and those are compared byte for byte against the baseline arm (`wg-state.py`):

* **identical state + different `of`** → accounting drift from the undercharge, not a witness bug;
* **different state** → behaviour diverged: the asserted widths are falsified on that save.

4.3.1 The 15-save gate

| arm | dump points compared | fully identical | DIVERGING | first diverging |
|---|---:|---:|---:|---|
| C | 22 | 11 | **4** | ff3_save04-s1/f10000, ff3_save04-s1/f20000, ff3_save05-s1/f10000, ff3_save05-s1/f20000 |

Per dump point, bytes differing from the baseline (identical = the whole file matches byte for byte):

```
--- C
  ff3_save01-s1/f10000: identical
  ff3_save01-s1/f20000: identical
  ff3_save02-s1/f10000: identical
  ff3_save02-s1/f20000: identical
  ff3_save03-s1/f10000: identical
  ff3_save03-s1/f20000: identical
  ff3_save04-s1/f10000: {"wram.bin": "46349 bytes differ", "fb.bgrx": "126546 bytes differ", "sram.bin": "2048 bytes differ", "oam.bin": "82 bytes differ", "cgram.bin": "504 bytes differ"}
  ff3_save04-s1/f20000: {"wram.bin": "46349 bytes differ", "fb.bgrx": "59995 bytes differ", "sram.bin": "2048 bytes differ", "oam.bin": "82 bytes differ", "cgram.bin": "504 bytes differ"}
  ff3_save05-s1/f10000: {"wram.bin": "1 bytes differ", "fb.bgrx": "18900 bytes differ"}
  ff3_save05-s1/f20000: {"wram.bin": "1 bytes differ"}
  ff6save01Perfect_NarsheMines-GodMode-s1/f10000: identical
  ff6save01Perfect_NarsheMines-GodMode-s1/f20000: identical
  ff6save09Perfect_Zozo-s1/f10000: no dump in candidate arm
  ff6save09Perfect_Zozo-s1/f20000: no dump in candidate arm
  ff6save14Perfect_Blackjack-s1/f10000: no dump in candidate arm
  ff6save14Perfect_Blackjack-s1/f20000: no dump in candidate arm
  ff6save17Perfect_DarillsTomb-s1/f10000: no dump in candidate arm
  ff6save17Perfect_DarillsTomb-s1/f20000: no dump in candidate arm
  ff6save28Perfect_KefkasTower-s1/f10000: identical
  ff6save28Perfect_KefkasTower-s1/f20000: no dump in candidate arm
  ff6save29Perfect_FinalBattle-s1/f10000: identical
  ff6save29Perfect_FinalBattle-s1/f20000: identical
```

#### Early signal, preserved before the clean re-run: arm C already changed guest behaviour

Captured 2026-12-12 23:47-23:50Z from the `out/arm-C` tree written by the **first** arm-C leg
(`wg-gate2`'s, which I stopped at 23:41 to re-plan the legs). The three saves examined here all
**ran to completion** before the stop: `rc=0` and `interp-stats exit f=20000` in each
`stderr.log`, and the leg's own `build-identity.txt` records the arm-C binary
`52dc0d46d208b60436cf969f35bff57544e76040568a538cd788065089e64fc3`. So these are not truncated
dumps; the `wg-gate4` re-run overwrites `out/arm-C`, which is why this directory exists:
`divergence-evidence-killedleg/` (`byte-diff.txt`, the three `stderr.log`s, and the first
`state-compare-arm.json`).

| id | base `of` | arm C `of` | Δ`of` | interpreted cycles F → C | state |
|---|---:|---:|---:|---|---|
| `ff3_save01-s1` | 847,981,368 | 847,981,368 | **0** | 692,333,584 → 691,715,299 (−618,285) | all dumps byte-identical |
| `ff3_save04-s1` | 892,885,979 | 860,808,216 | **−32,077,763** (−3.6 %) | 702,619,808 → 701,010,176 | **diverges at both dump points** |
| `ff3_save05-s1` | 940,744,819 | 940,692,335 | **−52,484** | 713,380,868 → 712,842,185 | **diverges** |

`ff3_save04-s1`, byte counts of differing bytes (`cmp -l`, same file sizes on both sides):

    f10000/f20000  wram.bin 46,349 of 131,072   fb.bgrx 126,546 (f10000) / 59,995 (f20000) of 229,376
                   sram.bin 2,048 of 8,192 (the whole save file)   oam.bin 82 of 544   cgram.bin 504 of 512
    regs.json, both dump points:  windowsel 1831 → 1813,  setini 39 → 21,
                                  window [0,39,7,0] → [0,21,7,0],  vscroll [[39,768],[21,768]] → …,
                                  DMA table differs from channel 0 on

so by frame 10 000 the two builds have the game on **a different screen with a different scroll and
window configuration**, and the save file itself has diverged. `ff3_save05-s1` is the subtler case:
one WRAM byte differs (`$7E0000 + 35 089` = `$7E88D1`), the framebuffer differs at frame 10 000
(18,900 bytes) and matches again at frame 20 000, and the registers are identical — the signature of
a wrong value that is later re-derived.

Why this is the whole answer in one place, before any statistics: with the same input movie and the
same save, a different trajectory is only possible if some code that runs changed what it computes —
which is exactly what an asserted exit width does. And `ff3_save01-s1` shows the gate is not blind:
there the trajectory is bit-exact while 618,285 cycles of work moved out of the interpreter, so
"identical" is a real result and not an artefact of the new code never running.

Per-leg fingerprint of every dumped byte of every save (`sha256sum` over the leg's whole state
tree, produced by the leg itself and recorded in `wg-gate.log`):

```

```

### 4.4 Determinism control

The same baseline binary, the same save, run twice (`det-1`, `det-2`, `ff6save29Perfect_FinalBattle-s1`, 20000 frames):

```
det run 1: interp-stats exit f=20000 insns=105870014 cycles=644798251 of 788418719 (81.7837% interpreted)
det run 2: interp-stats exit f=20000 insns=105870014 cycles=644798251 of 788418719 (81.7837% interpreted)
```

### 4.5 Why arm X is a legitimate control, stated from the same holdout

Arm X is not merely "different": on these keys the inversion contradicts a committed vanilla exit fact that run C itself **agrees** with, so X is provably wrong there (again subject to the vanilla-vs-hack caveat, but it is the same caveat the population witness relies on):

* `C15521:M1X0` — run C asserts the committed width, arm X asserts **M0X0** while the committed set says ['M1X0'].

#### Arm X validated against the committed vanilla directive set

Of the 20 most-called targets whose exit M width arm X inverts, one carries a committed vanilla
`exit_mx_variant` on the **same (pc, entry)** key:

    C15521:M1X0   callers 50   committed exit M1X0
      run C asserts M1X0  -> agrees with the committed fact
      arm X asserts M0X0  -> contradicts it

So arm X is not a hypothetical error: on the single largest lever in the population (50 blocked
callers) it asserts the opposite of both the caller-side witness and the committed vanilla
convention. The other 19 inverted targets have no committed fact on their exact key (the vanilla
routine's convention there is simply not declared in `port/recomp/`), which is the same absence of
evidence that made this rung unverifiable in the first place.

Checked with the same script as `holdout-committed.md`, comparing
`witness-gate/facts/X-info.json` against
`<local-repo>/port/recomp/bank*.cfg`.


Those inversions sit on the 20 most-called targets, which between them are the reason **? of the 742 callers run C newly compiles** exist as bodies. If the corpus cannot see a width inverted on that population, it cannot see a width inverted in run C either, and a PASS on C/S/S2 must be reported as uninformative rather than as confirmation.

## 5. Verdict, residual risk, next step (brief step 5)

_The gate legs had not produced rows when this file was last generated._

### 5.1 Residual risk if an arm passes

1. **The corpus is 15 × 20 000-frame replays, not the 885 173-frame playthrough.** It samples the story beats the corpus author chose; a witness that is wrong only on a path none of these saves takes stays invisible. The next step after a pass is the full playthrough leg (`tools/playthrough-corpus-run.sh` / the `tas-run.sh` timeline), which is hours on this box.
2. **A pass does not rehabilitate the method.** §2a shows the caller-side walk re-states the width it was handed: 26 of 60 edges are the pure echo and no edge has its width set by a `REP`/`SEP`. Even a clean gate means "these 571 assertions are consistent with observed behaviour on this corpus", not "these widths were derived". The emitter should keep taking them as *directives*, annotated as unproven, exactly as `docs/research/75` warns.
3. **`SNESRECOMP_NMI_LANDING=0` is set for every arm.** The control build otherwise aborts at frame 48 on this ROM (`[nmi_landing] $00FF10 returned normally without its RTI`, `interp_bridge.c:1478-1495`). Every arm runs the same way, so the comparison is fair, but it also means the NMI/vector coverage of the hack on this rung is unverified — the gate cannot see anything that only a correctly-landed NMI would expose.
4. **The emitter on this host predates the pointer-read charge.** `codegen.py` here is `ffeb65f1…` (2026-12-03) and contains no `_live_ptr` charge; the repository copy is `f5bd9c2c…`, which carries commit `97601865` "Charge the table-entry read on every indexed indirect dispatch" — the fix for the documented `of` undercharge. Run C adds 2 indexed-dispatch sites that this host undercharges (§4 preamble and `emitter-version-note.md`). The same emitter produced every arm, so the cross-arm `of` comparison stands; an absolute `of` measured here is not comparable with the published numbers.
5. **Run C is not purely additive.** At analysis level it clears 742 `lle_only` nodes but regresses 6 (`$43/$C3` `C967`, `CA63`, `CDAD`) and deletes 9 previously-compiled keys (`DA2F`, `DA45`, `DA5B`, `EE1998:M0X0`, `EE412F:M1X0`, `EE9431:M1X0`). A save that exercises one of those will show it as a divergence or as a slower row, not as a wrong answer.
6. **The analysis-side holdout is suggestive, not proof** — it compares against *vanilla* committed facts while these witnesses are about hack code (bank `$C3` is not byte-identical between the two images). §2b states the counts it produced: 14 exact-key agreements, 1 exact-key conflict, 10 same-pc conflicts, 543 keys with no committed fact at all.
7. **Nothing in this rung is independently verifiable from the analysis side** — 0 of the 595 blocked callee-variants is a node, so no disposition, oracle or capture can confirm one width. Every width this rung asserts is an assumption until behaviour contradicts it.

**Next step.** If C passes and X diverges: promote the 571 to a *behaviourally corroborated* rung in `docs/research/75` and take the 885 173-frame playthrough co-sim as the confirmation leg before anything is committed; the 40-entry extension that was cut here runs in the same pass. If C passes and X passes too: the gate is blind on this corpus and the question stays open — say so, and do not promote the facts. If C diverges: the widths are wrong on the diverging saves, the divergence localises with `wg-bisect.sh`, and the caller-side lever dies here.

### 5.2 What the gate cannot see even in principle

A callee whose exit width is asserted wrong but whose return path the corpus never enters with that entry state; an exit state that occurs only after an NMI or a resumption the corpus does not reach; and the 343 width-preserving-but-*absent* case (`return with M flipped`) — the population witness asserts preservation, and only a save that observes the flip would falsify it.


## Appendix — artifacts, commands, deviations

```
total 63456
drwxr-xr-x 34 root root     4096 Dec 12 23:49 .
drwxr-xr-x 23 root root     4096 Dec 12 21:55 ..
-rw-r--r--  1 root root     4657 Dec 12 23:52 COMMANDS.txt
-rw-r--r--  1 root root     1555 Dec 12 22:00 analyzeWGC.log
-rw-r--r--  1 root root     1554 Dec 12 22:01 analyzeWGF.log
-rw-r--r--  1 root root     1554 Dec 12 22:01 analyzeWGS.log
-rw-r--r--  1 root root     1562 Dec 12 22:19 analyzeWGS2.log
-rw-r--r--  1 root root     1598 Dec 12 22:58 analyzeWGX.log
-rw-r--r--  1 root root     1598 Dec 12 22:58 analyzeWNGX.log
-rw-r--r--  1 root root     2045 Dec 12 22:46 attribution.json
drwxr-xr-x  7 root root     4096 Dec 12 22:35 build-C
drwxr-xr-x  7 root root     4096 Dec 12 22:19 build-F
drwxr-xr-x  7 root root     4096 Dec 12 22:46 build-S
drwxr-xr-x  7 root root     4096 Dec 12 22:58 build-S2
drwxr-xr-x  7 root root     4096 Dec 12 23:11 build-X
-rw-r--r--  1 root root     3860 Dec 12 23:27 callee-bytes-hack.json
-rw-r--r--  1 root root      659 Dec 12 22:49 callee-check.json
-rw-r--r--  1 root root      125 Dec 12 22:04 closure-C.log
-rw-r--r--  1 root root      125 Dec 12 22:03 closure-F.log
-rw-r--r--  1 root root      125 Dec 12 22:06 closure-S.log
-rw-r--r--  1 root root      126 Dec 12 22:23 closure-S2.log
-rw-r--r--  1 root root      125 Dec 12 22:59 closure-X.log
-rw-r--r--  1 root root    23600 Dec 12 22:23 cmake-C.log
-rw-r--r--  1 root root    22861 Dec 12 22:09 cmake-F.log
-rw-r--r--  1 root root    23600 Dec 12 22:36 cmake-S.log
-rw-r--r--  1 root root    23601 Dec 12 22:47 cmake-S2.log
-rw-r--r--  1 root root    23600 Dec 12 23:00 cmake-X.log
-rw-r--r--  1 root root     1478 Dec 12 23:42 corpus-arm-C.log
-rw-r--r--  1 root root     3103 Dec 12 23:38 corpus-arm-F.log
-rw-r--r--  1 root root      893 Dec 12 23:42 corpus-arm-F2.log
drwxr-xr-x  2 root root     4096 Dec 12 23:42 corpus-fix
-rw-r--r--  1 root root     1305 Dec 12 22:28 corpus-validate-F.log
drwxr-xr-x  2 root root     4096 Dec 12 22:26 corpus1
drwxr-xr-x  2 root root     4096 Dec 12 22:10 corpus15
drwxr-xr-x  5 root root     4096 Dec 12 22:53 det-1
drwxr-xr-x  5 root root     4096 Dec 12 22:55 det-2
drwxr-xr-x  3 root root     4096 Dec 12 22:51 det-x
-rw-r--r--  1 root root    11229 Dec 12 22:58 disposition-delta.json
drwxr-xr-x  5 root root     4096 Dec 12 23:48 divergence-evidence-killedleg
-rw-r--r--  1 root root     2709 Dec 12 23:49 early-divergence-note.md
-rw-r--r--  1 root root    18184 Dec 12 22:33 echo-test.json
-rw-r--r--  1 root root     1547 Dec 12 22:04 emit-C.log
-rw-r--r--  1 root root     1548 Dec 12 22:03 emit-F.log
-rw-r--r--  1 root root     1548 Dec 12 22:06 emit-S.log
-rw-r--r--  1 root root     1432 Dec 12 22:23 emit-S2.log
-rw-r--r--  1 root root     1588 Dec 12 22:59 emit-X.log
-rw-r--r--  1 root root     1866 Dec 12 23:05 emitter-version-note.md
drwxr-xr-x  3 root root     4096 Dec 12 22:35 exe-C
drwxr-xr-x  3 root root     4096 Dec 12 22:19 exe-F
drwxr-xr-x  3 root root     4096 Dec 12 22:46 exe-S
drwxr-xr-x  3 root root     4096 Dec 12 22:58 exe-S2
drwxr-xr-x  3 root root     4096 Dec 12 23:11 exe-X
drwxr-xr-x  7 root root     4096 Dec 12 23:09 facts
-rw-r--r--  1 root root    36592 Dec 12 23:22 gate-report-snapshot-pre-gate.md
-rw-r--r--  1 root root    52622 Dec 12 23:50 gate-report.md
drwx------  2 root root    12288 Dec 12 22:04 gen-C
drwx------  2 root root    12288 Dec 12 22:03 gen-F
drwx------  2 root root    12288 Dec 12 22:05 gen-S
drwx------  2 root root    12288 Dec 12 22:22 gen-S2
drwx------  2 root root    12288 Dec 12 22:59 gen-X
-rwxr-xr-x  1 root root    11045 Dec 12 22:10 hack-corpus-run.sh
-rwxr-xr-x  1 root root     2732 Dec 12 22:06 hack-tas-run.sh
-rw-r--r--  1 root root     4344 Dec 12 22:40 holdout-committed.json
-rw-r--r--  1 root root     1890 Dec 12 22:44 holdout-committed.md
-rw-r--r--  1 root root     3634 Dec 12 22:40 holdout-committed.txt
-rw-r--r--  1 root root     4641 Dec 12 22:58 inventory-tables.md
-rw-r--r--  1 root root    87927 Dec 12 22:35 make-C.log
-rw-r--r--  1 root root    87927 Dec 12 22:19 make-F.log
-rw-r--r--  1 root root    87927 Dec 12 22:46 make-S.log
-rw-r--r--  1 root root    87927 Dec 12 22:58 make-S2.log
-rw-r--r--  1 root root    87832 Dec 12 23:11 make-X.log
-rw-------  1 root root 11154760 Dec 12 22:00 manifestWGC.json
-rw-------  1 root root 10222722 Dec 12 22:01 manifestWGF.json
-rw-------  1 root root 10259313 Dec 12 22:01 manifestWGS.json
-rw-------  1 root root 10322902 Dec 12 22:19 manifestWGS2.json
-rw-------  1 root root 10857742 Dec 12 22:58 manifestWGX.json
-rw-------  1 root root 10857742 Dec 12 22:58 manifestWNGX.json
drwxr-xr-x  6 root root     4096 Dec 12 23:47 out
drwxr-xr-x  5 root root     4096 Dec 12 22:08 port-wg
-rw-r--r--  1 root root      447 Dec 12 22:44 power-probe.txt
-rw-r--r--  1 root root      492 Dec 12 22:50 power-reach.json
drwxr-xr-x  3 root root     4096 Dec 12 21:57 probe
drwxr-xr-x  4 root root     4096 Dec 12 22:28 probe-C
drwxr-xr-x  4 root root     4096 Dec 12 22:28 probe-F
drwxr-xr-x  4 root root     4096 Dec 12 22:28 probe2
drwxr-xr-x  4 root root     4096 Dec 12 22:43 probe3-C
drwxr-xr-x  4 root root     4096 Dec 12 22:43 probe3-F
-rw-r--r--  1 root root      787 Dec 12 22:45 reason-census.json
drwxr-xr-x  7 root root     4096 Dec 12 22:20 smoke-F
-rw-r--r--  1 root root     3268 Dec 12 23:47 state-compare-arm.json
-rw-r--r--  1 root root     1842 Dec 12 23:47 state-compare-arm.md
-rw-r--r--  1 root root      848 Dec 12 22:19 walk-check-subsets.json
-rw-r--r--  1 root root    16673 Dec 12 22:18 walk-check.json
-rw-r--r--  1 root root     5263 Dec 12 22:19 wg-all.log
-rwxr-xr-x  1 root root      822 Dec 12 22:07 wg-all.sh
-rw-r--r--  1 root root     4098 Dec 12 22:58 wg-all2.log
-rw-r--r--  1 root root     2202 Dec 12 22:44 wg-all2.log.bak
-rwxr-xr-x  1 root root     4217 Dec 12 23:08 wg-bisect.sh
-rwxr-xr-x  1 root root     3458 Dec 12 22:21 wg-build.sh
-rwxr-xr-x  1 root root      556 Dec 12 22:23 wg-build2.sh
-rw-r--r--  1 root root     4873 Dec 12 22:49 wg-callee.py
-rw-r--r--  1 root root     4309 Dec 12 22:12 wg-compare.py
-rwxr-xr-x  1 root root     3128 Dec 12 23:42 wg-corpus.sh
-rw-r--r--  1 root root     5139 Dec 12 22:33 wg-echo.py
-rw-r--r--  1 root root        0 Dec 12 23:22 wg-finish.log
-rwxr-xr-x  1 root root      609 Dec 12 23:22 wg-finish.sh
-rw-r--r--  1 root root     3074 Dec 12 23:38 wg-gate.log
-rwxr-xr-x  1 root root     2525 Dec 12 22:26 wg-gate.sh
-rwxr-xr-x  1 root root     4431 Dec 12 22:55 wg-gate2.sh
-rw-r--r--  1 root root     1059 Dec 12 23:42 wg-gate4.log
-rwxr-xr-x  1 root root     4175 Dec 12 23:42 wg-gate4.sh
-rw-r--r--  1 root root     4843 Dec 12 22:37 wg-holdout.py
-rw-r--r--  1 root root     5815 Dec 12 22:36 wg-inventory.py
-rw-r--r--  1 root root    40662 Dec 12 23:50 wg-report.py
-rw-r--r--  1 root root     6809 Dec 12 22:19 wg-s2.py
-rw-r--r--  1 root root     2034 Dec 12 22:21 wg-smoke.sh
-rw-r--r--  1 root root     4853 Dec 12 22:57 wg-state.py
-rw-r--r--  1 root root        0 Dec 12 23:24 wg-tail.log
-rwxr-xr-x  1 root root      919 Dec 12 23:24 wg-tail.sh
-rw-r--r--  1 root root     9193 Dec 12 22:18 wg-walkcheck.py
-rw-r--r--  1 root root     2613 Dec 12 23:09 wg-x.py
-rw-r--r--  1 root root     6249 Dec 12 22:00 wg_facts.py
-rw-r--r--  1 root root      997 Dec 12 23:19 x-vs-committed-note.md
```

```
495M	<tree>/romhack-exp/root-payoff/witness-gate/gen-C
431M	<tree>/romhack-exp/root-payoff/witness-gate/gen-F
433M	<tree>/romhack-exp/root-payoff/witness-gate/gen-S
440M	<tree>/romhack-exp/root-payoff/witness-gate/gen-S2
468M	<tree>/romhack-exp/root-payoff/witness-gate/gen-X
544M	<tree>/romhack-exp/root-payoff/witness-gate/build-C
502M	<tree>/romhack-exp/root-payoff/witness-gate/build-F
499M	<tree>/romhack-exp/root-payoff/witness-gate/build-S
505M	<tree>/romhack-exp/root-payoff/witness-gate/build-S2
526M	<tree>/romhack-exp/root-payoff/witness-gate/build-X
130M	<tree>/romhack-exp/root-payoff/witness-gate/exe-C
116M	<tree>/romhack-exp/root-payoff/witness-gate/exe-F
116M	<tree>/romhack-exp/root-payoff/witness-gate/exe-S
118M	<tree>/romhack-exp/root-payoff/witness-gate/exe-S2
124M	<tree>/romhack-exp/root-payoff/witness-gate/exe-X
2.<n>G	<tree>/romhack-exp/root-payoff/witness-gate/out
```

Guarded job record for this run (`<work>/guarded/index.tsv`):

```

```

Command shapes (also `COMMANDS.txt`):

```
facts	remote bash on the build host via 'bash -s' <<'-' | python3 witness-gate/wg_facts.py (uploaded via dd of=…/wg_facts.py)
analyze-F	cd <tree> && <build-host-tree>/run-guard/guarded-run.sh -n wg-analyze-F -- \\ python3 external/snesrecomp/tools/v2_analyze.py --rom romhack-1.7.sfc --cfg-dir $WG/facts/cfgWG-F --manifest $WG/manifestWGF.json --all-cfg-roots
analyze-C	same with --cfg-dir $WG/facts/cfgWG-C --manifest $WG/manifestWGC.json
analyze-S	same with --cfg-dir $WG/facts/cfgWG-S --manifest $WG/manifestWGS.json
emit-F	cd <tree> && <build-host-tree>/run-guard/guarded-run.sh -n wg-emit-F -- \\ python3 external/snesrecomp/tools/v2_emit.py --rom romhack-1.7.sfc --cfg-dir $WG/facts/cfgWG-F --out-dir $WG/gen-F --cfg-roots --instruction-blocks --region-paced --aot-resume --no-link-closure-check
emit-C	same with cfgWG-C / gen-C      ;  emit-S	same with cfgWG-S / gen-S
closure	python3 external/snesrecomp/tools/check_link_closure.py $WG/gen-{F,C,S}
stage	bash $WG/wg-build.sh stage        (scratch port, rom_identity -> hack image, src/gen -> arm tree)
build	bash $WG/wg-all.sh                (guarded -n wg-make-{F,C,S} --timeout 3h, cmake -S $WG/port-wg -B $WG/build -DCMAKE_BUILD_TYPE=Release -DSDL_UNIX_CONSOLE_BUILD=ON; cmake --build --target FinalFantasyIiiSNESRecomp -jN)
corpus15	python3 $WG/wg-corpus.sh subset   (15 symlinks + manifest.json out of <tree>/build/saves/corpus, 55 entries)
corpus-run	<build-host-tree>/run-guard/guarded-run.sh -n wg-corp-<arm> --timeout 6h --workers N -- bash $WG/hack-corpus-run.sh $WG/exe-<arm> $WG/out/<arm> $WG/corpus15 4
compare	python3 $WG/wg-compare.py $WG/out/base/summary.tsv $WG/out/candC/summary.tsv $WG/out/candS/summary.tsv
walk-check	python3 $WG/wg-walkcheck.py      (corrected continuation walk: SEP=0xE2, 0xF3=SBC; status counts + per-edge provenance)
echo-test	python3 $WG/wg-echo.py           (re-walk every "both" edge from all four width states)
subset-S2	python3 $WG/wg-s2.py             (corrected both-subset -> facts/S60.lines, cfgWG-S2; agree/contradict vs the 571)
power-arm-X	python3 $WG/wg-x.py             (run C with 20 most-called targets' exit M inverted -> cfgWG-X)
callee-check	python3 $WG/wg-callee.py        (straight-line body walk per asserted key: corroborated / REFUTED / not provable)
holdout	python3 wg-holdout.py on the workstation against <local-repo>/port/recomp/bank*.cfg -> holdout-committed.json/.md   (<build-host>'s port/recomp holds only 4 exit_mx_variant lines, so the committed vanilla set came from the repo copy here)
inventory	python3 $WG/wg-inventory.py      (F->arm disposition deltas + the 56-edge table)
census	python3 - (reason census per arm) -> reason-census.json
attribution	python3 - (cleared-caller attribution) -> attribution.json, power-reach.json
report	python3 $WG/wg-report.py            (assembles gate-report.md from these files)
gate	bash $WG/wg-gate2.sh                (detached: waits ALLDONE2, builds arm X, runs the 15-save legs, then the 40-save extension)

## Re-render the report (idempotent; safe at any time)
  python3 $WG/wg-report.py                       # -> $WG/gate-report.md (+ prints the verdict counters)

## Gate orchestrator (detached) and its finisher
  bash $WG/wg-gate2.sh      # builds arm X, runs the 5 arms over corpus15 -> GATE15DONE,
                            # then the 40-entry extension over F/C/X -> GATEDONE
  bash $WG/wg-finish.sh     # waits for those markers, runs wg-state.py arm / ext and re-renders

## State-dump comparison (the discriminator when `of` moves a little)
  python3 $WG/wg-state.py arm     # -> state-compare-arm.{md,json}
  python3 $WG/wg-state.py ext     # -> state-compare-ext.{md,json}

## Localise a diverging save to a fact line (~12 min build + ~2 min run per step)
  bash $WG/wg-bisect.sh chunk 16
  bash $WG/wg-bisect.sh arm <i>
  bash $WG/wg-bisect.sh run <i> <save-id>
  bash $WG/wg-bisect.sh line <save-id>

## Final leg plan (wg-gate4.sh, replaces wg-gate2 after the throughput measurement)
  export SAVE_RUN_TIMEOUT=3600                 # 1 500 s cut four baseline saves (rc=124 / rc=-1)
  bash $WG/wg-gate4.sh                         # arm-F2 (4 lost saves, merged) -> arm-C -> arm-X
                                               # -> wg-state.py arm -> wg-report.py -> GATE4DONE
  # deliberately not run: arms S/S2 (their witness is an echo, §2a) and the 40-entry extension
  # (~3.5 h/leg). Evidence from the first, interrupted arm-C leg is preserved in
  # $WG/divergence-evidence-killedleg/ and inlined as §4.3's "Early signal".
```

Raw harness output, verbatim (`out/<leg>/summary.tsv`; columns: id, the host's stats line or
MISSING, exit code):

```
# validate-F/summary.tsv
ff3_save01-s1	interp-stats exit f=20000 insns=102079057 cycles=692333584 of 847981368 (81.6449% interpreted)	0
```

```
# arm-F/summary.tsv
ff3_save01-s1	interp-stats exit f=20000 insns=102079057 cycles=692333584 of 847981368 (81.6449% interpreted)	0
ff3_save02-s1	interp-stats exit f=20000 insns=126188733 cycles=715184498 of 835003580 (85.6505% interpreted)	0
ff3_save03-s1	interp-stats exit f=20000 insns=130435005 cycles=737074922 of 833346624 (88.4476% interpreted)	0
ff3_save04-s1	interp-stats exit f=20000 insns=137033756 cycles=702619808 of 892885979 (78.6909% interpreted)	0
ff3_save05-s1	interp-stats exit f=20000 insns=118537589 cycles=713380868 of 940744819 (75.8315% interpreted)	0
ff6save01Perfect_NarsheMines-GodMode-s1	interp-stats exit f=20000 insns=27454994 cycles=99057047 of 899040832 (11.0181% interpreted)	0
ff6save09Perfect_Zozo-s1	interp-stats exit f=20000 insns=4002963786 cycles=27865152111 of 27983635502 (99.5766% interpreted)	0
ff6save11Perfect_Vector-s1	MISSING	124
ff6save14Perfect_Blackjack-s1	interp-stats exit f=20000 insns=30805250 cycles=112531912 of 908083852 (12.3922% interpreted)	0
ff6save17Perfect_DarillsTomb-s1	interp-stats exit f=20000 insns=129705865 cycles=718397022 of 990469972 (72.5309% interpreted)	0
ff6save20Perfect_PheonixCave-s1	MISSING	-1
ff6save24Perfect_DomaCastle-s1	MISSING	-1
ff6save28Perfect_KefkasTower-s1	interp-stats exit f=20000 insns=272759801 cycles=961978850 of 1074237248 (89.5499% interpreted)	0
ff6save29Perfect_FinalBattle-s1	interp-stats exit f=20000 insns=105870014 cycles=644798251 of 788418719 (81.7837% interpreted)	0
ff6save03Perfect_SouthFigaro-s1	MISSING	-1
```

Deviations from the shipped harness — all applied identically to every arm:

1. ROM `romhack-1.7.sfc` (the image this rung analyses) instead of `vanilla/ff3_us_v1.1.sfc`.
2. `port/rom_identity.txt` rewritten to the hack digest/size in the scratch port, per the `tools/enhanced-verify.sh` recipe; without it the host refuses the image (`mods: plan rejected: The selected ROM does not match this mod catalog target`, rc 1, frame 0).
3. `SNESRECOMP_NMI_LANDING=0` (§3a) — the control build aborts at frame 48 without it.
4. Corpus: the 15 briefed ids are a subset of the 55 on this host (<hostA>/<hostB> carry 15); the other 40 are run as §4.2.
