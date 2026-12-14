# cjob.sh STAGE JOBS CHUNK MINAVAIL rNN... : build each single-row variant incrementally, then run the drift set on it.
set -uo pipefail
STAGE=$1 J=$2 CH=$3 MA=$4; shift 4
log() { echo "=== $(date -u +%FT%TZ) $*"; }
# A compiler orphaned by an earlier killed job can finish writing an object
# after the next sync, leaving a stale .o newer than its source that make
# never rebuilds (a prior run left it half-built, 2026-12-10). Refuse to build over one.
if pgrep -f "$STAGE/port/(src|build)/" >/dev/null; then
  log "compilers still running in $STAGE/port; refusing to build"; pgrep -af "$STAGE/port/(src|build)/" | cut -c1-160; exit 7
fi
for v in "$@"; do
  rsync -rc --delete "$STAGE/vgen/$v/" "$STAGE/port/src/gen/" </dev/null
  want=$(cat "$STAGE/vgen/$v.digest"); got=$(sha256sum "$STAGE/port/src/gen/program_manifest.json" | cut -d' ' -f1)
  [ "$want" = "$got" ] || { log "$v MANIFEST MISMATCH $got"; continue; }
  t0=$(date +%s); nice -n 10 cmake --build "$STAGE/port/build" --target FinalFantasyIiiSNESRecomp -j "$J" > "$STAGE/logs/build-$v.log" 2>&1 </dev/null || { log "$v BUILD FAIL"; tail -n 20 "$STAGE/logs/build-$v.log"; continue; }
  mkdir -p "$STAGE/exe-$v/Configs"; cp "$STAGE/port/build/FinalFantasyIiiSNESRecomp" "$STAGE/exe-$v/"; cp "$STAGE/exe-base/Configs/"* "$STAGE/exe-$v/Configs/"
  printf 'exe_sha256 %s\nmanifest %s\nbuild_seconds %s\n' "$(sha256sum "$STAGE/exe-$v/FinalFantasyIiiSNESRecomp" | cut -d' ' -f1)" "$want" "$(( $(date +%s)-t0 ))" > "$STAGE/exe-$v/IDENTITY"
  log "$v built $(head -c 27 "$STAGE/exe-$v/IDENTITY")"
done
for v in "$@"; do
  [ -x "$STAGE/exe-$v/FinalFantasyIiiSNESRecomp" ] || continue
  bash "$STAGE/corpus-shard.sh" "$STAGE" "$STAGE/exe-$v" "$STAGE/vout-$v" "$STAGE/ids.txt" "$CH" "$MA" </dev/null 2>"$STAGE/logs/vshard-$v.log"; log "$v shard rc=$?"
done
for v in "$@"; do echo "=== RESULT $v"; cat "$STAGE/exe-$v/IDENTITY" 2>/dev/null; cat "$STAGE/vout-$v/summary.tsv" 2>/dev/null; done
log done
