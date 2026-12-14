# 64c — How much of the vanilla recompilation knowledge and test evidence carries to the hack, and how to identify it mechanically

Status: **measured-and-read** survey, 2026-12-12. No new analysis or build was run for this
document. Every local claim cites the file and line it comes from; numbers are re-verified
below where a tool exists (the 649/768 chunk map and the 241,517 changed-byte count are
recomputed here from `tools/rom_info.py` / `tools/rom_delta.py` and quoted). Everything that
is my inference rather than a measured fact is tagged `[INFERENCE]` or lives in the
"unknown" list at the end.

The question has two halves, and the current state answers them differently:

1. **Static knowledge** (names, ABI/dispatch facts, entry addresses, per-bank coverage):
   a large, precisely-measured transfer already exists — the rung ladder t0…t10 — and it is
   honest about what does *not* carry.
2. **Test evidence** (the 55-save story corpus, the erokky TAS playthrough, the co-sim gate,
   save states): **nothing has been run against a hack build yet**, so the question "does a
   save/replay that only exercises unchanged code validate the hack too?" is **unanswered by
   measurement** in this repo. This document says what would have to be true for it to carry
   and what breaks, but no number here claims it has been done.

Sources on disk: `docs/research/58` (scope/4 KiB map), `61` (entry transfer t0–t7), `62` (ABI
transfer t8), `63` (vanilla emit gap), `06` (hack-delta crosscheck vs the shipped asm), the
t9/t10 worklogs and deliverables under the t11 work directory
and `deliveries/`, `authority/*.json`, `port/recomp/`, `port/src/gen-enhanced/`, and the test
plumbing in `tools/` + `docs/status/`.

---

## 1. What is byte-identical or shifted-copy, with the measured numbers

### 1.1 Chunk-granularity identity (the old rule)

Over the 3 MiB the two images share (the hack is 4 MiB; anything above file offset
`0x2FFFFF` has no vanilla counterpart), the 4 KiB-chunk map from `docs/research/58-romhack-scope.md:72-77`:

- **649 of 768 4 KiB chunks are byte-identical; 119 differ.**
- Grouped as 48 HiROM 64 KiB banks: **28 identical, 20 differing**; of the 20, only two
  banks (`0x10000` = $C1 and `0x30000` = $C3) are wholly rewritten (16/16 chunks); the rest
  are small edits (1–15 chunks per bank).

Recomputed just now with the same tool:

```
$ python3 tools/rom_delta.py vanilla/ff3_us_v1.1.sfc vanilla/ffvi_snes_advance_v1.7.sfc
base 3145728 bytes, patched 4194304 bytes
$C0  changed  14353   …   $C3  changed  63133   …   $EE  changed  34324
total changed bytes inside the base image: 241517
```

(`tools/rom_delta.py:1-15` counts changed *bytes*, not chunks; 241,517 changed bytes inside
the base, plus 217,464 non-padding bytes in the new upper banks `$F0–$FF`
per `docs/status/2026-12-05-phase4-readiness.md:7-9`.) The identity so far is **patch-worked
into place**: 85 % of the 4 KiB blocks are untouched, but the edited blocks are the code ones.

### 1.2 Routine-granularity identity (why the chunk rule is too strict and too weak)

`docs/research/61-romhack-analysis-bootstrap.md:11-15` measures that the 4 KiB rule is both
*too strict* (30 of 2,867 declared seeds pass it) and *too weak* in coverage: each seed's
**decoded region is much smaller than a block**, and the patch edits are concentrated, so
most code around an edit is untouched. The evidence ladder (E1…E8) at
`docs/research/61-romhack-analysis-bootstrap.md:188-215` classifies every vanilla entry:

| tag | claim | addresses |
|---|---|---|
| `E1_chunk` | containing 4 KiB block byte-identical | 32 |
| `E2_envelope` | the vanilla node's decoded envelope `[min_pc24, max_pc24+4)` byte-identical | 1,134 |
| `E3_head64` | ≥ 64 identical bytes from the entry | 169 |
| `E4_head16` | ≥ 16 identical bytes from the entry | 162 |
| `E5_head4` | ≥ 4 bytes (one instruction) — not emitted alone | 113 |
| `E6_broken` | entry bytes differ within the first 4 — not emitted alone | 2,988 |
| `E7_relocated` | ≥ 32 B (up to 128 B) of the body occur **exactly once** in the 4 MiB hack, elsewhere | 675 placed |
| `E8_reloc_head` | moved *and* edited: only a 48/32/24 B head matches uniquely | 397 placed |
| `X_outside` | outside the 3 MiB overlap | 4 |
| (no tag) | no evidence at any length | 2,029 |

Measured per-bank split of the 2,867 declared vanilla seeds
(`docs/research/61-romhack-analysis-bootstrap.md:222-250`):

- **$D4 is the only bank where the old rule was already complete** (12/12 chunk identical),
  exactly as `docs/research/58-romhack-scope.md:238` (§3) found.
- **$C1 and $C2 transfer well even though their blocks differ** — $C1 378/733 seeds (52 %),
  $C2 260/434 (60 %) still byte-identical over their decoded region or a ≥16 B head; the
  4 KiB rule saw 0 in both. The patch edits routines in place, it does not touch most of the
  block.
- **$C3 is the real loss**: 1,149 seeds, **nothing survives at its own address** (E1–E4 all
  0; 1,145 have different entry bytes); 215 re-anchored intact elsewhere, 115 by a unique
  head match, **819 with no evidence at all** — the single biggest hole.
- **$EE is a relocation story**: 106 seeds, only 24 valid in place, 50 found intact at other
  addresses.

### 1.3 The two rewritten banks are a *piecewise relocation you can undo*, not a rewrite

The "piecewise relocation" finding lives in `docs/research/61-romhack-analysis-bootstrap.md:262-278`
(the earlier E7 geometry: **24 distinct displacement values, 675 relocated, 170 routines at
exactly +1 byte**, landing bank = source bank in every case) and is turned into a bank model
in `t11work/WORKLOG_T9.md` §2 (the t9 worklog, on the build host):

- `c3geom.py` samples 16-byte anchors across vanilla bank 03 at stride 16. **41.4 % of the
  bank's content survives in the hack at all; 0.2 % where vanilla put it** (delta 0); the
  visible displacement deltas are mostly `+1`, `+95`, `+150`, `+144`, `+94`.
- A piecewise model of **15 segments** (8 with ≥ 8 anchors) explains where 84.4 % of all
  anchors that occur land; **undo the shift and 88.2 % of the modelled span's bytes are
  vanilla again, against 2.1 % with the shift left in** (`WORKLOG_T9.md` §2, "the measurement
  that decides it").
- The same measurement on the controls ($C1 69.8 % / $C2 85.1 % / $EE 87.2 % anchors
  surviving) shows $C3's behaviour is a *stronger* form of the same relocation the other
  changed banks show, not a separate phenomenon.

So the t8 conclusion's static shape — "**44.3 % of the vanilla control's node count**"
(`docs/research/62-romhack-abi-rung.md:14`) — is the honest number for a *byte-identical*
transfer before the shift model is applied, and t9/t10 push $C3 back toward vanilla only by
*reading entry addresses out of the hack's own code* (below). $C3's entry bytes are gone even
where its content survives a shift.

---

## 2. Routine matching by body (not by address): what the current tooling already does

This is the mechanical core of the transfer, and it is already implemented, verified, and
independent-spotted. The pieces:

- **Body match, not address match, is the rule.** `xfer.py` for each vanilla entry asks a
  byte question **ranked** — envelope identity (E2), head identity (E3/E4), then **a unique
  ≥32-byte body match anywhere in the 4 MiB hack** (E7), with a hit accepted only when it
  occurs exactly once (2 cases rejected as ambiguous, 2,424 absent;
  `docs/research/61-romhack-analysis-bootstrap.md:262-267`). Its systematic nature is a
  measured fact: 24 distinct displacement values, and the landing bank equals the source bank
  in every case — the signature of a patch assembler inserting code and shifting the rest.
- **The match is re-anchored, not assumed.** A relocated entry is named after its *hack*
  address, with the vanilla address kept only in the evidence comment
  (`docs/research/61-romhack-analysis-bootstrap.md:374-376`); the vanilla `emit = true` flag
  is **not** carried on a moved entry — `docs/research/58-romhack-scope.md` §3/§5 risk 2 is
  exactly the silent failure (compile the hack's bytes under a good vanilla name and call it
  a known routine). VANILLA-cfg seeds are carried only where the chunk or envelope is
  identical.
- **Separate, committed authority bridge.** `tools/hack_authority.py:1-9,37-45` derives the
  committed `authority/snes_advance_v1.7.authority.json` from the vanilla authority, carrying
  every vanilla instruction whose own **and** `--context 2` neighbouring instructions' bytes
  are unchanged at the same address, and splitting vanilla data regions around edits. It
  carries **no dispatch tables** (`:8-9`, "re-derive them with tools/add_dispatches.py on the
  hack ROM"). I verified the result: the committed hack authority's 41,533 instruction rows
  are a strict subset of the vanilla authority's 109,824, all **byte-identical at the same
  pc24** (computed just now), confined to 8 banks, with **zero** rows above `$F0+` and 4,627
  data regions.
- **ABI facts are carried only when the hack's own bytes justify them** — the t8 rung,
  `docs/research/62-romhack-abi-rung.md` passim. 6,063 vanilla calling-convention lines were
  re-tested against the hack's bytes and the hack's own t6 analysis; **1,179 carried** (of
  5,892 `exit_mx_variant`, 1,134; `exit_mx_at` 5 narrowed of 8; `exit_mx_set` 20/39;
  `indirect_dispatch` 20/124 = 200 of 1,726 targets; `ram_routine` 0/121), every line under
  an evidence comment naming its proof. Tiered so a consumer can strip the weaker ones:
  T1 = body identical **and** the hack's own run derives the width (792), T2 = body identical
  but only vanilla derives it — **the class that reopens a stopped caller** (165), T4 = body
  differs but the hack's own run derives the width (202, "a proof about the hack, not a
  transfer"). The ungated control (t8u) buys 225 more nodes but flips 253 t6 AOT nodes back
  to LLE-only — the gates are cost-justified, not decoration.
- **The mechanism that makes an exit fact buy anything** is the analyzer's
  `stop_on_unknown_callee_exit` (set `analyze.rs:1450`): a caller's decode stops at a
  `JSR`/`JSL` whose callee's return width is unknown (`decoder.rs:917,930`), because the
  post-call continuation cannot be forked without it; a proven width reopens it
  (`docs/research/62-romhack-abi-rung.md:69-78`). This is the whole mechanism; it is why the
  ABI rung's *direct_call* demand grew 8,184 → 11,901 (`summary_t8.tsv` appendix of the same
  doc).

**What the current tooling does not yet do** (stated honestly in the same docs):

- It does **not** undo a body-only match's *interior* edits: E7 requires a contiguous
  ≥32-byte match, so bodies edited in the middle are invisible to it
  (`docs/research/61-romhack-analysis-bootstrap.md` §8 "E2_envelope is not uniformly
  strong", and t9's §3(b): anchored interior searches found 186 unique ≥16-byte matches, 182
  landing where the shift model independently predicts).
- It does **not** transfer `ram_routine` (WRAM snapshots) at all — no ROM byte test can
  justify them; 121 dropped, and this also vetoes 13 dispatch tables whose targets point at
  `$7E` (`docs/research/62-romhack-abi-rung.md:118-127`).
- It does **not** run the game (no co-sim, no replay): every rung doc's "bytes are not
  behaviour" line, e.g. `docs/research/62-romhack-abi-rung.md:232`.

---

## 3. Which TEST EVIDENCE is transferable, and what breaks

### 3.1 The correct framing

The transfer question for *test evidence* is not "does the save load" but **"does this
replay/save exercise only code whose bytes and ABI are identical between the two images, and
is the harness still comparing the same thing?"** A co-sim compares the AOT side against the
*interpreter* side of **the same ROM** (`tools/cosim.sh:1-3`, README line 5-6: "co-simulating
the recompiled side against the interpreter side of the SAME ROM"). Two consequences that are
structural, not tuning:

1. **A clean co-sim on the vanilla image says nothing about the hack image directly** — the
   hack has its own 4 MiB ROM, its own authority, its own generated tree (committed as
   `port/src/gen-enhanced/`, `module_v2.c:20-37` carries `id="enhanced"`, `rom_size=4194304u`,
   the hack's `rom_sha256`). The runner's module registry **refuses a module whose
   `rom_size`/digest do not match the image** (`external/snesrecomp/runner/src/program_module.c:49-53`).
2. **A save file / replay is a *WRAM + input* specification, not a ROM specification.** The
   story corpus is 55 single-slot SRAM images + per-entry input movies
   (`tools/save_corpus.py:1-11,32-40`); the TAS playthrough is an un-trusted `.smv` input movie
   from TASVideos, `885,172` frames from power-on
   (`docs/status/2026-12-01-phase0-1.md:361-362`). The SRAM layout is a save-format contract
   between game code and battery; the *same* 8 KiB SRAM file is only a legal corpus entry for
   the hack if the hack's save code stores the same layout at the same WRAM flags.

### 3.2 What *would* make vanilla evidence carry (the necessary conditions, each measured)

- **The code it exercises changes nothing.** By §1.2, a large measured majority of the *node
  count* (t6: 6,124 of vanilla's 15,545, i.e. **39.4 %**; t8: 6,891 = **44.3 %**; t10:
  8,910 = **57.3 %** — `docs/research/61/62` ladders and `WORKLOG_T10.md:28-29`) is emitted
  from bodies that are byte-identical or a unique relocated copy at the *same decoded width*.
  If a given save's executed paths stay inside those bytes **and** those widths, the AOT
  output is the same function over the same bytes and the co-sim comparison is the same
  comparison. [INFERENCE: this is the *necessary* condition; it is not verified per save,
  because no per-save code-path accounting against the hack tree exists in the repo.]
- **The interpreted-observation model matches.** The `interp-stats` / coverage capture is
  keyed on `(pc24, m, x, e)` rows and on the generated dispatch, so a save that only touches
  unchanged-emitted code would produce **identical measured shares** only if the tree's
  node/width sets match — which is what §2's transfer actually guarantees for the carried
  classes. But the corpus's *purpose* (drive down the interpreted share by compiling the
  costly sites) is per-ROM; the vanilla corpus's top sites — e.g. the `$C3:1380–13CF` poll
  inside `C30003:M1X0` (`docs/research/19-playthrough-frontier.md` §10.4; README line 74-78)
  — are exactly the $C3 code the hack *rewrote*, so whatever the corpus validates about
  **those** sites validates nothing about the hack's replacements of them.

### 3.3 What breaks when the hack's new content is reached

1. **The $C3 ABI hole is wider, not narrower, the more the hack decodes.** Measured in
   `WORKLOG_T10.md` §1/§8: decoding 1,182 more nodes raised `unproven_call` from 671 to 1,091
   occurrences and `unproven_callee_exit` from 590 to 844; only **22 of 2,178** dropped
   exit-facts became provable from the hack's own run. The share of nodes carrying an
   unproven-callee-exit reason went **7.6 % → 9.5 %**. "More coverage of $C3 has revealed,
   not closed, the ABI gap." A save whose path enters a routine whose callee's return width
   is unproven forces the interpreter, which is a *correctness-neutral* fallback but a
   **coverage-defeating** one — the exact thing the corpus measures.
2. **The named risk already exists in the carried tree.** t8 loses six t6 node keys
   (`C10286/B2/CA:M1X1` + `$41` aliases), traces to a single carried table
   (`indirect_dispatch 450f 28 ptrtail` in `bankc1.cfg`); if the hack really reaches those
   handlers at M1X1 through `$C1:450f`, "t8 now models the path at M1X0 and the AOT code
   would behave differently from the interpreter" — `docs/research/62-romhack-abi-rung.md:43-50`.
   That is the **first thing any hack co-sim should exercise** and the single line to strike
   to A/B it.
3. **The replay *inputs* may drive a different guest trajectory.** The TAS was recorded
   against the vanilla game; if the hack changes timing, menu flow, or an encounter table
   reachable by the same inputs (and doc 06's inventory shows extensive $C3 menu + $C1 battle
   edits — `docs/research/06-hack-delta-crosscheck.md:80-92`), the same movie diverges from
   vanilla's trajectory. [INFERENCE, unmeasured: no hack replay has been run.]
4. **Save-format compatibility is a concrete, unverified risk.** The hack package documents
   SRAM/flag changes (Bestiary save/flags `$307fb7…` etc., `docs/research/06-hack-delta-crosscheck.md:22-24`)
   and the thesis corpus entry validity is gated on the *slot checksum* in
   `tools/save_corpus.py:28-30` — the slot checksum itself implies a save layout the hack's
   save code must agree with. No measurement asserts the hack writes the vanilla SRAM layout.
5. **Nothing has run a hack build yet.** The deliverables record: rung2's 435-node gen
   *compiles* into a static lib but the full-program link **fails** on symbol collision
   (unprefixed module), the fix being `--module-prefix enh --module-id enhanced`
   (`deliveries/romhack-build-2026-12-12.md`; `rh2-status.md` records the prefixed tree now
   linking with 757 `enh_bank_*` symbols and `module_namespace.h` 2048 defines). The `enhanced`
   tree is committed (`port/src/gen-enhanced/`), and `port/src/game_rtl.c:156,167-171` now
   registers it as a builtin variant when an enhanced module is linked and the ROM identity
   allows it. So the *plumbing* to run a hack build exists in the committed tree; **whether a
   replay/corpus runs through it is not measured anywhere here** (see "unknown" list).

### 3.4 The honest split: what the repo's own verdicts say

- `docs/research/61` §8: "**Node counts are not proof of correctness.** Nothing here ran the
  game. Byte identity proves the bytes at an address are the vanilla bytes; it does not prove
  the hack still calls them."
- `docs/research/62-romhack-abi-rung.md:10` (t8 bottom line): "**Byte identity is not
  behaviour — no co-sim ran.**"
- `WORKLOG_T9.md` §8 and `WORKLOG_T10.md` §10: same, verbatim ("No co-sim and no replay ran
  here … the corpus co-sim of a t10 build is the real gate and it has not run").

---

## 4. Concrete proposal: which vanilla evidence to inherit, which to re-derive

### 4.1 Inherit (byte-gated, already produced)

| Class | Basis | Carry under | Refs |
|---|---|---|---|
| Entry identities + names for E1/E2/E3/E4/E7/E8 bodies | body/envelope or unique relocated copy at the same width | exactly the rung t6/t7 evidence classes; `emit = true` only where chunk/envelope identical | `docs/research/61:188-215,221-250` |
| Vanilla instruction/authority rows (labels, per-instruction `source`) | byte-identical at same pc24 incl. context neighbours | already committed as `authority/snes_advance_v1.7.authority.json` via `tools/hack_authority.py:37-45` | `authority/*.json`, `tools/hack_authority.py` |
| ABI facts (exit width, dispatch tables) | hack bytes + hack's own run derive them (T1/T2/T4; t8's gates) | the carried 1,179 lines; a consumer may keep T1+T2 only (957 lines) when strictness matters | `docs/research/62-romhack-abi-rung.md` §3, appendix C |
| Vanilla **data regions** | unchanged bytes split around edits | `tools/hack_authority.py:58-70`; 4,627 regions in the committed authority | ditto |
| The **shift model** itself (piecewise relocation) | 16-byte anchor geometry with the ≥30-anchor / ≥50 % gate | rebuild per bank from the two ROM images (t9's `c3geom.py`); never hardcode a delta | `WORKLOG_T9.md` §2, `WORKLOG_T10.md` §2 |

### 4.2 Re-derive (do NOT inherit)

| Class | Why not | Refs |
|---|---|---|
| Vanilla **seeds whose entry bytes differ** (E6; 2,988 / 4,602 candidates) | the silent-shipping failure: compile hack bytes under a vanilla name | `docs/research/61:148-150`; `58` §5 risk 2 |
| **`ram_routine`** (121 + 13 tables + 40 WRAM targets) | runtime WRAM snapshots, no ROM byte test; analyzer aborts | `docs/research/62:118-127` |
| **$C3** (and the 2,029 no-evidence addresses) | no transfer reaches a rewritten entry; entries must come from the hack's own calls | `docs/research/61:426-428`, `WORKLOG_T9/T10` |
| **Dispatch tables** not byte-justified (104/124 dropped) | a table is a candidate list, not a completeness proof; wrong table corrupts the caller | `docs/research/62:27,232-233` |
| **Exit facts** not derivable by the hack (4,758 + 2,156 pending) | unproven width moves analysis in both directions (t8u flips 253); reopening requires the callee be *entered* | `docs/research/62` appendix C; `WORKLOG_T10` §8 |
| **Vanilla TAS / save movie correctness for the hack** | inputs drive a trajectory that the hack's edits (timing, menu, tables) may change; needs a hack-targeted replay | §3.3 above |

### 4.3 What test evidence to re-derive, and the cheapest correct first steps

1. **Run the corpus (and a TAS window) against a hack build** — the plumbing exists in the
   committed tree (enhanced module + variant registration, `port/src/gen-enhanced/`,
   `game_rtl.c:156-171`). No such run has been recorded; it is the entire price of an answer
   to §3. The first A/B: carry the t8 `bankc1.cfg:450f` table or strike it, and co-sim the
   `$C1:450f`-reachable window (`docs/research/62:43-50`).
2. **Re-derive the *corpus semantics* per ROM, not per save.** Keep the 55 SRAM slots (they
   are public SNES saves, `tools/save_corpus.py:8-10` — the SRAM layout is the concern, not
   the provenance), validate the hack's save code against the slot format (§3.3 item 4), and
   re-target the *input* movies to the hack's actual trajectory.
3. **Gate the interp-share claim on the same-manifest rule** the vanilla side already learned:
   compare `interp-stats`-against-`interp-stats`, never instruction-percent against
   cycle-percent (README line 22-36). The hack tree's manifest is `port/src/gen-enhanced/module_v2.c`
   (`program_digest 2f1d0dfb…`, `build_digest d3353357…`); any hack measurement must name the
   manifest it was captured on, exactly the discipline `docs/research/19-playthrough-frontier.md` §10.1
   enforced for vanilla.

---

## 5. Unknown list (explicit)

1. **Has any save / replay / co-sim ever run against a hack build?** No evidence in this repo
   or in the collab deliverables says yes; every rung doc says "no co-sim ran". Unless a
   sibling agent's artifact (peer `HackHarnessInventory` / `HackTestPriorArt`) records one,
   the answer is *unknown*, and it is the whole §3 gap.
2. **Does the hack write the vanilla SRAM layout to battery?** Doc 06 lists Bestiary
   save/flag addresses (`$307fb7…`, `docs/research/06:22-24`) but no measurement confirms the
   slot checksum `tools/save_corpus.py:28-30` would still validate an 8 KiB image written by
   hack code.
3. **Does a given vanilla save's executed code-path stay entirely inside unchanged-emitted
   bodies?** [INFERENCE in §3.2 item 1] — no per-save containment accounting against the hack
   tree exists.
4. **Which of the extra 1,131 entry addresses named by hack calls but outside $C3/$EE** (486
   phys 01, 367 phys 02, 259 phys 00 — `WORKLOG_T10.md` §10) matter: they were explicitly not
   emitted, so their effect on the hack's reachable set is unmeasured.
5. **The full 885,173-frame movie's validity for the hack.** The TAS was recorded on the
   vanilla game (Snes9x, `docs/status/2026-12-01-phase0-1.md:361-362`); no check confirms it
   stays in sync past the hack's edited scenes.
6. **$C3:1380–13CF (the vanilla top interpreted site, 15.94 % of the playthrough,
   `docs/research/19-playthrough-frontier.md` §10.4) is inside the rewrite** — what the hack
   replaced it with is not measured (its 1,537- vs-722-node delta between t6/t7
   `docs/research/61` §6 table is the shape, not the behaviour).

---

## 6. Files/line index of the citations used

- `docs/research/58-romhack-scope.md:72-77` (649/768 chunks), `:116` (1 041 names / 6), `:268` (2,484 symbols / 30), §3 + §5 (seed transfer, `emit=true` risk).
- `docs/research/61-romhack-analysis-bootstrap.md:11-15` (headline + caveats), `:148-150` (rejected wholesale carry), `:188-215` (evidence ladder), `:221-250` (per-bank), `:262-278` (relocation geometry), `:374-376` (name-by-hack-address), `:426-428` (re-derive $C3).
- `docs/research/62-romhack-abi-rung.md:10-14` (t8 headline 6,891 / 44.3 %), `:26-35` (carried vs dropped), `:43-50` (the $C1:450f named risk), `:69-78` (stop_on_unknown_callee_exit mechanism), `:118-127` (ram_routine / WRAM veto), `:232-233` (limits).
- `docs/research/63-vanilla-emit-region-paced-gap.md` (vanilla emitter gap; not a transfer blocker).
- `docs/research/06-hack-delta-crosscheck.md:80-92` (bank prioritised verification), `:22-24` (Bestiary save/flags).
- `docs/research/04-rom-intake.md:12-24` (HiROM 4 MiB, mapper verdict).
- `docs/status/2026-12-05-phase4-readiness.md:7-9` (241,517 + 217,464).
- `docs/status/2026-12-01-phase0-1.md:361-362` (TASVideos erokky 549M), `:896` (55 public SNES saves).
- `tools/save_corpus.py:1-11,28-40` (corpus construction + slot checksum), `tools/save-corpus-run.sh:1-43` (runner + per-entry gate), `tools/tas-run.sh:1-22` (movie + offset + absolute-path invariants), `tools/smv_to_input.py:1-8` (SMV format), `tools/idcmp.py:1-12` (headless-hash checker), `tools/dump-diff.py:1-20` (per-save divergence diff), `tools/rom_delta.py:1-15`, `tools/hack_authority.py:1-9,37-58`, `tools/cosim.sh:1-5`, `tools/fleet/hack_inventory.py:1-14`.
- `external/snesrecomp/recompiler-rs/src/bin/analyze.rs:1450` (`stop_on_unknown_callee_exit: true`), `recompiler-rs/src/decoder.rs:917,930` (callee_exit_known), `runner/src/program_module.c:49-53` (rom_size/digest gate).
- `port/recomp/bankc3.cfg:1063-1070` (the two committed $C3 `exit_mx_at` facts), `port/recomp/*.cfg` → 2,867 `func` lines / other directive lines (counted).
- `port/src/gen-enhanced/module_v2.c:20-37` (id, prefix, program/build digest, rom_size 4 MiB, rom_sha256); `port/src/game_rtl.c:156-171` (variant registration); `port/CMakeLists.txt:82-85` (gen-enhanced hook); `port/rom_identity.txt` (enhanced section).
- `docs/research/19-playthrough-frontier.md:13-18` (per-manifest corpus mid/unc/lle splits), §10.4/§10.5 ($C3:13xx top site, unnamed).
- `README.md:8-36` (baseline re-anchor 2.2640 % / 1.0781 %, axis note), `:46` (authority source / not vendored), `:89` (corpus covers 10.5 % of playthrough).
- `t11work/WORKLOG_T9.md` (§2 piecewise model; §4 gates; §8 limits), `WORKLOG_T10.md` (§1 t10 = 8,910 = 57.3 %; §2 S1/S2/S3; §7 independent check; §8 ABI widening 7.6 % → 9.5 %; §10 unknowns), `deliveries/romhack-build-2026-12-12.md` (rung2 link failure + fix), `rh2-status.md` (prefixed tree links, 757 symbols, 2048 defines).
