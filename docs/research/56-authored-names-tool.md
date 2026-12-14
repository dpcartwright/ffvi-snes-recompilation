# 56. Authored names: a tool that names routines from our own evidence, and the name it can commit

Status: **mechanised, runnable, gate-proven** for one bounded bank. 2026-12-11.
Tool: `tools/author_names.py`. Output: `build/naming/staged.toml` + `build/naming/staged.toml.name-lines`
(both git-ignored). Companion to `build/naming-value/FINDING.md` (which proved the pattern for a
single name) — this is the machine that authors the rest, with one evidence line per name.

## 1. The provenance rule, restated from the source (it is the whole point)

`tools/check-no-rom.sh` (the commit gate) fails a commit when:

```bash
named=$(git grep -hE '^(symbol|func) [0-9a-fA-F]+ ' -- 'port/recomp/*.cfg' \
          | awk '$3 !~ /^sub_[0-9A-Fa-f]+$/ && $3 !~ /^I_(RESET|NMI|IRQ|COP|BRK|ABORT)/' ...)
named+=$(git grep -hE '^name = ' -- port/recomp/symbols.toml \
          | grep -vE '"(sub_[0-9A-Fa-f]+|I_(RESET|NMI|IRQ|COP|BRK|ABORT)[A-Za-z_]*)"' ...)
```

i.e. the only name a **committed** `port/recomp/symbols.toml` `name =` or a
`port/recomp/*.cfg` `symbol|func` line may carry is `sub_BBAAAA` or `I_*` (`docs/STATUS.md` §5.2).
`tools/local_names.py` (the commit-side eraser, `KEEP={"I_RESET","I_NMI"}`) enforces the same
boundary on the build side. The readable names that exist (`WaitVblank`, `MenuNMI`,
`UpdateCharGfx`, …) all come from `everything8215/ff6` (GPL-3) and are injected locally into
`build/` by `local_names.py apply`; none is committable. **Nothing in the tree authored a name
from our own evidence** — `build/naming-value/FINDING.md` §5-6 proved the *pattern* for one row
(`MenuListScrollStep`, `$C1:1369`) but there was no machine.

The committable class (§5.2 table):

| source of a name | committable | why |
|---|---|---|
| **authored name from ROM bytes + our captures/replay, with its own evidence line** | **yes** | no GPL claim; the gate's allow-list still never sees it (below) |
| `I_RESET` / `I_NMI` scaffold labels | yes | whitelisted by the gate regex |
| everything8215/ff6 `.dbg`/`.map`/note labels | no | GPL-3 text (owner decision 2026-12-02) |
| the LLM routine survey (`build/fleet/routines.accepted.jsonl`) | no | embeds the GPL `.asm` in its prompt; accepts on label occurrence |
| any `build/` artifact / `nm` symbol name | no | it *is* the local GPL overlay |

## 2. The committed channel (why the gate stays a fixed point)

The FINDING pilot proved and this tool reuses: a `[[name]]` table in **`port/recomp/names.toml`**
is invisible to the gate (it greps only `port/recomp/symbols.toml` and `port/recomp/*.cfg`), and a
**`name <hex16> <Name>`** hand-section line in a bank cfg is not caught either (the first gate
grep matches only `^(symbol|func) [0-9a-fA-F]+ `, not `name `). Both were committed in the FINDING
pilot with `check-no-rom.sh` answering `ok` (exit 0):

- `port/recomp/names.toml` — the evidence-bearing record (`name`, `pc24`, `entry_m`/`x`,
  `shape`, `registers`, `calls`, `capture_hits`, `evidence`), the file a reviewer reads to
  reproduce a name.
- the `name <hex16> <Name>` line — the consumer-facing side the analyzer's hand directives and a
  future emitter build against.

`tools/author_names.py` emits both as **staging** files (`build/naming/staged.toml`,
`build/naming/staged.toml.name-lines`). It never writes into `port/recomp/symbols.toml` and never
adds a `symbol`/`func` line carrying a readable name — both would trip the gate and both would be
erased by `local_names.py strip`, exactly as `FINDING.md` §4 rule 5 requires ("the gate must
remain a fixed point" and "the inverse invariant: `strip` rewrites a committed authored name back
to `sub_*` — so authored names must live in a file the strip/apply tools do not touch").

## 3. What the tool reads (its ONLY inputs — nothing else is evidence)

The authoring inputs, all already committed or captured by us:

1. **the ROM image** (`vanilla/ff3_us_v1.1.sfc`, sha `10eccc5d2fab…`) — read for **bytes only**;
   no byte is ever printed or transmitted.
2. **our authority walk** (`authority/ff3_us_v1.1.authority.json`) — every instruction's
   bytes and its source label. This is our own disassembly-authority (a SNES instruction map the
   project built), not the GPL `.dbg`.
3. **our generated program manifest** (`port/src/gen/program_manifest.json`) — node entries,
   their width variants, extents, demands, disposition; the program identity `c9pk28 0c352275`.
4. **our tier-2 captures** (default `build/levers/capcorp-c9pk28s18`) — `discoveries[]` inbound
   call counts at each entry (same program digest as the manifest; the tool folds only matching
   programs — see §7).
5. **our committed symbol table** (`port/recomp/symbols.toml`) — the `[[func]]` rows for the
   entries (name, width, emit, note). Read for context and to bind a name to a committed entry.

The tool never reads the `.dbg`, the `.map`, the notes, `build/`, or `nm` output **as name
sources**. It reads the `.dbg` + notes only to build the **GPL-reject vocabulary** (§4 R4): a set
of words that, if a proposed name contains one, rejects the name. That is a *negative* check, not
a source.

## 4. The five rules, as implemented (each maps to a code path in `tools/author_names.py`)

The FINDING's five rules, made mechanical:

**R1 evidence-first.** Every name token comes from a record the tool re-derives here:
- the *shape verb* comes from the byte-level scan of the routine's own ROM bytes —
  `io_write`/`io_read`/`io_mixed` when it does `$21xx`/`$42xx` absolute stores/loads,
  `call_only`/`call` when its only non-data byte evidence is a JSR/JSL target;
- the *register words* are the $21xx/$42xx registers it touches (from the SNES register map, §5);
- the *callee address* (only in the `call_*` shapes, where it IS the function) is the JSR/JSL
  target re-derived from the bytes.
A name with no evidence row is not emitted.

**R2 machine-checkable.** Each token is cross-checked against the authoring source when the name
is built and against the evidence table when it is emitted. The `evidence` one-liner in every
`[[name]]` block is exactly the derivation, e.g.
`shape=io_write;regs=2115:w,2116:w;calls=C01D90;branches=3`. A reviewer can rebuild the name from
that string plus the SNES register map, with no disassembly lookup.

**R3 non-trivial.** The name must not be a bare address (`sub_`/`0x`/`$BB:AAAA`/6+ hex), and its
stem (before `_$BBAAAA`) must not be a bare generic verb (`loop`, `wait`, `check`, `do`, `run`,
`handle`, `process`, `sub`, `task`, `exec`, `call`, `exit`, `return`, `helper`, `util`, `main`,
`entry`, `handler`, `routine`, `worker`, `step`, `tick`, `update`, `init`, `reset`, `clear`,
`get`, `set`, `poll`). The address suffix `_$BBAAAA` is *required* (so a name can never be
mistaken for a `.dbg` label) but is not the "description".

**R4 non-GPL by construction.** Every word in the name (verb + register words) is tested against
the lowercased label vocabulary of `external/ff6/build/en/rom/ff6-en.dbg` and of
`external/ff6/notes/ff3u.asm`. Any occurrence rejects the name. This is the licence check, done
per-name at authoring time — not "is this word in our docs?" but "is this exact word a GPL label?".
Notably this rejected `loop` as a usable verb: `loop` is both a genuine `.dbg` label *and* a
generic verb, so a branch-only routine (shape `loop_noregs`) cannot be named honestly without a
collision and is **left unnamed** (reported under R5) rather than renamed to something false.

**R5 honest names.** A routine earns a name only for evidence it actually has. If the body has no
register reference, no callee, and only a branch, the tool emits **no name** for it and reports
it (`R5 (no nameable evidence: shape=loop_noregs)`) — it never invents a verb. This is the
"don't fabricate" half; the number of unnameable routines is part of the report, not hidden.

## 5. What the register words ARE (the SNES, not the disassembly)

The name's register tokens come from the **SNES hardware register map itself** — the console's
own $21xx/$42xx/$43xx/$2180-83 register names assembled in `REG_WORD` (§ `author_names.py`).
These are hardware facts (INIDISP=screen brightness, VMAINC=VRAM address increment, WMADDRL/H
=WRAM window address, NMITIMEN/NMITIMEH=period, JOY1L/H=controller, …). They are not GPL text:
they are the SNES's public register map, and they are *absent* from the `.dbg` label set (verified
for every one the tool uses — §4 R4 does the check per name anyway). A name like
`store_vmainc_vmaddlo_$c01d24` says "this routine writes the VRAM-address registers $2115-$2116",
which is a fact about the ROM bytes, not about what the map calls the routine.

## 6. What the tool produces (staging, and why it is the committable channel)

```
python3 tools/author_names.py --bank 0xC0 --gate-verify
```

writes `build/naming/staged.toml` — a `[[name]]` record set (the `names.toml` format from §2) —
plus `build/naming/staged.toml.name-lines` (the per-bank `name <hex16> <Name>` consumer lines).
For bank `$C0` the run authors **89 names** and reports the rejections:

```
authored 89 names (bank $c0); rejected: {
  'R5 (dispatcher/init — evidence exceeds a single shape; not nameable from bytes alone)': 80,
  'R5 (no nameable evidence: shape=none)': 43,
  'not in symbols.toml': 208,
  'R5 (no nameable evidence: shape=loop_noregs)': 71}
```

- 208 manifest `$C0` entries have no committed `[[func]]` in `port/recomp/symbols.toml`, so they
  are not named (a name must bind to a committed entry).
- 43 have no register/callee/branch evidence at all (a single instruction, or only data).
- 71 are branch-only (`loop_noregs`) — their only honest verb would be `loop`, which R3/R4
  forbid, so they are left unnamed per R5.
- **80 are dispatcher/init routines** (the R5 dominance guard, §7): their body reaches more than
  `MAX_REGS=6` distinct $21xx/$42xx registers, `MAX_CALLS=3` callees, or `MAX_BRANCHES=8`
  branches. Naming them after the 2 registers the name would pick asserts a shape the routine's
  own record contradicts — e.g. `$C00008` (92 registers, 1711 branches, hundreds of callees) is a
  boot/init dispatcher, not a "store bright objsel" routine. Their only honest verbs
  (dispatch/init) are generic and rejected, so they earn **no name** rather than a
  minority-of-facts misdescription. This is the honest-don't-misdescribe half of R5.
- 89 have single-shape byte evidence and pass all five rules.

Sample records (banks `$C0`):

```toml
[[name]]
name = "call_to_c06879_$c00000"          # JSR $6879 (routing stub), no register/callee loop
pc24 = "C00000"
entry_m = 1
entry_x = 0
width_source = "symbols.toml"
shape = "call_only"
registers = []
calls = ["C06879"]
capture_hits = 0
evidence = "shape=call_only;calls=C06879"

[[name]]
name = "store_load_nmitimen_timeup_$c00262"   # writes $4200/$4211 (period) — not too large
pc24 = "C00262"
shape = "io_mixed"
registers = ["4200","4211"]
calls = ["C0903F","C09178"]
capture_hits = 0
evidence = "shape=io_mixed;regs=4200:w,4211:r;calls=C0903F,C09178"
```

Every array in the emitted TOML is type-consistent: `registers`/`calls` are **quoted
uppercase-hex strings** (`["2100","2110"]`, `["C06879"]`), so the file parses under any conforming
TOML reader — no mixed numeric/string arrays.

### The gate proof (the acceptance criterion)

`--gate-verify` proves `tools/check-no-rom.sh` exits 0 with the staging form, in the same way the
FINDING pilot did: it clones the repo (shared clone, excludes nothing) to
`build/naming/gate-verify-clone`, writes `port/recomp/names.toml` from the staged records and
appends the `name <hex16> <name>` hand lines to each bank cfg, commits both, runs
`bash tools/check-no-rom.sh`, prints the exit code, and deletes the clone. The working tree is
untouched. **Measured 2026-12-11 for the whole 89-name bank-$C0 set: `exit=0  ok: no ROM image
tracked`.** The two negative controls hold too (the FINDING verified them; this tool's `name`
format is the same shape the pilot's `name 1369 MenuListScrollStep` used): a `symbol <hex> <Name>`
line would be flagged `FAIL`, and a `name = "<Name>"` inside `symbols.toml` would be flagged —
neither is what this tool emits.

## 7. What is deliberately NOT named (and why it is honest)

- **Entries with no committed `[[func]]`** (208 in `$C0`): a name must bind to a committed entry,
  else the name is an address we never promised to name.
- **Branch-only routines** (`loop_noregs`, 71): the honest verb collides with a GPL label and a
  generic word, so there is no committable honest name. Left unnamed and reported, not renamed.
- **Dispatcher / boot / init routines** (80, the R5 dominance guard): a body reaching >6 distinct
  $21xx/$42xx registers, >3 callees, or >8 branches is not a "store register" routine — naming it
  after 2 of its registers would assert a shape its own record contradicts. Its only honest verbs
  (dispatch/init) are generic and rejected, so it earns no name. The guard makes the misdescription
  impossible by construction, not by judgment per row.
- **Routines with no evidence at all** (43): nothing to justify a verb.
- **Anything the map or `.dbg` would call something** — the tool does not invent a "better" name
  for a routine the GPL overlay names; if our byte evidence justifies a word, it is tested against
  the GPL vocabulary and rejected if present.
- **Inter-program capture mixing**: `--capture-dir` folds `discoveries[]` only from captures whose
  `program_digest` matches the manifest's (the tool defaults to the c9pk28 `build/levers/` dirs).
  It refuses to fold a different-program capture into the same evidence, following the rule
  `tools/rank-interp-sites.py:26-27` enforces for its own joins.

What remains **unmechanised** (not done by this tool, on purpose):
- **The human commit.** The tool stages and proves; a person runs the gate and commits
  `port/recomp/names.toml` + the cfg hand lines. The tool never writes into the committed tree.
- **Widths beyond the committed entry.** The name's `entry_m`/`entry_x` come from
  `symbols.toml` (the committed width facts) or, when unset, the manifest key — never invented.
- **A CI hook** enforcing (a) every `names.toml` record's `evidence` path resolves and (b) no
  name token occurs under `external/`. `tools/directives-check.sh` still does not inspect the
  table; that is a wiring gap the FINDING's §9 lists as open, and wiring it up is a separate
  change.
- **The "what it does" verb for call-target routines.** A `call_to_c06879_$c00000` routes to
  `$C0:6879` but does not say what `$C0:6879` *does* — naming that callee's function is a
  follow-on routine-by-routine behaviour read, not byte-evidence. The tool is honest that it
  names the *routing and register footprint*, which is what ROM bytes + our captures justify.

## 8. Reproduction

```
python3 tools/author_names.py --bank 0xC0 --gate-verify
  # -> staged.toml (89 records), staged.toml.name-lines, gate exit=0
python3 tools/author_names.py --bank 0xC0 --limit 10        # spot-check the first ten
python3 -m pytest tools/tests/test_author_names.py          # the tool's unit tests (synthetic)
```

Every number above is reproducible from `tools/author_names.py` + the listed inputs on a tree at
`12582912`-aligned `c9pk28` (manifest digest `0c352275…`). The ROM sha and authority sha are
printed by the tool's own input loading (`--rom`/`--authority` defaults); a different ROM or a
drifted manifest changes the bytes the names are derived from, which is exactly what the
`evidence` line records.
