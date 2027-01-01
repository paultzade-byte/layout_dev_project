"""Статистика по літерах між сесіями (trainer_stats.json), імпорт з інших пристроїв, слабкі літери, рівень."""

from __future__ import annotations

import json
import math
from config.paths import user_data_dir
from pathlib import Path


WEAK_TOP = 3             # скільки найслабших літер підсилювати


STATS_FILE = "trainer_stats.json"


STAT_FIELDS = ("hits", "misses", "ms", "timed")   # лічильники запису літери


MIN_SAMPLES = 15         # менше натискань літери — в «слабкі» не беремо


LEVEL_UP_LINES = 3       # «Сам підвищуй»: стільки останніх рядків рівня


LEVEL_UP_ACCURACY = 95.0  # ... кожен з точністю не нижче, %


LEVEL_UP_SPREAD = 0.2    # ... і швидкість стабільна: (макс - мін) / середнє


LEVEL_UP_WPM = 40.0      # ... і в середньому не нижча, сл/хв (автор, 2027-01-01: на 16 нова літера — зарано)


WORD_COUNTS = (10, 20, 30, 40, 50)   # «Слова»: скільки слів у рядку (кнопка-лічильник по колу)


DEFAULT_WORDS = 10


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


def should_level_up(lines: list[tuple[float, float, float]]) -> bool:
    """«Сам підвищуй»: останні LEVEL_UP_LINES рядків (зн/хв, точність, сл/хв) поточного рівня — кожен з
    точністю ≥ LEVEL_UP_ACCURACY, середня швидкість ≥ LEVEL_UP_WPM сл/хв і стабільна (розкид ≤ LEVEL_UP_SPREAD)."""
    if len(lines) < LEVEL_UP_LINES:
        return False
    last = lines[-LEVEL_UP_LINES:]
    cpms = [c for c, _, _ in last]
    mean = sum(cpms) / len(cpms)
    return (all(a >= LEVEL_UP_ACCURACY for _, a, _ in last) and mean > 0
            and sum(w for _, _, w in last) / len(last) >= LEVEL_UP_WPM
            and (max(cpms) - min(cpms)) / mean <= LEVEL_UP_SPREAD)
