#!/usr/bin/env bash
# Phase 3 trial loop: authority (+dispatches) -> cfg overlay -> generate -> build -> headless run.
#
#   tools/aot-trial.sh [--emit all|named] [--frames-sec 45] [--pixels]
#
# Writes everything under build/ (git-ignored: the overlay and generated C contain ROM bytes).
# Prints analysis counts, unresolved-abandon sites, first non-black frame and the LLE-vs-AOT
# WRAM comparison against build/frames-sym (the all-interpreter reference run).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
EMIT=all; SECS=45; PIXELS=0
while [ $# -gt 0 ]; do
  case "$1" in
    --emit) EMIT="$2"; shift 2;;
    --frames-sec) SECS="$2"; shift 2;;
    --pixels) PIXELS=1; shift;;
    *) echo "unknown arg $1" >&2; exit 2;;
  esac
done
export PATH="$HOME/.cargo/bin:$PATH"
# PORT: game project tree (default port/; e.g. build/port-up for a framework trial).
# GEN_FLAGS: extra generate flags; default enables upstream region-paced timing (research 07).
# TAG: suffix for this trial's work dirs so trials can run side by side.
# Paced MMIO stores come from port/recomp/generate.toml ([emitter] paced_mmio). Committed value
# is "all" (our 76fc2d3, 2026-12-05); "writes" was the value from ed1442a until then. The recipe
# validates this key, so check `tools/generation_recipe.py` for the accepted set at the fork SHA
# you are building from — at `ad6acbc2` it rejects "all", which is why a pre-!23 variant needs the
# recipe moved too, not just the runtime. This line used to assert "writes" and so misled a variant
# lane into believing the committed tree was a pre-!23 build (docs/research/42 §9, §12).
PORT="${PORT:-port}"; GEN_FLAGS="${GEN_FLAGS---instruction-blocks --region-paced}"; TAG="${TAG:-aot}"
# Work dirs for this trial. Defaults keep the historical shared paths so every existing reader
# (tools/why_lle.py, tools/directives-check.sh, tools/cosim.sh) is unaffected. But the header has
# always promised trials "side by side" while RECDIR/AUTHDIR were hardcoded: a second generation
# `rm -rf`s the first one's overlay, and analysis done afterwards silently describes the wrong tree.
# That is how the era-1 manifest was destroyed. Opt in with TRIAL_DIRS=1 to get genuinely isolated
# per-TAG work dirs; then the shared overlay stays intact and needs no backup dance.
if [ "${TRIAL_DIRS:-0}" = 1 ]; then RECDIR="build/recomp-aot-$TAG"; AUTHDIR="build/authority-cfg-aot-$TAG"; else RECDIR="build/recomp-aot"; AUTHDIR="build/authority-cfg-aot"; fi
ROM=vanilla/ff3_us_v1.1.sfc
AUTH=authority/ff3_us_v1.1.authority.json
DISP=authority/ff3_us_v1.1.dispatch.json
python3 -I tools/add_dispatches.py "$AUTH" "$ROM" "$DISP" | head -1

rm -rf "$RECDIR" "$AUTHDIR"
cp -r "$PORT/recomp" "$RECDIR"
# readable names from the locally fetched disassembly (GPL-3); never committed (tools/local_names.py)
python3 -I tools/local_names.py apply "$RECDIR"/symbols.toml external/ff6/build/en/rom/ff6-en.dbg "$RECDIR"/symbols.toml
# entry widths the importer left unset, from instruction lengths on every path (opt out with ENTRY_WIDTHS=0)
[ "${ENTRY_WIDTHS:-1}" = 1 ] && python3 -I tools/infer_entry_widths.py "$AUTH" "$RECDIR"/symbols.toml
[ "$EMIT" = all ] && sed -i 's/^emit = false/emit = true/' "$RECDIR"/symbols.toml
python3 external/snesrecomp/tools/ingest_disassembly_authority.py --rom "$ROM" --authority "$DISP" \
  --cfg-dir "$RECDIR" --out-dir "$AUTHDIR" >/dev/null
[ "${EXIT_WIDTHS:-1}" = 1 ] && python3 -I tools/infer_exit_widths.py "$AUTH" "$AUTHDIR"
# local-lane exit-width survey (cross-checked against caller continuations); opt out with LANE_EXITS=0
if [ "${LANE_EXITS:-1}" = 1 ] && [ -s build/fleet/exit.all.results.jsonl ]; then
  python3 -I tools/fleet/exit_pass.py check build/fleet/exit.prompts.jsonl build/fleet/exit.all.results.jsonl "$AUTHDIR" "$AUTH"
fi
# per-variant exit widths (no caller cross-check): default on since 2026-12-02 (frame + replay gates
# passed); opt out with LANE_VARIANT_EXITS=0. Every exitvar*.prompts.jsonl / exitvar*.results.jsonl
# pair is applied, so a later batch is added alongside the gated ones instead of rewriting them.
if [ "${LANE_VARIANT_EXITS:-1}" = 1 ]; then
  for _res in build/fleet/exitvar*.results.jsonl; do
    [ -s "$_res" ] || continue
    _pro="${_res%.results.jsonl}.prompts.jsonl"
    [ -s "$_pro" ] || continue
    python3 -I tools/fleet/exit_variant_pass.py check "$_pro" "$_res" "$AUTHDIR" "$AUTH"
  done
fi
# exit widths proven from the callee's own code, for callees still without a fact; opt out with PROVE_EXITS=0
[ "${PROVE_EXITS:-1}" = 1 ] && python3 -I tools/prove_exit_widths.py "$DISP" "$AUTHDIR"
# dispatch tables the replay corpus observed and the analyzer could not resolve: one
# unresolved computed jump keeps its whole function interpreter-only (docs/research/05,
# has_lle_indirect_edge). Value-matched ptrtail, so an unseen pointer still falls back.
# Opt out with CAPTURE_DISPATCH=0; point elsewhere with COV_DIR.
if [ "${CAPTURE_DISPATCH:-1}" = 1 ] && [ -d "${COV_DIR:-build/cov-current}" ]; then
  python3 -I tools/dispatch_from_capture.py "${COV_DIR:-build/cov-current}" "$AUTHDIR"
fi
# WRAM-resident routines the corpus actually executed, compiled literally (the ~24% WRAM bucket).
# Bounded by the fork's one-blob-per-synthetic-bank budget; opt out with RAM_ROUTINES=0.
if [ "${RAM_ROUTINES:-1}" = 1 ] && [ -d "${COV_DIR:-build/cov-current}" ]; then
  python3 -I tools/ram_routines_from_capture.py "${COV_DIR:-build/cov-current}" "$AUTHDIR"
fi
# The generated overlay is a BUILD INPUT, so a fact that lived in one generation's overlay and
# vanished from the next is an unrequested behaviour change - that is exactly how the bank $C3
# exit facts disappeared with no gate noticing. Snapshot the finished overlay into
# build/cfg-archive/<UTC>/ and diff it against the previous snapshot BEFORE spending an emit and a
# run on it. Exit 1 = facts lost between generations: abort. Exit 3 = a committed/reviewed fact is
# not in the overlay (human review vs prover disagree, adjudication pending): print and continue,
# because both files are live inputs (force_lle in the committed cfg is honoured 0/2,730 vs 97.5%)
# so that disagreement changes no build behaviour by itself. Opt out with CFG_SNAPSHOT=0.
if [ "${CFG_SNAPSHOT:-1}" = 1 ]; then
  CFG_RC=0
  tools/directives-check.sh --snapshot-overlay > "build/cfg-snapshot-$TAG.log" 2>&1 || CFG_RC=$?
  case $CFG_RC in
    0) : ;;
    3) echo "aot-trial: NOTE exit-fact adjudication pending - see build/cfg-snapshot-$TAG.log" >&2 ;;
    *) echo "aot-trial: ABORT overlay exit-fact drift - see build/cfg-snapshot-$TAG.log" >&2; exit 1 ;;
  esac
fi

( cd "$PORT" && python3 snesrecomp/snesrecomp_cli.py generate --rom "$ROOT/$ROM" --cfg-dir "$ROOT/$AUTHDIR" \
    --out-dir src/gen --funcs-h "$ROOT/$AUTHDIR/funcs.h" --project-root "$PWD" --cfg-roots $GEN_FLAGS \
    > "$ROOT/build/gen-$TAG.log" 2>&1 ) || { tail -20 "build/gen-$TAG.log"; exit 1; }
# generated code includes recomp/funcs.h: install the declarations this generation produced
cp "$AUTHDIR/funcs.h" "$PORT/recomp/funcs.h"
# Provenance for the generated manifest. EMIT defaults to `all`, so by default this generation
# promotes EVERY symbol and the node dispositions in src/gen/program_manifest.json describe a
# trial, not the committed configuration. Two agents have now read a promoted manifest as if it
# were committed state; tools/why_lle.py warns loudly when the sidecar says so.
python3 - "$PORT" "$EMIT" "$TAG" "$GEN_FLAGS" <<'PY'
import json, sys, time
port, emit, tag, flags = sys.argv[1:5]
path = "%s/src/gen/program_manifest.provenance.json" % port
json.dump({"emit": emit, "tag": tag, "port": port, "gen_flags": flags.strip(),
           "written": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "note": "node dispositions in program_manifest.json reflect THIS trial; with emit=all "
                   "every symbol is promoted, so they are NOT the committed build's"},
          open(path, "w"), indent=1)
PY
grep -E "^analysis: [0-9]+ (roots|AOT)" "build/gen-$TAG.log"
# Archive every manifest this script produces. Each run OVERWRITES $PORT/src/gen, so without this
# a later trial silently destroys the only evidence of an earlier one -- it happened on 2026-12-05
# when a reanchor run clobbered the manifest that had produced the corpus baseline being
# investigated, leaving node-by-node comparison impossible. Keep the newest 20.
mkdir -p build/manifests
cp "$PORT/src/gen/program_manifest.json" \
   "build/manifests/$(date +%Y%m%dT%H%M%S)-$TAG-$(basename "$PORT").json" 2>/dev/null || true
ls -1t build/manifests/*.json 2>/dev/null | tail -n +21 | xargs -r rm -f
if [ -f "$PORT/src/gen/program_manifest.provenance.json" ]; then
  cp "$PORT/src/gen/program_manifest.provenance.json" \
     "build/manifests/$(date +%Y%m%dT%H%M%S)-$TAG-$(basename "$PORT").provenance.json" 2>/dev/null || true
fi
# Record what generation produced the program now on disk, BEFORE the compile, so a GEN_ONLY run
# gets an identity too. Without this, nothing on disk says which program `src/gen` holds: a lane
# that regenerated a tree could not prove it, and the next build silently compiled the committed
# program instead — that is how a 6-minute regeneration was destroyed at 00:49 (doc 42 §10, and the
# defect write-up docs/status/2026-12-05-aot-build-not-reproducible.md).
# Only PORT=port is recorded: gen.lock describes the program under port/src/gen, so stamping it
# after a trial build into another tree would attach a true-looking identity to the wrong program.
if [ "$PORT" = port ] && [ "${GEN_LOCK_SKIP:-0}" != 1 ]; then
  bash tools/gen-lock.sh || echo "WARN: gen-lock.sh failed; $TAG has no recorded generation identity" >&2
fi

# `-j$(nproc)` here is what OOM-killed the owner's desktop on 2026-12-05: a
# 403-TU tree built at full width next to resident emulator hosts. The default
# matches the cosim.sh convention, so an unattended run is safe; the operator
# can still widen it.
cmake --build "$PORT/build" -j"${JOBS:-4}" > "build/build-$TAG.log" 2>&1 || { grep -m5 " error" "build/build-$TAG.log"; exit 1; }

# GEN_ONLY=1 skips the compile and the guest frame run below: eligibility and
# manifest-gate analysis is answered by the emit step above, so paying for a
# 403-TU build and a guest launch next to a live co-sim buys nothing.
if [ "${GEN_ONLY:-0}" = 1 ]; then
  echo "GEN_ONLY=1: skipping the compile and the framedump guest run"
  exit 0
fi

OUT="build/frames-$TAG"; rm -rf "$OUT"; mkdir -p "$OUT"
ENVV=(SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy)
[ "$PIXELS" = 1 ] && ENVV+=(SNESRECOMP_FRAMEDUMP_PIXELS=1 SNESRECOMP_FRAMEDUMP_END=2400)
mkdir -p "$PORT/build/saves"; head -c 8192 /dev/zero > "$PORT/build/saves/save.srm"   # hermetic SRAM
env "${ENVV[@]}" timeout "$SECS" "$PORT/build/FinalFantasyIiiSNESRecomp" --no-launcher --framedump "$OUT" "$ROM" \
  > "build/run-$TAG.log" 2>&1 || true
NFR=$(ls "$OUT" | grep -c '^frame_.*\.json$' || true)
[ "$NFR" -gt 0 ] || { echo "FAIL: host produced no frames"; tail -20 "build/run-$TAG.log"; exit 1; }
grep -E "frame service|exit:" "build/run-$TAG.log" | sed 's/^\[host [^]]*\] //'
echo "abandon sites: $(grep -c '\[unresolved-abandon\]' "build/run-$TAG.log")  brk: $(grep -c '\[brk\]' "build/run-$TAG.log")"
grep '\[unresolved-abandon\]' "build/run-$TAG.log" | head -5 || true
FRAMES_DIR="$OUT" python3 -I - <<'EOF'
import json, glob, os
def crcs(d):
    out = {}
    for f in glob.glob(d + "/frame_*.json"):
        j = json.load(open(f)); out[j["frame"]] = j["crc32_wram"]
    return out
a, b = crcs("build/frames-sym"), crcs(os.environ.get("FRAMES_DIR", "build/frames-aot"))
common = sorted(set(a) & set(b)); diff = [f for f in common if a[f] != b[f]]
print(f"LLE vs AOT WRAM: {len(common)} frames, {len(diff)} differ, first {diff[:3]}")
EOF
