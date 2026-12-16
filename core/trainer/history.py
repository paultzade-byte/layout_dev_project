"""Історія забігів (графіки «Графіки»): запис, очищення, підписи, крива швидкості."""

from __future__ import annotations

import json
import math
from config.paths import user_data_dir
from pathlib import Path


HISTORY_FILE = "trainer_history.json"   # результати дописаних рядків (графік «Усі прогони»)


HISTORY_MAX = 5000       # записів на геометрію (старіші відкидаються)


HISTORY_MODES = ("words", "ngrams", "alternation", "rolls", "quotes", "own", "letters")


HISTORY_MAX_CPM = 3000.0


CURVE_MAX = 60           # точок кривої «Останнього прогону» в записі (слів у рядку ≤ 50)


WORD_CHARS = 6.0         # знаків на слово з пробілом — для старих записів без "w" (середнє слово ≈ 5 літер)


UNITS = {"cpm": "зн/хв", "wpm": "сл/хв"}   # одиниці графіків


LAST_RUN_EMPTY = "Допиши рядок — тут буде, як мінялась швидкість від слова до слова."


ALL_RUNS_EMPTY = "Кожен дописаний рядок — точка тут."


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
    """Недовірені дані -> [{"i", "t", "cpm", "acc", "mode", "n", "c"[, "w"]}]: лише записи з правильними типами,
    скінченні числа ≥ 0, cpm ≤ HISTORY_MAX_CPM, acc ≤ 100; i — номер прогону (ціле ≥ 1), c — швидкість
    по словах (≤ CURVE_MAX чисел; бите — порожньо); w — слів у рядку (ціле 1..n; бите чи нема — без w,
    як у старих записах); останні HISTORY_MAX."""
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
        item = {"i": i, "t": t, "cpm": round(float(cpm), 1), "acc": round(float(acc), 1),
                "mode": mode, "n": n, "c": [round(float(v), 1) for v in c]}
        w = rec.get("w")
        if isinstance(w, int) and not isinstance(w, bool) and 1 <= w <= n:
            item["w"] = w
        out.append(item)
    return out[-HISTORY_MAX:]


def next_run_index(history: list[dict]) -> int:
    """Номер наступного прогону: найбільший наявний + 1 (порожньо — 1)."""
    return max((r["i"] for r in history), default=0) + 1


def history_record(cpm: float, acc: float, mode: str, n: int, now: float | None = None,
                   curve=(), i: int = 1, words: int = 0) -> dict:
    """Запис дописаного рядка для історії (номер i ставить append_history); words — слів у рядку."""
    import time
    rec = {"i": int(i), "t": int(time.time() if now is None else now), "cpm": round(float(cpm), 1),
           "acc": round(float(acc), 1), "mode": mode, "n": int(n),
           "c": [round(float(v), 1) for v in list(curve)[:CURVE_MAX]]}
    if 1 <= words <= n:
        rec["w"] = int(words)
    return rec


def wpm_factor(rec: dict) -> float:
    """зн/хв × це = сл/хв для прогону: слів / знаків його рядка (старий запис без "w" — 1 / WORD_CHARS)."""
    w, n = rec.get("w"), rec.get("n")
    return w / n if w and n else 1.0 / WORD_CHARS


def run_speed(rec: dict, unit: str = "cpm") -> float:
    """Швидкість рядка прогону в одиницях unit ("cpm" / "wpm")."""
    return rec["cpm"] * wpm_factor(rec) if unit == "wpm" else rec["cpm"]


def run_curve(rec: dict, unit: str = "cpm") -> list[float]:
    """Крива по словах прогону в одиницях unit."""
    f = wpm_factor(rec) if unit == "wpm" else 1.0
    return [v * f for v in rec.get("c") or []]


def _r0(x: float) -> int:
    """Округлення як Math.round у JS (.5 — вгору), щоб підписи збігались з вебом."""
    import math
    return math.floor(x + 0.5)


def last_run_caption(rec: dict | None, unit: str = "cpm") -> str:
    """Підпис графіка «Останній прогін» (однаковий у десктопі й вебі)."""
    if not rec or not rec.get("c"):
        return LAST_RUN_EMPTY
    c = run_curve(rec, unit)
    return (f"Прогін №{rec['i']} · слів {len(c)} · рядок {_r0(run_speed(rec, unit))} · найшвидше {_r0(max(c))}"
            f" · найповільніше {_r0(min(c))} {UNITS[unit]}")


def all_runs_caption(history: list[dict], k: int = 10, unit: str = "cpm") -> str:
    """Підпис графіка «Усі прогони» (однаковий у десктопі й вебі)."""
    if not history:
        return ALL_RUNS_EMPTY
    speeds = [run_speed(r, unit) for r in history]
    last = speeds[-k:]
    return (f"Прогонів: {len(speeds)} (№{history[0]['i']}–{history[-1]['i']}) · середнє"
            f" {_r0(sum(last) / len(last))} (останні {len(last)}) · найкраще {_r0(max(speeds))} {UNITS[unit]}")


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
