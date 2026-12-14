# Toward zero interpreted code, and toward a readable project

Two goals, one road. This records the approach settled on 2026-12-09, the evidence for it, and the
order of work. Tags: **[M]** measured in this tree/pin or by public doc, **[S]** proven by the
a sibling port of the same game (same game, same framework), **[I]** inferred.

## 1. The residual by arrival kind — the map that decides the tool

`FW = external/snesrecomp`. HLE_FUNC's own table (**[M]** `docs/HLE_FUNC.md`, fetched from
`RetroPortingToolKit/snesrecomp@main`):

| arrival kind | generator route | `hle_func` route |
|---|---|---|
| compiled caller | declare widths / promote the body | **yes** — "Every compiled caller of the routine calls the replacement" |
| interpreter `JSR`/`JSL`/`JSR (abs,X)` | declare widths + dispatch row | **yes** — bounces to the dispatch row |
| interpreter `JMP`/`JML`/branch/fall-through | arrival door / dispatch config (framework work) | **no** — "the ROM bytes run" |

The doc states the remedy for the third row itself: *"make the jumping code AOT-eligible, or move the
replacement to the routine the interpreter calls."*

Consequences:
- **HLE covers any routine reached by calls, from either tier, completely** — no width declaration, no
  gap discovery — and yields hand-written, readable C. So for that slice, HLE is both a coverage tool
  and the readability tool.
- **HLE cannot cover tail arrivals.** The measured class "no body, and no recorded gap" is exactly
  that shape, so the **arrival door stays on the critical path** for the deep remainder.
- `entry_hook` is observation only (it fires on interpreter-side entries; compiled callers never pass
  through it). `mod_hook` changes behaviour in both tiers but keeps the routine compiled, so it
  **never** reduces the share — it is a feature lever, not a coverage lever. `mod_operand` is
  generation-time and refuses status/control operands.

## 2. What is modifiable today, and what is derived

**[M]** Hand-written: `port/src/main.c`, `game_rtl.c`, `customization.c/h`, `host_contract.c`,
`gen_stubs.c` (449 B), `variables.h` (414 B). Analysis inputs: `port/recomp/symbols.toml` (the source
of truth) and `bank*.cfg` outside the `>>> BEGIN symbols.toml` markers.

**[M]** Derived, never hand-edited: `port/src/gen/*.c` (git-ignored), `port/recomp/funcs.h`
("Do NOT hand-edit"), the generated block inside each cfg. Enforced by `tools/check-no-rom.sh:44-52`
(which also fails a commit carrying disassembly names), `tools/directives-check.sh` (add-only
regeneration, ADR 0029) and `tools/gen-lock-check.sh` + `port/gen.lock`.

**[M]** The sanctioned extension surface is unused here: `hle_func` appears **0** times in
`port/recomp/*.cfg`, `RecompReturn Hle` **0** times in `port/src/`, and the port registers only
host-side hooks. The framework already exposes the hooks it would need (`runner/src/desktop/host_main.h`:
`prepare_frame`, `draw_frame`, `after_run_frame`, `native_widescreen`, `mods_provider`,
`keep_pacing_debt`, …).

**[M]** The port's one existing guest-visible policy hook is `snes_set_rdnmi_survives_nmi_handler(true)`
(`game_rtl.c:187`, modelling `EventCmd_f0` at `$C0:B7A0`) — the same NMI-poll family the sibling had to
patch in the framework, and the family our idle-poll replay addresses.

## 3. Naming and the ABI

**[S]** The sibling proves readable names are achievable without behaviour change: a label table is
merged over address-derived names, *"349 of 367 generated files are byte-identical, the other 18 differ
only by those names and the alphabetical order of each translation unit's forward declarations; the
analysis is unchanged."*

**[M]** Our tooling already exists: `tools/import_symbols.py` (2,436 JSR/JSL entry points, 2,405 named,
behaviour-neutral), `tools/local_names.py` (GPL-3 names never committed; non-`sub_` names pass through
both directions — the safe zone a name policy grows into), `tools/export_ca65_authority.py` (109,481
insns, 98.9 % of bytes classified), and the framework's `tools/disassembly_layout.py`, which exports a
**committable layout containing no ROM bytes** — absent from `port/recomp/` today.

**[M]** The ABI hazard, measured: `funcs.h` declares five forms of every function
(`header:8-13`, "2873 functions … 5 decls each") while `port/src/gen/` defines only the analysed variant.
A hand-written call to another variant therefore compiles and fails at link. Nothing in `port/src/`
includes `funcs.h` yet, so the ABI can be **designed** rather than repaired.

**[M]** A human can name functions today, and it is cheap: `name = "MyName"` on the `[[func]]` record in
`port/recomp/symbols.toml` — or a `name <addr> <name>` / `symbol <addr> <name>` directive in a bank cfg
(`recompiler/v2/cfg_loader.py:18,25,28-30`) — reaches the emitter as `entry.name`
(`recompiler/v2/emit_bank.py:129`) and survives `tools/local_names.py`, which rewrites only `sub_`-style
names. Names are otherwise entirely address-derived: `naming.py:3` produces `bank_BB_AAAA`, `naming.py:10`
the `_MmXx` variant suffix, and each cfg `func` line is synced from `symbols.toml`
(`tools/sync_symbols.py:156`).

**[M]** Two mechanisms erase names, and both are deliberate:
- `tools/local_names.py strip` rewrites every readable name back to `sub_BBAAAA` before commit;
- `tools/check-no-rom.sh:48` fails on "disassembly-derived names in committed symbol files".

Consequence, measured: the committed table is 2470 `[[func]]` records, **all** `sub_*` except
`I_RESET`/`I_NMI`. The generated C reads `RecompReturn sub_C00564_M1X0(CpuState *cpu)` and the dispatch
row is `{ 0xC00566u, 2, sub_C00564_M1X0, 2 }` — the poll site, unnamed, although `WaitVblank` is a
`type=lab` in the disassembly at `$C00564`.

**[M]** The readable table is **not** destroyed, and the tool that makes it is committed — the earlier
reading of this section was wrong, and the correction matters more than the original claim. Measured:

- `tools/import_symbols.py` carries a committed `--with-names` flag (`:144`), and its own comment states
  the design (`:168`): such names are "applied locally at build time by `tools/local_names.py`".
- Regenerated on 2026-12-09 into `build/name-overlay/symbols.dbgnames.toml`: 2444 `[[func]]`, **2413
  readable** — `WaitVblank`, `PlaySfx`, `Decompress`, `LoadWorldMap`, `HexToDec`, `PushDP`,
  `CheckBattleWorld_ext`, `DoPoisonDmg_ext`, `LoadMapCharGfx_ext`, … An earlier generation survives at
  the AOT build's `symbols.toml` (sha `e2aae03f17e2fa04`, 2026-12-06 00:42): 2440 funcs, **2406
  readable**.
- The `_far` / `_ext` / `_set` / `_poi` forms (53 / 28 / 33 / 20 occurrences in the regenerated table) are
  the **ca65 `.dbg` label conventions themselves**, not the LLM survey this section previously inferred.
- The committed table is the same address set with names stripped: 2471 entries, **0 readable**
  (`port/recomp/symbols.toml`, sha `faba17dc6d75f2c7`).

**[M]** The gate is a **licence** gate, not a ROM-derivation gate: `tools/check-no-rom.sh` states the
decision in its own comment — *"GPL-3 disassembly names stay local (decision: address-only names in git,
`tools/local_names.py`)"* — and fails any committed `name =` that is not `sub_BBAAAA` or a framework
vector name.

Consequence, and this is the direct answer to "how do we get a readable, modifiable project": **a
developer already can, locally, today.** `tools/import_symbols.py --with-names` plus
`tools/local_names.py apply` produce a tree whose generated C reads `WaitVblank` / `Decompress` /
`LoadWorldMap` instead of `sub_C00564` — no policy change, because that is precisely the designed local
workflow. What remains blocked is **committing** those names, and the blocker is GPL-3 provenance, not the
private-repo ruling that covers ROM data. So anything *committed* must be either our own naming or an
explicit owner licence decision; the local path needs neither, and the byte-diff proof is what makes
either one safe.

**[M]** And the obvious fallback is closed too, which is worth stating because it was the next thing I would have tried: the LLM routine survey (a 4,177-row generated list) is **itself a derivative of the GPL-3 disassembly**. The tool embeds the `.asm` text verbatim in its prompt (lines 31-49), announces in its own system text (26-28) that it reads "ca65 assembly from a Final Fantasy VI disassembly", and accepts a row **only if its label literally occurs in that chunk** (105-150); 2639 of the 4177 `suggested_name` values are simply the label copied through, the rest are derived from it, and `ram_reads` carry `::` names taken from the GPL map-file symbols. So the survey is not a committable name source either. A committed name table must be **authored by us from non-GPL evidence** — our captures, our measurements, our own reading of behaviour — and provenanced to that authorship. The free path, local readability, is unaffected and needs no decision.

**[M]** The reproducibility gap recorded as blocking the byte-diff proof is **not demonstrated for this
tree**, and the way it was previously characterised is wrong. `docs/status/2026-12-06-way-forward.md:483-486`
describes 114 of 404 emitted `.c` files differing in size between two regenerations — but that pair belongs
to the **sibling checkout** (branch `ffvi/live-presence`, `port/gen.lock`
`manifest_digest 5dede0b5…`, 407 files / 660,708,243 B), which is now a gutted git worktree carrying **zero**
generated files and no `gen.lock` at all. This repo regenerated on 2026-12-09T07:26Z into a **different
program**: `manifest_digest b89264651981f4b6…`, **93** `.c` files + `program_manifest.json`, 154 MB,
`emit_mode = all`. Measured here: the 93-file tree's manifest is stable across repeated passes
(`6d540577…` for the `.c` set, `36ac01af…` including the manifest, `7f7c2eee…` for the 54-line live
overlay — the earlier "manifest variance" was harness counting error, 95 lines with header versus 94
without versus 55 for the overlay).

So the honest status is: **unproven in this tree, not disproven.** The two-run test has still not been run
here — the last attempt consumed its budget on scoping and never executed it. What is known is that today's
generation is 4× smaller than the one the observation came from and its baselines are stable, so the
byte-diff proof is worth attempting rather than assuming blocked. The remaining test is cheap: regenerate
today's tree two or three times with varied `PYTHONHASHSEED` and compare whole-tree hashes. If it does
differ, the suspect list is already enumerated — unsorted iteration in `decoder.py`, `emit_function.py`,
`link_closure.py`, `pointer_recovery.py`, `lowering.py` — and the generation pipeline to bisect
stage-by-stage is: `local_names.py` → `infer_entry_widths.py` → sed promotion →
`ingest_disassembly_authority.py` → `infer_exit_widths.py` → `exit_pass.py` / `exit_variant_pass.py` →
`prove_exit_widths.py` → `dispatch_from_capture.py` → `ram_routines_from_capture.py` →
`snesrecomp_cli.py generate`.

## 4. Measurement provenance — a rule, not a nicety

**[M]** An 885k playthrough at 1.5657 % and 20k story windows at 2.74–40.16 % (mean 14.12 %) are **not
comparable**: on identical corpus work (+0.0027 % guest cycles) interpreted cycles differ **4.6×**
because a different generated program ran it. Decomposition of the 9× gap: build/program identity
≈4.5–5.5×; sampling bias ≈2–3×; denominator, flags and window effects 0. This workstation's on-disk
binary is not the one that produced the runs (`dcf526c2…`, 39,457,688 B, `emit_counts=true:2470`, versus `57fd00c4…`, 45,631,000 B, 4360 manifest nodes).

Therefore, binding:
1. every share figure carries **ROM sha256 + generated-program digest + executable sha256** — the
   capture identity defined in the framework's `docs/COVERAGE_FEEDBACK.md`;
2. never compare a playthrough figure with a corpus figure unless both carry the same build identity;
   the corpus spans 2.8–96.6 % inside one program, so it is a correctness sample and never a timing
   gate;
3. the share is dominated by **which paths are allowed to be interpreted**, not by subsystem;
4. when two artifacts disagree, suspect build identity before the measurement path.

## 5. The readable ladder (what a person can change, by stage)

| # | Then a user can modify | Cost | Gate | Confidence |
|---|---|---|---|---|
| 0 | host-hook QoL in `port/src/`: `after_config`/`before_run_frame`/`prepare_frame`/`draw_frame`/`native_widescreen`, new `qol_*.c` reading WRAM by named offset, default off | hours, no regen | with the feature off the replay is byte-identical | **[S]** |
| 1 | a WRAM name table in `variables.h` + one evidence note per address | 1–2 days | nothing generated | **[I]**, seam **[M]** |
| 2 | readable names in the generated program — **available locally today** via `import_symbols.py --with-names` + `local_names.py apply`; *committing* them is a GPL-3 licence decision | hours to do locally; a licence call to commit | the sibling's byte-diff test (which needs the reproducibility gap closed) | **[M]** |
| 3 | a stable ABI header for the named+promoted subset; `gen.lock` digests as the change gate | days + one policy decision | link + replay | **[I]**, hazard **[M]** |
| 4 | one routine reimplemented in C via `hle_func` | days each | byte-identical replay + co-sim; **keep an LLE build selectable** (policy) | **[M]** documented, unproven here |
| 5 | `mod_hook` per PC and `.snesmod` feature packages | per feature | as above | **[M]** upstream-tested, unused here |
| 6 | engine and content: field camera/window, event-script logic, new scenes | weeks–months | co-sim + frame oracle | **[I]** |

Known ceilings, stated plainly: matching decompilation is ruled out on the record (no 65816→C compiler
produces matching output; `docs/research/01` §3.3) — the sanctioned route is *decompilation by
replacement* via `hle_func`, already scheduled as `docs/plan/phases.md` Phase 6.1 (battle formulas, the
event interpreter, the menu); the event script is ~200 kB (~7 % of the ROM), reassembles byte-for-byte
but is only partly reverse-engineered, and the reference warns that modifying it "will likely cause the
game to crash"; a wider field is engine work on the camera clamp and tilemap window.

## 6. Order of work

- **P0 — config tail: done, by exhaustion rather than completion.** Measured 2026-12-09: five of the hot
  owners are already compiled and already `aot_eligible` with no blocking reasons (`WaitVblank`×2,
  `MenuNMI`, `MenuLoop`, `CheckEntrances`) and still carry ~35 % of the playthrough capture, so a new row
  cannot move them; seven more have **no manifest node at all** and need a *proven* entry width before any
  row is safe, which is a derivation task
  (`docs/status/2026-12-09-config-tail-exhausted-residual-is-inside-compiled-functions.md`). The repo's own
  pre-screen tool agrees — `tools/callgap_from_capture.py` emits zero directive lines and documents itself
  as "the honest result is an empty candidate file". Rows are still the cheapest lever where they apply;
  they no longer apply to anything hot.
- **P0.5 — the mechanism question: ANSWERED, and the fix is a schedule change, not a port.**
  The census measured the shape (`docs/status/2026-12-09-the-residual-is-mid-extent-inside-compiled-extents.md`):
  **87.65 % of the opening window and 95.31 % of the playthrough residual is kind (c), a PC inside an
  `aot_eligible` extent reached mid-body by branch/fall-through**, and the `hle_func`-addressable classes
  (a+b) total only **2.16 %** of cycles. The mechanism is
  **declared idle-poll laps replayed in the interpreter** (`docs/status/2026-12-09-the-mechanism-converged-poll-laps-replayed.md`):
  95-100 % of the hot owners' interpreted work is interior, and with polls disabled the boot window's share
  rises from **30.40 % to 81.48 %** — i.e. the replay is what fast-forwards this work, and where it does not
  fire, the interpreter runs the lap.
  **The fix is NOT the declaration**, contrary to an earlier revision of this item. A bridge read shows the
  replay cannot fire from a compiled entry at all: it runs inside the interpreter's step loop, and (i) the
  epochs the detector requires are only bumped by interpreted reads, so a compiled lap's flag read leaves
  them unmatched; (ii) the compiled body's only exit is the deadline yield, after which
  `interp_tier_run_call_frame` sees `s_lle_unwind_active` and returns UNWIND, so the interpreter run below it
  never starts; (iii) even if entered, the state key demands full CPU equality while the lap's `A` changes
  exactly when the flag flips — the transition the replay exists to catch. Declaring heads changes only the
  compiled side and is expected to be inert on cost; the already-applied slot-cap raise alone changes
  nothing and should not ship.
  **The lever is NOT a spin fast-forward — that road is closed too, by the same care that closed the first
  two.** The lap is a **4-PC cycle** (`0564`/`0566`/`0568` plus whichever arm the NMI landed in), so a pass
  over one interpreted step covers only one PC; covering the cycle requires recognising the back-edge target,
  i.e. **reading the ROM bytes at `0x0568`**, which on an S-DD1 cart needs the bank mapping obtainable only
  through the same `bridge_bus_read` that bumps the epochs. So it is not shortcut-free: it performs the same
  bus reads and pays the same per-iteration cost, with fewer interpreted steps and *not* fewer bus reads. It
  would therefore move cycles between counters rather than remove work, and a falling share would be **step
  attribution, not cost** — not worth a fork commit, a pin move, both fingerprints and a deploy.
  **The veto question is ANSWERED: the veto is correctness-critical, and the residual is legitimately
  interpreted.** Its own comment (`interp_bridge.c:273-279`; more explicit on `ffvi/dev`) records that a resumed
  compiled lap *"spun to the deadline with the beam synced lazily instead, so the line's HDMA and refresh
  stalls landed on other instructions and the run parted from the interpreted one (FF III hour TAS, frame
  10,669: resume at the WaitVblank beq)"* — this game's own reproduced divergence. No device answers either
  wait (an NMI sets the flag), so there is no per-poll distinction to relax. And the veto and the replay are one
  system: the veto keeps the laps **interpreted at all**, and the replay *exploits* that independently — it
  needs the laps in the tier it observes, not the veto itself. Remove the veto and the replay never fires,
  while the compiled body's deadline exit yields `UNWIND` from a half-consumed frame. So **the bridge/host side has no lever left on this class**; the remaining lever is a
  **recompiler-side deadline-aware wait intrinsic** (recognise the wait pattern in the program, emit a call
  that spins to the deadline), which needs an **emission change** — a feature with its own acceptance, not a
  schedule tweak. **The residual's own split, measured** (`build/midextent/FINDING.md` §4, tightest-extent
  basis): ~**53.3 % plain interiors** and ~**15 % truncated continuations** — *corrected 2026-12-09:
  `build/midextent/FINDING.md` §4's "52.59 M / 32 %" is **not reproducible**; it mixed
  `truncated_call_continuation` with `unproven_callee_exit` and read a reversed
  `interpreted_insns`/`interpreted_cycles` header. Re-measured class cost is 95,373,851 cycles opening /
  54,292,269 playthrough, ≈15 % of the 631,019,767-cycle residual. Evidence:
  `build/trunc-continuation/FINDING.md`* — the latter being the
  `truncated_call_continuation` disposition (`analyze.rs:636-655` → `lle_only` at `:877`, emitted through
  `_goto_or_return`'s `_lle_tail_stmt` hand-back at `emit_function.py:1456-1584`). So the single largest
  identified remaining road is **compiling the continuation** for the truncated class, on the recompiler side,
  with the width-guard option as its bounded helper. Note that the poll-lap family is a *separate, smaller* line
  item (10.92 % of the playthrough vs the mid-extent class's 95.31 %), not the explanation of this split. Full verdict:
  `docs/status/2026-12-09-the-verdict-the-residual-is-legitimately-interpreted.md`. This does **not** block
  P2/P3: the readable-C goal runs on the `hle_func`/ABI route, and the residual is itself only 1.5657 %.
  **Shipping order, if anything on this road ever ships**: fork commit → pin move in the web platform
  (`external.ff3.pins`) → re-record **both** titles' core fingerprints
  (`platform/core/core-fingerprint{,.ff3}.txt`, whose own rule is to take the pin and the record in the same
  change) → then `build:native`/`publish`/`deploy` as for iter4. The snapshot `abi` segment must **not** move;
  if it would, the cost is a reset of every in-progress room and lobby-visible save and that is an owner call,
  not a shipping detail.
  **Consequence for P3**: a hot-routine port cannot be valued by interpreted-share removal on this class — the
  port's only unpriceable component is the DRAM refresh tax (beam-anchored, charged per interpreter step,
  watermark advanced only by the caller's charge, `advance_parked` exempt), which needs a fork export to
  price. So the port is re-targeted to the **readable-C goal** on a small non-hot routine, and the
  per-PC/per-routine distinction still holds for any routine whose entry is called.
- **P1 — provenance-tagged census.** **Done for the opening window and the playthrough aggregate**, with the
  structural limit stated (measured basis ≈1 % of cycles; a direct `JMP`/`JML`, a branch or a fall-through
  leaves no capture record). **The measured split for segment 1** (`build/census-arrival/`, exact to the
  cycle: `f=110648 ins=50497032 cycles=187968861 of 4956937252`): kind (c) **87.65 %**, no-node 5.20 %,
  (a) compiled entry 1.33 %, (b) measured `call_gap` 1.04 %, and **`hle_func`-addressable 2.57 %** — the
  ceiling on the hand-port road, though real: kind-(b) targets are verified opcode-by-opcode
  (`$C1:44BB` two `$20` sites at 297 k cycles, `$C1:01FB`/`$C2:0003` via `$22`, `$C1:44FD` via `$FC`)
  and `hle_func` takes effect at all of them. **Corrected 2026-12-09**: a `force_lle`
  pin for `$C1:369F`/`$C2:2095` was named here but **does not exist at tip** — zero hits across
  `port/recomp/*.cfg`; it survives only under an uncommitted build, not the build input. The measured floor for
  kind classification is only 1.05 % because the capture records kind only for `call_gap` and indirect
  `goto_gap`; rows carry `measured` vs `inferred`. The idle-poll PCs are settled statically: `$C0:0566/0568`
  and `$C1:1A26/1A28` have **zero** inbound jumps/branches/JSRs in the authority, only fall-through and
  back-branches, so `hle_func` cannot apply there and the door is the extent head (`$0564`/`$1A24`).
  Per-window splits for the other seven windows still need captures from harvest
  states, and are worth having only if a plan item depends on them.
- **P2 — naming and ABI.** Readable names locally are free today; a *committed* table must be authored by
  us with non-GPL provenance. The ABI header plus a stable regeneration are the enabler for both routes.
- **P3 — `hle_func` the hot, understood, call-reachable routines.** **Bounded by the census until the
  routine-level rollup lands**: the hle-addressable classes are 2.16 % of playthrough cycles *measured per
  PC*, and the per-PC figure is not a per-routine verdict — a routine entered by `JSR` is replaceable in
  full at its entry, interior wait loop included, so hot routines whose entries are class (a)/(b) remain
  fully addressable and the port below is justified pending that check. Where an entry is reachable only
  through class (c), the lever is compiling the continuation or the poll fast-forward, not a port.
  `WaitVblank` is the largest single line item in the capture it comes from (≈13.8 % across its two
  instances — an **interpreted-instruction** share of **one capture's interpreter total** (program
  `5dede0b5…`), *not* cycles and *not* the 885k denominator that produces the 1.5657 % headline; the two
  shares have different numerators and denominators and do not subtract) and already
  compiled, so hand-written C is the only lever that moves it. Each port: byte-identical replay, LLE build
  retained, cost measured. **The mechanism is now proven**
  (`docs/status/2026-12-09-hle-func-is-proven-end-to-end.md`): `hle_func <pc16> <name>` in a bank cfg
  outside the generated block yields four forced variants, a dispatch row, a `$00` mirror and rewired
  tail-call sites — the last of which is how a compiled caller's tail arrival stops entering the
  interpreter. A delegating stub replays byte-identically (0 of 3,501 frames differ); the return contract
  must pass `RECOMP_RETURN_LLE_UNWIND_BASE` through rather than decrement it; and only the alias and
  `M1X0` are defined, so typed variant calls link-fail. First real port: `WaitVblank` (`$C00564` and
  `$C11A24`), accepted when the 885k share falls with `of` unchanged at 40,302,065,620.
- **P4 — the pace/arrival remainder**: the idle-poll fast-forward (host-side, in flight), the WRAM resume
  refusal, and the arrival door for tail arrivals from LLE. The `hle_func` mechanism already rewires
  *compiled* callers' tail-call sites into compiled code; the interpreter's own `JMP`/`JML`/branch and
  fall-through arrivals still enter `interp_tier_dispatch_tail` and remain the open part.

The thesis in one line: **past roughly 1.4 % the only sanctioned route to zero runs through hand-written
C for hot routines, which is the same work as the readable project, and it starts by naming things.** The
P0 verdict above is that sentence, measured.
## 7. Appendix — the multi-machine measurement gate, as operated

The six checks applied whenever a candidate is measured on more than one machine (kept in the multi-machine report §11, which is git-ignored, so recorded here to survive): (1) per-row `exe_sha256`; (2) `prog_sha256` + manifest
`nodes`; (3) all nine data columns present; (4) `refusals.txt` empty — an entry means a machine silently skipped
work and voids the merge; (5) per-segment `of` agreement; (6) **`of` equal to the absolute 40,302,065,620 at
f=885173**, because check 5 alone cannot catch both machines running the same wrong movie.

Two readings settled 2026-12-09 and worth keeping:

- **Check 1's source.** `summary.tsv` carries six data columns and **no** identity columns by design; on a
  single leg the authoritative executable identity is `build.sha256` written beside the executed binary.
  the script adds machine/exe/prog/nodes columns, and §11 step 2 calls the sidecar
  "authoritative per machine". A leg-level row without identity columns is therefore not malformed.
- **Check 5 on one machine.** The purpose is "same movie, frame-for-frame". With no second machine, the correct
  substitute is the boundary ladder agreeing with the **prior proven run's** ladder — iter4's, which shares
  both the movie and the program digest `b8926465…`. Wording: *machine-to-machine where a second machine exists,
  prior-run ladder otherwise*.

Method lesson recorded because it cost a round trip: the six-check gate lives at the multi-machine report
  **§11.1 "The six-check trust gate"**, whose heading is a **`###`** sub-head under §11 — so a `grep '^## '`
"proved" the section absent when it was there. Search with `grep -n '^#\{1,3\} '` before concluding a section
is missing, and prefer re-reading a document to quoting it from memory.

**Harness defect found 2026-12-09 (fix pending, recorded here because the work dir is git-ignored).**
the script's `acquire_lock` writes `$$` as both the lock filename and its sole content, and then tests a
held lock with nothing but `kill -0` on a bare stored id. Inside a delegated run `$$` is **not the delegated run's id but the
  parent session's**, so the entry stays "alive" for the whole session and the machine is locked out permanently — an
  entry was observed naming this machine's own runner process (2d04h uptime). Two consequences worth
keeping: (1) the lock must test **the process's command line** (or record an artefact-derived string), never
`kill -0` alone; (2) the same shell-semantics trap has now produced **four** process-identity-related casualties in this
project (a bogus `$!` from a temp shell, two process-liveness checks on reused process ids, and this one), so the rule is
absolute — identity comes from a command line or an artefact the job must write, never from a bare stored id.
