#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Arabic glyph set for Sword of Mana (GBA) — Golden Sun Rooyin 10px VWF engine.

Source font: RooyinFree-Regular.ttf (OFL) via our verified Golden Sun Arabic
10px pixel font (Resources/fonts/gs_ar_font_final.bin + gs_ar_font_map.json),
which already includes all 133 hand-verified forms (incl. dedicated single-glyph
ligatures for لا/لأ/لإ/لآ, Arabic punctuation ؟ ، ؛ « » ـ, and Fix A for ء vs ع).

Sword of Mana font engine (statically proven from ROM 0x572C and 0x5898):
  * FONT_BASE = 0x08D58A64 (32 bytes per glyph: bytes 0..15 = x 0..7,
    bytes 16..31 = x 8..15, LSB-first: bit (x & 7) = pixel x).
  * Engine draws rows y = 0..11 ONLY (12 rows exact: cmp r6, #0xb / bls).
  * VWF_TABLE = 0x08D65B64 (1 byte per glyph code: variable advance 1..16px).
  * Arabic codes allocated at 0x010C..0x018F (unused JP kanji slots);
    original Latin/punctuation codes (incl. 0x04A1 '.' and 0x04A2 ',') untouched.

Vertical alignment: Golden Sun baseline is y=11 (ink span y=2..14).
Shifting by dy=-3 places baseline at y=8 (matching SoM Latin row 1..9) and puts
129/133 glyphs cleanly inside y=0..11; the 4 glyphs with min_y=2 (أ iso/fin,
لأ iso/fin, max_y=11) use dy=-2 so ALL 133 glyphs have 0 clipped pixels.
"""
import json
import os
import sys
import unicodedata

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GS_BIN_PATH = os.path.join(ROOT, "Resources", "fonts", "gs_ar_font_final.bin")
GS_MAP_PATH = os.path.join(ROOT, "Resources", "fonts", "gs_ar_font_map.json")

CODE_START = 0x010C
FONT_BASE = 0xD58A64
VWF_BASE = 0xD65B64

# Map GS key names for lam-alef ligatures to distinct logical base keys
GS_KEY_BASE_OVERRIDE = {
    "lamalef": "لا",
    "lamalefHA": "لأ",
    "lamalefHB": "لإ",
    "lamalefMA": "لآ",
}


def _apply_bidi_padding(rows, w, form, key_name):
    """Ensure exact 1px margin on every NON-connecting edge so glyphs never stick
    in Sword of Mana's 0-gap VWF renderer, while preserving 0-gap connections:
      - med / tatweel: connects LEFT & RIGHT -> pad_left=0, pad_right=0
      - ini: connects LEFT only              -> pad_left=0, pad_right=1
      - fin: connects RIGHT only             -> pad_left=1, pad_right=0
      - iso / punct: connects NEITHER        -> pad_left=1, pad_right=1
    """
    if key_name == "tatweel":
        return rows, w
    pad_left = 1 if form in ("iso", "fin") else 0
    pad_right = 1 if form in ("iso", "ini") else 0

    # Measure actual ink x-bounds inside 0..w-1 so non-connecting edges get exact 1px
    ink_xs = [x for r in rows for x in range(min(w, 16)) if r[x] == "#"]
    if not ink_xs:
        return rows, max(1, min(16, w))
    min_x = min(ink_xs)
    max_x = max(ink_xs)

    # On connecting edges, preserve original alignment (0 on left for ini/med, w-1 on right for fin/med)
    src_l = min_x if pad_left else 0
    src_r = max_x if pad_right else (w - 1)
    core_w = max(1, src_r - src_l + 1)
    new_w = min(16, pad_left + core_w + pad_right)

    out_rows = []
    for r in rows:
        buf = ["."] * 16
        for dx in range(core_w):
            sx = src_l + dx
            nx = pad_left + dx
            if 0 <= sx < 16 and 0 <= nx < 16 and r[sx] == "#":
                buf[nx] = "#"
        out_rows.append("".join(buf))
    return out_rows, new_w


def _load_gs_rooyin():
    """Load Golden Sun 10px Rooyin bitmaps -> (GLYPHS, GLYPH_WIDTH).
    Each grid is 12 rows of width 16 ('.' or '#'), shifted into y=0..11 with
    0 clipped pixels and exact 1px spacing on all non-connecting edges.
    """
    fbin = open(GS_BIN_PATH, "rb").read()
    fmap = json.load(open(GS_MAP_PATH, encoding="utf-8"))
    glyphs = {}
    widths = {}
    clipped_total = 0

    for code_s, info in sorted(fmap.items(), key=lambda kv: int(kv[0])):
        key_name = info["key"]
        if key_name == "spacer":
            continue
        base = GS_KEY_BASE_OVERRIDE.get(key_name, info["ch"])
        form = info["form"]
        gkey = (base, form)

        gs_code = int(code_s)
        off = gs_code * 32
        w = fbin[off]

        # Unpack 15 rows x 16 cols from GS MSB-first format
        raw_rows = []
        ink_ys = []
        for y in range(15):
            lo = fbin[off + 1 + 2 * y]
            hi = fbin[off + 2 + 2 * y]
            row = "".join("#" if (lo >> (7 - x)) & 1 else "." for x in range(8)) + \
                  "".join("#" if (hi >> (7 - x)) & 1 else "." for x in range(8))
            raw_rows.append(row)
            if "#" in row:
                ink_ys.append(y)

        # Shift into y=0..11: default dy=-3 (baseline 11->8); if min_y < 3, use dy=-2
        dy = -3
        if ink_ys and min(ink_ys) + dy < 0:
            dy = -min(ink_ys)

        out_rows = ["." * 16 for _ in range(12)]
        for y in range(15):
            ny = y + dy
            if 0 <= ny < 12:
                out_rows[ny] = raw_rows[y]
            else:
                clipped_total += raw_rows[y].count("#")

        padded_rows, new_w = _apply_bidi_padding(out_rows, w, form, key_name)
        glyphs[gkey] = padded_rows
        widths[gkey] = new_w

    # Replace tiny Rooyin '؟' with bold 8px-tall Arabic question mark (mirror of ROM '?')
    # so it matches Sword of Mana's bold '?' / '!' weight and unmistakably faces RTL.
    glyphs[("؟", "iso")] = [
        "................",
        "..#####.........",
        ".##...##........",
        ".##...##........",
        ".##.............",
        "...#............",
        "...#............",
        "................",
        "...#............",
        "..###...........",
        "...#............",
        "................",
    ]
    widths[("؟", "iso")] = 9

    assert clipped_total == 0, f"Unexpected clipped pixels in Rooyin conversion: {clipped_total}"
    return glyphs, widths


GLYPHS, GLYPH_WIDTH = _load_gs_rooyin()

# --- presentation-form char -> glyph key(s), derived from Unicode names ---
LETTER_NAME_TO_BASE = {
    "ALEF WITH MADDA ABOVE": "آ", "ALEF WITH HAMZA ABOVE": "أ",
    "WAW WITH HAMZA ABOVE": "ؤ", "ALEF WITH HAMZA BELOW": "إ",
    "YEH WITH HAMZA ABOVE": "ئ", "ALEF": "ا", "BEH": "ب",
    "TEH MARBUTA": "ة", "TEH": "ت", "THEH": "ث", "JEEM": "ج",
    "HAH": "ح", "KHAH": "خ", "DAL": "د", "THAL": "ذ", "REH": "ر",
    "ZAIN": "ز", "SEEN": "س", "SHEEN": "ش", "SAD": "ص", "DAD": "ض",
    "TAH": "ط", "ZAH": "ظ", "AIN": "ع", "GHAIN": "غ", "FEH": "ف",
    "QAF": "ق", "KAF": "ك", "LAM": "ل", "MEEM": "م", "NOON": "ن",
    "HEH": "ه", "WAW": "و", "ALEF MAKSURA": "ى", "YEH": "ي",
    "HAMZA": "ء", "VEH": "ڤ",
}
FORM_SUFFIX = {"ISOLATED FORM": "iso", "FINAL FORM": "fin",
               "INITIAL FORM": "ini", "MEDIAL FORM": "med"}


def _build_presentation_map():
    mapping = {}
    for cp in list(range(0xFB50, 0xFC00)) + list(range(0xFE70, 0xFF00)) + [0x0640, 0xFDF2]:
        ch = chr(cp)
        name = unicodedata.name(ch, "")
        if cp == 0xFDF2 or (0xFDF0 <= cp <= 0xFDFC and "ALLAH" in name):
            # Allah ligature -> 4 glyphs in VISUAL LTR order (line already reversed by bidi)
            mapping[ch] = [("ه", "fin"), ("ل", "med"), ("ل", "ini"), ("ا", "iso")]
            continue
        if "LIGATURE" in name and "LAM" in name and "ALEF" in name:
            form = next((v for k, v in FORM_SUFFIX.items() if name.endswith(k)), "iso")
            lig_form = "fin" if form in ("fin", "med") else "iso"
            if "ALEF WITH MADDA ABOVE" in name:
                mapping[ch] = [("لآ", lig_form)]
            elif "ALEF WITH HAMZA BELOW" in name:
                mapping[ch] = [("لإ", lig_form)]
            elif "ALEF WITH HAMZA ABOVE" in name:
                mapping[ch] = [("لأ", lig_form)]
            else:
                mapping[ch] = [("لا", lig_form)]
            continue
        if "LIGATURE" in name:
            rest = name.replace("ARABIC LIGATURE ", "")
            form = next((v for k, v in FORM_SUFFIX.items() if rest.endswith(" " + k)), None)
            if form:
                stem = rest[: -(len([k for k in FORM_SUFFIX if rest.endswith(" " + k)][0]) + 1)]
                base = LETTER_NAME_TO_BASE.get(stem)
                if base:
                    mapping[ch] = [(base, form)]
                    continue
        if "TATWEEL" in name:
            mapping[ch] = [("ـ", "iso")]
            continue
        m = name.replace("ARABIC LETTER ", "")
        form = "iso"
        for suf, f in FORM_SUFFIX.items():
            if m.endswith(" " + suf):
                form = f
                m = m[: -(len(suf) + 1)]
                break
        base = LETTER_NAME_TO_BASE.get(m)
        if base:
            mapping[ch] = [(base, form)]
    for p in ["؟", "،", "؛", "«", "»", "ـ"]:
        mapping[p] = [(p, "iso")]
    return mapping


PRESENTATION_MAP = _build_presentation_map()

BASE_ORDER = ["ء", "آ", "أ", "ؤ", "إ", "ئ", "ا", "ب", "ة", "ت", "ث", "ج", "ح", "خ",
              "د", "ذ", "ر", "ز", "س", "ش", "ص", "ض", "ط", "ظ", "ع", "غ", "ف", "ق",
              "ك", "ل", "م", "ن", "ه", "و", "ى", "ي", "ڤ", "لا", "لأ", "لإ", "لآ"]
FORM_ORDER = ["iso", "fin", "ini", "med"]


def assign_codes():
    codes = {}
    code = CODE_START
    for base in BASE_ORDER:
        for form in FORM_ORDER:
            if (base, form) in GLYPHS:
                codes[(base, form)] = code
                code += 1
    for punct in ["؟", "،", "؛", "«", "»", "ـ"]:
        if (punct, "iso") in GLYPHS and (punct, "iso") not in codes:
            codes[(punct, "iso")] = code
            code += 1
    return codes


GLYPH_CODE = assign_codes()


def _codes_for_keys(keys):
    codes = []
    for key in keys:
        if key in GLYPH_CODE:
            codes.append(GLYPH_CODE[key])
        else:
            fb = next((GLYPH_CODE[(key[0], f)] for f in ("iso", "fin")
                       if (key[0], f) in GLYPH_CODE), None)
            if fb is not None:
                codes.append(fb)
    return codes


CHAR_TO_CODES = {
    ch: _codes_for_keys(keys) for ch, keys in PRESENTATION_MAP.items()
}
for _cp in (0xFBE8, 0xFBE9):
    CHAR_TO_CODES[chr(_cp)] = _codes_for_keys([("ى", "iso")])


def glyph_to_tile(grid, dy=0):
    """12x16 '#' grid -> 32-byte SoM tile (bytes 0..15 = x 0..7, bytes 16..31 = x 8..15, LSB-first)."""
    rows = list(grid)
    assert len(rows) == 12 and all(len(r) == 16 for r in rows)
    left = bytearray(16)
    right = bytearray(16)
    clipped = 0
    for y, r in enumerate(rows):
        ny = y + dy
        if not (0 <= ny < 12):
            clipped += r.count("#")
            continue
        b0, b1 = 0, 0
        for x in range(8):
            if r[x] == "#":
                b0 |= (1 << x)
        for x in range(8, 16):
            if r[x] == "#":
                b1 |= (1 << (x - 8))
        left[ny] = b0
        right[ny] = b1
    return bytes(left) + bytes(right), clipped


def reshaped_char_to_codes(ch):
    """Presentation-form char -> [game codes] or None if unmapped."""
    codes = CHAR_TO_CODES.get(ch)
    return codes if codes else None


if __name__ == "__main__":
    print(f"Rooyin 10px glyphs: {len(GLYPHS)}, assigned codes: {len(GLYPH_CODE)} "
          f"0x{CODE_START:04X}..0x{max(GLYPH_CODE.values()):04X}")
    unreachable = [k for k in GLYPHS if k not in GLYPH_CODE]
    print("glyphs without code:", unreachable)
    total_clip = sum(glyph_to_tile(g)[1] for g in GLYPHS.values())
    print("pixels clipped:", total_clip)
    ws = [GLYPH_WIDTH[k] for k in GLYPH_CODE]
    print(f"VWF widths: min={min(ws)}, max={max(ws)}, avg={sum(ws)/len(ws):.2f}px")
