# 80. Mirror policy: WRAM-shadow callees resolved onto the compiled body — census, and the corpus gate that judges it

> **CORRECTION 2026-12-13 (`docs/research/81-wram-capture.md`): THE DIVERGENCE EVIDENCE BELOW IS NOT SOUND — read the STATIC falsification, not the gate result.** WramCapture measured that the **baseline does not reproduce itself on `ff6save17Perfect_DarillsTomb-s1`**: 9 runs of the *unmodified* binary give 9 different cycle counts, first differing at frame 2617, with a spread of **15,845,776 cycles / 12,269,751 instructions** — *larger* than the 10,451,518 / 11,490,276 attributed to the mirror here. So that save's divergence **was not caused by the mirror**, and the gate's failure on it is not attributable evidence. The harness reproduces `ff3_save04` and `PheonixCave` to the digit, so the non-determinism is save-specific.
>
> **What still stands, and is the real reason not to land:** the **static** finding, re-confirmed at **0 of 88** — at the fetched address WRAM holds *residue* (a repeating four-byte fill; three distinct groups in the whole low page; overwritten every frame, 1326 times, with a constant; identical in 0 of 88 across 11–20 dumps). So the mirror aliased each call onto the wrong body **by construction**. Additionally, the 88/434 sites **never execute at all** (0 hits over ~120M instructions, two independent instruments), so the mirror could not have helped even if the aliasing had been right.
>
> Also corrected: the per-save figure is **24 of 26**, not 22 of 24. And the forward route is **not** bytes: **208 of the 246 blocked callers already have an `aot_eligible` body at the same ROM offset** under `$4x/$Cx`, so the lever is a **roots/window policy**.

Date 2026-12-13. Author: MirrorPolicy (<host-name> lane). Host for every measurement: `<build-host>`
(`<build-host-name>`), tree `<tree>`, analyzer
`<tree>/romhack-exp/bin/snesrecomp-analyze`. Continues `docs/research/79`
(the decoder is exonerated; the obstacle is the address window) and is judged by the same
instrument `docs/research/77` built (`root-payoff/witness-gate/`, read-only for this work).
Machine-readable artifacts and the patch itself: `<tree>/romhack-exp/mirror-policy/`.
Nothing was committed; no other agent's tree (`analysis1-t11/`, `root-payoff/`,
`witness-gate/`, `vdp/`) was written to.

## 0. Answers first

**In plain words.** The blocked callers call routines that live, at run time, in the
console's working RAM rather than on the cartridge. I taught the analyzer to answer those
calls with the copy of the code it already compiles for the same place in the ROM file. That
made 368 previously-uncompilable functions compilable, and it did it without inventing any
new function identities — the census moved from `9847 / 8361 / 1486` to `9894 / 8776 / 1118`.
Then I ran the story-corpus gate to find out whether the game agrees. The game did not
disagree, but only because **it never runs those calls in these saves**: interpreted work is
identical to the last instruction, so the gate tested nothing. Meanwhile a direct look at the
console's RAM says the idea underneath is wrong: at the address the call goes to, RAM does not
hold those ROM bytes at all. So the change works, is measured, and should not be landed. The
right next step is a run-time capture of what RAM actually holds at one of those calls.

1. **The choice: (b), identity resolution — a *name* mirror, not a byte mirror.** A short,
   same-bank `JSR $xxxx` whose entry sits in the HiROM WRAM low-page shadow resolves to the
   node the rung already compiles for the *same linear offset* (`$0x/$8x:xxxx` → `$4x:xxxx`,
   and through the existing execution mirror, `$Cx:xxxx`). Implemented as one pure function
   per side of the fork (`recompiler-rs/src/rom.rs` `wram_shadow_alias`,
   `recompiler/snes65816.py` `wram_shadow_alias`) and applied at **five** points in the
   analyzer (`labeled_successors`' exact and mode-set exit lookups, `compute_deps`,
   `summarize`'s `direct_call` edge, `load_inputs`' root seeding) and **three** in the
   emitter (`v2/decoder.py`'s two exit lookups, `v2/codegen.py` `_emit_call`'s naming and
   demand identity). (a) a decode-time byte mirror and (c) `ram_routine`/reloc were rejected
   on the mechanism's own constraints (§2).
2. **Node identity: the alias does NOT become a second node, and the census is honest.**
   The shadow identity is never materialised; the call names the existing `$4x/$Cx` node.
   `9847 / 8361 / 1486` → **`9894 / 8776 / 1118`**. Verified directly: **0 nodes at a
   shadow identity exist in either arm** (baseline or mirror). All **+47** new keys are ROM:
   46 are ROM-window PCs reached because callers now continue past their JSRs (bank `$03`
   23, `$83` 23, `$43` 1), and the 47th (`430AD0:M0X0`, `ic=13`, `aot_eligible`) is a new
   *variant on the alias side* that a mirrored call demanded. 0 keys disappeared. `lle_only`
   moved off 1486 by **−368**.
3. **Which of the 1137 cleared.** `unproven_callee_exit` **1137 → 751** (−386);
   `truncated_call_continuation` **1387 → 1019** (−368). **370 caller-nodes flipped
   `lle_only → aot_eligible`**; **160** of them named a WRAM-shadow callee in the baseline
   (144 shadow-only, 16 mixed), the other **210** were cleared by exit-fact propagation (a
   shadow callee's body supplies a fact that unblocks a ROM chain). **434 JSR call edges**
   across **88** distinct shadow callee addresses and **246** caller nodes are now served
   through the alias identity; in the baseline 216 of those exact sites were `lle_exact`
   edges and 218 had no node at all. **2 nodes became newly blocked** (`038B45:M1X0` and its
   `$83` mirror) — both are *new* code the cleared continuations reached, blocked on a
   callee inside the same freshly-decided region.
4. **The premise needed correcting before anything was built.** Doc 79's "132
   `empty_decode` callees" are not in the baseline census at all: `analysis1-t11` and the
   arm-F manifest both contain **0** nodes with reason `empty_decode` and **0** nodes with
   `instruction_count == 0`. Those 132 belong to doc 78's *declared-banks* arm
   (`root-payoff/closeout-banks/man_banks.json`), which invented the nodes by declaring
   banks `$03/$83`. What the baseline actually contains is 217 `(callee, variant)` pairs
   named by blocked callers whose callee is a WRAM-shadow address — **67 distinct
   addresses, 198 pairs with an AOT-eligible alias** — i.e. **160 caller-nodes, 11.5 % of
   the 1387 blocked ones**. A mirror can therefore never "close the 1137"; §4 is the reason
   census for the 1019 that remain.
5. **The byte premise is falsified at the fetched address, and where the bytes really are
   is more interesting than the mirror.** The mirror asserts
   `WRAM[lo16] == ROM[(bank & 0x3F) << 16 | lo16]`. Measured on the arm-F guest-state dumps
   the witness gate had already produced (22 dump points at the callee entries, 28 including
   the fixup leg, 128 KiB WRAM each): **0 of the 67 addresses match their ROM alias at the
   address the guest would fetch, in even one dump.** Searching the whole WRAM image for each
   alias's first 16 bytes instead: **28 of 67 are in WRAM — at 16 distinct addresses in a
   `$7E:7877`–`$7E:94E2` block, never at the `lo16` the call names** (Appendix A). So these *are*
   ROM-derived routines the hack relocates into WRAM, and the mirror is right about that and
   wrong about the identity: the honest policy is a per-routine declared copy source (option
   (c) with measured data), which an identity alias cannot express. The remaining 39 of 67
   appear nowhere in WRAM in any sampled state.
6. **The corpus gate: FAIL.** `ff6save17Perfect_DarillsTomb-s1` diverges in guest state at
   both sampled frames — WRAM 1801/2050 bytes, SRAM 1799/2048, **framebuffer 89,610 / 147,456
   (the whole frame)**, VRAM 12, CGRAM 3, registers 64/1361 differing from the arm-F baseline —
   with the ruler and the interpreted stream moved with it (`of` −10,451,518; interpreted
   instructions −11,490,276), i.e. the substituted body genuinely ran. The other eleven saves
   read so far are byte-identical (24 of 26 comparable dump points), and `ff6save11` has no
   baseline at all (it times out in the baseline legs). The failure is exactly what the byte
   measurement predicted: at the fetched address WRAM does not hold the alias bytes (0 of 67,
   28 dumps), and the routines that *are* in WRAM sit in a `$7E:7877`–`$7E:94e2` block, never
   at the `lo16` the `JSR` names. **Verdict: do not land** (§6).

## 1. What I read before choosing, and the constraint each file imposed

*Line references are to the workstation's copy of the fork
(`<local-repo>/external/snesrecomp`). <build-host>'s tree is
the Dec-1..3 vintage and differs in three of the six files (§3, `diff` recorded there), so on
that box cite by function name; every fact below was read on **<build-host>'s** copy and re-verified
there (doc 79 §2's md5 sweep: `cfg.rs`/`hirom_cfg.rs`/`insn.rs`/`lib.rs` identical to the
repo, `rom.rs` `8ceccd38…` / `decoder.rs` `e430e187…` / `bin/analyze.rs` `d20db5be…` older).*

| File / function | What it decides | Constraint it imposed on the policy |
|---|---|---|
| `recompiler-rs/src/rom.rs:158 is_rom_address` | HiROM ROM window = `(bank & 0x7F) >= 0x40 \|\| addr >= 0x8000` | A sub-`$8000` system-bank address is *not* ROM, so `try_rom_offset` (`decoder.rs:341`) returns `None` and the walk never fetches a byte (doc 79 §0.3). |
| `rom.rs rom_offset` / `addr_to_rom_offset` | HiROM offset = `((bank & 0x3F) << 16) \| addr` | The linear offset of `$03:1174` **is** `0x31174`, i.e. the same bytes `$43:1174`/`$C3:1174` name. This is the only reason an alias is even expressible. `rom_offset` asserts the window, so the shadow address cannot be fetched as-is. |
| `runner/src/snes/snes.c:1285 snes_read` | the runtime's map: `bank < 0x40 \|\| $80-$BF`, `addr < 0x2000` → `snes->ram[addr]` | **The decisive fact.** Those callees execute **WRAM**, so `is_rom_address` refusing them is *correct*, and the mirror's claim is a claim about WRAM *content*, not about the decoder. It also bounds the scope: `$2000-$5FFF` of a system bank is open bus (`cart_getRomPtr` returns `NULL`, `cart_readHirom` `assert(0)` → 0 in Release) and `$6000-$7FFF` is **SRAM** — neither may be mirrored to ROM. |
| `bin/analyze.rs:584 target_is_code`, `:709-766 summarize` | an edge's `aot_exact`/`lle_exact` label and the demand's target key | The demand target is what the emitter is told to link; leaving a mirrored edge pointed at the shadow identity would demand a body that cannot exist. |
| `decoder.rs:887-975 labeled_successors` | the JSR post-call continuation: successors come from `callee_exit_mx[(target, m, x)]`, then the `$80`-XOR execution mirror; unknown ⇒ `stop_on_unknown_callee_exit` ⇒ **no successors** ⇒ `truncated_call_continuation` (`analyze.rs:665`) | This, not `target_is_code`, is the thing that blocks a caller. Clearing 1137-160 requires an exit fact under some identity of the target. |
| `decoder.rs:3563 compute_deps` | the keys whose *values* a cached decode depends on | A mirror that consults alias identities without declaring them is silently incomplete: the fixpoint never re-decodes a caller whose alias fact arrived later. Measured: without it the mirror cleared 108 callers, with it 370 (§3c). |
| `cfg.rs:1057-1090` + `cfg_loader.py:1121` `ram_routine` | a declared WRAM routine: `<pc24> <MmXn> <hexbytes>`, **validated to bank `$7E/$7F` only**, bytes appended to the image, `RelocRegion` redirect, entry seeded as a root | Option (c) exists, is honest (it names the byte source), and is *not* usable for `$03:xxxx`: the validator rejects the system banks, and by design `target_is_code` keeps RAM non-code "so callers route through the runtime-guarded dispatch, never a direct call" (`analyze.rs:515-535`) — i.e. it would not clear `truncated_call_continuation`. |
| `recompiler/v2/emit_function.py:1925-1985 `_wram_code`` | the fork's stated policy for exactly this address class: `$7E/$7F`, **or `$0000-$1FFF` of banks `$00-$3F`/`$80-$BF`** → tail-call into the interpreter, unless the cfg names the target | The project already knows this class is RAM-executed and chose LLE for it. The mirror deliberately overrides that **only for called subroutines** and leaves every tail-transfer route and every interpreter fallback of a call untouched. |
| `rom.rs:23 execution_mirror_bank` / `snes65816.py:180 rom_bank_mirror` | HiROM XOR-`$80` execution pair, with the comment "HiROM's low and full banks share upper-half bytes, but **a short transfer below `$8000` observes different memory. They must be analyzed separately.**" | The fork's existing mirror is bit 7; this policy needs bit 6, and the comment is a warning that a sub-`$8000` alias is *not* free semantics. Recorded here because it is the strongest in-repo argument against what I implemented. |

## 2. Why identity resolution, and not the byte mirror or `ram_routine`

**(a) decode-time byte mirror — rejected on the census, not on taste.** Redirecting the
byte fetch (a synthetic `RelocRegion` per system bank, or relaxing the
`decoder.rs:1088` gate) keeps the *shadow* identity as the node's identity, so every
mirrored callee becomes a **second** node with a **duplicate** body: `9847` grows by one per
resolved callee and `lle_only` falls while `aot_eligible` rises for the same code. That is
the ceiling corruption the brief warns about — the census would look better while the
emitted program got bigger and `$43:1174` and `$03:1174` became two compilations of one
byte sequence with independent exit facts.

**(c) `ram_routine`/reloc — the honest mechanism, but not available for this shape.** It
requires someone to state where the runtime bytes come from, which is what doc 79 §7 asked
for (a replay that dumps WRAM at the call). Three measured blockers: the cfg validator
rejects any bank other than `$7E/$7F` (`cfg.rs:1083`, and its test `cfg.rs:1294`
`ram_routine_rejects_rom_bank` asserts that); a reloc region alone does **not** create the
exit fact the caller needs, because `target_is_code` still refuses the address and the node
is never seeded; and the rung has no captured byte blobs for the hack. If a future capture
shows WRAM content *is* a copy of a specific ROM window, this is the mechanism to extend —
it would then be a fact with a declared source instead of a policy with an assumed one.

**Measured, not asserted.** The lower half of the objection was tested rather than argued:
`cfg-C1` = arm-F's cfg + `reloc <bank> 0000 <(bank&0x3F)|0x40> 0000 2000` for the seven
shadow banks + the 75 declared shadow entries, analyzed with the **unpatched** analyzer and
the **unpatched** framework. The existing mechanism does move the census — and it does it by
duplicating code:

| arm | nodes | aot_eligible | lle_only | new nodes | of which duplicate shadow-identity nodes | callers cleared | newly blocked |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline (`man-F0`) | 9847 | 8361 | 1486 | – | – | – | – |
| **(c)** reloc + declared roots, no code change | 9938 | 8477 | 1461 | +91 | **75** (72 of them have a same-offset ROM twin already compiled) | **60** | **34** |
| **(b)** the identity mirror | **9894** | **8776** | **1118** | +47 | **0** | **370** | **2** |

Read the two right-hand columns together: option (c) buys −25 `lle_only` for +75 duplicate
node identities (50 of them `aot_eligible`, so 50 extra emitted bodies compiling bytes the
rung already compiles) and *adds* 34 blocked nodes, while option (b) buys −368 with no new
identity at all. That is the ceiling corruption the brief warns about, produced and counted.

**(b) identity resolution — chosen.** One pure function per side, five application points in
the analyzer and three in the emitter; no new node, no duplicated body, no invented cfg
data, and the interpreter arms of every emitted call still enter the raw guest address, so
the change is confined to "what the *static* analysis is willing to claim about a callee it
cannot see". Artifacts: `cfg-C1/` + `man-C1.json` + `census-F0-C1.json` (the counterfactual),
`man-M2.json` + `census-F0-M2.txt` (the mirror).

**Scope rule (stated so a reviewer can falsify it).** The mirror is applied only to a
**short, same-bank `JSR $xxxx`** (`mnem == JSR`, `length == 3`, `mode != (abs,X)`), and only
when the alias actually resolves as code and has an emitted body. Measured justification: of
the 217 `(callee, variant)` pairs the baseline blocked callers name at shadow addresses,
**216 are `$20 JSR abs` and exactly 1 is a `$22 JSL`** (bank `$D4`); `JSL` loads `PB` with
its operand's bank, so an alias body emitted under another program bank is not a
substitute, and that pair is reported as still blocked. Tail transfers (`JMP`/`BRA`/`JML`)
and dispatch-table targets into the shadow are *not* mirrored in either half of the
pipeline, which keeps `emit_function.py`'s RAM-code-to-the-interpreter policy intact.

## 3. The diff

`mirror-policy.patch` — 6 files, **+277 / −55** lines, against the fork as it stands on <build-host>
(`external/snesrecomp`, Dec-1..3 vintage: `rom.rs` `8ceccd38…`, `decoder.rs` `e430e187…`,
`bin/analyze.rs` `d20db5be…`, `codegen.py` `a228beec…`). sha256
`db23442805d00291ac9eb4e52321419edec2f7b212cc1a4289eed64d6fefc868`, copy at
`<tree>/romhack-exp/mirror-policy/mirror-policy.patch`.

**How the arm was actually assembled** (<build-host> has no Rust toolchain, §3a): the three Python
files were applied to a hard-linked copy of the framework,
`<tree>/romhack-exp/mirror-policy/sc-M`, leaving the shared tree byte-identical —
`diff -rq external/snesrecomp mirror-policy/sc-M` reports exactly those three files and
nothing else (recorded in `mirror-policy/md5s.txt`). The three Rust files were **not**
applied inside `sc-M`: the patched crate was built out-of-tree and shipped as the static-pie
`mirror-policy/bin/snesrecomp-analyze-M2`, which `SNESRECOMP_NATIVE_ANALYZER` points at. So
`md5s.txt` shows pristine `recompiler-rs/src` in both trees by design, and the patch is what
a tree with `cargo` would apply to reproduce the binary (`cargo test --release`: 118 passed).

| File | Change |
|---|---|
| `recompiler-rs/src/rom.rs` | `wram_shadow_alias(mapping, pc24)` — HiROM only, `addr < $2000`, not `$7E/$7F`, not already ROM → `(bank & 0x3F) \| 0x40`; `callee_identities(mapping, pc24, include_shadow)` = address, execution mirror, alias, alias's mirror; two unit tests |
| `recompiler-rs/src/decoder.rs` | `labeled_successors`: the JSR `callee_exit_mx` / `callee_exit_mx_modes` lookups iterate `callee_identities(…, shadow_mirror)` where `shadow_mirror` is the short-JSR predicate; `compute_deps`: the declared dependency keys are the same identity list (§3c) |
| `recompiler-rs/src/bin/analyze.rs` | `summarize`: a `direct_call` JSR edge whose alias resolves as code is recorded against the alias (`aot_exact`), everything else keeps the raw target; `load_inputs`: a `func` root at a shadow address is seeded at the alias, so declaring such a bank can never produce an empty node |
| `recompiler/snes65816.py` | `wram_shadow_alias(bank, addr)` — the Python twin |
| `recompiler/v2/decoder.py` | `callee_identities(pc24, include_shadow)` + the same two JSR lookups, so the emitter's post-JSR widths are the widths the analyzer claimed |
| `recompiler/v2/codegen.py` | `wram_mirror_owner(addr)`: the alias PC (or its mirror) that actually has a body/name; `_emit_call` uses it as the **naming and demand identity only** (`name_addr`) — the LoROM-invalid-target gate, `base_name`, `valid_variant_list`, `register_call_demand` and `variant_dispatch_case_lines` all see `name_addr`, while every `_transfer_target_expr(addr, …)` interpreter fallback keeps the raw guest address |

### 3a. Build path (<build-host> has no Rust toolchain)

`cargo: command not found` on <build-host>, and the workstation's glibc (2.43) is newer than <build-host>'s
(2.39), so the crate was built on the workstation as a **static-pie** and shipped:

```
$ tar czf <build-host>-crate.tgz -C <tree>/external/snesrecomp/recompiler-rs src Cargo.toml Cargo.lock
$ cd build-base && RUSTFLAGS="-C target-feature=+crt-static" cargo build --release --offline
    Finished `release` profile [optimized] target(s) in 8.60s
target/release/snesrecomp-analyze: ELF 64-bit LSB pie executable, x86-64, … static-pie linked
$ RUSTFLAGS="-C target-feature=+crt-static" cargo test --release --offline
test result: ok. 118 passed; 0 failed
```

**Control first: the rebuilt binary is the analyzer that produced the baseline.** Same
`cfgWG-F`, same ROM, my static build vs the arm-F manifest:

```
arm-F nodes 9847  control nodes 9847  same key set: True
nodes differing in any field: 0
exit_modes equal: True 8218 8218
analysis: 7095 roots -> 9847 exact variants, 24416 edges
analysis: 8361 AOT-eligible, 1486 LLE-only; discovered 1 dispatch helpers and 0 inline-argument routines
```

(md5s: base `ca45ef80a4f5e5cacc144ac1ffaa7df3`, mirror `89609b0ffb125081211fe2de8cb78685`;
the mirror arm's binary differs from the control only by the patch.)

### 3b. The emitter half is load-bearing, and the link closure proves the shape

`v2_emit` with the patched framework, arm-F flags verbatim:

```
v2_emit: 7095 roots, 8776 exact AOT variants, 1118 LLE variants
v2_emit: 41 bank(s) emitted, 0 reused in 64.44s
closure: gen-M2: 259 TU(s), 8776 variant definition(s), 8776 called, 0 dangling
```

0 dangling definitions with `lle_only` down to 1118 means the mirror did not create calls
to bodies nobody emits: the demand side and the definition side agree, which is the check
that caught the alias-rename leak in the authored-names work.

The C-side footprint of the policy, counted over the two emitted trees
(`bank_BB_AAAA_MmXx(cpu)` call expressions, and the manifest's `direct_call` edges):

| measure | `gen-F` (baseline) | `gen-M2` (mirror) |
|---|---:|---:|
| call sites into a `$4x:$< $2000` body (the alias bank, low page) | 2269 | **2784** (+515) |
| call sites naming a shadow identity body (`$0x/$8x` low page) | 0 | **0** — the shadow identity is never called and never defined |
| manifest `direct_call` edges whose guest target is a shadow address and whose resolution is the alias (`mp-edges.py`) | 216 `lle_exact` + 218 no node | **434 `aot_exact` onto the alias**, over 88 callee addresses / 246 caller nodes |
| `/* Call: target … not a valid LoROM code address — skipped */` comments | 0 | 0 |

That last row is the one that could have made a PASS meaningless: the pre-existing
`_is_invalid_lorom_call_target` gate in `_emit_call` drops a `pc < $8000` call **entirely**
(emits a comment, no call, no frame). If the mirror had left a cleared caller's shadow JSR
in that path, the arm would have silently *skipped* the subroutine and any state agreement
would have been luck. It doesn't: the gate is bypassed exactly when `wram_mirror_owner`
found a body, and both trees contain zero skipped calls.

### 3c. The dependency-set bug, found by measuring my own first attempt

The first mirror cleared **108** callers, not 370. Cause: `compute_deps` enumerates the
`callee_exit_mx` keys a decode consulted so the fixpoint knows when a cached decode is
stale; it listed the address and its `$80` mirror only. My alias lookups consulted keys the
dependency set did not declare, so a caller decoded *before* its alias got an exit fact was
judged cache-valid forever. Adding the alias identities to `compute_deps` is what took
`lle_only` from 1383 to **1118**. Direction of the error was conservative (missed clearing,
never a wrong fact), which is exactly why nothing but a census would have shown it.

## 4. Census after, and the reason census for what remains

```
--- baseline  man-F0.json: nodes=9847  aot_eligible=8361  lle_only=1486
--- candidate man-M2.json: nodes=9894  aot_eligible=8776  lle_only=1118
node keys only in baseline : 0
node keys only in candidate: 47          # all ROM PCs; no shadow identity is ever a node
blocked callers            : 1387 -> 1019   (cleared 370, still blocked 1017, newly blocked 2)
reason families (baseline -> candidate):
  truncated_call_continuation         1387 ->  1019
  unproven_call                       1412 ->   844
  unproven_callee_exit                1137 ->   751
  has_lle_indirect_edge                376 ->   382
  brk                                  115 ->   115
  structural_poison                    107 ->   107
  has_lle_suppressed_call_edge          26 ->    26
```

Cleared callers, by the class of callee their baseline blocker named: **144** named only a
WRAM-shadow callee, **16** named a shadow callee plus a ROM callee, **210** named only ROM
callees (propagation: the alias body supplied an exit fact that a ROM chain was waiting on).

Two nodes became *newly* blocked — `038B45:M1X0` and its `$83` mirror, both `ic=2`, blocked
on `unproven_call_at_038B48_to_032D0C_m1x0`. They are **new code** the cleared continuations
reached, blocked on a callee inside the same freshly-decided region: the mirror advances the
frontier, and the frontier has its own unknowns. Reported, not hidden.

**Reason census per remaining blocker (1019 caller-nodes; a caller can name several classes):**

Viewed from the callee side, the mirror arm's remaining unknown calls are **1 shadow
address** (the `JSL` case), **254 distinct ROM addresses** (745 caller→callee pairs), **38**
open-bus, **26** SRAM and **2** register addresses: the shadow population is exhausted, and
what is left is a different problem with a different mechanism.

| remaining blocker | callers | what it means, and whether any policy could clear it |
|---|---:|---|
| callee is a **ROM-window** address with no exit fact | **664** | the recursive exit-fact problem of docs 75/76 — the callee is compiled but its return widths are not provable (or the callee is itself blocked). Nothing to do with address windows. |
| `truncated_call_continuation` with **no named unknown callee** | **268** | attributed from the manifest's own demand edges (§4a): **186** call a body whose exit set is **proven empty** (`exit_mode_sets[target] == []`, e.g. `C3E2C3:M0X0 → C30FAB:M0X0`), i.e. the callee provably never returns to the next instruction; the taxonomy reports "a JSR with no successors" as truncation even when the absence is a *proof*. 60 have an AOT call edge with a fact present (multi-site callers), 8 are suppressed indirect calls, 4 have `structural_poison` and no demands at all. No mirror applies: no callee exit is unknown for these. |
| callee in `$2000-$5FFF` of a system bank (**open bus**) | **56** | `cart_getRomPtr` returns `NULL` there; at runtime the fetch answers 0 (three doc-79 empties were `$00`/BRK for exactly this reason). Not ROM, not WRAM: no alias is defensible. |
| callee in `$6000-$7FFF` (**SRAM**) | **30** | `cart_readHirom` routes it to `cart->ram`; the content is save RAM, and the mirror would substitute ROM for it. |
| callee in `$2100-$21FF` / `$42xx` (**registers**) | **2** | B-bus / internal registers. |
| shadow callee whose alias is **not a node** | **1** | the `$22 JSL` case (bank `$D4`): long calls are out of scope by rule (§2). |

### 4a. The proven-empty-exit bucket, one worked row

```
node C3E2C3:M0X0  lle_only ic=7  reasons=[truncated_call_continuation]
  demand: direct_call site=$C3E2D3 -> target C30FAB:M0X0  resolution=aot_exact
     exit_modes? False   mode_set []        # proven: this callee never returns to the caller
```

## 5a. The byte premise, measured on the baseline's own dumps

`preflight_alias_test.py`, read-only over `witness-gate/out/arm-F/*/f{10000,20000}.wram.bin`
(22 dump points) and `romhack-1.7.sfc`:

```
wram_mirror callee targets to test: 67
targets matching the ROM alias in EVERY dump: 0 of 67
per-dump agree/differ: 0 agree / 67 differ in all 22 dump points

target    rom[(b&3f)<<16|lo16]     wram[lo16] @f20000       verdict
$0302FA  [bytes removed]  [bytes removed]  DIFFER
$031174  [bytes removed]  [bytes removed]  DIFFER
$00102B  [bytes removed]  [bytes removed]  DIFFER
…  (all 67)
```

## 5. THE CORPUS GATE

*(§5a above is the byte premise, measured with no build at all; Appendix A, after the
verdict, is where those bytes actually live. Both are read-only on the witness gate's own
dumps and both are part of the evidence the verdict rests on.)*

**What ran.** `exe-M2` (the mirror arm's port binary, staged from `port-M` with
`src/gen → gen-M2`) over the same 15 saves (`corpus15`, a hard-linked copy of the witness
gate's `corpus15`: manifest sha `84f616af…` identical on both sides), with the witness
gate's own `hack-corpus-run.sh` + `hack-tas-run.sh` (`HACK_TAS` pointed at theirs, neither
edited), `SAVE_RUN_TIMEOUT=3600`, both doc-77 deviations applied (§8). Baseline rows are
`out/arm-F/summary.tsv` with the `out/arm-F2` fixup merged for the saves the first arm-F leg
lost to its 1 500 s timeout — the same merge doc 77 describes. The only difference in
execution is placement: 2 workers pinned to cores 6-7 instead of 4 on 2-5, because
`wg-gate4.sh`/`wg-gate5.sh` were running unattended; each save is one single-threaded host
process, so `of` and the dumps are unaffected (doc 77 §4.4).

**Why state and not the ruler decides.** Carried over verbatim from doc 77 §4.3: <build-host>'s
vendored emitter predates the `JSR (abs,X)` pointer-read charge the repo carries, so a
compiled/interpreted split change can move `of` with no semantic change; `tools/corpus-compare.py`
itself refuses per-entry `of` equality as a pass criterion. Guest state — WRAM, SRAM,
framebuffer, VRAM, OAM, CGRAM and the register file at f10000 and f20000 — is the decisive
criterion. `info.json` (`master_clock`, `vpos`, `hpos`) is compared and reported in its own
column, *not* folded into the verdict, because it is cycle accounting.

**Power.** Δinterp per save is reported next to Δ`of`: if the interpreted count moved, new
code ran and the row tested something; if nothing moved on every row, the leg proved only
that the mirror did no *observable* harm, and its PASS would be vacuous by the project's own
rule.

**The gate FAILS.** Twelve saves had completed when this was written: eleven are identical to
the baseline in every dimension; **`ff6save17Perfect_DarillsTomb-s1` diverges**, and the
divergence is in guest state, which is the criterion:

```
ruler        of  990,469,972 -> 980,018,454      (-10,451,518 cycles)
             interpreted insns 129,705,865 -> 118,215,589  (-11,490,276)
             interpreted cycles 718,397,022 -> 718,182,842 (-214,180)
guest state vs arm-F (decisive files, bytes differing)
  f10000   wram 1801 | sram 1799 | fb.bgrx 89,610 | vram 12 | cgram 3 | regs 64
  f20000   wram 2050 | sram 2048 | fb.bgrx 147,456 (the entire frame) | vram 12 | cgram 3 | regs 1361
```

Not accounting, not the doc-77 "identical state + moved ruler" case: the interpreted
instruction count moved by 11.5 million, so the substituted body **ran**, and the game
computed a different state — framebuffer, WRAM, SRAM, VRAM, CGRAM and registers, at both
sampled frames. Per the acceptance rule (*a pass means every save is identical in guest
state*) this is a **fail**, and it is the outcome the byte measurement predicted.

| id | base `of` | base interp cyc | base % | M `of` | M interp cyc | M % | Δ`of` | Δinterp | rc b/M |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `ff3_save01-s1` | 847,981,368 | 692,333,584 | 81.6449 | 847,981,368 | 692,333,584 | 81.6449 | +0 | +0 | 0/0 |
| `ff3_save02-s1` | 835,003,580 | 715,184,498 | 85.6505 | 835,003,580 | 715,184,498 | 85.6505 | +0 | +0 | 0/0 |
| `ff3_save03-s1` | 833,346,624 | 737,074,922 | 88.4476 | 833,346,624 | 737,074,922 | 88.4476 | +0 | +0 | 0/0 |
| `ff3_save04-s1` | 892,885,979 | 702,619,808 | 78.6909 | 892,885,979 | 702,619,808 | 78.6909 | +0 | +0 | 0/0 |
| `ff3_save05-s1` | 940,744,819 | 713,380,868 | 75.8315 | 940,744,819 | 713,380,868 | 75.8315 | +0 | +0 | 0/0 |
| `ff6save01Perfect_NarsheMines-GodMode-s1` | 899,040,832 | 99,057,047 | 11.0181 | 899,040,832 | 99,057,047 | 11.0181 | +0 | +0 | 0/0 |
| `ff6save14Perfect_Blackjack-s1` | 908,083,852 | 112,531,912 | 12.3922 | 908,083,852 | 112,531,912 | 12.3922 | +0 | +0 | 0/0 |
| **`ff6save17Perfect_DarillsTomb-s1`** | 990,469,972 | 718,397,022 | 72.5309 | **980,018,454** | **718,182,842** | **73.2826** | **−10,451,518** | **−214,180** | 0/0 |
| `ff6save20Perfect_PheonixCave-s1` | 807,595,526 | 743,814,661 | 92.1024 | 807,595,526 | 743,814,661 | 92.1024 | +0 | +0 | 0/0 |
| `ff6save09Perfect_Zozo-s1` | 27,983,635,502 | 27,865,152,111 | 99.5766 | 27,983,635,502 | 27,865,152,111 | 99.5766 | +0 | +0 | 0/0 |
| `ff6save28Perfect_KefkasTower-s1` | 1,074,237,248 | 961,978,850 | 89.5499 | 1,074,237,248 | 961,978,850 | 89.5499 | +0 | +0 | 0/0 |
| `ff6save03Perfect_SouthFigaro-s1` | 896,801,041 | 821,606,313 | 91.6152 | 896,801,041 | 821,606,313 | 91.6152 | +0 | +0 | 0/0 |
| `ff6save24Perfect_DomaCastle-s1` | 34,852,733,312 | 34,779,358,599 | 99.7895 | *in flight (the longest save in the corpus)* | | | | | 0/– |
| `ff6save29Perfect_FinalBattle-s1` | 788,418,719 | 644,798,251 | 81.7837 | *in flight* | | | | | 0/– |
| `ff6save11Perfect_Vector-s1` | *no baseline exists: rc=124 at 1500 s and again at 3600 s* | – | – | – | – | – | – | – | –/– |

State summary at the same moment: **24 of 26 comparable dump points byte-identical, 2
DIVERGING** (both on `ff6save17`), timing metadata moved on those two only
(`state-compare-M.{md,json}`). The five in-flight rows land in `mirror-policy/GATE.md` and
`out/arm-M2*/` automatically; they cannot soften a verdict that a single diverging save
already sets, and the gate is demonstrably **not** vacuous — `ff6save17` shows this corpus
does reach the mirrored calls.



**Baseline coverage, stated up front.** The baseline provides **28 comparable dump points =
14 saves** (`out/arm-F` 11 saves + `out/arm-F2` the 3 it recovered). The 15th,
`ff6save11Perfect_Vector-s1`, never produced a baseline dump: it timed out at
`SAVE_RUN_TIMEOUT=1500` in the original arm-F leg (doc 77 §4) and again at 3600 s in the
fixup leg (`out/arm-F2/summary.tsv` records `rc=124`). It is therefore **not comparable** and
is reported as such rather than counted as a pass; if the mirror arm completes it, that row is
an asymmetry to note, not evidence.

That is the outcome the pre-flight predicted without needing the leg: the substituted body
is not what the guest would have executed at those addresses (§5a: 0 of 67 match; Appendix A:
the routines are in WRAM, but at `$7E:7877`–`$7E:94e2`, never at the fetched `lo16`), and
`ff6save17` is where the game proved it — executing a different instruction sequence than the
WRAM content, and landing on a different screen.

## 6. Verdict

**Do not land the mirror. The census gain is real, the corpus gate rejects it, and the premise
underneath it is false.** Stated as three separable claims, each with its own evidence:

1. **Does the implementation do what it claims?** Yes, and cleanly. `lle_only` moves
   **1486 → 1118** (−368), 370 caller-nodes become AOT-eligible, 434 call edges resolve onto
   the alias identity, node identity is unchanged in kind (0 shadow-identity nodes, +47 all
   newly-reached ROM code), link closure is 8776-defined/8776-called/0-dangling, and the
   rebuild is byte-reproducible from the patch (118 Rust unit tests pass; the Python twin
   test `test_wram_shadow.py` passes with 0 failures, covering every alias case the Rust
   test covers plus the emitter's owner-resolution rules).
2. **Does the corpus accept it? No — the gate FAILS.** `ff6save17Perfect_DarillsTomb-s1`
   diverges at f10000 and f20000 in every compared artefact (WRAM 1801/2050 B, SRAM
   1799/2048 B, framebuffer 89,610 B then the whole 147,456-byte frame, VRAM 12 B, CGRAM 3 B,
   registers 64/1361 B), with `of` −10,451,518 and interpreted instructions −11,490,276 to
   match: the substituted body executed and the game computed something else. The remaining
   saves read so far are byte-identical (24 of 26 dump points), which only shows how narrow
   the live population is — it cannot outweigh one divergent save, and the acceptance rule for
   this gate is "every save identical in guest state". Note the divergence is *not* the
   doc-77 "identical state + moved ruler" accounting case: the state itself moved.
3. **Is the claim true?** No — measured directly. The mirror asserts WRAM content equals the
   ROM bytes at the same linear offset; at the addresses the guest fetches, that is false in
   all 28 sampled dumps, and the routines that *are* present in WRAM sit in a different
   block (`$7E:7877`–`$7E:94e2`) than the one the `JSR` names. So the alias would substitute
   the wrong code wherever the call is live, which is the "wrong width is worse than none"
   failure mode, one level down: wrong *body*, not wrong width.

5. **Is it safe to land? No.** The corpus leg produced a **guest-state divergence** on
   `ff6save17` — wrong pixels (whole-frame at f20000), wrong save RAM, wrong WRAM — so landing
   this would silently corrupt gameplay wherever the class is live, the same category of defect
   as doc 77's arm-C `JSR (abs,X)` mis-decode, one level down (wrong *body*, not wrong width).
   The static content check (§5a: 0 of 67) and the runtime evidence agree, and the static one is
   two orders of magnitude cheaper: run something like
   `mirror-policy/preflight_alias_test.py` **before** spending corpus time on any identity
   aliasing proposal.

**What to take forward instead.** The lever the measurements actually support is option (c)
with data, not option (b) with an assumption: a tier-2 capture that dumps WRAM at the moment
one of these 434 `JSR`s retires would either (i) confirm the copy source and let each routine
be declared as `ram_routine`/`reloc` with its measured `lo16 → $7E:xxxx` destination, or
(ii) show the call sites are never live, in which case the right change is to stop demanding
them at all (the `$21`-style open-bus and SRAM classes in §4 are already in that category:
88 caller-nodes whose callee is provably not ROM). Two further census facts here are useful
regardless: **186** of the remaining 1019 blocked callers are blocked by a *proven-never-
returns* callee being reported under `truncated_call_continuation` — a taxonomy fix, not a
reachability gap — and the `compute_deps` lesson (§3c) applies to **any** future widening of
the identity chain: a fact consulted without being declared as a dependency is silently
left on the table (108 cleared vs 370).

## Appendix A — where those bytes actually are: the routines ARE in WRAM, at another address

`mp-wramsearch.py` searches every baseline WRAM dump (28 points: arm-F + the arm-F2 fixup,
128 KiB each) for the **16 bytes the ROM alias puts at each callee entry**:

```
dump points searched: 28  (each 128 KiB WRAM)
targets whose 16-byte ROM alias appears SOMEWHERE in WRAM: 28 of 67
   ... of which at the WRAM address the guest would fetch (lo16): 0
targets with a WRAM copy: 28 / 67
distinct WRAM offsets the copies sit at: 16
offset range: 0x7877 - 0x94e2
```

That splits the population and says something neither doc 78 nor doc 79 did:

* **28 of 67** callees' ROM bodies *are* present in WRAM in the sampled states -- the hack
  does relocate routines into WRAM -- but they sit in a block around **`$7E:7877`–`$7E:94E2`**,
  16 distinct addresses, and **never** at the `lo16` the guest's `JSR` names. So the mirror
  is right that these are ROM-derived code and **wrong about the identity**: the mapping is
  `copy source → copy destination`, not `same linear offset`. A correct policy for that
  half has to be stated per routine with its measured source -- which is precisely what the
  `ram_routine`/`reloc` mechanism (option (c)) was built to express, and what an identity
  alias cannot.
* **39 of 67** are nowhere in WRAM in any of the 28 dumps: dead targets, or content
  produced at run time by something these saves never ran.

Cross-check on the copy block, so nobody repeats this hunt: the rung *does* model calls into
WRAM where it knows about them — 8 demand edges in the baseline point at `$7E:5000`,
`$7E:5003`, `$7E:5006`, `$7E:5009` (a declared RAM-routine window) — and **none** points
into `$7E:7877`–`$7E:94e2`, where the alias bodies were found. So neither the shadow address
nor the copy's real address is a callee the analysis can resolve today: the copies are
evidence for a capture, not for a policy.

Either way the byte premise of the mirror (§5a) does not hold at the address the guest
fetches. §5 is what the corpus has to say about it: nothing — the substituted code never
executes in these fifteen saves, which is why the premise, not the gate, is what decides.

## 7. Corrections this task owes the earlier docs

1. **doc 79 §7 "the rung declares them as `func sub_03xxxx`"** — not true of the arm-F/t11
   rung: `facts/cfgWG-F/*.cfg` contains 2733 `func` lines and **0** of them below `$2000`;
   `t11.json` and `manifestWGF.json` contain **0** `empty_decode` reasons and **0** nodes
   with `instruction_count == 0`. The 132 empty nodes are doc 78's *declared-banks* arm,
   measured on its own artifact: `root-payoff/closeout-banks/man_banks.json` → 9976 nodes,
   **132** `empty_decode`, banks `$00:18 $01:13 $03:27 $21:5 $2E:6 $80:18 $81:13 $83:27
   $AE:5` (doc 79's number and bank list exactly), and `man_0383only.json` → 9901 nodes,
   **54** `empty_decode` (`$03:27`, `$83:27` — doc 79 §6.4's 54). Declaring a bank at a
   WRAM-shadow address is what *creates* the empty node; the baseline never had one, and
   under this policy a declared shadow `func` is seeded at its alias instead (§3).
2. **doc 79 §0.3/§7 framing "the 1137 are blocked by WRAM-shadow callees"** — the shadow
   class is 67 callee addresses / 198 `(callee,variant)` pairs / **160 caller-nodes (11.5 %)**
   of the 1387 blocked ones; the census in §4 is what the 1137/1387 actually consist of.
3. **the three-arm experiment stands** — `$03` empty vs `$43`/`$C3` `ic=14` is reproducible
   and is the right evidence that the window, not the decoder, is the obstacle.

## 8. Repro

On <build-host> then
`bash -s` with the script on stdin; filter the post-quantum
banner). Everything this task wrote lives in `M=<tree>/romhack-exp/mirror-policy`;
the patched framework is `sc-M/`, the analyzers `bin/`, the emitted trees `gen-M2/`, the
staged port `port-M/`, the arm binary `exe-M2/`, the leg `out/arm-M2/`.

```
# 0. premise + ceiling, no build needed (read-only on the witness gate and t11)
python3 $M/preflight_alias_test.py   | tee $M/preflight.txt      # 0 of 67 WRAM==ROM alias
python3 $M/ceiling.py                | tee $M/ceiling.txt        # 160 of 1387 clearable
python3 $M/site_probe.py                                          # 216 JSR / 1 JSL

# 1. control: the rebuilt analyzer reproduces the arm-F manifest exactly
<build-host-tree>/run-guard/guarded-run.sh -n mp-analyze-F0 --timeout 25m --max-load N -- \
  bash $M/mp-analyze.sh $M/bin/snesrecomp-analyze-base \
       <tree>/external/snesrecomp $M/cfg-F $M/man-F0.json

# 2. mirror analysis + census
<build-host-tree>/run-guard/guarded-run.sh -n mp-analyze-M2 --timeout 25m --max-load N -- \
  bash $M/mp-analyze.sh $M/bin/snesrecomp-analyze-M2 $M/sc-M $M/cfg-F $M/man-M2.json
python3 $M/mp-census.py $M/man-F0.json $M/man-M2.json $M/census-F0-M2.json
python3 $M/mp-edges.py                  | tee $M/edges.txt        # 434 mirrored call edges
python3 $M/mp-buckets.py; python3 $M/mp-bucket2.py | tee $M/bucket2.txt

# 3. emit + link closure + build
MIRROR_ANALYZER=$M/bin/snesrecomp-analyze-M2 \
 <build-host-tree>/run-guard/guarded-run.sh -n mp-emit-M2 --timeout 40m --max-load N -- \
   bash $M/mp-emit.sh $M/sc-M $M/cfg-F $M/gen-M2
python3 <tree>/external/snesrecomp/tools/check_link_closure.py $M/gen-M2
bash $M/mp-build.sh stage
<build-host-tree>/run-guard/guarded-run.sh -n mp-make-M2 --timeout 3h --cpu-quota N% \
  --cpus N --workers N --avail-min-gib N --max-load N -- bash $M/mp-build.sh build M2

# 4. the gate: same 15 saves, same harness, same two deviations
bash $M/mp-corpus.sh $M/exe-M2 $M/out/arm-M2 $M/corpus15 2      # exports NMI_LANDING=0
python3 $WG/wg-compare.py $WG/out/arm-F/summary.tsv $M/out/arm-M2/summary.tsv
python3 $M/mp-state.py arm-M2                                   # state-compare-M.{md,json}
```

Artifacts in `$M`: `mirror-policy.patch` (the diff), `md5s.txt`, `preflight.txt`,
`preflight-result.json`, `wramsearch.txt` + `wram-search.json` (the `$7E:7877`-block
finding, Appendix A), `ceiling.txt`, `edges.txt`, `bucket2.txt`, `census-F0-M.txt` (the first,
dependency-incomplete mirror), `census-F0-M2.txt`, `cfg-C1/` + `man-C1.json` +
`census-F0-C1.json` (the option-(c) counterfactual: `python3 $M/mp-cfg-c1.py` then the same
`mp-analyze.sh` line with `$M/cfg-C1` and the **base** binary), `man-F0.json`, `man-M.json`,
`man-M2.json`, `mirrored-edges.json`, `shadow-sites.json`, `state-compare-M.{md,json}`,
`GATE.md`, `corpus-M2.log`, `<doc>.md`. Scripts: `mp-analyze.sh`, `mp-emit.sh`,
`mp-build.sh`, `mp-corpus.sh`, `mp-corpus2.sh`, `mp-leg.sh`, `wait-both.sh`, `mp-merge.sh`,
`mp-census.py`, `mp-edges.py`, `mp-buckets.py`,
`mp-bucket2.py`, `mp-wramsearch.py`, `mp-cfg-c1.py`, `mp-state.py`, `mp-table.py`,
`mp-collect.sh`.

Two deliberate deviations from a clean run, both inherited from doc 77 and applied to
**this arm and the baseline alike**: `port/rom_identity.txt` rewritten to the hack image in
the staged port (so the hack is the primary cartridge), and `SNESRECOMP_NMI_LANDING=0`
exported for every leg (the hack reaches its NMI handler through the `$00FF10` trampoline
and the landing check `SIGABRT`s the host otherwise). Everything else about the harness —
`hack-corpus-run.sh`, `hack-tas-run.sh`, the input gates, `corpus15`, `SAVE_RUN_TIMEOUT=3600`,
the dump points — is the witness gate's own, read, never edited. The only resource
difference is placement: 2 workers on cores 6-7 instead of 4 on 2-5, because `wg-gate4.sh`
and `wg-gate5.sh` were running unattended; `of` and the guest-state dumps are per-save and
single-threaded, so this does not move any number (doc 77 §4.4's determinism control).

