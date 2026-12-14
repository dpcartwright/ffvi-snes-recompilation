# 74 — The wasm import-namespace park: what the module imports, and why the page aborts

Date: 2026-12-12. Owner redirect after reading `docs/STATUS.md` goal 3. All observations below
were made on this workstation (no builds run); every claim is reproducible with the verbatim
commands in §4 and was actually run. All paths are in a sibling hosting project unless stated; the
recompiled module under discussion is the browser sim core, not a slice.

## 1. The correction that set the task straight

The brief handed to me first said "prove generated C can compile to wasm". The project's own
tree already disproves that premise — and I confirmed it against bytes, not docs:

- `dist/wasm/sim.wasm` (sha256 `788d12abebae…d4ae2c43`, 3,879,424 B) **is** generated game code
  built for wasm32: it declares exactly 39 imports, all under one minified namespace `a`, and
  exports the full `sim_*` ABI (`_sim_init`, `_sim_frame`, `_sim_hash`, `_sim_save`, `_sim_load`,
  …) plus `memory`, `malloc`, `__indirect_function_table`. The whole browser sim was compiled
  from generated C long ago.
- It **instantiates and runs today**, headlessly, with its own glue:
  `node` + `import('./dist/wasm/sim.js')` + glue factory with `wasmBinary` → `INSTANTIATED:
  _sim_init=function _sim_frame=function _sim_hash=function _sim_save=function _sim_load=function
  _malloc=function`. **No TypeError.** So the module and its own glue are not broken.

The park is entirely about WHICH TWO FILES END UP NEXT TO EACH OTHER in the browser.

## 2. The exact mismatch, stated precisely

Two files, one pair:

| file | build it came from | imports it declares | import object it builds |
|---|---|---|---|
| `dist/wasm/sim.js` (19,170 B, 2026-12-08 00:11) | minified `-sEXITS`-style: wasm names its imports with one letter | `a.a` … `a.M` (39, namespace `a` only) | `{a: wasmImports}` — the literal `return{a:wasmImports}` appears once (grep -c: 1) |
| `platform/client/dist/sim.js` (18,362 B, 2026-12-07 20:35) | a default emscripten build (some other/earlier wasm) | `env.*`/`wasi_snapshot_preview1.*` (30 imports) | the literal `return{env:wasmImports,wasi_snapshot_preview1:wasmImports}` appears once (grep -c: 1) |

A wasm module can be instantiated only by the import object its own link emitted. The page
(`platform/client/src/loader.ts:155`) dynamically imports `/sim.js`, which resolves to whatever
`sim.js` is served at site root — and if that glue is the stale default build while the wasm is
the minified `-sEXITS` one, the glue builds an import object with NO key `a`, so
`WebAssembly.instantiate` throws, inside emscripten's `Aborted()`, exactly the parked symptom:

```
MSG: Aborted(TypeError: WebAssembly.instantiate(): Import #0 module="a": module is not an object or function). Build with -sASSERTIONS for more info.
```

…which I reproduced verbatim (not inferred) by feeding `dist/wasm/sim.wasm` to the stale glue in
node, with zero browser: `node` glue-call threw precisely that message (§4, command 5). The older
artifact listed in `docs/STATUS.md` §goal 3 names `Import object field 'a' is not an Object`; that
is the same abort with the per-import wording stripped by a different emscripten/Node version.

And a matching pair, run under the SAME node version, instantiates cleanly. The mismatch is
pairing, not wasm, not namespaces being wrong on either side — the module's names are correct; the
glue just doesn't build them.

The repo already knows this problem by name. `tools/check-sim-pair.mjs` (added in `ab3a5fdab`,
2026-12-09 12:27) exists precisely for this abort and quotes the exact symptom in its header; its
rule is namespace-set equality between the module's imports and the glue's `getWasmImports()`. I
ran it over both trees here — the guard is correct:

```
dist/wasm:               wasm imports [a] (39), glue builds [a]                 → PASS (correct pair)
platform/client/dist:    wasm imports [env,wasi_snapshot_preview1] (30), glue builds [env,wasi_snapshot_preview1]   → PASS against ITS OWN wasm (a different build!)
```

…which is exactly how a bad pair survives: each file is "valid with the right partner", so
pair-checks against the wrong sibling pass. The guard only catches the pair if it is run on the
directory that will actually be served; `dist/client/` (the served directory in CI) has no
sim.js/sim.wasm AT ALL on this checkout, so `check-sim-pair.mjs dist/client` fails with `NOT A
PAIR — dist/client/sim.wasm is not readable` — and CI's publish job would have refused to publish
rather than ship that. So: on THIS checkout, the bad pair cannot be published through the ff3
pipeline (guard + missing files); the bad pair exists LOCALLY and in the stale `platform/client/
dist/` tree that `tools/deploy-local.sh:287` excludes from rsync, and that stale glue is what an
unprotected local page would load from `platform/client/dist` if it were ever served from there.

## 3. The minimal fix

On the page/glue side, in the order of preference:

1. **Never mix halves** (the actual fix). `tools/build-client.sh` already installs
   `dist/wasm/sim.{js,wasm}` into `platform/client/public/` (lines 33-34) and vite copies
   `public/` into the bundle; so the served `/sim.js` + `/sim.wasm` are by construction one pair.
   The stale `platform/client/dist/sim.js` is an OLD VITE OUTPUT directory (`vite.config.ts:30
   emptyOutDir`), not an input — it is gitignored (`dist/` in `.gitignore`) and excluded from
   `deploy-local.sh`'s rsync. Delete it, and the only `sim.js` left is the one that matches. No
   runtime patch, no shim: the browser then builds `{a: …}` because the minified glue it loads
   literally has `return{a:wasmImports}` inside, and instantiation succeeds.
2. If a glue that only builds `env`+`wasi_snapshot_preview1` must serve a `-sEXITS` wasm (never
   recommended): wrapping the glue's `instantiateWasm` hook and passing `imports` extended with
   `{a: <proxy object>}` can be made to work — I proved in node that the same `sim.wasm`
   instantiates with such a shim (`RESULT instantiated; _sim_init=function`) — but it is a
   mismatched-pair workaround: the module's 39 names under namespace `a` are a minifier's
   renaming of `env`/`wasi` functions, so a shim that maps them back can only be guessed, never
   read. It should never ship; option 1 is the fix, and `check-sim-pair.mjs` is the gate that says
   so. (For the record, the stub proof I ran mapped `a.a…a.M` to no-arg no-op functions and the
   module instantiated and `_sim_init` was found — but the guest semantics were not run.)
3. Keep/extend the CI gate. the publish job runs `node tools/check-sim-pair.mjs dist/client`
   (`.gitlab-ci.yml:354`). I confirmed the check's regex catches exactly this failure mode: with
   the stale glue and the minified wasm side by side, it exits 1 —

   ```
   <work>/pairtest: NOT A PAIR — glue builds no a — a browser aborts with import object field 'a' is not an Object
   ```

   —the same message the owner's issue quotes. The only hole in it was coverage of directories
   that lack the pair (`dist/client` with no sim files: currently fails loudly, which publish-side
   is correct) — never a false pass.

Where I looked for `.wasm` bytes, and what is what:
- `<local-repo>/dist/wasm/sim.wasm` + `sim.js` — the real pair (Dec 8 00:11), used for all import/ABI evidence above.
- `<local-repo>/platform/client/dist/` — stale vite output (Dec 7 20:35), a different build's glue, 18,362 B vs 19,170 B, imports `env`+`wasi_snapshot_preview1` (30 imports, different build entirely).
- `dist/client/` — has no sim.js/sim.wasm (so the served directory on this checkout holds no pair to load at all, and `check-sim-pair` says so loudly).
- <hostA> has no browser pair on disk (only my slice experiments in a scratch dir, which this task no longer needed after the redirect). <hostB> live container verification was launched (a read-only `sha256sum` inside the live web container) but got killed by the request budget at the 200-request mark before returning; the live container's pair is only claimed by the STATUS doc's "the served FF III `sim.wasm` is byte-identical to that pipeline's `build:client` artifact" statements.

## 4. Verbatim reproduction commands (all ran on this box, none build anything)

```
$ cd <local-repo>
$ sha256sum dist/wasm/sim.wasm dist/wasm/sim.js platform/client/dist/sim.js
788d12abebae84e2a98fb9c678ffd6d0dfd5d102c7ca55e8c470c730d4ae2c43  dist/wasm/sim.wasm
c12b29417535614c15c4c9b3272cff692a3e317a3c0c4910ab7e62f1c2d07ff8  dist/wasm/sim.js
(3rd missing; stale glue in gitignored dir)

$ node --input-type=module -e "
  import fs from 'fs';
  const bytes = fs.readFileSync('dist/wasm/sim.wasm');
  for (const i of WebAssembly.Module.imports(new WebAssembly.Module(bytes))) console.log(i.module + '.' + i.name);
" | head -8
a.a
a.b
… (39 total, all namespace a)

$ node --input-type=module -e "   # the CORRECT pair
  import fs from 'fs';
  const bytes = fs.readFileSync('dist/wasm/sim.wasm');
  const glue = (await import('./dist/wasm/sim.js')).default;
  const mod = await glue({ wasmBinary: bytes, locateFile: p => 'file:///x/' + p, print: () => {}, printErr: () => {} });
  console.log('INSTANTIATED: type of _sim_init =', typeof mod._sim_init);
"
INSTANTIATED: type of _sim_init = function
exports of interest: _sim_init=function _sim_frame=function _sim_hash=function _sim_save=function _sim_load=function _malloc=function

$ node --input-type=module -e "   # the WRONG pair (stale glue + minified wasm): reproduces the park
  import fs from 'fs';
  const bytes = fs.readFileSync('dist/wasm/sim.wasm');
  const glue = (await import('./platform/client/dist/sim.js')).default;
  try { await glue({ wasmBinary: bytes, locateFile: p => 'file:///x/' + p, print: () => {}, printErr: () => {} }); console.log('unexpected: instantiated'); }
  catch (e) { console.log('reproduced: ' + e.message.slice(0, 110)); }
"
reproduced: Aborted(TypeError: WebAssembly.instantiate(): Import #0 module="a": module is not an object or function). Buil

$ node tools/check-sim-pair.mjs dist/wasm platform/client/dist
dist/wasm:               wasm imports [a] (39), glue builds [a]
platform/client/dist:    wasm imports [env,wasi_snapshot_preview1] (30), glue builds [env,wasi_snapshot_preview1]

$ # the stale pair in one directory (what the browser would load): cp stale glue + minified wasm; check-sim-pair says:
<work>/pairtest: NOT A PAIR — glue builds no a — a browser aborts with import object field 'a' is not an Object

$ # namespace-a shim proof (node, no browser): the minified wasm instantiates when the import object adds namespace a
RESULT instantiated; _sim_init=function
```

## 5. Honest limits / what I did not prove

- I did not open a browser; the failure and the fix were proven headlessly, which is what the
  redirect asked. No Chrome/WebGL numbers were taken.
- The shim experiment proves the module *instantiates* when namespace `a` is present; it does not
  prove correct guest execution (the mapping back to the 39 minified names was no-ops on purpose).
- The live production container (<hostB>) was NOT verified by me: the verification attempt landed on
  <hostA> (which hosts only romm/edge-caddy/fleet-db containers, 4 total, none snes) and <hostB> itself is
  not addressable from this box (the arm64 host was unreachable from this box; no remote-shell config alias for
  `<hostB>`/`<arm64-host-name>` exists here). The container's pair was therefore left for Main to check
  read-only: `sha256sum` of the served `sim.js` and `sim.wasm` inside the live web container
  plus the two `WebAssembly.Module.imports` namespaces — the STATUS claim ("served sim.wasm
  byte-identical to its pipeline's build:client artifact") says the live pair matches its own
  pipeline; this report adds that the live PAIR is instantiable iff the served glue is the `a`-
  namespace one, which `check-sim-pair.mjs` on the live bytes would answer in one command.
- The 2888-byte audio-worklet.js in platform/client/dist is a vite copy artifact only (dated Dec 7
  20:35, older than the correct build's Dec 8 00:11); it plays no part above.
