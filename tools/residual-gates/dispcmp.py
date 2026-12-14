import json,sys
a=json.load(open(sys.argv[1]))['nodes']; b=json.load(open(sys.argv[2]))['nodes']
lost=[k for k,v in a.items() if v['disposition']=='aot_eligible' and (k not in b or b[k]['disposition']!='aot_eligible')]
gained=[k for k,v in b.items() if v['disposition']=='aot_eligible' and (k not in a or a[k]['disposition']!='aot_eligible')]
still=[k for k,v in b.items() if v['disposition']!='aot_eligible' and k[:2] in ('7E','7F')]
print("nodes",len(a),"->",len(b),"lost",len(lost),lost[:10],"gained",len(gained),"wram-not-eligible",still)
