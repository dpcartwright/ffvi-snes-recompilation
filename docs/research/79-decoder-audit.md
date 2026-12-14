# 79. Decoder audit: the shipped 65816 decoder is correct, and `empty_decode` is an address-window artifact

Date 2026-12-13. Author: DecoderAudit (<host-name> lane). Host for all measurements: `<build-host>`
(`<build-host-name>`), tree `<tree>`. Repo copy of every audited source is
`<local-repo>`. Machine-readable twin of this file on <build-host>:
`<tree>/romhack-exp/decoder-audit/audit.md`.

## 0. Answers first

1. **Mismatch count over all 256 opcodes.** The shipped table has an entry for **every** opcode
   `0x00`-`0xFF` (no gaps, so no opcode can silently fail to decode). Compared against cc65/da65's
   `OpcTable_65816`: **248 exact matches, 8 differences — 0 of them an instruction-length error**.
   Of the 8: 1 is the BRK signature-byte convention (`$00`, where the shipped length 2 is what the
   hardware and this project's own runtime interpreter do, and cc65's 1 is an assembler convention),
   5 are pure naming of the same operand encoding (`$02`, `$42`, `$44`, `$54`, `$D4`), and 2 are
   mnemonic/mode modelling of the two long-jump forms (`$5C`, `$DC`) — see §4.
   Compared instead against **the shipped runtime interpreter** (`runner/src/snes/interp816.c`,
   LakeSnes core) by executing all 256 opcodes in all four M/X width states and counting fetched
   instruction bytes: **1024/1024 lengths agree, 0 differences**. Compared against the project's own
   disassembly authority for this exact ROM: **41,533/41,533 instruction records agree on length**.

2. **`0xF3` verdict: the shipped decoder does NOT have the SEP error, and never did.**
   `insn.rs:345` — `(0xF3, "SBC", StkIy, 2)` = `SBC ($dp,S),y`, which is what cc65 says
   (`$f3 sbc 2 OH_StackRelativeIndirectY`), what the Python twin says (`snes65816.py:424`
   `(0xF3,'SBC',STK_IY,2)`), and what the runtime executes (`interp816.c:2584 case 0xf3: // sbc isy`).
   `SEP` is `0xE2` in the shipped table too (`insn.rs:373`). The `0xF3`-as-`SEP` bug was only ever in
   the doc-77 ad-hoc walk. Every copy of `insn.rs` on both machines — 30 on <build-host>, 31 in the repo,
   including every build tree that produced a measurement binary — is byte-identical
   (md5 `340d877774a7f27123f64c35d38ec66a`), so no experiment ever ran a different table.
   *Erratum for doc 77:* its correction note says "0xF3 is SBC #imm". The opcode is right and the
   mode is not: `$F3` is `SBC ($dp,S),y` (stack-relative indirect indexed), not immediate.

3. **Byte-level answer for the empty-decode callees: no byte is ever fetched, so there is no
   terminator to mis-decode.** All 132 `empty_decode` nodes sit at an address **below `$8000` in a
   WRAM-shadow bank** (`$00/$01/$03/$21/$2E/$80/$81/$83/$AE`). For those the ROM-window test
   `is_rom_address(HiRom, bank, addr)` (`rom.rs:177-191`: `(bank & 0x7F) >= 0x40 || addr >= 0x8000`)
   is false, `try_rom_offset` (`decoder.rs:341-355`) returns `None`, the walk `continue`s at the entry
   seed (`decoder.rs:1102-1105`) and the graph stays empty — which is exactly what `analyze.rs:874`
   turns into `empty_decode` + `structural_poison`. Disassembling the image bytes at the linear offset
   anyway: **0 of the 54 `$03/$83` callees start with a terminator**; they start with `TAX`, `LDA`,
   `JSR`, `PHA`, `LDX`… and across all 132 only 3 (all `$00` = BRK, in bank `$21`) do. The decisive
   control, run today with the committed analyzer binary: the **same ROM file, same file offset
   `0x31174`, same entry state M1X0** declared under bank `$03` yields `ic=0 / empty_decode`, and
   declared under bank `$43` or `$C3` yields `ic=14 / aot_eligible`.
   **Verdict: no decoder bug explains `empty_decode`; the obstacle is the HiROM address-window /
   mirror policy — those callees are WRAM-shadow aliases, and the rung has no reloc region
   (`ram_routine`) that says where their runtime bytes come from.** Doc 78 §4c's mechanism sentence
   ("the byte after the entry is a structural terminator in this analyzer's grammar") is refuted, twice
   over — see §6.3.

## 1. What the shipped decoder is (exact file and function)

| Role | File | Function / line |
|---|---|---|
| Opcode table (mnemonic + addressing mode + length) | `external/snesrecomp/recompiler-rs/src/insn.rs` | `build_opcode_table()` at `insn.rs:212`, cached by `opcode_table()` at `insn.rs:207`; rows are the `fixed: &[(u8, &str, Mode, u8)]` array plus the two width-dependent arrays `m_dep` / `x_dep` |
| Single-instruction decode | same file | `decode_insn()` at `insn.rs:512`; length comes from `LenSpec::{Fixed, MDep, XDep}` (`insn.rs` `enum LenSpec`), operand from the `Mode` match |
| Addressing-mode vocabulary (22 modes) | same file | `pub enum Mode` + `Mode::index()` (asserted to be exactly `0..=21`) + `Mode::as_str()` |
| Terminator set ("no fall-through successor") | `external/snesrecomp/recompiler-rs/src/decoder.rs` | `is_terminator()` at `decoder.rs:27` = `RTS \| RTL \| RTI \| STP \| WAI \| BRK` |
| M/X width propagation for REP/SEP/PHP/PLP | same file | `post_state()` at `decoder.rs:293` — REP clears bit `0x20`(M)/`0x10`(X), SEP sets them, PHP/PLP push/pop the (m,x) pair |
| Byte fetch gate (the thing that actually makes a node empty) | same file + `rom.rs` | `decoder.rs:1087-1105` (address-range gate, `try_rom_offset`, `offset >= rom.len()`) → `rom.rs:177-191 is_rom_address()` |
| `empty_decode` reason | `external/snesrecomp/recompiler-rs/src/bin/analyze.rs` | `analyze.rs:874-876` — `if graph.is_empty() { "empty_decode", "structural_poison" }` |
| Python twin used by the emitter and the analysis tools | `external/snesrecomp/recompiler/snes65816.py` | `_build_opcode_table()` at `snes65816.py:375`, `decode_insn()` at `:500` |

There is **no second opcode table** in the shipped pipeline: `v2/codegen.py` only consumes
`decode_insn`, and the analyzer binary is built from the `insn.rs` above (md5 verified in §2).

An unknown opcode can never produce an empty node anyway: `decoder.rs:1115` is

```rust
let mut insn = decode_insn(rom, offset, pc, bank, key.m, key.x)
    .unwrap_or_else(|| panic!("v2 decoder: unknown opcode at ${bank:02X}:{pc:04X}"));
```

so a gap in the table aborts the run with a named PC. The t11 runs completed; therefore no empty node
came from an undecodable opcode. (And the table has no gaps: `dec_m11.tsv` below shows 256/256
non-`<NONE>` rows.)

## 2. Ground truth, and where it came from

The repo carries **no** independent 65816 opcode table (checked: `grep -rl` for opcode-shaped tables
across `*.py/*.json/*.c/*.h/*.md` only finds the Python twin, the authority JSONs and unrelated
third-party data), so the reference was fetched — and three witnesses were used:

1. **cc65 / da65 `OpcTable_65816`** (the disassembler of the CA65 toolchain named in the brief) —
   fetched:
   ```
   $ curl -s -o ref/opc65816.c https://raw.githubusercontent.com/cc65/cc65/master/src/da65/opc65816.c
   $ md5sum ref/opc65816.c
   28098fcb9450e82c521dcc696b74cb11  ref/opc65816.c
     rows: 256
   ```
   Table shape (`{ "mnem", bytes, flags, handler }`, no `OH_Illegal` and no `nullptr` row → the 65816
   has no undefined opcode byte; `flSizeChanges` marks exactly the 12 width-dependent immediates).
2. **The runtime interpreter the recomp actually executes** — `external/snesrecomp/runner/src/snes/interp816.c`
   (vendored from LakeSnes, MIT; independent lineage). Behaviour beats a table here: it is what the
   guest sees. Driven by a probe that executes one instruction per opcode per width state and counts
   the instruction bytes fetched from the code window (source: `decoder-audit/probe.c`).
3. **The project's own disassembly authority for this ROM** — `authority/snes_advance_v1.7.authority.json`,
   `rom_sha256 3c128e41751686d2…` (matches the rung's `romhack-1.7.sfc`), 41,533 records of
   `{pc24, bytes, source}` whose encodings came out of the assembler.

ROM and binary provenance, verbatim on <build-host>:

```
$ date -Is; hostname
2026-12-13T00:19:35+00:00
<build-host-name>
$ sha256sum <tree>/romhack-1.7.sfc
3c128e41751686d25d3199eae24a1f8179169a9910e18eeab6339e915c88017f  <tree>/romhack-1.7.sfc
$ stat -c '%s bytes  %n' romhack-1.7.sfc
4194304 bytes  romhack-1.7.sfc
$ xxd -s 0xFFC0 -l 32 romhack-1.7.sfc
0000ffc0: 4649 4e41 4c20 4641 4e54 4153 5920 3320  FINAL FANTASY 3
0000ffd0: 2020 2020 2031 020c 0301 3301 6bd0 942f       1....3.k../
$ xxd -s 0x7FD5 -l 2 -e romhack-1.7.sfc
00007fd5:     0590
```

`$FFD5 = 0x31` → low nibble 1 = HiROM, and the SA-1 test in `rom.rs:76-89` (`data[0x7fd5] == 0x23`)
fails, so `detect_rom_mapping` returns `HiRom` — the mapping whose ROM window is
`(bank & 0x7F) >= 0x40 || addr >= 0x8000`. Note this is not a fragile dependency: **all four** mappings
in `rom.rs:177-191` (LoRom, HiRom, Sa1, Sdd1ExLoRom) reject `$03:$1174`, so the empty-decode result
does not turn on the mapping guess.

The audited table is the table in the binary that produced every t11 measurement:

```
$ md5sum <tree>/external/snesrecomp/recompiler-rs/src/insn.rs
340d877774a7f27123f64c35d38ec66a  <tree>/external/snesrecomp/recompiler-rs/src/insn.rs
$ ls -la <tree>/romhack-exp/bin/snesrecomp-analyze
-rwxr-xr-x 1 root root 1782888 Dec 12 09:59 <tree>/romhack-exp/bin/snesrecomp-analyze
$ find /root -name insn.rs -path '*recompiler-rs*' | while read f; do md5sum $f; done | awk '{print $1}' | sort -u
340d877774a7f27123f64c35d38ec66a
```

(30 files on <build-host>, 31 in the repo — one distinct digest each:)

## 3. Method, verbatim

`insn.rs` has no `crate::` references, so it compiles standalone; that is how the table was dumped
without touching any tree:

```
$ cp <local-repo>/external/snesrecomp/recompiler-rs/src/insn.rs rust/insn.rs
$ rustc --edition 2021 -O rust/dump.rs -o rust/dump        # dump.rs: mod insn; loops 0x00..=0xFF
$ for mx in "1 1" "0 1" "1 0" "0 0"; do ./dump $mx > dec_m$(echo $mx | tr -d ' ').tsv; done
$ awk -F'\t' '$2=="<NONE>"' dec_m11.tsv | wc -l
0
```

Behavioural probe against the runtime core (out-of-tree build, repo sources read-only):

```
$ gcc -O1 -w -I .../runner/src/snes behav/probe.c .../runner/src/snes/interp816.c .../runner/src/snes/interp_watch.c -o behav/probe
$ ./behav/probe > behav/core_len.tsv        # 1024 rows = 256 opcodes x 4 width states
$ python3 behav/compare_behav.py
opcode x width states compared: 1024 (256 x 4)
shipped-length vs runtime-fetched-bytes differences: 0
```

And the third witness, the ROM's own authority records (repo-local):

```
$ python3 - <<'EOF'      # every record: len(bytes) == cc65 length for its opcode
authority records: 41533 length agreement with the cc65 table: 41533 disagreeing: 0
distinct opcodes actually used as instruction starts: 182
  $5C used 7 times   $DC used 0 times   $F3 used 0 times   $42 used 0 times
  $E2 used 822 times $C2 used 829 times $22 used 58 times  $7C used 24 times
EOF
```

Width conventions used throughout (they matter for the 12 `flSizeChanges` opcodes): the decoder's
`m` is the architectural **M** flag (bit 5 of P): `m=1` → 8-bit accumulator → 2-byte immediate;
`m=0` → 16-bit → 3 bytes. `x` is the **X** flag (bit 4) the same way. That matches
`post_state()` (`SEP #$20` sets M, `REP #$20` clears it) and matches cc65's `atMem16`/`atIdx16`
handling in `handler.c:312-330`. (For the record: doc 77's parenthetical "M1X1 ⇒ 16-bit" is the
inverse of this convention.)


## 4. The eight differences, each with severity

Legend — **decode-relevant** would mean a length difference (it desynchronises the byte stream);
**analysis-relevant** means a consumer of `Insn{mnem, mode}` can behave differently; **cosmetic**
means only the printed form changes.

| # | op | cc65 | shipped | classification | evidence / effect |
|---|---|---|---|---|---|
| 1 | `$00` | `brk`, 1 byte, `OH_Implicit` | `BRK`, 2 bytes, `imm` (`insn.rs:374`) | **convention — shipped is the architecturally right one here** | The 65816 (and the 6502) skip the byte after `BRK`: the runtime core says so in words — `interp816.c:1067` *"BRK is a two-byte instruction. The signature byte is fetched before the return address is stacked"* — and the probe measures 2 fetched bytes in every width state. cc65 models the assembled 1-byte form. Inert either way: `is_terminator("BRK")`, so there is no fall-through edge whose start PC could shift. |
| 2 | `$02` | `cop`, 2, `OH_Implicit` | `COP`, 2, `imm` (`insn.rs:375`) | cosmetic | Same length; the operand is the COP signature byte, which `imm` reads and ignores. Runtime `case 0x02: // cop imm(s)` fetches exactly one operand byte. `COP` is not a terminator and its 2-byte length is what keeps the stream aligned — shipped is right. |
| 3 | `$42` | `wdm`, 2, `OH_Implicit` | `WDM`, 2, `imm` (`insn.rs:376`) | cosmetic | Length agrees (2), runtime agrees (`interp816.c:1484 case 0x42: // wdm imm(s)` + one operand read). Shipped reads the filler byte as `operand`, which nothing consumes. **WDM would have been a live hazard if the length had been 3** (a 1-byte over-read that shifts everything after it), but `$42` appears 0 times as an instruction start in this ROM's 41,533 authority records. |
| 4 | `$44` | `mvp`, 3, `OH_BlockMove65816` | `MVP`, 3, `imm` | cosmetic | Same 3 bytes; cc65 has a dedicated printer for the two direct-page operands. |
| 5 | `$54` | `mvn`, 3, `OH_BlockMove65816` | `MVN`, 3, `imm` | cosmetic | as above. |
| 6 | `$D4` | `pei`, 2, `OH_DirectIndirect` | `PEI`, 2, `dp` (`insn.rs:371`) | cosmetic | Same single operand byte (the direct-page address whose word is pushed); only the printed form differs. |
| 7 | `$5C` | `jml`, 4, `OH_AbsoluteLong` | `JMP`, 4, `long` (`insn.rs:466`) | **analysis-relevant, mitigated** | The operand model is right (24-bit target, bank from the operand — the probe confirms `k=78 pc=1234`), and the function decoder knows it: `decoder.rs:1188` treats `mnem == "JMP" && length == 4` as the long-jump form. But `decoder.rs:2937` has `matches!(ins.mnem, … \| "JML" \| "STP")` and **no table row can ever produce `JML`** — that arm is dead. Used 7 times in this ROM's authority records. |
| 8 | `$DC` | `jml`, 3, `OH_AbsoluteIndirect` (`jml ($abcd)` = long indirect: a **24-bit** pointer, DB-sourced, sets PB) | `JMP`, 3, `Indir` = `(abs)` (`insn.rs:442`) | **analysis-relevant, not currently live** | Length 3 matches (probe: `bytes fetched: 3`), so no desync. But the *pointer model* is wrong: `(abs)` is a 16-bit same-bank pointer, `[abs]` is a 24-bit pointer whose third byte is the target bank. `decoder.rs:1313` and `:1599` resolve `mnem == "JMP" && (mode == Indir || IndirX)` as a 16-bit pointer table in the current bank, so a guest `JML [abs]` would get a same-bank target built from 2 of the 3 pointer bytes — a wrong edge, not a missing one. `$DC` appears **0 times** in this ROM's 41,533 authority records, so nothing measured here is affected; it is a latent defect for any ROM/hack that uses the form. |

Nothing else differs. In particular:

* **`$F3`**: `SBC ($dp,S),y`, 2 bytes — matches cc65, the Python twin, and the runtime (`case 0xf3: // sbc isy`). Used 0 times in the authority records, and irrelevant to the empty-decode population either way.
* **`$E2` = `SEP #imm8`, `$C2` = `REP #imm8`**, both 2 bytes, with `post_state()` clearing/setting exactly bits `0x20`/`0x10` — correct, and used 822 / 829 times respectively in this ROM.
* The 12 width-dependent immediates (`$09 $29 $49 $69 $89 $A9 $C9 $E9` M-dependent; `$A0 $A2 $C0 $E0` X-dependent) are the same 12 cc65 marks `flSizeChanges`, and they flip 2↔3 in the correct direction in both flags (rows in §5).
* `RTS/RTL/RTI/STP/WAI` (1 byte) and `BRK` behave as terminators; `JMP/JML/BRA/BRL` and `JSR/JSL` are handled as jump/call edges (`decoder.rs:853`, `:871`, `:888`), so the terminator set is complete: the only 65816 instructions with no sequential successor are those.

## 5. Full 256-row comparison

`ref` = cc65 `OpcTable_65816` (mnemonic, byte length, addressing handler). `shipped` = the output of
`decode_insn()` for the same opcode, dumped from `insn.rs` itself. `core fetch` = instruction bytes
actually fetched by `interp816.c`; shown per width state where the length varies with M/X.

| op | cc65 (da65) | len | handler | shipped mnem | shipped len | shipped mode | core fetch | verdict |
|---|---|---|---|---|---|---|---|---|
| $00 | brk | 1 | OH_Implicit | BRK | 2 | imm | 2 | len: cc65 1 / shipped 2 (BRK signature byte; runtime fetches 2) |
| $01 | ora | 2 | OH_DirectXIndirect | ORA | 2 | (dp,x) | 2 | match |
| $02 | cop | 2 | OH_Implicit | COP | 2 | imm | 2 | mode naming (cc65 imp, shipped imm); len 2 both ways |
| $03 | ora | 2 | OH_StackRelative | ORA | 2 | stk | 2 | match |
| $04 | tsb | 2 | OH_Direct | TSB | 2 | dp | 2 | match |
| $05 | ora | 2 | OH_Direct | ORA | 2 | dp | 2 | match |
| $06 | asl | 2 | OH_Direct | ASL | 2 | dp | 2 | match |
| $07 | ora | 2 | OH_DirectIndirectLong | ORA | 2 | [dp] | 2 | match |
| $08 | php | 1 | OH_Implicit | PHP | 1 | imp | 1 | match |
| $09 | ora | 2 | OH_Immediate65816M | ORA | 2/3(M) | imm | M1X1=2 M0X1=3 M1X0=2 M0X0=3 | match |
| $0A | asl | 1 | OH_Accumulator | ASL | 1 | acc | 1 | match |
| $0B | phd | 1 | OH_Implicit | PHD | 1 | imp | 1 | match |
| $0C | tsb | 3 | OH_Absolute | TSB | 3 | abs | 3 | match |
| $0D | ora | 3 | OH_Absolute | ORA | 3 | abs | 3 | match |
| $0E | asl | 3 | OH_Absolute | ASL | 3 | abs | 3 | match |
| $0F | ora | 4 | OH_AbsoluteLong | ORA | 4 | long | 4 | match |
| $10 | bpl | 2 | OH_Relative | BPL | 2 | rel | 2 | match |
| $11 | ora | 2 | OH_DirectIndirectY | ORA | 2 | (dp),y | 2 | match |
| $12 | ora | 2 | OH_DirectIndirect | ORA | 2 | (dp) | 2 | match |
| $13 | ora | 2 | OH_StackRelativeIndirectY | ORA | 2 | (stk,S),Y | 2 | match |
| $14 | trb | 2 | OH_Direct | TRB | 2 | dp | 2 | match |
| $15 | ora | 2 | OH_DirectX | ORA | 2 | dp,x | 2 | match |
| $16 | asl | 2 | OH_DirectX | ASL | 2 | dp,x | 2 | match |
| $17 | ora | 2 | OH_DirectIndirectLongY | ORA | 2 | [dp],y | 2 | match |
| $18 | clc | 1 | OH_Implicit | CLC | 1 | imp | 1 | match |
| $19 | ora | 3 | OH_AbsoluteY | ORA | 3 | abs,y | 3 | match |
| $1A | inc | 1 | OH_Accumulator | INC | 1 | acc | 1 | match |
| $1B | tcs | 1 | OH_Implicit | TCS | 1 | imp | 1 | match |
| $1C | trb | 3 | OH_Absolute | TRB | 3 | abs | 3 | match |
| $1D | ora | 3 | OH_AbsoluteX | ORA | 3 | abs,x | 3 | match |
| $1E | asl | 3 | OH_AbsoluteX | ASL | 3 | abs,x | 3 | match |
| $1F | ora | 4 | OH_AbsoluteLongX | ORA | 4 | long,x | 4 | match |
| $20 | jsr | 3 | OH_JsrAbsolute | JSR | 3 | abs | 3 | match |
| $21 | and | 2 | OH_DirectXIndirect | AND | 2 | (dp,x) | 2 | match |
| $22 | jsl | 4 | OH_AbsoluteLong | JSL | 4 | long | 4 | match |
| $23 | and | 2 | OH_StackRelative | AND | 2 | stk | 2 | match |
| $24 | bit | 2 | OH_Direct | BIT | 2 | dp | 2 | match |
| $25 | and | 2 | OH_Direct | AND | 2 | dp | 2 | match |
| $26 | rol | 2 | OH_Direct | ROL | 2 | dp | 2 | match |
| $27 | and | 2 | OH_DirectIndirectLong | AND | 2 | [dp] | 2 | match |
| $28 | plp | 1 | OH_Implicit | PLP | 1 | imp | 1 | match |
| $29 | and | 2 | OH_Immediate65816M | AND | 2/3(M) | imm | M1X1=2 M0X1=3 M1X0=2 M0X0=3 | match |
| $2A | rol | 1 | OH_Accumulator | ROL | 1 | acc | 1 | match |
| $2B | pld | 1 | OH_Implicit | PLD | 1 | imp | 1 | match |
| $2C | bit | 3 | OH_Absolute | BIT | 3 | abs | 3 | match |
| $2D | and | 3 | OH_Absolute | AND | 3 | abs | 3 | match |
| $2E | rol | 3 | OH_Absolute | ROL | 3 | abs | 3 | match |
| $2F | and | 4 | OH_AbsoluteLong | AND | 4 | long | 4 | match |
| $30 | bmi | 2 | OH_Relative | BMI | 2 | rel | 2 | match |
| $31 | and | 2 | OH_DirectIndirectY | AND | 2 | (dp),y | 2 | match |
| $32 | and | 2 | OH_DirectIndirect | AND | 2 | (dp) | 2 | match |
| $33 | and | 2 | OH_StackRelativeIndirectY | AND | 2 | (stk,S),Y | 2 | match |
| $34 | bit | 2 | OH_DirectX | BIT | 2 | dp,x | 2 | match |
| $35 | and | 2 | OH_DirectX | AND | 2 | dp,x | 2 | match |
| $36 | rol | 2 | OH_DirectX | ROL | 2 | dp,x | 2 | match |
| $37 | and | 2 | OH_DirectIndirectLongY | AND | 2 | [dp],y | 2 | match |
| $38 | sec | 1 | OH_Implicit | SEC | 1 | imp | 1 | match |
| $39 | and | 3 | OH_AbsoluteY | AND | 3 | abs,y | 3 | match |
| $3A | dec | 1 | OH_Accumulator | DEC | 1 | acc | 1 | match |
| $3B | tsc | 1 | OH_Implicit | TSC | 1 | imp | 1 | match |
| $3C | bit | 3 | OH_AbsoluteX | BIT | 3 | abs,x | 3 | match |
| $3D | and | 3 | OH_AbsoluteX | AND | 3 | abs,x | 3 | match |
| $3E | rol | 3 | OH_AbsoluteX | ROL | 3 | abs,x | 3 | match |
| $3F | and | 4 | OH_AbsoluteLongX | AND | 4 | long,x | 4 | match |
| $40 | rti | 1 | OH_Rts | RTI | 1 | imp | 1 | match |
| $41 | eor | 2 | OH_DirectXIndirect | EOR | 2 | (dp,x) | 2 | match |
| $42 | wdm | 2 | OH_Implicit | WDM | 2 | imm | 2 | mode naming (cc65 imp, shipped imm reads the filler byte); len 2 both ways, runtime fetches 2 |
| $43 | eor | 2 | OH_StackRelative | EOR | 2 | stk | 2 | match |
| $44 | mvp | 3 | OH_BlockMove65816 | MVP | 3 | imm | 3 | mode naming (cc65 block-move, shipped imm); len 3 both ways |
| $45 | eor | 2 | OH_Direct | EOR | 2 | dp | 2 | match |
| $46 | lsr | 2 | OH_Direct | LSR | 2 | dp | 2 | match |
| $47 | eor | 2 | OH_DirectIndirectLong | EOR | 2 | [dp] | 2 | match |
| $48 | pha | 1 | OH_Implicit | PHA | 1 | imp | 1 | match |
| $49 | eor | 2 | OH_Immediate65816M | EOR | 2/3(M) | imm | M1X1=2 M0X1=3 M1X0=2 M0X0=3 | match |
| $4A | lsr | 1 | OH_Accumulator | LSR | 1 | acc | 1 | match |
| $4B | phk | 1 | OH_Implicit | PHK | 1 | imp | 1 | match |
| $4C | jmp | 3 | OH_JmpAbsolute | JMP | 3 | abs | 3 | match |
| $4D | eor | 3 | OH_Absolute | EOR | 3 | abs | 3 | match |
| $4E | lsr | 3 | OH_Absolute | LSR | 3 | abs | 3 | match |
| $4F | eor | 4 | OH_AbsoluteLong | EOR | 4 | long | 4 | match |
| $50 | bvc | 2 | OH_Relative | BVC | 2 | rel | 2 | match |
| $51 | eor | 2 | OH_DirectIndirectY | EOR | 2 | (dp),y | 2 | match |
| $52 | eor | 2 | OH_DirectIndirect | EOR | 2 | (dp) | 2 | match |
| $53 | eor | 2 | OH_StackRelativeIndirectY | EOR | 2 | (stk,S),Y | 2 | match |
| $54 | mvn | 3 | OH_BlockMove65816 | MVN | 3 | imm | 3 | mode naming (cc65 block-move, shipped imm); len 3 both ways |
| $55 | eor | 2 | OH_DirectX | EOR | 2 | dp,x | 2 | match |
| $56 | lsr | 2 | OH_DirectX | LSR | 2 | dp,x | 2 | match |
| $57 | eor | 2 | OH_DirectIndirectLongY | EOR | 2 | [dp],y | 2 | match |
| $58 | cli | 1 | OH_Implicit | CLI | 1 | imp | 1 | match |
| $59 | eor | 3 | OH_AbsoluteY | EOR | 3 | abs,y | 3 | match |
| $5A | phy | 1 | OH_Implicit | PHY | 1 | imp | 1 | match |
| $5B | tcd | 1 | OH_Implicit | TCD | 1 | imp | 1 | match |
| $5C | jml | 4 | OH_AbsoluteLong | JMP | 4 | long | 4 | mnem: cc65 `jml`, shipped `JMP`+long(4) - equivalent for control flow |
| $5D | eor | 3 | OH_AbsoluteX | EOR | 3 | abs,x | 3 | match |
| $5E | lsr | 3 | OH_AbsoluteX | LSR | 3 | abs,x | 3 | match |
| $5F | eor | 4 | OH_AbsoluteLongX | EOR | 4 | long,x | 4 | match |
| $60 | rts | 1 | OH_Rts | RTS | 1 | imp | 1 | match |
| $61 | adc | 2 | OH_DirectXIndirect | ADC | 2 | (dp,x) | 2 | match |
| $62 | per | 3 | OH_RelativeLong | PER | 3 | rel16 | 3 | match |
| $63 | adc | 2 | OH_StackRelative | ADC | 2 | stk | 2 | match |
| $64 | stz | 2 | OH_Direct | STZ | 2 | dp | 2 | match |
| $65 | adc | 2 | OH_Direct | ADC | 2 | dp | 2 | match |
| $66 | ror | 2 | OH_Direct | ROR | 2 | dp | 2 | match |
| $67 | adc | 2 | OH_DirectIndirectLong | ADC | 2 | [dp] | 2 | match |
| $68 | pla | 1 | OH_Implicit | PLA | 1 | imp | 1 | match |
| $69 | adc | 2 | OH_Immediate65816M | ADC | 2/3(M) | imm | M1X1=2 M0X1=3 M1X0=2 M0X0=3 | match |
| $6A | ror | 1 | OH_Accumulator | ROR | 1 | acc | 1 | match |
| $6B | rtl | 1 | OH_Implicit | RTL | 1 | imp | 1 | match |
| $6C | jmp | 3 | OH_JmpAbsoluteIndirect | JMP | 3 | (abs) | 3 | match |
| $6D | adc | 3 | OH_Absolute | ADC | 3 | abs | 3 | match |
| $6E | ror | 3 | OH_Absolute | ROR | 3 | abs | 3 | match |
| $6F | adc | 4 | OH_AbsoluteLong | ADC | 4 | long | 4 | match |
| $70 | bvs | 2 | OH_Relative | BVS | 2 | rel | 2 | match |
| $71 | adc | 2 | OH_DirectIndirectY | ADC | 2 | (dp),y | 2 | match |
| $72 | adc | 2 | OH_DirectIndirect | ADC | 2 | (dp) | 2 | match |
| $73 | adc | 2 | OH_StackRelativeIndirectY | ADC | 2 | (stk,S),Y | 2 | match |
| $74 | stz | 2 | OH_DirectX | STZ | 2 | dp,x | 2 | match |
| $75 | adc | 2 | OH_DirectX | ADC | 2 | dp,x | 2 | match |
| $76 | ror | 2 | OH_DirectX | ROR | 2 | dp,x | 2 | match |
| $77 | adc | 2 | OH_DirectIndirectLongY | ADC | 2 | [dp],y | 2 | match |
| $78 | sei | 1 | OH_Implicit | SEI | 1 | imp | 1 | match |
| $79 | adc | 3 | OH_AbsoluteY | ADC | 3 | abs,y | 3 | match |
| $7A | ply | 1 | OH_Implicit | PLY | 1 | imp | 1 | match |
| $7B | tdc | 1 | OH_Implicit | TDC | 1 | imp | 1 | match |
| $7C | jmp | 3 | OH_AbsoluteXIndirect | JMP | 3 | (abs,x) | 3 | match |
| $7D | adc | 3 | OH_AbsoluteX | ADC | 3 | abs,x | 3 | match |
| $7E | ror | 3 | OH_AbsoluteX | ROR | 3 | abs,x | 3 | match |
| $7F | adc | 4 | OH_AbsoluteLongX | ADC | 4 | long,x | 4 | match |
| $80 | bra | 2 | OH_Relative | BRA | 2 | rel | 2 | match |
| $81 | sta | 2 | OH_DirectXIndirect | STA | 2 | (dp,x) | 2 | match |
| $82 | brl | 3 | OH_RelativeLong | BRL | 3 | rel16 | 3 | match |
| $83 | sta | 2 | OH_StackRelative | STA | 2 | stk | 2 | match |
| $84 | sty | 2 | OH_Direct | STY | 2 | dp | 2 | match |
| $85 | sta | 2 | OH_Direct | STA | 2 | dp | 2 | match |
| $86 | stx | 2 | OH_Direct | STX | 2 | dp | 2 | match |
| $87 | sta | 2 | OH_DirectIndirectLong | STA | 2 | [dp] | 2 | match |
| $88 | dey | 1 | OH_Implicit | DEY | 1 | imp | 1 | match |
| $89 | bit | 2 | OH_Immediate65816M | BIT | 2/3(M) | imm | M1X1=2 M0X1=3 M1X0=2 M0X0=3 | match |
| $8A | txa | 1 | OH_Implicit | TXA | 1 | imp | 1 | match |
| $8B | phb | 1 | OH_Implicit | PHB | 1 | imp | 1 | match |
| $8C | sty | 3 | OH_Absolute | STY | 3 | abs | 3 | match |
| $8D | sta | 3 | OH_Absolute | STA | 3 | abs | 3 | match |
| $8E | stx | 3 | OH_Absolute | STX | 3 | abs | 3 | match |
| $8F | sta | 4 | OH_AbsoluteLong | STA | 4 | long | 4 | match |
| $90 | bcc | 2 | OH_Relative | BCC | 2 | rel | 2 | match |
| $91 | sta | 2 | OH_DirectIndirectY | STA | 2 | (dp),y | 2 | match |
| $92 | sta | 2 | OH_DirectIndirect | STA | 2 | (dp) | 2 | match |
| $93 | sta | 2 | OH_StackRelativeIndirectY | STA | 2 | (stk,S),Y | 2 | match |
| $94 | sty | 2 | OH_DirectX | STY | 2 | dp,x | 2 | match |
| $95 | sta | 2 | OH_DirectX | STA | 2 | dp,x | 2 | match |
| $96 | stx | 2 | OH_DirectY | STX | 2 | dp,y | 2 | match |
| $97 | sta | 2 | OH_DirectIndirectLongY | STA | 2 | [dp],y | 2 | match |
| $98 | tya | 1 | OH_Implicit | TYA | 1 | imp | 1 | match |
| $99 | sta | 3 | OH_AbsoluteY | STA | 3 | abs,y | 3 | match |
| $9A | txs | 1 | OH_Implicit | TXS | 1 | imp | 1 | match |
| $9B | txy | 1 | OH_Implicit | TXY | 1 | imp | 1 | match |
| $9C | stz | 3 | OH_Absolute | STZ | 3 | abs | 3 | match |
| $9D | sta | 3 | OH_AbsoluteX | STA | 3 | abs,x | 3 | match |
| $9E | stz | 3 | OH_AbsoluteX | STZ | 3 | abs,x | 3 | match |
| $9F | sta | 4 | OH_AbsoluteLongX | STA | 4 | long,x | 4 | match |
| $A0 | ldy | 2 | OH_Immediate65816X | LDY | 2/3(X) | imm | M1X1=2 M0X1=2 M1X0=3 M0X0=3 | match |
| $A1 | lda | 2 | OH_DirectXIndirect | LDA | 2 | (dp,x) | 2 | match |
| $A2 | ldx | 2 | OH_Immediate65816X | LDX | 2/3(X) | imm | M1X1=2 M0X1=2 M1X0=3 M0X0=3 | match |
| $A3 | lda | 2 | OH_StackRelative | LDA | 2 | stk | 2 | match |
| $A4 | ldy | 2 | OH_Direct | LDY | 2 | dp | 2 | match |
| $A5 | lda | 2 | OH_Direct | LDA | 2 | dp | 2 | match |
| $A6 | ldx | 2 | OH_Direct | LDX | 2 | dp | 2 | match |
| $A7 | lda | 2 | OH_DirectIndirectLong | LDA | 2 | [dp] | 2 | match |
| $A8 | tay | 1 | OH_Implicit | TAY | 1 | imp | 1 | match |
| $A9 | lda | 2 | OH_Immediate65816M | LDA | 2/3(M) | imm | M1X1=2 M0X1=3 M1X0=2 M0X0=3 | match |
| $AA | tax | 1 | OH_Implicit | TAX | 1 | imp | 1 | match |
| $AB | plb | 1 | OH_Implicit | PLB | 1 | imp | 1 | match |
| $AC | ldy | 3 | OH_Absolute | LDY | 3 | abs | 3 | match |
| $AD | lda | 3 | OH_Absolute | LDA | 3 | abs | 3 | match |
| $AE | ldx | 3 | OH_Absolute | LDX | 3 | abs | 3 | match |
| $AF | lda | 4 | OH_AbsoluteLong | LDA | 4 | long | 4 | match |
| $B0 | bcs | 2 | OH_Relative | BCS | 2 | rel | 2 | match |
| $B1 | lda | 2 | OH_DirectIndirectY | LDA | 2 | (dp),y | 2 | match |
| $B2 | lda | 2 | OH_DirectIndirect | LDA | 2 | (dp) | 2 | match |
| $B3 | lda | 2 | OH_StackRelativeIndirectY | LDA | 2 | (stk,S),Y | 2 | match |
| $B4 | ldy | 2 | OH_DirectX | LDY | 2 | dp,x | 2 | match |
| $B5 | lda | 2 | OH_DirectX | LDA | 2 | dp,x | 2 | match |
| $B6 | ldx | 2 | OH_DirectY | LDX | 2 | dp,y | 2 | match |
| $B7 | lda | 2 | OH_DirectIndirectLongY | LDA | 2 | [dp],y | 2 | match |
| $B8 | clv | 1 | OH_Implicit | CLV | 1 | imp | 1 | match |
| $B9 | lda | 3 | OH_AbsoluteY | LDA | 3 | abs,y | 3 | match |
| $BA | tsx | 1 | OH_Implicit | TSX | 1 | imp | 1 | match |
| $BB | tyx | 1 | OH_Implicit | TYX | 1 | imp | 1 | match |
| $BC | ldy | 3 | OH_AbsoluteX | LDY | 3 | abs,x | 3 | match |
| $BD | lda | 3 | OH_AbsoluteX | LDA | 3 | abs,x | 3 | match |
| $BE | ldx | 3 | OH_AbsoluteY | LDX | 3 | abs,y | 3 | match |
| $BF | lda | 4 | OH_AbsoluteLongX | LDA | 4 | long,x | 4 | match |
| $C0 | cpy | 2 | OH_Immediate65816X | CPY | 2/3(X) | imm | M1X1=2 M0X1=2 M1X0=3 M0X0=3 | match |
| $C1 | cmp | 2 | OH_DirectXIndirect | CMP | 2 | (dp,x) | 2 | match |
| $C2 | rep | 2 | OH_Immediate | REP | 2 | imm | 2 | match |
| $C3 | cmp | 2 | OH_StackRelative | CMP | 2 | stk | 2 | match |
| $C4 | cpy | 2 | OH_Direct | CPY | 2 | dp | 2 | match |
| $C5 | cmp | 2 | OH_Direct | CMP | 2 | dp | 2 | match |
| $C6 | dec | 2 | OH_Direct | DEC | 2 | dp | 2 | match |
| $C7 | cmp | 2 | OH_DirectIndirectLong | CMP | 2 | [dp] | 2 | match |
| $C8 | iny | 1 | OH_Implicit | INY | 1 | imp | 1 | match |
| $C9 | cmp | 2 | OH_Immediate65816M | CMP | 2/3(M) | imm | M1X1=2 M0X1=3 M1X0=2 M0X0=3 | match |
| $CA | dex | 1 | OH_Implicit | DEX | 1 | imp | 1 | match |
| $CB | wai | 1 | OH_Implicit | WAI | 1 | imp | 1 | match |
| $CC | cpy | 3 | OH_Absolute | CPY | 3 | abs | 3 | match |
| $CD | cmp | 3 | OH_Absolute | CMP | 3 | abs | 3 | match |
| $CE | dec | 3 | OH_Absolute | DEC | 3 | abs | 3 | match |
| $CF | cmp | 4 | OH_AbsoluteLong | CMP | 4 | long | 4 | match |
| $D0 | bne | 2 | OH_Relative | BNE | 2 | rel | 2 | match |
| $D1 | cmp | 2 | OH_DirectIndirectY | CMP | 2 | (dp),y | 2 | match |
| $D2 | cmp | 2 | OH_DirectIndirect | CMP | 2 | (dp) | 2 | match |
| $D3 | cmp | 2 | OH_StackRelativeIndirectY | CMP | 2 | (stk,S),Y | 2 | match |
| $D4 | pei | 2 | OH_DirectIndirect | PEI | 2 | dp | 2 | mode naming (cc65 `($12)`, shipped `dp`); operand byte identical |
| $D5 | cmp | 2 | OH_DirectX | CMP | 2 | dp,x | 2 | match |
| $D6 | dec | 2 | OH_DirectX | DEC | 2 | dp,x | 2 | match |
| $D7 | cmp | 2 | OH_DirectIndirectLongY | CMP | 2 | [dp],y | 2 | match |
| $D8 | cld | 1 | OH_Implicit | CLD | 1 | imp | 1 | match |
| $D9 | cmp | 3 | OH_AbsoluteY | CMP | 3 | abs,y | 3 | match |
| $DA | phx | 1 | OH_Implicit | PHX | 1 | imp | 1 | match |
| $DB | stp | 1 | OH_Implicit | STP | 1 | imp | 1 | match |
| $DC | jml | 3 | OH_AbsoluteIndirect | JMP | 3 | (abs) | 3 | **mnem+mode: cc65 `jml ($abcd)` = long indirect (24-bit pointer), shipped `JMP (abs)` = 16-bit same-bank** |
| $DD | cmp | 3 | OH_AbsoluteX | CMP | 3 | abs,x | 3 | match |
| $DE | dec | 3 | OH_AbsoluteX | DEC | 3 | abs,x | 3 | match |
| $DF | cmp | 4 | OH_AbsoluteLongX | CMP | 4 | long,x | 4 | match |
| $E0 | cpx | 2 | OH_Immediate65816X | CPX | 2/3(X) | imm | M1X1=2 M0X1=2 M1X0=3 M0X0=3 | match |
| $E1 | sbc | 2 | OH_DirectXIndirect | SBC | 2 | (dp,x) | 2 | match |
| $E2 | sep | 2 | OH_Immediate | SEP | 2 | imm | 2 | match |
| $E3 | sbc | 2 | OH_StackRelative | SBC | 2 | stk | 2 | match |
| $E4 | cpx | 2 | OH_Direct | CPX | 2 | dp | 2 | match |
| $E5 | sbc | 2 | OH_Direct | SBC | 2 | dp | 2 | match |
| $E6 | inc | 2 | OH_Direct | INC | 2 | dp | 2 | match |
| $E7 | sbc | 2 | OH_DirectIndirectLong | SBC | 2 | [dp] | 2 | match |
| $E8 | inx | 1 | OH_Implicit | INX | 1 | imp | 1 | match |
| $E9 | sbc | 2 | OH_Immediate65816M | SBC | 2/3(M) | imm | M1X1=2 M0X1=3 M1X0=2 M0X0=3 | match |
| $EA | nop | 1 | OH_Implicit | NOP | 1 | imp | 1 | match |
| $EB | xba | 1 | OH_Implicit | XBA | 1 | imp | 1 | match |
| $EC | cpx | 3 | OH_Absolute | CPX | 3 | abs | 3 | match |
| $ED | sbc | 3 | OH_Absolute | SBC | 3 | abs | 3 | match |
| $EE | inc | 3 | OH_Absolute | INC | 3 | abs | 3 | match |
| $EF | sbc | 4 | OH_AbsoluteLong | SBC | 4 | long | 4 | match |
| $F0 | beq | 2 | OH_Relative | BEQ | 2 | rel | 2 | match |
| $F1 | sbc | 2 | OH_DirectIndirectY | SBC | 2 | (dp),y | 2 | match |
| $F2 | sbc | 2 | OH_DirectIndirect | SBC | 2 | (dp) | 2 | match |
| $F3 | sbc | 2 | OH_StackRelativeIndirectY | SBC | 2 | (stk,S),Y | 2 | match |
| $F4 | pea | 3 | OH_Absolute | PEA | 3 | abs | 3 | match |
| $F5 | sbc | 2 | OH_DirectX | SBC | 2 | dp,x | 2 | match |
| $F6 | inc | 2 | OH_DirectX | INC | 2 | dp,x | 2 | match |
| $F7 | sbc | 2 | OH_DirectIndirectLongY | SBC | 2 | [dp],y | 2 | match |
| $F8 | sed | 1 | OH_Implicit | SED | 1 | imp | 1 | match |
| $F9 | sbc | 3 | OH_AbsoluteY | SBC | 3 | abs,y | 3 | match |
| $FA | plx | 1 | OH_Implicit | PLX | 1 | imp | 1 | match |
| $FB | xce | 1 | OH_Implicit | XCE | 1 | imp | 1 | match |
| $FC | jsr | 3 | OH_AbsoluteXIndirect | JSR | 3 | (abs,x) | 3 | match |
| $FD | sbc | 3 | OH_AbsoluteX | SBC | 3 | abs,x | 3 | match |
| $FE | inc | 3 | OH_AbsoluteX | INC | 3 | abs,x | 3 | match |
| $FF | sbc | 4 | OH_AbsoluteLongX | SBC | 4 | long,x | 4 | match |

## 6. The empty-decode callees, byte by byte

### 6.1 The mechanism is a fetch gate, not a decode

```rust
// decoder.rs:1087-1105 (entry of the worklist body)
let in_reloc = addr_in_reloc_region(bank, pc, reloc).is_some();
if !in_reloc && !is_rom_address(mapping, bank, pc) {
    if pred_pc >= 0 { … graph.undecodable_successors.push(edge); }
    continue;                       // entry seed: pred_pc < 0, nothing recorded at all
}
let offset = match try_rom_offset(mapping, bank, pc, reloc) { Some(o) => o, None => continue };
```

```rust
// analyze.rs:874-876
if graph.is_empty() {
    reasons.extend(["empty_decode".to_string(), "structural_poison".to_string()]);
}
```

A declared `func` whose PC is outside a ROM window and is not covered by a reloc region therefore
produces a node with **zero instructions** and no other reason. That is what all 132 are.

### 6.2 Census, measured from the arms' own manifests

```
$ python3  (read man_ctrl.json / man_fact.json / man_banks.json / man_0383only.json)

===== 2. empty_decode census, every arm
  ctrl      nodes=9847  empty_decode=0    instruction_count!=0: 0  min/max!=entry: 0
  fact      nodes=9847  empty_decode=0    instruction_count!=0: 0  min/max!=entry: 0
  banks     nodes=9976  empty_decode=132  instruction_count!=0: 0  min/max!=entry: 0
             empty by bank: {'00': 18, '01': 13, '03': 27, '21': 5, '2E': 6,
                             '80': 18, '81': 13, '83': 27, 'AE': 5}
             empty with addr<0x8000: 132/132 ; inside a HiROM ROM window: 0
  0383only  nodes=9901  empty_decode=54   instruction_count!=0: 0  min/max!=entry: 0
             empty by bank: {'03': 27, '83': 27}
             empty with addr<0x8000: 54/54 ; inside a HiROM ROM window: 0
```

Two things to note. **`instruction_count != 0` is 0 for every empty node** (so they are genuinely
zero-instruction, not one-instruction-terminator nodes), and **`min_pc24/max_pc24 != entry` is 0**
(the walk never advanced anywhere). The per-bank split above also **restores the table doc 78 had to
retract** — it was `$00 18, $01 13, …`; the measured split is exactly that shape and sums to 132, and
`$43/$C3` contribute 0, which the doc kept as verified.

### 6.3 Declared vs produced, per bank (`cfg_banks/`, the "all missing banks" arm)

Distinct `(pc, entry_mx)` declarations, cross-tabbed against the arm's manifest:

```
bank   func_ln  distinct  addr<8K   empty    decoded  absent    already-in-rung
$00    36       18        18        18       0        0         0
$01    26       13        13        13       0        0         0
$03    54       27        27        27       0        0         0
$21    5        5         5         5        0        0         0
$2E    6        6         6         6        0        0         0
$43    82       47        36        0        47       0         46
$6E    6        6         0         0        6        0         6
$80    36       18        18        18       0        0         0
$81    26       13        13        13       0        0         0
$83    54       27        27        27       0        0         0
$AE    5        5         5         5        0        0         0
$C0    461      461       326       0        461      0         461
$C1    715      715       525       0        715      0         715
$C2    631      631       538       0        631      0         631
$C3    870      811       461       0        811      0         810
$C5    7        7         7         0        7        0         7
$D4    12       12        0         0        12       0         12
$D6    1        1         1         0        1        0         1
$E5    7        7         0         0        7        0         7
$EE    111      111       79        0        111      0         111
TOTALS {'lines': 3151, 'distinct': 2941, 'empty': 132, 'decoded': 2809, 'absent': 0}
newly added (no node in the control arm) by bank:
  {'00': 36, '01': 26, '03': 54, '21': 5, '2E': 6, '43': 1, '80': 36, '81': 26, '83': 54, 'AE': 5, 'C3': 1}
  of which empty: {'00': 36, '01': 26, '03': 54, '21': 5, '2E': 6, '80': 36, '81': 26, '83': 54, 'AE': 5}
```

The last two lines are the whole answer to "is it the bytes or the bank": **1 937 declared entries
below `$8000` in banks `$C0-$EE` decode into instructions in this very same run** (`$C0` 326, `$C1`
525, `$C2` 538, `$C3` 461, `$C5` 7, `$D6` 1, `$EE` 79), while **every declared entry below `$8000` in
`$00/$01/$03/$21/$2E/$80/$81/$83/$AE` is empty**. Sub-`$8000` is not the problem; sub-`$8000` in a
bank whose `bank & 0x7F < 0x40` is the problem, because in HiROM that window is WRAM, not ROM.

### 6.4 Disassembling the bytes the analyzer declined to fetch

Spec-driven disassembly (cc65 table, `decoder-audit/specdis.py`) of the image bytes at the linear
offset `((bank & 0x3F) << 16) | addr`, at each node's declared `entry_mx`:

```
  count: 54
  pc24      entry  first bytes    first insn     terminator?
  0302FA  M1X0  84 E7          STY   $E7      no
  030300  M1X0  A6 00          LDX   $00      no
  0304E1  M1X0  20 FA 04       JSR   $04FA    no
  03072E  M1X0  A5 0B          LDA   $0B      no
  030920  M1X0  A9 03          LDA   #$03     no
  030AD0  M0X0  B5 75          LDA   $75,x    no
  030DD0  M0X0  02 A5          COP            no
  030EA4  M1X0  A5 AE          LDA   $AE      no
  030EAA  M1X0  A9 21          LDA   #$21     no
  030EB3  M1X0  A9 20          LDA   #$20     no
  030EFE  M1X0  A0 00 00       LDY   #$0000   no
  030F3A  M1X0  A0 00 40       LDY   #$4000   no
  030F8F  M1X0  85 ED          STA   $ED      no
  030FAB  M1X0  48             PHA            no
  031174  M1X0  AA             TAX            no
  031207  M1X0  7B             TDC            no
  031222  M1X0  20 28 12       JSR   $1228    no
  031AE3  M1X0  20 30 35       JSR   $3530    no
  031F65  M1X0  A5 20          LDA   $20      no
  0320E3  M1X0  3D 20 B1       AND   $B120,x  no
  032B9B  M1X0  B9 0B 00       LDA   $000B,y  no
  032BBD  M1X0  B9 0F 00       LDA   $000F,y  no
  032D20  M0X0  20 67 6A       JSR   $6A67    no
  0334D0  M1X0  20 1A 35       JSR   $351A    no
  033530  M1X0  A9 80          LDA   #$80     no
  036A9B  M1X0  A2 00 40       LDX   #$4000   no
  037E6C  M1X0  5C 00 B0 FF    JML   $FFB000  no
  8302FA  M1X0  84 E7          STY   $E7      no
  830300  M1X0  A6 00          LDX   $00      no
  8304E1  M1X0  20 FA 04       JSR   $04FA    no
  83072E  M1X0  A5 0B          LDA   $0B      no
  830920  M1X0  A9 03          LDA   #$03     no
  830AD0  M0X0  B5 75          LDA   $75,x    no
  830DD0  M0X0  02 A5          COP            no
  830EA4  M1X0  A5 AE          LDA   $AE      no
  830EAA  M1X0  A9 21          LDA   #$21     no
  830EB3  M1X0  A9 20          LDA   #$20     no
  830EFE  M1X0  A0 00 00       LDY   #$0000   no
  830F3A  M1X0  A0 00 40       LDY   #$4000   no
  830F8F  M1X0  85 ED          STA   $ED      no
  830FAB  M1X0  48             PHA            no
  831174  M1X0  AA             TAX            no
  831207  M1X0  7B             TDC            no
  831222  M1X0  20 28 12       JSR   $1228    no
  831AE3  M1X0  20 30 35       JSR   $3530    no
  831F65  M1X0  A5 20          LDA   $20      no
  8320E3  M1X0  3D 20 B1       AND   $B120,x  no
  832B9B  M1X0  B9 0B 00       LDA   $000B,y  no
  832BBD  M1X0  B9 0F 00       LDA   $000F,y  no
  832D20  M0X0  20 67 6A       JSR   $6A67    no
  8334D0  M1X0  20 1A 35       JSR   $351A    no
  833530  M1X0  A9 80          LDA   #$80     no
  836A9B  M1X0  A2 00 40       LDX   #$4000   no
  837E6C  M1X0  5C 00 B0 FF    JML   $FFB000  no
  FIRST INSTRUCTION IS A TERMINATOR (RTS/RTL/RTI/STP/WAI/BRK) in 0 of 54
```

`FIRST INSTRUCTION IS A TERMINATOR … in 0 of 54`. Across all 132 empties the first instruction class
is `LDA 32, LDX 20, JSR 14, STZ 8, PHA 6, LDY 6, STA 4, PHX 4, TAX 4, REP 4, PHP 4, terminator 3,
INC 2, JMP 2, JSL 2, PHY 2, STY 2, COP 2, TDC 2, AND 2, JML 2, SBC 2, PHB 2, PEI 1` — i.e. **129 of
132 begin with an ordinary instruction, and the 3 exceptions are `$00` (BRK) at `$21:$3A01`,
`$21:$3E53`, `$21:$4191`, whose nodes still have `instruction_count = 0`, which is only possible if
that byte was never fetched.**

Worked example — the rung's own declared target `$03:$1174`:

```
===== 6. worked example at the rung-declared target $03:$1174
  $031174 -> file offset 0x31174 (entry M1X0)  is_rom_address(HiROM)=False
     001174: AA           TAX
     001175: A9 7E        LDA   #$7E
     001177: 48           PHA
     001178: AB           PLB
     001179: 8A           TXA
     00117A: 20 8C 11     JSR   $118C
     00117D: E2 20        SEP   #$20
     00117F: A9 00        LDA   #$00
  $431174 -> file offset 0x31174 (entry M1X0)  is_rom_address(HiROM)=True     (same 8 instructions)
  $C31174 -> file offset 0x31174 (entry M1X0)  is_rom_address(HiROM)=True     (same 8 instructions)
```

`TAX; LDA #$7E; PHA; PLB; TXA; JSR $118C; SEP #$20; LDA #$00; …` — ordinary code, no terminator in
sight. And the same bytes are already a **live, AOT-eligible function in the rung under their
ROM-window identity**:

```
===== 7. do those same image bytes already decode as a live function in the ROM-window banks?
  empty 0302FA:M1X0     <->  baseline 4302FA:M1X0    ic=27    aot_eligible
  empty 0302FA:M1X0     <->  baseline C302FA:M1X0    ic=27    aot_eligible
  empty 030300:M1X0     <->  baseline 430300:M1X0    ic=24    aot_eligible
  empty 0304E1:M1X0     <->  baseline 4304E1:M1X0    ic=12    aot_eligible
  empty 03072E:M1X0     <->  baseline 43072E:M1X0    ic=62    aot_eligible
  empty 030920:M1X0     <->  baseline 430920:M1X0    ic=8     aot_eligible
  empty 030DD0:M0X0     <->  baseline 430DD0:M0X0    ic=22    aot_eligible
  empty 030EA4:M1X0     <->  baseline 430EA4:M1X0    ic=7     aot_eligible
  …
  alias nodes present in the baseline for the same 16-bit offset: 124 (of 54 empties, 2 aliases each)
```

### 6.5 Controlled experiment with the committed analyzer (run today)

Three one-line cfg arms, same ROM, same binary, same entry state — only the declared bank differs,
and banks `$03`/`$43`/`$C3` all resolve to the *same* file offset `0x31174`:

```
$ cat cfgdec/bank03/bank03.cfg
bank = 03
func sub_031174 1174 entry_mx:1,0
$ SNESRECOMP_NATIVE_ANALYZER=<tree>/romhack-exp/bin/snesrecomp-analyze \
  python3 external/snesrecomp/tools/v2_analyze.py --rom <tree>/romhack-1.7.sfc \
  --cfg-dir .../decoder-audit/cfgdec/bank03 --manifest .../man_bank03.json --all-cfg-roots
analysis: 10 roots -> 372 exact variants, 726 edges
   node 031174:M1X0      ic=0    disp=lle_only     reasons=empty_decode,structural_poison

$ cat cfgdec/bank43/bank43.cfg          # bank = 43, func sub_431174 1174 entry_mx:1,0
analysis: 11 roots -> 375 exact variants, 728 edges
   node 431174:M1X0      ic=14   disp=aot_eligible reasons=

$ cat cfgdec/banc43/bankc3.cfg          # bank = c3, func sub_c31174 1174 entry_mx:1,0
analysis: 11 roots -> 375 exact variants, 728 edges
   node C31174:M1X0      ic=14   disp=aot_eligible reasons=
```

Zero instructions in one arm, fourteen in the other two, from identical bytes. The opcode table is
exonerated; the address window is the cause. (Each arm runs in ~0.9 s — well inside the guarded
launcher's remit; the preflight was unnecessary for a 10-root analysis, but nothing here touched
another agent's tree: all writes went to `romhack-exp/decoder-audit/`.)

### 6.6 Who calls those addresses, and with what

```
===== 8. who names $03:1174 in the baseline, and what the call site looks like
  distinct $0x/$8x targets named by baseline callers: 324
  target $0302FA <- 0396C6:M1X0  (2 call-site reasons)
     site: 0096C9: 20 FA 02     JSR   $02FA
  target $030300 <- 038035:M1X0  (3 call-site reasons)
     site: 00803E: 20 00 03     JSR   $0300
  target $0304E1 <- 038000:M1X0  (3 call-site reasons)
     site: 008007: 20 E1 04     JSR   $04E1
  target $03072E <- 039B51:M1X0  (1 call-site reasons)
     site: 008EFB: 20 2E 07     JSR   $072E
```

The call sites are plain `JSR $xxxx` (opcode `$20`, correctly decoded, 3 bytes) executed from code in
the **upper** half of banks `$03`/`$83` — which is a ROM window — and they branch into the **lower**
half of the same bank, which is not. Architecturally that is a jump into WRAM (the `$7E:xxxx` mirror);
statically it is a callee whose bytes at call time come from something that ran earlier.

## 7. Verdict

**A decoder bug does not explain `empty_decode`/`structural_poison` on these callees.** Over all 256
opcodes the shipped table matches the CA65/da65 semantics with 0 length errors and 0 width-handling
errors, matches the shipped runtime interpreter on all 1 024 opcode × width-state length checks, and
matches the project's own 41 533-record disassembly authority for this ROM. `0xF3` is `SBC ($dp,S),y`
in the shipped table, and `SEP` is `0xE2`; the `0xF3`-as-`SEP` bug existed only in the doc-77 walk and
in no artifact that produced a measurement.

Two defects in the analyzer's instruction model were found; neither is implicated in the
empty-decode population (plus one observation in vendored code, listed last):

* **`$DC` is modelled as `JMP (abs)` instead of `JML [abs]`** (`insn.rs:442`): same length, wrong
  pointer width and wrong target bank semantics, so the indirect-jump resolvers at
  `decoder.rs:1313`/`:1599` would build a same-bank 16-bit target from a 24-bit pointer. Latent here
  (`$DC` is used 0 times in the ROM's authority records); a correctness bug for any ROM that uses it.
* **The `"JML"` arm at `decoder.rs:2937` is dead code** — no table row can produce that mnemonic
  because `$5C`/`$DC` are both named `JMP`. Harmless today (the long-jump form is detected by length
  at `decoder.rs:1188`), but it means the code base has two names for one instruction and one of the
  checks can never fire.
* (Out of scope but observed, in vendored third-party code: `interp816.c:2448-2452` fetches the
  bank byte of the `JML [abs]` pointer from `(adr+2) & 0xFFFF`, i.e. bank `$00`, while the low/high
  bytes come from DBR-relative addresses — so the interpreter tier itself mishandles `$DC`. Worth a
  separate ticket; nothing in this measurement depends on it.)

**What the real obstacle is.** The blocked callees are *HiROM WRAM-shadow addresses*. The rung
declares them as `func sub_03xxxx` because a caller's recovered target PC says `$03:xxxx`, and a
`func` line at a non-ROM address can only ever produce a zero-instruction node. Declaring more banks
of the same kind cannot revive anything (doc 78's 0-flip result), and it is now clear why its
"terminator" story was wrong: **the analyzer never reads those bytes**. The lever that fits this
shape already exists in the pipeline — the cfg `ram_routine` / reloc-region mechanism
(`rom.rs:199-217 RelocRegion`, `analyze.rs:136`, `:515-560`, used by the vanilla rung for
WRAM-executed code): a callee whose runtime bytes live in WRAM is analysable only when someone
states where those bytes come from (an appended blob or a copy source), not by naming a bank. Two
concrete follow-ups, in order of cost:

1. For each blocked callee PC in a WRAM-shadow bank, decide by **measurement** (a replay that dumps
   the WRAM bytes at the call) whether its runtime content is (a) a copy of the same file offset
   visible at `$43/$C3:<lo16>` — the 124 alias-node hits in §6.4 show the rung already compiles those
   bytes as functions, so a mirror/alias policy that maps a `$0x/$8x` sub-`$8000` target onto its
   `$4x/$Cx` node is the cheap experiment — or (b) runtime-computed code, which no static rung can
   decode and which should be reported as `lle_only` without declaring a `func` line at all.
2. Fix the two documentation claims so nobody re-runs this: doc 78 §4c's mechanism sentence (a
   terminator after the entry) and doc 77's "`0xF3` is SBC #imm" mode.

## 8. Repro

On <build-host> then
`bash -s` with the script on stdin):

```
cd <tree>/romhack-exp/decoder-audit
ls                                                   # audit.md + the artifacts below
md5sum ref/opc65816.c                                # 28098fcb9450e82c521dcc696b74cb11
python3 -c "import specdis; print(len(specdis.TAB))" # 256
bash run_evidence.sh   | tee evidence.txt   # sections 0-2 + the three-arm experiment (§2, §6.5)
bash run_evidence2.sh  | tee evidence2.txt  # the 54-row byte table, worked example, aliases (§6.4-6.6)
bash run_decl.sh       | tee decl.txt       # declared-vs-produced cross-tab per bank (§6.3)
python3 -c "
import json
for t in ('bank03','bank43','banc43'):
    d=json.load(open('man_%s.json'%t))['nodes']
    for k,v in sorted(d.items()):
        if '1174' in k: print(t,k,v['instruction_count'],v['disposition'],v['reasons'])"
```

On the workstation, the table diff and the behavioural diff reproduce with:

```
cd <work>/dec-audit
cp <repo>/external/snesrecomp/recompiler-rs/src/insn.rs rust/insn.rs
rustc --edition 2021 -O rust/dump.rs -o rust/dump && ./rust/dump 1 1 > dec_m11.tsv   # etc.
python3 compare.py                # 256 rows vs cc65  -> 248 OK, 8 documented differences
gcc -O1 -w -I <repo>/external/snesrecomp/runner/src/snes behav/probe.c \
    <repo>/external/snesrecomp/runner/src/snes/interp816.c \
    <repo>/external/snesrecomp/runner/src/snes/interp_watch.c -o behav/probe
./behav/probe > behav/core_len.tsv && python3 behav/compare_behav.py    # 1024 rows, 0 differences
```

Artifacts kept next to this file on <build-host> (`<tree>/romhack-exp/decoder-audit/`), plus the
same harness under `<work>/dec-audit` on the workstation:

| file | what it is |
|---|---|
| `audit.md` | this document |
| `ref/opc65816.c` | cc65 da65 `OpcTable_65816`, md5 `28098fcb9450e82c521dcc696b74cb11` |
| `specdis.py` | spec-driven disassembler built on that table (used for every byte dump here) |
| `dump.rs`, `compare.py`, `table_256.tsv`, `table_256.md` | standalone dumper of the shipped `insn.rs` table, the 256-row comparison, and its rendering (§5) |
| `dec_m11.tsv`, `dec_m01.tsv`, `dec_m10.tsv`, `dec_m00.tsv` | shipped `decode_insn()` output for all 256 opcodes at M1X1 / M0X1 / M1X0 / M0X0 |
| `probe.c`, `probe`, `core_len.tsv`, `compare_behav.py` | the behavioural probe against `interp816.c` and its 1 024-row length table |
| `run_recon.sh`, `run_evidence.sh`, `run_evidence2.sh`, `run_decl.sh` | the exact <build-host> scripts that produced the raw output quoted in §2 and §6 |
| `recon.txt`, `evidence.txt`, `evidence2.txt`, `decl.txt` | their raw output, unedited |
| `cfgdec/bank03/`, `cfgdec/bank43/`, `cfgdec/banc43/`, `man_bank03.json`, `man_bank43.json`, `man_banc43.json` | the three-arm controlled experiment of §6.5 |

Nothing in the repo or on <build-host> was committed; no other agent's tree was modified
(`analysis1-t11/`, `root-payoff/`, `witness-gate/`, `vdp/*` were read only).
