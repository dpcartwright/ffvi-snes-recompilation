#!/usr/bin/env bash
# Report drift between the committed capture-derived directives and what a capture now discovers.
#
#   tools/directives-check.sh [cov-dir]        # default: newest of build/cov-disp, build/cov-current
#
# Exit-fact guard, no capture needed — runs even when no cov-dir is found:
#
#   tools/directives-check.sh [--committed-cfg DIR] [--overlay DIR] [--] [cov-dir]
#
# Agreement check, not an application check. Which file the emitter reads matters for what the
# answer MEANS: generation reads BOTH the committed `$PORT/recomp/*.cfg` and the `--cfg-dir`
# overlay (`tools/aot-trial.sh:72-73`), so a committed fact stays applied even when the overlay
# comments it out. (Measured 2026-12-05 by Main on the built binary: committed `force_lle` pins
# are honored — committed+`aot_eligible` 0/2,730 nodes emitted, unpinned 8,403/8,616 = 97.5%.)
# So this is a human-agreement signal between the two sources, and the missing-fact class it
# catches (a committed live fact the prover has commented out in the overlay as `# contradicted
# by the callee's code`) is a verdict disagreement to adjudicate, not a build fault: WARN, exit 3.
#
# The failure class this script's exit half did NOT catch — the one whose absence let the $C3
# overlay loss pass unnoticed (era-1 overlay ~217 c3 exit facts; today's, 1) — is generation-to-
# generation loss between two *generated* overlays, neither of which is a committed input. That
# needs its own history, provided by the snapshot modes below.
#
# Exit codes:
#   0  clean: every committed exit fact agrees with the overlay, and (capture run) the committed
#      directive set covers the capture, and (archive run) no fact was lost between snapshots.
#   1  a fatal gate failure: capture drift / committed directives lost by regeneration, or exit
#      facts lost between two overlay snapshots.
#   2  usage error (bad option, or a --overlay/--committed-cfg/--archive dir given but absent).
#   3  the exit-fact AGREEMENT check found a committed fact the current overlay comments out
#      (e.g. the prover's `# contradicted` verdict). This is a pending adjudication, not a
#      build fault, so it is not exit 1 — but it is never silent, and the run reports 3.
#
# All checks always run — a pending adjudication must never mask a build-faulting drift — and the
# final exit code combines them by precedence (1 > 3 > 0): `1` for generator drift or a lost
# overlay fact, `3` for a pending adjudication alone, `0` clean. The producing conditions each
# print their own lines above, so a run can show both a `WARN` and a `LOST`/`FAIL` and still exit 1.
#
# A live exit fact line is an un-commented `exit*` directive; `#`-commented exit lines (the
# prover's "contradicted" verdict, the pass section headers) are the pass's own verdicts, not
# facts, and are ignored on both sides.
#
# Overlay pick (deterministic): `--overlay DIR` if given, else the first of
# `build/authority-cfg-aot`, `build/authority-cfg` that holds bank cfgs.
# `--committed-cfg DIR` replaces `port/recomp` as the committed side (for scratch runs only).
#
# Snapshot modes (the check whose absence let the $C3 overlay loss pass unnoticed):
#   --snapshot-overlay  copy the picked overlay's bank*.cfg into a NEW build/cfg-archive/<UTC>/
#                       dir (the overlay itself is never written to), prune to the newest 20
#                       archives, then compare against the immediately previous archive.
#                       `tools/aot-trial.sh` is NOT modified here —
#                       generation is fenced; the generation owner wires the call in.
#   --archive DIR       compare the two newest archives under DIR (names sort as UTC stamps).
#                       A fact live in the older but absent from the newer is LOST (fatal);
#                       a fact only in the newer is a gain (reported, legal add-only per ADR 0029).
#                       No threshold is applied to what a bank "should" have.
#
# The dispatch and ram_routine directive blocks are committed so a clone or CI build reproduces the
# compiled coverage the gates were run against (ADR 0029). Their risk is staleness in the quiet
# direction: a capture of an already-fixed build sees no gaps, so a careless regeneration could
# rewrite the committed set away. The generators merge instead of replacing; this script proves the
# committed set still holds, and names anything new the capture found that is not committed yet.
#
# Note: `ram_routine` is capped by the fork's one-blob-per-synthetic-bank budget
# (analyze.rs:528-537, 32 slots on a 3 MiB HiROM image), so a capture can only reveal new routines
# once a slot is free; drift here is therefore a floor, not a full accounting.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; cd "$ROOT"

usage() {
  cat <<'USAGE'
usage: tools/directives-check.sh [options] [--] [cov-dir]

Report drift between the committed capture-derived directives and what a capture now
discovers, plus three capture-free structural checks that need the generated tree (--gen;
skipped by name when it is absent, as on a clean clone or in CI).

  --committed-cfg DIR    committed side instead of port/recomp (scratch runs only)
  --gen DIR              generated tree holding dispatch_v2.c and bank*_v2.c (default port/src/gen)
  --strict-guards        require a guard row for every declared blob (default: a declared blob
                         the analyzer does not decode is not a violation — see the header)
  --overlay DIR          generated overlay to diff committed exit facts against
  --archive DIR          compare the two newest archives under DIR (see --snapshot-overlay)
  --snapshot-overlay     archive the picked overlay, then diff it against the previous one
  --help, -h             this text

Exit codes: 0 clean · 1 fault (lost overlay entry, blob/guard corruption, structural
violation) · 2 usage error · 3 a committed exit fact the overlay comments out, pending
adjudication (not a build fault). Precedence 1 > 3 > 0.
USAGE
}

COMMITTED_DIR="port/recomp"
GEN="port/src/gen"
OVERLAY=""
SNAPSHOT=0
ARCHIVE_DIR=""
COV=""
NO_CAPTURE=0
STRICT_GUARDS=0
GEN_GIVEN=0
while [ $# -gt 0 ]; do
  case "$1" in
    --help|-h) usage; exit 0 ;;
    --committed-cfg) COMMITTED_DIR="${2:?--committed-cfg needs a dir}"; shift 2 ;;
    --committed-cfg=*) COMMITTED_DIR="${1#*=}"; shift ;;
    --gen) GEN="${2:?--gen needs a dir}"; GEN_GIVEN=1; shift 2 ;;
    --gen=*) GEN="${1#*=}"; GEN_GIVEN=1; shift ;;
    --strict-guards) STRICT_GUARDS=1; shift ;;
    --no-capture) NO_CAPTURE=1; shift ;;
    --overlay) OVERLAY="${2:?--overlay needs a dir}"; shift 2 ;;
    --overlay=*) OVERLAY="${1#*=}"; shift ;;
    --snapshot-overlay) SNAPSHOT=1; shift ;;
    --archive) ARCHIVE_DIR="${2:?--archive needs a dir}"; shift 2 ;;
    --archive=*) ARCHIVE_DIR="${1#*=}"; shift ;;
    --) shift; if [ -n "${1:-}" ]; then COV="$1"; fi; break ;;
    -*) echo "unknown option: $1"; exit 2 ;;
    *) [ -z "$COV" ] && COV="$1" || { echo "unexpected argument: $1"; exit 2; }; shift ;;
  esac
done
[ -d "$COMMITTED_DIR" ] || { echo "no committed cfg dir: $COMMITTED_DIR"; exit 2; }
[ -z "$ARCHIVE_DIR" ] || [ -d "$ARCHIVE_DIR" ] || { echo "no archive dir: $ARCHIVE_DIR"; exit 2; }
[ "$GEN_GIVEN" = 0 ] || [ -f "$GEN/dispatch_v2.c" ] || { echo "no generated tree: $GEN/dispatch_v2.c (--gen was given)"; exit 2; }

# Newest generated overlay, unless one was given: the first of these dirs that holds bank cfgs.
if [ -z "$OVERLAY" ]; then
  for d in build/authority-cfg-aot build/authority-cfg; do
    [ -d "$d" ] && ls "$d"/bank*.cfg >/dev/null 2>&1 && { OVERLAY="$d"; break; }
  done
fi
[ -z "$OVERLAY" ] || [ -d "$OVERLAY" ] || { echo "no overlay dir: $OVERLAY"; exit 2; }

if [ -z "$COV" ]; then
  for c in build/cov-disp build/cov-current; do [ -d "$c" ] && COV="$c" && break; done
fi

exit_fact_lines() {  # $1 = cfg file; the file's live exit fact lines, normalised
  grep -E '^[[:space:]]*exit' "$1" 2>/dev/null | sed -E 's/[[:space:]]+/ /g; s/^ //; s/ $//'
}
missing_fact_lines() {  # $1 = older cfg, $2 = newer cfg; facts in older absent from newer
  local line
  while IFS= read -r line; do
    [ -z "$line" ] && continue
    grep -qxF "$line" "$2" 2>/dev/null || printf '%s\n' "$line"
  done < <(exit_fact_lines "$1")
  return 0
}

# Per-bank exit-fact AGREEMENT check: committed live facts vs overlay live facts.
#
# Not an application check — the committed cfg is a live emitter input (tools/aot-trial.sh:72-73),
# so a committed fact missing from the overlay is a disagreement between two sources to adjudicate,
# never a build fault: WARN, exit 3. The disagreement class it surfaces is the prover's
# `# contradicted by the callee's code` verdict (e.g. the overlay's bankc3.cfg c30012 line), or a
# fact the current generation never emitted at all.
#
# Freshness: if the newest overlay mtime predates the newest committed cfg, the overlay is simply
# older than the facts it is missing — report `STALE` (informational, exit 0) instead of WARN,
# since nothing has actually been contradicted yet.
#
# A bank whose committed file is absent from the overlay entirely is a missing bank (not a
# missing fact): it names the file and warns, exit 3.
check_exit_facts() {
  local committed="$COMMITTED_DIR" gen="$OVERLAY" stale=0 warn=0 banks=0 badlines badcount
  local newest_c newest_g name cf gn
  newest_c=$(ls -t "$committed"/bank*.cfg 2>/dev/null | head -1)
  newest_g=$(ls -t "$gen"/bank*.cfg 2>/dev/null | head -1)
  if [ -z "$newest_g" ]; then
    echo "exit-facts: no bank*.cfg in overlay $gen — nothing to check"
    return 0
  fi
  [ "$newest_g" -nt "$newest_c" ] || stale=1
  for cf in "$committed"/bank*.cfg; do
    name=$(basename "$cf")
    [ -n "$(exit_fact_lines "$cf")" ] || continue
    banks=$((banks + 1))
    if [ ! -f "$gen/$name" ]; then
      echo "WARN: $name: committed bank has no $name in $gen (facts apply from the committed side only)"
      warn=$((warn + 1)); continue
    fi
    badlines=$(missing_fact_lines "$cf" "$gen/$name")
    [ -n "$badlines" ] || continue
    badcount=$(printf '%s\n' "$badlines" | grep -c .)
    gn=$(grep -cE '^[[:space:]]*exit' "$gen/$name" 2>/dev/null || true)
    printf 'exit-facts: %s: committed=%s generated=%s absent=%s\n' "$name" "$(exit_fact_lines "$cf" | wc -l)" "$gn" "$badcount"
    if [ "$stale" = 1 ]; then
      echo "STALE: $name: $badcount committed exit fact(s) not yet in $gen — overlay predates the committed side:"
      sed 's/^/  ~ /' <<<"$badlines"
    else
      echo "WARN: $name: $badcount committed exit fact(s) not in the overlay — human review and the generated overlay disagree, adjudicate:"
      sed 's/^/  - /' <<<"$badlines"
      warn=$((warn + 1))
    fi
  done
  if [ "$warn" -gt 0 ]; then
    echo "exit-facts: $warn bank(s) disagree between committed cfg and overlay — both sides stay build inputs, so this is an adjudication signal, not a build fault"
    return 3
  fi
  [ "$banks" -gt 0 ] && echo "exit-facts: committed exit facts agree with $gen (banks with committed facts: $banks)"
  return 0
}

# --snapshot-overlay: copy the overlay's bank*.cfg into a new build/cfg-archive/<UTC>/ dir.
# The overlay itself is only ever read; the archive dir is created if the parent is missing.
snapshot_overlay() {
  local stamp dest
  stamp=$(date -u +%Y%m%dT%H%M%SZ)
  dest="build/cfg-archive/$stamp"
  mkdir -p "$dest"
  cp "$OVERLAY"/bank*.cfg "$dest"/
  echo "snapshot: $OVERLAY -> $dest ($(ls "$dest" | grep -c '\.cfg$') bank cfgs)"
  # Keep the newest 20 archives, matching the manifest-archiving convention of
  # tools/aot-trial.sh:99; an unbounded archive eventually diffes the wrong pair or exhausts inodes.
  if [ "$(ls -1 build/cfg-archive 2>/dev/null | wc -l)" -gt 20 ]; then
    pruned=$(ls -1t build/cfg-archive | tail -n +21 | wc -l)
    ls -1t build/cfg-archive | tail -n +21 | xargs -r rm -rf --
    echo "snapshot: pruned $pruned old archive(s), keeping newest 20"
  fi
}

# --archive DIR: compare the two newest archives under DIR (by name; UTC stamps sort lexically).
# Lost = live in the older archive, absent from the newer: fatal. Gained: legal add-only drift.
compare_archives() {
  local dir="$1" prev newest lost=0 gained=0 name lostn lostc gainedc
  newest=$(find "$dir" -mindepth 1 -maxdepth 1 -type d | sort | tail -1)
  prev=$(find "$dir" -mindepth 1 -maxdepth 1 -type d | sort | tail -2 | head -1)
  if [ -z "$newest" ] || [ "$prev" = "$newest" ]; then
    echo "archive: need at least two archives under $dir to compare — nothing to check"
    return 0
  fi
  echo "archive: comparing $(basename "$prev") (older) -> $(basename "$newest") (newer)"
  for cf in "$prev"/bank*.cfg; do
    name=$(basename "$cf")
    [ -f "$newest/$name" ] || continue
    lostn=$(comm -23 <(exit_fact_lines "$cf" | sort) <(exit_fact_lines "$newest/$name" | sort))
    [ -n "$lostn" ] || continue
    lostc=$(printf '%s\n' "$lostn" | grep -c .)
    lost=$((lost + lostc))
    echo "LOST: $name: $lostc exit fact(s) lived in $(basename "$prev") but not in $(basename "$newest"):"
    sed 's/^/  - /' <<<"$lostn"
  done
  for cf in "$newest"/bank*.cfg; do
    name=$(basename "$cf")
    [ -f "$prev/$name" ] || continue
    gainedn=$(comm -13 <(exit_fact_lines "$prev/$name" | sort) <(exit_fact_lines "$cf" | sort))
    [ -n "$gainedn" ] || continue
    gainedc=$(printf '%s\n' "$gainedn" | grep -c .)
    echo "gained: $name: $gainedc exit fact(s) new in $(basename "$newest") (add-only, legal)"
    gained=$((gained + gainedc))
  done
  if [ "$lost" -gt 0 ]; then
    echo "archive: $lost exit fact(s) lost between generations (gained=$gained) — the overlay shrank; investigate before trusting this build"
    return 1
  fi
  echo "archive: no exit facts lost between $(basename "$prev") and $(basename "$newest") (gained=$gained)"
  return 0
}

# --- Three capture-free structural checks on the committed blob + its guard table.
#
# These need no `build/cov-*` capture and no rebuild, but they DO need a local generated tree
# (absent on a clean clone and in CI, where they are skipped by name): they read the committed `port/recomp/bank*.cfg` blobs and the generated
# `port/src/gen/{dispatch_v2.c,bank*_v2.c}` the committed tree was built against. They are the
# checks docs/research/30-wram-code-lever.md §7 lists as missing, and they are the reason the
# two are separate gates: `compare_ram_blobs` proves the committed bytes equal what *this*
# capture regenerates, and these three prove the committed bytes and guard table are a
# self-consistent whole even when no capture is on the runner.

# Parse the committed `ram_routine` declarations: "<entry> <mx> <blob>" in file order, one row.
ram_routine_rows() {  # $1 = committed cfg dir; rows of "<entry> <M?X?> <hex>"
  grep -hE '^ram_routine ' "$1"/bank*.cfg 2>/dev/null | awk '{print $2, $3, $4}'
}

# The guard table emitted by the fork's emitter (`external/snesrecomp/recompiler/v2/
# program_emit.py:853-860`): `    { 0x7E5280u, 23u, 0x76B0B215u },` — one row per guarded body.
# Rows are picked by their shape, not by line position, so the emitter's empty-table sentinel
# `0xFFFFFFFF` is skipped: it has no 6-hex address and cannot name an entry.
guard_rows() {  # $1 = dispatch_v2.c; rows of "<pc24> <len> <hash>"
  grep -E '^[[:space:]]*\{ 0x[0-9A-Fa-f]{6}u, [0-9]+u, 0x[0-9A-Fa-f]{8}u \}' "$1" \
    | sed -E 's/^[[:space:]]*\{ 0x([0-9A-Fa-f]{6})u, ([0-9]+)u, 0x([0-9A-Fa-f]{8})u.*/\1 \2 \3/'
}

# The fork's FNV-1a 32-bit over the blob bytes, as `_fnv1a_u32` and the runtime
# `_ram_guard_blocks` compute it (`program_emit.py:763-769`, `cpu_state.c:1104-1110`):
# `h = 2166136261; for b: h ^= b; h *= 16777619`, every step truncated to 32 bits.
# `python3 -I` (isolated) and the 32-bit masks match the C exactly; the variant is the one the
# generator uses — see `program_emit.py:763-765`, whose docstring names the runtime counterpart.
fnv1a_u32() {  # $1 = lowercase hex blob; prints the 8-hex-digit hash, newline-terminated
  python3 -I -c '
import sys
h = 2166136261
for b in bytes.fromhex(sys.argv[1]):
    h = ((h ^ b) * 16777619) & 0xFFFFFFFF
print(f"{h:08X}")
' "$1"
}

# Emitted body symbols in the generated tree: `bank_<BANK>_<ADDR>_M<m>X<x>`, which the
# emitter names after the WRAM region each compiled body belongs to
# (`program_emit.py:790-797`). One symbol per bank/addr — multiple register-width variants
# collapse into a single emitted body in the shipped tree.
emitted_body_addr() {  # $1 = generated tree dir; lowercase 6-hex entry addresses, one per line
  grep -hoE 'bank_7[EF]_[0-9A-F]{4}_M[01]X[01]' "$1"/bank*_v2.c 2>/dev/null \
    | sed -E 's/^bank_(7[EF])_([0-9A-F]{4})_M[01]X[01]$/\1\2/' | tr 'A-F' 'a-f' | sort -u
}

# --- Guard-membership rule: strict by default.
#
# The committed tree today has 32 declared blobs, 9 emitted bodies and 9 guard rows. The 23
# blobs that are declared but not emitted have a guard row in no tool and in no tree I can
# read (docs/research/30 §3.2 attributes them to the analyzer's exit-proof refusal, not to a
# missing guard); the generator's own guard table is the only one that names any of them. So
# the default treats a declared blob without a guard row as an *unemitted* declaration — a
# fact about the analyzer, not a fault.
#
# `--strict-guards` inverts it: every declared blob must have a guard row. Use that after the
# 23 become decodable, or a fork that emits a body per blob and expects a guard per body. It
# turns the same 23 lines into `FAIL`s and the run's exit into 1.
#
# The three capture-free structural invariants on the committed blobs and the guard table the
# shipped tree emits for them. They run whenever the generated tree is present (it is git-ignored,
# so a clean clone and CI skip them by name), because each one compares a committed artifact against another
# committed artifact (invariant 3 is intra-artifact), so they need no generation and no rebuild.
# They catch a corrupted payload, a mutated guard hash, and a lost body — none of which any
# count-only check can see. They CANNOT tell a *correct* blob from a stale-but-self-consistent
# one; that is `compare_ram_blobs`'s job (see its header).
#
#   1. prefix: the committed payload is the head of the region the guard describes, i.e. it is
#      at least as long as the guard's `len` and its first `len` bytes are exactly the bytes the
#      guard hashes. A blob *shorter* than its guard is a truncated payload; the capture side of
#      this invariant — same bytes, same address, against the snapshot — is `compare_ram_blobs`.
#   2. hash: the recorded guard hash equals FNV-1a recomputed over the committed blob, using the
#      exact variant and width the generator uses (`program_emit.py:763-769`, mirrored by the
#      runtime's own recomputation at `cpu_state.c:1104-1110`), over the guard's `len` bytes.
#   3. 1:1: every guard row names exactly one emitted body and every emitted body has exactly one
#      guard row, in both directions — orphan guards and unguarded bodies are both reported.
#
# The 23 committed entries with no guard row are the 23 the analyzer will not decode, so they are
# declared but unemitted (`docs/research/30` §3.2); they are not guard rows and not bodies, and
# they are not violations — they are entries the gate has no claim about. The `len` field is what
# makes the guard rows and the 23 distinguishable without printing a byte: 9 rows, 9 bodies.
check_structural() {  # $1 = committed cfg dir; $2 = generated tree dir
  local committed="$1" gen="$2"
  local rows guards bodies g pc h len blob bad=0 orphan=0 unguarded=0 gcount=0 bcount=0
  # The guard table lives in the GENERATED tree, which is ROM-derived and git-ignored (AGENTS.md:
  # no `src/gen/` in the repo), so a clean clone and CI never have it. With the default --gen that is
  # a named skip, not drift: exiting 1 here made every main pipeline fail on a clean checkout. An
  # explicit --gen that is absent is a usage error (exit 2, checked at option parsing).
  if [ ! -f "$gen/dispatch_v2.c" ]; then
    echo "structural: SKIPPED — no $gen/dispatch_v2.c; the generated tree is git-ignored and absent on a clean clone, so the blob/guard checks need a local build (pass --gen to require it)"
    return 0
  fi
  rows=$(ram_routine_rows "$committed")
  guards=$(guard_rows "$gen/dispatch_v2.c")
  bodies=$(emitted_body_addr "$gen")
  gcount=$(printf '%s\n' "$guards" | grep -c .)
  bcount=$(printf '%s\n' "$bodies" | grep -c .)

  if [ -z "$rows" ]; then
    echo "structural: no committed ram_routine directive, but $gcount guard row(s) and $bcount body(ies) in $gen — a body needs a blob to guard"
    [ "$gcount" = 0 ] && [ "$bcount" = 0 ] && return 0
    return 1
  fi

  # 1 + 2, over the guarded entries: the ones with a guard row, and therefore a blob whose
  # head-bytes the guard hashes. Unemitted declarations (23 today) are counted and reported
  # unless --strict-guards turns them into failures.
  local unemitted=0
  while read -r entry mx blob; do
    [ -n "$entry" ] || continue
    g=$(printf '%s\n' "$guards" | awk -v e="$entry" 'BEGIN{IGNORECASE=1} tolower($1)==e {print $2, $3; exit}')
    if [ -z "$g" ]; then
      if [ "$STRICT_GUARDS" = 1 ]; then
        echo "FAIL: $entry ($mx) is a declared body with no guard row in $gen — a body the runtime cannot guard"
        bad=$((bad + 1))
      else
        unemitted=$((unemitted + 1))
      fi
      continue
    fi
    read -r len h <<<"$g"
    if [ "${#blob}" -lt $((len * 2)) ]; then
      echo "FAIL: $entry ($mx) blob is $(( ${#blob} / 2 )) bytes and the guard covers $len — a payload cannot be a prefix of a region longer than it"
      bad=$((bad + 1)); continue
    fi
    blob="${blob:0:$((len * 2))}"
    if [ "$(fnv1a_u32 "$blob")" != "${h#0x}" ]; then
      echo "FAIL: $entry ($mx) guard hash mismatch: recorded ${h#0x} != computed $(fnv1a_u32 "$blob")"
      bad=$((bad + 1))
    fi
  done <<<"$rows"

  # 3, both directions.
  while read -r gpc _; do
    [ -n "$gpc" ] || continue
    printf '%s\n' "$bodies" | grep -qxF "${gpc,,}" || {
      echo "FAIL: guard row $gpc has no emitted body in $gen — an orphan guard"; orphan=$((orphan + 1)); }
  done <<<"$guards"
  while read -r bpc; do
    [ -n "$bpc" ] || continue
    printf '%s\n' "$guards" | grep -qiE "^${bpc^^} " || {
      echo "FAIL: emitted body $bpc has no guard row in $gen — an unguarded WRAM body"; unguarded=$((unguarded + 1)); }
  done <<<"$bodies"

  if [ "$bad" -gt 0 ] || [ "$orphan" -gt 0 ] || [ "$unguarded" -gt 0 ]; then
    echo "structural: $bad blob/guard mismatch(es), $orphan orphan guard(s), $unguarded unguarded body(ies) (guards=$gcount bodies=$bcount declared=$(printf '%s\n' "$rows" | grep -c .))"
    return 1
  fi
  echo "structural: $gcount guard rows <-> $bcount emitted bodies 1:1; every guard hash equals FNV-1a of its committed blob; declared blobs $(printf '%s\n' "$rows" | grep -c .), $unemitted declared-without-guard"
  return 0
}

# Compare the committed `ram_routine` payloads against what the capture regenerates into scratch.
#
# The payload IS the code the guest executes, so content — not the count — is the invariant.
# Measured across the 55-save corpus (build/cov-disp): every entry's 512-byte snapshot is
# byte-identical in every manifest that recorded it (64/64 entries, one distinct hash each), the
# tracker flagged zero of them nondeterministic, and all 32 committed bodies equal their
# capture-derived extent-bounded body. So a body that differs in content is a real error, and
# any difference counts: a single flipped bit in the LAST byte changes nothing about the code's
# length, its entry address, or the total line count, which is why the count-only comparison
# never saw it. `ram_routine` is also the one class whose 32-slot packing budget makes a drop
# silent — a lost body frees its slot for the next candidate and the count can stay at 46.
#
# Bytes are never printed: only names and counts.
compare_ram_blobs() {  # $1 = scratch dir the generator just wrote; $2 = committed dir
  grep -hE '^ram_routine ' "$2"/bank*.cfg 2>/dev/null | awk '{print $2, $4}' | sort > "$TMP/ram_committed.txt"
  grep -hE '^ram_routine ' "$1"/bank*.cfg 2>/dev/null | awk '{print $2, $4}' | sort > "$TMP/ram_generated.txt"
  local lost=0 changed=0 new=0 entry payload g
  while read -r entry payload; do
    if ! awk -v e="$entry" '$1==e {found=1} END{exit !found}' "$TMP/ram_generated.txt"; then
      echo "RAM LOST: $entry — the capture regenerates a body the committed tree does not carry"
      lost=$((lost + 1)); continue
    fi
    g=$(awk -v e="$entry" '$1==e {print $2; exit}' "$TMP/ram_generated.txt")
    [ "$g" = "$payload" ] && continue
    echo "RAM DIFFERS: $entry — committed bytes differ from the capture's regeneration"
    changed=$((changed + 1))
  done < "$TMP/ram_committed.txt"
  new=$(comm -23 <(cut -d' ' -f1 "$TMP/ram_generated.txt") <(cut -d' ' -f1 "$TMP/ram_committed.txt") | wc -l)
  if [ "$lost" -gt 0 ] || [ "$changed" -gt 0 ]; then
    echo "ram: $lost lost / $changed differing / $new new — committed bodies do not equal what the capture proved"
    return 1
  fi
  echo "ram: $(wc -l < "$TMP/ram_committed.txt") committed bodies byte-identical to the capture's regeneration (new: $new)"
  return 0
}

EXIT_RC=0
if [ "$SNAPSHOT" = 1 ]; then
  snapshot_overlay
  ARCHIVE_DIR="build/cfg-archive"
fi

EXIT_RC_PRE=0
check_exit_facts || EXIT_RC_PRE=$?
EXIT_RC=$EXIT_RC_PRE

ARCHIVE_RC=0
if [ -n "$ARCHIVE_DIR" ]; then
  compare_archives "$ARCHIVE_DIR" || ARCHIVE_RC=1
fi

# Precedence: 1 (generator drift / lost overlay fact / structural violation) > 3 (agreement
# pending) > 0. The two halves fail in opposite directions, so both always run: an open
# adjudication WARN must never mask a build-faulting drift.
if [ "$NO_CAPTURE" = 1 ] || [ -z "$COV" ]; then
  echo "no capture dir found (or none given) — skipping the capture-side checks (the structural checks below need only the local generated tree)"
fi

# The three structural checks need no capture and no rebuild, only the local generated tree;
# without it (clean clone, CI) check_structural prints a named SKIPPED line and returns 0.
STRUCTURAL_RC=0
check_structural "$COMMITTED_DIR" "$GEN" || STRUCTURAL_RC=1

if [ "$NO_CAPTURE" != 1 ] && [ -n "$COV" ]; then
  extract() {  # $1 = cfg dir; stable list of directives, whitespace normalised, one per line.
    # NB: collapse runs of spaces/tabs only — `tr -s '[:space:]'` eats newlines too and silently
    # turns the whole set into a single line, which makes every count read as 1.
    grep -hE '^[[:space:]]*(indirect_dispatch|ram_routine)[[:space:]]' "$1"/bank*.cfg 2>/dev/null \
      | sed -E 's/[[:space:]]+/ /g; s/^ //; s/ $//' | sort || true
  }

  TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
  cp "$COMMITTED_DIR"/bank*.cfg "$TMP"/

  before=$(extract "$COMMITTED_DIR" | wc -l)
  extract "$COMMITTED_DIR" > "$TMP/committed.txt"

  python3 -I tools/dispatch_from_capture.py "$COV" "$TMP" | tail -1
  python3 -I tools/ram_routines_from_capture.py "$COV" "$TMP" | tail -1
  extract "$TMP" > "$TMP/merged.txt"

  lost=$(comm -23 "$TMP/committed.txt" "$TMP/merged.txt" | awk 'END{print NR+0}')
  added=$(comm -13 "$TMP/committed.txt" "$TMP/merged.txt" | awk 'END{print NR+0}')

  echo "committed directives: $before; after regeneration from $COV: $(wc -l < "$TMP/merged.txt")"
  compare_ram_blobs "$TMP" "$COMMITTED_DIR" || RAM_RC=1

  if [ "$lost" -ne 0 ]; then
    echo "FAIL: $lost committed directive(s) disappeared — regeneration is not add-only:"
    comm -23 "$TMP/committed.txt" "$TMP/merged.txt" | sed 's/^/  - /' | cut -c1-120
    CAPTURE_RC=1
  elif [ "$added" -ne 0 ]; then
    echo "DRIFT: $added directive(s) discovered by the capture are not committed:"
    comm -13 "$TMP/committed.txt" "$TMP/merged.txt" | sed 's/^/  + /' | cut -c1-120
    echo "Run the two passes, then re-gate (story corpus + co-sim) before landing them."
    CAPTURE_RC=1
  else
    echo "ok: committed directive set covers $COV, nothing added, nothing lost"
  fi
fi

# Precedence: 1 (generator drift / lost overlay fact) > 3 (agreement pending) > 0.
# The producing conditions are printed above (FAIL / DRIFT / LOST / WARN lines); 1 beats 3 so a
# build-faulting drift stays fatal while an adjudication is open.
[ "$ARCHIVE_RC" = 1 ] && EXIT_RC=1
[ "${RAM_RC:-0}" = 1 ] && EXIT_RC=1
[ "${CAPTURE_RC:-0}" = 1 ] && EXIT_RC=1
[ "$STRUCTURAL_RC" = 1 ] && EXIT_RC=1
exit "$EXIT_RC"
