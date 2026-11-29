"""Дані для веб-тренажера (web/data/*) і спільні тест-вектори Python <-> JS.

    python scripts/build_web_data.py          # перезаписує web/data/ і web/tests/vectors.json

Усе береться з тих самих файлів, що й у десктопі: розкладка «Звичайної»
(start_layout у geometry.json), цитати config/quotes_uk.json, частоти літер і
біграм config/statistic.json. Запускати після зміни будь-якого з них.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.main_config import geometry_config          # noqa: E402
from config.paths import CONFIG_DIR                      # noqa: E402
from core import export, layout_codec as codec, trainer  # noqa: E402

GEOMETRY = "generic_105_alpha"
DEFAULT_NAME = "Звичайна A"
WEB = ROOT / "web"


def _dump(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def default_payload() -> dict:
    geometry = geometry_config(GEOMETRY)
    chars = export.load_chars(CONFIG_DIR / geometry["start_layout"])
    return codec.make_payload(chars, geometry, DEFAULT_NAME)


def corpus() -> dict:
    stats = json.loads((CONFIG_DIR / "statistic.json").read_text(encoding="utf-8"))
    keep = set(trainer.ALPHABET) | set(trainer.WORD_PUNCT)
    uni = {k: v for k, v in stats["unigrams"].items() if k in keep}
    # біграми для псевдослів: літера+літера і пробіл+літера (початок слова)
    letters = set(trainer.ALPHABET)
    bi = {k: v for k, v in stats["bigrams"].items()
          if len(k) == 2 and k[1] in letters and (k[0] in letters or k[0] == " ")}
    return {"unigrams": uni, "bigrams": bi}


def quotes() -> list[dict]:
    return [{"author": q["author"], "work": q["work"], "text": q["text"], "source": q.get("source", "")}
            for q in trainer.load_quotes()]


BAD = {   # код -> чому поганий (для тестів обох кодеків)
    "": "порожній",
    "!!!": "не base64url",
    "e30": "{} без полів",
    "bnVsbA": "null",
    "W10": "масив",
}


def _code(obj) -> str:
    import base64
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def vectors(payload: dict, all_quotes: list[dict]) -> dict:
    good = [payload, {**{k: v for k, v in payload.items() if k != "g"}, "n": "Без AltGr"},
            {**payload, "n": "Назва з пробілом і ' апострофом"}]
    base = payload["b"]
    bad_objs = {
        "v2": {**payload, "v": 2},
        "v як рядок": {**payload, "v": "1"},
        "36 клавіш": {**payload, "b": base + ["x"]},
        "34 клавіші": {**payload, "b": base[:-1]},
        "дубль": {**payload, "b": [base[1]] + base[1:]},
        "два символи": {**payload, "b": ["аб"] + base[1:]},
        "порожня клавіша": {**payload, "b": [""] + base[1:]},
        "script у клавіші": {**payload, "b": ["<script>"] + base[1:]},
        "script у назві": {**payload, "n": "<script>alert(1)</script>"},
        "bidi у назві": {**payload, "n": "abc‮def"},
        "bidi на клавіші": {**payload, "b": ["‮"] + base[1:]},
        "zero-width": {**payload, "b": ["​"] + base[1:]},
        "перенос рядка": {**payload, "n": "a\nb"},
        "довга назва": {**payload, "n": "я" * 33},
        "порожня назва": {**payload, "n": ""},
        "зайве поле": {**payload, "x": 1},
        "AltGr на чужу літеру": {**payload, "g": {"ы": "ї"}},
        "AltGr не рядок": {**payload, "g": {base[0]: 5}},
        "b не масив": {**payload, "b": "".join(base)},
        "пробіл на клавіші": {**payload, "b": [" "] + base[1:]},
    }
    bad = [{"why": why, "code": code} for code, why in BAD.items()]
    bad += [{"why": why, "code": _code(obj)} for why, obj in bad_objs.items()]
    bad.append({"why": "задовгий", "code": "A" * (codec.MAX_CODE + 1)})
    for item in bad:
        try:
            codec.decode(item["code"])
        except codec.CodecError:
            continue
        raise SystemExit(f"поганий вектор пройшов у Python: {item['why']}")
    geometry = geometry_config(GEOMETRY)
    chars = {p["id"]: payload["b"][codec.KEYS.index(p["key"])] for p in geometry["positions"] if p.get("key")}
    samples = all_quotes[::7] + [{"text": t} for t in (
        "Ой, не даром — «сумління»… обзиваєсь! 'Тест' п’ять, сім’я; (дужки ) і 2024 рік ‑ так.",
        "  ''апостроф на краю' і сам ' — і „лапки“ та ‘одинарні’  ",
        "Latin words mixed з українськими! ?  . , ;",
    )]
    texts = [{"text": q["text"], "out": {f"{int(c)}{int(p)}": trainer.quote_text(q, c, p)
                                         for c in (False, True) for p in (False, True)}}
             for q in samples]
    return {
        "keys": codec.KEYS,
        "good": [{"payload": p, "code": codec.encode(p)} for p in good],
        "bad": bad,
        "keymap": export.keymap(chars, {**geometry, "altgr": payload.get("g", {})}),
        "texts": texts,
        "words_top": trainer.quote_words(all_quotes).most_common(30),
    }


def main() -> int:
    payload = default_payload()
    all_quotes = quotes()
    _dump(WEB / "data" / "default_layout.json", payload)
    _dump(WEB / "data" / "quotes.json", all_quotes)
    _dump(WEB / "data" / "corpus.json", corpus())
    _dump(WEB / "tests" / "vectors.json", vectors(payload, all_quotes))
    code = codec.encode(payload)
    print(f"default: {len(code)} знаків коду, URL {len(codec.trainer_url(code))}")
    print(f"quotes: {len(all_quotes)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
