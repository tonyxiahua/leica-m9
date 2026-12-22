#!/usr/bin/env python3
"""A small QR code maker for the about page: versions 1 - 3, error correction level M, byte mode.

    python3 scripts/m9_qr.py TEXT [OUT.png]      # prints the matrix; with OUT.png also a picture (4 px a module)

Level M (about 15 % of the code may be unreadable) and one block of codewords at these sizes:
  version 1: 21 x 21 modules, up to 14 bytes     version 2: 25 x 25, up to 26     version 3: 29 x 29, up to 42
matrix(text) -> list of rows, each a list of 0 / 1 (1 = dark), without the quiet zone.
The result is checked by the tests against a decoder that is not this code (macOS Vision, scripts/m9_qr_read.swift).
"""
from __future__ import annotations

import sys

SPEC = {1: (16, 10, None), 2: (28, 16, 18), 3: (44, 26, 22)}     # version: data codewords, EC codewords, alignment centre
LEVEL_M = 0b00

EXP, LOG = [0] * 512, [0] * 256
_x = 1
for _i in range(255):
    EXP[_i], LOG[_x] = _x, _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    EXP[_i] = EXP[_i - 255]


def _mul(a, b):
    return 0 if a == 0 or b == 0 else EXP[LOG[a] + LOG[b]]


def rs(data: list[int], n: int) -> list[int]:
    """n Reed-Solomon codewords for data (generator with roots 2^0 .. 2^(n-1))"""
    gen = [1]
    for i in range(n):
        gen = [a ^ _mul(b, EXP[i]) for a, b in zip(gen + [0], [0] + gen)]
    assert gen[0] == 1                               # highest power first
    rem = [0] * n
    for d in data:
        f = d ^ rem[0]
        rem = rem[1:] + [0]
        for i in range(n):
            rem[i] ^= _mul(gen[i + 1], f)
    return rem


def version_for(nbytes: int) -> int:
    for v, (nd, _ne, _a) in SPEC.items():
        if nbytes <= nd - 2:
            return v
    raise ValueError(f"{nbytes} bytes do not fit a version 3-M code (42 at most)")


def codewords(text: str, v: int) -> list[int]:
    raw = text.encode("utf-8")
    nd, ne, _a = SPEC[v]
    assert len(raw) <= nd - 2
    bits = "0100" + format(len(raw), "08b") + "".join(format(b, "08b") for b in raw)
    bits += "0" * min(4, nd * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    data = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    pad = [0xEC, 0x11]
    while len(data) < nd:
        data.append(pad[(len(data) - len(bits) // 8) % 2])
    return data + rs(data, ne)


def _format_bits(mask: int) -> int:
    d = (LEVEL_M << 3) | mask
    r = d << 10
    for i in range(14, 9, -1):
        if r >> i & 1:
            r ^= 0x537 << (i - 10)
    return ((d << 10) | r) ^ 0x5412


MASKS = [lambda r, c: (r + c) % 2 == 0, lambda r, c: r % 2 == 0, lambda r, c: c % 3 == 0, lambda r, c: (r + c) % 3 == 0,
         lambda r, c: (r // 2 + c // 3) % 2 == 0, lambda r, c: r * c % 2 + r * c % 3 == 0,
         lambda r, c: (r * c % 2 + r * c % 3) % 2 == 0, lambda r, c: ((r + c) % 2 + r * c % 3) % 2 == 0]


def _penalty(m: list[list[int]]) -> int:
    n, p = len(m), 0
    lines = m + [list(col) for col in zip(*m)]
    for line in lines:                               # runs of five or more
        run = 1
        for i in range(1, n):
            if line[i] == line[i - 1]:
                run += 1
            else:
                p += run - 2 if run >= 5 else 0
                run = 1
        p += run - 2 if run >= 5 else 0
        s = "".join(map(str, line))                  # finder-like patterns
        p += 40 * (s.count("10111010000") + s.count("00001011101"))
    for r in range(n - 1):                           # 2 x 2 blocks
        for c in range(n - 1):
            if m[r][c] == m[r][c + 1] == m[r + 1][c] == m[r + 1][c + 1]:
                p += 3
    dark = sum(map(sum, m)) * 100 // (n * n)
    return p + 10 * (abs(dark - 50) // 5)


def matrix(text: str, version: int | None = None) -> list[list[int]]:
    v = version or version_for(len(text.encode("utf-8")))
    n = 17 + 4 * v
    m = [[0] * n for _ in range(n)]
    fixed = [[False] * n for _ in range(n)]

    def put(r, c, val):
        m[r][c], fixed[r][c] = val, True

    for r0, c0 in ((0, 0), (0, n - 7), (n - 7, 0)):  # finders with their separators
        for r in range(-1, 8):
            for c in range(-1, 8):
                if 0 <= r0 + r < n and 0 <= c0 + c < n:
                    inside = 0 <= r <= 6 and 0 <= c <= 6
                    put(r0 + r, c0 + c, int(inside and (r in (0, 6) or c in (0, 6) or (2 <= r <= 4 and 2 <= c <= 4))))
    a = SPEC[v][2]
    if a:
        for r in range(-2, 3):
            for c in range(-2, 3):
                put(a + r, a + c, int(max(abs(r), abs(c)) != 1))
    for i in range(8, n - 8):                        # timing
        put(6, i, int(i % 2 == 0))
        put(i, 6, int(i % 2 == 0))
    put(n - 8, 8, 1)                                 # the dark module
    fmt = [(8, c) for c in (0, 1, 2, 3, 4, 5, 7, 8)] + [(r, 8) for r in (7, 5, 4, 3, 2, 1, 0)]
    fmt2 = [(r, 8) for r in range(n - 1, n - 8, -1)] + [(8, c) for c in range(n - 8, n)]
    for r, c in fmt + fmt2:
        fixed[r][c] = True
    bits = "".join(format(x, "08b") for x in codewords(text, v)) + "0" * (7 if v > 1 else 0)
    k, up, c = 0, True, n - 1
    while c > 0:                                     # two columns at a time, from the right, snaking
        if c == 6:
            c -= 1
        for r in (range(n - 1, -1, -1) if up else range(n)):
            for cc in (c, c - 1):
                if not fixed[r][cc]:
                    m[r][cc] = int(bits[k])
                    k += 1
        up, c = not up, c - 2
    assert k == len(bits), (k, len(bits))
    best = None
    for mask, fn in enumerate(MASKS):
        t = [[m[r][c] ^ (not fixed[r][c] and fn(r, c)) for c in range(n)] for r in range(n)]
        f = _format_bits(mask)
        for i, (r, c) in enumerate(fmt):             # bit 14 first
            t[r][c] = f >> (14 - i) & 1
        for i, (r, c) in enumerate(fmt2):
            t[r][c] = f >> (14 - i) & 1
        t[n - 8][8] = 1
        p = _penalty(t)
        if best is None or p < best[0]:
            best = (p, t)
    return [[int(x) for x in row] for row in best[1]]


def picture(m: list[list[int]], scale: int = 4, quiet: int = 4):
    from PIL import Image
    n = len(m)
    im = Image.new("L", ((n + 2 * quiet) * scale,) * 2, 255)
    for r in range(n):
        for c in range(n):
            if m[r][c]:
                im.paste(0, ((c + quiet) * scale, (r + quiet) * scale, (c + quiet + 1) * scale, (r + quiet + 1) * scale))
    return im


if __name__ == "__main__":
    mm = matrix(sys.argv[1])
    for row in mm:
        print("".join("##" if x else "  " for x in row))
    print(f"{len(mm)} x {len(mm)} modules")
    if len(sys.argv) > 2:
        picture(mm).save(sys.argv[2])
