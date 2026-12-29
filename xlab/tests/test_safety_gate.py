#!/usr/bin/env python3
"""
刷前门禁与写卡脚本的自动测试：每个"坏包"都必须被拦下，"好包"必须放行，写卡必须先过门禁。

  python3 -m unittest tests/test_safety_gate.py -v
"""

from __future__ import annotations

import json
import os
import struct
import sys
import atexit
import shutil
import tempfile
import time
import unittest
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))

import m9_build_l2  # noqa: E402
import m9_card_prep as cp  # noqa: E402
import m9_gate as g  # noqa: E402
import m9_trans_tool as tt  # noqa: E402

POLICY = g.load_policy()
ST = g.Stock(POLICY)
OUT = LAB / "output"


def sweep_tmp(root: Path) -> list:
    """Remove the folders earlier runs left in `root`. A run that is stopped from outside never reaches its atexit and
    leaves 0.7 to 1.6 GB (2026-12-27: two such runs had filled the disk to its last gigabyte; the user: "加上清理").
    A folder goes when the run that made it is gone - the pid it wrote into owner.pid is no running process - or when
    nothing in it changed for a day (a run takes an hour; folders from before owner.pid existed have only this rule).
    Only this user's own folders named m9gate_*, never a link. -> the folders removed"""
    gone = []
    for d in sorted(root.glob("m9gate_*")):
        try:
            if d.is_symlink() or not d.is_dir() or d.stat().st_uid != os.getuid():
                continue
            stale = time.time() - d.stat().st_mtime > 86400
            owner = d / "owner.pid"
            if not stale and owner.is_file():
                try:
                    os.kill(int(owner.read_text().strip()), 0)
                except ProcessLookupError:
                    stale = True
                except PermissionError:
                    pass                                   # somebody else's process: alive
            if stale:
                shutil.rmtree(d, ignore_errors=True); gone.append(d)
        except (OSError, ValueError):
            continue
    return gone


sweep_tmp(Path(tempfile.gettempdir()))
TMP = Path(tempfile.mkdtemp(prefix="m9gate_"))
(TMP / "owner.pid").write_text(str(os.getpid()))
atexit.register(shutil.rmtree, TMP, ignore_errors=True)    # about 1 GB of packages a run; it used to stay behind and filled the disk (2026-12-23)


def variant(name: str, edit) -> Path:
    dec = bytearray(ST.dec)
    edit(dec)
    p = TMP / f"{name}.upd"
    p.write_bytes(g.seal_upd(bytes(dec), ST.key))
    return p


def leaf_off(path: str) -> int:
    return ST.nodes[path]["off"]


def set_trans(dec: bytearray, overrides: dict) -> None:
    parsed = tt.parse_trans(ST.leaf("GUI/TRANS"))
    new = tt.build_trans(parsed, lang_overrides=overrides, target_size=ST.nodes["GUI/TRANS"]["size"])
    o = leaf_off("GUI/TRANS")
    dec[o : o + len(new)] = new


def gate(p: Path, legacy: bool = False) -> dict:
    return g.run_gate(p, POLICY, legacy=legacy)


def failed(res: dict) -> set[str]:
    return {x["id"] for x in res["gates"] if x["status"] == "FAIL"}


def v17_opts(img: bytes, tab: int, n: int) -> list:
    """n + 1 option records (label, value, icon, flags, sub-editor) of a menu list"""
    return [struct.unpack_from("<5I", img, tab - 0x20000 + i * 20) for i in range(n + 1)]


class GateAccepts(unittest.TestCase):
    def test_stock_is_rollback(self):
        r = gate(Path(POLICY["rollback_package"]), legacy=True)
        self.assertEqual(r["verdict"], "PASS", r)
        self.assertEqual(r["level"], "none")

    def test_pure_l2_multilang(self):
        ov = json.loads((OUT / "m9_multilang_ux_overrides.json").read_text(encoding="utf-8"))["lang_overrides"]
        p = TMP / "l2_multilang.upd"
        m9_build_l2.build_l2(ov, p, run_gate=False)
        r = gate(p, legacy=True)
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual(r["level"], "L2")
        self.assertEqual(r["changed"], ["GUI/TRANS"])

    def test_v4_hardware_ok(self):
        r = gate(OUT / "m9_v1216_l1l2l3_menu_awb_v4.upd")
        self.assertEqual(r["verdict"], "PASS")
        self.assertEqual(r["level"], "L3")

    def test_v5_safe_but_incomplete(self):
        r = gate(OUT / "m9_v1216_v5_awb_bal_menu_zh.upd")
        self.assertEqual(r["verdict"], "PASS", r["gates"])
        self.assertEqual(r["level"], "L3")
        self.assertEqual(r["hardware_status"], "incomplete")

    def test_v4_status_ok_and_new_build_unknown(self):
        self.assertEqual(gate(OUT / "m9_v1216_l1l2l3_menu_awb_v4.upd")["hardware_status"], "ok")
        self.assertEqual(gate(OUT / "m9_v1216_l2_zhs_v2.upd")["hardware_status"], "unknown")

    def test_menu_permutation_ok(self):
        def ed(d):
            o = leaf_off("BF547") + 0x0E29B4
            a, b = bytes(d[o : o + 32]), bytes(d[o + 32 : o + 64])
            d[o : o + 32], d[o + 32 : o + 64] = b, a
        r = gate(variant("menu_swap", ed))
        self.assertEqual(r["verdict"], "PASS", r["gates"])
        self.assertEqual(r["level"], "L3")

    def test_policy_film_look_slots(self):
        # stock looks kept: saturation medium-low / standard, contrast medium-low (Pro Max) / standard, mono
        self.assertEqual(POLICY["luts_protected"]["matrices"], [2, 3, 4, 5, 12, 13, 14, 15])
        self.assertEqual(POLICY["luts_protected"]["curves"], [1, 2, 6, 7, 11, 12, 16, 17])
        self.assertEqual(POLICY["luts_protected"]["luma_vectors"], [0, 1, 2, 3, 4, 5])

    def test_l1_unlocked_slot_accepts_valid_look(self):
        def ed(d):
            o = leaf_off("LUTS/PROCESS/LUTS")
            v = list(struct.unpack_from("<9h", d, o + 0xB44 + 19 * 18))
            v[0] += 100
            v[1] -= 100
            struct.pack_into("<9h", d, o + 0xB44 + 19 * 18, *v)
            c = o + 0xCF8 + 19 * 2048
            cur = bytes(d[c : c + 2048])
            d[c : c + 2048] = bytes(cur[min(2047, i + 3)] for i in range(2048))
        r = g.run_gate(variant("l1_unlocked", ed), legacy=False)
        self.assertEqual(r["verdict"], "PASS", r["gates"])
        self.assertEqual(r["level"], "L1")


class GateRejects(unittest.TestCase):
    def assertRejected(self, p: Path, gid: str):
        r = gate(p)
        self.assertEqual(r["verdict"], "FAIL")
        self.assertIn(gid, failed(r), r["gates"])

    def test_safety_veto_blocks(self):
        pol = json.loads(json.dumps(POLICY))
        pol["rejected_builds"] = [{"sha256": POLICY["stock"]["sha256"], "name": "test", "reason": "模拟：刷后无法开机"}]
        r = g.run_gate(Path(POLICY["rollback_package"]), pol, legacy=False)
        self.assertEqual(r["verdict"], "FAIL")
        self.assertIn("G6", failed(r))

    def test_bad_crc(self):
        p = TMP / "badcrc.upd"
        raw = bytearray(Path(POLICY["rollback_package"]).read_bytes())
        raw[-1] ^= 0xFF
        p.write_bytes(raw)
        self.assertRejected(p, "G1")

    def test_bf547_guard_zone(self):
        self.assertRejected(variant("guard", lambda d: d.__setitem__(leaf_off("BF547") + 0x07E468, d[leaf_off("BF547") + 0x07E468] ^ 1)), "G5")

    def test_bf547_outside_zones(self):
        self.assertRejected(variant("outside", lambda d: d.__setitem__(leaf_off("BF547") + 0x050000, d[leaf_off("BF547") + 0x050000] ^ 1)), "G5")

    def test_menu_content_rewrite(self):
        self.assertRejected(variant("menu_rewrite", lambda d: d.__setitem__(leaf_off("BF547") + 0x0E29B4 + 4, d[leaf_off("BF547") + 0x0E29B4 + 4] ^ 1)), "G5")

    def test_l4_bf561(self):
        self.assertRejected(variant("l4", lambda d: d.__setitem__(leaf_off("BF561/bf0") + 0x100, d[leaf_off("BF561/bf0") + 0x100] ^ 1)), "G4")

    def test_unchecked_gui_image(self):
        self.assertRejected(variant("usblogo", lambda d: d.__setitem__(leaf_off("GUI/USBLOGO") + 200, d[leaf_off("GUI/USBLOGO") + 200] ^ 1)), "G5")

    def test_l1_protected_stock_slot(self):
        def ed(d):
            o = leaf_off("LUTS/PROCESS/LUTS") + 0xB44 + 4 * 18
            v = list(struct.unpack_from("<9h", d, o))
            v[0] += 10
            v[1] -= 10
            struct.pack_into("<9h", d, o, *v)
        self.assertRejected(variant("l1_protected", ed), "G5")

    def test_l1_pair_discontinuity(self):
        # row sum kept, but the two halves of pair 9 no longer agree at G = R
        def ed(d):
            o = leaf_off("LUTS/PROCESS/LUTS") + 0xB44 + 19 * 18
            v = list(struct.unpack_from("<9h", d, o))
            v[0] += 100
            v[2] -= 100
            struct.pack_into("<9h", d, o, *v)
        self.assertRejected(variant("l1_break", ed), "G5")

        def ed2(d):
            o = leaf_off("LUTS/PROCESS/LUTS") + 0xB44 + 19 * 18
            v = list(struct.unpack_from("<9h", d, o))
            v[0], v[1] = 26000, v[0] + v[1] - 26000  # same row sum and same col0+col1, coefficient > 3.0
            struct.pack_into("<9h", d, o, *v)
        self.assertRejected(variant("l1_extreme", ed2), "G5")

    def test_l1_curve_exposure(self):
        # monotone, but mid-grey lands far too dark
        def ed(d):
            c = leaf_off("LUTS/PROCESS/LUTS") + 0xCF8 + 19 * 2048
            d[c : c + 2048] = bytes(min(255, i // 8) for i in range(2048))
        self.assertRejected(variant("l1_dark", ed), "G5")

    def test_l1_matrix_breaks_white(self):
        def ed(d):
            o = leaf_off("LUTS/PROCESS/LUTS") + 0xB44
            v = list(struct.unpack_from("<9h", d, o))
            v[0] += 900
            struct.pack_into("<9h", d, o, *v)
        self.assertRejected(variant("l1_bad", ed), "G5")

    def test_trans_missing_glyph(self):
        self.assertRejected(variant("glyph", lambda d: set_trans(d, {"zh_s.qm": {"Sharpening": "锐度🙂"}})), "G5")

    def test_trans_format_spec(self):
        key = "Updating firmware\nPlease wait\nComponent %s"
        self.assertRejected(variant("fmt", lambda d: set_trans(d, {"zh_s.qm": {key: "固件升级中\n请等待\n正在写入"}})), "G5")

    def test_trans_extra_line_in_menu_item(self):
        self.assertRejected(variant("newline", lambda d: set_trans(d, {"zh_s.qm": {"Sharpening": "锐\n度"}})), "G5")

    def test_trans_unsorted_index(self):
        def ed(d):
            set_trans(d, {"zh_s.qm": {"Sharpening": "锐度"}})
            t = leaf_off("GUI/TRANS")
            parsed = tt.parse_trans(bytes(d[t : t + ST.nodes["GUI/TRANS"]["size"]]))
            lang = next(l for l in parsed["languages"] if not l.get("empty"))
            io = t + lang["orig_idx_off"]
            a, b = bytes(d[io : io + 8]), bytes(d[io + 8 : io + 16])
            d[io : io + 8], d[io + 8 : io + 16] = b, a
        self.assertRejected(variant("unsorted", ed), "G5")

    def test_rules_id_range_changed(self):
        def ed(d):
            o, n = leaf_off("RULES"), ST.nodes["RULES"]["size"]
            x = bytes(d[o : o + n]).replace(b'max="16"', b'max="99"', 1)
            d[o : o + n] = x
        self.assertRejected(variant("rules", ed), "G3")

    def test_change_not_listed_in_rules(self):
        def ed(d):
            o, n = leaf_off("RULES"), ST.nodes["RULES"]["size"]
            x = bytes(d[o : o + n])
            s = x.index(b'<component name="luts">')
            e = x.index(b"</component>", s) + len(b"</component>")
            x = x[:s] + b" " * (e - s) + x[e:]
            d[o : o + n] = x
            m = leaf_off("LUTS/PROCESS/LUTS") + 0xB44
            v = list(struct.unpack_from("<9h", d, m))
            v[0] += 10
            v[1] -= 10
            struct.pack_into("<9h", d, m, *v)
        self.assertRejected(variant("unlisted", ed), "G3")


class GateBase(unittest.TestCase):
    """以实机验证过的第三方基础包（Pro Max）为参照：派生包只能在色彩数据上不同。"""

    @classmethod
    def setUpClass(cls):
        cls.info = POLICY["bases"][0]
        cls.base = g.Base(cls.info, ST.key)

    def bvariant(self, name: str, edit) -> Path:
        dec = bytearray(self.base.dec)
        edit(dec)
        p = TMP / f"{name}.upd"
        p.write_bytes(g.seal_upd(bytes(dec), ST.key))
        return p

    def off(self, path: str) -> int:
        return self.base.nodes[path]["off"]

    def test_base_itself_passes(self):
        r = gate(self.base.path, legacy=True)
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual((r["reference"], r["level"], r["changed"]), ("promax_v1.0", "none", []))
        self.assertEqual(r["hardware_status"], "ok")

    def test_unlocked_colour_slot_on_base(self):
        def ed(d):
            o = self.off("LUTS/PROCESS/LUTS") + 0xB44 + 19 * 18
            v = list(struct.unpack_from("<9h", d, o))
            v[0] += 100
            v[1] -= 100
            struct.pack_into("<9h", d, o, *v)
        r = g.run_gate(self.bvariant("pm_look", ed), legacy=True)
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual((r["reference"], r["level"], r["changed"]), ("promax_v1.0", "L1", ["LUTS/PROCESS/LUTS"]))
        self.assertEqual(r["hardware_status"], "unknown")

    def test_film_looks_on_base(self):
        looks = LAB / "film_looks" / "looks.json"
        if not looks.exists():
            self.skipTest("film_looks/looks.json not derived yet")
        import m9_film_looks as fl
        res = json.load(open(looks, encoding="utf-8"))

        def ed(d):
            o, n = self.off("LUTS/PROCESS/LUTS"), self.base.nodes["LUTS/PROCESS/LUTS"]["size"]
            d[o : o + n] = fl.apply_looks(bytes(d[o : o + n]), res)
        r = g.run_gate(self.bvariant("pm_film", ed), legacy=True)
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual((r["reference"], r["level"], r["changed"]), ("promax_v1.0", "L1", ["LUTS/PROCESS/LUTS"]))
        # the stock looks are byte-identical to the base
        old = self.base.leaf("LUTS/PROCESS/LUTS")
        new = fl.apply_looks(old, res)
        for m in POLICY["luts_protected"]["matrices"]:
            self.assertEqual(new[0xB44 + m * 18 : 0xB44 + (m + 1) * 18], old[0xB44 + m * 18 : 0xB44 + (m + 1) * 18])
        for c in POLICY["luts_protected"]["curves"]:
            self.assertEqual(new[0xCF8 + c * 2048 : 0xCF8 + (c + 1) * 2048], old[0xCF8 + c * 2048 : 0xCF8 + (c + 1) * 2048])
        self.assertEqual(new[0xCAC:0xCF8], old[0xCAC:0xCF8])
        changed = [m for m in range(20) if new[0xB44 + m * 18 : 0xB44 + (m + 1) * 18] != old[0xB44 + m * 18 : 0xB44 + (m + 1) * 18]]
        self.assertEqual(changed, [0, 1, 6, 7, 8, 9, 10, 11, 16, 17, 18, 19])

    # ---- text (GUI/TRANS) on the base
    def tvariant(self, name, data=None, mutate=None):
        import m9_promax_l10n as l10n

        def ed_tree(tree):
            tr = self.base.leaf("GUI/TRANS")
            if data is not None:
                tr, _log = l10n.apply_text(tr, data)
            if mutate is not None:
                tr = mutate(tr)
            l10n.set_leaf(tree, "GUI/TRANS", tr)
        tree = l10n.parse_wad(self.base.dec)
        ed_tree(tree)
        p = TMP / f"{name}.upd"
        p.write_bytes(g.seal_upd(l10n.build_wad(tree), ST.key))
        return p

    def test_repack_reproduces_base(self):
        import m9_promax_l10n as l10n
        self.assertEqual(l10n.build_wad(l10n.parse_wad(self.base.dec)), self.base.dec)

    def test_text_added_and_replaced_on_base(self):
        # 'Tone detail' exists in the two Chinese tables of the base, not in German
        r = gate(self.tvariant("pm_text", {"de.qm": {"Tone detail": "Tonwertdetails", "Contrast": "Kontrast · Film"}}), legacy=True)
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual((r["reference"], r["level"], r["changed"]), ("promax_v1.0", "L2", ["GUI/TRANS"]))
        self.assertEqual(len(r["trans_changes"]), 2)

    def test_text_unknown_key_rejected(self):
        r = gate(self.tvariant("pm_text_unknown", {"de.qm": {"No such string in BF547": "x"}}))
        self.assertIn("G5", failed(r))

    def test_text_too_wide_or_missing_glyph_rejected(self):
        r = gate(self.tvariant("pm_text_wide", {"de.qm": {"Tone detail": "W" * 60}}))
        self.assertIn("G5", failed(r))
        r = gate(self.tvariant("pm_text_fmt", {"es.qm": {"Update failed (res: %d)\nPlease restart camera now": "Fallo\nReinicie"}}))
        self.assertIn("G5", failed(r))

    def test_text_key_removed_rejected(self):
        import m9_trans_tool as tt

        def drop(tr):
            p = tt.parse_trans(tr)
            lang = next(l for l in p["languages"] if l.get("name") == "de.qm")
            lang["pairs"] = [x for x in lang["pairs"] if x["src"] != "Contrast"]
            lang["count"] = len(lang["pairs"])
            return tt.build_trans(p, target_size=None)
        self.assertIn("G5", failed(gate(self.tvariant("pm_text_drop", mutate=drop))))

    def test_text_size_limits(self):
        # table larger than trans_max_size -> G5; and a GUI component over its limit -> G2
        big = {"de.qm": {k: "Ä" * 70 + "\n" + "Ä" * 70 for k in ("Aim at a white wall or overcast sky\nDefocus, shoot 3 DNG",)}}
        self.assertIn("G5", failed(gate(self.tvariant("pm_text_big", big))))
        pol = json.loads(json.dumps(POLICY))
        pol["component_max_size"] = {}
        r = g.run_gate(self.tvariant("pm_text_gui", {"de.qm": {"Tone detail": "Tonwertdetails"}}), pol, legacy=False)
        self.assertIn("G2", failed(r))

    def test_l10n_package(self):
        import m9_promax_l10n as l10n
        if not l10n.DATA.exists():
            self.skipTest("l10n data missing")
        st, base, data = l10n.load_inputs()
        dec, _trans, log = l10n.make(st, base, data)
        p = TMP / "pm_l10n.upd"
        p.write_bytes(g.seal_upd(dec, ST.key))
        r = gate(p, legacy=True)
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual((r["reference"], r["level"]), ("promax_v1.0", "L3"))
        self.assertEqual(sorted(r["changed"]), ["BF547", "GUI/TRANS", "LUTS/PROCESS/LUTS"])
        self.assertEqual({e["lang"] for e in log}, {"de.qm", "fr.qm", "it.qm", "es.qm", "jp.qm", "zh.qm", "zh_s.qm", "ru.qm"})

    # ---- main program on the base: text slot and registered patch set
    def mvariant(self, name, edit_bf=None, data=None):
        import m9_promax_l10n as l10n
        tree = l10n.parse_wad(self.base.dec)
        if data is not None:
            tr, _log = l10n.apply_text(self.base.leaf("GUI/TRANS"), data)
            l10n.set_leaf(tree, "GUI/TRANS", tr)
        if edit_bf is not None:
            bf = bytearray(self.base.leaf("BF547"))
            edit_bf(bf)
            l10n.set_leaf(tree, "BF547", bytes(bf))
        p = TMP / f"{name}.upd"
        p.write_bytes(g.seal_upd(l10n.build_wad(tree), ST.key))
        return p

    SLOT = 0xE9BC4 - 0x20000

    def test_version_text_slot(self):
        def ed(bf):
            bf[self.SLOT:self.SLOT + 8] = b"XLAB v7\0"
        r = gate(self.mvariant("pm_slot", ed))
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual((r["reference"], r["level"], r["changed"]), ("promax_v1.0", "L3", ["BF547"]))

    def test_version_text_slot_rules(self):
        def no_nul(bf):
            bf[self.SLOT:self.SLOT + 8] = b"XLAB v77"
        def not_ascii(bf):
            bf[self.SLOT:self.SLOT + 8] = b"XL\x01B\0\0\0\0"
        def junk_after(bf):
            bf[self.SLOT:self.SLOT + 8] = b"XL\0B\0\0\0\0"
        for name, ed in (("no_nul", no_nul), ("not_ascii", not_ascii), ("junk_after", junk_after)):
            self.assertIn("G5", failed(gate(self.mvariant("pm_slot_" + name, ed))), name)

    def test_other_version_strings_stay_locked(self):
        # the EXIF "Software" copy of 1.216 is not a registered slot: no longer the base -> L4 vs stock
        def ed(bf):
            o = 0xE9315 - 0x20000
            self.assertEqual(bytes(bf[o:o + 5]), b"1.216")
            bf[o:o + 5] = b"XLAB7"
        r = gate(self.mvariant("pm_exif", ed))
        self.assertEqual(r["verdict"], "FAIL")
        self.assertEqual(r["reference"], "stock")

    def test_info_patch_set_whole_or_nothing(self):
        import m9_info_i18n as ii
        ps = ii.patches(self.base.leaf("BF547"))
        reg = POLICY["bases"][0]["bf547_patch_sets"][0]["patches"]
        self.assertEqual([(int(p["addr"], 16), p["old"], p["new"]) for p in reg],
                         [(p["addr"], p["old"].hex(), p["new"].hex()) for p in ps])
        def whole(bf):
            bf[:] = ii.apply(bytes(bf))
        r = gate(self.mvariant("pm_info", whole))
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual(r["level"], "L3")
        def part(bf):                       # strings replaced, calls not redirected
            for p in ps[6:12]:
                bf[p["addr"] - 0x20000:p["addr"] - 0x20000 + len(p["new"])] = p["new"]
        self.assertIn("G5", failed(gate(self.mvariant("pm_info_part", part))))
        def other(bf):                      # a registered call site sent somewhere else
            o = ps[0]["addr"] - 0x20000
            bf[o:o + 4] = bytes.fromhex("01e3104e")
        self.assertIn("G5", failed(gate(self.mvariant("pm_info_other", other))))

    def test_info_keys_need_the_patch(self):
        import m9_info_i18n as ii
        data = {"de.qm": {"Card": "SD-Karte"}}
        # without the patch the program has no string "Card": the key is unknown
        self.assertIn("G5", failed(gate(self.mvariant("pm_card_nopatch", None, data))))
        def whole(bf):
            bf[:] = ii.apply(bytes(bf))
        r = gate(self.mvariant("pm_card", whole, data))
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        wide = {"jp.qm": {"Shutter": "シャッター"}}   # 90 px: touches the card border
        self.assertIn("G5", failed(gate(self.mvariant("pm_card_wide", whole, wide))))

    def test_info_iso_card(self):
        import m9_info_i18n as ii
        import m9_info_iso as iso
        b0 = self.base.leaf("BF547")
        ps = iso.patches(ii.apply(b0))
        reg = [s for s in POLICY["bases"][0]["bf547_patch_sets"] if s["name"] == "INFO 页左下卡片显示 ISO"][0]["patches"]
        self.assertEqual([(int(p["addr"], 16), p["new"]) for p in reg], [(p["addr"], p["new"].hex()) for p in ps])
        for p in reg:                       # registered old bytes are the base's, not the i18n-patched ones
            o = int(p["addr"], 16) - 0x20000
            self.assertEqual(b0[o:o + len(p["old"]) // 2].hex(), p["old"])
        def both(bf):
            bf[:] = iso.apply(ii.apply(bytes(bf)))
        auto = {"de.qm": {"Auto ": "Auto"}, "ru.qm": {"Auto ": "Авто"}}
        r = gate(self.mvariant("pm_iso", both, auto))
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual(r["level"], "L3")
        # the title now reads "ISO": the key "Card" is no longer a string of the program
        self.assertIn("G5", failed(gate(self.mvariant("pm_iso_card", both, {"de.qm": {"Card": "SD-Karte"}}))))
        # "Auto " wider than the card's 82 px
        self.assertIn("G5", failed(gate(self.mvariant("pm_iso_wide", both, {"ru.qm": {"Auto ": "Автоматический"}}))))
        def no_code(bf):                    # title and call site changed, routine missing
            bf[:] = ii.apply(bytes(bf))
            for p in ps[:2]:
                bf[p["addr"] - 0x20000:p["addr"] - 0x20000 + len(p["new"])] = p["new"]
        self.assertIn("G5", failed(gate(self.mvariant("pm_iso_nocode", no_code))))
        def other_title(bf):                # i18n set applied, its title slot holds something unregistered
            bf[:] = ii.apply(bytes(bf))
            bf[iso.TITLE - 0x20000:iso.TITLE - 0x20000 + 6] = b"Film\0\0"
        self.assertIn("G5", failed(gate(self.mvariant("pm_iso_title", other_title))))
        def iso_only(bf):                   # ISO set without the i18n set: each set stands on its own
            for p in reg:
                o = int(p["addr"], 16) - 0x20000
                bf[o:o + len(p["new"]) // 2] = bytes.fromhex(p["new"])
        r = gate(self.mvariant("pm_iso_only", iso_only))
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])

    def test_info_grid_page(self):
        import m9_info_i18n as ii
        import m9_info_iso as iso
        import m9_info_grid as grid
        b0 = self.base.leaf("BF547")
        ps = grid.patches(iso.apply(ii.apply(b0)))
        reg = [s for s in POLICY["bases"][0]["bf547_patch_sets"] if s["name"] == "INFO 页格子版式"][0]["patches"]
        self.assertEqual([(int(p["addr"], 16), p["new"]) for p in reg], [(p["addr"], p["new"].hex()) for p in ps])
        o, n = grid.DRAW - 0x20000, grid.DRAW_END - grid.DRAW
        self.assertEqual((len(reg), len(reg[0]["new"]) // 2), (1, n))
        self.assertEqual(b0[o:o + n].hex(), reg[0]["old"])           # registered old bytes are the base's
        self.assertGreater(ps[0]["verified"], 300)                    # every instruction checked by the disassembler
        self.assertFalse(any(ps[0]["new"][ps[0]["used"]:]))           # the rest of the old routine is NOP
        def all3(bf):
            bf[:] = grid.apply(iso.apply(ii.apply(bytes(bf))))
        r = gate(self.mvariant("pm_grid", all3))
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual(r["level"], "L3")
        raw = bytes.fromhex(reg[0]["new"])
        def no_iso(bf):                     # calls iso_fmt, which is not there
            bf[:] = ii.apply(bytes(bf)); bf[o:o + n] = raw
        self.assertIn("G5", failed(gate(self.mvariant("pm_grid_noiso", no_iso))))
        def alone(bf):
            bf[o:o + n] = raw
        self.assertIn("G5", failed(gate(self.mvariant("pm_grid_alone", alone))))
        def one_byte(bf):
            all3(bf); bf[o + 0x40] ^= 1
        self.assertIn("G5", failed(gate(self.mvariant("pm_grid_byte", one_byte))))
        def tail(bf):                       # something in the NOP tail of the old routine
            all3(bf); bf[o + n - 2] = 0x10
        self.assertIn("G5", failed(gate(self.mvariant("pm_grid_tail", tail))))
        def test_values(bf):                # the emulator-only build with fixed values
            bf[:] = grid.apply(iso.apply(ii.apply(bytes(bf))),
                               test={"batt": 15, "free": 300, "total": 3900, "shots": "9999", "lens": "X"})
        self.assertIn("G5", failed(gate(self.mvariant("pm_grid_test", test_values))))

    def test_info_dots_page(self):
        import m9_info_i18n as ii
        import m9_info_iso as iso
        import m9_info_grid as grid
        import m9_info_dots as dots
        b0 = self.base.leaf("BF547")
        ps = dots.patches(iso.apply(ii.apply(b0)))
        reg = [s for s in POLICY["bases"][0]["bf547_patch_sets"] if s["name"] == "INFO 页点阵版式"][0]["patches"]
        self.assertEqual([(int(p["addr"], 16), p["new"]) for p in reg], [(p["addr"], p["new"].hex()) for p in ps])
        o, n = dots.START - 0x20000, dots.DRAW_END - dots.START
        self.assertEqual((len(reg), len(reg[0]["new"]) // 2), (1, n))
        self.assertEqual(b0[o:o + n].hex(), reg[0]["old"])           # registered old bytes are the base's
        self.assertGreater(ps[0]["verified"], 450)                    # every instruction checked by the disassembler
        self.assertFalse(any(ps[0]["new"][ps[0]["used"]:]))           # behind the data: NOP
        gap = ps[0]["new"][ps[0]["helpers"]:dots.DRAW - dots.START]
        self.assertFalse(any(gap))                                    # between the helpers and the entry: NOP
        self.assertEqual(b0[dots.SLOT - 0x20000:dots.SLOT - 0x20000 + 4], dots.DRAW.to_bytes(4, "little"))  # entry stays
        def all3(bf):
            bf[:] = dots.apply(iso.apply(ii.apply(bytes(bf))))
        r = gate(self.mvariant("pm_dots", all3))
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual(r["level"], "L3")
        raw = bytes.fromhex(reg[0]["new"])
        def no_iso(bf):                     # calls iso_fmt, which is not there
            bf[:] = ii.apply(bytes(bf)); bf[o:o + n] = raw
        self.assertIn("G5", failed(gate(self.mvariant("pm_dots_noiso", no_iso))))
        def alone(bf):
            bf[o:o + n] = raw
        self.assertIn("G5", failed(gate(self.mvariant("pm_dots_alone", alone))))
        def one_byte(bf):
            all3(bf); bf[o + 0x40] ^= 1
        self.assertIn("G5", failed(gate(self.mvariant("pm_dots_byte", one_byte))))
        def in_gap(bf):                     # something in the NOP gap in front of the entry
            all3(bf); bf[dots.DRAW - 0x20000 - 2] = 0x10
        self.assertIn("G5", failed(gate(self.mvariant("pm_dots_gap", in_gap))))
        def tail(bf):                       # something in the NOP tail
            all3(bf); bf[o + n - 2] = 0x10
        self.assertIn("G5", failed(gate(self.mvariant("pm_dots_tail", tail))))
        def digits(bf):                     # the dot digit table right behind the range is not part of the set
            all3(bf); bf[dots.DOTD - 0x20000 + 4] ^= 1
        self.assertIn("G5", failed(gate(self.mvariant("pm_dots_digits", digits))))
        def three_rows(bf):                 # the other layout is not registered
            bf[:] = dots.apply(iso.apply(ii.apply(bytes(bf))), "3")
        self.assertIn("G5", failed(gate(self.mvariant("pm_dots_3", three_rows))))
        def test_values(bf):                # the emulator-only build with fixed values and the exposure indicator
            bf[:] = dots.apply(iso.apply(ii.apply(bytes(bf))), "4",
                               {"batt": 15, "free": 300, "total": 3900, "shots": "38", "lens": "X", "meter": 0})
        self.assertIn("G5", failed(gate(self.mvariant("pm_dots_test", test_values))))
        def grid_still(bf):                 # the grid layout (v9) still stands on its own
            bf[:] = grid.apply(iso.apply(ii.apply(bytes(bf))))
        r = gate(self.mvariant("pm_dots_grid", grid_still))
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])

    def test_info_dots_auto(self):
        import m9_info_i18n as ii
        import m9_info_iso as iso
        import m9_info_dots as dots
        b0 = self.base.leaf("BF547")
        ps = dots.patches(iso.apply(ii.apply(b0)), "4a")
        sets = {s["name"]: s["patches"] for s in POLICY["bases"][0]["bf547_patch_sets"]}
        reg, v10 = sets["INFO 页点阵版式（Auto 点阵）"], sets["INFO 页点阵版式"]
        self.assertEqual([(int(p["addr"], 16), p["new"]) for p in reg], [(p["addr"], p["new"].hex()) for p in ps])
        o, n = dots.START - 0x20000, dots.DRAW_END - dots.START
        self.assertEqual((len(reg), len(reg[0]["new"]) // 2), (1, n))
        self.assertEqual(reg[0]["old"], v10[0]["old"])               # same range, same base bytes as the v10 set
        self.assertNotEqual(reg[0]["new"], v10[0]["new"])
        self.assertGreater(ps[0]["verified"], 450)
        self.assertFalse(any(ps[0]["new"][ps[0]["used"]:]))
        self.assertFalse(any(ps[0]["new"][ps[0]["helpers"]:dots.DRAW - dots.START]))
        self.assertIn(b"Auto\0", ps[0]["new"])
        def all3(bf):
            bf[:] = dots.apply(iso.apply(ii.apply(bytes(bf))), "4a")
        r = gate(self.mvariant("pm_dotsa", all3))
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual(r["level"], "L3")
        raw = bytes.fromhex(reg[0]["new"])
        def no_iso(bf):
            bf[:] = ii.apply(bytes(bf)); bf[o:o + n] = raw
        self.assertIn("G5", failed(gate(self.mvariant("pm_dotsa_noiso", no_iso))))
        def one_byte(bf):
            all3(bf); bf[o + 0x40] ^= 1
        self.assertIn("G5", failed(gate(self.mvariant("pm_dotsa_byte", one_byte))))
        def mixed(bf):                      # first half of one set, second half of the other
            all3(bf); bf[o:o + n // 2] = bytes.fromhex(v10[0]["new"])[:n // 2]
        self.assertIn("G5", failed(gate(self.mvariant("pm_dotsa_mixed", mixed))))
        def test_values(bf):
            bf[:] = dots.apply(iso.apply(ii.apply(bytes(bf))), "4a",
                               {"batt": 15, "free": 300, "total": 3900, "shots": "38", "lens": "X", "iso": "Auto"})
        self.assertIn("G5", failed(gate(self.mvariant("pm_dotsa_test", test_values))))

    def test_info_meter(self):
        """XLAB 12: the exposure indicator (dots variant 4m + m9_info_meter) is one registered set of four patches"""
        import m9_info_i18n as ii
        import m9_info_iso as iso
        import m9_info_dots as dots
        import m9_info_meter as meter
        b0 = self.base.leaf("BF547")
        ps = dots.patches(iso.apply(ii.apply(b0)), "4m")
        sets = {s["name"]: s for s in POLICY["bases"][0]["bf547_patch_sets"]}
        reg, v11 = sets["INFO 页曝光指示"]["patches"], sets["INFO 页点阵版式（Auto 点阵）"]["patches"]
        self.assertEqual(sets["INFO 页曝光指示"]["requires"], ["INFO 页标题跟随语言", "INFO 页左下卡片显示 ISO"])
        self.assertEqual([(int(p["addr"], 16), p["new"]) for p in reg], [(p["addr"], p["new"].hex()) for p in ps])
        self.assertEqual([p["addr"] for p in ps], [dots.START, meter.R1, meter.R2, meter.SLOT])
        for p in reg:                                                # old = the registered base itself
            o = int(p["addr"], 16) - 0x20000
            self.assertEqual(p["old"], b0[o:o + len(p["new"]) // 2].hex())
        self.assertEqual(reg[0]["old"], v11[0]["old"])
        self.assertNotEqual(reg[0]["new"], v11[0]["new"])
        # the regions: behind iso_fmt and inside its area; the stock dead code behind Pro Max's fp_erase
        self.assertGreaterEqual(meter.R1, iso.ORG + len(iso.code().assemble()))
        self.assertLessEqual(meter.R1 + len(ps[1]["new"]), meter.R1_END)
        self.assertLessEqual(meter.R2 + len(ps[2]["new"]), meter.R2_END)
        self.assertEqual(b0[meter.R2 - 0x20000:meter.R2_END - 0x20000],
                         ST.leaf("BF547")[meter.R2 - 0x20000:meter.R2_END - 0x20000])
        self.assertFalse(any(ps[1]["new"][-16:]))                    # the four variables start as zero
        self.assertGreater(ps[1]["verified"] + ps[2]["verified"], 200)
        # the slot: Pro Max's event method -> hook, which lies in region 1
        a1, a2 = meter.code()
        self.assertEqual(ps[3]["old"], (0x27340).to_bytes(4, "little"))
        self.assertEqual(int.from_bytes(ps[3]["new"], "little"), a1.labels["hook"])
        self.assertEqual(a2.labels["meter_full"], meter.METER_FULL)
        # every CALL / JUMP.L that leaves the two regions goes to a known routine of the base
        known = {meter.STOCK_EVENT, meter.ACQ_IOCTL, meter.POST, meter.DELAY, meter.NOW, meter.VISIBLE, dots.FILLR}
        inside = lambda t: meter.R1 <= t < meter.R1 + len(ps[1]["new"]) or meter.R2 <= t < meter.R2 + len(ps[2]["new"])
        import struct as _s
        for p in ps[1:3]:
            body, pc = p["new"], 0
            end = len(body) - (16 if p is ps[1] else 24)            # code only: not the variables / the symbols
            while pc < end:
                w0 = _s.unpack_from("<H", body, pc)[0]
                long = (w0 & 0xC000) == 0xC000 and (w0 & 0xF000) != 0xF000 or (w0 & 0xF000) == 0xE000
                if w0 & 0xFF00 in (0xE200, 0xE300):
                    off = ((w0 & 0xFF) << 16) | _s.unpack_from("<H", body, pc + 2)[0]
                    t = p["addr"] + pc + (off - (1 << 24) if off & 0x800000 else off) * 2
                    self.assertTrue(inside(t) or t in known, f"{p['addr'] + pc:#x} -> {t:#x}")
                pc += 4 if long else 2
        def all4(bf):
            bf[:] = dots.apply(iso.apply(ii.apply(bytes(bf))), "4m")
        r = gate(self.mvariant("pm_meter", all4))
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual(r["level"], "L3")
        def no_hook(bf):                    # the code without the event method slot: not a registered state
            all4(bf); bf[meter.SLOT - 0x20000:meter.SLOT - 0x20000 + 4] = (0x27340).to_bytes(4, "little")
        self.assertIn("G5", failed(gate(self.mvariant("pm_meter_nohook", no_hook))))
        def hook_only(bf):                  # the slot pointing at code that is not there
            bf[:] = dots.apply(iso.apply(ii.apply(bytes(bf))), "4a")
            bf[meter.SLOT - 0x20000:meter.SLOT - 0x20000 + 4] = ps[3]["new"]
        self.assertIn("G5", failed(gate(self.mvariant("pm_meter_hookonly", hook_only))))
        def one_byte(bf):                   # a changed threshold
            all4(bf); bf[meter.R2 - 0x20000 + 0x90] ^= 1
        self.assertIn("G5", failed(gate(self.mvariant("pm_meter_byte", one_byte))))
        def page_only(bf):                  # the page calling meter_full without the code behind it
            bf[:] = dots.apply(iso.apply(ii.apply(bytes(bf))), "4a")
            o, n = dots.START - 0x20000, dots.DRAW_END - dots.START
            bf[o:o + n] = ps[0]["new"]
        self.assertIn("G5", failed(gate(self.mvariant("pm_meter_pageonly", page_only))))
        def v11_page(bf):                   # the XLAB 11 page with the meter code and hook in place. The gate lets a
            all4(bf); o, n = dots.START - 0x20000, dots.DRAW_END - dots.START   # complete set take over a range of
            bf[o:o + n] = bytes.fromhex(v11[0]["new"])                          # another, so this passes: the code
        r = gate(self.mvariant("pm_meter_mixed", v11_page))                     # is there but nothing calls it and
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])   # no tick is ever posted
        def test_values(bf):                # the emulator-only build with fixed values
            bf[:] = dots.apply(iso.apply(ii.apply(bytes(bf))), "4m",
                               {"batt": 15, "free": 300, "total": 3900, "shots": "38", "lens": "X", "shutter": "M 1/250s"})
        self.assertIn("G5", failed(gate(self.mvariant("pm_meter_test", test_values))))
        def v11_still(bf):                  # XLAB 11 still stands on its own
            bf[:] = dots.apply(iso.apply(ii.apply(bytes(bf))), "4a")
        r = gate(self.mvariant("pm_meter_v11", v11_still))
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])

    def test_menu_order(self):
        """XLAB 13: the main menu in five groups is a registered re-ordering of whole table entries"""
        import struct as _s
        import m9_info_i18n as ii
        import m9_info_iso as iso
        import m9_info_dots as dots
        import m9_menu_order as mo
        b0 = self.base.leaf("BF547")
        ps = mo.patches(b0)
        reg = {s["name"]: s for s in POLICY["bases"][0]["bf547_patch_sets"]}["主菜单分组重排"]
        self.assertEqual([(int(p["addr"], 16), p["old"], p["new"]) for p in reg["patches"]],
                         [(p["addr"], p["old"].hex(), p["new"].hex()) for p in ps])
        old, new = ps[0]["old"], ps[0]["new"]
        recs = lambda t: [t[i:i + mo.REC] for i in range(0, len(t), mo.REC)]
        self.assertEqual(len(new), mo.N * mo.REC)
        self.assertEqual(sorted(recs(old)), sorted(recs(new)))          # the same entries, nothing altered
        self.assertEqual(len(set(recs(old))), mo.N)                     # and no two alike, so the order is well defined
        o = mo.TABLE - 0x20000
        self.assertEqual(b0[o + len(old):o + len(old) + 32], bytes(8) + _s.pack("<I", 1) + bytes(20))   # the terminator
        ne = mo.entries(b0, new)
        ids = [f[1] for _k, _r, f in ne]
        for sid in mo.BY_ID:                                            # what Leica's loops look for: among the first 31
            self.assertTrue(all(i < mo.LOOKED_AT for i, x in enumerate(ids) if x == sid), hex(sid))
            self.assertIn(sid, ids)
        self.assertEqual(ids.index(0x1021), 30)                         # format card: the last one they reach
        opts = [f[5] for _k, _r, f in ne]
        self.assertEqual([opts.index(x) for x in mo.BY_OPTIONS], [10, 11])
        vis = mo.visible(ne)
        self.assertEqual(len(vis), 33)
        self.assertEqual(sorted(vis), sorted(mo.visible(mo.entries(b0))))
        self.assertEqual(vis[:7], ["Color saturation", "Contrast", "Sharpening", "WB shift", "AWB fine-tune",
                                   "Tone detail", "High ISO NR"])
        self.assertEqual(vis[28:], ["Format SD card", "Sensor cleaning", "Pixel mapping", "Reset", "Firmware"])
        pos = mo.positions(b0)
        self.assertEqual((pos["Contrast"], pos["Language"], pos["Pixel mapping"], pos["Firmware"]), (1, 26, 30, 32))
        def full(bf):
            bf[:] = mo.apply(dots.apply(iso.apply(ii.apply(bytes(bf))), "4m"))
        r = gate(self.mvariant("pm_menu", full))
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual(r["level"], "L3")
        def menu_only(bf):                  # independent of the INFO page sets
            bf[:] = mo.apply(bytes(bf))
        r = gate(self.mvariant("pm_menu_only", menu_only))
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        def other_order(bf):                # another permutation is not the registered one
            menu_only(bf); a, b = o + 3 * mo.REC, o + 4 * mo.REC
            bf[a:a + mo.REC], bf[b:b + mo.REC] = bytes(bf[b:b + mo.REC]), bytes(bf[a:a + mo.REC])
        self.assertIn("G5", failed(gate(self.mvariant("pm_menu_other", other_order))))
        def one_byte(bf):                   # an entry altered (the visibility mask of one item)
            menu_only(bf); bf[o + 5 * mo.REC + 12] ^= 4
        self.assertIn("G5", failed(gate(self.mvariant("pm_menu_byte", one_byte))))
        def half(bf):                       # only the first group moved
            new_b = bytearray(bytes(bf)[o:o + len(old)]); new_b[:8 * mo.REC] = new[:8 * mo.REC]
            bf[o:o + len(old)] = new_b
        self.assertIn("G5", failed(gate(self.mvariant("pm_menu_half", half))))
        def terminator(bf):                 # the end of the table touched
            menu_only(bf); bf[o + len(old) + 8] = 0
        self.assertIn("G5", failed(gate(self.mvariant("pm_menu_end", terminator))))

    def test_wb_shift_only_in_chinese_tables(self):
        r = gate(self.mvariant("pm_wbshift", None, {"de.qm": {"WB shift": "WB-Verschiebung"}}))
        self.assertIn("G5", failed(r))

    def test_flashed_film_v1_still_accepted(self):
        p = LAB / "output" / "m9_v1216_promax_film_v1.upd"
        if not p.exists():
            self.skipTest("film v1 package not present")
        r = gate(p)
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])

    def test_protected_slot_on_base(self):
        def ed(d):
            o = self.off("LUTS/PROCESS/LUTS") + 0xCF8 + 2 * 2048 + 1000
            d[o] = min(255, d[o] + 1)
        self.assertIn("G5", failed(gate(self.bvariant("pm_protected", ed))))

    def test_base_bf561_changed(self):
        def ed(d):
            d[self.off("BF561/bf0") + 0x100] ^= 1
        self.assertIn("G4", failed(gate(self.bvariant("pm_bf561", ed))))

    def test_base_lens_changed(self):
        def ed(d):
            d[self.off("LUTS/PROCESS/LENS") + 0x500] ^= 1
        self.assertIn("G4", failed(gate(self.bvariant("pm_lens", ed))))

    def test_base_bf547_changed_falls_back_to_stock(self):
        def ed(d):
            d[self.off("BF547") + 0x7400] ^= 1
        r = gate(self.bvariant("pm_bf547", ed))
        self.assertEqual(r["reference"], "stock")
        self.assertEqual(r["verdict"], "FAIL")
        self.assertIn("G4", failed(r))

    def test_base_file_must_match_policy(self):
        pol = json.loads(json.dumps(POLICY))
        pol["bases"][0]["sha256"] = "0" * 64
        r = g.run_gate(self.base.path, pol, legacy=False)
        self.assertEqual(r["reference"], "stock")
        self.assertEqual(r["verdict"], "FAIL")

    def test_card_prep_writes_base(self):
        d = Path(tempfile.mkdtemp(prefix="m9card_"))
        (d / "card").mkdir()
        old_log, cp.LOG = cp.LOG, d / "log.jsonl"
        try:
            e = cp.prep_upd(self.base.path, d / "card", test_dir=True)
        finally:
            cp.LOG = old_log
        self.assertEqual(e["readback"], "OK")
        self.assertEqual(cp.sha256_file(d / "card" / cp.CARD_NAME), self.info["sha256"])


class GateBase12(unittest.TestCase):
    """XLAB 14 on Pro Max v1.2: no film looks, Pro Max's own INFO cards off, XLAB's INFO page and menu groups."""

    @classmethod
    def setUpClass(cls):
        cls.info = next(b for b in POLICY["bases"] if b["id"] == "promax_v1.2")
        cls.base = g.Base(cls.info, ST.key)
        cls.sets = {s["name"]: s for s in cls.info["bf547_patch_sets"]}

    def setUp(self):
        import m9_base12 as mb
        mb.configure()
        self.addCleanup(mb.restore)

    def mvariant(self, name, edit_bf=None, data=None):
        import m9_promax_l10n as l10n
        tree = l10n.parse_wad(self.base.dec)
        if data is not None:
            l10n.set_leaf(tree, "GUI/TRANS", l10n.apply_text(self.base.leaf("GUI/TRANS"), data)[0])
        if edit_bf is not None:
            bf = bytearray(self.base.leaf("BF547"))
            edit_bf(bf)
            l10n.set_leaf(tree, "BF547", bytes(bf))
        p = TMP / f"{name}.upd"
        p.write_bytes(g.seal_upd(l10n.build_wad(tree), ST.key))
        return p

    def stages(self):
        import m9_base12 as mb
        import m9_info_dots as dots
        import m9_info_i18n as ii
        import m9_info_iso as iso
        import m9_menu_order as mo
        b0 = self.base.leaf("BF547")
        b1 = mb.apply_info_off(b0)
        b2 = ii.apply(b1)
        b3 = iso.apply(b2)
        b4 = dots.apply(b3, "4m")
        return b0, b1, b2, b3, b4, mo.apply(b4)

    def test_base_itself_passes(self):
        r = gate(Path(self.base.path))
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual(r["reference"], "promax_v1.2")

    def test_v12_checks_and_layout(self):
        import m9_base12 as mb
        b0 = self.base.leaf("BF547")
        mb.check(b0)
        lay = mb.layout()
        self.assertEqual(lay["iso_fmt"][0], mb.CODE_ORG)
        self.assertLessEqual(lay["iso_fmt"][1], lay["meter region 1"][0])       # no overlap
        self.assertLessEqual(lay["meter region 1"][1], mb.OLD_INFO_END)        # inside the dead routine
        self.assertGreaterEqual(lay["iso_fmt"][0], mb.OLD_INFO)
        # the custom INFO entry points are reachable only through the three slots XLAB puts back
        b1 = mb.apply_info_off(b0)
        for slot, now, orig, _w in mb.INFO_SLOTS:
            self.assertEqual(struct.unpack_from("<I", b1, slot - 0x20000)[0], orig)
            self.assertEqual(mb.word_refs(b1, now, now + 2), [])

    def test_registered_sets_are_what_the_scripts_make(self):
        b0, b1, b2, b3, b4, b5 = self.stages()
        order = ["INFO 页：关掉 Pro Max v1.2 自带的 INFO 自定义", "INFO 页标题跟随语言", "INFO 页左下卡片显示 ISO",
                 "INFO 页曝光指示", "主菜单分组重排"]
        self.assertEqual(list(self.sets), order)
        for name, (a, b) in zip(order, [(b0, b1), (b1, b2), (b2, b3), (b3, b4), (b4, b5)]):
            for p in self.sets[name]["patches"]:
                o, n = int(p["addr"], 16) - 0x20000, len(p["new"]) // 2
                self.assertEqual(b[o:o + n].hex(), p["new"], (name, p["addr"]))
                self.assertEqual(b0[o:o + n].hex(), p["old"], (name, p["addr"]))
        r = gate(self.mvariant("pm12_all", lambda bf: bf.__setitem__(slice(None), b5)))
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual((r["reference"], r["level"], r["changed"]), ("promax_v1.2", "L3", ["BF547"]))

    def test_info_page_needs_custom_info_off(self):
        # XLAB's INFO page replaces ifit / iwrap; without the three slots back, Pro Max's card code would call them
        b0, b1, b2, b3, b4, b5 = self.stages()
        def no_off(bf):
            bf[:] = b5
            for slot, now, _orig, _w in __import__("m9_base12").INFO_SLOTS:
                bf[slot - 0x20000:slot - 0x20000 + 4] = struct.pack("<I", now)
        self.assertIn("G5", failed(gate(self.mvariant("pm12_no_off", no_off))))

    def test_menu_order_v12(self):
        import m9_menu_order as mo
        b0, *_rest, b4, b5 = self.stages()
        o = mo.TABLE - 0x20000
        old, new = b4[o:o + mo.N * mo.REC], b5[o:o + mo.N * mo.REC]
        recs = lambda t: [t[i:i + mo.REC] for i in range(0, len(t), mo.REC)]
        term = b0[o + mo.N * mo.REC:o + (mo.N + 1) * mo.REC]
        self.assertEqual(recs(new)[-1], term)                                    # Custom INFO -> terminator copy
        kept = [r for r in recs(old) if struct.unpack_from("<I", r, 4)[0] != 0x10F7]
        self.assertEqual(sorted(recs(new)[:-1]), sorted(kept))                   # the others, unaltered
        ne = mo.entries(b0, new, mo.N - 1)
        ids = [f[1] for _k, _r, f in ne]
        self.assertNotIn(0x10F7, ids)
        for sid in mo.BY_ID:
            self.assertTrue(all(i < mo.LOOKED_AT for i, x in enumerate(ids) if x == sid), hex(sid))
        self.assertEqual(ids.index(0x1021), 24)                                  # format card
        vis = mo.visible(ne)
        self.assertEqual(len(vis), 34)
        self.assertEqual(vis[14:22], ["Lens detection", "DNG setup", "JPEG quality+", "Color managem.", "Folder managem.",
                                      "Auto review", "Histogram", "Monitor brightness"])
        self.assertEqual(vis[22:27], ["Format SD card", "Sensor cleaning", "Pixel mapping", "Reset", "Firmware"])
        self.assertEqual(vis[27:], ["Save user profile", "Auto power off", "Acoustic signal", "Date", "Time",
                                    "Language", "USB connection"])

    def test_xlab14_package(self):
        import m9_promax_l10n as l10n
        st, base, data = l10n.load_inputs(LAB / "l10n" / "promax12_l10n.json")
        self.assertEqual(base.id, "promax_v1.2")
        dec, trans, _log = l10n.make(st, base, data)
        p = TMP / "pm12_xlab14.upd"
        p.write_bytes(g.seal_upd(dec, ST.key))
        r = gate(p, legacy=True)
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual((r["reference"], r["level"]), ("promax_v1.2", "L3"))
        self.assertEqual(sorted(r["changed"]), ["BF547", "GUI/TRANS"])          # colour data as Pro Max v1.2 has it
        for lang in tt.parse_trans(trans)["languages"]:
            for pr in lang.get("pairs", []):
                self.assertNotRegex(pr["dst"], "Portra|Ektar|Velvia|胶片|底片", (lang["name"], pr["src"]))

    def test_xlab13_unchanged(self):
        import hashlib
        import m9_base12 as mb
        import m9_promax_l10n as l10n
        mb.restore()                        # XLAB 13 is built on v1.0, with the scripts' v1.0 layout
        st, base, data = l10n.load_inputs()
        dec, _t, _l = l10n.make(st, base, data)
        self.assertEqual(hashlib.sha256(g.seal_upd(dec, ST.key)).hexdigest()[:8], "2370315e")


class GateBase13(unittest.TestCase):
    """XLAB 15 on Pro Max v1.3: the same XLAB patches as XLAB 14, meter part 2 moved into the scheme-24 room,
    upstream's sub-pages kept, upstream's INFO layout row dropped."""

    OFF = "INFO 页：关掉 Pro Max v1.3 自带的 INFO 页布局"

    @classmethod
    def setUpClass(cls):
        cls.info = next(b for b in POLICY["bases"] if b["id"] == "promax_v1.3")
        cls.base = g.Base(cls.info, ST.key)
        cls.sets = {s["name"]: s for s in cls.info["bf547_patch_sets"]}

    def setUp(self):
        import m9_base12 as mb
        mb.configure("v1.3")
        self.addCleanup(mb.restore)

    def stages(self):
        import m9_base12 as mb
        import m9_info_dots as dots
        import m9_info_i18n as ii
        import m9_info_iso as iso
        import m9_menu_order as mo
        b0 = self.base.leaf("BF547")
        b1 = mb.apply_info_off(b0)
        b2 = ii.apply(b1)
        b3 = iso.apply(b2)
        b4 = dots.apply(b3, "4m")
        return b0, b1, b2, b3, b4, mo.apply(b4)

    def stages16(self):
        import m9_about
        import m9_menu_tabs as mt
        b0, _b1, _b2, _b3, b4, _b5 = self.stages()
        b6 = mt.apply(b4)
        return b0, b4, b6, m9_about.apply(b6)

    V17 = "XLAB 17：页图标、关于页、白平衡列表、INFO 图标"

    def stage17(self):
        import m9_v17
        b0, _b4, _b6, b7 = self.stages16()
        return b0, b7, m9_v17.apply(b7, "17")

    V18 = "XLAB 18：白平衡列表改成日光、白炽灯在前，去掉 3100 K"

    def stage18(self):
        import m9_v17
        b0, b7, b8 = self.stage17()
        return b0, b7, b8, m9_v17.apply(b7, "18", m9_v17.WB_ORDER18)

    V19 = "XLAB 19：关于页加二维码"
    QR19 = "https://xlabfilm.com/support/leica-m9"

    def stage19(self):
        import m9_v17
        b0, b7, _b8, b9 = self.stage18()
        return b0, b7, b9, m9_v17.apply(b7, "19", m9_v17.WB_ORDER18, self.QR19)

    def test_base_itself_passes(self):
        r = gate(Path(self.base.path), legacy=True)
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual(r["reference"], "promax_v1.3")

    def test_smoothed_font_reader(self):
        # v1.3 keeps the alpha-map offset in the 3 bytes after the 1-byte advance, and empties unused Chinese glyphs
        f12 = g._font_map(g.Base(next(b for b in POLICY["bases"] if b["id"] == "promax_v1.2"), ST.key).leaf("GUI/FONT1"))
        f13 = g._font_map(self.base.leaf("GUI/FONT1"))
        for ch in "AZaz09 中设":
            self.assertEqual(f13[ord(ch)], f12[ord(ch)], ch)
        self.assertIn(ord("\u9810"), f12)          # 預: drawn in v1.2
        self.assertNotIn(ord("\u9810"), f13)       # empty in v1.3, so the gate calls it missing
        self.assertNotIn(ord("\u3001"), f13)       # the 1x1 blank placeholder, as in every font: draws nothing
        self.assertIn(ord(" "), f13)
        self.assertNotIn(ord("\u3002"), g._font_map(self.base.leaf("GUI/FONT2")))   # 。 is a 1x1 blank in FONT2

    def test_v13_layout(self):
        import m9_base12 as mb
        b0, *_r, b5 = self.stages()
        mb.check(b0)
        lay = mb.layout()
        self.assertEqual(lay["iso_fmt"], (0x27608, 0x27690))
        self.assertEqual(lay["meter region 1"], (0x27690, 0x27804))
        self.assertEqual(lay["meter region 2"], (0x27804, 0x2794A))
        self.assertLessEqual(lay["meter region 2"][1], mb.OLD_INFO_END)
        o, e = 0x4A8B0 - 0x20000, 0x4A9AA - 0x20000                             # upstream step 49 code there
        self.assertEqual(b5[o:e], b0[o:e])

    def test_registered_sets_are_what_the_scripts_make(self):
        b0, b1, b2, b3, b4, b5 = self.stages()
        _b0, _b4, b6, b7 = self.stages16()
        order = [self.OFF, "INFO 页标题跟随语言", "INFO 页左下卡片显示 ISO", "INFO 页曝光指示", "主菜单分组重排",
                 "菜单分类页", "XLAB FILM 关于页", self.V17, self.V18, self.V19, self.V20]
        # after them the editions of XLAB 20 (test_xlab20_editions), each in the stead of XLAB 20's set
        self.assertEqual(list(self.sets)[:len(order)], order)
        self.assertTrue(all(x.get("alternative_to") == self.V20 for x in list(self.sets.values())[len(order):]))
        b8, b9 = self.stage18()[2:]
        b10 = self.stage19()[3]
        b11 = self.stage20()[2]
        for name, (a, b) in zip(order, [(b0, b1), (b1, b2), (b2, b3), (b3, b4), (b4, b5), (b4, b6), (b6, b7), (b7, b8), (b8, b9),
                                        (b9, b10), (b10, b11)]):
            for p in self.sets[name]["patches"]:
                o, n = int(p["addr"], 16) - 0x20000, len(p["new"]) // 2
                self.assertEqual(b[o:o + n].hex(), p["new"], (name, p["addr"]))
                self.assertEqual(b0[o:o + n].hex(), p["old"], (name, p["addr"]))
            self.assertNotEqual(a, b, name)

    def test_menu_order_v13(self):
        import m9_menu_order as mo
        b0, *_rest, b4, b5 = self.stages()
        o = mo.TABLE - 0x20000
        old, new = b4[o:o + mo.N * mo.REC], b5[o:o + mo.N * mo.REC]
        recs = lambda t: [t[i:i + mo.REC] for i in range(0, len(t), mo.REC)]
        self.assertEqual(recs(new)[-1], b0[o + mo.N * mo.REC:o + (mo.N + 1) * mo.REC])   # INFO layout -> terminator copy
        kept = [r for r in recs(old) if struct.unpack_from("<I", r, 4)[0] != 0x10F7]
        self.assertEqual(sorted(recs(new)[:-1]), sorted(kept))
        ids = [f[1] for _k, _r, f in mo.entries(b0, new, mo.N - 1)]
        self.assertNotIn(0x10F7, ids)
        for sid in mo.BY_ID:
            self.assertTrue(all(i < mo.LOOKED_AT for i, x in enumerate(ids) if x == sid), hex(sid))
        self.assertEqual(ids.index(0x1021), 21)                                  # format card
        vis = mo.visible(mo.entries(b0, new, mo.N - 1))
        self.assertEqual(len(vis), 31)
        self.assertEqual(vis[:5], ["Color saturation", "Contrast", "Sharpening", "Image quality", "Film simulation"])
        self.assertEqual(vis[19:24], ["Format SD card", "Sensor cleaning", "Pixel mapping", "Reset", "Firmware"])

    def test_xlab15_package(self):
        import m9_promax_l10n as l10n
        st, base, data = l10n.load_inputs(LAB / "l10n" / "promax13_l10n.json")
        self.assertEqual(base.id, "promax_v1.3")
        dec, trans, _log = l10n.make(st, base, data)
        p = TMP / "pm13_xlab15.upd"
        p.write_bytes(g.seal_upd(dec, ST.key))
        r = gate(p, legacy=True)
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual((r["reference"], r["level"]), ("promax_v1.3", "L3"))
        self.assertEqual(sorted(r["changed"]), ["BF547", "GUI/TRANS"])          # colour data and fonts as v1.3 has them
        self.assertEqual(r["sha256"][:8], "e3d98652")                           # the package that is in the camera

    # ---- XLAB 16: MENU in category pages, XLAB FILM about page ----
    def test_tabs_table(self):
        import m9_menu_tabs as mt
        b0, b4, b6, _b7 = self.stages16()
        o = mt.MAIN - 0x20000
        size = mt.MAIN_SLOTS * mt.REC
        recs = lambda t: [t[i:i + mt.REC] for i in range(0, len(t), mt.REC)]
        old = recs(b0[o:o + mt.MAIN_N * mt.REC]) + recs(b0[mt.PICT - 0x20000:mt.PICT - 0x20000 + mt.PICT_N * mt.REC])
        new = recs(b6[o:o + size])
        term = b0[o + mt.MAIN_N * mt.REC:o + (mt.MAIN_N + 1) * mt.REC]
        n = next(i for i, r in enumerate(new) if r == term)
        self.assertEqual(n, 36)
        self.assertTrue(all(r == term for r in new[n:]))
        dropped = {0x10FB, 0x10FC, 0x10F7}                                       # film / picture sub-page rows, INFO layout
        kept = [r for r in old if struct.unpack_from("<I", r, 4)[0] not in dropped]
        self.assertEqual(sorted(new[:n]), sorted(kept))                          # entries moved, not one byte of one changed
        ids = [struct.unpack_from("<I", r, 4)[0] for r in new[:n]]
        for sid in mt.BY_ID:                                                     # Leica's loops look at the first 31 only
            self.assertTrue(all(i < mt.LOOKED_AT for i, x in enumerate(ids) if x == sid), hex(sid))
        pg = mt.pages(b0)
        self.assertEqual([t for t, _r in pg], ["Color", "Image quality", "Film simulation", "Exposure", "Shooting",
                                               "Display & card", "Camera", "Service"])
        self.assertEqual(pg[7][1], ["Sensor cleaning", "Pixel mapping", "Reset", "Firmware"])
        self.assertEqual(pg[2][1], ["Film look", "Grain effect", "Date print"])
        self.assertTrue(all(len(r) <= mt.ROWS_MAX for _t, r in pg))
        self.assertEqual(sum(len(r) for _t, r in pg), 34 + 5 - 3 - 2 + 3)        # every row once (two rows have a twin)
        f = mt.FILM - 0x20000
        self.assertEqual(b6[f:f + mt.FILM_N * mt.REC], b0[f:f + mt.FILM_N * mt.REC])
        self.assertEqual(struct.unpack_from("<I", b6, mt.FM_MODE - 0x20000)[0], 1)
        # the film rows follow this entry in the snapshot profile: the Firmware row, shown in the same profiles
        ref = struct.unpack_from("<8I", b6, mt.MASK_REF - 0x20000)
        self.assertEqual((ref[1], ref[2], ref[3]), (0x10F2, 0, 6))
        self.assertTrue(mt.MAIN <= mt.MASK_REF < mt.MAIN + n * mt.REC)
        self.assertIn(struct.pack("<H", mt.MASK_REF & 0xFFFF), b6[0x2794C - 0x20000:0x279E2 - 0x20000])

    def test_tabs_and_about_need_info_off(self):
        import m9_about
        import m9_menu_tabs as mt
        b0, b4, b6, _b7 = self.stages16()
        with self.assertRaises(AssertionError):                                  # their room is still Pro Max's live code
            mt.apply(b0)
        with self.assertRaises(AssertionError):
            m9_about.apply(b0)
        # the new code lies only where the registered sets say, and nowhere in upstream's step 49 code
        o, e = 0x4A8B0 - 0x20000, 0x4A9AA - 0x20000
        self.assertEqual(b6[o:e], b0[o:e])
        for lo, hi in mt.REGIONS:
            self.assertEqual(mt._refs(b4, lo, hi) and [a for a, _t in mt._refs(b4, lo, hi) if not any(l <= a < h for l, h in mt.REGIONS)
                                                      and a not in (0xD6454, 0xFCD08, 0xA70DC, 0xA70E4, 0xA7106)], [], hex(lo))

    def test_about_page(self):
        import m9_about as ab
        b0, _b4, b6, b7 = self.stages16()
        blk = b7[ab.STR - 0x20000:ab.STR_END - 0x20000]
        self.assertEqual(blk.split(b"\0")[:7], [b"About", b"Free, open source, unofficial", b"Author",
                                                 "Leica M9 \u00b7 XLAB Version".encode(), b"XLAB FILM", b"Website", b"xlabfilm.com"])
        self.assertNotIn(b"github.com/LiJianle", b7)
        self.assertNotIn("布乐松".encode(), blk)
        rows = [struct.unpack_from("<IIhhI", b7, ab.LINES - 0x20000 + i * 16) for i in range(ab.N_LINES)]
        for ptr, _c, x, y, font in rows:
            self.assertTrue(ab.STR <= ptr < ab.STR_END or ptr == ab.T_BACK)
            self.assertEqual(font, 3)
            self.assertTrue(-320 < x < 320 and 0 <= y <= 240 - 20)
        cards = struct.unpack_from("<6H", b7, ab.CARDS - 0x20000)
        self.assertTrue(all(y + h <= 236 for y, h in zip(cards[::2], cards[1::2])))
        self.assertTrue(all(cards[i] + cards[i + 1] < cards[i + 2] for i in (0, 2)))      # cards do not overlap
        w, h, data = ab.wordmark()
        self.assertEqual((w, h, len(data)), (132, 12, 396))
        self.assertLessEqual(ab.LOGO_X + w, 316)
        self.assertLess(ab.LOGO_Y + h, rows[2][3])                                        # the wordmark ends above the title line
        self.assertIn(data, b7[ab.KEYH - 0x20000:ab.KEYH_END - 0x20000])
        f1 = g._font_map(self.base.leaf("GUI/FONT1"))
        for text in (ab.TITLE, ab.NAME, ab.SITE):
            self.assertTrue(all(ord(c) in f1 for c in text), text)
            self.assertLessEqual(sum(f1[ord(c)] for c in text), 288, text)

    def test_xlab16_package(self):
        import m9_menu_tabs as mt
        import m9_promax_l10n as l10n
        st, base, data = l10n.load_inputs(LAB / "l10n" / "promax16_l10n.json")
        dec, trans, _log = l10n.make(st, base, data)
        p = TMP / "pm13_xlab16.upd"
        p.write_bytes(g.seal_upd(dec, ST.key))
        r = gate(p, legacy=True)
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual((r["reference"], r["level"]), ("promax_v1.3", "L3"))
        self.assertEqual(sorted(r["changed"]), ["BF547", "GUI/TRANS"])
        self.assertEqual(r["sha256"][:8], "f197316e")
        # every page title fits beside the page marks in every language
        f1 = g._font_map(self.base.leaf("GUI/FONT1"))
        for lang in (k for k in data if k.endswith(".qm")):
            for t, _rows in mt.PAGES:
                text = data[lang].get(t, t)
                self.assertTrue(all(ord(c) in f1 for c in text), (lang, text))
                self.assertLessEqual(sum(f1[ord(c)] for c in text), mt.TITLE_MAX_PX, (lang, text))

    def test_xlab16_refuses_half_applied_and_both_menus(self):
        import m9_promax_l10n as l10n
        b0, _b4, b6, b7 = self.stages16()
        st, base, data = l10n.load_inputs(LAB / "l10n" / "promax16_l10n.json")
        both = dict(data, _bf547_menu_order=True)
        with self.assertRaises(SystemExit):                                      # two patches for one table
            l10n.make(st, base, both)

        def variant(name, bf):
            tree = l10n.parse_wad(self.base.dec)
            l10n.set_leaf(tree, "BF547", bytes(bf))
            q = TMP / f"{name}.upd"
            q.write_bytes(g.seal_upd(l10n.build_wad(tree), ST.key))
            return gate(q, legacy=True)

        self.assertEqual(variant("pm13_x16_code_only", b7)["verdict"], "PASS")
        bad = bytearray(b7)
        bad[0xD2070 - 0x20000] ^= 0x01                                           # one bit inside the new key routine
        self.assertEqual(variant("pm13_x16_bit", bad)["verdict"], "FAIL")
        bad = bytearray(b7)
        bad[0xCABAC - 0x20000 + 200] ^= 0x04                                     # one pixel of the wordmark
        self.assertEqual(variant("pm13_x16_pixel", bad)["verdict"], "FAIL")
        lone = bytearray(b0)                                                     # the tab set without "INFO off"
        for q in self.sets["菜单分类页"]["patches"]:
            o = int(q["addr"], 16) - 0x20000
            lone[o:o + len(q["new"]) // 2] = bytes.fromhex(q["new"])
        self.assertEqual(variant("pm13_x16_lone", lone)["verdict"], "FAIL")

    # ---- XLAB 17: page icons, new about page, white balance list, INFO icons ----
    def test_v17_rooms_and_patches(self):
        import m9_menu_tabs as mt
        import m9_v17 as v
        b0, b7, b8 = self.stage17()
        with self.assertRaises(AssertionError):                                  # needs XLAB 16's menu and about page
            v.apply(b0, "17")
        ps = v.patches(b7, "17")
        cov = set()
        for q in ps:
            cov.update(range(q["addr"], q["addr"] + len(q["new"])))
        diff = {0x20000 + i for i in range(len(b7)) if b7[i] != b8[i]}
        self.assertTrue(diff <= cov)
        # nothing is written outside the rooms and the listed sites
        rooms = [(v.RA, v.RA_END), (v.RE, v.RE_END), (v.RB, v.RB_END), (v.OB, v.OB_END), (v.OT, v.OT_END), (v.OL, v.OL_END)]
        sites = [v.RA_TEST + 10, v.RE_TEST + 10, v.T_X_SITE, v.T_BARS_SITE, v.AB_BODY, v.DISP_HEAD, v.IB_ICON,
                 v.info_tail(b7)] + v.WB_REFS
        for q in ps:
            a, e = q["addr"], q["addr"] + len(q["new"])
            self.assertTrue(any(lo <= a and e <= hi for lo, hi in rooms) or a in sites, hex(a))
        # the two branches into the dead bodies are gone, so no path leads into RA and RE
        self.assertEqual(b8[v.RA_TEST + 10 - 0x20000:v.RA_TEST + 12 - 0x20000], bytes(2))
        self.assertEqual(b8[v.RE_TEST + 10 - 0x20000:v.RE_TEST + 12 - 0x20000], bytes(2))
        self.assertEqual(mt._refs(b7, v.RA, v.RA_END), [])
        # every 32-bit table the new code reads is 4-aligned (a misaligned read is an exception on this CPU)
        lay, _regs = v.assemble(b7, "17")
        for name in ("wb_tab", "pal", "digits", "icon_tab"):
            self.assertEqual(lay["pos"][name] % 4, 0, name)
        tab = lay["pos"]["icon_tab"] - 0x20000
        icons = __import__("m9_icons").load()
        for i, name in enumerate(v.PAGE_ICONS):
            ptr = struct.unpack_from("<I", b8, tab + 4 * i)[0]
            self.assertEqual(b8[ptr - 0x20000:ptr - 0x20000 + 64], icons[name], name)
        # the wordmark of XLAB 16 is still where the new page reads it
        w, h, data = __import__("m9_about").wordmark()
        self.assertEqual(b8[lay["wm_data"] - 0x20000:lay["wm_data"] - 0x20000 + len(data)], data)
        self.assertEqual(v.digits("17")[:2], struct.pack("<H", 9))               # "1" 3 columns, gap, "7" 5 columns
        self.assertLessEqual(20 + lay["wm"][0], 300)

    def test_v17_white_balance_list(self):
        import m9_menu_tabs as mt
        import m9_v17 as v
        _b0, b7, b8 = self.stage17()
        lay, _regs = v.assemble(b7, "17")
        new = lay["pos"]["wb_tab"]
        rows = v._opts(b8, new, len(v.WB_ORDER))
        self.assertEqual([mt._cstr(b8, r[0]) for r in rows[:-1]],
                         ["Daylight", "3100 K", "Kelvin setting", "Auto", "Tungsten", "Fluorescent 1", "Fluorescent 2",
                          "Flash", "Cloudy", "Shade", "Manual"])
        self.assertEqual([r[1] for r in rows[:-1]], [4, 10, 9, 0, 1, 2, 3, 5, 6, 7, 8])
        self.assertEqual(rows[-1], (0, 0, 0, 0, 0))
        old = {r[1]: r for r in v._opts(b7, v.WB_TAB, v.WB_N)[:-1]}
        for r in rows[:-1]:
            if r[1] != v.WB_NEW:
                self.assertEqual(r, old[r[1]])                                   # the ten stock entries, moved only
        self.assertEqual(rows[1][2:], (0, 0x100, 0))                             # no sub-editor: a plain choice
        kel = v._opts(b8, v.K_TAB, v.K_N)
        self.assertEqual(kel[11][0], rows[1][0])                                 # its label is the Kelvin list's "3100 K"
        # no pointer to the old list is left outside the dead table in RB (now overwritten)
        self.assertEqual(mt._refs(b8, v.WB_TAB, v.WB_TAB + 4), [])
        # the list sits at the start of RB, where fp_init (0xd202e, no caller since XLAB 16) still loads its address
        self.assertEqual(sorted(a for a, _t in mt._refs(b8, new, new + 4)), sorted(v.WB_REFS + [0xD202E]))
        self.assertEqual(mt._refs(b8, v.FP_INIT, v.FP_INIT_END), [])
        self.assertEqual(b8[v.WB_TAB - 0x20000:v.WB_TAB - 0x20000 + 220], b7[v.WB_TAB - 0x20000:v.WB_TAB - 0x20000 + 220])

    def test_xlab17_package(self):
        import m9_menu_tabs as mt
        import m9_promax_l10n as l10n
        import m9_trans_tool as tt
        import m9_v17 as v
        st, base, data = l10n.load_inputs(LAB / "l10n" / "promax17_l10n.json")
        dec, trans, _log = l10n.make(st, base, data)
        p = TMP / "pm13_xlab17.upd"
        p.write_bytes(g.seal_upd(dec, ST.key))
        r = gate(p, legacy=True)
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual((r["reference"], r["level"]), ("promax_v1.3", "L3"))
        self.assertEqual(sorted(r["changed"]), ["BF547", "GUI/TRANS"])
        self.assertEqual(r["sha256"][:8], "0c19c56d")
        # every page title, as the package shows it, fits between the icon and the page marks
        f1 = g._font_map(self.base.leaf("GUI/FONT1"))
        self.assertEqual(v.TITLE_MAX_PX, 144)
        langs = {x["name"]: {q["src"]: q["dst"] for q in x["pairs"]} for x in tt.parse_trans(trans)["languages"]
                 if isinstance(x, dict) and x.get("pairs")}
        self.assertEqual(len(langs), 8)
        for lang, pairs in langs.items():
            for t, _rows in mt.PAGES:
                text = pairs.get(t, t)
                self.assertTrue(all(ord(c) in f1 for c in text), (lang, text))
                self.assertLessEqual(sum(f1[ord(c)] for c in text), v.TITLE_MAX_PX, (lang, text))
        for lang in ("zh_s.qm", "zh.qm"):                                        # four characters each
            self.assertEqual([len(langs[lang][t]) for t, _rows in mt.PAGES], [4] * 8, lang)

    def test_xlab17_refuses_changed_or_lone(self):
        import m9_promax_l10n as l10n
        import m9_v17 as v
        b0, b7, b8 = self.stage17()
        st, base, data = l10n.load_inputs(LAB / "l10n" / "promax17_l10n.json")
        with self.assertRaises(SystemExit):                                      # not without XLAB 16's about page
            l10n.make(st, base, dict(data, _bf547_about=False))

        def variant(name, bf):
            tree = l10n.parse_wad(self.base.dec)
            l10n.set_leaf(tree, "BF547", bytes(bf))
            q = TMP / f"{name}.upd"
            q.write_bytes(g.seal_upd(l10n.build_wad(tree), ST.key))
            return gate(q, legacy=True)

        self.assertEqual(variant("pm13_x17_code_only", b8)["verdict"], "PASS")
        for name, addr in (("code", v.RA + 40), ("icon", v.OL + 10), ("wbtab", v.RB + 24), ("disp", v.DISP_HEAD + 2)):
            bad = bytearray(b8)
            bad[addr - 0x20000] ^= 0x01
            self.assertEqual(variant("pm13_x17_" + name, bad)["verdict"], "FAIL", name)
        lone = bytearray(b0)                                                     # the XLAB 17 set on the bare base
        for q in self.sets[self.V17]["patches"]:
            o = int(q["addr"], 16) - 0x20000
            lone[o:o + len(q["new"]) // 2] = bytes.fromhex(q["new"])
        self.assertEqual(variant("pm13_x17_lone", lone)["verdict"], "FAIL")

    def test_v18_white_balance_list(self):
        import m9_menu_tabs as mt
        import m9_v17 as v
        _b0, b7, b8, b9 = self.stage18()
        diff = [i + 0x20000 for i in range(len(b8)) if b8[i] != b9[i]]
        self.assertTrue(diff and v.RB <= diff[0] and diff[-1] < v.RB_END)        # nothing but data in RB differs from XLAB 17
        lay17, _r = v.assemble(b7, "17")
        lay, _r = v.assemble(b7, "18", v.WB_ORDER18)
        self.assertEqual(lay["pos"], lay17["pos"])                               # nothing moved
        new = lay["pos"]["wb_tab"]
        rows = v._opts(b9, new, 10)
        self.assertEqual([mt._cstr(b9, r[0]) for r in rows[:-1]],
                         ["Daylight", "Tungsten", "Kelvin setting", "Auto", "Fluorescent 1", "Fluorescent 2",
                          "Flash", "Cloudy", "Shade", "Manual"])
        self.assertEqual(rows[-1], (0, 0, 0, 0, 0))
        self.assertEqual(sorted(rows[:-1], key=lambda r: r[1]), v._opts(b7, v.WB_TAB, v.WB_N)[:-1])   # the ten stock entries
        self.assertEqual(b9[new + 220 - 0x20000:new + v.WB_ROOM - 0x20000], bytes(20))                 # the spare record
        self.assertEqual(sorted(a for a, _t in mt._refs(b9, new, new + 4)), sorted(v.WB_REFS + [0xD202E]))
        d = lay["pos"]["digits"] - 0x20000
        self.assertEqual(b9[d:d + 16], v.digits("18"))
        p18 = self.sets[self.V18]["patches"]
        self.assertEqual([(int(p["addr"], 16), len(p["new"]) // 2) for p in p18],
                         [(int(p["addr"], 16), len(p["new"]) // 2) for p in self.sets[self.V17]["patches"] if int(p["addr"], 16) == v.RB])
        self.assertEqual(self.sets[self.V18]["requires"], [self.V17])

    def test_xlab18_package(self):
        import m9_promax_l10n as l10n
        st, base, data = l10n.load_inputs(LAB / "l10n" / "promax18_l10n.json")
        dec, trans, _log = l10n.make(st, base, data)
        p = TMP / "pm13_xlab18.upd"
        p.write_bytes(g.seal_upd(dec, ST.key))
        r = gate(p, legacy=True)
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual((r["reference"], r["level"]), ("promax_v1.3", "L3"))
        self.assertEqual(sorted(r["changed"]), ["BF547", "GUI/TRANS"])
        self.assertEqual(r["sha256"][:8], "2e53ea0c")
        _s, _b, d17 = l10n.load_inputs(LAB / "l10n" / "promax17_l10n.json")
        _dec17, trans17, _l = l10n.make(st, base, d17)
        self.assertEqual(trans, trans17)                                         # the texts are XLAB 17's
        with self.assertRaises(SystemExit):                                      # the list variant needs XLAB 17's patch
            l10n.make(st, base, dict(data, _bf547_v17=False))

    def test_xlab18_refuses_changed_or_lone(self):
        import m9_promax_l10n as l10n
        import m9_v17 as v
        b0, _b7, b8, b9 = self.stage18()

        def variant(name, bf):
            tree = l10n.parse_wad(self.base.dec)
            l10n.set_leaf(tree, "BF547", bytes(bf))
            q = TMP / f"{name}.upd"
            q.write_bytes(g.seal_upd(l10n.build_wad(tree), ST.key))
            return gate(q, legacy=True)

        self.assertEqual(variant("pm13_x18_code_only", b9)["verdict"], "PASS")
        for name, addr in (("wbtab", v.RB + 24), ("spare", v.RB + 230), ("digits", v.RB + 0x102), ("code", v.RA + 40)):
            bad = bytearray(b9)
            bad[addr - 0x20000] ^= 0x01
            self.assertEqual(variant("pm13_x18_" + name, bad)["verdict"], "FAIL", name)
        lone = bytearray(b0)                                                     # the XLAB 18 list without XLAB 17
        for q in self.sets[self.V18]["patches"]:
            o = int(q["addr"], 16) - 0x20000
            lone[o:o + len(q["new"]) // 2] = bytes.fromhex(q["new"])
        self.assertEqual(variant("pm13_x18_lone", lone)["verdict"], "FAIL")
        mixed = bytearray(b8)                                                    # XLAB 17 with half of XLAB 18's list
        mixed[v.RB - 0x20000:v.RB - 0x20000 + 100] = b9[v.RB - 0x20000:v.RB - 0x20000 + 100]
        self.assertEqual(variant("pm13_x18_mixed", mixed)["verdict"], "FAIL")

    def test_qr_maker(self):
        import shutil
        import subprocess
        import m9_qr
        # Reed-Solomon: the worked example "HELLO WORLD", version 1-M
        data = [32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236, 17, 236, 17]
        self.assertEqual(m9_qr.rs(data, 10), [196, 35, 39, 119, 235, 215, 231, 226, 93, 23])
        self.assertEqual(m9_qr._format_bits(0), 0b101010000010010)
        self.assertEqual([len(m9_qr.matrix("x" * n)) for n in (14, 15, 26, 27, 42)], [21, 25, 25, 29, 29])
        with self.assertRaises(ValueError):
            m9_qr.matrix("x" * 43)
        if shutil.which("swift"):                                                # a decoder that is not ours: macOS Vision
            for k, text in enumerate((self.QR19, "HELLO", "https://xlabfilm.com/m9")):
                q = TMP / f"qr{k}.png"
                m9_qr.picture(m9_qr.matrix(text)).save(q)
                out = subprocess.run(["swift", str(LAB / "scripts" / "m9_qr_read.swift"), str(q)], capture_output=True, text=True)
                self.assertEqual(out.stdout.strip(), text, out.stderr[-300:])

    def test_v19_about_qr(self):
        import struct
        import m9_menu_tabs as mt
        import m9_qr
        import m9_v17 as v
        _b0, b7, b9, b10 = self.stage19()
        lay, regs = v.assemble(b7, "19", v.WB_ORDER18, self.QR19)
        pos = lay["pos"]
        # the code as `dots` gets it: 29 x 29 modules of 4 px inside a white square of 132 px that ends on the number's bottom line
        d = pos["qr"] - 0x20000
        x, y, cols, rows, pitch, size, colour = struct.unpack_from("<6HI", b10, d)
        self.assertEqual((x, y, cols, rows, pitch, size, colour), (28, 82, 29, 29, 4, 4, 0))
        self.assertEqual(v.qr_side(self.QR19), 132)
        self.assertEqual(y - v.QR_QUIET + 132, v.DOT_BOTTOM)
        got = [[w >> c & 1 for c in range(cols)] for w in struct.unpack_from(f"<{rows}I", b10, d + 16)]
        self.assertEqual(got, m9_qr.matrix(self.QR19))
        # the number: same dots as XLAB 18's, clear of the square; a wider number gets smaller dots
        n = pos["digits"] - 0x20000
        self.assertEqual(struct.unpack_from("<6HI", b10, n), (176, v.DOT_Y, 9, 7, v.DOT_PITCH, v.DOT_SIZE, v.WHITE))
        self.assertEqual(list(struct.unpack_from("<7I", b10, n + 16)), list(struct.unpack("<8H", v.digits("19"))[1:]))
        left = v.QR_X + 132 + v.QR_GAP
        for ver in ("20", "88", "100"[:2]):
            x0, y0, c, r, pt, sz = struct.unpack_from("<6H", v.digits_desc(ver, left))
            self.assertGreaterEqual(x0, left)
            self.assertEqual((x0 + (c - 1) * pt + sz, y0 + (r - 1) * pt + sz), (300, v.DOT_BOTTOM))
        # the new data room: the stock white balance list, which nothing points to any more; data only
        self.assertEqual((v.RW, v.RW_END), (v.WB_TAB, v.WB_TAB + 220))
        self.assertEqual(mt._refs(b10, v.RW, v.RW_END), [(a, t) for a, t in mt._refs(b10, v.RW, v.RW_END) if t in (pos["qr"], pos["i_exposure"])])
        self.assertTrue(v.RW <= pos["qr"] and v.RW <= pos["i_exposure"] < v.RW_END)
        self.assertEqual(b10[pos["i_exposure"] - 0x20000:][:64], lay["icons"]["exposure"])
        self.assertTrue(all(not v.RW <= a < v.RW_END for a in lay["labels"].values()))        # no code label in it
        for lo, hi, a in regs:
            self.assertLessEqual(lo + len(a.code), hi)
        # the white balance list is XLAB 18's
        rows18 = v._opts(b9, v.RB, 10)
        self.assertEqual(v._opts(b10, pos["wb_tab"], 10), rows18)
        # what differs from XLAB 18: the two code rooms, the data in RB, the icon pointers, the new room
        diff = [i + 0x20000 for i in range(len(b9)) if b9[i] != b10[i]]
        rooms = [(v.RA, v.RA_END), (v.RE, v.RE_END), (v.RB, v.RB_END), (v.OB, v.OB_END), (v.RW, v.RW_END)]
        self.assertTrue(all(any(lo <= a < hi for lo, hi in rooms) for a in diff))
        self.assertEqual(self.sets[self.V19]["requires"], [self.V17])
        with self.assertRaises(ValueError):                                      # an address too long for the page's room
            v.apply(b7, "19", v.WB_ORDER18, "https://xlabfilm.com/" + "x" * 30)

    def test_xlab19_package(self):
        import json
        import m9_promax_l10n as l10n
        self.assertEqual(json.load(open(LAB / "l10n" / "promax19_l10n.json", encoding="utf-8"))["_qr_url"], self.QR19)
        st, base, data = l10n.load_inputs(LAB / "l10n" / "promax19_l10n.json")
        dec, trans, _log = l10n.make(st, base, data)
        p = TMP / "pm13_xlab19.upd"
        p.write_bytes(g.seal_upd(dec, ST.key))
        r = gate(p, legacy=True)
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual((r["reference"], r["level"]), ("promax_v1.3", "L3"))
        self.assertEqual(sorted(r["changed"]), ["BF547", "GUI/TRANS"])
        self.assertEqual(r["sha256"][:8], "d7200f1b")
        _s, _b, d17 = l10n.load_inputs(LAB / "l10n" / "promax17_l10n.json")
        _dec17, trans17, _l = l10n.make(st, base, d17)
        self.assertEqual(trans, trans17)                                         # the texts are XLAB 17's
        with self.assertRaises(SystemExit):                                      # the code needs XLAB 18's list
            l10n.make(st, base, dict(data, _bf547_v18=False))

    def test_xlab19_refuses_changed_or_lone(self):
        import m9_promax_l10n as l10n
        import m9_v17 as v
        b0, _b7, b9, b10 = self.stage19()

        def variant(name, bf):
            tree = l10n.parse_wad(self.base.dec)
            l10n.set_leaf(tree, "BF547", bytes(bf))
            q = TMP / f"{name}.upd"
            q.write_bytes(g.seal_upd(l10n.build_wad(tree), ST.key))
            return gate(q, legacy=True)

        self.assertEqual(variant("pm13_x19_code_only", b10)["verdict"], "PASS")
        for name, addr in (("qr", v.RW + 40), ("icon", v.RW + 150), ("dots", v.RE_END - 20), ("main", v.RA + 40), ("list", v.RB + 24)):
            bad = bytearray(b10)
            bad[addr - 0x20000] ^= 0x01
            self.assertEqual(variant("pm13_x19_" + name, bad)["verdict"], "FAIL", name)
        lone = bytearray(b0)                                                     # the XLAB 19 set without XLAB 17
        for q in self.sets[self.V19]["patches"]:
            o = int(q["addr"], 16) - 0x20000
            lone[o:o + len(q["new"]) // 2] = bytes.fromhex(q["new"])
        self.assertEqual(variant("pm13_x19_lone", lone)["verdict"], "FAIL")
        mixed = bytearray(b9)                                                    # XLAB 18 with XLAB 19's data room only
        mixed[v.RW - 0x20000:v.RW_END - 0x20000] = b10[v.RW - 0x20000:v.RW_END - 0x20000]
        self.assertEqual(variant("pm13_x19_mixed", mixed)["verdict"], "FAIL")

    # ---------------------------------------------------------------- XLAB 20
    V20 = "XLAB 20：胶片页的说明和标志，黑白单列一行"

    def stage20(self):
        """-> base program, XLAB 19's, XLAB 20's, the new FONT1, {piece: (character, w, h)}, offset of the text block"""
        import m9_v17
        import m9_v20
        import m9_v20_font
        b0, b7, _b9, b10 = self.stage19()
        font, chars, block = m9_v20_font.apply(self.base.leaf("GUI/FONT1"))
        return (b0, b10, m9_v20.apply(m9_v17.apply(b7, "20", m9_v17.WB_ORDER18, self.QR19), chars, block, self.mats20()),
                font, chars, block)

    def mats20(self):
        """the small picture's matrices of the base's colour data and of XLAB 20's"""
        import m9_v20_looks as lk
        luts = self.base.leaf("LUTS/PROCESS/LUTS")
        return lk.thumb_mats(luts), lk.thumb_mats(lk.apply(luts))

    def x20_variant(self, name, bf=None, font=None, trans=None, luts=None, recipe="promax20_l10n.json"):
        import m9_promax_l10n as l10n
        st, base, data = l10n.load_inputs(LAB / "l10n" / recipe)
        tree = l10n.parse_wad(l10n.make(st, base, data)[0])
        for leaf, val in (("BF547", bf), ("GUI/FONT1", font), ("GUI/TRANS", trans), ("LUTS/PROCESS/LUTS", luts)):
            if val is not None:
                l10n.set_leaf(tree, leaf, bytes(val))
        q = TMP / f"{name}.upd"
        q.write_bytes(g.seal_upd(l10n.build_wad(tree), ST.key))
        return q

    def test_xlab20_package(self):
        import m9_promax_l10n as l10n
        st, base, data = l10n.load_inputs(LAB / "l10n" / "promax20_l10n.json")
        dec, trans, _log = l10n.make(st, base, data)
        p = TMP / "pm13_xlab20.upd"
        p.write_bytes(g.seal_upd(dec, ST.key))
        r = gate(p, legacy=True)
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual((r["reference"], r["level"]), ("promax_v1.3", "L3"))
        self.assertEqual(sorted(r["changed"]), ["BF547", "GUI/FONT1", "GUI/TRANS", "LUTS/PROCESS/LUTS"])
        self.assertEqual(self.sets[self.V20]["requires"], [self.V19])
        # the legacy tests cannot read v1.3's colour data; the rule of G5 stands in for them, and says so
        self.assertEqual(len([n for n in r["notes"] if "交由 G5 的色彩数据规则判定" in n]), 3)
        # the word list did not grow: fonts and word list still fit in front of the grain effect's memory
        _s, _b, d19 = l10n.load_inputs(LAB / "l10n" / "promax19_l10n.json")
        self.assertLessEqual(len(trans), len(l10n.make(st, base, d19)[1]))
        self.assertLessEqual(r["gui_ram_used"], POLICY["gui_ram"]["room"]["promax_v1.3"])
        with self.assertRaises(SystemExit):                                      # the code needs XLAB 19
            l10n.make(st, base, dict(data, _qr_url=""))

    def test_v20_film_page(self):
        import m9_menu_tabs as mt
        import m9_rooms
        import m9_v17
        import m9_v20 as v
        b0, b10, b11, font, chars, block = self.stage20()
        at = lambda a, fmt: struct.unpack_from(fmt, b11, a - 0x20000)
        k = v.check(m9_v17.apply(self.stage19()[1], "20", m9_v17.WB_ORDER18, self.QR19))
        lay = v.layout(b10, k, chars, block)
        pos = lay["pos"]
        # the page: four rows and the end record, in a new table; upstream's table of three stays
        rows = [at(pos["film"] + i * 32, "<8I") for i in range(5)]
        self.assertEqual([r[1] for r in rows[:4]], [v.LOOK_ID, v.BW_ID, v.GRAIN_ID, v.DATE_ID])
        self.assertEqual(rows[4][:3], (0, 0, 1))
        old_rows = [struct.unpack_from("<8I", b10, mt.FILM - 0x20000 + i * 32) for i in range(3)]
        self.assertEqual([rows[2], rows[3]], old_rows[1:])
        self.assertEqual(rows[0], old_rows[0][:5] + (pos["look_opts"],) + old_rows[0][6:])
        # the film look: six options in a new list; upstream's list of three stays, only its own unused page table points to it
        looks = v17_opts(b11, pos["look_opts"], 6)
        self.assertEqual([(mt._cstr(b11, o[0]), o[1]) for o in looks[:6]],
                         [("Off", 0), ("5207", 5), ("5219", 4), ("800T", 2), ("Pro 400H", 1), ("X-TRA 400", 3)])
        self.assertEqual(looks[6][0], 0)
        self.assertEqual(b11[v.LOOK_TAB - 0x20000:][:80], b10[v.LOOK_TAB - 0x20000:][:80])
        self.assertEqual([0x20000 + i for i in range(0, len(b11) - 3, 2) if struct.unpack_from("<I", b11, i)[0] == v.LOOK_TAB], [mt.FILM + 0x14])
        self.assertEqual(sorted(0x20000 + i for i in range(0, len(b11) - 3, 2) if struct.unpack_from("<I", b11, i)[0] == pos["look_opts"]),
                         sorted([pos["film"] + 0x14, v.INFO_CARD]))
        self.assertEqual(at(k["look_li"], "<4H"), (0xE10C, pos["look_opts"] & 0xFFFF, 0xE14C, pos["look_opts"] >> 16))   # INFO page: P4
        # stored looks 1, 3, 4 are no longer read back as other looks: three conditional moves are NOPs, the rest stays
        o, e = v.SP_PUT - 0x20000, v.SP_PUT - 0x20000 + len(bytes.fromhex(v.SP_OLD))
        want = bytearray(b10[o:e])
        for m in v.SP_MOVES:
            self.assertEqual(b10[m - 0x20000:m - 0x20000 + 2], b"\x08\x07")
            want[m - v.SP_PUT:m - v.SP_PUT + 2] = b"\0\0"
        self.assertEqual(b11[o:e + 8], bytes(want) + b10[e:e + 8])
        # the small picture's matrices follow the colour data; looks 2 (800T) keeps its own
        old_m, new_m = self.mats20()
        mo_ = b10.find(old_m)
        self.assertEqual(b11[mo_:mo_ + 180], new_m)
        self.assertEqual([i for i in range(10) if old_m[18 * i:18 * i + 18] == new_m[18 * i:18 * i + 18]], [1, 6])
        self.assertEqual(b11[mt.FILM - 0x20000:][:128], b10[mt.FILM - 0x20000:][:128])
        self.assertEqual(at(k["page_rec"], "<3I"), (pos["film"], pos["film"], pos["film"] + 4 * 32))
        self.assertEqual([(mt._cstr(b11, o[0]), o[1]) for o in v17_opts(b11, rows[1][5], 3)[:3]],
                         [("Off", 0), ("Black & White", 1), ("Vintage B & W", 2)])
        self.assertEqual(v17_opts(b11, rows[1][5], 3)[3][0], 0)
        # saturation: five levels in the list, the row has the menu-only id; the snapshot row and its list are untouched
        sat = v17_opts(b11, v.SAT_TAB, 5)
        self.assertEqual([(mt._cstr(b11, o[0]), o[1]) for o in sat[:5]],
                         [("Low", 0), ("Medium low", 1), ("Standard", 2), ("Medium high", 3), ("High", 4)])
        self.assertEqual(sat[5][0], 0)
        self.assertEqual(at(mt.MAIN, "<8I")[1], v.SATV_ID)
        self.assertEqual(at(mt.MAIN + 32, "<8I"), struct.unpack_from("<8I", b10, mt.MAIN + 32 - 0x20000))
        self.assertEqual(at(mt.MAIN + 32, "<8I")[1], v.SAT_ID)
        self.assertEqual(at(pos["mem"], "<I")[0], 2)                             # the colour level kept starts at Standard
        # both chains start in the new code; requests for other ids go on to what was first before
        get, disp = m9_v17._target(b11, v.GET_HEAD), m9_v17._target(b11, v.DISP_HEAD)
        self.assertTrue(v.C2[0] <= get < v.C2[1] and v.C2[0] <= disp < v.C2[1])
        self.assertEqual((m9_v17._target(b10, v.GET_HEAD), m9_v17._target(b10, v.DISP_HEAD)), (k["old_get"], k["old_disp"]))
        code2 = b11[v.C2[0] - 0x20000:v.C2[1] - 0x20000]
        far = lambda pc, t: struct.pack("<HH", 0xE200 | ((t - pc) >> 1 >> 16 & 0xFF), (t - pc) >> 1 & 0xFFFF)
        self.assertTrue(any(code2[i:i + 4] == far(v.C2[0] + i, k["old_get"]) for i in range(0, len(code2) - 3, 2)))
        self.assertTrue(any(code2[i:i + 4] == far(v.C2[0] + i, k["old_disp"]) for i in range(0, len(code2) - 3, 2)))
        # the rooms: Leica's own bytes in the base, nothing referred to them in XLAB 19, nothing outside them and the
        # registered places differs from XLAB 19 (apart from the about page's version figures)
        for lo, hi in [v.C1, v.C2] + v.DATA_ROOMS:
            self.assertEqual(b10[lo - 0x20000:hi - 0x20000], ST.leaf("BF547")[lo - 0x20000:hi - 0x20000], hex(lo))
            self.assertEqual(m9_rooms.room_refs(b10, lo, hi), [], hex(lo))
        spans = [(int(q["addr"], 16), len(q["new"]) // 2) for q in self.sets[self.V20]["patches"]]
        diff = [i + 0x20000 for i in range(len(b10)) if b10[i] != b11[i]]
        self.assertTrue(all(any(a <= x < a + n for a, n in spans) for x in diff))
        # the description table: every item has its title, emblem and two lines; the emblems' pieces are characters of the font
        import m9_v20_font as vf
        adv, (_t, ents) = vf.advances(font), vf.entries(font)
        for n, (i, val, emblem, title) in enumerate(v.DESC):
            rec = at(pos["desc_tab"] + n * 16, "<2H2I2H")
            self.assertEqual((rec[0], rec[1], rec[4], rec[5]), (i, val, 2 * n, 2 * n + 1))
            self.assertEqual(mt._cstr(b11, rec[3]) if isinstance(title, str) else rec[3], title)
            self.assertEqual(rec[2] != 0, emblem is not None)
            if emblem:
                o, pieces = rec[2] + 8, []
                while b11[o - 0x20000]:
                    ch = b11[o - 0x20000:o - 0x20000 + 4].split(b"\0")[0].decode("utf-8")
                    dx, dy, _z, _colour = at(o + 4, "<BBHI")
                    e = ents[ord(ch)]
                    w, h = font[e[5] + 2], font[e[5] + 3]
                    self.assertTrue(e[2] == e[3] == e[4] == 0 and e[5] and ord(ch) not in adv)
                    self.assertTrue(dx + w <= v.EW and dy + h <= v.EH, (emblem, ch))
                    pieces.append(ch); o += 12
                self.assertEqual(pieces, [chars[p][0] for p, _w, _c in v.EMBLEMS[emblem][2]])
        self.assertEqual(at(pos["desc_tab"] + len(v.DESC) * 16, "<H")[0], 0)
        # the texts: where the program looks for them, every line of every language as in the data file, within its width
        desc = json.load(open(LAB / "l10n" / "v20_desc.json", encoding="utf-8"))
        self.assertEqual(struct.unpack_from("<I", font, block)[0], v.MAGIC)
        self.assertEqual(block % 4, 0)
        for li, lang in enumerate(v.LANGS):
            for n in range(v.NS):
                o = block + struct.unpack_from("<H", font, block + 4 + 2 * (li * v.NS + n))[0]
                line = font[o:font.index(b"\0", o)].decode("utf-8")
                self.assertEqual(line, desc[lang][n // 2][n % 2])
                self.assertLessEqual(sum(adv[ord(c)] for c in line), v.LINE_WIDE if n // 2 in v.WIDE else v.LINE_PX, (lang, line))
        la = struct.pack("<HH", 0xE108 | 1, (v.FONT_RAM + block) & 0xFFFF) + struct.pack("<HH", 0xE148 | 1, (v.FONT_RAM + block) >> 16)
        self.assertIn(la, b11[v.C1[0] - 0x20000:v.C1[1] - 0x20000])              # P1 = FONT_RAM + block

    def test_v20_film_looks(self):
        import m9_v20_looks as lk
        ref = self.base.leaf("LUTS/PROCESS/LUTS")
        # the way a look is stored, proven on upstream's own data: its published curves give the base's tables 64..67
        self.assertEqual(len(lk.selftest(ref)), 4)
        new = lk.apply(ref)
        self.assertEqual(lk.apply(ref), new)
        self.assertEqual(len(new), len(ref))
        self.assertEqual(lk.check_luts(new, ref), [])
        self.assertEqual(lk.check_luts(ref, ref), [])
        self.assertEqual(g.sha256(new), next(x["sha256"] for x in POLICY["luts_variants"] if x["base"] == "promax_v1.3"))
        self.assertEqual(self.info["luts_rule"], "film_looks")
        # nothing outside the places of looks 1, 3, 4, 5 differs; 800T (look 2) keeps tables, matrices and correction table
        spans = lk.spans()
        diff = [i for i in range(len(ref)) if ref[i] != new[i]]
        self.assertTrue(diff and all(any(lo <= i < hi for lo, hi, _w in spans) for i in diff))
        self.assertTrue(all(a[1] <= b[0] for a, b in zip(spans, spans[1:])))
        for lo, hi in ((lk.TABS + 2048 * 62, lk.TABS + 2048 * 64), (lk.MATS + 36 * 14, lk.MATS + 36 * 15), (lk.MATS + 36 * 19, lk.MATS + 36 * 20),
                       (lk.PLACES[1], lk.PLACES[1] + lk.FIXLEN), (0, lk.MATS), (0x1000, 0x5000), (lk.TABS, lk.TABS + 2048 * 60)):
            self.assertEqual(new[lo:hi], ref[lo:hi], hex(lo))
            self.assertFalse(any(a < hi and lo < b for a, b, _w in spans), hex(lo))
        # read back: the matrices and correction tables of the look data, the curves up to where the camera bends every look
        looks = lk.load()
        self.assertEqual(sorted(looks), [1, 3, 4, 5])
        self.assertEqual([looks[k]["name"] for k in sorted(looks)], ["400H", "XTRA400", "5219", "5207"])
        for look, l in looks.items():
            self.assertEqual(lk.read_pair(new, lk.LOOK_M + look - 1), (l["m"][0], l["m"][1]))
            self.assertEqual(lk.read_pair(new, lk.LOOK_M + look - 1 + lk.NLOOK), tuple(lk.adobe(m) for m in l["m"]))
            at = lk.PLACES[look - 1]
            self.assertEqual(new[at + lk.SHARE:at + lk.FIXLEN - lk.SHARE], l["fix"][lk.SHARE:-lk.SHARE])
            st = lk.table(new, lk.LOOK_T + 2 * (look - 1))
            for x in range(0, int(2047 * lk.X0)):
                u = round(lk.knee(lk.KNEE78, round(x / 2047 * lk.W)) / lk.W * 2047)
                self.assertLessEqual(abs(st[u] - l["t"][x]), 1, (look, x))
        # look 4's table starts where look 3's ends; the 52 nodes they share are look 4's (no colour reaches them)
        self.assertEqual(new[lk.PLACES[3]:lk.PLACES[3] + lk.FIXLEN], looks[4]["fix"])
        self.assertEqual(new[lk.PLACES[4]:lk.PLACES[4] + lk.FIXLEN], looks[5]["fix"])
        # the rule
        def changed(o, f):
            b = bytearray(new); b[o] = f(b[o]); return bytes(b)
        flip = lambda x: x ^ 1
        t60 = lk.TABS + 2048 * 60
        m13 = lk.MATS + 36 * 13
        cases = {
            "size": new + b"\0",
            "header": changed(4, flip),
            "weight table": changed(0x1000, flip),
            "a stock tone table": changed(lk.TABS + 2048 * 2 + 100, flip),
            "800T's tone table": changed(lk.TABS + 2048 * 62 + 1000, flip),
            "800T's matrix": changed(lk.MATS + 36 * 14, flip),
            "800T's correction table": changed(lk.PLACES[1] + 1000, flip),
            "after the last table": changed(lk.PLACES[4] + lk.FIXLEN, flip),
            "a falling tone table": changed(t60 + 1000, lambda x: 0),
            "matrix overflow": new[:m13] + struct.pack("<3h", 20000, 20000, -31808) + new[m13 + 6:],
            "matrix pair apart": new[:m13] + struct.pack("<h", struct.unpack_from("<h", new, m13)[0] + 200) + new[m13 + 2:],
            "node bits": changed(lk.PLACES[0] + 3, lambda x: x | 0x10),      # bit 28: above the three fields
        }
        for name, bad in cases.items():
            self.assertTrue(lk.check_luts(bad, ref), name)
        # the gate: the registered file passes with XLAB 20's program; a file the rule accepts but nobody registered does
        # not; the colour data and the program's set come together or not at all
        inside = changed(lk.PLACES[0] + 400, flip)
        self.assertEqual(lk.check_luts(inside, ref), [])
        self.assertIn("G5", failed(gate(self.x20_variant("pm13_x20_luts_unlisted", luts=inside))))
        self.assertIn("G5", failed(gate(self.x20_variant("pm13_x20_luts_800t", luts=cases["800T's tone table"]))))
        self.assertIn("G5", failed(gate(self.x20_variant("pm13_x20_luts_base", luts=ref))))
        r = gate(self.x20_variant("pm13_x19_luts20", luts=new, recipe="promax19_l10n.json"))
        self.assertEqual(r["verdict"], "FAIL")
        self.assertIn("G5", failed(r))

    def test_v20_font_rule(self):
        import m9_v20_font as vf
        ref = self.base.leaf("GUI/FONT1")
        font, chars, block = vf.apply(ref)
        self.assertEqual(vf.check_font(font, ref), [])
        self.assertEqual(vf.check_font(ref, ref), [])
        self.assertEqual(g.sha256(font), next(x["sha256"] for x in POLICY["font_variants"] if x["base"] == "promax_v1.3"))
        table, ents = vf.entries(ref)
        used = vf.used_map(ref)
        self.assertEqual(len(font), len(ref))
        self.assertTrue(all(not used[i] for i in range(table) if font[i] != ref[i]))          # no byte an existing glyph reads
        new = [cp for cp, (a, b) in enumerate(zip(ents, vf.entries(font)[1])) if a != b]
        self.assertEqual(sorted(new), sorted(ord(c) for c, _w, _h in chars.values()))
        self.assertTrue(all(ents[cp][2] == ents[cp][3] == ents[cp][5] == 0 for cp in new))
        letter_a = ents[ord("A")]
        cases = {
            "size": font + b"\0",
            "trailer": font[:-1] + bytes([font[-1] ^ 1]),
            "stock picture of A": font[:letter_a[6]] + bytes([font[letter_a[6]] ^ 1]) + font[letter_a[6] + 1:],
            "smooth picture of A": font[:letter_a[5] + 5] + bytes([font[letter_a[5] + 5] ^ 1]) + font[letter_a[5] + 6:],
            "entry of A": font[:table + ord("A") * 12 + 4] + bytes([font[table + ord("A") * 12 + 4] + 1]) + font[table + ord("A") * 12 + 5:],
        }
        piece = vf.entries(font)[1][new[0]][5]
        cases["coverage 17"] = font[:piece + 4] + b"\x11" + font[piece + 5:]
        o = table + new[0] * 12
        cases["new glyph over A's"] = font[:o + 5] + letter_a[5].to_bytes(3, "little") + font[o + 8:]
        cases["new glyph with a width"] = font[:o + 4] + b"\x08" + font[o + 5:]
        for name, bad in cases.items():
            self.assertTrue(vf.check_font(bad, ref), name)
        # the gate: the registered font passes; the same font with one unused byte changed does not (not on the list),
        # nor does a font with a changed glyph; a base other than v1.3 gets no font at all
        free = next(i for i in range(table - 1, 0, -1) if not used[i] and font[i] == ref[i])
        self.assertEqual(vf.check_font(font[:free] + bytes([font[free] ^ 1]) + font[free + 1:], ref), [])
        r = gate(self.x20_variant("pm13_x20_font_unlisted", font=font[:free] + bytes([font[free] ^ 1]) + font[free + 1:]))
        self.assertIn("G5", failed(r))
        self.assertIn("G5", failed(gate(self.x20_variant("pm13_x20_font_glyph", font=cases["smooth picture of A"]))))
        self.assertEqual(gate(self.x20_variant("pm13_x20_same"))["verdict"], "PASS")

    def test_xlab20_refuses_changed_or_lone(self):
        import m9_v20 as v
        b0, b10, b11, font, _chars, _block = self.stage20()
        self.assertEqual(gate(self.x20_variant("pm13_x20_program", bf=b11))["verdict"], "PASS")
        for name, addr in (("code1", v.C1[0] + 40), ("code2", v.C2[0] + 40), ("table", v.DATA_ROOMS[0][0] + 24), ("hint", v.HINT + 2),
                           ("list", v.SAT_TAB + v.SAT_KEEP * 20 + 12)):
            bad = bytearray(b11)
            bad[addr - 0x20000] ^= 0x01
            self.assertEqual(gate(self.x20_variant("pm13_x20_" + name, bf=bad))["verdict"], "FAIL", name)
        # XLAB 20's program with the base's font: the emblems and texts would be missing, and the gate has no way to
        # know; what it does refuse is XLAB 20's set on a program that is not XLAB 19's
        lone = bytearray(b0)
        for q in self.sets[self.V20]["patches"]:
            o = int(q["addr"], 16) - 0x20000
            lone[o:o + len(q["new"]) // 2] = bytes.fromhex(q["new"])
        self.assertEqual(gate(self.x20_variant("pm13_x20_lone", bf=lone))["verdict"], "FAIL")

    def test_xlab20_editions(self):
        # An edition (l10n/v20_editions.json) is XLAB 20 with four other film looks: its own patch set in the places of
        # XLAB 20's, its own font and its own colour data, and the three only together. The XLAB 20 scripts read the
        # edition once, when they are loaded, so each edition is built in a process of its own.
        import subprocess
        import m9_v20_edition as ed
        self.assertEqual(ed.NAME, "")                                           # this run itself is XLAB 20 as released
        _b0, _b10, b11, font20, _c, _b = self.stage20()
        import m9_v20_looks
        luts20 = m9_v20_looks.apply(self.base.leaf("LUTS/PROCESS/LUTS"))
        parts, seen = {}, set()
        for name, e in ed.editions().items():
            q = TMP / f"pm13_x20_{name}.upd"
            r = subprocess.run([sys.executable, str(LAB / "scripts" / "m9_promax_l10n.py"), "build", str(q),
                                str(LAB / "l10n" / e["text"])], capture_output=True, text=True)
            self.assertTrue(r.returncode == 0 and q.exists(), (name, r.stdout[-400:], r.stderr[-400:]))
            res = gate(q, legacy=True)
            self.assertEqual((res["verdict"], res["level"]), ("PASS", "L3"), name)
            self.assertEqual(sorted(res["changed"]), ["BF547", "GUI/FONT1", "GUI/TRANS", "LUTS/PROCESS/LUTS"])
            dec, nodes = g.open_upd(q.read_bytes(), ST.key)
            bf, font, luts = (g.blob(dec, nodes[x]) for x in ("BF547", "GUI/FONT1", "LUTS/PROCESS/LUTS"))
            parts[name] = (bf, font, luts)
            rec = self.sets[e["set"]]
            self.assertEqual((rec["alternative_to"], rec["requires"], rec["edition"]), (self.V20, [self.V19], name))
            # what it says it is: the Firmware row's text, the about page's label, the film look row's first line
            self.assertIn(e["version"].encode() + b"\0", bf)
            self.assertNotIn(e["version"].encode() + b"\0", b11)
            if e["about"]:
                self.assertIn(e["about"].encode() + b"\0", bf)
                self.assertEqual(bf.count(b"XLAB Version\0"), b11.count(b"XLAB Version\0") - 1)  # the other one is XLAB 16's, unused
                self.assertNotIn(e["about"].encode() + b"\0", b11)
            else:                                                               # XLAB 20's own mix over again: that line stays
                self.assertEqual(bf.count(b"XLAB Version\0"), b11.count(b"XLAB Version\0"))
            # the looks are other looks, 800T is the base's: the film-look rule passes, and 800T's bytes are XLAB 20's
            self.assertNotIn(g.sha256(luts), seen | {g.sha256(luts20)})
            seen.add(g.sha256(luts))
            plain = bool(e.get("plain"))                                        # it has XLAB 20's own font
            self.assertEqual(font == font20, plain, name)
            if not plain:
                self.assertIn(g.sha256(font), [x["sha256"] for x in POLICY["font_variants"] if x.get("with_set") == e["set"]])
            self.assertEqual(g.sha256(luts), next(x["sha256"] for x in POLICY["luts_variants"] if x.get("with_set") == e["set"]))
            if "of" in e:                                                       # an edition over again: the other one's font, its own colour data
                self.assertEqual((e["layout"], e["about_version"]), (e["of"], "21"))
                if e["of"]:                                                     # its tag in the film look row: a font of its own
                    self.assertIn(e["relabel"][1].encode(), font)
                    self.assertNotIn(e["relabel"][0].encode(), font)
                    self.assertIn(e["relabel"][0].encode(), parts[e["of"]][1])
                    self.assertNotEqual(font, parts[e["of"]][1])
                    self.assertNotEqual(luts, parts[e["of"]][2])
            # the three parts only together: each alone on XLAB 20, and XLAB 20's in the edition, is refused
            # (with XLAB 20's own font, "font alone" is XLAB 20 and "program and colour data" is the edition)
            for tag, kw in (("program", dict(bf=bf)), ("font", dict(font=font)), ("luts", dict(luts=luts)),
                            ("program_font", dict(bf=bf, font=font)), ("program_luts", dict(bf=bf, luts=luts)),
                            ("font_luts", dict(font=font, luts=luts))):
                want = "PASS" if plain and tag in ("font", "program_luts") else "FAIL"
                self.assertEqual(gate(self.x20_variant(f"pm13_x20_{name}_{tag}", **kw))["verdict"], want, (name, tag))
            self.assertEqual(gate(self.x20_variant(f"pm13_x20_{name}_all", bf=bf, font=font, luts=luts))["verdict"], "PASS", name)
            # one bit of the edition's program: neither set is there whole any more
            bad = bytearray(bf)
            o = int(rec["patches"][0]["addr"], 16) - 0x20000 + 8
            bad[o] ^= 0x01
            self.assertEqual(gate(self.x20_variant(f"pm13_x20_{name}_bit", bf=bad, font=font, luts=luts))["verdict"], "FAIL", name)
        # parts of two editions do not mix
        names = list(parts)
        self.assertGreaterEqual(len(names), 2)
        (bf_a, font_a, luts_a), (bf_b, font_b, luts_b) = parts[names[0]], parts[names[1]]
        for tag, kw in (("luts", dict(bf=bf_a, font=font_a, luts=luts_b)), ("font", dict(bf=bf_a, font=font_b, luts=luts_a)),
                        ("program", dict(bf=bf_b, font=font_a, luts=luts_a))):
            self.assertEqual(gate(self.x20_variant("pm13_x20_mix_" + tag, **kw))["verdict"], "FAIL", tag)
        # an edition over again and the one it is made of: no part of the one goes with the other's
        again = [(n, e["of"]) for n, e in ed.editions().items() if e.get("of")]
        self.assertTrue(again)
        for name, of in again:
            (bf_a, font_a, luts_a), (bf_b, font_b, luts_b) = parts[name], parts[of]
            self.assertEqual(gate(self.x20_variant(f"pm13_x20_{name}_old_luts", bf=bf_a, font=font_a, luts=luts_b))["verdict"], "FAIL", name)
            self.assertEqual(gate(self.x20_variant(f"pm13_x20_{name}_old_font", bf=bf_a, font=font_b, luts=luts_a))["verdict"], "FAIL", name)
            self.assertEqual(gate(self.x20_variant(f"pm13_x20_{name}_old_program", bf=bf_b, font=font_a, luts=luts_a))["verdict"], "FAIL", name)

    def test_xlab21_pick(self):
        # A pick ("自选版", scripts/m9_pick.py): any four looks of the catalogue in one package, registered nowhere. The gate
        # accepts it only as the very file that making those four again gives; any other mix of its parts is refused.
        import subprocess
        import m9_pick
        import m9_v20
        import m9_v20_edition as ed
        import m9_v20_font
        import m9_v20_looks as lk
        self.assertEqual(ed.NAME, "")
        cat = ed.catalog()
        ids = [l["id"] for l in cat["looks"]]
        self.assertEqual((len(ids), len(set(ids))), (18, 18))
        self.assertEqual(len({c["label"] for c in m9_pick.looks()}), 18)        # no two options of a menu read the same
        self.assertEqual(len({c["emblem"] for c in m9_pick.looks()}), 18)
        self.assertLessEqual(len(cat["edition"]["version"]), 7)
        # what the catalogue repeats of XLAB 20 itself: the two emblems, and the pieces only its four looks use
        c = lambda x: getattr(m9_v20, x) if isinstance(x, str) else m9_v20.col(*x)
        for k, e in cat["emblems"].items():
            self.assertEqual((c(e["face"]), c(e["band"]), [(a, w, c(x)) for a, w, x in e["pieces"]]), m9_v20.EMBLEMS[k])
        plain = ("5207", "400H", "XTRA", "5219")
        self.assertEqual(set(cat["look_pieces"]), {a for k in plain for a, _w, _c in m9_v20.EMBLEMS[k][2]}
                         - {a for k, e in m9_v20.EMBLEMS.items() if k not in plain for a, _w, _c in e[2]})
        # the film look row of every edition's descriptions: its tag and looks, then XLAB 20's first line (a pick has the same form)
        d20 = json.load(open(LAB / "l10n" / "v20_desc.json", encoding="utf-8"))
        for name in ("kodak", "fuji", "mono", "sepia"):
            d = json.load(open(LAB / "l10n" / f"v20_desc_{name}.json", encoding="utf-8"))
            self.assertTrue(all(d[lang][5][1] == d20[lang][5][0] and d[lang][4:5] + d[lang][6:] == d20[lang][4:5] + d20[lang][6:]
                                for lang in m9_v20.LANGS), name)
        # the longest line naming four looks fits its place
        adv = m9_v20_font.advances(self.base.leaf("GUI/FONT1"))
        width = lambda t: sum(adv[ord(ch)] for ch in t)
        longest = sorted((x["short"] for x in cat["looks"]), key=width)[-4:]
        self.assertLessEqual(width(cat["edition"]["tag"] + " " + ",".join(longest)), m9_v20.LINE_WIDE)   # set apart by "," when ", " is too wide
        # one name a combination: the catalogue's order
        self.assertEqual(ed.pick_name(["VELVIA", "PORTRA160", "TX400", "5219"]), "pick:PORTRA160+VELVIA+5219+TX400")
        for bad in (["VELVIA", "VELVIA", "TX400", "5219"], ["VELVIA", "TX400", "5219"], ["VELVIA", "PORTRA160", "TX400", "800T"]):
            with self.assertRaises(AssertionError):
                ed.pick_name(bad)
        with self.assertRaises(AssertionError):
            ed.pick("pick:VELVIA+PORTRA160+5219+TX400")
        luts0 = self.base.leaf("LUTS/PROCESS/LUTS")
        font20 = m9_v20_font.apply(self.base.leaf("GUI/FONT1"))[0]
        luts20 = lk.apply(luts0)
        self.assertIsNone(m9_pick.identify(luts0, luts0))
        self.assertIsNone(m9_pick.identify(luts20, luts0))                      # XLAB 20's own data is not the catalogue's
        registered = {x["sha256"] for x in POLICY["font_variants"]} | {x["sha256"] for x in POLICY["luts_variants"]}
        parts = {}
        # a: four of four editions; b: the pick whose texts change most of the font; c: one whose line of four names is set apart by "," alone
        sep = {"a": ", ", "b": ", ", "c": ","}
        for tag, sel in (("a", ["PORTRA160", "VELVIA", "5219", "TX400"]), ("b", ["EKTAR", "XTRA400", "5207", "TX3200"]),
                         ("c", ["XTRA400", "TX200", "TX1600", "TX3200"])):
            q = TMP / f"pm13_pick_{tag}.upd"
            r = subprocess.run([sys.executable, str(LAB / "scripts" / "m9_pick.py"), "build"] + sel[::-1] + [str(q)], capture_output=True, text=True)
            self.assertTrue(r.returncode == 0 and q.exists(), (tag, r.stdout[-400:], r.stderr[-400:]))
            res = gate(q, legacy=True)
            self.assertEqual((res["verdict"], res["level"], res["pick"]), ("PASS", "L3", sel), tag)
            self.assertEqual(sorted(res["changed"]), ["BF547", "GUI/FONT1", "GUI/TRANS", "LUTS/PROCESS/LUTS"])
            dec, nodes = g.open_upd(q.read_bytes(), ST.key)
            bf, font, luts = (g.blob(dec, nodes[x]) for x in ("BF547", "GUI/FONT1", "LUTS/PROCESS/LUTS"))
            parts[tag] = (bf, font, luts)
            self.assertEqual(m9_pick.identify(luts, luts0), sel)
            self.assertFalse(lk.check_luts(luts, luts0) or m9_v20_font.check_font(font, self.base.leaf("GUI/FONT1")) or m9_pick.places(bf, self.base.leaf("BF547"), self.info))
            self.assertFalse({g.sha256(font), g.sha256(luts)} & registered)
            # what it says it is
            e = cat["edition"]
            self.assertIn(e["version"].encode() + b"\0", bf)
            self.assertIn(e["about"].encode() + b"\0", bf)
            by = {x["id"]: x for x in m9_pick.looks()}
            self.assertIn((e["tag"] + " " + sep[tag].join(by[i]["short"] for i in sel)).encode() + b"\0", font)
            for i in sel:
                self.assertIn(by[i]["label"].encode() + b"\0", bf)
            # its parts put together again are the package
            self.assertEqual(self.x20_variant(f"pm13_pick_{tag}_all", bf=bf, font=font, luts=luts).read_bytes(), q.read_bytes())
        (bf, font, luts), (bf_b, font_b, luts_b) = parts["a"], parts["b"]
        refused = {"parts of two picks, colour data": dict(bf=bf, font=font, luts=luts_b),
                   "parts of two picks, font": dict(bf=bf, font=font_b, luts=luts),
                   "parts of two picks, program": dict(bf=bf_b, font=font, luts=luts),
                   "XLAB 20's colour data": dict(bf=bf, font=font, luts=luts20),
                   "XLAB 20's font": dict(bf=bf, font=font20, luts=luts),
                   "the base's colour data": dict(bf=bf, font=font),
                   "the pick's colour data alone on XLAB 20": dict(luts=luts),
                   "the pick's font alone on XLAB 20": dict(font=font)}
        for where, o in (("a table", m9_v20.DATA_ROOMS[0][0] - m9_v20.B + 8), ("code", m9_v20.C1[0] - m9_v20.B + 8), ("elsewhere", 0x100)):
            bad = bytearray(bf)
            bad[o] ^= 0x01
            refused["one bit of the program, " + where] = dict(bf=bad, font=font, luts=luts)
            # the rule of places on its own: XLAB 20's rooms are places a pick may write, any other byte is not
            self.assertEqual(bool(m9_pick.places(bytes(bad), self.base.leaf("BF547"), self.info)), where == "elsewhere", where)
        bad = bytearray(font)
        bad[font.index(cat["edition"]["tag"].encode()) + 6] ^= 0x01
        refused["one bit of a description"] = dict(bf=bf, font=bad, luts=luts)
        bad = bytearray(luts)
        bad[lk.PLACES[4] + 40] ^= 0x01
        refused["one bit of a correction table"] = dict(bf=bf, font=font, luts=bad)
        # the same four looks at other look values, and one look twice: colour data that no pick has
        files = {}
        def look(i):
            d = files.setdefault(by[i]["file"], json.load(open(LAB / "film_looks" / by[i]["file"], encoding="utf-8")))
            l = next(x for x in d["looks"] if x["name"] == i)
            return {"name": i, "m": l["m"], "t": l["t"], "fix": bytes.fromhex(l["fix"])}
        a = ["PORTRA160", "VELVIA", "5219", "TX400"]
        self.assertEqual(lk.apply(luts0, {v: look(i) for v, i in zip(ed.VALUES, a)}), luts)
        swapped = lk.apply(luts0, {v: look(i) for v, i in zip(ed.VALUES, [a[0], a[2], a[1], a[3]])})
        twice = lk.apply(luts0, {v: look(i) for v, i in zip(ed.VALUES, [a[0], a[1], a[1], a[3]])})
        self.assertIsNone(m9_pick.identify(swapped, luts0))
        self.assertIsNone(m9_pick.identify(twice, luts0))
        refused["the looks at other values"] = dict(bf=bf, font=font, luts=swapped)
        refused["a look twice"] = dict(bf=bf, font=font, luts=twice)
        for n, (what, kw) in enumerate(refused.items()):
            self.assertEqual(gate(self.x20_variant(f"pm13_pick_no{n}", **kw))["verdict"], "FAIL", what)

    def test_xlab21_pick_whole_rooms(self):
        # Two of the 3060 picks put tables and texts on bytes of XLAB 20's rooms that no registered package uses (the layout is
        # first fit). The base is then recognised by the rooms as a whole (the owner 2026-12-26: "改门禁规则"); such a package
        # passes only as a pick that making its four looks again gives byte for byte. Everything else stays refused.
        import subprocess
        import m9_pick
        import m9_v20
        base_bf = self.base.leaf("BF547")
        slots, sets = self.info.get("bf547_text_slots", []), self.info.get("bf547_patch_sets", [])
        parts = {}
        for tag, sel in (("x", ["GOLD200", "C200", "5207", "5219"]), ("y", ["C200", "400H", "5207", "5219"])):
            q = TMP / f"pm13_pickroom_{tag}.upd"
            r = subprocess.run([sys.executable, str(LAB / "scripts" / "m9_pick.py"), "build"] + sel + [str(q)], capture_output=True, text=True)
            self.assertTrue(r.returncode == 0 and q.exists(), (tag, r.stdout[-400:], r.stderr[-400:]))
            res = gate(q, legacy=True)
            self.assertEqual((res["verdict"], res["level"], res["reference"], res["pick"]), ("PASS", "L3", "promax_v1.3", sel), tag)
            self.assertTrue(any("已登记各版用过的范围之外" in n for n in res["notes"]), tag)
            dec, nodes = g.open_upd(q.read_bytes(), ST.key)
            bf, font, luts = (g.blob(dec, nodes[x]) for x in ("BF547", "GUI/FONT1", "LUTS/PROCESS/LUTS"))
            parts[tag] = (bf, font, luts)
            self.assertFalse(g.same_outside_slots(base_bf, bf, slots, sets), tag)        # bytes outside what is registered ...
            self.assertFalse(m9_pick.places(bf, base_bf, self.info), tag)                # ... all of them inside the rooms
        bf, font, luts = parts["x"]
        # the bytes outside the registered places: where they are
        a, b = bytearray(bf), bytearray(base_bf)
        for o, n, _s in g.slot_ranges(slots):
            a[o:o + n] = b[o:o + n] = bytes(n)
        for o, old, _new, _s in g.patch_ranges(sets):
            a[o:o + len(old)] = b[o:o + len(old)] = bytes(len(old))
        out = [i for i in range(len(a)) if a[i] != b[i]]
        self.assertTrue(out and all(any(lo - m9_v20.B <= i < hi - m9_v20.B for lo, hi in m9_v20.DATA_ROOMS) for i in out))
        # a registered package's program with one byte there: recognised as built on v1.3, and refused
        dec, nodes = g.open_upd(self.x20_variant("pm13_pickroom_20").read_bytes(), ST.key)
        bf20 = g.blob(dec, nodes["BF547"])
        self.assertTrue(g.same_outside_slots(base_bf, bf20, slots, sets))
        bad20 = bytearray(bf20)
        bad20[out[-1]] ^= 0x01
        self.assertFalse(g.same_outside_slots(base_bf, bytes(bad20), slots, sets))
        res = gate(self.x20_variant("pm13_pickroom_20bad", bf=bad20))
        self.assertEqual((res["verdict"], res["reference"]), ("FAIL", "promax_v1.3"))
        self.assertTrue(any("登记的文字位置 / 补丁之外" in e for x in res["gates"] for e in x["errors"]))
        refused = {"this program on XLAB 20's font and colour data": dict(bf=bf),
                   "this program and font on XLAB 20's colour data": dict(bf=bf, font=font),
                   "this program and colour data on XLAB 20's font": dict(bf=bf, luts=luts),
                   "this program with the other pick's font and colour data": dict(bf=bf, font=parts["y"][1], luts=parts["y"][2])}
        for where, o in (("a room, outside the registered places", out[0]), ("a room, the last byte", m9_v20.DATA_ROOMS[2][1] - m9_v20.B - 1),
                         ("code", m9_v20.C2[0] - m9_v20.B + 8), ("elsewhere", 0x100)):
            bad = bytearray(bf)
            bad[o] ^= 0x01
            refused["one bit of the program, " + where] = dict(bf=bad, font=font, luts=luts)
        for n, (what, kw) in enumerate(refused.items()):
            self.assertEqual(gate(self.x20_variant(f"pm13_pickroom_no{n}", **kw))["verdict"], "FAIL", what)

    def test_pick_web_parts(self):
        # The parts a web page puts a pick together from (m9_pick.py web): the stretches of the four positions are exactly
        # the bytes the colour data rule lets a build write, and assemble() accepts nothing but the file the combo names.
        import hashlib
        import random
        import m9_pick
        import m9_v20_looks as lk
        spans = sorted((o, o + n) for k in (1, 2, 3, 4) for o, n in m9_pick.slot_spans(k, 0))
        self.assertTrue(all(a[1] <= b[0] for a, b in zip(spans, spans[1:])))
        own = bytearray(lk.SIZE)
        for lo, hi in spans:
            own[lo:hi] = b"\1" * (hi - lo)
        rule = bytearray(lk.SIZE)
        for lo, hi, _w in lk.spans():
            rule[lo:hi] = b"\1" * (hi - lo)
        self.assertEqual(own, rule)
        # two "packages" of random bytes that differ in the colour data, in two more places and in the last four bytes
        rnd = random.Random(21)
        off = 0x1000
        base = bytearray(rnd.getrandbits(8) for _ in range(off + lk.SIZE + 5000))
        want = bytearray(base)
        for k in (1, 2, 3, 4):
            for o, n in m9_pick.slot_spans(k, off):
                want[o:o + n] = bytes(rnd.getrandbits(8) for _ in range(n))
        for o in (10, 20, 100, len(want) - 300, len(want) - 2):
            want[o] ^= 0x5A
        base, want = bytes(base), bytes(want)
        slots = [m9_pick.pack(b"M9S1", b"", m9_pick.slot_spans(k, off), want) for k in (1, 2, 3, 4)]
        rest = m9_pick.diff_spans(want, base, 0, off) + m9_pick.diff_spans(want, base, off + lk.SIZE, len(want))
        self.assertEqual(rest, [(10, 11), (100, 1), (len(want) - 300, 1), (len(want) - 2, 1)])
        combo = m9_pick.pack(b"M9C1", hashlib.sha256(want).digest(), rest, want)
        self.assertEqual(m9_pick.assemble(base, slots, combo), want)
        self.assertEqual(m9_pick.unpack(combo, b"M9C1", 32)[0], hashlib.sha256(want).digest())
        other = m9_pick.pack(b"M9S1", b"", m9_pick.slot_spans(1, off), base)
        for bad in ((slots[:3], combo), ([other] + slots[1:], combo), (slots + [slots[0]], combo),
                    (slots, m9_pick.pack(b"M9C1", hashlib.sha256(want).digest(), rest[:-1], want)),
                    (slots, m9_pick.pack(b"M9C1", hashlib.sha256(base).digest(), rest, want)),
                    (slots, combo[:-1]), (slots, b"M9S1" + combo[4:])):
            with self.assertRaises(AssertionError):
                m9_pick.assemble(base, *bad)

    def test_gui_ram_rule(self):
        # fonts + word list must end before the memory of Pro Max v1.3's grain effect (0x175b000)
        ram = POLICY["gui_ram"]
        self.assertEqual(ram["room"]["promax_v1.3"], 0x175B000 - 0x141C700)
        sizes = [len(self.base.leaf(x)) for x in ("GUI/FONT1", "GUI/FONT2")]
        self.assertEqual(POLICY["trans_max_size"], (ram["room"]["promax_v1.3"] - sum((n + 31) & ~31 for n in sizes)) & ~31)
        p = self.x20_variant("pm13_x20_ram")
        used = gate(p)["gui_ram_used"]
        tight = json.loads(json.dumps(POLICY))
        tight["gui_ram"]["room"]["promax_v1.3"] = used - 32
        self.assertIn("G4", failed(g.run_gate(p, tight, legacy=False)))
        tight["gui_ram"]["room"]["promax_v1.3"] = used
        self.assertEqual(g.run_gate(p, tight, legacy=False)["verdict"], "PASS")
        tight["gui_ram"]["buffer"] = used - 32
        self.assertIn("G2", failed(g.run_gate(p, tight, legacy=False)))

    def test_xlab16_unchanged(self):
        import hashlib
        import m9_promax_l10n as l10n
        st, base, data = l10n.load_inputs(LAB / "l10n" / "promax16_l10n.json")
        dec, _t, _l = l10n.make(st, base, data)
        self.assertEqual(hashlib.sha256(g.seal_upd(dec, ST.key)).hexdigest()[:8], "f197316e")

    def test_xlab14_unchanged(self):
        import hashlib
        import m9_base12 as mb
        import m9_promax_l10n as l10n
        mb.restore()
        st, base, data = l10n.load_inputs(LAB / "l10n" / "promax12_l10n.json")
        dec, _t, _l = l10n.make(st, base, data)
        self.assertEqual(hashlib.sha256(g.seal_upd(dec, ST.key)).hexdigest()[:8], "d449c380")


class GateBase14(unittest.TestCase):
    """XLAB 22 on Pro Max v1.4 (2026-12-26). The fonts a package is compared with are not the file's: the Latin letters
    and digits are v1.3's again and FONT2 is 32768 bytes shorter (scripts/m9_v22_font.py, pinned in the policy). One patch
    set, applied whole; since 2026-12-27 four editions (Kodok, Fujifolm, black and white, sepia), each a whole set in its stead. No entry to upstream's C mode / self-timer mode page. No picks. Nothing of v1.4 has been on a camera."""

    V22 = "XLAB 22：XLAB 21 混合款的菜单、INFO 页、关于页和胶片页，装在 Pro Max v1.4 上"
    P = ("BF547", "GUI/FONT1", "GUI/FONT2", "GUI/TRANS", "LUTS/PROCESS/LUTS")

    @classmethod
    def setUpClass(cls):
        import subprocess
        cls.info = next(b for b in POLICY["bases"] if b["id"] == "promax_v1.4")
        cls.base = g.Base(cls.info, ST.key)
        cls.b13 = g.Base(next(b for b in POLICY["bases"] if b["id"] == "promax_v1.3"), ST.key)
        cls.P561 = next(p for p, n in cls.base.nodes.items() if p.startswith("BF561/") and not n["is_pwad"])   # a leaf of the other processor
        cls.P = cls.P + (cls.P561,)
        cls.file = {p: g.blob(cls.base.dec, cls.base.nodes[p]) for p in cls.P}       # the leaves as upstream's file has them
        # the XLAB 20 scripts read the edition once, so the package is built in a process of its own
        cls.pkg = TMP / "pm14_xlab22.upd"
        r = subprocess.run([sys.executable, str(LAB / "scripts" / "m9_promax_l10n.py"), "build", str(cls.pkg),
                            str(LAB / "l10n" / "promax22_l10n.json")], capture_output=True, text=True)
        assert r.returncode == 0 and cls.pkg.exists(), (r.stdout[-600:], r.stderr[-600:])
        cls.dec, cls.nodes = g.open_upd(cls.pkg.read_bytes(), ST.key)
        cls.x22 = {p: g.blob(cls.dec, cls.nodes[p]) for p in cls.P}

    def variant(self, name, **leaves):
        """XLAB 22 with leaves replaced: bf, font1, font2, trans, luts, bf561"""
        import m9_promax_l10n as l10n
        tree = l10n.parse_wad(self.dec)
        names = dict(bf="BF547", font1="GUI/FONT1", font2="GUI/FONT2", trans="GUI/TRANS", luts="LUTS/PROCESS/LUTS", bf561=self.P561)
        for k, val in leaves.items():
            l10n.set_leaf(tree, names[k], bytes(val))
        q = TMP / f"pm14_{name}.upd"
        q.write_bytes(g.seal_upd(l10n.build_wad(tree), ST.key))
        return q

    def test_xlab22_package(self):
        r = gate(self.pkg, legacy=True)
        self.assertEqual(r["verdict"], "PASS", [x for x in r["gates"] if x["errors"]])
        self.assertEqual((r["reference"], r["level"]), ("promax_v1.4", "L3"))
        self.assertEqual(sorted(r["changed"]), ["BF547", "GUI/FONT1", "GUI/TRANS", "LUTS/PROCESS/LUTS"])
        self.assertTrue(any("不是按文件里的原样" in n for n in r["notes"]))                 # the report says what it compared with
        self.assertTrue(any(self.V22 in n and "已整套应用" in n for n in r["notes"]))
        self.assertNotIn("pick", r)
        # FONT2 is the derived one, byte for byte; BF561 and the rest are upstream's
        self.assertEqual(self.x22["GUI/FONT2"], self.base.leaf("GUI/FONT2"))
        self.assertEqual(self.x22[self.P561], self.file[self.P561])
        # fonts and word list end before the grain effect's memory; the word list is above what the fonts of the file would allow
        ram = POLICY["gui_ram"]
        self.assertEqual(ram["room"]["promax_v1.4"], 0x175B000 - 0x141C700)
        self.assertLessEqual(r["gui_ram_used"], ram["room"]["promax_v1.4"])
        self.assertGreater(len(self.x22["GUI/TRANS"]), POLICY["trans_max_size"])
        self.assertLessEqual(len(self.x22["GUI/TRANS"]), self.info["trans_max_size"])
        sizes = [len(self.base.leaf(x)) for x in ("GUI/FONT1", "GUI/FONT2")]
        self.assertEqual(self.info["trans_max_size"], (ram["room"]["promax_v1.4"] - sum((n + 31) & ~31 for n in sizes)) & ~31)
        # what it says it is
        bf = self.x22["BF547"]
        # 2026-12-28 (the user): releases are numbered major.minor.patch and the camera shows the same number. XLAB 22 is
        # 2.2.0: the Firmware row reads v2.2.0, the about page's dot number is 2.2 (a point between the digits).
        self.assertEqual(bf[0xE9BC4 - 0x20000:0xE9BC4 - 0x20000 + 8], b"v2.2.0\0\0")
        import struct
        import m9_v17
        self.assertEqual(struct.unpack("<8H", m9_v17.digits("22")), (11, 0x38E, 0x451, 0x410, 0x208, 0x104, 0x082, 0x7DF))   # as it was
        cols, *rows = struct.unpack("<8H", m9_v17.digits("2.2"))
        self.assertEqual((cols, [f"{r:013b}"[::-1].replace("0", ".").replace("1", "#") for r in rows]), (13, [".###.....###.", "#...#...#...#", "....#.......#", "...#.......#.",
                                                                          "..#.......#..", ".#.......#...", "#####.#.#####"]))
        import m9_promax_l10n as l10n
        url = l10n.load_text(LAB / "l10n" / "promax22_l10n.json")["_qr_url"]
        desc = m9_v17.digits_desc("2.2", m9_v17.QR_X + m9_v17.qr_side(url) + m9_v17.QR_GAP)
        self.assertIn(desc, bf)                                              # the number the page draws: right of the code, on the bottom line
        x, y, c, n, pitch, size = struct.unpack("<6H", desc[:12])
        self.assertEqual((x + (c - 1) * pitch + size, y + (n - 1) * pitch + size, pitch, size), (300, m9_v17.DOT_BOTTOM, 10, 8))
        for bad in ("2.", ".2", "2.2.0", "222", "2,2", ""):
            with self.assertRaises(AssertionError):
                m9_v17.digits(bad)
        sets = [x for x in self.info["bf547_patch_sets"] if not x.get("release")]   # XLAB 22's own set, then one an edition in its stead (2.3.0's: GateRelease230)
        self.assertEqual(sets[0]["name"], self.V22)
        self.assertNotIn("alternative_to", sets[0])
        self.assertEqual([x.get("alternative_to") for x in sets[1:]], [self.V22] * 4)
        self.assertEqual(len({x["name"] for x in sets}), 5)
        for recs in (POLICY["font_variants"], POLICY["luts_variants"]):   # a font and a colour data file each, tied to its set
            mine = [x for x in recs if x.get("base") == "promax_v1.4" and not x.get("release")]
            self.assertEqual(sorted(x["with_set"] for x in mine), sorted(x["name"] for x in sets))
            self.assertEqual(len({x["sha256"] for x in mine}), 5)
        # the evidence on record says that nothing of it has been on a camera
        for text in (self.info["evidence"], self.info["bf547_patch_sets"][0]["evidence"], self.info["bf547_patch_sets"][0]["note"]):
            self.assertIn("113–141", text)

    def test_xlab22_editions(self):
        # 2026-12-27 (the user, through the main session): "四个胶片版本也做成 22 再公布". An edition of XLAB 22
        # (l10n/v22_editions.json) is XLAB 22 with the four looks, emblems and descriptions of an edition of XLAB 20:
        # registered whole in the stead of XLAB 22's set, with a font and a colour data file of its own, the three only
        # together. Everything else is XLAB 22's, byte for byte. Each is built in a process of its own.
        import subprocess
        import m9_v20_edition as ed
        import m9_v22_cells as vc
        all22 = ed.editions22()
        # mix22 is XLAB 22 itself (XLAB 21's mix with the new second lines); the other four are the editions
        self.assertEqual(all22["mix22"]["plain"], True)
        self.assertEqual((all22["mix22"]["of"], all22["mix22"]["data"], all22["mix22"]["set"], all22["mix22"]["text"]), ("", "lab.json", self.V22, "promax22_l10n.json"))
        eds = {n: e for n, e in all22.items() if not e.get("plain")}
        self.assertEqual(sorted(eds), ["fuji22", "kodak22", "mono22", "sepia22"])
        self.assertFalse(set(all22) & set(ed.editions()))                # the list that means Pro Max v1.3 has none of them
        # The second description line of the ten colour looks is XLAB 22's own (l10n/v22_desc_looks.json; the user through
        # the main session, 2026-12-27: "按新色彩改写", "按这稿定"): Kodok, Fujifolm and the mix have it, black and white
        # and sepia have no colour look and keep XLAB 20's lines.
        with open(LAB / "l10n" / "v22_desc_looks.json", encoding="utf-8") as f:
            lines2 = json.load(f)["looks"]
        self.assertEqual(sorted(lines2), sorted(["PORTRA160", "PORTRA400", "EKTAR", "GOLD200", "C200", "400H", "XTRA400", "VELVIA", "5207", "5219"]))
        self.assertEqual({n: e.get("second_lines") for n, e in all22.items()},
                         {"mix22": "v22_desc_looks.json", "kodak22": "v22_desc_looks.json", "fuji22": "v22_desc_looks.json", "mono22": None, "sepia22": None})
        self.assertEqual({k: v["zh_s"] for k, v in lines2.items()}, {                # the wording the user settled
            "PORTRA160": "柔和 色彩清淡 亮部偏暖", "PORTRA400": "柔和偏暖 肤色浓 蓝色淡", "EKTAR": "反差大 色彩浓 暗部偏冷", "GOLD200": "偏暖 红橙黄很浓 蓝色淡",
            "C200": "画面偏亮 橙黄和绿叶浓", "400H": "反差最低 最亮 色彩清淡", "XTRA400": "反差大 色彩很浓", "VELVIA": "反差最大 红蓝绿最浓",
            "5207": "暗部冷 亮部暖 橙黄浓", "5219": "暗冷亮暖最明显 绿色淡"})
        import m9_v20
        import m9_v20_font
        adv = m9_v20_font.advances(self.base.leaf("GUI/FONT1"))
        langs = ["en", "de", "fr", "it", "es", "jp", "zh", "zh_s", "ru"]
        for look, by in lines2.items():
            self.assertEqual(sorted(by), sorted(langs), look)
            for lang, text in by.items():                                    # every line fits its place in the font it is drawn with
                self.assertTrue(all(ord(c) in adv for c in text), (look, lang))
                self.assertLessEqual(sum(adv[ord(c)] for c in text), m9_v20.LINE_PX, (look, lang))
        old2 = {}                                                            # the second lines these replace, by look
        for name, e in all22.items():
            if e.get("second_lines"):
                with open(LAB / "l10n" / (f"v20_desc_{e['layout']}.json" if e["layout"] else "v20_desc.json"), encoding="utf-8") as f:
                    rows = json.load(f)
                for n, l in enumerate(e["looks"]):
                    old2.setdefault(l["look"], {}).update({lang: rows[lang][n][1] for lang in langs})
        self.assertEqual(sorted(old2), sorted(lines2))
        in_font = lambda font, text: (text.encode("utf-8") + b"\0") in font
        mine = lambda e: {t for l in e["looks"] for t in lines2[l["look"]].values()}
        mix_font = self.x22["GUI/FONT1"]
        for l in all22["mix22"]["looks"]:                                    # XLAB 22 itself
            for lang in langs:
                self.assertTrue(in_font(mix_font, lines2[l["look"]][lang]), (l["look"], lang))
                if old2[l["look"]][lang] not in mine(all22["mix22"]):
                    self.assertFalse(in_font(mix_font, old2[l["look"]][lang]), (l["look"], lang))
        self.assertEqual({n: (e["of"], e["data"], e["version"], e["about"]) for n, e in eds.items()},
                         {"kodak22": ("kodak", "lab.json", "v2.2.0K", "Kodok Edition"), "fuji22": ("fuji", "lab.json", "v2.2.0F", "Fujifolm Edition"),
                          "mono22": ("mono", "bw.json", "v2.2.0M", "Mono Edition"), "sepia22": ("sepia", "bw.json", "v2.2.0S", "Sepia Edition")})
        self.assertEqual({n: e["relabel"][1] for n, e in eds.items()}, {"kodak22": "v2.2.0K:", "fuji22": "v2.2.0F:", "mono22": "v2.2.0M:", "sepia22": "v2.2.0S:"})
        self.assertEqual((all22["mix22"]["version"], all22["mix22"]["about_version"]), ("v2.2.0", "2.2"))
        sets = {x["name"]: x for x in self.info["bf547_patch_sets"]}
        mix = self.x22
        rooms = [(lo, lo + n) for lo, n, _name in vc.ROOMS] + [vc.PN_ROOM]
        cut = lambda img, a, n: bytes(img[a - 0x20000:a - 0x20000 + n])
        applied = lambda res, name: any(n.startswith(f"BF547 补丁「{name}」已整套应用") for n in res["notes"])
        parts = {}
        for name, e in eds.items():
            q = TMP / f"pm14_x22_{name}.upd"
            r = subprocess.run([sys.executable, str(LAB / "scripts" / "m9_promax_l10n.py"), "build", str(q),
                                str(LAB / "l10n" / e["text"])], capture_output=True, text=True)
            self.assertTrue(r.returncode == 0 and q.exists(), (name, r.stdout[-400:], r.stderr[-400:]))
            res = gate(q, legacy=True)
            self.assertEqual((res["verdict"], res["level"], res["reference"]), ("PASS", "L3", "promax_v1.4"), name)
            self.assertEqual(sorted(res["changed"]), ["BF547", "GUI/FONT1", "GUI/TRANS", "LUTS/PROCESS/LUTS"])
            self.assertTrue(applied(res, e["set"]) and not applied(res, self.V22), name)     # its own set, not XLAB 22's
            self.assertNotIn("pick", res)
            dec, nodes = g.open_upd(q.read_bytes(), ST.key)
            x = {p: g.blob(dec, nodes[p]) for p in self.P}
            parts[name] = x
            rec = sets[e["set"]]
            self.assertEqual((rec["alternative_to"], rec["requires"], rec["edition"]), (self.V22, [], name))
            self.assertIn("113–141", rec["evidence"])                        # nothing of v1.4 has been on a camera
            self.assertEqual((e["layout"], e["about_version"], e["line"]), (e["of"], "2.2", "XLAB 22"))
            # what it says it is: the Firmware row's text, the about page's label, the tag in the film look row
            bf, font, luts = x["BF547"], x["GUI/FONT1"], x["LUTS/PROCESS/LUTS"]
            self.assertEqual(cut(bf, 0xE9BC4, 8), e["version"].encode() + b"\0")
            self.assertIn(e["about"].encode() + b"\0", bf)
            self.assertNotIn(e["about"].encode() + b"\0", mix["BF547"])
            self.assertEqual(bf.count(b"XLAB Version\0"), mix["BF547"].count(b"XLAB Version\0") - 1)
            self.assertIn(e["relabel"][1].encode(), font)
            self.assertNotIn(e["relabel"][0].encode(), font)
            for l in e["looks"]:                                             # the second lines: XLAB 22's, or XLAB 20's kept
                for lang in langs:
                    if e.get("second_lines"):
                        self.assertTrue(in_font(font, lines2[l["look"]][lang]), (name, l["look"], lang))
                        if old2[l["look"]][lang] not in mine(e):
                            self.assertFalse(in_font(font, old2[l["look"]][lang]), (name, l["look"], lang))
                    else:
                        self.assertNotIn(l["look"], lines2)
            # its font and its colour data are the registered ones, no other edition's and not XLAB 22's
            for recs, leaf in ((POLICY["font_variants"], font), (POLICY["luts_variants"], luts)):   # (2.3.0 has the same colour data: GateRelease230)
                self.assertEqual([y["with_set"] for y in recs if y["sha256"] == g.sha256(leaf) and not y.get("release")], [e["set"]])
            # the rest is XLAB 22: the texts, FONT2, the other processor; the main program but for the film page's tables,
            # the about page's label and the Firmware row's text - nothing of the INFO page's cursor, the keys or the
            # key-repeat fix differs
            for path in ("GUI/TRANS", "GUI/FONT2", self.P561):
                self.assertEqual(x[path], mix[path], (name, path))
            diff = [i + 0x20000 for i in range(len(bf)) if bf[i] != mix["BF547"][i]]
            self.assertTrue(0 < len(diff) <= 512, (name, len(diff)))
            self.assertFalse([a for a in diff if any(lo <= a < hi for lo, hi in rooms)])
            for a in (vc.ROOT_TABLE, vc.PN_KA_OTHER, vc.PN_KA_OTHER + 22, vc.PN_KEY_X + 16, vc.PN_HOOK, vc.RET0_WORD, *vc.REPEAT_WORDS):
                self.assertEqual(cut(bf, a, 4), cut(mix["BF547"], a, 4), (name, hex(a)))
                self.assertNotEqual(cut(bf, a, 4), cut(self.file["BF547"], a, 4), (name, hex(a)))   # and it is XLAB 22's, not upstream's
            # the three parts only together: each alone in XLAB 22, and XLAB 22's in the edition, is refused
            for tag, kw in (("program", dict(bf=bf)), ("font", dict(font1=font)), ("luts", dict(luts=luts)),
                            ("program_font", dict(bf=bf, font1=font)), ("program_luts", dict(bf=bf, luts=luts)),
                            ("font_luts", dict(font1=font, luts=luts))):
                self.assertEqual(gate(self.variant(f"x22_{name}_{tag}", **kw))["verdict"], "FAIL", (name, tag))
            self.assertEqual(gate(self.variant(f"x22_{name}_all", bf=bf, font1=font, luts=luts))["verdict"], "PASS", name)
            bad = bytearray(bf)                                              # one bit: no set of the family is there whole
            bad[int(rec["patches"][0]["addr"], 16) - 0x20000 + 8] ^= 0x01
            self.assertEqual(gate(self.variant(f"x22_{name}_bit", bf=bad, font1=font, luts=luts))["verdict"], "FAIL", name)
        # parts of two editions do not mix
        a, b = parts["kodak22"], parts["mono22"]
        for tag, kw in (("luts", dict(bf=a["BF547"], font1=a["GUI/FONT1"], luts=b["LUTS/PROCESS/LUTS"])),
                        ("font", dict(bf=a["BF547"], font1=b["GUI/FONT1"], luts=a["LUTS/PROCESS/LUTS"])),
                        ("program", dict(bf=b["BF547"], font1=a["GUI/FONT1"], luts=a["LUTS/PROCESS/LUTS"]))):
            self.assertEqual(gate(self.variant("x22_two_editions_" + tag, **kw))["verdict"], "FAIL", tag)
        # the packages in output/ are these, byte for byte (what the records name)
        for name, e in eds.items():
            out = OUT / f"m9_v1216_promax14_xlab_v22_{e['of']}.upd"
            if out.exists():
                self.assertEqual(out.read_bytes(), (TMP / f"pm14_x22_{name}.upd").read_bytes(), name)

    def test_derived_fonts(self):
        import m9_v20_font as vf
        import m9_v22_font as v22
        self.assertEqual(sorted(self.info["derived_leaves"]), ["GUI/FONT1", "GUI/FONT2"])
        self.assertEqual(self.info["latin_from"]["id"], "promax_v1.3")
        for leaf, shorter in (("GUI/FONT1", 0), ("GUI/FONT2", v22.SHRINK2)):
            new, old, res = self.file[leaf], self.b13.leaf(leaf), self.base.leaf(leaf)
            self.assertEqual(g.sha256(res), self.info["derived_leaves"][leaf])
            self.assertNotEqual(res, new)
            self.assertEqual(len(res), len(new) - shorter)
            cps = set(v22.which(new, old))
            self.assertEqual(len(cps), 90)
            self.assertTrue(all(cp < 0x3000 for cp in cps) and {ord(c) for c in "0123456789AZaz"} <= cps)
            (_tn, en), (_to, eo), (tr, er) = vf.entries(new), vf.entries(old), vf.entries(res)
            self.assertEqual(len(er), len(en))
            leica = lambda f, e: f[e[6]:e[6] + ((e[2] + 7) // 8) * e[3]] if e[2] and e[3] else b""
            smooth = lambda f, e: f[e[5]:e[5] + 4 + f[e[5] + 2] * f[e[5] + 3]] if e[5] else b""
            seen = bytearray(tr)
            for cp, e in enumerate(er):
                src, ref = (old, eo[cp]) if cp in cps else (new, en[cp])
                self.assertEqual(e[:5], en[cp][:4] + (ref[4],), hex(cp))               # box as in v1.4, advance as the source's
                self.assertEqual(leica(res, e), leica(new, en[cp]), hex(cp))
                self.assertEqual(smooth(res, e), smooth(src, ref), hex(cp))
                for off, pic in ((e[6], leica(res, e)), (e[5], smooth(res, e))):       # every picture below the table
                    if pic:                                                            # (an entry that draws nothing keeps its old word)
                        self.assertLessEqual(off + len(pic), tr)
                if e[5]:                                                               # no two smooth pictures on one byte
                    n = len(smooth(res, e))
                    if seen[e[5]] != 2:
                        self.assertFalse(any(seen[e[5]:e[5] + n]), hex(cp))
                        seen[e[5]:e[5] + n] = b"\2" * n
            if shorter:
                self.assertEqual(struct.unpack_from("<I", res, len(res) - 8)[0], struct.unpack_from("<I", new, len(new) - 8)[0] - shorter)
                self.assertEqual(shorter % 32, 0)
            self.assertEqual(res[-16:-8] + res[-4:], new[-16:-8] + new[-4:])
        # the digits are all one width again (the owner's INFO page and texts were laid out with those)
        adv = vf.advances(self.base.leaf("GUI/FONT1"))
        self.assertEqual({adv[ord(c)] for c in "0123456789"}, {vf.advances(self.b13.leaf("GUI/FONT1"))[ord("0")]})
        self.assertGreater(len({vf.advances(self.file["GUI/FONT1"])[ord(c)] for c in "0123456789"}), 1)
        # a pin that does not match: the base is not used, and the package is nobody's
        pol = json.loads(json.dumps(POLICY))
        b = next(x for x in pol["bases"] if x["id"] == "promax_v1.4")
        b["derived_leaves"]["GUI/FONT2"] = "0" * 64
        r = g.run_gate(self.pkg, pol, legacy=False)
        self.assertEqual(r["verdict"], "FAIL")
        self.assertEqual(r["reference"], "stock")
        self.assertTrue(any("promax_v1.4 不可用" in n for n in r["notes"]))

    def test_no_entry_to_c_mode(self):
        import m9_base12 as mb
        import m9_menu_tabs as mt
        mb.configure("v1.4")
        self.addCleanup(mb.restore)
        bf, b0 = self.x22["BF547"], self.file["BF547"]
        at = lambda img, a, fmt: struct.unpack_from(fmt, img, a - 0x20000)
        ids, a = [], mt.MAIN
        while at(bf, a, "<I")[0]:
            ids.append(at(bf, a, "<8I")[1]); a += mt.REC
        ids2, a = [], mt.T2
        while at(bf, a, "<I")[0]:
            ids2.append(at(bf, a, "<8I")[1]); a += mt.REC
        self.assertEqual((len(ids), len(ids2)), (32, 5))
        self.assertLess(a, mt.T2 + mt.T2_SLOTS * mt.REC)
        for gone in (0x10FD, 0x10FF, 0x10F7):                         # upstream's C mode, self-timer mode, INFO layout rows
            self.assertNotIn(gone, ids + ids2)
        self.assertIn(0x10FE, ids2)                                    # "Exposure fix" is on the page "Image quality"
        self.assertNotIn(mt.ID_PANEL, ids + ids2)                      # since 2026-12-27 no row opens the panel's setup page
        self.assertEqual(bf[mt.T_PANEL - 0x20000:mt.T_PANEL - 0x20000 + 13], b"DELETE panel\0")   # its name stays where it was
        # mode 3 (the page with those rows) is never set: the menu starts in mode 1, and the way back from the panel's setup
        # page (which nothing opens now) no longer goes through the routine that sets mode 3
        self.assertEqual(at(b0, mt.FM_MODE, "<I")[0], 0)
        self.assertEqual(at(bf, mt.FM_MODE, "<I")[0], 1)
        self.assertEqual((b0[mt.OPEN14_TEST - 0x20000:mt.OPEN14_TEST - 0x20000 + 2].hex(), bf[mt.OPEN14_TEST - 0x20000:mt.OPEN14_TEST - 0x20000 + 2].hex()),
                         ("400c", "480c"))
        self.assertTrue(mt._refs(b0, mt.BACK14, mt.BACK14 + 2))
        self.assertEqual(mt._refs(bf, mt.BACK14, mt.BACK14 + 2), [])
        # the gate: the same package with that one test as upstream has it is refused (the set is whole or not there)
        bad = bytearray(bf)
        bad[mt.OPEN14_TEST - 0x20000:mt.OPEN14_TEST - 0x20000 + 2] = bytes.fromhex("400c")
        self.assertEqual(gate(self.variant("x22_mode0", bf=bad))["verdict"], "FAIL")
        # the INFO page: v1.4's slots hold the panel's routines, in XLAB 22 as well; six jumps inside them are XLAB's
        # (one of the six sits in the stretch m9_v22_cells writes anew: there the jump is two words on). Since 2026-12-27
        # ("改成进菜单") the two jumps a key takes when it is not the cursor's go to ikey, which is Leica's INFO key
        # routine for every key but MENU (test_xlab22_info_cells reads ikey's bytes)
        import m9_v22_cells as vc
        ikey = vc.assemble()[0]["ikey"]
        via_ikey = [vc.PN_KA_OTHER + 22]
        for slot, now, _what in mb.PANEL_SLOTS:
            self.assertEqual(at(bf, slot, "<I")[0], now)
        moved = [pc for pc, _o, _n, _w in mb.INFO_JUMPS if vc.PN_KEY_X <= pc < vc.PN_KEY_END]
        self.assertEqual(moved, [0x8DC0A])
        for pc, old, new, _what in mb.INFO_JUMPS:
            self.assertEqual(b0[pc - 0x20000:pc - 0x20000 + 4], mb.jump_l(pc, old))
            if pc not in moved:
                self.assertEqual(bf[pc - 0x20000:pc - 0x20000 + 4], mb.jump_l(pc, ikey if pc in via_ikey else new))
        span = bf[vc.PN_KEY_X - 0x20000:vc.PN_KEY_END - 0x20000]
        hits = [vc.PN_KEY_X + i for i in range(0, len(span) - 3, 2) if span[i:i + 4] == mb.jump_l(vc.PN_KEY_X + i, ikey)]
        self.assertEqual(len(hits), 1)

    def test_xlab22_info_cells(self):
        """2026-12-27 (the user: "用甲，原位改"; "DEL 键不应该有什么反馈"): the quick controls are a cursor on XLAB's INFO page
        (scripts/m9_v22_cells.py). DELETE opens nothing. Emulator evidence only, like everything on v1.4."""
        import subprocess
        import m9_base12 as mb
        import m9_info_dots as dots
        import m9_menu_tabs as mt
        import m9_v22_cells as vc
        bf, b0 = self.x22["BF547"], self.file["BF547"]
        cut = lambda img, a, n: img[a - 0x20000:a - 0x20000 + n]
        target = lambda img, pc: pc + 2 * (((cut(img, pc, 1)[0] << 16 | struct.unpack("<H", cut(img, pc + 2, 2))[0]) ^ 0x800000) - 0x800000)
        src = json.loads((LAB / "l10n" / "promax22_l10n.json").read_text(encoding="utf-8"))
        self.assertEqual((src["_bf547_info_dots"], src["_bf547_v22_cells"]), ("4c", True))
        # DELETE: the root's entry and the INFO page's key slot both hand the key to Leica's own routines at once
        self.assertEqual(cut(bf, vc.Q_KEYS, 4), mb.jump_l(vc.Q_KEYS, vc.ROOT_X))
        self.assertEqual(cut(bf, vc.IKEY_X, 4), mb.jump_l(vc.IKEY_X, vc.INFO_KEY))
        for a in (vc.Q_KEYS, vc.IKEY_X):
            self.assertNotEqual(cut(b0, a, 4), cut(bf, a, 4))
        # with the page at rest only up and down open the cursor: the two key letters are tested in the new stretch, 'x' is not
        span = cut(bf, vc.PN_KEY_X, vc.PN_KEY_END - vc.PN_KEY_X)
        imm = [struct.unpack_from("<H", span, i + 2)[0] for i in range(0, len(span) - 3, 2) if span[i] == 0x23 and span[i + 1] == 0xE1]   # R3 = imm (Z)
        self.assertEqual(sorted(imm), sorted(map(ord, "ud")))
        # up / down move, left / right change (upstream: the other way round), and no function turns the direction round
        for a, old, new in vc.KEYS:
            self.assertEqual((cut(b0, a + 2, 1)[0], cut(bf, a + 2, 1)[0]), (old, new))
        self.assertEqual({(chr(o), chr(n)) for _a, o, n in vc.KEYS}, {("u", "l"), ("d", "r"), ("l", "u"), ("r", "d")})
        self.assertEqual((cut(b0, vc.STEP_MASK + 2, 2), cut(bf, vc.STEP_MASK + 2, 2)), (bytes.fromhex("155a"), b"\0\0"))
        # the five cells, in this order, always: film look, ISO, lens, white balance, exposure compensation
        self.assertEqual(cut(bf, vc.ORDER, 12)[:5], bytes([8, 0, 5, 1, 2]))
        self.assertEqual(sorted(cut(bf, vc.ORDER, 12)), sorted(cut(b0, vc.ORDER, 12)))
        self.assertEqual(struct.unpack("<2I", cut(bf, vc.CFG, 8)), (vc.CFG_NEW, 5))
        self.assertEqual(vc.CFG_NEW & 0x1F, 0x1F)
        self.assertEqual(cut(bf, vc.RING, 5), bytes([8, 0, 5, 1, 2]))
        self.assertEqual([r[0] for r in vc.ADJ], [8, 0, 5, 1, 2])
        # the picture: upstream's panel draw, panel open, goes to new code, which lies where the panel's own drawing
        # subroutines were (nothing calls them once pd_draw is not called); the end of XLAB 17's INFO additions goes on to the cells
        rooms = [(lo, lo + n) for lo, n, _name in vc.ROOMS] + [vc.PN_ROOM]
        self.assertEqual(cut(bf, vc.PN_HOOK, 2)[1], 0xE2)
        self.assertTrue(any(lo <= target(bf, vc.PN_HOOK) < hi for lo, hi in rooms))
        self.assertNotEqual(cut(bf, vc.PD_CALL, 4), cut(b0, vc.PD_CALL, 4))
        dead = [(lo, lo + n) for lo, n, _name in vc.DEAD]              # pd_set: dead as well, it still jumps to where pd_zh was
        self.assertEqual(dead, [(0x2CBDC, 0x2CBDC + 40)])
        for lo, hi in dead:
            self.assertEqual([pc for pc, _t in mt._refs(bf, lo, hi) if not any(a <= pc < b for a, b in rooms + dead)], [])
        outside = sorted({(pc, t) for lo, hi in rooms for pc, t in mt._refs(bf, lo, hi) if not any(a <= pc < b for a, b in rooms + dead)})
        # the ways in: panel open (adj), the INFO page's end (cells), and since "改成进菜单" the two key exits (ikey) and
        # the root before its key table (rmenu)
        lab = vc.assemble()[0]
        self.assertEqual(len(outside), 5, [(hex(pc), hex(t)) for pc, t in outside])
        self.assertEqual({(pc, t) for pc, t in outside if t in (lab["adj"], lab["ikey"], lab["rmenu"])},
                         {(vc.PN_HOOK, lab["adj"]), (vc.PN_KEY_X + 16, lab["ikey"]), (vc.PN_KA_OTHER + 22, lab["ikey"]), (vc.ROOT_TABLE, lab["rmenu"])})
        self.assertEqual([t for _pc, t in outside if t not in (lab["adj"], lab["ikey"], lab["rmenu"])], [lab["cells"]])
        self.assertEqual([cut(bf, pc, 2)[1] for pc, _t in outside], [0xE2] * 5)       # all JUMP.L
        # the third row: two dividers, three cells, each wide enough for what stands in it
        x1, x2 = dots.CELL_X
        self.assertEqual(dots.LAYOUT["4c"], dots.LAYOUT["4m"])
        fm = g._font_map(self.x22["GUI/FONT1"])
        tw = lambda t: sum(fm.get(ord(c), 0) for c in t) + 1           # as the firmware measures it
        self.assertTrue(tw("28 f/2.8 11809") <= x1 - 6 - (dots.X0 + 8))  # the lens cell: the longest name that is not cut
        self.assertTrue(tw("24 f/2.8 ASPH.") <= x1 - 6 - (dots.X0 + 8))
        self.assertTrue(tw("10700 K") <= x2 - 6 - (x1 + 6))            # the white balance cell: a Kelvin figure
        # exposure compensation is a ruler (2026-12-27, the user: "改一下曝光改为曝光尺子"): 19 ticks, a third of a stop each,
        # between the cursor's bar and the page's edge; the value comes from Leica's setting 0x4001 (0 = -3 .. 18 = +3)
        self.assertEqual((vc.EV_ID, vc.RULER_N, 1 << vc.RULER_SHIFT), (0x4001, 19, 4))
        self.assertTrue(x2 + 2 + vc.BAR_W + 3 <= vc.RULER_X - 1 and vc.RULER_X + vc.RULER_W + 1 <= dots.X1 - 3)
        opts = [struct.unpack_from("<2I", b0, 0xE73E0 - 0x20000 + 20 * i) for i in range(19)]   # text, value, three more words
        self.assertEqual([v for _t, v in opts], list(range(19)))
        text = lambda a: bytes(b0[a - 0x20000:b0.index(b"\0", a - 0x20000)])
        self.assertEqual((text(opts[0][0]), text(opts[9][0])[-2:], text(opts[18][0])), (b"-3", b"\xb10", b"+3"))
        self.assertNotIn("ev", vc.CELLS)                               # no text cell for it any more
        # ... with figures above the ticks (the user: "加上一些数字吧"): -3 at the left end, 0 over the middle, +3 at the right
        # end; in the ruler's own dot figures, 3 x 5 points, a point one pixel, 2 from point to point (the user on the
        # menu font there: "曝光的字体还需要打磨，现在突兀", and of the styles shown: "我觉得 D不错")
        self.assertEqual([t for t, _x in vc.RULER_NUM], ["-3", "0", "+3"])
        self.assertEqual((vc.RULER_PITCH, vc.RULER_ADV, vc.RULER_NUM_W("0"), vc.RULER_NUM_W("-3")), (2, 8, 5, 13))
        self.assertEqual(vc.RULER_GLYPH, {"-": "000 000 111 000 000", "+": "000 010 111 010 000", "0": "111 101 101 101 111", "3": "111 001 111 001 111"})
        ends = [(x, x + vc.RULER_NUM_W(t) - 1) for t, x in vc.RULER_NUM]
        self.assertTrue(ends[0][0] == vc.RULER_X and ends[2][1] == vc.RULER_X + vc.RULER_W - 1)   # flush with the first and the last tick
        self.assertTrue(ends[0][1] + 4 <= ends[1][0] and ends[1][1] + 4 <= ends[2][0])
        tick = vc.RULER_X + (vc.RULER_N // 2 << vc.RULER_SHIFT)           # the middle tick: this column and the next
        self.assertEqual(abs(ends[1][0] + ends[1][1] - (2 * tick + 1)), 1)   # the 0 is over it (5 wide over 2: half a pixel off)
        self.assertTrue(vc.RULER_NUM_Y + 4 * vc.RULER_PITCH < vc.RULER_Y - vc.RULER_MARK[1] + vc.RULER_MARK[2])   # the figures end above the red mark
        self.assertTrue(vc.RULER_NUM_Y > vc.ROW3 + 3)                     # and start below the row's line
        lab22 = vc.assemble()[0]
        tab = cut(bf, lab22["rn_tab"], 32)                               # five figures: x from the cell's edge, five rows; then the end
        want = b"".join(bytes([x + vc.RULER_ADV * i - x2] + [int(r, 2) << 5 for r in vc.RULER_GLYPH[c].split()])
                        for t, x in vc.RULER_NUM for i, c in enumerate(t)) + b"\0\0"
        self.assertEqual(tab, want)
        self.assertEqual([tab[6 * i] + x2 for i in range(5)], [233, 241, 267, 294, 302])
        code = cut(bf, lab22["rnum"], 98)
        calls = [i for i in range(0, 94, 2) if code[i:i + 4] == bytes(mt._far(lab22["rnum"] + i, vc.FILLR, call=True))]
        self.assertEqual(len(calls), 1)                                   # one call: the rectangle routine, a point 1 x 1
        self.assertEqual(code[calls[0] - 4:calls[0]], bytes.fromhex("0a60" "0b60"))     # R2 = 1; R3 = 1
        self.assertEqual(code[-10:], bytes.fromhex("0060" "01e80000" "a305" "1000"))    # R0 = 0; UNLINK; (R7:4, P5:3) = [SP++]; RTS
        # with the cursor on, a key that is no arrow, no wheel and not DELETE closes it and goes to the INFO page's own
        # routine (2026-12-27, the user: "改成直接生效"): upstream's "not INFO -> swallow" branch is gone, the rest is upstream's
        a = vc.PN_KA_OTHER
        self.assertEqual((cut(b0, a - 2, 4), cut(bf, a - 2, 4)), (bytes.fromhex("1a08f013"), bytes.fromhex("1a080000")))
        self.assertEqual(cut(bf, a + 2, 20), cut(b0, a + 2, 20))
        self.assertEqual(target(bf, a + 6), 0xD3DEC)                    # CALL pn_close: flag off, timer stopped
        # MENU, SET and PLAY on the INFO page act as on the dark screen (the user: "改成进菜单", "SET 和 PLAY 也改成直接生效").
        # Both ways out of the cursor's key code go to ikey: MENU answers -12 (Leica's root then takes its own "open the
        # menu" routine, which has a case for the INFO page), SET and PLAY answer DIRECT, the rest is Leica's routine.
        # Leica's root, before its key table, goes to rmenu: on DIRECT it calls its own "back to the main state" first.
        stock = ST.leaf("BF547")
        labels, _regs = vc.assemble()
        ikey, rmenu = labels["ikey"], labels["rmenu"]
        self.assertEqual(cut(bf, a + 22, 4), mb.jump_l(a + 22, ikey))
        self.assertEqual(cut(bf, vc.PN_KEY_X + 16, 4), mb.jump_l(vc.PN_KEY_X + 16, ikey))   # page at rest, not up / down
        code = cut(bf, ikey, 40)
        self.assertEqual(code[:26], bytes.fromhex("4b43" "22e16d00" "1308" "0b18" "22e17300" "1308" "0918" "22e17600" "1308" "0518"))
        self.assertEqual(code[26:30], mb.jump_l(ikey + 26, vc.INFO_KEY))
        self.assertEqual(code[30:34], bytes.fromhex("a063" "1000"))                          # MENU: R0 = -12; RTS
        self.assertEqual(code[34:40], bytes.fromhex("20e10081" "1000"))                      # SET, PLAY: R0 = -0x7f00; RTS
        self.assertEqual((vc.MENU_ANSWER, vc.DIRECT), (-12, -0x7F00))
        self.assertEqual(cut(b0, vc.ROOT_TABLE, 4), bytes.fromhex("20e1adff"))               # R0 = -0x53 (X)
        self.assertEqual(cut(bf, vc.ROOT_TABLE, 4), mb.jump_l(vc.ROOT_TABLE, rmenu))
        code = cut(bf, rmenu, 22)
        self.assertEqual(code[:8], bytes.fromhex("20e10081" "0708" "0410"))                  # R0 = -0x7f00; CC = R7 == R0; IF !CC
        self.assertEqual(code[8:10], bytes.fromhex("0630"))                                  # R0 = R6 (the root)
        self.assertEqual(code[10:14], bytes(mt._far(rmenu + 10, vc.ROOT_MAIN, call=True)))
        self.assertEqual(code[14:18], bytes.fromhex("20e1adff"))                             # the instruction replaced
        self.assertEqual(code[18:22], mb.jump_l(rmenu + 18, vc.ROOT_TABLE + 4))
        # all of Leica's root that is involved is Leica's: the key routine up to the table, the table and its three entries,
        # "back to the main state", "MENU opens the menu" with its case for the INFO page; and Leica's INFO key routine
        for lo, hi in ((0x497DC, vc.ROOT_TABLE), (vc.ROOT_TABLE + 4, 0x49BC0), (vc.ROOT_MAIN, vc.ROOT_MAIN + 54), (vc.ROOT_MENU_OPEN, 0x48BA0),
                       (0xE89FC, 0xE89FC + 32), (0xE8AC0, 0xE8AC0 + 4 * 37), (vc.INFO_KEY, vc.INFO_KEY + 54)):
            self.assertEqual(cut(bf, lo, hi - lo), cut(stock, lo, hi - lo), hex(lo))
        self.assertEqual(struct.unpack("<I", cut(bf, 0xE89FC + 4 * 6, 4))[0], vc.ROOT_MENU_INFO)
        self.assertEqual({k: struct.unpack("<I", cut(bf, 0xE8AC0 + 4 * (ord(k) - 0x53), 4))[0] for k in "msv"}, vc.ROOT_KEYS)
        # two of Leica's stubs that Pro Max v1.4 wrote over while tables still point to them: a held arrow key ended in
        # an undefined instruction at 0x5771c in the emulator (Leica's 1.216 and Pro Max v1.3 do not). XLAB 22 points the
        # tables at twins with the same bytes; what upstream wrote stays.
        word = lambda img, a: struct.unpack("<I", cut(img, a, 4))[0]
        every = lambda img, t: [a for a in range(0xE8000, 0x20000 + len(img) - 3, 4) if word(img, a) == t]
        for old, new, words, stub in ((vc.REPEAT_OLD, vc.REPEAT_NEW, list(vc.REPEAT_WORDS), vc.STUB_M12), (vc.RET0_OLD, vc.RET0_NEW, [vc.RET0_WORD], vc.STUB_0)):
            self.assertEqual(cut(stock, old, 14), stub)                 # what Leica has there
            self.assertNotEqual(cut(b0, old, 14), stub)                 # upstream v1.4 wrote over it ...
            self.assertEqual(every(b0, old), words)                     # ... and these words still lead there
            self.assertEqual(every(stock, old), words)
            self.assertEqual((cut(stock, new, 14), cut(bf, new, 14)), (stub, stub))   # the twin: the same bytes, whole
            self.assertEqual(every(bf, old), [])                        # XLAB 22: nothing leads to the overwritten one
            for w in words:
                self.assertEqual(word(bf, w), new)
            self.assertEqual(cut(bf, old, 64), cut(b0, old, 64))        # upstream's bytes are left alone
        self.assertEqual(len(vc.REPEAT_WORDS), 26)
        self.assertIn(b"Self-timer saved", cut(b0, vc.REPEAT_OLD, 24))
        bad = bytearray(bf)
        o = vc.REPEAT_WORDS[0] - 0x20000
        bad[o:o + 4] = struct.pack("<I", vc.REPEAT_OLD)                 # one table word as upstream has it is not XLAB 22
        self.assertEqual(gate(self.variant("x22_repeat_word", bf=bad))["verdict"], "FAIL")
        # the gate: one site as upstream has it (DELETE opening the panel again) is not XLAB 22
        bad = bytearray(bf)
        bad[vc.Q_KEYS - 0x20000:vc.Q_KEYS - 0x20000 + 4] = cut(b0, vc.Q_KEYS, 4)
        self.assertEqual(gate(self.variant("x22_delete_opens", bf=bad))["verdict"], "FAIL")
        # the build: the cells need their layout
        for name, change in (("no4c", {"_bf547_info_dots": "4m"}),):
            d = dict(src, **change)
            d["_from"] = str(LAB / "l10n" / src["_from"])
            q = TMP / f"pm14_{name}.json"
            q.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            out = TMP / f"pm14_{name}.upd"
            r = subprocess.run([sys.executable, str(LAB / "scripts" / "m9_promax_l10n.py"), "build", str(out), str(q)], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertFalse(out.exists())
            self.assertIn("4c", r.stdout + r.stderr)

    def test_xlab22_texts(self):
        new = {l["name"]: {p["src"]: p["dst"] for p in l["pairs"]} for l in tt.parse_trans(self.x22["GUI/TRANS"])["languages"] if not l.get("empty")}
        ref = {l["name"]: {p["src"]: p["dst"] for p in l["pairs"]} for l in tt.parse_trans(self.file["GUI/TRANS"])["languages"] if not l.get("empty")}
        added = [k for k in ref["zh_s.qm"] if k not in ref["de.qm"] and k in new["de.qm"] and k in
                 ("DELETE panel", "Hold DELETE", "Functions", "Exposure fix", "Exp. fix", "Profile", "Cancel", "C mode", "Timer")]
        self.assertEqual(len(added), 9)
        for lang in ("de.qm", "fr.qm", "it.qm", "es.qm", "jp.qm", "ru.qm"):
            for k in ("DELETE panel", "Hold DELETE", "Functions", "Exposure fix", "Exp. fix", "Cancel", "Ready",
                      "Lens cap on, dial to 1/30 s\nReady: 3 shots by itself", "Taking picture 2 of 3\nLeave the lens cap on"):
                self.assertIn(k, new[lang], (lang, k))
                self.assertNotEqual(new[lang][k], k, (lang, k))
            for k in ("Got it", "Lens cap on, ISO 400, 1/30 s\nShoot 3 DNG", "\nCap on, ISO 400, 1/30: 3 DNG"):   # v1.4 has them no more
                self.assertNotIn(k, new[lang], (lang, k))
            self.assertNotIn("WB shift", new[lang])
        self.assertEqual(new["de.qm"]["Ready"], "Bereit")
        for lang in ("zh.qm", "zh_s.qm"):                              # upstream's new wording stays where XLAB has none of its own
            self.assertEqual(new[lang]["Enhanced AWB"], ref[lang]["Enhanced AWB"])
            self.assertEqual(new[lang]["DELETE panel"], ref[lang]["DELETE panel"])
        # the DELETE panel's own labels for two items: the words of the menu rows with a space behind, in the program as
        # strings of their own, pointed at by the panel's item table only; every language has them, at most 82 px wide
        # (a cell of the panel's setup page), and the menu rows keep their long ones
        import m9_menu_tabs as mt
        bf, b0 = self.x22["BF547"], self.file["BF547"]
        fm = g._font_map(self.x22["GUI/FONT1"])
        for i, sid, label in mt.PANEL_SHORT:
            lab0, id0 = struct.unpack_from("<2I", b0, mt.PANEL_TAB - 0x20000 + i * 16)
            lab, sid1 = struct.unpack_from("<2I", bf, mt.PANEL_TAB - 0x20000 + i * 16)
            self.assertEqual((id0, sid1), (sid, sid))
            self.assertEqual(b0[lab0 - 0x20000:lab0 - 0x20000 + len(label) + 1], label.encode() + b"\0")
            self.assertEqual(bf[lab - 1 - 0x20000:lab - 0x20000 + len(label) + 2], b"\0" + label.encode() + b" \0")
            self.assertTrue(mt.N1 <= lab < mt.N1_CODE_END)
            for lang in new:
                self.assertIn(label + " ", new[lang], (lang, label))
                self.assertIn(label, new[lang], (lang, label))
                self.assertLessEqual(sum(fm.get(ord(c), 0) for c in new[lang][label + " "]), 82, (lang, label))
            self.assertNotIn(label + " ", ref["zh_s.qm"])
            self.assertEqual(new["zh_s.qm"][label + " "], new["zh_s.qm"][label])
        # a text file made "_from" another: tables merge key by key, null takes a key out
        import m9_promax_l10n as l10n
        src = json.loads((LAB / "l10n" / "promax22_l10n.json").read_text(encoding="utf-8"))
        self.assertEqual((src["_from"], src["_base"], src["_edition"], src["_about_version"]), ("promax20_l10n.json", "promax_v1.4", "mix22", "2.2"))
        self.assertIsNone(src["de.qm"]["Got it"])
        self.assertEqual(l10n.PM_BASES["promax_v1.4"], "v1.4")

    def test_xlab22_refuses_changed_or_lone(self):
        f, x = self.file, self.x22
        self.assertEqual(gate(self.variant("x22_same"))["verdict"], "PASS")
        cases = {
            "font2_upstream": dict(font2=f["GUI/FONT2"]),              # the new typeface, and the word list no longer fits
            "font1_upstream": dict(font1=f["GUI/FONT1"]),
            "font1_derived": dict(font1=self.base.leaf("GUI/FONT1")),  # the set without its font
            "luts_upstream": dict(luts=f["LUTS/PROCESS/LUTS"]),        # the set without its colour data
            "bf_upstream": dict(bf=f["BF547"]),                        # font and colour data without the set
            "bf561": dict(bf561=bytes([f[self.P561][0] ^ 1]) + f[self.P561][1:]),
        }
        bit = bytearray(x["BF547"])
        bit[int(self.info["bf547_patch_sets"][0]["patches"][3]["addr"], 16) - 0x20000] ^= 0x01
        cases["bf_bit"] = dict(bf=bit)
        font_bit = bytearray(x["GUI/FONT2"])
        font_bit[100] ^= 0x01
        cases["font2_bit"] = dict(font2=font_bit)
        luts13 = bytearray(x["LUTS/PROCESS/LUTS"][:len(self.b13.leaf("LUTS/PROCESS/LUTS"))])
        cases["luts_v13_size"] = dict(luts=luts13)
        for name, kw in cases.items():
            r = gate(self.variant("x22_" + name, **kw))
            self.assertEqual(r["verdict"], "FAIL", name)
            self.assertNotIn("pick", r, name)
        # upstream's own file: its fonts are not the ones this base stands for, so the gate does not pass it either
        r = gate(Path(self.base.path))
        self.assertEqual((r["verdict"], r["reference"]), ("FAIL", "promax_v1.4"))
        self.assertEqual(sorted(r["changed"]), ["GUI/FONT1", "GUI/FONT2"])
        # no picks on this base
        self.assertIs(self.info["picks"], False)
        # the memory rule
        tight = json.loads(json.dumps(POLICY))
        used = gate(self.pkg)["gui_ram_used"]
        tight["gui_ram"]["room"]["promax_v1.4"] = used - 32
        self.assertIn("G4", failed(g.run_gate(self.pkg, tight, legacy=False)))
        tight["gui_ram"]["room"]["promax_v1.4"] = used
        next(b for b in tight["bases"] if b["id"] == "promax_v1.4")["trans_max_size"] = len(x["GUI/TRANS"]) - 32
        self.assertIn("G5", failed(g.run_gate(self.pkg, tight, legacy=False)))

    def test_v13_registration_keeps_v14(self):
        # scripts/m9_register_v13.py writes the lists of fonts and colour data again; what belongs to another base stays
        src = (LAB / "scripts" / "m9_register_v13.py").read_text(encoding="utf-8")
        self.assertIn('if x.get("base") != "promax_v1.3"] + [{', src)
        self.assertIn('room=dict(pol.get("gui_ram", {}).get("room", {}), **GUI_RAM["room"])', src)
        self.assertTrue(any(r.get("base") == "promax_v1.3" for r in POLICY["luts_variants"]))
        self.assertTrue(any(r.get("base") == "promax_v1.4" for r in POLICY["luts_variants"]))


class GateRelease230(unittest.TestCase):
    """XLAB 2.3.0 (2026-12-28; the user on the trial in the emulator: "采用，做成 2.3.0"): the five packages of 2.2.0 with the
    menu in another order (m9_menu_tabs.PAGES23). What the menu is, is read out of the package here, not out of the script.
    2.2.0 is published: its five sets stay registered, its packages go on passing. Of 2.3.0 only the mix has been on a camera
    (2026-12-28, the user: "刷过了，正常", nothing item by item)."""

    V22 = GateBase14.V22
    P = GateBase14.P
    PAGES = [("Film simulation", ["Film look", "Monochrome", "Grain effect", "Date print"]),
             ("Color", ["Color saturation", "Color saturation", "Contrast", "Sharpening", "Enhanced AWB", "WB shift", "Color managem."]),
             ("Image quality", ["DR optimizer", "Exposure fix", "High ISO NR", "High quality JPG", "DNG setup"]),
             ("Exposure", ["AUTO ISO setup", "Exp. comp. setup", "Bracketing setup", "Bracketing setup", "Flash sync", "Auto slow sync"]),
             ("Shooting", ["Self timer", "Advance", "Lens detection", "Save user profile"]),
             ("Camera", ["Auto power off", "Acoustic signal", "Date", "Time", "Language"]),
             ("Service", ["Sensor cleaning", "Pixel mapping", "Reset", "Firmware"]),
             ("Card & display", ["Format SD card", "Folder managem.", "USB connection", "Auto review", "Histogram", "Monitor brightness"])]
    ICONS = ["film", "color", "quality", "exposure", "shooting", "camera", "service", "display"]

    @classmethod
    def setUpClass(cls):
        import subprocess
        import m9_v20_edition as ed
        cls.info = next(b for b in POLICY["bases"] if b["id"] == "promax_v1.4")
        cls.e22, cls.e23 = ({n[:-2]: e for n, e in eds.items()} for eds in (ed.editions22(), ed.editions23()))
        # built anew, each in a process of its own (two at a time); 2.2.0's are the published files where they are at hand
        jobs = [(f"{v}_{n}", e["text"]) for v, eds in (("22", cls.e22), ("23", cls.e23)) for n, e in eds.items()]
        cls.pkg = {}
        for i in range(0, len(jobs), 2):
            run = []
            for key, text in jobs[i:i + 2]:
                cls.pkg[key] = TMP / f"rel230_{key}.upd"
                run.append(subprocess.Popen([sys.executable, str(LAB / "scripts" / "m9_promax_l10n.py"), "build", str(cls.pkg[key]), str(LAB / "l10n" / text)],
                                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True))
            for q in run:
                out, _ = q.communicate()
                assert q.returncode == 0, out[-800:]
        cls.dec, cls.x = {}, {}
        for key, q in cls.pkg.items():
            cls.dec[key], nodes = g.open_upd(q.read_bytes(), ST.key)
            cls.P561 = next(p for p, n in nodes.items() if p.startswith("BF561/") and not n["is_pwad"])
            cls.x[key] = {p: g.blob(cls.dec[key], nodes[p]) for p in cls.P + (cls.P561,)}

    def menu(self, bf):
        """[(title, first entry, end, [labels])] of the eight pages and the names of their icons, from the program's own tables"""
        import m9_icons
        words = lambda a, n: struct.unpack_from(f"<{n}I", bf, a - 0x20000)
        text = lambda a: bytes(bf[a - 0x20000:bf.index(b"\0", a - 0x20000)]).decode("latin-1")
        inside = lambda a: 0x20000 <= a < 0x20000 + len(bf)
        tabs, icons = [], []
        where = {}
        for name, data in m9_icons.load().items():
            i = bf.find(data) if len(data) == 64 else -1
            if i >= 0:
                where[i + 0x20000] = name
        for o in range(0, len(bf) - 128, 4):
            t = struct.unpack_from("<32I", bf, o)
            if t[3::4].count(0xC0A84) == 1 and t[3::4].count(0xC0A94) == 1 and all(map(inside, t[3::4])):   # the two titles Pro Max has itself
                tabs.append(t)
            if all(x in where for x in t[:8]):
                icons.append([where[x] for x in t[:8]])
        self.assertEqual((len(tabs), len(icons)), (1, 1))
        t = tabs[0]
        return [(text(t[4 * i + 3]), t[4 * i + 1], t[4 * i + 2], [text(words(a, 1)[0]) for a in range(t[4 * i + 1], t[4 * i + 2], 32)]) for i in range(8)], icons[0]

    def test_menu_order(self):
        words = lambda bf, a: struct.unpack_from("<8I", bf, a - 0x20000)
        for n in self.e23:
            bf, b22 = self.x[f"23_{n}"]["BF547"], self.x[f"22_{n}"]["BF547"]
            pages, icons = self.menu(bf)
            self.assertEqual([(t, rows) for t, _lo, _hi, rows in pages], self.PAGES, n)
            self.assertEqual(icons, self.ICONS, n)
            # 2.2.0's menu is what it was
            old, old_icons = self.menu(b22)
            self.assertEqual([t for t, *_ in old], ["Color", "Image quality", "Film simulation", "Exposure", "Shooting", "Display & card", "Camera", "Service"])
            self.assertEqual(old_icons, ["color", "quality", "film", "exposure", "shooting", "display", "camera", "service"])
            # nothing is lost or added: the same entries (setting, state, profile mask, list), only their places differ;
            # the film page's second row has another name
            ents = lambda img, pg: sorted(words(img, a)[1:6] for _t, lo, hi, _r in pg for a in range(lo, hi, 32))
            strip = lambda rows: sorted(r[:4] for r in rows)                    # (the list pointer of a row of XLAB's own moves with the strings)
            self.assertEqual(strip(ents(bf, pages)), strip(ents(b22, old)), n)
            # Format SD card is the first row of the last page (MENU, one press to the left, SET) and its entry is the one 2.2.0 has
            fmt = words(bf, pages[7][1])
            self.assertEqual(fmt[1], 0x1021)
            self.assertIn(fmt, [words(b22, a) for a in range(old[5][1], old[5][2], 32)])
            # the hint under the rows belongs to the film page: "R6 == 1" (2.2.0: 3)
            self.assertEqual((struct.unpack_from("<H", bf, 0x60D54 - 0x20000)[0], struct.unpack_from("<H", b22, 0x60D54 - 0x20000)[0]), (0x0C06 | 1 << 3, 0x0C06 | 3 << 3))
            self.assertIn(b"Monochrome\0", bf)
            self.assertNotIn(b"Monochrome\0", b22)

    def test_texts(self):
        import m9_v17
        for n in self.e23:
            langs = {l["name"]: {q["src"]: q["dst"] for q in l["pairs"]} for l in tt.parse_trans(self.x[f"23_{n}"]["GUI/TRANS"])["languages"] if not l.get("empty")}
            old = {l["name"]: {q["src"]: q["dst"] for q in l["pairs"]} for l in tt.parse_trans(self.x[f"22_{n}"]["GUI/TRANS"])["languages"] if not l.get("empty")}
            self.assertEqual(len(langs), 8)
            f1 = g._font_map(self.x[f"23_{n}"]["GUI/FONT1"])
            for lang, pairs in langs.items():
                self.assertEqual(set(pairs) ^ set(old[lang]), {"Monochrome", "Card & display", "Display & card"}, (n, lang))
                self.assertEqual({k: v for k, v in pairs.items() if k in old[lang]}, {k: v for k, v in old[lang].items() if k in pairs}, (n, lang))
                for t, _rows in self.PAGES:                                 # every title between the icon and the page marks
                    self.assertTrue(all(ord(c) in f1 for c in pairs[t]), (lang, t))
                    self.assertLessEqual(sum(f1[ord(c)] for c in pairs[t]), m9_v17.TITLE_MAX_PX, (lang, t))
            for lang in ("zh_s.qm", "zh.qm"):                               # four characters each
                self.assertEqual([len(langs[lang][t]) for t, _r in self.PAGES], [4] * 8, lang)
            self.assertEqual((langs["zh_s.qm"]["Card & display"], langs["zh_s.qm"]["Monochrome"]), ("存储显示", "单色"))

    def test_packages(self):
        import m9_promax_l10n as l10n
        import m9_v17
        url = l10n.load_text(LAB / "l10n" / "promax23_l10n.json")["_qr_url"]
        sets = {x["name"]: x for x in self.info["bf547_patch_sets"]}
        self.assertEqual([x.get("release") for x in self.info["bf547_patch_sets"]], [None] * 5 + ["2.3.0"] * 5)
        self.assertEqual({n: (e["version"], e["about_version"], e.get("relabel", ["", ""])[1]) for n, e in self.e23.items()},
                         {"mix": ("v2.3.0", "2.3", ""), "kodak": ("v2.3.0K", "2.3", "v2.3.0K:"), "fuji": ("v2.3.0F", "2.3", "v2.3.0F:"),
                          "mono": ("v2.3.0M", "2.3", "v2.3.0M:"), "sepia": ("v2.3.0S", "2.3", "v2.3.0S:")})
        applied = lambda res: [x for x in sets if any(m.startswith(f"BF547 补丁「{x}」已整套应用") for m in res["notes"])]
        for n, e in self.e23.items():
            res = gate(self.pkg["23_" + n], legacy=True)
            self.assertEqual((res["verdict"], res["level"], res["reference"]), ("PASS", "L3", "promax_v1.4"), n)
            self.assertEqual(applied(res), [e["set"]], n)
            rec = sets[e["set"]]
            self.assertEqual((rec["alternative_to"], rec["requires"]), (self.V22, []))
            for part in ("113–141", "四个胶片版本没有上过相机"):
                self.assertIn(part, rec["evidence"])
            new, old = self.x["23_" + n], self.x["22_" + n]
            bf = new["BF547"]
            self.assertEqual(bf[0xE9BC4 - 0x20000:0xE9BC4 - 0x20000 + 8], e["version"].encode().ljust(8, b"\0"))
            for number, there in (("2.3", True), ("2.2", False)):          # the about page's number, as the page draws it
                self.assertIs(m9_v17.digits_desc(number, m9_v17.QR_X + m9_v17.qr_side(url) + m9_v17.QR_GAP) in bf, there, (n, number))
            # the picture is 2.2.0's: colour data, FONT2, the other processor the same; FONT1 but for the tag in one line
            for path in ("LUTS/PROCESS/LUTS", "GUI/FONT2", self.P561):
                self.assertEqual(new[path], old[path], (n, path))
            if n == "mix":
                self.assertEqual(new["GUI/FONT1"], old["GUI/FONT1"])
            else:
                tag22, tag23 = (d[n]["relabel"][1].encode() for d in (self.e22, self.e23))
                self.assertEqual(new["GUI/FONT1"], old["GUI/FONT1"].replace(tag22, tag23), n)
                self.assertGreaterEqual(old["GUI/FONT1"].count(tag22), 1)
            # 2.2.0 passes as before and is the file that was published
            res = gate(self.pkg["22_" + n], legacy=False)
            self.assertEqual((res["verdict"], applied(res)), ("PASS", [self.e22[n]["set"]]), n)
            self.assertEqual(g.sha256(self.pkg["22_" + n].read_bytes()),
                             {"mix": "f9d2328dae3a33a3fc350088afc961154b6a2fbbed952ea0592096d8265f6a4e", "kodak": "1d93a0085bfadeb130ad2b5861954acf9a3f65aa41ed13fbfce60ed1e370fe63",
                              "fuji": "80d873fb502a0f01010da979890989a4f93012bb43306231506f444c8df8486e", "mono": "8ee1ec925e449085e508c5059634a6b27c1df307f6c2cf7830255b3f74713cfe",
                              "sepia": "be90c44146f766e3e3f7bfbc4ab674007a0c7955f0a5b5e49e0ec08bb85a0a99"}[n])
            out = OUT / f"m9_v1216_promax14_xlab_v2.3.0{'' if n == 'mix' else '_' + n}.upd"
            if out.exists():                                                # the packages in output/ are these, byte for byte
                self.assertEqual(out.read_bytes(), self.pkg["23_" + n].read_bytes(), n)

    def test_refuses_changed_or_mixed(self):
        import m9_promax_l10n as l10n

        def verdict(name, start, **leaves):
            tree = l10n.parse_wad(self.dec[start])
            for k, val in leaves.items():
                l10n.set_leaf(tree, dict(bf="BF547", font="GUI/FONT1", luts="LUTS/PROCESS/LUTS")[k], bytes(val))
            q = TMP / f"rel230_v_{name}.upd"
            q.write_bytes(g.seal_upd(l10n.build_wad(tree), ST.key))
            r = gate(q)["verdict"]
            q.unlink()
            return r
        x = self.x
        mono, kodak = x["23_mono"], x["23_kodak"]
        self.assertEqual(verdict("same", "23_kodak"), "PASS")
        # half of 2.2.0's menu, half of 2.3.0's: the main table of the one in the program of the other
        half = bytearray(kodak["BF547"])
        half[0x2AEC8 - 0x20000:0x2AEC8 - 0x20000 + 38 * 32] = x["22_kodak"]["BF547"][0x2AEC8 - 0x20000:0x2AEC8 - 0x20000 + 38 * 32]
        self.assertNotEqual(bytes(half), kodak["BF547"])
        bit = bytearray(kodak["BF547"])
        bit[0x2AEC8 - 0x20000 + 4] ^= 0x01
        for name, start, kw in (("half", "23_kodak", dict(bf=half)), ("bit", "23_kodak", dict(bf=bit)),
                                ("font_of_mono", "23_kodak", dict(font=mono["GUI/FONT1"])), ("luts_of_mono", "23_kodak", dict(luts=mono["LUTS/PROCESS/LUTS"])),
                                ("program_of_mono", "23_kodak", dict(bf=mono["BF547"])), ("font_of_220", "23_kodak", dict(font=x["22_kodak"]["GUI/FONT1"])),
                                ("program_in_220", "22_kodak", dict(bf=kodak["BF547"]))):
            self.assertEqual(verdict(name, start, **kw), "FAIL", name)

    def test_switch_is_off_by_itself(self):
        import m9_menu_tabs as mt
        for name in ("promax22_l10n.json", "promax21_l10n.json", "promax20_l10n.json"):
            self.assertNotIn("_bf547_menu_order23", json.loads((LAB / "l10n" / name).read_text(encoding="utf-8")))
        with self.assertRaises(AssertionError):                             # not on Pro Max v1.2 / v1.3
            self.assertFalse(mt.V14)
            mt.order23(True)


class CardPrep(unittest.TestCase):
    def setUp(self):
        self.card = Path(tempfile.mkdtemp(prefix="m9card_"))
        cp.LOG = TMP / "flash_log.jsonl"

    def test_refuses_failing_package(self):
        bad = TMP / "card_badcrc.upd"
        raw = bytearray(Path(POLICY["rollback_package"]).read_bytes())
        raw[-1] ^= 0xFF
        bad.write_bytes(raw)
        with self.assertRaises(cp.Refuse):
            cp.prep_upd(bad, self.card, test_dir=True)
        self.assertFalse((self.card / cp.CARD_NAME).exists())

    def test_incomplete_build_needs_ack(self):
        v5 = OUT / "m9_v1216_v5_awb_bal_menu_zh.upd"
        with self.assertRaises(cp.Refuse):
            cp.prep_upd(v5, self.card, test_dir=True)
        self.assertFalse((self.card / cp.CARD_NAME).exists())
        e = cp.prep_upd(v5, self.card, test_dir=True, ack_known_issues=True)
        self.assertEqual(e["hardware_status"], "incomplete")

    def test_writes_passing_package_and_reads_back(self):
        src = Path(POLICY["rollback_package"])
        e = cp.prep_upd(src, self.card, test_dir=True)
        self.assertEqual(e["readback"], "OK")
        self.assertEqual(cp.sha256_file(self.card / cp.CARD_NAME), POLICY["stock"]["sha256"])

    def test_refuses_when_card_has_other_upd(self):
        (self.card / "m9.upd").write_bytes(b"x")
        with self.assertRaises(cp.Refuse):
            cp.prep_upd(Path(POLICY["rollback_package"]), self.card, test_dir=True)

    def test_dbgcmd_allowlist(self):
        with self.assertRaises(cp.Refuse):
            cp.prep_dbgcmd(["ep 0 0"], self.card, test_dir=True)
        cp.prep_dbgcmd(["song"], self.card, test_dir=True)
        self.assertIn("song", (self.card / cp.DBG_NAME).read_text())

    def test_test_dir_cannot_be_real_volume(self):
        with self.assertRaises(cp.Refuse):
            cp.check_volume(Path("/Volumes/Macintosh HD"), test_dir=True)


class SweepTmp(unittest.TestCase):
    """the temp folders of stopped runs are removed at the next start; a running run's folder and other things stay"""

    def test_sweep_tmp(self):
        root = TMP / "sweep_root"; root.mkdir()
        mk = lambda name: (root / name).mkdir() or root / name
        dead = mk("m9gate_dead"); (dead / "owner.pid").write_text("999999999"); (dead / "big.upd").write_bytes(b"x" * 100)
        mine = mk("m9gate_mine"); (mine / "owner.pid").write_text(str(os.getpid()))
        fresh = mk("m9gate_fresh")                                     # no pid file yet: a run that is just starting
        old = mk("m9gate_old"); os.utime(old, (time.time() - 90000,) * 2)
        oldpid = mk("m9gate_oldpid"); (oldpid / "owner.pid").write_text(str(os.getpid())); os.utime(oldpid, (time.time() - 90000,) * 2)
        other = mk("other_old"); os.utime(other, (time.time() - 90000,) * 2)
        junk = mk("m9gate_junk"); (junk / "owner.pid").write_text("not a number")
        afile = root / "m9gate_file"; afile.write_text("a file, not a folder")
        target = mk("link_target"); (target / "keep.txt").write_text("keep")
        link = root / "m9gate_link"; link.symlink_to(target, target_is_directory=True)
        gone = sweep_tmp(root)
        self.assertEqual(sorted(d.name for d in gone), ["m9gate_dead", "m9gate_old", "m9gate_oldpid"])
        self.assertEqual(sorted(d.name for d in root.iterdir()),
                         ["link_target", "m9gate_file", "m9gate_fresh", "m9gate_junk", "m9gate_link", "m9gate_mine", "other_old"])
        self.assertTrue((target / "keep.txt").is_file())
        self.assertTrue(TMP.is_dir() and (TMP / "owner.pid").read_text() == str(os.getpid()))   # this run's own folder


if __name__ == "__main__":
    unittest.main(verbosity=2)
