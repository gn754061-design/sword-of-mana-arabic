#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Clean-room interactive visual 'gamebozza — Debug Menu' + in-game QA hook (DEV ONLY).

Zero bytes copied from Venom or any third-party binary.
Placed in 32 MiB expanded free space at 0x01300000 (GBA 0x09300000):
  1. Boot hook @ 0x000000 -> ARM b 0x09300000 -> interactive 240x160 GBA Mode 0
     visual Debug Menu ('gamebozza - DEBUG MENU RC02').
     - UP/DOWN: move cursor (rows 0..7)
     - A / LEFT / RIGHT: toggle QA options [OFF]/[ON] (or launch on row 7)
     - START: launch directly into Sword of Mana (ARM 0x080000C0)
     - Stores option flags in IWRAM 0x03007FA8..0x03007FAE + magic "GBZD" @ 0x03007FA0.
  2. In-game frame hook @ 0x001080 / 0x0010F4 -> Thumb payload that applies active
     Debug Menu flags AND live L+R+SELECT+D-Pad hotkeys every frame.

Completely excluded from RELEASE builds (--profile release).
"""
import struct
from PIL import Image, ImageDraw, ImageFont

BOOT_VEC_OFF = 0x000000
DEV_HOOK_CODE_OFF = 0x001080
DEV_HOOK_PTR_OFF = 0x0010F4
DLG_HOOK_OFF = 0x003E9E
DLG_TRAMP_OFF = 0x3714C4
DEV_BASE_OFF = 0x01300000
DEV_BASE_ADDR = 0x08000000 + DEV_BASE_OFF
ORIG_BOOT_ADDR = 0x080000C0


def _build_clean_8x8_font():
    """Generate a clean-room 96-glyph 1bpp 8x8 ASCII font (0x20..0x7F = 768 bytes)."""
    font = ImageFont.load_default()
    out = bytearray()
    for ch_code in range(0x20, 0x80):
        ch = chr(ch_code)
        im = Image.new("1", (16, 16), 0)
        ImageDraw.Draw(im).text((0, 0), ch, font=font, fill=1)
        bb = im.getbbox()
        tile = bytearray(8)
        if bb:
            crop = im.crop(bb)
            cw, ch_h = crop.size
            # Center inside 7x7 area (leave 1px spacing)
            ox = max(0, (7 - min(cw, 7)) // 2)
            oy = max(0, (7 - min(ch_h, 7)) // 2)
            px = crop.load()
            for y in range(min(ch_h, 8 - oy)):
                b = 0
                for x in range(min(cw, 8 - ox)):
                    if px[x, y]:
                        b |= (1 << (ox + x))
                tile[oy + y] = b
        out.extend(tile)
    assert len(out) == 96 * 8
    return bytes(out)


def _pad30(s):
    b = s.encode("ascii")[:30]
    return b + b" " * (30 - len(b))


def assemble_dev_bundle():
    """Assemble full DEV bundle: ARM boot trampoline + visual Thumb Debug Menu +
    in-game Thumb frame hook + clean-room 8x8 font + menu text rows.
    Returns (blob_bytes, boot_arm_word, ingame_thumb_addr).
    """
    # Layout inside DEV_BASE_ADDR (0x09300000):
    #   +0x0000 : ARM boot stub (16 bytes) -> jumps to thumb_menu (+0x0010 | 1)
    #   +0x0010 : Thumb visual Debug Menu (interactive Mode 0 UI)
    #   +...    : ARM return trampoline (8 bytes) -> bx r0 to 0x080000C0
    #   +...    : Thumb in-game frame hook
    #   +...    : 1bpp 8x8 font (768 bytes) + menu strings

    # --- Build menu static data first (we'll append after code) ---
    font_1bpp = _build_clean_8x8_font()
    header_lines = (
        _pad30("  gamebozza - DEBUG MENU RC04 ")
        + _pad30("  Sword of Mana Arabic (DEV)  ")
        + _pad30("------------------------------")
    )  # 3 * 30 = 90 bytes
    option_labels = (
        _pad30("  MAX LUCRE (MONEY)     [   ] ")
        + _pad30("  CLEAR CONDITION       [   ] ")
        + _pad30("  ENABLE JUMP           [   ] ")
        + _pad30("  UNLOCK POPOI NOTES    [   ] ")
        + _pad30("  UNLOCK MONSTER ALBUM  [   ] ")
        + _pad30("  MAX ITEMS (99)        [   ] ")
        + _pad30("  DLG ID VIEWER (991+)  [   ] ")
        + _pad30("  >> START GAME <<            ")
    )  # 8 * 30 = 240 bytes
    footer_lines = (
        _pad30("------------------------------")
        + _pad30("UP/DN:MOVE A:TOGGLE START:PLAY")
    )  # 60 bytes

    # --- Helper Thumb assembler ---
    code = bytearray()
    labels = {}
    branch_fixups = []  # (pos, cond_hi, target_label)
    lit_fixups = []     # (pos, reg, pool_key)
    pool_keys = []
    pool_vals = {}

    def align4():
        while len(code) % 4 != 0:
            code.extend(struct.pack("<H", 0x46C0))  # nop

    def label(name):
        labels[name] = len(code)

    def emit16(hw):
        code.extend(struct.pack("<H", hw))

    def emit32(w):
        code.extend(struct.pack("<I", w))

    def b_cond(cond_op, target):
        branch_fixups.append((len(code), cond_op, target))
        emit16(cond_op)

    def ldr_lit(reg, key, val=None):
        if key not in pool_vals:
            pool_keys.append(key)
            pool_vals[key] = val
        lit_fixups.append((len(code), reg, key))
        emit16(0x4800 | (reg << 8))

    # === +0x0000: ARM boot entry (16 bytes) ===
    # ldr r0, [pc, #0]  -> 0xE59F0000 (loads +0x0008 = thumb_menu | 1)
    # bx r0             -> 0xE12FFF10
    # .word thumb_menu | 1
    # .word 0
    emit32(0xE59F0000)
    emit32(0xE12FFF10)
    boot_target_word_pos = len(code)
    emit32(0)  # patched with DEV_BASE_ADDR + labels["thumb_menu"] + 1
    emit32(0)

    # === ARM return-to-game stub (12 bytes) ===
    # Switched into via bx from Thumb (bit 0 = 0):
    # ldr r0, [pc, #0] -> 0x080000C0
    # bx r0
    # .word 0x080000C0
    label("arm_ret_game")
    emit32(0xE59F0000)
    emit32(0xE12FFF10)
    emit32(ORIG_BOOT_ADDR)

    # === Thumb Visual Debug Menu ===
    label("thumb_menu")
    # 1. Disable interrupts & force blank while loading VRAM
    ldr_lit(4, "IO_BASE", 0x04000000)
    emit16(0x2000)  # movs r0, #0
    emit16(0x2180)  # movs r1, #0x80 (DISPCNT forced blank)
    emit16(0x8021)  # strh r1, [r4, #0]
    ldr_lit(1, "REG_IME", 0x04000208)
    emit16(0x8008)  # strh r0, [r1, #0]

    # 2. Setup BG0CNT = 0x0800 (screenblock 8 @ 0x06004000, charblock 0 @ 0x06000000, 4bpp)
    emit16(0x2008)  # movs r0, #8
    emit16(0x0200)  # lsls r0, r0, #8  -> 0x0800
    emit16(0x8120)  # strh r0, [r4, #8]  (BG0CNT)
    emit16(0x2000)  # movs r0, #0
    emit16(0x8220)  # strh r0, [r4, #0x10] (BG0HOFS)
    emit16(0x8260)  # strh r0, [r4, #0x12] (BG0VOFS)

    # 3. Write 4-color palette to 0x05000000
    ldr_lit(1, "PAL_RAM", 0x05000000)
    ldr_lit(0, "PAL01", 0x7FFF2841)  # col0=navy 0x2841, col1=white 0x7FFF
    emit16(0x6008)  # str r0, [r1, #0]
    ldr_lit(0, "PAL23", 0x7FA0037F)  # col2=gold 0x037F, col3=cyan 0x7FA0
    emit16(0x6048)  # str r0, [r1, #4]

    # 4. Unpack 96 1bpp 8x8 glyphs into 4bpp tiles at VRAM 0x06000000
    #    Pass 0 (r7=1): tiles 0..95 in color 1 (white) at 0x06000000
    #    Pass 1 (r7=2): tiles 128..223 in color 2 (gold) at 0x06001000
    #    Pass 2 (r7=3): tiles 256..351 in color 3 (cyan) at 0x06002000
    emit16(0x2701)  # movs r7, #1
    label("font_pass")
    ldr_lit(0, "FONT_SRC", 0)  # patched later
    ldr_lit(1, "VRAM_BASE", 0x06000000)
    emit16(0x1E7A)  # subs r2, r7, #1
    emit16(0x0312)  # lsls r2, r2, #12  (pass * 0x1000)
    emit16(0x1889)  # adds r1, r1, r2
    ldr_lit(2, "FONT_BYTES", 768)  # 96 * 8 rows
    label("font_row_loop")
    emit16(0x7803)  # ldrb r3, [r0]
    emit16(0x3001)  # adds r0, #1
    # Convert 8 bits of r3 -> 4 bytes (2 halfwords) of 4bpp using color r7
    # Build low 4 pixels -> r5 (u16), high 4 pixels -> r6 (u16)
    emit16(0x2500)  # movs r5, #0
    emit16(0x2600)  # movs r6, #0
    # Unroll 4 low bits into r5 (bit k -> nibble k)
    for k in range(4):
        emit16(0x085B if k > 0 else 0x46C0)  # lsrs r3, r3, #1 (skip for k=0)
        emit16(0x2401)  # movs r4, #1
        emit16(0x401C)  # ands r4, r3
        emit16(0x2C00)  # cmp r4, #0
        b_cond(0xD000, f"fp_lo_{k}")
        emit16(0x1C3C)  # adds r4, r7, #0
        if k > 0:
            emit16(0x0024 | ((k * 4) << 6))  # lsls r4, r4, #(k*4)
        emit16(0x4325)  # orrs r5, r4
        label(f"fp_lo_{k}")
    for k in range(4):
        emit16(0x085B)  # lsrs r3, r3, #1
        emit16(0x2401)  # movs r4, #1
        emit16(0x401C)  # ands r4, r3
        emit16(0x2C00)  # cmp r4, #0
        b_cond(0xD000, f"fp_hi_{k}")
        emit16(0x1C3C)  # adds r4, r7, #0
        if k > 0:
            emit16(0x0024 | ((k * 4) << 6))  # lsls r4, r4, #(k*4)
        emit16(0x4326)  # orrs r6, r4
        label(f"fp_hi_{k}")
    emit16(0x800D)  # strh r5, [r1, #0]
    emit16(0x804E)  # strh r6, [r1, #2]
    emit16(0x3104)  # adds r1, #4
    emit16(0x3A01)  # subs r2, #1
    b_cond(0xD100, "font_row_loop")
    emit16(0x3701)  # adds r7, #1
    emit16(0x2F04)  # cmp r7, #4
    b_cond(0xD100, "font_pass")

    # 5. Clear BG0 tilemap (0x06004000, 1024 halfwords = 0)
    ldr_lit(1, "TM_BASE", 0x06004000)
    emit16(0x2000)  # movs r0, #0
    ldr_lit(2, "TM_WORDS", 1024)
    label("tm_clr")
    emit16(0x8008)  # strh r0, [r1]
    emit16(0x3102)  # adds r1, #2
    emit16(0x3A01)  # subs r2, #1
    b_cond(0xD100, "tm_clr")

    # 6. Init IWRAM mailbox @ 0x03007FA0: magic="GBZD", flags[0..7]=0, default DLG ID=991 (0x03DF) @ +16
    ldr_lit(5, "MAILBOX", 0x03007FA0)
    ldr_lit(0, "MAGIC", 0x47425A44)
    emit16(0x6028)  # str r0, [r5, #0]
    emit16(0x2000)  # movs r0, #0
    emit16(0x6068)  # str r0, [r5, #4]
    emit16(0x60A8)  # str r0, [r5, #8]  (flags 0..3)
    emit16(0x60E8)  # str r0, [r5, #12] (flags 4..7)
    ldr_lit(0, "DEF_DLG_ID", 991)
    emit16(0x8228)  # strh r0, [r5, #16] (default Dialogue ID = 991 Grande Drashe)

    # 7. Turn on Mode 0 + BG0 (DISPCNT = 0x0100)
    ldr_lit(4, "IO_BASE", 0x04000000)
    emit16(0x2001)  # movs r0, #1
    emit16(0x0200)  # lsls r0, r0, #8 -> 0x0100
    emit16(0x8020)  # strh r0, [r4, #0]

    # r6 = cursor (0..7), r7 = prev_keys (0x03FF = all released)
    emit16(0x2600)  # movs r6, #0
    ldr_lit(7, "KEY_NONE", 0x03FF)

    # === Main Menu Loop ===
    label("menu_loop")
    # Wait for VBlank (REG_VCOUNT @ 0x04000006 == 160)
    ldr_lit(4, "REG_VCOUNT", 0x04000006)
    label("wait_vb_end")
    emit16(0x8820)  # ldrh r0, [r4]
    emit16(0x28A0)  # cmp r0, #160
    b_cond(0xD200, "wait_vb_end")  # bhs
    label("wait_vb_start")
    emit16(0x8820)  # ldrh r0, [r4]
    emit16(0x28A0)  # cmp r0, #160
    b_cond(0xD300, "wait_vb_start")  # blo

    # Draw Header (3 rows at tile y=1..3, cyan=+256)
    ldr_lit(0, "HDR_SRC", 0)
    ldr_lit(1, "TM_HDR", 0x06004000 + 1 * 64)
    emit16(0x2203)  # movs r2, #3 rows
    label("draw_hdr_row")
    emit16(0x231E)  # movs r3, #30 cols
    label("draw_hdr_col")
    emit16(0x7804)  # ldrb r4, [r0]
    emit16(0x3001)  # adds r0, #1
    emit16(0x3C20)  # subs r4, #0x20
    emit16(0x2580)  # movs r5, #0x80
    emit16(0x006D)  # lsls r5, r5, #1 -> 256 (cyan)
    emit16(0x1964)  # adds r4, r4, r5
    emit16(0x800C)  # strh r4, [r1]
    emit16(0x3102)  # adds r1, #2
    emit16(0x3B01)  # subs r3, #1
    b_cond(0xD100, "draw_hdr_col")
    emit16(0x3104)  # adds r1, #4 (skip cols 30..31)
    emit16(0x3A01)  # subs r2, #1
    b_cond(0xD100, "draw_hdr_row")

    # Draw 8 Option Rows at tile y=5..12 (white=+0, selected row gold=+128)
    # Use stack to save r6(cursor), r7(prev_keys) while drawing
    emit16(0xB4C0)  # push {r6, r7}
    ldr_lit(0, "OPT_SRC", 0)
    ldr_lit(1, "TM_OPT", 0x06004000 + 5 * 64)
    emit16(0x2200)  # movs r2, #0 (row index 0..7)
    label("draw_opt_row")
    emit16(0x231E)  # movs r3, #30
    label("draw_opt_col")
    emit16(0x7804)  # ldrb r4, [r0]
    emit16(0x3001)  # adds r0, #1
    emit16(0x3C20)  # subs r4, #0x20
    emit16(0x42B2)  # cmp r2, r6 (is selected row?)
    b_cond(0xD100, "not_sel")
    emit16(0x3480)  # adds r4, #128 (gold)
    label("not_sel")
    emit16(0x800C)  # strh r4, [r1]
    emit16(0x3102)  # adds r1, #2
    emit16(0x3B01)  # subs r3, #1
    b_cond(0xD100, "draw_opt_col")
    # Stamp cursor '>' at col 0 of selected row (r1 - 60)
    emit16(0x42B2)  # cmp r2, r6
    b_cond(0xD100, "no_cur")
    emit16(0x1E0D)  # subs r5, r1, #0 -> wait use sub
    # r1 is at col 30; col 0 is r1 - 60
    emit16(0x1C0D)  # mov r5, r1
    emit16(0x3D3C)  # subs r5, #60
    emit16(0x249E)  # movs r4, #(0x3E-0x20)+128 = 0x1E+0x80 = 0x9E ('>' in gold)
    emit16(0x802C)  # strh r4, [r5]
    label("no_cur")
    # Stamp ON / OFF at col 25..27 for rows 0..6 (r1 - 10 = col 25)
    emit16(0x2A07)  # cmp r2, #7
    b_cond(0xD000, "skip_onoff")
    ldr_lit(5, "MAILBOX_FLAGS", 0x03007FA8)
    emit16(0x5CA8)  # ldrb r0? NO don't clobber r0! Use r4: ldrb r4, [r5, r2]
    # fix: ldrb r4, [r5, r2] = 0x5C94? Wait: encoding 0101 110 Rm Rn Rd = 0x5C00 | (2<<6) | (5<<3) | 4 = 0x5CAC!
    code[-2:] = struct.pack("<H", 0x5CAC)
    emit16(0x1C0D)  # mov r5, r1
    emit16(0x3D0A)  # subs r5, #10 (col 25)
    emit16(0x2C00)  # cmp r4, #0
    b_cond(0xD000, "draw_off")
    # Draw "ON " in gold (+128): 'O'=0x2F+0x80=0xAF, 'N'=0x2E+0x80=0xAE, ' '=0
    emit16(0x24AF); emit16(0x802C)
    emit16(0x24AE); emit16(0x806C)
    emit16(0x2400); emit16(0x80AC)
    b_cond(0xE000, "skip_onoff")
    label("draw_off")
    # Draw "OFF" in white: 'O'=0x2F, 'F'=0x26
    emit16(0x242F); emit16(0x802C)
    emit16(0x2426); emit16(0x806C)
    emit16(0x2426); emit16(0x80AC)
    label("skip_onoff")
    emit16(0x3104)  # adds r1, #4
    emit16(0x3201)  # adds r2, #1
    emit16(0x2A08)  # cmp r2, #8
    b_cond(0xD100, "draw_opt_row")

    # Draw Footer (2 rows at y=15..16, cyan=+256)
    ldr_lit(0, "FTR_SRC", 0)
    ldr_lit(1, "TM_FTR", 0x06004000 + 15 * 64)
    emit16(0x2202)  # 2 rows
    label("draw_ftr_row")
    emit16(0x231E)
    label("draw_ftr_col")
    emit16(0x7804); emit16(0x3001); emit16(0x3C20)
    emit16(0x2580); emit16(0x006D); emit16(0x1964)
    emit16(0x800C); emit16(0x3102); emit16(0x3B01)
    b_cond(0xD100, "draw_ftr_col")
    emit16(0x3104); emit16(0x3A01)
    b_cond(0xD100, "draw_ftr_row")

    emit16(0xBCC0)  # pop {r6, r7}

    # Read keys & compute newly-pressed mask: pressed = (~curr) & prev
    ldr_lit(4, "KEYINPUT", 0x04000130)
    emit16(0x8820)  # ldrh r0, [r4]  (curr)
    emit16(0x43C1)  # mvns r1, r0    (~curr)
    emit16(0x4039)  # ands r1, r7    (newly pressed bits!)
    emit16(0x1C07)  # mov r7, r0     (prev = curr)

    # Check START (bit 3 = 0x08) -> launch game!
    emit16(0x2208); emit16(0x400A); emit16(0x2A00)
    b_cond(0xD100, "launch_game")

    # Check UP (bit 6 = 0x40)
    emit16(0x2240); emit16(0x400A); emit16(0x2A00)
    b_cond(0xD000, "chk_down")
    emit16(0x2E00)  # cmp r6, #0
    b_cond(0xD100, "dec_cur")
    emit16(0x2608)  # wrap to 8 then dec -> 7
    label("dec_cur")
    emit16(0x3E01)  # subs r6, #1

    label("chk_down")
    emit16(0x2280); emit16(0x400A); emit16(0x2A00)
    b_cond(0xD000, "chk_toggle")
    emit16(0x3601)  # adds r6, #1
    emit16(0x2E08)  # cmp r6, #8
    b_cond(0xD100, "chk_toggle")
    emit16(0x2600)  # wrap to 0

    label("chk_toggle")
    # A (0x01) | RIGHT (0x10) | LEFT (0x20) = 0x31
    emit16(0x2231); emit16(0x400A); emit16(0x2A00)
    b_cond(0xD000, "menu_loop")
    # If cursor == 7 ("START GAME"), launch!
    emit16(0x2E07)
    b_cond(0xD000, "launch_game")
    # Toggle flags[r6] at 0x03007FA8
    ldr_lit(5, "MAILBOX_FLAGS", 0x03007FA8)
    emit16(0x5DA8)  # ldrb r0, [r5, r6] -> 0x5C00 | (6<<6) | (5<<3) | 0 = 0x5DA8
    emit16(0x2201)
    emit16(0x4050)  # eors r0, r2
    emit16(0x55A8)  # strb r0, [r5, r6] -> 0x5400 | (6<<6) | (5<<3) | 0 = 0x55A8
    b_cond(0xE000, "menu_loop")

    # === Launch Original Game ===
    label("launch_game")
    ldr_lit(4, "IO_BASE", 0x04000000)
    emit16(0x2080)  # forced blank
    emit16(0x8020)
    # Clear BG0 tilemap cleanly before handing off to Sword of Mana
    ldr_lit(1, "TM_BASE", 0x06004000)
    emit16(0x2000)
    ldr_lit(2, "TM_WORDS", 1024)
    label("exit_clr")
    emit16(0x8008); emit16(0x3102); emit16(0x3A01)
    b_cond(0xD100, "exit_clr")
    ldr_lit(0, "ARM_RET_ADDR", 0)  # patched with DEV_BASE_ADDR + labels["arm_ret_game"]
    emit16(0x4700)  # bx r0 (ARM mode!)

    # === In-Game Frame Hook (Thumb) ===
    align4()
    label("ingame_hook")
    emit16(0xB41D)  # push {r0, r2, r3, r4}
    ldr_lit(0, "KEYINPUT", 0x04000130)
    emit16(0x8801)  # ldrh r1, [r0]  (displaced original instruction)
    ldr_lit(2, "MAILBOX", 0x03007FA0)
    emit16(0x8091)  # strh r1, [r2, #4]  (live keyinput mirror)

    # Apply interactive Debug Menu flags from [0x03007FA8..0x03007FAE]
    # Flag 0: MAX LUCRE
    emit16(0x7A13)  # ldrb r3, [r2, #8]
    emit16(0x2B00)
    b_cond(0xD000, "ig_f1")
    ldr_lit(4, "LUCRE1", 0x020203F8)
    emit16(0x23FF); emit16(0x7023); emit16(0x7063)
    ldr_lit(4, "LUCRE2", 0x02025A70)
    emit16(0x7023); emit16(0x7063)

    # Flag 1: CLEAR CONDITION
    label("ig_f1")
    emit16(0x7A53)  # ldrb r3, [r2, #9]
    emit16(0x2B00)
    b_cond(0xD000, "ig_f2")
    ldr_lit(4, "COND", 0x020203F1)
    emit16(0x2300); emit16(0x7023)

    # Flag 2: ENABLE JUMP
    label("ig_f2")
    emit16(0x7A93)  # ldrb r3, [r2, #10]
    emit16(0x2B00)
    b_cond(0xD000, "ig_f3")
    ldr_lit(4, "JUMP", 0x02020D26)
    emit16(0x2304); emit16(0x7023)

    # Flag 3: UNLOCK POPOI NOTES
    label("ig_f3")
    emit16(0x7AD3)  # ldrb r3, [r2, #11]
    emit16(0x2B00)
    b_cond(0xD000, "ig_f4")
    ldr_lit(4, "POPOI", 0x02020F38)
    emit16(0x23FF); emit16(0x7023); emit16(0x70A3)

    # Flag 4: UNLOCK MONSTER ALBUM
    label("ig_f4")
    emit16(0x7B13)  # ldrb r3, [r2, #12]
    emit16(0x2B00)
    b_cond(0xD000, "ig_f5")
    ldr_lit(4, "ALBUM", 0x02020D20)
    emit16(0x23FF); emit16(0x7023); emit16(0x7063)

    # Flag 5: MAX ITEMS (first 16 slots = 99)
    label("ig_f5")
    emit16(0x7B53)  # ldrb r3, [r2, #13]
    emit16(0x2B00)
    b_cond(0xD000, "ig_f6")
    ldr_lit(4, "ITEMS1", 0x02020D48)
    emit16(0x2363); emit16(0x7023); emit16(0x70A3); emit16(0x7123); emit16(0x71A3)

    # Flag 6 is DLG ID VIEWER (read directly by dialogue_id_hook @ 0x083714C4)
    label("ig_f6")
    # Live hotkeys: L + R + SELECT (0x0304):
    #   + UP (0x40)    -> enable MAX LUCRE + CLEAR CONDITION
    #   + RIGHT (0x10) -> DLG ID += 1
    #   + LEFT (0x20)  -> DLG ID -= 1
    label("ig_hotkeys")
    emit16(0x2303); emit16(0x021B); emit16(0x3304); emit16(0x400B); emit16(0x2B00)
    b_cond(0xD100, "ig_ret")
    emit16(0x2340); emit16(0x400B); emit16(0x2B00)
    b_cond(0xD100, "ig_hk_r")
    emit16(0x2301); emit16(0x7213); emit16(0x7253)
    label("ig_hk_r")
    emit16(0x2310); emit16(0x400B); emit16(0x2B00)
    b_cond(0xD100, "ig_hk_l")
    emit16(0x8A13); emit16(0x3301); emit16(0x8213)  # ldrh r3,[r2,#16]; adds r3,#1; strh r3,[r2,#16]
    label("ig_hk_l")
    emit16(0x2320); emit16(0x400B); emit16(0x2B00)
    b_cond(0xD100, "ig_ret")
    emit16(0x8A13); emit16(0x3B01); emit16(0x8213)  # ldrh r3,[r2,#16]; subs r3,#1; strh r3,[r2,#16]

    label("ig_ret")
    ldr_lit(2, "RETADDR", 0x08001083)
    emit16(0x4694)  # mov ip, r2
    emit16(0xBC1D)  # pop {r0, r2, r3, r4}
    emit16(0x4760)  # bx ip

    # === Literal Pool (4-byte aligned) ===
    align4()
    pool_off = {}
    for k in pool_keys:
        pool_off[k] = len(code)
        emit32(0)

    # === Static Data (Font + Strings) ===
    align4()
    font_off = len(code); code.extend(font_1bpp)
    hdr_off = len(code); code.extend(header_lines)
    opt_off = len(code); code.extend(option_labels)
    ftr_off = len(code); code.extend(footer_lines)
    align4()

    # Fill deferred addresses in pool_vals
    pool_vals["FONT_SRC"] = DEV_BASE_ADDR + font_off
    pool_vals["HDR_SRC"] = DEV_BASE_ADDR + hdr_off
    pool_vals["OPT_SRC"] = DEV_BASE_ADDR + opt_off
    pool_vals["FTR_SRC"] = DEV_BASE_ADDR + ftr_off
    pool_vals["ARM_RET_ADDR"] = DEV_BASE_ADDR + labels["arm_ret_game"]

    for k in pool_keys:
        code[pool_off[k]:pool_off[k] + 4] = struct.pack("<I", pool_vals[k])

    # Patch boot target word
    code[boot_target_word_pos:boot_target_word_pos + 4] = struct.pack(
        "<I", DEV_BASE_ADDR + labels["thumb_menu"] + 1
    )

    # Patch branches
    for pos, cond_op, target in branch_fixups:
        t = labels[target]
        disp = (t - (pos + 4)) // 2
        if cond_op == 0xE000:
            assert -1024 <= disp <= 1023, f"uncond branch {target} out of range: {disp}"
            code[pos:pos + 2] = struct.pack("<H", 0xE000 | (disp & 0x7FF))
        else:
            assert -128 <= disp <= 127, f"cond branch {target} out of range: {disp} (from {pos:#x} to {t:#x})"
            code[pos:pos + 2] = struct.pack("<H", cond_op | (disp & 0xFF))

    # Patch literal loads
    for pos, reg, key in lit_fixups:
        pc_aligned = (pos + 4) & ~3
        delta = pool_off[key] - pc_aligned
        assert delta >= 0 and delta % 4 == 0 and delta // 4 <= 255, (
            f"lit {key} out of range from {pos:#x} to {pool_off[key]:#x} (delta={delta})"
        )
        code[pos:pos + 2] = struct.pack("<H", 0x4800 | (reg << 8) | (delta // 4))

    # Compute ARM branch word at 0x08000000 -> DEV_BASE_ADDR (0x09300000)
    arm_disp = ((DEV_BASE_ADDR - 0x08000008) >> 2) & 0x00FFFFFF
    boot_arm_word = 0xEA000000 | arm_disp
    ingame_thumb_addr = (DEV_BASE_ADDR + labels["ingame_hook"]) | 1
    return bytes(code), boot_arm_word, ingame_thumb_addr


def assemble_dialogue_trampoline():
    """28-byte Thumb trampoline @ 0x083714C4 called via BL from 0x08003E9E.
    Logs every requested dialogue ID to IWRAM[0x03007FA6] and overrides r1 with
    IWRAM[0x03007FB0] when Flag 6 (IWRAM[0x03007FAE]) is enabled.
    """
    t = bytearray()
    def e16(hw): t.extend(struct.pack("<H", hw))
    e16(0x0400)  # lsls r0, r0, #16
    e16(0x0C01)  # lsrs r1, r0, #16  (displaced original instructions)
    e16(0xB40C)  # push {r2, r3}
    e16(0x4A03)  # ldr  r2, [pc, #12] -> pool at +20 (0x03007FA0)
    e16(0x80D1)  # strh r1, [r2, #6]  (log live dialogue ID to 0x03007FA6)
    e16(0x7B93)  # ldrb r3, [r2, #14] (flag 6: DLG ID VIEWER ON?)
    e16(0x2B00)  # cmp  r3, #0
    e16(0xD000)  # beq  +0 (skip next 1 ins -> pop)
    e16(0x8A11)  # ldrh r1, [r2, #16] (override r1 = chosen DLG ID @ 0x03007FB0)
    e16(0xBC0C)  # pop  {r2, r3}
    e16(0x4770)  # bx   lr
    e16(0x46C0)  # nop (align to 24 bytes)
    t.extend(struct.pack("<I", 0x03007FA0))  # @ offset 24; ldr at offset 6 -> ((6+4)&~3)=8, delta=16 -> imm=4!
    # Patch ldr r2, [pc, #16] = 0x4A04
    t[6:8] = struct.pack("<H", 0x4A04)
    return bytes(t)


def encode_thumb_bl(src_off, dst_off):
    diff = dst_off - (src_off + 4)
    assert -(1 << 22) <= diff < (1 << 22) and diff % 2 == 0, f"BL out of range: {diff:#x}"
    hi = 0xF000 | ((diff >> 12) & 0x7FF)
    lo = 0xF800 | ((diff >> 1) & 0x7FF)
    return struct.pack("<HH", hi, lo)


def apply_dev_hook(mf):
    """Install interactive visual gamebozza Debug Menu + in-game hook + Dialogue ID Viewer (DEV ONLY)."""
    blob, boot_word, ingame_addr = assemble_dev_bundle()
    dlg_tramp = assemble_dialogue_trampoline()
    assert all(b == 0 for b in mf[DEV_BASE_OFF:DEV_BASE_OFF + len(blob)]), (
        f"Free space at {DEV_BASE_OFF:#x} not empty!"
    )
    assert all(b == 0 for b in mf[DLG_TRAMP_OFF:DLG_TRAMP_OFF + len(dlg_tramp)]), (
        f"Free space at {DLG_TRAMP_OFF:#x} not empty!"
    )
    assert struct.unpack_from("<I", mf, BOOT_VEC_OFF)[0] == 0xEA00002E, "Unexpected boot vector"
    assert mf[DEV_HOOK_CODE_OFF:DEV_HOOK_CODE_OFF + 2] == b"\x01\x88", "Unexpected bytes at 0x1080"
    assert struct.unpack_from("<I", mf, DEV_HOOK_PTR_OFF)[0] == 0x04000130, "Unexpected ptr at 0x10F4"
    assert mf[DLG_HOOK_OFF:DLG_HOOK_OFF + 4] == b"\x00\x04\x01\x0c", "Unexpected bytes at 0x3E9E"

    mf[DEV_BASE_OFF:DEV_BASE_OFF + len(blob)] = blob
    mf[BOOT_VEC_OFF:BOOT_VEC_OFF + 4] = struct.pack("<I", boot_word)
    mf[DEV_HOOK_CODE_OFF:DEV_HOOK_CODE_OFF + 2] = b"\x00\x47"  # bx r0
    mf[DEV_HOOK_PTR_OFF:DEV_HOOK_PTR_OFF + 4] = struct.pack("<I", ingame_addr)
    mf[DLG_TRAMP_OFF:DLG_TRAMP_OFF + len(dlg_tramp)] = dlg_tramp
    mf[DLG_HOOK_OFF:DLG_HOOK_OFF + 4] = encode_thumb_bl(DLG_HOOK_OFF, DLG_TRAMP_OFF)
    return len(blob) + len(dlg_tramp), ingame_addr


if __name__ == "__main__":
    blob, bw, ig = assemble_dev_bundle()
    print(f"Assembled clean-room gamebozza Debug Menu + hook: {len(blob)} bytes @ 0x{DEV_BASE_ADDR:08X}")
    print(f"  Boot ARM word @ 0x000000: 0x{bw:08X} -> 0x{DEV_BASE_ADDR:08X}")
    print(f"  In-game Thumb hook @ 0x0010F4: 0x{ig:08X}")
