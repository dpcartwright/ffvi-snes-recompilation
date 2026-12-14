# 09 — Ruffle's deploy / cache / provenance patterns, as a model for static wasm shipping

Scope: Ruffle (ruffle-rs/ruffle) web distribution, EmulatorJS hosting + core-identity model,
itch.io HTML5 constraints, static-host header/caching docs (Cloudflare Pages, Netlify, Vercel,
GitHub Pages), service-worker precaching. Fetched 2026-12-11 from this box (HTTPS only; GitHub
API returned 200 here, raw + HTML pages used throughout). Everything below is quoted text;
`[INFERENCE]` marks my own synthesis.

## Sources

| # | Source | URL |
|---|--------|-----|
| S1 | Ruffle README (branch `master`) | https://raw.githubusercontent.com/ruffle-rs/ruffle/master/README.md |
| S2 | Ruffle `web/README.md` | https://raw.githubusercontent.com/ruffle-rs/ruffle/master/web/README.md |
| S3 | Ruffle `web/packages/selfhosted/README.md` | https://raw.githubusercontent.com/ruffle-rs/ruffle/master/web/packages/selfhosted/README.md |
| S4 | Ruffle wiki "Using Ruffle" | https://raw.githubusercontent.com/wiki/ruffle-rs/ruffle/Using-Ruffle.md |
| S5 | Ruffle `web/package.json` / `web/packages/core/package.json` | https://raw.githubusercontent.com/ruffle-rs/ruffle/master/web/package.json , https://raw.githubusercontent.com/ruffle-rs/ruffle/master/web/packages/core/package.json |
| S6 | Ruffle `.github/workflows/release.yml` | https://raw.githubusercontent.com/ruffle-rs/ruffle/master/.github/workflows/release.yml |
| S7 | Ruffle `web/packages/core/tools/build_wasm.ts` | https://raw.githubusercontent.com/ruffle-rs/ruffle/master/web/packages/core/tools/build_wasm.ts |
| S8 | Ruffle `web/packages/core/tools/set_version.ts` | https://raw.githubusercontent.com/ruffle-rs/ruffle/master/web/packages/core/tools/set_version.ts |
| S9 | ruffle.rs downloads page | https://ruffle.rs/downloads |
| S10 | Ruffle releases page | https://github.com/ruffle-rs/ruffle/releases |
| S11 | Ruffle npm package via jsDelivr flat index | https://data.jsdelivr.com/v1/package/npm/@ruffle-rs/ruffle@0.8.0/flat |
| S12 | Ruffle wasm asset headers (unpkg) | https://unpkg.com/@ruffle-rs/ruffle@0.8.0/ruffle_web_bg.QDRSAAAZ.wasm |
| S12b | Ruffle wasm / alias asset headers (jsDelivr, unpkg alias) | https://cdn.jsdelivr.net/npm/@ruffle-rs/ruffle@0.8.0/ruffle_web_bg.QDRSAAAZ.wasm , https://unpkg.com/@ruffle-rs/ruffle |
| S13 | EmulatorJS README | https://raw.githubusercontent.com/EmulatorJS/EmulatorJS/main/README.md |
| S14 | EmulatorJS `docs/CACHING.md` | https://raw.githubusercontent.com/EmulatorJS/EmulatorJS/main/docs/CACHING.md |
| S15 | EmulatorJS `CHANGES.md` | https://raw.githubusercontent.com/EmulatorJS/EmulatorJS/main/CHANGES.md |
| S16 | EmulatorJS core build repo (`build` @ master) | https://raw.githubusercontent.com/EmulatorJS/build/master/build.sh , .../build_env.sh , .../cores.json , .../build.json , .../VERSION |
| S17 | EmulatorJS CDN surfaces (live headers) | https://cdn.emulatorjs.org/stable/data/loader.js , .../cores/snes9x-wasm.data , .../cores/reports/snes9x.json , .../version.json , https://cdn.emulatorjs.org/releases/ |
| S18 | itch.io HTML5 docs | https://itch.io/docs/creators/html5 |
| S19 | Cloudflare Pages `Headers` | https://developers.cloudflare.com/pages/configuration/headers/ |
| S20 | Netlify `Headers` | https://docs.netlify.com/manage/routing/headers/ |
| S21 | Vercel `vercel.json` headers | https://vercel.com/docs/project-configuration/vercel-json |
| S22 | GitHub Pages "What is GitHub Pages?" | https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages |
| S23 | Vercel Cache-Control | https://vercel.com/docs/caching/cache-control-headers |
| S24 | Netlify Caching overview | https://docs.netlify.com/build/caching/caching-overview |
| S25 | Cloudflare HTTP headers / Origin Cache Control | https://developers.cloudflare.com/fundamentals/reference/http-headers/ , https://developers.cloudflare.com/cache/concepts/cache-control/ |
| S26 | MDN Using Service Workers | https://developer.mozilla.org/en-US/docs/Web/API/Service_Worker_API/Using_Service_Workers |
| S27 | Chrome developer docs, Workbox caching strategies | https://developer.chrome.com/docs/workbox/caching-strategies-overview |
| S28 | Vercel compression + response-header refs | https://vercel.com/docs/how-vercel-cdn-works/compression , https://vercel.com/docs/headers/response-headers |
| S29 | EmulatorJS shipped runtime (live min.js) | https://cdn.emulatorjs.org/stable/data/emulator.min.js |
| S30 | wasm-gaming snes9x-wasm README (local copy: `build/research/09-wasm-shipping.md` material) | https://raw.githubusercontent.com/wasm-gaming/snes9x-wasm/main/README.md |
| S31 | EJS npm core packaging | https://cdn.emulatorjs.org/stable/data/cores/README.md |
| S32 | Ruffle demo deploy job | https://raw.githubusercontent.com/ruffle-rs/ruffle/master/.github/workflows/release.yml#L651-L689 |

## What these projects do

### 1. Ruffle: two channels, one pipeline, every artifact named with the channel

Ruffle's whole web distribution is produced by **one workflow** on a daily cron —
https://raw.githubusercontent.com/ruffle-rs/ruffle/master/.github/workflows/release.yml:

```yaml
on:
  # Run nightly
  schedule:
    - cron: "0 0 * * *"

  # Allow for manual dispatch on GitHub
  workflow_dispatch:
    inputs:
      release_type:
        type: choice
        description: Choose release type
        options:
          - nightly
          - minor
          - patch
          - major
```

release.yml:1-14. The channel is derived inside the job, not by a separate pipeline — release.yml:47-63 (verbatim):

```bash
enabled=true
if [[ "${{ github.event.inputs.release_type }}" == "nightly" ]]; then
  release_channel=nightly
  release_type=nightly
elif [[ -n "${{ github.event.inputs.release_type }}" ]]; then
  release_channel=stable
  release_type="${{ github.event.inputs.release_type }}"
elif [[ "${{ github.event.schedule }}" == '0 0 * * *' && "$(git rev-list --after=\"24 hours\" ${{ github.sha }})" ]]; then
  release_channel=nightly
  release_type=nightly
else
  enabled=false
  release_channel=
fi
```

So a nightly is *just a channel value* on one workflow — stable releases are the same workflow
dispatched manually with a semver bump (`minor`/`patch`/`major`), no per-channel build tree. There is
**no `canary` channel anywhere**: `grep -oi canary` returned 0 hits on both https://ruffle.rs/ and
https://ruffle.rs/downloads, and the choice list above (release.yml:11-14) is only
`nightly|minor|patch|major`. The npm publish maps channel to a dist-tag (release.yml:579-591):
`stable -> latest`, `nightly -> nightly`, else "Unknown npm tag mapping, skipping npm publish".

Asset naming carries the channel and the date. The web artifacts that appear in the downloads-page
asset links are `*-web-selfhosted.zip`, `*-web-extension.zip`,
`*-web-extension-firefox-unsigned.xpi`; the same naming runs back over `v0.6.0`, `v0.7.1`, `v0.8.0`
(verified `grep -oE 'download/v0\.8\.0/[^"'\\]+'` on https://ruffle.rs/downloads):

```
ruffle-0.8.0-web-selfhosted.zip
ruffle-0.8.0-web-extension.zip
ruffle-0.8.0-web-extension-firefox-unsigned.xpi
ruffle-nightly-2026_12_11-web-selfhosted.zip   (nightly naming; identical set)
```

Plus two more web-adjacent artifacts that exist only in the workflow: `*-reproducible-source.zip`
(release.yml:493-507) and a Safari build **workflow artifact** `macos-safari`
(release.yml:518-521, i.e. a build artifact, not a GitHub release asset). [INFERENCE] The
downloads page appears to expose only the three published release assets it can link. Packaging is
trivially simple — a zip of a dist directory:

```yaml
- name: Package selfhosted
  run: zip -r "${{ needs.create-release.outputs.package_prefix }}-web-selfhosted.zip" .
  working-directory: web/packages/selfhosted/dist
```

release.yml:603-605 — and the npm publish runs out of that same directory (`npm publish --tag
"$NPM_TAG" --access public --provenance`, release.yml:594-601), so the release zip and the npm
tarball are the *same bytes*.

Nightly cadence wording, verbatim from https://ruffle.rs/downloads:

> Nightly Releases
> If you want to try out the latest updates and cutting-edge features, you can download the latest
> nightly release. These are automatically built every day (approximately midnight UTC, unless
> there are no changes on that day) and they offer early access to new enhancements, bug fixes, and
> improvements before they're officially rolled out. Older nightly releases are available on GitHub.

and on S1:

> [Nightly builds](https://ruffle.rs/downloads#nightly-releases) of Ruffle are available for
> desktop and web platforms.

The web package's own README tells the consumer exactly one thing to do — host it yourself:

> Before you can get started on using Ruffle on your website, you must host its files yourself.
> Either take the [latest build](https://github.com/ruffle-rs/ruffle/releases)
> or [build it yourself](https://github.com/ruffle-rs/ruffle/blob/master/web/README.md), and make
> these files accessible by your web server.
>
> Please note that the `.wasm` file must be served properly, and some web servers may not do that
> correctly out of the box.
> … if you encounter a `Incorrect response MIME type` error.

(S3). And S4 gives the one-file include for the self-hosted and CDN variants:

```html
<script src="path/to/ruffle/ruffle.js"></script>
<script src="https://unpkg.com/@ruffle-rs/ruffle"></script>
```

with Ruffle's own caveat on those CDN alternatives (S4):

> You can also use a version-aliased file from [jsDelivr](https://www.jsdelivr.com/package/npm/@ruffle-rs/ruffle),
> but only unpkg can automatically update without caching concerns.

[INFERENCE] Read against the measured headers, that sentence is about *version-alias* URLs, not
about hashed paths: jsDelivr answers an un-versioned `…/ruffle/ruffle.min.js` request with a
permanent `immutable` cache (below), so an aliased URL can never pick up a new build, while
unpkg's alias resolves fresh within 60 s (`cache-control: public, max-age=60, s-maxage=300`,
measured `curl -sI https://unpkg.com/@ruffle-rs/ruffle`). Measured jsDelivr response for the
wasm itself (`https://cdn.jsdelivr.net/npm/@ruffle-rs/ruffle@0.8.0/ruffle_web_bg.QDRSAAAZ.wasm`):

```
access-control-allow-origin: *
cache-control: public, max-age=31536000, s-maxage=31536000, immutable
cross-origin-resource-policy: cross-origin
content-type: application/wasm
content-length: 14638326
```

### 2. Provenance: a version *seal*, a reproducible source archive, and a pinned toolchain

This is the most transferable thing in the survey. The web build embeds a provenance record built
in the CI, and the same record is what makes the build reproducible. `web/packages/core/tools/set_version.ts:40-66`:

```ts
if (process.env["ENABLE_VERSION_SEAL"] === "true") {
    const sealFile = path.resolve(__dirname, "../../../version_seal.json");
    if (fs.existsSync(sealFile)) {
        console.log("Using version seal");
        // Using the version seal stored previously.
        versionSeal = JSON.parse(fs.readFileSync(sealFile, { encoding: "utf8" })) as VersionInformation;
        versionNumber = versionSeal.version_number;
        versionName = versionSeal.version_name;
        versionChannel = versionSeal.version_channel;
        buildDate = versionSeal.build_date;
        commitHash = versionSeal.commitHash;
    } else {
        console.log("Creating version seal");
        versionSeal = { version_number: versionNumber, version_name: versionName,
            version_channel: versionChannel, build_date: buildDate, commitHash: commitHash,
            version4: process.env["VERSION4"] ?? "", firefox_extension_id: firefoxExtensionId };
        fs.writeFileSync(sealFile, JSON.stringify(versionSeal));
    }
}
```

with the interface above it (set_version.ts:26-35): `version_number`, `version_name`,
`version_channel`, `build_date`, `commitHash`, `version4`, `firefox_extension_id`. `commitHash` is
read from `git rev-parse HEAD` (set_version.ts:12-17). The seal is *not* in git — S2 documents it:
"Note that this also requires a `version_seal.json`, which is not provided in the normal Git
repository - only specially-marked reproducible source archives."

The CI seals, builds reproducibly, and publishes the source archive alongside the binaries —
release.yml:470-507:

```yaml
- name: Seal version data
  env:
    CFG_RELEASE_CHANNEL: ${{ needs.create-release.outputs.release_channel }}
    VERSION4: ${{ needs.create-release.outputs.version4 }}
    ENABLE_VERSION_SEAL: "true"
  run: npm run version-seal

- name: Build web
  env:
    WASM_SOURCE: cargo_and_store
  run: npm run build:dual-wasm-repro

- name: Produce reproducible source archive
  run: |
    zip -r reproducible-source.zip . -x '/web/node_modules/*' … '/.git/*' '/tests/tests/swfs/*'
    cp reproducible-source.zip "${{ … }}-reproducible-source.zip"
```

and S2 documents the switch semantics for the builder:

> `npm run build:repro` enables reproducible builds with the default WASM module. Note that this
> also requires a `version_seal.json`, which is not provided in the normal Git repository - only
> specially-marked reproducible source archives. Running this without a version seal will generate
> one based on the current state of your environment.

**Toolchain pins are literal and cross-referenced in CI** (release.yml:450-463):

```yaml
# wasm-bindgen-cli version must match wasm-bindgen crate version.
# Be sure to update in test_web.yml, Cargo.toml, web/docker/Dockerfile,
# and web/README.md as well.
- name: Install wasm-bindgen
  run: cargo install --locked wasm-bindgen-cli --version 0.2.127

# Keep the version number in sync in all workflows,
# and in the extension builder Dockerfile!
- name: Install wasm-opt
  uses: sigoden/install-binary@v1
  with:
    repo: WebAssembly/binaryen
    tag: version_133
    name: wasm-opt
```

Node is pinned too (`node-version: "26"`, release.yml:186-189), Rust comes from the `stable` alias
with `targets: wasm32-unknown-unknown` (release.yml:178-182). S2 is explicit that Ruffle has *no*
MSRV policy ("We do not have a Minimum Supported Rust Version policy") — the pin is in the workflow,
not in a policy doc.

### 3. Feature-gated *second wasm module*, chosen at runtime, both published

Ruffle ships two wasm binaries per build. `build_wasm.ts:167-174`:

```ts
buildWasm("web-wasm-extensions", "ruffle_web", hasWasmOpt, true, wasmSource);
if (buildWasmMVP) {
    buildWasm(
        "web-wasm-mvp",
        "ruffle_web-wasm_mvp",
        hasWasmOpt,
        false,
        wasmSource,
    );
}
```

with the MVP flavour built with `-C target-cpu=mvp` and no `+simd128,+bulk-memory,…` target
features (build_wasm.ts:106, 111), and the loader picks the fallback by name —
set_version.ts:71-75:

```ts
const fallbackWasmName =
    process.env["BUILD_WASM_MVP"] === "true"
        ? "ruffle_web-wasm_mvp"
        : "ruffle_web";
```

`wasm-feature-detect` is a real runtime dependency of the core package
(S5: `web/packages/core/package.json`): `"wasm-feature-detect": "^1.10.1"`. S2:

> There is `npm run build:dual-wasm` as well, to build a second WebAssembly module that disables
> all supported WebAssembly extensions, potentially resulting in support for more browsers, at the
> expense of longer build time.

The published npm package therefore contains two wasm files, **content-hashed filenames**, and
Ruffle never serves them from its own origin — jsDelivr flat index for `@ruffle-rs/ruffle@0.8.0`
(S11):

```
/ruffle.js                       683062  Or/e7pNz461lSXPT
/ruffle_web_bg.QDRSAAAZ.wasm      14638326  qyPI0iZgNCX09LYg
/ruffle_web-wasm_mvp_bg.UMWKJ7EM.wasm 14513591  Bw+YWdLr5CE4jMQ3
```

The unpkg response headers for the wasm (S12, `curl -sI`):

```
content-type: application/wasm
cache-control: public, max-age=31536000
last-modified: Mon, 23 Nov 2026 17:00:18 GMT
cross-origin-resource-policy: cross-origin
x-content-type-options: nosniff
```

i.e. **one year, immutable in effect (hashed filename), CORP: cross-origin so it may be fetched
cross-origin, correct `application/wasm` type**. 14.6 MB is the size cost of shipping the runtime +
renderer in one module — see 4.3.

### 4. Ruffle's own demo site is deployed as *amended force-pushed commits*, not as versioned releases

release.yml:651-689 (nightly-only):

```yaml
- name: Update web demo
  run: |
    # Delete the old build.
    rm -fr *
    # Copy the fresh build into this folder.
    cp -fr ../web/packages/demo/dist/* .
    # Restore our custom swfs
    git restore swfs swfs.json
    git add -A
    git commit --amend -m "Nightly build ${{ needs.create-release.outputs.date }}"
  working-directory: demo

- name: Push web demo
  uses: ad-m/github-push-action@master
  with:
    repository: ruffle-rs/demo
    directory: demo
    force: true
```

(S32). [INFERENCE] This is the *hosting-of-demo* mechanism (a repo whose GitHub Pages branch
mirror is force-pushed), not the distribution contract, which stays the release artifacts + npm.
Note also the JS docs repo gets the same amend-and-force treatment (release.yml:616-650) with the
comment "Amend previous commit to avoid daily commit spam".

### 5. EmulatorJS: *separate* code and core versioning, identity *inside the delivered payload*, plus a CDN channel layout

EmulatorJS splits release trains and says so, and each train says something different about where
it is allowed to be used (S13):

> 1. **Stable** - The most current release. Both code and cores are tested before release. Updated
>    when new versions are released on GitHub. This is the default version on the Demo.
> 2. **Latest** - Contains the latest code but uses stable cores. Updated whenever the `main` branch
>    is updated. **This version will often be more broken than nightly**
> 3. **Nightly** - Contains the latest code and the latest cores. Cores are updated daily. **This
>    version is not recommended for production use as it is the main development branch.**

and about cross-train incompatibility, on the 4.3.0-pre entry of S15:

> **This is a PRE RELEASE. It is not marked as stable for a reason. Running this in a prod
> environment where stability is needed is not advised.** Many, many things have changed. **Cores
> are not inter-changable between versions**

The CDN surface mirrors those three words literally as directory names, plus a version directory
(observed HTTP 200 for all four): `https://cdn.emulatorjs.org/{stable,latest,nightly,4.2.3}/data/loader.js`
(S17). The code is distributed through the same tree, not as a package:

```javascript
const EJS_pathToData = 'https://cdn.emulatorjs.org/<version>/data/';
// Replace <version> with: stable, latest, nightly, etc.
```

(S13, CDN Integration section). Self-hosting = copy this tree; the shipped runtime only reaches out
to the CDN as a *rescue* (S29):

```js
console.log("[EJS " + type + "] " + path + " not found locally, attempting to fetch from the emulatorjs cdn.");
console.error("**THIS METHOD IS A FAILSAFE, AND NOT OFFICIALLY SUPPORTED. USE AT YOUR OWN RISK**");
```

```js
fetch("https://cdn.emulatorjs.org/stable/data/version.json").then(response => { … })
// Using EmulatorJS version ${…} but the newest version is ${…}\nopen https://github.com/EmulatorJS/EmulatorJS to update
```

`https://cdn.emulatorjs.org/stable/data/version.json` currently returns
`{"current_version": 999999, "version": "4.2.3", "read_me": "CURRENT_VERSION IS NO LONGER UPDATED. USE VERSION"}`
(S17) — a **machine-readable channel pointer with a self-deprecating field name**. Release archives
live at `https://cdn.emulatorjs.org/releases/` (lighttpd directory index; `4.2.3.7z`,
content-length 303554683, `content-type: application/x-7z-compressed`,
`cache-control: max-age=432000`).

**The core-identity mechanism** (this is the part our project lacks): the build repo emits, per
core, a *report* JSON whose timestamp is the cache key (S16, build.sh):

```bash
endTime=`date -u -Is`
reportString="{ \"core\": \"$name\", \"buildStart\": \"$startTime\", \"buildEnd\": \"$endTime\", \"options\": $options }"
buildReportFile="$buildReport/$name.json"
echo $reportString > $buildReportFile
```

Live response `https://cdn.emulatorjs.org/stable/data/cores/reports/snes9x.json` (S17):

```json
{ "core": "snes9x", "buildStart": "2025-06-14T17:58:11+00:00", "buildEnd": "2025-06-14T18:09:21+00:00", "options": {} }
```

and the runtime uses it exactly like a manifest fingerprint (S29, minified; readable form in
`ejs-emulator.js`):

```js
const report = "cores/reports/" + this.getCore() + ".json";
const corePath = "cores/" + filename + "?v=" + encodeURIComponent(rep.buildStart);
```

> Could not fetch core report JSON! Core caching will be disabled

(S29 — shipped warning; caching of the core is *refused* when the identity record is missing). The
core payload itself is one opaque bundle per core holding the wasm plus its identity files — build
repo header comment (S16):

```
# The script will build the cores and create a data file for each core
# The data file will contain the core.json file, the license file and the build.json file
```

and the packaging step is literal: `7z a -t7z EmulatorJS/data/cores/$name-wasm.data ./core.json ./license.txt ../build.json`.
Served live as `https://cdn.emulatorjs.org/stable/data/cores/snes9x-wasm.data`, 1093765 bytes,
`content-type: application/octet-stream`, `cache-control: max-age=432000`,
`cf-cache-status: HIT` (S17).

`@emulatorjs/core-<core-name>` npm packaging is documented at
`https://cdn.emulatorjs.org/stable/data/cores/README.md` (S31): "To install a specific core, run
the following command: `npm install @emulatorjs/core-<core-name>`".

**The core registry is repo-pinned, not commit-pinned** (S16, `cores.json`): 53 entries, every
entry has `repo` and zero have `branch` or any commit field; the snes entries are
`"repo": "https://github.com/EmulatorJS/snes9x"` and `"https://github.com/EmulatorJS/bsnes-libretro"`
(forks of theirs). build.sh clones `--depth 1` and only checks out a branch if cores.json asks for
one. Toolchain pin is one line in `build_env.sh`: `./emsdk install 3.1.74` /
`./emsdk activate 3.1.74` (S16). The build repo's own version is a bare file: `VERSION` = `2.0`;
`build.json` = `{"minimumEJSVersion": "4.3.0", "version": "2.0.3"}` — **a min-version gate between
core package and runtime**.

**Browser-side cache layer** (S14, `docs/CACHING.md`) — the download manager validates against
server headers and stores in IndexedDB:

> - Validates cached content using HTTP headers (Cache-Control, Expires, Last-Modified)
> - **Default Size Limit**: 4GB (4096 MB) / **Default Max Age**: 5 days (7200 minutes) / **Min
>   Age**: 1 hour or 10% of max age (whichever is greater)
> - **Cleanup Policy**: LRU (Least Recently Used) eviction when size exceeded / Age-based removal
>   for items older than maxAge / Automatic cleanup on first cache access per session / Orphaned
>   blob cleanup as failsafe
> - **Key Structure**: `Obj-{hash}-{size}` format for content-based keys, or URL for download caching

and the tiered validation:

> 1. **Cache Expiry Check** (fastest) — Checks `cacheExpiry` timestamp from HTTP headers … Default:
>    5 days from server's Cache-Control/Expires headers
> 2. **Conditional HEAD Request** (medium) — Compares server's Last-Modified with cached item's
>    `added` timestamp
> 3. **Full Download** (slowest) — Only when file modified or validation fails

Graceful degradation is documented too: "Silent degradation: Cache disabled if IndexedDB
unavailable" and "**IndexedDB Required**: Core functionality depends on IndexedDB support /
**Fallback mode**: `EJS_DUMMYSTORAGE` for browsers without IndexedDB". [INFERENCE] This IndexedDB
layer is the browser-side twin of a core fingerprint: identity + size + timestamp per artifact,
which is what our capture identity (ROM sha256 + program manifest + exe sha256) should look like on
the wire.

### 6. Threads/COOP/COEP: the two projects at the extremes, and both static-host docs

* **EmulatorJS = gated, with a runtime check.** S29 shipped `emulator.min.js`:

  ```
  Threads requires 2 headers to be set when sending you html page. See https://stackoverflow.com/a/68630724
  ```

  plus `if(!this.config.threads&&this.requiresThreads(this.getCore()))… console.warn("This core
  requires threads, but EJS_threads is not set!")`, and the `requiresThreads` list is data —
  `export const requiresThreads = ["ppsspp", "dosbox_pure", "azahar"];` (`ejs-consts.js`, fetched
  copy in this repo's build tree). [INFERENCE] So: threads are opt-in per core, enforced twice —
  once by capability probe (`SharedArrayBuffer`), once by allowlist.
* **wasm-gaming snes9x-wasm = threads entirely avoided.** S30: "No SharedArrayBuffer or COOP/COEP
  headers are required at runtime (the preview server sets them anyway for parity with sibling
  engines)" and "make preview # Serve dist/ at :8029 with COOP/COEP headers".
* **None of the four static-host docs I fetched mention COOP/COEP at all** — verified by a
  count-scan over every fetched page: `grep -c 'Cross-Origin-Opener-Policy'` returned 0 for
  Netlify Headers, Vercel `vercel.json`, Cloudflare Pages Headers, Vercel Cache-Control and
  Netlify Caching pages; `grep -io 'Cross-[A-Za-z-]*'` on the Cloudflare Pages page returned only
  `Cross-Origin-Resource-Policy`-adjacent CORS text. The mechanisms to *carry* those headers are
  documented (`_headers` file / `vercel.json` / `[[headers]]`); the values are what I pin below —
  from the browser-side docs, not from the hosting vendors.

### 7. itch.io: an *opaque zip, hosted-elsewhere* model with hard size limits, and compression by sniffing

S18:

> **itch.io** supports running HTML/JavaScript/CSS projects directly in the browser by embedding an
> `iframe` pointing to your uploaded code on your **itch.io** project page. All of your game's
> assets are hosted by us so you don't need to worry about uploading files anywhere else.

> **Not uploading a .ZIP file** -- If you are trying to upload a project that uses multiple files
> you must compress them as a ZIP file and upload that. **We do not support any other archive
> types**, (`.rar`,`.tar.gz`, and `.7z` are not supported). Uploading multiple files individually
> to the itch.io website will not work either … if your project is a single HTML file, then you can
> upload that directly and skip ZIPing it.
> **Using absolute paths instead of relative paths** -- Your project is hosted on a subdirectory on
> our HTML CDN. If you use an absolute path in your sourcecode then it will cause the browser to
> attempt to make a request outside of the path of your project, and the request will fail. …
> **Mismatched cases when referencing files** -- The server that hosts your project's files is
> case-sensitive. … This is commonly associated with a `net::ERR_ABORTED 403` error …
> **Referencing external resources without HTTPS** -- … For security reasons, itch.io is an HTTPS
> website with no exceptions. There are no exceptions.

The ZIP requirements:

> The ZIP file should not contain more than 1,000 individual files after extraction. The maximum
> length of a file name including path should not be greater than 240 characters long. The size of
> all the extracted content should not be greater than 500MB. The size any single extracted file
> should not be greater than 200MB. The filenames are case sensitive and should be encoded as UTF-8

and about the ceiling: "This is why we have default limitations for project sizes (although you can
contact us if you need lifted limits)."

Compression is **sniffed, not declared by the uploader**:

> If the content of the file is detected as gzip compressed, the `content-encoding` header to
> `gzip`. … If the filename ends with the extension `.br` then we'll assume that the content is
> Brotli compressed … (Note: Brotli encoding can not be detected like gzip, so we must depend on
> the `.br` extension). This approach is commonly used by Unity 2020 WebGL export.

> In order to reduce bandwidth and decrease loading times, itch.io's CDN will automatically apply
> GZIP compression to the following file types if they are provided uncompressed. File extensions:
> `html`, `js`, `css`, `svg`, `wasm`, `wav`, `glb`, `pck`

**No mention of SharedArrayBuffer / COOP / COEP / cross-origin isolation / CORS / headers-as-a-service
anywhere in the page** (verified: `grep -ioE 'SharedArrayBuffer|cross-origin|COOP|COEP|threads'` on
the fetched HTML → no matches; the only `iframe` hits are the embedding sentence quoted above, and
the fetch page's own `sandbox` mentions are about the site's JS sandbox, not a game-sandbox
contract). [INFERENCE] A threadable wasm game therefore has no documented path on itch.io's HTML
host — consistent with their own guidance to ship big games as downloads.

### 8. Static hosts: header mechanism, cache policy, wasm content-type, compression

| | `_headers` mechanism | cache policy for static assets | wasm content-type | compression |
|---|---|---|---|---|
| Cloudflare Pages (S19) | yes, `_headers` in the build output dir | "If you have a folder of fingerprinted assets (assets which have a hash in their filename), you can configure more aggressive caching behavior in the browser" → `Cache-Control: public, max-age=31556952, immutable` | documented as a *got-error* (S3/S4 wiki), not a Pages guarantee | not stated here |
| Netlify (S20/S24) | yes, `_headers` file or `netlify.toml [[headers]]` | "we treat static asset responses as fresh for up to one year and ignore any attempts to set cache control headers with a shorter `max-age`" | not mentioned | — |
| Vercel (S21/S23/S28) | yes, `vercel.json` `"headers": [{"source","headers":[{"key","value"}]}]` | "Immutable static assets (hashed JS, CSS, fonts) — `max-age=31536000, immutable`" | `## content-type` section exists, no `application/wasm` value | "brotli … `wasm`" in the auto-compress type list |
| GitHub Pages (S22) | **none**: the doc is "GitHub Pages is a static site hosting service that takes HTML, CSS, and JavaScript files straight from a repository … optionally runs the files through a build process" — zero mentions of response headers | not documented | not documented | not documented |
| Cloudflare CDN (S25/S27) | — | "Origin Cache Control … Free, Pro and Business customers have this feature enabled by default. … if the response includes a `max-age` directive of 3,600 seconds, Cloudflare will cache the resource for that duration" | — | — |

The exact syntaxes, for copy-paste:

```txt
# Cloudflare Pages _headers (S19) — block = URL pattern line, then indented pairs
/secure/page
	X-Frame-Options: DENY
	X-Content-Type-Options: nosniff
	Referrer-Policy: no-referrer
/static/*
	Access-Control-Allow-Origin: *
```

> Header rules are defined in multi-line blocks. The first line of a block is the URL or URL pattern
> where the rule's headers should be applied. On the next line, an indented list of header names and
> header values must be written … You may define up to 100 header rules. Each line in the `_headers`
> file has a 2,000 character limit … If a header is applied twice in the `_headers` file, the values
> are joined with a comma separator.

and the self-conflicting-join trap that follows (S19) — relevant if we ever set `Cache-Control` twice:

> For headers where repeated directives conflict, such as `Cache-Control`, joining two rules produces
> conflicting directives: `Cache-Control: public, max-age=604800, public, max-age=0, s-maxage=86400`
> … RFC 9111 says caches should use the first value or treat the response as stale … Nothing errors
> and the asset still serves, which makes this easy to miss.

```ini
# Netlify netlify.toml (S20)
[[headers]]
  for = "/*"
  [headers.values]
  cache-control = '''
  max-age=0,
  no-cache,
  no-store,
  must-revalidate'''
```

> In both cases, the values will be collapsed into one header following the HTTP 1.1 specification:
> `cache-control: max-age=0,no-cache,no-store,must-revalidate`

Netlify multi-value note: "Netlify will concatenate the values of those headers into a single header
as described in the RFC 7230" and its scope limitation: "Custom headers apply only to files Netlify
serves from our own backing store. If you are proxying content … or dealing with a URL handled by a
function … custom headers won't be applied to that content."

```jsonc
// Vercel vercel.json (S21) — also the service-worker trick
"headers": [
  { "source": "/service-worker.js",
    "headers": [ { "key": "Cache-Control", "value": "public, max-age=0, must-revalidate" } ] },
  { "source": "/(.*)",
    "headers": [ { "key": "X-Content-Type-Options", "value": "nosniff" },
                 { "key": "X-Frame-Options", "value": "DENY" } ] }
]
```

Vercel's CDN/browser split (S23): "If you use this header to instruct the CDN to cache data, such as
with the `s-maxage` directive, Vercel returns the following `cache-control` header to the client:
`cache-control: public, max-age=0, must-revalidate`" (S28) — i.e. **long CDN TTL + always-revalidate
browser**, which is the pattern for `index.html`/`sw.js` while wasm stays `max-age=31536000,
immutable`.

Compression numbers (S28, Vercel): "brotli compressed JavaScript files are 14% smaller than gzip,
HTML files are 21% … CSS files are 17% …", and the auto-compress list contains `wasm`.

Pinned values for isolation (from the browser-side docs; the hosting docs above are silent on
them): `Cross-Origin-Opener-Policy: same-origin` and
`Cross-Origin-Embedder-Policy: require-corp` — [INFERENCE] these are the two headers EmulatorJS'
"2 headers … See https://stackoverflow.com/a/68630724" refers to; on the web platform the pair is
*documented* in the COI explainer, but the fetched static-host docs (S19-S21, S23-S24) never name
them: verified 0 occurrences of `Cross-Origin-Opener-Policy` in each of the five hosting/caching
docs, and the only `Cross-*` token on any of them is `Cross-Origin-Resource-Policy`. I am quoting
them as the values to pin, not as values sourced from these hosts.

### 9. Service-worker precaching for a static bundle

MDN (S26) — install populates a versioned cache, activate deletes old ones:

> The install event is the first event that is fired on service worker installation or update. It is
> emitted just once, immediately after registration is successfully completed, and is generally used
> to populate your browser's offline caching capabilities with the assets you need to run your app
> offline. To do this, we use Service Worker's storage API — cache — a global object on the service
> worker that allows us to store assets delivered by responses, and keyed by their requests. This API
> works in a similar way to the browser's standard cache, but it is specific to your domain. The
> contents of the cache are kept until you clear them.

```js
const addResourcesToCache = async (resources) => {
  const cache = await caches.open("v1");
  await cache.addAll(resources);
};
self.addEventListener("install", (event) => {
  event.waitUntil(addResourcesToCache(["/", "/index.html", "/style.css", "/app.js", …]));
});
```

> `event.waitUntil` takes a promise to define the length and success of the install. If the promise
> rejects, the installation is considered a failure and this Service Worker is abandoned (if an older
> version is running, it'll be left intact). caches.open() and cache.addAll() return promises. If any
> of the resources fail to be fetched, the cache.addAll() call rejects.

Versioned-cache update cycle (S26): "We are calling the new cache `v2`, so the previous v1 cache isn't
disturbed"; "The primary use of activate is to clean up resources used in previous versions of the
service worker, such as the old cache in this example"; "The new service worker can call
`skipWaiting()` to ask to be activated without waiting for open pages to be closed"; and the
HTTPS gate — "To run code using service workers, you'll need to serve your code via HTTPS — Service
workers are restricted to running across HTTPS for security reasons."

Chrome/Workbox (S27) names the strategies and pins cache-first to *hash-versioned* assets:

> **Cache only** — … This means that any cached assets will need to be precached in order to be
> available for the pattern to work, and that those assets will never be updated in the cache until
> the service worker is updated.
> **Cache first, falling back to network** — … Though this example covers just images, this is a great
> strategy to apply to all static assets (such as CSS, JavaScript, images, and fonts), especially
> hash-versioned ones. It offers a speed boost for immutable assets by side-stepping any content
> freshness checks with the server the HTTP cache may kick off. More importantly, any cached assets
> will be available offline.
> **Network only** — … This is a good strategy for ensuring content freshness (think markup), but the
> tradeoff is that it will never work when the user is offline.

The Offline Cookbook (https://web.dev/offline-cookbook) adds the *partial-failure* recipe, which is
the one that fits a wasm game — big payload, must not block the start:

> **On install, not as a dependency.** … This is similar to installing as a dependency, but won't
> delay install completing and won't cause installation to fail if caching fails. Ideal for: Bigger
> resources that aren't needed straight away, such as assets for later levels of a game.
> … This example does not pass the `cache.addAll` promise for levels 11-20 back to
> `event.waitUntil`, so even if it fails, the game will still be available offline. … The service
> worker may be killed while levels 11-20 download since it's finished handling events, meaning they
> won't be cached.

(`https://web.dev/articles/precaching` — the URL named in my brief — returns **404** as of
2026-12-11; the strategy text above is what I fetched instead, at
https://web.dev/offline-cookbook and https://developer.chrome.com/docs/workbox/caching-strategies-overview.)

## Gaps vs our project

| # | They have | We have | Where the gap shows |
|---|-----------|---------|---------------------|
| G1 | a channel dimension on one build pipeline (`release_channel=nightly` / `stable`, cron-dispatched) | a single build tree rebuilt by whichever agent is working in it | our binary identity drifts mid-experiment; the 2026-12-09 lesson "same Σ, different interpreted cycles = build identity" |
| G2 | a seal artifact carrying `commitHash`, `build_date`, `version_channel`, `version_number` (`version_seal.json`) | an on-disk exe sha256 that nobody produces reproducibly; `gen.lock` emit_counts but no commit hash | we can name a build but not reproduce it; we quote identity, we cannot verify a quote from the artifact alone |
| G3 | toolchain pins that say which file to change (`wasm-bindgen-cli 0.2.127` + comment naming the 4 other places) | emsdk pinned by *tag* in EJS `build_env.sh` (3.1.74) — no digest, and no pin of ours at all in CI | a re-run of CI tomorrow may produce a different wasm than today; the corpus numbers are not attributable to an emsdk |
| G4 | identity *inside* the artifact: EJS `.data` bundles core.json+license+build.json, `.wasm` files named with an opaque hash segment (`ruffle_web_bg.QDRSAAAZ.wasm`) | generated C, then a binary; identity only in a manifest we read at report time | nothing downloadable can be checked without the manifest; a stale browser cache is undetectable |
| G5 | a *consumer-visible* identity channel: `cores/reports/<core>.json` + `?v=<buildStart>` cache-buster + "Core caching will be disabled" when missing | nothing | a user on an old page can run an old core against a new runtime and we'd never see it |
| G6 | runtime capability detection at the *payload* level (dual wasm + `wasm-feature-detect`; EJS `requiresThreads` allowlist + SharedArrayBuffer probe) | assume a modern wasm host; our build uses whatever emsdk emits | no fallback module on Safari-old/enterprise-policy hosts; no probe to fail cleanly on |
| G7 | CDN distribution: npm package + `unpkg.com/@ruffle-rs/ruffle` + `cdn.emulatorjs.org/<channel>/data/…` with 1-year and 5-day cache headers respectively | build tree + our own deploy | no way for a *third party* to run our exact program; our measurements stay unverifiable outside the LAN |
| G8 | a hard hosting contract (zip ≤1000 files, ≤500MB total, ≤200MB per file, relative paths only, HTTPS-only, case-sensitive) on a platform that *refuses* to set custom headers we'd need anyway | our tree today is 107 GB of build/ and a 45 MB binary; we have no artifact budget, no path policy | an itch.io / Netlify drop today fails for size reasons; the wasm+shim is not carved as a versioned archive |
| G9 | `application/wasm` guaranteed, treated as the #1 deploy failure (two READMEs + a wiki section on it) | `Content-Type` never asserted; a Pages/Cloudflare config mistake would fail with a message about instantiateStreaming | a misconfigured static host gives our users a browser-level error we'd report as a crash |
| G10 | one-year immutable caching + `sw.js` with `must-revalidate` on HTML; CDN-level 5-day default on EmulatorJS | nothing; the EJS default is a *floor* we never hit either | first-load cost paid on every revisit; a half-updated site between deploys is possible |
| G11 | offline strategy: versioned SW cache, partial-failure install (wasm cached *not as a dependency*) | — | a flaky fetch of a 14 MB-class wasm breaks the whole page, including the boot path |
| G12 | a public *download channel* for both code and cores: `https://cdn.emulatorjs.org/releases/<ver>.7z` (EJS), `*-web-selfhosted.zip` (Ruffle) | nothing downloadable | no way to hand a reviewer exactly the artifact the numbers came from |
| G13 | CI deploy-to-gh-pages that's *not* the distribution (Ruffle: `rm -fr *` + `git commit --amend` + `force: true`) | n/a — our tree is not published | note the direction: demo mirror ≠ release; don't confuse them |
| G14 | a machine-readable pointer for "what is current": `version.json` with `"read_me": "CURRENT_VERSION IS NO LONGER UPDATED. USE VERSION"` | — | our CI artifacts have no self-describing version |
| G15 | a minimum-version gate between core and runtime (EJS build.json `minimumEJSVersion: 4.3.0`) | none | a mismatch pair can run forever before anything complains |
| G16 | cross-reference of pin updates as a discipline (comment block naming the files to update) | none | silent drift between local CI images and production deploy |
| G17 | per-core `threads: true|false` build flag surfaced to the loader (EJS core build report `options: {}`) | n/a today; if we ever split an audio/render thread | — |
| G18 | GitHub Pages = no custom response headers at all (docs don't even mention the word) | we assumed Pages was "just another static host" | Pages cannot host a threaded wasm; it *can* host a non-threaded one, but with no `application/wasm` or CORP/COOP/COEP control at all |

## Transferable practices

1. **Ship an identity file next to the wasm, not just inside the filename** — the EJS
   `cores/reports/<core>.json` pattern (`{core, buildStart, buildEnd, options}`) plus `?v=<buildStart>`
   is the cheapest bridge between "the number I measured" and "the artifact that made it"
   (S16, S29).
2. **Pin toolchains by digest and by comment** — Ruffle's `wasm-bindgen-cli --version 0.2.127` +
   "Be sure to update in test_web.yml, Cargo.toml, web/docker/Dockerfile, and web/README.md"
   (S6); emsdk's `./emsdk install 3.1.74` (S16) shows the value *and* the failure mode of tag-only.
3. **Channel as a build-time variable, not a build tree** — one cron pipeline, `release_channel`
   in, `nightly`/`stable` asset prefixes out (S1, S6).
4. **A reproducible-source archive beside the binary** — `reproducible-source.zip` with node_modules,
   target, .git, tests excluded (S6): a reviewer can rebuild the exact program from one download.
5. **Name a version seal, don't name a version string** — `version_seal.json` (S8) with `commitHash`
   + `build_date` + `version_channel` is exactly the shape our "ROM sha256 + program manifest +
   exe sha256" triple should take when it travels with an artifact.
6. **Hash-versioned filenames + 1-year immutable** — `/ruffle_web_bg.QDRSAAAZ.wasm` with
   `cache-control: public, max-age=31536000` (S11/S12) and `max-age=31536000, immutable` (S23) is the
   only correct pair for a multi-MB wasm; `sw.js`/HTML get `public, max-age=0, must-revalidate`
   (S21) so the page can be changed without waiting out the year.
7. **`_headers` is a file that must survive the build** — Cloudflare/Netlify both say "must end up in
   your deploy output", Netlify adds the Jekyll `include:` caveat, and Cloudflare says custom
   headers are *not* applied to Pages-Function responses (S19, S20): our CI must copy, not hope.
8. **Content-type is a first-class deploy artifact** — `application/wasm` must be a *checked*
   response header; the Ruffle wiki treats `Incorrect response MIME type. Expected 'application/wasm'`
   as the standard deploy bug (S4, S3, S28: `content-type` in Vercel's system-response list).
9. **Compression is a deploy decision, not a runtime one** — brotli `wasm` is on Vercel's auto list,
   with 14/21/17% deltas (S28); itch.io needs `.br`/`.gz` files to carry their own encoding signal
   (S18); EJS ships 300 MB `.7z` release archives (S17).
10. **The cache-bust must be part of the identity chain** — `?v=<buildStart>` means the *client's*
    IndexedDB and the CDN both key on the build (S29); URL-keyed caches + content-timestamped query
    is strictly more debuggable than a bare `max-age`.
11. **Refuse to cache when identity is missing** — "Could not fetch core report JSON! Core caching
    will be disabled" (S29) is the right failure mode: silent staleness is worse than slow load.
12. **Pre-cache by `cache.addAll` at `install`, versioned name, activate deletes old caches** —
    MDN (S26). For a wasm game, do *not* make the wasm a dependency of install (Offline Cookbook:
    "Bigger resources … won't delay install completing and won't cause installation to fail if
    caching fails").
13. **Cache-first for hashed assets; network-only for markup** — Workbox (S27): the split is exactly
    our `<hash>.wasm` vs `index.html`.
14. **Isolation gates go in code, with a message to the site owner** — EmulatorJS's
    `startGameError("Error for site owner")` + "Threads requires 2 headers to be set…" names the
    failure and the fix (S29); the COOP/COEP pair itself is standard
    (`same-origin` / `require-corp`) but is *not* documented by these four hosts, so our own docs
    must carry it.
15. **The download-vs-embed decision is a channel decision** — itch.io: big projects should be
    downloadable, and the HTML/zip host has a hard ceiling (500 MB / 200 MB / 1000 files) (S18);
    Ruffle's own `web-selfhosted.zip` ~3 MB zip is a *package*, not a *payload* — Ruffle pays its
    14 MB payload by CDN, we would pay ours by an asset server (S7, S17: the EJS `.7z` is 303,554,683 B).
16. **GitHub Pages cannot serve custom response headers** — the doc mentions only static files +
    build; if our wasm needs COOP/COEP (`require-corp`) or `application/wasm`, Pages is a
    non-host unless fronted (S22). [INFERENCE]
17. **Two-tier cache: CDN TTL + browser IndexedDB** — EJS default `maxAge 7200 min` / `maxSize 4096 MB`
    LRU + Cloudflare `max-age=432000` (S14, S17): a CDN TTL alone does nothing for a *revisit* of a
    14 MB asset that the browser must re-fetch; IndexedDB does.
18. **A core↔runtime minimum-version gate** — `build.json: {"minimumEJSVersion": "4.3.0"}` (S16)
    is how a payload rejects a too-old runtime instead of corrupting state.

## Adopt first

### 1. Pin the toolchain and the *provenance* of the wasm in CI, as one seal file

Today the emsdk tag lives in a Dockerfile or a README; the exe sha is computed by whoever notices.
Emit `build/provenance/seal.json` from the build job, with the fields Ruffle's seal has
(S8/S2):

```jsonc
{
  "rom_sha256": "…",                     // capture identity we already compute
  "program_manifest_sha256": "…",         // generated C program digest
  "emscripten_emsdk_sha256": "…",         // `emsdk/VERSION` content hash, not the tag
  "wasm_sha256": "…",                     // sim.wasm
  "generated_c_manifest_sha256": "…",     // bank cfg + program_manifest.json
  "git_commit": "…", "build_date": "…",
  "channel": "nightly"                     // or "stable"
}
```

Concrete steps:
* a `cd ~/serve` style precedent aside: in `tools/`, add `wasm-seal.sh` that runs
  `sha256sum` over `port/build/FinalFantasyIII…` `sim.wasm`, `program_manifest.json`, and the emsdk
  `VERSION` file, then writes the JSON above.
* Pin emsdk **by digest** in the CI image line, e.g.
  `image: emscripten/emsdk:3.1.74@sha256:<digest>`, mirroring Ruffle's discipline comment
  ("Keep the version number in sync in all workflows" — S6); a bare `:latest`/`:upstream` tag makes
  every corpus number unverifiable after one month.
* Assert the seal at the top of the measurement job: fail if the binary sha in the seal does not
  equal the sha of the binary being run (this is the exact bug class from 2026-12-09).

### 2. Version every wasm artifact by content hash, and publish a manifest + zip next to it

Adopt the EJS/Ruffle pair directly: Ruffle emits `ruffle-<ver>-web-selfhosted.zip` from
`web/packages/selfhosted/dist` (S6:603-605) and the package itself carries
hash-named wasm files (S11). So, in our CI:

* `sim.<12hex>.wasm` (and keep `sim.wasm` only as an alias the job refuses to publish) —
  `actions/upload-artifact@…` a `sim-wasm-<gitsha>-<builddate>-<short12>.zip` plus
  `manifest.json` = the seal JSON above.
* Add a `reproducible-source.zip` (git archive of the repo at the build commit) beside it like
  Ruffle's own archive step; keep it small by excluding `build/` (S6 excludes `node_modules`,
  `target`, `.git` — and our own `build/` lesson: 107 GB of it is why that exclusion is load
  -bearing here).
* Then deploy to the static host with: `Cache-Control: public, max-age=31536000, immutable` on the
  hash-named wasm, `Cache-Control: public, max-age=0, must-revalidate` on `index.html`/`sw.js`
  (S23, S21); set both via a `_headers` file that the CI copies into the publish dir (S19, S20).

### 3. Gate the wasm's runtime identity at load time — refuse to run "old page + new core"

Adopt the EJS report/cache-buster pair (S16, S29) as our browser-side counterpart of the
capture-identity check:

* Ship `wasm/report.json` (`{core:"sim", buildStart, buildEnd, program_manifest_sha256, wasm_sha256}`).
* The loader fetches the report first, then requests the wasm with `?v=<buildStart>`, and on
  report-missing it must *not* run a cached core: "Core caching will be disabled" is the message
  to imitate (S29).
* If we ever add threads: copy the EmulatorJS probe semantics exactly — gate on
  `typeof window.SharedArrayBuffer === "function"` and emit a "requires 2 headers … Error for site
  owner" style diagnostic (S29), i.e. a message a host owner can act on. Pin the values to
  `Cross-Origin-Opener-Policy: same-origin` + `Cross-Origin-Embedder-Policy: require-corp`
  (standard pair; note that none of the four static-host docs name them — S19-S24 verified 0
  matches — so our own README must).
* Add `sw.js` with cache-first over hash-named assets, `install` pre-caching with a
  **non-blocking** add of the wasm (the Offline Cookbook's "not as a dependency" recipe —
  `caches.open('sim-v1').then(c => c.addAll([big assets]))` without handing that promise to
  `event.waitUntil`) — so a half-cached wasm cannot brick the boot page (S26, S27,
  https://web.dev/offline-cookbook).

## Uncertain / [INFERENCE]

* **COOP/COEP values** are quoted as the standards (`same-origin`, `require-corp`), *not* from the
  four hosting docs. I verified their absence there (count-scan across five fetched pages: 0
  `Cross-Origin-Opener-Policy`), and only EmulatorJS's shipped string says "2 headers … See
  https://stackoverflow.com/a/68630724" (S29) without naming them. Everything hosting-side is
  mechanism (the `_headers`/`vercel.json`/`[[headers]]` syntax), which is fully documented.
* **itch.io + SharedArrayBuffer** — the docs page contains neither SharedArrayBuffer nor any thread
  nor any header-authoring feature (verified). The *absence* of permission is not a documented
  prohibition; I state this as a hosting-capability finding, not a quote. [INFERENCE]
* **GitHub Pages cannot set custom response headers** is inferred from the silence of S22 (the
  doc's own description of the service lists only "HTML, CSS, and JavaScript files straight from a
  repository … optionally runs the files through a build process"). It is a strong inference from
  an official-features doc with no header section, but it is an inference.
* `https://web.dev/articles/precaching` (named in the brief) **returns 404** (verified via 200-check
  of the path and of three plausible neighbours). I substituted https://web.dev/offline-cookbook
  (200) and https://developer.chrome.com/docs/workbox/caching-strategies-overview (200) and quoted
  those. Likewise the brief's `developers.cloudflare.com/fundamentals/reference/response-headers/`
  URL is a live 404 (verified `404` for both trailing-slash and `index.html`); the actual page is
  `…/fundamentals/reference/http-headers/`, and it contains no `Cross-Origin*` at all (grep
  verified). Netlify's headers page moved from `/configuration/headers/` (404) to
  `https://docs.netlify.com/manage/routing/headers.md`.
* **EmulatorJS core commit pinning**: `cores.json` in the build repo (S16) has *no* commit/branch
  fields, so cores are pinned by **fork repo + clone HEAD + `--depth 1`** — reproducibility of the
  core payload rests on the nightly build timestamp in the report JSON, not a git sha. I flag this
  as the *anti*-model for us: adopt their report-file idea, not their pin-free-ness.
* EJS `version.json`'s `"current_version": 999999` with the `read_me` field is what the CDN
  currently serves (S17); it is unclear whether that placeholder is deliberate. We should copy the
  *shape* (`version.json` as a pointer), not the value.
* **The 8-char filename segment of `ruffle_web_bg.QDRSAAAZ.wasm` is opaque; I cannot prove it is a
  content digest.** The build emits `dist/ruffle_web_bg.wasm` (build_wasm.ts:142) and esbuild's
  `file` loader rewrites the emitted name ("so esbuild copies the referenced files, named after
  `assetNames`", esbuild_wasm_assets.ts) — so the segment is esbuild's own content-hash of the file
  bytes. [INFERENCE on mechanism, not on value.]
* All file paths and URLs above were fetched on **2026-12-11** from this workstation; the Ruffle
  tree read as branch **`master`** (`main` is a 14-byte 404 for README.md/package.json; the repo's
  `refInfo` says `"defaultBranch":"master"`). EmulatorJS read as `main`. The live CDN header probes
  (unpkg, jsDelivr, cdn.emulatorjs.org) are point-in-time `curl -sI` observations, not documentation.
* Ruffle's demo deploy (amend + `force: true`, S32) is the *demo site*'s publishing mechanism. I do
  **not** propose it for our release flow; it is listed because it shows how a project separates
  "what users download" from "what the site serves", and because a force-push deploy is precisely
  what a *pinned artifact* makes impossible. [INFERENCE]
