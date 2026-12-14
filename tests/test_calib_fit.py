"""Підгонка ваг калібратора (core/calib_fit.py) на віртуальній людині (scripts/calib_simulate.py)."""
import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import calib_simulate as sim  # noqa: E402
from core import calib_fit as fit, calib_session as cs, personal  # noqa: E402

LEAF = "same_finger.vertical"


def _row(rep, leaf=LEAF):
    return next(r for r in rep["rows"] if r["leaf"] == leaf)


@pytest.fixture(scope="module")
def doubled():
    return sim.run(leaf=LEAF, factor=2.0, seed=1)


def test_finds_changed_weight_and_scale(doubled):
    rep, prior = doubled
    row = _row(rep)
    assert row["status"] == fit.WRITTEN
    assert abs(row["new"] - 2 * prior) / (2 * prior) < 0.15
    assert rep["weights"][LEAF] == pytest.approx(row["new"], abs=1e-3)
    assert abs(rep["line"]["alpha"] - sim.ALPHA) < 0.01
    assert abs(rep["line"]["tau"] - sim.TAU) < 0.03
    # решта (не змінені) здебільшого лишаються стандартними
    others = [r for r in rep["rows"] if r["leaf"] != LEAF]
    assert sum(r["status"] == fit.WRITTEN for r in others) <= 2


def test_unchanged_typist_writes_nothing_for_leaf():
    rep, _ = sim.run(leaf=LEAF, factor=1.0, seed=2)
    assert _row(rep)["status"] == fit.IN_NOISE


def test_one_day_is_not_enough():
    rep, _ = sim.run(leaf=LEAF, factor=2.0, seed=1, sessions=1)
    assert _row(rep)["status"] == fit.FEW_DAYS and LEAF not in rep["weights"]


def test_short_sessions_are_few_data():
    rep, _ = sim.run(leaf=LEAF, factor=2.0, seed=1, lines=8)
    assert all(r["status"] in (fit.FEW_DATA, fit.IN_NOISE) for r in rep["rows"])
    assert not rep["weights"]


def _sessions(factor=2.0, seed=1, **kw):
    """Сесії симуляції (для тестів, що міняють оцінки)."""
    from datetime import datetime, timedelta
    import random
    from config.main_config import load_moves, start_layout
    from core.scorer import MovementScoringEngine
    layout, moves = start_layout("corne_42"), load_moves("corne_42")
    engine = MovementScoringEngine(layout.keys, moves)
    true = copy.deepcopy(moves)
    node, name = personal._leaf(true, LEAF)
    node[name] *= factor
    true_engine = MovementScoringEngine(layout.keys, true)
    rng = random.Random(seed)
    out = []
    for i in range(2):
        s = cs.new_session(engine, layout.keys, "corne_42", None, seed=seed * 100 + i,
                           now=datetime(2026, 12, 14) + timedelta(days=i))
        out.append(sim.simulate_session(s, true_engine, rng, 0.15, cs.TOTAL_LINES, **kw))
    return out, engine


@pytest.fixture(scope="module")
def contradicting():
    """Час каже «важче», а оцінки токенів з цією вагою — 5 (дуже зручно)."""
    sessions, engine = _sessions()
    for s in sessions:
        for ln in s["lines"]:
            for ti in list(ln["ratings"]):
                if LEAF in ln["tokens"][int(ti)]["leaves"]:
                    ln["ratings"][ti] = 5
            for ti, token in enumerate(ln["tokens"]):     # додати оцінок для певності
                if LEAF in token["leaves"]:
                    ln["ratings"][str(ti)] = 5
    return sessions, engine


def test_rating_conflict_becomes_question_and_answers_apply(contradicting):
    sessions, engine = contradicting
    rep = fit.report(sessions, engine)
    assert _row(rep)["status"] == fit.CONFLICT and LEAF not in rep["weights"]
    q = next(q for q in rep["questions"] if q.get("leaf") == LEAF)
    assert q["answers"] == list(fit.ANSWERS) and "оцінка" in q["text"]
    assert _row(fit.report(sessions, engine, {LEAF: "accept"}))["status"] == fit.WRITTEN
    assert _row(fit.report(sessions, engine, {LEAF: "keep"}))["status"] == fit.KEPT


def test_pain_tokens_leave_fit_and_ask():
    sessions, engine = _sessions(seed=3)
    token = next(t for t in sessions[0]["lines"][0]["tokens"] if t["type"] == cs.CALIB)
    ti = sessions[0]["lines"][0]["tokens"].index(token)
    cs.rate(sessions[0], 0, ti, cs.PAIN)
    assert all(iv["pain"] for iv in cs.intervals(sessions[0]) if iv["line"] == 0
               and tuple(iv["pair"]) == tuple(token["positions"]))
    rep = fit.report(sessions, engine)
    pains = [q for q in rep["questions"] if "pain" in q]
    assert pains and pains[0]["pain"]["positions"] == sorted(token["positions"])


def test_merge_profile_roundtrip(doubled):
    rep, _ = doubled
    old = {"name": "я", "hand": {"disabled": None},
           "weights": {"corne_42": {"same_finger.lateral": 9.0, "hand_runs.single": 0.3}},
           "meta": {"learned": {"same_finger.lateral": {"from": "calib", "geometry": "corne_42"}}}}
    student = {"weights": {"all": {"hand_runs.single": 0.5, LEAF: 1.0}},
               "meta": {"learned": {"hand_runs.single": {"from": "habit"}}}}
    out = fit.merge_profile(old, "corne_42", rep, student=student, created="2026-12-15")
    scope = out["weights"]["corne_42"]
    assert scope[LEAF] == rep["weights"][LEAF]
    assert "same_finger.lateral" not in scope or "same_finger.lateral" in rep["weights"]   # старе калібрування — геть
    assert scope["hand_runs.single"] == 0.3 and out["weights"]["all"]["hand_runs.single"] == 0.5
    assert LEAF not in out["weights"]["all"]                       # калібрувальна вага звички — конфлікт
    assert out["meta"]["habit_vs_calib"][0]["leaf"] == LEAF
    assert out["meta"]["learned"][LEAF]["from"] == "calib"
    assert out["meta"]["learned"]["hand_runs.single"]["from"] == "habit"
    profile = personal.profile_from_dict(out)                       # формат PERSONAL_FORMAT.md
    from config.main_config import load_moves
    moves = personal.personal_moves(load_moves("corne_42"), profile, "corne_42")
    node, name = personal._leaf(moves, LEAF)
    assert node[name] == rep["weights"][LEAF]
