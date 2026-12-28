# Static comparison of upstream's patch data at step 87 (v1.3) and step 141 (v1.4), and of v1.4's places with XLAB's.
# Reads JSON only; runs nothing of upstream's.
import json, sys, collections
U = __import__("os").path.dirname(__import__("os").path.abspath(__file__)) + "/work/"   # put mod-menu87.json, mod-menu141.json here (git show)
a = json.load(open(U + "mod-menu87.json", encoding="utf-8"))
b = json.load(open(U + "mod-menu141.json", encoding="utf-8"))
print("keys of a patch:", sorted({k for p in b["patches"] for k in p}))
print("files:", collections.Counter(p["file"] for p in a["patches"]), collections.Counter(p["file"] for p in b["patches"]))
print("replace 87:", a["replace"]); print("replace 141:", b["replace"])
def img(d):
    m = {}
    for p in d["patches"]:
        o = int(p["addr"], 16) if "addr" in p else int(str(p["offset"]), 0); new = bytes.fromhex(p["new"]) if "new" in p else None
        if new is None: print("no new:", {k: str(v)[:60] for k, v in p.items()}); continue
        for i, x in enumerate(new):
            m[(p["file"], o + i)] = x
    return m
ma, mb = img(a), img(b)
def runs(keys, gap=1):
    out = []
    for f, o in sorted(keys):
        if out and out[-1][0] == f and o - out[-1][2] <= gap: out[-1][2] = o + 1
        else: out.append([f, o, o + 1])
    return out
added = [k for k in mb if k not in ma]
changed = [k for k in mb if k in ma and ma[k] != mb[k]]
gone = [k for k in ma if k not in mb]
print("bytes patched at 87:", len(ma), "at 141:", len(mb), "| new places:", len(added), "changed value:", len(changed), "no longer patched:", len(gone))
for name, ks in (("new", added), ("changed", changed), ("gone", gone)):
    r = runs(ks, 16)
    by = collections.Counter(x[0] for x in r)
    print(name, "runs:", dict(by), "bytes by file:", dict(collections.Counter(k[0] for k in ks)))
json.dump({"added": runs(added, 1), "changed": runs(changed, 1), "gone": runs(gone, 1)}, open(U + "runs.json", "w"))
# text
for k in ("text_add", "text"):
    for lang, v in b.get(k, {}).items():
        va = a.get(k, {}).get(lang, {})
        print(k, lang, "entries 141:", len(v), "87:", len(va), "new keys:", len([x for x in v if x not in va]))
