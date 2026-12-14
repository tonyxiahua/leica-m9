#!/usr/bin/env python3
"""
纯 L2 构建：只改 GUI/TRANS（00_TRANS.bin），直接从官方原包构建，不读 extracted_mod/。

输出与官方相同的整包格式（完整 RULES，其余分段与官方逐字节一致），这是 v4/v5 实机刷写走过的格式。
构建完立即跑门禁；门禁不通过则删除产物。

  python3 scripts/m9_build_l2.py <overrides.json> <out.upd>
overrides.json：{"lang_overrides": {"zh_s.qm": {"英文键": "新文案", ...}, ...}}
（output/m9_multilang_ux_overrides.json 可直接使用）
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))

import m9_gate as g  # noqa: E402
import m9_trans_tool as tt  # noqa: E402


def build_l2(lang_overrides: dict[str, dict[str, str]], out: Path, run_gate: bool = True) -> dict | None:
    policy = g.load_policy()
    st = g.Stock(policy)
    node = st.nodes["GUI/TRANS"]
    stock_trans = st.leaf("GUI/TRANS")
    parsed = tt.parse_trans(stock_trans)
    known = {l["name"]: {p["src"] for p in l["pairs"]} for l in parsed["languages"] if not l.get("empty")}
    for lang, mp in lang_overrides.items():
        if lang not in known:
            raise ValueError(f"未知语言槽 {lang}")
        missing = [k for k in mp if k not in known[lang]]
        if missing:
            raise ValueError(f"{lang} 中不存在的英文键：{missing[:5]}")
    new_trans = tt.build_trans(parsed, lang_overrides=lang_overrides, target_size=len(stock_trans))
    dec = bytearray(st.dec)
    dec[node["off"] : node["off"] + node["size"]] = new_trans
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(g.seal_upd(bytes(dec), st.key))
    if not run_gate:
        return None
    res = g.run_gate(out)
    g.write_receipt(res)
    g.print_report(res)
    if res["verdict"] != "PASS":
        out.unlink()
        print(f"门禁 FAIL，已删除 {out}")
    return res


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    res = build_l2(data.get("lang_overrides", data), Path(sys.argv[2]))
    return 0 if res and res["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
