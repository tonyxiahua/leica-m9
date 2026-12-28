import json, re, sys, collections
sys.path.insert(0, "scripts")
import m9_v20
U = __import__("os").path.dirname(__import__("os").path.abspath(__file__)) + "/work/"   # put mod-menu87.json, mod-menu141.json here (git show)
rows = json.load(open(U + "patches141.json", encoding="utf-8"))
rooms = {"C1": m9_v20.C1, "C2": m9_v20.C2}
for i, r in enumerate(m9_v20.DATA_ROOMS): rooms[f"D{i+1}"] = r
print({k: (hex(a), hex(b), b - a) for k, (a, b) in rooms.items()})
big = []
for st, f, o, n, note in rows:
    if f != "BF547": continue
    steps = sorted({int(x) for x in re.findall(r"第\s*(\d+)\s*步", note)})
    for k, (a, b) in rooms.items():
        if o < b and o + n > a:
            print("IN ROOM", k, st, hex(o), n, "steps", [s for s in steps if s >= 88] or steps[-3:], "|", note[:110].replace("\n", " "))
    if st != "same" and n >= 200:
        big.append((o, n, st, [s for s in steps if s >= 88], note[:70].replace("\n", " ")))
print("v1.4 code blocks of 200 bytes or more, new or changed:", len(big), "bytes:", sum(x[1] for x in big))
for o, n, st, steps, note in sorted(big):
    print(" ", st, hex(o), n, steps[:10], note)
