#!/usr/bin/env bash
# Generation lockfile for the compiled (AOT) program: records what went into the program
# currently on disk in port/src/gen, so "did this run use the program the repo says it used?"
# is answerable by one command. Specification: docs/status/2026-12-05-aot-build-not-
# reproducible.md (the defect); docs/status/2026-12-06-gen-lock-implemented.md (this tool).
#
#   tools/gen-lock.sh                 write port/gen.lock (read-only everywhere else)
#   tools/gen-lock.sh --print         compute the lock and print it to stdout; write nothing
#   tools/gen-lock.sh --check FILE    compare FILE against the computed lock; differing keys listed
#   tools/gen-lock.sh --help, -h      this text
#
# Why a lock at all: the AOT program cannot be rebuilt from the committed tree. The emit
# promotion is an in-place build-time edit of tracked data (tools/aot-trial.sh:45
# `sed -i 's/^emit = false/emit = true/' "$RECDIR"/symbols.toml`), the committed tree is
# 0/2439 emit=true/false, and the only record of node dispositions
# (port/src/gen/program_manifest.json, 63 MB) is git-ignored. The lock therefore records
# the emit recipe state of the tree the program was GENERATED from, not the committed tree.
#
# The generation tree is resolved in order (same rule in --print and --check):
#   1. build/recomp-aot-<tag>, when program_manifest.provenance.json records a tag and that
#      dir holds a symbols.toml (the TRIAL_DIRS=1 per-tag layout),
#   2. build/recomp-aot (the default TRIAL_DIRS=0 layout; what the current tree came from),
#   3. port/recomp (the committed tree — a lock over un-promoted config says exactly that,
#      with emit_mode=committed and true:0/false:2439).
#
# Every value is a digest, count, size, or SHA — no ROM bytes, no hex dumps, no asm are ever
# printed or stored. The lock is plain `key = value` with `#` comments, ASCII, a few dozen
# lines, safe to commit.
#
# Exit codes, matching the per-gate convention documented in tools/directives-check.sh
# (0 pass / 1 fail / 2 usage-or-setup): 0 ok (lock written, or --check matches), 1 --check
# found differing fields, 2 usage error or a missing --check argument/file.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; cd "$ROOT"

usage() {
  cat <<'USAGE'
usage: tools/gen-lock.sh [--print | --check FILE | --help]

Write / verify port/gen.lock, the generation lockfile recording what produced the AOT
program currently in port/src/gen.

  --print          compute and print the lock to stdout; write nothing
  --check FILE     compare FILE against the computed lock; exit 1 listing differing keys
  --help, -h       this text

Default (no option): write port/gen.lock. Never writes into port/src/gen, port/recomp,
build/**, external/** or authority/** — it reads those and writes only port/gen.lock.

Exit codes: 0 ok (written, or checked clean) · 1 --check found differing fields
· 2 usage error or missing/unreadable --check file. Same shape as tools/directives-check.sh.
USAGE
}

sha256_of() {  # $1 = file; prints the sha256, or "missing"
  if [ -f "$1" ]; then sha256sum "$1" | awk '{print $1}'; else echo missing; fi
}

count_emit() {  # $1 = symbols.toml; $2 = true|false; count of `^\s*emit\s*=\s*<mode>` lines
  [ -f "$1" ] || { echo 0; return 0; }
  grep -cE "^\s*emit\s*=\s*$2" "$1" || true
}

fork_pin_from_external_pins() {  # the SHA in `snesrecomp = URL#SHA`; else missing/unparseable:<line>
  local line
  line=$(awk -F'#' '/^snesrecomp[[:space:]]*=/{print $2; exit}' external.pins 2>/dev/null || true)
  [ -n "$line" ] || { echo missing; return 0; }
  if [[ "$line" =~ ^[0-9a-fA-F]{40}$ ]]; then echo "$line"; else echo "unparseable:$line"; fi
}

generated_by_line() {  # $1 = provenance sidecar; reconstructed invocation, else unknown
  # aot-trial.sh writes port/src/gen/program_manifest.provenance.json after each generation
  # (tools/aot-trial.sh:103-116) with emit/tag/port/gen_flags. That sidecar is the only
  # in-repo record of the invocation: build/gen-*.log hold the generate CLI's output, not
  # its argv, and no log names aot-trial. Reconstruct from it; mark the reconstruction.
  [ -f "$1" ] || { echo unknown; return 0; }
  python3 -I - "$1" 2>/dev/null <<'PY'
import json, sys
try:
    d = json.load(open(sys.argv[1]))
    print("TAG=%s PORT=%s GEN_FLAGS=%s tools/aot-trial.sh --emit %s (reconstructed from program_manifest.provenance.json; no argv in logs)" % (
        d.get("tag", "?"), d.get("port", "?"), d.get("gen_flags", "?"), d.get("emit", "?")))
except Exception:
    print("unknown")
PY
}

resolve_tree() {  # prints the tree the current port/src/gen was generated from (see header)
  local pj="$ROOT/port/src/gen/program_manifest.provenance.json" tag
  if [ -f "$pj" ]; then
    tag=$(python3 -I - "$pj" 2>/dev/null <<'PY'
import json, sys
try: print(json.load(open(sys.argv[1])).get("tag", ""))
except Exception: print("")
PY
)
    if [ -n "$tag" ] && [ -f "$ROOT/build/recomp-aot-$tag/symbols.toml" ]; then echo "build/recomp-aot-$tag"; return 0; fi
  fi
  if [ -f "$ROOT/build/recomp-aot/symbols.toml" ]; then echo build/recomp-aot; return 0; fi
  echo port/recomp
}

naming_provenance() {  # $1 = symbols.toml; prints "digest <sha>  counts <proven:N/...>"
  # Two new additive keys beside `emit_counts` (docs/research/04 "Adopt first" #2 / A16):
  #   symbol_names_digest       = sha256 over the provenance-bearing (non-placeholder) names
  #   symbol_confidence_counts  = proven:N/indicated:N/tentative:N/placeholder:N
  # `placeholder` records are exactly sub_<6 hex> from their own addr, so they carry no
  # name information beyond symbols_toml_digest and are excluded from the names digest:
  # until a human name lands the digest is sha256("") and the counts say so.
  # tools/naming_provenance.py — in this same tools/ directory — is the single source of
  # truth for the vocabularies and rules; an unknown `how`/`confidence`/`kind`, or `proven`
  # without evidence, prints a warning to stderr but does not fail the lock (the schema
  # grows additively, so a new key is a note until it is recorded).
  local sym="$1"
  [ -f "$sym" ] || { echo "digest missing  counts missing"; return 0; }
  python3 -I "$ROOT/tools/naming_provenance.py" --print-lock-values "$sym" 2>/dev/null \
    || echo "digest unknown  counts unknown"
}

compute_lock() {  # prints the full lock, key = value lines plus # comments, to stdout
  local fork_sha fork_pin tree emit_t emit_f emit_mode
  local symbols_digest generate_digest authority_digest dispatch_digest
  local manifest_digest manifest_bytes gen_files gen_bytes_total generated_by
  local names_digest manifest="$ROOT/port/src/gen/program_manifest.json"
  fork_sha=$(git -C "$ROOT/external/snesrecomp" rev-parse HEAD 2>/dev/null || echo unknown)
  fork_pin=$(fork_pin_from_external_pins)
  tree=$(resolve_tree)
  emit_t=$(count_emit "$ROOT/$tree/symbols.toml" true)
  emit_f=$(count_emit "$ROOT/$tree/symbols.toml" false)
  if [ "$emit_t" -gt 0 ] && [ "$emit_f" -eq 0 ]; then emit_mode=all
  elif [ "$emit_t" -gt 0 ] && [ "$emit_f" -gt 0 ]; then emit_mode=named
  elif [ "$emit_t" -eq 0 ] && [ "$emit_f" -gt 0 ]; then emit_mode=committed
  else emit_mode=none; fi
  symbols_digest=$(sha256_of "$ROOT/$tree/symbols.toml")
  generate_digest=$(sha256_of "$ROOT/$tree/generate.toml")
  authority_digest=$(sha256_of "$ROOT/authority/ff3_us_v1.1.authority.json")
  dispatch_digest=$(sha256_of "$ROOT/authority/ff3_us_v1.1.dispatch.json")
  manifest_digest=$(sha256_of "$manifest")
  manifest_bytes=$(stat -c %s "$manifest" 2>/dev/null || echo 0)
  if [ -d "$ROOT/port/src/gen" ]; then
    gen_files=$(find "$ROOT/port/src/gen" -type f | wc -l | tr -d ' ')
    gen_bytes_total=$(du -sb "$ROOT/port/src/gen" 2>/dev/null | awk '{print $1}')
    [ -n "$gen_bytes_total" ] || gen_bytes_total=0
  else gen_files=0; gen_bytes_total=0; fi
  generated_by=$(generated_by_line "$ROOT/port/src/gen/program_manifest.provenance.json")
  # symbol names digest + confidence counts (additive; tools/naming_provenance.py)
  names_digest=$(naming_provenance "$ROOT/$tree/symbols.toml")

  echo "# Generation lock for the AOT program in port/src/gen. The rule: the checkout is what"
  echo "# generated; the pin is what the manifest claims; compare manifest_digest across locks to"
  echo "# learn whether the program itself changed."
  echo "# fork: TWO DIFFERENT FACTS, and conflating them has already misled a build lane."
  echo "# The checkout is the revision generate actually ran against (whatever is vendored on disk);"
  echo "# the pin is what external.pins claims. They must agree - the MISMATCH line below is loud when not."
  echo "# Neither is a program version: the fork can move several times while manifest_digest and"
  echo "# gen_bytes_total do not move at all. Ask whether the PROGRAM changed by comparing"
  echo "# manifest_digest across locks; fork_vendored_checkout only says which fork emitted it."
  echo "fork_vendored_checkout = $fork_sha"
  echo "fork_pin_in_external_pins = $fork_pin"
  if [[ "$fork_sha" =~ ^[0-9a-fA-F]{40}$ ]] && [[ "$fork_pin" =~ ^[0-9a-fA-F]{40}$ ]] && [ "$fork_sha" != "$fork_pin" ]; then
    echo "# MISMATCH: vendored checkout $fork_sha != external.pins snesrecomp pin $fork_pin - recorded, not resolved"
    echo "gen-lock: WARNING vendored fork checkout does not match external.pins: $fork_sha != $fork_pin" >&2
  fi
  echo "# generation tree: where the emit promotion was applied (see resolve_tree)"
  echo "tree_used = $tree"
  echo "emit_mode = $emit_mode"
  echo "emit_counts = true:$emit_t/false:$emit_f"
  # provenance-bearing symbol names (docs/research/04 #2 / A16): `digest <sha>  counts <...>`
  echo "symbol_names_digest = $(printf '%s\n' "$names_digest" | awk '{print $2}')"
  echo "symbol_confidence_counts = $(printf '%s\n' "$names_digest" | awk -F'counts ' '{print $2}')"
  echo "symbols_toml_digest = $symbols_digest"
  echo "generate_toml_digest = $generate_digest"
  echo "authority_digest = $authority_digest"
  echo "dispatch_digest = $dispatch_digest"
  echo "# generated program on disk"
  echo "manifest_digest = $manifest_digest"
  echo "manifest_bytes = $manifest_bytes"
  echo "gen_files = $gen_files"
  echo "gen_bytes_total = $gen_bytes_total"
  echo "generated_by = $generated_by"
  echo "lock_written_utc = $(date -u +%Y-%m-%dT%H:%M:%SZ)"
}

check_lock() {  # $1 = lockfile to verify; per-key lines, exit 1 on any difference
  local lock="$1" cur rc=0 n=0 diffs=0 key lockval curval
  cur=$(mktemp)
  compute_lock > "$cur" || { rm -f "$cur"; echo "gen-lock: could not compute the current lock" >&2; return 1; }
  while IFS= read -r line; do
    case "$line" in ''|'#'*) continue ;; esac
    key=$(printf '%s\n' "$line" | sed -E 's/^[[:space:]]*([^=[:space:]]+)[[:space:]]*=.*/\1/')
    [ -n "$key" ] || continue
    [ "$key" = lock_written_utc ] && continue   # stamp about the lock, not tree state
    lockval=$(printf '%s\n' "$line" | sed -E 's/^[[:space:]]*[^=]*=[[:space:]]*//')
    n=$((n + 1))
    curval=$(sed -n -E "s/^[[:space:]]*${key}[[:space:]]*=[[:space:]]*(.*)$/\1/p" "$cur" | head -1)
    if [ "$curval" = "$lockval" ]; then
      echo "ok   $key"
    else
      echo "FAIL $key: lock=$lockval tree=$curval"; diffs=$((diffs + 1)); rc=1
    fi
  done < "$lock"
  rm -f "$cur"
  echo "gen-lock --check $lock: $n fields compared, $diffs differ"
  return "$rc"
}

case "${1:-}" in
  --print) compute_lock ;;
  --check)
    [ $# -eq 2 ] || { echo "gen-lock: --check needs exactly one existing lockfile" >&2; exit 2; }
    [ -f "$2" ] || { echo "gen-lock: no such lockfile: $2" >&2; exit 2; }
    check_lock "$2" ;;
  --help|-h) usage; exit 0 ;;
  "")
    TMPW=$(mktemp)
    compute_lock > "$TMPW" && mv "$TMPW" "$ROOT/port/gen.lock"
    [ -f "$TMPW" ] && rm -f "$TMPW"
    echo "gen-lock: wrote $ROOT/port/gen.lock" >&2
    ;;
  *) echo "gen-lock: unknown option: $1" >&2; usage >&2; exit 2 ;;
esac
