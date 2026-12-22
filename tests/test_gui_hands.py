"""«Руки ▾» в оптимізаторі: одна рука -> шари на дошці, ваги, тренажер. Потрібен дисплей (xvfb-run)."""
import os

import pytest

tk = pytest.importorskip("tkinter")
if not os.environ.get("DISPLAY") and os.name != "nt":
    pytest.skip("немає дисплея (запусти через xvfb-run)", allow_module_level=True)


def _chars(layout):
    from core.personal import is_filler
    return sorted(k.char for k in layout.keys if len(k.char) == 1 and not is_filler(k.char))


def test_hand_toggle_round_trip(tmp_path, monkeypatch):
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from config import settings
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("corne_42"), geometry_name="corne_42",
                                on_layout_changed=A.make_score_display(A.STATISTIC, A.MOVES_CONFIG))
        root.update()
        both = [(k.position_id, k.char) for k in ui.layout.keys]
        letters = _chars(ui.layout)
        assert ui.set_hand("left")
        root.update()
        assert settings.load()["hand_off"] == "left"
        assert {k.hand.value for k in ui.layout.keys} == {"right"}
        assert any(k.layer for k in ui.layout.keys) and ui.geometry["layers"] == 2
        assert _chars(ui.layout) == letters                    # жодна літера не загубилась
        assert len(ui.slots) == len(ui.geometry["positions"]) == len(ui.layout.keys)
        assert not ui._zmk_mode() and not ui._export_mode()
        assert "layer" in ui.status_var.get() or ui.status_var.get() != "Штраф: -"
        # шар — праворуч від основної половини, клавіші не накладаються
        cells = {(s.x, s.y) for s in ui.slots}
        assert len(cells) == len(ui.slots)
        # ваги під одну руку
        assert ui.base_moves["finger_load"]["cap"]["index"] > A.load_moves("corne_42")["finger_load"]["cap"]["index"]
        # збереження: без заповнювачів, з полем layer; відкривається назад у цьому ж режимі
        path = ui.processor.layout_save(ui.layout, tmp_path / "one.json")
        data = ui.processor.layout_load(path)
        assert any(d.get("layer") for d in data)
        assert ui.layout_file_problem(data) is None
        # тренажер бачить одну руку
        tw = ui.on_train()
        root.update()
        assert tw.hand_off == "left" and "права" in tw.win.title()
        assert str(tw.mode_buttons["alternation"].cget("state")) == "disabled"
        tw._on_student()
        tw.close()
        # назад до обох рук — та сама розкладка, що була
        assert ui.set_hand(None)
        root.update()
        assert [(k.position_id, k.char) for k in ui.layout.keys] == both
        assert ui._zmk_mode() == A.ZMK_SCRIPTS.is_dir()
    finally:
        root.destroy()


def test_hand_mode_restored_on_start(tmp_path, monkeypatch):
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from config import settings
    from uiux import app as A
    settings.save(hand_off="right")
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        assert ui.hand_off == "right" and {k.hand.value for k in ui.layout.keys} == {"left"}
        assert "ліва" in ui.button_hands.cget("text")
        ui.engine.update_layout(ui.layout.keys)
        assert ui.engine.score().layer_penalty > 0
        # збережений файл однієї руки стає стартовим саме для неї
        assert ui._save_to(tmp_path / "left_only.json")
        layout, path = A.LayoutBuilderApp._session_start_layout("generic_105_alpha", "right")
        assert path is not None and {k.position_id for k in layout.keys} == {k.position_id for k in ui.layout.keys}
        assert A.LayoutBuilderApp._session_start_layout("generic_105_alpha")[1] is None
    finally:
        root.destroy()


def test_iso_three_layers_save_restart_keeps_manual_layout(tmp_path, monkeypatch):
    """ISO лише лівою (3 шари): збережена розкладка — стартова після перезапуску, точно така ж;
    ручна правка (рідка літера на основному шарі) не переставляється назад за частотою."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_iso"), geometry_name="generic_105_iso")
        root.update()
        assert ui.set_hand("right")
        root.update()
        assert ui.geometry["layers"] == 3
        by_layer = {}
        for k in ui.layout.keys:
            if len(k.char) == 1 and not k.is_frozen and k.finger.value != 5:
                by_layer.setdefault(k.layer, []).append(k)
        base, layered = by_layer[0][0], next(k for k in by_layer[2] if k.char == "ґ")
        base.char, layered.char = layered.char, base.char          # ґ — вручну на основний шар
        saved = [(k.position_id, k.char) for k in ui.layout.keys]
        assert ui._save_to(tmp_path / "iso_left.json")
    finally:
        root.destroy()
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_iso"), geometry_name="generic_105_iso")
        root.update()
        assert ui.hand_off == "right" and ui.geometry["layers"] == 3
        from core.personal import is_filler
        got = [(k.position_id, k.char) for k in ui.layout.keys]
        norm = lambda pairs: [(p, "" if is_filler(c) else c) for p, c in pairs]
        assert norm(got) == norm(saved)
    finally:
        root.destroy()


def test_one_hand_export_button(tmp_path, monkeypatch):
    """Однією рукою «Експорт…» увімкнено: файли Kanata / keyd у вибраній теці."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path / "user"))
    from config import settings
    from uiux import app as A
    settings.save(hand_off="right")
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        monkeypatch.setattr(A.filedialog, "askdirectory", lambda **kw: str(tmp_path))
        monkeypatch.setattr(A, "reveal_in_file_manager", lambda path: None)
        ui.on_export()
        (out,) = tmp_path.glob("ukr-layout_*")
        assert {p.suffix for p in out.iterdir()} == {".kbd", ".conf", ".txt"}
    finally:
        root.destroy()
