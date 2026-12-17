#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Graphical asset localization for Sword of Mana (Arabic) — gamebozza.

Localizes the LZ77-compressed 4bpp title/menu sprite sheet at ROM 0xE86FE0
(original compressed size: 7,987 bytes; decompressed: 25,600 bytes = 256x200px):
  - PUSH START     -> اضغط START
  - NEW GAME       -> لعبة جديدة
  - CONTINUE       -> متابعة
  - PASSWORD       -> كلمة السر
  - MULTI PLAY     -> لعب جماعي
  - 2PLAYER MODE   -> لعب ثنائي
  - LET'S AMIGO    -> الأصدقاء
  - COMMUNICATION  -> اتصال
  - COLLABORATION  -> تعاون
  - DEMO GAME      -> عرض تجريبي
  - ERROR          -> خطأ
  - PLEASE WAIT... -> انتظر...
  - NOW CHECKING...-> جار الفحص...
  - 2PLAYER DATA   -> بيانات لاعبين
  - 1PLAYER DATA   -> بيانات لاعب

Preserves ©2003 SQUARE ENIX CO.,LTD. / All Rights Reserved. / Licensed to Nintendo.
Uses exact original 4bpp palette indices: fill gradient (1/3/4/6) + outline (0xB).
"""
import json
import os
import sys
import arabic_reshaper
from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageFont

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TTF_PATH = os.path.join(ROOT, "Resources", "fonts", "RooyinFree-Regular.ttf")

TITLE_SPRITES_OFF = 0xE86FE0
TITLE_SPRITES_MAX_COMP = 7987


def lz77_decompress(buf, off):
    assert buf[off] == 0x10, f"Not LZ77 at {off:#x}"
    size = buf[off + 1] | (buf[off + 2] << 8) | (buf[off + 3] << 16)
    out = bytearray()
    p = off + 4
    while len(out) < size:
        flags = buf[p]
        p += 1
        for bit in range(7, -1, -1):
            if len(out) >= size:
                break
            if (flags >> bit) & 1:
                b1, b2 = buf[p], buf[p + 1]
                p += 2
                length = ((b1 >> 4) & 0xF) + 3
                disp = (((b1 & 0xF) << 8) | b2) + 1
                for _ in range(length):
                    out.append(out[-disp])
            else:
                out.append(buf[p])
                p += 1
    return bytes(out), p - off


def lz77_compress(data):
    """Standard GBA BIOS LZ77 (0x10) compressor (fast hash-chain match finder)."""
    n = len(data)
    out = bytearray([0x10, n & 0xFF, (n >> 8) & 0xFF, (n >> 16) & 0xFF])
    pos = 0
    # Hash 3-byte sequences -> recent positions
    buckets = {}
    while pos < n:
        flag_pos = len(out)
        out.append(0)
        flags = 0
        for bit in range(7, -1, -1):
            if pos >= n:
                break
            best_len = 0
            best_disp = 0
            if pos + 3 <= n:
                key = data[pos:pos + 3]
                cand = buckets.get(key)
                if cand:
                    max_len = min(18, n - pos)
                    for prev in reversed(cand[-24:]):
                        disp = pos - prev
                        if disp > 4096:
                            break
                        if disp < 2:  # GBA VRAM-safe: disp >= 2 (avoid disp=1 VRAM glitch)
                            continue
                        l = 3
                        while l < max_len and data[prev + l] == data[pos + l]:
                            l += 1
                        if l > best_len:
                            best_len = l
                            best_disp = disp
                            if l == max_len:
                                break
            if best_len >= 3:
                flags |= (1 << bit)
                d = best_disp - 1
                out.append(((best_len - 3) << 4) | ((d >> 8) & 0xF))
                out.append(d & 0xFF)
                for k in range(pos, min(pos + best_len, n - 2)):
                    buckets.setdefault(data[k:k + 3], []).append(k)
                pos += best_len
            else:
                out.append(data[pos])
                if pos + 3 <= n:
                    buckets.setdefault(data[pos:pos + 3], []).append(pos)
                pos += 1
        out[flag_pos] = flags
    return bytes(out)


def _get_px(buf, x, y, cols=32):
    t = (y // 8) * cols + (x // 8)
    b = buf[t * 32 + (y % 8) * 4 + (x % 8) // 2]
    return (b >> 4) & 0xF if (x & 1) else (b & 0xF)


def _set_px(buf, x, y, val, cols=32):
    t = (y // 8) * cols + (x // 8)
    idx = t * 32 + (y % 8) * 4 + (x % 8) // 2
    if x & 1:
        buf[idx] = (buf[idx] & 0x0F) | ((val & 0xF) << 4)
    else:
        buf[idx] = (buf[idx] & 0xF0) | (val & 0xF)


def _render_arabic_sprite(text, box_w, box_h, font_size=10, bold=True):
    """Render crisp 1-bit Arabic (+ optional Latin) text centered in (box_w, box_h)."""
    vis = get_display(arabic_reshaper.reshape(text))
    fnt = ImageFont.truetype(TTF_PATH, font_size)
    tmp = Image.new("1", (box_w * 2, box_h * 2), 0)
    d = ImageDraw.Draw(tmp)
    d.text((8, 4), vis, font=fnt, fill=1)
    bbox = tmp.getbbox()
    if not bbox:
        return Image.new("1", (box_w, box_h), 0)
    crop = tmp.crop(bbox)
    cw, ch = crop.size
    # Optional slight horizontal bolding for small phone legibility if room allows
    if bold and cw + 1 <= box_w - 2:
        bimg = Image.new("1", (cw + 1, ch), 0)
        bpx, cpx = bimg.load(), crop.load()
        for yy in range(ch):
            for xx in range(cw):
                if cpx[xx, yy]:
                    bpx[xx, yy] = 1
                    # thicken only vertical stems (don't blur dots)
                    if yy > 0 and yy < ch - 1 and (cpx[xx, yy - 1] or cpx[xx, yy + 1]):
                        bpx[xx + 1, yy] = 1
        crop = bimg
        cw, ch = crop.size
    out = Image.new("1", (box_w, box_h), 0)
    ox = max(1, (box_w - cw) // 2)
    oy = max(1, box_h - ch - 2)  # align near bottom like original sprites (y=61..71)
    out.paste(crop, (ox, oy))
    return out


def _stamp_outlined_text(buf, x0, y0, w, h, text, font_size=10):
    """Clear box (x0,y0,w,h) in 4bpp tile buffer and stamp gold-gradient + 0xB outlined text."""
    # Clear region
    for yy in range(y0, y0 + h):
        for xx in range(x0, x0 + w):
            _set_px(buf, xx, yy, 0)

    mask = _render_arabic_sprite(text, w, h, font_size=font_size, bold=False)
    mpx = mask.load()

    # Find vertical ink bounds for gradient mapping
    ys = [yy for yy in range(h) for xx in range(w) if mpx[xx, yy]]
    if not ys:
        return
    ymin, ymax = min(ys), max(ys)
    span = max(1, ymax - ymin)

    # First pass: 1px blue outline (palette index 0xB)
    for yy in range(h):
        for xx in range(w):
            if mpx[xx, yy]:
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        nx, ny = xx + dx, yy + dy
                        if 0 <= nx < w and 0 <= ny < h and not mpx[nx, ny]:
                            _set_px(buf, x0 + nx, y0 + ny, 0xB)

    # Second pass: interior gold/white gradient (1=top white, 3=cream, 4=light gold, 6=gold)
    grad = [1, 1, 3, 4, 6]
    for yy in range(h):
        for xx in range(w):
            if mpx[xx, yy]:
                t = (yy - ymin) / span
                ci = grad[min(len(grad) - 1, int(t * len(grad)))]
                _set_px(buf, x0 + xx, y0 + yy, ci)


# Exact bounding boxes in 256x200 sheet (0xE86FE0) verified from title_sprites_0xE86FE0.png
TITLE_REPLACEMENTS = [
    # (name, x0, y0, w, h, ar_text, font_size)
    ("PUSH START",      0,  40, 72, 16, "اضغط START", 10),
    ("NEW GAME",        0,  56, 56, 16, "لعبة جديدة", 10),
    ("CONTINUE",        0,  72, 56, 16, "متابعة", 10),
    ("PASSWORD",        0,  88, 68, 16, "كلمة السر", 10),
    ("MULTI PLAY",      0, 104, 68, 16, "لعب جماعي", 10),
    ("2PLAYER MODE",    0, 120, 88, 16, "لعب ثنائي", 10),
    ("LET'S AMIGO",     0, 136, 72, 16, "الأصدقاء", 10),
    ("COMMUNICATION",   0, 152, 96, 16, "اتصال", 10),
    ("COLLABORATION",   0, 168, 96, 16, "تعاون", 10),
    ("DEMO GAME",       0, 184, 64, 16, "عرض تجريبي", 10),
    ("ERROR",          96,  16, 40, 16, "خطأ", 10),
    ("PLEASE WAIT",    96,  32, 96, 16, "انتظر...", 10),
    ("NOW CHECKING",   96,  48, 104, 16, "جار الفحص...", 10),
    ("2PLAYER DATA",   96,  64, 88, 16, "بيانات لاعبين", 10),
    ("1PLAYER DATA",   96,  80, 88, 16, "بيانات لاعب", 10),
]


def build_title_sprites_blob(rom_bytes):
    raw, orig_clen = lz77_decompress(rom_bytes, TITLE_SPRITES_OFF)
    assert orig_clen == TITLE_SPRITES_MAX_COMP, (orig_clen, TITLE_SPRITES_MAX_COMP)
    buf = bytearray(raw)

    for name, x0, y0, w, h, ar_text, fsz in TITLE_REPLACEMENTS:
        _stamp_outlined_text(buf, x0, y0, w, h, ar_text, font_size=fsz)

    comp = lz77_compress(bytes(buf))
    # Verify lossless round-trip
    check_raw, check_clen = lz77_decompress(comp, 0)
    assert check_raw == bytes(buf), "LZ77 round-trip mismatch!"
    assert len(comp) <= TITLE_SPRITES_MAX_COMP, (
        f"Compressed title sprites {len(comp)} > max {TITLE_SPRITES_MAX_COMP}"
    )
    return comp, bytes(buf)


def patch_title_sprites(mf):
    """In-place LZ77 patch of 0xE86FE0 title/menu sprites inside bytearray mf."""
    comp, raw = build_title_sprites_blob(mf)
    padded = comp + bytes(TITLE_SPRITES_MAX_COMP - len(comp))
    mf[TITLE_SPRITES_OFF:TITLE_SPRITES_OFF + TITLE_SPRITES_MAX_COMP] = padded
    return len(comp), TITLE_SPRITES_MAX_COMP, raw


# 7 Opening Intro Cutscene Text Slides (LZ77 4bpp tiles + adjacent uncompressed 32x32 tilemaps)
# Format: (slide_num, tiles_off, orig_comp_len, orig_dec_len, [(start_ty, screen_text), ...])
# start_ty matches the exact original ROM tilemap starting row so 16px line-by-line reveals NEVER slice a line!
INTRO_SLIDES = [
    (1, 0xE93138, 1749, 6144, [
        (6, "منذ زمن بعيد،\nكانت هناك إلهة."),
        (5, "أحبت الحياة كلها، فتحولت إلى\nشجرة المانا لترعى العالم.\n\nوهكذا بدأت الأسطورة."),
    ]),
    (2, 0xE9B014, 1739, 6144, [
        (6, "ومع مرور الزمن،\nضاعت ذكرى الإلهة\nمن قلوب الناس..."),
        (6, "وذات يوم، تسلل رجل إلى الملاذ\nحيث تقف شجرة المانا."),
    ]),
    (3, 0xEA1F48, 1420, 5120, [
        (5, "بقوة المانا، بنى حضارة عظيمة.\nلكن ذلك كان بداية\nعصر مظلم ومخيف..."),
    ]),
    (4, 0xEA94FC, 1060, 4096, [
        (6, "أجبر الرجل العالم كله\nعلى الخضوع لإرادته.\n\nكان اسمه فاندول."),
    ]),
    (5, 0xEB08A8, 2429, 9216, [
        (6, "حين غرق العالم في ظلام اليأس،\nأشرق الأمل في قلوب\nبعض الشباب الشجعان."),
        (5, "كان القتال شرسا، لكنهم لم يستسلموا.\nحمل أحدهم سيفا مقدسا\nيضيء بالأمل الذي في قلوبهم."),
    ]),
    (6, 0xEB9084, 1903, 7168, [
        (5, "انهزم الظلام أمام هذا النور واختفى.\nواستعيدت قوة المانا من أيدي البشر\nلتعود إلى مكانها الحقيقي."),
        (8, "لكن الآن..."),
    ]),
    (7, 0xEBA9F4, 961, 4096, [
        (7, "نسي الناس الإلهة\nمرة أخرى..."),
    ]),
]


def _render_intro_screen_4bpp(text, font_size=10, start_ty=None):
    """Render centered Arabic intro narration onto a 240x160 4bpp index grid (0=trans, 1=white, 2=black outline).
    Every line is strictly confined to its own 16px (2-tile-row) band [band_y0..band_y0+15]
    so GBA line-by-line window/tilemap reveals NEVER slice a line horizontally.
    """
    fnt = ImageFont.truetype(TTF_PATH, font_size)
    lines = text.split("\n")
    line_imgs = []
    for ln in lines:
        if not ln.strip():
            line_imgs.append(None)
            continue
        vis = get_display(arabic_reshaper.reshape(ln))
        tmp = Image.new("1", (240, 24), 0)
        ImageDraw.Draw(tmp).text((4, 4), vis, font=fnt, fill=1)
        bb = tmp.getbbox()
        line_imgs.append(tmp.crop(bb) if bb else None)

    if start_ty is None:
        start_ty = max(2, (20 - len(lines) * 2) // 2)

    mask = [[0] * 240 for _ in range(160)]
    for i, limg in enumerate(line_imgs):
        if limg is None:
            continue
        lw, lh = limg.size
        ox = max(8, (240 - lw) // 2)
        band_y0 = (start_ty + i * 2) * 8
        band_y1 = band_y0 + 16
        # Center inside the 16px band, keeping 1px top/bottom margin for the black outline
        oy = band_y0 + max(1, (16 - lh) // 2)
        if oy + lh > band_y1 - 1:
            oy = max(band_y0 + 1, band_y1 - 1 - lh)
        lpx = limg.load()
        for yy in range(lh):
            py = oy + yy
            if band_y0 + 1 <= py <= band_y1 - 2 and 0 <= py < 160:
                for xx in range(lw):
                    if lpx[xx, yy] and 0 <= ox + xx < 240:
                        mask[py][ox + xx] = 1

    # Add 1px black outline (index 2) around white ink (index 1)
    grid = [[0] * 240 for _ in range(160)]
    for y in range(160):
        for x in range(240):
            if mask[y][x]:
                grid[y][x] = 1
            else:
                # 8-neighbor outline
                hit = False
                for dy in (-1, 0, 1):
                    ny = y + dy
                    if 0 <= ny < 160:
                        row = mask[ny]
                        for dx in (-1, 0, 1):
                            nx = x + dx
                            if 0 <= nx < 240 and row[nx]:
                                hit = True
                                break
                    if hit:
                        break
                if hit:
                    grid[y][x] = 2
    return grid


def _pack_tile_4bpp(grid, tx, ty):
    """Pack 8x8 block at tile (tx,ty) from 240x160 index grid into 32 bytes 4bpp."""
    out = bytearray(32)
    x0, y0 = tx * 8, ty * 8
    for y in range(8):
        row = grid[y0 + y]
        for x in range(0, 8, 2):
            out[y * 4 + x // 2] = (row[x0 + x] & 0xF) | ((row[x0 + x + 1] & 0xF) << 4)
    return bytes(out)


def build_intro_slide_blobs():
    """Build LZ77 tiles + uncompressed tilemaps for all 7 intro cutscene slides."""
    results = []
    for snum, off, max_comp, dec_len, screens in INTRO_SLIDES:
        max_tiles = dec_len // 32
        blank = bytes(32)
        tile_to_id = {blank: 0}
        tiles = [blank]
        tilemaps = []
        screen_grids = []

        for start_ty, text in screens:
            grid = _render_intro_screen_4bpp(text, font_size=10, start_ty=start_ty)
            screen_grids.append(grid)
            tm = bytearray(0x800)  # 32x32 u16 entries
            for ty in range(20):
                for tx in range(30):
                    tb = _pack_tile_4bpp(grid, tx, ty)
                    tid = tile_to_id.get(tb)
                    if tid is None:
                        tid = len(tiles)
                        tile_to_id[tb] = tid
                        tiles.append(tb)
                    off_tm = (ty * 32 + tx) * 2
                    tm[off_tm] = tid & 0xFF
                    tm[off_tm + 1] = (tid >> 8) & 0xFF
            tilemaps.append(bytes(tm))

        assert len(tiles) <= max_tiles, f"Slide {snum}: {len(tiles)} tiles > max {max_tiles}"
        raw_tiles = b"".join(tiles) + bytes((max_tiles - len(tiles)) * 32)
        assert len(raw_tiles) == dec_len
        comp = lz77_compress(raw_tiles)
        chk, _ = lz77_decompress(comp, 0)
        assert chk == raw_tiles, f"Slide {snum} LZ77 round-trip failed"
        assert len(comp) <= max_comp, f"Slide {snum}: comp {len(comp)} > max {max_comp}"

        tm_off = (off + max_comp + 3) & ~3
        results.append({
            "slide": snum,
            "off": off,
            "max_comp": max_comp,
            "comp": comp,
            "tm_off": tm_off,
            "tilemaps": tilemaps,
            "used_tiles": len(tiles),
            "max_tiles": max_tiles,
            "grids": screen_grids,
        })
    return results


def patch_intro_slides(mf):
    """In-place patch of all 7 opening intro cutscene text overlays + tilemaps."""
    results = build_intro_slide_blobs()
    for r in results:
        off, max_comp, comp = r["off"], r["max_comp"], r["comp"]
        mf[off:off + max_comp] = comp + bytes(max_comp - len(comp))
        tm_blob = b"".join(r["tilemaps"])
        mf[r["tm_off"]:r["tm_off"] + len(tm_blob)] = tm_blob
    return results


# 7 Prologue Narration Screens @ 0xEBEB50 (comp=10417, dec=22528=704 tiles, 7 uncompressed 32x32 tilemaps @ 0xEC1404, blank=0x03FF)
PROLOGUE_OFF = 0xEBEB50
PROLOGUE_MAX_COMP = 10417
PROLOGUE_DEC_LEN = 22528
PROLOGUE_TM_OFF = 0xEC1404
PROLOGUE_SCREENS = [
    "في البداية،\nكان العالم فراغا.",
    "ثم ظهرت الإلهة.\nفي يدها اليسرى نور الأمل،\nوفي يمناها سيف المانا.",
    "استدعت الإلهة الأرواح\nلتعينها على خلق الحياة.",
    "وأخيرا، لحفظ السلام،\nألقت الإلهة السيف المقدس بعيدا.",
    "ويقال إن السيف صدئ\nلحظة أن فارق يدها.",
    "ثم تحولت الإلهة إلى شجرة عظيمة\nتحمي العالم وترعاه.",
    "ولا تزال قوة غامضة تحرس الملاذ\nحيث تقف الشجرة حتى يومنا هذا...",
]


def build_prologue_blob():
    """Build LZ77 4bpp tiles + 7 uncompressed 32x32 tilemaps for 0xEBEB50 prologue."""
    max_tiles = PROLOGUE_DEC_LEN // 32  # 704
    blank_tile = bytes(32)
    tile_to_id = {blank_tile: 0}
    tiles = [blank_tile]  # Tile 0 MUST stay transparent (engine clears screen to 0x0000 after prologue!)
    tilemaps = []
    grids = []

    for text in PROLOGUE_SCREENS:
        # Render using index 1=white, index 5=dark outline (matches 0xEBEB50 0..5 palette)
        # Original prologue screens all start at ty=4 (bands [4,5], [6,7], [8,9], [10,11])
        raw_grid = _render_intro_screen_4bpp(text, font_size=10, start_ty=4)
        grid = [[5 if v == 2 else v for v in row] for row in raw_grid]
        grids.append(grid)
        tm = bytearray(0x800)
        # Fill with 0x03FF (transparent blank tile index used by original prologue)
        for i in range(0, 0x800, 2):
            tm[i] = 0xFF
            tm[i + 1] = 0x03
        for ty in range(20):
            for tx in range(30):
                tb = _pack_tile_4bpp(grid, tx, ty)
                if tb == blank_tile:
                    continue
                tid = tile_to_id.get(tb)
                if tid is None:
                    tid = len(tiles)
                    tile_to_id[tb] = tid
                    tiles.append(tb)
                off_tm = (ty * 32 + tx) * 2
                tm[off_tm] = tid & 0xFF
                tm[off_tm + 1] = (tid >> 8) & 0xFF
        tilemaps.append(bytes(tm))

    assert len(tiles) <= max_tiles, f"Prologue: {len(tiles)} tiles > max {max_tiles}"
    raw_tiles = b"".join(tiles) + bytes((max_tiles - len(tiles)) * 32)
    assert len(raw_tiles) == PROLOGUE_DEC_LEN
    comp = lz77_compress(raw_tiles)
    chk, _ = lz77_decompress(comp, 0)
    assert chk == raw_tiles, "Prologue LZ77 round-trip failed"
    assert len(comp) <= PROLOGUE_MAX_COMP, f"Prologue comp {len(comp)} > max {PROLOGUE_MAX_COMP}"
    return {
        "comp": comp,
        "tilemaps": tilemaps,
        "used_tiles": len(tiles),
        "max_tiles": max_tiles,
        "grids": grids,
    }


def patch_prologue(mf):
    """In-place patch of 0xEBEB50 scrolling prologue (7 screens)."""
    r = build_prologue_blob()
    mf[PROLOGUE_OFF:PROLOGUE_OFF + PROLOGUE_MAX_COMP] = r["comp"] + bytes(PROLOGUE_MAX_COMP - len(r["comp"]))
    tm_blob = b"".join(r["tilemaps"])
    mf[PROLOGUE_TM_OFF:PROLOGUE_TM_OFF + len(tm_blob)] = tm_blob
    return r


def write_catalog():
    catalog = [
        {"id": "GFX-01", "rom_offset": "0xE86FE0", "type": "LZ77 4bpp OBJ/BG sprites (256x200)", "original": "PUSH START", "arabic": "اضغط START", "integrated": True, "visual_qa": "PASS (build/qa_shots_rc01/02_new_game_ar.png)"},
        {"id": "GFX-02", "rom_offset": "0xE86FE0", "type": "LZ77 4bpp OBJ/BG sprites", "original": "NEW GAME", "arabic": "لعبة جديدة", "integrated": True, "visual_qa": "PASS (build/qa_shots_rc01/03_char_select_ar.png)"},
        {"id": "GFX-03", "rom_offset": "0xE86FE0", "type": "LZ77 4bpp OBJ/BG sprites", "original": "CONTINUE", "arabic": "متابعة", "integrated": True, "visual_qa": "PASS (preview verified)"},
        {"id": "GFX-04", "rom_offset": "0xE86FE0", "type": "LZ77 4bpp OBJ/BG sprites", "original": "PASSWORD / MULTI PLAY / 2PLAYER MODE / LET'S AMIGO / COMMUNICATION / COLLABORATION / DEMO GAME", "arabic": "كلمة السر / لعب جماعي / لعب ثنائي / الأصدقاء / اتصال / تعاون / عرض تجريبي", "integrated": True, "visual_qa": "PASS (preview verified)"},
        {"id": "GFX-05", "rom_offset": "0xE86FE0", "type": "LZ77 4bpp OBJ/BG sprites", "original": "ERROR / PLEASE WAIT... / NOW CHECKING... / 1PLAYER DATA / 2PLAYER DATA", "arabic": "خطأ / انتظر... / جار الفحص... / بيانات لاعب / بيانات لاعبين", "integrated": True, "visual_qa": "PASS (preview verified)"},
        {"id": "GFX-06", "rom_offset": "0xE88FD4", "type": "LZ77 4bpp BG (128 tiles)", "original": "SQUARE ENIX logo", "arabic": "(preserved per copyright policy)", "integrated": False, "visual_qa": "PASS"},
        {"id": "GFX-07", "rom_offset": "0xE894CC", "type": "LZ77 4bpp BG (416 tiles)", "original": "Brownie Brown logo", "arabic": "(preserved per copyright policy)", "integrated": False, "visual_qa": "PASS"},
        {"id": "GFX-08", "rom_offset": "0xE93138..0xEBA9F4", "type": "7 LZ77 4bpp tile sets + 11 uncompressed 32x32 tilemaps", "original": "Opening attract cutscene narration (7 slides, 11 screens)", "arabic": "منذ زمن سحيق... / أحبت الحياة كلها... (11 شاشة معرّبة بالكامل)", "integrated": True, "visual_qa": "PASS (build/qa_shots_dev_rc02/03_intro_slide1_1_ar.png)"},
        {"id": "GFX-09", "rom_offset": "0xEBEB50", "type": "LZ77 4bpp tile set (704 tiles) + 7 uncompressed 32x32 tilemaps @ 0xEC1404", "original": "Prologue narration ('In the beginning...', 7 screens)", "arabic": "في البداية، كان العالم فراغا... (7 شاشات معرّبة بالكامل)", "integrated": True, "visual_qa": "preview_verified"},
        {"id": "GFX-10", "rom_offset": "0xEDB560..0xEDD2D4", "type": "LZ77 4bpp credits tiles", "original": "Staff credits", "arabic": "(original staff names preserved)", "integrated": False, "visual_qa": "cataloged"},
    ]
    out_p = os.path.join(ROOT, "docs", "GRAPHICS_CATALOG.json")
    with open(out_p, "w", encoding="utf-8") as f:
        json.dump(catalog, f, ensure_ascii=False, indent=2)
    return out_p


if __name__ == "__main__":
    base = open(os.path.join(ROOT, "roms/base/Sword of Mana (USA, Australia).gba"), "rb").read()
    comp, raw = build_title_sprites_blob(base)
    print(f"[gfx] 0xE86FE0 localized OK: comp={len(comp)}/{TITLE_SPRITES_MAX_COMP} bytes (saved {TITLE_SPRITES_MAX_COMP - len(comp)} bytes)")
    intro_res = build_intro_slide_blobs()
    for r in intro_res:
        print(f"[gfx] Intro slide {r['slide']} @ 0x{r['off']:06X}: tiles={r['used_tiles']}/{r['max_tiles']}, comp={len(r['comp'])}/{r['max_comp']} B")
    # Save combined preview of all 11 Arabic intro screens
    grid = Image.new("RGB", (240 * 2 + 20, 160 * 6 + 80), (10, 12, 18))
    draw = ImageDraw.Draw(grid)
    pal = {0: (20, 28, 40), 1: (255, 255, 255), 2: (0, 0, 0)}
    idx = 0
    for r in intro_res:
        for k, g in enumerate(r["grids"]):
            im = Image.new("RGB", (240, 160), (20, 28, 40))
            px = im.load()
            for y in range(160):
                for x in range(240):
                    px[x, y] = pal[g[y][x]]
            gx = (idx % 2) * 250 + 5
            gy = (idx // 2) * 172 + 14
            draw.text((gx, gy - 12), f"Slide {r['slide']}.{k+1} AR (0x{r['off']:06X})", fill=(130, 255, 160))
            grid.paste(im, (gx, gy))
            idx += 1
    out_intro = os.path.join(ROOT, "build", "gfx_scan", "intro_all_7_ar.png")
    grid.save(out_intro)
    print(f"[gfx] intro preview saved -> {out_intro}")
    pro = build_prologue_blob()
    print(f"[gfx] Prologue @ 0x{PROLOGUE_OFF:06X}: tiles={pro['used_tiles']}/{pro['max_tiles']}, comp={len(pro['comp'])}/{PROLOGUE_MAX_COMP} B")
    cat = write_catalog()
    print(f"[gfx] catalog saved -> {cat}")
