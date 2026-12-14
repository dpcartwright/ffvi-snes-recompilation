## 2. Gap Fill: what to add, where, and the per-bank quantification
Two mechanisms, both in the analyzer:

**Mechanic A (fork, default-off) — declared entries are roots.** `BankCfg.entries` are only roots when
`--all-cfg-roots`/`--cfg-roots` (analyze.rs:363-372), so today **341 declared `func` entries across
`port/recomp/bank*.cfg` have no node at any width**: c0 **119**, c1 **130**, c2 **4**, c3 **88**, c5/d4/e5/
00/ee **0**. They are declared but never entered because no demand reaches them and they are not roots.
None is a width fan-out miss (checked: no declared `entry_m/entry_x` is absent at its own width while the
PC exists at another), and none of the 2,484 `emit = true` symbols in `symbols.toml` is missing a node —
they are already all emitted/analyzed at their declared width. The quantification is therefore:
**gap-fill adds 341 analysis roots, and all 341 must materialize as `aot_eligible` nodes** (validated
by the 0-fault baseline in §4/§7; `emit` is `true:2484` and stays, so what changes is *reachability*:
these entries get dispatch rows and their bodies compile instead of being interpreted). The flag rides on
the existing `--cfg-roots` plumbing (`regen.sh --cfg-roots`, default off; `sdk_generate.py:127`,
`v2_emit.py:468 all_cfg_roots=args.cfg_roots`), so the patch is small.

**Mechanic B (fork, new) — graph successor-closure.** The boot/resume clusters (above) are not reachable
from `cfg` entries: the PCs are *executed* (cost rows) but no demand names them. A new closure pass would
seed, from each decoded node graph, any **jump-table successor or graph edge** whose target lies outside
the node — exactly the mechanism `discover_helpers` (analyze.rs:1542-1547) already uses for dispatch
helpers (seed, clear cache, re-round). On the boot range this *cannot* seed the 120 gap PCs as nodes:
they are inside other functions' spans and are not graph edges either (they are table *values* or
re-entry points). Mechanic B's real use: a jump-table target that is a *real* second entry (a second arm
whose code is shared) — a `JML` table arm that the decoder walks through a shared `JMP` chain. On our
tree this class is **0**: all 15 non-node demand targets are the LLE classes above. So Mechanic B is
defensible but empty on this ROM; I would still ship it (with `entry_closure` flag, default off) so a
future game with real shared-tail tables is covered — it is 20 lines mirroring `discover_helpers`.

The boot-cluster 120 is not a gap-fill target at all: it is **entry-row** territory (a PC with no
*dispatch row*), i.e. §3/§5's `missing_entry` + the `--gap-roots` pass; it belongs to the same pass as A
(one regeneration: `--gap-roots` + entries+roots), not to successor-closure.

**What A does NOT do (risk to state now):** `--cfg-roots` on this tree will likely move `of` (the
40,302,065,620-cycle ruler) and can change *which* variant of a node is emitted (entry-muxing at
`build_emission_entries`, program_emit.py ~703-770). Treat every gap-add like the c9pk29 pins: cfg-only,
0-fault validate first, then corpus + 885k.

## 3. Validate: hard build error for an uncloseable direct branch
Enumeration (the only inputs that exist at validate time): for every node, every `aot_exact` demand →
target must be a node (present in `nodes`); for every `lle_exact` demand with a target → `!target_is_code`
(mirror-aware: `cpu_dispatch_pc_matches`, `cpu_state.c:1181`, the alias `pc24^0x800000`). Today: **0
`aot_exact` demands fail**, so a validate pass fires **0 times on `aot_exact`** and **15 times on
`lle_exact`** (13 already-legal WRAM/mirror exits + 2 real `$104CFA`/`$2120E0` calls the game never takes;
`detail: ""` marks them). The useful extension, see §3b: validate the *entry* set.

## 4. The patch (ready to apply; fork = `external/snesrecomp`, pin 21fd2a24)
Hunk 1 — gap-fill as closure over declared entries + successor edges (analyze.rs:355-360 and 1544):
```
--- a/recompiler-rs/src/bin/analyze.rs
+++ b/recompiler-rs/src/bin/analyze.rs
@@ load_inputs: cfg entries seed gap roots when enabled
         for entry in &cfg.entries {
             let pc24 = (bank << 16) | (entry.start & 0xFFFF);
             entries.entry(pc24).or_insert_with(|| entry.clone());
+            // Gap Fill (Mechanic A): a declared `func` entry is an analysis seed even
+            // when no demand reaches it; without it a direct branch into it is LLE and
+            // the missing body is invisible in the build.
+            if gap_roots {
+                roots.insert(VariantKey::new(pc24, entry.entry_m, entry.entry_x));
+            }
             if all_cfg_roots {
@@ analyze loop, after the discover_helpers block (1542-1552): entry-closure over decoded successors
+            // Gap Fill (Mechanic B): a jump-table arm whose target is not the node's
+            // entry (and is neither inside the node nor demanded) is a real entry the
+            // guest can reach without any caller declaring it. Seed it and re-round,
+            // exactly as discover_helpers does for dispatch helpers.
+            if entry_closure {
+                let mut added = false;
+                for succ in graph.entry_successors() { // successors of the node entry
+                    let key = VariantKey::new(succ.pc & 0xFFFFFF, succ.m, succ.x);
+                    if !nodes.contains_key(&key) && !pending.contains(&key) {
+                        pending.insert(key);
+                        added = true;
+                    }
+                }
+                if added {
+                    cache = DecodeCache::new();
+                    summary_cache.clear();
+                    continue;
+                }
+            }
```
(`gap_roots`/`entry_closure`: two new `Inputs` bools + `--gap-roots`/`--entry-closure` flags in `main`
beside `--all-cfg-roots` (analyze.rs ~2030), threaded `v2_emit.py`→`v2_analyze.build_manifest_native`→
`v2_emit.py:466` as new optional args; the recipe already whitelists `cfg_roots`-style keys in
`generation_recipe.py:105`/`122`, so both are added to `EMIT_SWITCHES`-adjacent *analysis* digests —
`analysis_input_digest` at v2_emit.py ~108-140 gains the two booleans. `graph.entry_successors()` is a
10-line helper on `FunctionDecodeGraph` returning the successors of `entry` minus its own PC; place it in
`decoder.rs` next to `insns()`.)

Hunk 2 — Validate after `analyze()` returns, before `manifest_json` (analyze.rs:2054-2056):
```
@@ main: validate before publishing the manifest
     let (nodes, exact, sets, helpers, inline_args) =
         analyze(&inputs, &rom, max_insns, max_nodes).expect("native analysis");
+    if validate {
+        let mut faults = Vec::new();
+        for key in &inputs.roots {
+            let Some(node) = nodes.get(key) else { continue };
+            if node.disposition != "lle_only"
+                && !exact.contains_key(&(key.pc24, key.m, key.x))
+                && !sets.contains_key(&(key.pc24, key.m, key.x)) {
+                faults.push(format!(
+                    "root {} has no exit fact (emitted body has no proven return width)",
+                    key.manifest_key()));
+            }
+        }
+        for (key, node) in nodes {
+            for edge in &node.demands {
+                let Some(target) = edge.target else { continue };
+                match edge.resolution {
+                    "aot_exact" if !nodes.contains_key(&target) => faults.push(format!(
+                        "{}: {} ${:06X} -> ${} is neither compiled nor declared",
+                        key.manifest_key(), edge.kind, edge.site_pc24, target.manifest_key())),
+                    "lle_exact" if target_is_code(target, &inputs, &rom, mapping) => faults.push(format!(
+                        "{}: {} ${:06X} -> ${} stays interpreted but is a code address",
+                        key.manifest_key(), edge.kind, edge.site_pc24, target.manifest_key())),
+                    _ => {}
+                }
+            }
+        }
+        if !faults.is_empty() {
+            for f in faults.iter().take(64) { eprintln!("{f}"); }
+            return Err(format!("program validation failed: {} fault(s)", faults.len()));
+        }
+    }
     let manifest = manifest_json(&inputs, &nodes, &exact, &sets, &helpers, &inline_args);
```
**Default off (`--validate`) until the 15 `lle_exact` "fires" are retired**, because on this tree they are
real: 13 are the WRAM mirror + `$001500`-class exits `target_is_code` cannot see through, and 2 are dead
calls (`$104CFA`/`$2120E0` are outside the ROM image, i.e. `!is_rom_address`, so the strict arm doesn't
even fire). Ship `--validate` opt-in; once a follow-up adds `force_lle`/`exclude_ranges` for the two
$104CFA/$2120E0 sites (or narrows the `lle_exact` clause to `is_rom_address` targets), flip the default.

The third hunk is the test (see §7): a unit test in `analyze.rs` (synthetic HiROM: a 2-instruction entry
with an `RTL`; a second entry; a jump table whose target is not a node) asserting (a) `--gap-roots` turns a
`func`-declared PC into a node, (b) `--gap-roots`+`--entry-closure` adds no spurious node when the graph
already covers everything (the c9pk29 baseline shape), (c) `--validate` with a hand-crafted dangling
`aot_exact` demand (write a temp manifest + feed `--roots-file` mismatch) errors with the message above,
and (d) a root with no exit fact and `disposition != lle_only` fires the first message. Plus the existing
`tools/gen-lock-check.sh` must stay green on the control tree.

## 5. Risk to the gates, and what stops regression
- **Data-as-code:** gap-fill over successors only reads `successors` the decoder already walked (jump
  targets in-graph, in ROM windows) — it never speculatively decodes bytes. `target_is_code` (611-638:
  `force_lle`/`is_rom_address`/`data_regions`/`exclude_ranges`) plus `authority_bytes`/`authority_data` keep
  declared data out; BRK-poison and `stop_on_unknown_callee_exit` still demote misdecoded candidates to
  `lle_only`, never poison a caller. **The dangerous residual is a jump-table *misread* that extends a node
  extent over data**; `tools/rom-gap-ledger.py` already owns that class. **Caveat for you:** with the
  c9pk29 manifest, its `--check` FAILS self-tests today — mapped bytes 284,122/87 vs control 268,825/96
  (manifest drifted under the published control) — and `--cov build/levers/cap885-c9pk28s18` says
  `executed-unattributed 0` because its 186 target-PC rows are `instruction` cost rows (the ledger buckets
  `transfer` step-PCs only). Re-pin the control or it cannot be our gate.
- **Corpus `of` / 885k `of` (x86+arm64):** gap-fill changes which code is compiled — a *semantic* change.
  `gen.lock` `manifest_digest` moves (expected; `tools/gen-lock-check.sh` must pass after a re-lock). The
  story corpus (27 / 15 / 15 on the build hosts that run it) and 885k `of=40302065620` equality are the only judges;
  `emit_mode` stays `true:2484`; `--aot-resume` (generate.toml:11-13) gives every compiled instruction a
  resume entry, so adding nodes cannot create a new resume hazard. Arm64 runs on the other build hosts with the same cfg.
- **LLE-purity for co-sim:** gap-fill must stay add-only over analysis; `tools/cosim.sh`'s `--ref lle`
  never gets gap roots, so AOT-side additions are provable by `of` equality, not trust.
- **Entry-row risk (boot/resume cluster):** 510 cycles of cold boot + 403 cycles of resume live at PCs
  with no *dispatch row* inside compiled spans. That is `--gap-roots`' job for the 124/128 without nodes,
  but for `C00000/8/B/15` (4 nodes *with* rows that still ran interpreted) the fix is not gap-fill at
  all — it is `--aot-resume`/`cpu_take_aot_resume` (entry-handback territory, owned by the sibling agent)
  and/or `region_paced`/`instruction_blocks` (generate.toml:7-12) which the port already has. Gap-fill
  cannot be credited with those 10 cycles.

## 6. Should a root with an empty `exit_mode_set` be an error? — No, but a *materialized* root must have one
As stated, no — see §1/Correction 3: 635 nodes / 253 roots carry no exit fact and would be a wall of false
positives; `00FF00:M1X1` (the reset root) *has* a declared set and must not be broken. The defensible rule
is narrower and *does* bite: **any root that is materialized as an AOT body must carry an exit fact** —
its `disposition != lle_only` means the emitter compiled a body. On today's manifest that fires on
exactly the **30 aot_eligible roots without an exit fact** (9 single-insn + 21 multi-insn-with-empty-
reasons). Two notes: (a) the 21 multi-insn ones have *empty* `reasons`, i.e. the solver never even
reached `truncated_call_continuation` for them — an emitted body for them is a proof gap, not a known
limit; (b) for the 9 single-insn ones, single-instruction AOT bodies are fine (a `RTL`/`RTS` single body
is legitimate AOT), so *for those* the fault may be the *root claim* itself — e.g. `00FF10`/`00FF14` (the
NMI trampoline rows) look like they were marked `emit=true` as vector entries but are `lle_only` by
design. So the *checkable* statement is: `--validate` (hunk 2) flags all 30 with one message each; the
operator decides per family whether the body or the root is wrong. A blanket "no-exit root = error" would
instead have to explain 253 cases including the reset root, which is wrong.

## 7. Sequencing, quantified (all figures from the on-disk c9pk29 manifest 473c59f4 + cfg; verified)
**Order the passes** — do not run them in one regeneration:
1. **gap-fill** (adds 341 declared-entry roots; all must become `aot_eligible` nodes — Validate's 0-fault
   baseline). The 120 boot-gap PCs are not nodes and, by Mechanic A's rule, *not* a gap-fill target
   either (they have no `func` line); they need `--gap-roots` + the entry-row bridge.
2. **validate** as a gate, then assert it stays 0-fault after gap fill.
3. **promote** by proving exits first: of the 30 flagged roots, 21 multi-insn (empty reasons) must get
   exit facts (`exit_mx_at`/`exit_mx_set` candidates or an analyzer proof fix) before they become safe to
   emit; the 9 single-insn ones need a `force_lle`/`entry` decision, not an exit fact.

`--gap-roots` on this tree: 341 new roots (119 c0 / 130 c1 / 4 c2 / 88 c3; 0 elsewhere). Mechanic B on
this tree: **0** additional nodes (0 dangling demands; all 15 non-node targets are the LLE classes).

## 8. Risk to the gates, restated short
The `of`-equality gate is *semantic*, so any `of` change is a bug unless it is an `emit_mode`/
`aot_resume` knob change; a corpus `of` delta after gap-fill means gap-fill compiled a body whose
behavior diverges from the interpreter — which is exactly what `--validate` + the corpus gate are for.
`gen.lock`'s `manifest_digest` will move on every gap-fill regen; the lock check is not the risk,
the `of` equality is.

## 9. Bottom line
The walker is `recompiler-rs/src/bin/analyze.rs` (`analyze()` 1349, fixed `1..=128`); gap fill attaches
where entries become roots (load_inputs 355-360) and at successor-closure (analyze 1544); Validate
attaches between `analyze()` and `manifest_json` (2054-2056). On our tree today Validate fires **0× on
`aot_exact`** (0 of 73,266 dangle) and **15× on `lle_exact`** (13 legal + 2 to declare; default it off
until then). Gap-fill's value is **entry rows for 341 declared entries** (of which 124/128 boot-PC PCs
need only the flag; 120 are inside compiled spans and need the bridge peer) — NOT new code discovery
(the walker already finds everything; 0 of 73,266 demands dangle). Empty-exit is only a per-family fault.
The 924-cycle residual belongs to the harness entry path (6 clusters = 833, plus 91 on 17 PCs) —
entry-handback/bridge territory — and gap fill cannot be credited with closing it; its win is that after
`--gap-roots` the remaining gap *cannot hide*, and `--validate` says so.
