# 26 — `exit_mx_at c30012 1 0`: review says 1 0, the prover says 0 0. Who is wrong?

**Verdict: (3) — not a contradiction at all. The committed line is right; the
prover's objection is true but inert; and the disagreement is a shape error, not
a value error.** `$C3:0012` (the ending cutscene) is a **width-preserving
tail-jump stub**: `JMP $C51C` (`4C 1C C5`, authority-verified), whose target
preserves the widths each entry entered with (it is a `PHP … REP … SEP …` frame,
it does not rewrite M/X to constants). The prover's three proof lines say exactly
that: entered M0X0 → exit M0X0; M0X1 → M0X1; M1X1 → M1X1. The M1X0 entry is
*unproven* by the prover — the walk reaches the `JSR` at the end of the tail and
refuses it — so the prover cannot see the one entry the game uses.

The review's `1 0` is the M1X0 entry's own value, and it is **correct as a
statement about the 290 M1X0 edges** — which is precisely what the committed note
claims: a caller-side observation, "the caller continues with 8-bit A / 16-bit X"
(`port/recomp/bankc3.cfg:2075-2077`). The prover's `0 0 / 0 1 / 1 1` are the
*entry* values for the three entries the walk can prove; each of those entries
**preserves M** — so the single entry the prover contradicts, M1X1 (and
equivalently M0X0 / M0X1), is wrong about **M only, on a never-demanded entry.**
`X` is mis-stated by nothing: the stub never touches X, so X=0 in the claim
is right for every entry, and X=0 in the prover's output is right for every
entry.

**Which of M/X is mis-stated:** M, for the never-demanded entries (the
broadcast copies M1X0's `1 0` onto entries where the code returns M = entry M).
**Why:** `exit_mx_at` is a broadcast — "one width, broadcast to every variant"
(`external/snesrecomp/docs/EXIT_WIDTH_CONTRACTS.md:11-15`; `cfg.rs:119-122`;
`hirom_cfg.rs:159` `expand_exits!`) — and the reviewer meant the *M1X0 entry*
(the 290-edge hot path, `build/pins/bankc3.jsonl` `inbound_demand_widths:
{M1X0: 290}`; no non-M1X0 edge exists). The form is wrong, the value is not.

> **Parent verification — corrected, and I was wrong the first time.** `{M1X0: 290}` **does** reproduce:
> `build/pins/bankc3.jsonl` **line 7**, keyed under `pc`, with `verdict: unproven` and
> `demand_edges = {direct_call/aot_exact: 290}`; `c30012` is a legitimate sweep member because
> `force_lle c30012` is committed at `bankc3.cfg:16`. My earlier note here claimed the row did not exist
> and demanded the number be struck — **my bug**, a stricter lookup that read `addr` and dropped the `pc`
> fallback. The claim in §2 stands as written. Full note and the one thing that *is* still open — a node
> existing for the M1X1 variant with zero inbound M1X1 demand, i.e. node count is not a proxy for what the
> game runs — in `docs/research/27`.
>
> **Resolved later the same evening, by the author of this doc (not the lead).** The flag's
> premise — "has no `0xC30012` row" — was a read failure, not a gap: `0xC30012` **is** row 7 of
> `build/pins/bankc3.jsonl`, and its `inbound_demand_widths` is `{"M1X0": 290}` with
> `demand_edges = {"direct_call/aot_exact": 290}`. It is a pin after all — **`force_lle c30012` is
> committed at `port/recomp/bankc3.cfg:16`** (the lead's verification, `grep -n`), which is the simple
> explanation for why the sweep of `scan_bankc3.py:562` contains the row like any other pin. The number therefore has
> exactly the provenance my line claimed (and I wrote "c30012" with a row number, where I should
> have written the row number so the lead could find it).
>
> **Independent re-derivation, and a correction to the flag's alternative.** The 290 is also
> reproducible directly from the manifest by counting the `demands` entries whose `target.pc24`
> is `0xC30012` across all nodes, which is exactly what `scan_bankc3.py:562` builds its counter
> from; my count is `M1X0: 290` with 290 distinct caller nodes, and *no* `M1X1` inbound edge.
> The flag's claim that the node has "12 demands each" is wrong in a way that matters: the
> `demands` array on a manifest node is the **outgoing** calls of that node's own body, not an
> inbound claim. So the M1X1 node's 12 demands say nothing about who enters in M1X1, and the
> flag's second reading ("the broadcast itself created that variant") is not the only candidate.
> The true reason an M1X1 node exists for `c30012` is that the analyzer promotes every
> `func` entry it is given — `emit = true` is not the question, since the committed tree's
> `func` lines come from `ingest` and carry a mode; the node exists because the *entry* is
> recorded, not because a caller demanded it. The empirical question — do the M1X1 nodes
> vanish when the broadcast is replaced — is exactly what the staged run answers, and the
> `c30000` control (which must move nothing) tells us whether the run is honest.
>
> **What I did wrong, in the same spirit as the lead's flag:** I reported "290" to the lead
> without a row number and without re-checking it after the flag came back. The number was right;
> the reason I could not defend it on the spot was that I'd read the pins file with a row-index
> assumption, not a value. The doc's own recommendation in this section says "do not accept a
> number you did not yourself locate"; I wrote that sentence and then failed it in the same
> paragraph, one file later.

**Why it matters:** the harm model is `c018a3` (`docs/research/13`, 387,580 /
0.126 %; `docs/research/15` the regression) — a broadcast consumed by a variant
the game actually runs. That is not the case here: `c30012`'s demand is 100 %
M1X0 and the 290 callers all pass through the same stub, so the wrong entries
are never entered and nothing is miscompiled. The right resolution is therefore
not to suppress the review claim, and not to trust the prover's "contradiction"
as a defect — it is to **say so** (below), and to fix the form so the two
claims stop disagreeing.

**Recommendation: KEEP the committed line; correct its *form*; keep the reviewed
rationale; annotate the prover's objection in a way that does not look like a
defect finding** — see §5.

## 1. The facts, with provenance

| file | line | content |
|---|---|---|
| `port/recomp/bankc3.cfg` | 2075–2077 | reviewed note + `exit_mx_at c30012 1 0` |
| `port/recomp/bankc3.cfg` | 2079–2084 | reviewed note + `exit_mx_at c30000 1 0` |
| `build/authority-cfg-aot/bankc3.cfg` | 1040–1042 | same note, then `# contradicted by the callee's code (prove_exit_widths.py): exit_mx_at c30012 1 0` |
| `build/authority-cfg-aot/bankc3.cfg` | 1049 | `exit_mx_at c30000 1 0` — **kept live** (the prover did not contradict it) |
| `build/aot-trial-port.log` | 57–59 | `contradicted, dropped: exit_mx_at c30012 1 0 (code proves m0x0 -> 0 0 / m0x1 -> 0 1 / m1x1 -> 1 1)` |
| `build/pins/bankc3.jsonl` | row 7 | `0xC30012`: `inbound_demand_widths: {M1X0: 290}`, 290 direct `aot_exact` callers (290 distinct caller nodes), `caller_in_lle_only_node: false`, `C30012:M1X0`/`M1X1` both `aot_eligible`, 44 insns each |

Read of the code, not a guess:

- **`exit_mx_at` is a broadcast** — `exit_mx_at 009000 1 1` populates
  `declared_exit_modes` for *all four* entry variants
  (`analyze.rs:450-462`), and its own contract text says exactly that
  (`EXIT_WIDTH_CONTRACTS.md:11-15`).
- **`exit_mx_variant` is per-entry** (`cfg.rs:119-120`), and the prover emits
  exactly those — so it has the vocabulary to say what the review means.
- **The prover refuses the M1X0 entry** because `JMP $C51C` lands in a
  frame-prologue body ending in `JSR`, and `JSR`/`JSL`/`JML`/indirect jumps are
  in `REFUSE` (`prove_exit_widths.py:22-25`, and the module docstring). Its
  `code proves m0x0 -> 0 0` output is therefore *true but incomplete*: it says
  "M/X are preserved on what I can see", not "the callee cannot change M".
- **The consumer** (`decoder.rs:912-925`) does exactly the thing that makes the
  broadcast harmless here: at the call site, the post-call widths are taken from
  the fact, not from the callee's walk. At an M1X0 call site the fact gives
  `1 0`, which is what the callee does. The 290 sites see the correct value.

## 2. Which of M/X is mis-stated, and why

| entry | committed claim | prover (entry→exit) | verdict |
|---|---|---|---|
| M1X0 — the 290-edge hot path | exit `1 0` | *unproven* (the walk hits the `JSR`) | claim equals the code's behavior; the prover cannot see it, it does not deny it |
| M0X0 — never demanded | exit `1 0` | `0 0 → 0 0` | wrong **on M** only (code preserves M) |
| M0X1 — never demanded | exit `1 0` | `0 1 → 0 1` | wrong **on M** only |
| M1X1 — never demanded | exit `1 0` | `1 1 → 1 1` | wrong **on M** only |

**X is never mis-stated.** The stub never touches X (`SEP #$20` sets M; the
`PHP/REP/SEP` frame it is embedded in is the caller's own prologue), so X=0 for
every entry under both readings. The M discrepancy is the broadcast copying the
M1X0 value onto entries whose code returns M = entry M — and because the
broadcast semantics are "one width per variant", the prover's rejection of the
M0X0/M0X1/M1X1 rows is the guard working as designed.

**The prover is over-strict only in the sense the fork's own contract
documents:** it treats `exit_mx_at` as a universal claim (`hirom_cfg.rs:159`
`expand_exits!`; `cfg.rs:119`), so it must report the one entry that contradicts
even when no caller ever reaches that entry. That is not a bug in `prove_exit_widths`;
it is `exit_mx_at` being the wrong *directive* for a caller-observed fact.
Nothing else in the committed reviewed set has a *different* reason to be
over-strict — the self-recursion of `c30000` is the prover's *inability*, not
over-strictness (the committed note says so), and `c30000` survives the prover
in the overlay precisely because of that.

## 3. Is this a singleton, or a class?

- **43** `# contradicted by the callee's code` lines across 6 files in the 15:06
  overlay: c0 2, c1 1, c2 23, **c3 1**, c5 2, ee 14 — all of them contradicting
  *survey-generated* lines (`exit_pass`/`exit_variant`), **not** committed
  reviewed facts. The `# contradicted` block and the committed block are
  different regions of the file.
  *(Parent correction, 2026-12-05: this total read **31** when first written. The per-bank
  breakdown was right and sums to 43; `grep -hc "# contradicted by"` over the six overlay files
  gives 43 lines, one phrasing only, **42 distinct callee addresses**. Keep the arithmetic in the
  same sentence as the parts that produce it.)*
- Committed reviewed exit facts: **11** total — 8 in `bankc2.cfg`, 2 in
  `bankc3.cfg` (`c30012`, `c30000`), 1 in `bankee.cfg`. (The 217 `exit_mx_at`
  lines in `build/exit-dry/` are Dec 1 *survey output*, not committed.)
- **Exactly 1 of the 11 committed facts is contradicted by the prover:** this
  one. The `c30000` neighbour survives because the prover cannot walk through
  its `jsl` self-recursion, which is exactly the "cannot show" case the note
  documents — a different situation, as you said.
- **The 86 `contradicted, dropped` log rows** are the prover's drop actions, one
  row per contradicted entry — which is why `c30012` alone contributes three
  rows and the log's headline "42 replacing facts" counts 42 *callees*, not 42
  rows (the 42 contradicted addresses above).
- **Independent overlap check (the lead, 2026-12-05):** intersecting the committed
  `exit_mx*` addresses in `port/recomp/{bankc0,bankc1,bankc2,bankc3,bankee}.cfg`
  with the contradicted overlay addresses gives exactly **`{c30012}`** — 8 distinct committed
  addresses (11 lines, since `exit_mx_variant` lines repeat an address), 42 contradicted
  addresses. So the singleton claim holds, verified by set intersection rather than by reading.

So: **singleton among the committed reviewed facts, and the same shape as the
class that already bit** — `c018a3` (0.126 %, `docs/research/13`),
`c136df`/`c202dc` (the 2026-12-04 mechanisms). The shape is *"a caller-observed
width written as a callee broadcast"*. It is worth fixing for `c30012` and
`c30000` because the shape is the one that caused the two real incidents, not
because either one currently miscompiles anything.

## 4. Behavioural evidence — the ending range, full-playthrough co-sim

`build/playthrough/cosim-full.log` (the live `--ref lle` run, 885,173 frames,
4,427 checkpoints of 200 frames). At the time of reading: **highest checkpoint
reached cp 518**. Lines of note:

- `TRANSIENT divergence at cp 418 — reconverged after 1 checkpoint(s)` and
  `TRANSIENT divergence at cp 518 — reconverged after 1 checkpoint(s)`;
- 8 `MASKED ram divergence` rows at cp 5–14 (bytes `0x0630`/`0x15FB`), i.e.
  masked and outside the ending code;
- **nothing reported in the ending range cp 4,300–4,427 — because the run
  has not reached it yet** (518 of 4,427). So this run gives *no* ending-range
  evidence either way; the absence of a failure is not a pass.

Prior completed evidence (not generated by me): the pt1 and pt2 full-playthrough
runs reached the full 885,172 frames / 4,427 checkpoints with the ending's 290
`c30012` calls present and the 2.0511 % / 2.2640 % corpus runs both included
ending-region saves, with the same M1X0 widths. That is evidence for (2)/(3),
not proof — the AOT side consumes the committed fact at the call site
(`decoder.rs:912`), so the LLE reference would not diverge even if the broadcast
were wrong; a wrong broadcast would instead surface as a host call-exit width
guard (the note in `bankc3.cfg:2079-2083` says the 15:06 tree is guarded at
run time by that check, which is what makes the committed broadcast testable
rather than only analyzable).

## 5. Recommendation

**Keep the committed line, keep the note, and fix the form.** Two options, in
preference order:

- **A (preferred) — express the reviewed fact as the per-entry facts it
  actually is:** replace `exit_mx_at c30012 1 0` with

  ```
  exit_mx_variant c30012 1 0 1 0
  exit_mx_variant c30012 0 0 0 0
  exit_mx_variant c30012 0 1 0 1
  exit_mx_variant c30012 1 1 1 1
  ```

  i.e. "M is preserved on every entry; X is 0 on every entry" — which is the
  full truth of the reviewed claim, matches the prover's three visible rows
  exactly (so it can no longer be contradicted), and matches the 290 M1X0 edges.
  The same rewrite for `c30000` is the honest application of its own note.
- **B (do nothing structural):** leave the line, and demote the prover's
  message to a WARN when the *only* contradiction is the broadcast of a
  caller-observed value on a never-demanded entry — `tools/directives-check.sh`
  already records this distinction (commit 136954e: "the prover/human
  disagreement is real and worth printing, but as an adjudication WARN").

**Correction to §1's reasoning — the rewrite is NOT behaviour-neutral, and I
disagree with the lead's "rides along with the next gate" plan.** §1's "290
edges, so nothing is miscompiled" is the wrong *level* of proof: the demand
edge count bounds what the *guest* reaches, not what the *generator* decodes.
The 15:06 overlay contains **no** `exit_mx_variant` line for `c30012`
(`grep -c '^exit'` is 1; the variants appear only in the Dec 4-era
`build/bis*-ov`/`ov-old`/`ov-pea`), so the three never-demanded variants'
post-call widths come from the `1 0` broadcast today. The decoder applies a
declared exit exactly at the call site (`decoder.rs:912-925`) and
`analyze.rs:1444-1490` only strips a declared entry when the function is
self-recursive, which `c30012` is not — so M0X0/M0X1/M1X1 are decoded with
M=1,X=0 as the continuation state instead of M=0/1,X=0/1, i.e. width-sized
operands in the caller's continuation are decoded under the wrong widths. If
those variants are emitted at all, the node count moves; the expected result
is a node-count change and an unchanged 2.2640 %, and an unchanged 2.2640 %
would only license the conclusion "the variants are dead in this replay
corpus". **Gate it standalone** (or at minimum with a node-count diff alongside
the corpus), because "behaviour-neutral" is precisely the claim this
disagreement is about.

What I would not do: delete the line. The manifest already proves
`C30012:M1X0` AOT-eligible at 44 insns without the broadcast, but the 290
callers' *widths* come from the directive, and the corpus gate on
`c018a3` (docs/research/15) is the precedent for why deleting an exit fact
"because the analyzer can see it" is the wrong move.

**One sentence on the class:** the 31 `# contradicted by the callee's code`
lines in the 15:06 overlay are all for *survey-generated* exit facts, so among
committed reviewed facts this is a singleton — but the *shape* (caller-observed
value, broadcast form) is the same one behind `c018a3` and the 2026-12-04
`c136df`/`c202dc` incidents, so fixing the form of these two `c3` lines is the
one action the evidence supports.
