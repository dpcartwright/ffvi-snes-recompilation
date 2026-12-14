# 06 — SNES Advance v1.7: documentation vs measured delta (draft, 2026-12-01)

`[UNVERIFIED]` draft: inventory written from the hack package docs and cross-checked against `tools/rom_delta.py` output. Addresses are copied from the package; none has been checked against code yet.

## A. Inventory address / bank vs measured delta

| Addresses (copied exactly; grouped where same feature/bank) | Feature | Edition | IN-DELTA |
|---|---:|---:|---|
| `$CA:9796` | Field event loads music; Ramuh/Zozo timing trace | GBA Presentation | yes |
| `$C5:06AF`, `$C5:06B2` | Native sound-port handshake locations | GBA Presentation | yes |
| `FD7000` | Previously used table space; untouched during native spell-icon correction | Regular/Spanish context | no |
| `0x3150D` | Continue entry boundary repair | 4 MiB shared | yes |
| `$FD65` | JSR target in corrected Continue sequence | 4 MiB shared | yes |
| `0x325FFB` | Regular Dragon Temple map-property water-update byte | Regular / v1.5 | yes |
| `0x0158F8`, `0x018307`, `0158F7`, `018306` | Strago Lore operand/read fixes | Regular / v1.5 | yes |
| `$C2:2440` | Vanilla clock-byte seed location diagnostic | Regular / v1.6.1 | yes |
| `$021E` | Clock byte read target; not stated as `$7E/$7F` | Regular diagnostic | no |
| `.bank $31` / `.org $c200`; `$f1c200`, `$f10000` | DrakeyC encounter descriptions; Bestiary text/data refs | Bestiary | yes |
| `.bank $3d` / `.org $4400` | Bestiary core section | Bestiary | no |
| `.bank $03` / `.org $1da8`, `$2317`, `$fd65`, `$fd76`, `$153a`, `$39e6`, `$3a81`, `$fca8`, `$fcef`, `$3889`, `$3892`, `$3942` | Bestiary adapter hooks | Bestiary | yes |
| `.bank $02` / `.org $2c34`; `.bank $00` / `.org $bdef`; `$c0bdfe` | Bestiary adapter/new-game hook targets | Bestiary | yes |
| `$c31dac`, `$c323ed`, `$c3231b`, `$c31dd2`, `$c3fcef`, `$c3fd76`* | Bestiary original menu/config/exit targets | Bestiary | yes |
| `$ffa5f7` | Original SNES Advance extension target / `PopTimers` | Bestiary | yes |
| `$307fb7`, `$307f00`, `$307f02`, `$307f04`, `$307ff0` | Bestiary encounter/save/flags area; media type not stated | Bestiary | no |
| `$f84bec`, `$f80000`, `$f844dc`, `$d2b300`, `$fd0000`, `$cf3c40`, `$cf3c6f` | Bestiary name/stat/loot/item/text/name-copy data refs | Bestiary | mixed: all yes except `$fd0000` no |
| `org $C47FB0`; `C47FB0-C487AF`, `C487B0-C488AF`, `C488B0-C49CAF`, `C49CB0-C4A4AF`, `C4A4B0-C4A5AF`, `C4A5B0-C4B9AF`; `bank $C4` | Normal/GBA font insert ranges and bank note | MultiFont | yes |
| `;org $C487C0`; `C487C0-C48FBF`, `C48FC0-C490BF`, `C490C0-C4A4AF` | Commented alternate normal-font origins/ranges | MultiFont EXP inactive | yes by bank `$C4`; no as active patch |
| `org $F20000`, `F20000-F207FF`, `org $F20800`, `F20800-F20FFF`, `F21000-F210FF`, `F21100-F224FF` | Advance font reserved/insert ranges | MultiFont EXP | yes |
| `bank $C3`, `bank $C0` | Bank free-space / optimized-function notes | MultiFont | yes |
| `org $C0BDF1`, `org $C06AE1`, `org $C08067`, `org $C0840F`, `org $C08274`, `org $C0827E`, `org $C08454`, `org $C08460`, `org $C0848A`, `org $C08A4E`, `org $C08A53`, `org $C08A56` | Bank C0 MultiFont common patches | MultiFont | yes |
| `$C0844B`, `$C08A56`, `$C0851A`, `$C0898A`, `$C088D3`, `$C08642`, `$C08967`, `$829D`, `$898A`, `$88D3`, `$8642`, `$8967`, `$C0DFA0`, `$C0DFA1`, `$D2B301` | Bank C0 equ/JSR/table refs | MultiFont | yes |
| `$87B0`, `$A4B0`, `$88B0`, `$A5B0`, `$82F0`, `$9FF0`, `$77B0`, `$94B0`, `$7FB0`, `$9CB0` | Bank C0 font offset table entries | MultiFont | yes |
| `$8FC0`, `$1000`, `$90C0`, `$1100`, `$8B00`, `$0B40`, `$7FC0`, `$0000`, `$87C0`, `$0800` | EXP font offset table entries | MultiFont EXP | yes |
| `!bankNorm = $C4`, `!bankAdvn = $F2` | EXP font bank defines | MultiFont EXP | yes |
| `org $C1611B`, `org $C14061`, `org $C140D6`, `org $C140E1`, `org $C143BF`, `org $C16152`, `org $C16158`, `org $C161D9`, `org $C16231`, `org $C1628A`, `org $C16290`, `org $C1631C`, `org $C1637E`; `$C1403F`, `$C143B9`, `$C16141`, `$C161C4`, `$C16279`, `$C16307`, `$C1637B`, `$C16117`, `$C1406B`, `$C143C9`, `$ECF0` | Bank C1 battle/menu font hooks/targets | MultiFont | yes |
| `org $C36B1B`, `org $C36B55`, `org $C36B7E`, `org $C3A8D5`, `org $C3A93D`, `org $C3A944`, `org $C322D0`, `org $C3386B`, `org $C33A40`, `org $C32347`, `org $C33861`, `org $C349A1`, `org $C34993`, `org $C338CD`, `org $C3393B`, `org $C33D3D`, `org $C3F091`; `$C36B13`, `$C36B37`, `$C3A8B1`, `$C322C5`, `$C33A21`, `$C32342`, `$C3385E`, `$C3389E`, `$C33D2F`, `$41C3`, `$02F9`, `$6B13`, `$6B37`, `$40EA`, `$3A87`, `$0EA3` | Bank C3 font upload/Config hooks | MultiFont | yes |
| `$2341`, `$2388`, `$2960`, `$3960`, `$4960`, `$5960`, `$6960`, `$7960`, `$8960`, `$9960`, `$A960`, `$B960`, `$3D61`, `$3D7A`, `$3DAB`, `$3DE8`, `$3E01`, `$3E1A`, `$3E4E`, `$3E6D`, `$3E86`, `$3E9F`, `$3ECD`, `$3F01`, `$3F3C`, `$3F5B`, `$3F7A`, `$78F9`, `$398F`, `$3E0F`, `$3E25`, `$3E35` | Relocated Config table/offset values | MultiFont | yes |
| `.BANK 0` / `.ORG $ff10`; `.BANK 5` / `.ORG $148`, `.ORG $182`, `.ORG $00FC`; `$c5014c`, `$c50171` | MSU NMI / play command / track loader / reset | MSU / Dancing Mad | yes |
| `.BANK 10` / `.ORG $CD6F`, `.ORG $CDE7`, `.ORG $CE5D`, `.ORG $CF0A`; `$D2FFEA`, `$D2FFD0`, `$D2FFF8`, `$D2FFE3` | MSU cutscene fixes and targets | MSU / Dancing Mad | yes |
| `.BANK 18` / `.ORG $FA72`, `.ORG $FFD0`, `.ORG $FFE3`, `.ORG $FFEA` | MSU main driver/event-code area | MSU / Dancing Mad | yes |
| `$c0b8d9`, `$c0b8da`, `$1480` | MSU field event `$FA` return/advance; sound-engine tail note | MSU / Dancing Mad | yes (bank inferred C0/C5; `$1480` ambiguous) |
| `.BANK 62` / `.ORG $F100` | Reset MSU state | MSU / Dancing Mad | no/ambiguous |

`$c3fd76` is included because `.bank $03 / .org $fd76` is bank-qualified in practice; the raw source form was `.org $fd76`.

## B. `IN-DELTA=no` addresses

- `FD7000`: cited as untouched table space; bank `$FD` has 0 non-padding new/changed bytes.
- `$021E`: direct-page/RAM diagnostic, not in `$C0-$FF` measured ROM banks.
- `.bank $3d` / `.org $4400`: Bestiary core bank maps/inferred to `$FD`; measured `$FD` has 0 non-padding bytes.
- `$fd0000`: Bestiary generic text source ref; bank `$FD` has 0 non-padding bytes.
- `$307fb7`, `$307f00`, `$307f02`, `$307f04`, `$307ff0`: Bestiary save/flags refs; bank `$30` is outside measured HiROM `$C0-$FF` delta.
- `.BANK 62` / `.ORG $F100`: MSU reset-state bank is ambiguous; if taken literally as `$62`, it is outside measured HiROM `$C0-$FF`; if mapped into the new upper 1 MiB, the closest measured banks are zero for `$FC-$FE`.
- Commented MultiFont EXP font origins/ranges (`;org $C487C0` and listed inactive ranges) are inactive as shown, so not patch locations even though bank `$C4` itself is changed.

## C. Large measured changes with no direct inventory explanation

Threshold used for “large”: >= ~1 KiB measured non-padding bytes, or >= ~500 bytes if bank otherwise unexplained.

| Bank | Measured bytes | Inventory coverage gap |
|---:|---:|---|
| `$EE` | 34324 | No cited ROM address/range maps to `$EE`. |
| `$F6` | 37216 | No cited ROM address/range maps to `$F6`. |
| `$F5` | 23807 | No cited ROM address/range maps to `$F5`. |
| `$F4` | 22179 | No cited ROM address/range maps to `$F4`. |
| `$FA` | 18746 | No cited ROM address/range maps to `$FA`. |
| `$F9` | 18032 | No cited ROM address/range maps to `$F9`. |
| `$F0` | 18280 | Only adjacent font/Bestiary refs exist; no direct `$F0` patch/data entry. |
| `$D0` | 11294 | No cited ROM address/range maps to `$D0`. |
| `$D1` | 1391 | No cited ROM address/range maps to `$D1`. |
| `$D4` | 5985 | No cited ROM address/range maps to `$D4`. |
| `$ED` | 4265 | No cited ROM address/range maps to `$ED`. |
| `$F3` | 3682 | No cited ROM address/range maps to `$F3`. |
| `$FB` | 5290 | No cited ROM address/range maps to `$FB`. |
| `$FF` | 3455 | Only `.BANK 62` is ambiguous; no clear cited `$FF` feature. |
| `$CE` | 562 | Small/moderate but unexplained. |
| `$CC` | 325 | Moderate but unexplained. |
| `$E5` | 1497 | No cited ROM address/range maps to `$E5`. |

## D. Prioritised verification list for a recompiled build

| Priority | Feature to verify first | Bank(s) |
|---:|---|---|
| 1 | Regular core Continue/save-entry behavior (`0x3150D`, `$FD65`) and battery-save compatibility | `$C3`, possibly shared upper banks |
| 2 | Strago Lore / skill MP-cost / battle-menu record fixes | `$C1`, maybe `$C3` |
| 3 | Dragon’s Den maps/backdrops/entrance fixes, map-property water behavior | `$C3`, `$C2`, `$C5`, `$D0-$D4` if map data expanded |
| 4 | MultiFont / GBA Presentation bank C0 font decode, DTE, VWF/FWF paths | `$C0`, `$C4`, `$F2` |
| 5 | MultiFont / GBA Presentation Config menu expansion and table relocation | `$C3` |
| 6 | Battle font/menu dispatch offsets | `$C1`, `$C3` |
| 7 | Bestiary core, menu gate, save/load flag logic; especially `$FD` mismatch | `$C0`, `$C2`, `$C3`, `$F1`, `$FD` |
| 8 | Dancing Mad MSU-1 driver hooks and cutscene fixes | `$C0`, `$C5`, `$CA`, `$D8`, `$D2` |
| 9 | Translation/edition payload text blocks for TWUE/MoleMan/ROSE/GBA text | `$E5`, `$E6`, `$ED`, `$EE`, `$F0`, `$F3-$FA`, `$FB` |
| 10 | Large unexplained new banks likely containing moved/added data or edition payloads | `$D0`, `$D1`, `$D4`, `$F0`, `$F3`, `$F4`, `$F5`, `$F6`, `$F9`, `$FA`, `$FB`, `$FF` |