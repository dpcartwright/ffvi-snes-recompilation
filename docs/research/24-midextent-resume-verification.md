# 24 — Mid-extent sites: verified against the manifest, the emitted C, and the bridge

**Verdict: (c) mixed, and the instruction-weighted split is not what `docs/research/23` §4
assumed. The manifest extent is NOT wrong** — every one of the five top mid-extent sites sits
inside a real emitted C body, reached from the entry by a plain `goto`, never by a fallback.
But the reason the interpreter runs them is not a missing resume into that C, and the doc's
single-cause framing ("MMIO tier-down, then `--aot-resume` should have resumed") is wrong for
the top sites and partly wrong in general.

**The 48.2% mid-extent bucket is real as a count; the single-cause inference on top of it is
not.** Two of the doc's statements are true and one is false:

- TRUE: the mid-extent row measures what it says — these addresses are inside `aot_eligible`
  node extents and the interpreter executed them.
- TRUE: the C covering those addresses exists, and the interpreter never resumed into it.
- FALSE: the reason for that is the MMIO tier-down / `--aot-resume` mechanism. For the top 5
  sites, the interpreter runs them for two **other** reasons, both by design, and **neither**
  of them can be fixed by resuming into the C.

## 1. The five sites in the manifest

From `port/src/gen/program_manifest.json` (15:14 reanchor, 13,820 nodes):

| site | insns | node (key) | disp | ic | extent | reasons |
|---|---:|---|---|---:|---|---|
| `$C00568` | 12,112,849 | `C00564:M1X0` (tightest) | aot_eligible | 5 | `$C00564`–`$C0056C` | — |
| | | `C00008:M1X0` | aot_eligible | 175 | `$C00008`–`$C0C32C` | — |
| | | `C00019:M1X0` | aot_eligible | 200 | `$C00019`–`$C0C6B0` | — |
| | | `C00019:M1X1` | aot_eligible | 200 | `$C00019`–`$C0C6B0` | — |
| `$C00566` | 11,766,327 | same four | | | | |
| `$C500A6` | 5,541,415 | `C50000:M1X0` | aot_eligible | 135 | `$C50000`–`$C5017F` | — |
| | | `C50004:M1X0` | aot_eligible | 109 | `$C50004`–`$C5061C` | — |
| | | `C50004:M1X1` | aot_eligible | 109 | `$C50004`–`$C5061C` | — |
| `$C500A3` | 5,541,360 | same three | | | | |
| `$7E769F` | 2,310,529 | `7E768F:M0X0` | aot_eligible | 11 | `$7E768F`–`$7E76A2` | — |

No node carries a reason. The tightest node is the one whose entry owns the site.

## 2. Emitted symbols, and does the C cover the address?

The emitter names **named** routines by their `funcname` (cfg `symbols.toml`), not by
`bank_<BANK>_<ADDR>` — so the entry symbol is not always `bank_<BANK>_<ADDR>_M<x>X<x>`; there is
no `bank_C0_0564_*` or `bank_C5_0000_*` symbol at all, and that is naming, not missing code.

| site | entry | emitted symbol (`nm … | grep T`) |
|---|---|---|
| `$C00564` / `$C00566` | `$C00564` | **`WaitVblank_M1X0`** `0x487d660` (+ dispatch shim `WaitVblank` `0x4b76d90`) |
| `$C50000` | `$C50000` | **`InitSound_ext_M1X0`** `0x7034fd0` (+ `InitSound_ext` `0x705e170`) |
| `$7E768F` | `$7E768F` | **`bank_7E_768F_M0X0`** `0x3e7b260` |

**The C covers the address, for all five, as a block reached by `goto` from the preceding block —
no tier-down, no return, on the path to it:**

- **`$C00564`–`$C0056C`** — `port/src/gen/bankc0_part00_v2.c:21175` (`L_0564`), `:21191`
  (`L_0566`), `:21212` (`L_0568`, the `beq` back edge), `:21226` (`L_056A`), `:21244` (`L_056C`).
  The whole 5-instruction body is the vblank spin. **`$C00568`/`$C00566` are inside it,
  reached by `goto` from the preceding block.**
- **`$C50000`–`$C5017F`** — `port/src/gen/bankc5_v2.c:39` (`InitSound_ext_M1X0`). `L_00A0`
  (`:1289`) does `cpu_write8_paced(cpu, cpu->DB, 0x2140, _v38)` — a **compiled** MMIO store
  (`paced_mmio = "all"`). `L_00A3` (`:1305`) reads `$2140` and compares. `L_00A6` (`:1325`)
  is `bne` back to `$L_00A3`. **`$C500A3`/`$C500A6` are inside the C, on the loop's own chain.**
- **`$7E768F`–`$7E76A2`** — `port/src/gen/bank7e_v2.c:1470` (`bank_7E_768F_M0X0`). `L_769F`
  (`:1688`) is one lap of the `DEC X / BNE` countdown. **`$7E769F` is inside the C, reached by
  `goto` from `L_769D`.** No MMIO.

**So "the manifest extent over-claims and there is no C for those addresses" is refuted for the
top 5: the bodies exist and they cover the addresses.** The (b) branch of the assignment's
question does not apply to the top sites.

## 3. What actually makes the interpreter run them — with line numbers

The fork (`external/snesrecomp` `0f5707a`) has three distinct reasons a compiled body stops
running. Only one is the `--aot-resume` mechanism. And the MMIO-register fallback the 12-01
heading describes **does not tier down at all in this build**:

### 3.1 The MMIO tier-down the 12-01 heading names is not the mechanism here

`docs/status/2026-12-01-phase0-1.md:382–396` says the emitter, when region-pacing, refuses to
compile accesses to the system-bank MMIO window and tails to the interpreter ("MMIO remains
authoritative LLE"). In the committed build that is no longer true for plain accesses:

- **Recipe:** `build/port-ctrl/recomp/generate.toml` and `port/recomp/generate.toml` both set
  `aot_resume = true` and `paced_mmio = "all"` — "Plain MMIO loads and stores in region-paced
  code run compiled (paced bus helpers), APU ports included; RMW and pointer-mode loads keep
  the interpreter hand-back".
- **The runtime path that implements it:** `cpu_read8_paced` / `cpu_write8_paced`
  (`cpu_state.c:799` / `:848`) check `is_hw_reg` (`cpu_state.c:271`) and, for a register,
  **time the access through `g_cpu_aot_hw_access_begin` / `_end`
  (`interp_bridge.c:1649` / `:1673`, wired at `interp_bridge.c:4246–4247`) and keep running
  compiled.** No tier-down. That is why the bodies above contain compiled MMIO stores in the
  middle of the loop (`bankc5_v2.c:1289`).
- **The 1,753 `interp_tier_dispatch_tail(...)` sites in `bankc0_part00_v2.c` whose comment says
  `MMIO remains authoritative LLE` are a different guard, not a register check.** Each is
  gated on `cpu->S >= 0x1FFBu && cpu->S < 0x6005u` — a **stack-pointer** range check, which
  `cpu_state.h:73` documents as "MMIO / expansion window is readable but is not code". It
  says: if the guest *stack* is inside the MMIO range the body cannot be trusted. That is an
  S-watermark guard, and it is **not** at any of the five sites in this doc.

So the premise "the host dropped to the interpreter at a hardware-register access and never
resumed into it" does not describe the top 5: the top 5 never tier down.

### 3.2 Why the interpreter actually runs them — reason one: declared idle-poll replay

`port/src/game_rtl.c:191–197` declares six idle-poll addresses at boot (the `FF3_NO_IDLE_POLL`
guard at `:190`, the device-poll guard `FF3_NO_DEVICE_POLL` at `:194`):

```
:191 interp_bridge_set_idle_poll(0xC00566);   // vblank flag spin (the WaitVblank body)
:192 interp_bridge_set_idle_poll(0x7E7206);   // WRAM flag spin (decompressed cutscene program)
:193 interp_bridge_set_idle_poll(0xC11A26);   // battle vblank flag spin
:195   interp_bridge_set_idle_poll(0xC501B5); // SPC700 ack
:196   interp_bridge_set_idle_poll(0xC506AF); // SPC700 ack
:197   interp_bridge_set_idle_poll(0xC500A3); // SPC700 ack ($2140)
```

`interp_bridge_set_idle_poll` (`interp_bridge.c:251–258`) registers them; the replay is
`interp_bridge.c:2889–2997`. Once the host sees two identical state-hash laps at a declared PC,
it **replays the lap in the interpreter** until the value changes, the step cap bites, or the
master deadline arrives — including re-reading the APU port live each lap (the `device_poll`
branch, `interp_bridge.c:2943–2953`). The loop's own compiled body is never entered; the
interpreter charges the loop's instructions **on purpose**.

- **`$C00566` is the declared poll** (`:191`); **`$C00564`/`$C00568` are its own lap** —
  `L_0564` is the loop head, `L_0566` the load, `L_0568` the `beq` back edge.
- **`$C500A3` is the declared poll** (`:197`); **`$C500A6` is its `bne` back edge.**
- **`$7E769F` is *not* declared.** It is a WRAM countdown loop and is interpreted for the
  second reason below.

The poll class is the same work `docs/research/21 §7` sizes (~12% of cycles) — but the
`docs/research/23` table puts it on a **separate** row from the mid-extent row, so the mid-extent
row reads as if the poll were not part of it. It is mostly poll: 4 of the 5 top sites are the
declared poll or its own back edge.

### 3.3 Why the interpreter runs `$7E769F` — reason two: resume refuses RAM banks

`cpu_aot_resume_fn` (`cpu_state.c:1429–1433`) refuses banks `$7E`/`$7F` — the resume table belongs
to the stock program only:

```c
if (s_program_dispatch || !g_aot_resume_count || cpu->emulation || bank == 0x7E || bank == 0x7F)
    return NULL;
```

`$7E769F` **is** in the resume table (`port/src/gen/dispatch_v2.c:173447: {0x7E769Fu, 0,
bank_7E_768F_M0X0, 0}`), but the lookup excludes it before consulting that entry. The body is
compiled and correct; the host declines to resume into it because it is RAM code. That is a
design restriction, not a missing record and not a tier-down.

### 3.4 The resume machinery itself: enabled, default on, and worth 0.75 points

- **Default:** `aot_resume_on()` — `interp_bridge.c:1425–1437`:
  `g_aot_resume_count && !(SNESRECOMP_AOT_RESUME=='0') && lle_yield_bounce_enabled() &&
  !(SNESRECOMP_LLE_INTERP_TARGET_FILE)`. The `SNESRECOMP_AOT_RESUME` **env** kills it at
  runtime (default: unset → on). `SNESRECOMP_LLE_BOUNCE` defaults to 1 via
  `SNESRECOMP_LLE_BOUNCE_DEFAULT` (`interp_bridge.c:1899–1912`).
- **In the binary under test:** `g_aot_resume_count` read from `.rodata` at `0x84acb40` =
  **286,403** (little-endian `c35e0400`), matching `port/src/gen/dispatch_v2.c:320194`.
  So the build under test **is** a resumed build; `--aot-resume` is a **generation** flag, and
  the committed recipe already sets it (`aot_resume = true`).
- **`tools/save-corpus-run.sh` sets no `SNESRECOMP_*` variable at all** (only `TAS_SRAM`,
  `TAS_INPUT`, `FF3_INPUT_OFFSET`, `:20–22`). `tools/tas-run.sh` sets `FF3_INPUT_FILE`,
  `FF3_INPUT_OFFSET=212`, `FF3_INTERP_STATS`, `FF3_FRAMECLK`, optional `SNESRECOMP_COVERAGE_DIR`
  (`:52–54`) — never the resume env.
- **Decision sites:** the unwind arms the records (`interp_bridge.c:1504–1512` / `:1443–1489`);
  the next step consumes them (`interp_bridge.c:3506–3530`, `goto aot_bounce` at
  `:3530`/`:3808`, the paired take at `:3868–3869`); the fallback trigger is the
  per-boundary `interp_bridge_lle_master_deadline_reached` (`interp_bridge.c:1714`) plus the
  handback state machine (`interp_bridge.c:3505–3560`); the tier-down entry is
  `interp_tier_dispatch_tail` (`interp_bridge.c:4679`).

**So the thing the assignment asked step 4 to measure is already measured:** the 12-04 entry
(`docs/status/2026-12-01-phase0-1.md:703`) gates resume on/off on the hour TAS — 7.96% with,
8.71% without, i.e. **0.75 points of the whole interpreted share**, not 48.2.

## 4. The split (step 5)

| class | share of the 48.2% mid-extent row | resume is the lever? |
|---|---|---|
| (i) declared idle-poll replay (`interp_bridge.c:2889` + `game_rtl.c:191–197`) | **dominant** — 4 of the 5 top sites are this (the poll, its lap, its back edge) | **no** — designed behaviour; `docs/research/21 §7` |
| (ii) WRAM-code body (`$7E76xx` family) | small but real: the 11-instruction `7E768F` node and its `7E75xx` friends | **no** — `cpu_state.c:1433` refuses the resume by design |
| (iii) deadline-unwind mid-body whose record was not taken (or was consumed by a handback) | **not separable from a static join** — the manifest says the address is interpreted; it does not say why | **this is the only one resume could address** |

The table's `sites` column (2,939) is the universe of (i)+(ii)+(iii). A static manifest join
cannot split (i) from (iii); the mechanism's own diagnostics do — `SNESRECOMP_AOT_RESUME_LOG=1`
(`interp_bridge.c:1559–1563`) logs every push/take and is the cheapest next measurement, and it
is the only thing that tells you whether (iii) is 0.1% or 20%.

**For the top 5 sites the split is (i) 4/5 by instruction count and (ii) 1/5; (iii) is 0. They
are 100% (a) — the C exists and the host deliberately does not run it — 0% (b).**

## 5. The experiment I did not run, and why

Step 4 (boot replay on a port above 8900, as-is vs with resume enabled) is **not run**: the
budget forced me to stop short of an extra run, and the evidence says the answer does not
depend on it. Resume is already on in the binary under test (§3.4), the 0.75-point gate for it
was measured on 2026-12-04 (`docs/status/2026-12-01-phase0-1.md:703`), and the top 5 are not
resume targets at all. A run would also have shared the cores with the live co-sim (pids
82948/82950, untouched) and the in-flight `pt3` capture — the two things the brief said not to
disturb.

The private copy I staged (`build/midextent/`, with `runA`/`runB` and zero SRAM) is unused;
the whole run directory can be deleted.

## 6. What to do with the 48.2% number and the README priority row

The row is **wrong** — it was set on the assumption that 48.2% mid-extent is one lever, a host
resume bug. Correctly:

1. **The mid-extent row is dominated by the declared idle-poll class**, the same work
  `docs/research/21 §7` already sizes. The two tables measure the same addresses and the
  mid-extent row hides that. Its lever is "remove the poll declarations / replace the waits
  with something the host can run compiled" — a game-side design change, not a fork fix.
2. **The resume lever is already paid for and enabled** — 0.75 points, the smallest of the
  three things the row bundles.
3. **The two big classes are UNCOVERED (32%) and `lle_only` (19%)** — genuinely blocked by
  analysis/discovery, exactly as the row's own table says.

**Point the README priority row at the UNCOVERED class first, `lle_only` second, and the
mid-extent row only with the caveat "mostly declared idle-poll replay; the resume lever is
already enabled and worth ~0.75 points".** The `$C3` exit-facts and width-class conclusions
stand on their own; the mid-extent sizing was what was wrong, not the gate discipline that
closed them.

## 7. Open question for the next pass

Whether (iii) — deadline-unwind frames whose records were not taken — is a large share of the
48.2% is **not** answerable from a static join. It needs the resume log on a story-corpus save
(or the boot replay): `SNESRECOMP_AOT_RESUME_LOG=1` counts pushes against takes. If pushes
substantially exceed takes, the doc's lever ranking is worth revisiting for the tail (not the
top 5). If they match, the 48.2% is (i)/(ii) and the whole row is a design story.

## 8. Reproduction (all read-only)

```bash
# 1. Manifest: top-5 site -> tightest node + all covering nodes
python3 - <<'PY'
import json; m=json.load(open('port/src/gen/program_manifest.json')); nodes=m['nodes']
for s in (0xC00568,0xC00566,0xC500A6,0xC500A3,0x7E769F):
    print(f'${s:06X}')
    for k,n in nodes.items():
        if n['min_pc24']<=s<=n['max_pc24']:
            print(' ',k,n['disposition'],n['instruction_count'],hex(n['min_pc24']),hex(n['max_pc24']),n['reasons'])
PY

# 2. Emitted symbols for the entries (named, not bank_<BANK>_<ADDR>)
nm build/port-ctrl/build/FinalFantasyIiiSNESRecomp \
  | grep -E ' T (WaitVblank_M1X0|InitSound_ext_M1X0|bank_7E_768F_M0X0)$'

# 3. Resume table size in the binary + its own copy in the emitted table
objdump -s -j .rodata --start-address=0x84acb40 --stop-address=0x84acb48 \
  build/port-ctrl/build/FinalFantasyIiiSNESRecomp          # 0x00045ec3 = 286403
grep -n "g_aot_resume_count" port/src/gen/dispatch_v2.c      # 320194

# 4. The C blocks the addresses sit in
grep -n "L_0564_M1X0\|L_0566_M1X0\|L_0568_M1X0" port/src/gen/bankc0_part00_v2.c
grep -n "L_00A0_M1X0\|L_00A3_M1X0\|L_00A6_M1X0" port/src/gen/bankc5_v2.c
grep -n "L_769F_M0X0" port/src/gen/bank7e_v2.c

# 5. The poll declarations, and the resume-table entries for the sites
grep -n "interp_bridge_set_idle_poll" port/src/game_rtl.c
grep -n "0xC00568u, 2, WaitVblank\|0xC500A3u, 2, InitSound\|0x7E769Fu" port/src/gen/dispatch_v2.c

# 6. The bridge machinery (line numbers above)
grep -n "aot_resume_on\|interp_tier_dispatch_tail\|interp_bridge_lle_master_deadline_reached\|idle_poll" \
  external/snesrecomp/runner/src/snes/interp_bridge.c | head -40
```

**One thing to know about the inputs:** `build/port-ctrl/src/gen/*.c` (the C linked into the
binary) is a 14:53/14:54 generation — 18–21 min older than the working tree's 15:12–15:14
regeneration — and for `bankc0_part00_v2.c` / `bankc1_part0f_v2.c` it differs from the working
tree. `bankc5_v2.c` and `dispatch_v2.c` are md5-identical. The three sites above are unaffected
(`$C500A*` and `$7E769F` read identically in both copies; the `bankc0` differences are elsewhere
in the tree), and the 14:54 copy is the one that reproduces the 2.2640% the corpus reports.
