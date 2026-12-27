"""Персональний профіль (core/personal.py): одна рука, відсутній палець, шари, ваги «Учня»."""
import random

import numpy as np
import pytest

from config.main_config import STATISTIC, geometry_config, load_moves, start_layout
from core.layout_factory import build_layout
from core import personal as personal_mod
from core.personal import (
    DEFAULT_STRENGTH, LAYER_ID_STEP, FingerSpec, HandProfile, derive_geometry, fit_chars, is_filler,
    movable_chars, personal_moves, personal_setup, profile_from_dict, strengths_from_dict, strengths_to_dict,
    strip_fillers, tier_by_frequency,
)
from core.mutator import LayoutOptimizerSA
from core.scorer import MovementScoringEngine

GEOS = ("corne_42", "generic_105_alpha", "dactyl")


def profile(**hand):
    return profile_from_dict({"version": 1, "hand": hand})


@pytest.mark.parametrize("geo", GEOS)
@pytest.mark.parametrize("side", ["left", "right"])
def test_one_hand_keeps_only_other_hand_and_all_chars(geo, side):
    layout, moves, derived = personal_setup(geo, profile(disabled=side))
    other = "right" if side == "left" else "left"
    assert {k.hand.value for k in layout.keys} == {other}
    assert derived["layers"] >= 2
    placed = sorted(k.char for k in layout.keys if k.char and not is_filler(k.char) and not k.is_frozen)
    # + символи AltGr (ї ґ '), коли AltGr тримає шар: вони — літери цього шару
    assert placed == sorted(set(movable_chars(start_layout(geo))) | set(personal_mod.altgr_layer_pins(derived)))
    for key in layout.keys:
        if key.layer:
            assert key.position_id == key.layer * LAYER_ID_STEP + key.position_id % LAYER_ID_STEP
    # одна рука несе все — ліміти навантаження пальців удвічі вищі
    assert moves["finger_load"]["cap"]["middle"] == pytest.approx(
        2 * load_moves(geo)["finger_load"]["cap"]["middle"])


def test_default_profile_changes_nothing():
    geo = "corne_42"
    p = profile()
    assert p.hand.is_default
    layout, moves, derived = personal_setup(geo, p)
    assert derived["layers"] == 1 and moves == load_moves(geo)
    base = start_layout(geo)
    a = MovementScoringEngine(layout.keys, moves).prepare_statistics(STATISTIC).score().total_penalty
    b = MovementScoringEngine(base.keys, load_moves(geo)).prepare_statistics(STATISTIC).score().total_penalty
    assert a == pytest.approx(b)


@pytest.mark.parametrize("spec", [{"available": False}, {"strength": 0}])
def test_missing_finger_is_shared_by_both_neighbours(spec):
    """Клавіші вимкненого пальця ділять обидва сусіди (рішення автора 2026-12-19): домашній ряд —
    сильнішому (середній 4 > мізинець 2), верхній — іншому, нижній — знову сильнішому."""
    geo = geometry_config("corne_42")
    hand = profile(fingers={"left.ring": spec}, reassign_cost=2.0).hand
    derived = derive_geometry(geo, hand, "corne_42", 30)
    ring = {p["row"]: p["id"] for p in geo["positions"] if p["finger"] == "L_ring"}
    got = {p["id"]: p for p in derived["positions"] if p["id"] in ring.values()}
    assert {row: got[pid]["finger"] for row, pid in ring.items()} == {
        1: "L_middle", 0: "L_pinky", 2: "L_middle"}
    assert all(p["covers"] == "ring" for p in got.values())
    pinky_factor = FingerSpec().effort_factor("pinky")
    assert got[ring[1]]["base_cost"] == 2.0 and got[ring[0]]["base_cost"] == pytest.approx(2.0 * pinky_factor)
    assert not any(p["finger"] == "L_ring" for p in derived["positions"])


def test_missing_finger_with_one_neighbour_and_stronger_first():
    geo = geometry_config("corne_42")
    # мізинця нема — усе бере безіменний (єдиний сусід)
    derived = derive_geometry(geo, profile(fingers={"right.pinky": {"strength": 0}}).hand, "corne_42", 30)
    pinky = {p["id"] for p in geo["positions"] if p["finger"] == "R_pinky"}
    assert {p["finger"] for p in derived["positions"] if p["id"] in pinky} == {"R_ring"}
    # середнього нема, безіменний сильніший за вказівний — домашня клавіша йому
    hand = profile(fingers={"left.middle": {"strength": 0}, "left.ring": {"strength": 5}}).hand
    derived = derive_geometry(geo, hand, "corne_42", 30)
    home = next(p["id"] for p in geo["positions"] if p["finger"] == "L_middle" and p["row"] == 1)
    assert next(p for p in derived["positions"] if p["id"] == home)["finger"] == "L_ring"


def test_default_strengths_change_nothing():
    fingers = {f"{h}.{f}": {"strength": s} for h in ("left", "right") for f, s in DEFAULT_STRENGTH.items()}
    p = profile(fingers=fingers)
    assert p.hand.is_default
    layout, moves, _ = personal_setup("corne_42", p)
    assert moves == load_moves("corne_42")
    assert all(k.base_cost == 1.0 for k in layout.keys)


def test_strength_scales_effort_and_load_of_one_hand_only():
    p = profile(fingers={"left.ring": {"strength": 5}, "right.pinky": {"strength": 1}})
    layout, moves, derived = personal_setup("corne_42", p)
    cost = {}
    for pos in derived["positions"]:
        cost.setdefault(pos["finger"], set()).add(pos.get("base_cost", 1.0))
    assert max(cost["L_ring"]) < 1.0 and cost["R_ring"] == {1.0}
    assert min(cost["R_pinky"]) > 1.0 and cost["L_pinky"] == {1.0}
    scale = moves["finger_load"]["hand_scale"]
    assert scale["left"]["ring"] > 1.0 and scale["right"]["ring"] == 1.0
    assert scale["right"]["pinky"] < 1.0 and scale["left"]["pinky"] == 1.0
    # скорер: ліміт — окремо для руки (слот рука * 6 + палець)
    engine = MovementScoringEngine(layout.keys, moves).prepare_statistics(STATISTIC)
    base = MovementScoringEngine(start_layout("corne_42").keys, load_moves("corne_42")).prepare_statistics(STATISTIC)
    ratio = engine._load_cap / np.where(base._load_cap > 0, base._load_cap, 1.0)
    assert ratio[0 * 6 + 2] == pytest.approx(scale["left"]["ring"])
    assert ratio[1 * 6 + 2] == pytest.approx(1.0)
    assert ratio[1 * 6 + 1] == pytest.approx(scale["right"]["pinky"])
    assert engine.score().total_penalty != base.score().total_penalty


def test_bad_hand_scale_is_refused():
    moves = load_moves("corne_42")
    moves["finger_load"]["hand_scale"] = {"left": {"ring": 0}}
    with pytest.raises(ValueError, match="hand_scale"):
        MovementScoringEngine(start_layout("corne_42").keys, moves)


def _left_pinky_share(strength):
    """Дотюнювання (усі swap) лише літер лівої руки: частка натискань лівого мізинця."""
    layout, moves, _ = personal_setup("corne_42", profile(fingers={"left.pinky": {"strength": strength}}))
    for key in layout.keys:
        if key.hand.value != "left" or key.row > 2:
            key.is_frozen = True
    opt = LayoutOptimizerSA(layout, STATISTIC, moves, config={"seed": 1, "polish": True, "polish_cycles": False})
    opt.best_layout = layout
    opt.best_score = opt._load(layout)
    opt._polish(layout)
    uni = STATISTIC["unigrams"]
    total = sum(uni.get(k.char, 0) for k in layout.keys if k.hand.value == "left")
    return sum(uni.get(k.char, 0) for k in layout.keys if k.finger.name == "PINKY" and k.hand.value == "left") / total


def test_stronger_finger_gets_more_work_after_optimization():
    """Сила пальця міняє оптимізацію: сильний мізинець отримує частіші літери, ніж слабкий."""
    assert _left_pinky_share(5) > _left_pinky_share(1)


def test_disabled_finger_gets_no_letter():
    layout, _, _ = personal_setup("corne_42", profile(fingers={"left.ring": {"strength": 0},
                                                              "right.middle": {"strength": 0}}))
    fingers = {(k.hand.value, k.finger.name) for k in layout.keys if k.char}
    assert ("left", "RING") not in fingers and ("right", "MIDDLE") not in fingers
    assert sorted(k.char for k in layout.keys if k.char and len(k.char) == 1 and not is_filler(k.char)
                  and not k.is_frozen) == sorted(movable_chars(start_layout("corne_42")))


def test_strengths_settings_roundtrip():
    data = {"left.ring": 5, "right.pinky": 0, "left.index": 4, "bad": 3, "left.middle": 9, "right.ring": True}
    fingers = strengths_from_dict(data)
    assert set(fingers) == {("left", "ring"), ("right", "pinky")}
    assert not fingers[("right", "pinky")].available
    assert strengths_to_dict(fingers) == {"left.ring": 5, "right.pinky": 0}
    assert not HandProfile(fingers=fingers).is_default
    assert strengths_from_dict(None) == {}


def test_blocked_positions_and_finger_cost():
    geo = geometry_config("corne_42")
    hand = profile(blocked_positions={"corne_42": [5, 31]},
                   fingers={"right.pinky": {"cost": 1.3}}).hand
    derived = derive_geometry(geo, hand, "corne_42", 30)
    ids = {p["id"] for p in derived["positions"]}
    assert 5 not in ids and 31 not in ids
    pinky = [p for p in derived["positions"] if p["finger"] == "R_pinky"]
    assert pinky and all(p["base_cost"] == pytest.approx(1.3) for p in pinky)


def test_too_many_layers_is_refused():
    hand = profile(disabled="left", max_layers=1).hand
    with pytest.raises(ValueError, match="шарів"):
        derive_geometry(geometry_config("corne_42"), hand, "corne_42", 34)


@pytest.mark.parametrize("bad", [
    {"version": 2},
    {"version": 1, "hand": {"disabled": "both"}},
    {"version": 1, "hand": {"fingers": {"ring": {}}}},
    {"version": 1, "hand": {"fingers": {"left.ring": {"cost": "x"}}}},
    {"version": 1, "hand": {"fingers": {"left.ring": {"strength": 6}}}},
    {"version": 1, "hand": {"fingers": {"left.ring": {"strength": True}}}},
    {"version": 1, "hand": {"fingers": {"left.ring": {"strength": 2.5}}}},
    {"version": 1, "hand": {"fingers": {"left.ring": {"available": False, "strength": 3}}}},
    {"version": 1, "hand": {"fingers": {"left.ring": {"speed": 1}}}},
    {"version": 1, "weights": {"all": {"same_finger.vertical": float("nan")}}},
])
def test_bad_profiles(bad):
    with pytest.raises(ValueError):
        profile_from_dict(bad)


def test_personal_weights_all_then_geometry():
    p = profile_from_dict({"version": 1, "weights": {
        "all": {"same_finger.vertical": 3.0, "layers.switch": 0.5},
        "corne_42": {"same_finger.vertical": 4.0},
    }})
    corne = personal_moves(load_moves("corne_42"), p, "corne_42")
    ansi = personal_moves(load_moves("generic_105_alpha"), p, "generic_105_alpha")
    assert corne["same_finger"]["vertical"] == 4.0
    assert ansi["same_finger"]["vertical"] == 3.0
    assert corne["layers"]["switch"] == 0.5
    with pytest.raises(ValueError, match="немає числової ваги"):
        personal_moves(load_moves("corne_42"), profile_from_dict(
            {"version": 1, "weights": {"all": {"same_finger.skip_row": 1.0}}}), "corne_42")


@pytest.mark.parametrize("geo", ["corne_42", "generic_105_alpha"])
def test_delta_matches_full_score_with_layers(geo):
    layout, moves, _ = personal_setup(geo, profile(disabled="left"))
    engine = MovementScoringEngine(layout.keys, moves).prepare_statistics(STATISTIC)
    full = MovementScoringEngine(layout.keys, moves).prepare_statistics(STATISTIC)
    mutable = [k for k in layout.keys if k.char and len(k.char) == 1 and not k.is_frozen]
    rng = random.Random(3)
    engine.load(layout.keys)
    for _ in range(300):
        keys = rng.sample(mutable, rng.choice([2, 2, 3]))
        chars = [k.char for k in keys]
        for key, char in zip(keys, chars[1:] + chars[:1]):
            key.char = char
        got = engine.try_layout(layout.keys)
        want = full.update_layout(layout.keys).score().total_penalty
        assert got == pytest.approx(want, rel=1e-9)
        if rng.random() < 0.5:
            engine.accept()
        else:
            for key, char in zip(keys, chars):
                key.char = char
            engine.update_layout(layout.keys)


def test_layer_events_sum_to_tables():
    layout, moves, _ = personal_setup("corne_42", profile(disabled="right"))
    engine = MovementScoringEngine(layout.keys, moves)
    table = engine._position_tables["bigrams"]
    assert "layer_penalty" in table
    p = len(engine._pos.row)
    for p1 in range(p):
        for p2 in range(p):
            got = {field: 0.0 for field in table}
            for e in engine.bigram_events(p1, p2):
                got[e["field"]] += engine.moves_value(e["leaf"]) * e["coeff"]
            for field, values in table.items():
                assert got[field] == pytest.approx(values[p1 * p + p2], abs=1e-9)
    for q in range(p):
        assert engine.position_events(q)["effort"] == pytest.approx(engine._pos_effort[q])


def test_layered_layout_needs_layers_section():
    layout, moves, _ = personal_setup("corne_42", profile(disabled="left"))
    del moves["layers"]
    with pytest.raises(ValueError, match="layers"):
        MovementScoringEngine(layout.keys, moves)


def test_strip_fillers():
    layout, _, _ = personal_setup("dactyl", profile(disabled="left"))
    assert any(is_filler(k.char) for k in layout.keys)
    assert not any(is_filler(k.char) for k in strip_fillers(layout).keys)


def test_fit_chars_keeps_own_positions():
    source = start_layout("corne_42")
    derived = derive_geometry(geometry_config("corne_42"), profile(disabled="left").hand, "corne_42",
                              len(movable_chars(source)))
    layout = fit_chars(build_layout(derived), source)
    src = {k.position_id: k.char for k in source.keys}
    for key in layout.keys:
        if key.layer == 0 and key.hand.value == "right" and not key.is_frozen:
            assert key.char == src[key.position_id]


def test_example_profiles_are_valid_and_check_script_runs():
    from pathlib import Path
    from config.main_config import CONFIG_DIR
    from core.personal import load_profile
    from scripts import personal_check
    for path in sorted((CONFIG_DIR / "profiles").glob("*.json")):
        load_profile(path)
    report = personal_check.main([str(CONFIG_DIR / "profiles" / "example_student.json"),
                                  "--geometry", "corne_42",
                                  "--layout", str(CONFIG_DIR / "layout_standard_B.json"),     # чужа — не береться
                                  "--layout", str(CONFIG_DIR / "layout_paul_2026-11-20_1432.json")])
    rows = report["corne_42"]["layouts"]
    assert [r["layout"] for r in rows] == ["стартова режиму", "layout_paul_2026-11-20_1432"]
    assert ("same_finger.vertical", 2.7, 3.1) in report["corne_42"]["changes"]
    assert sorted(r["personal_place"] for r in rows) == [1, 2]
    assert personal_check.file_geometry([{"position_id": 0}]) is None
    assert Path(CONFIG_DIR / "profiles").is_dir()


def _layer_chars(layout):
    out = {}
    for k in layout.keys:
        if k.char and len(k.char) == 1 and not is_filler(k.char) and not k.is_frozen and k.finger.value != 5:
            out.setdefault(k.layer, set()).add(k.char)
    return out


def _tiered(by_layer, pins=None):
    """Кожна літера нижчого шару частіша за кожну вищого (правило автора 2026-12-21); pins —
    закріплені за шаром (ї ґ ' на шарі AltGr) — не рахуються."""
    uni = STATISTIC["unigrams"]
    by_layer = {layer: chars - set(pins or {}) for layer, chars in by_layer.items()}
    layers = sorted(by_layer)
    return all(min(uni.get(c, 0) for c in by_layer[a]) >= max(uni.get(c, 0) for c in by_layer[b])
               for a, b in zip(layers, layers[1:]))


@pytest.mark.parametrize("geo", ["corne_42", "generic_105_alpha", "generic_105_iso"])
@pytest.mark.parametrize("side", ["left", "right"])
def test_one_hand_base_layer_holds_most_frequent(geo, side):
    """Однією рукою: основний шар — найчастіші літери, шар 2 — менш уживані; пошук
    переставляє лише в межах шару, тож після нього правило те саме."""
    layout, moves, derived = personal_setup(geo, profile(disabled=side))
    before = _layer_chars(layout)
    pins = personal_mod.altgr_layer_pins(derived)
    assert len(before) >= 2 and _tiered(before, pins)
    assert all(char in before[layer] for char, layer in pins.items())
    optimizer = LayoutOptimizerSA(layout, STATISTIC, moves, config={"seed": 1, "polish": False})
    optimizer.run_optimization(layout, iterations=300)
    assert _layer_chars(optimizer.best_layout) == before


def test_tier_by_frequency_keeps_frozen_and_in_place_letters():
    layout, _, _ = personal_setup("generic_105_alpha", profile(disabled="left"))
    uni = STATISTIC["unigrams"]
    base = [k for k in layout.keys if k.layer == 0 and k.char and not k.is_frozen and k.finger.value != 5]
    layered = [k for k in layout.keys if k.layer == 1 and k.char and not is_filler(k.char)]
    # найрідкіснішу літеру вручну на основний шар і заморозити — там і лишиться
    rare = min(layered, key=lambda k: uni.get(k.char, 0))
    frozen = base[0]
    rare.char, frozen.char = frozen.char, rare.char
    frozen.is_frozen = True
    frozen_char = frozen.char
    before = {k.position_id: k.char for k in layout.keys}
    tier_by_frequency(layout, uni)
    assert frozen.is_frozen and frozen.char == frozen_char
    # рухається лише одна літера: частіша, витіснена на шар, повертається на основний
    moved = [k for k in layout.keys if before[k.position_id] != k.char]
    assert len(moved) == 0 or {k.layer for k in moved} == {0, 1} and len(moved) == 2
    unfrozen = {}
    for k in layout.keys:
        if k.char and not k.is_frozen and not is_filler(k.char) and k.finger.value != 5:
            unfrozen.setdefault(k.layer, set()).add(k.char)
    assert _tiered(unfrozen)


def test_optimizer_without_layers_unchanged_by_groups():
    """Без шарів — одна група: ті самі rng-вибори, що й до групування за шаром."""
    layout = start_layout("corne_42")
    opt = LayoutOptimizerSA(layout, STATISTIC, load_moves("corne_42"), config={"seed": 5, "polish": False})
    assert len(opt._groups(opt.current_layout)) == 1
