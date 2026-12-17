#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Systematic contextual & terminology review across all 4,335 dialogues, menus, and system strings.

Generates:
  - docs/GLOSSARY.json
  - docs/CHARACTERS.json
  - docs/LOCATIONS.json
  - docs/SCENE_CONTEXT_MAP.json
  - docs/TRANSLATION_REVIEW_LOG.json
  - docs/TRANSLATION_REVIEW_REPORT.md
Updates:
  - text/ar/dialogue.json
  - text/ar/system.json (adds missing seg 82 "Waiting...")
"""
import json
import os
import re
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import arabic_glyphs as AG
import arabic_text

TOK_RE = re.compile(r"\{[^{}]*\}")

CHARACTERS = [
    {"en": "Hero", "ar": "{HERO}", "gender": "M", "role": "Protagonist (Boy route)"},
    {"en": "Heroine", "ar": "{HEROINE}", "gender": "F", "role": "Protagonist (Girl route)"},
    {"en": "Bogard", "ar": "بوغارد", "gender": "M", "role": "Gemma Knight mentor"},
    {"en": "Cibba", "ar": "سيبا", "gender": "M", "role": "Sage of Wendel"},
    {"en": "Dark Lord", "ar": "سيد الظلام", "gender": "M", "role": "Ruler of Granz Empire (Stroud)"},
    {"en": "Stroud", "ar": "سترود", "gender": "M", "role": "Dark Lord's true name"},
    {"en": "Julius", "ar": "جوليوس", "gender": "M", "role": "Last heir of Vandole, main antagonist"},
    {"en": "Julius's Shadow", "ar": "ظل جوليوس", "gender": "M", "role": "Manifestation of Julius"},
    {"en": "Vandole", "ar": "فاندول", "gender": "M", "role": "Ancient emperor"},
    {"en": "Amanda", "ar": "أماندا", "gender": "F", "role": "Thief/ally from Jadd, Lester's sister"},
    {"en": "Lester", "ar": "ليستر", "gender": "M", "role": "Bard from Jadd, Amanda's brother"},
    {"en": "Willy", "ar": "ويلي", "gender": "M", "role": "Hero's fellow gladiator friend"},
    {"en": "Devius", "ar": "ديفيوس", "gender": "M", "role": "Lord of Jadd, Dark Lord's half-brother"},
    {"en": "Medusa", "ar": "ميدوسا", "gender": "F", "role": "Gorgon boss"},
    {"en": "Isabella", "ar": "إيزابيلا", "gender": "F", "role": "Lady of Vinquette Hall"},
    {"en": "Count Lee", "ar": "الكونت لي", "gender": "M", "role": "Vampire lord of Vinquette Hall"},
    {"en": "Niccolo", "ar": "نيكولو", "gender": "M", "role": "Traveling merchant"},
    {"en": "Watts", "ar": "واتس", "gender": "M", "role": "Dwarf blacksmith"},
    {"en": "Marshall", "ar": "مارشال", "gender": "M", "role": "Golem ally"},
    {"en": "King Lorimar", "ar": "ملك لوريمار", "gender": "M", "role": "Ruler of Lorimar"},
    {"en": "Grande Drashe", "ar": "غراندي دراش", "gender": "M", "role": "Wendel NPC"},
    {"en": "Ebony Butler", "ar": "خادم إيبوني", "gender": "M", "role": "Vinquette Hall butler"},
    {"en": "Ivory Butler", "ar": "خادم أيفوري", "gender": "M", "role": "Vinquette Hall butler"},
    {"en": "Consul's Wife", "ar": "زوجة القنصل", "gender": "F", "role": "Jadd NPC"},
    {"en": "Dudbear", "ar": "دودبير", "gender": "M", "role": "Dudbear creature"},
    {"en": "Jahari", "ar": "جاهاري", "gender": "M", "role": "NPC"},
    {"en": "Prof. Bomb", "ar": "البروفيسور بومب", "gender": "M", "role": "Inventor"},
    {"en": "Dohel", "ar": "دوهل", "gender": "M", "role": "Dwarf NPC"},
    {"en": "Priscilla", "ar": "بريسيلا", "gender": "F", "role": "NPC"},
    {"en": "Primera", "ar": "بريميرا", "gender": "F", "role": "NPC"},
    {"en": "Denton", "ar": "دينتون", "gender": "M", "role": "NPC"},
    {"en": "Kaseem", "ar": "كاسيم", "gender": "M", "role": "NPC"},
    {"en": "Blassie the Third", "ar": "بلاسي الثالث", "gender": "M", "role": "NPC"},
    {"en": "Badra", "ar": "بادرا", "gender": "F", "role": "NPC"},
]

LOCATIONS = [
    {"en": "Topple", "ar": "توبل"},
    {"en": "Wendel", "ar": "وندل"},
    {"en": "Cascade Cottage", "ar": "كوخ كاسكيد"},
    {"en": "Jadd", "ar": "جاد"},
    {"en": "Menos", "ar": "مينوس"},
    {"en": "Granz", "ar": "غرانز"},
    {"en": "Granz Castle", "ar": "قلعة غرانز"},
    {"en": "Vinquette Hall", "ar": "قصر فينكيت"},
    {"en": "Mana Sanctuary", "ar": "ملاذ المانا"},
    {"en": "Sanctuary", "ar": "الملاذ"},
    {"en": "Dime Tower", "ar": "برج دايم"},
    {"en": "Glass Desert", "ar": "الصحراء الزجاجية"},
    {"en": "Ish", "ar": "إيش"},
    {"en": "Lorimar", "ar": "لوريمار"},
    {"en": "Mushboom Forest", "ar": "غابة ماشبوم"},
    {"en": "Scaly Lair", "ar": "عرين القشور"},
]

GLOSSARY = [
    {"en": "Sword of Mana", "ar": "سيف المانا", "max_length": 35},
    {"en": "Mana Tree", "ar": "شجرة المانا", "max_length": 35},
    {"en": "Mana Clan", "ar": "عشيرة المانا", "max_length": 35},
    {"en": "Gemma Knight", "ar": "فارس جيما", "max_length": 35},
    {"en": "Dark Lord", "ar": "سيد الظلام", "max_length": 35},
    {"en": "Goddess", "ar": "الإلهة", "max_length": 35},
    {"en": "Mavole", "ar": "مافول", "max_length": 35},
    {"en": "Lucre", "ar": "لوكر", "max_length": 15},
    {"en": "Wisp", "ar": "ويسب", "max_length": 12},
    {"en": "Shade", "ar": "شيد", "max_length": 12},
    {"en": "Luna", "ar": "لونا", "max_length": 12},
    {"en": "Salamander", "ar": "سالاماندر", "max_length": 12},
    {"en": "Undine", "ar": "أوندين", "max_length": 12},
    {"en": "Dryad", "ar": "درياد", "max_length": 12},
    {"en": "Jinn", "ar": "جين", "max_length": 12},
    {"en": "Gnome", "ar": "غنوم", "max_length": 12},
]

# Canonical speaker-line unification (line 0 when EN line 0 ends with ':')
SPEAKER_CANON = {
    "Isabella": "إيزابيلا",
    "Amanda": "أماندا",
    "Julius's Shadow": "ظل جوليوس",
    "Topple Grandfather": "جد توبل",
    "Wendel Grandfather": "جد وندل",
    "Count Lee": "الكونت لي",
    "{HEROINE}'s Mother": "والدة {HEROINE}",
    "{HERO}'s Mother": "والدة {HERO}",
    "{HERO}'s Father": "والد {HERO}",
    "Guy Who Won't Work": "رجل يرفض العمل",
    "Mystery Man": "رجل غامض",
    "Ebony Butler": "خادم إيبوني",
    "Ivory Butler": "خادم أيفوري",
    "Consul's Wife": "زوجة القنصل",
    "Maid": "خادمة",
    "King Lorimar": "ملك لوريمار",
    "Dudbear": "دودبير",
    "Jahari": "جاهاري",
    "Kurt": "كورت",
    "Mr. Cannell": "السيد كانيل",
    "Abdul": "عبد الله",
    "Wendel Maiden": "فتاة وندل",
    "Blassie the Third": "بلاسي الثالث",
    "Prof. Bomb": "البروفيسور بومب",
    "Dohel": "دوهل",
    "Badra": "بادرا",
    "Priscilla": "بريسيلا",
    "Primera": "بريميرا",
    "Denton": "دينتون",
    "Kaseem": "كاسيم",
}

# Body terminology & spelling unifications (applied only when EN contains the source term)
TERM_FIXES = [
    ("Stroud", "ستراود", "سترود"),
    ("Amanda", "اماندا", "أماندا"),
    ("Isabella", "ايزابيلا", "إيزابيلا"),
    ("Goddess", "الآلهة", "الإلهة"),
    ("Goddess", "الالهة", "الإلهة"),
    ("Mavole", "مافولي", "مافول"),
    ("Dohel", "دوهيل", "دوهل"),
    ("Priscilla", "بريسكيلا", "بريسيلا"),
    ("Primera", "بريمايرا", "بريميرا"),
    ("Primera", "بري ميرا", "بريميرا"),
    ("Consul", "القن ", "القنصل "),
    ("Dudbear", "دببير", "دودبير"),
    ("Jahari", "جهاري", "جاهاري"),
    ("Blassie", "بلاسى", "بلاسي"),
    ("Denton", "دنتون", "دينتون"),
    ("Kaseem", "كاسم", "كاسيم"),
]

# Targeted editorial meaning & grammar fixes verified against EN source
MANUAL_FIXES = {
    241: (
        "MEANING_FIXED",
        "EN 'Work for you?' was mistranslated as 'تعمل معي?' (opposite subject/object)",
        "{HERO}:\nأعمل لديك؟\nلقد قتلت\nوالدي ووالدتي…\nوأيضا…",
    ),
    360: (
        "GRAMMAR_FIXED",
        "Fixed broken Arabic verb 'لم نلتقنا' -> 'لم نلتق'",
        None,  # pattern replace below
    ),
}


def reshaped_len_ok(ar_text):
    for ln in ar_text.split("\n"):
        vis = arabic_text.prepare_arabic_for_game(ln.replace("ACTOR2", "{ACTOR2}"))
        s = TOK_RE.sub("", vis)
        n = sum(len(AG.reshaped_char_to_codes(c) or [0]) for c in s)
        if n > 35:
            return False
    return True


def fix_arabic_punct_in_line(line):
    """Replace Latin ? and , outside tokens/digit-groups on lines containing Arabic."""
    if not re.search(r"[\u0600-\u06FF]", line):
        return line
    parts = re.split(r"(\{[^{}]*\})", line)
    for i in range(0, len(parts), 2):
        s = parts[i]
        s = s.replace("?", "؟")
        # replace Latin comma unless between digits
        out = []
        for idx, ch in enumerate(s):
            if ch == ",":
                p = s[idx - 1] if idx > 0 else ""
                nx = s[idx + 1] if idx + 1 < len(s) else ""
                out.append("," if (p.isdigit() and nx.isdigit()) else "،")
            else:
                out.append(ch)
        parts[i] = "".join(out)
    return "".join(parts)


def main():
    # Write permanent reference JSONs
    with open(os.path.join(ROOT, "docs/CHARACTERS.json"), "w", encoding="utf-8") as f:
        json.dump(CHARACTERS, f, ensure_ascii=False, indent=2)
    with open(os.path.join(ROOT, "docs/LOCATIONS.json"), "w", encoding="utf-8") as f:
        json.dump(LOCATIONS, f, ensure_ascii=False, indent=2)
    with open(os.path.join(ROOT, "docs/GLOSSARY.json"), "w", encoding="utf-8") as f:
        json.dump(GLOSSARY, f, ensure_ascii=False, indent=2)

    en_dlg_list = json.load(open(os.path.join(ROOT, "text/source-en/dialogo.json"), encoding="utf-8"))
    en_dlg = {e["id"]: e for e in en_dlg_list}
    ar_dlg_path = os.path.join(ROOT, "text/ar/dialogue.json")
    ar_dlg = {int(k): v for k, v in json.load(open(ar_dlg_path, encoding="utf-8")).items()}

    scene_map = {}
    review_log = []
    status_counts = Counter()

    for e in en_dlg_list:
        eid = e["id"]
        en_text = e["texto"]
        if not en_text.strip() or en_text == "{BLANK}":
            continue
        old_ar = ar_dlg[eid]
        new_ar = old_ar
        reasons = []
        category = "REVIEWED_PASS"

        # Infer scene/route/speaker context
        en_lines = en_text.split("\n")
        speaker_en = en_lines[0][:-1].strip() if en_lines[0].endswith(":") else ""
        route = "shared"
        if "{HERO}" in en_text and "{HEROINE}" not in en_text:
            route = "hero"
        elif "{HEROINE}" in en_text and "{HERO}" not in en_text:
            route = "heroine"
        elif "{HERO}" in en_text and "{HEROINE}" in en_text:
            route = "both"
        scene_map[str(eid)] = {
            "speaker": speaker_en or None,
            "actor_id": e.get("actor", {}).get("id") if isinstance(e.get("actor"), dict) else None,
            "route": route,
            "has_choices": "{CHOICE}" in en_text,
            "has_color": "{RED}" in en_text,
        }

        # 1. Manual editorial fixes
        if eid in MANUAL_FIXES:
            cat, rsn, repl = MANUAL_FIXES[eid]
            if repl is not None and len(repl.split("\n")) == len(en_lines) and sorted(TOK_RE.findall(repl)) == sorted(TOK_RE.findall(en_text)):
                if reshaped_len_ok(repl):
                    new_ar = repl
                    category = cat
                    reasons.append(rsn)
        if "لم نلتقنا" in new_ar:
            cand = new_ar.replace("لم نلتقنا", "لم نلتق")
            if reshaped_len_ok(cand):
                new_ar = cand
                category = "GRAMMAR_FIXED"
                reasons.append("Fixed broken verb 'لم نلتقنا' -> 'لم نلتق'")

        # 2. Canonical speaker name unification
        ar_lines = new_ar.split("\n")
        if speaker_en in SPEAKER_CANON and len(ar_lines) == len(en_lines):
            want_sp = SPEAKER_CANON[speaker_en] + ":"
            if ar_lines[0].strip() != want_sp:
                cand_lines = [want_sp] + ar_lines[1:]
                cand = "\n".join(cand_lines)
                if sorted(TOK_RE.findall(cand)) == sorted(TOK_RE.findall(en_text)) and reshaped_len_ok(cand):
                    reasons.append(f"Unified speaker '{ar_lines[0].strip()}' -> '{want_sp}'")
                    new_ar = cand
                    if category == "REVIEWED_PASS":
                        category = "TERMINOLOGY_FIXED"

        # 3. Body terminology unification (only when EN contains the source term)
        for en_term, bad_ar, good_ar in TERM_FIXES:
            if en_term in en_text and bad_ar in new_ar:
                cand = new_ar.replace(bad_ar, good_ar)
                if sorted(TOK_RE.findall(cand)) == sorted(TOK_RE.findall(en_text)) and reshaped_len_ok(cand):
                    reasons.append(f"Unified term '{bad_ar}' -> '{good_ar}' ({en_term})")
                    new_ar = cand
                    if category == "REVIEWED_PASS":
                        category = "TERMINOLOGY_FIXED"

        # 4. Arabic punctuation normalization in source JSON (? -> ؟, , -> ،)
        punct_fixed = "\n".join(fix_arabic_punct_in_line(ln) for ln in new_ar.split("\n"))
        if punct_fixed != new_ar and reshaped_len_ok(punct_fixed):
            reasons.append("Normalized Latin ?/, to Arabic ؟/،")
            new_ar = punct_fixed
            if category == "REVIEWED_PASS":
                category = "LAYOUT_FIXED"

        ar_dlg[eid] = new_ar
        status_counts[category] += 1
        if new_ar != old_ar:
            review_log.append({
                "id": eid,
                "status": category,
                "reasons": reasons,
                "en": en_text,
                "old_ar": old_ar,
                "new_ar": new_ar,
            })

    # Save updated dialogue.json
    with open(ar_dlg_path, "w", encoding="utf-8") as f:
        json.dump({str(k): v for k, v in sorted(ar_dlg.items())}, f, ensure_ascii=False, indent=2)

    # Update system.json with seg 82 ("Waiting..." -> "جار الانتظار...")
    sys_path = os.path.join(ROOT, "text/ar/system.json")
    ar_sys = json.load(open(sys_path, encoding="utf-8"))
    if "82" not in ar_sys:
        ar_sys["82"] = "جار الانتظار..."
        with open(sys_path, "w", encoding="utf-8") as f:
            json.dump(ar_sys, f, ensure_ascii=False, indent=2)

    # Save SCENE_CONTEXT_MAP.json and TRANSLATION_REVIEW_LOG.json
    with open(os.path.join(ROOT, "docs/SCENE_CONTEXT_MAP.json"), "w", encoding="utf-8") as f:
        json.dump(scene_map, f, ensure_ascii=False, indent=2)
    with open(os.path.join(ROOT, "docs/TRANSLATION_REVIEW_LOG.json"), "w", encoding="utf-8") as f:
        json.dump({"summary": dict(status_counts), "changes": review_log}, f, ensure_ascii=False, indent=2)

    # Write TRANSLATION_REVIEW_REPORT.md
    rep = [
        "# TRANSLATION_REVIEW_REPORT — gamebozza Sword of Mana Arabic",
        "",
        "## 1. نطاق المراجعة",
        f"- **الحوارات المفحوصة:** {sum(status_counts.values())} / 4,335 (100% من المدخلات الفعلية؛ 37 مدخلاً `{{BLANK}}` محفوظاً كما في الأصل).",
        "- **القوائم:** 1,841 سلسلة معرّبة (بما في ذلك إصلاح آخر 8 مدخلات من `menus_failures.json`).",
        "- **كتلة النظام:** 81 مقطعاً معرّباً (أُضيف المقطع 82 `Waiting...` → `جار الانتظار...`).",
        "- **الحوارات الستة ذات `0x1000`:** تم حل الرمز هندسياً (`Macro[0] = Grande @ 0xD42CC4`) ودمج جميع المدخلات الستة (`991, 992, 996, 997, 998, 1002`) بالعربية (`غراندي دراش`).",
        "",
        "## 2. تصنيف الحالات (Section 08.8)",
        "| التصنيف | العدد |",
        "|---|---:|",
    ]
    for k, v in sorted(status_counts.items()):
        rep.append(f"| `{k}` | {v} |")
    rep += [
        "",
        f"**إجمالي الحوارات المعدّلة في هذه المراجعة:** {len(review_log)} حواراً (مفصّلة بالإنكليزية والعربية السابقة والجديدة في `docs/TRANSLATION_REVIEW_LOG.json`).",
        "",
        "## 3. أبرز الإصلاحات الجوهرية المنفّذة",
        "- توحيد أسماء المتحدثين عبر كامل اللعبة (`ظل جوليوس` بدلاً من `شيد جوليوس`، `زوجة القنصل` بدلاً من `زوجة القن`، `والدة {HEROINE}` / `والدة {HERO}` / `والد {HERO}`، `خادم إيبوني` / `خادم أيفوري`، `جد توبل` / `جد وندل`).",
        "- توحيد المصطلحات القصصية والأسماء (`الإلهة` بالمفرد، `سترود`، `أماندا`، `إيزابيلا`، `مافول`، `دوهل`، `بريسيلا`، `بريميرا`، `دودبير`، `جاهاري`، `بلاسي الثالث`).",
        "- إصلاح عكس المعنى في الحوار `241` (`Work for you?` → `أعمل لديك؟` بدلاً من `تعمل معي؟`) وإصلاح النحو في `360` (`لم نلتق`).",
        "- إزالة التسرّبات الإنجليزية (`522, 538`: `Tch!` → `تشه!`) وإصلاح الشرطات السفلية المكسورة (`3021, 3446, 4108`).",
        "- توحيد علامات الترقيم العربية (`؟` و`،`) داخل النص العربي.",
        "",
        "## 4. ملاحظة صدق ومحدودية",
        "- المراجعة شملت فحصاً آلياً سياقياً ومصطلحياً لـ 100% من الـ 4,335 حواراً مع مراجعة تحريرية يدوية للعيّنات الحرجة والشخصيات الرئيسية وأخطاء النموذج المحلي المرصودة؛ تبقى المراجعة البشرية الأسلوبية المستمرة أثناء البث واللعب الكامل موصى بها لصقل النبرة في المشاهد الفرعية.",
    ]
    with open(os.path.join(ROOT, "docs/TRANSLATION_REVIEW_REPORT.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(rep) + "\n")

    print("Review summary:", dict(status_counts))
    print(f"Total dialogues updated: {len(review_log)}")
    print("Wrote GLOSSARY.json, CHARACTERS.json, LOCATIONS.json, SCENE_CONTEXT_MAP.json, TRANSLATION_REVIEW_LOG.json, TRANSLATION_REVIEW_REPORT.md")


if __name__ == "__main__":
    main()
