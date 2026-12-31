#!/usr/bin/env python3
"""Write beta Fluent files for the remaining site languages."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EN = (ROOT / "locales" / "en.ftl").read_text(encoding="utf-8")

# Machine-translated UI strings, marked beta by filename convention in docs.
TRANSLATIONS = {
    "be": {
        "mode-simple": "Просты",
        "mode-expert": "Эксперт",
        "look-native": "Натыўны",
        "look-compact": "Кампактны",
        "look-contrast": "Кантрасны",
        "settings": "Налады",
        "language": "Мова",
        "search": "Пошук",
        "favorites": "Абранае",
        "preview-title": "Што зменіцца",
        "first-run-title": "Выбар інтэрфейсу",
    },
    "uk": {
        "mode-simple": "Простий",
        "mode-expert": "Експерт",
        "look-native": "Нативний",
        "look-compact": "Компактний",
        "look-contrast": "Контрастний",
        "settings": "Налаштування",
        "language": "Мова",
        "search": "Пошук",
        "favorites": "Обране",
        "preview-title": "Що зміниться",
        "first-run-title": "Вибір інтерфейсу",
    },
    "ka": {
        "mode-simple": "მარტივი",
        "mode-expert": "ექსპერტი",
        "look-native": "ნატიური",
        "look-compact": "კომპაქტური",
        "look-contrast": "კონტრასტული",
        "settings": "პარამეტრები",
        "language": "ენა",
        "search": "ძიება",
        "favorites": "რჩეულები",
        "preview-title": "რა შეიცვლება",
        "first-run-title": "ინტერფეისის არჩევა",
    },
    "kk": {
        "mode-simple": "Қарапайым",
        "mode-expert": "Сарапшы",
        "look-native": "Төл",
        "look-compact": "Ықшам",
        "look-contrast": "Контраст",
        "settings": "Баптаулар",
        "language": "Тіл",
        "search": "Іздеу",
        "favorites": "Таңдаулы",
        "preview-title": "Не өзгереді",
        "first-run-title": "Интерфейсті таңдау",
    },
    "lt": {
        "mode-simple": "Paprastas",
        "mode-expert": "Ekspertas",
        "look-native": "Savas",
        "look-compact": "Kompaktiškas",
        "look-contrast": "Kontrastingas",
        "settings": "Nustatymai",
        "language": "Kalba",
        "search": "Paieška",
        "favorites": "Mėgstami",
        "preview-title": "Kas pasikeis",
        "first-run-title": "Sąsajos pasirinkimas",
    },
    "et": {
        "mode-simple": "Lihtne",
        "mode-expert": "Ekspert",
        "look-native": "Loomulik",
        "look-compact": "Kompaktne",
        "look-contrast": "Kontrastne",
        "settings": "Seaded",
        "language": "Keel",
        "search": "Otsi",
        "favorites": "Lemmikud",
        "preview-title": "Mis muutub",
        "first-run-title": "Liidese valik",
    },
    "pl": {
        "mode-simple": "Prosty",
        "mode-expert": "Ekspert",
        "look-native": "Natywny",
        "look-compact": "Kompaktowy",
        "look-contrast": "Kontrastowy",
        "settings": "Ustawienia",
        "language": "Język",
        "search": "Szukaj",
        "favorites": "Ulubione",
        "preview-title": "Co się zmieni",
        "first-run-title": "Wybór interfejsu",
    },
    "mn": {
        "mode-simple": "Энгийн",
        "mode-expert": "Мэргэжилтэн",
        "look-native": "Уугуул",
        "look-compact": "Авсаархан",
        "look-contrast": "Тодосгол",
        "settings": "Тохиргоо",
        "language": "Хэл",
        "search": "Хайлт",
        "favorites": "Дуртай",
        "preview-title": "Юу өөрчлөгдөх вэ",
        "first-run-title": "Интерфейс сонгох",
    },
    "zh-Hans": {
        "mode-simple": "简单",
        "mode-expert": "专家",
        "look-native": "原生",
        "look-compact": "紧凑",
        "look-contrast": "高对比度",
        "settings": "设置",
        "language": "语言",
        "search": "搜索",
        "favorites": "收藏",
        "preview-title": "将更改的内容",
        "first-run-title": "选择界面",
    },
}


def main() -> None:
    for lang, mapping in TRANSLATIONS.items():
        lines = [f"# beta machine translation for {lang}"]
        for line in EN.splitlines():
            if "=" not in line or line.startswith("#"):
                lines.append(line)
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            lines.append(f"{key} = {mapping.get(key, value.strip())}")
        (ROOT / "locales" / f"{lang}.ftl").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
