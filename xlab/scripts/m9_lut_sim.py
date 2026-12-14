#!/usr/bin/env python3
"""
Leica M9 LUT Parser, Visualizer, Local ISP Filter Simulator & LUT Patcher
Works directly on extracted PROCESS/LUTS (01_LUTS.bin, 427,744 bytes).

Decoded binary layout of PROCESS/LUTS:
  0x000000 .. 0x0000ab : Header (num_iso=13, lut_ofs=0x0cf8, mat_ofs=0x0b44, ...)
  0x0000ac .. 0x0000e3 : ISO list (13 x u32: 160..2500)
  0x000b44 .. 0x000ccf : 22 x 3x3 Color Matrices (9 x int16, Q3.13 fixed-point / 8192.0)
                         [0..9]   sRGB Sat Low..High (5 levels x 2 illuminants)
                         [10..19] AdobeRGB Sat Low..High (5 levels x 2 illuminants)
                         [20..21] Black & White (Rec.709 [0.213, 0.715, 0.072])
  0x000cd0 .. 0x000cf7 : DNG CalibrationIlluminant1/2 (17=StdA, 21=D65) + 3x3 ColorMatrix1/2 (/10000)
  0x000cf8 .. 0x00acf7 : 20 x 11LUT8 Tone/Contrast Curves (2048 x u8 each: 11-bit linear -> 8-bit)
                         [0..4]   sRGB Contrast Low..High
                         [5..9]   AdobeRGB / Lifted Shadow Contrast Low..High
                         [10..14] ECI-RGB / Gamma 1.8 Contrast Low..High
                         [15..19] Alt / Lifted Contrast Low..High
  0x00acf8 .. 0x017d2b : 13 x UM_Gauss3LUT Sharpening Coring LUTs (2050 x int16 per ISO)
"""

from __future__ import annotations

import argparse
import json
import math
import struct
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

MAT_OFS = 0x0B44
NUM_MATS = 22
DNG_MAT_OFS = 0x0CD0
LUT8_OFS = 0x0CF8
NUM_LUTS = 20
LUT8_LEN = 2048
GAUSS_OFS = 0x0ACF8
GAUSS_LEN = 2050
NUM_ISOS = 13
ISO_LIST_OFS = 0x00B0
Q13 = 8192.0


def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def mat3_mul(A, B):
    return [
        [sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)]
        for i in range(3)
    ]


def mat3_inv(M):
    a, b, c = M[0]
    d, e, f = M[1]
    g, h, i = M[2]
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    if abs(det) < 1e-12:
        raise ValueError("Singular 3x3 matrix")
    inv_det = 1.0 / det
    return [
        [(e * i - f * h) * inv_det, (c * h - b * i) * inv_det, (b * f - c * e) * inv_det],
        [(f * g - d * i) * inv_det, (a * i - c * g) * inv_det, (c * d - a * f) * inv_det],
        [(d * h - e * g) * inv_det, (b * g - a * h) * inv_det, (a * e - b * d) * inv_det],
    ]


class M9Luts:
    def __init__(self, data: bytes):
        if len(data) != 427744:
            raise ValueError(f"Expected 427744 bytes for PROCESS/LUTS, got {len(data)}")
        self.raw = bytearray(data)
        self.isos = list(struct.unpack_from(f"<{NUM_ISOS}I", self.raw, ISO_LIST_OFS))
        self.matrices = []
        for m in range(NUM_MATS):
            vals = struct.unpack_from("<9h", self.raw, MAT_OFS + m * 18)
            mat = [[vals[r * 3 + c] / Q13 for c in range(3)] for r in range(3)]
            self.matrices.append(mat)
        self.luts = []
        for i in range(NUM_LUTS):
            off = LUT8_OFS + i * LUT8_LEN
            self.luts.append(list(self.raw[off:off + LUT8_LEN]))
        self.gauss_luts = []
        for i in range(NUM_ISOS):
            off = GAUSS_OFS + i * GAUSS_LEN * 2
            self.gauss_luts.append(list(struct.unpack_from(f"<{GAUSS_LEN}h", self.raw, off)))

    def set_matrix(self, idx: int, mat3: list[list[float]]) -> None:
        flat = [int(round(mat3[r][c] * Q13)) for r in range(3) for c in range(3)]
        for v in flat:
            if not (-32768 <= v <= 32767):
                raise ValueError(f"Matrix Q13 value {v} out of int16 range")
        struct.pack_into("<9h", self.raw, MAT_OFS + idx * 18, *flat)
        self.matrices[idx] = [[v / Q13 for v in flat[r * 3 : (r + 1) * 3]] for r in range(3)]

    def set_lut(self, idx: int, curve2048: list[int]) -> None:
        if len(curve2048) != LUT8_LEN:
            raise ValueError("LUT must have 2048 entries")
        clamped = [int(clamp(v, 0, 255)) for v in curve2048]
        off = LUT8_OFS + idx * LUT8_LEN
        self.raw[off:off + LUT8_LEN] = bytes(clamped)
        self.luts[idx] = clamped

    def export_json(self, path: Path) -> None:
        doc = {
            "isos": self.isos,
            "matrices_q13": [
                {"index": i, "matrix": [[round(x, 5) for x in row] for row in m]}
                for i, m in enumerate(self.matrices)
            ],
            "luts_11bit_to_8bit_samples": [
                {"index": i, "samples_32": [c[p] for p in range(0, 2048, 64)] + [c[2047]]}
                for i, c in enumerate(self.luts)
            ],
        }
        path.write_text(json.dumps(doc, indent=2), encoding="utf-8")


# --- Custom Filmic / Filter Generators ---

def make_filmic_lut(
    base_lut: list[int],
    contrast_boost: float = 0.0,
    shadow_lift: float = 0.0,
    highlight_roll: float = 0.0,
) -> list[int]:
    """Modify an existing 2048-entry 11LUT8 curve smoothly while preserving monotonicity."""
    out = []
    for i in range(LUT8_LEN):
        y = base_lut[i] / 255.0
        # S-curve contrast around midtone 0.5
        if contrast_boost != 0.0:
            s = y - contrast_boost * math.sin(2.0 * math.pi * y) / (2.0 * math.pi)
            y = clamp(s, 0.0, 1.0)
        # Subtle shadow lift (matte film look)
        if shadow_lift != 0.0:
            y = shadow_lift + y * (1.0 - shadow_lift)
        # Highlight compression (filmic shoulder)
        if highlight_roll != 0.0 and y > 0.7:
            t = (y - 0.7) / 0.3
            y = 0.7 + 0.3 * (t / (1.0 + highlight_roll * t)) * (1.0 + highlight_roll)
        out.append(int(round(clamp(y * 255.0, 0.0, 255.0))))
    # Enforce monotonic non-decreasing
    for i in range(1, LUT8_LEN):
        if out[i] < out[i - 1]:
            out[i] = out[i - 1]
    return out


CUSTOM_PRESETS = {
    "bw_red_filter": {
        "desc": "B&W Red-25 Filter (Dramatic Sky + Punchy Monochrom S-Curve)",
        "matrix_slot": 20,  # Replaces B&W Matrix[20] & [21]
        "lut_slot": 4,      # Replaces sRGB High Contrast LUT[4]
        # Relative RGB weights for classic Red-25 B&W optical filter: strong R, moderate G, low B
        "rel_matrix": [
            [0.62, 0.33, 0.05],
            [0.62, 0.33, 0.05],
            [0.62, 0.33, 0.05],
        ],
        "lut_params": {"base_idx": 3, "contrast_boost": 0.42, "shadow_lift": 0.015, "highlight_roll": 0.25},
    },
    "kodak_warm_film": {
        "desc": "Warm Classic Film (Portra/Kodachrome-inspired warm highlights, lifted blacks)",
        "matrix_slot": 6,   # Replaces sRGB Med-High Saturation slot (6, 7)
        "lut_slot": 2,      # Replaces sRGB Standard Contrast LUT[2]
        "rel_matrix": [
            [1.08, -0.02, -0.04],
            [-0.03, 1.02,  0.00],
            [-0.05,  0.04, 0.94],
        ],
        "lut_params": {"base_idx": 2, "contrast_boost": 0.22, "shadow_lift": 0.03, "highlight_roll": 0.35},
    },
    "cinematic_chrome": {
        "desc": "Classic Chrome (Muted greens/blues, rich reds, deep film contrast)",
        "matrix_slot": 2,   # Replaces sRGB Med-Low Saturation slot (2, 3)
        "lut_slot": 3,      # Replaces sRGB Med-High Contrast LUT[3]
        "rel_matrix": [
            [1.06, -0.04, -0.02],
            [0.04,  0.90,  0.06],
            [0.02,  0.12,  0.86],
        ],
        "lut_params": {"base_idx": 3, "contrast_boost": 0.30, "shadow_lift": 0.02, "highlight_roll": 0.20},
    },
    "sepia_selenium": {
        "desc": "Warm Sepia / Split-Tone Monochrome (direct matrix toning)",
        "matrix_slot": 20,
        "lut_slot": 4,
        "rel_matrix": [
            [0.36, 0.62, 0.12],
            [0.31, 0.57, 0.10],
            [0.24, 0.48, 0.08],
        ],
        "lut_params": {"base_idx": 2, "contrast_boost": 0.25, "shadow_lift": 0.02, "highlight_roll": 0.20},
    },
}


def render_luts_plot(m9: M9Luts, out_path: Path) -> None:
    """Render a clean multi-panel plot of all 20 11LUT8 curves + ISO UM_Gauss3LUT curves."""
    W, H = 1400, 920
    img = Image.new("RGB", (W, H), (20, 22, 26))
    draw = ImageDraw.Draw(img)

    draw.text((24, 14), "Leica M9 Firmware v1.216 - Decoded PROCESS/LUTS (11LUT8 Tone Curves & UM_Gauss3LUT Sharpening)", fill=(235, 238, 245))

    colors5 = [(95, 185, 255), (110, 225, 165), (255, 220, 95), (255, 145, 85), (255, 85, 110)]
    labels5 = ["Low", "MedLow", "Std", "MedHigh", "High"]

    panels = [
        (0, 5, "sRGB Contrast 11LUT8 [0..4]", 40, 60, 400, 360),
        (5, 10, "AdobeRGB / Alt 11LUT8 [5..9]", 490, 60, 400, 360),
        (10, 15, "ECI-RGB / G1.8 11LUT8 [10..14]", 940, 60, 400, 360),
        (15, 20, "ECI-RGB Alt 11LUT8 [15..19]", 40, 490, 400, 360),
    ]

    for start, end, title, x0, y0, pw, ph in panels:
        draw.rectangle([x0, y0, x0 + pw, y0 + ph], fill=(30, 33, 40), outline=(75, 80, 92))
        draw.text((x0 + 8, y0 - 18), title, fill=(210, 215, 225))
        # Grid
        for g in range(1, 4):
            gx = x0 + int(pw * g / 4)
            gy = y0 + int(ph * g / 4)
            draw.line([(gx, y0), (gx, y0 + ph)], fill=(46, 50, 60))
            draw.line([(x0, gy), (x0 + pw, gy)], fill=(46, 50, 60))
        # Diagonal reference
        draw.line([(x0, y0 + ph), (x0 + pw, y0)], fill=(65, 70, 82))
        for k, idx in enumerate(range(start, end)):
            curve = m9.luts[idx]
            pts = []
            for s in range(0, LUT8_LEN, 8):
                px = x0 + int((s / 2047.0) * pw)
                py = y0 + ph - int((curve[s] / 255.0) * ph)
                pts.append((px, py))
            pts.append((x0 + pw, y0 + ph - int((curve[2047] / 255.0) * ph)))
            draw.line(pts, fill=colors5[k], width=2)
            draw.text((x0 + pw - 68, y0 + 10 + k * 16), labels5[k], fill=colors5[k])

    # Panel 5: UM_Gauss3LUT sharpening coring curves (zoomed in around delta -40..+40)
    x0, y0, pw, ph = 490, 490, 850, 360
    draw.rectangle([x0, y0, x0 + pw, y0 + ph], fill=(30, 33, 40), outline=(75, 80, 92))
    draw.text((x0 + 8, y0 - 18), "UM_Gauss3LUT ISO Sharpening Coring Curves (Delta -48..+48, showing noise dead-zone)", fill=(210, 215, 225))
    cx, cy = x0 + pw // 2, y0 + ph // 2
    draw.line([(x0, cy), (x0 + pw, cy)], fill=(65, 70, 82))
    draw.line([(cx, y0), (cx, y0 + ph)], fill=(65, 70, 82))

    iso_indices = [0, 4, 7, 10, 12]
    for k, iidx in enumerate(iso_indices):
        gl = m9.gauss_luts[iidx]
        pts = []
        span = 48
        for d in range(-span, span + 1):
            val = gl[1024 + d]
            px = cx + int((d / span) * (pw // 2 - 20))
            py = cy - int((val / span) * (ph // 2 - 20))
            pts.append((px, py))
        draw.line(pts, fill=colors5[k], width=2)
        draw.text((x0 + 14, y0 + 12 + k * 18), f"ISO {m9.isos[iidx]}", fill=colors5[k])

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
    print(f"Saved LUT visualization -> {out_path}")


def make_test_chart(w: int = 360, h: int = 240) -> Image.Image:
    """Create a rich ColorChecker + skin tone + sky gradient + grayscale ramp synthetic image."""
    img = Image.new("RGB", (w, h), (40, 40, 40))
    px = img.load()
    # Top half: sky-to-sunset gradient + subtle geometric details
    for y in range(h // 2):
        ty = y / (h // 2 - 1)
        for x in range(w):
            tx = x / (w - 1)
            r = int(clamp(30 + 195 * (ty ** 1.4) + 30 * math.sin(tx * math.pi), 0, 255))
            g = int(clamp(85 + 115 * ty * (1.0 - 0.3 * tx), 0, 255))
            b = int(clamp(215 - 120 * ty + 20 * math.cos(tx * math.pi), 0, 255))
            px[x, y] = (r, g, b)

    # Bottom half: 18 classic ColorChecker patches + 6-step grayscale ramp
    patches = [
        (115, 82, 68), (194, 150, 130), (98, 122, 157), (87, 108, 67), (133, 128, 177), (103, 189, 170),
        (214, 126, 44), (80, 91, 166), (193, 90, 99), (94, 60, 108), (157, 188, 64), (224, 163, 46),
        (56, 61, 150), (70, 148, 73), (175, 54, 60), (231, 199, 31), (187, 86, 149), (8, 133, 161),
        (243, 243, 242), (200, 200, 200), (160, 160, 160), (122, 122, 121), (85, 85, 85), (52, 52, 52),
    ]
    draw = ImageDraw.Draw(img)
    cols, rows = 6, 4
    pw = w // cols
    ph = (h // 2) // rows
    for idx, col in enumerate(patches):
        r, c = divmod(idx, cols)
        x0 = c * pw + 3
        y0 = h // 2 + r * ph + 3
        draw.rectangle([x0, y0, x0 + pw - 6, y0 + ph - 6], fill=col)
    return img


def simulate_pipeline(
    img: Image.Image,
    rel_matrix: list[list[float]],
    lut2048: list[int],
    ref_lut2048: list[int] | None = None,
    sharpen_amount: float = 0.0,
) -> Image.Image:
    """
    Simulate the M9 BF561 ExecuteColorMatrix -> ExecuteContrast_11LUT8 -> UM_Gauss3LUT pipeline.
    If ref_lut2048 is provided, inverts the stock sRGB Standard 11LUT8 first so an sRGB input
    photo enters the linear 11-bit domain cleanly before applying the target matrix + target 11LUT8.
    """
    src = img.convert("RGB")
    w, h = src.size

    # Precompute 8-bit sRGB -> 11-bit linear inverse table (0..2047)
    inv_table = [0.0] * 256
    if ref_lut2048 is not None:
        # Invert stock sRGB Standard LUT
        for v in range(256):
            # Find average index where ref_lut2048[idx] == v
            lo = 0
            hi = 2047
            while lo < hi:
                mid = (lo + hi) // 2
                if ref_lut2048[mid] < v:
                    lo = mid + 1
                else:
                    hi = mid
            inv_table[v] = lo / 2047.0
    else:
        for v in range(256):
            x = v / 255.0
            inv_table[v] = ((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92

    m00, m01, m02 = rel_matrix[0]
    m10, m11, m12 = rel_matrix[1]
    m20, m21, m22 = rel_matrix[2]

    in_pixels = list(src.getdata())
    out_pixels = [None] * len(in_pixels)

    for i, (r8, g8, b8) in enumerate(in_pixels):
        rl = inv_table[r8]
        gl = inv_table[g8]
        bl = inv_table[b8]

        ro = m00 * rl + m01 * gl + m02 * bl
        go = m10 * rl + m11 * gl + m12 * bl
        bo = m20 * rl + m21 * gl + m22 * bl

        ri = 0 if ro <= 0.0 else (2047 if ro >= 1.0 else int(ro * 2047.0 + 0.5))
        gi = 0 if go <= 0.0 else (2047 if go >= 1.0 else int(go * 2047.0 + 0.5))
        bi = 0 if bo <= 0.0 else (2047 if bo >= 1.0 else int(bo * 2047.0 + 0.5))

        out_pixels[i] = (lut2048[ri], lut2048[gi], lut2048[bi])

    out_img = Image.new("RGB", (w, h))
    out_img.putdata(out_pixels)

    if sharpen_amount > 0.0:
        out_img = out_img.filter(ImageFilter.UnsharpMask(radius=1.2, percent=int(sharpen_amount * 100), threshold=2))

    return out_img


def render_filter_preview(m9: M9Luts, input_img: Image.Image, out_path: Path) -> None:
    """Generate a 2x4 contact sheet comparing stock M9 profiles vs custom modded filters."""
    ref_mat_inv = mat3_inv(m9.matrices[4])  # Stock sRGB Standard (Matrix[4])
    ref_lut = m9.luts[2]                    # Stock sRGB Standard Contrast (LUT[2])

    cases = [
        ("1. Stock: sRGB Standard", [[1, 0, 0], [0, 1, 0], [0, 0, 1]], m9.luts[2]),
        ("2. Stock: sRGB High Sat + High Contr", mat3_mul(m9.matrices[8], ref_mat_inv), m9.luts[4]),
        ("3. Stock: AdobeRGB Low Contrast", mat3_mul(m9.matrices[14], ref_mat_inv), m9.luts[5]),
        ("4. Stock: Black & White (Rec.709)", [[0.213, 0.715, 0.072]] * 3, m9.luts[2]),
    ]

    for key, title in [
        ("bw_red_filter", "5. MOD: B&W Red-25 Filter + S-Curve"),
        ("kodak_warm_film", "6. MOD: Warm Film (Portra-style)"),
        ("cinematic_chrome", "7. MOD: Classic Chrome Film"),
        ("sepia_selenium", "8. MOD: Warm Sepia / Split-Tone"),
    ]:
        p = CUSTOM_PRESETS[key]
        lp = p["lut_params"]
        custom_lut = make_filmic_lut(
            m9.luts[lp["base_idx"]],
            contrast_boost=lp["contrast_boost"],
            shadow_lift=lp["shadow_lift"],
            highlight_roll=lp["highlight_roll"],
        )
        cases.append((title, p["rel_matrix"], custom_lut))

    tw, th = input_img.size
    pad = 16
    hdr_h = 26
    sheet_w = 4 * tw + 5 * pad
    sheet_h = 2 * (th + hdr_h) + 3 * pad + 28
    sheet = Image.new("RGB", (sheet_w, sheet_h), (18, 20, 24))
    draw = ImageDraw.Draw(sheet)
    draw.text((pad, 8), "Leica M9 Local ISP Filter Simulator (Exact Firmware 3x3 Color Matrix + 11LUT8 Curve Pipeline)", fill=(235, 240, 248))

    for idx, (label, rmat, lut) in enumerate(cases):
        row, col = divmod(idx, 4)
        x = pad + col * (tw + pad)
        y = 32 + pad + row * (th + hdr_h + pad)
        rendered = simulate_pipeline(input_img, rmat, lut, ref_lut2048=ref_lut)
        sheet.paste(rendered, (x, y + hdr_h))
        draw.rectangle([x, y, x + tw, y + hdr_h], fill=(32, 36, 44))
        color = (130, 225, 175) if "MOD:" in label else (210, 220, 235)
        draw.text((x + 6, y + 6), label, fill=color)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)
    print(f"Saved filter preview sheet -> {out_path}")


def patch_luts_file(m9: M9Luts, preset_names: list[str], out_luts_bin: Path) -> None:
    """
    Patch one or more custom presets into PROCESS/LUTS (01_LUTS.bin) cleanly:
      - Composes relative color matrix onto the stock M9 sensor matrix (M_new = M_rel @ M_stock)
        so sensor white-balance & colorimetric calibration are preserved!
      - Replaces the corresponding 11LUT8 curve slot.
    """
    for name in preset_names:
        if name not in CUSTOM_PRESETS:
            raise ValueError(f"Unknown preset '{name}'. Available: {list(CUSTOM_PRESETS.keys())}")
        p = CUSTOM_PRESETS[name]
        mslot = p["matrix_slot"]
        lslot = p["lut_slot"]
        # Apply to both illuminant matrices in the pair (mslot, mslot+1)
        for s in (mslot, mslot + 1):
            base_m = m9.matrices[4 if s >= 20 else s]
            # For B&W / Sepia slots (20,21), multiply rel_matrix by stock sRGB Standard sensor matrix!
            composed = mat3_mul(p["rel_matrix"], base_m)
            m9.set_matrix(s, composed)
        lp = p["lut_params"]
        new_lut = make_filmic_lut(
            m9.luts[lp["base_idx"]],
            contrast_boost=lp["contrast_boost"],
            shadow_lift=lp["shadow_lift"],
            highlight_roll=lp["highlight_roll"],
        )
        m9.set_lut(lslot, new_lut)
        print(f"Patched preset '{name}' -> Matrix[{mslot},{mslot+1}] & LUT[{lslot}] ({p['desc']})")

    out_luts_bin.parent.mkdir(parents=True, exist_ok=True)
    out_luts_bin.write_bytes(bytes(m9.raw))
    print(f"Wrote modified PROCESS/LUTS ({len(m9.raw)} bytes) -> {out_luts_bin}")


def main():
    ap = argparse.ArgumentParser(description="Leica M9 LUT Inspector, Simulator & Patcher")
    ap.add_argument("--luts", default="extracted/unpacked/01_LUTS/00_PROCESS/01_LUTS.bin")
    ap.add_argument("--input", default=None, help="Optional input image for filter preview")
    ap.add_argument("--out-dir", default="output")
    ap.add_argument("--patch-presets", nargs="*", default=None, help="Preset names to patch into a modified 01_LUTS.bin")
    ap.add_argument("--patch-out", default=None, help="Output path for patched 01_LUTS.bin")
    args = ap.parse_args()

    luts_path = Path(args.luts)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    m9 = M9Luts(luts_path.read_bytes())
    m9.export_json(out_dir / "m9_luts_parsed.json")
    render_luts_plot(m9, out_dir / "m9_luts_curves.png")

    if args.input:
        img = Image.open(args.input).convert("RGB")
        img.thumbnail((360, 240))
    else:
        img = make_test_chart(360, 240)
    render_filter_preview(m9, img, out_dir / "m9_filter_preview.png")

    if args.patch_presets:
        out_bin = Path(args.patch_out) if args.patch_out else (out_dir / "01_LUTS_mod.bin")
        patch_luts_file(m9, args.patch_presets, out_bin)


if __name__ == "__main__":
    main()
