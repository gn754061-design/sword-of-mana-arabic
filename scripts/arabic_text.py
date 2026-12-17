#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Arabic text preparation for Sword of Mana (GBA) — G1 text layer.

Transforms a logical-order Unicode string (as translated) into the
visual-order, contextually-reshaped string the game's LTR renderer needs:

  * control tokens ({HERO}, {HEROINE}, {A}, {CHOICE}, {END_CHOICES}, {RED},
    {END_COLOR}, {ACTOR2}, {BLANK}, {X:HH}) are protected verbatim — each
    occurrence is swapped for a distinct private-use placeholder before
    reshaping/bidi and restored by identity afterwards, so token reordering
    inside an RTL line can never swap one token for another;
  * lines are transformed independently (the dump's '\n' are visual line
    breaks chosen by the translator, and bidi must not cross them);
  * {A} (wait-for-button, 2,963 uses in the dump) is PINNED to the visual
    end of its line: unpinned, bidi would move a logical-end {A} to the
    stream start and the engine would pause before drawing the line.
    This is a G1 convention — its on-screen semantics must be confirmed
    by a G2 mGBA canary before bulk translation;
  * a line with no Arabic characters is returned byte-identical (English
    dump identity, HP/MP-style lines, name-entry Latin);
  * Arabic punctuation is normalised (? -> ؟, , -> ، outside digit groups,
    ; -> ؛) and Arabic-Indic digits become Western digits, because the
    game font only has the Latin digit/punctuation glyphs (G2 may revisit
    if new glyphs are drawn).

This module stops at Unicode presentation forms. Mapping reshaped
characters to game codes requires the G2 glyph assignment and is
deliberately NOT done here.

Run with the gt-venv interpreter (arabic-reshaper + python-bidi):
  python tools/arabic_text.py --selftest
"""
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

TOKEN_RE = re.compile(r"\{[^{}]*\}")
ARABIC_RE = re.compile(
    "[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]"
)
PUA_START = 0xE000
MAX_TOKENS_PER_LINE = 0x1900  # stay inside Private Use Area
PIN_END_TOKENS = ("{A}", "{END_COLOR}", "{END_CHOICES}")  # moved to visual line end, order preserved


def _normalise_punct(line):
    out = []
    for i, c in enumerate(line):
        if c == "?":
            out.append("؟")
        elif c == ";":
            out.append("؛")
        elif c == ",":
            prev = line[i - 1] if i > 0 else ""
            nxt = line[i + 1] if i + 1 < len(line) else ""
            out.append(c if (prev.isdigit() and nxt.isdigit()) else "،")
        elif "٠" <= c <= "٩":  # Arabic-Indic digits
            out.append(chr(ord("0") + ord(c) - ord("٠")))
        elif "۰" <= c <= "۹":  # Eastern Arabic digits
            out.append(chr(ord("0") + ord(c) - ord("۰")))
        else:
            out.append(c)
    return "".join(out)


def _bidi_rtl_segment(seg, reshape, get_display):
    """Apply reshape + forced-RTL BiDi on one segment without {CHOICE}/{RED}/PIN_END tokens."""
    if not ARABIC_RE.search(seg):
        return seg
    tokens = TOKEN_RE.findall(seg)
    if len(tokens) > MAX_TOKENS_PER_LINE:
        raise ValueError(f"too many tokens in line: {seg!r}")
    placeholders = {}
    counter = iter(range(PUA_START, PUA_START + len(tokens)))

    def stash(m):
        ph = chr(next(counter))
        placeholders[ph] = m.group(0)
        return ph

    protected = TOKEN_RE.sub(stash, seg)
    # Force base_dir='R' so PUA placeholders ({HERO}/{HEROINE}/{ACTOR2}) never
    # flip paragraph direction to LTR and move trailing !, ؟, ،, . to the right.
    visual = get_display(reshape(protected), base_dir="R")
    out = []
    seen = set()
    for c in visual:
        if c in placeholders:
            if c in seen:
                raise ValueError(f"placeholder duplicated by bidi in {seg!r}")
            seen.add(c)
            out.append(placeholders[c])
        elif PUA_START <= ord(c) < PUA_START + MAX_TOKENS_PER_LINE:
            raise ValueError(f"unknown placeholder U+{ord(c):04X} in {seg!r}")
        else:
            out.append(c)
    if seen != set(placeholders):
        raise ValueError(f"token lost in bidi transform of {seg!r}: "
                         f"{[placeholders[p] for p in placeholders if p not in seen]}")
    return "".join(out)


def prepare_line(line, reshape, get_display):
    """Transform one visual line (no '\n' inside)."""
    if not ARABIC_RE.search(line):
        return line
    line = _normalise_punct(line)
    pinned = [t for t in TOKEN_RE.findall(line) if t in PIN_END_TOKENS]
    if pinned:
        line = TOKEN_RE.sub(
            lambda m: "" if m.group(0) in PIN_END_TOKENS else m.group(0), line)

    # Preserve leading {RED} stream color-open token at visual start
    red_prefix = ""
    if line.startswith("{RED}"):
        red_prefix = "{RED}"
        line = line[len("{RED}"):]

    # Preserve {CHOICE} cursor columns in exact left-to-right order while making
    # each choice's Arabic body strict RTL (so trailing !, ؟, . sit on the LEFT).
    if "{CHOICE}" in line:
        parts = line.split("{CHOICE}")
        rebuilt = [_bidi_rtl_segment(parts[0], reshape, get_display)]
        for part in parts[1:]:
            trail_spaces = len(part) - len(part.rstrip(" "))
            core = part[: len(part) - trail_spaces] if trail_spaces else part
            rebuilt.append("{CHOICE}" + _bidi_rtl_segment(core, reshape, get_display) + (" " * trail_spaces))
        return red_prefix + "".join(rebuilt) + "".join(pinned)

    return red_prefix + _bidi_rtl_segment(line, reshape, get_display) + "".join(pinned)


def prepare_arabic_for_game(text, reshape=None, get_display=None):
    """Whole-string transform: per-line reshape+bidi with tokens protected."""
    if reshape is None or get_display is None:
        import arabic_reshaper
        from bidi.algorithm import get_display as _gd
        reshape = reshape or arabic_reshaper.reshape
        get_display = get_display or _gd
    return "\n".join(prepare_line(line, reshape, get_display)
                     for line in text.split("\n"))


def _selftest():
    import arabic_reshaper
    from bidi.algorithm import get_display
    reshape, gd = arabic_reshaper.reshape, get_display
    checks = []

    def check(name, got, want=None):
        ok = (got == want) if want is not None else bool(got)
        checks.append(ok)
        print(f"[{'OK' if ok else '!!'}] {name}: {got!r}" + ("" if want is None or ok else f" != {want!r}"))

    # 1. English / token-only identity (no Arabic -> untouched)
    en = "{HERO}:\nPlease tell me, adventurer.{A}"
    check("english identity", prepare_arabic_for_game(en, reshape, gd), en)
    check("latin+digits identity", prepare_arabic_for_game("HP 100 / MP 50", reshape, gd), "HP 100 / MP 50")

    # 2. Plain Arabic sentence: reshaped to presentation forms, whole-line visual order
    ar = "ذهب البطل إلى وندل"
    got = prepare_arabic_for_game(ar, reshape, gd)
    check("arabic reshaped+bidi (reference impl)", got, gd(reshape(ar)))
    check("no basic-block arabic remains", not re.search("[\u0627-\u064A]", got))

    # 3. Token in the middle survives verbatim; {A} is pinned to visual line end
    ar2 = "قال {HERO} مرحباً{A}"
    got2 = prepare_arabic_for_game(ar2, reshape, gd)
    toks = TOKEN_RE.findall(got2)
    check("tokens preserved, {A} pinned last", toks, ["{HERO}", "{A}"])
    check("{A} at visual end", got2.endswith("{A}"))
    print("     visual:", got2)
    got2b = prepare_arabic_for_game("مرحباً{A}بالعالم", reshape, gd)
    check("mid-line {A} pinned to end", got2b.endswith("{A}") and got2b.count("{A}") == 1)
    print("     visual:", got2b)

    # 4. Choice lines as in the real dump (per line: {CHOICE}word)
    ar3 = "{CHOICE}نعم\n{CHOICE}لا{END_CHOICES}"
    got3 = prepare_arabic_for_game(ar3, reshape, gd)
    check("choice tokens preserved", TOKEN_RE.findall(got3), ["{CHOICE}", "{CHOICE}", "{END_CHOICES}"])
    print("     visual lines:", got3.split("\n"))

    # 5. Embedded digits stay a readable number, Latin island stays ordered
    ar4 = "حصلت على 1000 قطعة Lucre"
    got4 = prepare_arabic_for_game(ar4, reshape, gd)
    check("digits substring intact", "1000" in got4 and "Lucre" in got4)
    print("     visual:", got4)

    # 6. Punctuation normalisation in Arabic context only
    got5 = prepare_arabic_for_game("هل أنت بخير؟", reshape, gd)  # already ؟
    got6 = prepare_arabic_for_game("هل أنت بخير?", reshape, gd)  # ? -> ؟
    check("? normalised to ؟", "؟" in got6)
    check("digit comma untouched", prepare_arabic_for_game("المجموع 1,000", reshape, gd).count("1,000") == 1)

    # 7. Lam-alef + teh marbuta behaviour of the installed reshaper (informational)
    for sample in ("لا", "إلى", "مدرسة", "فتاة"):
        out = reshape(sample)
        print(f"     reshape({sample!r}) -> {out!r} codepoints={[hex(ord(c)) for c in out]}")

    # 8. No replacement chars anywhere above (re-run key cases)
    for s in (ar, ar2, ar3, ar4):
        assert "\ufffd" not in prepare_arabic_for_game(s, reshape, gd)

    print(f"selftest: {sum(checks)}/{len(checks)} checks passed")
    return 0 if all(checks) else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        raise SystemExit(_selftest())
    print(__doc__)
    raise SystemExit(0)
