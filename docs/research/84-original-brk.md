# The ORIGINAL-game "architectural BRK" event is a false positive: a printf format string

Answer first, per the contract.

## Q1 - the exact line

There is NO BRK event line in the original game's leg. The file named as evidence -
`<build-run-dir>/chunk1/run/w3/FinalFantasyIiiSNESRecomp` - is the
75 MB executable (ELF 64-bit PIE), and `grep -c "architectural BRK"` returns 1 because
that single occurrence is the raw printf format string baked into the binary, at file
offset 63962534, verbatim:

    architectural BRK at $%02X:%04X (m=%d x=%d e=%d sp=$%04X) -- vectoring; a guest that reaches BRK is off the rails

There is no substituted event and no real PC/M/X/E/SP values in that file. The format
string carries no values; it is the template the engine prints when it would report a
guest that reached a real BRK. It never fires in the original leg.

## Q2 / Q3 - verdict

NEITHER, for the original game - the original does not execute a BRK at all. The single
match is a statically embedded message string, not a recorded event. There is no named
PC to disassemble, so Q2 (wrong-width mechanism) does not apply, and the original game
does not "deliberately BRK" either - no BRK is ever reached or executed. If a PC were
named, Q2 vs Q3 is decided by: WIDTH STORY - the same instruction decodes 2 vs 3 bytes
on an M/X-dependent operand and the fault byte is the immediate's high byte (that is the
romhack signature at $C1:4E71, docs 82/83); DELIBERATE BRK - a BRK ($00 in native) at a
target with no immediate high byte and a sane SP.

## Q4 - effect on reported figures

NONE. The interpreted instruction count for the original legs is insns=4 over 20,000
frames (run.log), unrelated to any BRK. It is unaffected by the format-string match,
which is static in every compiled copy of the engine.

## Verbatim evidence (<build-host>, root)

    # (a) the file is an executable, not a log
    $ file <build-run-dir>/chunk1/run/w3/FinalFantasyIiiSNESRecomp
    <path>/FinalFantasyIiiSNESRecomp: ELF 64-bit LSB pie executable, x86-64, ...
    $ grep -c "architectural BRK" <path>/run/w3/FinalFantasyIiiSNESRecomp
    1

    # (b) it is the format string at offset 63962534 (a raw string with %02X), NOT an event
    $ grep -aob "architectural BRK" <path>/run/w3/FinalFantasyIiiSNESRecomp
    63962534:architectural BRK
    $ dd if=<path>/run/w3/FinalFantasyIiiSNESRecomp bs=1 skip=63962534 count=200 2>/dev/null | tr -c '[:print:]\n' '.'
    architectural BRK at $%02X:%04X (m=%d x=%d e=%d sp=$%04X) -- vectoring; a guest that reaches BRK is off the rails
    ........[phase] top interp PCs (sampled %u):

    # (c) no formatted event (with a real hex PC) exists anywhere in the file
    $ grep -a -c "architectural BRK at \$C1:4E71" <path>/run/w3/FinalFantasyIiiSNESRecomp
    0
    $ grep -a -c "architectural BRK at \$00:0003" <path>/run/w3/FinalFantasyIiiSNESRecomp
    0

    # (d) the ORIGINAL-game legs contain zero BRK events; interpreted count is 4
    $ for f in <build-run-dir>/chunk1/run/ff3_save*/stderr.log; do \
        echo "$f : brk=$(grep -c '^\[brk\] architectural BRK' "$f")"; done
    <path>/ff3_save02-s1/stderr.log : brk=0
    <path>/ff3_save02-s2/stderr.log : brk=0
    <path>/ff3_save03-s2/stderr.log : brk=0
    <path>/ff3_save03-s3/stderr.log : brk=0
    <path>/ff3_save04-s3/stderr.log : brk=0
    <path>/ff3_save05-s1/stderr.log : brk=0
    <path>/ff3_save06-s1/stderr.log : brk=0
    <path>/ff3_save06-s2/stderr.log : brk=0
    $ grep -a interp-stats <path>/run/ff3_save03-s2/run.log
    interp-stats exit f=20000 insns=4 cycles=8 of 916986892 (0.0000% interpreted)

    # (e) no runtime line "architectural BRK at $XX:XXXX" exists anywhere under vout
    $ grep -rEa "architectural BRK at \$[0-9A-Fa-f]{2}:[0-9A-Fa-f]{4}" \
        <build-run-dir>/ ; echo exit=$?
    exit=1

## Mechanism (why the confusion is possible at all)

`external/snesrecomp/runner/src/snes/interp816.c:1033` `case 0x00` (brk imp) prints
`[brk] architectural BRK ...` (via the string above) when the EMULATED guest actually
executes a BRK. In the ROMHACK runs this fires for real, e.g.
`[brk] architectural BRK at $C1:4E71 (m=1 x=1 e=0 sp=$15AE)` (docs 82/83). That real
event has the wrong-width signature: the bytes C0 40 00 D0 F4 are `CPX #$0040`
(3 bytes, X=0) + BNE, but at X=1 they decode as `CPX #$40` (2 bytes), so PC lands on
the immediate's high byte $00 = BRK. In the ORIGINAL game no such thing happens - the
count is 0, and what grep sees is only the embedded message.

## Confidence

High. Rests on direct measurement: the single match is a format string; the 8 original
legs report brk=0; interpreted count is insns=4; zero formatted BRK events exist
anywhere under vout. The alternative (a deliberate BRK) is ruled out because no event
fires to examine.
