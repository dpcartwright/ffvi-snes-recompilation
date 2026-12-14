# Research wave synthesis — adopt-list (external practices for the FF6 recompilation)

Owner-ordered external research wave (2026-12-11), 10 `<lane>` lanes. Each lane wrote one
report under `build/research/`. This file is the parent's digest: what is **worth adopting**,
what is a **non-finding**, and what is **already ahead** of the field. Every claim below traces to
a report in this directory; URLs live in the reports, not here.

Rules for this file: an entry is an *action* with a target in this repo, or it is explicitly
parked with a reason. Nothing is adopted from a lane's claim alone — a lane's report is a
source, and the parent judges it.

---

## Adopt — cheap, high value

### A1. Per-instruction expected-value corpus (translator unit gate)
From `07-soh-harness.md` §"XenonRecomp / Xenia PPC tests": XenonRecomp recompiles **Xenia's PPC
instruction tests** — one `.s` per instruction with `#_ REGISTER_IN` / `#_ REGISTER_OUT`
annotations — and diffs the translated result against the expected values. This tests the
*translator's* arithmetic and flags, which is exactly where our residual interpreted work lives
(the exec-mode and indirect-dispatch paths), and it is far cheaper than a scene replay.

Shape for us: a generated 65816 corpus (one case per opcode × addressing mode × M/X width ×
exec/emulation mode) written as guest bytes, executed once through the **compiled** path with
expected `cpu/ram` captured from the interpreter, diffed on the failing case name. Pairs with the
existing per-bank scene-replay gate rather than replacing it.

Status: **parked** until the naming/residual levers stop moving — it is a new test surface, and
the residual's remaining clusters are now known to be *harness entries*, not translator arithmetic
(`2026-12-11-c9pk29-...md`). Revisit when the residual is 0 on a continuous run (see §Parked P3).

### A2. (retired) SKIP-never-PASS in CI — we do not need it
From `07-soh-harness.md` §gbarecomp: gbarecomp's `conformance.py` compares **failures, not
passes** (because the pass count moves with the path a run takes), and **without a ROM it prints
`conformance: skipped` and exits 0** — a data-dependent run reports SKIP, never PASS.

The failure-count half we already have: the corpus gate enforces all-N rather than a count, for
the same reason, arrived at independently. The SKIP half turns out **not to apply here** —
measured 2026-12-11, a sibling project's CI config `:98-104` (the `.rom: &rom` anchor) fetches the
ROM in CI from a private generic package and verifies it:

```
curl -sSf -H "JOB-TOKEN: $CI_JOB_TOKEN" -o rom.sfc \
  "$CI_API_V4_URL/projects/$CI_PROJECT_ID/packages/generic/$ROM_PACKAGE"
echo "$ROM_SHA256  rom.sfc" | sha256sum -c -
```

so every harness job that needs the ROM has it, hash-checked, and a missing ROM is already a hard
failure (`curl -sSf` / `sha256sum -c`), never a silent pass. The peer practice solves a problem we
do not have. **No change.**

### A3. Save-state hygiene before a resume run (gbarecomp)
From `07-soh-harness.md` §gbarecomp: delete the recompiled build's `.sav` first — "a save written
by an older build sends the game down a different boot path and looked like a bug for an hour".

Our <build-host> co-sim template already removes/recreates `port/src/gen` and zeroes `save.srm` + `.bak`
per exe dir (a named build job). This is a **confirm**, not a change: keep it, and keep it in the
segment-parallel driver when that is written (report 07 §7 item 1 lists it explicitly).

### A4. Hard error when a directive names nothing (symbol-list hygiene)
From `01-n64recomp-lineage.md` ranked practice #4: in the N64 lineage, stubbing a function that
does not exist is a **hard error** at recompile time, which stops a renamed or typo'd symbol from
silently shrinking the compiled set.

Our directives (`symbol`, `func`, `force_lle`, `ram_routine <pc24> …`, `indirect_dispatch …
targets:<pc16,…>`) take hex addresses, not names, so the failure mode is a typo'd pc that resolves
to no site. `external/snesrecomp/recompiler/v2/cfg_loader.py` validates *syntax* heavily (`unknown
option`, bad hex, missing `targets:`) but the open question is whether a **well-formed pc that
decodes to nothing** is rejected or silently ignored.

Action: determine that, and if it is silently ignored, make it an error — the same protection
against silent compiled-set shrink that N64Recomp gets from its stub check. Cheap, and it guards
exactly the class of edit c9pk29 made (a `targets:` list and a `ram_routine`).

**Evidence found 2026-12-11** (`external/snesrecomp/recompiler/v2/cfg_loader.py:1150`): the parse
loop's last arm is

```
# Anything else: silently ignore (v1-only directive or forward-compat).
```

and the Rust analyser that regen actually runs says the same at the top of
`recompiler-rs/src/cfg.rs`: *"v2 ignores the v1 ABI-fiction directives (`sig:`, `ret_y`,
`y_after:`, …) … Unrecognized directives are silently ignored (forward-compat); a handful of
malformed directives are hard errors."* So an **unrecognised directive name is dropped with no
diagnostic in both loaders** — deliberately, because the cfg files legitimately carry v1
ABI-fiction directives. The directive *bodies* that are recognised are validated hard (bad hex,
bad variant, wrong arity, out-of-WRAM `ram_routine`), which sharpens the contrast: a misspelled
head (`ram_rutine`, `indrect_dispatch`, `forcel_le`) is the one silent path left.

**Cheap fix, no fork change:** because the silent arm is deliberate, do not touch the loaders.
Write a **repo-side lint** instead — a check that extracts every directive head from
`port/recomp/*.cfg` and fails if a head is in neither the v2 set nor the documented v1
ABI-fiction set. That catches the typo without re-litigating a deliberate design, costs one
grep-shaped script, and needs no regen or gate re-run.

Measured 2026-12-11, the whole set is tiny and already known-good — the committed cfgs use exactly
`bank symbol func indirect_dispatch ram_routine exit_mx_at exit_mx_set exit_mx_variant`, with **no**
v1 ABI-fiction head present, so the lint is exact today (no false positives to design around).
The natural home is a fourth **capture-free structural check inside `tools/directives-check.sh`**,
whose existing `check_structural` already runs without a capture or rebuild from the committed cfgs
(and prints a named SKIPPED line where the generated tree is absent, e.g. CI). Do not add a ninth
top-level script for this.

### A5. Ranked practice to grow `hle_func` into a `reimplemented` list
From `01-n64recomp-lineage.md` ranked practice #3 (and #7): N64Recomp re-implements OS/hardware
functions (`reimplemented_funcs`, ultramodern `recomp_*`) instead of recompiling libultra, and
excludes them from the compiled set with a runtime body; gbarecomp's interpreter **promotes** hot
unresolved paths to a persistent native cache. Both are aimed at the same target as our goal #2.

Our `hle_func` is the same idea, formed independently. The *growable* part is making it a
first-class `reimplemented` list (excluded from emission, with a runtime body and no pin) plus the
A4 hard-error guard so the list cannot silently drift. This is a **design direction for the next
cycle**, not a change to make now — it does not move the current 833-cycle residual, which is
harness entries (§Parked P3), not HLE leakage.

### A6. Review-first apply — no tool writes a name, a human flips a row
From `03-auto-name-recovery.md`: across Ghidra BSim, Diaphora, capa, angr and FID, **none names
automatically over trusted symbols**; the accepted-rows diff is the reviewed artifact. Ghidra
carries a `SourceType` trust ladder (`DEFAULT < ANALYSIS/AI < IMPORTED < USER`), refuses to apply
over a trusted symbol, and *retroactively deletes* names from elsewhere once a FID conflict is
resolved; angr's rename path is hard-gated to default-named functions and wrapped in a validator
that rejects invalid edits; capa never renames at all.

This is exactly the contract `tools/author_names.py` already has (staged `[[name]]` records, nothing
written into `symbols.toml` or a cfg). Keep it, and make it explicit in the doc: the staged file is
a *proposal*, the commit that copies a row in is the review, and the accepted-rows diff is what a
reviewer reads. Gating to `sub_*` targets and re-opening a name if the capture stops proving it is
the honest inverse of the same rule.

### A7. FID-lite: a call-graph-weighted self-corpus, seeded from our own labels
From `01-n64recomp-lineage.md` ranked practice #3/#7 and `03-auto-name-recovery.md`: FID/BSim's
model is "ingest what you have already analysed" rather than a vendor signature DB, and FID scores
additively over the call graph (`size + 0.67·specific + children + parents`, with a floor ≈ the
instruction count and record constraints like `force_relation`/`auto_pass`).

Measured relevance: `03-auto-name-recovery.md` confirms **65816 is in no mainstream signature
database** (FLIRT ships desktop C/C++/Go/glibc only; r2 lists SNES under *disassemblers*, not a
sigdb; Ghidra ships 6502/65C02 and no 65816 FID lib) — and that this is **not limiting**, because
the FID/BSim design lets our own analysis be the seed. The 65816 twist is that "variant bytes" are
**per-bank** (bank byte in `JSL`, long-mode absolute operands, per-bank vector tables), so any hashes
must be stored per-bank, not globally.

Concretely for us: seed a self-corpus from the `indirect_dispatch … targets:` labels and the
capture's own call graph — data we already own — and match new routines against it, reporting a
**two-axis** confidence (similarity *and* significance: BSim's `simthresh` ≥ 0.7 gated independently
of `signifthresh`) rather than one score. Highest-leverage numeric mechanism in the whole wave
*because we already own the call graph*.

### A8. When evidence collides, refuse to name (FLIRT's rule)
From `03-auto-name-recovery.md`: FLIRT's stated design is *"a false positive is worse than a false
negative"*, and where bytes + CRC16 + tail bytes + referenced-function disambiguation still collide
it **declines to guess**; resolving the collision is the intended human step, not an escape hatch.

This is the principle `tools/author_names.py` already applies one layer down (R5: a routine with no
register/callee/loop evidence earns **no** name). Extend it to the collision case: two candidates
matching one signature must produce *no* name and a reported collision, not a best-guess.

### A9. CLOSED — upstream's `#162`/`#172` width-continuation fix is ALREADY IN OUR TREE
From `02-65816-peers.md`, then refuted by `a9-upstream-162-172.md` and independently verified by the
parent on the fork's git history. **There is nothing to cherry-pick.** This entry is kept, marked
closed, precisely because I ranked it the wave's highest-value action before checking.

What is actually true:
- **`#162` is an ISSUE, not a PR.** `https://github.com/RetroPortingToolKit/snesrecomp/pull/162.patch`
  serves the issue HTML page and the API returns no `pull_request` key. Its title states the *cause*
  ("ptrcall continuation drops the PHP stack: a PLP after the return yields a wrong single exit width
  (silent miscompile in callers)"); the **fix is `#172`** (commits `fd693964`+`cb75eae9`, merge
  `b59a837e`, merged 2026-10-15 onto base `b4e2e0a4`). The survey's `02-65816-peers.md` mislabels #162
  as a merged PR, and I repeated that.
- **`#172` is already an ancestor of our tree.** Verified on our fork: `cb75eae9` is an ancestor of
  both `f970cbfb` (our merge base) and HEAD `21fd2a24`, and `git merge-base HEAD cb75eae9` returns
  `cb75eae9` itself.
- **The fix markers are live at HEAD**: `p_stack` ×46 in `recompiler/v2/decoder.py`, the
  "Ptrcall handlers are separate call demands" guard at `recompiler-rs/src/decoder.rs:1500`, and the
  post-call `switch` also covering `dispatch_call` in `recompiler/v2/emit_function.py`.
- **The T-18 import is byte-identical**: `git show 640242dd:recompiler/v2/decoder.py` and
  `…/decoder.rs` hash identically to `f970cbfb`'s (`2b7c8948…` / `390c44b5…`).
- `git apply --check` of `fd693964` **fails** against `f970cbfb` (its context is `b4e2e0a4`, 480
  upstream commits back), and re-applying it onto HEAD would rewrite 163/369/514/663 lines of fork
  work — which could *revive* the empty-stack continuation and drop our width-guard emission. So the
  "patch" is empty by construction and applying it would be a regression risk, not a win.

**What this changes:** the `$C3` width-continuation hole was NOT an upstream gap we were missing. Our
own ptrcall/width work is *distinct from and additional to* upstream: `1a72d846` (codegen default
arm), `51f6e6a8` + `21fd2a24` `cpu_width_guard_continue` (runtime continuation), `4407e93c`/`527da97c`
(guards) — mechanisms upstream main does not have at all. Keep the two shipped ptrcall tests as a
**tripwire**: if a future re-import loses the fix, they fail, so pin ≥ `cb75eae9`.

**The process lesson, and it is the point of keeping this entry:** a peer-survey claim about *our own
tree* ("upstream has the fix for our hole") is checkable in one command — `git merge-base
--is-ancestor` — and I ranked it top of the adopt-list without running it. Verify ancestry before
ranking a fix as "ours to take".

### A10. Upstream mechanisms our fork lacks — compare, then take what is better
From `02-65816-peers.md`, upstream also carries five mechanism families absent from our fork:
`dispatch_runtime` native-pointer dispatch (Super Metroid's WRAM-pointer object dispatch), idle-poll
replay (`interp_bridge_set_idle_poll`, upstream's answer to the mid-extent class), `ram_routine`
with `source_reads`/`source_graph`, **per-core execution counters** (including
`scpu_idle_replayed_cycles`), and a TITLE_BUILD/setup-pack/review-control release model.

Caveat before acting, and it is why this is *compare* rather than *adopt*: our tree already has an
idle-poll replay (`interp_bridge.c:2889-2997`, dissected in `docs/research/54` §1) and a
`tools/idle_poll_stats.py`, so "upstream has idle-poll replay" may be a naming difference rather
than a missing mechanism — read upstream's before believing the gap. The **per-core counters**
(`scpu_idle_replayed_cycles`) are the one that reads as genuinely additive to our accounting, since
we charge replayed laps from the interpreter's own sequence and have no separate idle-replay
counter to reconcile against.

### A11. Non-finding worth recording: nobody publishes a shared upstream-reports format
From `02-65816-peers.md`: only the (private) Metal Marines title carries
`docs/UPSTREAM_REPORTS.md`; no peer publishes a shared format. Several lead-list repos
(`Final-Fight-3-Recomp`, `MetalSoldSurface`) 404 under every spelling probed, and the "65816 C
compiler" lead is a phantom (consistent with `01` §3.2). So there is no external corpus to import —
our own `docs/research/` series is the artefact.

### A12. Emit a versioned `report.json` per generation, and gate on its diff
From `06-accuracy-scoring.md`: reccmp, objdiff and decomp.dev all publish a **per-entity,
size-weighted, machine-readable report** and gate CI on its **diff against a baseline** — and we
publish neither. Our `of` gate is execution-only and pass/fail; the report is what makes a
regression a *named, per-entity* thing ("new / broken / improved / regressed", ≤30 rows per class)
instead of a boolean.

Concrete shape for us: units = generated C files, items = `sub_BBAAAA`/blocks with (size, address,
score), emitted by the generator, which already knows node counts, sizes and addresses
(`port/src/gen/program_manifest.json`). Two repo rules ride along: **every report must carry the
program-manifest digest and the binary sha256 as unit metadata** (our standing build-identity trap),
and the first run must be **non-fatal when no baseline exists** (asmcmp's own CI comment).

objdiff's proto is arch-agnostic (`Report/Measures/ReportUnit/ReportItem{size,fuzzy_match_percent,
virtual_address}`) and accepts JSON, so the schema can be copied verbatim rather than invented.

### A13. Score by a sanitising penalty ladder, not by a text diff
From `06-accuracy-scoring.md`: reccmp's lesson is that **the sanitizer makes the number** — a textual
similarity metric against raw generated C would "score layout noise as error", because our generated
C keeps raw bank/absolute addresses in text. The transferable scorer is the **penalty ladder**
(imm 1 / register 5 / replace 60 / insert-or-delete 100, max = ops×100) from objdiff and asm-differ:
it yields `(score, max)` per function with no semantic matcher, and per-block byte sizes give the
size-weighting.

We already own the hard part — a 65816 disassembler inside the recompiler — so the first step is to
normalise our own generated blocks to `mnemonic + operand-class` (abs/imm/zp/rel/long, symbol name
where known, else a placeholder) and run the ladder against the ROM bytes at the block's address.

### A14. What is NOT reachable, recorded so nobody retries it
From `06-accuracy-scoring.md`: **reccmp is out** (PE/NE + PDB, capstone x86 only — reaching us needs
a new image model, debug-info source, disassembler backend and binding); **asm-differ is out** in
practice (it scores GNU objdump text through per-arch regex tables and binutils has no 65816 target
— only its *scoring logic* is worth copying); **objdiff is close but needs a 65816 `Arch` impl**,
and that is hard in a specific way — 65816 is variable-length with **mode-dependent** operand width
(M/X), so its `scan_instructions_internal` needs the live emulator mode, not just bytes. Our
generated objects **are** ELF, so objdiff's input and its diff/measure/report machinery need no
change. **decomp.dev has no arch dependency at all** — it consumes objdiff's report — so emitting a
valid `report.json` is enough for the *format*; **but report 04 found decomp.dev is now
sunsetting** (its index and new-project additions are disabled; its README-embedded badges for
Dr. Mario 64, Paper Mario and MM/OoT are the remaining evidence of the ecosystem). So copy the
format; the hub is not a destination (`[INFERENCE]`: registration itself was read from source, not
exercised). **splat does no scoring** — only known/unknown coverage ratios — so any
claim that it auto-scores matches is false.

### A15. Give every `[[func]]` a provenance schema with closed vocabularies
From `04-decomp-naming.md`: the peer projects all separate a **placeholder name** from a **human
name**, and MM/OoT state the rule we should adopt verbatim — *"better to be clear than short"*,
*"better to leave it unnamed than name it wrongly"*. Our `symbols.toml` records a name and nothing
about how it was earned, so a guess and a proven name look identical.

Adopt splat's attribute-list shape, in TOML so `tools/regen.sh` keeps parsing it: add `kind`
(splat's closed vocabulary `func|jtbl|jtbl_label|label|alabel`), `owner`, `how` (closed:
`vector|jump|table|capture|lle|manual`), `confidence` (`proven|indicated|tentative|placeholder`) and
`evidence` (a list of capture ids / config `file:line`). Two rules make it machine-checkable: an
**unknown vocabulary value is an error** (splat's `check_valid_type` behaviour), and
`confidence = "proven"` **requires** at least one `evidence` token. We already carry
`interrupt`/`entry_m`/`entry_x`, which are evidence-bearing — the gate should report it when they
**contradict** `how` (an `interrupt = true` entry cannot be `how = "jump"`). Add an allow-list, in
OoT's `IGNORE_NTST_1_2_SYMS_MISSING` style, for entries whose confidence is *known stale*.

### A16. A two-way name↔program audit, wired into `gen.lock`
From `04-decomp-naming.md`: adopt OoT's `check_disasm_metadata_unksyms.py` shape against our own
`port/gen.lock`. Recompute `symbols_toml_digest` via `tools/gen-lock.sh --print` (already
implemented) and compare; then **new**: for every `[[func]]` with `how ∈ {jump, table}` assert an
`exit_*`/entry fact exists in the generated overlay's manifest, and for every
`confidence = "placeholder"` assert the name matches `sub_<6 hex>` for its `addr`+`bank` (the regex
`tools/local_names.py` already uses). Report failures with OoT's sentence pattern — *"Were they
renamed and the generated program not regenerated? (or is the lock out of date?)"* — because that is
precisely the failure our own tree keeps producing.

Concrete first step, and it is cheap: extend `tools/gen-lock.sh --print` to emit
`symbol_names_digest` and `symbol_confidence_counts = proven:N/…/placeholder:N` next to the existing
`emit_counts`; `tools/gen-lock-check.sh` already tolerates new keys (reporting them as a `note`
until committed), so the schema can grow additively.

### A17. A rename ledger plus a committed score, instead of ad-hoc renames
From `04-decomp-naming.md`: adopt MM's `tools/namefixer.py` idiom — a committed `old → new` ledger
carrying a sanity check that refuses any key that also appears as a value, applied to `symbols.toml`
**and** the `note` text, plus an auto-fixer that renames `port/recomp/bankNN.cfg` blocks derived from
a renamed symbol. And adopt asm-differ's per-function triple
`{current_score, max_score, previous_score}` as the output of a co-sim wrapper, so *"this rename
changed nothing"* is a number rather than an assertion. For a project that regenerates names locally
(`tools/local_names.py apply`), the ledger is what keeps the strip/apply cycle auditable — and the
ledger alone is safe to commit (only the `sub_… → sub_…` identity, no ROM bytes, no GPL-derived
names).

### A18. Resolve unresolved indirects at runtime through a per-address function table
From `08-other-recomps-dbt.md`: ReXGlue (modern Xbox 360 PPC) and N64Recomp both keep a
**build-generated `guest_addr → host_fn` table** and consult it at runtime for indirect sites, so a
target the analyzer never reached stops being a compile-time dead end and becomes a runtime-resolvable
call. Our `indirect_dispatch <site> … targets:` model only allows a *statically enumerated* target
list, which is why an unreached target degrades to the interpreter.

Concrete first step: extend `indirect_dispatch` with a fallback slot per site that does a runtime
lookup into a generated table (ReXGlue indexes it as `(addr - code_base) * 2`; N64 uses a
`func_map`). This is squarely in reach: we already have the cfg tables and the `ptrcall`/`ptrtail`
machinery. It is the same idea as c9pk29's value-matched dispatch, generalised from "enumerate the
targets we saw" to "enumerate the targets we saw, then look up the rest".

### A19. Gap-fill + validate — measured, and it does NOT close our residual
From `08-other-recomps-dbt.md`, then **measured by `a19-gapfill-validate.md`**. ReXGlue's pipeline is
six ordered phases — Register → Scan → Discover → **Gap Fill** → Merge → **Validate** — and *any
direct branch into something that is not a function is a hard build error*. Our walker lives entirely
in `recompiler-rs/src/bin/analyze.rs` (there is **no** control-flow walk in `recompiler/v2/`, which is
emitter-only); the natural attach points are `load_inputs` (~355) + the successor-closure site (~1544)
for gap-fill, and between `analyze()` and `manifest_json` (~2054) for validate.

**The measurement changes the recommendation from the version I first wrote.** I claimed this was
"the highest-leverage single change against the mid-extent class". On the c9pk29 manifest it is not:
- **Zero demand gaps exist.** 0 of 73,266 `aot_exact` demands dangle; the 15 `lle_exact` targets that
  leave their extent are legal WRAM/mirror classes. Gap-fill (successor closure) therefore adds
  **0 nodes**.
- **The boot residual is not a discovery gap.** All 128 boot cost targets fall *inside* a node's span;
  124 of 128 lack a node of their own but 120 of those sit inside other nodes' bodies. They are entry
  rows, reached via `--gap-roots`, not gap-fill.
- Mechanic A (entries → roots) is the one with real work: **341 declared entries have no node at any
  width** (c0 119, c1 130, c2 4, c3 88); 0 of the 2,484 `emit=true` symbols do, and none is width
  fan-out.

So the honest split: **gap-fill removes places a gap can hide; it cannot close the 924 cycles.**
That residual (833 across six harness clusters + 91 across 17 PCs, all inside compiled spans) belongs
to the entry-handback/bridge path — see `57-resume-entry-and-snapshot-resume.md`.

**Adopt anyway, on A23's logic** (a generation-time hard error is the cheapest real safety win, needs
no measurement): the **validate** half. Error on a dangling `aot_exact` target, on an `lle_exact`
target that `target_is_code` accepts as code, and on a root materialised as non-`lle_only` with no exit
fact. Ship it default-off: 15 `lle_exact` rows already fire (13 legal, 2 dead calls to be declared
first), and **a blanket "empty root = error" would hit the reset entry itself** (`00FF00:M1X1` *has* a
declared exit set — the empty-list trait is not a defect signal). Gates unchanged: `of` is the judge
and it is an invariant of interpretation; `manifest_digest` moves, so `gen.lock` must be re-locked.
Registering the entry rows for the 341 entries is a separate, larger change.

### A20. SMC/RAM-execution: per-site write-watch, not per-page, and prove it with the exact `of` gate
From `08-other-recomps-dbt.md`: our WRAM-executed code is small and enumerable — ~32 compiled
`ram_routine` bodies and ~2,036 WRAM-executed sites (the `docs/research/23`/`24` census) — so the
QEMU-TCG page-invalidate design (`tb_invalidate_phys_range`, `tb_flush`) is the wrong granularity.
The right one is Dolphin/DTR's boundary taken **per site**: instrument only the RAM writes that can
actually touch the compiled-WRAM set, and route those to invalidate-and-interpret.

Our exact `of` co-sim gate is what makes this safe to try: a fallback that is ever silently *wrong*
shows up as an `of` mismatch rather than a quiet divergence. (jamulator is the same shape at 6502:
static coverage plus an IP-tagged interpreter fallback for what the AOT set cannot cover.)

### A21. Non-findings, recorded so nobody re-fetches them
From `08-other-recomps-dbt.md`: ReXGlue is the closest *live* sibling for dispatch/discovery and worth
reading in full; N64Recomp contributes authoritative-metadata-driven discovery and relocation-macro
overlays; QEMU TCG is the SMC reference; **Dolphin's DTR design page 403s on every fetch route**, so
its corroborating detail is `[INFERENCE]` in the report — do not cite it as read.

### A22. A per-instruction conformance corpus with a COMMITTED golden
From `a1-instr-corpus-design.md` (a full design; adopt is "implement it"): the gap is that we have no
per-instruction oracle — our gates are corpus-level `of` equality, which is a coarse and slow probe
for a codegen change. The design generates one case per `(opcode, mode, m, x, e)` cell from
`_OPCODES` plus hand-editable per-class vectors (`alu.json`, `shift.json`, …), runs a three-way
compare (AOT vs interpreter vs the normative expectation) and writes a **committed `golden.jsonl`**
plus `golden.sha256`, with each case carrying `status ∈ pass | known-divergent | illegal-e1 |
oracle-normative` and a `reason` for the divergent ones. Case ids are stable and sortable, so a
failure message names the cell. `tests/cpu_diff/` is deleted at cutover (no second copy).

What makes this adoptable rather than aspirational: it is the only thing in the wave that can turn a
codegen change into a **fast, per-instruction** verdict instead of a multi-hour corpus run — exactly
what a width/dispatch change needs. The two Python gates (cell-set closure vs `_OPCODES`; determinism
of the generated file and case ids) are the checkable part.

Two specifics worth carrying, because they are where the *existing* harness is weak rather than what
it lacks. First, the translator differential already exists — `external/snesrecomp/tests/cpu_diff/`
drives the real emitter over a synthetic bank and has found three genuine codegen bugs (ADC/SBC
ignoring BCD; `BIT #imm` setting N/V; `TDC`/`TSC` gating A on `m_flag`) — so the work is *hardening*,
not building, and the failure modes are proven real. Second, its **compare surface is narrower than
the state production actually maps**: it checks A, X, Y, S, D, DB, C, Z, V, N, Df, M, Xf but never
**I, PB, emulation, packed P, next-PC or cycles**, while `runner/src/snes/interp_bridge.c:561-575`
maps precisely those in production (`PB↔k`, `emulation↔e`, `I`, `cpu_mirrors_to_p`). It is also not
yet a gate (only a Windows/`mingw` `run.ps1` drives it), its expectations are per-run rather than
committed, and it is `e=0` only.

### A23. HLE as an opt-in tier over a live LLE oracle, with hard compile-time overrides
From `10-hle-practices.md`: psxrecomp makes HLE "an opt-in tier that always falls through to the
selected recompiled BIOS, so the LLE path stays load-bearing and remains the oracle every accuracy
check runs against", and N64Recomp's `patches.toml` gives per-function override with **hard
compile-time errors**. Both are shapes we can copy without changing what we build: our `force_lle`
pins are the same idea with the polarity reversed — an HLE/bridge path should **fall through** to
our AOT/LLE body so the oracle stays live, and a bad override should be a build error, not a silent
fallback. Also adopt gbarecomp's honesty mechanisms verbatim: a counter of what never ran natively
(`GBA_TRACE_INTERP`/`GBA_FUNC_TRACE`), a conformance number that counts *functions that agree*, and
**SKIP-never-PASS** — a data-dependent run whose input is absent reports `skipped` and exits 0, it
never reports PASS.

**The concrete first step, and it needs no measurement:** our own `external/snesrecomp/docs/HLE_FUNC.md`
§Pitfalls documents a **silent no-op when an `hle_func` row names the wrong replacement address**.
N64Recomp's answer is to validate every override entry against the symbol database at *generation
time* with a hard failure ("instead of silently failing to stub it out"), and its `strict_patch_mode`
goes further and **deletes the generated C** when a replacement is undeclared. A generation-time hard
error for `hle_func` rows is prototypable directly in the fork emitter, with the same shape as the
vocabulary checks in A15. That single change converts our documented silent failure into a build
error, and it is the cheapest real safety win the survey produced.

### A24. Wasm shipping: a CI perf gate, fixed memory, and a header-gated threads variant
From `09-perf-memory.md`: the shipped wasm needs (1) a **CI perf gate** — sha256 + byte size of the
`.wasm` plus a fixed headless frame-time microbenchmark on the same guest scene, failing above a
threshold, with a committed baseline JSON and a pinned emsdk (their `build_env.sh` pattern; our Node
reference is 10.09 ms/frame, browser target 12 ms/frame); (2) a **fixed-memory default**
(`-s INITIAL_HEAP=<measured>` with `ALLOW_MEMORY_GROWTH=0`) plus a separate `-O0 SAFE_HEAP=2
STACK_OVERFLOW_CHECK=2 ASSERTIONS=1` debug tier for CI only, so heap growth never lands in the
release path — our working set (WRAM + SRAM + state) fits comfortably under 16 MB, so the table
entry is easy; (3) a **threads-capable variant** off one source, selected at runtime on
`window.SharedArrayBuffer` with a warn-and-fallback, and a deploy-CI assertion that COOP/COEP headers
are actually present on our own site. Plus `-s WASM_BIGINT=1` (we keep 64-bit intermediate math) and
an opaque WebGL context (`alpha:false`) as cheap compositor hygiene.

### A25. Non-findings, recorded so nobody re-fetches them
From `10-hle-practices.md` and `09-perf-memory.md`: `wasm-git/snes9x` **is gone** (every ref 404,
including raw and archive) — the EmulatorJS snes9x fork is the substitute evidence, and `wasm-git`
as an org is not alive; `-sSAVER_MEMORY`/`-sMEMORY_BUGS` **do not exist** (0 hits in the Emscripten
settings reference and in every EmulatorJS/RetroArch makefile), so do not cite them; and the
`emscripten-runtime.html` doc page named in an earlier brief **does not exist today**. Also from
report 10: the `recomp-ai-rules` shared-policy repo referenced by psxrecomp's
`docs/HLE_EXECUTION.md` **does not exist** at any owner spelling probed (repo requests + GitHub repo
search) — recorded as a dead lead, and it was never cited as a source; and PCSX2/DuckStation HLE
documentation produced no verified fetch path within budget, so it is simply not claimed.

### A26. The sharing boundary: commit the map/ledger/style, never the ROM or the derived tree
From `04-decomp-naming.md` (final report, including its corrections): across MM, OoT, Paper Mario,
pokered/pokecrystal and drmario64, **everyone commits the symbol map, the rename ledger, the spec and
the style docs — and nobody commits the ROM, the extracted disassembly, the build tree or the
generated context.** pokered goes further and puts its *generated* `rgblink` `.sym`/`.map` on a
**separate branch**, and the N64 projects document *per-user* ignore extension
(`core.excludesFile`, `.git/info/exclude`) rather than editing the shared `.gitignore`.

That is the same shape our own `tools/local_names.py` strip/apply cycle already implements, and it is
the practical answer to the provenance/legality question: the artifact that is safe to publish is the
**identity** of a rename (a `sub_… → sub_…` ledger), not the bytes that motivated it — which is
exactly why the ledger in A17 is committable while the disassembly it came from is not.

Three corrections from the same report, recorded so the negative results are not re-derived:
**`gdk` is not splat's tool** (splat's only console script is `splat = "splat.__main__:splat_main"`;
GameCube/Wii routes to decomp-toolkit, whose CLI is `dtk` — and `Phi-Temple/gdk-splat`,
`Phi-Temple/gdk`, `ethteck/gdk` all 404); **no per-function YAML scoring schema exists in this scene**
(the `afunc` premise was dropped; the real artifacts are objdiff's `config.schema.json` and WIT
`symbol-display`, and asm-differ's `{current_score,max_score,previous_score}` JSON); and
**there is no shipped name↔address master table** in the biggest projects — MM/OoT enforce naming with
a rename ledger plus a metadata-drift gate, and OoT has no naming table at all (MM's
`docs/STYLE.md ## Naming` is the authority).

### A27. Three concrete gate changes: segment-parallel co-sim, canonicalise, gate outside the build graph
From `07-cosim-exactness-ci.md` (final consolidation, 752 lines). Ranked by value:

1. **`tools/cosim_segments.sh`** — a segment-parallel co-sim driver that loads a snapshot at the start
   of each segment so N pairs run  across the build hosts, turning the multi-hour full playthrough into
   minutes. It must carry **snapshot-version refusal** (a resume state whose program identity does not
   match is refused, not silently compared) — the same rule our 885k harness already lives by, made
   explicit in the tool.
2. **Canonicalise non-semantic variance before comparing, and refuse a resume-state mismatch on
   program identity.** This is the generalisation of our own build-identity trap: compare after
   normalising what cannot matter, and fail loudly on what can.
3. **A CI-visible whole-artifact + metric gate that sits OUTSIDE the build graph** — so a correct
   build that regresses a number still fails, which the existing pipeline shape cannot express.

Also noted by the lane and recorded here: the `SegmentParallelismPattern` sub-lane **hit its
200-request budget before writing its file**; its findings were integrated into the report's §II.B/§II.D
from its transcript, so nothing is lost — but a 200-request budget is a real ceiling on a lane asked
to do both a deep survey and a write-up.

### A28. Gate on a committed ROM/build manifest, not on a human README table
From `05-provenance-legality.md`: **every** surveyed decomp commits ROM *identity* (hashes) and never
bytes — but none of them relies on a hand-maintained table being updated. We should mirror that
machine-checkably: a committed `port/recomp/rom_manifest.txt` with `sha256 <value> <role>` lines for
the FF3 US v1.1 image, the +512-header variant, each corpus save and the current
`program_manifest.json` digest, and `check-no-rom.sh` extended to assert the manifest exists and that
(when a ROM path is supplied) the hashes match.

### A29. Move the name rule from "shape" to "origin", and require an evidence line
From `05-provenance-legality.md`: **our `sub_*`-only rule is the one place we are stricter than any
surveyed project** — none of MM/OoT/pokered/papermario/sotn/SM64 requires address-only names; they
permit human names and police their *justification*. The generalisable rule is SM64's, applied to
names instead of bytes: **provenance, not shape, is the boundary.**

So allow `sub_*`, `I_*` **and** human names, but only when the name carries an evidence line
(`symbols.toml` gains `evidence = "…"`, or a `docs/naming.md` registry: address, name, one-line
observation, rejected alternatives). The gate fails a human name with no evidence line, and fails any
name equal to a string in the local GPL-disassembly vocabulary (`tools/local_names.py` holds that list
outside git). This is the same "proven"⇒"evidence required" rule as A15, expressed at the gate.

### A30. Mirror SM64's binary allow-list with a provenance header
From `05-provenance-legality.md`: SM64's `.gitignore` is provenance-keyed with a human-authored
negation exception (`!…*custom*…`). Adopt the same shape: keep blocking ROM/dump patterns, and for
root-level `*.bin/*.bmp/*.jsonl/*.tsv` allow only paths under `docs/`/`port/data/` that carry a
`# provenance:` header line — with the machine check that a tracked non-source file whose header is
absent, or whose sha256 differs from the manifest entry, is rejected.

### A31. The binding policy text, ready to adopt
From `05-provenance-legality.md`, for `docs/POLICY-provenance.md` — verbatim: *a commit may add only
(a) human-authored source and (b) metadata whose every byte is derivable from committed source; ROM
images and any byte-for-byte ROM-derived artifact (frames, VRAM/WRAM/CGRAM/OAM/SRAM dumps, extracted
assets, traces, APU/DMA logs, disassembly listings) are build outputs from the local ROM and must
never be tracked, in any branch or tag; committed identifiers for guest code are only address-derived
(`sub_<address>`, `I_*` vectors) or human-coined names that carry, in the same commit, an evidence
line naming the observable ROM/trace behaviour that grounds the name.* Also recorded: risk in this
scene concentrates on **committed bytes and DRM/circumvention** (the Yuzu takedown), never on text
metadata — which is the same boundary as A26 from the naming side. Caveat carried from the report:
its author is not a lawyer, and the canonical `READMElegal` text and the Yuzu settlement figures
could not be verified from this box (raw-path probes 404'd and every code-search route was
unavailable), so those specific items are `[INFERENCE]`.

### A32. Give the wasm artifact a content-addressed name, and publish a versions root
From the `09-*` set (`09-wasm-shipping.md` #1, `09-recomp-to-wasm-attempts.md` #1,
`09-recompiled-wasm-ports.md` #1, `09-static-hosting-caching.md` #1/#2): we already pin a **core
fingerprint** in CI, but the *shipped* artifact is still served under a stable name, which is the bug
class we have already hit on the CDN (same name, different bytes). Name it by content —
`sim.<sha8>.wasm`, with `.gz`/`.br` siblings and `Vary: Accept-Encoding` — serve it
`Cache-Control: public, max-age=31536000, immutable`, record `wasmSize/wasmGzSize/wasmBrSize` in the
manifest, and pin `EMSDK_VERSION` (hash-verified) so a rebuild is identical.

Then the part we genuinely lack: publish **per-build content-addressed roots** plus a
`versions.json` at the hosting root (`{"versions": {"<fingerprint>": "<fingerprint>/", …}, "aliases":
{"latest": …}}`, mirroring `cdn.emulatorjs.org/versions.json`), and have the deploy **move** the alias
rather than overwrite it — so every historical build stays fetchable and any client can name which
build it is running. Add the cheap self-check: emit `version.json` (fingerprint, program-manifest
digest, emsdk revision, git sha) and `console.warn` when a caller's fingerprint differs.

### A33. Fixed memory, a header-gated threads variant, and one main-loop owner
From `09-wasm-shipping.md` #2/#3, `09-perf-memory.md` #2, `09-audio-input-storage.md` #1/#3: pin
`-sINITIAL_MEMORY=<measured>` with `ALLOW_MEMORY_GROWTH=0` for release and keep an
`-O0 SAFE_HEAP=2 ASSERTIONS=1` debug tier for CI; build a second `-pthread -s PTHREAD_POOL_SIZE=N`
variant selected at runtime on `window.SharedArrayBuffer`, shipping `coi_serviceworker.js` so a
GitHub-Pages-style host can still thread; keep **audio off the page thread by construction** —
an AudioWorklet reading a shared ring, pulled per frame with ~90 ms of queued audio, not threaded SDL
audio and not Asyncify. Finally, **one owner for the main loop**: JS owns start/pause/exit
(`Emscripten` main-loop API), with the display-synced build using `EM_TIMING_RAF` and a
vsync-independent timing mode for the test harness — and audit every busy-poll (frame waits, IRQ waits)
for a yield, which is the rule that bit GoldenEye.

### A34. Publish provenance, licences, and corresponding source alongside the wasm
From `09-retro-web-patterns.md` #1, `09-legal-rom-patterns.md` #1/#2/#3,
`09-static-hosting-caching.md` #3: emit `provenance.json` (upstream repo URL, commit sha, explicit
source list, patch set with a per-patch applied check, emsdk tag, program-manifest digest, sha256 of
wasm and glue) beside the pinned fingerprint; copy each bundled upstream licence verbatim into
`licenses/<core>-LICENSE.txt` with a `licenses.json` index; add a `CORRESPONDING-SOURCE.md` page
linking the public repo and commit the artifact was built from (the GPL FAQ's "just as easy to access
as the object code"); and publish `supportedHashes.json` of accepted ROM hashes with a local-only
intake contract (`roms/README.md`'s "read locally, never uploaded" plus `.gitignore` coverage).

This is A26/A28/A31 rendered for the web deploy: **identity and provenance are publishable, bytes are
not.** It also notes the one legal split that matters — if anything linked is snes9x-derived, its
"personal use only / non-commercial" text applies.

### A35. Key saves and states by content, and make them exportable
From `09-retro-web-patterns.md` #2 and `09-audio-input-storage.md` #2: derive the save namespace from
the ROM's own sha256 via an accepted-hash table, persist per-game in IndexedDB with **separate** save
and state stores, flush on the documented schedule (every ~15 s, on pause, on page-hide, on destroy),
request durable storage (`navigator.storage.persist()`), and expose `exportUserdata()`/`importUserdata()`
as a zip. Refuse boot with a named reason on an unknown hash rather than reusing the wrong namespace —
a renamed or re-headered ROM must not inherit another ROM's saves.

### A36. An in-browser determinism gate, and a check/rewrite layer over the generated C
From `09-recompiled-wasm-ports.md` #2/#3, and the two most valuable items in the whole `09` set:
1. **A deterministic build flag + frame-hash gate.** Route every guest-visible clock and
   thread-schedule point through one virtual clock, add a hash log of WRAM+SRAM per presented frame,
   then a script that replays the same input twice headless in wasm and diffs — **with a negative
   control that proves the comparison can see a difference**. Start with 2-3 story saves over a few
   thousand frames, not the 885k. That is our exact `of` co-sim gate's equivalent in the browser.
2. **A post-generation check/rewrite pass** (`tools/recomp/cfix/`): a `--check` mode asserting
   structural invariants (our emit-count gate generalised: no `exit_*` label without an exit fact, no
   continuation block that fails to reach a `return`), an optional rewrite pass that refuses the whole
   tree if any assumption is violated, and a per-pass env kill-switch. Any SIMD candidate gets
   benchmarked only behind a byte-exact verify mode.

### A37. Three gate hardenings from the accuracy survey (report 06, final)
From `06-accuracy-scoring.md` §4. The framing finding first: **exactly one published native-vs-interpreted
number exists anywhere** in the scene (gbarecomp's `[GBA-NATIVE-SHARE]` exit line, in guest
*instructions*, with `n/a` on an empty denominator), stated as an explicit negative for
N64Recomp/Zelda64/Xenon/Xenia/PCSX2/Dolphin/Mesen2/bsnes/ares — so our 833-cycle figure would be the
first of its kind, and there is no prior art to calibrate it against. Three concrete adoptions:

1. **`n/a` as a legal value for our share.** gbarecomp emits no share when a domain lacks accounting
   or the denominator is empty, and `unmeasured` absent a comparable denominator; psxrecomp does the
   same for new placements. Our residual always resolves to a percentage; a `share: n/a` verdict that
   *names which domain lacks accounting* turns an unbounded number into a claim with a precondition —
   the same reason the corpus gate enforces all-N rather than a count.
2. **An injected-fault positive control on the co-sim** (gbarecomp's Gate 3). We have no equivalent.
   XOR one byte / one PC into one side at checkpoint K, assert the harness halts at ≈K and names the
   subsystem from the sub-hash, and assert each compared sub-hash parsed non-null. Their reason:
   it is "the ONLY gate that catches a silently-blind coordinator". With our `{cpu,ram,ppu,dma,cart}`
   split it costs minutes, and it retires the exact class we already hit once — both sides replaying
   nothing and producing a convincing meaningless PASS (the relative-input-path bug).
3. **Per-PC exit coverage dump as the residual's canonical form**, replacing the frame-range-keyed
   cluster view: `(PC, count)` with identity dedup and a flush on abort, so per-segment harness
   entries and per-PC totals stay separate artifacts. The per-PC counts already exist in the capture's
   `observed_hits`; what is missing is gbarecomp's miss → reviewed-proposal → next-build loop between
   a capture and a cfg change.

   **Status 2026-12-11: already implemented — do not build a second tool.** `tools/playthrough_frontier.py`
   `scan_capture_tree()` already aggregates exactly this: `per_pc[pc] = [interpreted_instructions,
   guest_cycles, {capture paths}]`, keyed on `costs[].target_pc24`, with identity dedup as the path set,
   `checkpoint_complete` skipping incomplete captures, and `dropped_cost_samples` reported rather than
   hidden. The canonical form therefore exists; the only part of item 3 still genuinely absent is
   *labelling* which per-PC cost is harness-entry-shaped (a segment's own boot/resume) versus
   steady-state, which is what the 2026-12-11 c9pk29p12 write-up had to do by hand per segment. That is
   a labelling addition to an existing tool, not a new dump.

Non-findings, recorded so nobody re-fetches them: Xenia's 164 hand-authored `.s` annotation files are
**PPC-only** and no 65816 conformance corpus exists, so our corpus generator must own its expectations
(consistent with A22); and Zelda64Recomp's `DXC_CHECKSUM` gate covers an external compiler binary in
1 of 5 jobs with no digest of generated output — our (fork SHA, emit-recipe digest, generated-program
digest) triple in `port/gen.lock` already exceeds it.

---

## Adopt — design confirmation (no code change)

### C1. Our identity triple is the right primitive
`07-soh-harness.md` §N64Recomp: Zelda64Recomp CI pins an exact `N64RECOMP_COMMIT` and checks a
`DXC_CHECKSUM` with `sha256sum --status -c` so the toolchain is reproducible — the closest
analogue of our `gen.lock` `(fork SHA, recipe digest, generated-program digest)` triple. Ours is
strictly stronger (it adds the artifact digest). No change; cite the peer when explaining `gen.lock`.

### C2. Nobody segment-parallelises the differential
`07-soh-harness.md` closing line: SoH/N64Recomp/Zelda64Recomp have **zero** differential runs;
gbarecomp's oracle diff is single-window serial; "our in-repo segment-parallel plan (true
cross-execution-model pair with per-window saved-state runs) is ahead of what any of these ship."
So the plan in `07-cosim-exactness-ci.md` §7 is not catching up — it is ahead.

---

## Non-findings (recorded so they are not re-chased)

- **Ship of Harkinian has no automated test suite at all** (`07-soh-harness.md` §2, quoting its
  own `AGENTS.md`). Verification is manual in-game plus a ROM-hash allow-list at extraction and
  at `.o2r` load. Nothing to adopt; the ROM-hash gate we already exceed.
- **N64Recomp/Zelda64Recomp assume correctness from a literal 1:1 translation** and never
  re-verify it. No oracle compare anywhere in that lineage.
- **Dolphin/PCSX2** (per `07-cosim-exactness-ci.md` §7) do same-build record-and-playback
  repeatability, not differential equivalence — our Gate-1/2 A-vs-A / B-vs-B pattern, already in use.

---

## Parked with reason

- **P1. Segment-parallel co-sim driver** (`tools/cosim_segments.sh`, `07-cosim-exactness-ci.md` §7
  item 1): the pieces now exist (`--a-load-state`/`--b-load-state`, ruler-keyed stitching,
  `SNESRECOMP_SAVE_ROOT`), and the objection that blocked the earlier `cosim_segments.py` is gone.
  Parked because the realised win is bounded by per-checkpoint contention on this box, roughly
  tripling checkpoint wall time at full worker count (see
  `32-segmented-cosim-parallel.md`), and the current gate already passes — this is a *cost* optimisation
  for the co-sim gate, not a correctness gap. Revisit if a co-sim gate starts costing hours again.
- **P2. Move cheap corpus gates ahead of the expensive co-sim** (`07-cosim-exactness-ci.md` §7
  item 3): already true in the residual-gates fleet ordering; no change.
- **P3. Re-baseline the headline number** to quote the 885k figure with its harness shape (one
  cold boot + seven state-load resumes). Parked: the honest number is the one the gate prints,
  and re-baselining without the reset-entry/resume fix would just relabel the same work.

---

## Per-report index

| # | Report | Verdict |
|---|---|---|
| 01 | `01-n64recomp-lineage.md` | Lineage map; gbarecomp is the sibling with fallback+promotion; no wasm anywhere. |
| 02 | `02-65816-peers.md` | Upstream snesrecomp is 139 ahead; idle-poll/counters/release model. **CORRECTED at the head of the report:** its "#162/#172 IS our bankc3 hole" claim is false — #162 is an issue, #172 is the fix, and we already carry it (A9, closed). |
| 03 | `03-auto-name-recovery.md` | Ghidra BSim / Diaphora / capa / angr / FID / FLIRT: evidence stores, two-axis confidence, review-first apply, refuse-on-collision. Anchors A6–A8. |
| 04 | `04-decomp-naming.md` | MM/OoT/SM64/splat/pokered/asm-differ naming discipline: a provenance schema on every `[[func]]`, a name↔program audit in `gen.lock`, a rename ledger. Anchors A15–A17. Also: decomp.dev is sunsetting. |
| 06 | `06-accuracy-scoring.md` | reccmp/objdiff/asm-differ/decomp.dev/splat: a per-entity report + baseline diff + the 1/5/60/100 penalty ladder; 65816 needs an objdiff `Arch` impl. Anchors A12–A14. |
| 08 | `08-other-recomps-dbt.md` | ReXGlue/N64Recomp/QEMU-TCG/jamulator/Dolphin-DTR: runtime per-address function table, a discover→gap-fill→validate fixed point with a hard error, per-site SMC write-watch. Anchors A18–A21. |
| 09 | `09-perf-memory.md` | EmulatorJS/emscripten: a wasm perf gate, fixed-memory default + a debug tier, a SharedArrayBuffer-gated threads variant, `WASM_BIGINT`. Anchors A24–A25. |
| 09 set | `09-wasm-shipping.md` + 9 siblings | The wasm-shipping survey: `09-recomp-to-wasm-attempts`, `09-recompiled-wasm-ports`, `09-browser-game-recomp`, `09-retro-web-patterns`, `09-ruffle-deploy-patterns`, `09-static-hosting-caching`, `09-legal-rom-patterns`, `09-audio-input-storage`, `09-perf-memory`. Read (adopt-first extracted); anchors A32–A36. `09-ruffle-deploy-patterns.md` is 889 lines and subsumes the seal-file idea in A34. |
| 10 | `10-hle-practices.md` | N64Recomp/psxrecomp/gbarecomp HLE: exclusion tables, `patches.toml` hard compile errors, HLE falling through to a live LLE oracle, SKIP-never-PASS. Anchors A23, A25. |
| A1 | `a1-instr-corpus-design.md` | Per-instruction conformance corpus: `gen_cases.py` + `conformance.c` + a COMMITTED `golden.jsonl` with per-case status, three-way compare. Anchor A22. |
| A9 | `a9-upstream-162-172.md` | **CLOSED — nothing to cherry-pick.** #162 is an issue; #172 is the fix; it is an ancestor of our HEAD; the T-18 import is byte-identical; re-applying the patch would rewrite hundreds of fork lines and risk a regression. See A9. |
| A19 | `a19-gapfill-validate.md` | **Measured result for report 08's discover→gap-fill→validate:** zero dangling `aot_exact` demands of 73,266, so gap-fill adds 0 nodes and cannot close the residual (it is the bridge's); validate is still worth shipping default-off (A23's logic). 341 declared entries have no node. See A19. |
| 07 | `07-cosim-exactness-ci.md` | Final consolidation (752 lines): SoH/N64Recomp, decomp match-CI, emulator determinism (Dolphin/PCSX2/libretro), lockstep harnesses. Ranked: segment-parallel co-sim driver with snapshot-version refusal; canonicalise non-semantic variance + refuse resume-state mismatch on program identity; a whole-artifact + metric gate outside the build graph. Anchor A27. |
| 07b | `07-soh-harness.md` | External survey for the same lane: SoH (none), N64Recomp (none), Xenia (per-instruction corpus), gbarecomp (lockstep + oracle + SKIP posture). |
| 05 | `05-provenance-legality.md` | SM64/OoT/MM/pokecrystal/papermario/sotn/decompedia/Wikipedia: everyone commits ROM *identity*, never bytes; risk is in committed bytes + DRM, never text metadata; our `sub_*`-only rule is the strictest in the scene. Anchors A28–A31. |
