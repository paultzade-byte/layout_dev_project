"""Сила пальців кольором (uiux/finger_marks.py) і вікно «Пальці» разом з «Руки ▾» / боком AltGr / файлами."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from config.main_config import STATISTIC, geometry_config, start_layout
from core import altgr, personal
from core.layout_factory import build_layout
from core.models import Finger
from uiux import finger_marks, render, theme

ROOT = Path(__file__).resolve().parents[1]
ANSI, CORNE = "generic_105_alpha", "corne_42"
ORDER = json.loads((ROOT / "config" / "skins.json").read_text(encoding="utf-8"))["order"]


def derive(geo, strengths, off=None, wanted=None):
    hand = personal.HandProfile(disabled=off, fingers=personal.strengths_from_dict(strengths))
    return personal.derive_geometry(geometry_config(geo), hand, geo,
                                    len(personal.movable_chars(start_layout(geo))), wanted)


def test_marks_only_for_changed_fingers():
    assert finger_marks.marks(geometry_config(CORNE)) == {}
    assert finger_marks.marks(derive(CORNE, {})) == {}
    d = derive(CORNE, {"left.ring": 5, "right.pinky": 1, "right.middle": 0})
    marks = finger_marks.marks(d)
    by_id = {p["id"]: p for p in d["positions"]}
    original = {p["id"]: p["finger"] for p in geometry_config(CORNE)["positions"]}
    assert {original[pid] for pid in marks} == {"L_ring", "R_pinky", "R_middle"}
    for pid, mark in marks.items():
        if original[pid] == "R_middle":
            assert mark.cover in (Finger.RING, Finger.INDEX) and by_id[pid]["covers"] == "middle"
            assert by_id[pid]["finger"].endswith(mark.cover.name.lower())
        else:
            assert mark == finger_marks.Mark({"L_ring": 2, "R_pinky": -1}[original[pid]])


def test_marks_reach_layers_one_hand():
    marks = finger_marks.marks(derive(CORNE, {"right.pinky": 0}, off="left"))
    assert any(pid >= personal.LAYER_ID_STEP and m.cover for pid, m in marks.items())


SKIN_CHECK = """
from uiux import keycap, theme
from core.models import Finger
style = theme.KEY_STYLE
ink = theme.FILL_TEXT if style == "fill" else theme.KEY_TEXT
for f in (Finger.PINKY, Finger.RING, Finger.MIDDLE, Finger.INDEX):
    usual = keycap.face_color(f, style)
    looks = set()
    for step in range(-3, 4):
        color = keycap.face_color(f, style, step)
        assert theme.contrast(ink, color) >= min(4.5, theme.contrast(ink, usual)), (f, step, color)
        looks.add((color, keycap.accent_size(style, step)))
    assert keycap.face_color(f, style, 0) == usual
    assert len(looks) == 7, (f, looks)            # кожна сила виглядає інакше
    assert keycap.accent_size(style, -3) >= 0
for fill in (keycap.OFF_FACE, keycap.OFF_STRIPE):
    assert theme.contrast(keycap.OFF_TEXT, fill) >= 4.5, fill
"""


@pytest.mark.parametrize("skin", ORDER)
def test_every_strength_readable_and_distinct_in_every_skin(skin, tmp_path):
    env = {**os.environ, "UKR_SKIN": skin, "UKR_FEATURES": "all", "LAYOUT_USER_DIR": str(tmp_path)}
    done = subprocess.run([sys.executable, "-c", SKIN_CHECK], cwd=ROOT, env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_picture_shows_disabled_and_strong(tmp_path):
    d = derive(CORNE, {"left.ring": 0, "right.pinky": 5})
    layout = personal.fit_chars(build_layout(d), start_layout(CORNE))
    svg = render.render_svg(layout.keys, d, CORNE)
    assert 'id="off"' in svg and svg.count("url(#off)") == 3
    assert finger_marks.shade(render.FINGER_COLORS[Finger.PINKY], 3, finger_marks.vivid(
        render.FINGER_COLORS[Finger.PINKY]), render.SLOT, render.KEY_TEXT) in svg
    assert render.render_png(layout.keys, d, CORNE, tmp_path / "x.png").stat().st_size > 0
    plain = render.render_svg(start_layout(CORNE).keys, geometry_config(CORNE), CORNE)
    assert "url(#off)" not in plain                       # звичайні пальці — картинка, як була


def test_layer_holder_that_leaves_no_room_falls_back():
    """Один увімкнений палець і тримає шар: для літер шару клавіш нема — тоді типова клавіша шару."""
    only_ring = {"left.pinky": 0, "left.middle": 0, "left.index": 0}
    d = derive(ANSI, only_ring, off="right", wanted={1: 39})
    assert d["layer_keys"] == derive(ANSI, only_ring, off="right")["layer_keys"]


def test_layout_from_data_rejects_foreign():
    base, chars = geometry_config(CORNE), personal.movable_chars(start_layout(CORNE))
    good = [{"position_id": k.position_id, "char": k.char, "is_frozen": k.is_frozen}
            for k in start_layout(CORNE).keys]
    assert personal.layout_from_data(good, base, chars) is not None
    for bad in (None, [1], [{**good[0], "position_id": 999}], good[1:] + [good[1]], good[:5],
                [{**good[0], "char": None}]):
        assert personal.layout_from_data(bad, base, chars) is None


# ---------------------------------------------------------------- GUI

tk = pytest.importorskip("tkinter")
needs_display = pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt",
                                   reason="немає дисплея (xvfb-run)")


@pytest.fixture
def start(tmp_path, monkeypatch):
    """start(геометрія) — «запустити програму» (попередній екземпляр закривається)."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from uiux import app as A
    roots = []

    def run(geo):
        while roots:
            roots.pop().destroy()
        roots.append(tk.Tk())
        ui = A.LayoutBuilderApp(roots[0], STATISTIC, A.load_moves(geo), geometry_name=geo,
                                on_layout_changed=None)
        roots[0].update()
        return ui
    yield run
    for root in roots:
        root.destroy()


def board(ui):
    return [(k.position_id, k.char, k.finger) for k in ui.layout.keys]


@needs_display
def test_board_marks_follow_place_and_reset(start):
    ui = start(CORNE)
    ui.set_finger_strengths({"left.pinky": 0, "left.ring": 5})
    widgets = {s.id: s.current_key for s in ui.slots}
    original = {p["id"]: p["finger"] for p in geometry_config(CORNE)["positions"]}
    for pid, w in widgets.items():
        if original[pid] == "L_pinky":
            assert w.cap_mark.cover == Finger.RING and w.find_withtag("cap")
        elif original[pid] == "L_ring":
            assert w.cap_mark.step == 2
    ui.set_finger_strengths({})
    assert all(s.current_key.cap_mark == finger_marks.PLAIN for s in ui.slots)


@needs_display
def test_altgr_side_and_strengths_live_together(start):
    ui = start(ANSI)
    ui.set_finger_strengths({"left.ring": 5, "right.pinky": 0})
    before = [(k.position_id, k.finger, k.base_cost) for k in ui.layout.keys if k.position_id != 37]
    assert ui.place_altgr("left")
    assert altgr.side_of(ui.geometry) == "left"
    assert [(k.position_id, k.finger, k.base_cost) for k in ui.layout.keys if k.position_id != 37] == before
    ui.set_finger_strengths({"left.ring": 4})
    assert altgr.side_of(ui.geometry) == "left"


@needs_display
@pytest.mark.parametrize("geo,off", [(CORNE, "right"), (CORNE, "left"), (ANSI, "right"), (ANSI, "left")])
def test_one_hand_with_disabled_finger_restarts_clean(start, geo, off):
    active = {"left": "right", "right": "left"}[off]
    ui = start(geo)
    ui.set_hand(off)
    assert not ui._unsaved_changes()
    ui.set_finger_strengths({f"{active}.pinky": 0})
    assert not any(k.finger == Finger.PINKY for k in ui.layout.keys)
    assert not ui._unsaved_changes()                     # літер не чіпали — «збережи?» нема чого питати
    before = board(ui)
    ui = start(geo)
    # котрий саме заповнювач на порожньому місці — байдуже
    plain = lambda b: [(pid, "" if personal.is_filler(c) else c, f) for pid, c, f in b]    # noqa: E731
    assert plain(board(ui)) == plain(before) and not ui._unsaved_changes()


@needs_display
def test_file_saved_with_disabled_finger_opens_after_any_change(start, tmp_path, monkeypatch):
    """Tab тримає шар, мізинець вимкнений -> на шарі інші клавіші: файл стартує і відкривається
    і з тими самими пальцями, і зі звичайними."""
    ui = start(ANSI)
    ui.set_hand("right")
    ui.set_finger_strengths({"left.pinky": 0})
    assert ui.set_layer_key(1, 39)
    keys, before = dict(ui.geometry["layer_keys"]), board(ui)
    assert ui._save_to(tmp_path / "one.json")
    ui = start(ANSI)
    assert ui.current_file is not None and board(ui) == before
    assert ui.geometry["layer_keys"] == keys and not ui._unsaved_changes()
    letters = sorted(c for _, c, _ in before if len(c) == 1 and not personal.is_filler(c))

    from config import settings
    settings.save(finger_strength={})
    ui = start(ANSI)
    assert ui.current_file is not None and ui.geometry["layer_keys"] == keys and not ui._unsaved_changes()
    assert sorted(c for _, c, _ in board(ui) if len(c) == 1 and not personal.is_filler(c)) == letters

    settings.save(start_files={})
    ui = start(ANSI)
    from uiux.app_parts import files
    errors = []
    monkeypatch.setattr(files.filedialog, "askopenfilename", lambda **kw: str(tmp_path / "one.json"))
    monkeypatch.setattr(files.messagebox, "showerror", lambda *a, **kw: errors.append(a))
    ui.on_open()
    assert not errors and ui.current_file is not None
    assert sorted(c for _, c, _ in board(ui) if len(c) == 1 and not personal.is_filler(c)) == letters


@needs_display
def test_trainer_shows_marks(start):
    ui = start(CORNE)
    ui.set_finger_strengths({"left.pinky": 0})
    tw = ui.on_train()
    tw.win.update()
    assert tw.marks == finger_marks.marks(ui.geometry)
    tw.allowed = set(tw.order)
    tw._paint_board()
    off = next(pid for pid, m in tw.marks.items() if m.cover and tw.chars.get(pid) != tw.session.text[0])
    assert tw.board.find_withtag(f"cap{off}")
    tw.win.destroy()
