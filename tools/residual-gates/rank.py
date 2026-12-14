import json,glob,sys,collections
pc=collections.Counter(); tot=0
for f in glob.glob(sys.argv[1]+"/**/*.json",recursive=True):
    d=json.load(open(f))
    for c in d.get("costs",[]):
        if c.get("record_kind")!="instruction": continue
        p=int(c["target_pc24"],16); g=c["guest_cycles"]; pc[p]+=g; tot+=g
print("total interpreted cycles",tot)
def region(p):
    b=p>>16; a=p&0xFFFF
    if b in (0x00,0x80) and a>=0xFF00: return "vectors $00:FFxx"
    if b in (0x00,0x7E) and a<0x2000: return "WRAM low $00:0000-1FFF (trampolines)"
    if b==0x7E or b==0x7F: return "WRAM $7E/$7F"
    return "bank $%02X"%b
r=collections.Counter()
for p,g in pc.items(): r[region(p)]+=g
for k,g in r.most_common(14): print("%-40s %12d %6.2f%%"%(k,g,100*g/tot))
print("--- top PCs")
cum=0
for p,g in pc.most_common(int(sys.argv[2]) if len(sys.argv)>2 else 40):
    cum+=g; print("$%02X:%04X %11d %6.2f%% cum %6.2f%%"%(p>>16,p&0xFFFF,g,100*g/tot,100*cum/tot))
