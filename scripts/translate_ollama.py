#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Translate Sword of Mana dump EN->AR via local Ollama (gemma4:12b).

Dialogue mode (default): reads text/source-en/dialogo.json, writes
text/ar/dialogue.json {id: arabic_texto} incrementally (resumable).
Rules enforced by prompt + post-validation:
  * same number of lines per entry; every {TOKEN} preserved exactly;
  * each line <= 35 reshaped chars (dialogue box cap measured from dump),
    prompt budget per line = min(35, orig_visible_len + 8);
  * no vocalization marks (tanwin/fatha/... U+064B-U+065F) anywhere.
Invalid entries are reported and left untranslated for a retry pass —
never silently accepted.

Usage:
  python tools/translate_ollama.py dialogue --limit 8 --batch 8     (smoke)
  python tools/translate_ollama.py dialogue --batch 15              (full, resumable)
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOKEN_RE = re.compile(r"\{[^{}]*\}")
DIACRITICS_RE = re.compile(r"[\u064B-\u065F\u0670]")
MODEL = "gemma4:12b"
ENDPOINT = "http://127.0.0.1:11434/api/chat"

GLOSSARY_COMPACT = """Names (transliterate exactly like this): Dark Lord=سيد الظلام, Bogard=بوغارد, Cibba=سيبا, Willy=ويلي, Isabella=إيزابيلا, Marley=مارلي, Lester=ليستر, Amanda=أماندا, Julius=جوليوس, Devius=ديفيوس, Niccolo=نيكولو, Watts=واتس, Marshall=مارشال, Goremand=غورماند, Vega=فيغا, Asaad=أسعد, Ghamdi=الغامدي, Florent=فلورنت, Capo=كابو, Popoi=بوبوي, Topple=توبل, Wendel=وندل, Lorimar=لوريمار, Jadd=جاد, Ishe=إيش, Menos=مينوس, Granz=غرانز, Vandole=فاندول, Medusa=ميدوسا, Mana=المانا, Realm=المملكة, Goddess=الآلهة, Amigo=الصديق.
Spirits: Wisp=وسب, Shade=شيد, Luna=لونا, Salamander=سلاماندر, Undine=أندين, Dryad=درياد, Jinn=جني, Gnome=غنوم.
Terms: Sword of Mana=سيف المانا, Mana Clan=عشيرة المانا, HP/MP keep Latin, level=مستوى, monster=وحش, spirit=روح.
Style: simple Modern Standard Arabic, NO vocalization marks (no fatha/tanwin/shadda at all), Western digits."""

SYSTEM_PROMPT = """You are a professional video-game translator (English -> Arabic, Modern Standard Arabic).
Translate dialogue entries for a GBA RPG. Hard rules:
1. Keep EVERY control token exactly as-is, unchanged and untranslated: {HERO} {HEROINE} {A} {CHOICE} {END_CHOICES} {RED} {END_COLOR} {ACTOR2}. Never drop, add, rename or translate them.
2. Keep the exact same number of lines in each entry (same \\n positions count). Translate line by line.
3. Each Arabic line must fit its character budget (given per line). Shorten wording to fit; do not exceed.
4. A speaker name at the start of the first line (e.g. "Bogard:") — translate the name, keep the colon.
5. "Yes"/"No" choices stay on their own lines with their {CHOICE} token.
6. NO Arabic vocalization marks anywhere (no ً ٌ ٍ َ ُ ِ ّ). Plain letters only.
7. Output ONLY a JSON object mapping each entry id (as string) to its Arabic text with \\n line breaks. No explanations, no markdown.
8. Keep the ellipsis character … exactly as … wherever it appears (never write ... instead).
9. Generic speaker titles: Grandfather=الجد, Gentleman=رجل, Boy=فتى, Girl=فتاة, Lady=سيدة, Woman=امرأة, Man=رجل, Soldier=جندي, Merchant=تاجر, Priest=كاهن, Dwarf=قزم, Knight=فارس, Captain=قائد, Mayor=عمدة, Doctor=طبيب, Elder=الشيخ, Innkeeper=صاحب النزل, Blacksmith=الحداد. E.g. "Topple Gentleman:" = "رجل توبل:", "Topple Boy:" = "فتى توبل:".
""" + GLOSSARY_COMPACT


def ollama_chat(system, user, timeout=600):
    payload = {
        "model": MODEL,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "format": "json",
        "stream": True,
        "think": False,  # gemma4 thinking mode returns empty content otherwise
        "options": {"temperature": 0.2, "num_ctx": 16384},
    }
    req = urllib.request.Request(
        ENDPOINT, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    content = []
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        for raw in resp:
            line = raw.decode("utf-8", "ignore").strip()
            if not line:
                continue
            chunk = json.loads(line)
            piece = chunk.get("message", {}).get("content", "")
            if piece:
                content.append(piece)
            if chunk.get("done"):
                break
    return "".join(content)


def visible_len(s):
    return len(TOKEN_RE.sub("", s))


def strip_diacritics(text):
    return DIACRITICS_RE.sub("", text)


def reshaped_code_len(logical_line):
    """Printable game-code count of a logical Arabic line (builder-accurate)."""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import arabic_glyphs as AG
    import arabic_text
    prepared = arabic_text.prepare_arabic_for_game(logical_line.replace("ACTOR2", "{ACTOR2}"))
    s = TOKEN_RE.sub("", prepared)
    n = 0
    for c in s:
        codes = AG.reshaped_char_to_codes(c)
        n += len(codes) if codes else 1
    return n


def validate(orig, ar):
    errs = []
    if TOKEN_RE.findall(orig) != TOKEN_RE.findall(ar) and \
            sorted(TOKEN_RE.findall(orig)) != sorted(TOKEN_RE.findall(ar)):
        # {A} may be repositioned by our later pinning, but at translation
        # stage token ORDER and count must match the source exactly.
        errs.append("token mismatch")
    elif TOKEN_RE.findall(orig) != TOKEN_RE.findall(ar):
        errs.append("token order changed")
    if len(orig.split("\n")) != len(ar.split("\n")):
        errs.append("line count changed")
    for ln in ar.split("\n"):
        if reshaped_code_len(ln) > 35:
            errs.append(f"line too long (reshaped {reshaped_code_len(ln)}>35): {ln[:40]}")
    if DIACRITICS_RE.search(ar):
        errs.append("vocalization mark present")
    if not ar.strip():
        errs.append("empty")
    return errs


def translate_batch(entries):
    items = []
    for e in entries:
        lines = e["texto"].split("\n")
        budgets = [min(35, visible_len(ln) + 8) for ln in lines]
        items.append({"id": e["id"], "lines": lines, "budgets": budgets})
    user = ("Translate these entries. Each entry has lines and per-line "
            "character budgets. Return JSON {\"<id>\": \"arabic\\ntext\", ...} "
            "with the same ids.\n" + json.dumps(items, ensure_ascii=False))
    last_err = None
    for attempt in range(3):
        try:
            raw = ollama_chat(SYSTEM_PROMPT, user)
            raw = raw.strip()
            if raw.startswith("```"):
                raw = raw.strip("`")
                if raw.startswith("json"):
                    raw = raw[4:]
            data = json.loads(raw)
            return {int(k): v for k, v in data.items()}, None
        except Exception as ex:  # noqa: BLE001 - retry with fresh request
            last_err = ex
            print(f"  batch attempt {attempt+1} failed: {ex}", flush=True)
            time.sleep(3)
    return {}, last_err


JP_RE = re.compile(r"[\u3040-\u30FF\u4E00-\u9FFF]")

MENU_SYSTEM_PROMPT = """You are a professional video-game translator (English -> Arabic, Modern Standard Arabic).
Translate short RPG menu strings (item/weapon/armor/spell/monster/class names and short descriptions).
Hard rules:
1. Keep "HP" and "MP" in Latin letters. Keep numbers, "+", ":" and a trailing "~" exactly as in the source.
2. Weapon/equipment/class/spell descriptions: translate meaning. Coined names (monsters, spirits, places): transliterate phonetically to Arabic script consistently (e.g. Wisp=وسب, Shade=شيد, Luna=لونا, Salamander=سلاماندر, Undine=أندين, Dryad=درياد, Jinn=جني, Gnome=غنوم, Rabite=رابيت, Molebear=مولبير).
3. Spells: HealingLight=ضوء الشفاء, Silhouette=الخيال, Mooglemorphosis=تحول الموغل, PowerUp=رفع القوة, BubbleBoat=قارب الفقاعات, PsychicShield=الدرع النفسي, SpeedUp=التسريع, D-Fence=الدفاع.
4. "None" (empty equipment slot) = لا شيء. "OK" = موافق.
5. Each translation must fit its character budget (given per item). Shorten to fit.
6. NO Arabic vocalization marks anywhere. Plain letters only.
7. Output ONLY a JSON object mapping each item key (as string) to its Arabic translation. No explanations.
""" + GLOSSARY_COMPACT


def translate_menus(args):
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import arabic_text
    src = json.load(open(os.path.join(ROOT, "text", "source-en", "textos_menu.json"), encoding="utf-8"))
    untouchable = {43, 47}
    todo = []
    table_max = {}
    for ti, table in enumerate(src):
        table_max[ti] = max((visible_len(s) for s in table), default=0)
        if ti in untouchable:
            continue
        for ei, s in enumerate(table):
            if not s.strip() or JP_RE.search(s):
                continue
            budget = min(table_max[ti], visible_len(s) + 6)
            todo.append({"table": ti, "entry": ei, "text": s, "budget": budget,
                         "key": f"{ti}:{ei}"})
    if args.offset:
        todo = todo[args.offset:]
    if args.limit:
        todo = todo[:args.limit]
    out_path = os.path.join(ROOT, "text", "ar", "menus.json")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    done = {}
    if os.path.isfile(out_path):
        raw = json.load(open(out_path, encoding="utf-8"))
        done = {f"{t}:{e}": v for t, ents in raw.items() for e, v in ents.items()}
    todo = [x for x in todo if x["key"] not in done]
    print(f"menus todo={len(todo)} already_done={len(done)}", flush=True)

    failures = []
    for start in range(0, len(todo), args.batch):
        batch = todo[start:start + args.batch]
        items = [{"key": x["key"], "text": x["text"], "budget": x["budget"]} for x in batch]
        user = ("Translate these menu strings. Return JSON {\"<key>\": \"arabic\", ...} "
                "with the same keys.\n" + json.dumps(items, ensure_ascii=False))
        t0 = time.time()
        result, err = None, None
        for attempt in range(3):
            try:
                raw = ollama_chat(MENU_SYSTEM_PROMPT, user)
                raw = raw.strip()
                if raw.startswith("```"):
                    raw = raw.strip("`")
                    if raw.startswith("json"):
                        raw = raw[4:]
                result = {str(k): v for k, v in json.loads(raw).items()}
                break
            except Exception as ex:  # noqa: BLE001
                err = ex
                print(f"  menus attempt {attempt+1} failed: {ex}", flush=True)
                time.sleep(3)
        if result is None:
            failures.append({"keys": [x["key"] for x in batch], "error": str(err)})
            continue
        for x in batch:
            ar = result.get(x["key"])
            if ar is None:
                failures.append({"keys": [x["key"]], "error": "missing in output"})
                continue
            ar = strip_diacritics(ar)
            errs = []
            if "{" in ar or "}" in ar:
                errs.append("brace token invented")
            if DIACRITICS_RE.search(ar):
                errs.append("vocalization mark")
            if not ar.strip():
                errs.append("empty")
            reshaped = arabic_text.prepare_arabic_for_game(ar)
            if len(reshaped) > table_max[x["table"]]:
                errs.append(f"reshaped len {len(reshaped)} > table max {table_max[x['table']]}")
            if errs:
                failures.append({"keys": [x["key"]], "error": "; ".join(errs), "ar": ar[:100]})
            else:
                done[x["key"]] = ar
        # persist grouped by table
        grouped = {}
        for k, v in done.items():
            t, e = k.split(":")
            grouped.setdefault(t, {})[e] = v
        with open(out_path, "w", encoding="utf-8", newline="") as fh:
            json.dump(grouped, fh, ensure_ascii=False, indent=1, sort_keys=True)
        print(f"menus batch {start//args.batch+1}: {len(batch)} ({time.time()-t0:.1f}s) "
              f"done_total={len(done)} failures={len(failures)}", flush=True)
    fail_path = os.path.join(ROOT, "text", "ar", "menus_failures.json")
    with open(fail_path, "w", encoding="utf-8", newline="") as fh:
        json.dump(failures, fh, ensure_ascii=False, indent=1)
    print(f"MENUS DONE done={len(done)} failures={len(failures)} -> {out_path}")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["dialogue", "menus"])
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--batch", type=int, default=15)
    ap.add_argument("--offset", type=int, default=0)
    args = ap.parse_args()

    if args.mode == "menus":
        return translate_menus(args)

    src = json.load(open(os.path.join(ROOT, "text", "source-en", "dialogo.json"), encoding="utf-8"))
    todo = [e for e in src if e["texto"].strip() not in ("", "{BLANK}")]
    todo = todo[args.offset:]
    if args.limit:
        todo = todo[:args.limit]

    out_path = os.path.join(ROOT, "text", "ar", "dialogue.json")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    done = {}
    if os.path.isfile(out_path):
        done = {int(k): v for k, v in json.load(open(out_path, encoding="utf-8")).items()}
    todo = [e for e in todo if e["id"] not in done]
    print(f"todo={len(todo)} already_done={len(done)}", flush=True)

    failures = []
    for start in range(0, len(todo), args.batch):
        batch = todo[start:start + args.batch]
        t0 = time.time()
        result, err = translate_batch(batch)
        if err is not None:
            failures.append({"ids": [e["id"] for e in batch], "error": str(err)})
            print(f"batch ids {[e['id'] for e in batch]} FAILED {err}", flush=True)
            continue
        for e in batch:
            ar = result.get(e["id"])
            if ar is None:
                failures.append({"ids": [e["id"]], "error": "missing in output"})
                continue
            ar = strip_diacritics(ar)
            if "…" in e["texto"]:
                ar = ar.replace("...", "…")
            errs = validate(e["texto"], ar)
            if errs:
                failures.append({"ids": [e["id"]], "error": "; ".join(errs),
                                   "ar": ar[:120]})
            else:
                done[e["id"]] = ar
        with open(out_path, "w", encoding="utf-8", newline="") as fh:
            json.dump(done, fh, ensure_ascii=False, indent=1, sort_keys=True)
        print(f"batch {start//args.batch+1}: {len(batch)} entries "
              f"({time.time()-t0:.1f}s) done_total={len(done)} failures={len(failures)}", flush=True)

    with open(out_path, "w", encoding="utf-8", newline="") as fh:
        json.dump(done, fh, ensure_ascii=False, indent=1, sort_keys=True)
    fail_path = os.path.join(ROOT, "text", "ar", "dialogue_failures.json")
    with open(fail_path, "w", encoding="utf-8", newline="") as fh:
        json.dump(failures, fh, ensure_ascii=False, indent=1)
    print(f"DONE done={len(done)} failures={len(failures)} -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
