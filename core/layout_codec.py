"""Розкладка -> код для веб-тренажера (web/) і назад. Формат v1 — docs/WEB_TRAINER.md.

Код — base64url (без =) від компактного JSON:
    {"v":1,"n":"назва","b":[35 символів у порядку KEYS],"g":{"о":"'",...}}
b — символ без модифікатора на кожній фізичній клавіші звичайної клавіатури,
g — AltGr-символи (як `altgr` у geometry.json). Shift і Shift+AltGr не
передаються: їх виводять ті самі правила, що й експорт в ОС (core/export.py),
тож URL коротший, а сайт і десктоп не розходяться. Посилання —
`<база>#L=<код>`: фрагмент після # браузер не шле на сервер.

    python -m core.layout_codec LAYOUT.json [--name ...] [--base URL]   # друкує посилання

Тест-вектори для обох реалізацій (Python і web/js/codec.js) —
web/tests/vectors.json (scripts/build_web_data.py).
"""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import sys
import unicodedata

VERSION = 1
# Фізичні клавіші звичайної клавіатури (xkb), порядок заморожений для v1
KEYS = ([f"AD{i:02d}" for i in range(1, 13)] + [f"AC{i:02d}" for i in range(1, 12)]
        + [f"AB{i:02d}" for i in range(1, 11)] + ["BKSL", "TLDE"])
MAX_CODE = 2048          # довжина коду (і фрагмента) — більше не декодуємо
MAX_NAME = 32
MAX_ALTGR = 12
DEFAULT_NAME = "Моя розкладка"
# де живе веб-тренажер (GitHub Pages цього репо); одне місце на весь десктоп
TRAINER_URL = "https://paultzade-byte.github.io/layout_dev_project/"

NAME_EXTRA = " '’ʼ._()+-"    # у назві, крім літер і цифр (білий список: без < > & " ` і керівних)
_BAD_CATEGORIES = {"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp", "Zs", "Mn", "Me", "Mc"}


class CodecError(ValueError):
    """Код не розкладка: текст помилки — для людини."""


def _is_symbol(ch) -> bool:
    """Рівно один видимий символ (не керівний, не bidi / zero-width, не пробіл, не комбінований)."""
    return isinstance(ch, str) and len(ch) == 1 and unicodedata.category(ch) not in _BAD_CATEGORIES


def _check_name(name) -> str:
    if not isinstance(name, str) or not 1 <= len(name) <= MAX_NAME:
        raise CodecError(f"назва — від 1 до {MAX_NAME} знаків")
    if not all(unicodedata.category(c)[0] in "LN" or c in NAME_EXTRA for c in name) or name != name.strip():
        raise CodecError("у назві лише літери, цифри, пробіл і ' . _ ( ) + -")
    return name


def validate(data) -> dict:
    """Перевіряє розібраний JSON коду; повертає його ж або кидає CodecError."""
    if not isinstance(data, dict) or set(data) - {"v", "n", "b", "g"}:
        raise CodecError("це не код розкладки")
    if data.get("v") != VERSION or type(data.get("v")) is not int:
        raise CodecError("код іншої версії — онови тренажер або десктоп")
    _check_name(data.get("n"))
    base = data.get("b")
    if not isinstance(base, list) or len(base) != len(KEYS):
        raise CodecError(f"має бути рівно {len(KEYS)} клавіш")
    if not all(_is_symbol(ch) for ch in base):
        raise CodecError("на клавіші має бути рівно один видимий символ")
    if len(set(base)) != len(base):
        raise CodecError("той самий символ на двох клавішах")
    altgr = data.get("g", {})
    if not isinstance(altgr, dict) or len(altgr) > MAX_ALTGR:
        raise CodecError("биті AltGr-символи")
    for key, value in altgr.items():
        if key not in base or not _is_symbol(value):
            raise CodecError("биті AltGr-символи")
    return data


def make_payload(chars: dict[int, str], geometry: dict, name: str = DEFAULT_NAME) -> dict:
    """{position_id: символ} + геометрія з полями key (generic_105_alpha) -> payload."""
    by_key = {p["key"]: chars.get(p["id"]) for p in geometry["positions"] if p.get("key")}
    missing = [k for k in KEYS if not by_key.get(k)]
    if missing:
        raise CodecError(f"геометрія без клавіш {missing[:3]} — код лише для звичайної клавіатури")
    base = [by_key[k] for k in KEYS]
    altgr = {ch: v for ch, v in geometry.get("altgr", {}).items() if ch in base}
    payload = {"v": VERSION, "n": name, "b": base}
    if altgr:
        payload["g"] = altgr
    return validate(payload)


def encode(payload: dict) -> str:
    raw = json.dumps(validate(payload), ensure_ascii=False, separators=(",", ":"))
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii").rstrip("=")


def decode(code: str) -> dict:
    if not isinstance(code, str) or not code or len(code) > MAX_CODE:
        raise CodecError("код порожній або задовгий")
    if not all(c.isascii() and (c.isalnum() or c in "-_") for c in code):
        raise CodecError("у коді зайві символи")
    try:
        raw = base64.urlsafe_b64decode(code + "=" * (-len(code) % 4))
        data = json.loads(raw.decode("utf-8"))
    except (binascii.Error, UnicodeDecodeError, ValueError) as error:
        raise CodecError("код пошкоджений") from error
    return validate(data)


def trainer_url(code: str, base: str = TRAINER_URL) -> str:
    return f"{base}#L={code}"


def main(argv=None) -> int:
    from config.main_config import geometry_config
    from core.export import load_chars

    parser = argparse.ArgumentParser(description="Посилання на веб-тренажер з розкладкою")
    parser.add_argument("layout", help="JSON розкладки (формат «Зберегти»)")
    parser.add_argument("--geometry", default="generic_105_alpha")
    parser.add_argument("--name", default=DEFAULT_NAME)
    parser.add_argument("--base", default=TRAINER_URL, help="адреса тренажера (локально: http://localhost:8000/)")
    args = parser.parse_args(argv)
    try:
        payload = make_payload(load_chars(args.layout), geometry_config(args.geometry), args.name)
    except ValueError as error:
        print(f"Помилка: {error}", file=sys.stderr)
        return 1
    print(trainer_url(encode(payload), args.base))
    return 0


if __name__ == "__main__":
    sys.exit(main())
