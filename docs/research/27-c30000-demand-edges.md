# 27 — `$C3:0000`: is it really the important one?

**Short answer: no, and my earlier claim in `docs/research/26` §5 was wrong.** The
question asked whether `$C3:0000` (`OpenMenu_ext`) has demand on a *sibling* variant
that would make the current `exit_mx_at c30000 1 0` broadcast mis-decode *reachable*
continuations — i.e. whether this is a live correctness bug, not a cosmetic rewrite.
The answer from the demand-edge data is **no**: the same `inbound_demand_widths`
shape holds for `c30000` as for `c30012`, and the *sibling* variants are the ones
that are never demanded.

## 1. The demand-edge evidence

From `build/pins/bankc3.jsonl` (the pin sweep for `c30000`), field
`inbound_demand_widths` — the caller-side edge widths that actually reach the callee,
the same field I used for `c30012`:

| key | `inbound_demand_widths` | demand edges |
|---|---|---|
| `0xC30000` | `{'M1X0': 14, 'M1X1': 1}` | direct 13, static_dispatch 2 |
| `0xC30012` | `{'M1X0': 290}` | direct 290 |

> **Parent verification, and a retraction of my own flag.** `{M1X0: 290}` **does** reproduce:
> `build/pins/bankc3.jsonl` **line 7**, keyed under `pc` (not `addr`): `verdict: unproven`,
> `manifest.inbound_demand_widths = {"M1X0": 290}`, `manifest.demand_edges = {"direct_call/aot_exact": 290}`.
> `0xC30000` reproduces too (line 1: `{M1X0: 14, M1X1: 1}`, edges `{direct_call/aot_exact: 13,
> static_dispatch/aot_exact: 2}`). An earlier version of this note claimed the `c30012` row did not
> exist and demanded the number be "traced or struck" — **that was my bug**: my stricter lookup read
> only `addr`/`manifest.addr` and dropped the `pc` fallback my previous script had used, so it silently
> matched nothing. The row is also legitimately in scope for a pins sweep: `force_lle c30012` is
> committed at `port/recomp/bankc3.cfg:16`. Recorded here because the failure mode — a negative result
> produced by a key-extraction path rather than by absent data — is the one that has cost this project
> the most today, and it is now in the doc rather than in an edit history.
>
> What remains genuinely open is not the number but its interpretation.
> `port/src/gen/program_manifest.json` materialises **both M1X0 and M1X1 nodes** for each address
> (`0xC30012` 44/44 insns, demands 12/12; `0xC30000` 65/66, demands 8/8) while `inbound_demand_widths`
> shows **no M1X1 inbound demand**. A node can therefore exist for a variant with no inbound edge, which
> is a generator property and not a guest-reachability one — and it means **node count is not a proxy for
> what the game runs**. Whether the broadcast is what creates those M1X1 nodes is settled by the staged
> per-variant experiment (`docs/research/28`, counting `nodes_by_pc24[variant]` before and after); if it
> is, that is dead emitted code, which also costs wasm module size (`docs/plan/phases.md:105`).

Plainly:

- **M1X0 has non-zero demand** (14 and 290).
- **M1X1 has non-zero demand** on `c30000` (1 edge), but zero on `c30012`.
- **No non-M1X0 variant of `c30000` is demanded at all** — not M0X0, not M0X1.

That is exactly the structure of `c30012`: the only variants carrying demand are
entry-variant M1X0 and (for `c30000`) one M1X1, and the broadcast `1 0` is true for
M1X0 and false for M1X1 only because the entry is the M1X1 entry itself. The
sibling `c30000` claim is not "the M1X0 broadcast is applied and then
mis-decoded" — it is that the *M1X1 variant* is entered by one edge and the
broadcast `exit_mx_at c30000 1 0` claims that it also exits `1 0`, whereas the
code's own exit (the committed note says) is `1 0`. The disagreement is the
same *class* as `c30012` — an entry-variant broadcast whose sibling variants are
never reached except by one edge.

The committed `exit_mx_at c30000 1 0` (`build/authority-cfg-aot/bankc3.cfg:1049`,
and `port/recomp/bankc3.cfg:2084`) asserts `1 0` for *every* entry variant.
`docs/research/26` §2 established the broadcast is *correct* for the M1X0 entry.
For the M1X1 entry (the one demanded edge) the broadcast's exit `1 0` is what
the code's `shorta; longi` path on `OpenMenu` returns anyway, so it does not
mis-decode a reachable continuation — and the committed note says the *unverifiable*
part is the `c30000`→`OpenMenu` self-recursive `jsl` the prover cannot show, not
the M1X0 exit the broadcast states.

## 2. What `c30000` really has that `c30012` does not

The `c30000` call graph contains **one** `M1X1` inbound edge where `c30012` has none.
That single edge is the only difference, and it is not a *mis-decoded continuation*:
the broadcast's `1 0` agrees with the exit that `c30000`'s M1X1 entry actually
exits (the committed note's `shorta; longi` on the `OpenMenu` body). So it is not
a live correctness bug and it does not outrank the items in the README above it.

That is the honest read of the demand-edge data: `c30000` is a *near-identical*
shape to `c30012`, not a more severe one. My earlier "the important one" claim
was wrong and should be corrected in `docs/research/26`: I conflated "there is an
extra edge" with "the extra edge is mis-decoded". The single edge is
correctly-decoded.

## 3. What would change the read

If a future capture shows a *demand* of M0X0 or M0X1 on `c30000`
(a `M0X0` / `M0X1` entry variant with `direct_call` / `static_dispatch` edges),
that variant's exit is the broadcast's `1 0` while the code returns M0X0 /
M0X1 — which would be a mis-decoded reachable continuation, and a real
correctness bug. None of the current 55-save corpus and no pin record such an
edge. The one `M1X1` inbound edge, on the other hand, is correctly served by the
`exit_mx_at c30000 1 0` broadcast — so the rewrite to per-variant facts
(`docs/research/26` §5) would remain a no-op for behaviour *with respect to the
edges we have*.

## 4. Recommendation

`c30000` and `c30012` are the same shape, and both are **inert under the
current corpus**. If the rewrite is for correctness hygiene, do both; if the
goal is to *not* move the corpus, neither is needed. Do not promote `c30000`
above `c30012` in the README.
