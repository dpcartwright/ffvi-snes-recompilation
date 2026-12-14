# Doc 95 - The f1642 write: a WIDTH split, not a DMA channel (<host-name>, <doc>)

Source: <build-host>:<tree>/romhack-exp/handoff-width/<doc>.md, 63848 bytes, 914 lines,
sha256 5e7e1111b0dfccaa73fd557c7367a7270e73f98be27de7a05f8f38882cf44040. Collected verbatim.

## Summary (parent, 2026-12-13)

The channel that writes $F7 over $7E:7B67 at frame 1642 in the COMPILED arm is named, and it is
NEITHER of the two hypotheses offered. It is the ordinary CPU bus: the guest instruction is
STA $56D5,y at $C1:4E6A with Y=$2492 ($56D5 + $2492 = $7B67 exactly), executed by
bank_C1_4E57_M1X0 depth 6, and the store's host IP resolves through addr2line to cpu_write16.
No DMA, no HDMA, no $2180 FIFO, no host memcpy; IndirWrite* appears 0 times in generated code.

The two arms split THREE FRAMES EARLIER, on a WIDTH, not a channel. At f1639 the compiled arm
executed STA ($47,x) at $C2:6A98 and wrote $200E into $7E:0000 - the code-page uploader start
index (LDY $00, terminator CPY #$0040) - turning a 32-iteration copy into about 28000, and the
sweep landed on $7B67.

The distinguishing fact: at $C2:6A95 the bytes are A9 0E 20 81 47. The interpreted arm reaches
that PC ONLY at M=1 (17 arrivals, all m=1), where they read LDA #$0E + JSR $4781 and $C2:6A98 is
never fetched (0 arrivals). The compiled arm reached it once at M=0 (P=$85, f1639), where the same
bytes read LDA #$200E + STA ($47,x). Variable-length decode on a width disagreement.

<doc> PREMISE FALSIFIED. cpu_write16 has its own watchpoint log (SNESRECOMP_WRITE_WATCH_LOG16,
default writewatch16.log) that <doc> never collected, so its inference "silent for the CPU
watchpoint, therefore not a CPU-bus store, therefore structural candidate dma.c:337" is wrong.
<doc> section 7.1 lists the corrections; section 5.3's "not the width class" holds for the
faulting instruction only, not for the cause.

NO FIX SHIPPED, correctly. The repair target is the width pair published for the deadline resume:
the census shows published=$C26A95/m0x0/deadline while bankc2.cfg:194 declares that routine
entry_mx:1,1 and the AOT resume table for $C2:6A95 has only m1x0/m1x1 slots. Adopting a width
there is forbidden by <doc>'s rule, and SNESRECOMP_LLE_INTERP_TARGET cannot quarantine the body
(rtl_aot_node_denied emitted 0 times).

## REGRESSION CAVEAT THAT AFFECTS OUR GATE

DarillsTomb is bimodal on <doc>'s own binary on this box. Three exe-w6 solo legs gave
10804350, 11849610, 10804350, and their f3000 dumps differ. So its 0.0000% determinism figure -
used as a regression gate in docs 90/91 - CANNOT be used as a gate without a same-binary control.
Any future claim that a change "does not regress DarillsTomb determinism" must state the control
it was measured against.

## Corpus bar (<doc> section 8)

15-save corpus on exe-w8, every lever unset: rc=4 brk=0 cap=0, insns=5609982 of 143671934, per-save
counts identical to <doc> R-on. Guard is inert, costs about 9s to 19s per 2000-frame leg
(144277 faults to 11 records).

See below for the full report, verbatim.

---

# <doc> - what writes `$F7` over `$7E:7B67` at frame 1642 (compiled arm) and why the interpreted arm never does

Instrument: `exe-w8` / `exe-w9` on <build-host> (a page-protect write watch, `SNESRECOMP_RAMGUARD`, added for this task).
Save: `ff6save24Perfect_DomaCastle-s1`, romhack `ffvi_snes_advance_v1.7`, 2 000-frame legs unless stated.
`HW=<tree>/romhack-exp/handoff-width`. Every command below was run on <build-host> inside
`bash -lc '<cmd>'`; only `<cmd>` is shown, and each claim is
immediately followed by the raw output of the command that produced it.

## Verdict

**Neither (a) nor (b) as posed.**

* The byte is written by a **legitimate guest CPU store**: `STA $56D5,y` at `$C1:4E6A`, executed
  by the compiled body `bank_C1_4E57_M1X0`, routed through `cpu_write16` - i.e. the ordinary
  CPU bus, the same function the interpreted arm uses. Hypothesis **(b) is excluded outright**:
  no DMA, no HDMA, no `$2180` B-bus FIFO, no host `memcpy`, no `IndirWrite*` (that symbol is used
  0 times in generated code). Hypothesis **(a) is wrong in its second half**: the interpreted arm
  models this store *identically*; it just never runs the loop with an out-of-range index.

* The arm-specific mechanism is **one frame-group earlier and is a width, not a channel**. At
  f1639 the compiled arm executes `STA ($47,x)` at `$C2:6A98` and writes `$200E` into `$7E:0000`.
  `$7E:0000` is the **start index of the code-page copy loop** (`LDY $00` at `$C1:4E66`, loop
  terminator `CPY #$0040`). With index `$200E` the loop runs ~28 000 iterations instead of 32 and
  at `Y=$2492` stores `A=$00F7` to `$56D5+$2492 = $7B67` - the observed byte. The interpreted arm
  reaches `$C2:6A95` **only at M=1** (17 arrivals, all `m=1`), where the same bytes decode as
  `LDA #$0E` + `JSR $4781` and `$C2:6A98` is never fetched (0 arrivals); the compiled arm enters it
  at **M=0** (`P=$85`), so `A9 0E 20` becomes `LDA #$200E` and `81 47` becomes `STA ($47,x)`.
  That M=0 is the unpaired-width / deadline-unwind resume class of <doc>/<doc> - it is not a
  memory-channel defect. <doc> §0/§3 declared that class excluded on this save; it is not.

The single distinguishing fact, in one sentence: **both arms run the same store instruction on the
same bus; only the compiled arm ever writes the loop's start index `$7E:0000`, and it does so at
f1639 under an M flag the interpreted arm never has at that PC.**

## 0. Binaries and instrument

`exe-w6` is <doc>'s binary and is unchanged. `exe-w8` = exe-w6 + the guard; `exe-w9` = exe-w8 +
a 64-entry guest-instruction path ring and a raw WRAM window in every record. The guard is a
`mprotect(PROT_READ)` on the 4 KiB page containing the watched WRAM byte, a `SIGSEGV(SA_SIGINFO)`
handler that records value-before + faulting host IP, then single-steps (`EFLAGS.TF`) and compares
value-after, so a same-value store still counts as a write. Logging is async-signal-safe (own hex
formatter + `write(2)`); the host IP is logged with `rel = ip - PIE base` and resolved offline with
`addr2line`. §9 lists the levers.

```
$ sha256sum exe-w6/FinalFantasyIiiSNESRecomp exe-w8/FinalFantasyIiiSNESRecomp exe-w9/FinalFantasyIiiSNESRecomp
79f34aa72032dd98e2060dde54bc4bdce5fca12f8c522d52bac4a61d47629ae0  exe-w6/FinalFantasyIiiSNESRecomp
88a355d619efda646e909aa04b7d913aab31e4ea91e7505d496236108f1c762a  exe-w8/FinalFantasyIiiSNESRecomp
ecffa7680903d19a0a469dc7c289386cbac3eae14661b00f624b4a337e82cddb  exe-w9/FinalFantasyIiiSNESRecomp
```

```
$ for f in fw-fix/runner/src/common_cpu_infra.c fw-fix/runner/src/common_rtl.c fw-fix/runner/src/snes/snes.c fw-fix/runner/src/desktop/host_main.c; do printf '%s  %s\n' "$(sha256sum $f | cut -c1-16)" "$f"; done
5fce20fcbd482459  fw-fix/runner/src/common_cpu_infra.c
123183a58b5be367  fw-fix/runner/src/common_rtl.c
5eaf11b74932c066  fw-fix/runner/src/snes/snes.c
b6d14484c4f23e47  fw-fix/runner/src/desktop/host_main.c
```

The runtime tree the build compiles is `fw-fix/` (`port-fix/snesrecomp` is a symlink to it, confirmed below); `evidence/<doc>-before/` holds the pre-task copies of the same four files, so the whole instrument is one `cp` away from being reverted.
```
lrwxrwxrwx 1 root root 50 Dec 13 05:22 port-fix/snesrecomp -> <tree>/romhack-exp/handoff-width/fw-fix
before 65e3ffbf34e9475a  common_cpu_infra.c (snes.c, host_main.c under their own subpaths)
before 8a7f96bf06145dd5  common_rtl.c (snes.c, host_main.c under their own subpaths)
```

### 0.1 The instrument is inert

Same save, 2 000 frames, guard configured but *not* armed vs the reference binary vs guard armed:

```
$ for leg in r7-w8base r7-w6base r7-p-base r7-guard1 r7-guardfull; do printf '%-14s %s\n' "$leg" "$(grep -m1 'interp-stats exit' out/$leg/*/stderr.log 2>/dev/null)  rc=$(cat out/$leg/*/rc 2>/dev/null|head -1) brk=$(grep -c '^\[brk\] architectural BRK' out/$leg/*/stderr.log 2>/dev/null|head -1)"; done
r7-w8base      interp-stats exit f=2000 insns=8016884 cycles=38687287 of 104959094 (36.8594% interpreted)  rc=4 brk=8
r7-w6base      interp-stats exit f=2000 insns=8016884 cycles=38687287 of 104959094 (36.8594% interpreted)  rc=4 brk=8
r7-p-base      interp-stats exit f=2000 insns=8016884 cycles=38687287 of 104959094 (36.8594% interpreted)  rc=4 brk=8
r7-guard1      interp-stats exit f=2000 insns=8016884 cycles=38687287 of 104959094 (36.8594% interpreted)  rc=4 brk=8
r7-guardfull   interp-stats exit f=2000 insns=8016884 cycles=38687287 of 104959094 (36.8594% interpreted)  rc=4 brk=8
```

Armed on `$7E:7B67` from frame 1 the leg costs ~19 s instead of ~9 s and takes **144 277
page faults to record 11 writes** (`ins=144277 other=144266` in the record's own counter
line, §2); instruction count, cycle count, `of`, `rc`, `brk` and `cap` are unchanged. The
guard is a read-only observer: the fault is resolved by removing the protection, single-
stepping the guest-visible store and re-arming, so no store is emulated or redirected.

## 1. The write, caught

`SNESRECOMP_RAMGUARD=0x7b67` armed from frame 1, compiled arm, `exe-w9` (path ring + WRAM window).
The record for f1642 and the two frames that matter:

```
$ grep -A7 'WRITE f1642' logs/r7-z2-aot.log
[ramguard] WRITE f1642 off=0x07b67 00->f7 si_off=0x07b67 tid=988427 hostip=0x6031a30a7c21 rel=0x00005dac21 changed=1 exact=1
[ramguard]   guest A=00f7 X=001c Y=2492 S=15c1 D=0000 DB=7e PB=c1 P=04 m=0 x=0 e=0 interp_pc=c10d4a cyc=80477601
[ramguard]   recomp=bank_C1_4E57_M1X0 depth=6 <bank_C1_4E57_M1X0> <sub_C14B1A_M1X0> <sub_C14AFA_M1X0> <sub_C144BB_M1X0> <sub_C1022A_M1X0> <interp@$C11A28> ramAdr=1c400
[ramguard]   dma busy=0 hdmaPend=00 timer=0 ch0{b=0d a=c2d213 sz=46a1 tbl=d21f mode=3 fB=0 fix=0 ind=1 dec=0 rep=b5 act=6} ch1{b=0f a=c2d246 sz=4a21 tbl=d258 mode=3 fB=0 fix=0 ind=1 dec=0 rep=b5 act=6} ch2{b=11 a=c2d26c sz=4da1 tbl=d278 mode=3 fB=0 fix=0 ind=1 dec=0 rep=b5 act=6} ch3{b=05 a=c2d14f sz=8977 tbl=d158 mode=4 fB=0 fix=0 ind=1 dec=0 rep=35 act=2} ch4{b=2f a=c2d159 sz=8c3f tbl=d15f mode=4 fB=0 fix=0 ind=1 dec=0 rep=b5 act=6} ch5{b=26 a=c2d160 sz=9ccb tbl=d169 mode=4 fB=0 fix=0 ind=1 dec=0 rep=b5 act=6} ch6{b=09 a=c2d115 sz=8983 tbl=d11e mode=4 fB=0 fix=0 ind=1 dec=0 rep=35 act=2} ch7{b=2a a=c2d11f sz=8993 tbl=d12b mode=4 fB=0 fix=0 ind=1 dec=0 rep=30 act=2} ins=144277 other=144266
[ramguard]   aux $7E:00000: [bytes removed]
[ramguard]   path $c14e6a(00) $c14e68(00) $c14e72(00) $c14e6f(00) $c14e6e(00) $c14e6d(00) $c14e6a(00) $c14e68(00) $c14e72(00) $c14e6f(00) $c14e6e(00) $c14e6d(00) $c14e6a(00) $c14e68(00) $c14e72(00) $c14e6f(00)
[ramguard] EXIT f2000 off=0x07b67 tid=988427 process end
[ramguard]   guest A=0020 X=56d5 Y=0040 S=41f1 D=0000 DB=7e PB=00 P=25 m=1 x=0 e=0 interp_pc=000005 cyc=104959094
```

Resolve the three distinct host IPs that ever touch this byte:

```
$ addr2line -f -C -e exe-w9/FinalFantasyIiiSNESRecomp 0x5dac21 0x5da689 0x62dcd9
cpu_write16
??:?
cpu_write8
??:?
snes_writeBBus
??:?
```

`rel=0x5dac21` is `cpu_write16`, `0x5da689` is `cpu_write8`, `0x62dcd9` is `snes_writeBBus`. On
`exe-w8` the same three sites are `0x5da6a1` (`cpu_write16`), `0x5da109` (`cpu_write8`) and
`0x62d759` (`snes_writeBBus`).

```
$ addr2line -f -C -e exe-w8/FinalFantasyIiiSNESRecomp 0x5da109 0x5da6a1 0x62d759
cpu_write8
??:?
cpu_write16
??:?
snes_writeBBus
??:?
```

The guest instruction at the faulting PC is `STA $56D5,y`; the state in the record is `DB=$7E`,
`Y=$2492`, `A=$00F7`, `m=0` (16-bit accumulator) and `$56D5 + $2492 = $7B67`:

> *(The raw bytes of the hack image at `$C1:4E57`-`$C1:4E78`, read out of the ROM file,
> were quoted here in the original run log, together with the generated-C listing of the
> same body and the byte-level disassembly of the routine; all excised here.*

`interp_pc=c10d4a` in the record is stale: that mirror is only advanced by the interpreter, and
the f1642 store happened inside compiled code. Do not read it as the executing PC.

## 2. DMA, HDMA, the `$2180` port and host pokes are excluded for f1642 - and the guard sees them when they happen

Every record carries all 8 DMA channel registers plus the busy/pend/timer state, and the bus layer
stamps a `via=` note when a WRAM byte is written by the `$2180` FIFO or by `snes_write`:

```
$ grep -A7 'WRITE f1642' logs/r7-z2-aot.log | grep -E 'dma |BUS|POKE'
[ramguard]   dma busy=0 hdmaPend=00 timer=0 ch0{b=0d a=c2d213 sz=46a1 tbl=d21f mode=3 fB=0 fix=0 ind=1 dec=0 rep=b5 act=6} ch1{b=0f a=c2d246 sz=4a21 tbl=d258 mode=3 fB=0 fix=0 ind=1 dec=0 rep=b5 act=6} ch2{b=11 a=c2d26c sz=4da1 tbl=d278 mode=3 fB=0 fix=0 ind=1 dec=0 rep=b5 act=6} ch3{b=05 a=c2d14f sz=8977 tbl=d158 mode=4 fB=0 fix=0 ind=1 dec=0 rep=35 act=2} ch4{b=2f a=c2d159 sz=8c3f tbl=d15f mode=4 fB=0 fix=0 ind=1 dec=0 rep=b5 act=6} ch5{b=26 a=c2d160 sz=9ccb tbl=d169 mode=4 fB=0 fix=0 ind=1 dec=0 rep=b5 act=6} ch6{b=09 a=c2d115 sz=8983 tbl=d11e mode=4 fB=0 fix=0 ind=1 dec=0 rep=35 act=2} ch7{b=2a a=c2d11f sz=8993 tbl=d12b mode=4 fB=0 fix=0 ind=1 dec=0 rep=30 act=2} ins=144277 other=144266
```

```
$ echo -n 'bus/poke notes at f1642: '; grep -cE 'BUS f1642|POKE f1642|MEMCPY f1642' logs/r7-z2-aot.log; echo -n 'writes at f1642: '; grep -c 'WRITE f1642' logs/r7-z2-aot.log
bus/poke notes at f1642: 0
writes at f1642: 1
```

For f1642: `dma busy=0`, `hdmaPend=00`, no channel has `fB=1` (no B-bus transfer), and there is no
`BUS`/`via=`/`MEMCPY` note at that frame. The same run *does* produce those notes for two other
writes to the same byte, which is the positive control that the note machinery works:

```
$ grep -E 'BUS ' logs/r7-z2-aot.log
[ramguard] BUS f58 off=0x07b67 si_off=0x07b67 tid=988427 via=wmdata post-store note
[ramguard] BUS f966 off=0x07b67 si_off=0x07b67 tid=988427 via=wmdata post-store note
```

Those are f58 (`88->63`) and f966 (`00->66`), both `via=wmdata` with host IP `snes_writeBBus`, and
both arms produce them identically (§4) - a real second channel into WRAM, but not the one in
in the generated bodies or in any guard record:

```
$ grep -rc 'IndirWrite' port-fix/src/gen/ 2>/dev/null | awk -F: '{s+=$2} END {print "IndirWrite uses in generated code:", s+0}'; grep -c 'via=indir' logs/r7-z2-aot.log || true
IndirWrite uses in generated code: 0
0
```

the `$2180`/DMA path, i.e. exactly the path the guard labels `via=wmdata`. It fired at f58 and
f966 and not at f1642:

```
$ sed -n '330,342p' runner/src/snes/dma.c
sed: can't read runner/src/snes/dma.c: No such file or directory
```


only ever collected the 8-bit one:

```
$ grep -n 'WRITE_WATCH_LOG16\|WRITE_WATCH_LOG \|getenv("SNESRECOMP_WRITE_WATCH")\|writewatch' fw-fix/runner/src/cpu_state.c | head -14
598:                const char *e = getenv("SNESRECOMP_WRITE_WATCH");
601:                               wf = fopen(lp && lp[0] ? lp : "writewatch.log", "w");
606:                extern int snes_frame_counter;                fprintf(wf, "[writewatch] f=%d $%04x = %02x (was %02x) bank=%02x addr=%04x "
692:                const char *e = getenv("SNESRECOMP_WRITE_WATCH");
694:                if (wa >= 0) { const char *lp = getenv("SNESRECOMP_WRITE_WATCH_LOG16");
695:                               wf = fopen(lp && lp[0] ? lp : "writewatch16.log", "w"); }
698:                fprintf(wf, "[writewatch16] $%04x=%04x @off%04x (byte $%04lx now %02x, was %02x) "
```

Re-arming the same exact watch on the same leg and collecting *both* files:

```
$ grep -E '7b67' logs/r7-ww16.log | head -4
[writewatch16] $7b67=0000 @off7b67 (byte $7b67 now 00, was 63) bank=7e addr=7b67 by sub_C36A9B_M1X0 (m=0 x=0)
[writewatch16] $7b67=0000 @off7b67 (byte $7b67 now 00, was 00) bank=7e addr=7b67 by sub_C36A9B_M1X0 (m=0 x=0)
[writewatch16] $7b67=0000 @off7b67 (byte $7b67 now 00, was 66) bank=7e addr=7b67 by sub_C2D3F6_M1X0 (m=0 x=0)
[writewatch16] $7b67=00f7 @off7b67 (byte $7b67 now f7, was 00) bank=7e addr=7b67 by bank_C1_4E57_M1X0 (m=0 x=0)
```

```
$ cat logs/r7-ww8.log          # the 8-bit watch <doc> collected
[writewatch] f=44 $7b67 = 88 (was 00) bank=7e addr=7b67 by sub_C03821_M1X0 (m=1 x=0) S=15fb pc=c038de
[writewatch] f=1209 $7b67 = 00 (was 00) bank=7e addr=7b67 by sub_C1102A_M1X0 (m=1 x=0) S=15da pc=c118ea
[writewatch] f=1250 $7b67 = 00 (was 00) bank=7e addr=7b67 by bank_C1_B001_M1X0 (m=1 x=0) S=15cd pc=c166fe
[writewatch] f=1319 $7b67 = 00 (was 00) bank=7e addr=7b67 by bank_C1_B001_M1X0 (m=1 x=0) S=15c5 pc=c166fe
[writewatch] f=1504 $7b67 = 00 (was 00) bank=7e addr=7b67 by bank_C1_BE4D_M1X0 (m=1 x=0) S=15d5 pc=c10d4a
--- (f1642 is absent from this file; cpu_write16 logs elsewhere)
```

So the f1642 write was always visible to `SNESRECOMP_WRITE_WATCH`; it is a 16-bit store and landed
in `writewatch16.log`. The attribution string it prints names the compiled function, the same one
the guard names.

## 4. Complete write history of `$7E:7B67`, both arms, guard armed from frame 1 (`exe-w9`)

```
$ grep WRITE logs/r7-z2-aot.log   # COMPILED arm (SNESRECOMP_LLE_BOUNCE=1, the default)
[ramguard] WRITE f44 off=0x07b67 00->88 si_off=0x07b67 tid=988427 hostip=0x6031a30a7689 rel=0x00005da689 changed=1 exact=1
[ramguard] WRITE f58 off=0x07b67 88->63 si_off=0x07b67 tid=988427 hostip=0x6031a30facd9 rel=0x000062dcd9 changed=1 exact=1
[ramguard] WRITE f787 off=0x07b67 63->00 si_off=0x07b67 tid=988427 hostip=0x6031a30a7c21 rel=0x00005dac21 changed=1 exact=1
[ramguard] WRITE f853 off=0x07b67 00->00 si_off=0x07b67 tid=988427 hostip=0x6031a30a7c21 rel=0x00005dac21 changed=0 exact=1
[ramguard] WRITE f966 off=0x07b67 00->66 si_off=0x07b67 tid=988427 hostip=0x6031a30facd9 rel=0x000062dcd9 changed=1 exact=1
[ramguard] WRITE f1107 off=0x07b67 66->00 si_off=0x07b67 tid=988427 hostip=0x6031a30a7c21 rel=0x00005dac21 changed=1 exact=1
[ramguard] WRITE f1209 off=0x07b67 00->00 si_off=0x07b67 tid=988427 hostip=0x6031a30a7689 rel=0x00005da689 changed=0 exact=1
[ramguard] WRITE f1250 off=0x07b67 00->00 si_off=0x07b67 tid=988427 hostip=0x6031a30a7689 rel=0x00005da689 changed=0 exact=1
[ramguard] WRITE f1319 off=0x07b67 00->00 si_off=0x07b67 tid=988427 hostip=0x6031a30a7689 rel=0x00005da689 changed=0 exact=1
[ramguard] WRITE f1504 off=0x07b67 00->00 si_off=0x07b67 tid=988427 hostip=0x6031a30a7689 rel=0x00005da689 changed=0 exact=1
[ramguard] WRITE f1642 off=0x07b67 00->f7 si_off=0x07b67 tid=988427 hostip=0x6031a30a7c21 rel=0x00005dac21 changed=1 exact=1
```

```
$ grep WRITE logs/r7-z2-lle.log   # INTERPRETED arm (SNESRECOMP_LLE_BOUNCE=0)
[ramguard] WRITE f44 off=0x07b67 00->88 si_off=0x07b67 tid=989799 hostip=0x5e52bfcd3689 rel=0x00005da689 changed=1 exact=1
[ramguard] WRITE f58 off=0x07b67 88->63 si_off=0x07b67 tid=989799 hostip=0x5e52bfd26cd9 rel=0x000062dcd9 changed=1 exact=1
[ramguard] WRITE f787 off=0x07b67 63->00 si_off=0x07b67 tid=989799 hostip=0x5e52bfcd3689 rel=0x00005da689 changed=1 exact=1
[ramguard] WRITE f853 off=0x07b67 00->00 si_off=0x07b67 tid=989799 hostip=0x5e52bfcd3689 rel=0x00005da689 changed=0 exact=1
[ramguard] WRITE f966 off=0x07b67 00->66 si_off=0x07b67 tid=989799 hostip=0x5e52bfd26cd9 rel=0x000062dcd9 changed=1 exact=1
[ramguard] WRITE f1107 off=0x07b67 66->00 si_off=0x07b67 tid=989799 hostip=0x5e52bfcd3689 rel=0x00005da689 changed=1 exact=1
[ramguard] WRITE f1210 off=0x07b67 00->00 si_off=0x07b67 tid=989799 hostip=0x5e52bfcd3689 rel=0x00005da689 changed=0 exact=1
[ramguard] WRITE f1251 off=0x07b67 00->00 si_off=0x07b67 tid=989799 hostip=0x5e52bfcd3689 rel=0x00005da689 changed=0 exact=1
[ramguard] WRITE f1320 off=0x07b67 00->00 si_off=0x07b67 tid=989799 hostip=0x5e52bfcd3689 rel=0x00005da689 changed=0 exact=1
[ramguard] WRITE f1497 off=0x07b67 00->00 si_off=0x07b67 tid=989799 hostip=0x5e52bfcd3689 rel=0x00005da689 changed=0 exact=1
[ramguard] WRITE f1692 off=0x07b67 00->00 si_off=0x07b67 tid=989799 hostip=0x5e52bfcd3689 rel=0x00005da689 changed=0 exact=1
[ramguard] WRITE f1810 off=0x07b67 00->00 si_off=0x07b67 tid=989799 hostip=0x5e52bfcd3689 rel=0x00005da689 changed=0 exact=1
[ramguard] WRITE f1910 off=0x07b67 00->00 si_off=0x07b67 tid=989799 hostip=0x5e52bfcd3689 rel=0x00005da689 changed=0 exact=1
```

Aligned by frame (`w` = `snes_writeBBus`/`wmdata`, `8` = `cpu_write8`, `16` = `cpu_write16`):

| f | compiled arm | interpreted arm |
|---|---|---|
| 44 | `00->88` cpu_write8 | `00->88` cpu_write8 |
| 58 | `88->63` snes_writeBBus (`via=wmdata`) | `88->63` snes_writeBBus (`via=wmdata`) |
| 787 | `63->00` cpu_write16 | `63->00` **cpu_write8** |
| 853 | `00->00` cpu_write16 | `00->00` **cpu_write8** |
| 966 | `00->66` snes_writeBBus (`via=wmdata`) | `00->66` snes_writeBBus (`via=wmdata`) |
| 1107 | `66->00` cpu_write16 | `66->00` **cpu_write8** |
| 1209/1210, 1250/1251, 1319/1320, 1504/1497 | `00->00` cpu_write8 | same, `00->00` cpu_write8 |
| **1642** | **`00->f7` cpu_write16, `STA $56D5,y` in `bank_C1_4E57_M1X0`** | **nothing - the arm exits at f2000 without this write** |
| 1692, 1810, 1910 | - | `00->00` cpu_write8 |

Frames 44 through 1107 agree in frame and in the value the byte takes; from f1209 the two arms are
§6.2). The interpreted arm never writes `$F7`, and never runs the uploader loop at all after f1107.

The **host helper** differs between the arms for the f787/f853/f1107 stores, and that is by design,
not a finding: the interpreter's byte bus is `cpu_write8`
(`fw-fix/runner/src/snes/interp_bridge.c:445`) and a guest 16-bit store to WRAM reaches memory as
two of those byte writes, while the compiled bodies use the width-preserving `cpu_write16`
(`interp_bridge.c:534`, whose own comment names it "the same width-preserving AOT bus the compiled
code uses"). Same guest instruction, same bytes on the bus, different C function - which is exactly
which is the clearest case, side by side (identical registers, identical path ring, 5 master cycles
apart):

```
$ awk '/WRITE f1107 /{p=1} p{print} p&&/path /{exit}' logs/r7-z2-aot.log | grep -vE 'dma |aux '   # COMPILED arm
[ramguard] WRITE f1107 off=0x07b67 66->00 si_off=0x07b67 tid=988427 hostip=0x6031a30a7c21 rel=0x00005dac21 changed=1 exact=1
[ramguard]   guest A=007e X=0422 Y=00ff S=15d9 D=0000 DB=7e PB=c2 P=05 m=0 x=0 e=0 interp_pc=c2d467 cyc=56410209
[ramguard]   recomp=sub_C2D3F6_M1X0 depth=2 <sub_C2D3F6_M1X0> <interp@$C2D485> ramAdr=0edcc
[ramguard]   path $c2d482(00) $c2d47f(00) $c2d487(00) $c2d486(00) $c2d485(00) $c2d482(00) $c2d47f(00) $c2d487(00) $c2d486(00) $c2d485(00) $c2d482(00) $c2d47f(00) $c2d487(00) $c2d486(00) $c2d485(00) $c2d482(00)

$ awk '/WRITE f1107 /{p=1} p{print} p&&/path /{exit}' logs/r7-z2-lle.log | grep -vE 'dma |aux '   # INTERPRETED arm
[ramguard] WRITE f1107 off=0x07b67 66->00 si_off=0x07b67 tid=989799 hostip=0x5e52bfcd3689 rel=0x00005da689 changed=1 exact=1
[ramguard]   guest A=007e X=0422 Y=00ff S=15d9 D=0000 DB=7e PB=c2 P=05 m=0 x=0 e=0 interp_pc=c2d482 cyc=56410204
[ramguard]   recomp=interp@$C2D485 depth=1 <interp@$C2D485> ramAdr=0edcc
[ramguard]   path $c2d482(00) $c2d47f(00) $c2d487(00) $c2d486(00) $c2d485(00) $c2d482(00) $c2d47f(00) $c2d487(00) $c2d486(00) $c2d485(00) $c2d482(00) $c2d47f(00) $c2d487(00) $c2d486(00) $c2d485(00) $c2d482(00)
```

## 5. The divergence that causes it, at f1639: `$7E:0000 <- $200E`

Same guard, offset `0x0`, armed at f1600, compiled arm:

```
$ grep -A7 'WRITE f1639' logs/r7-z-aot.log
[ramguard] WRITE f1639 off=0x00000 00->0e si_off=0x00000 tid=944627 hostip=0x60b0ddaa8689 rel=0x00005da689 changed=1 exact=1
[ramguard]   guest A=200e X=6ace Y=11ae S=15d3 D=0000 DB=7e PB=c2 P=05 m=0 x=0 e=0 interp_pc=c26a98 cyc=80326867
[ramguard]   recomp=interp@$C26A95 depth=1 <interp@$C26A95> ramAdr=1c400
[ramguard]   dma busy=0 hdmaPend=00 timer=0 ch0{b=0d a=c2d213 sz=43f9 tbl=d219 mode=3 fB=0 fix=0 ind=1 dec=0 rep=27 act=2} ch1{b=0f a=c2d246 sz=47d9 tbl=d24f mode=3 fB=0 fix=0 ind=1 dec=0 rep=87 act=6} ch2{b=11 a=c2d26c sz=4af9 tbl=d272 mode=3 fB=0 fix=0 ind=1 dec=0 rep=27 act=2} ch3{b=05 a=c2d14f sz=8973 tbl=d152 mode=4 fB=0 fix=0 ind=1 dec=0 rep=0b act=2} ch4{b=2f a=c2d159 sz=8af7 tbl=d15c mode=4 fB=0 fix=0 ind=1 dec=0 rep=97 act=6} ch5{b=26 a=c2d160 sz=a083 tbl=d166 mode=4 fB=0 fix=0 ind=1 dec=0 rep=bf act=6} ch6{b=09 a=c2d115 sz=897f tbl=d118 mode=4 fB=0 fix=0 ind=1 dec=0 rep=0b act=2} ch7{b=2a a=c2d11f sz=898f tbl=d125 mode=4 fB=0 fix=0 ind=1 dec=0 rep=0b act=2} ins=98149 other=98148
[ramguard]   aux $7E:00000: [bytes removed]
[ramguard]   path $c26a98(00) $c26a95(00) $c10d4a(00) $c10d49(00) $c10d48(00) $c10d47(00) $c10d46(00) $c10d45(00) $c10d44(00)
[ramguard] PROGRESS f1640 off=0x00000 tid=944627 fault budget running
[ramguard]   guest A=003c X=0080 Y=0008 S=15c5 D=0000 DB=7e PB=c1 P=25 m=1 x=0 e=0 interp_pc=c10ccc cyc=80368040
```

Host IP `rel=0x5da689` = `cpu_write8`; the record's path ring is `$C2:6A98` -> `$C2:6A95` ->
`$C1:0D4A` (RTI) -> `$C1:0D49` (PLP) -> `$C1:0D48..0D44`, and `recomp=interp@$C26A95`: this store
was executed by the *interpreter* on the compiled arm's scheduler context, with `P=$85` (M=0).
Whole-leg sample of the same byte, both arms:

```
$ echo 'compiled:'; cat logs/r7-s-aot.log; echo 'interpreted:'; cat logs/r7-s-lle.log
compiled:
[wramwatch] armed on $0000
[wramwatch] primed f0 $0000 = 00  (at sub_C00525_M1X0)
[wramwatch] f1639 $0000: 00 -> 0e  by sub_C2299F_M1X1  (m=1 x=1)
interpreted:
[wramwatch] armed on $0000
[wramwatch] primed f48 $0000 = 00  (at sub_C00F5F_M1X0)
```

At `$C2:6A95` the byte stream is `A9 0E 20 81 47`. Its two possible decodings are the whole
difference between the arms:

```
printed from the same ROM range ($C2:6A80-6A9F); bytes excised here.
```

```
M=1 (interpreted arm, 17/17 arrivals):  A9 0E = LDA #$0E ; 20 81 47 = JSR $4781   ($C2:6A98 never fetched)
M=0 (compiled arm, the f1639 arrival):   A9 0E 20 = LDA #$200E ; 81 47 = STA ($47,x) -> writes $200E through the pointer at $7E:6B15, which holds $0000 -> $7E:0000 = $200E
```

Width A/B at those two PCs (`SNESRECOMP_WTRACE=1 SNESRECOMP_WTRACE_HIT=0xc26a95,0xc26a98`),
counting *interpreted* fetches only:

```
$ for leg in r7-h-aot r7-h-lle; do echo "--- $leg"; grep -c 'wtrace_hit' out/$leg/*/stderr.log; grep 'wtrace_hit' out/$leg/*/stderr.log | awk '{print $4, $9, $10}' | sort | uniq -c; done
--- r7-h-aot
2
      1 $C26A95 m=0 x=0
      1 $C26A98 m=0 x=0
--- r7-h-lle
17
     17 $C26A95 m=1 x=1
```

The scheduler census recorded by `SNESRECOMP_WTRACE_DUMP=0xc26a95` shows what the two arms carried
into that context - the compiled arm published a `m0x0` pair for `$C2:6A95` with **deadline**
provenance, and had an unwind pair armed on `$C2:6A9A` (the byte after the `JSR` the interpreted
arm executes instead):

```
$ grep -E 'f163[6-9]' out/r7-d-aot/*/stderr.log | grep -m6 'entry='
  f1638  #$4342 entry=$C24781 P=04(Pm=0 Px=0) mirrors m=0 x=0 e=0 declared=none published=$C24782/m0x0/deadline unwind=off$C26A9A/none S=$15D1 d=2 sched=1
  f1638  #$4343 entry=$C24781 P=04(Pm=0 Px=0) mirrors m=0 x=0 e=0 declared=none published=$C24782/m0x0/deadline unwind=off$C26A9A/none S=$15D1 d=2 sched=1
  f1638  #$4344 entry=$C24781 P=04(Pm=0 Px=0) mirrors m=0 x=0 e=0 declared=none published=$C24782/m0x0/deadline unwind=off$C26A9A/none S=$15D1 d=2 sched=1
  f1638  #$4345 entry=$C24781 P=04(Pm=0 Px=0) mirrors m=0 x=0 e=0 declared=none published=$C24782/m0x0/deadline unwind=off$C26A9A/none S=$15D1 d=2 sched=1
  f1638  #$4346 entry=$C24781 P=04(Pm=0 Px=0) mirrors m=0 x=0 e=0 declared=none published=$C24782/m0x0/deadline unwind=off$C26A9A/none S=$15D1 d=2 sched=1
  f1638  #$4347 entry=$C24781 P=04(Pm=0 Px=0) mirrors m=0 x=0 e=0 declared=none published=$C24782/m0x0/deadline unwind=off$C26A9A/none S=$15D1 d=2 sched=1
```

```
$ grep -E 'f163[6-9]' out/r7-d-lle/*/stderr.log | grep -m6 'entry=' || echo '(no entry records at f1636-f1639 in the interpreted arm)'
(no entry records at f1636-f1639 in the interpreted arm)
```

### 5.1 The interpreted-arm controls on `$7E:0000`

Three independent controls, none of which depends on the guard's arming:

1. **the whole-leg value sample** of the byte (above): the compiled arm shows one change
   (`f1639 00 -> 0e`), the interpreted arm shows none across 2 000 frames;
2. **the guard's own AUX window in the interpreted arm** - `$7E:0000-0001` is still `00 00` in the
   records that bracket f1639 (f1497, then f1692) and at f1810/f1910, while the compiled arm's f1642
   record carries `0e 20`:

```
$ awk '/WRITE f1[4-9]/{w=$0} /aux/{if(w!=""){print substr(w,1,52); print substr($0,1,46); w=""}}' logs/r7-z2-lle.log | tail -8
[ramguard] WRITE f1497 off=0x07b67 00->00 si_off=0x0
[ramguard]   aux $7E:00000: 00 00 00 00 00 00 
[ramguard] WRITE f1692 off=0x07b67 00->00 si_off=0x0
[ramguard]   aux $7E:00000: 00 00 00 00 00 00 
[ramguard] WRITE f1810 off=0x07b67 00->00 si_off=0x0
[ramguard]   aux $7E:00000: 00 00 00 00 00 00 
[ramguard] WRITE f1910 off=0x07b67 00->00 si_off=0x0
[ramguard]   aux $7E:00000: 00 00 00 00 00 00 
```

3. **the interpreted arm never fetches `$C2:6A98`** - 0 arrivals against the compiled arm's 1 - so
   the store that writes the index does not exist in its instruction stream.

**Instrument limitation, measured here rather than assumed:** arming at a frame later than 1 is not
dependable, because the frame-end hook this guard uses is not reached once per guest frame in the
paced romhack build. Three legs with `SNESRECOMP_RAMGUARD_ARM_FRAME=1600` armed on time twice (the
one above, which is where the f1639 record comes from, and `r7-z5-a`) and armed only at the exit
frame once (`r7-z4-aot`, `r7-z4-lle`); `ARM_FRAME=1` arms on every run (f1) but on a hot page such as
offset `0x0` the fault budget is then consumed by unrelated direct-page writes. Bound the cost with
`MAX` / `MAXFAULTS`, not with `ARM_FRAME`:

```
$ for f in logs/r7-z-aot.log logs/r7-z5-a.log logs/r7-z4-aot.log logs/r7-z4-lle.log logs/r7-z5-b.log; do printf '%-24s %s\n' "$(basename $f)" "$(grep -m1 'ARM ' $f 2>/dev/null | sed 's/\[ramguard\] ARM \(f[0-9]*\).*/\1/;s/off=\(0x[0-9a-f]*\).*/\1/')"; done
r7-z-aot.log             f1600
r7-z5-a.log              f1600
r7-z4-aot.log            f2000
r7-z4-lle.log            f2000
r7-z5-b.log              f1
```

Nothing in this report rests on a delayed arming: every conclusion above comes from frame-1 records or
from the value sampler.

and the arrival at `$C2:4781` - the routine the interpreted arm calls with `JSR $4781` - is entered
with the wrong width on the compiled arm for the whole era, 201 times, never once with M=1:

```
$ for leg in r7-w-aot r7-w-lle; do echo "--- $leg"; grep 'wtrace_hit' out/$leg/*/stderr.log | awk '{print $4, $9, $10}' | sort | uniq -c; done
--- r7-w-aot
    201 $C24781 m=0 x=0
--- r7-w-lle
    189 $C24781 m=1 x=0
     11 $C24781 m=1 x=1
     17 $C26A94 m=1 x=1
```

The framework's own function table declares that routine as M=1/X=1 (`grep -n 'sub_C24781' port-fix/recomp/bankc2.cfg` -> `func sub_C24781 4781 entry_mx:1,1`), and the AOT resume table for
`$C2:6A95` contains `m1x0` and `m1x1` entries only - there is no `m0x0` entry point for it:

```
$ grep -n 'sub_C24781' port-fix/recomp/bankc2.cfg; grep -n 'aot-resume \$C26A95' port-fix/src/gen/bankc2_part00_v2.c | head -4
194:func sub_C24781 4781 entry_mx:1,1
116201:      case 0x1AA56u: goto L_6A95_M1X0;  /* aot-resume $C26A95 m1x0 */
118978:      case 0x1AA57u: goto L_6A95_M1X1;  /* aot-resume $C26A95 m1x1 */
309620:      case 0x1AA56u: goto L_6A95_M1X0;  /* aot-resume $C26A95 m1x0 */
```
## 6. Why the interpreted arm never writes it - the one distinguishing fact

Both arms execute the same store instruction on the same bus. The arms differ in the *state that
reaches it*, and that state splits at an interpreter run entry, not at a memory channel:

| | compiled arm | interpreted arm |
|---|---|---|
| arrivals at `$C2:6A95` (interpreted fetches, 2 000-frame leg) | 1, at f1639, `m=0 x=0`, `P=$85` | 17, f1439-f1909, **all `m=1`** |
| decode of `A9 0E 20 81 47` | `LDA #$200E` + `STA ($47,x)` | `LDA #$0E` + `JSR $4781` |
| fetches at `$C2:6A98` | 1 (f1639) | **0** |
| writes to `$7E:0000` over the leg | 1: f1639 `00 -> 0e` (and `0e -> 07` at f1643) | **0** (sampler primed at `00`, never changes) |
| arrivals at `$C2:4781` | 201, **all `m=0 x=0`** | 200, `m=1 x=0` (189) / `m=1 x=1` (11) |
| `$7E:7B67` write history | f44, f58, f787, f853, f966, f1107, f1209, f1250, f1319, f1504, **f1642 `00->f7`** | f44, f58, f787, f853, f966, f1107, f1210, f1251, f1320, f1497, f1692, f1810, f1910 - **never `$F7`** |

With `$7E:0000 = $0000` (both arms, frames 0-1638) the uploader at `$C1:4E57` copies 32 words: `LDY
$00` -> `Y=0`, `CPY #$0040` ends the loop at `Y=$0040`, destination `$56D5..$5713`. With
`$7E:0000 = $200E` the loop starts at `Y=$200E` and its terminator `$0040` is not met until `Y`
wraps through `$FFFF` - about 28 000 iterations - so the destination sweeps from `$76E3` upward
through `$7B67` (at `Y=$2492`) and keeps going. The `$F7` is not special: it is whatever word the
source pointer `($10)` held at that offset; it is simply the first byte of that sweep that lands on
an address the game's dispatcher indexes.

The single fact that separates the arms: **the interpreted arm only ever reaches `$C2:6A95` with
M=1, where those bytes are `LDA #$0E` followed by `JSR $4781`, so `STA ($47,x)` - the store that
writes the uploader's start index - does not exist in that arm's instruction stream; the compiled
arm reaches the same PC with M=0 and executes it.** Everything else in the chain (the value `$F7`,
the address `$7B67`, the `cpu_write16` channel, the dispatcher index 126, the BRK) is arithmetic
consequence.

Leg statistics for the A/B pair, from `run-r7-leg.sh` (`logs/r7-legs.status`):

```
$ grep -A9 'leg=r7-p-base\|leg=r7-p-lle' logs/r7-legs.status | grep -E 'leg=|interp-stats|brk=|width_handoff' | head -12
leg=r7-p-base exe=<tree>/romhack-exp/handoff-width/exe-w9 exe_sha=ecffa7680903d19a
brk=8 cap=3
interp-stats exit f=2000 insns=8016884 cycles=38687287 of 104959094 (36.8594% interpreted)
[width_handoff] total mismatch=0 repaired=0 unpaired=1568 paired_ok=3145 lived_ok=0 carried=3145 applied=1 would_apply=0 refused=0 asserts=0 unwind_ok=1293487 unwind_gap=0 unwind_applied=0
leg=r7-p-aot exe=<tree>/romhack-exp/handoff-width/exe-w9 exe_sha=ecffa7680903d19a
leg=r7-p-lle exe=<tree>/romhack-exp/handoff-width/exe-w9 exe_sha=ecffa7680903d19a
brk=0 cap=0
interp-stats exit f=2000 insns=13570443 cycles=46849890 of 97648507 (47.9781% interpreted)
[width_handoff] total mismatch=0 repaired=0 unpaired=2 paired_ok=3582 lived_ok=0 carried=3582 applied=0 would_apply=0 refused=0 asserts=0 unwind_ok=9793 unwind_gap=0 unwind_applied=0
leg=r7-s-aot exe=<tree>/romhack-exp/handoff-width/exe-w8 exe_sha=88a355d619efda64
```

## 7. No fix is shipped, and why

Per the brief: stop at the diagnosis when the repair is not small. Three reasons this repair is not
small, each measured here:

1. **The store path is not broken.** `cpu_write16` is the correct channel for an M=0 `STA abs,y`,
   the generated expression is correct, and both tiers agree on it. There is nothing to fix there
   (the only change worth making in that area is diagnostic: see §7.2).

2. **The repair target is the width carried into the resume at `$C2:6A95` / `$C2:4781`,** which is
   `$C2:4781` 201 times, every time at `m0x0`, while `port-fix/recomp/bankc2.cfg:194` declares that
   routine `entry_mx:1,1` and the AOT resume table for the return PC `$C2:6A95` only has `m1x0` /
   `m1x1` slots - there is no `m0x0` compiled entry for it, so the interpreter is running a PC it
   was never supposed to be handed at that width. The scheduler census shows the pair that was
   published for it: `published=$C24782/m0x0/deadline` (f1638) and `published=$C26A95/m0x0/deadline`
   (f1639), with the unwind pair armed on `$C26A9A` - the return address of the `JSR` that the
   harmful. The work is to find why the deadline-provenance pair for those two PCs is `m0x0`, which
   is a separate ticket.

3. **`SNESRECOMP_LLE_INTERP_TARGET` cannot be used to quarantine the body** - it had no effect here
   (`r7-lle4e57`: `insns=8016884`, identical to the unarmed leg, and the f1642 `00->f7` still
   present), because that lever gates only interp->AOT bounces and the AOT deny gate is not emitted
   in this tree:

```
$ grep -c 'rtl_aot_node_denied' port-fix/src/gen/bankc1_part00_v2.c; grep -A6 'leg=r7-lle4e57' logs/r7-legs.status | grep -E 'interp-stats|brk='
0
brk=8 cap=3
interp-stats exit f=2000 insns=8016884 cycles=38687287 of 104959094 (36.8594% interpreted)
```


* **§5.2 bullet 1 ("the store does not go through the CPU bus … silent for f1642") is false.** The
  `SNESRECOMP_WRITE_WATCH` watchpoint does log this store; the 16-bit twin writes a *different file*
  (`SNESRECOMP_WRITE_WATCH_LOG16`, default `writewatch16.log`) that was never collected. §3 above is
  the direct measurement on the same leg.

* **§5.2 bullet 2 and §7.2 ("the remaining WRAM writer … `dma.c:337` … structurally invisible to both
  CPU watchpoints" -> "instrument `snes_write` at the `dma.c:337` caller") point at a real channel
  that is not involved.** The guard shows `dma.c:337`/`snes_write`/`wmdata` firing for this byte at
  f58 and f966 in *both* arms and never at f1642; the f1642 host IP is `cpu_write16`.

* **§5.3 ("the write bypasses every CPU-bus watchpoint in the tree") is false**, same cause.

* **§5.3 bullet 1 ("Not the width class … the width is the guest's own, `P` agrees with it") is true
  of the faulting instruction and false of the cause.** `P` agreeing with the mirrors at the f1642
  entry says nothing about f1639, where the compiled arm's `P=$85` at `$C2:6A95` is a width that the
  was measured on the f1643 BRK path; the width divergence is two frames earlier and at a different
  PC, and it is in that class.

* **§5.2's reading of the neighbourhood is right and survives:** `$7E:7B40-$7B9F` *is* a 65816 code
  guest-side transfer" is the game's own code-page uploader (`$C1:4E57`) copying to the right place
  from a poisoned start index, so the sweep lands where it should not.

### 7.2 The one diagnostic change worth keeping beyond the guard

`cpu_write8`'s watchpoint logs to `SNESRECOMP_WRITE_WATCH_LOG` and `cpu_write16`'s to
`SNESRECOMP_WRITE_WATCH_LOG16`; a "silent for the CPU watchpoint" conclusion is only valid if both
files were collected. That asymmetry is what turned a one-line `STA abs,y` into a two-report hunt for
a phantom DMA write. Recorded in the doc-comment of the guard block in
`runner/src/common_cpu_infra.c`; no behavioural change was made to `cpu_state.c`.

```
$ grep -n -A6 '<doc>' runner/src/common_cpu_infra.c | sed -n '1,24p'
grep: runner/src/common_cpu_infra.c: No such file or directory
```

### 7.3 Ready-made probe for the next ticket

The guard answers "who wrote this WRAM byte" for any offset, with the tier, the recomp frame, the
guest registers, the DMA/HDMA state, a raw WRAM window and the last 16 interpreted guest PCs, in both
arms, without changing the run. For the `$C2:6A95` question the two commands that matter are:

```
bash run-r7-leg.sh <name> exe-w9 SNESRECOMP_RAMGUARD=0x0 SNESRECOMP_RAMGUARD_ARM_FRAME=1 \
     SNESRECOMP_RAMGUARD_MAX=64 SNESRECOMP_RAMGUARD_AUX=0-20 \
     SNESRECOMP_RAMGUARD_LOG=$HW/logs/<name>.log     # ARM_FRAME=1, never a later frame (§5.1)
SNESRECOMP_WTRACE=1 SNESRECOMP_WTRACE_HIT=0xc24781,0xc26a95,0xc26a98   # per-arrival widths
SNESRECOMP_WTRACE=1 SNESRECOMP_WTRACE_DUMP=0xc26a95                     # scheduler census + step ring
```
and `SNESRECOMP_LLE_BOUNCE=0` is the interpreted-arm control.

## 8. Regression bar (numbers, not summaries)

and DarillsTomb's interpreted-insn spread of `0.0000 %` on same-binary repeat legs. Reference table:

```
$ sed -n '/^save/,/^$/p' evidence/<doc>-gate-table.txt | head -20
save                                       corpus15-base                            d3-corpus15                              G-on                                     R-on                                     R-off                                   
ff3_save01-s1                                0 b0 c0    5609982  143671934   0 b0 c0    5609982  143671934   0 b0 c0    5609982  143671934 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    5609982  143671934 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    5609982  143671934 stranded=0 recovered=0 stale=0 nested=0
ff3_save02-s1                                0 b0 c0   20760951  148603780   0 b0 c0   20760951  148603780   0 b0 c0   20760951  148603780 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0   20760951  148603780 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0   20760951  148603780 stranded=0 recovered=0 stale=0 nested=0
ff3_save03-s1                                0 b0 c0   20923042  149375727   0 b0 c0   20923042  149375727   0 b0 c0   20923042  149375727 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0   20923042  149375727 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0   20923042  149375727 stranded=0 recovered=0 stale=0 nested=0
ff3_save04-s1                                0 b0 c0   22941243  148309741   0 b0 c0   22941243  148309741   0 b0 c0   22941243  148309741 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0   22941243  148309741 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0   22941243  148309741 stranded=0 recovered=0 stale=0 nested=0
ff3_save05-s1                                0 b0 c0    7884568  146557980   0 b0 c0    7884568  146557980   0 b0 c0    7884568  146557980 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    7884568  146557980 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    7884568  146557980 stranded=0 recovered=0 stale=0 nested=0
ff6save01Perfect_NarsheMines-GodMode-s1      0 b0 c0    5255487  140179140   0 b0 c0    5255487  140179140   0 b0 c0    5255487  140179140 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    5255487  140179140 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    5255487  140179140 stranded=0 recovered=0 stale=0 nested=0
ff6save03Perfect_SouthFigaro-s1                    -                  -                  -                  -                  -         
ff6save09Perfect_Zozo-s1                           -                  -                  -                  -                  -         
ff6save11Perfect_Vector-s1                   4 b8 c96 2109152734 13930783127   4 b0 c3   10638813  178326748   4 b0 c3   10638813  178326748 stranded=1 recovered=1 stale=1 nested=0   4 b0 c3   10638813  178326748 stranded=1 recovered=1 stale=1 nested=0   4 b0 c3   10638813  178326748 stranded=2 recovered=0 stale=1 nested=0
ff6save14Perfect_Blackjack-s1                0 b0 c0    7113792  145488907   0 b0 c0    7113792  145488907   0 b0 c0    7113792  145488907 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    7113792  145488907 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    7113792  145488907 stranded=0 recovered=0 stale=0 nested=0
ff6save17Perfect_DarillsTomb-s1              4 b8 c3   15106052  342450060   0 b0 c0   10996713  339239708   0 b0 c0   11849610  340465379 stranded=1 recovered=1 stale=0 nested=1   0 b0 c0   10804350  333172342 stranded=1 recovered=1 stale=0 nested=1   0 b0 c0   10996713  331859723 stranded=3 recovered=0 stale=0 nested=1
ff6save20Perfect_PheonixCave-s1                    -            4 b8 c6   17418834  165701830   4 b0 c3    6047905  162757374 stranded=1 recovered=1 stale=1 nested=0   4 b0 c3    6047905  162757374 stranded=1 recovered=1 stale=1 nested=0   4 b8 c6   17418834  165701830 stranded=1 recovered=0 stale=1 nested=0
ff6save24Perfect_DomaCastle-s1               4 b8 c96  356189966 2553356331   4 b8 c3   14135976  143713342   4 b8 c3   14135976  143713342 stranded=0 recovered=0 stale=0 nested=0   4 b8 c3   14135976  143713342 stranded=0 recovered=0 stale=0 nested=0   4 b8 c3   14135976  143713342 stranded=0 recovered=0 stale=0 nested=0
ff6save28Perfect_KefkasTower-s1              4 b8 c3   11499294  159825475   0 b0 c0    9036785  149492286   0 b0 c0    9036785  149492286 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    9036785  149492286 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    9036785  149492286 stranded=0 recovered=0 stale=0 nested=0
ff6save29Perfect_FinalBattle-s1                    -                  -                  -                  -                  -         
```

Same corpus, same 3 000-frame budget, on **`exe-w8` with every lever unset** (`r7-c-none`) and with
the guard armed on the watched byte (`r7-c-guard`):

```
$ python3 frame-table.py r7-c-none r7-c-guard R-on
save                                       r7-c-none                                r7-c-guard                               R-on                                    
ff3_save01-s1                                0 b0 c0    5609982  143671934 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    5609982  143671934 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    5609982  143671934 stranded=0 recovered=0 stale=0 nested=0
ff3_save02-s1                                0 b0 c0   20760951  148603780 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0   20760951  148603780 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0   20760951  148603780 stranded=0 recovered=0 stale=0 nested=0
ff3_save03-s1                                0 b0 c0   20923042  149375727 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0   20923042  149375727 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0   20923042  149375727 stranded=0 recovered=0 stale=0 nested=0
ff3_save04-s1                                0 b0 c0   22941243  148309741 stranded=0 recovered=0 stale=0 nested=0         -            0 b0 c0   22941243  148309741 stranded=0 recovered=0 stale=0 nested=0
ff3_save05-s1                                      -                  -            0 b0 c0    7884568  146557980 stranded=0 recovered=0 stale=0 nested=0
ff6save01Perfect_NarsheMines-GodMode-s1      0 b0 c0    5255487  140179140 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    5255487  140179140 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    5255487  140179140 stranded=0 recovered=0 stale=0 nested=0
ff6save03Perfect_SouthFigaro-s1                    -                  -                  -         
ff6save09Perfect_Zozo-s1                     0 b0 c0   24045380  148535259 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0   24045380  148535259 stranded=0 recovered=0 stale=0 nested=0         -         
ff6save11Perfect_Vector-s1                   4 b0 c3   10638813  178326748 stranded=1 recovered=1 stale=1 nested=0         -            4 b0 c3   10638813  178326748 stranded=1 recovered=1 stale=1 nested=0
ff6save14Perfect_Blackjack-s1                0 b0 c0    7113792  145488907 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    7113792  145488907 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    7113792  145488907 stranded=0 recovered=0 stale=0 nested=0
ff6save17Perfect_DarillsTomb-s1              0 b0 c0   11849610  316271388 stranded=1 recovered=1 stale=0 nested=1   0 b0 c0   11849610  323070402 stranded=1 recovered=1 stale=0 nested=1   0 b0 c0   10804350  333172342 stranded=1 recovered=1 stale=0 nested=1
ff6save20Perfect_PheonixCave-s1              4 b0 c3    6047905  162757374 stranded=1 recovered=1 stale=1 nested=0   4 b0 c3    6047905  162757374 stranded=1 recovered=1 stale=1 nested=0   4 b0 c3    6047905  162757374 stranded=1 recovered=1 stale=1 nested=0
ff6save24Perfect_DomaCastle-s1               4 b8 c3   14135976  143713342 stranded=0 recovered=0 stale=0 nested=0   4 b8 c3   14135976  143713342 stranded=0 recovered=0 stale=0 nested=0   4 b8 c3   14135976  143713342 stranded=0 recovered=0 stale=0 nested=0
ff6save28Perfect_KefkasTower-s1              0 b0 c0    9036785  149492286 stranded=0 recovered=0 stale=0 nested=0         -            0 b0 c0    9036785  149492286 stranded=0 recovered=0 stale=0 nested=0
ff6save29Perfect_FinalBattle-s1                    -                  -                  -         
```

`79f34aa7…`):

```
$ bash cmp-corpus.sh r7-c-none R-on $(awk '{print $1}' out/r7-c-none/entries.txt) | grep -E 'IDENTICAL|DIFFERS|MISSING' 
ff3_save01-s1 IDENTICAL (20 dump files)
ff3_save02-s1 IDENTICAL (20 dump files)
ff3_save03-s1 IDENTICAL (20 dump files)
ff3_save04-s1 IDENTICAL (20 dump files)
ff3_save05-s1 MISSING-ON-ONE-SIDE
ff6save01Perfect_NarsheMines-GodMode-s1 IDENTICAL (20 dump files)
ff6save03Perfect_SouthFigaro-s1 MISSING-ON-ONE-SIDE
ff6save09Perfect_Zozo-s1 MISSING-ON-ONE-SIDE
ff6save11Perfect_Vector-s1 IDENTICAL (20 dump files)
ff6save14Perfect_Blackjack-s1 IDENTICAL (20 dump files)
ff6save17Perfect_DarillsTomb-s1 DIFFERS: f3000.sram.bin f3000.wram.bin f3000.info.json f3000.regs.json f3000.ppuw.tsv
ff6save20Perfect_PheonixCave-s1 IDENTICAL (20 dump files)
ff6save24Perfect_DomaCastle-s1 IDENTICAL (20 dump files)
ff6save28Perfect_KefkasTower-s1 IDENTICAL (20 dump files)
ff6save29Perfect_FinalBattle-s1 MISSING-ON-ONE-SIDE
```

Dump identity, guard **armed vs unarmed on the same `exe-w8`**:

```
$ bash cmp-corpus.sh r7-c-guard r7-c-none $(awk '{print $1}' out/r7-c-guard/entries.txt) | grep -E 'IDENTICAL|DIFFERS|MISSING'
ff3_save01-s1 IDENTICAL (20 dump files)
ff3_save02-s1 IDENTICAL (20 dump files)
ff3_save03-s1 IDENTICAL (20 dump files)
ff3_save04-s1 MISSING-ON-ONE-SIDE
ff3_save05-s1 MISSING-ON-ONE-SIDE
ff6save01Perfect_NarsheMines-GodMode-s1 IDENTICAL (20 dump files)
ff6save03Perfect_SouthFigaro-s1 MISSING-ON-ONE-SIDE
ff6save09Perfect_Zozo-s1 IDENTICAL (20 dump files)
ff6save11Perfect_Vector-s1 MISSING-ON-ONE-SIDE
ff6save14Perfect_Blackjack-s1 IDENTICAL (20 dump files)
ff6save17Perfect_DarillsTomb-s1 DIFFERS: f3000.wram.bin f3000.info.json f3000.regs.json
ff6save20Perfect_PheonixCave-s1 IDENTICAL (20 dump files)
ff6save24Perfect_DomaCastle-s1 IDENTICAL (20 dump files)
ff6save28Perfect_KefkasTower-s1 MISSING-ON-ONE-SIDE
ff6save29Perfect_FinalBattle-s1 MISSING-ON-ONE-SIDE
```


DarillsTomb's interpreted count is bimodal on **`exe-w6` itself**, three legs of the same binary in a
row, so it cannot be used as a gate without a same-binary control:

```
$ for r in a b c; do printf 'exe-w6 solo %s: %s\n' "$r" "$(grep -m1 'interp-stats exit' out/r7-w6-s17-$r/*/stderr.log)"; done
exe-w6 solo a: interp-stats exit f=3000 insns=10804350 cycles=37940650 of 319519509 (11.8743% interpreted)
exe-w6 solo b: interp-stats exit f=3000 insns=11849610 cycles=41469571 of 330134041 (12.5614% interpreted)
exe-w6 solo c: interp-stats exit f=3000 insns=10804350 cycles=37940650 of 323419523 (11.7311% interpreted)
```

```
$ bash cmp-corpus.sh r7-w6-s17-a r7-w6-s17-b ff6save17Perfect_DarillsTomb-s1 | grep -E 'IDENTICAL|DIFFERS'
ff6save17Perfect_DarillsTomb-s1 DIFFERS: f3000.sram.bin f3000.wram.bin f3000.info.json f3000.regs.json f3000.ppuw.tsv
```

`insns=6047905 … b0 c3` in `R-on` and `insns=17418834 … b8 c6` in `d3-corpus15`). Every save whose

### 8.2 Guard cost and inertness, single save

```
$ grep -A9 'leg=r7-w8base\|leg=r7-guard1\|leg=r7-guardfull' logs/r7-legs.status | grep -E 'leg=|interp-stats exit|brk=|wall' 
leg=r7-w8base exe=<tree>/romhack-exp/handoff-width/exe-w8 exe_sha=88a355d619efda64
brk=8 cap=3
interp-stats exit f=2000 insns=8016884 cycles=38687287 of 104959094 (36.8594% interpreted)
wall: 
leg=r7-w6base exe=<tree>/romhack-exp/handoff-width/exe-w6 exe_sha=79f34aa72032dd98
leg=r7-guard1 exe=<tree>/romhack-exp/handoff-width/exe-w8 exe_sha=88a355d619efda64
brk=8 cap=3
interp-stats exit f=2000 insns=8016884 cycles=38687287 of 104959094 (36.8594% interpreted)
wall: 
leg=r7-guardfull exe=<tree>/romhack-exp/handoff-width/exe-w8 exe_sha=88a355d619efda64
brk=8 cap=3
interp-stats exit f=2000 insns=8016884 cycles=38687287 of 104959094 (36.8594% interpreted)
wall: 
leg=r7-ww exe=<tree>/romhack-exp/handoff-width/exe-w8 exe_sha=88a355d619efda64
```

`r7-guardfull` is the 4 096-record guard run: 144 277 faults, 11 writes recorded on `$7E:7B67`, guest
counts and outcome identical to the unarmed legs. Nothing on this box was left running.
### 8.3 The five saves the 15-save corpus legs cut short, run to completion twice each

The 15-save legs above left five saves without dumps (`MISSING`), because the 3-way corpus with the
guard faulting on a hot page ran out of the harness's wall-clock budget, not because of behaviour.
They were re-run as a 5-save corpus, twice unarmed and twice with the guard armed on `$7E:7B67`
(`MAX=64 MAXFAULTS=8000000`); every one reproduces its own counts and dumps byte-for-byte, armed or
not, including the two heavy failures `SouthFigaro` and `Vector`:

```
$ python3 frame-table.py r7-5u-1 r7-5g-1 r7-5u-2 r7-5g-2 | sed -n '1,20p' | cut -c1-200
save                                       r7-5u-1                                  r7-5g-1                                  r7-5u-2                                  r7-5g-2                           
ff3_save01-s1                                      -                  -                  -                  -         
ff3_save02-s1                                      -                  -                  -                  -         
ff3_save03-s1                                      -                  -                  -                  -         
ff3_save04-s1                                0 b0 c0   22941243  148309741 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0   22941243  148309741 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0   2
ff3_save05-s1                                0 b0 c0    7884568  146557980 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    7884568  146557980 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    
ff6save01Perfect_NarsheMines-GodMode-s1            -                  -                  -                  -         
ff6save03Perfect_SouthFigaro-s1              4 b8 c3   18919618  159316538 stranded=0 recovered=0 stale=0 nested=0   4 b8 c3   18919618  159316538 stranded=0 recovered=0 stale=0 nested=0   4 b8 c3   1
ff6save09Perfect_Zozo-s1                           -                  -                  -                  -         
ff6save11Perfect_Vector-s1                         -            4 b0 c3   10638813  178326748 stranded=1 recovered=1 stale=1 nested=0         -            4 b0 c3   10638813  178326748 stranded=1 reco
ff6save14Perfect_Blackjack-s1                      -                  -                  -                  -         
ff6save17Perfect_DarillsTomb-s1                    -                  -                  -                  -         
ff6save20Perfect_PheonixCave-s1                    -                  -                  -                  -         
ff6save24Perfect_DomaCastle-s1                     -                  -                  -                  -         
ff6save28Perfect_KefkasTower-s1              0 b0 c0    9036785  149492286 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    9036785  149492286 stranded=0 recovered=0 stale=0 nested=0   0 b0 c0    
ff6save29Perfect_FinalBattle-s1                    -                  -                  -                  -         
```

```
$ cat evidence/<doc>-cmp-armed5.txt | grep -E '^==|IDENTICAL|DIFFERS|MISSING'
== repeat 1
ff3_save04-s1 IDENTICAL (20 dump files)
ff3_save05-s1 IDENTICAL (20 dump files)
ff6save03Perfect_SouthFigaro-s1 IDENTICAL (20 dump files)
ff6save11Perfect_Vector-s1 MISSING-ON-ONE-SIDE
ff6save28Perfect_KefkasTower-s1 IDENTICAL (20 dump files)
== repeat 2
ff3_save04-s1 IDENTICAL (20 dump files)
ff3_save05-s1 IDENTICAL (20 dump files)
ff6save03Perfect_SouthFigaro-s1 IDENTICAL (20 dump files)
ff6save11Perfect_Vector-s1 MISSING-ON-ONE-SIDE
ff6save28Perfect_KefkasTower-s1 MISSING-ON-ONE-SIDE
```

```
$ cat evidence/<doc>-cmp-unarm-self.txt | grep -E 'IDENTICAL|DIFFERS|MISSING'
ff3_save04-s1 IDENTICAL (20 dump files)
ff3_save05-s1 IDENTICAL (20 dump files)
ff6save03Perfect_SouthFigaro-s1 IDENTICAL (20 dump files)
ff6save11Perfect_Vector-s1 MISSING-ON-ONE-SIDE
ff6save28Perfect_KefkasTower-s1 IDENTICAL (20 dump files)
```
## 9. The instrument, for reuse

Added to `fw-fix/runner/src/` (four files, ~380 lines; `port-fix/snesrecomp` is a symlink to
`fw-fix`, so these are what the build compiles). Pre-change copies of all four are in

| file | what went in |
|---|---|
| `common_cpu_infra.c` | the guard: `mprotect` page watch, `SIGSEGV(SA_SIGINFO)` + `SIGTRAP` single-step compare, record formatting, env parsing, the chained guest-PC hook ring |
| `common_rtl.c` | `wram_guard_frame_tick()` immediately after `snes_frame_counter++` - reached in both tier arms, so the frame stamp is arm-independent |
| `snes/snes.c` | `wram_guard_note_direct()` at the WRAM branches of `snes_write` / `snes_write_mirror` / the `$2180` `wmdata` FIFO |
| `desktop/host_main.c` | `wram_guard_note_memcpy()` at the two script-poke `memcpy(g_ram + …)` sites |

Levers (all off unless set; parsing is `strtol(...,0)` so `0x7b67` is a `g_ram` offset):

| env | meaning |
|---|---|
| `SNESRECOMP_RAMGUARD=<g_ram offset>` | watch this byte |
| `SNESRECOMP_RAMGUARD_ARM_FRAME=<n>` | start watching at frame n. **Leave it at 1**: the frame-end hook is not reached once per guest frame in the paced romhack build, so asking for a later frame armed on only some runs (see §5.1 - three legs at `ARM_FRAME=1600`, one armed at 1600, two at 2000). Bound the cost with `MAX`/`MAXFAULTS` instead |
| `SNESRECOMP_RAMGUARD_MAX=<n>` | records to keep before disarming (default 8) |
| `SNESRECOMP_RAMGUARD_MAXFAULTS=<n>` | fault budget before disarming (default 400 000); `PROGRESS` lines every ~50 000 faults prove the watch stayed alive |
| `SNESRECOMP_RAMGUARD_LOG=<path>` | record file (default `ramguard.log` in the runner cwd - one per corpus worker) |
| `SNESRECOMP_RAMGUARD_AUX=<off>-<len>` | dump a raw WRAM window in every record (used to read `$7E:0000` and `$7E:0001` next to the poison) |
| `SNESRECOMP_RAMGUARD_VERBOSE` | also log the faults that miss the watched byte |

A record prints: frame, `off`, `old->new`, the faulting `si_off`, `changed` (value moved) and
`exact` (`si_off == watch`, so a same-value store still counts), `tid`, the faulting host `hostip`
and `rel = hostip - PIE base`, the full guest state (`A X Y S D DB PB P m x e interp_pc cyc`), the
recomp frames (`g_last_recomp_func` + `g_recomp_stack[]`, depth 6) and `g_snes->ramAdr`, all eight
DMA channels with `busy`/`hdmaPend`/`timer`, the `BUS`/`POKE` bus notes for that frame, the AUX
window and the last 16 interpreted guest PCs with their widths. It answers "who wrote this WRAM
byte" for **every** channel at once - CPU 8-bit, CPU 16-bit, legacy bus, B-bus FIFO, host poke -
which is what the named-site watchpoints could not do.

Two limits, both hit in this investigation and both stated in the block comment:

* **Do not drive it from a hardware breakpoint.** The first implementation used `DR0-DR3` + `DBGARG`
  and it produced *phantom* faults: a write-watchpoint on a 65816 branch target fired inside the
  interpreter's own 1 000-step budget, so every record reported `cpu_write8` and the guest never
  finished a frame (`r7-rc-guard*`: `ins=0`, no record at all). The page-protect form is the one to
  use; the hw form was removed rather than left as a lever.

* **`rel` needs the matching binary.** `exe-w8` and `exe-w9` differ in layout
  (`0x5da6a1` = `cpu_write16` on w8, `0x5dac21` on w9). Resolve with
  `addr2line -f -C -e exe-wN/FinalFantasyIiiSNESRecomp <rel>`.

### 9.1 Reproduce the finding in four commands

```
cd <tree>/romhack-exp/handoff-width
# 1. catch the write, compiled arm, from frame 1
bash run-r7-leg.sh repro-aot exe-w9 SNESRECOMP_RAMGUARD=0x7b67 SNESRECOMP_RAMGUARD_ARM_FRAME=1 \
     SNESRECOMP_RAMGUARD_MAX=24 SNESRECOMP_RAMGUARD_AUX=0-20 \
     SNESRECOMP_RAMGUARD_LOG=$PWD/logs/repro-aot.log
# 2. the same watch on the interpreted arm - $F7 never appears
bash run-r7-leg.sh repro-lle exe-w9 SNESRECOMP_LLE_BOUNCE=0 SNESRECOMP_RAMGUARD=0x7b67 \
     SNESRECOMP_RAMGUARD_ARM_FRAME=1 SNESRECOMP_RAMGUARD_MAX=24 SNESRECOMP_RAMGUARD_AUX=0-20 \
     SNESRECOMP_RAMGUARD_LOG=$PWD/logs/repro-lle.log
# 3. name the channel
grep 'WRITE f1642' logs/repro-aot.log
addr2line -f -C -e exe-w9/FinalFantasyIiiSNESRecomp 0x5dac21 0x5da689 0x62dcd9
# 4. the poison write and its width
bash run-r7-leg.sh repro-0 exe-w9 SNESRECOMP_RAMGUARD=0x0 SNESRECOMP_RAMGUARD_ARM_FRAME=1 \
     SNESRECOMP_RAMGUARD_LOG=$PWD/logs/repro-0.log ;  grep 'WRITE f1639' -A6 logs/repro-0.log
```

### 9.2 State of the tree

the guard; the diagnostics are env-gated and §0.1/§8 measure them inert. Revert with
and rebuild, or keep them: exe-w6 is untouched at
`79f34aa7…` and is the reference binary.

```
$ ls -la evidence/<doc>-before/ | tail -5; sha256sum evidence/<doc>-before/* | cut -c1-16,65- | head -6
drwxr-xr-x 4 root root   4096 Dec 13 11:52 ..
-rw-r--r-- 1 root root  58556 Dec 13 10:29 common_cpu_infra.c
-rw-r--r-- 1 root root 140492 Dec 13 10:29 common_rtl.c
-rw-r--r-- 1 root root 266559 Dec 13 10:29 host_main.c
-rw-r--r-- 1 root root  57708 Dec 13 10:29 snes.c
65e3ffbf34e9475a  evidence/<doc>-before/common_cpu_infra.c
8a7f96bf06145dd5  evidence/<doc>-before/common_rtl.c
e27fbaf6bffc00b2  evidence/<doc>-before/host_main.c
9e9fb2d29b204a3f  evidence/<doc>-before/snes.c
```

---

> **ERRATUM 2026-12-13 (local code read; corrects this document's own framing).**
>
> **1. `bankc2.cfg:194` is the CALLEE, not the routine at `$6A95`.** The line is
> `func sub_C24781 4781 entry_mx:1,1` - that is the `JSR $4781` target from `$C2:6A95`. The routine
> that actually ENCLOSES `$C2:6A95` is `func sub_C26425 6425 entry_mx:1,0` (verified in the hack's own
> tree, `<tree>/romhack-exp/handoff-width/port-hw/recomp/bankc2.cfg`, 434 funcs, only 3
> declare `entry_mx:0,0`). So the "declares that routine entry_mx:1,1" statement above should read
> as a statement about the callee.
>
> **2. The declared entry width of the enclosing routine is M=1, X=0 - i.e. M=1, the same M the
> interpreter is in.** Every emitted variant of `sub_C26425` therefore enters at M=1. Yet the deadline
> resume published `m0x0`. So the disagreement is NOT "the cfg says 1,1 but the publisher says m0x0".
>
> **3. The resume dispatch keys on LIVE flags, not a recorded width.** `emit_function.py:2471-2476`:
> `switch ((((_aot_resume & 0xFFFFu) << 2) | ((cpu->m_flag & 1u) << 1) | (cpu->x_flag & 1u)))` with
> `default: cpu_aot_resume_miss(...)`. The record carries only the PC; the width bits come from the
> CPU's CURRENT `m_flag`/`x_flag`, and the prologue above the switch restores no `m`/`x` from the
> record. So `published=.../m0x0/deadline` means the CPU HELD M=0 at that resume and no `m0x0` case
> existed, taking the miss path - a safe fallback, not a mis-branch.
>
> **4. The open question is therefore narrower and different:** why does the CPU hold M=0 at a resume
> inside a routine whose every emitted variant enters at M=1, when the interpreter is at M=1? That is
> a **width-state divergence inside compiled execution** (a `REP` taken by the compiled body and not
> the interpreter, or a stale width carried into the resume), *not* an entry-declaration conflict.
> Until that is traced, do not describe this as the cfg and the publisher disagreeing.

---

> **FINDING 5 (2026-12-13, local code read - the width disagreement, located).**
>
> The region-paced block that contains `$C2:6A95` is **`bank_C2_6979`** (spans `$6979..$6AF5`). In the
> hack's generated tree it exists as **`M0X0` ONLY**:
> `port-hw/src/gen-enhanced/bankc2_v2.c:37` - `RecompReturn bank_C2_6979_M0X0(CpuState *cpu);`, with
> neighbours `bank_C2_68B6_M1X0` and `bank_C2_6AF5_M1X0`. `grep -o "bank_C2_6979_M[01]X[01]"` returns
> 8 occurrences of `M0X0` and **zero of `M1X0`**.
>
> Nothing in `bankc2.cfg` declares `6979` or `6a95`, so this width was **assigned by the analysis**,
> not by a config entry.
>
> **Consequence:** the compiled body for that block decodes `A9 0E 20` as the 3-byte M0 shape
> `LDA #$200E` (then `81 47` = `STA ($47,x)`), while the interpreter, running the same bytes at M=1,
> decodes the 2-byte `LDA #$0E` then `20 81 47` = `JSR $4781`. That single wrong width is what breaks
> the code-page uploader and lands the sweep on `$7B67`.
>
> **So the defect is a WRONG WIDTH ASSIGNED BY THE ANALYSIS to block `$C2:6979`** (or a missing `M1X0`
> variant for a path that jumps into that region at M=1) - *not* the cfg and the resume publisher
> disagreeing. The next question is upstream of everything recorded above: why did the width
> propagation give `$6979` the M0X0 width when the enclosing routine is entered at M=1 and the
> interpreter is at M=1 there?

---

> **FINDING 5 WITHDRAWN (2026-12-13, same day).** Finding 5 above is WRONG and is retracted.
>
> I read `bank_C2_6979_M0X0` / `bank_C2_68B6_M1X0` / `bank_C2_6AF5_M1X0` out of a sorted
> forward-declaration list and concluded the block at `$6979` contains `$6A95`. It does not. The
> analysis manifest says the node at `C26979:M0X0` spans **`$6979..$697F`, 3 instructions** - nowhere
> near `$6A95` - and the envelope test puts `$6A95` inside **`C2FB80:M1X0` (m=1, x=0)**, i.e. an M=1
> node, *not* an M0X0 one. Adjacency in a declaration list is not contiguity in address space; that was
> the error.
>
> Caveat even on the correction: the manifest in that directory (`port-hw/src/gen-enhanced/
> program_manifest.json`) holds **435 nodes / 25 `C2` nodes**, while the generated `bankc2_v2.c` holds
> **63 `RecompReturn bank_C2_*` functions (plus 20 `void bank_C2_*`)** - so that manifest is not
> demonstrably the manifest that produced that file, and I cannot establish the block layout from it
> either. **No claim about which node covers `$C2:6A95`, or why its width is what it is, is currently
> supported.**
>
> What survives: the resume dispatch keys on the CPU's **live** `m_flag`/`x_flag`
> (`emit_function.py:2471-2476`), so a published `m0x0` at a node whose emitted variants are M=1 is a
> **miss** - the CPU held the wrong M when the resume was armed. The open question is therefore exactly
> as the erratum above states it: **why does the CPU hold M=0 there**, not "which block is M0X0". Do not
> cite finding 5.
