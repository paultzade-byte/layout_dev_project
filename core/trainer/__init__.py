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
from core.trainer.translate import (  # noqa: E402,F401
    SHIFT_MASK, LOCK_MASK, _ROWS, X11_KEYCODES, WIN_VK, BY_CHAR, ALTGR_MASK, SPACE_KEYCODE, key_outputs,
    can_translate, Translator, _caps_applies, as_is, fit,
)

MIN_ELAPSED_S = 1.0      # раніше швидкість не показуємо (з двох натискань — сміття)
PAUSE_S = 3.0            # довша пауза між натисканнями — не рахуємо в час літери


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
