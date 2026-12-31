"""Вимкнений палець: чужа клавіша дорожча за рідну, розтяг убік, кілька стартів пошуку."""
import threading

import numpy as np
import pytest

from config.main_config import STATISTIC, geometry_config, load_moves
from core import knobs, personal
from core.layout_factory import build_layout
from core.mutator import LayoutOptimizerSA
from core.scorer import MovementScoringEngine

GEOS = ("corne_42", "generic_105_alpha", "generic_105_iso", "dactyl")
KNOBS = ({}, {"home_row": -2, "vertical": 2}, {"pinky": -2})


def setup(geo, fingers, values=None, **hand):
    p = personal.profile_from_dict({"version": 1, "hand": {
        "fingers": {k: {"strength": v} for k, v in fingers.items()}, **hand}})
    layout, _, derived = personal.personal_setup(geo, p)
    moves = personal.personal_moves(knobs.apply(load_moves(geo), values or {}, derived), p, geo)
    return layout, personal.layer_moves(moves, derived), derived


def efforts(layout, moves):
    engine = MovementScoringEngine(layout.keys, moves)
    return {k.position_id: float(engine._pos_effort[i]) for i, k in enumerate(layout.keys)}, engine


@pytest.mark.parametrize("values", KNOBS)
@pytest.mark.parametrize("missing", [f"{h}.{f}" for h in personal.HANDS for f in personal.FINGERS])
@pytest.mark.parametrize("geo", GEOS)
def test_missing_finger_never_makes_a_key_cheaper(geo, missing, values):
    base, _ = efforts(build_layout(geometry_config(geo)), knobs.apply(load_moves(geo), values))
    hand = missing.split(".")[0]
    strong = {f"{hand}.{f}": 5 for f in personal.FINGERS}
    for others, reassign in (({}, personal.DEFAULT_REASSIGN_COST), (strong, 1.0)):
        layout, moves, derived = setup(geo, {**others, missing: 0}, values, reassign_cost=reassign)
        got, _ = efforts(layout, moves)
        covered = [p["id"] for p in derived["positions"] if p.get("covers") and not p.get("layer")]
        assert covered and personal.has_missing_finger(derived)
        for pid in covered:
            assert got[pid] >= base[pid] * reassign * (1.0 if not others else 0.0) - 1e-9
            assert got[pid] >= base[pid] - 1e-9, (pid, got[pid], base[pid])


def test_default_hand_has_no_covered_keys():
    _, _, derived = setup("generic_105_alpha", {})
    assert not personal.has_missing_finger(derived)


@pytest.mark.parametrize("missing", ["left.pinky", "right.middle"])
def test_sideways_move_to_foreign_key_is_a_stretch(missing):
    layout, moves, _ = setup("generic_105_alpha", {missing: 0})
    _, engine = efforts(layout, moves)
    keys, p = layout.keys, len(layout.keys)
    seen = 0
    for a, ka in enumerate(keys):
        for b, kb in enumerate(keys):
            if (ka.hand, ka.finger, ka.row) != (kb.hand, kb.finger, kb.row) or a == b or not (ka.covers or kb.covers):
                continue
            seen += 1
            assert [e["leaf"] for e in engine.bigram_events(a, b)] == ["same_finger.lateral_pinky"]
            assert engine._position_tables["bigrams"]["sfb_penalty"][a * p + b] == pytest.approx(
                sum(engine.moves_value(e["leaf"]) * e["coeff"] for e in engine.bigram_events(a, b)))
    assert seen


def test_events_match_model_with_missing_finger():
    layout, moves, _ = setup("generic_105_alpha", {"left.pinky": 0, "right.middle": 0})
    _, engine = efforts(layout, moves)
    p, table = len(layout.keys), engine._position_tables["bigrams"]
    for a in range(p):
        assert engine.position_events(a)["effort"] == pytest.approx(engine._pos_effort[a])
        for b in range(p):
            got = dict.fromkeys(table, 0.0)
            for e in engine.bigram_events(a, b):
                got[e["field"]] += engine.moves_value(e["leaf"]) * e["coeff"]
            for field, values in table.items():
                assert got[field] == pytest.approx(values[a * p + b], abs=1e-9)


def optimizer(stop=None):
    layout, moves, _ = setup("generic_105_alpha", {"left.pinky": 0})
    movable = [k for k in layout.keys if not k.is_frozen]
    for key in movable[10:]:
        key.is_frozen = True          # менше літер — тест іде секунди
    return LayoutOptimizerSA(layout, STATISTIC, moves, config={"seed": 3, "calibration_samples": 20},
                             stop_event=stop), layout


def test_multistart_returns_best_and_keeps_frozen():
    opt, layout = optimizer()
    start, seen, results = opt.best_score, [], []
    run = opt.run_optimization

    def spy(*args, **kw):
        out = run(*args, **kw)
        results.append(opt.best_score)
        return out
    opt.run_optimization = spy
    best = opt.run_multistart(layout, 400, 4, lambda _l, s, current_iteration: seen.append((current_iteration, s)))
    assert len(results) == 4 and opt.best_score == min(results) <= start
    assert opt.engine.update_layout(best.keys).score().total_penalty == pytest.approx(opt.best_score)
    assert sorted(k.char for k in best.keys) == sorted(k.char for k in layout.keys)
    assert all(a.char == b.char for a, b in zip(best.keys, layout.keys) if b.is_frozen)
    # на екрані — завжди найкраще знайдене, лічильник ітерацій не стрибає назад
    assert all(np.diff([s for _, s in seen]) <= 1e-6) and all(np.diff([i for i, _ in seen]) >= 0)


def test_multistart_stop_returns_best_so_far():
    stop = threading.Event()
    opt, layout = optimizer(stop)
    start = opt.best_score
    best = opt.run_multistart(layout, 4000, 4, lambda *_a, **_k: stop.set())
    assert opt.best_score <= start and len(best.keys) == len(layout.keys)


def test_multistart_rejects_zero_starts():
    opt, layout = optimizer()
    with pytest.raises(ValueError):
        opt.run_multistart(layout, 100, 0)
