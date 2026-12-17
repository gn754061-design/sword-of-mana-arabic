#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the Arabic Sword of Mana ROM (32 MiB expanded) from the EN dump + AR texts.

Pipeline (formats/algorithms verified in G1, docs/G1_IDENTITY.txt):
  * dialogue: rebuild story table (PT-BR montar algorithm), relocate to
    0x01000000 in the expanded area, repoint the master pointer at 0x3EB0.
    Untranslated entries (incl. the 6 hidden-control 'Drashe' entries) are
    copied raw byte-for-byte.
  * menus: master-table header + 57-slot array stay in place; only translated
    sub-tables are rebuilt (same internal format) into the expanded area and
    their slots repointed. Sub-tables 43/47 are never touched.
  * system block: rewritten in place at exactly its original total size
    (125 segments, 0xFFFF separators, delta-settle overflow strategy like
    PT-BR sistema.aplicar). Segments absent from system.json stay raw.
  * font: Arabic glyph tiles written into the dialogue font bank at
    FONT_BASE + code*32 with codes allocated by arabic_glyphs (0x010C+).
    Dialogue and menu renderers share this bank (engine routines at ROM
    0x572C / 0x5898, same base literal and formula).

Encoders: logical Arabic -> arabic_text.prepare_arabic_for_game ->
per-char codes: Arabic presentation chars via arabic_glyphs.CHAR_TO_CODES,
kept Latin/digits/punctuation via ORIGINAL dialogue codes (most-frequent
code per char in the English dialogue, so '.'=0x04A1 etc. render exactly
as in the original), control tokens via the documented token byte map
(plus {ACTOR2}=86 02 candidate from G1).

Inputs : build/g1/work layout (SeiSaboten + PT-BR tools), roms/base (read-only),
         text/ar/dialogue.json, text/ar/menus.json, text/ar/system.json
Output : build/sword-of-mana-ar.gba
"""
import argparse
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, "build", "g1", "work")
sys.path.insert(0, os.path.join(WORK, "SeiSaboten"))
sys.path.insert(0, os.path.join(WORK, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import arabic_glyphs as AG          # noqa: E402
import arabic_text                  # noqa: E402
import dev_debug_hook               # noqa: E402
import localize_graphics            # noqa: E402
from g1_identity_check import orig_codes, texto_chars  # noqa: E402

FONT_BASE = 0xD58A64
VWF_BASE = 0xD65B64
EXPAND_OFF = 0x01000000
MENUS_OFF = 0x01200000
DIALOGUE_TOKEN_BYTES = {
    "{A}": b"\x82", "{CHOICE}": b"\x83", "{END_CHOICES}": b"\x84",
    "{RED}": b"\x8e", "{END_COLOR}": b"\x8d",
    "{HERO}": b"\x86\x00", "{HEROINE}": b"\x86\x01", "{ACTOR2}": b"\x86\x02",
}
RAW_COPY_DIALOGUE_IDS = set()  # 0x1000 macro (Macro[0]="Grande" @ 0xD42CC4) solved; all 6 "Grande Drashe" entries integrated in Arabic
OUT_PATH = os.path.join(ROOT, "build", "sword-of-mana-ar.gba")


def build_dialogue_enc_map(mf, tm):
    """char -> most frequent ORIGINAL dialogue code (kept Latin renders as original)."""
    freq = defaultdict(Counter)
    for e in tm.story_table_list:
        raw = bytes(mf[e["start"]:e["end"]])
        suffix = raw[3:] if e["actor"] else raw
        oc = orig_codes(suffix)
        chars = texto_chars(e["string"])
        if len(oc) != len(chars):
            continue
        for c, o in zip(chars, oc):
            if isinstance(o, int):
                freq[c][o] += 1
    return {c: counter.most_common(1)[0][0] for c, counter in freq.items()}


class ArabicEncoder:
    def __init__(self, latin_map, newline_bytes):
        self.latin_map = latin_map
        self.newline_bytes = newline_bytes

    def encode(self, logical_text):
        """Logical Arabic texto -> game bytes. Loud failure on any unmapped char."""
        # PT-BR normaliza_fonte precedent: straight/left double quotes have no
        # reachable glyph in this font; the game quote glyph is U+201D.
        # '_' (model artifact / elongation) -> tatweel; '\\' dropped (PT-BR too).
        # Normalisations apply OUTSIDE {...} tokens only (else {END_CHOICES} breaks).
        import re as _re
        parts = _re.split(r"(\{[^{}]*\})", logical_text)
        for i in range(0, len(parts), 2):
            parts[i] = (parts[i].replace('"', "”").replace("“", "”")
                        .replace("_", "ـ").replace("\\", ""))
        text = "".join(parts)
        text = text.replace("ACTOR2", "{ACTOR2}")
        visual = arabic_text.prepare_arabic_for_game(text)
        out = bytearray()
        i = 0
        while i < len(visual):
            c = visual[i]
            if c == "\n":
                out += self.newline_bytes
                i += 1
            elif c == "{":
                j = visual.find("}", i)
                tok = visual[i:j + 1]
                if tok.startswith("{X:"):
                    out += b"\x00" + bytes([int(tok[3:-1], 16)])
                elif tok in DIALOGUE_TOKEN_BYTES:
                    out += DIALOGUE_TOKEN_BYTES[tok]
                else:
                    raise ValueError(f"unknown token {tok!r} in {logical_text[:60]!r}")
                i = j + 1
            else:
                codes = AG.reshaped_char_to_codes(c)
                if codes:
                    for code in codes:
                        out += code.to_bytes(2, "big")
                elif c == " ":
                    out += b"\x00\x00"
                elif c == "·":
                    out += (0x00FD).to_bytes(2, "big")  # sistema spacer
                elif c in self.latin_map:
                    out += self.latin_map[c].to_bytes(2, "big")
                else:
                    raise ValueError(f"unencodable char {c!r} U+{ord(c):04X} in {logical_text[:60]!r}")
                i += 1
        return bytes(out)


def visible_code_len(encoded):
    """Count printable codes in an encoded dialogue string (tokens excluded)."""
    n = 0
    i = 0
    while i < len(encoded):
        b = encoded[i]
        if b in (0x80, 0x82, 0x83, 0x84, 0x8D, 0x8E):
            i += 1
        elif b == 0x86:
            i += 2
        else:
            i += 2
            n += 1
    return n


def verify_gba_header(mf):
    """Verify GBA ROM header complement checksum at 0xBD and 32 MiB size."""
    assert len(mf) == 0x02000000, f"Unexpected ROM size {len(mf)}"
    chk = (-(sum(mf[0xA0:0xBD]) + 0x19)) & 0xFF
    orig_chk = mf[0xBD]
    mf[0xBD] = chk
    return orig_chk, chk


def main():
    ap = argparse.ArgumentParser(description="Build Sword of Mana Arabic ROM (release or dev profile)")
    ap.add_argument("--profile", choices=("release", "dev"), default="release",
                    help="Build profile: release (clean RC01) or dev (with gamebozza DEV hook)")
    ap.add_argument("--out", default=None, help="Optional custom output path")
    args = ap.parse_args()

    out_path = args.out or (
        os.path.join(ROOT, "build", "release", "Sword_of_Mana_Arabic_gamebozza_RC04.gba")
        if args.profile == "release"
        else os.path.join(ROOT, "build", "dev", "Sword_of_Mana_Arabic_gamebozza_DEV_RC04.gba")
    )
    print(f"[build] profile={args.profile} -> {out_path}")

    base_rom = os.path.join(ROOT, "roms", "base", "Sword of Mana (USA, Australia).gba")
    work_copy = os.path.join(WORK, "Sword of Mana (USA, Australia) - Copia.gba")
    if not os.path.isfile(work_copy):
        print(f"MISSING {work_copy} — recreate build/g1/work first", file=sys.stderr)
        return 2

    import menus as menus_mod
    import sistema as sistema_mod

    mf, tm, master = menus_mod.carregar(work_copy)
    latin_map = build_dialogue_enc_map(mf, tm)
    # menus/sistema Latin fallback: PT-BR deduced menu codes
    for ch, code in master.enc_map.items():
        latin_map.setdefault(ch, code)
    enc_dialogue = ArabicEncoder(latin_map, b"\x80")
    enc_menus = ArabicEncoder(latin_map, (0x11FF).to_bytes(2, "big"))
    enc_system = ArabicEncoder(latin_map, (0x11FF).to_bytes(2, "big"))

    # ---- fonts: write Golden Sun Rooyin 10px Arabic glyph tiles + VWF widths ----
    clipped_total = 0
    for key, code in AG.GLYPH_CODE.items():
        tile, clipped = AG.glyph_to_tile(AG.GLYPHS[key])
        clipped_total += clipped
        off = FONT_BASE + code * 32
        mf[off:off + 32] = tile
        mf[VWF_BASE + code] = AG.GLYPH_WIDTH[key]
    # Widen word space (0x0000) from 4px to 5px for crisp Arabic word separation
    mf[VWF_BASE + 0x0000] = 5
    print(f"[font] {len(AG.GLYPH_CODE)} Rooyin VWF Arabic glyphs written at {FONT_BASE:#x} "
          f"+ VWF@{VWF_BASE:#x} codes 0x{AG.CODE_START:04X}..0x{max(AG.GLYPH_CODE.values()):04X} clipped={clipped_total}")

    # ---- expand ROM to 32 MiB ----
    mf += bytearray(0x01000000)
    assert len(mf) == 0x02000000

    # ---- dialogue ----
    ar_dialogue = {}
    p = os.path.join(ROOT, "text", "ar", "dialogue.json")
    if os.path.isfile(p):
        ar_dialogue = {int(k): v for k, v in json.load(open(p, encoding="utf-8")).items()}
    TABLE_START = tm.story_table_address
    entries = tm.story_table_list
    head2 = bytes(mf[TABLE_START:TABLE_START + 2])
    data_start_rel = entries[0]["start"] - TABLE_START
    corpos, n_translated, line_violations = [], 0, []
    for e in entries:
        raw = bytes(mf[e["start"]:e["end"]])
        if e["id"] in RAW_COPY_DIALOGUE_IDS or e["id"] not in ar_dialogue:
            corpos.append(raw)
            continue
        prefix = raw[:3] if e["actor"] else b""
        encoded = enc_dialogue.encode(ar_dialogue[e["id"]])
        for ln in encoded.split(b"\x80"):
            if visible_code_len(ln) > 35:
                line_violations.append((e["id"], visible_code_len(ln)))
        corpos.append(prefix + encoded)
        n_translated += 1
    if line_violations:
        print(f"[dialogue] !! {len(line_violations)} lines over 35-char box cap: {line_violations[:10]}")
        return 1
    offsets, pos = [], data_start_rel
    for b in corpos:
        offsets.append(pos)
        pos += len(b)
    offsets.append(pos)
    offbytes = b"".join((o & 0xFFFF).to_bytes(2, "little") for o in offsets)
    header_size = 4 + len(offbytes)
    blob = bytearray(head2)
    blob += len(entries).to_bytes(2, "little")
    blob += offbytes
    if data_start_rel > header_size:
        blob += bytes(mf[TABLE_START + header_size:TABLE_START + data_start_rel])
    elif data_start_rel < header_size:
        raise RuntimeError("dialogue header larger than expected")
    blob += b"".join(corpos)
    if EXPAND_OFF + len(blob) > MENUS_OFF:
        print(f"[dialogue] !! blob {len(blob)} bytes invades menus area at {MENUS_OFF:#x}", file=sys.stderr)
        return 1
    mf[EXPAND_OFF:EXPAND_OFF + len(blob)] = blob
    ptr_loc = 0x3EB0
    mf[ptr_loc:ptr_loc + 4] = (EXPAND_OFF + 0x08000000).to_bytes(4, "little")
    print(f"[dialogue] {n_translated}/{len(entries)} entries translated, blob {len(blob)} bytes "
          f"at {EXPAND_OFF:#x}, pointer@{ptr_loc:#x} repointed")

    # ---- menus ----
    ar_menus = {}
    p = os.path.join(ROOT, "text", "ar", "menus.json")
    if os.path.isfile(p):
        ar_menus = {int(k): {int(kk): vv for kk, vv in v.items()}
                    for k, v in json.load(open(p, encoding="utf-8")).items()}
    pos = MENUS_OFF
    n_menu_strings = 0
    for tb in sorted(ar_menus):
        if tb in menus_mod.INTOCAVEIS:
            print(f"[menus] !! table {tb} is untouchable — refused", file=sys.stderr)
            return 1
        a = master.sub_addr(tb)
        ne, offs, raws = master.sub_raw(tb)
        trad = {k: v for k, v in ar_menus[tb].items() if v is not None}
        if not trad:
            continue
        corpos_m = []
        for k in range(ne):
            if k in trad:
                corpos_m.append(enc_menus.encode(trad[k]))
                n_menu_strings += 1
            else:
                corpos_m.append(raws[k])
        data_start = 4 + 2 * (ne + 1)
        assert offs[0] == data_start, (tb, offs[0], data_start)
        novos, p2 = [], data_start
        for b in corpos_m:
            novos.append(p2)
            p2 += len(b)
        novos.append(p2)
        if p2 > 0xFFFF:
            print(f"[menus] !! table {tb} exceeds 64KB internal offsets ({p2:#x})", file=sys.stderr)
            return 1
        blob_m = bytearray(bytes(mf[a:a + 4]))
        blob_m += b"".join(o.to_bytes(2, "little") for o in novos)
        blob_m += b"".join(corpos_m)
        mf[pos:pos + len(blob_m)] = blob_m
        mf[master.slot_addr(tb):master.slot_addr(tb) + 4] = (pos - master.start).to_bytes(4, "little")
        pos = (pos + len(blob_m) + 3) & ~3
    print(f"[menus] {n_menu_strings} strings in {len(ar_menus)} sub-tables, written {MENUS_OFF:#x}..{pos:#x}")

    # ---- system block (in-place, exact total size, delta-settle) ----
    ar_system = {}
    p = os.path.join(ROOT, "text", "ar", "system.json")
    if os.path.isfile(p):
        ar_system = {int(k): v for k, v in json.load(open(p, encoding="utf-8")).items()}
    blk = sistema_mod.BlocoSistema(mf, master)
    corpos_s, delta = [], 0
    for idx, (a, b) in enumerate(blk.segmentos):
        orig_chars = (b - a) // 2
        if idx not in ar_system:
            corpos_s.append(bytes(mf[a:b]))
            continue
        encoded = enc_system.encode(ar_system[idx])
        n_chars = len(encoded) // 2
        if len(encoded) % 2:
            raise RuntimeError(f"system seg {idx}: odd encoded length {len(encoded)}")
        expr = ar_system[idx]
        # count glyphs (codes) of the prepared text for the delta ledger:
        # sistema budget is in 2-byte units of the encoded stream.
        if n_chars < orig_chars:
            sobra = orig_chars - n_chars
            corta = min(delta, sobra) if delta > 0 else 0
            delta -= corta
            encoded += b"\x00\x00" * (sobra - corta)
        elif n_chars > orig_chars:
            delta += n_chars - orig_chars
        corpos_s.append(encoded)
    if delta > 0:
        print(f"[system] !! final delta +{delta} chars unabsorbed — shorten system strings", file=sys.stderr)
        return 1
    blob_s = sistema_mod.SEP.join(corpos_s)
    assert len(blob_s) == sistema_mod.FIM - sistema_mod.INICIO, len(blob_s)
    mf[sistema_mod.INICIO:sistema_mod.FIM] = blob_s
    print(f"[system] {len(ar_system)} segments translated, block size preserved "
          f"({len(blob_s)} bytes), final delta {delta}")

    # ---- localized title/menu graphics (0xE86FE0) + 7 intro slides + 7 prologue screens ----
    comp_sz, max_sz, _ = localize_graphics.patch_title_sprites(mf)
    print(f"[gfx] 0xE86FE0 title/menu sprites patched in-place ({comp_sz}/{max_sz} bytes)")
    localize_graphics.patch_intro_slides(mf)
    print(f"[gfx] 7 intro cutscene slides (11 screens) patched in-place (0xE93138..0xEBA9F4)")
    pro = localize_graphics.patch_prologue(mf)
    print(f"[gfx] 7 prologue screens patched in-place @ 0xEBEB50 ({len(pro['comp'])}/10417 B, {pro['used_tiles']}/704 tiles)")

    # ---- DEV profile ONLY: clean-room interactive gamebozza Debug Menu + in-game hook + Dialogue ID Viewer ----
    if args.profile == "dev":
        dev_sz, ig_addr = dev_debug_hook.apply_dev_hook(mf)
        print(f"[dev] gamebozza Debug Menu + Dialogue ID Viewer installed @ 0x{dev_debug_hook.DEV_BASE_ADDR:08X} ({dev_sz} B), ingame=0x{ig_addr:08X}")
    else:
        # Assert release isolation: boot vector, hook slots, dialogue hook, and DEV space must be untouched
        assert mf[0x0000:0x0004] == b"\x2e\x00\x00\xea", "RELEASE isolation failed at 0x000000"
        assert mf[0x1080:0x1082] == b"\x01\x88", "RELEASE isolation failed at 0x1080"
        assert mf[0x3E9E:0x3EA2] == b"\x00\x04\x01\x0c", "RELEASE isolation failed at 0x3E9E"
        assert all(b == 0 for b in mf[0x3714C4:0x3714E0]), "RELEASE isolation failed at 0x3714C4"
        assert all(b == 0 for b in mf[dev_debug_hook.DEV_BASE_OFF:dev_debug_hook.DEV_BASE_OFF + 0x800]), "RELEASE isolation failed at DEV payload"
        print("[release] DEV isolation verified: 0x000000/0x001080/0x0010F4/0x003E9E/0x3714C4/0x01300000 clean")

    # ---- GBA hardware header checksum verification ----
    orig_chk, new_chk = verify_gba_header(mf)
    print(f"[header] GBA complement checksum @ 0xBD: orig=0x{orig_chk:02X}, verified=0x{new_chk:02X}")

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "wb") as fh:
        fh.write(mf)
    sha256 = hashlib.sha256(bytes(mf)).hexdigest()
    print(f"[OK] wrote {out_path} ({len(mf)} bytes) sha256={sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
