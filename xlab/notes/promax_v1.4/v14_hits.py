import json, re
U = __import__("os").path.dirname(__import__("os").path.abspath(__file__)) + "/work/"   # put mod-menu87.json, mod-menu141.json here (git show)
rows = json.load(open(U + "patches141.json", encoding="utf-8"))
want = [0xfcd08, 0xfcd20, 0x2b2c8, 0x48e22, 0xfcfc4, 0x423e4, 0x42404, 0x42532, 0x42856, 0x60d73, 0xca870, 0xcad28]
for w in want:
    for st, f, o, n, note in rows:
        if f == "BF547" and o <= w < o + n:
            parts = [x for x in re.split(r"[；;]", note) if re.search(r"第\s*(8[89]|9\d|1[0-4]\d)\s*步", x)]
            print(hex(w), "in", st, hex(o), n, "|", " ； ".join(parts)[:520].replace("\n", " "))
