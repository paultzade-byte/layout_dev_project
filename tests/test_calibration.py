"""Калібрувальний набір для «Учня» (core/calibration.py, scripts/calib_patterns.py)."""
import json

from config.main_config import load_moves, start_layout
from core import calibration
from core.scorer import MovementScoringEngine


def _set(geo="corne_42", **kw):
    layout = start_layout(geo)
    engine = MovementScoringEngine(layout.keys, load_moves(geo))
    return engine, layout, calibration.build_set(engine, layout.keys, **kw)


def test_every_calibration_leaf_is_covered():
    engine, layout, data = _set()
    assert data["patterns"] and all(n >= 1 for n in data["coverage"].values())
    for leaf in ("same_finger.vertical", "same_finger.skip_row.max", "row_shape.ring_over_middle",
                 "stretch.per_column"):
        assert data["coverage"][leaf] == calibration.PER_LEAF
    by_id = {k.position_id: k for k in layout.keys}
    for pattern in data["patterns"]:
        a, b = (by_id[p] for p in pattern["positions"])
        assert a.finger.value != 5 and b.finger.value != 5           # не великий палець
        assert pattern["leaves"] and all(l.startswith(calibration.CALIB_PREFIXES) for l in pattern["leaves"])
        assert pattern["chars"] == [a.char, b.char]
    # пари не повторюються, набір відтворюваний за seed
    pairs = [tuple(p["positions"]) for p in data["patterns"]]
    assert len(pairs) == len(set(pairs))
    assert _set(seed=0)[2] == data


def test_cli_one_hand_has_layer_patterns(tmp_path):
    from scripts import calib_patterns
    out = tmp_path / "set.json"
    data = calib_patterns.main(["--geometry", "corne_42", "--hand", "left", "--out", str(out)])
    assert data["coverage"]["layers.switch"] >= 1 and data["hand_off"] == "left"
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["patterns"] == data["patterns"]
    assert all(not c or len(c) == 1 and ord(c) < 0xE000 for p in saved["patterns"] for c in p["chars"])
