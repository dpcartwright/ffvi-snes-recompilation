#!/usr/bin/env bash
# memwatch.sh — sample memory headroom and LOUDLY warn before the box OOM-kills something that matters.
#
#   tools/memwatch.sh [outfile] [interval_s]        # default build/memwatch.log, 60s
#
# Why this exists: on a shared box whose idle baseline is both large and fixed,
# `free`'s total overstates the headroom that is actually yours (pinned
# accelerator and reserved-kernel memory is not reclaimable by a normal job), so
# the cliff is much closer to the total than it looks. When the box has no way to
# reclaim memory on demand -- no OOM-avoidance lever and no privilege to ask for
# one -- the only reliable fix is to stop before the cliff instead of after.
#
# Thresholds (tunable by env): WARN when MemAvailable < WARN_GB (default 25) or swap used > WARN_SWAP_PCT
# (default 60); CRIT when MemAvailable < CRIT_GB (default 12) or swap > CRIT_SWAP_PCT (default 85).
# CRIT is the "kill your own heavy jobs now" line — it does not kill anything itself, because guessing
# which process is mine has already cost this project an 8-hour run (see the pkill rule in docs).
set -uo pipefail
OUT="${1:-build/memwatch.log}"; INT="${2:-60}"
WARN_GB="${WARN_GB:-25}"; CRIT_GB="${CRIT_GB:-12}"
WARN_SWAP_PCT="${WARN_SWAP_PCT:-60}"; CRIT_SWAP_PCT="${CRIT_SWAP_PCT:-85}"
mkdir -p "$(dirname "$OUT")"
echo "memwatch: sampling every ${INT}s -> $OUT (warn <${WARN_GB}G avail or swap >${WARN_SWAP_PCT}%; crit <${CRIT_GB}G or >${CRIT_SWAP_PCT}%)"
while true; do
    avail=$(awk '/MemAvailable/ {printf "%d", $2/1048576}' /proc/meminfo)
    stot=$(awk '/SwapTotal/ {print $2}' /proc/meminfo)
    sfree=$(awk '/SwapFree/ {print $2}' /proc/meminfo)
    if [ "${stot:-0}" -gt 0 ]; then
        spct=$(( (stot - sfree) * 100 / stot ))
    else
        spct=0
    fi
    run=$(pgrep -fc "FinalFantasyIiiSNESRecomp|ff3_cosim_ref" 2>/dev/null || echo 0)
    ts=$(date '+%F %T')
    level=ok
    if [ "$avail" -lt "$CRIT_GB" ] || [ "$spct" -gt "$CRIT_SWAP_PCT" ]; then
        level=CRIT
    elif [ "$avail" -lt "$WARN_GB" ] || [ "$spct" -gt "$WARN_SWAP_PCT" ]; then
        level=WARN
    fi
    echo "$ts $level avail=${avail}G swap=${spct}% guests=$run load=$(cut -d' ' -f1 /proc/loadavg)" | tee -a "$OUT"
    if [ "$level" != ok ]; then
        echo "$ts $level: heaviest of my candidates (kill by PID, not by pattern):" | tee -a "$OUT"
        ps -eo pid,rss,etimes,args --sort=-rss 2>/dev/null \
          | awk 'NR>1 && /FinalFantasy|ff3_cosim|snes_cosim|save-corpus-run|cmake --build/ {printf "    pid=%s rss=%.1fG ran=%ss %s\n", $1, $2/1048576, $3, substr($0, index($0,$4), 90)}' \
          | head -8 | tee -a "$OUT"
    fi
    sleep "$INT"
done
