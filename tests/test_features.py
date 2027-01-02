"""Фічафлаги (core/features.py): вимкнений стан — такий, як у збірці з config/features.json."""
import json
import os
from pathlib import Path

import pytest

from core import features
from uiux.app_parts.consts import GEOMETRIES_ORDER

ROOT = Path(__file__).resolve().parents[1]


SHIPPED = {"skins": True, "hand_select": True, "dactyl": False, "calibration": False, "finger_strength": True,
           "fading": False}


def test_shipped_flags():
    """У репо (і в exe) незавершене сховане: вмикати — лише свідомо, разом зі злиттям функції.
    Скіни готові (2026-12-13), «Руки» і «Пальці» — 2026-12-22; Dactyl, калібрування і затінення — ще ні."""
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
        menu = ui._mode_menu()   # «Клавіатура ▾»: Dactyl видно, але «незабаром» і не клацається
        states = {g: menu.entrycget(i, "state") for i, g in enumerate(GEOMETRIES_ORDER)}
        assert states["dactyl"] == "disabled"
        assert features.COMING_SOON in menu.entrycget(GEOMETRIES_ORDER.index("dactyl"), "label")
        ui.on_mode("dactyl")
        assert ui.geometry_name == "corne_42"
        assert states["generic_105_alpha"] == states["generic_105_iso"] == "normal"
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
        menu, dactyl = ui._mode_menu(), GEOMETRIES_ORDER.index("dactyl")
        assert ui.button_hands.cget("state") == "normal" and menu.entrycget(dactyl, "state") == "normal"
        assert menu.entrycget(dactyl, "label").strip() == "Dactyl"
        assert ui.button_settings.winfo_ismapped()
    finally:
        root.destroy()


@gui
def test_gui_beta10_hands_only(tmp_path, monkeypatch):
    """Конфігурація beta.10: скіни + «Руки ▾»; Dactyl і «Учень» — далі «незабаром».
    Однією рукою на ISO: основний шар — найчастіші літери."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    monkeypatch.setenv("UKR_FEATURES", "skins,hand_select")
    from core import personal
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_iso"), geometry_name="generic_105_iso")
        root.update()
        assert ui.button_hands.cget("state") == "normal"
        menu = ui._mode_menu()
        assert menu.entrycget(GEOMETRIES_ORDER.index("dactyl"), "state") == "disabled"
        assert ui.set_hand("right") and ui.hand_off == "right"
        root.update()
        assert {k.hand.value for k in ui.layout.keys} == {"left"}
        uni = A.STATISTIC["unigrams"]
        pins = personal.altgr_layer_pins(ui.geometry)           # ї ґ ' — на шарі AltGr, поза частотою
        by_layer = {}
        for k in ui.layout.keys:
            if k.char and len(k.char) == 1 and not personal.is_filler(k.char) and not k.is_frozen \
                    and k.finger.value != 5 and k.char not in pins:
                by_layer.setdefault(k.layer, []).append(uni.get(k.char, 0))
        layers = sorted(by_layer)
        assert len(layers) >= 2
        assert all(min(by_layer[a]) >= max(by_layer[b]) for a, b in zip(layers, layers[1:]))
        tw = ui.on_train()
        root.update()
        assert tw.button_student.cget("state") == "disabled"
    finally:
        root.destroy()
