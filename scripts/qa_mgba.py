#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mGBA GUI boot/QA capture for Sword of Mana Arabic project.

Launches C:\\Program Files\\mGBA\\mGBA.exe with the given ROM, drives it with
synthetic keys (GBA defaults: X=A button, Z=B, Enter=Start) and captures the
window via PrintWindow after each step (pattern proven in the Tales GBA
project's qa_capture.py on this machine).

Generic step language (JSON on stdin or --steps file):
  [{"key":"start","wait":3,"shot":"title.png"}, {"key":"a","wait":2}, ...]
Keys: a=X, b=Z, start=Enter, select=Shift, up/down/left/right=arrows, none.
Without steps it runs the Sword of Mana opening flow (title -> intro ->
name entry -> first dialogue) capturing every stage.
"""
import ctypes
import json
import os
import subprocess
import sys
import time
from ctypes import wintypes

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from PIL import Image

MGBA = r"C:\Program Files\mGBA\mGBA.exe"
VK = {
    "a": 0x58,        # X
    "b": 0x5A,        # Z
    "start": 0x0D,    # Enter
    "select": 0x10,   # Shift
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "l": 0x41, "r": 0x53,  # A/S (mGBA defaults for L/R vary; unused in flow)
}
user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32


def find_window(timeout=20):
    deadline = time.time() + timeout
    while time.time() < deadline:
        res = []

        def cb(hwnd, _):
            if user32.IsWindowVisible(hwnd):
                n = user32.GetWindowTextLengthW(hwnd)
                b = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, b, n + 1)
                if "mGBA" in b.value:
                    res.append(hwnd)
            return True

        CMP = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_int, ctypes.c_int)
        user32.EnumWindows(CMP(cb), 0)
        if res:
            return res[0]
        time.sleep(0.5)
    return None


SHOT_DIRS = [
    os.path.join(os.path.expanduser("~"), "Pictures", "mGBA"),
    os.path.join(os.path.expanduser("~"), "Documents", "mGBA"),
    os.getcwd(),
]


def _newest_shot(since):
    best = None
    for d in SHOT_DIRS:
        if os.path.isdir(d):
            for fn in os.listdir(d):
                if fn.lower().endswith(".png"):
                    p = os.path.join(d, fn)
                    try:
                        m = os.path.getmtime(p)
                    except OSError:
                        continue
                    if m >= since and (best is None or m > best[0]):
                        best = (m, p)
    return best[1] if best else None


def capture(hwnd, path):
    # Preferred: mGBA's own screenshot (F10) — GDI PrintWindow returns black
    # for mGBA's OpenGL surface on this setup.
    since = time.time() - 1.0
    user32.SetForegroundWindow(hwnd)
    user32.keybd_event(0x7B, 0, 0, 0)  # F10
    time.sleep(0.08)
    user32.keybd_event(0x7B, 0, 2, 0)
    time.sleep(0.8)
    src = _newest_shot(since)
    if src:
        import shutil
        shutil.copyfile(src, path)
        print("captured (F10)", path, "<-", src, flush=True)
        return
    print("F10 screenshot not found, falling back to screen BitBlt", flush=True)
    _capture_screen_blt(hwnd, path)


def _capture_screen_blt(hwnd, path):
    rect = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    w, h = rect.right - rect.left, rect.bottom - rect.top
    if w <= 0 or h <= 0:
        print("capture failed: bad rect", flush=True)
        return
    srect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(srect))
    # client origin in screen coords (border/titlebar offset via ClientToScreen)
    pt = wintypes.POINT(srect.left, srect.top)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    hdc = user32.GetDC(0)
    mem = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mem, bmp)
    gdi32.BitBlt(mem, 0, 0, w, h, hdc, pt.x, pt.y, 0x00CC0020)  # SRCCOPY
    class BIH(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                    ("biHeight", wintypes.LONG), ("biBitCount", wintypes.WORD),
                    ("biPlanes", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                    ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]
    bih = BIH()
    bih.biSize = ctypes.sizeof(BIH)
    bih.biWidth, bih.biHeight, bih.biPlanes, bih.biBitCount = w, -h, 1, 32
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(bih), 0)
    im = Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).convert("RGB")
    im.save(path)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mem)
    user32.ReleaseDC(0, hdc)
    print("captured (BitBlt)", path, im.size, flush=True)


def _capture_gdi_unused(hwnd, path):
    rect = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    w, h = rect.right - rect.left, rect.bottom - rect.top
    if w <= 0 or h <= 0:
        print("capture failed: bad rect", flush=True)
        return
    hdc = user32.GetDC(hwnd)
    mem = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mem, bmp)
    user32.PrintWindow(hwnd, mem, 2)

    class BIH(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                    ("biHeight", wintypes.LONG), ("biBitCount", wintypes.WORD),
                    ("biPlanes", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                    ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]

    bih = BIH()
    bih.biSize = ctypes.sizeof(BIH)
    bih.biWidth, bih.biHeight, bih.biPlanes, bih.biBitCount = w, -h, 1, 32
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(bih), 0)
    im = Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).convert("RGB")
    im.save(path)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mem)
    user32.ReleaseDC(hwnd, hdc)
    print("captured", path, im.size, flush=True)


def press(hwnd, name, hold=0.12):
    vk = VK[name]
    user32.SetForegroundWindow(hwnd)
    user32.keybd_event(vk, 0, 0, 0)
    time.sleep(hold)
    user32.keybd_event(vk, 0, 2, 0)


def run_flow(rom, outdir):
    os.makedirs(outdir, exist_ok=True)
    proc = subprocess.Popen([MGBA, rom])
    try:
        time.sleep(4)
        hwnd = find_window()
        if not hwnd:
            print("mGBA window not found", flush=True)
            return 1
        user32.SetForegroundWindow(hwnd)
        time.sleep(6)  # logos -> title
        capture(hwnd, os.path.join(outdir, "01_title.png"))
        press(hwnd, "start")
        time.sleep(3)
        capture(hwnd, os.path.join(outdir, "02_after_start.png"))
        # Advance intro pages / name entry / opening cutscene with A presses.
        for i in range(3, 17):
            press(hwnd, "a")
            time.sleep(1.8)
            capture(hwnd, os.path.join(outdir, f"{i:02d}_flow.png"))
        time.sleep(2)
        capture(hwnd, os.path.join(outdir, "17_final.png"))
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


def main():
    rom = sys.argv[1]
    outdir = sys.argv[2] if len(sys.argv) > 2 else "build/g2/shots"
    if not os.path.isfile(rom):
        print("ROM not found:", rom, file=sys.stderr)
        return 2
    return run_flow(os.path.abspath(rom), os.path.abspath(outdir))


if __name__ == "__main__":
    raise SystemExit(main())
