# 05 — Analyzer LLE reasons and the inputs that clear them

Draft 2026-12-01 from `recompiler-rs/src/bin/analyze.rs` and `recompiler/v2/cfg_loader.py` at the pinned fork tag. `[UNVERIFIED]` row by row until each directive is used and checked.



| reason | exact condition in analyze.rs (function + paraphrase) | input that removes it | risk if wrong |
|---|---|---|---|
| `unproven_call_at_…` | `summarize()`: `graph.unknown_callee_exit_sites` entry not in `poisoned`; per-site detail string emitted | `exit_mx_at <pc24> <m> <x>` / `exit_mx_variant <24> <em> <ex> <xm> <xx>` / `exit_mx_set <24> <MmXn> <X1>,<X2>…` on the **target** | Wrong exit width mis-decodes every caller's post-call bytes → phantom branches, mid-insn operands |
| `truncated_call_continuation` | `has_truncated_call_continuation()` in `summarize()`: any JSR/JSL with `!terminal_jsr` and `successors.is_empty()` (callee exit unknown → no post-call continuation) | `terminal_jsr <site_pc16>` / `noreturn_jsr <site_pc16>` on the **call-site**, or `exit_mx_*` on the **target** so the decoder can resume the caller | Mislabeling a returning call as terminal/noreturn severs real control flow → lost code paths |
| `authority_conflict` | `summarize()`: `graph.authority_conflict` true (decoded byte ≠ `authority_insn` declaration at that PC) | Fix/remove the conflicting `authority_insn <pc16> <hex>`; or `authority_data <start> <end>` to mark region as data; or `exclude_range` | Conflicting authority makes the decoder skip the byte → entire function poisoned to LLE |
| `unproven_callee_exit` | `summarize()`: `unknown` (filtered `unknown_callee_exit_sites`) is non-empty; parent category | Same as `unproven_call_at_…` above; also `force_lle <pc24>` on target keeps it LLE (no exit to prove) | Declaring an exit when the callee actually changes M/X silently corrupts every caller's operand decode |
| `structural_poison` | `summarize()`: set when (a) `authority_conflict`, (b) `graph.is_empty()`, (c) an un-`brk_rti`-declared BRK is decoded | `brk_rti <site_pc16>` (validates byte==0x00, vector→bare RTI=0x40); `authority_insn` to un-poison; `end_at`/`func` to fix empty; `force_lle <pc24>` | Falsely declaring `brk_rti` on a real interrupt BRK skips the 7-byte stack push → stack corruption |
| `empty_decode` | `summarize()`: `graph.is_empty()` (zero instructions decoded at entry) | `end_at <pc16> <end>` to set boundary; `authority_insn <pc16> <bytes>` to seed first insn; `entry_mx_at <pc16> <m> <x>` to fix width; `data_region <bank> <s> <e>` to mark non-code | Wrong `end` truncates a real function; wrong `entry_mx` makes the first byte decode as an invalid opcode |
| `has_lle_indirect_edge` | `summarize()`: `!graph.unresolved_indirects.is_empty()` | `indirect_dispatch <site> <count> idx:<X\|Y> [tables:<lo>[,<hi>[,<b>]]]` or `indirect_dispatch <site> <count> ptrcall targets:<t1,t2,…>` | Wrong table base/count → decoder never registers the real targets → those callees are never promoted to AOT |

**Cfg directives accepted by `cfg_loader.py`** (syntax → meaning):

- `bank = <hex>` / `includes = <hdr>…` — set bank number; extend emitted header.
- `func <name> <pc> [end:<hex>] [entry_mx:M,X] [exit_mx:M,X] [tail_call:<pc>] [entry_s_offset:<n>]` — declare a function entry with optional overrides.
- `entry_mx_at <pc16> <m> <x>` / `end_at <pc16> <end>` — override a func entry's width / boundary without editing the `func` line.
- `exit_mx_at <24bit> <m> <x>` / `exit_mx_variant <24> <em> <ex> <xm> <xx>` / `exit_mx_set <24> <MmXn> <X1>,<X2>…` — declare callee exit (m,x): broadcast, per-variant, or multi-mode set.
- `authority_insn <pc16> <hexbytes>` / `authority_data <start> <end>` — pin exact instruction bytes / mark a data region (overrides decoder).
- `exclude_range <s> <e>` / `data_region <bank> <s> <e>` — carve out data so the decoder never decodes it.
- `force_lle <pc24>` / `force_variant_at <pc24> <m> <x>` — keep a boundary interpreter-only / pin a call-site to one (m,x) variant.
- `terminal_jsr <pc16>` / `noreturn_jsr <pc16>` — mark a call-site as non-returning (inline-data tail vs. genuine crash).
- `brk_rti <pc16>` / `live_operand <pc16>` / `entry_hook <pc16> <cfn>` — no-op BRK round-trip / ROM-read immediate / pre-execution observer.
- `indirect_dispatch <pc> <n> idx:<X|Y> [tables:…]` or `indirect_dispatch <pc> <n> ptrcall|ptrtail|… targets:<…>` — resolve an indirect jump table or pointer-dispatch set.
- `hle_spc_upload <pc> [legacy|live]` / `hle_func <pc16> <fn>` / `hle_dispatch <pc16> <fn>` — replace a routine with a host C helper (SPC stream, forwarding stub, scheduler).
- `name <24bit> <label>` / `symbol <24bit> <label>` — label for funcs.h decl / comment-only label.
- `ram_routine <pc24> <MmXn> <hexbytes>` — recompile a deterministic WRAM-resident blob as an AOT body.
- `auto_vectors` / `tier_down_stubs` — auto-seed I_RESET/NMI/IRQ from vector table / emit cross-bank tier-down stubs.