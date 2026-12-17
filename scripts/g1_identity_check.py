#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G1 identity / round-trip check for Sword of Mana (USA, AVSE) — Arabic project.

Proves, on an exact COPY of the selected base ROM (roms/base is never touched),
that the three text blocks are understood byte-for-byte:

  L1  structural rebuild without any translation == original bytes
      (dialogue: montar({}) algorithm from PT-BR tools/montar_rom.py;
       master table: MasterTable.verificar_identidade();
       system block: BlocoSistema.verificar_identidade() — weak by construction,
       so it is always paired with the stronger L2 test below)
  L2  encode(decode(string)) == original raw bytes for EVERY string
      (dialogue: token encoder replicating montar_rom.encode_string;
       menus: MasterTable.encode; system: BlocoSistema.encode)

L2 failures are classified (duplicate-code alias / unencodable char /
unknown token) instead of being hidden: untranslated strings are copied raw
by the PT-BR builders, but our Arabic encoder must know exactly which
original characters it cannot re-encode.

Reference implementations (unmodified clones in Repositories/):
  SeiSaboten textman.py, sword-of-mana-ptbr tools/menus.py, tools/sistema.py,
  tools/montar_rom.py, tools/acentos.py.

Usage (gt-venv python):
  python tools/g1_identity_check.py [--work build/g1/work] [--out build/g1/identity_report.json]
"""
import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

TOKEN_TO_BYTES = {  # verbatim from PT-BR montar_rom.py encode_string
    "{A}": b"\x82", "{CHOICE}": b"\x83", "{END_CHOICES}": b"\x84",
    "{RED}": b"\x8e", "{END_COLOR}": b"\x8d",
    "{HERO}": b"\x86\x00", "{HEROINE}": b"\x86\x01",
}
MAX_FAILURES_KEPT = 40


class Unencodable(Exception):
    def __init__(self, ch):
        self.ch = ch


class UnknownToken(Exception):
    def __init__(self, tok):
        self.tok = tok


def make_dialogue_encoder(tm, acento_code):
    def encode_string(s):
        out = bytearray()
        i = 0
        while i < len(s):
            c = s[i]
            if c == "\n":
                out += b"\x80"; i += 1
            elif c == "{":
                j = s.find("}", i)
                if j < 0:
                    raise UnknownToken(s[i:])
                tok = s[i:j + 1]
                if tok.startswith("{X:"):
                    out += b"\x00" + bytes([int(tok[3:-1], 16)]); i = j + 1
                elif tok in TOKEN_TO_BYTES:
                    out += TOKEN_TO_BYTES[tok]; i = j + 1
                else:
                    raise UnknownToken(tok)
            else:
                if c in acento_code:
                    out += acento_code[c].to_bytes(2, "big")
                elif c in tm.inv_char_dict:
                    out += tm.inv_char_dict[c].to_bytes(2, "big")
                else:
                    raise Unencodable(c)
                i += 1
        return bytes(out)
    return encode_string


SINGLE_BYTE_CONTROLS = {0x80, 0x82, 0x83, 0x84, 0x8D, 0x8E}  # from TOKEN_TO_BYTES values


def orig_codes(raw):
    """Codes of the printable characters in a raw dialogue suffix.

    Walks single-byte controls (and the 2-byte 0x86 name-insertion tokens)
    without emitting a character, mirroring how textman decodes to texto.
    """
    codes, i = [], 0
    while i < len(raw):
        b = raw[i]
        if b in SINGLE_BYTE_CONTROLS:
            i += 1
            continue
        if b == 0x86 and i + 1 < len(raw):
            i += 2
            continue
        if i + 1 >= len(raw):
            codes.append(("TRUNC", raw[i]))
            break
        codes.append((raw[i] << 8) | raw[i + 1])
        i += 2
    return codes


def texto_chars(texto):
    """Printable characters of a decoded dialogue string (tokens/newlines removed)."""
    out, i = [], 0
    while i < len(texto):
        c = texto[i]
        if c == "\n":
            i += 1
        elif c == "{":
            j = texto.find("}", i)
            i = (j + 1) if j >= 0 else len(texto)
        else:
            out.append(c)
            i += 1
    return out


def first_diff(a, b):
    n = min(len(a), len(b))
    for i in range(n):
        if a[i] != b[i]:
            return i
    return n if len(a) != len(b) else -1


def dialogue_structural_identity(mf, tm):
    """mount({}) replicated from PT-BR montar_rom.py lines 70-106."""
    TABLE_START = tm.story_table_address
    entries = tm.story_table_list
    head2 = bytes(mf[TABLE_START:TABLE_START + 2])
    data_start_rel = entries[0]["start"] - TABLE_START
    orig_end = entries[-1]["end"]
    corpos = [bytes(mf[e["start"]:e["end"]]) for e in entries]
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
        raise RuntimeError("header larger than expected")
    blob += b"".join(corpos)
    original = bytes(mf[TABLE_START:orig_end])
    return {
        "identical": bytes(blob) == original,
        "bytes": len(original),
        "entries": len(entries),
        "table_start": hex(TABLE_START),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument("--work", default=os.path.join(root, "build", "g1", "work"))
    ap.add_argument("--out", default=os.path.join(root, "build", "g1", "identity_report.json"))
    args = ap.parse_args()

    rom_copy = os.path.join(args.work, "Sword of Mana (USA, Australia) - Copia.gba")
    if not os.path.isfile(rom_copy):
        print(f"MISSING copy ROM: {rom_copy}", file=sys.stderr)
        return 2
    sha1 = hashlib.sha1(open(rom_copy, "rb").read()).hexdigest()
    if sha1 != "a7ff0b4482c7c3b19467af37c3e277321cd9f1cd":
        print(f"REFUSING: copy SHA1 {sha1} != selected base", file=sys.stderr)
        return 2

    sys.path.insert(0, os.path.join(args.work, "SeiSaboten"))
    sys.path.insert(0, os.path.join(args.work, "tools"))
    import menus as menus_mod
    import sistema as sistema_mod
    import acentos as acentos_mod

    mf, tm, master = menus_mod.carregar(rom_copy)
    blk = sistema_mod.BlocoSistema(mf, master)
    encode_dialogue = make_dialogue_encoder(tm, acentos_mod.ACENTO_CODE)

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "rom_copy_sha1": sha1,
        "rom_copy": rom_copy,
        "dialogue_L1_structural": None,
        "dialogue_L2_encode": None,
        "menus_L1_structural": None,
        "menus_L2_encode": None,
        "system_L1_structural_weak": None,
        "system_L2_encode": None,
    }

    # ---- dialogue ----
    report["dialogue_L1_structural"] = dialogue_structural_identity(mf, tm)
    d_ok = d_alias = d_unenc = d_tok = d_blank = 0
    d_fail = []
    for e in tm.story_table_list:
        texto = e["string"]
        if texto.strip() in ("", "{BLANK}"):
            d_blank += 1
            continue
        raw = bytes(mf[e["start"]:e["end"]])
        suffix = raw[3:] if e["actor"] else raw
        try:
            got = encode_dialogue(texto)
        except Unencodable as ex:
            d_unenc += 1
            if len(d_fail) < MAX_FAILURES_KEPT:
                d_fail.append({"id": e["id"], "kind": "unencodable", "char": ex.ch, "text": texto[:80]})
            continue
        except UnknownToken as ex:
            d_tok += 1
            if len(d_fail) < MAX_FAILURES_KEPT:
                d_fail.append({"id": e["id"], "kind": "unknown_token", "token": ex.tok, "text": texto[:80]})
            continue
        if got == suffix:
            d_ok += 1
        else:
            d_alias += 1
            j = first_diff(got, suffix)
            if len(d_fail) < MAX_FAILURES_KEPT:
                d_fail.append({
                    "id": e["id"], "kind": "alias_or_diff", "at": j,
                    "orig": suffix[j:j + 2].hex() if 0 <= j < len(suffix) else "",
                    "new": got[j:j + 2].hex() if 0 <= j < len(got) else "",
                    "len_orig": len(suffix), "len_new": len(got), "text": texto[:80],
                })
    # Per-character alias classification of the dialogue L2 mismatches:
    # aligns original codes with texto characters. Any mismatch that is not a
    # known duplicate-code alias (or an alignment anomaly) would show up here.
    from collections import Counter
    alias_pairs = Counter()
    anomalies = []
    for e in tm.story_table_list:
        texto = e["string"]
        if texto.strip() in ("", "{BLANK}"):
            continue
        raw = bytes(mf[e["start"]:e["end"]])
        suffix = raw[3:] if e["actor"] else raw
        oc = orig_codes(suffix)
        chars = texto_chars(texto)
        if len(oc) != len(chars):
            anomalies.append({"id": e["id"], "orig_codes": len(oc), "texto_chars": len(chars), "text": texto[:60]})
            continue
        for c, o in zip(chars, oc):
            n = acentos_mod.ACENTO_CODE.get(c, tm.inv_char_dict.get(c))
            if n is not None and isinstance(o, int) and n != o:
                alias_pairs[(c, o, n)] += 1
    report["dialogue_L2_encode"] = {
        "ok": d_ok, "byte_mismatch": d_alias, "unencodable": d_unenc,
        "unknown_token": d_tok, "skipped_blank": d_blank,
        "total": len(tm.story_table_list), "failures_sample": d_fail,
        "alias_pairs": [
            {"char": c, "orig_code": f"0x{o:04X}", "encoder_code": f"0x{n:04X}", "occurrences": cnt}
            for (c, o, n), cnt in alias_pairs.most_common()
        ],
        "alignment_anomalies": anomalies,
    }

    # ---- menus (master table) ----
    erros = master.verificar_identidade()
    report["menus_L1_structural"] = {
        "identical": not erros, "errors": erros,
        "subtables": master.n, "untouchable_skipped": sorted(menus_mod.INTOCAVEIS),
        "master_start": hex(master.start),
    }
    m_ok = m_alias = m_unenc = m_skip = 0
    m_fail = []
    for i in range(master.n):
        if i in menus_mod.INTOCAVEIS:
            m_skip += 1
            continue
        textos = master.sub_textos(i)
        _, _, raws = master.sub_raw(i)
        if textos is None:
            m_skip += 1
            continue
        for k, (txt, raw) in enumerate(zip(textos, raws)):
            try:
                got = master.encode(txt)
            except ValueError as ex:
                m_unenc += 1
                if len(m_fail) < MAX_FAILURES_KEPT:
                    m_fail.append({"table": i, "entry": k, "kind": "unencodable", "msg": str(ex)[:120]})
                continue
            if got == raw:
                m_ok += 1
            else:
                m_alias += 1
                j = first_diff(got, raw)
                if len(m_fail) < MAX_FAILURES_KEPT:
                    m_fail.append({
                        "table": i, "entry": k, "kind": "alias_or_diff", "at": j,
                        "orig": raw[j:j + 2].hex() if 0 <= j < len(raw) else "",
                        "new": got[j:j + 2].hex() if 0 <= j < len(got) else "",
                        "len_orig": len(raw), "len_new": len(got), "text": txt[:80],
                    })
    report["menus_L2_encode"] = {
        "ok": m_ok, "byte_mismatch": m_alias, "unencodable": m_unenc,
        "skipped_untouchable_tables": m_skip, "failures_sample": m_fail,
    }

    # ---- system block ----
    report["system_L1_structural_weak"] = {
        "identical": blk.verificar_identidade(), "segments": len(blk.segmentos),
        "block": f"{sistema_mod.INICIO:#x}..{sistema_mod.FIM:#x}",
        "note": "SEP.join(split) == block by construction; real proof is L2 encode below",
    }
    s_ok = s_alias = s_unenc = 0
    s_fail = []
    for idx, (a, b) in enumerate(blk.segmentos):
        txt = blk.texto(idx)
        raw = bytes(mf[a:b])
        try:
            got = blk.encode(txt)
        except Exception as ex:
            s_unenc += 1
            if len(s_fail) < MAX_FAILURES_KEPT:
                s_fail.append({"segment": idx, "kind": "unencodable", "msg": str(ex)[:140], "text": txt[:80]})
            continue
        if got == raw:
            s_ok += 1
        else:
            s_alias += 1
            j = first_diff(got, raw)
            if len(s_fail) < MAX_FAILURES_KEPT:
                s_fail.append({
                    "segment": idx, "kind": "alias_or_diff", "at": j,
                    "orig": raw[j:j + 2].hex() if 0 <= j < len(raw) else "",
                    "new": got[j:j + 2].hex() if 0 <= j < len(got) else "",
                    "len_orig": len(raw), "len_new": len(got), "text": txt[:80],
                })
    report["system_L2_encode"] = {
        "ok": s_ok, "byte_mismatch": s_alias, "unencodable": s_unenc,
        "total": len(blk.segmentos), "failures_sample": s_fail,
    }

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)

    d1 = report["dialogue_L1_structural"]; d2 = report["dialogue_L2_encode"]
    m1 = report["menus_L1_structural"]; m2 = report["menus_L2_encode"]
    s1 = report["system_L1_structural_weak"]; s2 = report["system_L2_encode"]
    print(f"[{'OK' if d1['identical'] else '!!'}] dialogue L1 structural: {d1['bytes']} bytes, {d1['entries']} entries")
    print(f"     dialogue L2 encode: ok={d2['ok']} mismatch={d2['byte_mismatch']} unencodable={d2['unencodable']} unknown_token={d2['unknown_token']} skipped_blank={d2['skipped_blank']}")
    print(f"[{'OK' if m1['identical'] else '!!'}] menus L1 structural: {m1['subtables']} sub-tables (errors={len(m1['errors'])})")
    print(f"     menus L2 encode: ok={m2['ok']} mismatch={m2['byte_mismatch']} unencodable={m2['unencodable']} skipped_tables={m2['skipped_untouchable_tables']}")
    print(f"[{'OK' if s1['identical'] else '!!'}] system L1 structural (weak): {s1['segments']} segments")
    print(f"     system L2 encode: ok={s2['ok']} mismatch={s2['byte_mismatch']} unencodable={s2['unencodable']}")
    print(f"report: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
