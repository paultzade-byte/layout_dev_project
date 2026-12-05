import random

from config.main_config import geometry_config, load_moves
from core.layout_factory import build_layout
from core.scorer import UNSCORED_CHARS, MovementScoringEngine

TOLERANCE = 1e-9


def test_delta_matches_full_score(geometry_name, engines):
    """Те саме, що scripts/check_delta.py, коротше — для обох геометрій."""
    engine = engines(geometry_name)
    layout = build_layout(geometry_config(geometry_name))
    mutable = [k for k in layout.keys if k.char and len(k.char) == 1]
    rng = random.Random(7)
    engine.load(layout.keys)
    for _ in range(150):
        keys = rng.sample(mutable, rng.choice([2, 2, 3, 4]))
        old = [k.char for k in keys]
        for key, char in zip(keys, old[1:] + old[:1]):
            key.char = char
        delta = engine.try_layout(layout.keys)
        full = engine.update_layout(layout.keys).score().total_penalty
        assert abs(delta - full) / abs(full) < TOLERANCE
        if rng.random() < 0.4:
            engine.accept()
        else:
            for key, char in zip(keys, old):
                key.char = char


def test_enter_is_never_scored(statistic):
    """Enter не оцінюється навіть на розкладці і з будь-якою частотою."""
    assert "\n" in UNSCORED_CHARS
    layout = build_layout(geometry_config("corne_42"))
    free = next(k for k in layout.keys if not k.char)
    free.char, free.is_frozen = "\n", False
    moves = load_moves("corne_42")
    noisy = {name: dict(table) for name, table in statistic.items()}
    noisy["unigrams"]["\n"] = 1e12
    noisy["bigrams"]["а\n"] = 1e12
    noisy["trigrams"]["а\nо"] = 1e12
    noisy["skipgrams"]["\nо"] = 1e12

    base = MovementScoringEngine(layout.keys, moves).prepare_statistics(statistic).score()
    with_enter = MovementScoringEngine(layout.keys, moves).prepare_statistics(noisy).score()
    assert base.total_penalty == with_enter.total_penalty


def _bigram_cost(engine, keys_by_char, a, b, field):
    """Штраф за одиницю частоти біграми a->b (за позиціями ЙЦУКЕН-літер)."""
    p = len(engine._pos.row)
    i, j = engine._pos_index[keys_by_char[a]], engine._pos_index[keys_by_char[b]]
    return float(engine._position_tables["bigrams"][field][i * p + j])


def _ansi_engine():
    geometry = geometry_config("generic_105_alpha")
    layout = build_layout(geometry)
    by_char = {k.char: k.position_id for k in layout.keys if k.char}
    return MovementScoringEngine(layout.keys, load_moves("generic_105_alpha")), by_char


def test_ansi_row_stagger_is_not_stretch():
    """Сходинка рядів ANSI сама по собі не розтяг: В(home)+М(bottom) —
    сусідні пальці на своїх колонках (dx 1.5), бонус сусідніх пальців є."""
    engine, by_char = _ansi_engine()
    for a, b in (("в", "м"), ("у", "м"), ("о", "б"), ("л", "ю"), ("й", "ч")):
        assert _bigram_cost(engine, by_char, a, b, "stretch_penalty") == 0.0, a + b
    assert _bigram_cost(engine, by_char, "в", "м", "finger_alternation_penalty") < 0


def test_ansi_stretch_hidden_by_stagger_is_counted():
    """Справжній розтяг, який стаггер маскує (dx лише 1.25): дотична колонка
    вказівного з середнім в іншому ряду — Е(top)+С(bottom), Т(bottom)+Ш(top)."""
    engine, by_char = _ansi_engine()
    for a, b in (("е", "с"), ("т", "ш")):
        assert _bigram_cost(engine, by_char, a, b, "stretch_penalty") > 0, a + b
        assert _bigram_cost(engine, by_char, a, b, "finger_alternation_penalty") >= 0, a + b


def test_ansi_same_finger_column_by_finger_not_by_x():
    """Нижня клавіша ANSI рівно на 0.5 u від двох домашніх: А->М — вертикаль
    (своя колонка), П->М — діагональ (з дотичної), як на спліті."""
    engine, by_char = _ansi_engine()
    sf = load_moves("generic_105_alpha")["same_finger"]
    finger = load_moves("generic_105_alpha")["base_effort"]["finger_multiplier"]["index"]
    vertical = _bigram_cost(engine, by_char, "а", "м", "sfb_penalty") / finger
    diagonal = _bigram_cost(engine, by_char, "п", "м", "sfb_penalty") / finger
    # вага класу x поправка на фізичну відстань (distance_mult): П->М коротка
    # діагональ (0.5 u убік) — ×0.79
    assert 0.7 < vertical / sf["vertical"] < 1.3
    assert 0.7 < diagonal / sf["diagonal_down"] < 1.3


def test_split_geometries_unaffected_by_column_deviation(geometry_name):
    """На спліті x = col: зсув від своєї колонки = різниця колонок, тож
    _column_deviation не змінює ні колонку SFB, ні розтяг."""
    geometry = geometry_config(geometry_name)
    if any("x" in p for p in geometry["positions"]):
        return
    layout = build_layout(geometry)
    engine = MovementScoringEngine(layout.keys, load_moves(geometry_name))
    for key, dev in zip(layout.keys, engine._pos.dev):
        if key.home_col == 1:
            assert dev == 0.0
