![Sword of Mana Arabic Banner](screenshots/repo_banner.png)

# Sword of Mana — التعريب العربي الكامل (GBA)

[![Download BPS Patch v1.0.0](https://img.shields.io/badge/Download-BPS_Patch_v1.0.0-15803d?style=for-the-badge)](https://github.com/gn754061-design/sword-of-mana-arabic/releases/download/v1.0.0/Sword_of_Mana_Arabic_gamebozza_v1.0.0.bps)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue?style=for-the-badge)](LICENSE)
[![Font: SIL OFL 1.1](https://img.shields.io/badge/Font-Rooyin_OFL_1.1-green?style=for-the-badge)](fonts/Rooyin-OFL.txt)

مشروع تعريب عربي احترافي متكامل لنسخة **Game Boy Advance** من لعبة **Sword of Mana (USA, Australia — AVSE)** مقدم من **gamebozza**، بأسلوب عربي بسيط وطبيعي (Humanized)، مع خط عربي مصمم بدقة بنظام العرض المتغير (**VWF**) وإطارات حوار متوازنة وتعريب كامل للقوائم وشرائح البداية والمقدمة المتحركة.

> **تحميل الباتش مباشرة (`v1.0.0`):** [Sword_of_Mana_Arabic_gamebozza_v1.0.0.bps](https://github.com/gn754061-design/sword-of-mana-arabic/releases/download/v1.0.0/Sword_of_Mana_Arabic_gamebozza_v1.0.0.bps) (متوفر أيضاً داخل المستودع في [`patch/Sword_of_Mana_Arabic_gamebozza_v1.0.0.bps`](patch/Sword_of_Mana_Arabic_gamebozza_v1.0.0.bps)).

---

## لقطات من المحاكي (mGBA Visual QA)

| شاشة العنوان (`v1.0.0`) | القائمة الرئيسية (`لعبة جديدة / متابعة`) |
|---|---|
| ![Title Screen](screenshots/01_title_ar.png) | ![Main Menu](screenshots/02_new_game_ar.png) |

| اختيار الشخصية | شرائح القصة الافتتاحية (16px Aligned) |
|---|---|
| ![Character Select](screenshots/03_char_select_ar.png) | ![Intro Cutscene](screenshots/04_intro_slide_ar.png) |

---

## أبرز المميزات (Technical & Editorial Highlights)

- **تعريب كامل 100% لجميع النصوص:**
  - **4,335 / 4,335 حواراً فعلياً** (مع الحفاظ على 37 مدخلاً فارغاً `{BLANK}` ودمج الحوارات الـ6 ذات رمز التحكم الخفي `0x1000`).
  - **2,380 سلسلة قائمة** + **81 مقطعاً نظامياً** (`delta = 0`).
  - مراجعة سياقية وأنسنة شاملة عبر **18 دفعة** (**3,161 حواراً مُؤنسناً** بأسلوب gamebozza السلس، توحيد تام للمصطلحات، و`0` أخطاء في رموز التحكم).
- **خط Golden Sun Rooyin 10px + نظام VWF الأصلي:**
  - **132 غليفاً عربياً** (`0x010C..0x018F` عند `0x08D58A64`) متصلة بدقة على نظام VWF الأصلي عند `0x08D65B64`، مع هامش `1px` للحواف غير المتصلة ومسافة `5px` وصفر قص.
- **إطارات حوار متوازنة (`VWF Reflow`):**
  - إعادة توزيع **2,829 حواراً** بقياس VWF الدقيق ليرتفع وسيط عرض السطر من `69px` إلى **`99px`** (الحد الأقصى للنثر `133px`، صفر تجاوز للإطار).
- **تعريب 33 أصلاً رسومياً:**
  - `15` عنصر عنوان وقائمة (`0xE86FE0`) + `11` شاشة شرائح بداية (`0xE93138..0xEBA9F4` بمحاذاة شرائح `16px`) + `7` شاشات مقدمة متحركة (`0xEBEB50` مع البلاطة `0` شفافة).
- **فصل تام بين `RELEASE` و`DEV`:** نسخة النشر نظيفة تماماً من أدوات التطوير، مع اجتياز 100% لاختبارات الانحدار (`scripts/test_text_engine.py`).

---

## طريقة تطبيق الباتش (Patching Guide)

> **تنبيه:** لا يحتوي هذا المستودع على أي ملفات ROM محمية بحقوق النشر.

1. وفّر نسخة نظيفة من الروم الأصلي:
   - **الاسم:** `Sword of Mana (USA, Australia).gba` (`AVSE`)
   - **الحجم:** `16,777,216` بايت (16 MB)
   - **CRC32:** `7f1eac75`
   - **SHA1:** `a7ff0b4482c7c3b19467af37c3e277321cd9f1cd`
   - **SHA256:** `767d6139a8d5a9c79514384e77b6c651d31dc86036c6fee05b9ae64697c251b7`
2. طبّق الباتش [`Sword_of_Mana_Arabic_gamebozza_v1.0.0.bps`](patch/Sword_of_Mana_Arabic_gamebozza_v1.0.0.bps) باستخدام **Floating IPS (Flips)** أو **RomPatcher.js**.
3. بصمة الروم الناتج (`v1.0.0`):
   - **SHA256:** `5911a6c21df217016a4826779622dca0fe0b290c540ccec1f8017affa5e97a5c`
   - **CRC32:** `dd26044c`

---

## ملاحظات واستثناءات معتمدة

- **لوحة إدخال أسماء الشخصيات (`0xE7BB62`):** تبقى باللغة الإنجليزية عن قصد حفاظاً على توافق ملفات الحفظ واستقرار المحرك، مع تعريب تعليماتها وأزرارها وضمان ظهور الاسم الإنجليزي سليماً غير معكوس داخل الحوارات العربية.
- **التوافق والاختبار:** تم التحقق على محاكي **mGBA**، ولم يُختبر الإصدار فعلياً على جهاز GBA أصلي بعد. راجع [`docs/KNOWN_ISSUES.md`](docs/KNOWN_ISSUES.md) و[`docs/PROJECT_CLOSURE_REPORT.md`](docs/PROJECT_CLOSURE_REPORT.md) للتفاصيل الكاملة.

---

## الحقوق (Credits & Licenses)

- **Sword of Mana** © **Square Enix / Brownie Brown / Nintendo**. جميع الحقوق محفوظة لأصحابها الأصليين.
- **التعريب والهندسة:** **gamebozza** (الأدوات والنصوص والوثائق تحت رخصة [MIT](LICENSE)).
- **الخط العربي:** `RooyinFree-Regular.ttf` تحت رخصة [SIL OFL 1.1](fonts/Rooyin-OFL.txt).
