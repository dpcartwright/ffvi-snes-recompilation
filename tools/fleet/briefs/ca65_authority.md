Write a complete, self-contained Python 3.11+ script `export_ca65_authority.py` (stdlib only).

## Goal
Convert a ca65/ld65 debug file (`ld65 --dbgfile`, ca65 assembled with `-g`) plus the matching ROM into
"snesrecomp disassembly authority v1" JSON, the same schema the existing exporter writes:

```json
{"schema": "snesrecomp disassembly authority v1",
 "rom_sha256": "<hex>",
 "instructions": [{"pc24": "0xC00000", "bytes": "78", "source": "field_main.asm:42"}],
 "data_regions": [{"start_pc24": "0xC0F000", "end_pc24": "0xC0F100"}],
 "unknown_source_spans": [["C0F100", 12, {"source": "x.asm:9", "text": "...", "why": "..."}]],
 "provenance": {"source_commit": "...", "source_asm_sha256": "...", "assembled_sha256": "...",
                "assembler_sha256": "...", "dbg_sha256": "...", "format": "ca65dbg"}}
```
`end_pc24` is exclusive. Adjacent data regions in the same bank merge. All pc24 values are SNES
HiROM CPU addresses (banks $C0-$FF; ROM offset = pc24 - 0xC00000 for this 3 MiB / 4 MiB HiROM).

## ca65 .dbg format (tab after the record name, comma-separated key=value)
```
version	major=2,minor=0
file	id=0,name="src/field/field_main.asm",size=2196,mtime=0x6B0F4608,mod=0
seg	id=6,name="field_code",start=0xC00000,size=0xD5E0,addrsize=far,type=ro,oname="...",ooffs=0
span	id=2,seg=6,start=4,size=2,type=0        # start is relative to the segment start
line	id=1,file=67,line=409,span=24443         # span may be a '+'-joined list
line	id=661,file=3,line=68,type=2,count=1,span=23677+22824   # type=2: macro expansion line
type	id=0,val="800121"                        # span type= refers to these (data directive spans)
sym	id=0,name="Foo",addrsize=absolute,scope=0,def=19353,ref=...,val=0x8000,type=lab
```
- Lines without `type=` (or type=0) are ordinary source lines. type=2 lines are macro-expansion
  lines: keep them, but classify them from the macro's body line only if it is unambiguous; otherwise
  record their spans as unknown.
- A span that carries `type=` was produced by a data directive (.byte/.word/.addr/.faraddr/.dword/.res).
- Spans in segments whose start is < 0xC00000 (WRAM, SPC, zero page, etc.) are not ROM: skip them.
- `.incbin` produces spans without a type; classify by the source line text.

## Classification of each ROM byte range
For each `line` record with spans, read the source line text from the file (path relative to a
`--source-root`; the dbg stores paths such as `src/field/obj.asm` or `./src/common/const.inc`). Strip
`;` comments and leading labels (`Foo:`, `@5104:`, `:`).
- 65816 mnemonic (a known list: adc and asl bcc bcs beq bit bmi bne bpl bra brk brl bvc bvs clc cld
  cli clv cmp cop cpx cpy dec dex dey eor inc inx iny jml jmp jsl jsr lda ldx ldy lsr mvn mvp nop ora
  pea pei per pha phb phd phk php phx phy pla plb pld plp plx ply rep rol ror rti rtl rts sbc sec sed
  sei sep sta stp stx sty stz tax tay tcd tcs tdc trb tsb tsc tsx txa txs txy tya tyx wai wdm xba xce)
  -> one instruction per span: pc24 = seg.start + span.start, bytes = the ROM bytes at that address
  for span.size bytes (size must be 1-4, otherwise unknown).
- Common ca65 macro mnemonics used by this disassembly expand to instructions and must be treated as
  code when their expansion lines are themselves instructions: the script must NOT hard-code macro
  names; instead treat a macro-invocation line as code only through its type=2 expansion lines.
- Data directives (`.byte .word .addr .faraddr .dword .res .incbin .lobytes .hibytes .bankbytes`) or a
  span with `type=` -> data region.
- Anything else that emits bytes -> unknown, with the reason.
- If two line records claim the same ROM byte with conflicting kinds, the byte is unknown.

## Verification (the script must enforce, and exit non-zero on failure)
- `--assembled-rom` must equal `--rom` byte for byte (strip a 512-byte copier header if present).
- Every instruction's `bytes` must equal the ROM bytes at its address (it is copied, so this is a
  self-check that seg/span arithmetic is right: also assert that the first byte of each instruction
  is a valid 65816 opcode for that mnemonic is NOT required).
- Report counts: instructions, data regions, unknown spans, ROM bytes covered vs total.

## CLI
`export_ca65_authority.py --dbg F --rom F --assembled-rom F --assembler F --source-root DIR
 --source-commit SHA --out F` ; refuse to overwrite an existing `--out`.

Output only the Python file contents in one ```python block, no commentary.
