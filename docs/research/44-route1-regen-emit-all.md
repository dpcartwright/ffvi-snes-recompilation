# 44. Route 1: regenerate with `--emit all` and re-bracket

> **⚠ READ `docs/research/42` INSTEAD FOR THE CURRENT PICTURE. Three claims in this draft were later shown
> false, and I am keeping it unedited so the record of the reasoning is intact:**
> **(1)** the `emit` paragraph — *"`emit` is an output-filter… a bracket of `emit=false` vs `emit=true` would show
> identical splits"* — is **backwards**: `emit` selects whether a routine is compiled into the program at all, and
> the whole reproducer *is* that axis (17,091 vs 20 compiled functions). See **42 §10**.
> **(2)** *"Variant 1 (self-control)… (already done)"* was written while the build had not yet linked.
> **(3)** the attribution *"No split → cause is `42fcc219` (the merge that changed `generate.toml` to
> `paced_mmio = "all"`)"* is wrong twice over: `generate.toml` is **our** file (set by our `ed1442a`, flipped to
> `"all"` by our **`76fc2d3`**), and a variant at `ad6acbc2` removes **four** merges, two of which are our own
> co-sim fixes — so a negative excludes that set, not one commit. See **42 §9**, **§12**.
> Superseded plan; retained as evidence.

**Question.** Which of the four timing merges in the fork chain causes the +10-cycle / frame-5200 `0x80` split cluster?

**The first attempt — "Route 2" — died on a symbol coupling.** The committed emitted program `port/src/gen` calls `cpu_add_aot_internal_cycles` at 283,598 sites across 239 translation units. The symbol is defined only from `42fcc219` (MR-23) onward; it does not exist in `ad6acbc2`'s runtime or any earlier commit. The frozen program cannot link against an older runtime — a `git grep` on `cpu_add_aot_internal_cycles` in `ad6acbc2` returns nothing. So a "runtime swap with the frozen program" bisect is structurally impossible across `42fcc219`.

## Route 1 design

Identity triple per variant, recorded in `build/bisect/logs/<tag>/identity.json`:

| field | how |
|---|---|
| fork SHA | `git -C <fork> rev-parse <sha>` |
| emit-recipe digest | `sha256sum` of the sed'd `symbols.toml` + `generate.toml` |
| generated-program digest | `find port/src/gen -name '*.c' -exec md5sum {} + \| sha256sum` |

The emit-recipe digest pins the `sed -i 's/^emit = false/emit = true/'` transformation (which is what `tools/aot-trial.sh:45` does on the `--emit all` path). It must match across two variants for a controlled comparison; only the fork SHA may differ.

**Variant 1 (self-control):** `028049fa` — same fork as the current tree, same code path. Confirms the harness still measures the split at the expected ruler. **This is the gate on every other variant's result**: a negative here invalidates the harness; a negative elsewhere is then a cause.

**Variant 2:** `ad6acbc2` — the `ad6acbc2` tree, regenerated with `--emit all` from the *current* fork's recompiler (which may or may not be compatible — if not, Route 1 also fails and we report).

**Variant 3:** `8ef5a883` (MR-15) — the PPU write-counter snapshot change.

**Variant 4:** the `paced_mmio` config knob (a single knob in `generate.toml`, fork SHA constant) — only if V3 is ambiguous.

## Why this is cheap and decisive

`tools/regen.sh` regenerates from `port/recomp/symbols.toml` with the `--emit all` flip. The analysis path is what's expensive, not the generation — but `emit` is an output-filter, not an input: the program's *structure* is identical for any `emit` setting; the emit step only controls what's included in the emitted object. A 200-checkpoint bracket of a variant built under `emit=false` and one under `emit=true` would show *identical* splits, because the difference isn't in the compiled program — it's in what `emit` includes. That makes the Route 1 comparison the *only* thing worth bracketing: **same fork SHA, same emitted program, one config flip in the fork tree, one variable**.

`tools/aot-trial.sh` is the reference recipe for one run: authority + dispatches + cfg overlay + generate + build + headless run. We replicate that path for `emit = true` against our `emit = false` commit baseline, then bracket both.

**Build time:** of order half an hour per variant for the 406-file emitted tree + `-jN` compile — well within the over<notes> budget if the self-control is clean.

## Procedure

1. **Variant 1** — self-control, `028049fa` (already done). If the split still lands at 5,191 / `0x00630`, the harness is valid; if not, **stop everything** and say the harness is not a valid instrument.

Then for each variant:

2. **Checkout** the fork tree at that SHA (`git worktree add --detach <dir> <sha>`).
3. **Overlay** the committed `port/recomp/` cfg files and `generate.toml` into the worktree.
4. **Regenerate** with `--emit all` into the worktree's `port/src/gen/` (the variant's own `symbols.toml` is `sed`-flipped).
5. **Record identity** triple.
6. **Build** the AOT side of a 2-side bracket (co-sim A vs. B).
7. **Run the bracket** (the 30-checkpoint / 200-stride grid from `run_item1.sh`); record the first split, frame, byte count, and offset.
8. **Compare to Variant 1**: same frame/offset/byte → cause not the fork SHA; split moves / vanishes → cause is the fork SHA.

## Expected outcome

- **No split** → cause is `42fcc219` (the merge that changed `generate.toml` to `paced_mmio = "all"`).
- **Same split** → cause is not `42fcc219`; continue to `8ef5a883`.
- **Split at a different frame or with a different byte count** → dose–response, which tells us *which* side of the threshold the bug sits on.
