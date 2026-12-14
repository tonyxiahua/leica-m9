#!/usr/bin/env python3
"""Contact sheet of emulator screens: python3 scripts/m9_emu_sheet.py OUT.png COLS IMG..."""
import sys
from PIL import Image
out, cols, files = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
ims = [Image.open(f).resize((320, 240), Image.NEAREST) for f in files]
rows = (len(ims) + cols - 1) // cols
sheet = Image.new("RGB", (cols * 324 + 4, rows * 244 + 4), (60, 60, 60))
for i, im in enumerate(ims):
    sheet.paste(im, (4 + (i % cols) * 324, 4 + (i // cols) * 244))
sheet.save(out)
