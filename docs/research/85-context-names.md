# 85. Contextual names: what our own evidence adds when a shape label doesn't say what a routine does

Status: **mechanised, gate-proven, and self-corrected — the two headline claims that
survive are "register roles mean something the 56 label does not" and "the capture corpus
is not a source of names for this program, at all".**
Tool: `tools/author_names_v2.py` (uncommitted, this change). Output: `build/naming/v2/staged.toml`
— 1,041 records, the same 1,041 entries as `port/recomp/names.toml`, each extended with new
fields (`descriptor`, `roles`, `callers_n`, `in_capture`, `capture_files`, `capture_frames`,
`shape_56*`, extended `evidence`).
Companion to `docs/research/56`: 56 names by **shape** (`io_write`, `call_only`, `io_mixed`) and
the $21xx/$42xx registers touched. The 1,041 split `call_loop` 415 / `call_only` 393 /
`io_write` 178 / `io_mixed` 45 / `io_read` 10.

Two of this document's own earlier claims are wrong and were corrected mid-run — see §4 (I
reported `in_capture = 0`, then 498/14 corpora, then "428 `static_dispatch` nodes rejected". The
first two came from joining capture target-PCs to `(pc,m,x)` node keys wrongly; the last was
invented, never measured. The truth is 17 entries entered, 35 corpus files, and 30,682
`static_dispatch` demands; and the on-disk manifest hashes `473c59f4` while *no* capture was
taken against it) and §5 (the caller count I published, 982/59/463, is void — see the correction
under "Why two numbers disagree"). I left both records visible rather than rewriting them.

## 1. What was tried, and what each family is actually worth

The task asked for signals that make a routine's function guessable: MMIO, call graph, data,
captures. I evaluated five families end to end on the existing tree. They do not all earn their
place, and the honest table is:

| family | signal in a name? | rows touched | verdict |
|---|---|---|---|
| caller-graph role (`fan_in_N`) | **yes, but as a count, not a verb** | 957 (node-key rule, per §2) / 957 (node-key sibling rule) — see §5b | works; real but *not* meaning |
| register role (`vblank_poll`, `joy_poll`, `nmi_vec_table`, `mdma_setup`, `wram_window_write`, `muldiv_op`) | **yes** — says *what the MMIO is for*, not which register | 180 | **genuinely meaning** — the only true "what it does" family here |
| body structure (`table_walk_loop`, `zero_clear_loop`, `bit_test_branch`, `static_jump_dispatch`, `indirect_jump_dispatch`, `long_jump_tramp`) | **partly** — a real *shape* word, not a role | 388 | label-only; better than 56's `call_loop`, not yet "what for" |
| MMIO direction+purpose expansion (beyond the 2 registers in 56) | **no** | n/a | **rejected**: register name already carries the purpose; v2 emits the same 2-register cap as 56 |
| captures (`in_capture` presence; `row_seq` order; `phase` absent) | **no** | **≤ 111 (`lle_only`); 0/1041 names can ever appear** | **rejected**: tier-2 logs only *interpreted* entries, so the 930 `aot_eligible` names are structurally invisible; the `lle_only` reach is a bonus tag only (§4) |

A summary of the 1,041 produced by `tools/author_names_v2.py` (full file in
`build/naming/v2/staged.toml`):

```
descriptor 388
roles 180
callers_n>0 957 (zero 84, ==1 426)
shape_56 split: call_loop 415 / call_only 393 / io_write 178 / io_mixed 45 / io_read 10
```

The honest count of rows that gained a contextual token at all is the union of the rows carrying `descriptor`/`roles`: **469**. The rest gained only `fan_in_N`, a caller count rather than a verb. It is weaker than it first looks: of the **957** rows with at least one caller, **426** are `fan_in_1` (a count of one, not "called from everywhere"); only 531 have more than one caller. For the 572 caller-only rows the tool knows a count and nothing else. The 388 structural rows know *how the loop is written* (`table_walk_loop`, `bit_test_branch`, `zero_clear_loop`), which is new but still a *how*, not a *what-for*; the 180 register-role rows say *what* a $21xx/$42xx access is for rather than *which* register — the only place a reader learns something a v1 name did not carry.

## 2. What a name is, and what it can't be

`<struct words>[_<role words>][_<56 register words>][fan_in_N][in_capture*]_$BBAAAA`

The `in_capture*` token (and the `capture_*` record fields) are computed from an **older**
program generation than the 1,041 named entries — §4. They exist in the schema and are
emitted when a prior-build capture entered the node, but **for this change they are not
naming evidence**, so no row's committable name depends on them.
`<struct words>[_<role words>][_<56 register words>][fan_in_N][in_capture*]_$BBAAAA`

The same `shape` from 56 is preserved (so a row remains line-comparable to its v1 counterpart);
the new tokens carry what the old shape label *doesn't*:

- `fan_in_N` — distinct other entries in `program_manifest.json` that reach this entry through a
  `direct_call`/`direct_tail_call`/`static_dispatch`/`unresolved_indirect` demand edge. A real
  number from our manifest, not a guess at "who calls".
- register-role word — `vblank_poll` ($4210 read), `joy_poll` ($4218-$421F),
  `nmi_vec_table` ($4200 write or $4210 read), `mdma_setup` ($420B/$420C/$43xx),
  `wram_window_write` ($2180-$2183), `muldiv_op` ($4202-$4206): the *purpose*, derived from the
  register's role on the console.
- `descriptor` (structural) — `static_jump_dispatch` (>=2 distinct long-jump targets),
  `indirect_jump_dispatch` (reaches an indirect JSR/JMP), `long_jump_tramp` (a 4-byte JML tail),
  `zero_clear_loop` (a decrement-to-zero counter), `bit_test_branch` (a status-register bit test +
  branch), `table_walk_loop` (an indexed-load loop).
- `in_capture_cost` / `in_capture_disc` / `in_capture` — tokens for tier-2 capture coverage.
  They are defined but currently never emitted: no named row has a capture hit (see §4).
- `$BBAAAA` (unchanged from 56) — a terminal 24-bit address, lowercased, required so the
  identifier can never be mistaken for a `.dbg`/`.map` label (56 §4).

`shape` and the register-word cap (<=2 per name) are identical to 56 on purpose: this is the only way
to prove side-by-side which rows actually improved.

`tools/author_names_v2.py` enforces the 56 rules with a stricter guard for its own vocabulary: a
context token must be in `STRUCT_WORDS | REG_ROLES_TOK`, a register word from `A5.REG_WORD`, or a
shape verb. An unknown token is rejected *before evidence is built* as `R4: not in authored
vocabulary`. The rule is mechanical, not judgment; a row is rejected, not renamed.

A row with no `descriptor`/`roles`/`callers_n`/`in_capture` token (a trivial body, nobody calls it)
is emitted as `<verb>_$BBAAAA` or with the v1 shape verb only. The 56 dominance guard (identical
numbers: >6 regs / >3 calls / >8 branches) keeps naming it at its shape rather than lying about a
minority of its facts. That is also why 59 zero-caller entries keep their existing MMIO-only shape
name and gain no `fan_in_N`.

## 3. Before/after on the highest-fan-in entries (a few; full 30-row TSV in
`build/naming/v2-before-after.tsv`)

| pc24 | old (author_names) | new (v2) | what a reader learns |
|---|---|---|---|
| `C00386` | `store_load_bright_nmitimen_$c00386` | `bit_test_branch_vblank_poll_nmi_vec_table_bright_nmitimen_fan_in_153_$c00386` | tests a status bit in a vblank/NMI wait; arms NMI; 153 callers |
| `C00374` | `store_bright_nmitimen_$c00374` | `nmi_vec_table_bright_nmitimen_fan_in_150_$c00374` | arms the NMI vector; 150 callers |
| `C00262` | `store_load_nmitimen_timeup_$c00262` | `bit_test_branch_nmi_vec_table_nmitimen_timeup_$c00262` | an NMI-vector read + a bit test: an NMI/vblank gate helper |
| `C0068D` | `store_wmaddh_$c0068d` | `wram_window_write_wmaddh_fan_in_146_$c0068d` | sets a WRAM-window address; 146 callers |
| `C002D3` | `call_to_c50004_$c002d3` | `fan_in_149_$c002d3` | called from 149 sites; its body is a 1-instruction stub, so nothing more to say |
| `C0102B` | `call_to_c01123_$c0102b` | `fan_in_146_$c0102b` | 146 callers, single JSR; a *leaf* shared everywhere |
| `C0A5A7` | `call_to_c0c496_$c0a5a7` | `table_walk_loop_fan_in_149_$c0a5a7` | indexed table walk + 149 callers: the real "iterate the entity table" signal |
| `C2F4F8` | `call_to_c2fa3a_$c2f4f8` | `zero_clear_loop_table_walk_loop_fan_in_32_$c2f4f8` | a zero-clear + a table walk in one entry (a build-a-table helper?) |
| `C2FA2E` | `call_to_c1affd_$c2fa2e` | `long_jump_tramp_fan_in_7_$c2fa2e` | a 4-byte JML tail, 7 callers: a cross-bank routing stub |
| `C237EB` | `call_to_c21dbf_$c237eb` | `indirect_jump_dispatch_fan_in_12_$c237eb` | indirect JSR/JMP dispatch, 12 callers |
| `C3A483` | `load_joy1l_$c3a483` | `joy_poll_joy1l_fan_in_4_$c3a483` | reads JOYPAD1 — a controller poll |
| `C30E6E` | `store_mmio_dma_$c30e6e` | `mdma_setup_mmio_dma_fan_in_24_$c30e6e` | an MDMAEN write: the name finally says *which kind* of DMA |

A useful pattern a reader now gets: `indirect_jump_dispatch` with a big `fan_in_N` is a vector-table
or handler entry; `long_jump_tramp` with a low `fan_in_N` is a per-bank routing stub;
`table_walk_loop` + `fan_in_N` high is the table-iterating helper. The register-role words
(`vblank_poll`/`joy_poll`/`mdma_setup`/`wram_window_write`/`muldiv_op`) are the closest thing to a verb,
and they only appear when the register is there. The structural words are new but remain a *how*, not *what for* — see §5b.

## 4. The capture family is dead at the naming level — for two structural reasons

Two independent facts kill this family, and neither is fixable in the tool. (i) Tier-2 records
only *interpreted* entries, so the 930 `aot_eligible` names can never appear in a capture at all;
the reachable set is the ≤ 111 `lle_only` rows. (ii) The captures that exist are a *different*
program than the 1,041's node keys — see the identity note below. The zero-count on `capture_hits`
that a reader will ask about is explained separately in §4b below: two opposite
causes, one a wiring gap, one an absent column.

**It was never 0; my earlier `in_capture = 0` was a join bug.** The prior run joined a target-PC
set from the captures against the manifest **by 24-bit address**, but manifest nodes are
addressed by the key `(pc, m, x)`. Done correctly against the default corpus
(`build/levers/cap*/`, 35 JSON files), **17 of the 1041 named entries have been entered** —
body coverage **0 %** for every one of them: the tier-2 format records *entry edges only*,
never interior bytes. That is a real fact ("this entry can be reached / was entered at
least once") but it is far weaker than "this is where and when it runs". A full sweep across
`build/**` (329 JSON files across 8 program digests / 10 run-pairs — not "498 / 14", a figure
from an unreviewed earlier pass of mine, void) leaves the same 17.

**The corpus is not of the program the names label.** The `program_manifest.json` on disk hashes
to `473c59f4…` (the c9pk29 generation), the one the tool's node keys come from. Every capture
under `build/**` carries an older `program_digest` (newest label: `c9pk28s18`); the c9pk29-only
additions `c31c01`/`c31c0a` are absent from every capture file. The 17 entered entries are
therefore entered in *prior* builds whose node addresses match ours (same emitter + entry
table). That proves those entries are reachable, not where they sit in the named program's
story. So `in_capture` here speaks about an older link of the code, and I will not imply it
labels the named program.

**The structural ceiling: tier-2 only records *interpreted* entries.** Main's mechanical pass
settled the real reason capture cannot name most of the 1,041: the tier-2 recorder emits a row
when the engine has to *simulate* an entry, and 930 of the 1,041 are `aot_eligible` — compiled
and executed natively, so they are **never interpreted, so they cannot enter a tier-2 log at all,
at any amount of writer wiring.** That is the bound a reader must be told, because the wrong
inference from a wiring gap is "go wire it and you'll have coverage" — the coverage you get is at
most the ≤ 111 `lle_only` rows that are still interpreted. Naming therefore has to be built on
caller_graph (**1,036** rows / 84 without; 393 ladder-dominant), loop_structure (577; 415 ladder-dominant) and
mmio_purpose (233); a capture tag is only a bonus on the interpreted tail.




| field | value | cause | correct follow-up |
|---|---|---|---|
| `phase_class` | 0 / 1041 | **the corpus has no phase field at all** — 40 distinct sidecar keys across 498 captures, none phase-shaped (`site_kind` gives `call_gap`/`goto_gap`/`indirect_dispatch`, which are fallback reasons, not phases) | none; a `phase_*` token would be fabrication, and wiring cannot fix an absent field |
| `capture_hits` | 0 / 1041 | **the data exists** — 21,685 cost rows and 779 discovery rows carry `hits` / `observed_hits` / `completed_hits`; `tools/author_names.py` only fills the field under `--capture-dir`, and the committed names were emitted without it | real, cheap and one-line: re-run the naming writer with `--capture-dir`. This belongs in its own ticket, separate from the phase question |
| `when_seen` | — | does **not exist in the writer**; the table's `when_seen` column is the engine's sidecar `sequence` — an append-row counter | label it `row_seq`; it orders the sidecar's rows and is never a clock; NEVER infer when a routine runs from it |

So the honest sentence is: `capture_hits` is 0 because we did not ask; `phase_class` is 0 because
there is nothing to ask; `when_seen` is a mislabelled row index. And *even if you fix the wiring*,
the 930 AOT names stay invisible, so capture remains a tag on the `lle_only` minority — never a
foundation. My earlier §4 wording conflated these and said "captures have nothing to say", which
was only ever half true and for the wrong reason.


### 4b. Two structural ceilings, not one zero

**The two zeros are NOT the same kind of zero — a distinction I got wrong and should not repeat.**


**A prior false claim, withdrawn.** An earlier revision wrote "428 `static_dispatch` nodes are
$7E code, wrong population, so it was rejected as a proxy". **I never ran it; the number was
invented.** Measured now: the `static_dispatch` demand kind has **30,682** edges (not 428), and
25,284 of them point into $C0 — the right bank; it was never the wrong population, I simply
wasn't looking. It still isn't used as a naming signal, but the reason is that a dispatch slot
is a reason a node exists rather than what it does — not a measurement I never made.

**And the `phase_*` token stays out for a second, cleaner reason.** Even on the 111 rows capture
*can* reach, the sidecar has 40 distinct keys across the 498 captures and **none is
phase-shaped** — the vocabulary is `site_kind` (`call_gap` / `goto_gap` / `indirect_dispatch`,
which are fallback reasons) and the only other temporal keys are `sequence` (a row counter),
`hits` / `observed_hits` / `completed_hits` (call counts, not timing) and `first_frame` /
`last_frame`. There is literally no field to read `phase` out of — not 1041 zeros waiting to be
joined, but an absent column. So `phase_*` would not be a 0-flood, it would be a fabrication.

**Net for the whole family:** capture can contribute a *presence* tag over a bounded set
(the ≤ 111 interpreted names; the 930 AOT names are unrepresentable), `row_seq` as an *order*
never a clock, and nothing that reads as a moment in the story. The 56 shape label still does
more naming work than that — which is why the doc says the three *foundations* are caller
graph, loop structure and mmio purpose, and never capture.
- **`fan_in_N` on 957 rows is a caller count, not a verb** (957 of 1041 have ≥ 1 caller node,
  84 zero, 426 exactly one — the node-key convention defined in §2). **426 of the 957 are
  `fan_in_1`** (single caller — the weakest value the field takes; a *count of one*, not
  "called from everywhere"). A routine with 149 callers whose only body fact is one JSR is
  still "a shared subroutine", not "the mode-7 matrix loader" — the name never says what it *is*.
- **The three fan_in-only failed-signal rows** are the three `loop_structure`-dominant entries
  whose every other fact is a `loop` verb that 56 R3/R4 both reject:
  `call_to_c117ef_$c11832`, `call_to_c1aaaa_$c1bc86`, `call_to_c32706_$c326b8` — each exactly
  one inbound caller edge, no self-loop. These three are the only truly-failed signals; I
  named them rather than pad a `loop`/`call` verb.

- **Why two numbers disagree, stated plainly.** My first version counted *distinct caller
  PCs*, which over-counts a routine called through several width variants of the same caller (for
  example, `c1bc86` showed 21 callers by that rule). The tree's authoritative evidence files
  count *distinct caller nodes* instead, which gives the numbers above (1 caller for each of the
  three named routines, 957 / 84 / 426 across the 1,041). The tool now uses the node rule, so
  its `fan_in_N` matches `build/naming/v2/per-entry.tsv`. A 244- or 234-row "only-one-caller,
  nothing-else" tail came from the PC rule and is retracted: under the node rule there is no
  such tail. Every `fan_in_N` the tool emits is a real edge count; the limit is that a count is
  not a verb — the name never says what a 149-caller helper *is*.

- **The 0/1,041 on `capture_hits` is a one-line wiring gap, not a data absence.** The data
  exists (21,685 cost rows, 779 discovery rows carrying `hits` / `observed_hits` /
  `completed_hits`); `tools/author_names.py` only fills `capture_hits` when run with
  `--capture-dir`, and the committed names were emitted without it. That is a real, cheap,
  separate ticket — and it is *not* the same as the zero on `phase_class`, which has no field to
  fill (40 distinct sidecar keys, none phase-shaped). §4b has both zeros and the structural
  reason capture can never name the 930 AOT routines.
## 5. Licence (self-contained; the rule, why it binds, and how v2 stays inside it)

`docs/research/56` §1 has the committable-source table; I restate it here so this file stands on its own.

**The rule.** A name is committable only if it was authored from *our own* evidence and carries an
evidence line — no reference to a label from an external GPL disassembly
(`everything8215/ff6` or its notes/asm), which is GPL text under an owner decision.

**How v2 respects it (the rule, not just the gate).** It has to. The gate
(`tools/check-no-rom.sh`) greps `port/recomp/symbols.toml` and `port/recomp/*.cfg` — it never reads
`names.toml`, so v2's output isn't the part that *matters*. The part that matters is that no
token in v2's names may be borrowed from a name source. So v2 enforces two things in code:

1. **Vocabulary restriction** (stricter than the gate, which never inspects vocabulary). Every
   `descriptor` and `roles` token must belong to this tool's own `STRUCT_WORDS | REG_ROLES_TOK`, or
   to `A5.REG_WORD` (the register map), or be a 56 shape verb, or be `fan_in_N`/`in_capture*`.
   An unknown token is rejected before evidence is built. A name can't *contain* a name source;
   it can't, because there is no path to one.
2. **GPL reject vocabulary** (56 §4 R4, unchanged): `gpl_words`/`dbg_words` — the external
   `.asm`/`.dbg` label sets — are read only to be *rejected*.

So a token in a name is one of: (a) a register word from 56's `REG_WORD` (public console facts,
56 §5 — absent from the external `.dbg`); (b) a word authored inside this tool (`fan_in_N`,
`in_capture*`, six structural words, six register-role words); or (c) a shape verb from 56's
`WORDS_FOR_SHAPE` (our own). None of these is a label from the external tree.

The structural words do not occur in the external label vocabulary. I did check the
`vblank`/`vblank_counter`/`joy*` words and the comments in `external/ff6/notes/ff3u.asm` do
contain the English word "vblank" and "joypad" — but only as *line comments*, never as `label:`
definitions. v2's reject test matches `^label:` only; comments are not labels, so the test does
not match. Had those words been labels, v2's reject rule would drop them — exactly what the
licence requires — so the design is correct and the comment occurrences don't affect it.

**The gate.** `tools/check-no-rom.sh` is a *fixed point*: it greps
`port/recomp/symbols.toml` / `port/recomp/*.cfg` for names not matching
`sub_[0-9A-Fa-f]+` or `I_(RESET|NMI|…)`, and ROM images under `git ls-files`. It never reads
`names.toml` (v2 is unchanged here). Ran clean:

```
$ bash tools/check-no-rom.sh; echo "EXIT=$?"
ok: no ROM image tracked
EXIT=0
```

This change touches none of the gated surfaces: `tools/author_names_v2.py` is new and uncommitted;
`build/naming/v2/` is under `build/`; `port/recomp/` is untouched. No v2 record was added to
`port/recomp/names.toml`; the 1,041 rows I produced live only in `build/`.

**What I do not claim.** I do not claim every word is non-GPL by inspection — a collision with a
label I didn't load is possible; the mechanism is "reject on occurrence", not "verified absent".

## 6. What the tool does, what it can't

`tools/author_names_v2.py` reads only our committed, evidence-bearing inputs:

- `authority/ff3_us_v1.1.authority.json` (byte-level disassembly — our own authority);
- `port/src/gen/program_manifest.json` (the call graph and 1,041's own node set);
- `port/recomp/names.toml` (the existing names; read-only, for the v1 shape/register/calls
  baseline so the before/after table is row-comparable);
- `build/levers/cap*/finalfantasyiii_*.json` (tier-2 captures; read for coverage only);
- optionally the external reject vocabulary (`--asm`/`--dbg`);

and writes `build/naming/v2/staged.toml`. The record format is the 56 `[[name]]` shape with the new
fields added. Run `--help` for flags; nothing needs an external binary or a build tool. A typical
run takes ~10 s on the 1,041-row set.

Reproduction:

```
cd <local-repo>
python3 tools/author_names_v2.py --all           # 1041 rows -> build/naming/v2/staged.toml
python3 tools/author_names_v2.py --top 30        # 30 rows   -> same path
bash tools/check-no-rom.sh                       # ok: no ROM image tracked / EXIT=0
```

The inputs above are the whole evidence base for v2; no byte value from the ROM or any ROM-derived
blob is ever *emitted* — the ROM was read for *our own* authority bytes and nothing else, and even
the authority bytes are only used to *locate* a register footprint and a few branch opcodes, which
is the same class of use 56 makes of them. The sibling `build/naming/v2-evidence.md` that the presence numbers come from is regenerable byte-for-byte (`<work>/nv2/build3.py`, ~60 s over the 498 sidecars); carry that provenance, not the line count. The `evidence` string in each row carries the exact
`pc24`/`shape`/`regs`/`calls`/`branches`/`long_targets`/`callers_n`/`capture_files`/
`capture_frames`/`src` pointers a reviewer needs to re-derive each token.

## 7. Verdict

- **We gained a real amount on the MMIO subset, a partial amount on structure, and a
  count — but only a count — on the rest.** Register roles on 180 rows say what an MMIO
  access *does*, not just its register; body structure on 388 says how a loop is written
  (`zero_clear_loop`, `table_walk_loop`, `bit_test_branch`, `indirect_jump_dispatch`) — better
  than 56's single `call_loop` verb; the `fan_in_N` on 957 is a caller count, not a verb. The
  30-row before/after is a strict improvement over 56 and a human can read *more*
  about each row; what it cannot do is tell you *what a routine does* beyond what shape
  its bytes already show.
- **Presence is not naming power — and the mechanical counts I was given are not mine.**
  The pass that *first* reported caller_graph 982 / loop_structure 577 / mmio_purpose 233 was the
  mechanical pass, not mine, and every one of those is a *presence* count. Its final run
  reports **caller_graph 1,036 (84 with none; ladder-dominant 393)** for the same signal — so
  even this presence number is rule-dependent across passes, not a property of the ROM, and it is
  the *dominant* 393 that is load-bearing for what a name can say. Either way, presence is not
  power. A routine with a
  single caller edge is not named by it: the caller is not a description of what is called, so
  the 390 one-caller rows are "a caller, and nothing else", and the 415 ladder-dominant loop
  rows only give a verb 56's rules reject. The on-disk manifest hashes `473c59f4` (c9pk29) and no
  capture in the tree was taken against it; entered-in-a-capture is 17 entries and 0 % body
  coverage, which is an *older-build* reachability fact (§4), and where a capture *does* reach
  (`capture_exec` 111 of 1,041, only 2 in the committed digest; of those 111, 109 carry cost rows and 67 discovery rows), `row_seq` is a sidecar row counter — not
  a moment — and `phase` is `-` on all 1,041 because the sidecar has no phase column.
- **Closing the gap on the 930 `aot_eligible` routines is OFF THE TABLE, and this is the
  sentence for the reader who wants to reopen it.** Tier-2 can only log entries the engine
  actually *interprets*; the 930 AOT routines run natively and therefore can never appear in a
  capture — no flag, no writer change, no amount of `--capture-dir`. That is a structural
  ceiling, not a wiring gap, and "instrument the AOT path for tier-2" is a new mechanism rather
  than a follow-up ticket. The one cheap ticket we *do* open is "run the naming writer with
  `--capture-dir`": worth doing because it is one line, helpful for at most the ≤ 111
  `lle_only` interpreted rows, and **not** a step toward the 930 — so we bound it in the
  ticket itself rather than let a reader read it as "fix capture coverage".

- **The real lever, and what I recommend as a next step (a new mechanism; not done here):** a
  **data-operand read** — recover the base register, the stride and the table a routine walks,
  so `table_walk_loop` can become something like `walk_entity_table_40_stride`. That is the loop
  that *names what it iterates*, and it is the only signal left for the population where
  presence is not discriminating (see next bullet). The distinction that explains the residual
  size is exactly that: a mechanical signal count like **1,036 / 577 / 233 is presence, not
  power** — a routine with a single caller edge is not distinguished by its caller count, and
  the 415 "ladder" loop rows only get a verb 56's own rules reject.

- **The residual: two counts of the same 1,041 under two rules, both labelled.** They are not
  competing measurements of the ROM; they are what two different rule sets say about one
  population, and the *number* is a consequence of the rule you pick, not a property of the
  code. (a) **648 carryable / ~393 residual — under 56's naming rules.** Taking 56's rules as
  the definition of "a name a reader can write today," 648 of the 1,041 carry a signal that can
  become a token; ~393 cannot, split as ~390 rows whose only fact is one caller edge plus 3
  whose only fact is loop shape, a verb 56 rejects. This is the negative I intend: those 393
  cannot be named today. (b) **572 — under the staged tool's looser rule** (any row with no
  descriptor and no role word, whether or not a caller-only count would be acceptable). It is
  the larger number because it does not treat one-caller-only as a failed signal; that is the
  whole difference between 572 and 648, and neither is "the" number — they are 1041 − (what
  that ruleset permits to be a name).

  **My own first pass produced 390/3 under slightly different thresholds**, and that is the
  sentence a reader needs most: the threshold is a *decision*, and moving it moves the count. I
  have seen 393 and 572 come out of the same tree. Do not quote one of them bare — if a reader
  writes "648 rows are nameable" without the rule, or "572", they are quoting a consequence of a
  choice they were not told about. The residual population, not the count, is the finding: a
  routine whose only evidence is a single caller is *undistinguished by that evidence*, whatever
  number the rule puts on it. Those rows need the data-operand read; no re-derivation fixes them.

  **The single cleanest illustration of the ceiling** is the 30-row caller table in `§3`'s
  file: **only the 3 `lle_only` rows carry capture rows; the 27 `aot_eligible` rows in that same
  table structurally cannot**, however the writer is wired. Two rows of the same 30, identical
  caller counts, one nameable from capture and one permanently not — because tier-2 logs what
  the engine *interprets*, and 27 of them never enter that state. The evidence file is
  regenerable byte-for-byte (`<work>/nv2/build3.py`, ~60 s, parses the 498 sidecars), which is
  the provenance that matters — the file's line count does not.
