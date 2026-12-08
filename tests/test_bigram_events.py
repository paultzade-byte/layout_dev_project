"""bigram_events / position_events — розклад штрафу на ваги moves (для «Учня»)."""
import numpy as np
import pytest

from config.main_config import geometry_config, load_moves
from core.layout_factory import build_layout
from core.scorer import MovementScoringEngine


@pytest.fixture(scope="module", params=["corne_42", "generic_105_alpha", "dactyl"])
def engine(request):
    layout = build_layout(geometry_config(request.param))
    return MovementScoringEngine(layout.keys, load_moves(request.param))


def test_events_sum_to_bigram_table(engine):
    table = engine._position_tables["bigrams"]
    p = len(engine._pos.row)
    for p1 in range(p):
        for p2 in range(p):
            got = {field: 0.0 for field in table}
            for e in engine.bigram_events(p1, p2):
                got[e["field"]] += engine.moves_value(e["leaf"]) * e["coeff"]
            for field, values in table.items():
                assert got[field] == pytest.approx(values[p1 * p + p2], abs=1e-9), (p1, p2, field)


def test_alternation_has_no_events(engine):
    left = np.flatnonzero(engine._pos.hand == 0)[0]
    right = np.flatnonzero(engine._pos.hand == 1)[0]
    assert engine.bigram_events(int(left), int(right)) == []


def test_position_events_match_effort(engine):
    for p in range(len(engine._pos.row)):
        ev = engine.position_events(p)
        assert ev["effort"] == pytest.approx(engine._pos_effort[p])
        for path, value in ev["factors"].items():
            assert engine.moves_value(path) == value
