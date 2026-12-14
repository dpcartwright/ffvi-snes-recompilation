# The truncation delta is measured: the 13-row exit-fact change cuts interpreted cycles 8.9 % on the story corpus

2026-12-09, evening. Closes STATUS §5.1 ("truncation delta unmeasured"). Pre-registered falsifier, decided as
registered: **share drops ⇒ the residual is node-set-gated, and this cfg-data change is a real share lever.**
It is **not yet landable**: guest cycle totals (`of`) move by ≤17 ppm per save, so the ADR 0033 `of`-exact
ladder gate is expected to fail as-is (§4).

## 1. Identity

| | base | +11 (13 rows) |
|---|---|---|
| `program_manifest.json` sha256 | `b89264651981f4b6…` (4,360 nodes) | `a6fa26e2e6223ab1…` (4,399 nodes) |
| x86_64 exe | `d7e23739e9ae22db…` | `f8b31794ba3be534…` |
| x86_64 exe | `57fd00c4a70a1c25…` (= the 1.5657 % headline lineage, STATUS §2.1) | `c405d33b79fadd36…` |
| aarch64 exe (byte-identical across both ARM hosts) | `99b613e08e5ce222…` | `c8e3bd3a08ed33c1…` |

ROM `10eccc5d2fab…`. Every corpus worker's binary sha256 was checked per run (`build-identity.txt`, one sha per run).

## 2. Why the earlier attempt was degenerate, and the fix

- `regen.sh` in the truncation experiment tree exited 1 with a 0-byte log because the scratch `port/` has no ROM and no
  `rom.cfg`: `resolve-rom` fails before the first echo, and only stderr carried the message. Fix:
  `SNESRECOMP_ROOT=<tree>/external/snesrecomp SNESRECOMP_ROM=<tree>/vanilla/ff3_us_v1.1.sfc bash port/tools/regen.sh`.
  Result: manifest back to `b8926465…`, generated tree `diff -rq`-identical to the pinned `gen-baseline/gen`.
- The 13 rows were never written down. They were recovered from the +11 manifest's `exit_modes` and proven exact
  by regenerating `a6fa26e2…` byte for byte. Committed here as data, **not applied** to `port/recomp/bankc1.cfg`:

```
exit_mx_at c00397 1 0
exit_mx_variant c1022a 1 0 1 0
exit_mx_variant c1022a 1 1 1 1
exit_mx_at c1369f 1 0
exit_mx_at c136df 1 0
exit_mx_at c14501 1 1
exit_mx_variant c193e0 1 0 1 0
exit_mx_variant c226d3 1 0 1 0
exit_mx_variant c226d3 1 1 1 1
exit_mx_at c2527d 1 1
exit_mx_variant c3171d 1 0 1 0
exit_mx_variant c317ca 1 0 1 0
exit_mx_variant c3182d 1 0 1 0
```

  (c193e0/c3171d/c317ca/c3182d must be M1X0-only `exit_mx_variant`; as `exit_mx_at` they add 30 extra exit facts
  and a different manifest, `228bab9b…`.)
- `module_v2.c` embeds `program_digest` **and** a `build_digest` that tracks generator inputs, cfg comments included.
  So two regenerations of one program can yield different binaries (`1c0aa125…` vs `f8b31794…`: 79 bytes,
  the build-id plus that string). **Compare programs by `program_digest`, binaries by sha.**

## 3. The measurement — all 55 corpus entries, paired same-host, jobs = chunk size

Sharded 29 + 15 + 7 + 7 across four hosts. Each host ran its slice on **both** binaries in chunks
no larger than JOBS, so `flock -n` dropped nothing: 110/110 runs, 0 MISSING. `ff3_save01-s1` ran on every host as an anchor
and is identical on all four hosts and both ISAs (base `cycles=39,347,871 of 912,561,696` = 4.3118 %;
+11 `21,099,108 of 912,561,865` = 2.3121 %).

| slice | n | mean share base → +11 | cycle-weighted | interpreted cycles | saves regressing |
|---|---|---|---|---|---|
| `ff3_save*` | 23 | 17.8889 % → 16.3607 % (−1.53) | 18.2420 % → 16.7095 % | −8.40 % | 0 |
| `ff6save*` | 32 | 12.7852 % → 11.5673 % (−1.22) | 13.0210 % → 11.7952 % | −9.41 % | 0 |
| all | 55 | 14.9195 % → 13.5718 % (−1.35) | 15.2122 % → 13.8576 % | −8.90 % | 0 |

**2.2640 % is not this program's corpus number.** The same tree's base reads 14.92 % (cycle share, 55 entries), and
`ff3_save01-s1` reproduces the 4.3118 % already recorded for that save. Only the paired delta above is a valid comparison.

## 4. What blocks landing: `of` moves

41 of 55 saves end with a different guest cycle total under +11: mostly tens to hundreds of cycles over ~0.9 Gcycles,
`ff3_save04-s2` −1,537, `ff6save17Perfect_DarillsTomb-s1` −15,837 (≈17 ppm). The drift is deterministic: the anchor
reproduces it exactly on x86 and arm64. So some newly compiled path does not spend exactly the cycles the
interpreter spent. ADR 0033 (`docs/decisions/0033-close-the-residual-by-measurement.md:54-57`) requires the 885k
ladder to keep `of = 40,302,065,620` exactly, plus a clean co-sim against the all-LLE reference. Next: find which of
the 13 facts carries the drift (row bisection on Darill's Tomb, the largest mover), then the 885k ladder + co-sim.

## 5. Corrections to earlier docs

- The `ff6save*Perfect_*` entries are **not** inherently MISSING. They are FF VI saves for this same ROM, and all 32 ran
  with `rc=0` here. They came back MISSING only because `JOBS < entries` makes `flock -n` drop entries (the contribution rulebook).
  The old low-`JOBS` runs also dropped 13 of 23 `ff3_save*` rows.
- `tools/corpus-summary.py` parsed **no** rows from any `summary.tsv` written since `cacf12b`, because of the trailing
  `\t<rc>` column. Fixed in the same commit as this note.

## 6. Artefacts (git-ignored)

the truncation experiment dir: `plus11-rows.cfg`, `tree/` (+11 regen tree), `bundle/` + `bundle.tar.{zst,gz}`
(the cross-host build bundle), `host-build.sh` / `corpus-shard.sh` (drafted, reviewed, two bugs fixed),
`shards/` (per-host id lists, job scripts, full remote logs), `shard-out-*`, `merged-{base,plus11}.tsv`.
Pinned local binaries: the experiment exe dirs (with `SHA256`). The
old `exe-base/` is renamed `exe-base-INVALID-was-plus11/`. Remote stages: the remote scratch trees
on the ARM64 hosts. Headers were shipped over (`logs/NOTE` there) and the binaries
still came out byte-identical to the other ARM host's.
