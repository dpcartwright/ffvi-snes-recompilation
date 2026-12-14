# 75 — `truncated_call_continuation` on the t11 rung: what the caller's continuation can and cannot buy

**Answer first — a clean negative on the lever as named, and a real but non-self-checking
positive on one fact form.**

- **There is no caller-side fact slot to feed.** `truncated_call_continuation` comes from
  one predicate, `analyze.rs:663-685`:

  ```rust
  matches!(decoded.insn.mnem, "JSR" | "JSL")
      && !decoded.insn.terminal_jsr
      && !tail_dispatch
      && decoded.successors.is_empty()
  ```

  "Successor empty" is decided in exactly one place, `labeled_successors`
  (`decoder.rs:889-991`): for `JSR`/`JSL` a fall-through successor exists **only** when
  the callee's exit widths are known — exact fact `decoder.rs:917-932`, set-fork
  `decoder.rs:934-968` — otherwise, with the run's `stop_on_unknown_callee_exit`
  (`true`: `analyze.rs:1450`) it records `(site,target,m,x)` and returns **no
  successor** (`decoder.rs:971-978`). So a "continuation fact" can only ever be a
  callee-**exit** fact written from a caller-side witness; the analyzer has no second
  mechanism. Which also means the *only* way a returning call stays wrong forever is
  writing a `terminal_jsr` on it (`decoder.rs:681`, and `cfg.rs:627`/`cfg.rs:648`).

- **Can the caller's continuation be that witness for the 1137?** 571 of the 595 blocked
  callee-variants are entered by callers whose post-call code reveals one consistent
  width; turning that into `exit_mx_variant` lines **moves `lle_only` 1486 → 832** and
  clears 667 of the 1387 trunc-blocked callers. But of the 595 targets, only **56
  edges (~4 %)** get *both* widths from the continuation; the other 1356 reveal one and
  the second width rests on a **preservation assumption** (the callee left it alone) that
  the continuation does not prove. That assumption is where a wrong line re-censors the
  caller — measured: asserting only the 15 *new-width* facts **worsens** the rung
  (`lle_only 1486 → 1505`, trunc 1387 → 1402). The rung cannot check any of it, because
  **0 of the 595 blocked callee-variants is a node here**, so no independent exit exists
  to agree with (`holdout: agree 0 / disagree 0 / silent 571`). The lever is real; the
  *method* it rests on is not verifiable on this rung, and one variant of it demonstrably
  bites.

## Summary table — one honest number per fact form

| fact form | what the continuation actually proves | callers still `lle_only` (cleared of 1387) |
|---|---|---:|
| `exit_mx_variant` with **both** widths the walk reveals (56 edges, ~45 nodes) | the fact *is* the walk's output — correct by construction | ~45 (not isolated; subset of the row below) |
| `exit_mx_variant`, one revealed + one **preserved** (571 of 595; 553 land on a declared bank) | the *other* width is assumed unchanged — not a witness | **720 (667 cleared)** |
| `exit_mx_set` 2-exit padded to satisfy `cfg.rs:1013` | the second exit is a guess, so every fork is half-fake | 1766 (−379, **worse**) |
| nothing — `terminal_jsr`/`noreturn_jsr` | doesn't apply: only 82/828 continuations *are* returns, 730 are ordinary code | 0 cleared |
| nothing — callee body never reached | `stop:JSR` 687 + `left_rom_window` 174 edges: continuation reveals nothing | n/a |

## Numbers

Baseline rung = `recomp_t11` + `--all-cfg-roots` (run F, control; manifest byte-identical
to committed `t11.json` by `cmp`). Facts = the 571 single-width entries of
`continuation-facts.json` → `exit_mx_variant` lines.

| run | facts added | nodes | aot | lle_only | trunc | unprot_callee_exit | unprot_call |
|---|---:|---:|---:|---:|---:|---:|---:|
| F control | 0 | 9847 | 8361 | **1486** | 1387 | 1137 | 1412 |
| B 571 facts, by file bank | 553 | 10062 | 8938 | **1124** | 1017 | 676 | 906 |
| C 571 facts via `bankc3.cfg` | 571 | 10174 | 9342 | **832** | 720 | 405 | 417 |
| G 15 width-changing facts only | 15 | 9866 | 8361 | 1505 | 1402 | 1138 | 1412 |
| H `exit_mx_set` singletons (2-pad) | 571 | 11109 | 8867 | **2242** | 1766 | 1148 | 1638 |
| K M1 `exit_mx_variant` lines (doc 67, `$C3`) | 340 | 9847 | 8361 | **1486** | 1387 | 1137 | 1412 |

Reason-census delta in the best rung (C), from exact set arithmetic on the manifests:
`truncated_call_continuation` 1387 → 720 (−667; 315 of them trunc-only),
`unproven_callee_exit` 1137 → 405 (−732; all callers carry both reasons here — the
baseline's 250 trunc-only are cleared by construction), unproven_call edges 1412 → 417
(−995). `lle_only` 1486 → 832 (−654) with node count 9847 → 10174 (+327 newly
reachable). `poison` 107 → 119: acceptable at analysis level only — no emit/build/co-sim
ran (per the brief), and the emitter gate is exactly the thing `t8u` measured as the price
of a wrong fact (docs/62 §1.4: 253 regressions, 29 lost keys).

Run K is the one I most want Main to read: **340 body-anchored `exit_mx_variant` lines
from doc 67's M1 recovery (the `$C3` block) change the rung by exactly zero nodes, zero
reasons, zero lines.** They are well-formed, they parse, the analyzer ingests them, and
on this rung they do nothing. Whatever else M1 is for, the caller-backlog is not its
payoff.

## What the caller continuation actually yields

Walk per edge, decoding the hack's own bytes with the repo's canonical decoder
(`snes65816.py` `e7a43f60…5df587`, LoROM; 1412/1412 ranges map inside the image):

```
stop:JSR 687   stop:RTS 340   left_rom_window 174   stop:JMP 103   stop:BRA 28   both 56   stop:JSL 24
```

`both` = 56; the revealers are real and narrow (`0xA0 ×48, 0xA9 ×56, 0xE0 ×4, 0xA2/C0 ×5`).
Call-site operand identity: 826/828 sites' JSR/JSL operand low-16 equals the manifest
target (2 JSR mismatch); 730 of 828 continuations are ordinary ops, 82 are returns,
16 jumps — so `terminal_jsr` is nearly never correct on this population (and is 0/0
declared today).

The width-observation witness (caller entry widths per callee variant, which the walk's
absence forces me to use for the bulk): **571/595 single-width**, of which **556 equal
the callee's own variant width** (so the asserted fact asserts nothing the call doesn't
already require) and **15 are width changes** (the only information-new subset, and the
measured one that hurts). 24 disagree (correctly refused, e.g. `031174:M1X0` entered at
M0X0 23 times and M1X0 23 more) — the vanilla guard refuses them and the refusal is what
a wrong line would otherwise hide.

## Verdict

The caller's continuation is a **narrow** witness with a wide assumption attached: the
~4 % of edges whose both widths it reveals are free; the rest ride on preservation and
**demonstrably bite** when the callee really does change the width (run G). For a rung
that must ship, the 15 width-changing and the 24 disputed targets should be the gate, not
the volume: run those first and `lle_only` going up, not down, is the signal. To make
the 1356 single-reveal facts safe, cross them with a rooted callee (`--root <pc>:m:x`,
`docs/research/59` `tools/why_lle.py`) and keep only the lines whose callee-derived exit
agrees — which is docs/66 M2, and it's the only way to turn this from a
1124-to-832 lever into something defensible.

## Method (verbatim, <build-host>)

Log in with the deploy key and remote account, then `bash -s` (banner lines filtered
by the login path; never touched). Population (from `analysis1-t11/manifests/t11.json`): 1387 trunc nodes,
1137 with both reasons (the brief's 1137), 1412 edges, 828 sites, 595 target variants;
`caller_nodes_that_are_roots 1257`. Runs F/B/C/G/H issued as
`bin/snesrecomp-analyze --rom romhack-1.7.sfc --cfg-dir cfg<T> --manifest manifest_<T>.json
--max-insns 4096 --max-nodes 200000 --all-cfg-roots` against an analyzer
(`a8e4f5f6…48f134`) whose checksum was verified at run start and again after close.
Link-closure, the acceptance gate, run on the unchanged emit path:
`emitA` (control) 52 TU / 601 def / 601 called / **0 dangling**; `emitC` 53 TU / 579 def /
579 called / **0 dangling**; committed-tree `emit_t11` 259 TU / 8361 / 0 dangling. All
closures clean (emit consumes a fresh analysis; `--all-cfg-roots` is a
`v2_analyze.py`-side flag, not an analyzer arg, so emit's own rung numbers — 9 roots,
579/601 defs — are its default analysis, and I report those closures as evidence of
well-formedness, not as run-C's rung effect).
