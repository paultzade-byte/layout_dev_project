"""Вимкнений палець: чужа клавіша дорожча за рідну, розтяг убік."""
import pytest

from config.main_config import geometry_config, load_moves
from core import knobs, personal
from core.layout_factory import build_layout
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
