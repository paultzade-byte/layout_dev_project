"""Перемикання геометрії в GUI. Потрібен дисплей: локально — xvfb-run."""
import os
import json
import time

import pytest

tk = pytest.importorskip("tkinter")
if not os.environ.get("DISPLAY") and os.name != "nt":
    pytest.skip("немає дисплея (запусти через xvfb-run)", allow_module_level=True)


def test_set_geometry_round_trip(tmp_path):
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.MOVES_CONFIG,
                                on_layout_changed=A.make_score_display(A.STATISTIC, A.MOVES_CONFIG),
                                geometry_name="corne_42")
        root.update()
        split_status, split_slots = ui.status_var.get(), len(ui.slots)
        assert ui.set_geometry("generic_105_alpha")
        root.update()
        assert len(ui.slots) == len(ui.geometry["positions"]) != split_slots
        assert ui.status_var.get() != split_status
        path = ui.processor.layout_save(ui.layout, tmp_path / "std.json")
        assert ui.layout_file_problem(ui.processor.layout_load(path)) is None
        shot = ui.save_screenshot(tmp_path / ui.screenshot_name())
        assert shot.exists() and "generic_105_alpha" in shot.name
        assert ui.set_geometry("corne_42")
        root.update()
        assert ui.status_var.get() == split_status
        # розкладка звичайної клавіатури не відкривається в режимі спліта
        assert "іншої клавіатури" in ui.layout_file_problem(ui.processor.layout_load(path))
    finally:
        root.destroy()


def test_mode_toggle_hides_zmk_and_remembers(tmp_path, monkeypatch):
    # як у збірці (config/features.json: скіни увімкнені, «Руки» й Dactyl — ні): межа ширини вікна —
    # для того, що бачать люди; з усіма функціями (+ «Руки ▾») верхній ряд ширший — його переносить редизайн
    monkeypatch.setenv("UKR_FEATURES", "skins")
    import json
    from config import settings
    from config.main_config import CONFIG_DIR, geometry_config
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.MOVES_CONFIG,
                                on_layout_changed=A.make_score_display(A.STATISTIC, A.MOVES_CONFIG),
                                geometry_name="corne_42")
        root.update()
        assert ui.tab_bar.winfo_manager() and ui.button_panel.keyboard_frame.winfo_manager()
        split_chars = [k.char for k in ui.layout.keys]

        ui.on_mode("generic_105_alpha")
        root.update()
        assert ui.geometry_name == "generic_105_alpha"
        assert not ui.tab_bar.winfo_manager()
        assert not ui.button_panel.keyboard_frame.winfo_manager()   # група «На клаву / З клави» схована
        assert ui.button_panel.button_export.winfo_manager()       # експорт — лише тут
        assert settings.load()["mode"] == "generic_105_alpha"
        assert settings.initial_mode(A.GEOMETRIES) == "generic_105_alpha"
        # старт «Звичайної» — розкладка з start_layout (кандидат A)
        start = geometry_config("generic_105_alpha")["start_layout"]
        want = {d["position_id"]: d["char"] for d in json.loads((CONFIG_DIR / start).read_text(encoding="utf-8"))}
        assert all(k.char == want[k.position_id] for k in ui.layout.keys if k.position_id in want)

        # правка в одному режимі переживає перемикання туди й назад
        a, b = ui.layout.keys[0], ui.layout.keys[1]
        a.char, b.char = b.char, a.char
        edited = [k.char for k in ui.layout.keys]
        ui.on_mode("corne_42")
        root.update()
        assert [k.char for k in ui.layout.keys] == split_chars
        assert ui.tab_bar.winfo_manager() and ui.button_panel.keyboard_frame.winfo_manager()
        assert not ui.button_panel.button_export.winfo_manager()
        ui.on_mode("generic_105_alpha")
        assert [k.char for k in ui.layout.keys] == edited
        # ряд кнопок — від краю до краю (20 px полів), вікно звужується назад після Corne
        root.update()
        shown = [b for g in ui.button_panel.groups for b in g.winfo_children() if b.winfo_ismapped()]
        x0 = root.winfo_rootx()
        assert shown[0].winfo_rootx() - x0 == 20
        assert root.winfo_width() - (shown[-1].winfo_rootx() - x0 + shown[-1].winfo_width()) == 20
        assert root.winfo_width() < 1000
    finally:
        root.destroy()
        settings.save(mode=None)


def test_export_button_writes_files(tmp_path, monkeypatch):
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.MOVES_CONFIG,
                                on_layout_changed=A.make_score_display(A.STATISTIC, A.MOVES_CONFIG),
                                geometry_name="generic_105_alpha")
        root.update()
        monkeypatch.setattr(A.filedialog, "askdirectory", lambda **kw: str(tmp_path))
        opened = []
        monkeypatch.setattr(A, "reveal_in_file_manager", opened.append)
        ui.on_export()
        (out,) = tmp_path.glob("ukr-layout_*")
        assert opened == [out]                       # тека з файлами відкривається в Провіднику
        assert {p.suffix for p in out.iterdir()} == {".klc", ".xkb", ".keylayout", ".txt"}
        assert "Експорт" in ui.status_var.get()
    finally:
        root.destroy()


def test_altgr_marks_follow_letters():
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        altgr = ui.geometry["altgr"]
        marks = {s.current_key.key.char: s.current_key for s in ui.slots}
        for char, extra in altgr.items():
            assert marks[char].shown(marks[char].altgr_id) == extra
        assert not marks["а"].shown(marks["а"].altgr_id)
        # своп «о» з «а»: мітка ' переїжджає разом з «о»
        o = next(s for s in ui.slots if s.current_key.key.char == "о")
        a = next(s for s in ui.slots if s.current_key.key.char == "а")
        wo, wa = o.current_key, a.current_key
        ui.snap_to_slot(wo, a)
        ui.snap_to_slot(wa, o)
        ui._sync_layout_from_ui()
        root.update()
        assert wo.shown(wo.altgr_id) == altgr["о"] and wo.current_slot is a
        assert not wa.shown(wa.altgr_id)
    finally:
        root.destroy()


def _mouse_drag(root, widget, dx, dy, start=None):
    """Справжнє перетягування подіями Tk: натиск у точці start (за замовчуванням — центр),
    рух на (dx, dy), відпускання. Повертає функцію «відпустити», щоб перевірити стан посеред руху."""
    root.update()
    sx, sy = start or (widget.winfo_width() // 2, widget.winfo_height() // 2)
    rx, ry = widget.winfo_rootx() + sx, widget.winfo_rooty() + sy
    widget.event_generate("<Button-1>", x=sx, y=sy, rootx=rx, rooty=ry)
    for step in (0.3, 0.7, 1.0):
        widget.event_generate("<B1-Motion>", x=sx, y=sy, rootx=rx + int(dx * step), rooty=ry + int(dy * step))
        root.update()
    return lambda: (widget.event_generate("<ButtonRelease-1>", x=sx, y=sy, rootx=rx + dx, rooty=ry + dy),
                    root.update())


def _ink_in_corner(widget):
    """Скільки пікселів «чорнила» в правому верхньому куті клавіші — там, де AltGr-символ
    (і куди не дістає сама літера). Чорнило — усе, що помітно відрізняється від тла клавіші:
    не точний колір тексту, бо на Windows згладжування (ClearType) фарбує краї тонкого «'».
    Знімок справжнього екрана: ловить і те, що малює віконна система (Windows у CI)."""
    ImageGrab = pytest.importorskip("PIL.ImageGrab")
    root = widget.winfo_toplevel()
    root.update()
    root.after(250, root.quit)                    # дати віконній системі домалювати (DWM)
    root.mainloop()
    x0, y0 = widget.winfo_rootx(), widget.winfo_rooty()
    w, h = widget.winfo_width(), widget.winfo_height()
    try:
        shot = ImageGrab.grab(bbox=(x0 + w * 6 // 10, y0 + 3, x0 + w - 3, y0 + h // 4)).convert("RGB")
    except OSError as error:                      # немає доступу до екрана (Wayland без X)
        pytest.skip(f"знімок екрана недоступний: {error}")
    bg = widget.winfo_rgb(widget.cget("bg"))
    r, g, b = (c >> 8 for c in bg)
    return sum(n for n, (pr, pg, pb) in shot.getcolors(1 << 16)
               if abs(pr - r) + abs(pg - g) + abs(pb - b) > 90)


def test_altgr_mark_drawn_on_key_itself():
    """Регресія (Windows): AltGr-символ, відсоток теплової мапи й риска — фігури на самій
    клавіші, без дочірніх віконець, які на Windows мали окреме перемальовування й зникали
    при перетягуванні."""
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        assert all(not s.current_key.winfo_children() for s in ui.slots)
    finally:
        root.destroy()


@pytest.mark.parametrize("grab_mark", [False, True], ids=["за літеру", "за AltGr-символ"])
def test_altgr_mark_follows_mouse_drag(grab_mark):
    """Регресія (Windows): перетягування мишею «о» на «а» — апостроф (AltGr+о) видно на
    «о» і посеред руху, і після відпускання; на «а», що переїхала на місце «о», — нічого.
    За AltGr-символ у куті тягнеться сам символ: клавіші стоять, апостроф переїжджає на «а»."""
    from uiux import app as A
    root = tk.Tk()
    root.geometry("+0+0")
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.attributes("-topmost", True)        # у CI поверх консолі — знімок екрана бачить вікно
        root.update()
        o = next(s for s in ui.slots if s.current_key.key.char == "о")
        a = next(s for s in ui.slots if s.current_key.key.char == "а")
        wo, wa = o.current_key, a.current_key
        ink = {"о": _ink_in_corner(wo), "а": _ink_in_corner(wa)}
        assert ink["о"] > 0 and ink["а"] == 0, ink
        print("чорнило в куті:", ink)
        start = (wo.winfo_width() - A.px(8), A.px(8)) if grab_mark else None
        release = _mouse_drag(root, wo, a.x - o.x, a.y - o.y, start)
        if grab_mark:
            # посеред руху: несеться тінь символу, клавіша на місці, у куті «о» символу нема
            ghost = ui._altgr_drag["ghost"]
            assert ghost.cget("text") == "'" and ui.board.winfo_children()[-1] is ghost
            assert (wo.winfo_x(), wo.winfo_y()) == (o.x, o.y) and not wo.shown(wo.altgr_id)
            release()
            assert ui._altgr_drag is None and not ghost.winfo_exists()
            assert wo.current_slot is o and wa.current_slot is a
            assert ui.geometry["altgr"].get("а") == "'" and "о" not in ui.geometry["altgr"]
            assert wa.shown(wa.altgr_id) == "'" and not wo.shown(wo.altgr_id)
            ink = {"о": _ink_in_corner(wo), "а": _ink_in_corner(wa)}
            assert ink["а"] > 0 and ink["о"] == 0, ink
            return
        # посеред руху: клавіша зверху, над ціллю, символ на ній
        assert ui.board.winfo_children()[-1] is wo
        assert wo.shown(wo.altgr_id) == "'"
        assert _ink_in_corner(wo) > 0, "посеред руху символу не видно"
        release()
        assert wo.current_slot is a and wa.current_slot is o
        assert (wo.winfo_x(), wo.winfo_y()) == (a.x, a.y)
        assert wo.shown(wo.altgr_id) == "'" and not wa.shown(wa.altgr_id)
        ink = {"о": _ink_in_corner(wo), "а": _ink_in_corner(wa)}
        assert ink["о"] > 0 and ink["а"] == 0, ink
    finally:
        root.destroy()


def test_corne_g_mark_stays_on_position():
    """Corne: ґ на шарі CYR_S прив'язана до позиції id 10 — мітка лишається на тій клавіші,
    а не їде з літерою (на відміну від AltGr звичайної клавіатури)."""
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("corne_42"), geometry_name="corne_42")
        root.update()

        def marks():
            return {s.id: s.current_key.shown(s.current_key.altgr_id) for s in ui.slots
                    if s.current_key.shown(s.current_key.altgr_id)}
        assert marks() == {10: "ґ"}
        s10 = next(s for s in ui.slots if s.id == 10)
        s0 = next(s for s in ui.slots if s.id == 0)
        w10, w0 = s10.current_key, s0.current_key
        ui.snap_to_slot(w10, s0)
        ui.snap_to_slot(w0, s10)
        ui._sync_layout_from_ui()
        root.update()
        assert marks() == {10: "ґ"} and s10.current_key is w0
        assert "CYR_S" in ui._key_tip(w0)
    finally:
        root.destroy()


def _wait(root, cond, timeout=60):
    import time
    end = time.time() + timeout
    while not cond() and time.time() < end:
        root.update()
        time.sleep(0.05)
    assert cond()


def test_knob_release_rebuilds_weights_without_blocking():
    from config import settings
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                on_layout_changed=A.make_score_display(A.STATISTIC,
                                                                       A.load_moves("generic_105_alpha")),
                                geometry_name="generic_105_alpha")
        root.update()
        ui.toggle_knobs()
        root.update()
        assert "% натискань" in ui.knob_rows["home_row"].metric.cget("text")
        before = ui._current_score()
        engine = ui.engine
        ui.knob_rows["vertical"].scale.set(2)
        ui.on_knob_release("vertical")
        _wait(root, lambda: ui.engine is not engine)
        assert ui.moves["same_finger"]["vertical"] == ui.base_moves["same_finger"]["vertical"] * 2
        assert ui._current_score() != before
        assert ui.toasts.items and "Start" in ui.toasts.items[-1].winfo_children()[0].cget("text")
        assert settings.load()["knobs"]["generic_105_alpha"]["values"]["vertical"] == 2
        # рух у межах того ж кроку — без перерахунку
        engine = ui.engine
        ui.knob_rows["vertical"].scale.set(1.8)
        ui.on_knob_release("vertical")
        root.update()
        assert ui.engine is engine
        # скинути — назад до файлових ваг
        ui.on_knobs_reset()
        _wait(root, lambda: ui.engine is not engine)
        assert ui.moves == ui.base_moves
        assert abs(ui._current_score() - before) < 1e-9
    finally:
        root.destroy()
        settings.save(knobs={})


def test_toasts_stack_and_close():
    from uiux.toast import Toasts
    root = tk.Tk()
    try:
        t = Toasts(root)
        a, b = t.show("один"), t.show("два\nрядки", ms=10)
        root.update()
        assert t.items == [a, b]
        t.close(a)
        _wait(root, lambda: not t.items, timeout=5)
    finally:
        root.destroy()


def test_entry_point_smoke():
    """ukr_layout.py --smoke (те саме, що перевіряє CI на зібраному exe):
    вікно будується повністю і закривається без помилки."""
    import ukr_layout
    assert ukr_layout.run(["--smoke"]) == 0


def test_board_fits_after_knobs_then_mode_switch():
    """«Детальніше» на Corne, потім «Звичайна» — нижній ряд ANSI (пробіл)
    не обрізається: вікно дорощується до повної висоти дошки."""
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.MOVES_CONFIG,
                                on_layout_changed=A.make_score_display(A.STATISTIC, A.MOVES_CONFIG),
                                geometry_name="corne_42")
        root.update()
        ui.toggle_knobs()
        root.update()
        ui.on_mode("generic_105_alpha")
        for _ in range(5):
            root.update()
        bottom = max(s.y for s in ui.slots) + ui.key_height
        assert ui.board.winfo_height() >= bottom, (ui.board.winfo_height(), bottom)
        ansi_h = root.winfo_height()
        # навпаки: назад на Corne — вікно нижчає, без порожнечі під клавішами
        ui.on_mode("corne_42")
        for _ in range(5):
            root.update()
        bottom = max(s.y for s in ui.slots) + ui.key_height
        assert bottom <= ui.board.winfo_height() <= bottom + 2 * A.layer_view.BASE_Y + 4
        assert root.winfo_height() < ansi_h
        ui.toggle_knobs()
        root.update()
        assert ui.board.winfo_height() >= bottom
    finally:
        root.destroy()


def test_board_centered_when_window_wider():
    """Вікно ширше за дошку (верхній ряд кнопок у нових скінах, «Детальніше» на Corne) —
    клавіші по центру панелі, а не притиснуті вліво з порожньою смугою справа."""
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.MOVES_CONFIG,
                                on_layout_changed=A.make_score_display(A.STATISTIC, A.MOVES_CONFIG),
                                geometry_name="generic_105_alpha")
        root.update()
        # вікно не ширше за екран (screen guard): у CI Windows екран ~1024 px — ширимо, наскільки влазить
        grow = min(300, root.winfo_screenwidth() - root.winfo_width() - 40)
        if grow < 100:
            pytest.skip("екран завузький, щоб розширити вікно")
        ui._resize(root.winfo_width() + grow, root.winfo_height())
        for _ in range(5):
            root.update()
        area, board = ui.board_area, ui.board
        assert area.winfo_width() >= board.winfo_width() + grow - 50
        left = board.winfo_x()
        right = area.winfo_width() - board.winfo_x() - board.winfo_width()
        assert abs(left - right) <= 2, (left, right)
    finally:
        root.destroy()


def test_ycuken_button_resets_board(monkeypatch, tmp_path):
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.MOVES_CONFIG,
                                on_layout_changed=A.make_score_display(A.STATISTIC, A.MOVES_CONFIG),
                                geometry_name="corne_42")
        root.update()
        assert not ui.button_ycuken.winfo_manager()          # на спліті кнопки нема
        ui.on_mode("generic_105_alpha")
        root.update()
        assert ui.button_ycuken.winfo_manager()
        ycuken = {p["id"]: p["default"] for p in ui.geometry["positions"] if p.get("default")}
        assert any(ycuken.get(k.position_id) != k.char for k in ui.layout.keys)   # старт — A
        # Скасувати — нічого не міняється
        monkeypatch.setattr(A.messagebox, "askyesnocancel", lambda *a, **k: None)
        a, b = ui.layout.keys[5], ui.layout.keys[30]         # стартову без змін міняє й без питання
        a.char, b.char = b.char, a.char
        before = [k.char for k in ui.layout.keys]
        ui.on_ycuken()
        assert [k.char for k in ui.layout.keys] == before
        # Так, але діалог збереження скасовано — теж нічого
        monkeypatch.setattr(A.messagebox, "askyesnocancel", lambda *a, **k: True)
        monkeypatch.setattr(A.filedialog, "asksaveasfilename", lambda *a, **k: "")
        ui.on_ycuken()
        assert [k.char for k in ui.layout.keys] == before
        # Так і збережено — файл є, дошка скинута
        saved = tmp_path / "before_reset.json"
        monkeypatch.setattr(A.filedialog, "asksaveasfilename", lambda *a, **k: str(saved))
        ui.on_ycuken()
        root.update()
        assert saved.exists()
        assert all(ycuken.get(k.position_id, k.char) == k.char for k in ui.layout.keys)
        # Ні — скинути без збереження
        monkeypatch.setattr(A.messagebox, "askyesnocancel", lambda *a, **k: False)
        ui.on_default_layout()
        root.update()
        ui.on_ycuken()
        root.update()
        assert all(ycuken.get(k.position_id, k.char) == k.char for k in ui.layout.keys)
        assert ui.current_file is None
        # «↺ За замовчуванням» — назад до стартової (A)
        assert ui.button_default.winfo_manager()
        ui.on_default_layout()
        root.update()
        start = {k.position_id: k.char for k in A.start_layout("generic_105_alpha").keys}
        assert all(start[k.position_id] == k.char for k in ui.layout.keys)
    finally:
        root.destroy()


def test_presets_menu_apply_save_delete(monkeypatch):
    from config import settings
    from uiux import app as A
    settings.save(knobs={}, presets={})
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        assert "Рекомендовано" in ui.button_preset.cget("text")
        ui.apply_preset("Бережу мізинці", A.knobs.PRESETS[2].state())
        root.update()
        assert "Бережу мізинці" in ui.button_preset.cget("text")
        assert A.knobs.step(ui.knob_rows["pinky"].scale.get()) == 2
        ui.knob_rows["vertical"].scale.set(1)
        ui.on_knob_release("vertical")
        assert "свій" in ui.button_preset.cget("text")
        monkeypatch.setattr(A.simpledialog, "askstring", lambda *a, **k: "мій")
        ui.on_preset_save()
        assert "мій" in ui.button_preset.cget("text")
        assert "мій" in settings.load()["presets"]["generic_105_alpha"]
        ui.on_preset_delete("мій")
        assert "свій" in ui.button_preset.cget("text")
        # tk_popup на Windows — модальний цикл меню: у CI ніхто його не закриє
        # і тест висить вічно (2026-11-19). Перевіряємо лише, що меню будується.
        popups = []
        monkeypatch.setattr(A.tk.Menu, "tk_popup", lambda self, *a, **k: popups.append(self))
        ui.show_preset_menu()   # меню будується без помилок
        assert popups
        root.update()
    finally:
        root.destroy()


def test_tooltip_shows_and_hides():
    from uiux import tooltip
    root = tk.Tk()
    try:
        root.geometry("300x200")
        b = tk.Button(root, text="x")
        b.pack()
        tip = tooltip.add(b, "підказка")
        root.update()
        tip._show()
        assert tip._tip is not None and tip._tip.cget("text") == "підказка"
        tip._hide()
        assert tip._tip is None
    finally:
        root.destroy()


def test_cpu_menu_default_and_remembered(monkeypatch):
    from config import settings
    from uiux import app as A
    settings.save(cpu_percent=None)
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        assert ui.button_cpu.cget("text") == "CPU: 25% ▾"      # скромно на чужому комп'ютері
        popups = []
        monkeypatch.setattr(A.tk.Menu, "tk_popup", lambda self, *a, **k: popups.append(self))
        ui.show_cpu_menu()
        assert popups and popups[0].index("end") == len(A.throttle.CHOICES) - 1
        ui.set_cpu(75)
        assert ui.button_cpu.cget("text") == "CPU: 75% ▾"
        assert settings.load()["cpu_percent"] == 75
        assert ui.processor.cpu_percent == 75
        ui.set_geometry("corne_42")                            # новий процесор — та сама частка
        assert ui.processor.cpu_percent == 75
    finally:
        settings.save(cpu_percent=None)
        root.destroy()


def test_tooltip_text_can_be_a_function():
    from uiux import tooltip
    root = tk.Tk()
    try:
        root.geometry("300x200")
        b = tk.Button(root, text="x")
        b.pack()
        state = {"text": "раз"}
        tip = tooltip.add(b, lambda: state["text"])
        root.update()
        tip._show()
        assert tip._tip.cget("text") == "раз"
        tip._hide()
        state["text"] = ""
        tip._show()
        assert tip._tip is None                                # порожня — не показуємо
    finally:
        root.destroy()


def test_layer_caption_fits_inside_panel():
    """Підпис шару (опис + як увімкнути + підказка) не обрізається знизу панелі."""
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("corne_42"), geometry_name="corne_42")
        root.update()
        if not ui._zmk_mode() or ui.layer_view.dump is None:
            pytest.skip("нема ZMK-скриптів або дампу")
        longest = max(A.layer_view.CELLS, key=lambda p: len(A.layer_view.lh.pos_name(p)))
        for name in A.layer_view.lh.ORDER:
            ui.show_tab(name)
            ui.layer_view.caption_hint(A.layer_view.lh.pos_name(longest))
            root.update()
            lv = ui.layer_view
            assert lv.caption.winfo_y() + lv.caption.winfo_reqheight() <= lv.winfo_height(), name
    finally:
        root.destroy()


def test_heat_buttons_hold_click_and_tabs():
    import time
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("corne_42"), geometry_name="corne_42")
        root.update()
        widget = ui.slots[0].current_key
        finger_bg = widget.cget("bg")
        ui._heat_press("freq"); ui._heat_release("freq")            # клік — лишити
        assert ui.heat_shown == ui.heat_latched == "freq" and widget.cget("bg") != finger_bg
        ui._heat_press("pain")
        ui._heat_pressed = ("pain", time.monotonic() - 1)           # затиснули й тримали
        assert ui.heat_shown == "pain"
        ui._heat_release("pain")
        assert ui.heat_shown == "freq"                              # назад до лишеної
        if ui._zmk_mode():
            ui.show_tab("GRAPH")                                    # на шарах мапи нема
            assert ui.heat_shown is None and ui.heat_buttons["freq"].cget("state") == "disabled"
            ui.show_tab("Редактор")
        ui._heat_press("freq"); ui._heat_release("freq")
        ui._heat_press("freq"); ui._heat_release("freq")            # ще клік — вимкнути
        assert ui.heat_shown is None and widget.cget("bg") == finger_bg
    finally:
        root.destroy()


@pytest.mark.parametrize("kind", ["freq", "pain"])
def test_heat_letters_clear_of_percent(kind):
    """«Частота» / «Незручність»: літера дрібніша, ніж без мапи, і цілком над відсотком —
    хвостики у, р, ф не обрізаються й не налазять на цифри."""
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        ui._show_heat(kind)
        root.update()
        checked = 0
        for slot in ui.slots:
            w = slot.current_key
            if not w.shown(w.note_id) or len(w.key.char) != 1:
                continue
            assert str(A.HEAT_KEY_FONT[1]) in w.itemcget(w.text_id, "font").split()
            letter, note = w.bbox(w.text_id), w.bbox(w.note_id)
            assert letter[1] >= 0 and letter[3] <= note[1], (w.key.char, letter, note)
            checked += 1
        assert checked >= 30
        ui._show_heat(None)
        w = ui.slots[0].current_key
        assert str(A.KEY_FONT[1]) in w.itemcget(w.text_id, "font").split()
    finally:
        root.destroy()


def test_statistic_menu_switch_and_remember(tmp_path, monkeypatch):
    from config import settings, stats_files
    from core import corpus
    from uiux import app as A
    src = tmp_path / "t.txt"
    src.write_text("Їжак з'їв ґрунт, єнот пʼє воду. " * 300, encoding="utf-8")
    monkeypatch.setattr(stats_files, "stats_dir", lambda: tmp_path / "stats")
    path = corpus.write_statistic_file(corpus.count_corpus([src], "uk", 1.0), tmp_path / "stats", "мої")
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.MOVES_CONFIG,
                                on_layout_changed=A.make_score_display(A.STATISTIC, A.MOVES_CONFIG),
                                geometry_name="generic_105_alpha")
        root.update()
        assert "вбудована" in ui.button_stats.cget("text")
        before = ui._current_score()
        assert ui.set_statistic(path)
        deadline = time.time() + 60
        while time.time() < deadline and ui._current_score() == before:
            root.update()
            time.sleep(0.05)
        assert ui._current_score() != before
        assert "ukr_мої" in ui.button_stats.cget("text")
        assert settings.load()["statistic_file"] == str(path)
        stat, chosen = A.startup_statistic()
        assert chosen == path and stat["unigrams"] == ui.statistic["unigrams"]
        assert ui.set_statistic(stats_files.BUILTIN)
        assert settings.load()["statistic_file"] is None
    finally:
        root.destroy()


def test_toast_timeout_capped_and_hover_keeps(monkeypatch):
    """Плашки — не довше MAX_MS (навіть із ms=12000); курсор над плашкою — не зникає."""
    from uiux import toast
    calls = []
    monkeypatch.setattr(toast, "auto_close", lambda w, ms, close: calls.append(ms))
    root = tk.Tk()
    try:
        t = toast.Toasts(root)
        t.show("довгий\nтекст", ms=12000)
        t.show("коротко", ms=1000)
        t.show("типово")
        assert calls == [toast.MAX_MS, 1000, toast.MAX_MS]
    finally:
        root.destroy()


def test_saved_layout_is_next_session_start(tmp_path, monkeypatch):
    """«Зберегти як…» -> наступний сеанс режиму стартує з цього файлу;
    «↺ За замовчуванням» лишається вбудованою, зіпсований файл — теж вбудована."""
    from uiux import app as A
    from config import settings
    old = settings.load().get("start_files")
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                on_layout_changed=lambda *_: None, geometry_name="generic_105_alpha")
        builtin = {k.position_id: k.char for k in A.start_layout("generic_105_alpha").keys}
        a, b = ui.layout.keys[0], ui.layout.keys[1]
        a.char, b.char = b.char, a.char
        a.is_frozen = True
        saved = tmp_path / "mine.json"
        monkeypatch.setattr(A.filedialog, "asksaveasfilename", lambda *x, **k: str(saved))
        assert ui.on_save_as()
        layout, path = ui._session_start_layout("generic_105_alpha")
        assert path == saved.resolve()
        got = {k.position_id: k for k in layout.keys}
        assert got[a.position_id].char == a.char and got[a.position_id].is_frozen
        assert {k.position_id: k.char for k in A.start_layout("generic_105_alpha").keys} == builtin
        saved.write_text("зіпсовано", encoding="utf-8")
        layout, path = ui._session_start_layout("generic_105_alpha")
        assert path is None
        assert {k.position_id: k.char for k in layout.keys} == builtin
    finally:
        settings.save(start_files=old)
        root.destroy()


def test_start_with_all_frozen_returns_to_idle():
    """QA 2026-11-26: рухомих літер < 2 -> ValueError у воркері; GUI висів на «Оптимізую...»."""
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        for key in ui.layout.keys:
            key.is_frozen = True
        ui.toggle_optimization()
        _wait(root, lambda: not ui.processor.is_running and ui.toasts.items)
        root.update()
        assert ui.button_panel.button_start.cget("text") == "Start"
        assert "Оптимізую" not in ui.status_var.get()
        assert "менше двох" in ui.toasts.items[-1].winfo_children()[0].cget("text")
    finally:
        root.destroy()


def test_open_layout_without_is_frozen(tmp_path, monkeypatch):
    """QA 2026-11-26: файл без поля is_frozen -> KeyError поза try в «Відкрити…»."""
    import json
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        data = [{"position_id": k.position_id, "char": k.char} for k in ui.layout.keys]
        a, b = [i for i, d in enumerate(data) if len(d["char"]) == 1 and d["char"].isalpha()][:2]
        data[a]["char"], data[b]["char"] = data[b]["char"], data[a]["char"]
        path = tmp_path / "no_frozen.json"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        monkeypatch.setattr("tkinter.filedialog.askopenfilename", lambda **kw: str(path))
        ui.on_open()
        root.update()
        chars = {k.position_id: k.char for k in ui.layout.keys}
        assert chars[data[a]["position_id"]] == data[a]["char"]
        assert not any(k.is_frozen for k in ui.layout.keys if k.position_id in (data[a]["position_id"], data[b]["position_id"]))
    finally:
        root.destroy()


def test_editor_tab_keeps_start_off_while_weights_rebuild():
    """QA 2026-11-26 (Corne): під час фонового _rebuild_weights вкладка «Редактор»
    знову вмикала Start, а done() потім підміняв processor під живим пошуком."""
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.MOVES_CONFIG,
                                on_layout_changed=A.make_score_display(A.STATISTIC, A.MOVES_CONFIG),
                                geometry_name="corne_42")
        root.update()
        if not ui._zmk_mode():
            pytest.skip("немає вкладок шарів")
        engine = ui.engine
        ui._rebuild_weights("тест")
        ui.show_tab("Редактор")
        assert ui.button_panel.button_start.cget("state") == "disabled"
        ui.toggle_optimization()                      # напр. гаряча клавіша — теж ні
        assert not ui.processor.is_running
        _wait(root, lambda: ui.engine is not engine)
        assert ui.button_panel.button_start.cget("state") == "normal"
    finally:
        root.destroy()


def test_worker_never_calls_tk_after_window_closed():
    """QA 2026-11-26: воркер кликав root.after з потоку -> закрили вікно під час пошуку ->
    RuntimeError у потоці. Тепер усе з потоків іде через чергу (_from_worker)."""
    import threading
    from uiux import app as A
    errors = []
    old_hook = threading.excepthook
    threading.excepthook = lambda a: errors.append(repr(a.exc_value))
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        ui.toggle_optimization()
        _wait(root, lambda: "ітерація" in ui.status_var.get())   # прогрес доходить до UI
        processor = ui.processor
        root.destroy()
        time.sleep(1.0)                                          # воркер ще шле прогрес
        processor.stop()
        processor._thread.join(30)
        assert not processor._thread.is_alive()
        assert errors == []
    finally:
        threading.excepthook = old_hook
        try:
            root.destroy()
        except tk.TclError:
            pass


def test_search_stop_returns_result_through_queue():
    from uiux import app as A
    root = tk.Tk()
    try:
        moves = A.load_moves("generic_105_alpha")
        ui = A.LayoutBuilderApp(root, A.STATISTIC, moves,
                                on_layout_changed=A.make_score_display(A.STATISTIC, moves),
                                geometry_name="generic_105_alpha")
        root.update()
        ui.toggle_optimization()
        _wait(root, lambda: "ітерація" in ui.status_var.get())
        ui.toggle_optimization()                                  # Stop
        _wait(root, lambda: ui.button_panel.button_start.cget("text") == "Start")
        assert not ui.processor.is_running and "Оптимізую" not in ui.status_var.get()
    finally:
        root.destroy()


def test_keyboard_label_and_layer_board_have_tooltips(tmp_path, monkeypatch):
    """QA 2026-11-26: без тултіпа були мітка «Клавіатура:» і дошка вкладок шарів."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("corne_42"), geometry_name="corne_42")
        root.update()
        assert ui.mode_label.cget("text") == "Клавіатура:" and ui.mode_label.bind("<Enter>")
        # мишу не рухаємо: «курсор над міткою» підміняємо (підказка перевіряє курсор сама)
        monkeypatch.setattr(A.tooltip.Tooltip, "pointer_here", lambda self: self.widget is ui.mode_label)
        monkeypatch.setitem(A.tooltip._mouse, "at", 0.0)
        monkeypatch.setitem(A.tooltip._mouse, "down", False)
        ui.mode_label.event_generate("<Enter>")
        root.after(A.tooltip.DELAY_MS + 100, root.quit)
        root.mainloop()
        shown = [w for w in root.winfo_children() if isinstance(w, tk.Label) and w.winfo_manager() == "place"
                 and "клавіатур" in w.cget("text")]
        assert shown
        lv = ui.layer_view
        assert lv.canvas.bind("<Enter>")
        assert "Дампу ще нема" in lv._tip_text() if lv.dump is None else lv._tip_text()
        if lv.dump is not None:
            for name in A.layer_view.lh.ORDER:
                ui.show_tab(name)
                assert name in lv._tip_text()
            ui.show_tab("Редактор")
        # QA: біля курсора, а не під усією дошкою (курсор підставний — справжню мишу не рухаємо)
        lv.canvas.winfo_pointerxy = lambda: (root.winfo_rootx() + 200, root.winfo_rooty() + 150)
        lv.tip._show()
        assert lv.tip._tip is not None
        info = lv.tip._tip.place_info()
        assert int(info["y"]) == 150 + A.px(20) and int(info["x"]) == 200 + A.px(12)
        lv._drag_start(type("E", (), {"x": -100, "y": -100})())   # клік ховає підказку
        assert lv.tip._tip is None
    finally:
        root.destroy()


def test_corne_file_in_standard_mode_is_other_keyboard(tmp_path, monkeypatch):
    """QA 2026-11-26: файл Corne у режимі «Звичайна» відхилявся як «набір символів не
    збігається», а не «розкладка для іншої клавіатури» (позиції Corne — підмножина ANSI)."""
    import json
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from config.main_config import CONFIG_DIR
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        corne = json.loads((CONFIG_DIR / "layout_seed5.json").read_text(encoding="utf-8"))
        assert len(corne) == len(A.geometry_config("corne_42")["positions"])
        assert "іншої клавіатури" in ui.layout_file_problem(corne)
        own = json.loads((CONFIG_DIR / "layout_standard_A.json").read_text(encoding="utf-8"))
        assert ui.layout_file_problem(own) is None
        old = own[:38]                     # старий файл режиму з меншою кількістю позицій
        assert A.layout_data_problem(old, ui.layout) != A.OTHER_KEYBOARD
        assert ui.set_geometry("corne_42")
        assert ui.layout_file_problem(corne) is None
        assert "іншої клавіатури" in ui.layout_file_problem(own)
    finally:
        root.destroy()


def test_unfreeze_all_button(monkeypatch):
    """«Кинути локер» знімає заморозку з усіх клавіш (модель і віджети), у будь-якому режимі."""
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.MOVES_CONFIG,
                                on_layout_changed=A.make_score_display(A.STATISTIC, A.MOVES_CONFIG),
                                geometry_name="corne_42")
        root.update()
        assert not ui.button_unfreeze.winfo_manager()      # заморожених нема — кнопки нема
        widgets = [s.current_key for s in ui.slots if s.current_key is not None][:3]
        for w in widgets:
            ui.toggle_freeze(type("E", (), {"widget": w})())
        assert all(w.is_frozen for w in widgets)
        assert ui.button_unfreeze.winfo_manager()
        before = [k.char for k in ui.layout.keys]
        ui.on_unfreeze_all()
        assert not ui._user_frozen()
        assert not any(w.is_frozen for w in widgets)
        assert [k.char for k in ui.layout.keys] == before
        assert not ui.button_unfreeze.winfo_manager()
        # службові (Shift, пробіл…) заморожені програмою — локер і ПКМ їх не чіпають
        mods = [k for k in ui.layout.keys if k.position_id in ui._fixed_ids()]
        assert mods and all(k.is_frozen for k in mods)
        mod_widget = next(s.current_key for s in ui.slots if s.current_key.key in mods)
        ui.toggle_freeze(type("E", (), {"widget": mod_widget})())
        assert mod_widget.is_frozen and mod_widget.key.is_frozen
        ui.on_unfreeze_all()                       # нема чого — нічого не падає
        assert all(k.is_frozen for k in mods)
        ui.on_mode("generic_105_alpha")
        root.update()
        ui.toggle_freeze(type("E", (), {"widget": ui.slots[5].current_key})())
        root.update()
        assert ui.button_unfreeze.winfo_manager()
        # ⓘ найправіша, локер — одразу лівіше, далі ↺-кнопки
        assert ui.button_about.winfo_rootx() > ui.button_unfreeze.winfo_rootx() > ui.button_ycuken.winfo_rootx()
    finally:
        root.destroy()


def test_tooltip_specific_to_its_widget(monkeypatch):
    """Підказка — лише коли курсор над своїм віджетом: курсор пішов (навіть без <Leave>) —
    зникає; над дочірньою міткою зі своєю підказкою — батьківська не показується; одна на раз;
    під час / одразу після кнопки миші — ні. Мишу не рухаємо: курсор підміняється."""
    from uiux import tooltip
    root = tk.Tk()
    try:
        root.geometry("400x300+50+50")
        key = tk.Label(root, text="г", width=8, height=4)
        key.place(x=20, y=20)
        mark = tk.Label(key, text="ґ")
        mark.place(relx=1.0, anchor="ne")
        other = tk.Label(root, text="к", width=8, height=4)
        other.place(x=200, y=20)
        root.update()
        tip_key, tip_mark = tooltip.add(key, "клавіша"), tooltip.add(mark, "мітка")
        tip_other = tooltip.add(other, "інша")
        where = {"w": key}

        def pointer(_self):
            w = where["w"]
            if w is None:
                return (0, 0)
            return (w.winfo_rootx() + 3, w.winfo_rooty() + w.winfo_height() - 3) if w is key else \
                (w.winfo_rootx() + 2, w.winfo_rooty() + 2)
        monkeypatch.setattr(tk.Misc, "winfo_pointerxy", pointer)
        monkeypatch.setitem(tooltip._mouse, "at", 0.0)
        monkeypatch.setitem(tooltip._mouse, "down", False)

        tip_key._due()
        assert tip_key._tip is not None and tooltip._active is tip_key
        where["w"] = None                                  # курсор пішов, <Leave> загубився
        tip_key._watch()
        assert tip_key._tip is None and tooltip._active is None

        where["w"] = mark                                  # над міткою — її підказка, не клавіші
        assert tip_mark.pointer_here() and not tip_key.pointer_here()
        tip_key._due()
        assert tip_key._tip is None
        tip_mark._due()
        assert tip_mark._tip is not None

        tip_other._show()                                  # одна на раз
        assert tip_mark._tip is None and tooltip._active is tip_other
        tip_other._hide()

        where["w"] = other
        monkeypatch.setitem(tooltip._mouse, "down", True)  # тягнуть — не показуємо
        tip_other._due()
        assert tip_other._tip is None
        monkeypatch.setitem(tooltip._mouse, "down", False)
        monkeypatch.setitem(tooltip._mouse, "at", tooltip.time.monotonic())   # щойно відпустили
        tip_other._due()
        assert tip_other._tip is None and tip_other._job is not None          # спробує пізніше
        tip_other._hide()
    finally:
        root.destroy()


def test_tooltip_delays_not_too_eager():
    """Windows: підказки вискакували надто швидко — кнопки 1 с, клавіші дошки 1.5 с."""
    from uiux import app as A
    assert A.tooltip.DELAY_MS >= 1000
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        key = ui.slots[0].current_key
        assert A.tooltip._owners[str(key)].delay >= 1500
    finally:
        root.destroy()


def test_altgr_mark_drag_moves_symbol(tmp_path):
    """ANSI: тягнемо мітку ґ з «г» на «к» — AltGr-символ переїжджає (ґ на «к»); на літеру з власним
    символом — міняються; на заморожену — ні. Зберігається у файлі й читається назад."""
    from types import SimpleNamespace
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        assert ui.geometry["altgr"] is not A.geometry_config("generic_105_alpha")["altgr"]
        by_char = {s.current_key.key.char: s.current_key for s in ui.slots}

        def mark_xy(w):                                  # середина AltGr-символу на полотні клавіші
            box = w.bbox(w.altgr_id)
            return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2

        def drag(src, dst):
            source, target = by_char[src], by_char[dst]
            mx, my = mark_xy(source)
            x = target.winfo_rootx() + target.winfo_width() // 2
            y = target.winfo_rooty() + target.winfo_height() // 2
            ui._key_press(SimpleNamespace(widget=source, x=mx, y=my, x_root=x, y_root=y))
            ev = SimpleNamespace(widget=source, x=0, y=0, x_root=x, y_root=y)
            ui._key_motion(ev)
            ui._key_release(ev)
            root.update()

        # наведення на символ — підсвітка; поза ним — ні
        g = by_char["г"]
        ui._altgr_hover(g, *mark_xy(g))
        assert g.itemcget(g.altgr_bg_id, "state") == "normal" and g.cget("cursor") == "fleur"
        ui._altgr_hover(g, 2, g.winfo_height() - 2)
        assert g.itemcget(g.altgr_bg_id, "state") == "hidden" and g.cget("cursor") == "hand2"
        # натиск поза символом — звичайне перетягування клавіші, AltGr не чіпаємо
        start = (g.current_slot.x, g.current_slot.y)
        ui._key_press(SimpleNamespace(widget=g, x=2, y=g.winfo_height() - 2,
                                      x_root=g.winfo_rootx() + 2, y_root=g.winfo_rooty() + 2))
        assert ui._altgr_drag is None and g.start_pos == start
        ui._key_release(SimpleNamespace(widget=g, x=2, y=2, x_root=g.winfo_rootx() + 2,
                                        y_root=g.winfo_rooty() + 2))
        root.update()
        by_char = {s.current_key.key.char: s.current_key for s in ui.slots}

        drag("г", "к")
        altgr = ui.geometry["altgr"]
        assert altgr.get("к") == "ґ" and "г" not in altgr
        assert by_char["к"].shown(by_char["к"].altgr_id) == "ґ"
        assert by_char["г"].shown(by_char["г"].altgr_id) == ""
        assert A.geometry_config("generic_105_alpha")["altgr"]["г"] == "ґ"   # спільна геометрія ціла
        drag("к", "і")                                  # ґ на «і», ї — назад на «к»
        assert altgr["і"] == "ґ" and altgr["к"] == "ї"
        by_char["а"].is_frozen = by_char["а"].key.is_frozen = True
        drag("і", "а")                                  # заморожена — не можна
        assert altgr["і"] == "ґ" and "а" not in altgr
        # без мітки — звичайне перетягування клавіші не зламане
        assert not ui._altgr_draggable(by_char["а"])

        path = tmp_path / "altgr.json"
        assert ui._save_to(path)
        data = json.loads(path.read_text(encoding="utf-8"))
        assert {d["char"]: d["altgr"] for d in data if "altgr" in d} == altgr
        saved = dict(altgr)
        ui._set_altgr(A.geometry_config("generic_105_alpha")["altgr"])
        assert A.altgr_from_data(data, ui.layout) == saved
    finally:
        root.destroy()


def test_file_hotkeys_work_with_cyrillic_layout():
    """Ctrl+O / Ctrl+S / Ctrl+Shift+S (FEATURES.md §4): за літерою або кодом фізичної клавіші —
    з українською розкладкою keysym «щ» / «і»; вимкнена кнопка (пошук, вкладка шару) — нічого."""
    from types import SimpleNamespace as E
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.MOVES_CONFIG, geometry_name="generic_105_alpha")
        root.update()
        called = []
        p = ui.button_panel
        for name in ("button_open", "button_save", "button_save_as"):
            getattr(p, name).config(command=lambda n=name: called.append(n))
        ws = root.tk.call("tk", "windowingsystem")
        code = {v: k for k, v in ui.FILE_KEYCODES.get(ws, {}).items()}
        assert ui._on_file_key(E(keysym="o", keycode=0, state=4)) == "break"
        assert ui._on_file_key(E(keysym="S", keycode=0, state=5)) == "break"
        if code:   # X11 / Windows: та сама фізична клавіша з кириличною розкладкою
            ui._on_file_key(E(keysym="Ukrainian_i", keycode=code["s"], state=4))
        assert ui._on_file_key(E(keysym="x", keycode=0, state=4)) is None
        p.button_save.config(state="disabled")
        ui._on_file_key(E(keysym="s", keycode=0, state=4))
        assert called == ["button_open", "button_save_as"] + (["button_save"] if code else [])
    finally:
        root.destroy()


def test_mode_dropdown(tmp_path, monkeypatch):
    """«Клавіатура ▾»: одна кнопка з назвою поточної; у меню — усі клавіатури в порядку GEOMETRIES_ORDER,
    поточна позначена; вибір пункту перемикає режим (і ISO — дошка будується), назва на кнопці оновлюється."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    monkeypatch.setenv("UKR_FEATURES", "all")
    from config import settings
    from config.main_config import GEOMETRY_TITLES
    from uiux import app as A
    from uiux.app_parts.consts import GEOMETRIES_ORDER
    from uiux.app_parts.tips import GEOMETRY_TIPS
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("corne_42"), geometry_name="corne_42")
        root.update()
        assert ui.button_mode.cget("text") == "Corne ▾"
        assert set(GEOMETRY_TIPS) == set(GEOMETRIES_ORDER)   # у кожної клавіатури — підказка
        # tk_popup на Windows — модальний цикл меню: у CI ніхто його не закриє (тест зависав) — підміна, як вище
        popups = []
        monkeypatch.setattr(A.tk.Menu, "tk_popup", lambda self, *a, **k: popups.append(self))
        menu = ui.show_mode_menu()
        assert popups == [menu]
        n = menu.index("end") + 1
        labels = [menu.entrycget(i, "label") for i in range(n)]
        assert [s.strip("✓ ") for s in labels] == [GEOMETRY_TITLES[g] for g in GEOMETRIES_ORDER]
        assert [s.startswith("✓") for s in labels] == [g == "corne_42" for g in GEOMETRIES_ORDER]   # поточна
        menu.invoke(GEOMETRIES_ORDER.index("generic_105_iso"))
        root.update()
        assert ui.geometry_name == "generic_105_iso" and settings.load().get("mode") == "generic_105_iso"
        assert ui.button_mode.cget("text") == "Звичайна (ISO) ▾"
        assert len(ui.slots) == len(ui.geometry["positions"])
        assert ui._mode_menu().entrycget(GEOMETRIES_ORDER.index("generic_105_iso"), "label") == "✓ Звичайна (ISO)"
    finally:
        root.destroy()
