# All-bank extension of the body-anchored exit-convention probe (2026-12-12)

Extends `exit_probe_2026-12-12.py` (scoped to banks `$C3`/`$EE`, which reported
227 relocated callees / 448 proven lines) to **every bank cfg in `port/recomp/` that
names an exit fact**. Same method, same prover, same classification rule: a callee's
proof body is its contiguous vanilla-authority rows from the entry through the first
`RTS`/`RTL`/`RTI` (cap 64 ins / 512 B); a body found **exactly once** in the 4 MiB
`romhack-1.7.sfc` image relocates to that address; the repo's deterministic prover
(`tools/prove_exit_widths.Prover`) walks a synthetic authority sitting at the hack
addresses and proves `exit_mx_variant` lines per entry `(M,X)`.

**Nothing here was run on a remote host and no claim about emitted-program effects is
made** — see *What this cannot say* at the end.

## What "all banks" means here

The exit facts are keyed to pc24 (`0xC00000 + LoROM file offset`), so a callee belongs
to the physical bank of its **address**, which is not always the `bank<tag>.cfg` file
it is written in (`docs/research/66` §2 notes the same mapping). The probe classifies
by address bank. Nine bank files carry exit facts:

```
$7E $C0 $C1 $C2 $C3 $C5 $D4 $E5 $EE      ($00 has none)
```

## Run

```
$ cd <local-work>/collab
$ python3 exit_probe_allbanks_2026-12-12.py <local-repo> \
      --emit-cfg build/t13/exitx --emit-tsv build/t13/bodyxfer_all.tsv
```
(wall 1.7 s; full verbatim transcript in `build/t13_transcript.txt`)

```
exit-fact callee addresses across ALL bank cfgs: 3239 (lines 5939) over banks $7E $C0 $C1 $C2 $C3 $C5 $D4 $E5 $EE

 bank callees f-lines same_addr_auth in_place reloc win_only selfct proven_lines   chg
$7E        1       1              0        0     0        0      0            0     0
$C0      273     503            228      200    20        2     15           25     0
$C1      782    1484            289      165   123        3    106          220     0
$C2      812    1652            477      257    60        2     48          104     0
$C3     1221    1825              1        0   192        2    190          340     0
$C5        6      20              5        4     0        0      0            0     0
$D4       12      22             12       12     0        0      0            0     0
$E5       12      29              0        0      5        0      5           18     0
$EE      120     403             23       17    35       21     35          108     0
  ALL    3239    5939           1035      655   435       30    399          815     0
```

Per-column meaning: `callees` = distinct callee addresses named by that bank's exit
facts; `f-lines` = committed exit-fact lines naming them; `same_addr_auth` = how many
of those addresses have a row in the **committed** hack authority
(`authority/snes_advance_v1.7.authority.json`) at that same address; `reloc` = bodies
that end on a return and occur exactly once in the hack at a *different* address;
`in_place` = identical body at the same address; `win_only` = unique but no return
inside the cap (weaker); `selfct` = relocated bodies whose nested calls are all
settled by the prover in the population (self-contained proofs); `proven_lines` =
`exit_mx_variant` lines the prover derives on the de-shifted authority; `chg` = of
those, lines whose width differs from the vanilla committed fact on the same entry key.

**Total: 3,239 exit-fact callees, 435 relocated, 399 self-contained, 815 proven
`exit_mx_variant` lines** — against 227 / 223 / 448 from the `$C3/$EE`-only run. The
widen buys **+367 proven lines** (815 vs 448), +62 % on top of the scoped result,
concentrated in `$C0` (+25), `$C1` (+220), `$C2` (+104) and `$E5` (+18) — banks the
scoped probe never looked at.

Class totals: `absent_ret 1119`, `absent_window 326`, `ambiguous_ret 11`,
`body_short_or_gap 663`, `identical_in_place_ret 560`, `identical_in_place_window 95`.

The relocated population lands in banks `{phys 0: 20, 1: 123, 2: 60, 3: 192,
37(0x25): 5, 46(0x2E): 35}` — note phys `$40` (`$C0` content at the top window)
carries 20, and the `$C1`/`$C2` `0x20`/`0x21` windows carry the rest; the `$C3`/`$EE`
run's 192+35 are a strict subset. 29 distinct deltas (scoped run saw 13), heaviest
`+1` (106), `-82` (66), `+95` (47), `+2` (35), `+150` (30), `+33` (23).

Variants proven per callee: `{0: 75, 1: 107, 2: 152, 4: 101}` (75 relocated callees
still prove nothing; 101 prove all four entry variants); 22 callees have one partial
variant. Proven widths match vanilla exactly: `committed-value-same 815 + changed 0`,
`de-shifted vs vanilla identical 815, different 0` — the relocation changes no width
that the prover can see.

Candidates emitted (one block per callee with a byte comment naming the proof, under
the repo's `docs/research/62` §3 convention):

```
build/t13/exitx/exitx_bankc0.cfg    25 lines
build/t13/exitx/exitx_bankc1.cfg   220 lines
build/t13/exitx/exitx_bankc2.cfg   104 lines
build/t13/exitx/exitx_bankc3.cfg   340 lines
build/t13/exitx/exitx_banke5.cfg    18 lines
build/t13/exitx/exitx_bankee.cfg   108 lines
                                   ------
                                   815 lines
```
Per-callee table: `build/t13/bodyxfer_all.tsv` (435 rows).

## Controls

### Holdout (method soundness)
The same prover over the **vanilla** rows for the same 1,090 relocated + in-place
callees, compared only on their `exit_mx_variant` lines:

```
HOLDOUT on vanilla rows for this population: agree 2017, disagree 0, prover silent 146
```

The scoped probe reported 527 / 0 / 6; the wider population is 2,017 lines with zero
disagreements — the prover remains sound on every one of them before any relocation
question is asked.

### Negative control (alignment), three shapes

A mis-anchored authority must **not** come out with the same numbers, so the honest
verdict is not just "does it prove". The scoped run collapsed 448→272/60 under a
1-byte grid shift (docs/research/66 §3 M1 falsification 2). On the wider population
the three defensible formulations behave as follows (transcript `build/t13/controls*.py`
output inside `build/t13_transcript.txt`):

1. **Synthetic-only authority, ±1 grid, target label unshifted** (`controls2.py`) —
   this is exactly the procedure the docs' 448→272/60 came from (authority moved to
   `h±1`, prover re-seeded per body at the **unshifted** label):
   ```
   SCOPED $C3/$EE: honest 448; control +1: 272, control -1: 60     (matches doc)
   ALL-BANKS:      honest 815; control +1: 546, control -1: 106    (−33 %/−87 %)
   ```
   So the doc's "detected most of the time" reproduces under this exact shape and
   extends: 62 % / 87 % of the 815 honest lines are lost on the wider population.
2. **Whole-vanilla authority + shifted body, target label shifted with the grid**
   (`controls3.py`) — the realistic configuration, because the real hack's bytes
   surround the moved body, they are not deleted around it:
   ```
   SCOPED $C3/$EE: honest 452; +1: 451 same-as-committed 451; -1: 458 same 458
   ALL-BANKS:      honest 862; +1: 863 same 863;           -1: 877 same 877
   ```
   With full grid support a ±1-shifted body **still proves and still proves the same
   width as the committed fact** (815 of 815 lines identical, 0 differing). In this
   shape the control is **blind**: it proves the wrong-body case exactly like the
   honest case.
3. **Synthetic-only authority, target label shifted with the grid** (the `main()`
   `negative control shift` lines): **no collapse at all** (815→815). Both ends
   shifted = perfectly consistent authority at a different address = a *correct*
   body at the new label. This form cannot detect a mis-anchoring by construction.

**Net for the negative control:** the mis-anchoring detector of the earlier probe was
an artefact of **walk starvation** (missing neighbours), not a general property. The
detection rate runs from 87 % (form 1, −1) to 0 % (form 2) depending on how much
intact image sits around the body. The unique whole-body byte match remains the only
reliable guard, and the prover's own grid-refusal covers only half the grid error.

### Width-change identity
`width_relocated_lines = width_original + width_changed` (815 = 815 + 0). No relocated
body's proven widths disagree with the vanilla fact at the same entry key. This is a
**method** result (the prover walks the same bytes in both runs), not independent
corroboration.

## What this cannot say (and would be speculation to guess at)

The probe proves **facts**, i.e. it can put an `exit_mx_variant` line for a callee at
its hack address, backed by a byte-unique proof body and a deterministic walk. What it
**cannot** tell you, and the analyzer on the build host (currently down; nothing here was run on
any remote host) is what decides:

- whether that fact, loaded into the hack's cfg tree, **changes the emitted program**:
  which `lle_only` variants become `aot_eligible`, which `unproven_call_at_*` reasons
  disappear, how many node keys disappear (docs/research/62 §7 / t8 measured −29 keys),
  and whether the t12 join even names the 435 relocated hack addresses with matching
  entry widths. The only prior measured instance of that effect, on 22 `$C3/$EE`
  lines, flipped 4 variants (`t11work/WORKLOG_T10.md` §1/§8); we deliberately do not
  scale that.
- whether the fact is *correct about the hack*: the hack's own decoded manifest (its
  `exit_modes` / `exit_mode_sets`, t8's veto list) is the only second witness, and it
  lives in `analysis1-t11/manifests/` on the build host — unreachable today.
- whether a relocated body is *live* code called by the hack rather than a dead copy —
  a unique byte match proves uniqueness, not reachability.
- how many of these bodies are *hot* — the corpus cost join (`docs/research/55` §2)
  needs a hack build that doesn't exist yet.
- the `$C0` figure **228 / 273** of the bank's exit-fact callees have a row in the
  committed hack authority at the *same address* — the by far the highest of any bank
  (next: `$C2` 477/812, `$C1` 289/782, vs `$C3` 1/1221). That is evidence that
  **content in $C0 is disproportionately untouched by the patch** (same-address rows
  mean byte-identical carry), which is why `$C0` is the one bank where the probe
  itself finds few relocated bodies (20 of 273) and few new lines (25): the bodies are
  mostly *still where they were*, so the body-anchored relocation step has almost
  nothing to move.

## Files

- `exit_probe_allbanks_2026-12-12.py` — the widened probe (new file)
- `build/t13/exitx/exitx_bank{c0,c1,c2,c3,e5,ee}.cfg` — 815 candidate lines
- `build/t13/bodyxfer_all.tsv` — 435 relocated-callee rows
- `build/t13_transcript.txt` — verbatim run + control outputs (`controls2.py` /
  `controls3.py` under `build/t13/`)
