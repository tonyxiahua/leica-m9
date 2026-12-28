#!/usr/bin/env python3
"""XLAB 21C, "自选版": a firmware with any four film looks of the catalogue (l10n/v21_catalog.json), 800T as the fifth.

The owner (2026-12-25): could the site work like a shopping cart, the visitor choosing the looks and getting a firmware made
of them. This is the firmware half: one command that makes the package of any four looks, and a rule by which the gate
accepts such a package without a registration of its own.

A pick is an edition made on the spot (scripts/m9_v20_edition.py): the same instructions in the same places as XLAB 20 and
its editions; what follows from the choice are the four menu names, emblems (with their lettering in the font), the two
description lines of each look, the colour data, and "21C: <the four>" in the film look row's description. The menu's
Firmware row says XLAB21C, the about page "Custom Edition" and 21. The four are in the catalogue's order, whatever order
they are asked for in: one package a combination (18 looks: 3060 combinations).

The gate (scripts/m9_gate.py) on a package whose font is not a registered one:
    1. identify(): which catalogue look lies at each of the four look values of the colour data (tone tables, matrices,
       correction table). Four different looks in the catalogue's order -> it may be a pick.
    2. rebuild(): the package of these four is made again, in a process of its own, from the base package and the files of
       this checkout. The candidate must be that file, byte for byte.
    3. places(): the main program differs from the base only where a registered set or text slot writes, or in the rooms
       of XLAB 20's tables and code. The rules for the font, the colour data and the word list apply as to any package.
Every other gate (container, structure, RULES, level, safety record, rollback package, the old T1-T8) is unchanged.
No pick has been on a camera: the gate's verdict rests on the build being the registered editions' build with other data.

    python3 scripts/m9_pick.py list [--json]                     # the catalogue (--json: with the description lines, for a page that offers the choice)
    python3 scripts/m9_pick.py build ID ID ID ID [OUT.upd]       # the package; written only if the gate says PASS
    python3 scripts/m9_pick.py make OUT.upd ID ID ID ID          # the package as built, no verdict (what the gate calls)
    python3 scripts/m9_pick.py survey [OUT.json] [N]             # every combination (or N of them): does it fit
    python3 scripts/m9_pick.py web DIR [-j N] all | A+B+C+D ...  # the parts a web page puts a pick together from (see WEB below)

WEB ("浏览器里拼", the owner 2026-12-26): the page does not make packages. It loads one whole package (the base) and small
parts, and puts the chosen pick together itself; no key and no build script leave this machine. DIR gets
    base.bin                  a whole package that passed the gate (BASE: Portra 160, Velvia 100, 5219, Tri-X 400)
    slot/<k>-<ID>.bin         k = 1..4: every byte of the colour data that belongs to "look ID in position k" (the look value
                              VALUES[k - 1]): two matrix pairs, two tone tables, its part of the correction table.
                              "M9S1", u32 n, n x (u32 file offset, u32 length), the bytes of the n stretches   (little endian)
    combo/<A-B-C-D>.bin       what else differs from the base in this combination: font, main program, the file's CRC.
                              "M9C1", 32 bytes SHA-256 of the finished package, u32 n, n x (u32 offset, u32 length), the bytes
    products.jsonl            a line a combination: its SHA-256 and what the gate said of the package it was taken from
    manifest.json             format, base, the 18 looks in order, positions and menu order, counts
The page: a copy of base.bin, the four slot files of the chosen looks (positions 1..4 in the catalogue's order), the combo
file; the result must have the SHA-256 the combo file names. Offsets are offsets in the finished file (the package's body
is XORed with a key byte by byte in place, so a difference of two packages needs no key). Every combination is built with
the gate (m9_pick.py build) and put together again from the files written, which must give the built package byte for
byte; a combination that fails either stops the run. Finished combinations are skipped when the run is started again.
The built packages are not kept, nor are their gate receipts (products.jsonl has the verdict of each).
DIR/held.json, if there is one, names combinations that are not built for now and why ({"A-B-C-D": "reason"}); a person
writes it after a stop. They are listed in manifest.json as held and have no combo file: the page must not offer them.
"""
from __future__ import annotations

import itertools
import json
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))
import m9_v20_edition as ed  # noqa: E402

TEXT = LAB / "l10n" / "promax20_l10n.json"               # the text file every pick is built from (XLAB 20's)
SLOT = "0xe9bc4"                                         # the Firmware row's text
OUT = LAB / "output" / "picks"


def looks() -> list:
    """the catalogue's looks, each with what its edition says of it: label, emblem, file"""
    cat, raw = ed.catalog(), json.load(open(ed.FILE, encoding="utf-8"))
    out = []
    for c in cat["looks"]:
        src = raw[c["from"]] if c["from"] else ed.PLAIN
        l = next(x for x in src["looks"] if x["look"] == c["id"])
        out.append(dict(c, label=l["label"], emblem=l["emblem"], file=c.get("data", l["file"])))
    return out


def text_file(name: str) -> dict:
    cat = ed.catalog()["edition"]
    return {"_from": str(TEXT), "_edition": name, "_about_version": cat["about_version"], "_bf547_text": {SLOT: {"new": cat["version"]}}}


def default_out(name: str) -> Path:
    return OUT / ("xlab21c_" + name[len(ed.PICK):].replace("+", "-").lower() + ".upd")


def _start(ids: list, tmp: str):
    """name the pick for this process, before the XLAB 20 scripts are loaded; -> name, its text file, the build script"""
    name = ed.pick_name(ids)
    if os.environ.get("M9_EDITION", name) != name or any(m in sys.modules for m in ("m9_v20", "m9_v20_looks", "m9_v20_font")):
        raise SystemExit("this process is another edition's already")
    os.environ["M9_EDITION"] = name
    import importlib
    importlib.reload(ed)                                  # it was loaded for the catalogue, before the pick had its name
    assert ed.THIS and ed.THIS["id"] == name
    path = Path(tmp) / "pick_l10n.json"
    path.write_text(json.dumps(text_file(name)), encoding="utf-8")
    import m9_promax_l10n as pl
    return name, path, pl


def make(out: Path, ids: list) -> int:
    with tempfile.TemporaryDirectory(prefix="m9pick_") as tmp:
        _name, path, pl = _start(ids, tmp)
        st, base, data = pl.load_inputs(path)
        dec, _trans, _log = pl.make(st, base, data)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(pl.g.seal_upd(dec, st.key))
    return 0


def build(ids: list, out: Path | None = None) -> int:
    with tempfile.TemporaryDirectory(prefix="m9pick_") as tmp:
        name, path, pl = _start(ids, tmp)
        out = out or default_out(name)
        print(f"{name} -> {out}")
        return pl.build(out, path)


# ------------------------------------------------------------------ for the gate (no edition is named in its process)

def identify(new: bytes, ref: bytes) -> list | None:
    """the four catalogue looks at the look values 1, 5, 3, 4 of this colour data file; None if any place holds something else,
    a look twice, or the four are not in the catalogue's order"""
    import m9_v20_looks as lk
    if not lk.header_ok(ref) or len(new) != len(ref):
        return None
    files, found = {}, []
    for v in ed.VALUES:
        i, hits = lk.LOOK_T + 2 * (v - 1), []
        mat = new[lk.MATS + 36 * (lk.LOOK_M + v - 1):][:36]
        for c in looks():
            if c["file"] not in files:
                with open(LAB / "film_looks" / c["file"], encoding="utf-8") as f:
                    files[c["file"]] = json.load(f)
            l = next(x for x in files[c["file"]]["looks"] if x["name"] == c["id"])
            if struct.pack("<18h", *[x for m in l["m"] for r in m for x in r]) != mat:
                continue
            fix = bytes.fromhex(l["fix"])
            lo, hi, part = {1: (lk.PLACES[0], lk.PLACES[1], fix[:lk.FIXLEN - lk.SHARE]),
                            3: (lk.PLACES[1] + lk.FIXLEN, lk.PLACES[3], fix[lk.SHARE:lk.FIXLEN - lk.SHARE]),
                            4: (lk.PLACES[3], lk.PLACES[3] + lk.FIXLEN, fix),
                            5: (lk.PLACES[4], lk.PLACES[4] + lk.FIXLEN, fix)}[v]
            if new[lo:hi] == part and new[lk.TABS + 2048 * i:lk.TABS + 2048 * (i + 2)] == b"".join(lk.stored_tables(ref, l["t"])):
                hits.append(c["id"])
        if len(hits) != 1:
            return None
        found.append(hits[0])
    order = [c["id"] for c in ed.catalog()["looks"]]
    return found if len(set(found)) == 4 and found == sorted(found, key=order.index) else None


def rebuild(ids: list) -> bytes:
    """the package of these four looks, made in a process of its own (the XLAB 20 scripts read the edition once)"""
    env = {k: v for k, v in os.environ.items() if k != "M9_EDITION"}
    with tempfile.TemporaryDirectory(prefix="m9pick_") as tmp:
        out = Path(tmp) / "pick.upd"
        r = subprocess.run([sys.executable, str(Path(__file__).resolve()), "make", str(out)] + list(ids), env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if r.returncode or not out.exists():
            raise RuntimeError("重建失败：" + r.stdout.decode("utf-8", "replace").strip()[-300:])
        return out.read_bytes()


def places(new: bytes, ref: bytes, info: dict) -> list[str]:
    """[] if the main program differs from the base's only where a registered text slot or patch set of this base writes,
    or in the rooms XLAB 20 keeps its tables, texts and code in"""
    import m9_gate as g
    import m9_v20
    if len(new) != len(ref):
        return ["主程序大小与基础包不同"]
    a, b = bytearray(new), bytearray(ref)
    for o, n, _s in g.slot_ranges(info.get("bf547_text_slots", [])):
        a[o:o + n] = b[o:o + n] = bytes(n)
    for o, old, _new, _s in g.patch_ranges(info.get("bf547_patch_sets", [])):
        a[o:o + len(old)] = b[o:o + len(old)] = bytes(len(old))
    for lo, hi in list(m9_v20.DATA_ROOMS) + [m9_v20.C1, m9_v20.C2]:
        a[lo - m9_v20.B:hi - m9_v20.B] = b[lo - m9_v20.B:hi - m9_v20.B] = bytes(hi - lo)
    bad = g.diff_ranges(bytes(a), bytes(b))
    return [f"主程序有 {len(bad)} 处改在登记过的位置之外（第一处 {bad[0][0] + m9_v20.B:#x}）"] if bad else []


# ------------------------------------------------------------------ which combinations fit

def fit(d: Path) -> int:
    """(a process of the pick M9_EDITION) the font and the tables of this pick against the limits; d: font1.bin, bf547.bin
    (the main program before XLAB 20's patches). Prints one line of JSON."""
    import m9_v20
    import m9_v20_font
    try:
        font1, img = (d / "font1.bin").read_bytes(), (d / "bf547.bin").read_bytes()
        ed.about_label(font1)
        font, chars, block = m9_v20_font.apply(font1)
        errs = m9_v20_font.check_font(font, font1)
        lay = m9_v20.layout(img, m9_v20.check(img), chars, block)
        out = {"chars": len(chars), "rooms": [len(buf) for _lo, _hi, buf in lay["rooms"]], "errors": errs,
               "changed": sum(map(lambda x, y: x != y, font, font1))}
    except AssertionError as e:
        out = {"errors": [str(e) or repr(e)]}
    print(json.dumps(out, ensure_ascii=False))
    return 0


def survey(out: Path | None, limit: int | None) -> int:
    """every combination of four: the font (new characters, changed bytes, line widths) and the tables (rooms) within the limits?"""
    from concurrent.futures import ThreadPoolExecutor
    ids = [c["id"] for c in ed.catalog()["looks"]]
    combos = list(itertools.combinations(ids, 4))
    if limit:
        combos = combos[::max(1, len(combos) // limit)][:limit]
    env = {k: v for k, v in os.environ.items() if k != "M9_EDITION"}
    with tempfile.TemporaryDirectory(prefix="m9pick_") as tmp:
        d = Path(tmp)
        # the main program as it is before XLAB 20's patches: taken from a build (the first combination's)
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import m9_pick; from pathlib import Path\n"
                "import m9_promax_l10n as pl\n"
                "Path(sys.argv[2], 't.json').write_text(__import__('json').dumps(m9_pick.text_file(sys.argv[3])))\n"
                "st, base, data = pl.load_inputs(Path(sys.argv[2], 't.json'))\n"
                "import m9_v20\n"
                "keep = m9_v20.apply\n"
                "def grab(img, *a, **k):\n"
                "    Path(sys.argv[2], 'bf547.bin').write_bytes(img); return keep(img, *a, **k)\n"
                "m9_v20.apply = grab\n"
                "Path(sys.argv[2], 'font1.bin').write_bytes(base.leaf('GUI/FONT1')); pl.make(st, base, data)\n")
        first = ed.pick_name(list(combos[0]))
        subprocess.run([sys.executable, "-c", code, str(LAB / "scripts"), str(d), first], env=dict(env, M9_EDITION=first), check=True,
                       stdout=subprocess.DEVNULL)

        def one(combo):
            name = ed.pick_name(list(combo))
            r = subprocess.run([sys.executable, str(Path(__file__).resolve()), "fit", str(d)], env=dict(env, M9_EDITION=name),
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                return name, json.loads(r.stdout.decode("utf-8").strip().splitlines()[-1])
            except (IndexError, ValueError):
                return name, {"errors": ["no result: " + r.stderr.decode("utf-8", "replace").strip()[-200:]]}

        with ThreadPoolExecutor(max_workers=6) as pool:
            res = dict(pool.map(one, combos))
    bad = {k: v["errors"] for k, v in res.items() if v["errors"]}
    good = [v for v in res.values() if not v["errors"]]
    rooms = [hi - lo for lo, hi in __import__("m9_v20").DATA_ROOMS]
    print(f"{len(res)} combinations: {len(good)} fit, {len(bad)} do not")
    if good:
        print(f"new characters: {min(v['chars'] for v in good)}..{max(v['chars'] for v in good)} (limit {__import__('m9_v20_font').MAX_NEW}); "
              f"rooms used at most {[max(v['rooms'][i] for v in good) for i in range(len(rooms))]} of {rooms}")
    for k, v in list(bad.items())[:20]:
        print("  ", k, v[0][:160])
    if out:
        out.write_text(json.dumps({"combinations": len(res), "fit": len(good), "not": bad, "all": res}, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


# ------------------------------------------------------------------ the parts a web page puts a pick together from

BASE = ["PORTRA160", "VELVIA", "5219", "TX400"]          # the base package: the pick that was walked through in the emulator
FREE_GB = 4                                              # no new build while the disk has less than this free


def slot_spans(k: int, luts_off: int) -> list:
    """[(file offset, length)] of the colour data that belongs to position k (1..4): the look value VALUES[k - 1]"""
    import m9_v20_looks as lk
    v = ed.VALUES[k - 1]
    e = lk.MATS + 36 * (lk.LOOK_M + v - 1)
    fix = {1: (lk.PLACES[0], lk.PLACES[1]), 3: (lk.PLACES[1] + lk.FIXLEN, lk.PLACES[3]),
           4: (lk.PLACES[3], lk.PLACES[3] + lk.FIXLEN), 5: (lk.PLACES[4], lk.PLACES[4] + lk.FIXLEN)}[v]
    return sorted((luts_off + lo, n) for lo, n in ((e, 36), (e + 36 * lk.NLOOK, 36), (lk.TABS + 2048 * (lk.LOOK_T + 2 * (v - 1)), 4096),
                                                    (fix[0], fix[1] - fix[0])))


def pack(magic: bytes, head: bytes, spans: list, src: bytes) -> bytes:
    return (magic + head + struct.pack("<I", len(spans)) + b"".join(struct.pack("<II", o, n) for o, n in spans)
            + b"".join(src[o:o + n] for o, n in spans))


def unpack(data: bytes, magic: bytes, head: int) -> tuple:
    """-> head bytes, [(offset, bytes)]"""
    assert data[:4] == magic, "not a " + magic.decode()
    (n,) = struct.unpack_from("<I", data, 4 + head)
    spans = [struct.unpack_from("<II", data, 8 + head + 8 * i) for i in range(n)]
    at, out = 8 + head + 8 * n, []
    for o, ln in spans:
        out.append((o, data[at:at + ln])); at += ln
    assert at == len(data), "length"
    return data[4:4 + head], out


def assemble(base: bytes, slots: list, combo: bytes) -> bytes:
    """what the page does: the base, the four slot files, the combo file; stretches may not overlap; the SHA-256 is checked"""
    import hashlib
    out, seen = bytearray(base), []
    sha, parts = unpack(combo, b"M9C1", 32)
    for data in slots:
        parts = unpack(data, b"M9S1", 0)[1] + parts
    for o, b in parts:
        assert 0 <= o and o + len(b) <= len(out), "a stretch outside the file"
        seen.append((o, o + len(b)))
        out[o:o + len(b)] = b
    seen.sort()
    assert all(a[1] <= b[0] for a, b in zip(seen, seen[1:])), "stretches overlap"
    assert hashlib.sha256(out).digest() == sha, "the SHA-256 is not the one the combo file names"
    return bytes(out)


def diff_spans(a: bytes, b: bytes, lo: int, hi: int, gap: int = 32) -> list:
    """[(offset, length)] where a and b differ inside lo..hi; stretches closer than gap bytes are one"""
    out = []
    for c in range(lo, hi, 4096):
        e = min(c + 4096, hi)
        if a[c:e] == b[c:e]:
            continue
        for i in range(c, e):
            if a[i] != b[i]:
                if out and i - out[-1][1] <= gap:
                    out[-1][1] = i + 1
                else:
                    out.append([i, i + 1])
    return [(o, e - o) for o, e in out]


class Web:
    def __init__(self, d: Path):
        import hashlib
        import threading
        import m9_gate as g
        self.g, self.d, self.lock, self.sha = g, d, threading.Lock(), lambda b: hashlib.sha256(b).hexdigest()
        self.order = [l["id"] for l in ed.catalog()["looks"]]
        for sub in ("slot", "combo"):
            (d / sub).mkdir(parents=True, exist_ok=True)
        self.st = g.Stock(g.load_policy())
        if not (d / "base.bin").exists():
            (d / "base.bin").write_bytes(self.built(BASE)[0])
        self.base = (d / "base.bin").read_bytes()
        _dec, nodes = g.open_upd(self.base, self.st.key)
        self.leaf = {p: (nodes[p]["off"], nodes[p]["off"] + nodes[p]["size"]) for p in ("LUTS/PROCESS/LUTS", "GUI/FONT1", "BF547")}
        self.spans = {k: slot_spans(k, self.leaf["LUTS/PROCESS/LUTS"][0]) for k in (1, 2, 3, 4)}
        assert ed.pick_name(BASE) == ed.PICK + "+".join(BASE)
        done = {}
        if (d / "products.jsonl").exists():
            for line in (d / "products.jsonl").read_text(encoding="utf-8").splitlines():
                r = json.loads(line)
                done[r["combo"]] = r
        self.done = done
        self.held = json.load(open(d / "held.json", encoding="utf-8")) if (d / "held.json").exists() else {}
        assert all(k.split("-") == ed.pick_name(k.split("-"))[len(ed.PICK):].split("+") for k in self.held), "held.json: a name"

    def built(self, ids: list) -> tuple:
        """the package of these four as `build` makes it (the gate must pass) and what the gate's receipt says; nothing is kept"""
        import shutil
        env = {k: v for k, v in os.environ.items() if k != "M9_EDITION"}
        with tempfile.TemporaryDirectory(prefix="m9web_") as tmp:
            out = Path(tmp) / "pick.upd"
            r = subprocess.run([sys.executable, str(Path(__file__).resolve()), "build"] + list(ids) + [str(out)], env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            if r.returncode or not out.exists():
                raise RuntimeError("门禁未通过或出包失败：" + r.stdout.decode("utf-8", "replace").strip()[-600:])
            raw = out.read_bytes()
        rdir = self.g.RECEIPT_ROOT / self.sha(raw)[:12]
        res = json.load(open(rdir / "gate_receipt.json", encoding="utf-8"))
        if res["sha256"] != self.sha(raw) or res["verdict"] != "PASS" or res.get("pick") != list(ids):
            raise RuntimeError(f"门禁的记录对不上：{res['sha256'][:12]} {res['verdict']} {res.get('pick')}")
        rec = {"verdict": res["verdict"], "level": res["level"], "gates": {x["id"]: x["status"] for x in res["gates"]}, "pick": res["pick"]}
        with self.lock:
            if rdir.name not in self.kept_receipts():
                shutil.rmtree(rdir)                       # this run made it; the verdict is in products.jsonl
        return raw, rec

    def kept_receipts(self) -> set:
        if not hasattr(self, "_kept"):
            f = self.d / "receipts_kept.txt"              # receipts that were there before the first run: not this run's to remove
            if not f.exists():
                f.write_text("\n".join(sorted(x.name for x in self.g.RECEIPT_ROOT.iterdir())) + "\n", encoding="utf-8")
            self._kept = set(f.read_text(encoding="utf-8").split())
        return self._kept

    def note(self, ids: list, raw: bytes, rec: dict) -> None:
        import datetime
        r = dict(combo="-".join(ids), sha256=self.sha(raw), size=len(raw), made=datetime.date.today().isoformat(), **rec)
        with self.lock:
            with open(self.d / "products.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            self.done[r["combo"]] = r

    def one(self, ids: list) -> str:
        """build, write the parts, put them together again; -> a line for the log"""
        name = "-".join(ids)
        cfile = self.d / "combo" / f"{name}.bin"
        if name in self.done and cfile.exists():
            return f"{name} (done before)"
        raw, rec = self.built(ids)
        assert len(raw) == len(self.base), "size"
        slots = []
        for k, i in enumerate(ids, 1):
            data = pack(b"M9S1", b"", self.spans[k], raw)
            f = self.d / "slot" / f"{k}-{i}.bin"
            with self.lock:
                if f.exists():
                    assert f.read_bytes() == data, f"{f.name}: this look in this position has other bytes in {name}"
                else:
                    f.write_bytes(data)
            slots.append(data)
        # the base with the four slots: everything else that differs is the combo's, and lies in the font, the main program or the CRC
        mid = bytearray(self.base)
        for data in slots:
            for o, b in unpack(data, b"M9S1", 0)[1]:
                mid[o:o + len(b)] = b
        mid = bytes(mid)
        spans, edges = [], sorted([self.leaf["GUI/FONT1"], self.leaf["BF547"], (len(raw) - 4, len(raw))])
        at = 0
        for lo, hi in edges:
            assert raw[at:lo] == mid[at:lo], f"{name}: bytes differ outside the colour data, the font, the main program and the CRC ({at:#x}..{lo:#x})"
            spans += diff_spans(raw, mid, lo, hi)
            at = hi
        assert at == len(raw)
        combo = pack(b"M9C1", bytes.fromhex(self.sha(raw)), spans, raw)
        assert assemble(self.base, slots, combo) == raw, f"{name}: the parts do not give the built package"
        tmp = cfile.with_suffix(".tmp")
        tmp.write_bytes(combo)
        assert assemble(self.base, [(self.d / "slot" / f"{k}-{i}.bin").read_bytes() for k, i in enumerate(ids, 1)], tmp.read_bytes()) == raw
        tmp.replace(cfile)
        self.note(ids, raw, rec)
        return f"{name} {self.sha(raw)[:16]} combo {len(combo)} B in {len(spans)} stretches"

    def manifest(self) -> None:
        import datetime
        by = {c["id"]: c for c in looks()}
        slots = sorted(x.name for x in (self.d / "slot").glob("*.bin"))
        combos = sorted(x.stem for x in (self.d / "combo").glob("*.bin"))
        m = {"format": 1, "written": datetime.date.today().isoformat(), "tool": "scripts/m9_pick.py web",
             "edition": ed.catalog()["edition"],
             "base": {"file": "base.bin", "size": len(self.base), "sha256": self.sha(self.base), "looks": BASE},
             "looks": [{"id": i, "label": by[i]["label"]} for i in self.order],
             "choose": 4, "order": "the four in the order of looks, whatever order they were chosen in",
             "menu": ["Off", "position 1", "position 2", "position 3", "position 4", "800T"],
             "positions": [{"k": k, "look_value": ed.VALUES[k - 1], "spans": self.spans[k]} for k in (1, 2, 3, 4)],
             "slot": {"magic": "M9S1", "name": "slot/<k>-<ID>.bin", "files": len(slots)},
             "combo": {"magic": "M9C1", "name": "combo/<ID>-<ID>-<ID>-<ID>.bin", "files": len(combos), "of": 3060},
             "held": [{"combo": k, "why": v} for k, v in sorted(self.held.items())],
             "crc": "the last 4 bytes of a package: zlib crc32 of all bytes before them (they are part of the combo file)"}
        (self.d / "manifest.json").write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def web(d: Path, combos: list, jobs: int) -> int:
    import shutil
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor
    w = Web(d)
    todo = [list(c) for c in (itertools.combinations(w.order, 4) if combos == ["all"] else
                              [ed.pick_name(c.replace("-", "+").split("+"))[len(ed.PICK):].split("+") for c in combos])]
    todo = [c for c in todo if "-".join(c) not in w.held]
    stop, t0, n = threading.Event(), time.time(), [0]
    (d / "STOPPED.txt").unlink(missing_ok=True)

    def run(ids):
        if stop.is_set():
            return
        while shutil.disk_usage(d).free < FREE_GB << 30 and not stop.is_set():
            print(f"  disk: {shutil.disk_usage(d).free / (1 << 30):.1f} GB free, waiting", flush=True)
            time.sleep(120)
        try:
            line = w.one(ids)
        except Exception as e:  # noqa: BLE001
            stop.set()
            (d / "STOPPED.txt").write_text(f"{'-'.join(ids)}: {e}\n", encoding="utf-8")
            print(f"STOP {'-'.join(ids)}: {e}", flush=True)
            return
        n[0] += 1
        if "done before" not in line:
            print(f"  [{len(w.done)}] {line}  ({time.time() - t0:.0f} s)", flush=True)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        list(pool.map(run, todo))
    w.manifest()
    print(f"{n[0]} of {len(todo)} combinations here; combo files in all: {len(list((d / 'combo').glob('*.bin')))}; "
          f"slot files: {len(list((d / 'slot').glob('*.bin')))}" + ("; STOPPED, see STOPPED.txt" if stop.is_set() else ""))
    return 1 if stop.is_set() else 0


def main() -> int:
    a = sys.argv[1:]
    if a[:1] == ["web"] and len(a) >= 3:
        jobs = 2
        if a[2] == "-j":
            jobs, a = int(a[3]), a[:2] + a[4:]
        return web(Path(a[1]), a[2:], jobs)
    if a == ["list", "--json"]:
        desc = {}
        load = lambda src: desc.setdefault(src, json.load(open(LAB / "l10n" / (f"v20_desc_{src}.json" if src else "v20_desc.json"), encoding="utf-8")))
        raw, out = json.load(open(ed.FILE, encoding="utf-8")), []
        for c in looks():
            src = raw[c["from"]] if c["from"] else ed.PLAIN
            row = next(n for n, l in enumerate(src["looks"]) if l["look"] == c["id"])
            out.append({"id": c["id"], "label": c["label"], "short": c["short"], "emblem": c["emblem"], "from": c["from"], "data": "film_looks/" + c["file"],
                        "lines": {lang: rows[row] for lang, rows in load(c["from"]).items() if isinstance(rows, list)}})
        print(json.dumps({"edition": ed.catalog()["edition"], "fixed": "800T", "choose": 4, "looks": out}, ensure_ascii=False, indent=1))
        return 0
    if a[:1] == ["list"] and len(a) == 1:
        for c in looks():
            print(f"{c['id']:<10} {c['label']:<11} {c['short']:<8} {c['from'] or 'XLAB 20':<8} film_looks/{c['file']}")
        return 0
    if a[:1] == ["build"] and len(a) in (5, 6):
        return build(a[1:5], Path(a[5]) if len(a) == 6 else None)
    if a[:1] == ["make"] and len(a) == 6:
        return make(Path(a[1]), a[2:6])
    if a[:1] == ["fit"] and len(a) == 2:
        return fit(Path(a[1]))
    if a[:1] == ["survey"] and len(a) <= 3:
        return survey(Path(a[1]) if len(a) > 1 and a[1] != "-" else None, int(a[2]) if len(a) > 2 else None)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
