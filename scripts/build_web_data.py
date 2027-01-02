"""Дані для веб-тренажера (web/data/*) і спільні тест-вектори Python <-> JS.

    python scripts/build_web_data.py          # перезаписує web/data/ і web/tests/vectors.json

Усе береться з тих самих файлів, що й у десктопі: розкладка «Звичайної»
(start_layout у geometry.json) і Corne, цитати config/quotes_uk.json, частоти літер і
біграм config/statistic.json. Запускати після зміни будь-якого з них.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.main_config import geometry_config, start_layout  # noqa: E402
from config.paths import CONFIG_DIR                      # noqa: E402
from core import export, layout_codec as codec, trainer  # noqa: E402

GEOMETRY = "generic_105_alpha"
DEFAULT_NAME = "Звичайна A"
CORNE = "corne_42"
CORNE_NAME = "Corne"
ISO = "generic_105_iso"
WEB = ROOT / "web"


def _dump(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def default_payload() -> dict:
    geometry = geometry_config(GEOMETRY)
    chars = export.load_chars(CONFIG_DIR / geometry["start_layout"])
    return codec.make_payload(chars, geometry, DEFAULT_NAME)


def corne_payload() -> dict:
    """Стартова розкладка Corne (як у GUI: start_layout, без нього — `default` позицій)."""
    chars = {k.position_id: k.char for k in start_layout(CORNE).keys}
    return codec.make_payload(chars, geometry_config(CORNE), CORNE_NAME, CORNE)


def iso_payload() -> dict:
    """Стартова розкладка ISO (k generic_105_iso, + LSGT) — лише для тест-векторів."""
    chars = {k.position_id: k.char for k in start_layout(ISO).keys}
    return codec.make_payload(chars, geometry_config(ISO), "ISO", ISO)


def corne_grid() -> tuple[list[dict], list[dict]]:
    """(клавіші з літерами в порядку CORNE_IDS, великі пальці role mod) — для звірки сітки на сайті."""
    positions = geometry_config(CORNE)["positions"]
    by_id = {p["id"]: p for p in positions}
    cell = lambda p: {"id": p["id"], "row": p["row"], "col": p["col"], "hand": p["hand"]}  # noqa: E731
    return ([cell(by_id[i]) for i in codec.CORNE_IDS],
            [cell(p) for p in positions if p.get("role") == "mod"])


def corpus() -> dict:
    stats = json.loads((CONFIG_DIR / "statistic.json").read_text(encoding="utf-8"))
    keep = set(trainer.ALPHABET) | set(trainer.WORD_PUNCT)
    uni = {k: v for k, v in stats["unigrams"].items() if k in keep}
    # біграми для псевдослів: літера+літера і пробіл+літера (початок слова)
    letters = set(trainer.ALPHABET)
    bi = {k: v for k, v in stats["bigrams"].items()
          if len(k) == 2 and k[1] in letters and (k[0] in letters or k[0] == " ")}
    return {"unigrams": uni, "bigrams": bi}


def fingers() -> dict:
    """{геометрія: {клавіша: [рука, палець 1..4, ряд]}} — для fingerOf у web/js/codec.js."""
    out = {}
    for name in (GEOMETRY, ISO, CORNE):
        out[name] = {}
        for p in geometry_config(name)["positions"]:
            if p.get("role") == "mod":
                continue
            key = p.get("key") or f"P{p['id']}"
            out[name][key] = [p["hand"], trainer._FINGER_NO[p["finger"].split("_", 1)[1]], p["row"]]
    return out


def alt_rolls(payload: dict, all_quotes: list[dict]) -> list[dict]:
    """«Чергування» / «Перекати» на рівні 0 і з усіма літерами — для обох типових розкладок."""
    stats = json.loads((CONFIG_DIR / "statistic.json").read_text(encoding="utf-8"))
    words = trainer.quote_words(all_quotes)
    out = []
    for p, name in ((payload, GEOMETRY), (corne_payload(), CORNE)):
        geometry = geometry_config(name)
        if name == CORNE:
            chars = {k.position_id: k.char for k in start_layout(CORNE).keys}
        else:
            chars = {q["id"]: p["b"][codec.KEYS.index(q["key"])] for q in geometry["positions"] if q.get("key")}
        geometry = {**geometry, "altgr": p.get("g", {})} if name == GEOMETRY else geometry
        fing = trainer.key_fingers(chars, geometry)
        order = trainer.make_order(chars, geometry, stats["unigrams"])
        for level in (0, trainer.level_count(order) - 1):
            allowed = trainer.letters_at(order, level)
            out.append({"k": name, "level": level,
                        "fingers": {c: list(f) for c, f in sorted(fing.items())},
                        "alternation": sorted(w for w, _ in trainer.alternation_words(words, fing, allowed)),
                        "rolls": [g for g, _ in trainer.roll_targets(stats["bigrams"], fing, allowed)]})
    return out


def fading() -> dict:
    """«Затінення» (core/trainer/fading.py): рядки -> записи літер після кожного, і правило всієї клавіатури."""
    from collections import Counter
    from types import SimpleNamespace
    places, order, need = {"о": 1, "а": 2, "н": 3}, ["о", "а", "н"], 40
    lines = [({"о": 9, "а": 8, "н": 2}, {}, 150, 45)] * 4       # добрі рядки: літери починають по одній
    lines += [({"о": 4, "а": 3}, {"о": 9}, 150, 45)] * 2        # помилки на «о»: проявляється
    lines += [({"о": 9, "а": 9, "н": 9}, {}, 900, 20)] * 3      # повільно: «а» втрачено
    lines += [({"о": 20, "а": 20, "н": 20}, {}, 120, 60)] * 6
    letters, steps = {}, []
    for hits, misses, ms, wpm in lines:
        session = SimpleNamespace(hits=Counter(hits), misses=Counter(misses), timed=Counter(hits),
                                  time_ms=Counter({c: n * ms for c, n in hits.items()}))
        trainer.learn(letters, session, places)
        trainer.advance(letters, set(hits), order, places, wpm, need)
        steps.append({"hits": hits, "misses": misses, "ms": ms, "wpm": wpm,
                      "letters": {c: {**r, "key": str(r["key"])} for c, r in letters.items()}})
    board = [[(200, 97, 45)] * 2, [(200, 97, 45)] * 3, [(200, 94, 45), (200, 97, 45), (200, 97, 45)],
             [(200, 97, 39), (200, 97, 45), (200, 97, 45)], [(150, 97, 45), (200, 97, 45), (200, 97, 45)],
             [(10, 50, 5), (190, 96, 41), (200, 97, 45), (210, 99, 47)]]
    return {"need": need, "places": {c: str(p) for c, p in places.items()}, "order": order, "lines": steps,
            "board": [{"lines": b, "up": trainer.board_step_up(b, need)} for b in board]}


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
    corne = corne_payload()
    cb = corne["b"]
    good = [payload, {**{k: v for k, v in payload.items() if k != "g"}, "n": "Без AltGr"},
            {**payload, "n": "Назва з пробілом і ' апострофом"},
            corne, {**corne, "n": "Corne з AltGr", "g": {cb[0]: "ґ"}}, iso_payload()]
    base = payload["b"]
    no_k = {k: v for k, v in corne.items() if k != "k"}
    corne_bad = {
        "k невідомий": {**corne, "k": "ergodox"},
        "k не рядок": {**corne, "k": 42},
        "k null": {**corne, "k": None},
        "k масив": {**corne, "k": ["corne_42"]},
        "Corne 33 клавіші": {**corne, "b": cb[:-1]},
        "Corne 35 клавіш": {**corne, "b": cb + ["ї" if "ї" not in cb else "ґ"]},
        "звичайна з k corne_42": {**payload, "k": CORNE},
        "Corne без k (34 клавіші)": no_k,
        "Corne дубль": {**corne, "b": [cb[1]] + cb[1:]},
        "Corne порожня клавіша": {**corne, "b": [""] + cb[1:]},
        "k звичайної явно": {**payload, "k": "generic_105_alpha"},
        "ISO 35 клавіш": {**payload, "k": ISO},
        "ISO без k (36 клавіш)": {k: v for k, v in iso_payload().items() if k != "k"},
    }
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
    bad += [{"why": why, "code": _code(obj)} for why, obj in {**bad_objs, **corne_bad}.items()]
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
    stats_good = [codec.stats_payload({"а": {"hits": 120, "misses": 7, "ms": 21000, "timed": 95},
                                       "ї": {"hits": 3, "misses": 2, "ms": 900.4, "timed": 2},
                                       ",": {"hits": 9, "misses": 0, "ms": 0, "timed": 0}},
                                      "0a1b2c3d", "Комп'ютер"),
                  codec.stats_payload({}, "ffffffff", "Телефон")]
    sp = stats_good[0]
    stats_bad_objs = {
        "не той тип": {**sp, "t": "x"},
        "без пристрою": {k: v for k, v in sp.items() if k != "d"},
        "пристрій не hex": {**sp, "d": "zzzzzzzz"},
        "чужа літера": {**sp, "s": {"q": [1, 0, 0, 0]}},
        "від'ємне": {**sp, "s": {"а": [-1, 0, 0, 0]}},
        "дробове": {**sp, "s": {"а": [1.5, 0, 0, 0]}},
        "3 числа": {**sp, "s": {"а": [1, 0, 0]}},
        "bool": {**sp, "s": {"а": [True, 0, 0, 0]}},
        "завелике": {**sp, "s": {"а": [10 ** 10, 0, 0, 0]}},
        "script у назві": {**sp, "n": "<img src=x>"},
        "v2": {**sp, "v": 2},
        "зайве поле": {**sp, "x": 1},
    }
    stats_bad = [{"why": why, "code": _code(obj)} for why, obj in stats_bad_objs.items()]
    stats_bad.append({"why": "розкладка замість статистики", "code": codec.encode(payload)})
    for item in stats_bad:
        try:
            codec.decode_stats(item["code"])
        except codec.CodecError:
            continue
        raise SystemExit(f"поганий вектор статистики пройшов у Python: {item['why']}")
    grid, thumbs = corne_grid()
    return {
        "fingers": fingers(),
        "alt_rolls": alt_rolls(payload, all_quotes),
        "fading": fading(),
        "stats_good": [{"payload": p, "code": codec.encode_stats(p)} for p in stats_good],
        "stats_bad": stats_bad,
        "keys": codec.KEYS,
        "iso_keys": codec.ISO_KEYS,
        "corne_ids": codec.CORNE_IDS,
        "corne_grid": grid,
        "corne_thumbs": thumbs,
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
    _dump(WEB / "data" / "default_corne.json", corne_payload())   # «Стандартна Corne» на сайті
    _dump(WEB / "data" / "quotes.json", all_quotes)
    _dump(WEB / "data" / "corpus.json", corpus())
    _dump(WEB / "tests" / "vectors.json", vectors(payload, all_quotes))
    code = codec.encode(payload)
    print(f"default: {len(code)} знаків коду, URL {len(codec.trainer_url(code))}")
    print(f"quotes: {len(all_quotes)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
