# 33. `tools/directives-check.sh` gains three capture-free structural checks; CI wiring

**Numbering note.** This was assigned as doc 32; `docs/research/32-segmented-cosim-parallel.md`
exists and is committed (`946ffc7`), so the next free number is used. The assignment said to do
exactly this and say so.

## 1. The three invariants, and why each is capture-free

The committed `ram_routine` blob and the guard table the shipped tree emits for it are two
artifacts of one generation. Nothing in the repo compares them to each other: `compare_ram_blobs`
compares the blob to what a *capture* regenerates, so on a clean clone or a CI runner — where
`build/cov-*` is absent — the blob is never compared to anything at all. Three invariants live
entirely between the committed artifacts, so each one runs with no capture and no rebuild:

1. **Prefix.** The committed payload must be the head of the region its guard describes: the
   payload is at least as long as the guard's `len`, and its first `len` bytes are the bytes the
   guard hashes. A payload shorter than its guard, or with a byte that disagrees inside that
   window, is the same corruption either way. `FAIL: <entry> (<mx>) …` names the address, the
   actual length and the guard's length.
2. **Guard hash matches the blob.** The recorded guard hash must equal FNV-1a recomputed over the
   committed blob. The variant is not guessed: `_fnv1a_u32` (`external/snesrecomp/recompiler/v2/
   program_emit.py:763-769`) is `h = 2166136261; for b: h ^= b; h *= 16777619`, truncated to 32
   bits, and the runtime's own recomputation in `_ram_guard_blocks` (`cpu_state.c:1104-1110`) is
   the same loop over the same `len` bytes. All 9 guarded bodies reproduce their recorded hashes
   exactly under this implementation; the alternative 32-bit FNV-1 order does not (measured,
   `7E5280` records `76B0B215`; FNV-1a gives `76B0B215`, FNV-1 gives `8F8D4C39`).
3. **1:1 guard ↔ body, both directions.** Every guard row names exactly one emitted body and every
   emitted body has exactly one guard row. `program_emit.py:837-845` states the invariant as a
   safety requirement — "no populated WRAM dispatch row can ever be reached unguarded" — and
   `_ram_guard_blocks` treats a body without a guard as a hard refusal (`cpu_state.c:1093-1101`),
   so an orphan guard or an unguarded body is a real defect, not a bookkeeping nicety.

The shipped tree today: 32 declared blobs, 9 emitted bodies, 9 guard rows (verified
`port/src/gen/dispatch_v2.c:22912-22921`, 18 body declarations for 9 symbols in
`port/src/gen/bank7e_v2.c`, 9 defined in `dispatch_v2.c`). The other 23 declared blobs are the
entries the analyzer refuses to decode — `unproven_callee_exit` / `truncated_call_continuation` /
`structural_poison` (`docs/research/30` §3.2) — so they have no body and no guard, and their
absence of a guard row is a fact about the analyzer, not a fault. The default therefore reports
them as `23 declared-without-guard`; `--strict-guards` inverts that and turns each into a
`FAIL` and the run into exit 1, for whoever lands the fix that makes them decodable.

## 2. The exit-code mapping, and why 3 is advisory

The script's own precedence is unchanged: **1 (fault) > 3 (adjudication pending) > 0**, exit 2
for a usage error. `tools/directives-check.sh` is now called from CI (the CI configuration, job
`gate:directives-drift`), and the mapping there is:

| exit | CI outcome | meaning |
|---|---|---|
| 0 | pass | every check agrees |
| 1 | **fail** | real drift: lost overlay entry, blob/guard corruption, structural violation |
| 2 | **fail** | the job itself is broken — a bad flag in the job, not a repo state |
| 3 | **pass with a visible warning** | the pending adjudication `exit_mx_at c30012 1 0` |

3 is advisory because both the committed `port/recomp/*.cfg` and the generated
`build/authority-cfg-aot/*.cfg` are live build inputs (`tools/aot-trial.sh:72-73`), so a
committed fact the overlay comments out is not an unapplied fact — the committed side still
applies it. It is a disagreement between two sources to adjudicate, which is `docs/research/13`
and `docs/decisions/0029`'s own framing, and `HEAD` today exits 3 for exactly that one line. A
naive `&&`-style call would therefore red the pipeline on every commit and the job would be
ignored within a week. It is fatal the moment the adjudication goes the other way: a committed
exit fact the overlay has *commented out as contradicted* and that a human later removes, or a
committed fact the generation never emitted at all, is still only a WARN — but an exit fact the
committed side *lost* is a `LOST` from `--archive` and exits 1, and a blob whose bytes changed
or whose guard row vanished is a `FAIL` and exits 1.

## 3. Fixture results (all under an external fixture dir, never inside the repo)

Driver `an external fixture dir/run_case.sh`; target `an external fixture dir/{a,b,c1,c2,d,e}`. Each run is
`--committed-cfg … --gen … --overlay … --` so only the three structural checks run; the control
tree is the shipped one.

| fixture | mutation | result | exit |
|---|---|---|---|
| (a) | one hex digit of `7e755c` payload, byte 3 of 25 (inside the guard window) | `FAIL: 7e755c (M1X0) guard hash mismatch: recorded 79A1775E != computed 8A000C2E` | 1 |
| (b) | guard hash `0x79A1775Eu` → `0xDEADBEEFu`, blob intact | `FAIL: 7e755c (M1X0) guard hash mismatch: recorded DEADBEEF != computed 79A1775E` | 1 |
| (c1) | guard row added for `7E7F00`, no body | `FAIL: guard row 7E7F00 has no emitted body in fixture-c1/gen — an orphan guard` | 1 |
| (c2) | body declarations of `755C` deleted, guard row kept | `FAIL: guard row 7E755C has no emitted body in fixture-c2/gen — an orphan guard` | 1 |
| (d) | control (unmutated) | `structural: 9 guard rows <-> 9 emitted bodies 1:1; … 23 declared-without-guard` | 3 |
| (e) | payload truncated to 14 bytes below the guard's 25 | `FAIL: 7e755c (M1X0) blob is 14 bytes and the guard covers 25 — a payload cannot be a prefix of a region longer than it` | 1 |
| (f) | a fault + pending adjudication (below) | `WARN:` **and** `FAIL:` both printed | 1 |

Precedence (f): committed `bankc3.cfg` (with `exit_mx_at c30012 1 0`) against an overlay missing
it, plus a guard-row mutation and a body removal in the generated tree — the run prints
`WARN: bankc3.cfg: … adjudicate:` and three `FAIL:` lines and exits **1**. The `WARN` line and
the `FAIL` lines coexist on the same log, which is what the ordering note in the script's header
promises.

**Finding worth naming (not adjusted away) — two of them.**

(a) My first attempt at fixture (b) mutated the hash value `0x79A1775Eu` → `0xDEADBEEF` and the
guard row silently *disappeared* from the extracted table, so the run reported "unguarded body"
instead of a hash mismatch. Cause: the row I wrote, `0xDEADBEEF }` (8 hex digits, no trailing
`u`), did not match the extractor's pattern, so the row was skipped rather than mutated. The
check did not fail to catch anything — it reported the truth about a malformed row — but the
mutation was not the one intended. The fixture as run above (`0xDEADBEEFu`) is the correct one;
the extractor is strict on the emitter's own shape by design, and a row that does not match
that shape is exactly what `guard_rows` cannot see.

(b) `docs/research/30` §3.3 states "the 32 guard rows (the `g_ram_routine_guards` table,
`dispatch_v2.c:22912`) are present", and that table holds **9** rows, in that file, at that
line. The committed `bank7e.cfg` holds 32 `ram_routine` declarations and 9 of them have a
`RecompReturn` body (18 declarations, for 9 symbols, in `port/src/gen/bank7e_v2.c`); the other
23 have a dispatch row with four `NULL` slots and no body. So the 32 is the count of declared
blobs, not of guard rows, and the doc's claim that the 23 are "present and correct" in the
guard table is not true of the shipped tree — the guard table names 9. This gate is written
against the 9, and it is the reason the 1:1 check is a check that *can* fail: with 9 rows, 9
bodies and 32 declarations, any drift in the guard table's size or membership is a defect.
`docs/research/30` was not edited here — it is another agent's committed note and its §3.3
sentence is wrong on its own evidence, not on this gate's.

## 4. Known limitation

**The structural checks cannot tell a *correct* blob from a stale-but-self-consistent one.**
Regenerate the blob from a wrong snapshot and its guard from the same wrong bytes, and all three
invariants hold unchanged: the payload is still the head of its guard's region, the hash still
equals FNV-1a of it, and the tables still pair up. Prefix, hash and 1:1 are *self-consistency*
invariants — they say nothing about where the bytes came from. That is precisely the gap
`compare_ram_blobs` closes, and it is why both are needed: it compares the committed payload
byte-for-byte against what the current capture regenerates, so a stale blob that is internally
consistent and capture-inconsistent is reported `RAM DIFFERS` and exits 1. The two gates fail in
opposite directions — a capture run without the structural half would miss a corrupted tree;
a clean-clone CI run without the blob-content half would miss a stale-but-consistent blob —
and neither can substitute for the other.

## 5. Verification

- `bash -n tools/directives-check.sh` — clean.
- Real tree: exit **3** (unchanged semantics, the one pending adjudication), new line
  `structural: 9 guard rows <-> 9 emitted bodies 1:1; every guard hash equals FNV-1a of its
  committed blob; declared blobs 32, 23 declared-without-guard`. `ram: 32 committed bodies
  byte-identical … (new: 0)` and `ok: committed directive set covers build/cov-disp` unchanged.
- Fixtures (a)–(f) above; exit precedence 1 > 3 > 0 preserved in every case.
- YAML parses; job `gate:directives-drift`, stage `test`, exit mapping in the job's `script`
  (see the `case` block in the CI configuration). Simulated exit mapping against all four codes with
  a stub, result: `0→pass, 1→fail, 2→fail, 3→pass+warning`.
- `tools/check-no-rom.sh` → `ok: no ROM image tracked`.
- No commit, push or MR.
