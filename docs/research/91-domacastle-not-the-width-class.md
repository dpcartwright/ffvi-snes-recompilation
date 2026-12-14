# Doc 91 - DomaCastle is NOT the width class (<host-name>, <doc>)

Source: <build-host>:<tree>/romhack-exp/handoff-width/<doc>.md, 35082 bytes, sha256 bb38f9932da20f5f.
Collected verbatim. Original title line follows.

---

# <doc> - DomaCastle is NOT the width class: the fault PC is delivered by an out-of-range indirect jump, and the width is the guest's own

All measurements are on <build-host> (`<build-host-name>`, root), tree
`<tree>/romhack-exp/handoff-width/`, ROM `<tree>/romhack-1.7.sfc`
(`[snes_load] name=FINAL FANTASY 3 coproc=0 chips=2 -> cartType=2`).
Binary: `exe-w6` = `exe-frame` (<doc> carry + <doc> frame recovery) **plus the
<doc> diagnostics, every one of them env-gated and inert when unset**; `exe-frame`
was `cc99bf3aebde7719`, `exe-w6` is `5df962f550b7f330` (and `4045b6a002b1a0c4` /
`e16b73ef06b48e9e` for the two intermediate census builds named in the legs).

---

## 0. Verdict

**The task's premise is falsified, and the falsification is the result.**
`ff6save24Perfect_DomaCastle-s1` is not "an interpreter-entry width that no publisher
ever recorded". There is no width hand-off on its fault path at all:

1. **The packed `P` and the `m_flag`/`x_flag` mirrors agree at every interpreter run
   entry of the run** - `desync=0` over 5712 entries (`[wtrace] totals` line, leg
   `out/w0-dom/`). So "derive the width from the guest's own `P` at entry" cannot
   produce a different width: `P` *is* `M=1`. The candidate mechanism the brief
   offered is excluded by measurement, not by argument.
2. **The guest set that `M=1` itself, with an instruction.** The step ring shows an
   interpreted `SEP #$20` (`E2 20`) at `$C1:0C88` (record `#5161169` -> `#5161170`,
   the `*` width-change marker) 36 instructions before the fault, inside **one**
   uninterrupted interpreter run (no `|` new-run marker between `#5161170` and the
   fault at `#5161206`). No hand-off, no publisher, nothing for the carry to carry -
   and nothing the carry *should* carry.
3. **The faulting PC was jumped to, not fallen into.** <doc> §5.2 read the bytes at
   `$C1:A268-A273` (`18 / 69 02 00 / 85 22 / A5 24 / 69 00 00`), correctly observed
   that they encode `ADC #$0002` / `ADC #$0000` (M=0), and inferred that the guest
   "arrived at M=1" and mis-decoded into the immediate's high byte. The ring says
   something different: **the guest never executed that chain.** `$C1:A26B` was
   delivered by an interpreted `JMP ($0008,x)` at `$C1:0005` (record `#5161205`,
   fetched bytes `7C 08 00`) with `X=$00FC`. And the fetched byte at `$C1:A26B` is
   `$00`, which is an architectural BRK **at either width**, so no width choice
   prevents this fault.
4. **The index was out of range, and it is the defect.** `$C1:0005`'s table is 14
   entries (`$C1:0008..$C1:0023`, ROM: `$01EC $01FB $0257 $024C $94E5 $01CC $0197
   $0170 $0117 $00AF $00AB $0171 $002D $0024`), so `X` can only be `$0000..$001A`.
   Measured history of that dispatch (165 arrivals, `[wtrace_hit]`, leg `w7-dom`):
   `X=$0002` x143, `$0008` x7, `$0004` x7, `$0016` x4, `$000C` x2, `$0000` x1, and
   **`X=$00FC` once, at f=1643** - the fault.
5. **Class.** This is the mechanism <doc> §5.3 names for SouthFigaro: *a corrupted
   guest-side transfer lands the PC on a data byte*. DomaCastle moves out of the
   width class into that one. The repair the brief asked for - adopting a width at an
   unpaired entry - would not have removed the BRK; it would have re-decoded the
   stream and corrupted state in a new place, which is exactly the failure
   <doc> §4.5-4.6 measured and <doc>'s rule forbids.

What the poison is, and how far it is localised, is §5. §6 is the regression bar.

---

## 1. The instrument added by this change (why the earlier legs could not see this)

<doc>/<doc> can answer only questions about **published pairs**. The census in this
change answers the question they cannot: *"at the entry that reaches the fault, what
width is the state in, what does the guest's own `P` say, where did the bit last
change, and which instruction fetched which bytes on the way"*.

`runner/src/snes/interp_bridge.c` (+ ~330 lines, all env-gated, all read-only w.r.t.
guest state):

| piece | file:line (as pushed) | what it records |
|---|---|---|
| `WTraceEntry` ring, `wtrace_note_entry` | `interp_bridge.c:3000-3105` (call site `:3501`, immediately before `handoff_width_check` consumes the declaration) | per run entry: entry PC, packed `P`, the `m/x/emulation` mirrors, the declared pair, the bridge's published pair (+deadline provenance), the armed unwind pair, `S`, bridge/scheduler depth, frame. Counts a mirror-vs-`P` desync live: `[wtrace_desync]` |
| `WTraceStep` ring, `wtrace_note_step` | `interp_bridge.c:3106-3175` (call site in the step loop, `:4580`) | per interpreted opcode: PC, opcode, the operand bytes **captured at fetch time through the bridge bus** (so the `$Cx:0000-1FFF` ROM/WRAM decision is the one the guest saw), live `m/x/e`, `P` as the interpreter holds it, the instruction length those widths imply, `S/A/X/Y`, run id, frame |
| `wtrace_dump` | `interp_bridge.c:3176-3270` | prints both rings plus the pre-existing edge ring and resume-PC ring, and two raw WRAM windows; fires on an architectural BRK fetch (default) or on a watched PC |
| `[wtrace_hit]` | `interp_bridge.c:3122-3171` | one line per arrival at up to 4 watched PCs, with the registers and one named WRAM byte (`SNESRECOMP_WTRACE_HITW`) - the device that produced the index history in §0.4 |

Levers: `SNESRECOMP_WTRACE=1`, `_BRK=0`, `_DUMP=<pc24>`, `_FIRES=<n>`, `_STEPS=<n>`,
`_ENTRIES=<n>`, `_WRAM=<lo>-<hi>`, `_WRAM2=<lo>-<hi>`, `_HIT=<pc>[,<pc>...]`,
`_HITW=<wram-off>`.

Two existing watchpoints were **co-sim-only** (`#ifdef SNES_COSIM`) and therefore
unusable in a port build, which is what blocked the tier question in §5. Both are now
compiled unconditionally (still env-gated, still zero cost when unset):

* `runner/src/cpu_state.c` `cpu_write8` / `cpu_write16` - `SNESRECOMP_WRITE_WATCH`
  exact per-store WRAM watchpoint, attributed with `g_last_recomp_func` (the compiled
  function) and `g_interp816_cur_pc` (the interpreted instruction). The
  interpreter-side watch (`runner/src/snes/interp_watch.c`, `SNESRECOMP_WATCH`) cannot
  see a compiled store at all - that gap is why the AOT arm looked like a run with no
  writer.
* `runner/src/common_cpu_infra.c` `WatchdogCheck` - `SNESRECOMP_WRAM_WATCH`, sampled
  per compiled block, so it also catches a store that does not route through
  `cpu_write8`.

Caveat, stated because it is measured, not assumed: with operand capture on, the
census performs code-space reads one instruction early, and those reads move the
bridge's read-epoch counters that the poll detectors consume. The effect on the
interpreter-heavy control arm was **+36 instructions out of 17 364 874**
(`w5-dom` 17364874 without capture vs `w8-dom` 17364910 with); the faulting arm's
outcome is unchanged (BRK at f=1643, `brk=8 cap=3` with and without the census). The
census never writes guest state.

---

## 2. How the guest arrived at `$C1:A26B` - the ring, verbatim

Leg `out/w2-dom/ff6save24Perfect_DomaCastle-s1/stderr.log:1975-2017` (the dump fires
at the BRK fetch, before the opcode runs). `|` = new interpreter run, `*` = width
changed since the previous record, `[...]` = the bytes fetched at that PC.

```
  f1643  #$5161169   $C10C88 E2 m=0 x=0 e=0 P=07 len=2 sp=$15B3 ...  [E2 20]      ; SEP #$20
  f1643  #$5161170  *$C10C8A AD m=1 x=0 e=0 P=27 len=3 sp=$15B3 ...  [AD ..]      ; M=1 from here on
  ...
  f1643  #$5161187   $C10CC3 20 m=1 x=0 e=0 P=25 len=3 sp=$15B3 a=$0008 x=$0034    ; JSR $FFB4
  f1643  #$5161188   $C10CC6 20 m=1 x=0 e=0 P=26 len=3 sp=$15B3 a=$0000 x=$022C    ; JSR $2769  (pushes $C1:0CC8, S 15B3->15B1)
  f1643  #$5161189   $C127B2 7C m=1 x=0 e=0 P=25 len=3 sp=$15B1 a=$00EE x=$00EE    ; JMP ($27b5,x)  <-- compiled gap, X OUT OF RANGE
  f1643  #$5161190   $C17A1F 85 m=1 x=0 e=0 P=25 len=2 sp=$15B1 a=$00EE            ; STA $2C   (a 2-entry table read as $29a3: code bytes -> $7A1F)
  f1643  #$5161191   $C17A21 20 m=1 x=0 e=0 P=25 len=3 sp=$15B1                    ; JSR $18B0 (compiled body)
  f1643  #$5161196   $C17A29 BD m=1 x=0 e=0 P=24 len=3 sp=$15B1 a=$00D8 x=$00D8    ; LDA $2F61,x
  f1643  #$5161197   $C17A2C 30 m=1 x=0 e=0 P=24 len=2 sp=$15B1 a=$0005            ; BMI -> not taken
  f1643  #$5161198   $C17A2E FA m=1 x=0 e=0 P=24 len=1 sp=$15B1                    ; PLX  -> X=$0CC8  = THE JSR RETURN ADDRESS FROM #5161188
  f1643  #$5161199   $C17A2F 18 m=1 x=0 e=0 P=24 len=1 sp=$15B3 x=$0CC8            ; CLC
  f1643  #$51611A0   $C17A30 60 m=1 x=0 e=0 P=24 len=1 sp=$15B3                    ; RTS  -> pops the NEXT slot: $C10001
  f1643  #$5161201   $C10001 7B m=1 x=0 e=0 P=24 len=1 sp=$15B5                    ; TDC
  f1643  #$5161202   $C10002 68 m=1 x=0 e=0 P=26 len=1 sp=$15B5 a=$0000            ; PLA  -> $7E   (a stale stack slot)
  f1643  #$5161203   $C10003 0A m=1 x=0 e=0 P=24 len=1 sp=$15B6 a=$007E            ; ASL A  -> $FC, C=0
  f1643  #$5161204   $C10004 AA m=1 x=0 e=0 P=A4 len=1 sp=$15B6 a=$00FC            ; TAX
  f1643  #$5161205   $C10005 7C m=1 x=0 e=0 P=24 len=3 sp=$15B6 x=$00FC            ; JMP ($0008,x) -> word at $C1:0104 = $A26B (ROM code bytes 6B A2)
  f1643  #$5161206   $C1A26B 00 m=1 x=0 e=0 P=24 len=2 sp=$15B6                    ; $00 = architectural BRK
```

Supporting facts, each checked against the ROM image with the mapping this build uses
(`$C0+n:addr -> n*0x10000+addr`, verified by the census's own fetch-time bytes at
`$C1:7A1F-7A30`, `$C1:27B0-27B2` and `$C1:0001-0005`):

* `$C1:27B0-27B2` = `0A AA 7C B5 27` = `ASL A / TAX / JMP ($27b5,x)`, and the table at
  `$C1:27B5` is **two** entries (`$27B9`, `$27BC`) followed by code (`4C 94 28` =
  `JMP $2894`). `X=$00EE` selects the word at `$C1:$29A3` = `1F 7A` -> `$C17A1F`: a
  code byte pair read as a pointer.
* The routine entered at `$C17A1F` ends `FA PLX / 18 CLC / 60 RTS`. Its `PLX` consumed
  the return address that `JSR $C1:0CC6` had pushed (`$0CC8` = JSR site + 2, exactly the
  value the ring shows in X after the `PLX`) - so the frame the guest's own call
  protocol depended on is what got eaten, one step downstream of the bad jump.
* `$C1:0000-0005` = [bytes removed] = `PHA / TDC / PLA / ASL A / TAX /
  JMP ($0008,x)`: a dispatch stub that takes its index **in A** from a caller that
  entered at `$C1:0000`. This run entered at `$C1:0001` (from the mis-returned `RTS`),
  so the `PLA` read a *stale* stack byte, `$7E`, and 126 is not an index the 14-entry
  table can answer.

The `[interp_cap] edges:` line of the pre-existing instrument shows the same arrival
from the other side: `$C10005>$C1A26B(jump x1) $C1A26B>$00FFFF(vector x1)`.

---

## 3. The run entries around the fault - `P`, the mirrors, and the pairs

`[wtrace] run entries` (leg `w0-dom`, last 8 before the fault; full 60 in the leg):

```
  f1639  #$4348 entry=$00FF10 P=85(Pm=0 Px=0) mirrors m=0 x=0 e=0 declared=m0x0 published=$C26A95/m0x0/deadline S=$15CF d=1 sched=0
  f1640  #$4350 entry=$00FF10 P=A4(Pm=1 Px=0) mirrors m=1 x=0 e=0 declared=m1x0 published=$C19C76/m1x0/deadline S=$15D1 d=1 sched=0
  f1642  #$4354 entry=$00FF10 P=25(Pm=1 Px=0) mirrors m=1 x=0 e=0 declared=m1x0 published=$C11A28/m1x0/deadline S=$15C2 d=1 sched=0
  f1643  #$4356 entry=$00FF10 P=05(Pm=0 Px=0) mirrors m=0 x=0 e=0 declared=m0x0 published=$C14E6A/m0x0/deadline S=$15BD d=1 sched=0
[wtrace] totals: entries=4356 steps=5161206 desync=0 recomp=interp@$00FF10
[wtrace] total entries=5712 steps=15448545 desync=0
```

Read them in order: the entry that starts frame 1643 arrives at **M=0** with the
pair the carry published for `$C14E6A` (<doc>'s own fix site) - `declared=m0x0`,
mirrors `m=0`, `P=05`. M becomes 1 later, inside that run, by the `SEP #$20` at
`$C1:0C88`. So:

* **no run entry on this path carried a wrong width**, and none carried an
  unrecorded one: the entry census is `paired_ok`/`carried`, `mismatch=0`,
  `unwind_gap=0`, `asserts=0` (`[width_handoff] total` on the same leg).
* **`P` never disagrees with the mirrors** (`desync=0`, 5712/5712 entries), so there is
  no "the state has the right width in `P` and a stale one in the mirrors" case to
  repair. A repair that adopts `P` would be a no-op here by construction.
* distinguishing the brief's two options: this is **"no publisher exists"**, and
  additionally **"no publisher is owed"** - the width changed by guest instruction, in
  one run, 36 instructions from the fault.


---

## 4. Why the width repair must decline here, and what stays

<doc>'s rule is that the repair never papers over a real disagreement: a pair that
was *published* and disagrees is either carried (deadline provenance) or reported and
aborted; an entry with no pair is classified and left alone. DomaCastle asks the
carry to do something it cannot do and should not do:

| question | measurement | answer |
|---|---|---|
| was a pair published for the faulting entry? | the fault is not at an entry at all; it is 36 instructions inside run `#4356` (entry `$00FF10`, `declared=m0x0`, mirrors `m=0`, `P=05`) | no publisher, and none owed |
| does the guest state carry a *different* correct width? | `desync=0` over 5712 entries: `P` bit5 == `m_flag`, `P` bit4 == `x_flag`, everywhere | no: `P` says M=1, the mirror says M=1 |
| would adopting a width remove the fault? | the fetched opcode at `$C1:A26B` is `$00`; `len(op, m, x)` = 2 either way and `interp816.c:1056-1066` vectors BRK architecturally in both modes | no: `$00` is BRK at M=0 and at M=1 |
| what would it do instead? | the entry in question (`$C127B2`, m=1) is the width the ROM's own stretch `$C1:2769-27B2` decodes cleanly at (verified by decoding both ways with the repo's own `recompiler/snes65816.py`: at M=1 it is `AND #$7F / BEQ / LDA / CMP #$04 / BCC / SEC / SBC #$04 / PHX / JSR $1A09 / PLX / ...`; at M=0 the same bytes are `AND #$F07F / ADC $C9,s,y / TSB / ORA ...`) | it would move the run onto a *worse* decode: the ROM wants M=1 exactly where the census finds M=1 |

So the correct behaviour of the carry on this save is what it already does: report
`unpaired`, change nothing. **No width fix is shipped by this change, and the paired-case
assertion is untouched** (`asserts=0`, `mismatch=0`, `unwind_gap=0` on every leg below).

What this change *does* ship is the provenance instrument (§1) plus two watchpoints
that were compiled out of every port build (§1), because the reason <doc> could
misclassify this save is that the tree had no way to ask "what did the interpreter
actually fetch, in what order, and who wrote this byte".

---

## 5. Where the fault actually comes from

### 5.1 The cascade, with the arithmetic that pins each link

Both the new step ring and the pre-existing edge ring agree (`[interp_edges]` in
`out/w2-dom/.../stderr.log:2018+`, and `[interp_cap] edges:` in every dom leg):

```
aot_call $C10CC6 -> $C12769 op=20   JSR $2769 bounces into sub_C12769_M1X0
external $C10CC6 -> $C127B2 op=20   the body tier-downs at the unresolved
                                    indirect JMP (`bankc1_part00_v2.c:131806`:
                                    return interp_tier_dispatch_tail(..., 0xC127B2u,
                                    ...) /* unmodeled region-paced instruction */)
jump     $C127B2 -> $C17A1F op=7C   JMP ($27b5,x) with X=$00EE: the table at $C1:27B5
                                    is 2 entries ($27B9, $27BC); index 119 reads the
                                    code-word pair at $C1:$29A3 = $7A1F
aot_call $C17A21 -> $C118B0 op=20   JSR $18B0 (compiled)
return   $C17A30 -> $C10001 op=60   RTS after `PLX` ate the return address $0CC8 that
                                    `JSR $C1:0CC6` had pushed (X after PLX == $0CC8 ==
                                    JSR site + 2 - the ring shows it)
jump     $C10005 -> $C1A26B         stub `PHA/TDC/PLA/ASL/TAX/JMP ($0008,x)` entered at
                                    $C10001, so PLA reads the stale slot $7E -> index
                                    126 against a 14-entry table -> word at $C1:0104
                                    = $A26B (ROM code bytes 6B A2)
vector   $C1A26B -> $00FFFF         $00 = architectural BRK; then the storm
```

The index at the first bad jump is arithmetically tied to one WRAM byte. The
dispatcher's input is `LDA $7B67 / ASL A / TAX` (`$C1:27AD-27B1`, ROM:
`AD 67 7B 0A AA`):

| arrival at `$C127B2` / `$C10005` | `$7E:7B67` sampled at the arrival | X | valid for the table? |
|---|---|---|---|
| f1106, f1212-f1410, f1326-f1639 (both arms, 329 sampled arrivals) | `$00` | `$0000` / `$0002` / `$0004` / `$0008` / `$000C` / `$0016` | yes (<= $1A) |
| **f1643 (AOT arm, the fault)** | **`$F7`** | **`$00EE`** = 2 x `$F7` mod 256, with **C=1** (`P=$25`, and only a value with bit7 set sets C on `ASL A`) | **no** |

The correlation is exact in both directions, so `DB=$7E` at that `LDA $7B67` (a
program-bank read would have been the constant `$8D` and X would never have varied).

### 5.2 The byte that diverges between tiers

`SNESRECOMP_WRAM_WATCH=0x7b67` (the per-block sampler, ungated by this change) over the
whole 3000-frame leg:

```
AOT arm   (exe-w6, default):            out/r6c-dom, logs/r6c-blockwatch.log
  f44   $7b67: 00 -> 88   by sub_C03821_M1X0
  f58   $7b67: 88 -> 63   by sub_C2FF6D_M1X0
  f787  $7b67: 63 -> 00   by sub_C36A9B_M1X0
  f966  $7b67: 00 -> 66   by sub_EEA478_M1X0
  f1107 $7b67: 66 -> 00   by sub_C2D3F6_M1X0
  f1642 $7b67: 00 -> F7   by bank_C1_4E57_M1X0   <-- 1 frame before the BRK
interpret arm (SNESRECOMP_LLE_BOUNCE=0, passes clean):  out/r6d-dom, logs/r6d-blockwatch.log
  f736  $7b67: 88 -> 63 ; f800: 63 -> 00 ; f1034: 00 -> 66 ; f1212: 66 -> 00 ; then
  unchanged for the remaining 1788 frames.  $F7 never appears.
```

The sampler attributes to the function whose block ran when the change was first seen,
so `bank_C1_4E57_M1X0` is a bracket, not an author. Two further facts narrow the writer:

* **the store does not go through the CPU bus.** The exact per-store watchpoints in
  `cpu_state.c` (`SNESRECOMP_WRITE_WATCH`, now compiled in port builds by this change)
  see the other five writes and are **silent for f1642**; the interpreter-side
  watchpoint (`snes/interp_watch.c`, `SNESRECOMP_WATCH`) also sees nothing in the AOT
  arm at all. `IndirWriteByte/IndirWriteWord` (the only other direct-pointer store
  helpers) are used **zero** times in the generated program
  (`grep -c 'IndirWrite(Byte|Word)' port-fix/src/gen/*.c` = 0).
* the remaining WRAM writer in the runtime is the **DMA/beam path**, which writes
  through the legacy bus (`snes/dma.c:337` `snes_write(...)`, `snes.c`'s WRAM branch at
  the address `snes_read` mirrors for `$x:0000-1FFF`) - structurally invisible to both
  CPU watchpoints.

And the neighbourhood says what the value is: at the dump, `$7E:7B40-$7B9F` is a
**65816 code page**:

```
  $7E:07B40 [bytes removed]
  $7E:07B50 [bytes removed]
  $7E:07B60 [bytes removed]
```

(`... A9 FF / 99 F7 00 / C8 / CA / D0 F0 / 60 RTS` - and `$7B67` is the low operand
byte of that `STA $00F7,y`.) So the diverging byte is part of a code page that exists
in WRAM in the compiled arm at f1642 and never arrives there in the interpret arm; the
game's dispatcher then reads it as data through `LDA $7B67`.

### 5.3 What this is, in the taxonomy <doc> built

* **Not** the width class (<doc> §5.2). The width is the guest's own, `P` agrees with
  it, and `$00` is BRK at either width.
* **Not** the frame half (`stranded=0 stale=0 nested=0` on this save in every arm -
  <doc> already measured that).
* **It is** <doc> §5.3's class - a corrupted guest-side transfer landing the PC on a
  data byte - with the corruption now traced one step further than SouthFigaro's: to a
  named WRAM byte, a named frame, a named value, a tier pair that differs, and the
  observation that the write bypasses every CPU-bus watchpoint in the tree.

---

## 6. Regression bar

Produced by `run-r6-proof.sh` on **one binary**, `exe-w6` (sha256 `79f34aa72032dd98…`,
recorded per leg in `out/<leg>/build-identity.txt`), with **every <doc> environment
lever unset** - i.e. the diagnostics inert. The lever control is the same binary run with
`SNESRECOMP_FRAME_UNWIND=0`, as in <doc>; <doc> ships no new behaviour lever because
§4 shows there is no width repair to lever on this save.

### 6.1 The story gate

`evidence/<doc>-gate-table.txt` (15 saves, 3 workers) and
`evidence/<doc>-gate-table-h.txt` (the three heavy saves, which lose slots in the
oversubscribed race - a harness artefact, <doc> §7 - run 3-up exactly as <doc>'s `p7` did).
Arms in the table files: `corpus15-base` (unpatched), `d3-corpus15` (<doc> carry3),
`G-on` (<doc> frame ON), **`R-on`** (this binary, ON), **`R-off`** (this binary,
`FRAME_UNWIND=0`); heavy: `c-heavy`, `H-on`, **`K-on`**, **`K-off`**.

**The 11 saves that pass today, in `R-on` / `K-on`:**

| save | rc | brk | cap | interpreted | total | same numbers as <doc>? |
|---|---|---|---|---|---|---|
| ff3_save01-s1 | 0 | 0 | 0 | 5609982 | 143671934 | yes (`G-on`) |
| ff3_save02-s1 | 0 | 0 | 0 | 20760951 | 148603780 | yes |
| ff3_save03-s1 | 0 | 0 | 0 | 20923042 | 149375727 | yes |
| ff3_save04-s1 | 0 | 0 | 0 | 22941243 | 148309741 | yes |
| ff3_save05-s1 | 0 | 0 | 0 | 7884568 | 146557980 | yes |
| ff6save01Perfect_NarsheMines-GodMode-s1 | 0 | 0 | 0 | 5255487 | 140179140 | yes |
| ff6save14Perfect_Blackjack-s1 | 0 | 0 | 0 | 7113792 | 145488907 | yes |
| ff6save17Perfect_DarillsTomb-s1 | 0 | 0 | 0 | 10804350 | 333172342 | race-leg variance: see 6.4 |
| ff6save28Perfect_KefkasTower-s1 | 0 | 0 | 0 | 9036785 | 149492286 | yes |
| ff6save09Perfect_Zozo-s1 (`K-on`) | 0 | 0 | 0 | 24045380 | 148535259 | yes (`H-on`) |
| ff6save29Perfect_FinalBattle-s1 (`K-on`) | 0 | 0 | 0 | 5064075 | 142762043 | yes (`H-on`) |

**11 of 11 pass. No save regressed.** The four that still fail are unchanged in kind
and count: Vector `rc=4 b0 c3` (10638813 / 178326748, `stranded=1 recovered=1 stale=1`
- identical to `G-on`), PheonixCave `rc=4 b0 c3` (6047905 / 162757374 - identical to
`G-on`, the BRK storm <doc> removed stays removed), DomaCastle `rc=4 b8 c3`
(14135976 / 143713342 - identical to `G-on`), SouthFigaro `rc=4 b8 c3`
(18919618 / 159316538 - identical to `H-on`).

With the levers on the same binary: `[width_handoff] total mismatch=0 asserts=0
unwind_gap=0` on every leg, and the frame census reproduces <doc> exactly
(`stranded=1 recovered=1` on DarillsTomb/PheonixCave/Vector ON, `recovered=0` OFF).

### 6.2 Determinism - 3 legs per arm, interleaved, one binary

`evidence/<doc>-determinism.txt`:

| save | arm | interpreted insns, 3 legs | spread | dumps |
|---|---|---|---|---|
| DarillsTomb | `FRAME_UNWIND` default (ON) | 11849610, 11849610, 11849610 | **0.0000 %** | f1500.wram `22ecf21729a1`, f3000.vram `4794d48bf562`, f3000.sram `314121f6d6d7` identical in all three; f3000.wram and f3000.fb vary per leg (<doc> measured the same variation across its own three `k-on-s17-*` legs of `exe-frame`) |
| DarillsTomb | `FRAME_UNWIND=0` (control) | 10996713, 10800621, 10996845 | 1.8168 % | <doc> measured 1.8145 % on this arm - the lever reproduces its effect |
| DomaCastle | ON | 14135976 x3 | **0.0000 %** | all five digests identical across legs |
| DomaCastle | `FRAME_UNWIND=0` | 14135976 x3 | 0.0000 % | identical to the ON arm (`stranded=0`: this save is not on the frame path, as <doc> reported) |

**The 0.0000 % <doc> reached on DarillsTomb is preserved**, measured on solo legs of
this binary (11849610 = <doc>'s number exactly).

### 6.3 Identity sets - byte-for-byte state

`cmp-corpus.sh` compares all 20 dump files per save (wram/vram/sram/oam/cgram +
regs/ppuw/dma/info/fb at f1500 and f3000):

| comparison | IDENTICAL / DIFFERS / MISSING | <doc>'s matching comparison |
|---|---|---|
| `R-on` vs `d3-corpus15` (this binary vs <doc> carry3) | **9 / 3 / 3** | `cmp-G-on-vs-carry3` = **9 / 3 / 3** - the 9-of-12 identity set is preserved, save for save (the same 9 identical, the same 3 differing: Vector `f3000.wram`, DarillsTomb, PheonixCave) |
| `R-on` vs `R-off` (lever arms, one binary) | 9 / 3 / 3 | `cmp-G-on-vs-G-off` = 9 / 3 / 3 |
| `R-on` vs `corpus15-base` (vs unpatched) | 7 / 4 / 4 | `cmp-G-on-vs-base` = 7 / 4 / 4 |
| `K-on` vs `H-on` (heavy three, this binary vs <doc>'s) | **3 / 0 / 0** | - |
| `R-on` vs `G-on` (this binary vs <doc>'s binary) | **11 / 1 / 3** | the single `DIFFERS` is `ff6save17Perfect_DarillsTomb-s1` (`f3000.sram/wram/info/regs/ppuw`) - see 6.4 |

`evidence/<doc>-cmp-vs-frame.txt`, `<doc>-cmp-vs-carry3.txt`,
`<doc>-cmp-vs-base.txt`, `<doc>-cmp-on-vs-off.txt`, `<doc>-cmp-heavy-vs-frame.txt`.


### 6.4 The one identity difference, measured rather than explained away

In the 15-save N-worker race, `R-on`'s DarillsTomb recorded `10804350` interpreted
instructions where `G-on` recorded `11849610` (both pass, 0 BRK / 0 caps, identical frame
census `stranded=1 recovered=1 stale=0 nested=1`). That save's late-frame dumps are the
only ones in the set that are not reproducible run to run, so two controls were run in
the identical configuration (`out/R2-on/`, `out/R2-frame/`):

| race leg | binary | interpreted | total |
|---|---|---|---|
| `G-on` (<doc>) | exe-frame | 11849610 | 340465379 |
| `R-on` | exe-w6 | 10804350 | 333172342 |
| `R2-on` (repeat) | exe-w6 | **11849610** | 332664961 |
| `R2-frame` (repeat) | exe-frame | **11849610** | 332822735 |

A second leg of *this* binary reproduces <doc>'s number exactly, and a second leg of
<doc>'s own binary lands on the same number - so the `R-on` value is leg variance, not
a behaviour change. `evidence/<doc>-cmp-r2-vs-frame.txt` (repeat leg vs <doc>): 11
IDENTICAL / 1 DIFFERS / 3 MISSING, the one `DIFFERS` again DarillsTomb;
`evidence/<doc>-cmp-r2-frame-vs-w6.txt` puts the two binaries side by side at equal
counts (`insns=11849610`, `cycles=41469571` on both, differing only in the pacing-driven
`of`) and they differ in `f3000.wram`, `f3000.info.json`, `f3000.regs.json` the same way
<doc>'s three same-binary legs differ among themselves (`f3000.wram` =
`d4bd66a33b57` / `943b77c10603` / `a51ad4254bd4` across `k-on-s17-1/2/3`). This run's
first leg reproduces <doc>'s `k-on-s17-1` digest byte for byte (`d4bd66a33b57`).

**Read: the cross-binary difference on that save is inside its own same-binary spread.**
Every other save in the set is byte-identical across binaries, and the identity set
against <doc>'s carry3 binary is preserved exactly (9 of 12, the same nine).

---

## 7. What was fixed, and what was deliberately NOT fixed

**Fixed (shipped):**
1. `tests/interp816/bridge_test.c` - five host fakes, so `test_interrupt_tail.py`'s two
   fixtures link and run (7.1).
2. Two watchpoints that existed only under `SNES_COSIM` are now available to port builds
   (`SNESRECOMP_WRITE_WATCH` for CPU stores, `SNESRECOMP_WRAM_WATCH` for the
   whole-bus sampler), env-gated and inert when unset.
3. The <doc> entry-width / DB census in `interp_bridge.c` (`SNESRECOMP_WTRACE`), whose
   step record carries `pc, a, x, y, sp, op, m, x, e, P, len, operand bytes, DB, run,
   frame`, plus `[wtrace_hit]` for one-line-at-a-PC capture. This is the instrument that
   answers "what did the CPU see at fetch time", which <doc> needed and did not have.

**Deliberately not fixed:** no width repair for `$C1:A26B`. §2/§3 show the width there is
the guest's own, correctly tracked, and that adopting the page's M=0 would re-decode a
stream that had already been executed at M=1 - the failure mode <doc> §4.5-4.6 measured
and forbade. <doc>'s paired-case assertion is left untouched.

**Not in scope here (the real defect on this save, for the guest-data line):** who puts
`$F7` into `$7E:7B67` at frame 1642 in the compiled arm (7.2).

### 7.1 `tests/test_interrupt_tail.py`

<doc> reported those fixtures as broken by <doc>. Corrected: **four of the five
missing symbols predate <doc>** (a pristine vendored `interp_bridge.c` built with the
same recipe fails on `g_cpu_dispatch_miss_seq` x2, `g_refresh_charged_upto`,
`g_cpu_dispatch_miss_pc24`, `cpu_add_aot_master_cycles`); <doc> added the fifth,
`cpu_aot_resume_row_widths`. The fix the brief allowed ("add the compile unit if it is
genuinely cheap"): adding `runner/src/cpu_state.c` is **not** cheap - it turns 5 undefined
symbols into about 60 (`cart_read/cart_write`, `RomPtr`, `g_ram`, `g_aot_resume_table`,
`g_dispatch_table`, the debug hooks), i.e. a host harness for `cpu_state.c`. The cheap
route is the one the file already uses for its other 30 host symbols: five fakes in
`bridge_test.c` (which `interrupt_tail_test.c` `#include`s, so one block fixes both):

```c
uint64_t cpu_aot_resume_row_widths(uint32_t entry_pc24, uint8_t* out_widths,
                                   int max_rows) { (void)entry_pc24; (void)out_widths;
    return (uint64_t)max_rows; }
void cpu_add_aot_master_cycles(uint64_t cycles) { g_tier2_test_aot_cycles += cycles; }
uint32_t g_cpu_dispatch_miss_pc24 = 0xFFFFFFFFu;
uint64_t g_cpu_dispatch_miss_seq = 0;
uint64_t g_refresh_charged_upto = 0;
```

Proved with the exact gcc line the recipe runs (the box has no pytest module, so the
recipe plus the binary is the proof):

```
interrupt_tail_test.c -> CHECKs run: 27, failures: 0     exit=0
bridge_test.c         -> 538/538 checks passed            RESULT: PASS
```

### 7.2 The writer of `$7E:7B67` - what is known and where the hunt resumes

Measured this session: the `$00 -> $F7` store at frame 1642 is **not** a CPU-bus store
(the exact per-store watchpoint `SNESRECOMP_WRITE_WATCH=0x7b67`, now live in port builds,
logs the other five writes and is silent for that one; `IndirWriteByte`/`IndirWriteWord`
appear zero times in the 114 generated bodies) and it is **not** the `bank_C1_4E57_M1X0`
body itself (the sampler brackets the change to the block *before* that body, and the
body's own writes are `$7E21B6`, `$7E21CA`, `$7E0042`, `$7E0014`, `$7E1FFE`, `$7E2042` at
the dump). The remaining path into WRAM is the device side: `runner/src/snes/dma.c:337`
writes through `snes_write(...)`, which bypasses `cpu_write8` entirely - and the
neighbourhood at the dump is a 65816 code page, consistent with a transfer rather than a
scalar store:

```
$7E:07B60  [bytes removed]
$7E:07B70  C8 CA D0 F0 60 00 ...     ; = DEY / DEC $00C8,x / LDY #$FF / LDA #$FF
                                     ;   STA $00F7,y / INY / DEX / BNE -3 / RTS
```

Resume point: arm the same-style watch inside the WRAM write branch reached from
`snes_write` (the `dma.c:337` caller in particular) and print the channel, the DMA
transfer address and the byte count when `$07B67` is touched. The interpret arm never
shows the byte, so whatever uploads that page is skipped when the dispatcher tier is
interpreted - which also means the AOT tier's *timing* of the guest's DMA setup is the
suspect, not the byte's value.

---

## 8. Verdict

| claim | result |
|---|---|
| <doc>'s "the wrong width is live in the interpreter / an unpaired hand-off caused DomaCastle" | **not supported**; <doc>'s own census numbers (mismatch=0, stranded=0, unwind_gap=0) implied that, and §2/§3 give the mechanism that makes those numbers the whole truth. The width is correct; the fault is a bad table index. |
| Root cause of `$C1:A26B` | `X=$00EE` against a **2-entry** jump table at `$C1:$27B5`, from `LDA $7B67 / ASL / TAX` with `DB=$7E` (measured) and `$7E:7B67 = $F7`, a byte the compiled arm writes and the floor arm does not. Two more bad hops (`PLX` eating the `JSR` return at `$C1:7A1F`, then `PLA` reading `$7E:0001` instead of `$C1:0001`) turn index `126` into a **14-entry** table and land on ROM `$C1:A26B`, which holds `$00` = architectural BRK at either width. |
| Width fix shipped | **No**, by design (§7). |
| Instruments shipped | entry-width + DB census (`SNESRECOMP_WTRACE`), and two watchpoints that were invisible in every port build. |
| Story gate | **11 of 11 previously-passing saves pass**; the four failures are unchanged in kind and count (§6.1). |
| Determinism | DarillsTomb **0.0000 %** on three legs of the new binary (= <doc>'s number); `FRAME_UNWIND=0` control 1.8168 % (§6.2). |
| State identity | 9-of-12 byte-identical against <doc>'s carry3 preserved exactly (same nine); heavy three byte-identical against <doc>'s binary; the one cross-binary difference is DarillsTomb and lies inside that save's own same-binary spread (§6.3/6.4). |
| `tests/test_interrupt_tail.py` | fixtures link and pass, 27/27 and 538/538; attribution corrected (§7.1). |

## 9. Next, for whoever takes this save

1. Name the writer of `$7E:7B67` at frame 1642 in the compiled arm (7.2). Until that is
   known, "DomaCastle fails" is a **WRAM-content divergence**, not an instruction-width
   or frame-recovery problem, and no change under `handoff_width_*` or the frame census
   can fix it.
2. Keep <doc>'s rule: never adopt an unpaired width. §3 shows what it bought here - the
   alternative repair (force M=0 at the entry) would have "run" the ADC chain and
   re-decoded 36 instructions that the guest had already executed at M=1.
3. The same 2-entry / `$00EE`-style check exists at the `$C1:0008` stub: the game's
   dispatcher assumes its index is a table slot, and the runner has no cheap place to
   notice. A `[interp_edges]`-style rule "target outside the compiled set *and* outside
   the routine's page" is now detectable with `SNESRECOMP_WTRACE_HIT`; consider
   promoting it to a gate signal so the next save of this class is bucketed in one run
   instead of five.

---

## Appendix A - artefacts

```
exe-w7    = 5032f90be9ca0ccb (5.1 DB measurement; tree + the step-record `db` field)
pre-change sources                        evidence/r6-before/
census, width, all zero                   out/w7-dom/*/stderr.log ([width_handoff] total)
census, entries/steps/desync=0            out/w0-dom/*/stderr.log ([wtrace] total)
the 48 dispatch edges                     out/w2-dom/*/stderr.log ([interp_edges])
arrival rings, operand bytes              out/w2-dom/, out/w8-dom/ ([wtrace dump])
the $7E:7B67 history, both arms           logs/r6c-blockwatch.log, logs/r6d-blockwatch.log
floor legs (bounce interpreted)           out/w1-dom/, out/w5-dom/, out/r6d-dom/
LLE-at-0xC12769 leg (still faults)        out/w6-dom/
DB measurement                            out/r6f-dom/*/stderr.log ([wtrace_hit])
scripts                                   run-w6-build.sh, run-w7-build.sh, run-r6-proof.sh,
                                          mkdiff6.py, bisect6.py
```
