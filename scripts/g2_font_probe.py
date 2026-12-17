#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G2 font recon: render dialogue-font glyph tiles from the base ROM copy.

Dialogue font (per PT-BR acentos.py, verified in mGBA by its author):
  glyph(code) at FONT_BASE + code*32, 8x16, bitmap in the first 16 bytes
  (1bpp, row-major, LSB = left pixel), 32-byte stride.

Renders sheets for code ranges of interest (Latin bank, 0x80-0xFF,
0x100+ incl. kanji-range samples, and the '.'/',' alias pairs) so the
Arabic code-space decision is based on seeing the actual tiles.
Also diffs the Polish reference ROM against the base per candidate
font-bank region to see where Polish glyphs were actually written.

Read-only on roms/base. Outputs PNGs to build/g2/font_probe/.
"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, "roms", "base", "Sword of Mana (USA, Australia).gba")
POL = os.path.join(ROOT, "roms", "reference", "Sword of Mana (U) [T+Pol1.1_Nintendencja.pl].gba")
OUT = os.path.join(ROOT, "build", "g2", "font_probe")
FONT_BASE = 0xD58A64
STRIDE = 32


def glyph_1bpp(data, code):
    off = FONT_BASE + code * STRIDE
    raw = data[off:off + 16]
    img = Image.new("1", (8, 16), 0)
    px = img.load()
    for y in range(16):
        if y >= len(raw):
            break
        byte = raw[y]
        for x in range(8):
            if byte & (1 << x):
                px[x, y] = 1
    return img


def sheet(data, codes, path, cols=16, scale=3):
    rows = (len(codes) + cols - 1) // cols
    cw, ch = 8 * scale + 6, 16 * scale + 14
    img = Image.new("RGB", (cols * cw, rows * ch), (24, 24, 32))
    d = ImageDraw.Draw(img)
    for i, code in enumerate(codes):
        cx, cy = (i % cols) * cw, (i // cols) * ch
        g = glyph_1bpp(data, code).convert("RGB").point(lambda v: 255 if v else 24)
        g = g.resize((8 * scale, 16 * scale), Image.NEAREST)
        img.paste(g, (cx + 3, cy + 3))
        d.text((cx + 3, cy + 3 + 16 * scale), f"{code:03X}", fill=(255, 220, 120))
    img.save(path)
    print("wrote", path, img.size)


def main():
    os.makedirs(OUT, exist_ok=True)
    data = open(BASE, "rb").read()
    sheet(data, list(range(0x00, 0x80)), os.path.join(OUT, "codes_000_07F.png"))
    sheet(data, list(range(0x80, 0x100)), os.path.join(OUT, "codes_080_0FF.png"))
    sheet(data, list(range(0x100, 0x140)), os.path.join(OUT, "codes_100_13F.png"))
    extra = [0x04A1, 0x04A2, 0x0001, 0x0002, 0x010C, 0x0200, 0x0300, 0x0400, 0x0500, 0x05E7, 0x00AB, 0x005B]
    sheet(data, extra, os.path.join(OUT, "codes_extra.png"), cols=12)

    if os.path.isfile(POL):
        pol = open(POL, "rb").read()
        regions = {
            "dialogue_font_D58A64+6000": (FONT_BASE, FONT_BASE + 0x6000),
            "menu_candidate_370600": (0x370600, 0x370600 + 0x2000),
            "status_candidate_D87410": (0xD87000, 0xD88000),
            "bignum_candidate_D88010": (0xD88000, 0xD89000),
            "text_area_CB0000_EE0000": (0xCB0000, 0xEE0000),
        }
        print("\nPolish diff per region (bytes differing vs base):")
        for name, (a, b) in regions.items():
            diff = sum(1 for i in range(a, min(b, len(data))) if data[i] != pol[i])
            print(f"  {name}: {diff}")
        # first differing offset in dialogue font area, per 0x1000 block
        print("dialogue font area diffs per 0x1000 block:")
        for blk in range(FONT_BASE, FONT_BASE + 0x6000, 0x1000):
            diff = sum(1 for i in range(blk, blk + 0x1000) if data[i] != pol[i])
            if diff:
                print(f"  {blk:#09x}: {diff}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
