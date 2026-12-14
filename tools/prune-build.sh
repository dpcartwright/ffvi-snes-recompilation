#!/usr/bin/env bash
# prune-build.sh - reclaim disk from build/ scratch without losing evidence.
#
# build/ is git-ignored scratch: per-run port trees, emulator binaries and gate
# output directories, each fully rebuildable from the pinned sources. It grows
# without bound (141 GB on 2026-12-08, 146 duplicate emulator binaries alone).
#
# The rule the owner set: keep the newest 5-10 copies of each kind of artifact,
# and never touch the small directories the docs and gates depend on.
#
# Usage:
#   tools/prune-build.sh              # dry run: print what would go, change nothing
#   tools/prune-build.sh --apply      # delete
#   KEEP_N=10 tools/prune-build.sh --apply
#
# Refuses to run if the repo has uncommitted or unpushed work, so nothing that
# exists only in the working tree can be destroyed by a prune.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD="$ROOT/build"
KEEP_N="${KEEP_N:-5}"
APPLY=0
case "${1:-}" in
  --apply) APPLY=1 ;;
  ""|--dry-run) ;;
  *) echo "usage: $0 [--apply]" >&2; exit 2 ;;
esac

say() { printf '  %s\n' "$*"; }
size_of() { du -sm "$1" 2>/dev/null | cut -f1; }

# ---------------------------------------------------------------- safety gate
if [ -n "$(git -C "$ROOT" status --porcelain)" ]; then
  echo "REFUSING: $ROOT has uncommitted changes. Commit or stash first." >&2
  git -C "$ROOT" status --porcelain | head -5 >&2
  exit 1
fi
if [ "$(git -C "$ROOT" rev-list --count '@{u}..HEAD' 2>/dev/null || echo 0)" != "0" ]; then
  echo "REFUSING: $ROOT has unpushed commits. Push first so nothing is lost." >&2
  exit 1
fi

# ------------------------------------------------------- never-delete list
# Small evidence directories the docs cite or the gates read. Deleting one of
# these costs a multi-hour regeneration, so they are exempt from every rule.
PROTECTED=(
  cov-current          # the 55 tier-2 corpus captures (the corpus gate's anchor)
  cov-playthrough2     # playthrough capture
  playthrough          # pt3 baseline log + the erokky_full movie every run needs
  saves                # the corpus itself
  wramsize             # WRAM measurement
  tas                  # TAS scripts
  pins manifests       # provenance
  web                  # published web client
  divcheck             # divergence-check harness output
  port-lle             # the all-LLE reference tree: the only valid co-sim reference
)
# Sub-paths that are protected inside otherwise-prunable directories.
PROTECTED_SUB=( "bisect/w0b" "saverun/ctrl-pure-FROZEN" )

# ------------------------------------------------------ what the docs cite
# A name the docs, tools or CI mention is a positive signal to keep: it is
# probably referenced by a gate or a written result. Names that are merely
# recent copies are the ones we prune.
CITED="$(grep -rhoE 'build/[A-Za-z0-9_.-]+' "$ROOT/docs" "$ROOT/README.md" "$ROOT/tools" \
         "$ROOT/AGENTS.md" 2>/dev/null | sed 's|^build/||' | sort -u)"

is_protected() { local n="$1"; for p in "${PROTECTED[@]}"; do [ "$n" = "$p" ] && return 0; done; return 1; }
is_cited()     { printf '%s\n' "$CITED" | grep -qx -- "$1"; }

# Delete a directory, honouring the dry-run switch. Returns bytes freed.
drop_dir() {
  local d="$1" reason="$2" mb
  mb="$(size_of "$d")"
  [ -z "$mb" ] && return 0
  if [ "$mb" -lt 100 ]; then return 0; fi   # under 100 MB: not worth the risk
  if [ "$APPLY" = "1" ]; then rm -rf -- "$d"; say "removed $(basename "$d") (${mb} MB) - $reason"
  else                        say "would remove $(basename "$d") (${mb} MB) - $reason"; fi
  echo "$mb"
}

before="$(df -m --output=avail "$BUILD" | tail -1 | tr -d ' ')"
echo "build/ prune  (KEEP_N=$KEEP_N, mode=$([ "$APPLY" = 1 ] && echo APPLY || echo dry-run))"
echo

# ------------------------------------------------- 1. port-* / frames-* trees
# Rebuildable copies of the port. Keep cited ones and the newest KEEP_N uncited.
for pattern in 'port-*' 'frames-*'; do
  # newest first; uncited only; skip any index < KEEP_N
  mapfile -t fam < <(find "$BUILD" -maxdepth 1 -type d -name "$pattern" -printf '%T@ %p\n' \
    | sort -rn | cut -d' ' -f2- | while read -r d; do
        n="$(basename "$d")"; is_protected "$n" && continue; is_cited "$n" && continue; echo "$d"; done)
  i=0
  for d in "${fam[@]:-}"; do
    [ -z "$d" ] && continue
    if [ "$i" -ge "$KEEP_N" ]; then drop_dir "$d" "copy: keeps newest $KEEP_N"; fi
    i=$((i+1))
  done
done

# ------------------------------------------- 2. big gate-output directories
# These hold one subdirectory per run. Keep the newest KEEP_N inside each, plus
# anything specifically protected.
for d in "$BUILD"/*/; do
  n="$(basename "$d")"
  [ "$n" = "*" ] && continue
  is_protected "$n" && continue
  case "$n" in port-*|frames-*) continue ;; esac   # handled above
  mb="$(size_of "$d")"; [ -z "$mb" ] && continue
  [ "$mb" -lt 100 ] && continue
  is_cited "$n" || continue      # uncited singletons: leave them, report only
  # inside a cited output directory, prune the run subdirs
  i=0
  while read -r sub; do
    sn="$n/$(basename "$sub")"
    for p in "${PROTECTED_SUB[@]}"; do [ "$sn" = "$p" ] && { sn=""; break; }; done
    [ -z "$sn" ] && continue
    if [ "$i" -ge "$KEEP_N" ]; then drop_dir "$sub" "run output in $n: keeps newest $KEEP_N"; fi
    i=$((i+1))
  done < <(find "$d" -maxdepth 1 -mindepth 1 -type d -printf '%T@ %p\n' | sort -rn | cut -d' ' -f2-)
done

# ------------------------------------- 3. loose emulator binaries at top level
i=0
while read -r b; do
  [ -z "$b" ] && continue
  if [ "$i" -ge "$KEEP_N" ]; then
    mb="$(size_of "$b")"
    if [ "$APPLY" = "1" ]; then rm -f -- "$b"; say "removed $(basename "$b") (${mb} MB) - loose binary, keeps newest $KEEP_N"
    else say "would remove $(basename "$b") (${mb} MB) - loose binary"; fi
  fi
  i=$((i+1))
done < <(find "$BUILD" -maxdepth 1 -type f -name 'FinalFantasyIiiSNESRecomp*' -printf '%T@ %p\n' | sort -rn | cut -d' ' -f2-)

after="$(df -m --output=avail "$BUILD" | tail -1 | tr -d ' ')"
echo
printf 'disk available: %s MB -> %s MB (%s MB freed)\n' "$before" "$after" "$((after-before))"
[ "$APPLY" = 1 ] || echo "(dry run: nothing was deleted; re-run with --apply)"
