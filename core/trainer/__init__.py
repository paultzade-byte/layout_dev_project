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

Частини пакета (тут лише збираються в одне core.trainer — `trainer.X` працює як раніше):
    alphabet.py   алфавіт, розділові, normalize        quotes.py     цитати, «Свій текст», пошук
    words.py      рівні й генерація рядків (WordSource) stats.py      статистика по літерах, рівень
    history.py    історія забігів і графіки            translate.py  перекладач фізичних клавіш
    session.py    сесія рядка: швидкість, точність     fading.py     затінення схеми (рівень, літери)
Константу в тесті підміняти там, де її читають: monkeypatch.setattr(trainer.history, "HISTORY_MAX", …),
а не trainer.HISTORY_MAX (це лише копія імені).
"""

from core.trainer.alphabet import (  # noqa: F401
    ALPHABET, _APOSTROPHES, PUNCT, WORD_PUNCT, _PUNCT_MAP, normalize,
)
from core.trainer.quotes import (  # noqa: F401
    QUOTES_FILE, load_quotes, _str_or_empty, quote_source, quote_text, OWN_CHARS, OWN_MAX_BYTES,
    read_text_file, text_chunks, same_place, pick_quote, missing_letters, _search_words, search_quotes,
    quote_words,
)
from core.trainer.words import (  # noqa: F401
    STEP, LINE_CHARS, FOCUS_WEIGHT, WEAK_WEIGHT, MIN_REAL_WORDS, HARD_TOP, REPEAT, PUNCT_AFTER, PUNCT_FOCUS,
    PUNCT_EXTRA_AFTER, PUNCT_DASH, PUNCT_WRAP, DRILL_REPEAT, DRILL_TRIGRAM, DRILL_CHARS, unlock_order, Order, make_order, level_count, letters_at,
    WordSource, hard_targets, _FINGER_NO, ALT_MIN_SHARE, ALT_MIN_LEN, ROLL_TOP, ROLL_MAX_ROWS, key_fingers,
    is_alternation, is_roll, alternation_share, alternation_words, roll_targets,
)
from core.trainer.stats import (  # noqa: F401
    STATS_FILE, STAT_FIELDS, MIN_SAMPLES, WEAK_TOP, LEVEL_UP_LINES, LEVEL_UP_ACCURACY, LEVEL_UP_SPREAD, LEVEL_UP_WPM,
    WORD_COUNTS, DEFAULT_WORDS, _stats_path, load_stats, _clean, save_stats, IMPORTED_FILE, device_id,
    load_imported, save_imported, clear_imported, combined_stats, merge_stats, weak_letters,
    next_word_count, should_level_up,
)
from core.trainer.history import (  # noqa: F401
    HISTORY_FILE, HISTORY_MAX, HISTORY_MODES, HISTORY_MAX_CPM, CURVE_MAX, LAST_RUN_EMPTY, ALL_RUNS_EMPTY,
    WORD_CHARS, UNITS, wpm_factor, run_speed, run_curve,
    speed_curve, _number, clean_history, next_run_index, history_record, _r0, last_run_caption,
    all_runs_caption, _history_path, _read_history_file, _write_history_file, run_by_index, load_history,
    append_history, clear_history,
)
from core.trainer.translate import (  # noqa: F401
    SHIFT_MASK, LOCK_MASK, _ROWS, X11_KEYCODES, WIN_VK, BY_CHAR, ALTGR_MASK, SPACE_KEYCODE, key_outputs,
    can_translate, Translator, _caps_applies, as_is, fit,
    CORNE_KEYBOARD, _key_levels, CharTranslator, load_corne_keyboard, save_corne_keyboard,
)
from core.trainer.fading import (  # noqa: F401
    FADE_FILE, FADE_MODES, FADE_STEPS, VISIBILITY, next_fade_mode, learn, letter_step, load_fading, save_fading,
    FADE_SPEEDS, FADE_WPM, start_fade_wpm, BOARD_LINES, BOARD_ACCURACY, BOARD_SPREAD, next_fade_wpm, advance, board_step_up,
)
from core.trainer.session import MIN_ELAPSED_S, PAUSE_S, Session  # noqa: F401


