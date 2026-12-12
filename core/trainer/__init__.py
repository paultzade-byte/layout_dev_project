"""Тренажер друку: тексти вправ, порядок відкриття літер, перекладач клавіш.

Без Tk — вікно в uiux/trainer.py. Частина 1 (2026-11-24): режим «Слова».
Частина 2 (2026-11-25): режим «Поєднання» (найдорожчі для розкладки біграми й
триграми — MovementScoringEngine.ngram_penalty), статистика по літерах між
сесіями (trainer_stats.json у теці налаштувань), «Сам підвищуй» (should_level_up);
слова зі слабкими літерами — частіше. Частина 3: «Класика» — цитата цілком (pick_quote),
малими літерами без розділових, як і решта вправ (або з великими / розділовими — два
перемикачі); автор і твір — у підказці. Перекладач знає Shift і цифровий ряд — таблиця
клавіш та сама, що й в експорті (core/export.keymap). «Свій текст…» — .txt людини, уривками
по черзі (read_text_file, text_chunks), з тими самими перемикачами, що й «Класика».

Слова — лише з цитат класики (config/quotes_uk.json), окремого словника нема.
Поки відкритих літер мало і справжніх слів з них майже не складеш, вправа
добирається псевдословами: ланцюжок Маркова за біграмами статистики корпусу,
обмежений відкритими літерами («генератор наборів», як у keybr).

Рівень = скільки літер відкрито: спершу домашній ряд розкладки, далі по
STEP літери за частотою. Нова (остання відкрита) літера — у фокусі: слова з нею
трапляються частіше.

Перекладач: людина друкує на звичайній системній розкладці (ЙЦУКЕН чи QWERTY),
а тренажер дивиться, ЯКА фізична клавіша натиснута, і бере літеру з розкладки
на дошці. Фізична клавіша — з keycode (X11: evdev+8, Windows: VK; обидва не
залежать від вибраної в системі розкладки для літерних клавіш), а якщо keycode
незнайомий (macOS) — із символу за таблицями ЙЦУКЕН/QWERTY. Працює для
геометрій, де в позиціях є `key` (звичайна клавіатура); Corne сама шле літери.
"""


from collections import Counter
from dataclasses import dataclass, field

# частини — core/trainer/*.py; тут їх імена збираються в одне core.trainer
from core.trainer.alphabet import (  # noqa: E402,F401
    ALPHABET, _APOSTROPHES, PUNCT, WORD_PUNCT, _PUNCT_MAP, normalize,
)
from core.trainer.quotes import (  # noqa: E402,F401
    QUOTES_FILE, load_quotes, _str_or_empty, quote_source, quote_text, OWN_CHARS, OWN_MAX_BYTES,
    read_text_file, text_chunks, same_place, pick_quote, missing_letters, _search_words, search_quotes,
    quote_words,
)
from core.trainer.words import (  # noqa: E402,F401
    STEP, LINE_CHARS, FOCUS_WEIGHT, WEAK_WEIGHT, MIN_REAL_WORDS, HARD_TOP, REPEAT, PUNCT_AFTER, PUNCT_FOCUS,
    PUNCT_EXTRA_AFTER, PUNCT_DASH, PUNCT_WRAP, unlock_order, Order, make_order, level_count, letters_at,
    WordSource, hard_targets, _FINGER_NO, ALT_MIN_SHARE, ALT_MIN_LEN, ROLL_TOP, ROLL_MAX_ROWS, key_fingers,
    is_alternation, is_roll, alternation_share, alternation_words, roll_targets,
)
from core.trainer.stats import (  # noqa: E402,F401
    STATS_FILE, STAT_FIELDS, MIN_SAMPLES, WEAK_TOP, LEVEL_UP_LINES, LEVEL_UP_ACCURACY, LEVEL_UP_SPREAD,
    WORD_COUNTS, DEFAULT_WORDS, _stats_path, load_stats, _clean, save_stats, IMPORTED_FILE, device_id,
    load_imported, save_imported, clear_imported, combined_stats, merge_stats, weak_letters,
    next_word_count, should_level_up,
)
from core.trainer.history import (  # noqa: E402,F401
    HISTORY_FILE, HISTORY_MAX, HISTORY_MODES, HISTORY_MAX_CPM, CURVE_MAX, LAST_RUN_EMPTY, ALL_RUNS_EMPTY,
    speed_curve, _number, clean_history, next_run_index, history_record, _r0, last_run_caption,
    all_runs_caption, _history_path, _read_history_file, _write_history_file, run_by_index, load_history,
    append_history, clear_history,
)

MIN_ELAPSED_S = 1.0      # раніше швидкість не показуємо (з двох натискань — сміття)
PAUSE_S = 3.0            # довша пауза між натисканнями — не рахуємо в час літери

SHIFT_MASK = 0x01         # біт Shift у event.state (X11 і Windows)
LOCK_MASK = 0x02          # біт Caps Lock у event.state (X11 і Windows)


# ----------------------------------------------------------------------
# Перекладач фізичних клавіш
# ----------------------------------------------------------------------
_ROWS = {  # XKB-назва -> (X11 keycode, Windows VK, QWERTY, ЙЦУКЕН)
    "TLDE": (49, 0xC0, "`", "'"),
    "BKSL": (51, 0xDC, "\\", "ґ"),
}
for i, (q, y) in enumerate(zip("qwertyuiop[]", "йцукенгшщзхї")):
    vk = ord(q.upper()) if q.isalpha() else {"[": 0xDB, "]": 0xDD}[q]
    _ROWS[f"AD{i + 1:02d}"] = (24 + i, vk, q, y)
for i, (q, y) in enumerate(zip("asdfghjkl;'", "фівапролджє")):
    vk = ord(q.upper()) if q.isalpha() else {";": 0xBA, "'": 0xDE}[q]
    _ROWS[f"AC{i + 1:02d}"] = (38 + i, vk, q, y)
for i, (q, y) in enumerate(zip("zxcvbnm,./", "ячсмитьбю.")):
    vk = ord(q.upper()) if q.isalpha() else {",": 0xBC, ".": 0xBE, "/": 0xBF}[q]
    _ROWS[f"AB{i + 1:02d}"] = (52 + i, vk, q, y)

for i, q in enumerate("1234567890-="):
    vk = ord(q) if q.isdigit() else {"-": 0xBD, "=": 0xBB}[q]
    _ROWS[f"AE{i + 1:02d}"] = (10 + i, vk, q, q)

X11_KEYCODES = {v[0]: k for k, v in _ROWS.items()}
WIN_VK = {v[1]: k for k, v in _ROWS.items()}
BY_CHAR = {**{v[2]: k for k, v in _ROWS.items() if not k.startswith("AE")},
           **{v[3]: k for k, v in _ROWS.items() if not k.startswith("AE")},
           **{v[2]: k for k, v in _ROWS.items() if k.startswith("AE")}}
BY_CHAR.update({ch.upper(): k for ch, k in list(BY_CHAR.items()) if ch.isalpha()})

# біти event.state, що означають AltGr / Alt (Tk): X11 — Mod1 (Alt) і Mod5 (ISO_Level3);
# Windows — Alt (0x20000; AltGr приходить як Ctrl+Alt)
ALTGR_MASK = {"x11": 0x08 | 0x80, "win32": 0x20000}
SPACE_KEYCODE = {"x11": 65, "win32": 0x20}


def key_outputs(ch: str, altgr: dict) -> set[str]:
    """Що дає клавіша з символом ch (без Shift, з Shift, AltGr) — для підсвітки на схемі
    наступного знака (: — це Shift на клавіші з ., ґ — AltGr на г). Малими: схема без регістру."""
    from core import export
    out = {ch, export._shifted(ch)} if ch else set()
    if altgr.get(ch):
        out.add(altgr[ch])
    return {c.lower() for c in out if c}


def can_translate(geometry: dict) -> bool:
    return any(p.get("key") for p in geometry["positions"])


@dataclass
class Translator:
    chars: dict[int, str]            # {position_id: літера} з дошки
    geometry: dict
    windowing: str = "x11"           # root.tk.call("tk", "windowingsystem"): x11 / win32 / aqua

    def __post_init__(self):
        from core import export
        try:   # {клавіша: [без модифікатора, Shift, AltGr, Shift+AltGr]} — як в експорті
            self.levels = export.keymap(self.chars, self.geometry)
        except ValueError:   # розкладка неповна — лише літерні клавіші
            altgr = self.geometry.get("altgr", {})
            self.levels = {}
            for p in self.geometry["positions"]:
                ch = self.chars.get(p["id"], "")
                if p.get("key") and ch:
                    third = altgr.get(ch)
                    self.levels[p["key"]] = [ch, ch.upper(), third, third.upper() if third else None]

    def physical_key(self, keycode: int, char: str) -> str | None:
        table = X11_KEYCODES if self.windowing == "x11" else WIN_VK if self.windowing == "win32" else {}
        return table.get(keycode) or BY_CHAR.get(char)

    def translate(self, keycode: int, char: str, state: int) -> str | None:
        """Символ нової розкладки для натискання (з урахуванням Shift, Caps Lock і AltGr)
        або None (клавіша без символу: Shift, Ctrl…)."""
        if char == " " or keycode == SPACE_KEYCODE.get(self.windowing):
            return " "
        key = self.physical_key(keycode, char)
        levels = self.levels.get(key) if key else None
        if not levels:
            return None
        shift = bool(state & SHIFT_MASK)
        altgr = bool(state & ALTGR_MASK.get(self.windowing, 0))
        if state & LOCK_MASK and _caps_applies(levels, altgr):
            if self.windowing == "aqua":      # macOS (і наш .keylayout): Shift+Caps — теж велика
                shift = shift or not altgr    # на Option-рівнях Caps не діє
            else:
                shift = not shift             # Caps — як Shift для літер (Shift+Caps — мала)
        level = (1 if shift else 0) + (2 if altgr else 0)
        ch = levels[level] or (levels[level - 1] if level == 3 else None)
        return ch or None


def _caps_applies(levels: list, altgr: bool) -> bool:
    """Чи діє Caps Lock на клавішу — як в експорті (.klc: прапорці 1 / 4, xkb: *_ALPHABETIC):
    на літерну клавішу; на рівні AltGr — лише якщо й там літера (ї -> Ї)."""
    base = levels[0] or ""
    if not base.isalpha():
        return False
    return not altgr or bool(levels[2] and levels[2].isalpha())


def as_is(char: str) -> str | None:
    """Без перекладу: символ, який дала система (нормалізовані апострофи)."""
    if not char:
        return None
    ch = char.translate(_APOSTROPHES).translate(_PUNCT_MAP)
    return ch if ch.lower() in ALPHABET or ch == " " or ch in PUNCT else None


def fit(ch: str | None, caps: bool) -> str | None:
    """Натиснутий символ під налаштування вправи: без «Великих» велика = мала
    (зайвий Shift не карається). Розділовий лишається як є — у тексті без них це помилка."""
    if ch is None:
        return None
    return ch if caps else ch.lower()


# ----------------------------------------------------------------------
# Сесія: поточний рядок, помилки, швидкість
# ----------------------------------------------------------------------
@dataclass
class Session:
    text: str
    pos: int = 0
    errors: int = 0
    wrong_at: set = field(default_factory=set)     # позиції з помилкою (червоні)
    misses: Counter = field(default_factory=Counter)  # літера -> скільки разів не та
    hits: Counter = field(default_factory=Counter)    # літера -> набрано правильно з першого разу
    time_ms: Counter = field(default_factory=Counter)  # літера -> сума часу до неї (мс)
    timed: Counter = field(default_factory=Counter)    # ... скільки натискань у цій сумі
    started: float | None = None
    finished: float | None = None
    last_ok: float | None = None
    stamps: list = field(default_factory=list)   # час кожного правильного натискання (len == pos)

    @property
    def done(self) -> bool:
        return self.pos >= len(self.text)

    def type(self, ch: str, now: float) -> bool:
        """Натиснута літера ch. True — правильна (курсор далі). Неправильна —
        курсор стоїть, позиція позначається помилкою (як у keybr)."""
        if self.done:
            return False
        if self.started is None:
            self.started = now
        if ch == self.text[self.pos]:
            if ch != " ":
                key = ch.lower()
                if self.pos not in self.wrong_at:
                    self.hits[key] += 1
                # час від попередньої правильної літери; після помилки чи паузи — не рахуємо
                if (self.last_ok is not None and self.pos not in self.wrong_at
                        and now - self.last_ok <= PAUSE_S):
                    self.time_ms[key] += 1000.0 * (now - self.last_ok)
                    self.timed[key] += 1
            self.last_ok = now
            self.stamps.append(now)
            self.pos += 1
            if self.done:
                self.finished = now
            return True
        self.errors += 1
        if self.pos not in self.wrong_at and self.text[self.pos] != " ":
            self.misses[self.text[self.pos].lower()] += 1       # одна позиція — одна помилка в статистиці
        self.wrong_at.add(self.pos)
        return False

    def cpm(self, now: float) -> float:
        """Знаків за хвилину (правильно набраних)."""
        if self.started is None or self.pos < 2:
            return 0.0
        elapsed = (self.finished or now) - self.started
        return 60.0 * (self.pos - 1) / elapsed if elapsed >= MIN_ELAPSED_S else 0.0

    def accuracy(self) -> float:
        total = self.pos + self.errors
        return 100.0 * self.pos / total if total else 100.0
