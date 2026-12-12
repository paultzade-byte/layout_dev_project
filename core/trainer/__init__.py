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


import json
import math
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from config.paths import user_data_dir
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

WEAK_TOP = 3             # скільки найслабших літер підсилювати
MIN_ELAPSED_S = 1.0      # раніше швидкість не показуємо (з двох натискань — сміття)
PAUSE_S = 3.0            # довша пауза між натисканнями — не рахуємо в час літери
STATS_FILE = "trainer_stats.json"
STAT_FIELDS = ("hits", "misses", "ms", "timed")   # лічильники запису літери
MIN_SAMPLES = 15         # менше натискань літери — в «слабкі» не беремо
LEVEL_UP_LINES = 3       # «Сам підвищуй»: стільки останніх рядків рівня
LEVEL_UP_ACCURACY = 95.0  # ... кожен з точністю не нижче, %
LEVEL_UP_SPREAD = 0.2    # ... і швидкість стабільна: (макс - мін) / середнє
WORD_COUNTS = (10, 20, 30, 40, 50)   # «Слова»: скільки слів у рядку (кнопка-лічильник по колу)
DEFAULT_WORDS = 10
HISTORY_FILE = "trainer_history.json"   # результати дописаних рядків (графік «Усі прогони»)
HISTORY_MAX = 5000       # записів на геометрію (старіші відкидаються)
HISTORY_MODES = ("words", "ngrams", "alternation", "rolls", "quotes", "own")
HISTORY_MAX_CPM = 3000.0
CURVE_MAX = 60           # точок кривої «Останнього прогону» в записі (слів у рядку ≤ 50)
LAST_RUN_EMPTY = "Допиши рядок — тут буде, як мінялась швидкість від слова до слова."
ALL_RUNS_EMPTY = "Кожен дописаний рядок — точка тут."

SHIFT_MASK = 0x01         # біт Shift у event.state (X11 і Windows)
LOCK_MASK = 0x02          # біт Caps Lock у event.state (X11 і Windows)


# ----------------------------------------------------------------------
# Статистика по літерах між сесіями
# ----------------------------------------------------------------------
def _stats_path() -> Path:
    return user_data_dir() / STATS_FILE


def load_stats(geometry_name: str) -> dict:
    """{літера: {"hits", "misses", "ms", "timed"}} для геометрії (порожньо, якщо файлу нема)."""
    try:
        data = json.loads(_stats_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    stats = data.get(geometry_name, {}) if isinstance(data, dict) else {}
    return _clean(stats)


def _clean(stats) -> dict:
    """Лише {літера: {hits, misses, ms, timed}} зі скінченних чисел ≥ 0."""
    if not isinstance(stats, dict):
        return {}
    out = {}
    for ch, rec in stats.items():   # биті записи (не dict, лічильник не число) — відкидаємо
        if not isinstance(rec, dict):
            continue
        rec = {f: rec.get(f, 0) for f in STAT_FIELDS}
        if all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0
               for v in rec.values()):   # Infinity / NaN у JSON — теж биті
            out[ch] = rec
    return out


def save_stats(geometry_name: str, stats: dict) -> None:
    try:
        data = json.loads(_stats_path().read_text(encoding="utf-8"))
        data = data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        data = {}
    data[geometry_name] = stats
    try:
        _stats_path().write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


IMPORTED_FILE = "trainer_stats_imported.json"   # статистика з інших пристроїв (веб-тренажер)


def device_id() -> str:
    """Випадковий ідентифікатор цього комп'ютера (settings.json) — щоб телефон тримав його
    натискання окремо і повторне перенесення їх не подвоювало."""
    import secrets
    from config import settings
    dev = settings.load().get("device_id")
    if not (isinstance(dev, str) and len(dev) == 8 and all(c in "0123456789abcdef" for c in dev)):
        dev = secrets.token_hex(4)
        settings.save(device_id=dev)
    return dev


def load_imported(geometry_name: str) -> dict:
    """{пристрій: {"n": підпис, "s": {літера: запис}}} — отримане з інших пристроїв для геометрії."""
    try:
        data = json.loads((user_data_dir() / IMPORTED_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    devices = data.get(geometry_name) if isinstance(data, dict) else None
    out = {}
    for dev, item in (devices or {}).items() if isinstance(devices, dict) else ():
        if isinstance(item, dict) and isinstance(item.get("n"), str) and isinstance(item.get("s"), dict):
            out[dev] = {"n": item["n"], "s": _clean(item["s"])}
    return out


def save_imported(geometry_name: str, device: str, name: str, stats: dict) -> None:
    """Статистика пристрою device для геометрії — ЗАМІНЮЄ попередню з того ж пристрою."""
    path = user_data_dir() / IMPORTED_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        data = data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        data = {}
    devices = data.get(geometry_name) if isinstance(data.get(geometry_name), dict) else {}
    devices[device] = {"n": name, "s": stats}
    data[geometry_name] = devices
    try:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def clear_imported(geometry_name: str) -> None:
    path = user_data_dir() / IMPORTED_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if isinstance(data, dict) and data.pop(geometry_name, None) is not None:
        try:
            path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass


def combined_stats(own: dict, imported: dict) -> dict:
    """Свої + з усіх інших пристроїв (для «слабких літер»); на диск не пишеться."""
    out = {ch: dict(rec) for ch, rec in own.items()}
    for item in imported.values():
        for ch, rec in item["s"].items():
            acc = out.setdefault(ch, {f: 0 for f in STAT_FIELDS})
            for f in STAT_FIELDS:
                acc[f] += rec.get(f, 0)
    return out


def merge_stats(stats: dict, session: "Session") -> dict:
    """Додає натискання сесії до статистики (на місці; повертає її ж)."""
    for ch in set(session.hits) | set(session.misses):
        rec = stats.setdefault(ch, {"hits": 0, "misses": 0, "ms": 0, "timed": 0})
        rec["hits"] += session.hits[ch]
        rec["misses"] += session.misses[ch]
        rec["ms"] += round(session.time_ms[ch])
        rec["timed"] += session.timed[ch]
    return stats


def weak_letters(stats: dict, letters=None, n: int = 5) -> list[tuple[str, float, float | None]]:
    """Найслабші літери: [(літера, точність %, середній час мс або None)], від найгіршої.
    Слабкість — частка помилок, а при рівній — повільніша. Лише з ≥ MIN_SAMPLES натискань."""
    out = []
    for ch, rec in stats.items():
        if letters is not None and ch not in letters:
            continue
        total = rec.get("hits", 0) + rec.get("misses", 0)
        if total < MIN_SAMPLES or ch == " ":
            continue
        acc = 100.0 * rec.get("hits", 0) / total
        ms = rec["ms"] / rec["timed"] if rec.get("timed") else None
        out.append((ch, acc, ms))
    slow = sorted(ms for _, _, ms in out if ms is not None)
    median = slow[len(slow) // 2] if slow else 1.0
    # бал: помилки (у % пунктах) + повільність відносно медіани (×10 = 10% повільніше ~ 1 п.п.)
    score = lambda x: (100.0 - x[1]) + (10.0 * (x[2] / median - 1.0) if x[2] else 0.0)
    return sorted(out, key=score, reverse=True)[:n]


def next_word_count(n) -> int:
    """Наступна кількість слів по колу 10 → 20 → … → 50 → 10; невідоме n → 10."""
    if n in WORD_COUNTS and not isinstance(n, bool):
        return WORD_COUNTS[(WORD_COUNTS.index(n) + 1) % len(WORD_COUNTS)]
    return DEFAULT_WORDS


def speed_curve(text: str, stamps: list[float]) -> list[float]:
    """Точки графіка «Останній прогін»: швидкість (зн/хв) по словах. Межі — пробіли тексту
    (пробіл належить слову перед ним) і останній набраний знак; час — від першого знака
    (stamps[i] — час правильного натискання знака i). Відрізок коротший за 0,05 с — без точки."""
    if len(stamps) < 2:
        return []
    last = len(stamps) - 1
    bounds = [i for i, ch in enumerate(text[:last]) if ch == " " and i > 0] + [last]
    out, prev = [], 0
    for b in bounds:
        chars, dt = b - prev, stamps[b] - stamps[prev]
        if chars >= 1 and dt >= 0.05:
            out.append(round(60.0 * chars / dt, 1))
        prev = b
    return out


# ----------------------------------------------------------------------
# Історія прогонів (графік «Усі прогони»)
# ----------------------------------------------------------------------
def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0


def clean_history(data) -> list[dict]:
    """Недовірені дані -> [{"i", "t", "cpm", "acc", "mode", "n", "c"}]: лише записи з правильними типами,
    скінченні числа ≥ 0, cpm ≤ HISTORY_MAX_CPM, acc ≤ 100; i — номер прогону (ціле ≥ 1), c — швидкість
    по словах (≤ CURVE_MAX чисел; бите — порожньо); останні HISTORY_MAX."""
    if not isinstance(data, list):
        return []
    out = []
    for rec in data:
        if not isinstance(rec, dict):
            continue
        i, t, cpm, acc, mode, n = (rec.get(k) for k in ("i", "t", "cpm", "acc", "mode", "n"))
        if not (isinstance(i, int) and _number(i) and i >= 1
                and isinstance(t, int) and _number(t) and _number(cpm) and cpm <= HISTORY_MAX_CPM
                and _number(acc) and acc <= 100 and mode in HISTORY_MODES
                and isinstance(n, int) and _number(n)):
            continue
        c = rec.get("c")
        if not (isinstance(c, list) and len(c) <= CURVE_MAX
                and all(_number(v) and v <= HISTORY_MAX_CPM for v in c)):
            c = []
        out.append({"i": i, "t": t, "cpm": round(float(cpm), 1), "acc": round(float(acc), 1),
                    "mode": mode, "n": n, "c": [round(float(v), 1) for v in c]})
    return out[-HISTORY_MAX:]


def next_run_index(history: list[dict]) -> int:
    """Номер наступного прогону: найбільший наявний + 1 (порожньо — 1)."""
    return max((r["i"] for r in history), default=0) + 1


def history_record(cpm: float, acc: float, mode: str, n: int, now: float | None = None,
                   curve=(), i: int = 1) -> dict:
    """Запис дописаного рядка для історії (номер i ставить append_history)."""
    import time
    return {"i": int(i), "t": int(time.time() if now is None else now), "cpm": round(float(cpm), 1),
            "acc": round(float(acc), 1), "mode": mode, "n": int(n),
            "c": [round(float(v), 1) for v in list(curve)[:CURVE_MAX]]}


def _r0(x: float) -> int:
    """Округлення як Math.round у JS (.5 — вгору), щоб підписи збігались з вебом."""
    import math
    return math.floor(x + 0.5)


def last_run_caption(rec: dict | None) -> str:
    """Підпис графіка «Останній прогін» (однаковий у десктопі й вебі)."""
    if not rec or not rec.get("c"):
        return LAST_RUN_EMPTY
    c = rec["c"]
    return (f"Прогін №{rec['i']} · слів {len(c)} · рядок {_r0(rec['cpm'])} · найшвидше {_r0(max(c))}"
            f" · найповільніше {_r0(min(c))} зн/хв")


def all_runs_caption(history: list[dict], k: int = 10) -> str:
    """Підпис графіка «Усі прогони» (однаковий у десктопі й вебі)."""
    if not history:
        return ALL_RUNS_EMPTY
    cpms = [r["cpm"] for r in history]
    last = cpms[-k:]
    return (f"Прогонів: {len(cpms)} (№{history[0]['i']}–{history[-1]['i']}) · середнє"
            f" {_r0(sum(last) / len(last))} (останні {len(last)}) · найкраще {_r0(max(cpms))} зн/хв")


def _history_path() -> Path:
    return user_data_dir() / HISTORY_FILE


def _read_history_file() -> dict | None:
    """Вміст trainer_history.json. Файлу нема — {}. Не читається (заблокований антивірусом чи
    синхронізацією, нема прав) — None: тоді не перезаписуємо, щоб не стерти історію. Битий
    (не JSON чи не словник) — відкладаємо в .bad і починаємо з порожнього."""
    path = _history_path()
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        data = None
    if isinstance(data, dict):
        return data
    try:
        path.replace(path.with_name(path.name + ".bad"))
    except OSError:
        return None
    return {}


def _write_history_file(data: dict) -> None:
    """Атомарно: тимчасовий файл поруч, потім заміна (обрив посеред запису не псує історію)."""
    import os
    path = _history_path()
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass


def run_by_index(history: list[dict], i: int) -> dict | None:
    """Прогін з номером i (для «протестуй десктоп»: scripts/trainer_runs.py --run i)."""
    return next((r for r in history if r["i"] == i), None)


def load_history(geometry_name: str) -> list[dict]:
    """Прогони геометрії, від найстаршого (порожньо, якщо файлу нема чи він битий)."""
    return clean_history((_read_history_file() or {}).get(geometry_name))


def append_history(geometry_name: str, record: dict) -> list[dict]:
    """Додає запис (битий — відкидається) і повертає історію геометрії після цього."""
    data = _read_history_file()
    if data is None:                 # файл є, але не читається — не затираємо його
        return clean_history([{**record, "i": 1}])
    old = clean_history(data.get(geometry_name))
    hist = clean_history(old + [{**record, "i": next_run_index(old)}])
    data[geometry_name] = hist
    _write_history_file(data)
    return hist


def clear_history(geometry_name: str) -> None:
    data = _read_history_file()
    if data is not None and data.pop(geometry_name, None) is not None:
        _write_history_file(data)


def should_level_up(lines: list[tuple[float, float]]) -> bool:
    """«Сам підвищуй»: останні LEVEL_UP_LINES рядків поточного рівня — кожен з точністю
    ≥ LEVEL_UP_ACCURACY і швидкість стабільна (розкид ≤ LEVEL_UP_SPREAD від середньої)."""
    if len(lines) < LEVEL_UP_LINES:
        return False
    last = lines[-LEVEL_UP_LINES:]
    cpms = [c for c, _ in last]
    mean = sum(cpms) / len(cpms)
    return (all(a >= LEVEL_UP_ACCURACY for _, a in last) and mean > 0
            and (max(cpms) - min(cpms)) / mean <= LEVEL_UP_SPREAD)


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
