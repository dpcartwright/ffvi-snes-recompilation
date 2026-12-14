# 2026-12-06 — generation lockfile implemented: `tools/gen-lock.sh` + `tools/gen-lock-check.sh`

**Status: done for the defect in `docs/status/2026-12-05-aot-build-not-reproducible.md`, not yet wired into the
generators or CI. The wiring is the last section of this doc, with exact lines, because those scripts may be
mid-run and were deliberately not touched.**

## What landed (four new files, nothing else edited)

| file | bytes | role |
|---|---|---|
| `tools/gen-lock.sh` | 9,622 | writes/prints/checks `port/gen.lock`; reads the tree, writes only `port/gen.lock` |
| `tools/gen-lock-check.sh` | 3,574 | the gate: recomputes the lock and compares against `port/gen.lock` (or an arg) |
| `port/gen.lock` | 1,364 | the recorded lock for the program currently in `port/src/gen`, ASCII, digests/counts only |
| `docs/status/2026-12-06-gen-lock-implemented.md` | this | field meanings, demonstrated outcomes, wiring |

`git status --porcelain` footprint after this doc: 1 `??` `port/gen.lock`, 1 `?? doc`, 2 `?? tools`.
`tools/aot-trial.sh`, `tools/cosim.sh` and `the CI config` are untouched (`git diff` clean on them).

## The lock's keys, and what each is computed from

Plain `key = value` with `#` comments, 14 state keys + 1 stamp. Every digest is sha256 of the file named;
every value is a digest, count, size or SHA — no ROM bytes, no hex dumps, no asm (the standing rule; a
lockfile full of digests is exactly what it permits).

| key | what it records | computed by |
|---|---|---|
| `fork_vendored_checkout` | the fork revision **vendored on disk**, i.e. what `generate` actually ran against — **not** a claim about what the repo pins | `git -C external/snesrecomp rev-parse HEAD` (else `unknown`) |
| `fork_pin_in_external_pins` | the SHA `external.pins` claims to pin | `awk -F'#' '/^snesrecomp[[:space:]]*=/{print $2}' external.pins` (else `missing`/`unparseable:…`); immediately below, a loud `# MISMATCH` comment line **and** a stderr `WARNING` when the two differ |
| `tree_used` | which tree's symbols.toml the emit recipe state was read from | `resolve_tree`, see below |
| `emit_mode` | `all` \| `named` \| `committed` \| `none` | inferred from the emit distribution of `tree_used/symbols.toml`: `false:0` & `true>0` → `all`; both > 0 → `named`; `true:0` & `false>0` → `committed` |
| `emit_counts` | `true:<n>/false:<n>` **of the tree the program was generated from**, not the committed tree | `grep -cE '^\s*emit\s*=\s*(true|false)'` on `tree_used/symbols.toml` |
| `symbols_toml_digest` | sha256 of the generation tree's symbols.toml (post-`sed`, post-`local_names`/entry-width edits) | `sha256sum` |
| `generate_toml_digest` | sha256 of the generation tree's generate.toml (the `[emitter] paced_mmio` recipe) | `sha256sum` |
| `authority_digest` | sha256 of `authority/ff3_us_v1.1.authority.json` (the `AUTH` input named in `tools/aot-trial.sh:31`) | `sha256sum` |
| `dispatch_digest` | sha256 of `authority/ff3_us_v1.1.dispatch.json` (the `DISP` input, `tools/aot-trial.sh:32`) | `sha256sum` |
| `manifest_digest` | sha256 of `port/src/gen/program_manifest.json` — the only record of node dispositions | `sha256sum` |
| `manifest_bytes` | size of that manifest | `stat -c %s` |
| `gen_files` | regular files under `port/src/gen` (manifest included) | `find port/src/gen -type f \| wc -l` |
| `gen_bytes_total` | total bytes under `port/src/gen` | `du -sb` |
| `generated_by` | the invocation that produced the program, or `unknown` | see below |
| `lock_written_utc` | when the lock was written (stamp, not tree state) | `date -u` |

**`tree_used` resolution** (identical in `--print` and `--check`, shared by construction because the check
shells out to `gen-lock.sh --print`): 1) `build/recomp-aot-<tag>` when
`port/src/gen/program_manifest.provenance.json` records a tag and that dir holds a symbols.toml (the
`TRIAL_DIRS=1` layout); 2) `build/recomp-aot` (the default `TRIAL_DIRS=0` layout); 3) `port/recomp`
(committed — a lock over un-promoted config says exactly that in `emit_mode`/`emit_counts`).

**`generated_by`**: the provenance sidecar `aot-trial.sh` writes after every generation
(`tools/aot-trial.sh:103-116`) records `emit`/`tag`/`port`/`gen_flags`; the invocation is reconstructed from
it and marked as such. The gen logs hold the generate CLI's output, not its argv, and no log names
aot-trial (`grep -l aot-trial build/*.log` → nothing), so there is no literal command line in the repo to
quote; the sidecar is the best in-repo record. `unknown` when the sidecar is absent.

## What the lock says (this tree)

Recorded at 02:59 UTC, after the vendored dependency was refreshed to its pin: `external/snesrecomp` had drifted
to `0f5707af` while `external.pins` said `028049fa` — the exact drift this lock exists to surface, now closed.
Checkout and pin agree, so no `# MISMATCH` line is emitted and the standing stderr `WARNING` is gone.

```
fork_vendored_checkout = 028049fae094e9bc6197152a9884d72479584741
fork_pin_in_external_pins = 028049fae094e9bc6197152a9884d72479584741
tree_used = build/recomp-aot
emit_mode = all
emit_counts = true:2439/false:0
manifest_digest = 5dede0b5e6ee506fb2fad50a1074cca3ddc3a5ec049bc352762498465642f102
manifest_bytes = 63751487
gen_files = 407
gen_bytes_total = 660708243
```

Preserved as evidence, the same three fork lines while the drift was still open — under the key's **old** name,
`fork_sha`, which was itself part of the problem: a build script read it as "the fork the repo says to build
against" when all it ever reported was "whatever is checked out in `external/`".

```
fork_sha = 0f5707af703058821c25c94d3c6a563a602dfb29
fork_pin_in_external_pins = 028049fae094e9bc6197152a9884d72479584741
# MISMATCH: fork HEAD 0f5707af… != external.pins snesrecomp pin 028049fa… - recorded, not resolved
```

The key is now `fork_vendored_checkout`, and the header comment states both halves of the distinction so nobody
has to infer it. This is a schema **rename**, so a pre-rename lock fails `gen-lock-check.sh` with
`FAIL fork_sha: recorded in the lock but the generator no longer computes it` — that is the intended signal, and
the remedy is one command: `tools/gen-lock.sh`.

The fork drift that started this defect was real on this tree — `external/snesrecomp` sat on `0f5707af` while
`external.pins` pinned `028049fa` (`git -C external/snesrecomp rev-parse HEAD` vs `external.pins:17`) — and the
lock recorded it loudly instead of hiding it, which is exactly what made it findable. **It is now closed**
(2026-12-06 02:59 UTC, with the host idle): fetch, `checkout --detach 028049fa…`, re-record. Why it mattered in
practice, not just in principle: the merged mid-movie load-state support lives in
`external/snesrecomp/tools/snes_cosim.py`, and the stale checkout simply did not contain it — **0** matches for
`load_state` before the refresh, **17** after. A resume experiment launched against it would have failed in a way
that looked like a feature bug.

The gate's semantics are unchanged and deliberate: the lock is a faithful record, not a policy. It **passes**
when the record matches the tree even if checkout and pin disagree, printing the stderr `WARNING` plus a
`# MISMATCH` comment line so the disagreement cannot be read past; only a genuine digest or count change fails
it. That split is what lets a lock be committed while drift is open.

`port/src/gen` measures 407 files / 660,708,243 B (`find … | wc -l`, `du -sb`); the defect doc said 406 /
632 MB — measured count is now 407 (one more file than the doc's count; the byte figure matches within the
doc's rounding). `manifest_bytes = 63751487` reproduces the defect doc's 63,751,487 B exactly.

## Demonstrated outcomes (no build, no emulator, zero processes started — nothing to clean up)

All commands were run from the repo root; `port/gen.lock` is the real lock, the doctored copy lived in
`/tmp/genlock/` outside the repo.

1. **Write + passing check.** `tools/gen-lock.sh` wrote `port/gen.lock`; `tools/gen-lock-check.sh` exited
   **0**: all 14 state fields `ok` (each printed on its own line), `stamp lock_written_utc (not compared)`,
   summary `14 fields compared, all match — the recorded generation matches the on-disk program`.
2. **Failing check on a doctored lock.** `sed -E 's/^(manifest_digest = ).*/…zeros/' port/gen.lock >
   /tmp/genlock/perturbed.lock`; `tools/gen-lock-check.sh /tmp/genlock/perturbed.lock` exited **1** and
   printed `FAIL manifest_digest: lock=00000000… tree=5dede0b5…` — the differing field named, all other 13
   fields still `ok`. `tools/gen-lock.sh --check /tmp/genlock/perturbed.lock` likewise exited 1
   (`14 fields compared, 1 differ`).
3. **Absent lock.** `tools/gen-lock-check.sh /tmp/genlock/does-not-exist.lock` exited **2** with the
   "no lock file" message pointing at the defect. `tools/gen-lock.sh --check port/gen.lock` (the real lock)
   exited **0** — `14 fields compared, 0 differ`.
4. **Staging proof.** `wc -c port/gen.lock` = **1,364 bytes** (< 4 KB); `LC_ALL=C grep -cP '[^\x00-\x7F]'`
   = 0 matches (pure ASCII); `git check-ignore -v port/gen.lock` → not ignored (rc 1);
   `git add -n port/gen.lock` → `add 'port/gen.lock'` (would stage; nothing was staged or committed).
5. **Syntax.** `bash -n` clean on both scripts.

Checker semantics worth naming: only the lock's own keys are verified; a key the current schema computes
but the lock predates is reported as a note, not a failure (schema grows additively); `lock_written_utc`
is exempt because it is a stamp about the lock, and a lock written yesterday must pass today.

## WIRED IN (2026-12-06) — and the CI half of this plan was wrong

Nothing was live when this landed — a scan of `/proc/*/cmdline` for `cosim.sh`, `aot-trial.sh` and
`snes_cosim.py` printed no hits — so both scripts were edited safely.

1. **`tools/aot-trial.sh` records the lock, *before* the compile.** Placed ahead of the `GEN_ONLY=1`
   early exit rather than at the file's end, because a generation-only trial is exactly the case where
   the tree changed and nothing else was built. Guarded by `[ "$PORT" = port ]`: the lock describes
   `port/src/gen`, so stamping it after a generation into another tree would attach a true-looking
   identity to the wrong program — the same class of error the lock exists to prevent. Wrapped in
   `|| echo "WARN…"` so a lock hiccup can never kill a build that otherwise succeeded.
2. **`tools/cosim.sh` *verifies* the lock before `exec` — it must not record it.** The draft above said
   to call `gen-lock.sh` there, which would have been a real bug: a launcher that re-records the lock
   rewrites the record to match whatever happens to be on disk, so every run would agree with its own
   evidence and the check could never fire. The block now preceding the `exec` (at `:109`) runs
   `tools/gen-lock-check.sh` and **aborts the launch** if the recorded generation is not the program on
   disk, echoing the differing fields; `GEN_LOCK_SKIP=1` is the escape hatch and announces itself on
   stderr. Proven both ways: against a falsified copy of the lock it took the abort branch and printed
   two `FAIL` lines (`manifest_digest`, `gen_files`); against the real lock, 14/14 fields match, exit 0.
3. **CI: deliberately NOT gated — the draft's stanza could never have passed.** `port/.gitignore:2`
   ignores `/src/gen/` and `git ls-files port/src/gen` returns **0 tracked files**, so in CI there is no
   63 MB manifest to digest, no `.c` count and no byte total: every program-side field computes as
   `missing`/`0` against the recorded lock, and `external/` is ignored too, so `fork_sha` comes out
   `unknown`. The job would go red on every pipeline for reasons unrelated to any change, which is worse
   than no gate. So the lock is a **local-run gate**, enforced where the generated tree actually exists:
   by `tools/cosim.sh` before every co-sim and by `tools/aot-trial.sh` after every generation. What CI
   *could* usefully check — that `port/gen.lock` is committed and parses as `key = value` — is a
   different, much weaker assertion, and I have not wired it rather than leave a passing test that
   proves nothing.

The standing rule from the defect doc still applies to every report: state the manifest digest of each
side. `tools/gen-lock-check.sh` is the command that proves a run's program identity — locally, where the
generated program exists.
