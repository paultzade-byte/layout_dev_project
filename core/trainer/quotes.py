"""Тексти: цитати класики (config/quotes_uk.json), «Свій текст» уривками, пошук цитат."""

from __future__ import annotations

import json
import random
import re
from collections import Counter
from config.paths import CONFIG_DIR
from core.trainer.alphabet import ALPHABET, PUNCT, _APOSTROPHES, _PUNCT_MAP, normalize
from pathlib import Path


QUOTES_FILE = CONFIG_DIR / "quotes_uk.json"


# ----------------------------------------------------------------------
# Тексти
# ----------------------------------------------------------------------
def load_quotes(path: Path | str = QUOTES_FILE) -> list[dict]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    quotes = data.get("quotes") if isinstance(data, dict) else None
    if not isinstance(quotes, list):
        return []
    out = []
    for q in quotes:   # биті цитати (не dict, без тексту) — відкидаємо; author / work — рядки
        if isinstance(q, dict) and isinstance(q.get("text"), str) and q["text"].strip():
            out.append({**q, "author": _str_or_empty(q.get("author")), "work": _str_or_empty(q.get("work"))})
    return out


def _str_or_empty(value) -> str:
    return value if isinstance(value, str) else ""


def quote_source(quote: dict) -> str:
    """Підпис цитати для тултіпа: «автор — «твір»» (без порожніх частин)."""
    author, work = quote.get("author", ""), quote.get("work", "")
    return " — ".join(part for part in (author, f"«{work}»" if work else "") if part)


def quote_text(quote: dict, caps: bool = False, punct: bool = False) -> str:
    """Цитата для «Класики»: апостроф лишається лише між літерами; caps — великі літери
    як в оригіналі, punct — розділові (тире -> -, лапки -> ", … -> ...), інакше прибрано."""
    if not caps and not punct:
        text = normalize(quote["text"])
    else:
        text = quote["text"].translate(_APOSTROPHES).translate(_PUNCT_MAP)
        keep = set(ALPHABET) | set(ALPHABET.upper()) | (set(PUNCT) if punct else set())
        text = "".join(ch if ch in keep else " " for ch in text)
        if not caps:
            text = text.lower()
        if punct:
            # від викинутих слів (латиниця, цифри) лишаються сироти: «було! .» -> «було!»
            text = re.sub(r"([,.!?:;])(?:\s+[,.!?:;]+)+", r"\1", text)
            text = re.sub(r"(^|\s)-(?=\s*(-|$))", r"\1", text)
            text = re.sub(r"\s+([,.!?:;)])", r"\1", text)      # без пробілу перед , . ! ? : ; )
            text = re.sub(r"\(\s+", "(", text)
    text = re.sub(r"(?<![^\W\d_])'|'(?![^\W\d_])", "", text)
    return re.sub(r"\s+", " ", text).strip()


OWN_CHARS = 110             # довжина уривку «Свого тексту» (приблизно, по межі слова)


OWN_MAX_BYTES = 2_000_000   # з більшого файлу береться початок


def read_text_file(path: Path | str) -> str:
    """Текст .txt: UTF-8 (з BOM чи без), інакше cp1251 (старі Windows-файли)."""
    with open(path, "rb") as f:
        raw = f.read(OWN_MAX_BYTES)
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        if len(raw) == OWN_MAX_BYTES and e.start >= len(raw) - 3:
            try:   # межа OWN_MAX_BYTES розрізала останню літеру — це все ще UTF-8
                return raw[:e.start].decode("utf-8-sig")
            except UnicodeDecodeError:
                pass
    for enc in ("utf-8-sig", "cp1251"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def text_chunks(text: str, caps: bool = False, punct: bool = False, size: int = OWN_CHARS) -> list[str]:
    """Свій текст -> уривки ~size знаків по межі слова (і речення, якщо близько):
    та сама чистка, що й у «Класиці» (quote_text)."""
    clean = quote_text({"text": text}, caps, punct)
    words, out, cur = clean.split(" "), [], ""
    for w in words:
        if not w:
            continue
        if cur and len(cur) + 1 + len(w) > size:
            out.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}" if cur else w
        if punct and len(cur) >= size * 0.7 and cur[-1] in ".!?":
            out.append(cur)
            cur = ""
    if cur:
        out.append(cur)
    return out


def same_place(old: list[str], idx: int, new: list[str]) -> int:
    """Номер уривка в new, де той самий початок тексту, що й old[idx] (рахуємо літери:
    «Великі» / «Розділові» міняють межі уривків, але не літери)."""
    before = sum(ch.isalpha() for c in old[:idx] for ch in c)
    seen = 0
    for i, c in enumerate(new):
        seen += sum(ch.isalpha() for ch in c)
        if seen > before:
            return i
    return max(0, len(new) - 1)


def pick_quote(quotes: list[dict], letters, rng: random.Random, last: dict | None = None) -> dict | None:
    """Випадкова цитата, яку можна набрати літерами розкладки (не та сама, що щойно)."""
    ok = [q for q in quotes if set(quote_text(q)) <= set(letters) | {" "}]   # перевірка — за літерами
    if len(ok) > 1 and last in ok:
        ok.remove(last)
    return rng.choice(ok) if ok else None


def missing_letters(quote: dict, letters) -> str:
    """Літери цитати, яких нема серед letters (як фільтр у pick_quote); "" — набирається."""
    return "".join(sorted(set(quote_text(quote)) - set(letters) - {" "}))


def _search_words(text: str) -> list[str]:
    """Слова для пошуку: normalize + без апострофів («п’ять» = «п'ять» = «пять»)."""
    return normalize(text).replace("'", "").split()


def search_quotes(quotes: list[dict], query: str) -> list[dict]:
    """Цитати, де КОЖНЕ слово запиту — початок якогось слова тексту, автора чи твору
    («ліс» знайде «лісова», «лісі»; «франко лис» — лише Франкові з «лис…»). Регістр і
    апострофи не важать. Порожній запит — усі. Слово запиту з літерами, яких у цитатах
    нема (латиниця), нічого не знаходить. Порядок — як у quotes."""
    if any(not _search_words(t) and any(ch.isalpha() for ch in t) for t in query.split()):
        return []
    words = _search_words(query)
    if not words:
        return list(quotes)
    found = []
    for q in quotes:
        hay = _search_words(" ".join((q.get("text", ""), q.get("author", ""), q.get("work", ""))))
        if all(any(h.startswith(w) for h in hay) for w in words):
            found.append(q)
    return found


def quote_words(quotes: list[dict]) -> Counter:
    words = Counter()
    for q in quotes:
        for w in normalize(q["text"]).split():
            w = w.strip("'")
            if len(w) >= 2:
                words[w] += 1
    return words
