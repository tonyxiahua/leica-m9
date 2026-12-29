#!/usr/bin/env python3
"""Copy the publishable part of the lab into the `xlab/` directory of a checkout of the fork.

    python3 scripts/m9_publish_repo.py REPO_DIR        # e.g. repo/leica-m9
Copies scripts, text data, safety policy, tests, docs and the screenshot sheets; nothing derived from
Leica's firmware files (no .upd, no extracted parts, no key), no photos, no card logs. The notes on Pro Max v1.4
(notes/promax_v1.4 here) go to xlab/notes/promax_v1.4/, because xlab/.gitignore keeps /bases out. Absolute paths of
this machine are rewritten to paths relative to xlab/, and the run stops if any is left.
It does not commit or push.
"""
import shutil
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
HOME = str(Path.home())
REWRITE = [                                       # longest first
    (f"{HOME}/Downloads/m9_firmware_lab/", ""),
    (f"{HOME}/Downloads/m9_firmware_lab", "."),
    (f"{HOME}/Downloads/m9-1_216.upd", "firmware/m9-1_216.upd"),
    ("bases/" + "promax_v1.4_notes", "notes/promax_v1.4"),       # see PLACE
]
SCRIPTS = """m9_gate m9_acceptance_test m9_lut_sim m9_trans_tool m9_card_prep m9_build_l2 m9_unpack m9_repack
m9_verify_upd m9_film_looks m9_film_reference m9_promax_l10n m9_info_i18n m9_info_iso m9_info_grid m9_info_dots
m9_info_meter m9_menu_order m9_base12 m9_emu_drive m9_emu_langs m9_emu_update m9_emu_sheet m9_emu_objcopy m9_publish_repo
m9_register_v13 m9_menu_tabs m9_about m9_wordmark m9_emu_tabs m9_emu_info_states m9_v17 m9_icons m9_emu_v17 m9_qr m9_github_release m9_emu_demo m9_demo_video m9_web_model m9_web_compare m9_web_wall m9_web_still
m9_v20 m9_v20_edition m9_v20_font m9_v20_looks m9_v20_pieces m9_rooms bfin_disasm m9_emu_v20 m9_pick
m9_vision3 m9_vision3_samples m9_fuji m9_kodak m9_bw
m9_v22_cells m9_v22_font m9_register_v14 m9_emu_v22""".split()
EDITIONS = ("", "_kodak", "_fuji", "_mono", "_sepia")           # XLAB 20 and its four editions
V20 = ([f"l10n/promax20{e}_l10n.json" for e in EDITIONS] + [f"l10n/v20_{n}{e}.json" for n in ("desc", "pieces") for e in EDITIONS]
       + ["l10n/v20_editions.json"] + [f"l10n/promax21{e}_l10n.json" for e in ("", "_kodak", "_fuji")]    # and XLAB 21's three
       + ["l10n/v21_catalog.json"])                                                                        # the looks of a pick (m9_pick.py)
# XLAB 22 (on Pro Max v1.4) and its four editions: the text files, the list of editions, the second description lines of
# the ten colour looks (v22_desc_looks.json), and the notes on taking v1.4 in
# (the plan with what was checked and what was not, the digests of upstream's steps 88-141, the read-only comparison scripts).
# The scripts are in SCRIPTS: m9_v22_cells (the INFO page's cursor and keys), m9_v22_font (the fonts the base stands for),
# m9_register_v14 (the base and the five patch sets in the policy), m9_emu_v22 (the emulator walk).
# In the repository xlab/.gitignore keeps /bases out (the base packages are made from Leica's firmware), so the notes
# are placed beside it, in xlab/notes/promax_v1.4/, and the published texts name that place (PLACE, and REWRITE below).
NOTES14 = "bases/" + "promax_v1.4_notes"
PLACE = [(NOTES14 + "/", "notes/promax_v1.4/")]            # lab path -> path under xlab/, where it is not the same
V22 = ([f"l10n/promax22{e}_l10n.json" for e in EDITIONS] + ["l10n/v22_editions.json", "l10n/v22_desc_looks.json"]
       + [f"{NOTES14}/{n}" for n in ("PLAN.md", "digest_88_111.md", "digest_112_141.md")]
       + [f"{NOTES14}/v14_{n}.py" for n in ("check_release", "compare_base", "diff", "hits", "notes", "overlap", "rooms")])
# XLAB 2.3.0 (2.2.0 with the menu pages in a new order): the text files and the list of its editions
V23 = [f"l10n/promax23{e}_l10n.json" for e in EDITIONS] + ["l10n/v23_editions.json"]
FILES = [f"scripts/{n}.py" for n in SCRIPTS] + [
    "scripts/m9_bfdis.c", "scripts/m9_m16dis.c", "scripts/m9_qr_read.swift",
    "l10n/promax_l10n.json", "l10n/promax12_l10n.json", "l10n/promax13_l10n.json", "l10n/promax16_l10n.json",
    "l10n/promax17_l10n.json", "l10n/promax18_l10n.json", "l10n/promax19_l10n.json", "l10n/xlab_icons.txt", "l10n/xlab_film_wordmark.txt", "l10n/README.md",
    "safety/m9_safety_policy.json", "safety/README.md",
    "tests/test_safety_gate.py",
    "film_looks/looks.json", "film_looks/README.md", "film_reference/SPEKTRAFILM_LICENSE.txt",
    # XLAB 20: the look data (vision3, fuji, kodak: derived from spektrafilm's profiles, CC BY-SA 4.0; bw: from data sheets)
    "film_looks/vision3.json", "film_looks/fuji.json", "film_looks/kodak.json", "film_looks/bw.json", "film_looks/lab.json", "film_looks/LICENSE.md",
    "emu_lab/README.md", "emu_lab/m9hle_mcu_info.patch",
] + V20 + V22 + V23
TEXT = {".py", ".c", ".json", ".md", ".txt", ".patch", ".swift"}


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    repo = Path(sys.argv[1]).resolve()
    if not (repo / ".git").exists() or not (repo / "tools" / "bfasm.py").exists():
        print(f"{repo} is not a checkout of the Pro Max repository")
        return 1
    out = repo / "xlab"
    files = [LAB / f for f in FILES] + sorted((LAB / "emu_lab" / "shots").glob("*.png")) + sorted((LAB / "emu_lab" / "shots").glob("*.gif"))
    left, n = [], 0
    for src in files:
        rel = src.relative_to(LAB).as_posix()
        for a, b in PLACE:
            if rel.startswith(a):
                rel = b + rel[len(a):]
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix in TEXT:
            s = src.read_text(encoding="utf-8")
            for a, b in REWRITE:
                s = s.replace(a, b)
            if HOME in s or "/" + "Users/" in s or Path.home().name in s:
                left.append(str(src.relative_to(LAB)))
            dst.write_text(s, encoding="utf-8")
        else:
            shutil.copyfile(src, dst)
        n += 1
    print(f"{n} files -> {out}")
    if left:
        print("paths or names of this machine are still in:", ", ".join(left))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
