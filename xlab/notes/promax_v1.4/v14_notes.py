import json, re, collections, sys
U = __import__("os").path.dirname(__import__("os").path.abspath(__file__)) + "/work/"   # put mod-menu87.json, mod-menu141.json here (git show)
a = json.load(open(U + "mod-menu87.json", encoding="utf-8"))
b = json.load(open(U + "mod-menu141.json", encoding="utf-8"))
def key(p): return (p["file"], int(p["addr"], 16) if "addr" in p else int(str(p["offset"]), 0))
old = {key(p): p for p in a["patches"]}
rows = []
for p in b["patches"]:
    k = key(p); n = len(p["new"]) // 2
    q = old.get(k)
    state = "same" if q and q["new"] == p["new"] else ("changed" if q else "new")
    rows.append((state, k[0], k[1], n, p.get("note", "")))
print(collections.Counter(r[0] for r in rows))
json.dump(rows, open(U + "patches141.json", "w"), ensure_ascii=False)
steps = collections.Counter()
for st, f, o, n, note in rows:
    m = re.findall(r"第\s*(\d+)\s*步", note)
    steps[m[-1] if m else "-"] += 1
print("patches by the last step named in the note:", sorted(steps.items(), key=lambda x: (x[0] == "-", int(x[0]) if x[0] != "-" else 0)))
for st, f, o, n, note in rows[:0]:
    pass
for st, f, o, n, note in [r for r in rows if r[0] != "same"][:14]:
    print(st, f, hex(o), n, note[:150].replace("\n", " "))
