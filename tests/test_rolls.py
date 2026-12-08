"""Що таке перекат: сусідні пальці однієї руки (і безіменний+мізинець теж),
але не перескок через ряд (нижній <-> верхній). Однаково в метриці, тренажері й моделі."""
import pytest

from config.main_config import geometry_config, load_moves
from core import trainer as T
from core.layout_factory import build_layout
from core.metrics import layout_metrics
from core.scorer import MovementScoringEngine

# Corne, ліва рука: ж — мізинець верх, б — безіменний верх, у — середній верх,
# ʼ — мізинець низ (зовнішня), ь — середній низ, д — вказівний верх, к — вказівний дім
PLACE = {"ж": 0, "б": 1, "у": 2, "д": 3, "к": 9, "ь": 13, "'": 38}


def _layout():
    layout = build_layout(geometry_config("corne_42"))
    taken = {pid: ch for ch, pid in PLACE.items()}
    for key in layout.keys:
        if key.position_id in taken:
            key.char = taken[key.position_id]
        elif key.char in PLACE:
            key.char = ""
    return layout


def _stat(pair):
    return {"unigrams": {c: 1.0 for c in pair}, "bigrams": {pair: 1.0},
            "trigrams": {}, "skipgrams": {}, "words": {}}


@pytest.mark.parametrize("pair, roll", [
    ("жб", True), ("бж", True),      # мізинець + безіменний в одному ряду — перекат
    ("бу", True), ("уд", True),
    ("ук", True),                    # верх -> дім: сусідні ряди — перекат
    ("б'", False), ("'б", False),    # безіменний верх <-> мізинець низ: через ряд
    ("ьд", False), ("дь", False),    # середній низ <-> вказівний верх: через ряд
])
def test_roll_definition(pair, roll):
    layout = _layout()
    rolls = layout_metrics(layout.keys, _stat(pair))["rolls"]
    assert rolls == (100.0 if roll else 0.0)
    fingers = T.key_fingers({k.position_id: k.char for k in layout.keys}, geometry_config("corne_42"))
    assert T.is_roll(pair, fingers) is roll


@pytest.mark.parametrize("pair", ["ьд", "дь"])
def test_no_roll_bonus_across_rows(pair):
    """Модель: бонус сусідніх пальців (brother_finger < 0) за перескок через ряд не дається."""
    layout = _layout()
    moves = load_moves("corne_42")
    assert moves["finger_alternation"]["brother_finger"] < 0
    skip = MovementScoringEngine(layout.keys, moves).prepare_statistics(_stat(pair)).score()
    same_row = MovementScoringEngine(layout.keys, moves).prepare_statistics(_stat("уд")).score()
    assert skip.finger_alternation_penalty == 0.0
    assert same_row.finger_alternation_penalty < 0.0


@pytest.mark.parametrize("pair, sign", [
    ("жб", -1), ("бж", -1),          # мізинець + безіменний в одному ряду — бонус перекату
    ("б'", +1), ("'б", +1),          # через домашній ряд — ring_pinky_crash
])
def test_ring_pinky_roll_bonus_only_without_row_skip(pair, sign):
    layout = _layout()
    moves = load_moves("corne_42")
    got = MovementScoringEngine(layout.keys, moves).prepare_statistics(_stat(pair)).score()
    brother = MovementScoringEngine(layout.keys, moves).prepare_statistics(_stat("бу")).score()
    if sign < 0:   # бонус є, але менший, ніж у інших сусідніх пальців
        assert brother.finger_alternation_penalty < got.finger_alternation_penalty < 0
    else:
        assert got.finger_alternation_penalty > 0
