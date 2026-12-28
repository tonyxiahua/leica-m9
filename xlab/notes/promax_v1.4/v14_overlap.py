# Where upstream's v1.4 patches (new or changed since v1.3) touch bytes that XLAB's registered patches on v1.3 write.
import json, re, sys, collections
sys.path.insert(0, "scripts")
import m9_gate as g
U = __import__("os").path.dirname(__import__("os").path.abspath(__file__)) + "/work/"   # put mod-menu87.json, mod-menu141.json here (git show)
rows = json.load(open(U + "patches141.json", encoding="utf-8"))
a = json.load(open(U + "mod-menu87.json", encoding="utf-8")); b = json.load(open(U + "mod-menu141.json", encoding="utf-8"))
def img(d):
    m = {}
    for p in d["patches"]:
        if p["file"] != "BF547": continue
        o = int(p["addr"], 16)
        for i, x in enumerate(bytes.fromhex(p["new"])): m[o + i] = (x, p.get("note", ""))
    return m
ma, mb = img(a), img(b)
up = {o: v[1] for o, v in mb.items() if o not in ma or ma[o][0] != v[0]}        # address -> note of the v1.4 patch
print("v1.4 bytes new or changed in BF547:", len(up))
pol = g.load_policy()
info = [x for x in pol["bases"] if x["id"] == "promax_v1.3"][0]
B = 0x20000
tot = collections.Counter(); hit = collections.Counter(); steps = collections.defaultdict(collections.Counter); where = collections.defaultdict(list)
for o, old, new, s in g.patch_ranges(info.get("bf547_patch_sets", [])):
    name = s.get("id") or s.get("name")
    for i in range(len(old)):
        tot[name] += 1
        ad = B + o + i
        if ad in up:
            hit[name] += 1
            m = re.findall(r"第\s*(\d+)\s*步", up[ad]); m = [x for x in m if int(x) >= 88]
            steps[name][",".join(sorted(set(m), key=int)) or "-"] += 1
            if not where[name] or ad - where[name][-1][1] > 8: where[name].append([ad, ad])
            else: where[name][-1][1] = ad
print("XLAB patch sets on v1.3:", len(tot))
for name in tot:
    if hit[name]:
        print(f"  {name}: {hit[name]} of {tot[name]} bytes also written by v1.4; upstream steps {dict(steps[name])}; at {[(hex(x), y - x + 1) for x, y in where[name]][:8]}")
slots = g.slot_ranges(info.get("bf547_text_slots", []))
sh = [(hex(B + o), n, s.get("id", "")) for o, n, s in slots if any(B + o + i in up for i in range(n))]
print("text slots:", len(slots), "touched by v1.4:", len(sh), sh[:12])
# sets of the sets' ids
print("ids:", [ (s.get("id"), s.get("name", "")[:30]) for s in info.get("bf547_patch_sets", [])][:40])
