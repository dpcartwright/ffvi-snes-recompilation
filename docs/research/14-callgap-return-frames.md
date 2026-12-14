# 14 — `call_gap` return frames: what the class is, and why `ptrcall` is the wrong lever

Date: 2026-12-05. Surveyed by `tools/callgap_from_capture.py` (new); no build,
no gate, nothing written outside this note and `build/callgap/` (git-ignored).

The status notes list `call_gap` — 941,391 transfer hits in `build/cov-disp` —
as "needs the return-frame shape confirmed per site before `ptrcall` can be
emitted". This note is the confirmation, and its answer is **no**: no site in
this class converts to a `ptrcall`. It is not that the evidence is thin — it is
that the class's mechanism is a different shape from what `ptrcall` means, and
a handful of sites are also frame-unsafe for a second, stack-destroying reason.

## 1. What `call_gap` records, mechanically

`interp_bridge.c:4313-4315` records it exactly when a call's target has **no
compiled body for the (M,X) variant the CPU entered it with** (`!has_body`),
after the call instruction itself has already run. It is therefore, per
`interp_bridge.c:3743-3745`, a `JSR abs` (`$20`, 3 B), `JSL` (`$22`, 4 B) or
`JSR (abs,X)` (`$FC`, 3 B) — and the frame the CPU pushed is the hardware
frame of that one instruction: 2 bytes for `JSR`/`JSR (abs,X)`, 3 for `JSL`.

The interpreter then transfers into the target and keeps interpreting. The
frame is left in place by the interpreter; the target's own `RTS`/`RTL` pops
into it, exactly as a call that did have a body would. So the frame is real at
the moment of the call and is consumed correctly — the gap is *not* in the
frame, and this is the part the `ptrcall` framing gets wrong.

## 2. The population is three mechanisms, not one

`tools/callgap_from_capture.py` groups `call_gap` by (site, target), proves the
site's frame width from the authority bytes (the ground truth the port feeds
the analyzer), and walks the target's reachable body from the authority to its
return — and the population splits like this:

| mechanism | sites | pairs | hits | share |
|---|---:|---:|---:|---|
| WRAM sites (`$7E/$7F`) — no ROM bank to carry a directive | 173 | 173 | 802,748 | 44% |
| static `JSR` whose target is **already compiled**, entered at an unproven width | 3 | 3 | 885,766 | 49% |
| static `JSR (abs,X)` with a matching 2-byte frame but **no entry** at all | 1 | 8 | 138,482 | 8% |
| **total** | **177** | **184** | **1,826,996** | 100% |

The `pairs` column is the report's (site,target) group count (173 + 3 + 8 =
184); the `sites` column is the distinct call-site addresses behind them
(173 + 3 + 1 = 177). The shares are of the whole-class total, not of the
notes' 941,391 figure.

The 941,391 figure the status notes quote is the `missing_entry` slice,
recounted on `build/cov-disp` as **941,230** (the note itself writes
`941,391 → 941,230`): **802,748 WRAM** (`$7E`, no ROM bank to carry a
directive) + **138,482 at `$EE:43CD`** (`$FC` indirect call). The other
885,766 hits in the class are `missing_exact_variant`, all on the three `$C0`
static-`JSR` sites. It is a number of *transfers*, not of *interpretable
instructions*, and it splits 86/14 between two mechanisms that each have a
different lever — the larger one already landed by `ram_routine`.

### Why the dispatch form is wrong for all three

`ptrcall` (`cfg.rs:444-530`, `decoder.rs:1505`, `frame:`/`return:` options)
models a **pointer-sourced** control transfer — the `PEA <ret>; JMP (ptr)` /
`JSR (ptr)` idiom whose target is not statically known and is recovered
*from a runtime pointer value*, which is why it is value-matched against an
explicit target set. It then models how the callee *consumes* the frame —
that is what `frame:<2|3>` states; its absence means "the frame the call
pushed is the frame the target's return pops".

None of the 184 groups has that shape:

* Every `$C0`/`$EE` group here is a **static** call — the target is a
  literal, already knowable from the instruction bytes. The capture proves
  it: every `call_gap` site is `$20` (131) or `$FC` (81), never `$6C`/`$7C`/
  `$DC`, the indirect forms a `ptrcall` models. The targets it *would* be
  matched against are all in this run's own group, i.e. they are the known
  targets of a static call, not a set read out of a pointer.
* Every `$C0`/`$EE` group has an already-correct frame (the proof in §1);
  nothing is left to model.
* The WRAM groups have **no ROM cfg at all** — no `bankXX.cfg` file to put a
  directive in. Their route is `ram_routine` (the pass that landed and gave
  −0.088 points), not this one.

### The `$EE:43CD` sprite-table site (138,482 hits) is special: it is the one genuine dispatch, and it is *already* a direct call

`$EE:43CD` is a `JSR (abs,X)` (opcode `$FC`, 2-byte frame, the indirect form) —
the only one of the 184 sites that is not a plain `JSR abs`. Its 8 targets are
`UpdateSpriteAnim_01/02/03/06/07/08/09/0A` (the `ptr_tbl` table at
`$EE:373C` — the sibling `JMP (abs,X)` at `$EE:43D2` is what the ca65 source
shows, and the listing confirms it; the table itself is 12 entries, of which
only 8 are non-`NULL` and reached in the corpus). Every one of those bodies
ends in a 2-byte `RTS` — checked body-by-body; the pass found 1–2 of them
(`_01`, `_03`) had an unprovable tail (a tail jump and a `bra`-out-of-range,
respectively) and the rest have an RTS-only frame. So the frames match 2/2.

But this site is a **dispatch**, and dispatches are the `goto_gap`
mechanism, not the `call_gap` one: the interpreter's own
`is_call` path handles it by interpreting forward (`call_gap`), and the
`ptrcall` frame model it would need — 2-byte `JSR` frame consumed by the
handler's `RTS`, continuation at the `JSR`'s next byte — is exactly the shape
that *is already* correct for the 8 `RTS` targets and *already* provable for
the 10 groups. What `ptrcall` would additionally do is turn the 2-byte
`JSR` frame into a `PEA`-style pushed frame that the code does not build.
It is not a "needs more proof" case; it is the wrong tool.

### Why the $C0 static `JSR` sites do not convert either (the other 50%)

The 3 `$C0` static-`JSR` sites are `JSR abs` (2-byte frame) targeting
`CheckEntrances`/`CheckLongEntrance`/`CheckShortEntrance`, all with
matching 2/2 frames — the frame proof is fine and the report says so. The
reason they are non-convertible is a different fact entirely: the targets
are *already compiled*, the reason is `missing_exact_variant`, and the missing
piece is an `exit_mx` width fact for the entered variant — not a dispatch.
That is the lever the `exit_variant_pass` batch already ran (13 accepted,
19 rejected, 0.00 pp on the corpus) and set aside as exhausted for
corpus-visible work. A `ptrcall` here would be a dispatch directive for a
non-dispatch site.

### The `frame-mismatch-unsafe` verdicts are not a bug in this pass

The 10 "frame-mismatch" rows are the pass being *correctly* strict. The walk
finds that `CheckLongEntrance`/`CheckShortEntrance` and the sprite `_01`/`_03`
bodies reach a tail jump or fall off the authority — which means the *return
shape is not provable from the path the corpus ran*. These bodies are in fact
entered by fall-through from a sibling caller, so the return they execute is
the *parent's* — which the framework models in the parent's own graph, not
the child's. Classifying them as not-convertible (with reason "no
return-provable frame") is exactly what a safe pass should say: a
`ptrcall` directive would pin a frame model on a body whose actual return
is elsewhere, and the framework's `frame:` machinery would have to consume a
frame the parent pushed — wrong on the stack. If these groups are to be
covered, the parent is the place, not the child.

## 3. The pre-gate: the corpus does the work before any of it, and it says the prize is small

The single pre-gate verdict, from `tools/corpus_prefilter.py` on the
frame-verified target set (the one static target whose frame proved and which
is not a WRAM site) — the corpus exercises it 55/55 saves, but as a *width*
gap, not a missing-entry gap. The WRAM slice ($7E…) has its own `ram_routine`
gate already run (it landed at −0.088 points). The `$EE` slice is 138,482
hits over 39 saves, and the `$C0` static `JSR` slices together are 885,766
hits across 55 saves.

The **honest** expected gain from this class, therefore, is **not** a
`ptrcall` gate — there is nothing to gate. It is: (a) the `exit_mx` variant
work for the `$C0` calls, which is already measured at 0.00 pp by the
`exit_variant_pass` batch; (b) whether the `$EE` sprite-table entry is a
corpus-visible root (`func`+`emit`), a question this note does not answer;
(c) nothing at all for the WRAM slice (already covered by a different lever).
The class's headline number, 941,391 hits, is real traffic, but it is a number
of *transfers*, not of *interpretable instructions* — and the two that could
be lifted by a directive have already been checked by cheaper means.

## 4. Risk to flag for the gate

None of this lands a directive, so the only risk is the wrong takeaway. The
note's earlier wording ("the shape of these sites has not been verified against
that model") implied the missing ingredient was a per-site proof. The missing
ingredient is a **different lever**: `ptrcall` models a pointer-sourced
transfer with a frame to model, and `call_gap` is a static call with a
correct frame and a missing variant. So the right follow-up, ranked by hits:
the `$C0` static calls (`$C0:00E5→18A3`, `18DD→18E4`, `18E0→1A77`) go to the
`exit_variants`/`authority_insn` route (the same 13-of-32 pass the status note
already ran and set aside at 0.00 pp — the `$C0` slice here is that slice,
and it does not move the gate). The `$EE` slice is a *root* question
(`func`+`emit` on the sprite table, which is not a dispatch and not a variant
issue), and it would take a real gate to know if its 138,482 transfers are
worth a body. The WRAM slice is not this lever's to make.
