# 2026-12-05 — the AOT program we test and ship is not reproducible from the repository

**Status: open defect, found while trying to build the divergence bisect. Not a theory — `grep` output is below.**

## The finding

The compiled (AOT) side of every co-sim run, and the module the wasm work measures, **cannot be rebuilt
from the committed tree**. The compiled-vs-interpreted split that defines it is produced by a `sed` at
build time over a file whose committed state says the opposite.

```
$ grep -cE "^\s*emit\s*=\s*true"  port/recomp/symbols.toml
0
$ grep -cE "^\s*emit\s*=\s*false" port/recomp/symbols.toml
2439
```

```
tools/aot-trial.sh:45
[ "$EMIT" = all ] && sed -i 's/^emit = false/emit = true/' "$RECDIR"/symbols.toml
```

And the artifact that records what actually got compiled is untracked:

```
$ git ls-files --error-unmatch port/src/gen/program_manifest.json
error: pathspec 'port/src/gen/program_manifest.json' did not match any file(s) known to git
63,751,487 B
```

So the chain "repo state → program we ran" has **two gaps**: the emit promotion (an in-place edit of
tracked data, applied by a script flag) and the generation manifest (63 MB, git-ignored, the only record of
node dispositions). an earlier audit proved it the hard way: checking out fork `028049fa` and generating from
committed config produced **two identical all-LLE trees** — both sides of the intended pair, same manifest
digest. Its gate caught that and refused to run, which is the correct behaviour and the reason this is
written down instead of quietly worked around.

## Why it matters

1. **The failed gate is unattributable in part.** We can say which *sources* built the AOT side, and
   we can digest the manifest, but we cannot reproduce the program from a clone. Any claim of the form
   "built from the pinned fork" is incomplete until the emit step is recorded.
2. **The bisect needs an invariant, not a fork commit.** The suspects (paced MMIO timing, APU-port stores)
   live in the fork's runtime and emitter, so a fork-commit bisect is still valid — **provided the emit
   recipe is held constant and proven constant by digest.** A variant pair is therefore identified by
   *(fork SHA, emit-recipe digest, generated-program digest)*, and two variants may legitimately differ in
   the third when the fork commit touches the emitter.
3. **Symbol counts in earlier docs disagree and are now suspect.** The handoff recorded
   `port/build-cosim` at 9,584 `bank_*` symbols; an earlier audit measures 17,091 for what it believes is the
   same tree, and the reference side at 20 where docs said 10. **These are different counting methods or
   different builds, and until the program is reproducible we cannot tell which.** Do not cite a symbol
   count as an identity fact without the command and the tree that produced it.

## The fix (small, and deliberately not "import 63 MB")

Commit a **generation lockfile** — `port/gen.lock`, a few lines, written by the generator and checked by the
gate:

- fork SHA actually used,
- emit mode and the recipe digest (the exact `sed`/promotion step and its inputs),
- authority + dispatch input digests,
- resulting `program_manifest.json` digest and generated-C byte total,
- timestamp, and the invoking command line.

Then two properties become checkable in one command: *can this build be reproduced*, and *did this run use
the program the repo says it used*. `tools/directives-check.sh` already has the structural-check plumbing and
an exit-code convention to hang the check on.

Until that lands, **every co-sim report must state the manifest digest of each side**, because that is the
only identity handle we currently have.

## Related finding: the fork's Python emitter cannot compile code that touches mirror WRAM

Discovered while attempting a from-scratch AOT build at fork `028049fa`. `tools/regen.sh` (the fork's Python
recompiler) aborts the moment `emit = true` is set:

```
File ".../recompiler/snes65816.py", line 153, in rom_offset
    assert canonical_bank >= 0x40 or addr >= 0x8000, (
AssertionError: address $03:0000 is not in a HiROM ROM window
```

`emit_function` calls `rom_offset` for the last byte of every instruction, so any routine that *reads data
through the `$00–$3F` WRAM mirror* — which the **host** services happily via `cart.c` — is unrepresentable to
the emitter. **Two build systems, one artifact:** our shipped AOT program is produced by
`tools/aot-trial.sh` (`ingest_disassembly_authority.py` → the Rust analyzer/generator, `PORT=` overridable at
`:26`, `TRIAL_DIRS=1` per-tag isolation at `:33`), **not** by `regen.sh`. Consequences:

1. **A fork-commit bisect that requires regeneration must use the `aot-trial.sh` chain.** Calling `regen.sh`
   measures a different emitter that has never produced our program.
2. **The clean route for a runtime bisect is to freeze the program.** `port/CMakeLists.txt:74` consumes the
   generated program as a **directory** (`snesrecomp_target_generated_code(FinalFantasyIiiSNESRecomp
   ${CMAKE_SOURCE_DIR}/src/gen)`, 406 files, 632 MB), so a variant can hold that constant and vary **only**
   the fork runtime it links against. Identity for such a variant is **(frozen program digest, fork SHA,
   built-binary md5)**. What that can answer: any change in the bridge/pacing/beam/APU-service runtime. What
   it structurally **cannot** answer: emitter-side changes — so a "no difference" result there means *"not
   the runtime"*, never *"not that commit"*.
3. **The assertion is itself a coverage fact worth keeping.** Code that reaches WRAM through the `$0x` mirror
   is unemittable by that path — and today's measurements put mirror/WRAM-executed work at ~3.1% of the
   movie's interpreted instructions (`docs/research/23` §7 amendment). Any future move to the fork's Python
   emitter inherits that limit until `rom_offset` learns the mirror ranges.

## Identity: the symbol counts, with the command attached

`nm -C <binary> | grep -cE ' (T|t) bank_'` measured on the trees that ran:

| tree | md5 | `bank_*` symbols |
|---|---|---|
| `port/build-cosim/FinalFantasyIiiSNESRecomp` (AOT) | `ebb9322d…` | **17,091** |
| `build/port-lle/build-cosim/FinalFantasyIiiSNESRecomp` (all-LLE reference) | `268af073…` | **20** |

My earlier notes carried 9,584 and 10. Both are superseded by the above, which came with the command and the
md5. **Standing rule: never cite a symbol count without the command and the binary it ran against** — a bare
count is not an identity, and under this defect it can't be re-derived anyway. Both binaries above **predate
the `028049fa` pin**, so they are also the last word on "what ran" until something is rebuilt.



## What this does NOT invalidate

- The divergences themselves: the memory comparison, the +10-cycle offset, the `UpdateTextScroll`
  identification (`docs/research/39`/`41`/`43`) all rest on artifacts produced by the binaries that ran,
  and on dumps taken from those runs. Reproducibility is a gap in *re-running*, not in what was observed.
- The all-LLE reference build path, which is generated from committed config and behaves consistently.
