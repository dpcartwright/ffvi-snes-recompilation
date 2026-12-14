# 51 — Dead-register poisoning: Top Gear's `TG_DEAD_*` as an AOT exit-contract falsifier

**Source:** `docs/research/40-topgear-lessons.md` (the technique and why it is the gap behind
`docs/research/13` §8) and `docs/research/41-topgear-adoption.md` §6 (the poison-and-check sketch);
the device itself in the Top Gear clone @ `7079aa36`:
`src/port/port.h:79-87` (the `TG_DEAD_*` declaration), `src/lockstep.c:445-464` (`poisonDead`),
`:717-720` (junk applied after the comparison).
**Date:** 2026-12-06.

**Status.** Design + implementation + proof, in a fork. Instrument OFF by default; when off the hook
is one non-inlined call plus one predictable branch per AOT node return, and no state is touched.
The controlled proof is green (§6.1); the real-machine runs are in §6.2.

---

## 1. What in our architecture plays the role of Top Gear's dead registers

Top Gear declares, **per routine**, the guest registers *no caller reads after the routine returns*
(`port.h:79-87`: `TG_DEAD_A/X/Y/FLAGS/NVZ`). In verify mode those slots are dropped from the
call-by-call comparison *and* overwritten with junk after the call returns
(`lockstep.c:445-464`, applied at `:717-720`). If a caller does read one, some hashed observable in
the run changes and **the wrong declaration is caught by the suite instead of argued about**.

Our v2 ABI deliberately has **no per-call register contract to declare against**:
`external/snesrecomp/recompiler/v2/cfg_loader.py:6-11` — "`ret_y` / `carry_ret` — return value is
never materialised; flags and registers live in the CpuState struct … `y_after:` / `x_after:`
call-site index increments are dead with the new ABI (caller and callee both see cpu->X / cpu->Y)".
Caller and callee share one `CpuState` (`runner/src/cpu_state.h:85-184`), so there is no
"register the caller cannot see" to declare. Nothing in the tree declares a dead register today;
that absence is precisely why a static claim like the doc 13 §8 pin inference had nothing to
falsify it.

What the architecture **does** carry, once per node, is a **declared exit mode**: the emitter's
`exit_mode_sets` fact (`recompiler/v2/program_analysis.py:103`, serialised at
`program_emit.py:954` into `src/gen/program_manifest.json`) — and every compiled call site *acts*
on it. After `_r = bank_XX_YYYY_MmXx(cpu)` the emitted continuation tests the pair it came back in:

```c
/* port/src/gen/bank00_part00_v2.c:2983 (one line, rewrapped) */
if ((((cpu->m_flag & 1) << 1) | (cpu->x_flag & 1)) != 2) { RecompStackPop();
  return interp_tier_dispatch_tail(cpu, (((uint32)cpu->PB << 16) | 0x8250u),
                                   0x008250u, _entry_s, _hrv); }
  /* callee returned widths this continuation was not compiled for */
```

That is the one piece of guest state a caller consumes **because a per-node declaration says so**.
So the mapping is:

* **TG's dead-register declaration** ⟶ **our per-node exit contract**, with the exit mode pair as
  the one instance the generator writes for all 13,820 nodes and an operator-written per-node
  declaration for any *other* guest slot.
* **TG's "after every call"** ⟶ **the node's EXIT**, at `recomp_stack_pop_common`
  (`runner/src/common_cpu_infra.c:855-897`), the single choke point a compiled return passes through
  before its caller's next instruction runs. This is the exact analogue of poisoning after
  `compare()`: it is the only point at which "what the caller is entitled to read" is defined.
* **TG's recording hash** ⟶ whatever gate the run already has: the headless per-frame
  `wram=`/`fb=` FNV (`port/headless/ff3_headless.c:75`), the co-sim's `combined`/`wram` per-checkpoint
  hash (`tools/cosim.sh`), or the story corpus' interpreted-instruction count
  (`tools/save-corpus-run.sh`). Note the co-sim's **default compare set excludes CPU registers**
  (`tools/cosim.sh:21`), so a poisoned register is caught only when a wrong read *reaches RAM or the
  PPU* — which is the correct semantics, not a defect: a read whose value nobody consumes is not a
  mis-attribution.

We do **not** ship a hand-written declaration table for 13,820 nodes: doc 40's own verdict is that
per-routine declarations do not scale to a generator. The instrument is the *mechanism* plus a
declaration file the operator writes for the handful of nodes under investigation — the same
authored-data shape as Top Gear's registry, sized for a dispute rather than for a port.

## 2. Exactly what is poisoned

Register letters in the declaration file, and the junk transform (Top Gear's shapes from
`lockstep.c:451-463`):

| letter | slot | transform |
|---|---|---|
| `A` | `cpu->A` (16-bit slot) | `^= 0xA5C3` |
| `X` | `cpu->X` | `^= 0x5A3C`, then `&= 0xFF` if `x_flag` |
| `Y` | `cpu->Y` | `^= 0x3C5A`, then `&= 0xFF` if `x_flag` |
| `P` | the `N/V/Z/C` mirrors, re-synced into `P` | each flipped (`TG_DEAD_FLAGS`) |
| `D` | `cpu->D` (direct page) | `^= 0x5A5A` |
| `B` | `cpu->DB` (data bank) | `^= 0xA5` |
| `M` | the `(M,X)` mode pair, re-synced into `P` | each flipped — the auto-derived form (`* M`) |

`A` is poisoned as the whole 16-bit slot even in M=1: the high byte is live state that surfaces
under `XBA` / `PHA-16` (`cpu_state.h:86-97`).

**Excluded, deliberately:**
* `S` (stack pointer) and `PB` — structural, not a value a caller "reads as a contract"; poisoning
  them is not a falsification test, it is an abort.
* **LLE yield unwinds** (`RecompStackPopYield`, `common_cpu_infra.c:928`). The frame is *not*
  finished there: the bounce site resumes the interpreter "with cpu exactly as the compiled callsite
  left it" (`cpu_state.h`), so the routine is still in flight and poisoning mid-frame would corrupt
  live state rather than test a contract. Only real returns (`RecompStackPop`,
  `common_cpu_infra.c:899`) are poisoned.

We also do **not** implement Top Gear's real-value recovery (`lockstep.c:447-450`, which exists
because they re-run the C body from a saved state). There is no second run to restore for, so a
repeated poison compounds; that is harmless for a falsifier (a correct caller never reads the slot)
and is called out as a limit in §4.

## 3. Why poisoning there cannot break correct code

1. **Off unless declared.** `SNESRECOMP_POISON_DEAD` unset ⇒ zero declarations ⇒
   `PoisonGateOnExit` is a branch that returns. The declaration file is read-only and must be an
   absolute path (the same refusal the clkread trace makes), so an unattended run cannot pick up a
   stranger's declaration from a cwd.
2. **Only a declared slot is touched, only at a real return.** Every value a routine actually
   produces is written by the routine *before* the pop, so a slot the routine's contract includes as
   an output must not be in the dead set — and when the declaration is right, the poisoned value is
   never consumed and cannot reach any observable. (When the declaration is *wrong* the run does
   diverge; that is item 3, and it is the detection, not a defect.)
3. **A break is the product, not a bug.** If a caller *does* read a declared-dead slot, the run
   diverges. That is a **finding about the declaration or about the caller**, reported by the gate's
   own hash, and the run is a diagnostic run to be thrown away — the same standing as Top Gear's
   verify mode, where `mismatches` fails the run by design.
4. **The failure is loud and attributed.** The module prints the node, the mask and the frame on the
   first events, and a summary (`declarations`, `exits_poisoned`, per-declaration `hits`) at exit.

Compared with Top Gear this version is **stricter in one respect, and that is a stated limit**: they
exclude the case where an interrupt handler *saves* the register without reading it
(`lockstep.c:542-553` bounds their poison by `intDepth`). We do not track interrupt depth at the
pop, so a handler that pushes a poisoned slot registers as a hit even though nothing read it. A
reviewer seeing a single-frame divergence on an interrupt-heavy node should treat that as the first
hypothesis.

## 4. What it cannot catch

* **Only the declarations you write.** The instrument has no derivation pass: a register you forget
  is never tested. The one auto-derived declaration is the exit mode pair (`* M`).
* **Nothing outside the recorded run.** A path the replay never takes is never exercised — the same
  limit doc 41 §6 records for a corpus-based deadness proof: it falsifies a declaration against the
  corpus, never proves safety in unexplored code.
* **It cannot localise the reader.** The report names the poisoned node and mask; naming the
  *consuming* site needs a companion instrument (the WRAM watch / `interp_watch` store hook,
  doc 41 §6), which this gate does not arm.
* **It cannot distinguish "caller bug" from "wrong declaration".** Both are one divergence event.
  Adjudication is manual, exactly as Top Gear's `mismatched` counter is.
* **It says nothing about a poisoned slot that a correct-looking caller rewrites before use** —
  a read immediately overwritten is invisible, and correctly so (nothing observable changed).
* **The LLE resume contract is not covered.** Yields are excluded (§2), so a wrong claim about the
  state a compiled body leaves for the interpreter is out of scope.
* **Not a correctness gate on its own.** A clean run under a declaration means "the declaration held
  in this run", not "the program is right". It is a falsifier, one layer — the posture doc 40 takes
  about `TG_DEAD_*`: an exemption made auditable, not a proof of fidelity.

## 5. Implementation

Fork (git-ignored, the repo's fork protocol `cp -a <tree> build/<tree>-<tag>`):

```
build/snesrecomp-poison/             # pinned external/snesrecomp @ e4239cf + this change
build/snesrecomp-poison.patch        # 393 lines; applies to the pinned tree
    patch -p1 -d external/snesrecomp < build/snesrecomp-poison.patch
```

Verified: applying the patch to a fresh copy of the pinned tree yields a tree **byte-identical** to
the fork outside `.git` (`diff -r --exclude=.git`), and the patch is 5 hunks over 4 files — 3 hunks in
the 2 existing files, plus the 2 new ones. `gcc -std=gnu11 -Wall -Wextra -fsyntax-only` on the new
module is clean (the module's only non-libc symbols are `g_cpu`, `g_ram`, `snes_frame_counter`).

Files touched:

| file | change |
|---|---|
| `runner/runner.cmake` | one line: `src/poison_gate.c` in `SNESRECOMP_RUNNER_SOURCES` |
| `runner/src/common_cpu_infra.c` | `#include "poison_gate.h"`, and one call in `recomp_stack_pop_common`: `if (audit) PoisonGateOnExit(fn);` — `audit != 0` is a real return, so yield unwinds are skipped |
| `runner/src/poison_gate.c` | new: declaration parser, lookup by node name / `$pc24` / `*`, the junk transforms, the summary, and the proof-only synthetic caller |
| `runner/src/poison_gate.h` | new: the module's interface |

Switch and declaration file:

```
SNESRECOMP_POISON_DEAD=/abs/path/to/decl.txt     # unset/empty => off
   # <node-name | $pc24 | *>   <registers from A X Y P D B M>
   bank_00_8067_M1X0   X
   $C018A3             M
   *                   AXY
SNESRECOMP_POISON_PLANT=1                        # proof scaffolding only: the synthetic
SNESRECOMP_POISON_PLANT_ADDR=0x1FFF0             #   caller, a 16-byte WRAM block from here
```

The synthetic caller takes its read exactly once, at the declared node's exit, then re-asserts the
same 16 bytes at every later node exit: a single write at a boot-time node (frame 0) is erased by the
boot's own WRAM initialisation before the first frame hash is taken (observed while building
this proof: an unlatched write at `ClearRAM_M1X0` left the whole sequence identical).
It is scaffolding for the gate's own proof, off by default, and a reviewer may strip it.

Log lines (stderr): `[poison] armed: <n> declarations from <file>`, one
`[poison] frame=<f> node=<name> mask=0x<mm>` for the first four events, and a summary
`[poison] declarations=… exits_poisoned=…` plus one line per declaration at exit.

**Known limits of this version.** The declaration is authored, not derived (§4). Yields are out of
scope (§2). Interrupt-save false positives are not waived (§3.4). There is no per-node counter wired
into the co-sim report yet, so a corpus-scale sweep has to read the run's own hash rather than a
per-node table.

## 6. Proof

### 6.1 Controlled: a synthetic caller that reads a poisoned register

`build/poison-gate/poison_gate_test.c` (compiled against the fork's real `poison_gate.c`, harness at
`build/poison-gate/run.sh`) mimics the generated convention exactly: a callee writes its own output
slot into the shared `CpuState`, the choke point fires `PoisonGateOnExit(node)` — the same call
`recomp_stack_pop_common` makes — and the caller's continuation may then read the slot. The read is
made observable the way the real gate sees it: a WRAM byte the run's hash covers (the co-sim excludes
CPU registers, `tools/cosim.sh:21`). One process per case; the hash is extracted by token, not by
line order. Raw output of `build/poison-gate/run.sh`:

```
### CASE 1  OFF  / noplant (control)
node=bank_00_8067_M1X0 X_real=1234 X_seen=1234 A_real=BEEF A_seen=BEEF ram=00/00 hash=c74b47c8c74a2325
### CASE 2  OFF  / plant   (the mis-attribution, unpoisoned)
node=bank_00_8067_M1X0 X_real=1234 X_seen=1234 A_real=BEEF A_seen=BEEF ram=34/EF hash=564ae0e513f014c4
### CASE 3  ON node-X / noplant (poison lands, nobody reads)
[poison] armed: 1 declarations from <local-repo>/build/poison-gate/decl_node_x.txt
[poison] frame=7 node=bank_00_8067_M1X0 mask=0x02
node=bank_00_8067_M1X0 X_real=1234 X_seen=4808 A_real=BEEF A_seen=BEEF ram=00/00 hash=c74b47c8c74a2325
[poison] declarations=1 exits_poisoned=1
[poison]   node     bank_00_8067_M1X0        mask=0x02 hits=1
### CASE 4  ON node-X / plant   (poison lands, caller reads it)
[poison] armed: 1 declarations from <local-repo>/build/poison-gate/decl_node_x.txt
[poison] frame=7 node=bank_00_8067_M1X0 mask=0x02
node=bank_00_8067_M1X0 X_real=1234 X_seen=4808 A_real=BEEF A_seen=BEEF ram=08/EF hash=7dd26099ca31f408
[poison] declarations=1 exits_poisoned=1
[poison]   node     bank_00_8067_M1X0        mask=0x02 hits=1
### CASE 5  ON other-node / plant (declaration misses the node)
[poison] armed: 1 declarations from <local-repo>/build/poison-gate/decl_other_node.txt
node=bank_00_8067_M1X0 X_real=1234 X_seen=1234 A_real=BEEF A_seen=BEEF ram=34/EF hash=564ae0e513f014c4
[poison] declarations=1 exits_poisoned=0
[poison]   node     bank_00_DEAD_M1X0        mask=0x06 hits=0
### CASE 6  ON $008067 (pc-addressed) / plant (same declaration, by pc24)
[poison] armed: 1 declarations from <local-repo>/build/poison-gate/decl_pc_x.txt
[poison] frame=7 node=bank_00_8067_M1X0 mask=0x02
node=bank_00_8067_M1X0 X_real=1234 X_seen=4808 A_real=BEEF A_seen=BEEF ram=08/EF hash=7dd26099ca31f408
[poison] declarations=1 exits_poisoned=1
[poison]   pc       pc24                     mask=0x02 hits=1
### CASE 7  ON * / M / plant (wildcard fires; mode poison truncates X to 8 bits)
[poison] armed: 1 declarations from <local-repo>/build/poison-gate/decl_star_m.txt
[poison] frame=7 node=bank_00_8067_M1X0 mask=0x40
node=bank_00_8067_M1X0 X_real=1234 X_seen=0034 A_real=BEEF A_seen=BEEF ram=34/EF hash=564ae0e513f014c4
[poison] declarations=1 exits_poisoned=1
[poison]   *        *                        mask=0x40 hits=1
### CASE 8  ON * / A / plant (wildcard fires; A poison is observable)
[poison] armed: 1 declarations from <local-repo>/build/poison-gate/decl_star_a.txt
[poison] frame=7 node=bank_00_8067_M1X0 mask=0x01
node=bank_00_8067_M1X0 X_real=1234 X_seen=1234 A_real=BEEF A_seen=1B2C ram=34/2C hash=f7993529851fb575
[poison] declarations=1 exits_poisoned=1
[poison]   *        *                        mask=0x01 hits=1

== extracted hashes
h1 OFF/noplant          hash=c74b47c8c74a2325
h2 OFF/plant            hash=564ae0e513f014c4
h3 ON node-X/noplant    hash=c74b47c8c74a2325
h4 ON node-X/plant      hash=7dd26099ca31f408
h5 ON other-node/plant  hash=564ae0e513f014c4
h6 ON $008067/plant     hash=7dd26099ca31f408
h7 ON */M/plant         hash=564ae0e513f014c4   (X_seen=0034, mask0x40 lines=2)
h8 ON */A/plant         hash=f7993529851fb575

PASS  poison invisible when the dead slot is not read (h3 == h1)
PASS  gate breaks when a caller reads the dead slot (h4 != h2)
PASS  the planted read is observable with the instrument off (h2 != h1)
PASS  a declaration naming a node the run never exits is silent (h5==h2)
PASS  the same declaration addressed by pc24 is equivalent (h6 == h4)
PASS  the */M wildcard fired (mask 0x40 seen 2 time(s))
PASS  the */A wildcard poison reaches the read (h8 != h2)

GATE CONTRACT HOLDS
```

Read across the rows: with the declaration armed and the caller honouring it, the poisoned slots are
invisible to the gate (h3 == h1) even though `X_seen` plainly reads the junk `4808`; add the one
planted read and the hash moves (h4 != h2). Case 6 shows the declaration addressed by `$pc24` is the
same object as the one addressed by node name. Cases 7 and 8 exercise the two transforms whose
effect is not a plain XOR of the slot the caller reads: `* M` flips the width pair, which truncates
`X` to `0034` — a value whose low byte is what an unpoisoned 16-bit `X` presents here too, so the
hash does not move and the assertion checks the *event* instead (mask `0x40`, one hit); `* A` moves
the read itself (`A_seen` = `BEEF ^ A5C3`), so the hash moves. That is the whole device: a
declaration is falsified by the run, not argued about, and it costs nothing observable when it is
right — including, as case 7 shows, when the poisoned slot is read but its observable byte happens to
be unchanged.

Caveat on the transcript above: each case is its own process, so `[poison]` lines and the harness's
`node=` line interleave in stream order; the hash is taken by token, never by line position.

### 6.2 Real machine

The fork is built into a real headless driver (`build/port-poison-build/ff3_headless`, 1200 boot
frames, `every=200`) and run against the pristine binary built from the same tree
(`build/poison-pristine-build.sh`). Protocol `build/poison-gate/realproof.sh`; raw output in §8.2.

1. **Off by default is byte-identical.** The fork binary with `SNESRECOMP_POISON_DEAD` unset and the
   pristine binary produce the same six per-frame `wram=` hashes. (The two binaries differ — the
   pristine one carries no `PoisonGate*` symbol at all — so this is a behaviour comparison, not a
   copy.)
2. **A wrong declaration fires, twice over.** `* M` — the mode pair declared dead at *every* node
   exit — makes the machine enter a runaway interpreter loop and it never reaches the first
   checkpoint (the `interp_cap` capture in `build/poison-gate/real-star-M.log` shows the loop). The
   exit-mode fact the emitter carries is therefore load-bearing at essentially every node in the
   boot, not a formality. `* X` completes but immediately sticks: every frame from f=200 to f=1200
   hashes to one value, i.e. the game is frozen in a wrong state.
3. **Armed but silent is identical.** A declaration naming a node the run never exits, with the
   synthetic caller armed, gives the same six hashes: nothing was poisoned, so nothing changed —
   the instrument's mere presence is not a perturbation.
4. **A declaration the replay proves dead, and the planted caller that falsifies it.** For
   `ClearRAM_M1X0` and `InitInterrupts_M1X0`, declaring `X` dead at that node's exit leaves the whole
   six-hash sequence *identical*, i.e. this replay has positive evidence that nothing reads `X`
   across that return — a proven-dead declaration, in the sense doc 41 §6 asks for. Arming the
   synthetic caller on that same declaration then moves the hash at every checkpoint
   (`19ddcbe480b79d88` / `c6aaffb7fd3f666c` against the clean `2bc97ca6dde59fce`): the one planted
   read is caught. The two nodes whose `X` *is* read (`interp@$00FF00`, `interp@$C500A6`) never reach
   a clean run, which is the same statement from the other side.

Note what item 1 also implies: the fork's hunk in `recomp_stack_pop_common` — a call per node return —
costs nothing observable when unarmed. The frame hashes are not a cycle counter, so this is not a
benchmark of the call; it is only the claim the gate needs, that arming nothing changes nothing.

One operational caveat learned here: a *hanging* poisoned run is bounded by `timeout` in the harness,
and a poisoned run that changes nothing is still a result — `* M`'s outcome is non-termination, which
the protocol reports as such rather than as a pass.

## 7. Where this sits relative to doc 41 §6 and doc 13 §8

Doc 41 §6 proposed the same habit at a different seam: poison "the registers/bytes the `force_lle`
was protecting" before a disputed site executes, and let corpus hashes decide. That targets the
*site*, and its natural declaration is the pin. This document targets the **caller's contract at the
node's exit**, and its natural declaration is the exit-mode fact the emitter already carries
(§1). The two are complementary: §6's version asks "was this pin load-bearing?", this one asks "is
this node's exit contract true?". Both answer doc 13 §8's actual defect — an attribution published
without a control — by making the assumption *corrupt the run* instead of being argued about.

## 8. Reproduction

### 8.1 Commands

```sh
# fork already at build/snesrecomp-poison; verify it is exactly pristine+patch
cp -a external/snesrecomp build/.check && patch -p1 -d build/.check < build/snesrecomp-poison.patch
diff -r --exclude=.git build/.check build/snesrecomp-poison     # must be empty
rm -rf build/.check

# headless driver with the fork (one build at a time, under the repo's lock).
# port/snesrecomp is the symlink the game's CMake uses; each script swaps it to
# the fork (or back) and restores it on exit.  poison-swap-build.sh configures a
# fresh build dir; poison-fork-rebuild.sh reuses it after an edit to the fork and
# deletes the tainted objects first (the symlink swap makes their mtimes look
# newer than the changed sources).
flock build/ffvi-cbuild.lock bash build/poison-swap-build.sh          # first build
flock build/ffvi-cbuild.lock bash build/poison-fork-rebuild.sh        # after a fork edit
cp build/port-poison-build/ff3_headless build/poison-gate/ff3_headless_fork
flock build/ffvi-cbuild.lock bash build/poison-pristine-build.sh      # same build dir, pristine runner
cp build/port-poison-build/ff3_headless build/poison-gate/ff3_headless_pristine
readlink port/snesrecomp                                             # ../external/snesrecomp (restored)

# §6.1 controlled proof  (harness compiled against the fork's real poison_gate.c)
cc -std=gnu11 -O1 -Wall -Wextra -o build/poison-gate/poison_gate_test \
   -Ibuild/snesrecomp-poison/runner/src \
   build/snesrecomp-poison/runner/src/poison_gate.c build/poison-gate/poison_gate_test.c
cd build/poison-gate && ./run.sh

# §6.2 real machine  (RUN_TIMEOUT bounds a poisoned run; a hang is an answer)
cd build/poison-gate && RUN_TIMEOUT=60 ./realproof.sh ./ff3_headless_fork ./ff3_headless_pristine 1200 200
```

Declaration files used: `<local-dir>/decl_node_x.txt`, `decl_pc_x.txt`, `decl_other_node.txt`,
`decl_star_m.txt`, `decl_star_a.txt` (§6.1); `decl_star_m.txt`, `decl_star_x.txt`,
`decl_unreached_node.txt`, `decl_cand.txt` (generated per node) (§6.2).

Binary identities: fork `c40ce09ad7c4dd3e65f68f16278775f6`, pristine
`cec59eed14edf5732593aba032ce35e6` (md5).

### 8.2 Raw output of the real-machine runs

```

== 1. identity: fork binary with the instrument OFF vs the pristine binary
fork(off): hash f=200 wram=2bc97ca6dde59fce hash f=400 wram=3c9facbecb18c195 hash f=600 wram=c8dc17e1038b1b90 hash f=800 wram=0a0e635ee4bc54d0 hash f=1000 wram=325fb9c9442c59af hash f=1200 wram=e619a2e03d4f7d85 
pristine:  hash f=200 wram=2bc97ca6dde59fce hash f=400 wram=3c9facbecb18c195 hash f=600 wram=c8dc17e1038b1b90 hash f=800 wram=0a0e635ee4bc54d0 hash f=1000 wram=325fb9c9442c59af hash f=1200 wram=e619a2e03d4f7d85 
PASS off-by-default identity

== 2. deliberately wrong declarations: the gate must fire
--- star-M  decl=decl_star_m.txt
[poison] armed: 1 declarations from <local-repo>/build/poison-gate/decl_star_m.txt
[poison] frame=0 node=ClearRAM_M1X0 mask=0x40
[poison] frame=0 node=interp@$00FF00 mask=0x40
[poison] frame=1 node=interp@$000003 mask=0x40
PASS star-M fired (the run no longer completes)
--- star-X  decl=decl_star_x.txt
[poison] armed: 1 declarations from <local-repo>/build/poison-gate/decl_star_x.txt
[poison] frame=0 node=ClearRAM_M1X0 mask=0x02
[poison] frame=0 node=InitInterrupts_M1X0 mask=0x02
[poison] frame=0 node=interp@$00FF00 mask=0x02
hash f=200 wram=3f4c496df9032911 fb=c9b1e505f9a82325
hash f=400 wram=3f4c496df9032911 fb=c9b1e505f9a82325
hash f=600 wram=3f4c496df9032911 fb=c9b1e505f9a82325
PASS star-X fired (hash sequence differs)

== 3. control: a declaration naming a node the run never exits, planted
poison events fired: 0
PASS armed-but-silent is identical

== 4. per-node deadness search, then the planted caller
nodes seen exiting: ClearRAM_M1X0 InitInterrupts_M1X0 interp@$00FF00 interp@$C500A6
  ClearRAM_M1X0: poison INERT over the whole sequence -> a declaration this replay PROVES dead
[poison-plant] frame=0 node=ClearRAM_M1X0 read=003E at $7E:1FFF0
  ClearRAM_M1X0: planted caller reads the dead slot -> hash f=200 wram=19ddcbe480b79d88 fb=c9b1e505f9a82325
PASS planted caller breaks the gate for ClearRAM_M1X0
  InitInterrupts_M1X0: poison INERT over the whole sequence -> a declaration this replay PROVES dead
[poison-plant] frame=0 node=InitInterrupts_M1X0 read=005C at $7E:1FFF0
  InitInterrupts_M1X0: planted caller reads the dead slot -> hash f=200 wram=c6aaffb7fd3f666c fb=c9b1e505f9a82325
PASS planted caller breaks the gate for InitInterrupts_M1X0
  interp@$00FF00: the poison moves the run (X is live here)
  interp@$C500A6: the poison moves the run (X is live here)

RESULT: a real node+register was falsified by the replay, and the planted read was caught
```
