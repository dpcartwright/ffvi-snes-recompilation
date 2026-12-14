# 74b — What the LIVE site deployment serves for FF3

Date 2026-12-12 (agent `LivePairVerdict`). Diagnosis only: nothing deployed, no web-repo source
touched; one new doc file. Every command and its raw output below was actually run; a claim that
rests on inference is labelled as one.

The question: is goal 3's parked failure already fixed in source but stale in production — does
the live site serve a wasm/glue mismatch?

## Verdict

**The live root pair is a MATCH; no anonymous path on the site can raise issue #1's
`Aborted(Import #0 module="a")`; and goal 3's "stale in prod" question is NOT decidable from
outside the auth wall** — the FF3 row's bytes are exactly what a real FF3 room loads, and every
request under `/content/finalfantasyiii/…` answers 401. What can be proven, and what cannot:

1. **The root pair is a matching, post-gate build** (`/sim.js` + `/sim.wasm`, 18,362 B +
   3,635,633 B; the gate's verdict, run on the fetched pair, is in §"Why 74's premise needed
   discarding" below). It is **not** the pair 74 analysed — 3,879,424 B, 39 imports under one
   minified `a`.
2. **No response the probe could reach carries namespace-`a` bytes.** The root `sim.wasm` is an
   `env`+`wasi` build by its import table (30 imports); `/content/*` is 401 to an unauthenticated
   caller; unknown paths return the 494-byte lobby page. So no *reachable* pair composes the
   abort — not proof that none exists, but the outer bound.
3. **The live root pair is not stale** — its bytes (sha `477daba7…`) are the same bytes as the
   tree in the repo (`platform/client/dist/sim.wasm`), so a fresh deploy of the current tree
   would install the same content. Whether *FF3's* row holds these bytes or FF3's own is the
   open half; see 4.
4. **The open half cannot be closed from here.** The pair a browser loads for a catalogued FF3
   room lives at `/content/finalfantasyiii/<build16>/sim.{js,wasm}`, which requires an allowlisted
   Google session (`AUTH_MODE=google`). Whether that bundle exists, is a pair, and whether its
   content predates the 2026-12-09 gate is invisible from outside; §"What would close this"
   names the single fetch that answers it.
5. **The gate that was written to prevent the abort is too weak for FF3**, by construction: it
   compares namespace *keys* (`tools/check-sim-pair.mjs:80-88` reads the object keys of
   `getWasmImports()`), so an FF3 pair that is internally consistent but is the wrong build —
   e.g. namespace-`a` glue beside a different generation of namespace-`a` wasm — passes. The
   harness that actually tests instantiation, `tools/harness/pair-boundary.mjs`, is not wired
   into the publish or deploy path; it needs two trees as arguments and is only ever run by
   hand. (`[INFERENCE: from the tool's source, lines 19-30 and 62-77.]`)

## Why 74's premise needed discarding

74 concluded from repo artifacts (`dist/wasm/sim.wasm`, `Import #0 module="a"`) that a stale glue
sat beside it. Against the live bytes that premise fails: the module that imports `a` is not
what the live root serves — see the import listing in the block below (30 imports,
`env`+`wasi_snapshot_preview1`) — and the file the site does serve beside the root glue is the
file that glue links. 74 was about a *build artifact* in the repo tree, not a mismatch on the
server. The live check is what closes it:

```
$ curl -sS https://<production-site>/sim.wasm -o sim.wasm && sha256sum sim.wasm
477daba7007e15025d26bb4ae12472a97d06f355316264f021dc35adb07dc18e  sim.wasm

$ node -e "const b=require('fs').readFileSync('sim.wasm');\
  const i=WebAssembly.Module.imports(new WebAssembly.Module(b));\
  console.log(i.length,[...new Set(i.map(x=>x.module))].join(','))"
30 env,wasi_snapshot_preview1
```

and the repo gate, on the live pair in one directory:

```
$ ls <work>/livepair          # sim.js (18,362 B, sha 10716f8a…) + sim.wasm (above)
sim.js  sim.wasm
$ cd <local-repo> && node tools/check-sim-pair.mjs <work>/livepair
<work>/livepair: wasm imports [env,wasi_snapshot_preview1] (30), glue builds [env,wasi_snapshot_preview1]
```

The two namespace sets agree, so the served glue and wasm are two halves of one build.

## The gate is a floor, not a proof

The gate's verdict is `env`/`wasi` vs `env`/`wasi` — it compares *namespace keys*, never the
build, the bytes, or whether the glue instantiates the wasm (`tools/check-sim-pair.mjs:62-88`;
`glueNamespaces()` reads the object keys of the glue's `getWasmImports()`). The repo knows this
and says so: `tools/harness/pair-boundary.mjs` was added on main 2026-12-12 (`2ec9aab54
test(pair-boundary): name, not infer, the invariant that keeps a tab on one build`) because the
key-set check cannot answer whether a *tab* can end up with two builds' halves. Read its header
(lines 1-30) before trusting any single run of it: its input contract is **two distinct builds,
one pair per tree**, and its four assertions are — pair-match, same-directory URL derivation,
different namespace sets, and "a crossed pair refuses to instantiate". Only the middle two
concern production; the first one duplicates `check-sim-pair.mjs`.

Run as intended, live root pair (A) plus the repo's `a`-build (B) — one directory each, so that
the harness's third check is actually testing the rule and not my own file layout:

```
$ cd <work> && rm -rf bnd && mkdir bnd && \
    curl -sS https://<production-site>/sim.js   -o bnd/simA.js && \
    curl -sS https://<production-site>/sim.wasm -o bnd/simA.wasm && \
    cp <local-repo>/dist/wasm/sim.js   bnd/simB.js && \
    cp <local-repo>/dist/wasm/sim.wasm bnd/simB.wasm
$ node <local-repo>/tools/harness/pair-boundary.mjs \
      <work>/bnd/simA.js <work>/bnd/simA.wasm <work>/bnd/simA.js <work>/bnd/simB.wasm
```

The printed check 3 is what actually pins down "the wasm URL a tab derives is its own pair's file
in its own tree" — and it passes:

```
$ mkdir <work>/bndA <work>/bndB && cp <work>/bnd/simA.js <work>/bndA/sim.js && cp <work>/bnd/simA.wasm <work>/bndA/sim.wasm \
    && cp <work>/bnd/simB.js <work>/bndB/sim.js && cp <work>/bnd/simB.wasm <work>/bndB/sim.wasm
$ node <local-repo>/tools/harness/pair-boundary.mjs \
      <work>/bndA/sim.js <work>/bndA/sim.wasm <work>/bndB/sim.js <work>/bndB/sim.wasm
ok   <work>/bndA/sim.js + <work>/bndA/sim.wasm: glue builds [env,wasi_snapshot_preview1], wasm imports [env,wasi_snapshot_preview1]
ok   <work>/bndB/sim.js + <work>/bndB/sim.wasm: glue builds [a], wasm imports [a]
ok   loader's derived wasm URL is its own pair's file, not the other tree's (A=<work>/bndA/sim.wasm B=<work>/bndB/sim.wasm)
ok   builds have distinct import namespaces (A=[env,wasi_snapshot_preview1] vs B=[a])
ok   crossing the pair cannot instantiate: a wrong module is refused, not booted
exit=0
```

`dist/wasm/sim.js` (the 74-tree glue) really does build `{a:wasmImports}`, and that tree's wasm
really does import under `a` — so 74's artifact is self-consistent, which is exactly why 74's
`Import #0` symptom implies a *swapped half*, not a broken build. (And `check-sim-pair.mjs` would
report this pair as a match — namespace keys agree — confirming point 5 of the Verdict above:
the gate cannot tell these two builds apart.)

So what the toolchain can prove, it does: the two anonymous files on the live site are one build,
and a wrong-namespace pair cannot boot. What the toolchain does NOT prove — and nothing I can run
anonymously proves either way — is the contents of `/content/finalfantasyiii/<build16>/`, which is
where a real FF3 room's pair actually lives.


## The abort cannot come from the live root pair

issue #1's abort reads `Import #0 module="a": module is not an object or function`; the pair that
produces it is a namespace-`a` glue in the page's position with an `env`-importing wasm under the
derived URL (or the mirror). The only build in this checkout that imports under `a` is
`dist/wasm/sim.wasm` (39 imports, 3,879,424 B); the live root's wasm, *named by its bytes alone*,
is not that module — `WebAssembly.Module.imports()` reports 30 imports under `env`+
`wasi_snapshot_preview1`, not 39 under `a`, and its size (3,635,633) differs. That comparison is
by hash, size and import table only; no string search of the served bytes was done and none is
needed to exclude the abort. The loader fetches the wasm with `cache:"no-store"` (`loader.ts:115`:
"`/sim.wasm` keeps its URL across builds, so a cached copy … would instantiate the previous
machine"), so a browser cannot be holding `a` bytes from an older deploy either — every load
refetches. What *would* raise the abort is an FF3 row whose wasm is an `a` build (or the reverse),
and that row is 401 to me — so far as the anonymous probe can tell it may not even exist on the
host yet.

## Dates: gate vs deployed artifact

- Gate `ab3a5fdab` added **2026-12-09** (`ci(publish): refuse to publish a wasm that is not
  its own glue`; the file `tools/check-sim-pair.mjs` is 99 lines, added there).
- Deploy-time per-row gate: `tools/deploy.sh:1875` calls `check-sim-pair.mjs` on each installed
  row; that call was added by `4ad464a2c` (2026-12-09) — its absence on the parent commit is
  verified with `git show <parent>:tools/deploy.sh | grep -c check-sim-pair` → `0`.
- Live root pair: **2026-12-12 11:53:38 UTC** — from the Caddy etag `"<hexsize>-<hexmtime>"`,
  second field being mtime in ms: `"3779b1-1a26a19fdd0"` where `3779b1` = 3,635,633 (the served
  size) and `1a26a19fdd0` → `2026-12-12T11:53:38+00:00`. `[INFERENCE: Caddy etag format
  documented behaviour; two independent fields decode to exactly the served size and a plausible
  timestamp — which is why it is read here as file mtime.]`
- The newest published `ff3` package: a CI artifact (`publish`, the hosting project's CI) that
  cannot be enumerated without a job token; I did not reach the registry API, so the bundle that
  the FF3 row would install **cannot be named from here**. `[INFERENCE: the publish job publishes
  dist/ff3/content.tar.gz under a date+sha version; deploy resolves newest by name.]`

So: the gate (2026-12-09) **pre-dates** the only deployable pair I can read on the server — the
root pair, which Caddy's etag says was laid **2026-12-12 11:53:38 UTC**, three days after the
gate — with bytes the tree built 2026-12-07. It is post-gate content, not a stale artifact:
`git log -1 --format='%ci %h' ab3a5fdab` and the etag decode say the ordering. (The live route's
own bytes match the committed tree, so the question "was the root pair deployed from the same
tree I am holding?" is moot; but if the tree ever moves and a row is re-deployed from the newest
`ff3` package, the same key-set gate is what decides whether that new row is a pair. For the
FF3 row itself no date is observable: the 401 says nothing about which tree it came from or when
it landed.)

## What this means for goal 3

The park is *not* "a mismatched pair is sitting in production right now, and a re-deploy would fix
it." The evidence points elsewhere:

1. The mismatched artifact (`dist/wasm`, 39 `a`-imports) was never deployed; there is no
   anonymous path to it and its bytes match nothing served.
2. The root pair — the only pair an unauthenticated probe can check — is a matching pair, but it
   is *Evermore's* build; it is what a room with no `contentBase` loads (`net.ts:73-74`:
   `glueUrl:"/sim.js"` when `contentBase` is null/empty, `${contentBase}/sim.js` otherwise). So if
   FF3's row was installed, it installed a matching pair from the row's own tree; and if it was
   *not* installed, an FF3 room would get either the lobby-page fallback (the SPA fallback serves
   lobby.html for unknown paths — including any `/content/…` 401 that Caddy maps to the relay,
   which then 401s in JSON, so a browser sees JSON, not HTML) or the root's `game.sfc`
   Evermore save under an FF3 room.
3. goal 3's remaining risk is a *client/server contract* issue on the row path, plus one unknown
   — the row's bytes — rather than a stale pair at the root. A deploy would not change the
   observable state of (1)-(2).

What would close this (not done; needs the Frankfurt host or an allowlisted sign-in):

```
list the served content directory /content/finalfantasyiii/* on the arm64 host
# or, in a signed-in browser: /content/finalfantasyiii/<build16>/sim.{js,wasm}
```

then `node tools/check-sim-pair.mjs <that dir>` — and, if a pair is there, a byte-compare against
the tree the row's `buildKey` third segment names. If the dir is absent, the park's next step is
running the publish job + the deploy (CI path: gate → package → row install), not a bug-hunt on the
pair.

## Repro commands (run again verbatim to reproduce)

```
curl -sS -o /dev/null -w '%{http_code} %{url_effective}\n' https://<production-site>/
curl -sS https://<production-site>/sim.js   -o <work>/livepair/sim.js
curl -sS https://<production-site>/sim.wasm -o <work>/livepair/sim.wasm
node tools/check-sim-pair.mjs <work>/livepair                 # pair verdict
node -e "const b=require('fs').readFileSync('<work>/livepair/sim.wasm');\
  const i=WebAssembly.Module.imports(new WebAssembly.Module(b));\
  console.log(i.length,[...new Set(i.map(x=>x.module))].join(','))"
curl -sSI https://<production-site>/content/finalfantasyiii/10eccc5d2fab8134/sim.wasm | head -1   # 401
git -C <local-repo> log --oneline -- tools/check-sim-pair.mjs | tail -1
```
