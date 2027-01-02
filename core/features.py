"""Фічафлаги: незавершені функції сховані, щоб збірку з main можна було віддавати людям.

Джерело — config/features.json ({"назва": true/false}); немає файлу чи зіпсований — усе вимкнено.
Змінна середовища UKR_FEATURES перекриває: "all" — усе, "skins,dactyl" — перелічене (розробка, тести).

- skins       — скіни (редизайн 2026-12-12): вимкнено — завжди «Ностальгія», без шестерні ⚙ і «Вигляду» у вебі;
- hand_select — «Руки ▾» (однією рукою, core/personal.py): вимкнено — «незабаром»;
- dactyl      — режим Dactyl: вимкнено — кнопка неактивна («незабаром»), запам'ятований режим не відновлюється;
- calibration — «Учень» → «Калібрування» у тренажері (docs/CALIBRATOR_REQUIREMENTS.md §14): вимкнено — «незабаром»;
- finger_strength — вікно «Пальці» (сила кожного пальця 0..5, core/personal.py): вимкнено — «незабаром»,
  збережені сили не діють;
- fading      — «Затінення» схеми в тренажері (core/trainer/fading.py), експеримент: вимкнено — кнопки нема.
"""

import json
import os

FLAGS = ("skins", "hand_select", "dactyl", "calibration", "finger_strength", "fading")
COMING_SOON = "незабаром"


def _from_file() -> dict:
    try:
        from config.paths import CONFIG_DIR
        data = json.loads((CONFIG_DIR / "features.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, ImportError):
        return {}
    return data if isinstance(data, dict) else {}


def enabled(name: str) -> bool:
    """Чи увімкнено функцію name (одна з FLAGS; інша назва — KeyError, щоб не схибити в написанні)."""
    if name not in FLAGS:
        raise KeyError(name)
    env = os.environ.get("UKR_FEATURES")
    if env is not None:
        on = {s.strip() for s in env.split(",") if s.strip()}
        return "all" in on or name in on
    return _from_file().get(name) is True


def coming_soon(text: str) -> str:
    """Підпис/підказка вимкненої функції: «… (незабаром)»."""
    return f"{text} ({COMING_SOON})"
