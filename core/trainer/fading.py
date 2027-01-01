"""Затінення схеми клавіатури: підказка зникає сходинками, коли людина вже знає клавіші. Без Tk.

Стає доступним, коли рядок набрано від FADE_CPM зн/хв (fade_open), і темнішає лише після таких рядків.
Два види (FADE_MODES): "all" — блідне вся клавіатура, окремий рівень 0..FADE_STEPS (board_step_up);
"letters" — літери по черзі, від найчастішої до найрідкіснішої (advance): за рядок починає бліднути щонайбільше
одна нова, вже розпочаті йдуть на сходинку далі, а літера, що збоїть, проявляється.

Обидва стартують з повністю видимої клавіатури: загальна статистика (trainer_stats.json) не враховується,
свій запис — trainer_fading.json: {геометрія: {"level": n, "letters": {літера: {n, acc, ms, key, step, started}}}}.
key — id клавіші: літеру переставили — запис недійсний, на новому місці її знову видно.
"""

from __future__ import annotations

import json
import math

from config.paths import user_data_dir
from core.trainer.stats import LEVEL_UP_LINES, MIN_SAMPLES, should_level_up

FADE_FILE = "trainer_fading.json"
FADE_MODES = ("off", "all", "letters")
VISIBILITY = (1.0, 0.65, 0.4, 0.2, 0.0)   # сходинка -> яка частка кольору клавіші лишається
FADE_STEPS = len(VISIBILITY) - 1

RECENT = 0.08                # вага одного натискання в ковзному середньому (~12 останніх)
FADE_CPM = 60                # зн/хв: від цієї швидкості затінення доступне і росте
ACC_KNOWN, ACC_LOST = 90.0, 80.0    # точність літери, %: від якої блідне; нижче якої проявляється
MS_KNOWN, MS_LOST = 60000 / FADE_CPM, 90000 / FADE_CPM   # те саме за часом до літери, мс


def next_fade_mode(mode: str) -> str:
    return FADE_MODES[(FADE_MODES.index(mode) + 1) % len(FADE_MODES)] if mode in FADE_MODES else FADE_MODES[0]


def _blend(old: float | None, new: float, count: int, seen: int) -> float:
    """Ковзне середнє: count нових натискань після seen (спочатку — звичайне середнє)."""
    if old is None:
        return new
    return old + (new - old) * max(1 - (1 - RECENT) ** count, count / (seen + count))


def learn(letters: dict, session, places: dict[str, int]) -> dict:
    """Додає натискання сесії до записів letters (на місці). places — {літера: id клавіші}."""
    for ch in set(session.hits) | set(session.misses):
        if ch not in places:
            continue
        rec = letters.get(ch)
        if rec is None or rec["key"] != places[ch]:
            rec = letters[ch] = {"n": 0, "acc": None, "ms": None, "key": places[ch], "step": 0, "started": False}
        hits, timed = session.hits[ch], session.timed[ch]
        count = hits + session.misses[ch]
        rec["acc"] = round(_blend(rec["acc"], 100.0 * hits / count, count, rec["n"]), 2)
        if timed:
            rec["ms"] = round(_blend(rec["ms"], session.time_ms[ch] / timed, timed, rec["n"]), 1)
        rec["n"] += count
    return letters


def letter_step(rec: dict | None, key: int | None) -> int:
    """Сходинка затінення літери (0 — видно повністю)."""
    return rec["step"] if rec and rec["key"] == key else 0


def _known(rec: dict) -> bool:
    return (rec["n"] >= MIN_SAMPLES and rec["acc"] >= ACC_KNOWN
            and rec["ms"] is not None and rec["ms"] <= MS_KNOWN)


def _lost(rec: dict) -> bool:
    return rec["acc"] < ACC_LOST or (rec["ms"] is not None and rec["ms"] > MS_LOST)


def advance(letters: dict, typed, order: list[str], places: dict[str, int], cpm: float) -> None:
    """Рядок дописано на швидкості cpm: сходинки літер (на місці). typed — літери цього рядка;
    order — відкриті літери від найчастішої. Нова літера починає, лише коли почали всі частіші за неї."""
    current = {ch: letters[ch] for ch in order if ch in letters and letters[ch]["key"] == places.get(ch)}
    for ch, rec in current.items():
        if ch not in typed or not rec["started"]:
            continue
        if _lost(rec):
            rec["step"] = max(0, rec["step"] - 1)
        elif cpm >= FADE_CPM and _known(rec):
            rec["step"] = min(FADE_STEPS, rec["step"] + 1)
    if cpm < FADE_CPM:
        return
    first = next((ch for ch in order if not (ch in current and current[ch]["started"])), None)
    if first in current and _known(current[first]):
        current[first].update(step=1, started=True)


def board_step_up(lines: list[tuple[float, float]]) -> bool:
    """Вся клавіатура — на сходинку блідіша: правило «Сам підвищуй», і кожен з рядків — від FADE_CPM."""
    return should_level_up(lines) and all(cpm >= FADE_CPM for cpm, _ in lines[-LEVEL_UP_LINES:])


def fade_open(history: list[dict]) -> bool:
    """Чи затінення вже доступне: хоч один дописаний рядок — від FADE_CPM зн/хв."""
    return any(run["cpm"] >= FADE_CPM for run in history)


# ----------------------------------------------------------------------
# trainer_fading.json
# ----------------------------------------------------------------------
def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0


def _clean_letter(rec) -> bool:
    return (isinstance(rec, dict) and _number(rec.get("n")) and _number(rec.get("acc"))
            and (rec.get("ms") is None or _number(rec["ms"])) and isinstance(rec.get("key"), int)
            and isinstance(rec.get("started"), bool) and rec.get("step") in range(FADE_STEPS + 1))


def _read() -> dict:
    try:
        data = json.loads((user_data_dir() / FADE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def load_fading(geometry_name: str) -> tuple[int, dict]:
    """(рівень усієї клавіатури, записи літер); нема чи зіпсоване — з повної видимості."""
    data = _read().get(geometry_name)
    data = data if isinstance(data, dict) else {}
    level, letters = data.get("level"), data.get("letters")
    if not isinstance(level, int) or isinstance(level, bool):
        level = 0
    letters = {ch: {f: rec.get(f) for f in ("n", "acc", "ms", "key", "step", "started")} for ch, rec in letters.items()
               if _clean_letter(rec)} if isinstance(letters, dict) else {}
    return max(0, min(level, FADE_STEPS)), letters


def save_fading(geometry_name: str, level: int, letters: dict) -> None:
    data = {**_read(), geometry_name: {"level": level, "letters": letters}}
    try:
        (user_data_dir() / FADE_FILE).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
