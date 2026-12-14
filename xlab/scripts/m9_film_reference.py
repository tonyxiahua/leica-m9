#!/usr/bin/env python3
"""Extract manufacturer-datasheet film data (as digitised by spektrafilm) into
film_reference/, and derive the neutral display tone curves that the M9's
single shared tone curve will later be fitted to.

Only the JSON profile files are read; no spektrafilm code is imported or run.
Profiles are CC BY-SA 4.0 (Andrea Volpato, spektrafilm); everything written
here is a modified subset and stays CC BY-SA 4.0 (see film_reference/README.md).

Derivation (simplified, stated in the output):
  negative film -> print: per channel, print log-exposure = k_c - D_neg,c(logE),
      k_c chosen so scene mid-grey (logE = 0) prints to density 0.75 above
      paper base; display = 10^-D_print. Spectral cross-talk between the
      negative dyes and the paper sensitivities is ignored.
  reversal film: display = 10^-D (density above base), normalised so base = 1.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "third_party/spektrafilm/src/spektrafilm/data/profiles"
OUT = ROOT / "film_reference"
STOCKS = ["kodak_portra_400", "kodak_ektar_100", "kodak_vision3_500t",
          "fujifilm_pro_400h", "fujifilm_c200", "fujifilm_provia_100f", "fujifilm_velvia_100"]
PRINT_GREY_D = 0.75
SAMPLES = [round(-3.0 + i * 0.1, 2) for i in range(61)]  # scene logE rel. mid-grey, -3..+3


def interp(xs, ys, x):
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    lo, hi = 0, len(xs) - 1
    while hi - lo > 1:
        m = (lo + hi) // 2
        if xs[m] <= x:
            lo = m
        else:
            hi = m
    t = (x - xs[lo]) / (xs[hi] - xs[lo])
    return ys[lo] + t * (ys[hi] - ys[lo])


def inverse(xs, ys, y):
    """x where monotone-increasing ys reaches y."""
    for i in range(1, len(xs)):
        if ys[i] >= y:
            y0, y1 = ys[i - 1], ys[i]
            return xs[i - 1] + (xs[i] - xs[i - 1]) * ((y - y0) / (y1 - y0) if y1 != y0 else 0)
    return xs[-1]


def srgb(v):
    v = max(0.0, min(1.0, v))
    return 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


def load(stock):
    return json.load(open(SRC / f"{stock}.json", encoding="utf-8"))


def display_curves(film, paper):
    d = film["data"]
    le = d["log_exposure"]
    ch = [[r[c] for r in d["density_curves"]] for c in range(3)]
    out = []
    if film["info"]["type"] == "positive":
        for c in range(3):
            out.append([10 ** -interp(le, ch[c], x) for x in SAMPLES])
        return out, "reversal: 10^-D"
    pd = paper["data"]
    ple = pd["log_exposure"]
    pch = [[r[c] for r in pd["density_curves"]] for c in range(3)]
    for c in range(3):
        k = inverse(ple, pch[c], PRINT_GREY_D) + interp(le, ch[c], 0.0)
        out.append([10 ** -interp(ple, pch[c], k - interp(le, ch[c], x)) for x in SAMPLES])
    return out, f"negative -> {paper['info']['stock']} (grey prints to D {PRINT_GREY_D})"


def metrics(film, disp):
    d = film["data"]
    le = d["log_exposure"]
    gam = []
    for c in range(3):
        y = [r[c] for r in d["density_curves"]]
        gam.append(round(abs(interp(le, y, 0.5) - interp(le, y, -0.5)), 3))
    neutral = [sum(disp[c][i] for c in range(3)) / 3 for i in range(len(SAMPLES))]
    spread = max(max(disp[c][i] for c in range(3)) / max(1e-6, min(disp[c][i] for c in range(3)))
                 for i in range(len(SAMPLES)) if neutral[i] > 0.02)
    enc = [srgb(v / max(neutral)) for v in neutral]
    n0, n1 = min(enc), max(enc)
    lo = next(SAMPLES[i] for i in range(len(SAMPLES)) if enc[i] > n0 + 0.02 * (n1 - n0))
    hi = next(SAMPLES[i] for i in reversed(range(len(SAMPLES))) if enc[i] < n1 - 0.02 * (n1 - n0))
    return {"mid_gamma_per_channel": gam,
            "grey_display_rgb": [round(disp[c][SAMPLES.index(0.0)], 4) for c in range(3)],
            "max_channel_ratio": round(spread, 3),
            "usable_logE_span": [lo, hi]}


def chart(rows, path):
    from PIL import Image, ImageDraw
    W, H, P = 1500, 230 * len(rows) + 50, 40
    im = Image.new("RGB", (W, H), "white")
    g = ImageDraw.Draw(im)
    cols = [(200, 40, 40), (40, 150, 60), (40, 70, 200)]
    titles = ["log spectral sensitivity (380-780 nm)", "density vs log exposure", "derived display tone (sRGB, -3..+3 EV-ish logE)"]
    pw = (W - 4 * P) // 3
    for j, t in enumerate(titles):
        g.text((P + j * (pw + P), 12), t, fill="black")
    for r, (name, prof, disp) in enumerate(rows):
        y0 = 40 + r * 230
        g.text((P, y0), name, fill="black")
        d = prof["data"]
        panels = [
            (d["wavelengths"], [[v[c] for v in d["log_sensitivity"]] for c in range(3)]),
            (d["log_exposure"], [[v[c] for v in d["density_curves"]] for c in range(3)]),
            (SAMPLES, [[srgb(v) for v in disp[c]] for c in range(3)]),
        ]
        for j, (xs, ys3) in enumerate(panels):
            x0, yb, ph = P + j * (pw + P), y0 + 200, 180
            g.rectangle([x0, yb - ph, x0 + pw, yb], outline=(180, 180, 180))
            vals = [v for ys in ys3 for v in ys if v is not None and math.isfinite(v) and v > -9]
            lo, hi = min(vals), max(vals)
            for c, ys in enumerate(ys3):
                pts = [(x0 + (x - xs[0]) / (xs[-1] - xs[0]) * pw, yb - (v - lo) / ((hi - lo) or 1) * ph)
                       for x, v in zip(xs, ys) if v is not None and math.isfinite(v) and v > -9]
                g.line(pts, fill=cols[c], width=2)
    im.save(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--stocks", nargs="*", default=STOCKS)
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    shutil.copy(SRC.parent / "license" / "SPEKTRAFILM_LICENSE.txt", OUT / "SPEKTRAFILM_LICENSE.txt")
    rows, index = [], []
    for s in a.stocks:
        f = load(s)
        paper = load(f["info"]["target_print"]) if f["info"].get("target_print") else None
        disp, method = display_curves(f, paper)
        m = metrics(f, disp)
        d = f["data"]
        rec = {
            "metadata": {**f["metadata"], "modified": f"{date.today()} m9_firmware_lab: subset of the spektrafilm profile "
                         "(info, wavelengths, log_sensitivity, channel_density, log_exposure, density_curves) plus derived "
                         "display tone curves and metrics; see film_reference/CHANGELOG.txt"},
            "info": f["info"],
            "data": {k: d[k] for k in ["wavelengths", "log_sensitivity", "channel_density", "log_exposure", "density_curves"]},
            "derived": {"method": method, "assumptions": __doc__.split("Derivation")[1].strip(),
                        "scene_logE": SAMPLES, "display_linear_rgb": [[round(v, 6) for v in ch] for ch in disp],
                        "metrics": m},
        }
        if paper:
            rec["print_paper"] = {"stock": paper["info"]["stock"], "name": paper["info"]["name"]}
        json.dump(rec, open(OUT / f"{s}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        index.append({"stock": s, "name": f["info"]["name"], "type": f["info"]["type"],
                      "reference_illuminant": f["info"].get("reference_illuminant"),
                      "print": rec.get("print_paper", {}).get("name"), **m})
        rows.append((f"{f['info']['name']}  [{f['info']['type']}, {f['info'].get('reference_illuminant')}]", f, disp))
    json.dump({"source": "spektrafilm profiles (CC BY-SA 4.0, Andrea Volpato)", "stocks": index},
              open(OUT / "index.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    (OUT / "CHANGELOG.txt").write_text(
        f"{date.today()}  Extracted subsets of spektrafilm profiles {', '.join(a.stocks)} (profile version "
        f"{rows[0][1]['metadata']['version']}); added 'derived' display tone curves and metrics computed by "
        "scripts/m9_film_reference.py. Original measurement data: Kodak and Fujifilm data-sheets.\n", encoding="utf-8")
    chart(rows, OUT / "film_reference_chart.png")
    for i in index:
        print(f"{i['name']:<22} {i['type']:<8} {str(i['reference_illuminant']):<4} gamma {i['mid_gamma_per_channel']} "
              f"grey {i['grey_display_rgb']} ratio {i['max_channel_ratio']} span {i['usable_logE_span']}")


if __name__ == "__main__":
    main()
