#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Comprehensive regression test suite for Sword of Mana Arabic text & font engine."""
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import arabic_glyphs as AG
import arabic_text
import build_arabic_rom as BAR

TOK_RE = re.compile(r"\{[^{}]*\}")
DIAC_RE = re.compile(r"[\u064B-\u065F\u0670]")


def test_font_engine():
    assert len(AG.GLYPH_CODE) == 132, f"expected 132 Rooyin glyphs, got {len(AG.GLYPH_CODE)}"
    for key, code in AG.GLYPH_CODE.items():
        assert 0x010C <= code <= 0x018F, f"code out of safe kanji range: {hex(code)}"
        assert code not in (0x04A1, 0x04A2), "collides with original punctuation"
        tile, clipped = AG.glyph_to_tile(AG.GLYPHS[key])
        assert len(tile) == 32
        assert clipped == 0, f"glyph {key} clipped {clipped} pixels"
        # Rows 12..15 must be zero (SoM draws y=0..11 only)
        assert tile[12:16] == b"\x00\x00\x00\x00", f"glyph {key} left rows 12..15 non-zero"
        assert tile[28:32] == b"\x00\x00\x00\x00", f"glyph {key} right rows 12..15 non-zero"
        w = AG.GLYPH_WIDTH[key]
        assert 1 <= w <= 16, f"invalid VWF width {w} for {key}"
    # Verify Allah decomposition is visual LTR: هـ + ل + ل + ا
    allah_codes = AG.reshaped_char_to_codes("\uFDF2")
    assert allah_codes == [
        AG.GLYPH_CODE[("ه", "fin")],
        AG.GLYPH_CODE[("ل", "med")],
        AG.GLYPH_CODE[("ل", "ini")],
        AG.GLYPH_CODE[("ا", "iso")],
    ], f"Allah visual order wrong: {allah_codes}"
    # Verify dedicated lam-alef ligatures (single glyph each)
    for cp in (0xFEFB, 0xFEFC, 0xFEF7, 0xFEF8, 0xFEF9, 0xFEFA, 0xFEF5, 0xFEF6):
        codes = AG.reshaped_char_to_codes(chr(cp))
        assert codes and len(codes) == 1, f"lam-alef U+{cp:04X} not single glyph: {codes}"
    print("[PASS] test_font_engine (132 Rooyin glyphs, 0 clip, VWF 1..11px, Allah & lam-alef OK)")


def test_bidi_and_tokens():
    # {A}, {END_COLOR}, {END_CHOICES} must stay at visual line end
    s1 = "{RED}لا يجوز لأحد لمس\nختم الأثر.{A}\nالقبر المظلم!{END_COLOR}"
    v1 = arabic_text.prepare_arabic_for_game(s1)
    lines1 = v1.split("\n")
    assert lines1[0].startswith("{RED}"), f"RED misplaced: {lines1[0]!r}"
    assert lines1[1].endswith("{A}"), f"A misplaced: {lines1[1]!r}"
    assert lines1[2].endswith("{END_COLOR}"), f"END_COLOR misplaced: {lines1[2]!r}"

    s2 = "{HERO}:\n {CHOICE}للانتقام لوالدي!\n {CHOICE}نعم؟{END_CHOICES}"
    v2 = arabic_text.prepare_arabic_for_game(s2)
    lines2 = v2.split("\n")
    assert lines2[0] == "{HERO}:"
    assert lines2[1].startswith(" {CHOICE}!"), f"CHOICE '!' not on LEFT: {lines2[1]!r}"
    assert lines2[2].startswith(" {CHOICE}؟") and lines2[2].endswith("{END_CHOICES}"), f"CHOICE '؟' or END_CHOICES misplaced: {lines2[2]!r}"

    # {HERO} inline in Arabic RTL question keeps {HERO} on RIGHT and '؟' on LEFT
    s2b = "{HERO} هل أنت بخير؟"
    v2b = arabic_text.prepare_arabic_for_game(s2b)
    assert v2b.startswith("؟") and v2b.endswith("{HERO}"), f"RTL HERO/؟ order wrong: {v2b!r}"

    # Numbers and Latin islands preserved inside Arabic
    s3 = "حصلت على 1000 قطعة Lucre و 50 HP؟"
    v3 = arabic_text.prepare_arabic_for_game(s3)
    assert "1000" in v3 and "Lucre" in v3 and "50" in v3 and "HP" in v3 and v3.startswith("؟"), f"mixed RTL order wrong: {v3!r}"

    # English-only line identity
    en = "{HERO}:\nPlease tell me, adventurer.{A}"
    assert arabic_text.prepare_arabic_for_game(en) == en

    # Arabic-Indic digits converted to Western
    v4 = arabic_text.prepare_arabic_for_game("المستوى ٢٥")
    assert "25" in v4
    print("[PASS] test_bidi_and_tokens (RED/END_COLOR/A/CHOICE/END_CHOICES/mixed/digits OK)")


def test_full_corpus_encoding():
    en_dlg = json.load(open(os.path.join(ROOT, "text/source-en/dialogo.json"), encoding="utf-8"))
    ar_dlg = {int(k): v for k, v in json.load(open(os.path.join(ROOT, "text/ar/dialogue.json"), encoding="utf-8")).items()}
    ar_menus = json.load(open(os.path.join(ROOT, "text/ar/menus.json"), encoding="utf-8"))
    ar_sys = json.load(open(os.path.join(ROOT, "text/ar/system.json"), encoding="utf-8"))

    non_blank_en = [e for e in en_dlg if e["texto"].strip() and e["texto"] != "{BLANK}"]
    assert len(ar_dlg) == len(non_blank_en) == 4335, f"expected 4335 dialogues, got {len(ar_dlg)} vs {len(non_blank_en)}"

    # Build encoder using work ROM map
    work_copy = os.path.join(ROOT, "build", "g1", "work", "Sword of Mana (USA, Australia) - Copia.gba")
    sys.path.insert(0, os.path.join(ROOT, "build", "g1", "work", "SeiSaboten"))
    sys.path.insert(0, os.path.join(ROOT, "build", "g1", "work", "tools"))
    import menus as menus_mod
    mf, tm, master = menus_mod.carregar(work_copy)
    latin_map = BAR.build_dialogue_enc_map(mf, tm)
    for ch, code in master.enc_map.items():
        latin_map.setdefault(ch, code)
    enc_d = BAR.ArabicEncoder(latin_map, b"\x80")
    enc_m = BAR.ArabicEncoder(latin_map, (0x11FF).to_bytes(2, "big"))

    # Validate every single dialogue
    for e in non_blank_en:
        eid = e["id"]
        ar = ar_dlg[eid]
        assert not DIAC_RE.search(ar), f"diacritic in dialogue {eid}"
        assert sorted(TOK_RE.findall(e["texto"])) == sorted(TOK_RE.findall(ar)), f"token mismatch {eid}"
        assert e["texto"].count("{A}") == ar.count("{A}"), f"page count mismatch {eid}"
        assert len(ar.split("\n")) <= len(e["texto"].split("\n")) + 2, f"excessive line count {eid}"
        enc = enc_d.encode(ar)
        for ln in enc.split(b"\x80"):
            assert BAR.visible_code_len(ln) <= 35, f"dialogue {eid} line > 35 codes"
        # Strict VWF pixel-width bound check on every prose line (<= 145px; choice lines <= 160px)
        import reflow_dialogue_boxes as RDB
        if not hasattr(test_full_corpus_encoding, "_vwf"):
            test_full_corpus_encoding._vwf = RDB.build_vwf_widths()
        for pg in ar.split("{A}"):
            for raw_ln in pg.split("\n"):
                s_ln = raw_ln.strip()
                if not s_ln or RDB.is_speaker_header(s_ln):
                    continue
                px_w = RDB.measure_line_px(s_ln, test_full_corpus_encoding._vwf)
                limit = 160 if "{CHOICE}" in s_ln else 145
                assert px_w <= limit, f"dialogue {eid} line width {px_w}px > {limit}px: {s_ln!r}"
        # Check {END_COLOR} never precedes {RED}
        vis = arabic_text.prepare_arabic_for_game(ar.replace("ACTOR2", "{ACTOR2}"))
        for vln in vis.split("\n"):
            if "{RED}" in vln and "{END_COLOR}" in vln:
                assert vln.find("{RED}") < vln.find("{END_COLOR}"), f"RED/END_COLOR order in {eid}"
            if "{END_COLOR}" in vln:
                assert vln.endswith("{END_COLOR}"), f"END_COLOR not at line end in {eid}: {vln!r}"

    # Verify zero unintended 'عبد' and Save prompt updated
    for eid_check, txt_check in ar_dlg.items():
        if ("عبد" in txt_check or "عبيد" in txt_check or "عبودية" in txt_check):
            assert ("عبد الله" in txt_check or "معبد" in txt_check), f"unintended عبد in dialogue {eid_check}"
    assert "هل تريد تخزين لعبتك؟" in ar_dlg[1893], "ID 1893 save prompt mismatch"

    # Validate every menu string (including unlocked sub-table 43 area names)
    assert "43" in ar_menus and len([v for v in ar_menus["43"].values() if v]) >= 530, "tb=43 area names missing"
    n_m = 0
    for tb, entries in ar_menus.items():
        for idx, text in entries.items():
            if text is None:
                continue
            enc_m.encode(text)
            n_m += 1

    # Validate every system string
    for idx, text in ar_sys.items():
        b = enc_m.encode(text)
        assert len(b) % 2 == 0, f"system {idx} odd bytes"

    print(f"[PASS] test_full_corpus_encoding (4335 dialogues, {n_m} menus, {len(ar_sys)} system strings = 0 errors)")


if __name__ == "__main__":
    test_font_engine()
    test_bidi_and_tokens()
    test_full_corpus_encoding()
    print("ALL REGRESSION TESTS PASSED!")
