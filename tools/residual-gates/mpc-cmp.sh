# cmp.sh <stage> <vout-a> <vout-b>: per-entry `of` and interpreted share, b against a.
cd "$1" || exit 9
join -t$'\t' <(sort "$2/summary.tsv") <(sort "$3/summary.tsv") | python3 -c '
import sys,re
n=e=0; sa=sb=0.0
for l in sys.stdin:
    p=l.split("\t"); a=p[1]; b=p[3]
    ia,oa=map(int,re.search(r"cycles=(\d+) of (\d+)",a).groups())
    ib,ob=map(int,re.search(r"cycles=(\d+) of (\d+)",b).groups())
    n+=1; e+= oa==ob; sa+=ia/oa; sb+=ib/ob
    if oa!=ob or ib>ia*1.02: print(p[0], "dof=",ob-oa, "share %.3f -> %.3f"%(100*ia/oa,100*ib/ob))
if n: print("n",n,"of-equal",e,"mean %.3f -> %.3f (%+.2f%%)"%(100*sa/n,100*sb/n,100*(sb-sa)/sa))
else: print("no common entries")'
