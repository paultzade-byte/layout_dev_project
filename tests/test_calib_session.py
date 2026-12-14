"""Сесія калібратора (core/calib_session.py, docs/CALIBRATOR_REQUIREMENTS.md §4, §8)."""
import json
import random
from datetime import datetime

import pytest

from config.main_config import load_moves, start_layout
from core import calib_session as cs, calibration, personal
from core.scorer import MovementScoringEngine


@pytest.fixture(scope="module")
def corne():
    layout = start_layout("corne_42")
    return MovementScoringEngine(layout.keys, load_moves("corne_42")), layout


@pytest.fixture(scope="module")
def session(corne):
    engine, layout = corne
    return cs.new_session(engine, layout.keys, "corne_42", None, seed=3, now=datetime(2026, 12, 14, 9, 30))


def test_ramp_totals_and_steps():
    counts = [cs.calib_count(i) for i in range(cs.TOTAL_LINES)]
    assert cs.TOTAL_LINES == 45 and sum(counts) == 450
    for stage, (c, n) in enumerate(cs.RAMP):
        part = counts[stage * 5:(stage + 1) * 5]
        assert sum(part) == round(100 * c / (c + n)) == cs.stage_calib_total(stage)
        assert max(part) - min(part) <= 1
    assert counts[0] == 3 and counts[20] == 10 and counts[-1] == 17
    stage_means = [sum(counts[s * 5:(s + 1) * 5]) for s in range(len(cs.RAMP))]
    assert stage_means == sorted(stage_means)


def test_lines_keep_calib_and_normal_apart(corne, session):
    engine, _ = corne
    idx = engine._pos_index
    assert len(session["lines"]) == cs.TOTAL_LINES
    for ln in session["lines"]:
        tokens = ln["tokens"]
        assert len(tokens) == cs.TOKENS_PER_LINE
        assert sum(t["type"] == cs.CALIB for t in tokens) == cs.calib_count(ln["index"])
        for t in tokens:
            a, b = (idx[p] for p in t["positions"])
            leaves = set(calibration.pair_leaves(engine, a, b)) | set(calibration.pair_leaves(engine, b, a))
            if t["type"] == cs.CALIB:
                assert t["leaves"] and set(t["leaves"]) == leaves
            else:
                assert t["type"] == cs.NORMAL and not t["leaves"] and not leaves
    calib = {tuple(t["positions"]) for ln in session["lines"] for t in ln["tokens"] if t["type"] == cs.CALIB}
    assert len(calib) >= 30     # усі пари набору, кожна ~11 разів


def test_new_random_pairs_each_session_and_avoid(corne, session):
    engine, layout = corne
    other = cs.new_session(engine, layout.keys, "corne_42", None, seed=4)
    pairs = lambda s: {tuple(t["positions"]) for ln in s["lines"] for t in ln["tokens"] if t["type"] == cs.CALIB}
    assert pairs(other) != pairs(session)
    avoid = list(pairs(session))[:5]
    third = cs.new_session(engine, layout.keys, "corne_42", None, seed=3, avoid=avoid)
    assert not {frozenset(p) for p in pairs(third)} & {frozenset(p) for p in avoid}


def test_one_hand_session_has_no_layer_positions():
    layout, moves, _ = personal.personal_setup("corne_42", personal.Personal(
        hand=personal.HandProfile(disabled="left")))
    engine = MovementScoringEngine(layout.keys, moves)
    s = cs.new_session(engine, layout.keys, "corne_42", "left", seed=1)
    ids = {p for ln in s["lines"] for t in ln["tokens"] for p in t["positions"]}
    assert ids and all(p < personal.LAYER_ID_STEP for p in ids)
    assert all(not personal.is_filler(s["layout"][str(p)]) for p in ids)


def _type(token, t0=0, step=150, errors=()):
    t = t0
    for i, pos in enumerate(cs.expected(token)):
        if i in errors:
            assert cs.feed(token, -1, t) is False
            t += step
        assert cs.feed(token, pos, t) is True
        t += step
    return t


def test_intervals_from_third_press_and_errors_break_rhythm():
    token = {"type": cs.NORMAL, "positions": [1, 2], "leaves": []}
    _type(token)
    assert cs.token_done(token) and cs.feed(token, 1, 9999) is None
    assert cs.token_intervals(token) == [(2, 1, 150), (1, 2, 150), (2, 1, 150), (1, 2, 150)]
    bad = {"type": cs.NORMAL, "positions": [1, 2], "leaves": []}
    _type(bad, errors=(3,))     # помилка перед 4-м натисканням: інтервали в нього і з нього — геть
    assert len(cs.token_intervals(bad)) == 2
    slow = {"type": cs.NORMAL, "positions": [1, 2], "leaves": []}
    _type(slow, step=cs.MAX_INTERVAL_MS + 1)
    assert cs.token_intervals(slow) == []


def test_rate_and_pick_rated(session):
    rng = random.Random(0)
    tokens = session["lines"][0]["tokens"]
    picked = cs.pick_rated(tokens, rng)
    assert len(picked) == cs.RATED_PER_LINE == len(set(picked))
    assert {tokens[i]["type"] for i in picked} == {cs.CALIB, cs.NORMAL}
    s = json.loads(json.dumps(session))
    cs.rate(s, 0, picked[0], 4)
    cs.rate(s, 0, picked[1], cs.PAIN)
    cs.rate(s, 0, picked[2], None)
    with pytest.raises(ValueError):
        cs.rate(s, 0, picked[3], 7)


def test_save_load_delete(tmp_path, session):
    s = json.loads(json.dumps(session))
    _type(s["lines"][0]["tokens"][0])
    path = cs.save(s, base=tmp_path)
    assert path.parent == tmp_path / "calib" / "corne_42" / "both"
    assert ":" not in path.name
    data = json.loads(path.read_text(encoding="utf-8"))
    assert len(data["lines"]) == 1 and data["source"] == "calib" and not data["complete"]
    cs.save(s, base=tmp_path)                                    # той самий файл
    (path.parent / "session_bad.json").write_text("{", encoding="utf-8")
    loaded = cs.load_sessions("corne_42", None, base=tmp_path)
    assert len(loaded) == 1 and cs.summary(loaded[0])["tokens"][s["lines"][0]["tokens"][0]["type"]] == 1
    assert cs.load_sessions("corne_42", "left", base=tmp_path) == []
    assert cs.delete_all(base=tmp_path) == 2              # і зіпсований теж
    assert not list((tmp_path / "calib").rglob("session_*"))


def test_sessions_dir_uses_user_data_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    assert cs.sessions_dir("generic_105_alpha", "right") == tmp_path / "calib" / "generic_105_alpha" / "right"
