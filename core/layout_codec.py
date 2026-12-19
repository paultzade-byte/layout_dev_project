"""Розкладка -> код для веб-тренажера (web/) і назад. Формат v1 — docs/WEB_TRAINER.md.

Код — base64url (без =) від компактного JSON:
    {"v":1,"n":"назва","k":"corne_42","b":[символи у порядку клавіш],"g":{"о":"'",...}}
k — клавіатура (необов'язкове): без k — звичайна, b — 35 символів у порядку KEYS
(старі коди не змінились); "generic_105_iso" — звичайна ISO, b — 36: KEYS + LSGT (102-га клавіша
між лівим Shift і Z); "corne_42" — Corne, b — 34 символи в порядку CORNE_IDS
(id позицій geometry.json без role "mod"). Інші k — помилка.
b — символ без модифікатора на кожній клавіші,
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
# Corne 42 (geometry.json layouts.corne_42): позиції з літерами (не role "mod"), за зростанням id
CORNE_IDS = list(range(32)) + [38, 39]
ISO = "generic_105_iso"
ISO_KEYS = KEYS + ["LSGT"]
# k -> порядок клавіш у b (None — поля k нема, звичайна клавіатура)
KINDS = {None: KEYS, ISO: ISO_KEYS, "corne_42": CORNE_IDS}
FIELDS = ("v", "n", "k", "b", "g")      # дозволені поля і їх порядок у JSON при encode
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
    if not isinstance(data, dict) or set(data) - set(FIELDS):
        raise CodecError("це не код розкладки")
    if data.get("v") != VERSION or type(data.get("v")) is not int:
        raise CodecError("код іншої версії — онови тренажер або десктоп")
    _check_name(data.get("n"))
    kind = data.get("k")
    if "k" in data and (not isinstance(kind, str) or kind not in KINDS):
        raise CodecError("невідома клавіатура")
    order = KINDS[kind]
    base = data.get("b")
    if not isinstance(base, list) or len(base) != len(order):
        raise CodecError(f"має бути рівно {len(order)} клавіш")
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


def altgr_map(chars: dict[int, str], geometry: dict) -> dict[str, str]:
    """AltGr-символи розкладки {літера: символ}: `altgr` геометрії (прив'язані до літер, звичайна
    клавіатура) + `altgr_positions` (прив'язані до позиції, Corne: ґ на шарі CYR_S прошивки лежить
    на фіксованій клавіші, хоч яка літера там у CYR)."""
    out = dict(geometry.get("altgr", {}))
    for pid, value in geometry.get("altgr_positions", {}).items():
        ch = chars.get(int(pid))
        if ch:
            out[ch] = value
    return out


def make_payload(chars: dict[int, str], geometry: dict, name: str = DEFAULT_NAME,
                 geometry_name: str | None = None) -> dict:
    """{position_id: символ} + геометрія -> payload. geometry_name "corne_42" — код Corne (з k),
    інакше — звичайна клавіатура за полями key: з клавішею LSGT — ISO (k generic_105_iso), без — ANSI."""
    if geometry_name == "corne_42":
        base = [chars.get(i) for i in CORNE_IDS]
        if not all(base):
            raise CodecError("на Corne є порожні клавіші — код лише для повної розкладки")
        payload = {"v": VERSION, "n": name, "k": geometry_name, "b": base}
        altgr = {ch: v for ch, v in altgr_map(chars, geometry).items() if ch in base}
        if altgr:
            payload["g"] = altgr
        return validate(payload)
    by_key = {p["key"]: chars.get(p["id"]) for p in geometry["positions"] if p.get("key")}
    kind = ISO if "LSGT" in by_key else None     # за клавішами, не за назвою: LSGT не можна загубити
    missing = [k for k in KINDS[kind] if not by_key.get(k)]
    if missing:
        raise CodecError(f"геометрія без клавіш {missing[:3]} — код лише для звичайної клавіатури")
    base = [by_key[k] for k in KINDS[kind]]
    altgr = {ch: v for ch, v in altgr_map(chars, geometry).items() if ch in base}
    payload = {"v": VERSION, "n": name, **({"k": kind} if kind else {}), "b": base}
    if altgr:
        payload["g"] = altgr
    return validate(payload)


def encode(payload: dict) -> str:
    validate(payload)
    return _pack({k: payload[k] for k in FIELDS if k in payload})


def _unpack(code, limit: int):
    """base64url -> розібраний JSON (ще не перевірений)."""
    if not isinstance(code, str) or not code or len(code) > limit:
        raise CodecError("код порожній або задовгий")
    if not all(c.isascii() and (c.isalnum() or c in "-_") for c in code):
        raise CodecError("у коді зайві символи")
    try:
        raw = base64.urlsafe_b64decode(code + "=" * (-len(code) % 4))
        return json.loads(raw.decode("utf-8"))
    except (binascii.Error, UnicodeDecodeError, ValueError) as error:
        raise CodecError("код пошкоджений") from error


def _pack(data: dict) -> str:
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii").rstrip("=")


def decode(code: str) -> dict:
    return validate(_unpack(code, MAX_CODE))


# ----------------------------------------------------------------------
# Статистика по літерах тренажера: телефон <-> десктоп (копіювати / вставити, або в посиланні #...&S=)
# {"v":1,"t":"s","d":"<пристрій 8 hex>","n":"<підпис>","s":{"а":[hits,misses,ms,timed],...}}
# Кожен пристрій передає лише СВОЇ натискання; одержувач тримає їх окремо за `d` і при
# повторному імпорті замінює — тож ходіння туди-назад нічого не рахує двічі.
# ----------------------------------------------------------------------
STATS_CHARS = "абвгґдеєжзиіїйклмнопрстуфхцчшщьюя',."
MAX_STATS_CODE = 4096
MAX_COUNT = 10 ** 9


def _check_device(device) -> str:
    if not (isinstance(device, str) and len(device) == 8 and all(c in "0123456789abcdef" for c in device)):
        raise CodecError("биті дані пристрою")
    return device


def validate_stats(data) -> dict:
    if not isinstance(data, dict) or set(data) != {"v", "t", "d", "n", "s"} or data.get("t") != "s":
        raise CodecError("це не код статистики")
    if data["v"] != VERSION or type(data["v"]) is not int:
        raise CodecError("код іншої версії — онови тренажер або десктоп")
    _check_device(data["d"])
    _check_name(data["n"])
    stats = data["s"]
    if not isinstance(stats, dict) or len(stats) > len(STATS_CHARS):
        raise CodecError("биті лічильники")
    for ch, rec in stats.items():
        if ch not in STATS_CHARS or not isinstance(rec, list) or len(rec) != 4 or not all(
                type(v) is int and 0 <= v <= MAX_COUNT for v in rec):
            raise CodecError("биті лічильники")
    return data


def stats_payload(stats: dict, device: str, name: str) -> dict:
    """{літера: {hits, misses, ms, timed}} (як у core/trainer) -> payload; лише літери STATS_CHARS."""
    out = {}
    for ch in STATS_CHARS:
        rec = stats.get(ch)
        if isinstance(rec, dict):
            vals = [min(MAX_COUNT, max(0, int(round(rec.get(f, 0))))) for f in ("hits", "misses", "ms", "timed")]
            if any(vals):
                out[ch] = vals
    return validate_stats({"v": VERSION, "t": "s", "d": device, "n": name, "s": out})


def stats_records(payload: dict) -> dict:
    """payload -> {літера: {hits, misses, ms, timed}}."""
    return {ch: dict(zip(("hits", "misses", "ms", "timed"), rec)) for ch, rec in payload["s"].items()}


def encode_stats(payload: dict) -> str:
    validate_stats(payload)
    ordered = {**payload, "s": {ch: payload["s"][ch] for ch in STATS_CHARS if ch in payload["s"]}}
    return _pack({k: ordered[k] for k in ("v", "t", "d", "n", "s")})


def decode_stats(code: str) -> dict:
    return validate_stats(_unpack(code, MAX_STATS_CODE))


def parse_pasted(text: str) -> dict:
    """Вставлене людиною: код розкладки, код статистики або посилання з #L=…&S=… ->
    {"layout": payload | None, "stats": payload | None}; нічого не підійшло -> CodecError."""
    text = (text or "").strip()
    found = {"layout": None, "stats": None}
    if "#" in text:
        for part in text.split("#", 1)[1].split("&"):
            key, _, value = part.partition("=")
            if key == "L":
                found["layout"] = decode(value)
            elif key == "S":
                found["stats"] = decode_stats(value)
    else:
        data = _unpack(text, MAX_STATS_CODE)
        if isinstance(data, dict) and data.get("t") == "s":
            found["stats"] = validate_stats(data)
        else:
            found["layout"] = validate(data)
    if not found["layout"] and not found["stats"]:
        raise CodecError("у посиланні нема ні розкладки, ні статистики")
    return found


def trainer_url(code: str, base: str = TRAINER_URL, stats_code: str | None = None) -> str:
    return f"{base}#L={code}" + (f"&S={stats_code}" if stats_code else "")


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
        payload = make_payload(load_chars(args.layout), geometry_config(args.geometry), args.name,
                               args.geometry)
    except ValueError as error:
        print(f"Помилка: {error}", file=sys.stderr)
        return 1
    print(trainer_url(encode(payload), args.base))
    return 0


if __name__ == "__main__":
    sys.exit(main())
