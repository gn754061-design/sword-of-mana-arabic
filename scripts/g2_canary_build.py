#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G2 canary build: prove which dialogue-font code ranges the engine renders.

Builds build/g2/canary.gba from a COPY of the base (roms/base read-only):
  * dialogue entry id=1 raw bytes replaced (same total length, in-place,
    no relocation) with a probe string of candidate codes, each code's tile
    pre-overwritten with a distinctive Latin letter tile:
        code 0x010C <- 'A' tile (0x27)   (first kanji code)
        code 0x010D <- 'B' tile (0x28)
        code 0x010E <- 'C' tile (0x29)
        code 0x010F <- 'D' tile (0x2A)
        code 0x0080 <- 'E' tile (0x2C)
        code 0x0090 <- 'F' tile (0x2D)
    probe codes: 010C 010D 010E 010F 0080 0090 0027('A') 04A1('.') 0002('.')
    + Arabic-shaped control: also writes code 0x0110 <- 'G' tile (0x2E)
    and appends it after a space. Expected screen if all ranges render
    via glyph(code)=FONT_BASE+code*32:  "ABCDEF A.. G"
  * Nothing else changes (same offsets, same length).

Run: python tools/g2_canary_build.py
Then boot build/g2/canary.gba in mGBA and screenshot the first dialogue.
"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, "build", "g1", "work")
BASE_COPY = os.path.join(WORK, "Sword of Mana (USA, Australia) - Copia.gba")
OUT = os.path.join(ROOT, "build", "g2", "canary.gba")
FONT_BASE = 0xD58A64


def tile(mf, code):
    off = FONT_BASE + code * 32
    return bytes(mf[off:off + 32])


def main():
    if not os.path.isfile(BASE_COPY):
        print(f"MISSING work copy {BASE_COPY} (rebuild build/g1/work first)", file=sys.stderr)
        return 2
    sys.path.insert(0, os.path.join(WORK, "SeiSaboten"))
    sys.path.insert(0, os.path.join(WORK, "tools"))
    import menus as menus_mod

    mf, tm, master = menus_mod.carregar(BASE_COPY)

    # --- overwrite candidate-code tiles with distinctive Latin tiles ---
    donor = {"A": 0x27, "B": 0x28, "C": 0x29, "D": 0x2A, "E": 0x2C, "F": 0x2D, "G": 0x2E}
    targets = {0x010C: "A", 0x010D: "B", 0x010E: "C", 0x010F: "D",
               0x0080: "E", 0x0090: "F", 0x0110: "G"}
    for code, letter in targets.items():
        off = FONT_BASE + code * 32
        mf[off:off + 32] = tile(mf, donor[letter])
        print(f"tile 0x{code:04X} <- '{letter}' tile (0x{donor[letter]:02X})")

    # --- probe string into dialogue entry id=1 (grandfather, first dialogue) ---
    entry = next(e for e in tm.story_table_list if e["id"] == 1)
    raw_len = entry["end"] - entry["start"]
    plen = 3 if entry["actor"] else 0
    prefix = bytes(mf[entry["start"]:entry["start"] + plen])  # actor prefix, kept
    print(f"entry 1 actor={entry['actor']} prefix={plen} bytes")
    probe_codes = [0x010C, 0x010D, 0x010E, 0x010F, 0x0080, 0x0090,
                   0x0000, 0x0027, 0x04A1, 0x0002, 0x0000, 0x0110]
    body = b"".join(c.to_bytes(2, "big") for c in probe_codes)
    body += b"\x80"  # newline -> second visual line
    body += b"".join(c.to_bytes(2, "big") for c in [0x010C, 0x0000, 0x0110, 0x0000, 0x0080])
    avail = raw_len - len(prefix)
    if len(body) > avail:
        print(f"probe too long: {len(body)} > {avail}", file=sys.stderr)
        return 2
    body += b"\x00\x00" * ((avail - len(body)) // 2)  # pad with spaces to exact length
    assert len(prefix) + len(body) == raw_len, (len(prefix), len(body), raw_len)
    mf[entry["start"]:entry["end"]] = prefix + body
    print(f"entry 1 replaced: {raw_len} bytes in-place at {entry['start']:#x} (actor prefix kept)")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "wb") as f:
        f.write(mf)
    print(f"wrote {OUT} ({len(mf)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
