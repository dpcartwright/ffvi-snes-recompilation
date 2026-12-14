#!/usr/bin/env bash
# tools/corpus-shard.sh - run a subset of the story corpus in memory-gated chunks, without drops.
#
#   tools/corpus-shard.sh STAGE EXE_DIR OUT IDS_FILE CHUNK MIN_AVAIL_GIB
#
# STAGE      tree holding tools/save-corpus-run.sh and build/saves/corpus/{manifest.json,*.srm,*.input.txt}
# EXE_DIR    directory holding FinalFantasyIiiSNESRecomp (+ Configs/)
# OUT        output dir: chunkNN/{corpus,run,run.log,rc}, plus the merged summary.tsv and build-identity.txt
# IDS_FILE   one corpus entry id per line (# comments and blanks skipped); every id is validated first
# CHUNK      entries per save-corpus-run.sh invocation; that invocation runs with JOBS = its entry count,
#            so the runner's non-blocking `flock -n` worker claim can never lose (AGENTS.md: JOBS < entries
#            DROPS entries as MISSING, biased toward the slow ones)
# MIN_AVAIL_GIB  headroom kept free: a chunk of N starts only when MemAvailable >= N*2 + this (GiB)
#
# Why: one box cannot hold 55 emulators at once, and the corpus runner's flock design punishes
# JOBS < entries. Splitting the id list across boxes (one IDS_FILE each) and chunking within a box
# keeps every invocation at JOBS == entries. Merge the boxes' summary.tsv files and compare with
# tools/corpus-compare.py, which refuses (exit 2) a comparison that does not hold all 55.
#
# Exit 0 only if every id produced exactly one non-MISSING row and every chunk ran the same binary
# (one distinct sha256 in build-identity.txt); 1 otherwise; 2 on bad arguments.
# Used on the local lanes for the 2026-12-09 c8 gate (docs/status/2026-12-09-the-of-drift-is-an-emitter-undercharge.md); the run is not tied to one host.
set -euo pipefail

# --- Logging helper ---
log() {
    local msg="$*"
    local ts
    ts="$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
    printf '[%s] %s\n' "$ts" "$msg" >&2
}

# --- Args ---
if [ "$#" -ne 6 ]; then
    log "Usage: $0 STAGE EXE_DIR OUT IDS_FILE CHUNK MIN_AVAIL_GIB"
    exit 2
fi

STAGE="$1"
EXE_DIR="$2"
OUT="$3"
IDS_FILE="$4"
CHUNK="$5"
MIN_AVAIL_GIB="$6"

log "Args: STAGE=${STAGE} EXE_DIR=${EXE_DIR} OUT=${OUT} IDS_FILE=${IDS_FILE} CHUNK=${CHUNK} MIN_AVAIL_GIB=${MIN_AVAIL_GIB}"

# --- Validate args 1: files/dirs existence ---
for path_var in STAGE EXE_DIR IDS_FILE; do
    path_val="${!path_var}"
    if [ ! -e "$path_val" ]; then
        log "ERROR: ${path_var} path does not exist: ${path_val}"
        exit 2
    fi
done

# --- Validate args 2: numeric checks ---
if ! [[ "$CHUNK" =~ ^[0-9]+$ ]] || [ "$CHUNK" -le 0 ]; then
    log "ERROR: CHUNK must be a positive integer, got: ${CHUNK}"
    exit 2
fi
if ! [[ "$MIN_AVAIL_GIB" =~ ^[0-9]+$ ]] || [ "$MIN_AVAIL_GIB" -le 0 ]; then
    log "ERROR: MIN_AVAIL_GIB must be a positive integer, got: ${MIN_AVAIL_GIB}"
    exit 2
fi

# --- Validate args 3: executable ---
EXE_PATH="${EXE_DIR}/FinalFantasyIiiSNESRecomp"
if [ ! -x "$EXE_PATH" ]; then
    log "ERROR: Executable not found or not executable: ${EXE_PATH}"
    exit 2
fi

# --- Validate args 4: IDS_FILE exists ---
if [ ! -f "$IDS_FILE" ]; then
    log "ERROR: IDS_FILE not found: ${IDS_FILE}"
    exit 2
fi

# --- Validate args 5: Runner script must exist (fail fast) ---
RUNNER="${STAGE}/tools/save-corpus-run.sh"
if [ ! -f "$RUNNER" ]; then
    log "ERROR: Runner script not found: ${RUNNER}"
    exit 2
fi

# --- Setup OUT and full corpus dir ---
mkdir -p "$OUT"
FULL_CORPUS="${STAGE}/build/saves/corpus"
FULL_MANIFEST="${FULL_CORPUS}/manifest.json"

if [ ! -f "$FULL_MANIFEST" ]; then
    log "ERROR: Full manifest not found: ${FULL_MANIFEST}"
    exit 2
fi

# --- Parse IDs (skip blank and # comment lines) ---
mapfile -t IDS_ARRAY < <(grep -E '^[^#[:space:]]' "$IDS_FILE" || true)

if [ "${#IDS_ARRAY[@]}" -eq 0 ]; then
    log "ERROR: No valid ids found in ${IDS_FILE}"
    exit 2
fi

# --- Helper: build JSON list safely ---
json_list() {
    local args=("$@")
    if [ "${#args[@]}" -eq 0 ]; then
        printf '['
        return
    fi
    printf '['
    local i=0 a
    for a in "${args[@]}"; do
        if [ "$i" -gt 0 ]; then printf ','; fi
        python3 -c 'import json,sys; print(json.dumps(sys.argv[1]), end="")' "$a"
        i=$((i + 1))
    done
    printf ']'
}

# --- Validate ids against full manifest and per-entry files ---
log "Validating ${#IDS_ARRAY[@]} ids against manifest and files..."
MISSING_IDS=()
for id in "${IDS_ARRAY[@]}"; do
    exists_in_manifest=$(
        python3 -I -c '
import json, sys
with open(sys.argv[1], "r") as f:
    manifest = json.load(f)
for item in manifest:
    if item.get("id") == sys.argv[2]:
        print("yes")
        break
else:
    print("no")
' "${FULL_MANIFEST}" "$id"
    )
    if [ "$exists_in_manifest" != "yes" ]; then
        MISSING_IDS+=("$id")
        continue
    fi
    if [ ! -f "${FULL_CORPUS}/${id}.srm" ] || [ ! -f "${FULL_CORPUS}/${id}.input.txt" ]; then
        MISSING_IDS+=("$id")
    fi
done

if [ "${#MISSING_IDS[@]}" -gt 0 ]; then
    log "ERROR: The following ids are invalid (missing from manifest or files):"
    for mid in "${MISSING_IDS[@]}"; do
        log "  - ${mid}"
    done
    exit 2
fi

log "All ${#IDS_ARRAY[@]} ids validated successfully."

# --- Build chunks preserving file order ---
TOTAL_CHUNKS=$(( ( ${#IDS_ARRAY[@]} + CHUNK - 1 ) / CHUNK ))
TOTAL_CHUNKS=$(( TOTAL_CHUNKS < 1 ? 1 : TOTAL_CHUNKS ))

# Precompute zero-padded width
PADW=$(printf '%s' "$TOTAL_CHUNKS" | wc -c)
PADW=$(printf '%s' "$PADW" | tr -d '[:space:]')

# --- Initialize aggregate files ---
: > "${OUT}/summary.tsv"
: > "${OUT}/build-identity.txt"

log "Processing ${TOTAL_CHUNKS} chunk(s) of up to ${CHUNK} id(s)."

for ((k = 0; k < TOTAL_CHUNKS; k++)); do
    idx1=$((k * CHUNK))
    idx2=$((idx1 + CHUNK))
    if [ "$idx2" -gt "${#IDS_ARRAY[@]}" ]; then
        idx2=${#IDS_ARRAY[@]}
    fi

    CHUNK_IDS=("${IDS_ARRAY[@]:$((idx1)):$(($idx2 - idx1))}")
    N="${#CHUNK_IDS[@]}"
    if [ "$N" -eq 0 ]; then continue; fi

    # Zero-padded chunk index (e.g., 01, 02, ... 100)
    PADDED=$(printf "%0${PADW}d" "$((k + 1))")
    CHUNK_DIR="${OUT}/chunk${PADDED}"
    CORPUS_DIR="${CHUNK_DIR}/corpus"
    RUN_DIR="${CHUNK_DIR}/run"
    LOG_FILE="${CHUNK_DIR}/run.log"

    mkdir -p "$CORPUS_DIR" "$RUN_DIR"

    # --- (a) Build manifest.json ---
    IDS_JSON=$(json_list "${CHUNK_IDS[@]}")
    python3 -I - <<'PYEOF' "${FULL_MANIFEST}" "${CORPUS_DIR}/manifest.json" "${IDS_JSON}"
import json, sys
full_manifest_path, chunk_manifest_path, ids_json_str = sys.argv[1:4]

with open(full_manifest_path, "r") as f:
    manifest = json.load(f)

want = set(json.loads(ids_json_str))

out_list = [item for item in manifest if item.get("id") in want]

with open(chunk_manifest_path, "w") as f:
    json.dump(out_list, f)
PYEOF

    # --- (a) Create symlinks to absolute paths of corpus files ---
    for id in "${CHUNK_IDS[@]}"; do
        ln -s -f "${FULL_CORPUS}/${id}.srm" "${CORPUS_DIR}/${id}.srm"
        ln -s -f "${FULL_CORPUS}/${id}.input.txt" "${CORPUS_DIR}/${id}.input.txt"
    done

    # --- (b) Memory gate: MemAvailable must be >= (N*2 + MIN_AVAIL_GIB) GiB ---
    REQUIRED_GIB=$(( N * 2 + MIN_AVAIL_GIB ))
    log "Chunk ${PADDED}: MemAvailable threshold: ${REQUIRED_GIB} GiB"

    while :; do
        # Read MemAvailable (in KiB)
        AVAIL_KIB=$(awk '/^MemAvailable:/ {print $2; exit}' /proc/meminfo)
        if [ -z "$AVAIL_KIB" ]; then
            log "Chunk ${PADDED}: WARNING: MemAvailable not found in /proc/meminfo"
            break
        fi
        AVAIL_GIB=$(( AVAIL_KIB / 1048576 ))

        if [ "$AVAIL_GIB" -ge "$REQUIRED_GIB" ]; then
            break
        fi

        log "Chunk ${PADDED}: MemAvailable ${AVAIL_GIB} GiB < ${REQUIRED_GIB} GiB. Sleeping 30s..."
        sleep 30
    done

    # --- (c) Run the shard ---
    # Use || to capture exit code without aborting
    rc=0
    nice -n 19 bash "$STAGE/tools/save-corpus-run.sh" \
        "${EXE_DIR}" "${RUN_DIR}" "${CORPUS_DIR}" "${N}" \
        > "${LOG_FILE}" 2>&1 || rc=$?
    printf '%d' "${rc}" > "${CHUNK_DIR}/rc"

    # --- (d) Aggregate outputs ---
    if [ -f "${RUN_DIR}/summary.tsv" ]; then
        cat "${RUN_DIR}/summary.tsv" >> "${OUT}/summary.tsv"
    fi

    if [ -f "${RUN_DIR}/build-identity.txt" ]; then
        cat "${RUN_DIR}/build-identity.txt" >> "${OUT}/build-identity.txt"
    fi

    log "Chunk ${PADDED}: completed with rc=${rc}."
done

# --- Final report & exit decision ---
log "Final aggregate step."

MISSING_COUNT=0
NOT_MISSING_COUNT=0

# Count rows: second column is exactly MISSING
if [ -s "${OUT}/summary.tsv" ]; then
    while IFS=$'\t' read -r _ second _; do
        if [ "$second" = "MISSING" ]; then
            MISSING_COUNT=$((MISSING_COUNT + 1))
        else
            NOT_MISSING_COUNT=$((NOT_MISSING_COUNT + 1))
        fi
    done < "${OUT}/summary.tsv"
fi

log "Rows missing: ${MISSING_COUNT}"
log "Rows ok: ${NOT_MISSING_COUNT}"

# Extract sorted unique sha256 (first field)
SHA_COUNT=0
UNIQUE_SHA_COUNT=0
if [ -f "${OUT}/build-identity.txt" ] && [ -s "${OUT}/build-identity.txt" ]; then
    SHA_COUNT=$(cut -d' ' -f1 "${OUT}/build-identity.txt" | sort -u | wc -l | tr -d '[:space:]')
    UNIQUE_SHA_COUNT=$SHA_COUNT
else
    SHA_COUNT=0
    UNIQUE_SHA_COUNT=0
fi

log "Unique sha256 count: ${UNIQUE_SHA_COUNT}"

# Decide exit code:
# - every id produced exactly one row
# - none is MISSING
# - exactly one unique sha256
ROWS_OK=$([ "${#IDS_ARRAY[@]}" -eq "$((MISSING_COUNT + NOT_MISSING_COUNT))" ] && echo 1 || echo 0)
MISSING_OK=$([ "${MISSING_COUNT}" -eq 0 ] && echo 1 || echo 0)
SHA_OK=$([ "${UNIQUE_SHA_COUNT}" -eq 1 ] && echo 1 || echo 0)

if [ "$ROWS_OK" -eq 1 ] && [ "$MISSING_OK" -eq 1 ] && [ "$SHA_OK" -eq 1 ]; then
    log "Success: all checks passed."
    exit 0
else
    if [ "$ROWS_OK" -ne 1 ]; then
        log "Failure: Expected ${#IDS_ARRAY[@]} rows, got $((MISSING_COUNT + NOT_MISSING_COUNT))"
    fi
    if [ "$MISSING_OK" -ne 1 ]; then
        log "Failure: ${MISSING_COUNT} rows have MISSING"
    fi
    if [ "$SHA_OK" -ne 1 ]; then
        log "Failure: Expected exactly 1 unique sha256, found ${UNIQUE_SHA_COUNT}"
    fi
    exit 1
fi
