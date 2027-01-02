"""Генерація рядків: порядок відкриття літер (рівні), WordSource — Слова / Поєднання / Чергування / Перекати / Літери."""

from __future__ import annotations

import random
from collections import Counter
from core.trainer.alphabet import ALPHABET, WORD_PUNCT
from dataclasses import dataclass, field
from itertools import accumulate


STEP = 2                 # скільки літер додає кожен рівень


LINE_CHARS = 55          # довжина рядка вправи (приблизно)


FOCUS_WEIGHT = 4.0       # у скільки разів частіше слова з новою літерою


WEAK_WEIGHT = 2.0        # ... і зі слабкою (статистика по літерах)


MIN_REAL_WORDS = 12


HARD_TOP = 12            # скільки найважчих поєднань тренує «Поєднання»


REPEAT = (2, 3)          # скільки слів поспіль на одне поєднання


PUNCT_AFTER = {",": 0.10, ".": 0.07}   # імовірність знака після слова (частота в корпусі ~1:9 і ~1:11 слів)


PUNCT_FOCUS = 0.30                     # ... якщо це нова (у фокусі) чи слабка клавіша


# «Слова» з «Розділовими»: решта знаків PUNCT (кома й крапка — як і без них, з рівнем).
# Частіше, ніж у корпусі, — щоб було що тренувати (~1 знак на 4 слова)
PUNCT_EXTRA_AFTER = {"!": 0.04, "?": 0.04, ":": 0.03, ";": 0.03}   # після слова


PUNCT_DASH = 0.04                      # « - » після слова


PUNCT_WRAP = {'"': 0.04, "(": 0.03}    # слово в лапках / дужках

# «Слова» з «Великими»: імовірність, що слово почнеться з великої (тренує Shift).
CAPS_WORD = 0.15


DRILL_REPEAT = (3, 4)    # «Літери»: скільки бі/триграм поспіль на одну вибрану літеру


DRILL_TRIGRAM = 0.5      # ... частка триграм (решта — біграми)


DRILL_CHARS = ALPHABET + WORD_PUNCT   # що можна вибрати в «Літерах»: літери, апостроф, кома, крапка


# ----------------------------------------------------------------------
# Рівні: порядок відкриття літер
# ----------------------------------------------------------------------
def unlock_order(chars: dict[int, str], geometry: dict, unigrams: dict) -> list[str]:
    """Літери розкладки в порядку відкриття: домашній ряд (за частотою), потім решта
    (за частотою) разом із , і . (WORD_PUNCT — відкриваються, як літери, навіть якщо на
    домашньому ряді). chars — {position_id: літера} з дошки."""
    letters = {pid: ch for pid, ch in chars.items() if ch in ALPHABET or ch in WORD_PUNCT}
    freq = lambda ch: -unigrams.get(ch, 0)
    home = sorted(_home_letters(chars, geometry), key=freq)
    rest = sorted(set(letters.values()) - set(home), key=freq)
    return home + rest


def _home_letters(chars: dict[int, str], geometry: dict) -> set[str]:
    """Літери домашнього ряду основного шару (однією рукою домашній ряд шару 2 — не перший рівень:
    там рідші літери, і їх треба тримати клавішею шару)."""
    home_ids = {p["id"] for p in geometry["positions"] if p["row"] == 1 and not p.get("layer")}
    return {ch for pid, ch in chars.items() if ch in ALPHABET and pid in home_ids}


class Order(list):
    """Порядок літер + скільки з них — не домашній ряд (для рівнів)."""
    rest_len: int = 0


def make_order(chars: dict[int, str], geometry: dict, unigrams: dict) -> Order:
    order = Order(unlock_order(chars, geometry, unigrams))
    # символи на AltGr (звичайна: ' ї ґ; Corne: ґ на CYR_S) — в кінець, якщо їх нема на своїх клавішах
    from core.layout_codec import altgr_map
    order += [ch for ch in altgr_map(chars, geometry).values() if ch in ALPHABET and ch not in order]
    order.rest_len = len(order) - len(_home_letters(chars, geometry))
    return order


def level_count(order: Order) -> int:
    """Скільки рівнів: 0 — домашній ряд, кожен наступний + STEP літер, останній — усі."""
    return 1 + -(-order.rest_len // STEP)


def letters_at(order: Order, level: int) -> list[str]:
    home = len(order) - order.rest_len
    return list(order[:min(len(order), home + max(0, level) * STEP)])


# ----------------------------------------------------------------------
# Генератор вправ
# ----------------------------------------------------------------------
@dataclass
class WordSource:
    words: Counter
    bigrams: dict                         # статистика корпусу: 'аб' -> к-сть
    rng: random.Random = field(default_factory=random.Random)

    _last: dict = field(default_factory=dict, repr=False)   # {що: (ключ, результат)} — _once

    def _once(self, what: str, key, compute):
        """Останній вибір слів пам'ятаємо: рядки йдуть підряд з тими самими літерами, а перебір тисяч слів
        на кожен (вікно міряє висоту десятками пробних рядків) відкривав тренажер кілька секунд."""
        if what not in self._last or self._last[what][0] != key:
            self._last[what] = (key, compute())
        return self._last[what][1]

    def _real(self, allowed: set[str]) -> list[tuple[str, float]]:
        return self._once("real", frozenset(allowed),
                          lambda: [(w, n) for w, n in self.words.items() if set(w) <= allowed])

    def pseudo_word(self, allowed: set[str], focus: str | None = None, start: str = "") -> str:
        """Псевдослово 3–7 літер ланцюжком Маркова за біграмами корпусу
        (start — готовий початок, напр. поєднання для «Поєднання»)."""
        letters = sorted(allowed - {"'"} - set(WORD_PUNCT))
        length = max(self.rng.randint(3, 7), len(start) + 1)
        word = start or (focus if focus and focus in letters and self.rng.random() < 0.5 else None)
        if word is None:
            starts = [self.bigrams.get(" " + ch, 0) + 1 for ch in letters]
            word = self.rng.choices(letters, starts)[0]
        while len(word) < length:
            nxt = [self.bigrams.get(word[-1] + ch, 0) + 1 for ch in letters]
            if word[-1] == word[-2:-1]:      # без потрійних однакових
                nxt = [0 if ch == word[-1] else n for ch, n in zip(letters, nxt)]
            word += self.rng.choices(letters, nxt)[0]
        return word

    def line(self, allowed: list[str] | set[str], focus: str | None = None,
             chars: int = LINE_CHARS, weak=(), words: int | None = None, punct: bool = False,
             caps: bool = False) -> str:
        """weak — слабкі літери: слова з ними у WEAK_WEIGHT разів частіше.
        Відкриті , і . — після слів (PUNCT_AFTER; нові чи слабкі — частіше).
        words — рівно стільки слів (кнопка «10 сл.» у «Словах»); None — ~chars знаків.
        punct — ще ! ? : ; - " ( ) незалежно від рівня (перемикач «Розділові»).
        caps — випадкове слово (CAPS_WORD) з великої літери (перемикач «Великі»)."""
        allowed = set(allowed)
        marks = [(m, PUNCT_FOCUS if m == focus or m in weak else p)
                 for m, p in PUNCT_AFTER.items() if m in allowed]
        if punct:
            marks += list(PUNCT_EXTRA_AFTER.items()) + [(" -", PUNCT_DASH)]
        real = self._real(allowed)
        weak = set(weak)
        weighted = [(w, n * (FOCUS_WEIGHT if focus and focus in w else 1.0)
                     * (WEAK_WEIGHT if weak & set(w) else 1.0)) for w, n in real]
        # суми ваг — раз на рядок (choices з weights рахує їх так само, але на кожне слово)
        population, cum = [w for w, _ in weighted], list(accumulate(n for _, n in weighted))
        out, length, last = [], 0, None
        while (len(out) < words) if words else (length < chars):
            use_real = weighted and (len(weighted) >= MIN_REAL_WORDS or self.rng.random() < 0.3)
            if use_real:
                w = self.rng.choices(population, cum_weights=cum)[0]
            else:
                w = self.pseudo_word(allowed, focus)
            if w == last and len(weighted) > 1:
                continue
            last = w
            if caps and self.rng.random() < CAPS_WORD:
                w = w[0].upper() + w[1:]
            if punct:
                for m, p in PUNCT_WRAP.items():
                    if self.rng.random() < p:
                        w = m + w + (")" if m == "(" else m)
                        break
            for m, p in marks:
                if self.rng.random() < p:
                    w += m
                    break
            out.append(w)
            length += len(w) + 1
        line = " ".join(out)
        return line[:-2] if line.endswith(" -") else line   # тире не в кінці рядка

    def ngram_line(self, targets: list[tuple[str, float]], allowed: list[str] | set[str],
                   chars: int = LINE_CHARS) -> str:
        """Рядок для «Поєднання»: на кожне вибране (за вагою) поєднання — REPEAT слів
        поспіль, у яких воно є (з цитат; нема — псевдослово, що з нього починається)."""
        allowed = set(allowed)
        real = self._real(allowed)
        by_target = self._once("targets", (frozenset(allowed), tuple(t for t, _ in targets)),
                               lambda: {t: [(w, n) for w, n in real if t in w] for t, _ in targets})
        out, length, last = [], 0, None
        while length < chars and targets:
            t = self.rng.choices([t for t, _ in targets], [w for _, w in targets])[0]
            if t == last and len(targets) > 1:
                continue
            last = t
            words = by_target[t]
            for _ in range(self.rng.randint(*REPEAT)):
                if words and self.rng.random() < 0.8:
                    w = self.rng.choices([w for w, _ in words], [n ** 0.5 for _, n in words])[0]
                else:
                    w = self.pseudo_word(allowed, start=t)
                out.append(w)
                length += len(w) + 1
        return " ".join(out)

    def drill_gram(self, letter: str, fillers: list[str], length: int) -> str:
        """Випадкова бі/триграма (length 2–3) з letter на випадковому місці; решта — з fillers.
        Сусіда біля вже готового шматка вибираємо за біграмами корпусу, але з коренем і +1:
        частіші пари трапляються частіше, рідкісні («жф») — теж можливі."""
        gram = letter
        if letter in WORD_PUNCT:                 # , . — як у тексті: після літер
            at = length - 1
        elif letter == "'":                      # апостроф — не на початку
            at = self.rng.randrange(1, length)
        else:
            at = self.rng.randrange(length)      # скільки літер буде перед letter
        while len(gram) < length:
            if at > 0:
                weights = [(self.bigrams.get(c + gram[0], 0) + 1) ** 0.5 for c in fillers]
                gram = self.rng.choices(fillers, weights)[0] + gram
                at -= 1
            else:
                weights = [(self.bigrams.get(gram[-1] + c, 0) + 1) ** 0.5 for c in fillers]
                gram += self.rng.choices(fillers, weights)[0]
        return gram

    def letter_drill_line(self, letters, allowed, chars: int = LINE_CHARS) -> str:
        """Рядок «Літер»: випадкові біграми й триграми, у кожній — рівно одна з вибраних
        letters (кожна літера окремо: по DRILL_REPEAT поєднань поспіль на літеру, літери по
        колу у випадковому порядку). Решта знаків — літери з allowed без вибраних (усі вибрано —
        з усіх); апостроф, кома й крапка — лише як вибрані (DRILL_CHARS)."""
        letters = [c for c in dict.fromkeys(letters) if c in DRILL_CHARS]
        if not letters:
            return ""
        base = sorted(c for c in set(allowed) if c in ALPHABET and c != "'")
        fillers = [c for c in base if c not in letters] or base
        order = self.rng.sample(letters, len(letters))
        out, length, i = [], 0, 0
        while length < chars:
            letter = order[i % len(order)]
            i += 1
            for _ in range(self.rng.randint(*DRILL_REPEAT)):
                n = 3 if self.rng.random() < DRILL_TRIGRAM else 2
                gram = self.drill_gram(letter, fillers, n)
                out.append(gram)
                length += len(gram) + 1
        return " ".join(out)

    def alternating_word(self, allowed: set[str], fingers: dict, focus: str | None = None) -> str:
        """Псевдослово 3–7 літер, де кожна наступна — на іншій руці (ланцюжок Маркова
        за біграмами корпусу); на одній руці всі відкриті літери — як pseudo_word."""
        letters = sorted(c for c in allowed - {"'"} - set(WORD_PUNCT) if c in fingers)
        hands = {fingers[c][0] for c in letters}
        if len(hands) < 2:
            return self.pseudo_word(allowed, focus)
        length = self.rng.randint(3, 7)
        if focus in letters and self.rng.random() < 0.5:
            word = focus
        else:
            word = self.rng.choices(letters, [self.bigrams.get(" " + c, 0) + 1 for c in letters])[0]
        while len(word) < length:
            other = [c for c in letters if fingers[c][0] != fingers[word[-1]][0]]
            word += self.rng.choices(other, [self.bigrams.get(word[-1] + c, 0) + 1 for c in other])[0]
        return word

    def alternation_line(self, allowed: list[str] | set[str], fingers: dict, focus: str | None = None,
                         chars: int = LINE_CHARS) -> str:
        """Рядок для «Чергування»: справжні слова, де руки чергуються (alternation_words;
        частіші — частіше, з новою літерою — у FOCUS_WEIGHT разів), а поки таких мало —
        і псевдослова зі строгим чергуванням рук."""
        allowed = set(allowed)
        real = [(w, n ** 0.5 * (FOCUS_WEIGHT if focus and focus in w else 1.0))
                for w, n in self._once("alternation", (frozenset(allowed), dict(fingers)),
                                       lambda: alternation_words(self.words, fingers, allowed))]
        population, cum = [w for w, _ in real], list(accumulate(n for _, n in real))
        out, length, last = [], 0, None
        while length < chars:
            if real and (len(real) >= MIN_REAL_WORDS or self.rng.random() < 0.3):
                w = self.rng.choices(population, cum_weights=cum)[0]
            else:
                w = self.alternating_word(allowed, fingers, focus)
            if w == last and len(real) > 1:
                continue
            last = w
            out.append(w)
            length += len(w) + 1
        return " ".join(out)


def hard_targets(penalties: list[tuple[str, float]], allowed, top: int = HARD_TOP) -> list[tuple[str, float]]:
    """Найважчі поєднання з відкритих літер: [(n-грама, вага)], ваги в сумі 1.
    penalties — з MovementScoringEngine.ngram_penalty (біграми й триграми разом).
    Поєднання з однієї літери двічі (нн) — лише якщо інших мало."""
    allowed = set(allowed) - {"'"} - set(WORD_PUNCT)
    ok = [(g, v) for g, v in penalties if set(g) <= allowed]
    varied = [(g, v) for g, v in ok if len(set(g)) > 1]
    chosen = sorted(varied if len(varied) >= top // 2 else ok, key=lambda x: -x[1])[:top]
    # корінь — щоб перше поєднання не з'їдало весь рядок
    weights = [v ** 0.5 for _, v in chosen]
    total = sum(weights) or 1.0
    return [(g, w / total) for (g, _), w in zip(chosen, weights)]


# ----------------------------------------------------------------------
# «Чергування» і «Перекати»: пари за руками й пальцями цієї розкладки
# ----------------------------------------------------------------------
_FINGER_NO = {"pinky": 1, "ring": 2, "middle": 3, "index": 4}   # як core.models.Finger (великий — ні)


ALT_MIN_SHARE = 0.75     # «Чергування»: слово, у якому стільки пар — різними руками


ALT_MIN_LEN = 3          # ... і щонайменше стільки літер (у «на», «та» — лише одна пара)


ROLL_TOP = HARD_TOP      # «Перекати»: скільки найчастіших пар-перекатів тренувати


ROLL_MAX_ROWS = 2        # ... і пара не перекат, якщо ряди різняться на стільки (нижній <-> верхній)


def key_fingers(chars: dict[int, str], geometry: dict) -> dict[str, tuple[str, int, int]]:
    """{літера: (рука 'L'/'R', палець 1..4, ряд)} для літер і , . на дошці; великий палець — ні.
    AltGr-символ (' ї ґ) — як його базова клавіша (AltGr тримає інша рука, рух — цієї)."""
    pos = {p["id"]: p for p in geometry["positions"]}
    out = {}
    for pid, ch in chars.items():
        p = pos.get(pid)
        if p is None or not ch or not (ch in ALPHABET or ch in WORD_PUNCT):   # "" in str — завжди True
            continue
        finger = _FINGER_NO.get(str(p.get("finger", "")).split("_", 1)[-1])
        if finger and p.get("hand") in ("L", "R"):
            out[ch] = (p["hand"], finger, int(p.get("row", 1)))
    from core.layout_codec import altgr_map
    for base, ch in altgr_map(chars, geometry).items():
        if ch in ALPHABET and ch not in out and base in out:
            out[ch] = out[base]
    return out


def is_alternation(pair: str, fingers: dict) -> bool:
    """Дві літери — різними руками."""
    a, b = fingers.get(pair[0]), fingers.get(pair[1])
    return bool(a and b) and a[0] != b[0]


def is_roll(pair: str, fingers: dict) -> bool:
    """Перекат: одна рука, сусідні пальці (в обидва боки), без перескоку через ряд
    (нижній <-> верхній) — як «перекати сусідніми» в метриках (core.metrics)."""
    a, b = fingers.get(pair[0]), fingers.get(pair[1])
    return (bool(a and b) and a[0] == b[0] and abs(a[1] - b[1]) == 1
            and abs(a[2] - b[2]) < ROLL_MAX_ROWS)


def alternation_share(word: str, fingers: dict) -> float:
    """Частка пар слова, що набираються різними руками (0 — для слова з однієї літери)."""
    pairs = [word[i:i + 2] for i in range(len(word) - 1)]
    return sum(is_alternation(p, fingers) for p in pairs) / len(pairs) if pairs else 0.0


def alternation_words(words: Counter, fingers: dict, allowed) -> list[tuple[str, int]]:
    """Слова з відкритих літер, де руки чергуються на ≥ ALT_MIN_SHARE пар."""
    allowed = set(allowed)
    return [(w, n) for w, n in words.items()
            if len(w) >= ALT_MIN_LEN and set(w) <= allowed and alternation_share(w, fingers) >= ALT_MIN_SHARE]


def roll_targets(bigrams: dict, fingers: dict, allowed, top: int = ROLL_TOP) -> list[tuple[str, float]]:
    """Найчастіші в корпусі пари-перекати з відкритих літер: [(пара, вага)], ваги в сумі 1
    (корінь з частоти — щоб «ст» не з'їдало весь рядок)."""
    allowed = set(allowed) - {"'"} - set(WORD_PUNCT)
    rolls = sorted(((p, n) for p, n in bigrams.items()
                    if len(p) == 2 and set(p) <= allowed and is_roll(p, fingers)), key=lambda x: -x[1])[:top]
    weights = [n ** 0.5 for _, n in rolls]
    total = sum(weights) or 1.0
    return [(p, w / total) for (p, _), w in zip(rolls, weights)]
