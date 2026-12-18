"""Константи головного вікна: режими (порядок, фічафлаг Dactyl), шкала штрафу, підказки повзунків, NEW_LOOK."""

from config.main_config import YCUKEN_GEOMETRIES  # noqa: F401  (`default` позицій = ЙЦУКЕН; geometry.json `ycuken`)
from core import features
from pathlib import Path
from uiux.theme import DEFAULT_SKIN, SKIN


ZMK_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts" / "zmk"   # uiux/app_parts/ -> корінь репо


# порядок кнопок перемикача: спершу «Звичайна» (для більшості людей)
GEOMETRIES_ORDER = ["generic_105_alpha", "generic_105_iso", "corne_42", "dactyl"]


def geometry_enabled(name: str) -> bool:
    """Режим доступний: Dactyl — лише з фічафлагом dactyl (core/features.py), інакше «незабаром»."""
    return name != "dactyl" or features.enabled("dactyl")


# режим, у якому є шари клавіатури і запис по USB (ZMK Studio)
ZMK_GEOMETRY = "corne_42"


# штраф показується в тій самій шкалі, що й у scripts/ (x1e8)
SCORE_SCALE = 1e8


# нові скіни (не «Ностальгія»): емблема й назва зверху, файли — у меню-піктограмі, нижній ряд —
# [Start][Reheat] … [Тренування] по центру … [На клаву][З клави]
NEW_LOOK = SKIN != DEFAULT_SKIN


HEAT_TITLES = {"freq": "частота натискань, %", "pain": "незручність, % штрафу"}




TITLE_ALLOWANCE = 70  # заголовок вікна + панель задач, px


# Підказки при наведенні (uiux/tooltip.py): «мануал мало хто читає»
KNOB_TIPS = {
    "home_row": "Наскільки тримати часті літери в домашньому (середньому) ряду, "
                "де пальці лежать у спокої.",
    "vertical": "Штраф, коли один палець набирає дві літери підряд з різних рядів "
                "(палець «стрибає» вгору-вниз).",
    "pinky": "Наскільки розвантажувати мізинці — найслабші пальці.",
    "alternation": "Ліворуч — більше перекатів (кілька літер підряд однією рукою), "
                   "праворуч — частіше чергувати руки.",
    "closeness": "Тримати літери ближче до звичних місць ЙЦУКЕН, щоб легше перевчитись. "
                 "Галочка вмикає, повзунок — наскільки сильно.",
}
