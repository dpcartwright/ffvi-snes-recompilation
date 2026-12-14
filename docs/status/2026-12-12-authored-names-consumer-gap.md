# 2026-12-12 — Authored names: 1041 authored from evidence; the emitter consumer is the gap

Goal 1 is "fully recompile to human-readable/modifiable C". That evening's work on that goal produced a
clear, bounded finding: **the naming analysis is done; the thing that applies names to the generated
C does not exist.**

## What was produced

`python3 tools/author_names.py --all-banks` authored **1041** names from our own evidence, committed
as `port/recomp/names.toml` (the designed, gate-invisible channel — `tools/check-no-rom.sh` answers
`ok: no ROM image tracked` on a commit adding it, verified by `--gate-verify`). Rejections, all by
rule, none silent:

| rejection | count | rule |
|---|---|---|
| not in committed `symbols.toml` | 1893 | R3 — a name must bind to a committed entry |
| dispatcher/init — evidence exceeds a single shape | 559 | R5 |
| no nameable evidence: `shape=none` | 554 | R5 |
| no nameable evidence: `shape=loop_noregs` | 327 | R5 |
| `'mosaic'` in the GPL-reject vocabulary | 3 | R4 |

Every committed record carries its `evidence` string, citing the byte/authority/manifest/capture fact
the name came from, per `docs/research/56-authored-names-tool.md`. Example:

```
name = "store_load_nmitimen_timeup_$c00262"
pc24 = "C00262"
shape = "io_mixed"
registers = ["4200:w","4211:r"]
calls = ["C0903F","C09178"]
evidence = "shape=io_mixed;regs=4200:w,4211:r;calls=C0903F,C09178;branches=3"
```

## The gap, stated precisely

`docs/research/56` §2 calls the `name <hex16> <Name>` hand-section line *"the consumer-facing side the
analyzer's hand directives and **a future emitter** build against."* Checked directly that evening:

- **No `name` directive exists in any bank cfg.** The directives actually present are
  `exit_mx_variant`, `func`, `symbol`, `indirect_dispatch`, `bank`.
- **No parser for one exists** in `recompiler/` — a search for a `name `/directive parser returns
  nothing; the cfg reader's vocabulary is the five above.
- Nothing else in the tree reads `port/recomp/names.toml`.

So committing the names **does not make the generated C readable** — it records the names, reproducibly
and reviewably, in the channel the design reserved for them. The step that makes goal 1 *visible* is a
consumer: emit the requested symbol name where the recompiler currently emits `sub_BBAAAA`.

## Why that consumer is low-risk, and what it must not break

- **It is symbol-only.** A name changes an identifier, not a value: the generated program's control
  flow and data are untouched, so the corpus's `of` equality and the 885k `of` equality are the
  correct gates and should pass trivially. That makes this a rare codegen-adjacent change with a
  strong, cheap invariant.
- **It must preserve the strip/apply boundary.** `tools/local_names.py` (`KEEP={"I_RESET","I_NMI"}`)
  erases committed non-`sub_*` names from cfgs; authored names therefore MUST live where strip does
  not reach (`names.toml`), and the consumer must read them from there rather than from a cfg
  `func`/`symbol` line. A naive implementation that writes readable names into `symbols.toml` or a
  cfg would be erased on the next `local_names.py strip` and would trip the gate — the design says so
  explicitly, and it is the reason `names.toml` exists.
- **The `name` cfg directive, if added, must be proven inert to the current analyzer before it is
  relied on** — an unknown directive in a cfg the analyzer reads is a build risk, and the FINDING
  pilot only proved the *gate* accepts it, not that the analyzer ignores it. That check is part of
  building the consumer, not a precondition of committing the record.

## Outcome — the consumer is built and works on a bounded slice; it FAILS at full scale

Built (uncommitted, in the fork worktree `snesrecomp-rampack@563e870b`):
`tools/authored_names.py` (new: `read_names`, `names_digest`, `emit_names`, `apply_authored_names`,
`assert_symbol_only`), plus `recompiler/v2/program_emit.py` (a `_apply_names` rebind placed **before**
`materialize`, so `BankEntry.name` is minted under the authored map) and `tools/v2_emit.py` (a
`--names NAMES_TOML` option, threaded with a `names=` digest folded into the cache identity).

**Works on a bounded slice (parent-verified):** the 3-row slice generates exit 0, and the authored
names reach the emitted C — `store_load_nmitimen_timeup__c00262_M1X0`, `call_to_c06879__c00000_M1X0`
— while the un-named tree has zero occurrences. The slice compiles; `check-no-rom.sh` is `ok`.

**Fails on the full program (parent-verified):** `2660 roots, 5142 exact AOT variants, 33 banks` and
then `RC=1` with **1238 undefined symbols**:
```
undefined: sub_C00000_M1X0  <- bankc0_part00_v2.c
undefined: sub_C00262_M1X0  <- bankc0_part00_v2.c   (and 1236 more)
```
The definitions were renamed (`call_to_c06879__c00000_M1X0`) but the **call sites were not** — a body
in bankc0 still emits a call to `sub_C00000_M1X0`. So the rename reaches the entries/definitions but
there is a **second name source at the call sites** that the rebind does not cover. The slice passed
only because a 3-row slice has no cross-references; the full program does.

**Refined by the next round (which refuted the three sites above):** the stale `sub_*` names come
from the **alias block in `recompiler/v2/emit_bank.py`**, not from bodies, dispatch or forward decls.
In the named tree, `bankc0_part00_v2.c` contains BOTH `void call_to_c06879__c00000` (the renamed
entry) AND a second spell `void sub_C00000(CpuState *cpu) { … case 2: _r = sub_C00000_M1X0(cpu); … }`;
the variant body was renamed, so that `case 2:` call dangles — and the header `1237 variant(s) are
called but never defined` matches `link_closure.scan_tree()` on the named tree (defined=5142,
called=6379, dangling=1237) while the unnamed tree is closed (called=5142, 0 dangling). The two
alias-emission loops are `emit_bank.py:256-259` (`alias_entries.setdefault(entry.name, …)` — takes the
name from `entry.name`), `:269-273` (a SECOND source, `host_alias_entries` — the suspected leak),
`:281-288` (emits `void {name}(CpuState *cpu) {`) and `:305` (the alias body's variant call
`f"    case {index}: _r = {name}_M{m}X{x}(cpu); break;"` — this is the dangling reference, because
`name` is the alias's own `sub_*` while the variant body was renamed). `program_emit.py:149`/`:834` and
`tail_call_target_name` (`emit_function.py:623`) were checked and are NOT the source — they emit
renamed names.

Remaining investigation (one targeted print, then a small edit): distinguish whether the alias `name`
arrives via `host_alias_entries` (from `funcs.h`, i.e. `_host_aliases`) or via
`cfg_by_bank[*].entries[*].name`, then route every alias-body variant call through `name_for_pc` (the
authored map) the same way `materialize` already does. **Note the design question to settle first**:
the alias's *own* C symbol (`void sub_C00000`) may be a deliberately stable host-facing entry point
while only the *variant call inside it* must be renamed — so confirm intent before renaming the alias
symbol itself, or a host call could break. This is why the fix was not applied blind.

### Consequence

The consumer is **not shippable**: do not wire `--names` into the driver, do not commit it, and do not
regenerate the deployed tree with it. The change is left on disk in the fork worktree (uncommitted;
`HEAD` is still `563e870b`) so the next attempt is a continuation: rename the call-site `base` from the
same map, re-run the full generation to exit 0, and *then* schedule the corpus and 885k `of`-equality
gates (mine to run on the x86 host and the two ARM64 measurement hosts) before any pin bump.

Committed moment of goal 1, that evening: the **analysis** — 1041 evidence-bound names in
`port/recomp/names.toml` (`2d39feb`). Visibility is one name-source away, not a redesign away.

## Parent verification of the 5th round — the full named program now LINKS, and the change is symbol-only

The alias-side rename landed (an untracked `recompiler/v2/host_names.py` — a pure `set_bound_names`/
`bound_name` map installed around `emit_program` — plus the `emit_bank` plumbing). Parent ran it:

- **Full named generation exits 0**: `2660 roots, 5142 exact AOT variants, 585 LLE variants`,
  `33 bank(s) emitted, 0 reused in 35.89s`, published. The prior **1237 dangling `undefined:` are
  gone** — `grep -c "undefined:"` over the run log = **0**. The emitter's own link-closure gate is
  satisfied.
- **Symbol-only, proven by inversion**: the parent took the named tree, replaced every authored
  identifier back with the `sub_<PC>` it replaced (20,766 substitutions across 60 files, longest-name-
  first so no name is a prefix of another), and diffed against the unnamed tree. Comparing **sorted
  line multisets** (to cancel the declaration-ORDER change that renaming necessarily causes — the
  emitter sorts forward decls by identifier, so a rename reorders them; declaration order is
  semantically irrelevant in C):
  - **89 of 92 files: line-multiset identical.**
  - `module_v2.c`: differs only in the `build_digest` literal — **by design** (the digest folds the
    names input so a named tree never serves from the unnamed cache).
  - `bankc1_part00_v2.c` and `bankc3_part03_v2.c`: each differs by **one blank line and one extra
    occurrence of the alias SKIP-message string** (`"[recomp] non-local-return SKIP_%d leaked past
    void alias %s\n"`). The alias wrapper itself is present in BOTH trees and merely moved
    (`void sub_C12498` at base:565 / inverted:564) — so the residual is one alias-body emission
    difference, not a dropped alias.

**Verdict:** the consumer now links and is symbol-only to within (a) the by-design digest, (b)
declaration ordering, and (c) one unexplained alias-body line in two files. (c) is small and located
but NOT yet explained, so this is **still not shippable**: do not wire `--names` into the driver and do
not commit until (c) is explained and the corpus/885k `of`-equality gates (parent-scheduled, unrun)
pass. The state is left ON DISK in the fork worktree, uncommitted (`HEAD` still `563e870b`); the game
repo is clean apart from committed status docs.

Remaining, in order: (1) explain the two-file alias residual; (2) run the corpus `of`-equality gate on
the x86 host and the two ARM64 measurement hosts and the 885k segment on x86 + arm64; (3) only then wire `--names` into `tools/` and bump.

## Corpus gate: PASSED (2026-12-12, verified from the ARM64 measurement host)

The named generation was produced on the ARM64 measurement host with the fork at `663c00ef` and run through the
corpus gate. Read directly from the ARM64 host's files, not from a delegated-run summary:

- `vgen/c9pk29n/` 94 files, 309,947,934 B (baseline `c9pk29u` 309,349,472 B) — bytes differ, so the
  names applied; `sub_`-bearing lines 110,337 named vs 153,736 baseline.
- `vgen/c9pk29n.digest` = `473c59f4…` = sha256 of its `program_manifest.json`. The manifest is keyed
  by PC, not by identifier, so it legitimately equals the unnamed baseline's — that is not a failure.
- `exe-c9pk29n/IDENTITY`: exe `743a21cb96d1aba8d8cda7a8f8c9476cc22dda0fbafc67ddb0016923bff726a7`,
  manifest `473c59f4…`, build 2683 s. `strings` on the binary: 0 `sub_C3D625_M1X0`, 3 authored names
  — i.e. the binary under test is the NAMED one.
- `vout-c9pk29n/summary.tsv`: 15 rows; **`of` identical to the baseline for all 15 ids**
  (sum 13,777,336,602 = baseline). `logs/vshard-c9pk29n.log`: "Rows ok: 15 … Success: all checks passed."

**Still required before landing: the 885k playthrough.** The rename is observationally neutral on the
corpus but **not structurally symbol-only** — two name-order-dependent emitter decisions move with it:

1. **`recompiler/v2/program_emit.py:921`** sorts resume-table candidates by `(-len, identifier)` and
   `setdefault`s, so a shared resume key's handler changes when equal-size candidates tie and the
   identifier order changes. 19 rows of `g_aot_resume_table` in `dispatch_v2.c` change handler
   (e.g. unnamed `{0xC3D706u,2,sub_C3D42A_M1X0,2}` → named `{…,call_to_c3d675__c3d625_M1X0,2}`);
   both routines are still defined at the same sites, definition count unchanged (5142 = 5142).
2. Two dead host-ABI LLE trampolines (`sub_C39EA8` in `bankc3_part03_v2.c`, `$C12498` in
   `bankc1_part00_v2.c`) are no longer emitted — verified dead (dispatch row `{NULL,NULL,NULL,NULL}`
   in both trees, no caller).

The 15 saves never reach those tied `$C3D7xx` resume sites; the 885k playthrough crosses that
dispatch tail far more often, so the 885k `of` comparison is the decisive test. A playthrough gate is
running. If it passes, the rename is behaviourally neutral at scale but should be documented as
*observationally* neutral, not *structurally* symbol-only; if it differs, fixing the `program_emit.py`
tie-break to be identifier-independent is the fix.

## 885k arm64 leg: PASSED (2026-12-12, verified from the ARM64 measurement host)

The named exe was run over the 885,173-frame ladder on the ARM64 measurement host (aarch64) with the same movie, states,
`--offset 212` and flags as the c9pk29 baseline leg; only `--exe-dir` changed.

- Named exe `743a21cb…`, manifest `473c59f4…` (proven: `strings` = authored names, 0 `sub_`).
- Per-segment `interp-stats` (8 lines, file `l885-c9pk29n.statslines.txt`): insns/cycles
  `7/26, 1/6, 0/0, 12/48, 7/21, 0/0, 6/15, 10/36` = **43/152**; `of` total **40,302,065,620**.
- `sha256sum l885-c9pk29n/summary.tsv` = `sha256sum l885-c9pk29p12/summary.tsv`
  = `3da28daa7c96047e0a3840232124d0fbd0cb87e45469b99737fb8aa90b47226b` — **byte-identical**.
- The risky rows WERE exercised: the staged `dispatch_v2.c:117515` carries the renamed tie-break
  (`call_to_c3d675__c3d625_M1X0`), and the run is identical to baseline — so the 19 renamed
  resume-table tie-breaks and the two dropped dead trampolines are behaviourally inert across all
  885,173 frames, not just the 15 saves.

**Remaining: the x86 leg** — the ARM64 measurement host is aarch64, so this covered arm64 only. The x86 leg (named build +
ladder on the x86 host) is running. Landing the rename needs both legs.
