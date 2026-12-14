#!/usr/bin/env bash
# Count guest-emulator hosts by resolving /proc/<pid>/exe, NOT by matching command lines.
#
# Why this exists (measured 2026-12-06, both numbers reproduced):
#   pgrep -cf 'FinalFantasy[I]iiSNESRecomp'  ->  17    (during a compile; ZERO hosts running)
#   resolve /proc/*/exe, basename match      ->   0
# Bracketing the pattern stops pgrep matching *itself*, but every cc1/gmake/cc line for the
# CMake target `FinalFantasyIiiSNESRecomp.dir/src/gen/bankc0_part04_v2.c.o` still contains the
# executable's name. Since we count hosts most often while a variant build IS in flight, the
# command-line probe is wrong in exactly the situations where the answer matters, and a phantom
# count makes lanes wait for a free slot that was never busy.
#
# `pgrep -x <name>` is also unusable here: Linux `comm` is truncated to 15 chars, so this
# executable appears as `FinalFantasyIii` (proved by /proc/*/comm for any long-named binary:
# WebKitWebProcess -> [WebKitWebProces], gsd-housekeeping -> [gsd-housekeepin]).
#
# Usage:  tools/host-count.sh [executable-basename]     (default FinalFantasyIiiSNESRecomp)
#         tools/host-count.sh --quiet                   print only the count
# Exit status is always 0: this is a report, not a gate. Decide from the number it prints.
set -uo pipefail

QUIET=0
EXE="FinalFantasyIiiSNESRecomp"
for a in "$@"; do
  case "$a" in
    --quiet|-q) QUIET=1 ;;
    -h|--help)  sed -n '2,20p' "$0"; exit 0 ;;
    *)          EXE="$a" ;;
  esac
done

declare -a PIDS=() RSS=()
for d in /proc/[0-9]*; do
  t=$(readlink -f "$d/exe" 2>/dev/null) || continue         # kernel threads and dead procs: skip
  # A host whose binary was later overwritten or deleted reads back as ".../NAME (deleted)". Strip
  # that suffix or the guard reports hosts=0 while a superseded build is still running: observed
  # 2026-12-06, an orphaned host spun at ~100% CPU for 4h14m and every gate said no hosts.
  t="${t% (deleted)}"
  [ "${t##*/}" = "$EXE" ] || continue
  r=$(awk '/^VmRSS:/{print $2}' "$d/status" 2>/dev/null) || r=0
  PIDS+=("${d#/proc/}")
  RSS+=("${r:-0}")
done

count=${#PIDS[@]}
total_mib=0
for r in ${RSS[@]+"${RSS[@]}"}; do total_mib=$(( total_mib + r / 1024 )); done

if [ "$QUIET" = 1 ]; then
  echo "$count"
  exit 0
fi

echo "hosts(exe=${EXE})=${count} rss_total=${total_mib}MiB"
for i in ${!PIDS[@]}; do
  # Parent matters: a host whose parent is init/systemd has no coordinator left to drive it, so it
  # is an orphan spinning on its own (it will never exit by itself and it steals a core).
  ppid=$(awk '{s=$0; sub(/^.*\) /,"",s); split(s, a, " "); print a[2]}' "/proc/${PIDS[$i]}/stat" 2>/dev/null)
  pcomm=$(cat "/proc/${ppid:-0}/comm" 2>/dev/null || echo '?')
  flag=""
  case " ${ppid:-} ${pcomm:-} " in *" 1 "*|*" systemd "*) flag=" ORPHAN(no coordinator)";; esac
  printf '  pid=%-9s rss=%-7sMiB ppid=%-9s%s exe=%s\n' "${PIDS[$i]}" "$(( RSS[i] / 1024 ))" \
    "${ppid:-?}" "$flag" "$(readlink -f "/proc/${PIDS[$i]}/exe" 2>/dev/null)"
done

# Contrast: the command-line probe, printed so a reader sees the disagreement rather than
# inheriting either number blindly. It is expected to be >= the real count during a build.
# Bracketed on the first character so a caller whose own command line names the executable
# (e.g. `echo $(tools/host-count.sh)` inside a shell that already typed the name) cannot be
# counted as a host. It still matches compile lines - that is the whole point of showing it.
BP="${EXE:0:1}[${EXE:1}]"
cmdline=$(pgrep -cf "$BP" 2>/dev/null || true)
echo "  contrast: pgrep -cf '$BP' = ${cmdline:-0} (command-line match; includes compile"
echo "            processes that merely name the target - never launch/kill on this number)"
echo "  kill by the exact pids listed above only; NEVER pkill -f ${EXE}"
