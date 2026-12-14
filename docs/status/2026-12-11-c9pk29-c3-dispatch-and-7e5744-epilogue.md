# 2026-12-11 — c9pk29: the `$C3` dispatch tail and the `$7E:5744` title epilogue compile

Program c9pk28 (`0c352275…`) → **c9pk29 (`473c59f4…`)**. Fork pin unchanged at `21fd2a24` (cfg-only change).
885k interpreted cycles 924 → **833** (insns 240 → 219); x86 = arm64; every segment's `of` equal.

## 1. The changes (both cfg-only)

| file | change | evidence it is the lever |
|---|---|---|
| `bankc3.cfg` | `indirect_dispatch 01ca 108 …` → `109 … targets:c31be5,…` | the c9pk28 885k capture has a `discoveries[]` row `indirect_dispatch missing_entry site=$C301CA target=$C31BE5` (M1X0) plus two `call_gap missing_exact_variant` rows (`$C31BE5→$C31C01`, `$C31BEB→$C31C0A`). The site is a `JSR (abs,X)`; the emitter reads the table entry and `switch`es on the **loaded pointer value** (`recompiler/v2/codegen.py`, the `is_pointer_match` / `value_pointer_dispatch` arm) — one `case` per unique target PC, duplicates deduped, an unmatched value falling back to the interpreter with `cpu_trace_dispatch_oob`. So one added target compiles exactly the value the interpreter took, and target order is irrelevant. |
| `bank7e.cfg` | `ram_routine 7e5744 M1X0 1860` | the capture has two `indirect_dispatch missing_entry` rows pointing at `$7E5744` (sites `$7E570B`, `$7E573D`, M1X0). `$7E:5744` is the shared epilogue (CLC; RTS) that the `$5736`/`$5701` task branches reach. Bytes from the c9pk28 capture (`tools/ram_routines_from_capture.py`: M1X0, len 2, RTS@+1, 3 hits). |

## 2. Regen evidence (the ARM host)

`dispcmp.py vgen/c9pk28 vgen/c9pk29`: nodes 5,723 → 5,727, **lost 0**, gained 4 — `C31BE5:M1X0`,
`C31C01:M1X0`, `C31C0A:M1X0`, `7E5744:M1X0`, all `aot_eligible`, no reasons. Decode sanity:
`C31BE5:M1X0` = 7 instructions spanning `$C31BE5–$C31C17` demanding `$C31C01`/`$C3964F`/`$C31C0A` and
tail-calling `$C33541`; `7E5744:M1X0` = 2 instructions (`$C31C0A:M1X0` = 5). Digest `0c352275…` → `473c59f4…`.

## 3. Gates — all pass

| gate | host | result |
|---|---|---|
| corpus `of` | x86 27 / the ARM host 15 / the other ARM host 15 | **equal 27/27, 15/15, 15/15** |
| 885k | x86 (x86) | `insns=219 cycles=833 of=40,302,065,620`; every segment's `of` equal |
| 885k | the ARM host (arm64) | `insns=219 cycles=833 of=40,302,065,620`; every segment's `of` equal — **x86 = arm64** |
| co-sim stride-100 | the other ARM host | **GATE PASS** (1 transient, 8 masked ram divergences byte-verified) |
| co-sim New Game 6,370 | the other ARM host | **GATE PASS** (8 transients, 5,164 masked ram divergences byte-verified) |

## 4. Finding — the residual is (mostly) the measurement harness's own segment entries

The 885k harness runs **8 parallel segment parallel runners**: `seg1` with no `--load-state` (cold boot, frames
0–110647) and `seg2`–`seg8` each started with `--load-state states885k-x86/b<frame>.sav` (`b110648`,
`b221295`, `b331942`, `b442589`, `b553236`, `b663883`, `b774530`). The capture's 8 files (`p229834`,
`p229836`, `p229841`, `p229844`, `p229884`, `p229913`, `p229942`, `p229968`) match those frame ranges exactly.

The **whole** 833-cycle residual lies in six clusters, each mapping to one entry event:

| cluster | cycles | what it is |
|---|---|---|
| `$C00000–$C0017F` | **510** | **one-shot cold-boot path** in seg1: 128 PCs, each hit **exactly once**, ~340 bytes of `$C0:0000–$C0017F` executed interpreted on entry from the reset vector. The region *is* compiled (`C00019:M1X0`/`:M1X1` = `$C00019–$C0010A`, 106 ins; `C00119:M1X0` = `$C00119–$C00176`, 33 ins, all `aot_eligible`), so this is an **entry-routing** cost, not missing code. |
| `$C30370–$C3039A` | 140 | seg8 resume |
| `$C38EF0–$C38F20` | 63 | seg4 resume |
| `$C0C640–$C0C660` | 60 | seg7 resume |
| `$C200CA–$C200CB` | 50 | seg2/seg5 resume (M1X1/M1X0) |
| `$00FF00–$00FF20` | 10 | seg1 |

`$001500`/`$001504` appear only as `discoveries` rows (~885k `yielded_hits`) with **zero** `costs` rows — no lever value.

**Both boot and every state-load resume enter the guest through one function**: FF III's driver is the
**beam** driver, so it is `snes_beam_frame_driver_run_frame()` (`port/src/game_rtl.c:221`) that sets
`s_resume_pc = reset_vector()` when booting and otherwise keeps the resume PC reported by
`interp_bridge_lle_resume_pc()`, then calls `interp_bridge_run_until_quiescent(&g_cpu, s_resume_pc)`
(`beam_frame_driver.c:434`/`:203`) → `interp_bridge_run_ex2(…, 0xFFFFFFFEu, …)` (`interp_bridge.c:4664`)
→ `_interp_run_core` (`interp_bridge.c:2513`). (`snes_generic_frame_driver_run_frame()` /
`generic_frame_driver.c:105` is the path for titles with no driver of their own and is **not** this
title's entry — see §8.) So "drive the interpreted share to zero" reduces to (A) **enter the reset vector
compiled** and (B) **resume a snapshot straight into compiled code** — both bridge/codegen questions, not cfg.
A continuous power-on playthrough would count the boot once and have no state loads; the headline number should
always be quoted with this harness shape.

## 5. Hosts re-based on the fork runtime

`the x86 host`, `the ARM host` and `the other ARM host` carried an older `external/snesrecomp` and staged the fork runtime `21fd2a24` as a
per-run file substitution. A gate build compiles only `port/snesrecomp → external/snesrecomp/runner/src`, and `diff -rq`
showed that directory differed from the fork tree in **only** the substituted files; each host's `runner/src` was
rsynced from the fork tree (now byte-identical, hashes asserted by the gate templates) and the substituted files
archived to `<stage>/_rec18-archived/`. A gate build never runs the host's `recompiler/v2`, so the rest of the
host tree not matching the fork is inert.

## 6. What is left

- (A) reset-vector entry compiled; (B) snapshot-load resume compiled — a fork/runner change, under investigation.
- c9pk29's own web deploy (after this lands).

### 6.1 Lever B has a recorded, cited mechanism already in the repo

`docs/status/2026-12-11-nested-deadline-width-guard-continue.md` §3 records the equivalent dead end
for a resume PC *inside* a compiled body: adding `sub_C5017D`, `sub_C256FD`, `sub_C2642A`,
`sub_C200CB` as `[[func]]` roots in `symbols.toml` compiled them but "the capture did not move
(53,039) — **the handback deliberately skips the compiled body at the resume PC and runs it
interpreted, so roots there are unreachable. The fix had to be in codegen**: that is MR 55's
`cpu_width_guard_continue`."

So lever (B) is not an unknown: the resume/handback path *chooses* interpreted entry at the resume
PC by design, and a cfg or `symbols.toml` root at that PC cannot reach it (the same "`func` lines in
a cfg only add widths to an existing symbol; they never create a root" rule). MR 55's
`cpu_width_guard_continue` is already on `main`; the remaining question for the seven segment
resumes is whether the same codegen path covers a `--load-state` entry, or whether it needs its own
fork change. That is exactly what `C2ResumeVariant` is to answer, and it is a fork MR + regen + the
full six-gate re-run either way.

## 7. Verification of §4 (independent recomputation, 2026-12-11)

`build/levers/cap885-c9pk28s18/**/*.json` (8 manifests, 208 `costs[]` rows summing to exactly 924)
was re-read by the parent and bucketed on **`target_pc24`** — the per-instruction PC. On these rows
`site_pc24` is `0`, so keying on it collapses everything into one bogus `$000000` row of 924; that
mis-key is what produced an earlier run's claim that the `$C2:00CA/$00CB` cost rows
were "fabricated by our own tooling". They are not: `$C200CA` = 20 cyc and `$C200CB` = 30 cyc are
both present in `costs`; `$001500`/`$001504` appear in `discoveries` only and have **zero** cost
rows, which is what that run was actually looking at.

| cluster | cycles | sites |
|---|---|---|
| `$C00000`–`$C0017F` | 510 | 128 (each hit once) |
| `$C30370`–`$C3039A` | 140 | 18 |
| `$C38EF0`–`$C38F20` | 63 | 11 |
| `$C0C640`–`$C0C660` | 60 | 6 |
| `$C200CA`–`$C200CB` | 50 | 2 |
| `$00FF00`–`$00FF20` | 10 | 4 |
| **sum** | **833** | 169 |

833 is exactly the post-c9pk29 885k residual, so **these six clusters are the whole of what
remains**, and all six are the boot/resume entry paths of §4 — not in-game interpreted code. The
c9pk28 capture's remaining 91 cycles are the `$C3:1BE5` / `$7E:5744` sites c9pk29 compiled.

### 7.1 Per-segment attribution, and what each fix is worth

The eight capture manifests are the eight segment parallel runners (one per port), and the segment identity
is *observable in the manifests themselves*: only `p229834` carries the 128 `$C00000`–`$C0017F`
rows and the 4 `$00FF00`–`$00FF20` rows, and its discovered frames run 0–8989 — it is the cold
boot. The other seven carry **zero** boot rows and their discovered frames begin at
110648 / 221295 / 331942 / 442589 / 553236 / 663883 / 774530 — exactly the seven `--load-state`
snapshot frames (`b110648`, `b221295`, `b331942`, `b442589`, `b553236`, `b663883`, `b774530`). So
the residual splits by *entry type*, which is what sizes the two fixes:

| segment (port) | resumes at frame | cycles | what it is |
|---|---|---|---|
| `p229834` (seg1) | — (boot) | 574 | the **cold boot** — 520 of it the `$C00000`–`$C0017F` + `$00FF00` entry |
| `p229836` | 110648 | 10 | a state-load resume |
| `p229841` | 221295 | 0 | a state-load resume that lands clean |
| `p229844` | 331942 | 87 | a state-load resume |
| `p229884` | 442589 | 25 | a state-load resume |
| `p229913` | 553236 | 67 | a state-load resume |
| `p229942` | 663883 | 15 | a state-load resume |
| `p229968` | 774530 | 146 | a state-load resume |

So lever **(A) enter the reset vector compiled** is worth ≈ 520 of the 833 (62 %), and lever
**(B) resume a snapshot straight into compiled code** is worth the remainder, spread over the seven
resumes (313 cycles, 45 cycles mean). A *continuous* power-on run would count the boot once and
carry no state loads at all, which is why the headline must be quoted with the harness shape.

## 8. CORRECTION — lever A is ENTRY ROUTING, not a coverage gap

> **This section replaces an earlier, wrong version of §8** (same day), which concluded from the node
> count that lever A was "predominantly a code-discovery gap" and that empty `exit_mode_set`s on roots
> were a candidate defect. Both claims were refuted by `build/research/c2-resume-entry.md` and are
> re-verified here. The earlier text is withdrawn; do not cite it.

**What was wrong.** I bucketed the capture on `target_pc24` and counted nodes, then read "a target PC
with no node" as "code the walker never compiled". A node is an **entry point that spans a body**:
`program_manifest.json` nodes carry `instruction_count` and `max_pc24`, and `C00019:M1X1` is
`instruction_count: 106, max_pc24: 0xC0010A` — so `$C00053`, which has no node of its own, is *inside*
that compiled body. Corpus-wide this affects every target: the manifest has 5727 nodes covering
bodies that span nearly the whole ROM, so "target has no node" says nothing about coverage. The
per-PC node count was never a coverage measure.

**What is true.** Every interpreted cost PC except three E=1 prologue sites sits on a
`g_aot_resume_table` row at the recorded live widths, so coverage is exactly one site: `$C200CB`'s
M1X0 continuation, confirmed absent at `port/src/gen/dispatch_v2.c:70999`
(`{ 0xC200CBu, 3, sub_CC24833_M1X1, 3 }` — M1X1 only). The residual is therefore **entry routing**, and
`c2-resume-entry.md` attributes it per cluster:

| cluster | cyc | mechanism |
|---|---|---|
| `$C00000-$C0017F` (seg1) | 510 | a **1-byte handback at `$C0001B`** (XCE) drops the resume record, so a 128-boundary walk never re-enters compiled |
| `$C0C640-$$C0C660`, `$C30370-$C3039A`, `$C38EF0-$C38F20` | 263 | the **start landing** did not take rows that exist at the live widths |
| `$C200CA-$C200CB` | 50 | PLP at `$C200CA` + RTL at `$C200CB` with **no variant at the restored M1X0** |
| `$00FF00-$00FF20` | 10 | E=1 prologue (6 irreducible, 4 recoverable) |

The deciding rule is in `_interp_run_core` (`interp_bridge.c:2513`): four ordered gates, and **there is
no fall-through landing by design** — after an interpreted instruction the bridge never asks whether
the *next* boundary is compiled, which is why one handback costs a whole body. The patch is P1
(`interp_bridge.c:3906`, `>= 2u` → a 1-byte-aware test), P2 (make the start landing its own decision)
and P3 (a cfg `exit_mx_variant` for the `$C200CA`/`$C200CB` PHP…PLP pair). Proposed cycle path:
833 → ≈42 with P1+P2 → ≈6 with P3 (**[INFERENCE]**, from the join, not measured).

**Two further corrections to this repo's own text**, both verified:
- **§4's driver citation is wrong.** FF III uses the **beam** driver: `port/src/game_rtl.c:221`
  `snes_beam_frame_driver_run_frame()`, with the quiescent entry at `beam_frame_driver.c:434`/`:203`.
  `generic_frame_driver.c` serves titles with no driver of their own. §4's reference to
  `generic_frame_driver.c:105` should read `beam_frame_driver.c`.
- **An empty `exit_mode_set` on a root is expected and inert, not a defect.** The producer is
  `recompiler/v2/program_analysis.py:97-105` ("an exact proof supersedes"), and `grep -rn exit_mode
  external/snesrecomp/recompiler/ --include=*.py` hits only `program_analysis.py` (field + serialise)
  and `program_emit.py` (manifest write) — **no codegen consumer**, so it cannot affect entry routing.
  **The empty-set counts I quoted (204 of 5727, 32 roots) were wrong, and the "how many nodes
  lack an exit fact" count is definition-dependent — so quote none of them.** Re-derived on the
  c9pk29 manifest (`port/src/gen/program_manifest.json`, 5727 nodes, 2660 roots): `exit_modes` is a
  per-mode **observation** table (17,775 keys, every value a non-empty `{m,x}` dict — so "empty list"
  is not a thing there), while `exit_mode_sets` is the 312-entry root table and `00FF00:M1X1`, the
  reset root itself, maps to `[]`. By absence-from-`exit_modes`: 889 nodes; 290 roots, of which 54
  `aot_eligible`. A sibling analysis reported 635 nodes / 253 roots / 30 `aot_eligible` on the same
  manifest — a different definition of "exit fact". **The signal-free conclusion holds** (no codegen
  consumes the field), and the count that *does* matter was confirmed by both derivations: **every one
  of the 128 boot cost targets lies inside a compiled node's span, and 0 of 73,266 `aot_exact`
  demands dangle.**

Manifest distribution for reference: `disposition` = `aot_eligible` 5142, `lle_only` 585.

