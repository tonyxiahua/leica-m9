#!/usr/bin/env python3
"""Upstream's release v1.4 (bases/promax_v1.4/M9-2_014.UPD) against its own patch data and against v1.3. Reads only.

    python3 notes/promax_v1.4/v14_check_release.py MOD_MENU141.json
"""
import hashlib, json, struct, sys, zlib
from pathlib import Path
LAB = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(LAB / "scripts"))
import m9_gate as g

pol = g.load_policy(); st = g.Stock(pol)
raw = (LAB / "bases/promax_v1.4/M9-2_014.UPD").read_bytes()
print("size", len(raw), "sha256", hashlib.sha256(raw).hexdigest())
print("crc ok:", struct.unpack("<I", raw[-4:])[0] == (zlib.crc32(raw[:-4], 0xFFFFFFFF) ^ 0xFFFFFFFF) & 0xFFFFFFFF)
dec, nodes = g.open_upd(raw, st.key)
b13 = g.Base([b for b in pol["bases"] if b["id"] == "promax_v1.3"][0], st.key)
print("leaves:", len(nodes), "same names as v1.3:", set(nodes) == set(b13.nodes), "same as stock:", set(nodes) == set(st.nodes) if hasattr(st, "nodes") else "?")
for p in sorted(nodes):
    new = g.blob(dec, nodes[p]); old = b13.leaf(p)
    try: stock = st.leaf(p)
    except Exception: stock = None
    if new != old:
        nd = sum(1 for a, b in zip(new, old) if a != b) if len(new) == len(old) else -1
        print(f"  differs from v1.3: {p}  size {len(old)} -> {len(new)}  differing bytes {nd if nd >= 0 else '(size changed)'}  same as stock: {new == stock}")
mod = json.load(open(sys.argv[1], encoding="utf-8"))
for leaf in ("BF547", "BF561/bf0", "BF561/bf1"):
    img = bytearray(st.leaf(leaf)); bad = 0; n = 0
    for p in mod["patches"]:
        if p["file"] != leaf: continue
        o = int(p["addr"], 16) - 0x20000 if "addr" in p else int(str(p["offset"]), 0)
        orig, new = bytes.fromhex(p["orig"]), bytes.fromhex(p["new"])
        if bytes(st.leaf(leaf)[o:o + len(orig)]) != orig: bad += 1
        img[o:o + len(new)] = new; n += 1
    print(f"{leaf}: {n} patches, 'orig' not matching stock: {bad}, stock + patches == release: {bytes(img) == g.blob(dec, nodes[leaf])}")
