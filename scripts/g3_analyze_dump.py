#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G3 dump analysis: line budgets, menu table profiles, proper-name census."""
import json
import os
import re
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "text", "source-en")
TOKEN_RE = re.compile(r"\{[^{}]*\}")
JP_RE = re.compile(r"[\u3040-\u30FF\u4E00-\u9FFF]")


def visible_len(s):
    return len(TOKEN_RE.sub("", s))


def main():
    dlg = json.load(open(os.path.join(SRC, "dialogo.json"), encoding="utf-8"))
    menus = json.load(open(os.path.join(SRC, "textos_menu.json"), encoding="utf-8"))
    syst = json.load(open(os.path.join(SRC, "sistema.json"), encoding="utf-8"))

    line_lens = []
    speakers = Counter()
    for e in dlg:
        for ln in e["texto"].split("\n"):
            line_lens.append(visible_len(ln))
        first = e["texto"].split("\n")[0]
        m = re.match(r"^(.{1,30}):$", first)
        if m and "{HERO" not in first:
            speakers[m.group(1)] += 1
    line_lens.sort()
    print(f"dialogue lines: n={len(line_lens)} max={line_lens[-1]} p95={line_lens[int(len(line_lens)*0.95)]} "
          f"p50={line_lens[len(line_lens)//2]}")
    print("line length histogram (chars -> count) top:", Counter(line_lens).most_common(8))
    print(f"entries with CHOICE: {sum(1 for e in dlg if '{CHOICE}' in e['texto'])}")
    print("\ntop speakers:")
    for name, cnt in speakers.most_common(25):
        print(f"  {name}: {cnt}")

    print("\nmenu tables (idx: total, jp_like, maxlen, sample):")
    for i, table in enumerate(menus):
        jp = sum(1 for s in table if JP_RE.search(s))
        nonempty = [s for s in table if s.strip()]
        mx = max((visible_len(s) for s in table), default=0)
        sample = " | ".join(s.replace("\n", "/")[:28] for s in nonempty[:4])
        print(f"  {i:2d}: n={len(table):3d} jp={jp:3d} maxlen={mx:2d}  {sample}")

    print("\nproper-ish names (capitalized mid-sentence, top 80):")
    words = Counter()
    for e in dlg:
        t = TOKEN_RE.sub(" ", e["texto"])
        for name in re.findall(r"[A-Z][a-zA-Z']+", t):
            if name not in ("I", "The", "A", "An"):
                words[name] += 1
    for table in menus:
        for s in table:
            for w in re.findall(r"([A-Z][a-zA-Z']+)", s):
                words[w] += 1
    for name, cnt in words.most_common(80):
        print(f"  {name}: {cnt}")

    print("\nsystem segments (idx len text):")
    for s in syst:
        print(f"  {s['index']:3d} len={s['chars']:2d} {s['text']!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
