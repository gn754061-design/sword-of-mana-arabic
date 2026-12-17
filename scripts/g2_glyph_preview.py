#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render Arabic glyph preview sheets (all glyphs + sample phrases).

Phrases go through the real pipeline: arabic_text.prepare_arabic_for_game
(token-protected reshape+bidi) -> presentation chars -> glyph grids.
Latin/digit chars are drawn from the ROM's own dialogue tiles for style
comparison in the same cells.
"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import arabic_glyphs as AG
import arabic_text

BASE_ROM = os.path.join(ROOT, "roms", "base", "Sword of Mana (USA, Australia).gba")
FONT_BASE = 0xD58A64
OUT = os.path.join(ROOT, "build", "g2", "glyph_preview.png")
SCALE = 4
CELL_W, CELL_H = 8 * SCALE, 16 * SCALE


def rom_glyph_rows(data, code):
    off = FONT_BASE + code * 32
    raw = data[off:off + 16]
    return [[(raw[y] >> x) & 1 if y < len(raw) else 0 for x in range(8)] for y in range(16)]


def draw_cell(img, ox, oy, rows, color=(255, 255, 255)):
    dr = ImageDraw.Draw(img)
    for y in range(16):
        for x in range(8):
            if rows[y][x]:
                dr.rectangle([ox + x * SCALE, oy + y * SCALE,
                              ox + (x + 1) * SCALE - 1, oy + (y + 1) * SCALE - 1], fill=color)


def arabic_rows_for_char(ch):
    codes = AG.reshaped_char_to_codes(ch)
    if not codes:
        return None
    # single-glyph cases only for preview (decomposed ligatures drawn as their
    # first glyph cell followed by the second in the caller via list)
    return codes


def main():
    sys.path.insert(0, os.path.join(ROOT, "build", "g1", "work", "SeiSaboten"))
    sys.path.insert(0, os.path.join(ROOT, "build", "g1", "work", "tools"))
    import menus as menus_mod  # noqa - only for inv_char_dict access below via tm
    mf, tm, _master = menus_mod.carregar(os.path.join(ROOT, "build", "g1", "work", "Sword of Mana (USA, Australia) - Copia.gba"))
    data = bytes(mf)

    lines = [
        "بسم الله الرحمن الرحيم",
        "ذهب البطل إلى وندل لمقابلة الجد",
        "قال {HERO} مرحباً بالعالم{A}",
        "لا إله إلا الله، لأجل لأطفأ لآمن",
        "المدرسة الكبيرة فيها فتاة ذكية",
        "حصلت على 1000 قطعة Lucre ونقود؟",
        "{CHOICE}نعم\n{CHOICE}لا{END_CHOICES}",
        "الشمس أشرقت على القرية الصغيرة",
    ]
    prepared = [arabic_text.prepare_arabic_for_game(s) for s in lines]
    flat = [ln for p in prepared for ln in p.split("\n")]

    # layout: all-glyphs sheet on top (125 cells in rows of 25), phrases below
    glyph_keys = sorted(AG.GLYPH_CODE.keys(), key=lambda k: AG.GLYPH_CODE[k])
    cols = 25
    glyph_rows_n = (len(glyph_keys) + cols - 1) // cols
    max_line_chars = max(len(x) for x in flat) + 4
    width = max(cols, max_line_chars) * (CELL_W + 4) + 8
    height = glyph_rows_n * (CELL_H + 16) + len(flat) * (CELL_H + 10) + 16
    img = Image.new("RGB", (width, height), (24, 24, 32))
    d = ImageDraw.Draw(img)

    # glyphs sheet
    for idx, key in enumerate(glyph_keys):
        cx, cy = 8 + (idx % cols) * (CELL_W + 4), 8 + (idx // cols) * (CELL_H + 16)
        grid = AG.GLYPHS[key]
        shifted = (["........"] * AG.DY + list(grid))[:16]
        rows = [[1 if c == "#" else 0 for c in r] for r in shifted]
        draw_cell(img, cx, cy, rows)
        d.text((cx, cy + CELL_H + 2), f"{AG.GLYPH_CODE[key]:04X}", fill=(255, 220, 120))
    y = 8 + glyph_rows_n * (CELL_H + 16) + 8

    # phrase lines (visual order already; draw reshaped chars left->right)
    miss = []
    for line in flat:
        x = 8
        # split tokens for display (tokens are zero-width in game; show as [..])
        i = 0
        while i < len(line):
            ch = line[i]
            if ch == "{":
                j = line.index("}", i)
                d.text((x, y + CELL_H // 2), line[i:j + 1], fill=(120, 220, 255))
                x += (len(line[i:j + 1]) * 7)
                i = j + 1
                continue
            if ch == " ":
                x += CELL_W // 2
                i += 1
                continue
            codes = AG.reshaped_char_to_codes(ch)
            if codes:
                for code in codes:
                    key = next(k for k, v in AG.GLYPH_CODE.items() if v == code)
                    grid = AG.GLYPHS[key]
                    shifted = (["........"] * AG.DY + list(grid))[:16]
                    rows = [[1 if c == "#" else 0 for c in r] for r in shifted]
                    draw_cell(img, x, y, rows)
                    x += CELL_W + 2
                i += 1
                continue
            code = tm.inv_char_dict.get(ch)
            if code is not None:
                draw_cell(img, x, y, rom_glyph_rows(data, code), color=(180, 255, 180))
                x += CELL_W + 2
                i += 1
                continue
            miss.append(ch)
            d.text((x, y + CELL_H // 2), "?", fill=(255, 80, 80))
            x += CELL_W
            i += 1
        y += CELL_H + 10
    img.save(OUT)
    print("wrote", OUT, img.size)
    print("unmapped chars:", sorted(set(miss)))
    for s, p in zip(lines, prepared):
        print("IN :", repr(s))
        print("OUT:", repr(p))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
