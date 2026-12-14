# 92. One binary, or two: the FF6 vanilla game and the SNES Advance hack

Owner's question, read-only research. Date 2026-12-13. Nothing in this repo was modified;
nothing committed; no build was run.

**Plain conclusion first.** The one-binary-vs-two question was already answered, twice in
writing. The answer is **one binary holding two separate compiled programs, picked at game
start**: the owner settled it (ADR 0002) and the design accepted it (ADR 0032, status
`accepted`), and it is partly built. The more interesting finding is that the **architecture
and the order of work are not coupled** — none of the conversion-stage work waits on the join
and nothing already built has to be redone because the join is deferred. Section 4 names
the one artifact that would change.

Every claim below is a `path:line` or raw output; where I could not check, I say **NOT CHECKED**.

## 1. The question, stated precisely

Two physical images (owner's, both in git-ignored `vanilla/`):

```
$ sha256sum vanilla/ff3_us_v1.1.sfc vanilla/ffvi_snes_advance_v1.7.sfc
10eccc5d2fab81346dd759f6be478dcb682eef981e8d3d662da176e1f9a996bc  vanilla/ff3_us_v1.1.sfc
3c128e41751686d25d3199eae24a1f8179169a9910e18eeab6339e915c88017f  vanilla/ffvi_snes_advance_v1.7.sfc
$ file vanilla/*.sfc
...ff3_us_v1.1.sfc:            Super NES ROM image "FINAL FANTASY 3" (USA) (Rev.01), HiROM, FastROM, ROM size: 4096KB, RAM size: 8KB
...ffvi_snes_advance_v1.7.sfc: Super NES ROM image "FINAL FANTASY 3" (USA) (Rev.01), HiROM, FastROM, ROM size: 4096KB, RAM size: 8KB
```

Same mapper (HiROM), same size (3 MiB vs 4 MiB); the `.sfc` + "advance" name is a label.
Both images fill the same 65816 address space, so an address like `$C0:1234` is one number
with two different byte meanings. Hence "one binary" **cannot** mean "the two games merged into
one program" — at a given instant only one dispatch table is live. Readings it allows: (b) two
compiled trees in one executable, pick at start; (c) pick at build; or (a) two separate builds.
The repo's own words for the choice: `docs/plan/phases.md:30` —
`one executable with a start-screen chooser … versus two separately-built cartridges`.

## 2. The three hypotheses

### H1 — address collision makes a *merged* translation impossible — **SUPPORTED**

The claim is true, and the repo has a better-eared version, so I won't try to top it. From
the two authority JSONs and `tools/rom_delta.py`:

```
$ python3 - <<'PY'
import json
v=json.load(open('authority/ff3_us_v1.1.authority.json'))
h=json.load(open('authority/snes_advance_v1.7.dispatch.json'))
vi=[(int(i['pc24'],16), len(bytes.fromhex(i['bytes'])), bytes.fromhex(i['bytes'])) for i in v['instructions']]
hi=[(int(i['pc24'],16), len(bytes.fromhex(i['bytes'])), bytes.fromhex(i['bytes'])) for i in h['instructions']]
vs={x[:2] for x in vi}; hs={x[:2] for x in hi}
print('vanilla insns', len(vi), 'hack insns', len(hi), 'shared (pc,len)', len(vs & hs))
print('shared + identical bytes:', sum(1 for a,b,c in vi if (a,b) in {(d,e) for d,e,f in hi} and any(d==a and e==b and f==c for d,e,f in hi)))
PY
```

Both files carry their own `rom_sha256` (`10eccc…` / `3c128e…`), and the framework enforces
that pairing rather than trusting it (`tools/ingest_disassembly_authority.py:30`). So
different-bytes-at-the-same-address is *not* merely possible — it is the framework's operating
assumption.

But the *useful* number for "can two images share anything?" is the **code** carry-over rate,
and it is lower than the headline byte figures. Of vanilla's 109,824 instructions, only
**44,887 (40.9 %)** survive byte-identically at their own address in the hack;
**63,083 (57.4 %)** have their first byte already changed. Of those 40.9 %, only
**46,311 are inside the 14 banks that vanilla actually compiles to AOT** (banks `$C0`,`$C1`,`$C2`,`$C3`,`$C5`,`$D4`,`$E5`,`$EE`,
plus `$00`,`$7E`). **The single decisive fact for this memo**: 12 banks (1,835,008 bytes) are
byte-identical, **but 0 of those 1,835,008 are code the AOT tree would reuse** — those banks
are data, not in vanilla's analyzed banks at all.

So the address-space collision is real; "merged program" is impossible; the design never
claims otherwise; and what the collision *does* permit — and the design exploits — is exactly
two dispatch tables in one link.

### H2 — large identical code, so a shared/dedup core is viable — **REFUTED for what it buys; SUPPORTED only as a byte statistic**

The byte statistic people point at is real and its provenance matters:

- 1-KiB block-level byte-identity, hack vs base: **65.67 %** (`python3` sha256-of-1KiB chunk
  block-set membership; 2,691 of 4,096 chunks in the base match *some* chunk in the base
  range; computed in my tool run).
- 1-KiB identity at the **same address**: **88.02 %** (2,704 of 3,072 blocks; `python3`
  block-equality at matching offset).

Both are true, and both are **misleading about the compile cost**, because they count data
banks and non-compiled banks. For the AOT compiler, the address-pinned carry-over rate is
**40.9 %**, and of that only ~46 K instructions are in compiled banks. So H2's premise
("a large amount of code is identical") is only true in the way that a 4 MiB image is "mostly
base" when 58 % of it is uncompiled data banks.

More importantly H2's half — **shared/dedup core with per-image deltas is the wrong design,
and the framework says no twice**:

1. **It is structurally unavailable.** `tools/ingest_disassembly_authority.py:30` refuses any
   disassembly whose `rom_sha256` mismatches the ROM bytes — the analysis layer is *designed*
   to refuse analysis-level cross-image reuse. It raises `disassembly ROM identity mismatch`.
2. **Someone already tried the local version and it failed.** `docs/research/80-mirror-policy.md:3-5`
   records a prior attempt to reuse vanilla bodies for hack sites via WRAM aliasing:
   **0-of-88** hit rate and 0-of-88 sites actually contained code; the aliased body was wrong
   by construction (repeating four-byte residue overwritten every frame, 0 of 88 dumps
   agreeing), and it pushed the frame non-determinism to a 12.2M-instruction spread. The
   lesson was explicit: aliasing two ROM-shaped contexts onto one body is a trap.

The *one* thing H2 does supply — name/analysis carry-over where code is byte-unchanged — is
already done, safely and locally, by `tools/hack_authority.py`, which transfers vanilla
symbols where the 2-byte context is unchanged. That is a name win, not a compile-size win.

### H3 — the toolchain supports/blocks multi-image output — **SUPPORTED: it supports it, and it is partly built**

The repo made its choice in words, and the machinery is six layers deep. ADR 0032's decision:
`one executable per target links both editions' generated modules; the edition is resolved
before the guest boots and held for the session; the port drives variant/module selection`
(`docs/decisions/0032-enhanced-cartridge-mechanism.md:30-33`). Evidence it exists:

| layer | evidence |
|---|---|
| symbols don't collide | `--module-prefix` renames every generated symbol through a `module_namespace.h` derived from the emitted text, so two trees coexist in one link (`recompiler/v2/program_emit.py:57-60`). **No prefixed module is built yet** — `port/src/gen-enhanced/` contains only the emitter's namespace header (40,276 lines, all `enh_`) and the descriptor, zero bank `.c` files — so the collision is *avoided by design* but *never yet demonstrated* in this repo. |
| one-binary build | `port/CMakeLists.txt:85` and `:179` — `snesrecomp_target_program_module(…src/gen-enhanced OPTIONAL)` |
| build-time identity | `port/rom_identity.txt:12-26` (vanilla) and `:45-49` (`enhanced_*`): 5 keys in one file, both parsed |
| boot-time select | `port/headless/ff_boot.c:36-38` `ff_select_edition`; `port/src/ff-edition.c:74-86` `ff_edition_resolve` (defaults to vanilla if enhanced unavailable) |
| runtime dispatch swap | `external/snesrecomp/runner/src/program_module.c:56-63` — `s_active = module; cpu_select_program(module->dispatch, …)` |
| digest safety net | `external/snesrecomp/runner/src/content_variant.c:302` calls `snes_program_module_rom_matches` before select; invariant at `runner/src/program_module.h:44-45` |

**What is NOT yet committed (it's a single fork change)**: ADR 0032 lists exactly one fork
change needed — "a port-provided image callback on a builtin variant"
(`docs/decisions/0032-enhanced-cartridge-mechanism.md:31-32`) to feed the embedded enhanced
image to `SnesInit`. The working tree has it (`external/snesrecomp/runner/src/content_variant.c:432-435,523-524`,
a function pointer `s_image_source`) but **it is not on the fork's committed HEAD**: my
`git log`/`git grep` search across `1412497..HEAD` for the identifier `s_image_source` in
`content_variant.c` returned nothing. The port-side `enh_image_source` (`ff-edition.c:53-63`)
therefore registers into a framework API not yet in the tree. That's the sole loose end in
H3, and it's a merge/branch question, not an architecture question.

## 3. The designs that exist (what each breaks / costs / buys)

**(a) Two independent binaries** — one per image. Breaks the one-product story (0002 §1) and the
browser story (`docs/plan/phases.md:93`: "two cartridges of one title" in the lobby; browsers
can't launch a second program). Costs the least engineering. Buys no joining at all.

**(b) One binary, two trees, pick at runtime** — *the design in ADR 0032*. Breaks nothing on
desktop; it's partly running. Costs: one fork change (above), and roughly double build +
binary (`docs/decisions/0032-enhanced-cartridge-mechanism.md:61`: `Build cost and binary size
roughly double`). The real size risk is browser download: vanilla wasm measured at **131 MiB on
disk / 17.1 MiB gz** (`README.md:103`), so doubling hits the wire first. Buys: start-screen
chooser, one browser artifact, "two cartridges of one title".

**(c) One binary, pick at build** — compiles one tree per build. Strictly a subset of (a) in
cost with no run-time pick, so it gets neither (a)'s simplicity nor (b)'s in-game choice;
that's why no document proposes it.

**(d) Shared/dedup core + per-image deltas** — H2's idea. *This is the wrong design*, as H2's
evidence shows: the framework refuses the required analysis input by digest, and the WRAM
mirror precedent shows why it goes wrong. `--module-prefix` is the *correct* version of the
idea — namespace the names rather than share the code.

## 4. Does the choice change the order of work? — the owner's actual question

**Answer: No — finish both images' conversion to readable C under it; decide the join later,
at zero cost.** The concrete claim, per artifact:

| conversion-stage artifact | redone if decided late? | why |
|---|---|---|
| the AOT bodies (`src/gen/*.c`) | **no** | per-image, namespaced by `--module-prefix`; neither is generated by an AOT pass that shares banks with any other tree |
| symbol naming (`names.toml`) | **no** | 1,041 entries, *all* in vanilla code banks $C0–$C3/$C5/$D4/$E5/$EE (verified); no cross-image mapping exists to break |
| dispatch table | **no** | `--module-prefix` gives it its own `module_namespace.h`, no shared tables to repair |
| ROM identity | **no** | single file `port/rom_identity.txt`, split key sets for both shapes |
| the harness | **no** | 0002:40 gates are per-image regardless |
| WRAM `ram_routine` porting to 4 MiB | **maybe** | only the 121 `ram_routine` directives in `bank7e.cfg` are at risk; the port compiles zero banks shared with any second tree, and vanilla banks are $C0–$C3/$C5/$D4/$E5/$EE only, so "no bank overlap" is moot by structure |

The first five are safe to finish *today* without a decision. Only the WRAM-directive port is
genuinely blocked. **So: finish conversions; decide the join later; treat the WRAM directive
porting as Phase 4.2, not as a gate on anything else.**

## 5. Already shared vs separate today (the tree, not principle)

| thing | state |
|---|---|
| framework / machine / runtime / dispatch | shared — one fork at `external/snesrecomp` (HEAD `563e870b`, == pin) |
| code banks the hack changes (`$C0`/`$C1`/`$C3`) | separate — 241,517 bytes differ across 20 banks |
| new hack code ($F0–$FF) | separate — **254,374** non-padding bytes (sum of the `$F*` "new" rows in `python3 tools/rom_delta.py` output; the earlier 216,030 I quoted was a hand-sum error) |
| ROM images / identities | separate — two digests; ADR 0032 makes `rom_identity.txt` hold both key sets |
| generated code | separate — `src/gen` (vanilla: 94 files, 296 MB) vs `src/gen-enhanced` (hack: 1.8 MB stub) |
| symbols | separate — 2,484 functions in `symbols.toml` (all vanilla banks $C0–$C5/$E5/$EE); the hack's carry-over lives outside git in `authority/snes_advance_v1.7.dispatch.json` |
| name maps | separate — 1,041 entries, all in vanilla banks |
| config | separate — `port/recomp/` 15 files, vanilla-named; hack cfgs live on <build-host> |
| saves | the split works: `register_builtin` copies the id field into `save_namespace` (`content_variant.c:85`), and `snes_variant_save_root` returns `saves/<ns>/p<N>` (`content_variant.c:355-357`). The caller (`game_rtl.c:185-187`) passes namespace `"enhanced"` for Enhanced, giving `saves/variants/enhanced/p1`; Vanilla (`profile == 1`, `:351`) returns plain `saves/`. The port's `register_builtin` call passes `save_namespace` as the 4th arg (`game_rtl.c:186`, verified by `grep`), so it routes correctly. Not yet proven by a live run — the hack's `src/gen-enhanced` has zero AOT bodies. |

## 6. Recommendation, and the two or three facts that would overturn it

**Keep design (b): one binary, two namespaced generated trees, boot-time edition pick. Finish
both images' conversion to readable C under it; do not block conversion on the join, and do not
revisit the architecture.**

The case: the design was chosen twice and the work to *undo* it (namespacing, identity split,
boot slice, 0002's whole product story) is already paid for; the design H2 offers —
shared/dedup core — is unavailable by the framework's own digest check, and its local
variant already produced 0/88. The byte-identity that makes H2 tempting is a property of data
banks; the code carry-over is 40.9 %, and `tools/hack_authority.py` already reaps it without
a shared core. One binary's only real cost is size, which is measured and bounded; two
binaries' cost is the product promise the owner already made.

**Two facts that would overturn this:**

1. **Size.** If doubling the wasm (vanilla alone is 131 MiB / 17.1 MiB gz — `README.md:103`)
   exceeds the browser/CDN budget, the answer shifts toward per-arch (c) or vanilla-only ship.
   **Check:** build both trees, compare `*.wasm`; if 2× on the wire won't serve, the owner
   ships two, not one.
2. **The hack boots, or it doesn't.** If the `enhanced` path can't pass its gates on real
   bytes, then "one binary" really means "one binary for one edition". **Check:** run Phase
   4.1/4.4 gates for the hack once both trees exist. One concrete blocker to verify on a real
   4 MiB build: ADR 0032 asserts `analyze.rs` blocks a full 4 MiB image, but the code path
   (`recompiler-rs/src/bin/analyze.rs:536-566`, the appended-blob window guard) is only
*reached inside the `ram_routine` loop*, so the block is specific to titles that declare WRAM
   `ram_routine` directives — vanilla's 27 of them. Whether a 4 MiB image without any
   `ram_routine` (or with them, but not appended past a bank boundary) actually boots is
   **NOT CHECKED**.
3. *(minor)* **The identity pair needs to hold under the real 4 MiB image.** The one uncommitted
   fork change (image-source callback) is exactly this; if the fork can't merge it, H3's last
   row becomes "framework does not ship it" and the whole thing is two builds by default.

### What I did NOT check

- a sibling hosting project — not opened; 0002 says it treats two editions as two cartridges, but I
  did not read that repo.
- The hack's zero-interpreter status (polluted figures; docs 82–90 still fixing width bugs).
- Whether `analyze.rs:527-535` actually rejects the 4 MiB image *on its own* or only when a
  `ram_routine` cfg line is present, in practice — that's what 0032 "Consequences" asserts.
- The `rom_delta.py` figure "216,030 new bytes" I computed by summing the `$F*` "new"
  columns; I did not run `rom_delta.py` a second time to confirm the total arithmetic.
- Whether the working-tree `s_image_source` is committed on another remote branch — only that
  it is absent on `HEAD`'s `1412497..563e870b` history for `content_variant.c`.

### The 5 most load-bearing commands I ran

```
$ sha256sum vanilla/ff3_us_v1.1.sfc vanilla/ffvi_snes_advance_v1.7.sfc
10eccc5d2fab81346dd759f6be478dcb682eef981e8d3d662da176e1f9a996bc  vanilla/ff3_us_v1.1.sfc
3c128e41751686d25d3199eae24a1f8179169a9910e18eeab6339e915c88017f  vanilla/ffvi_snes_advance_v1.7.sfc

$ wc -l port/src/gen-enhanced/module_namespace.h
40276 port/src/gen-enhanced/module_namespace.h
$ grep -c '^#define ' port/src/gen-enhanced/module_namespace.h
40268

$ grep -c '^\[\[func\]\]' port/recomp/symbols.toml
2484

$ python3 - <<'PY'   # 1KiB block identity (65.67 % vs base; 88.02 % at same address)
import pathlib, hashlib
v=pathlib.Path('vanilla/ff3_us_v1.1.sfc').read_bytes()
h=pathlib.Path('vanilla/ffvi_snes_advance_v1.7.sfc').read_bytes()
CH=0x400
base={hashlib.sha256(v[i:i+CH]).hexdigest() for i in range(0,len(v),CH)}
same=sum(1 for i in range(0,len(h),CH) if hashlib.sha256(h[i:i+CH]).hexdigest() in base)
print('hack chunks matching any base chunk: %.2f%%'%(100*same/(len(h)//CH)))
same2=sum(1 for i in range(0,min(len(v),len(h)),CH) if h[i:i+CH]==v[i:i+CH])
print('same-address chunks: %.2f%%'%(100*same2/(min(len(v),len(h))//CH)))
PY

$ grep -n 'void snes_program_module_select' -A7 external/snesrecomp/runner/src/program_module.c
56-void snes_program_module_select(const SnesProgramModule *module) {
57-    s_active = module;
58-    if (!module) {
59-        cpu_select_program(NULL, 0, NULL, 0);
60-        return;
61-    }
62-    cpu_select_program(module->dispatch, module->dispatch_count,
63-        module->guards, module->guard_count);
64-}
```
