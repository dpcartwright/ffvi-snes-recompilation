# 12 — `$C3:11B0` `ExecTasks`: the M1X1 conflict is not an authority error, and no directive clears it

Investigated 2026-12-05; the gate is owned by the main project. No config was edited and no
gate was run. Byte contents are deliberately absent (the no-raw-bytes rule):
lengths, verdicts, addresses, file:line only.

## 1. What the authority declares at `$C3:11B4` / `$C3:11B5`, and what the decoder expects

Computed with a one-off script over `authority/ff3_us_v1.1.authority.json` and
`authority/ff3_us_v1.1.dispatch.json` (the two files carry the identical record list,
109,824 entries; **neither file has any entry-width field** — only
`schema`/`rom_sha256`/`instructions`/`data_regions`/`unknown_source_spans`/`provenance`/
`dispatches`, so the entry widths in `build/authority-cfg-aot/bankc3.cfg` come from the
`func … entry_mx:1,0` line, not from authority data).

| address | authority record length | decoder length at that runtime width | verdict |
|---|---|---|---|
| `$C3:11B0` | 1 | 1 | match |
| `$C3:11B1` | 2 | 2 | match |
| `$C3:11B3` | 1 | 1 | match |
| `$C3:11B4` | 1 | 1 | match |
| **`$C3:11B5`** | **3** | **2** | **the conflict** |

The record at `$C3:11B5` is `ldx #rSpritesHi` — an `LDX`-class immediate, i.e. an
**index-width-dependent** length, which is why the assembler recorded 3 bytes for 16-bit
index (`macros.inc:63-67` `longa`/`longi` selected at 16-bit index, so the accumulator
length at `$C3:11B0/11B1/11B3` is unchanged: those three are index-independent and match in
every direction). The conflict is exactly the `XDep` length rule in
`external/snesrecomp/recompiler-rs/src/insn.rs:104-106, 524-530` evaluated with the
**wrong** (entry, not current) index width — see §2.

Every other address in `$C3:11B0`–`$C3:1210` is a length match on all four widths that
`why_lle`/the capture report (the two 1-byte records under `$C3:11F3`, plus the two
1-byte `inx2`/`inx2` records at `$C3:11F5/11F6`, decode correctly at the M0X0 width the
capture actually records). The conflict is specific to **M1X1 at `$C3:11B5` from
`$C3:11B4`**, which is the reason string the node carries.

## 2. Classification: a wrong-width *assumption*, not a wrong authority entry, not data

- **Not a wrong-length `authority_insn` entry.** The 3-byte record is what the assembler
  wrote for the source, and the ingest (`ingest_disassembly_authority.py`) validates every
  record against the ROM bytes before writing it, so the authority cannot be at fault.
  The `authority_insn` entries the analyzer sees are regenerated per run
  (`tools/aot-trial.sh:39-40`) with 23,944 rows for bank c3 alone — a hand-edited one would
  be deleted by the next ingest and would collide with its own neighbour records.
- **Not data.** No `data_region`/`authority_data` row covers the block, no `unknown_span`
  names it, and the block's 42 records decode as instructions in 2 of 3 width classes.
- **Not genuinely mis-decoded under 8-bit index** — the block is *correctly* decoded
  under the width the engine actually uses (§4): M0X0 for the loop, M1X0 for the
  prologue.
- The root cause is structural. The decoder threads **entry** widths, never the current
  widths, through its worklist: `DecodeKey` carries `m`/`x` explicitly labelled "entry M
  flag" / "entry X flag" (`recompiler/v2/decoder.py:474-500`, `decoder.rs:48-67`), the
  worklist is seeded from `entry_m`/`entry_x` (`decoder.py:2107-2108`), and the only
  per-instruction stamp is `insn.m_flag = key.m` (`decoder.rs:1156-1157`; the identical
  line in the Python decoder is `decoder.py:2269-2270`). Lengths come from
  `decode_insn(rom, offset, pc, bank, key.m, key.x)` (`decoder.rs:1098`), so the
  `XDep` opcode `LDX #imm` is sized by the *entry* X width. When `longa`/`longi` runs
  inside the loop, the entry X for the M1X1 node is wrong for bytes after `$C3:11BD`, and
  the conflict lands on the first index-dependent record.
- **No committed directive can change that**: `entry_mx_at`/`func entry_mx:` change only
  the seed of the entry; the entry widths are *derived from* the `longa`/`longi` the
  function itself executes, and the loop body needs X=16/acc=16 for `$C3:11CE` onward
  while the pre-loop head needs X=8/acc=8. Widths are not a single (m,x) at this entry —
  which is exactly why the node is `lle_only` and why the sibling `exit_mx` facts are
  irrelevant.

## 3. Smallest committed change

**None available; no directive to recommend.** The three candidates from
`docs/research/05` §directive list, evaluated:

- `authority_insn` / `authority_data` / `exclude_range` at `$C3:11B5`: all three are
  **worse** than the current state. The first two would mis-state a code byte the
  assembler verified; `exclude_range 11b5 11b6` additionally removes the byte from the
  1-byte `LDX` record, so the successor at `$C3:11B8` is unreached and every caller in
  the block loses its body. The committed `force_lle c311b0`
  (`port/recomp/bankc3.cfg:200`, mirrored from `symbols.toml` `sub_C311B0` `entry_m=1`
  `entry_x=0`, `emit=false`) is what already keeps it LLE; that is the *correct*
  committed state for a width-polymorphic function, not an obstacle.
- `entry_mx_at 11b0 <m> <x>`: cannot help — see the width-polymorphism point.
- `force_variant_at c301cd 1 0` on the call-site: pins the *caller* to M1X0, which the
  caller already satisfies; the demand is not M1X1-typed and the poison is in the
  callee, so it changes nothing.

So the answer to the question is negative: **this is not a directive-fixable
case**. The smallest *real* change is one of:

1. **Engine, not config** — thread the live `(m, x)` through the decoder worklist and
   use the live width for the `LenSpec::XDep`/`MDep` lengths (the same plumbing
   `post_state` already does for successors, `decoder.rs:287-322`). That fixes the class
   (774 of 2,268 `lle_only` nodes carry `authority_conflict`), and it is the only option
   that changes which widths get compiled.
2. **Framework, accepted** — keep `force_lle` at `$C3:11B0` (already committed) and, if
   the block's interpreted cost is worth its size, make the M1X0 body AOT by declaring
   its two widths per the existing `func`/`entry_mx` mechanism, which means the
   `longa`-split `longa`/`longi` idiom needs a body per half — not a cfg directive.

## 4. Sizing the prize — the honest number

`python3 tools/corpus_prefilter.py build/cov-disp 0xC311B0,0xC311B5` (the 55-capture
corpus — the same 55 files that `build/cov-current` holds):

- `0xC311B0`: `interp=0`, `saves=0`, `trans_target=0`, `trans_site=0`, `node=2`,
  `gen=yes` → verdict **NEVER-RUNS-IN-CORPUS**.
- `0xC311B5`: `interp=0`, `saves=0`, `trans_* = 0` → **NEVER-RUNS-IN-CORPUS**.

`build/cov-current` (the same 55 files) gives the block's real cost: `$C3:11B0`–`$C3:1210`
**42,692,743** interpreted instructions = **11.933 %** of the corpus's 357,778,663,
split **M0X0 37,692,115 (10.535 %)** — the `SEP`-ed loop body `$C3:11CE/11D1/11F5/11F6/11F7/11FA`
— and **M1X0 5,000,628 (1.398 %)** — the prologue plus the `longa` tail. The `M1X1` key
**never appears** in the corpus's cost table, and the block's transfer records at site
`$C3:01CD` (88,368 hits, `missing_exact_variant`) are **M1X0**-typed, not M1X1.

So: a cleared M1X1 node at `$C3:11B0` would change the corpus by **zero instructions**.
The 11.9 % the block represents is charged to the M0X0/M1X0 bodies that the
`force_lle`/`indirect_dispatch 1203` path leaves interpreted (`build/cov-disp` has no
`M0X0` node for the loop because `indirect_dispatch 1203` is value-matched; the block's
42 k cost is not gated by this node).

## 5. Open questions

1. `why_lle.py` prints `already compiled — all variants AOT` for `0xC311B0`
   (`tools/why_lle.py:601-602`) while the node is `lle_only` + `structural_poison`:
   that "already compiled" line is computed from the *bank cfg* AOT count, not from the
   node, and should at least warn when a variant is `lle_only`.
2. The two questions the report asked for are answered by `docs/research/05`
   rows 3 and 6 as **not applicable here** — there is no `authority_insn` fix and no
   call-site `force_variant_at` to give — so this ticket's deliverable is the negative
   result plus the engine item above.

## Commands run

`python3 tools/why_lle.py 0xC311B0 --json` (via the tool itself); `python3
tools/corpus_prefilter.py build/cov-disp 0xC311B0,0xC311B5`; a one-off throwaway script
(deleted) that walked the authority/dispatch `instructions` arrays for `$C3:11B0`–`$C3:1210`
and cross-tabulated the coverage `costs` by `entry_mx`.

## Files written

`docs/research/12-c311b0-executasks-m1x1-conflict.md` (notes only; no config edited).
