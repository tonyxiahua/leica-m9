#!/usr/bin/env python3
"""
刷前门禁与写卡脚本的自动测试：每个"坏包"都必须被拦下，"好包"必须放行，写卡必须先过门禁。

  python3 -m unittest tests/test_safety_gate.py -v
"""

from __future__ import annotations

import json
import struct
import sys
import atexit
import shutil
import tempfile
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
TMP = Path(tempfile.mkdtemp(prefix="m9gate_"))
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
                                str(LAB / "l10n" / f"promax20_{name}_l10n.json")], capture_output=True, text=True)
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
            self.assertIn(e["about"].encode() + b"\0", bf)
            self.assertEqual(bf.count(b"XLAB Version\0"), b11.count(b"XLAB Version\0") - 1)      # the other one is XLAB 16's, unused
            self.assertNotIn(e["about"].encode() + b"\0", b11)
            # the looks are other looks, 800T is the base's: the film-look rule passes, and 800T's bytes are XLAB 20's
            self.assertNotIn(g.sha256(luts), seen | {g.sha256(luts20)})
            seen.add(g.sha256(luts))
            self.assertEqual(g.sha256(font), next(x["sha256"] for x in POLICY["font_variants"] if x.get("with_set") == e["set"]))
            self.assertEqual(g.sha256(luts), next(x["sha256"] for x in POLICY["luts_variants"] if x.get("with_set") == e["set"]))
            # the three parts only together: each alone on XLAB 20, and XLAB 20's in the edition, is refused
            for tag, kw in (("program", dict(bf=bf)), ("font", dict(font=font)), ("luts", dict(luts=luts)),
                            ("program_font", dict(bf=bf, font=font)), ("program_luts", dict(bf=bf, luts=luts)),
                            ("font_luts", dict(font=font, luts=luts))):
                self.assertEqual(gate(self.x20_variant(f"pm13_x20_{name}_{tag}", **kw))["verdict"], "FAIL", (name, tag))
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
