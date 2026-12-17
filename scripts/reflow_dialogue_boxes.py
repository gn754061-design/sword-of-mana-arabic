"""Safe VWF pixel-width dialogue box reflow for Sword of Mana Arabic.

Fills empty horizontal space in dialogue boxes cleanly (~110-134px per line,
well inside the ~150-168px box budget) without EVER overflowing, breaking
control codes, touching choice menus, or increasing page line counts.
"""
import json
import pathlib
import re
import statistics
import sys

ROOT = pathlib.Path(r"D:\Unfinished Project\Game Boy Advance\Sword of Mana (Arabic)")
sys.path.insert(0, str(ROOT / "tools"))
import arabic_glyphs as ag
import arabic_text as at

TOKEN_RE = re.compile(r"\{[^}]+\}")

# Conservative pixel width for dynamic name placeholders like {HERO}/{HEROINE}
# (max 6-8 Latin chars * ~7px = 48px)
DYNAMIC_TOKEN_PX = {
    "{HERO}": 48,
    "{HEROINE}": 48,
    "{MAGE}": 48,
}

# Safe target line width in pixels:
# Original EN dialogue p90=144px, p95=150px; GBA portrait box inner width ~168px.
# 132px fills the dialogue frame nicely while guaranteeing zero overflow.
MAX_LINE_PX = 132


def build_vwf_widths():
    """Return exact VWF width list from arabic_glyphs + base ROM."""
    rom = (ROOT / "roms/base/Sword of Mana (USA, Australia).gba").read_bytes()
    vwf = list(rom[0xD65B64 : 0xD65B64 + 0x200])
    vwf[0] = 5  # widened space
    for key, w in ag.GLYPH_WIDTH.items():
        code = ag.GLYPH_CODE.get(key)
        if isinstance(code, int) and code < len(vwf):
            vwf[code] = w
    return vwf


def measure_line_px(line: str, vwf) -> int:
    """Measure rendered pixel width of a single Arabic/mixed dialogue line."""
    # Account for dynamic tokens separately, strip zero-width color tokens
    extra_px = 0
    def _repl(m):
        nonlocal extra_px
        tok = m.group(0)
        extra_px += DYNAMIC_TOKEN_PX.get(tok, 0)
        return ""

    stripped = TOKEN_RE.sub(_repl, line)
    if not stripped:
        return extra_px
    vis = at.prepare_arabic_for_game(stripped)
    w = extra_px
    for ch in vis:
        if ch == " ":
            w += vwf[0]
        else:
            codes = ag.reshaped_char_to_codes(ch)
            if codes:
                for c in codes:
                    w += vwf[c] if c < len(vwf) else 6
            elif ord(ch) < 128:
                w += 6
            else:
                w += 7
    return w


def is_speaker_header(line: str) -> bool:
    s = line.strip()
    if not s or not s.endswith(":"):
        return False
    return len(s) <= 28


def wrap_prose(words, vwf, max_px=MAX_LINE_PX):
    """Greedy word-wrap using exact VWF pixel measurements."""
    if not words:
        return []
    lines = []
    cur = words[0]
    for w in words[1:]:
        cand = cur + " " + w
        if measure_line_px(cand, vwf) <= max_px:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def reflow_page(page: str, vwf, max_px=MAX_LINE_PX) -> str:
    """Reflow one {A}-delimited dialogue page safely."""
    # Never touch pages with choice blocks, raw hex tokens, or color spans
    if any(tok in page for tok in ("{CHOICES", "{END_CHOICES}", "{RED}", "{END_COLOR}", "{0x")):
        return page

    raw_lines = page.split("\n")
    # Preserve leading/trailing blank lines structure
    lead_nl = 0
    while lead_nl < len(raw_lines) and raw_lines[lead_nl] == "":
        lead_nl += 1
    trail_nl = 0
    while trail_nl < len(raw_lines) - lead_nl and raw_lines[len(raw_lines) - 1 - trail_nl] == "":
        trail_nl += 1

    core = raw_lines[lead_nl : len(raw_lines) - trail_nl if trail_nl else len(raw_lines)]
    if not core:
        return page

    # Never touch pages with manual indentation or empty internal lines
    if any(l.startswith((" ", "·", "・")) or not l.strip() for l in core):
        return page

    header = []
    body = core
    if is_speaker_header(core[0]):
        header = [core[0]]
        body = core[1:]

    if not body:
        return page

    has_overflow = any(measure_line_px(l, vwf) > max_px for l in body)
    if len(body) <= 1 and not has_overflow:
        return page

    # Join body lines and re-wrap to fill the box nicely
    joined = " ".join(l.strip() for l in body)
    joined = re.sub(r"\s+", " ", joined).strip()
    words = joined.split(" ")
    wrapped = wrap_prose(words, vwf, max_px=max_px)

    # Safety: if original had no overflow, don't increase line count
    if not has_overflow and len(wrapped) > len(body):
        return page

    out_lines = ([""] * lead_nl) + header + wrapped + ([""] * trail_nl)
    return "\n".join(out_lines)


def reflow_entry(text: str, vwf, max_px=MAX_LINE_PX) -> str:
    if not text or text == "{BLANK}":
        return text
    text = text.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'")
    pages = text.split("{A}")
    new_pages = [reflow_page(p, vwf, max_px=max_px) for p in pages]
    out = "{A}".join(new_pages)
    # Strict token parity assertion
    assert TOKEN_RE.findall(out) == TOKEN_RE.findall(text), "Control token mismatch during reflow!"
    return out


def collect_stats(dlg_map, vwf):
    ws = []
    for txt in dlg_map.values():
        if not txt or txt == "{BLANK}":
            continue
        for pg in txt.split("{A}"):
            for ln in pg.split("\n"):
                s = ln.strip()
                if not s or is_speaker_header(s) or "{" in s:
                    continue
                w = measure_line_px(s, vwf)
                if w > 0:
                    ws.append(w)
    ws.sort()
    return {
        "n": len(ws),
        "median": round(statistics.median(ws), 1),
        "mean": round(statistics.mean(ws), 1),
        "p90": ws[int(len(ws) * 0.9)],
        "p95": ws[int(len(ws) * 0.95)],
        "max": ws[-1],
    }


def main():
    dlg_path = ROOT / "text/ar/dialogue.json"
    dlg = json.loads(dlg_path.read_text(encoding="utf-8"))
    vwf = build_vwf_widths()

    before = collect_stats(dlg, vwf)
    changed = 0
    new_dlg = {}
    for k, v in dlg.items():
        nv = reflow_entry(v, vwf, max_px=MAX_LINE_PX)
        if nv != v:
            changed += 1
        new_dlg[k] = nv

    after = collect_stats(new_dlg, vwf)
    dlg_path.write_text(json.dumps(new_dlg, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[REFLOW] Entries changed: {changed}/{len(dlg)}")
    print(f"[REFLOW] BEFORE: {before}")
    print(f"[REFLOW] AFTER:  {after}")


if __name__ == "__main__":
    main()
