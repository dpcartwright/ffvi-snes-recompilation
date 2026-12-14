#!/usr/bin/env bash
# Phase 3 gate: differential co-simulation of the AOT port (A) against the interp816 reference (B).
#
#   tools/cosim.sh [--ref lle|interp816] [--max N] [--compare ram,ppu,cart] [--grace K] [--mask RANGES]
#                  [--stride N] [--script replay/X.port.txt] [--port-base P] [--sram FILE]
#
# --stride N: checkpoint every N frames (coarse sweep; then re-run --stride 1 on the window).
# --max counts CHECKPOINTS, so frames covered = max x stride. --script runs the same scene script on
# both sides. --sram FILE boots both sides from that 8 KiB battery image instead of zero SRAM (the
# story-point corpus, tools/save_corpus.py; pair it with FF3_INPUT_FILE=<entry>.input.txt).
# --port-base lets several co-sims run in parallel (A=P, B=P+1).
# Mask ranges (defaults): see the mask note below -- waived for provenance, not as dead stack.
#
# --ref lle (default, the Phase 3 gate): B = the same port generated with every routine
# interpreted (build/port-lle), i.e. same host, two execution models. --ref interp816: B = the
# framework's reference driver (differs by host frame-driver timing; see docs/status).
# Default mask: see the mask note below; a passing run does NOT assert full RAM equality.
#
# Builds port/build-cosim (the game with -DSNES_COSIM=ON) and build/cosim-ref (port/cosim, the
# framework's game-neutral reference) if missing, then runs tools/snes_cosim.py.
# Default compare set = game-visible state. CPU registers, DMA timers and the APU are excluded
# until the checkpoint ruler is instruction-aligned: the two execution models reach a frame
# boundary at different points of the boot APU-poll loops (docs/status 2026-12-01).
# Mask note (MASK below): these ranges are waived for PROVENANCE, never as dead stack (docs/decisions/0030, docs/research/45-mask-range-writers.md).
# $15D0-$15FC is NOT stack: SP is 8-bit, so (ldx #$15ff / txs) puts the stack at $DB:0100-$01FF - measured 3,072/3,072 zero in field captures - while this
# band is half non-zero and changes between frames. $15E9/$15EB/$15ED/$15F5/$15FB have identified live writers (battle/equip.asm:24-30,:54,:62,:68,:74,:75,:81);
# $15D0-$15E8 has no writer cited in the ROM source yet also changes in live play, so a passing run does NOT assert full RAM equality. Split pending watchpoint.
# $F230-$F232: the world map saves $0520-$0BFF to $7E:F120-$F7FF on entry ($EE:908C) and copies it
# back on exit, so while it runs these hold the profiler bytes' copy (a story-point co-sim split
# there and nowhere else, cp 924, 2026-12-04).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; cd "$ROOT"
MAX=2400; COMPARE=ram,ppu,cart; GRACE=200; REF=lle; MASK=0x15D0-0x15FC,0x0630-0x0632,0xF230-0xF232; STRIDE=1; SCRIPT=; PORT_BASE=4500; SRAM=
while [ $# -gt 0 ]; do case "$1" in
  --max) MAX="$2"; shift 2;; --stride) STRIDE="$2"; shift 2;; --script) SCRIPT="$2"; shift 2;; --port-base) PORT_BASE="$2"; shift 2;; --sram) SRAM="$2"; shift 2;; --ref) REF="$2"; shift 2;; --mask) MASK="$2"; shift 2;; --compare) COMPARE="$2"; shift 2;; --grace) GRACE="$2"; shift 2;;
  *) echo "unknown $1" >&2; exit 2;; esac; done
ROM="$ROOT/vanilla/ff3_us_v1.1.sfc"
# Build parallelism is capped, not nproc(): a full 403-TU tree built wide
# (narrower than a full-core-count width) alongside resident emulator hosts is
# what OOM-killed the owner's desktop on 2026-12-05. Override with JOBS=n.
JOBS="${JOBS:-4}"
# The LLE reference must be built from the SAME committed tree as side A: the whole point of
# --ref lle is "same host, two execution models". Rebuilding it only when the binary is absent
# silently paired a fresh AOT side with a two-day-old reference on 2026-12-05 - 7 commits had
# landed under port/ in between, including "Compile MMIO reads: paced_mmio = \"all\"" and
# "beam events at boundaries", i.e. changes to the hardware model itself. The run produced 19
# divergences that each "reconverged" 1-3 checkpoints later: a mismatched-pair signature, and a
# verdict that would have been worthless. So fingerprint the inputs the reference is copied from
# (tracked blob SHAs under port/ plus the vendored fork pin) and rebuild on any change.
REF_FP() {
  { git -C "$ROOT" rev-parse HEAD; (cd "$ROOT/port" && git ls-files -s .); \
    grep -E '^snesrecomp' "$ROOT/external.pins" 2>/dev/null; } | sha256sum | cut -d' ' -f1
}
STAMP=build/port-lle/.inputs.sha
# build/cosim-ref (port/cosim) is the interp816 B side ONLY; --ref lle uses build/port-lle and never
# this binary. Building it unconditionally broke --ref lle runs after the framework moved to shared
# cores: the standalone project compiles runner/src but links neither the recomp-mod-core hash service
# nor the port's interp_watch_*/dsp_clock/rtl_cpu_* symbols (undefined rmod_sha256_bytes, ...). Only
# build it when it will actually be used, so the Phase 3 gate does not depend on a stale project.
if [ "$REF" = interp816 ]; then
  [ -x build/cosim-ref/ff3_cosim_ref ] || { cmake -S port/cosim -B build/cosim-ref -DCMAKE_BUILD_TYPE=RelWithDebInfo >/dev/null && cmake --build build/cosim-ref -j"$JOBS" >/dev/null; }
fi
cmake -S port -B port/build-cosim -DCMAKE_BUILD_TYPE=RelWithDebInfo -DSDL_UNIX_CONSOLE_BUILD=ON -DSNES_COSIM=ON >/dev/null
cmake --build port/build-cosim -j"$JOBS" >/dev/null
if [ "$REF" = lle ]; then
  WANT=$(REF_FP)
  if [ ! -x build/port-lle/build-cosim/FinalFantasyIiiSNESRecomp ] || [ "$(cat "$STAMP" 2>/dev/null)" != "$WANT" ]; then
    echo "cosim: LLE reference is stale or absent - rebuilding from the committed tree (this takes several minutes)" >&2
    rm -rf build/port-lle && mkdir -p build/port-lle
    (cd port && git ls-files | tar -cf - -T -) | tar -xf - -C build/port-lle
    ln -sfn ../../external/snesrecomp build/port-lle/snesrecomp
    # B must be generated with every routine interpreted. The tree copied above is the *working
    # tree*, and since the emit=all promotion was committed (3bd5417) it carries `emit = true` for
    # every row — so without this strip the "LLE reference" is the promoted program and the guard
    # below aborts (correctly). This is the strip the 2026-12-07 guard note says was missing.
    sed -i 's/^emit[[:space:]]*=[[:space:]]*true/emit = false/' build/port-lle/recomp/symbols.toml
    (cd build/port-lle && PATH="$HOME/.cargo/bin:$PATH" SNESRECOMP_ROOT="$PWD/snesrecomp" bash tools/regen.sh --rom "$ROM" >/dev/null \
      && cmake -S . -B build-cosim -DCMAKE_BUILD_TYPE=RelWithDebInfo -DSDL_UNIX_CONSOLE_BUILD=ON -DSNES_COSIM=ON >/dev/null \
      && cmake --build build-cosim -j"$JOBS" >/dev/null) || { echo "cosim: LLE reference build FAILED" >&2; exit 1; }
    echo "$WANT" > "$STAMP"
  fi
  # Guard (added 2026-12-07, after two 2,400-checkpoint GATE PASS lines were found void): the reference is
  # only a reference if nothing in it is emitted. B is built from the *working tree* (git ls-files lists
  # paths; tar ships their working-tree contents) and is reused while REF_FP = HEAD + `git ls-files -s` +
  # fork pin matches — and that hash covers the INDEX, so staging anything under port/ invalidates B and
  # the next run rebuilds it from a tree that may already carry a promotion. A promoted A against a
  # promoted B agrees with itself and passes happily. Nothing strips a promotion from B:
  # -DSNESRECOMP_FRAME_IMPL=LLE selects the frame loop, a different axis entirely.
  EMIT_A=$(grep -c '^emit = true' port/recomp/symbols.toml 2>/dev/null || true); EMIT_A=${EMIT_A:-0}
  EMIT_B=$(grep -c '^emit = true' build/port-lle/recomp/symbols.toml 2>/dev/null || true); EMIT_B=${EMIT_B:-0}
  if [ "$EMIT_B" != "0" ] && [ "${COSIM_ALLOW_PROMOTED_REF:-0}" != 1 ]; then
    echo "cosim: ABORT — the LLE reference is promoted (emit=true: reference=$EMIT_B, candidate=$EMIT_A)." >&2
    echo "         B was (re)built from a tree that already carried a promotion, so this pair compares the" >&2
    echo "         program with itself and any PASS is worthless. Rebuild it from a clean tree:" >&2
    echo "           git checkout -- port/recomp && ./port/tools/regen.sh --rom <rom> && bash tools/gen-lock.sh" >&2
    echo "         then re-run this gate (the stamp refreshes and B becomes all-interpreted)." >&2
    echo "         COSIM_ALLOW_PROMOTED_REF=1 overrides, for a deliberate same-program control." >&2
    exit 1
  fi
  # Provenance for a reader of the log: mtimes alone could not tell whether A and B
  # were built from the tree the operator thought, and a mismatched pair (fresh AOT
  # side against a stale reference) is what produces convincing fake divergence; an
  # earlier probe run settled that afterwards with `git diff` because the log could
  # not say it. So record each side's generation
  # digest. **Do NOT assert MAN_A == MAN_B**: B is the all-LLE reference and is *supposed* to differ
  # (10 bank_* symbols vs ~9.5k on the A side); an equality check here would fire on every valid run
  # and teach everyone to ignore the banner. Staleness of B is what the WANT/STAMP logic above exists
  # to catch; these digests are identity, recorded so a verdict can be attributed to a generation.
  MAN_A=$(sha256sum "$ROOT/port/src/gen/program_manifest.json" 2>/dev/null | cut -c1-12)
  MAN_B=$(sha256sum "$ROOT/build/port-lle/src/gen/program_manifest.json" 2>/dev/null | cut -c1-12)
  DIRTY=$(git -C "$ROOT" status --porcelain port/src/gen 2>/dev/null | wc -l)
  echo "cosim: A=$(stat -c %.19y port/build-cosim/FinalFantasyIiiSNESRecomp 2>/dev/null) gen=${MAN_A:-none} emit=${EMIT_A} head=$(git -C "$ROOT" rev-parse --short HEAD) dirty_gen_files=$DIRTY" >&2
  echo "cosim: B=$(stat -c %.19y build/port-lle/build-cosim/FinalFantasyIiiSNESRecomp 2>/dev/null) gen=${MAN_B:-none} emit=${EMIT_B} tree=${WANT:0:12} head=$(git -C "$ROOT" rev-parse --short HEAD)" >&2
  B_CMD="$ROOT/build/port-lle/build-cosim/FinalFantasyIiiSNESRecomp --no-launcher ${SCRIPT:+--script $ROOT/$SCRIPT} $ROM"
else
  B_CMD="$ROOT/build/cosim-ref/ff3_cosim_ref $ROM --no-render"
fi
# Both sides boot from the same battery RAM. Each build directory keeps its own saves/save.srm
# (the host's anchored save dir), so a freshly built side used to start from different SRAM and
# the `cart` subsystem split at checkpoint 2 (measured 2026-12-03 after rebuilding build/port-lle).
# Same zero image tools/replay.sh uses; the .bak would be restored over it by the host, so it goes.
SRAM_ZERO="$ROOT/build/replay/sram_zero.bin"
[ -s "$SRAM_ZERO" ] || { mkdir -p "$(dirname "$SRAM_ZERO")" && head -c 8192 /dev/zero > "$SRAM_ZERO"; }
for d in port/build-cosim build/port-lle/build-cosim; do
  [ -d "$d" ] || continue
  mkdir -p "$d/saves" && cp "${SRAM:-$SRAM_ZERO}" "$d/saves/save.srm" && rm -f "$d/saves/save.srm.bak"
done
# The A-side binary embeds the program on disk in port/src/gen, and port/gen.lock records WHICH
# generation that is. Verify the lock before launching, so no co-sim result can be quoted later
# without knowing the program it came from (docs/status/2026-12-05-aot-build-not-reproducible.md).
# Costs a few seconds of hashing over the generated C, reads no ROM, writes nothing; GEN_LOCK_SKIP=1
# is the operator escape hatch and says so loudly on stderr.
if [ "${GEN_LOCK_SKIP:-0}" = 1 ]; then
  echo "cosim: GEN_LOCK_SKIP=1 — running with NO verified program identity" >&2
elif ! GL_OUT=$("$ROOT/tools/gen-lock-check.sh" 2>&1); then
  echo "cosim: ABORT — port/gen.lock does not describe the program on disk:" >&2
  printf '%s\n' "$GL_OUT" | grep -E '^(FAIL|gen-lock-check:)' | sed 's/^/         /' >&2
  echo "         Re-record after any regeneration with tools/gen-lock.sh, or set GEN_LOCK_SKIP=1." >&2
  exit 1
fi
exec python3 external/snesrecomp/tools/snes_cosim.py \
  --a-cmd "$ROOT/port/build-cosim/FinalFantasyIiiSNESRecomp --no-launcher ${SCRIPT:+--script $ROOT/$SCRIPT} $ROM" \
  --b-cmd "$B_CMD" \
  --a-env SDL_VIDEODRIVER=dummy --a-env SDL_AUDIODRIVER=dummy \
  --b-env SDL_VIDEODRIVER=dummy --b-env SDL_AUDIODRIVER=dummy --ram-mask "$MASK" \
  --a-port "$PORT_BASE" --b-port "$((PORT_BASE + 1))" --stride "$STRIDE" --max "$MAX" --compare "$COMPARE" --transient-grace "$GRACE"
