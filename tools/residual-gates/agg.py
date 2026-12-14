import json, glob, sys, collections
# Sum interpreted guest cycles by target and record kind over the final checkpoint of each capture.
d = sys.argv[1]
latest = {}
for f in glob.glob(d + "/*/*.json"):
    j = json.load(open(f))
    if not j.get("checkpoint_complete"): continue
    cid = j["capture_id"]
    if cid not in latest or j["sequence"] > latest[cid]["sequence"]: latest[cid] = j
cyc = collections.Counter(); ins = collections.Counter(); kinds = collections.Counter(); tot = 0
reasons = collections.Counter()
for j in latest.values():
    for c in j["costs"]:
        k = (c["record_kind"], c["target_pc24"], c["entry_mx"], c.get("site_pc24"))
        cyc[k] += c["guest_cycles"]; ins[k] += c["interpreted_instructions"]; tot += c["guest_cycles"]
        kinds[c["record_kind"]] += c["guest_cycles"]
    for x in j["discoveries"]:
        reasons[(x["site_kind"], x["fallback_reason"], x["site_pc24"], x["target_pc24"])] += x["observed_hits"] + x["completed_hits"] + x["yielded_hits"] + x["bail_hits"]
print("captures", len(latest), "total guest cycles", tot)
print("by kind", kinds.most_common())
acc = 0
for k, v in cyc.most_common(40):
    acc += v
    print("%-12s tgt=%s %s site=%s cyc=%d ins=%d  %.1f%% cum %.1f%%" % (k[0], k[1], k[2], k[3], v, ins[k], 100*v/tot, 100*acc/tot))
print("-- fallback discoveries (top 30 by hits)")
for k, v in reasons.most_common(30): print(k, v)
