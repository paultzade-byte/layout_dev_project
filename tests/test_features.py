"""Фічафлаги (core/features.py): вимкнений стан — такий, як у збірці з config/features.json."""
import json
import os
from pathlib import Path

import pytest

from core import features

ROOT = Path(__file__).resolve().parents[1]


SHIPPED = {"skins": True, "hand_select": False, "dactyl": False}


def test_shipped_flags():
    """У репо (і в exe) незавершене сховане: вмикати — лише свідомо, разом зі злиттям функції.
    Скіни готові (2026-12-13); «Руки» й Dactyl — ще ні (ними займається інша гілка)."""
    data = json.loads((ROOT / "config" / "features.json").read_text(encoding="utf-8"))
    assert {k: v for k, v in data.items() if not k.startswith("_")} == SHIPPED
    assert set(SHIPPED) == set(features.FLAGS)


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("UKR_FEATURES", "all")
    assert all(features.enabled(f) for f in features.FLAGS)
    monkeypatch.setenv("UKR_FEATURES", "skins, dactyl")
    assert features.enabled("skins") and features.enabled("dactyl") and not features.enabled("hand_select")
    monkeypatch.setenv("UKR_FEATURES", "")
    assert not any(features.enabled(f) for f in features.FLAGS)
    monkeypatch.delenv("UKR_FEATURES")
    assert {f: features.enabled(f) for f in features.FLAGS} == SHIPPED   # з файлу
    with pytest.raises(KeyError):
        features.enabled("skin")                                  # описка — помилка, а не тихе «вимкнено»


def test_skin_flag_off_forces_nostalgia(tmp_path, monkeypatch):
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from config import settings
    from uiux import theme
    settings.save(skin="riso", skin_icons=True)
    monkeypatch.setenv("UKR_SKIN", "paper")
    monkeypatch.setenv("UKR_FEATURES", "")
    assert theme.chosen_skin() == theme.DEFAULT_SKIN and not theme.skin_icons_on()
    monkeypatch.setenv("UKR_FEATURES", "skins")
    assert theme.chosen_skin() == "paper" and theme.skin_icons_on()


def test_dactyl_not_restored_when_off(tmp_path, monkeypatch):
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    monkeypatch.delenv("LAYOUT_GEOMETRY", raising=False)
    monkeypatch.setenv("UKR_FEATURES", "")
    from config import settings
    from config.main_config import GEOMETRIES
    from uiux import app as A
    settings.save(mode="dactyl")
    assert settings.initial_mode([g for g in GEOMETRIES if A.geometry_enabled(g)]) != "dactyl"


tk = pytest.importorskip("tkinter")
gui = pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt", reason="немає дисплея (xvfb-run)")


@gui
def test_gui_flags_off(tmp_path, monkeypatch):
    """Усе вимкнено: «Руки» і Dactyl — «незабаром» і не клацаються, шестерні нема, «Учень» неактивний,
    запам'ятована рука ігнорується."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    monkeypatch.setenv("UKR_FEATURES", "")
    from config import settings
    from uiux import app as A
    settings.save(hand_off="left")
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("corne_42"), geometry_name="corne_42")
        root.update()
        assert ui.hand_off is None and {k.hand.value for k in ui.layout.keys} == {"left", "right"}
        assert ui.button_hands.cget("state") == "disabled" and features.COMING_SOON in ui.button_hands.cget("text")
        assert not ui.set_hand("left") and ui.hand_off is None
        assert ui.mode_buttons["dactyl"].cget("state") == "disabled"
        ui.on_mode("dactyl")
        assert ui.geometry_name == "corne_42"
        assert ui.mode_buttons["generic_105_alpha"].cget("state") == "normal"
        assert not ui.button_settings.winfo_ismapped()
        tw = ui.on_train()
        root.update()
        assert tw.button_student.cget("state") == "disabled"
    finally:
        root.destroy()


@gui
def test_gui_flags_on(tmp_path, monkeypatch):
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    monkeypatch.setenv("UKR_FEATURES", "all")
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("corne_42"), geometry_name="corne_42")
        root.update()
        assert ui.button_hands.cget("state") == "normal" and ui.mode_buttons["dactyl"].cget("state") == "normal"
        assert ui.button_settings.winfo_ismapped()
    finally:
        root.destroy()
