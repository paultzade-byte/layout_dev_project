"""Вікно «Пальці» (uiux/fingers_window.py) і сила пальців у головному вікні: зміна сили -> інші ваги,
вимкнений палець -> його клавіші в сусідів. Потрібен дисплей (xvfb-run)."""
import os

import pytest

tk = pytest.importorskip("tkinter")
if not os.environ.get("DISPLAY") and os.name != "nt":
    pytest.skip("немає дисплея (запусти через xvfb-run)", allow_module_level=True)


def _app(root):
    from uiux import app as A
    return A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("corne_42"), geometry_name="corne_42",
                              on_layout_changed=A.make_score_display(A.STATISTIC, A.MOVES_CONFIG))


def _letters(layout):
    return sorted(k.char for k in layout.keys if len(k.char) == 1)


def test_finger_strength_changes_weights_and_board(tmp_path, monkeypatch):
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from config import settings
    from uiux.fingers_window import FingersWindow
    root = tk.Tk()
    try:
        ui = _app(root)
        root.update()
        letters = _letters(ui.layout)
        start = ui.engine.score().total_penalty
        assert str(ui.button_fingers.cget("state")) == "normal"

        win = ui.show_fingers()
        root.update()
        assert isinstance(win, FingersWindow) and ui.show_fingers() is win     # друге — лише підняти
        assert str(win.button_preset.cget("state")) == "disabled"             # і так «Звичайні»

        # сильний лівий безіменний: ваги інші, штраф інший, літери ті самі
        assert win.pick("left.ring", 5)
        root.update()
        assert settings.load()["finger_strength"] == {"left.ring": 5}
        assert ui.base_moves["finger_load"]["hand_scale"]["left"]["ring"] > 1.0
        assert ui.moves["finger_load"]["hand_scale"]["left"]["ring"] > 1.0    # і з повзунками
        ring = [p for p in ui.geometry["positions"] if p["finger"] == "L_ring"]
        assert ring and all(p["base_cost"] < 1.0 for p in ring)
        assert ui.engine.score().total_penalty < start
        assert _letters(ui.layout) == letters
        assert str(win.button_preset.cget("state")) == "normal"

        # вимкнений правий середній: його клавіші — у безіменного й вказівного
        assert win.pick("right.middle", 0)
        root.update()
        fingers = {p["finger"] for p in ui.geometry["positions"]}
        assert "R_middle" not in fingers
        assert {k.finger.name for k in ui.layout.keys if k.hand.value == "right"} >= {"RING", "INDEX"}
        assert _letters(ui.layout) == letters
        assert len(ui.slots) == len(ui.layout.keys)

        # усю руку тут не вимкнути
        for f in ("pinky", "ring", "index"):
            win.pick(f"right.{f}", 0)
        assert win.levels["right.index"] != 0 or win.levels["right.pinky"] != 0 or win.levels["right.ring"] != 0
        assert "Руки" in ui.status_var.get()

        # «Звичайні» — усе як було
        assert win.on_preset()
        root.update()
        assert settings.load()["finger_strength"] == {}
        assert "hand_scale" not in ui.base_moves["finger_load"]
        assert ui.engine.score().total_penalty == pytest.approx(start)
        win.close()
    finally:
        root.destroy()


def test_strength_refused_while_search_runs(tmp_path, monkeypatch):
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from config import settings
    root = tk.Tk()
    try:
        ui = _app(root)
        root.update()
        win = ui.show_fingers()
        ui.processor.is_running = True
        assert not win.pick("left.pinky", 4)
        assert win.levels["left.pinky"] == 2                 # вибір повернувся
        assert "finger_strength" not in settings.load()
        assert "Stop" in ui.status_var.get()
        ui.processor.is_running = False
        win.close()
    finally:
        root.destroy()


def test_saved_strengths_apply_on_start_and_flag_off_ignores_them(tmp_path, monkeypatch):
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from config import settings
    settings.save(finger_strength={"left.pinky": 0, "junk": 7})
    root = tk.Tk()
    try:
        ui = _app(root)
        root.update()
        assert "L_pinky" not in {p["finger"] for p in ui.geometry["positions"]}
    finally:
        root.destroy()
    monkeypatch.setenv("UKR_FEATURES", "skins")
    root = tk.Tk()
    try:
        ui = _app(root)
        root.update()
        assert "L_pinky" in {p["finger"] for p in ui.geometry["positions"]}
        assert str(ui.button_fingers.cget("state")) == "disabled"
        assert not ui.set_finger_strengths({"left.ring": 5})
    finally:
        root.destroy()


def test_hand_switched_off_is_zero_and_locked(tmp_path, monkeypatch):
    """«Руки: лише ліва» -> у «Пальцях» права — нулі й не редагується (і навпаки); її сили не губляться."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from config import settings
    saved = {"left.ring": 5, "right.pinky": 1}
    settings.save(finger_strength=saved)
    root = tk.Tk()
    try:
        ui = _app(root)
        root.update()
        win = ui.show_fingers()                              # відкрите, поки перемикаємо руки
        for off, on in (("right", "left"), ("left", "right")):
            assert ui.set_hand(off)
            root.update()
            for key, row in win.buttons.items():
                locked = key.startswith(off)
                assert {str(b.cget("state")) for b in row.values()} == {"disabled" if locked else "normal"}
                assert win.shown_level(key) == (0 if locked else win.levels[key])
            assert not win.pick(f"{off}.middle", 5)
            assert settings.load()["finger_strength"] == saved
        assert win.on_preset()                               # друкує права: скидається лише вона
        assert settings.load()["finger_strength"] == {"left.ring": 5}
        win.close()
        win = ui.show_fingers()                              # відкрите вже в режимі однієї руки
        assert win.shown_level("left.ring") == 0
        assert ui.set_hand(None)
        assert win.shown_level("left.ring") == 5 and win.pick("left.ring", 4)
        win.close()
    finally:
        root.destroy()
