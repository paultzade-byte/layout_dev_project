"""Скіни (config/skins.json -> uiux/theme.py), вікно «Налаштування», іконки ярликів."""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKINS = json.loads((ROOT / "config" / "skins.json").read_text(encoding="utf-8"))
ORDER = SKINS["order"]


def load_theme(monkeypatch, skin=None, settings_skin=None):
    """Свіжа копія uiux/theme.py (скін читається під час імпорту) — не чіпає вже імпортовану."""
    if skin is None:
        monkeypatch.delenv("UKR_SKIN", raising=False)
    else:
        monkeypatch.setenv("UKR_SKIN", skin)
    from config import settings
    monkeypatch.setattr(settings, "load", lambda: {"skin": settings_skin} if settings_skin else {})
    spec = importlib.util.spec_from_file_location("theme_under_test", ROOT / "uiux" / "theme.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# значення uiux/theme.py до скінів (2026-12-12) — «Ностальгія» мусить лишитись такою ж
OLD = {
    "BG": "#16181d", "PANEL": "#1f2229", "SLOT": "#2a2e37", "TEXT": "#e6e8ee", "TEXT_DIM": "#8b91a0",
    "ACCENT": "#7aa2f7", "BUTTON": "#2c313c", "BUTTON_HOVER": "#3a4050", "KEY_TEXT": "#16181d",
    "FROZEN_BG": "#2c313c", "FROZEN_FG": "#f6c177", "DROP_OK": "#ffffff", "DROP_BLOCKED": "#eb6f92",
}
OLD_FINGERS = {"PINKY": "#c4a7e7", "RING": "#9ccfd8", "MIDDLE": "#f6c177", "INDEX": "#a6da95", "THUMB": "#8b91a0"}
OLD_GROUPS = {"open": "#f6c177", "save": "#7aa2f7", "run": "#c4a7e7", "keyboard": "#a6da95",
              "picture": "#9ccfd8", "train": "#eb6f92"}


def test_nostalgia_constants_unchanged(monkeypatch):
    t = load_theme(monkeypatch, "nostalgia")
    for name, value in OLD.items():
        assert getattr(t, name) == value, name
    assert {f.name: c for f, c in t.FINGER_COLORS.items()} == OLD_FINGERS
    assert t.GROUP_COLORS == OLD_GROUPS
    want_font = {"win32": "Segoe UI", "darwin": "Helvetica Neue"}.get(sys.platform, "Ubuntu")
    assert t.FONT == want_font and t.KEY_FONT == (want_font, 17, "bold")
    assert (t.KEY_STYLE, t.BUTTON_STYLE) == ("fill", "outline")
    # те, чим код заміняв KEY_TEXT / «#…» у «Ностальгії», — ті самі кольори
    assert t.ACCENT_TEXT == t.FILL_TEXT == t.DROP_TEXT == t.BLOCKED_TEXT == t.INK == OLD["KEY_TEXT"]
    assert (t.TIP_BG, t.TIP_BORDER, t.LINK_HOVER, t.BUTTON_DISABLED) == ("#2f3542", "#4a5263", "#a9c1fb", "#888888")
    assert t.BUTTON_TEXT == t.TEXT
    assert t.blend("#ffffff", "#000000", 0.5) == "#808080"


@pytest.mark.parametrize("skin", ORDER)
def test_every_skin_loads_and_is_readable(monkeypatch, skin):
    t = load_theme(monkeypatch, skin)
    assert t.SKIN == skin and t.SKIN_TITLE == SKINS["skins"][skin]["title"]
    assert t.KEY_STYLE in t.KEY_STYLES and t.BUTTON_STYLE in t.BUTTON_STYLES
    assert set(t.FINGER_COLORS) == set(t.FINGER_BARS) == set(t.FINGER_FILLS)
    assert set(t.GROUP_COLORS) == set(OLD_GROUPS)
    assert t.contrast(t.TEXT, t.BG) >= 4.5
    assert t.contrast(t.BUTTON_TEXT, t.BUTTON) >= 4.5
    assert t.contrast(t.TEXT, t.PANEL) >= 4.5
    assert t.contrast(t.ACCENT_TEXT, t.ACCENT) >= 4.0      # жирний текст на вибраній кнопці
    if skin != "nostalgia":                                # там — старий дизайн (4.1), не чіпаємо
        assert t.contrast(t.TEXT_DIM, t.BUTTON) >= 4.5     # вимкнена кнопка (напр. «Старт» статистики)
    for color in t.FINGER_COLORS.values():                 # схема шарів: текст на кольорі пальця
        best = max(t.contrast(c, color) for c in (t.FILL_TEXT, t.TEXT, "#ffffff"))
        got = t.contrast(t.text_on(color), color)
        # великий жирний напис (17 pt): ≥ 4.5, а де середній тон не дає 4.5 ні чорному, ні білому
        # (бірюзовий / зелений «Паперу») — найкращий з можливих і не менше 3:1 (WCAG для великого тексту)
        assert got >= 4.5 or (got == best and got >= 3.0), (skin, color, t.text_on(color), got)
    if skin == "nostalgia":
        assert {t.text_on(c) for c in t.FINGER_COLORS.values()} == {OLD["KEY_TEXT"]}
    face = t.KEY_FACE if t.KEY_STYLE in ("bar", "led") else None
    if face:
        assert t.contrast(t.KEY_TEXT, face) >= 4.5
    for c in (t.TOAST_TEXT, t.INK):
        assert t.contrast(c, "#fbe9be") >= 4.5               # жовті сповіщення / інвітейшн


def test_unknown_or_missing_skin_is_nostalgia(monkeypatch):
    assert load_theme(monkeypatch, "нема-такого").SKIN == "nostalgia"
    assert load_theme(monkeypatch, None).SKIN == "nostalgia"
    assert load_theme(monkeypatch, None, settings_skin="riso").SKIN == "riso"     # з settings.json
    assert load_theme(monkeypatch, "paper", settings_skin="riso").SKIN == "paper"  # UKR_SKIN важливіший
    assert load_theme(monkeypatch, None, settings_skin=["paper"]).SKIN == "nostalgia"


def test_broken_skins_file_falls_back(monkeypatch, tmp_path):
    bad = tmp_path / "skins.json"
    bad.write_text("{не json", encoding="utf-8")
    from config import paths
    monkeypatch.setattr(paths, "CONFIG_DIR", tmp_path)
    t = load_theme(monkeypatch, "paper")
    assert t.SKIN == "nostalgia" and t.SKIN_ORDER == ["nostalgia"] and t.BG == OLD["BG"]


def test_partial_or_broken_skin_falls_back_per_key(monkeypatch, tmp_path):
    """Неповний скін (без частини пальців / груп / шрифтів, кривий колір чи радіус) не валить імпорт:
    чого бракує — з «Ностальгії», finger_bars / finger_fills — з пальців самого скіна."""
    data = {"default": "nostalgia", "order": ["nostalgia", "part"], "skins": {
        "nostalgia": SKINS["skins"]["nostalgia"],
        "part": {"title": "Частковий", "bg": "не колір", "text": "#101010", "radius": "x",
                 "fingers": {"pinky": "#000001"}, "finger_bars": {"ring": "#000002"}, "groups": {"run": "#000003"},
                 "font": {}, "key_style": "bar"}}}
    (tmp_path / "skins.json").write_text(json.dumps(data), encoding="utf-8")
    from config import paths
    monkeypatch.setattr(paths, "CONFIG_DIR", tmp_path)
    t = load_theme(monkeypatch, "part")
    assert t.SKIN == "part" and t.SKIN_TITLE == "Частковий" and t.KEY_STYLE == "bar"
    assert t.BG == OLD["BG"] and t.TEXT == "#101010" and t.RADIUS == 6
    assert {f.name: c for f, c in t.FINGER_COLORS.items()} == {**OLD_FINGERS, "PINKY": "#000001"}
    assert t.FINGER_BARS[t.Finger.RING] == "#000002" and t.FINGER_BARS[t.Finger.PINKY] == "#000001"
    assert t.FINGER_FILLS[t.Finger.PINKY] == "#000001" and t.FINGER_FILLS[t.Finger.THUMB] == OLD_FINGERS["THUMB"]
    assert t.GROUP_COLORS == {**OLD_GROUPS, "run": "#000003"}
    assert t.FONT == load_theme(monkeypatch, "nostalgia").FONT and t.MONO_FONT


PICTURE_CHECK = """
import re, sys
from config.main_config import geometry_config, start_layout
from uiux import render, theme
name = "corne_42"
svg = render.render_svg(start_layout(name).keys, geometry_config(name), name)
assert theme.SKIN == sys.argv[1], theme.SKIN
assert f'<rect width="100%" height="100%" fill="{theme.PANEL}"/>' in svg
used = set(re.findall('fill="(#[0-9a-fA-F]{6})"', svg))
for finger, color in theme.FINGER_COLORS.items():
    if finger.name != "THUMB":
        assert {color, theme.FINGER_BARS[finger]} & used, (finger, used)
for c in render._cells(start_layout(name).keys, geometry_config(name), name):
    assert theme.contrast(c["ink"], c["color"]) >= 4.5, c
with render.Image.open(render.save(start_layout(name).keys, geometry_config(name), name, sys.argv[2])) as image:
    assert "#%02x%02x%02x" % image.getpixel((1, 1)) == theme.PANEL.lower()
"""


@pytest.mark.parametrize("skin", json.loads((ROOT / "config" / "skins.json").read_text(encoding="utf-8"))["order"])
def test_picture_in_colors_of_current_skin(skin, tmp_path):
    """«Скрін» — у кольорах увімкненого скіна, літери читаються (автор, 2027-01-01)."""
    env = {**os.environ, "UKR_SKIN": skin, "UKR_FEATURES": "all", "LAYOUT_USER_DIR": str(tmp_path)}
    done = subprocess.run([sys.executable, "-c", PICTURE_CHECK, skin, str(tmp_path / "x.png")], cwd=ROOT, env=env,
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_skin_icon_path(monkeypatch):
    from uiux import theme
    old = theme.skin_icon_path("ukr-layout", "nostalgia")
    assert old == ROOT / "packaging" / "icons" / "ukr-layout.png"
    for skin in ORDER[1:]:
        for app in ("ukr-layout", "ukr-stats", "ukr-live"):
            for ext in ("png", "ico"):
                path = theme.skin_icon_path(app, skin, ext)
                assert path == ROOT / "packaging" / "icons" / "skins" / skin / f"{app}.{ext}", (skin, app, ext)
    assert theme.skin_icon_path("ukr-layout", "нема-такого") == old          # немає файлу — стара
    assert theme.skin_icon_path("нема-програми", "paper") is None
    # вікно: лише з галочкою
    monkeypatch.setattr(theme, "SKIN", "paper")
    monkeypatch.setattr(theme, "skin_icons_on", lambda: False)
    assert theme.window_icon_path("ukr-stats") == ROOT / "packaging" / "icons" / "ukr-stats.png"
    monkeypatch.setattr(theme, "skin_icons_on", lambda: True)
    assert theme.window_icon_path("ukr-stats").parent.name == "paper"


def test_spec_ships_skins():
    spec = (ROOT / "packaging" / "ukr_layout.spec").read_text(encoding="utf-8")
    assert '"skins.json"' in spec and 'icons/skins/' in spec
    assert 'assets/fonts/' in spec and '".txt"' in spec      # шрифти скінів разом з OFL.txt


# ------------------------------------------------------------------ ярлики (лише моки)
def _desktop(root, app, icon="/old.png"):
    return (f"[Desktop Entry]\nType=Application\nName=X\nExec=\"{root}/.venv/bin/python\" \"{root}/{app}.py\"\n"
            f"Path={root}\nIcon={icon}\nTerminal=false\n")


def test_linux_shortcuts_rewritten_only_if_ours(tmp_path):
    from uiux import shortcut_icons as si
    apps, desk = tmp_path / "apps", tmp_path / "desk"
    apps.mkdir()
    desk.mkdir()
    root = tmp_path / "proj"
    (apps / "ukr-layout.desktop").write_text(_desktop(root, "ukr_layout"), encoding="utf-8")
    (desk / "ukr-stats.desktop").write_text(_desktop(root, "ukr_stats"), encoding="utf-8")
    foreign = _desktop(tmp_path / "proj_other", "ukr_live")      # інша копія проєкту — не наш
    (apps / "ukr-live.desktop").write_text(foreign, encoding="utf-8")
    (apps / "other.desktop").write_text(_desktop(root, "x"), encoding="utf-8")

    changed = si.update_linux("paper", True, dirs=[apps, desk], root=root)
    assert sorted(p.name for p in changed) == ["ukr-layout.desktop", "ukr-stats.desktop"]
    text = (apps / "ukr-layout.desktop").read_text(encoding="utf-8")
    assert f"Icon={ROOT / 'packaging' / 'icons' / 'skins' / 'paper' / 'ukr-layout.png'}" in text
    assert text.count("Icon=") == 1 and "Exec=" in text and text.endswith("\n")
    assert (apps / "ukr-live.desktop").read_text(encoding="utf-8") == foreign
    # вимкнули галочку — назад на звичну
    si.update_linux("paper", False, dirs=[apps, desk], root=root)
    text = (desk / "ukr-stats.desktop").read_text(encoding="utf-8")
    assert f"Icon={ROOT / 'packaging' / 'icons' / 'ukr-stats.png'}" in text
    # nostalgia з галочкою — теж звична; повторний виклик нічого не міняє
    assert si.update_linux("nostalgia", True, dirs=[apps, desk], root=root) == []
    assert si.update_linux("paper", True, dirs=[tmp_path / "нема"], root=root) == []


def test_linux_student_shortcut_follows_skin(tmp_path):
    """«Учень» — окремий репозиторій: його ярлик теж під скін, хоч Exec= веде не в цю теку."""
    from uiux import shortcut_icons as si
    apps = tmp_path / "apps"
    apps.mkdir()
    student = tmp_path / "layout_student"
    (apps / "ukr-student.desktop").write_text(_desktop(student, "ukr_student"), encoding="utf-8")
    changed = si.update_linux("riso", True, dirs=[apps], root=tmp_path / "proj")
    assert [p.name for p in changed] == ["ukr-student.desktop"]
    text = (apps / "ukr-student.desktop").read_text(encoding="utf-8")
    assert f"Icon={ROOT / 'packaging' / 'icons' / 'skins' / 'riso' / 'ukr-student.png'}" in text
    si.update_linux("riso", False, dirs=[apps], root=tmp_path / "proj")
    text = (apps / "ukr-student.desktop").read_text(encoding="utf-8")
    assert f"Icon={ROOT / 'packaging' / 'icons' / 'ukr-student.png'}" in text
    # чужий ukr-student.desktop (інша програма) не чіпаємо
    (apps / "ukr-student.desktop").write_text(_desktop(student, "other"), encoding="utf-8")
    assert si.update_linux("riso", True, dirs=[apps], root=tmp_path / "proj") == []


def test_ours_and_rewrite_helpers(tmp_path):
    from uiux import shortcut_icons as si
    root = tmp_path / "a"
    assert si.ours(_desktop(root, "ukr_layout"), root)
    assert not si.ours(_desktop(tmp_path / "ab", "ukr_layout"), root)      # префікс — не та тека
    assert not si.ours("[Desktop Entry]\nIcon=x\n", root)
    icon = tmp_path / "i.png"     # .desktop — лише Linux; шлях у форматі ОС (на Windows — з «\\»)
    assert si.rewrite_desktop("A=1\n", icon) == f"A=1\nIcon={icon}\n"


def test_windows_shortcuts_only_existing(monkeypatch, tmp_path):
    import base64
    from uiux import shortcut_icons as si
    # лапки, які PowerShell вважає лапками рядка, і кирилиця — у теці exe
    exe_dir = tmp_path / "Завантаження ’ ‘ ‚ ‛ ' ukr-layout"
    exe_dir.mkdir()
    desk = tmp_path / "Робочий стіл ’'"
    desk.mkdir()
    lnk = desk / "Оптимізатор розкладки.lnk"
    lnk.write_bytes(b"lnk")
    missing = desk / "Живий друк.lnk"
    monkeypatch.setattr(si, "lnk_paths", lambda: [("ukr-layout", lnk), ("ukr-live", missing)])
    monkeypatch.setattr(sys, "executable", str(exe_dir / "ukr-layout.exe"))
    calls = []
    run = lambda script, env: calls.append((script, env))
    assert si.update_windows("paper", True, run=run) is None                # не exe — нічого
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    script, env = si.update_windows("paper", True, run=run)
    assert calls == [(script, env)]
    assert "IShellLinkW" in script and "WScript" not in script
    # у тексті скрипта — жодного шляху й жодної з цих лапок; шляхи — у змінних середовища, без змін
    for bad in (str(tmp_path), "Завантаження", "Оптимізатор", "’", "‘", "‚", "‛", "'"):
        assert bad not in script, bad
    assert env == {"UKR_SHORTCUT_LNK_0": str(lnk), "UKR_SHORTCUT_EXE_0": str(exe_dir / "ukr-layout.exe"),
                   "UKR_SHORTCUT_ICO_0": str(ROOT / "packaging" / "icons" / "skins" / "paper" / "ukr-layout.ico")}
    assert "-lt 1;" in script                                              # лише наявний ярлик
    # -EncodedCommand: UTF-16LE base64, назад — той самий текст
    assert base64.b64decode(si.encoded(script)).decode("utf-16-le") == script
    script, env = si.update_windows("paper", False, run=run)               # назад — іконка з exe
    assert env["UKR_SHORTCUT_ICO_0"] == env["UKR_SHORTCUT_EXE_0"]
    assert not hasattr(si, "_ps_quote")
    lnk.unlink()
    assert si.update_windows("paper", True, run=run) is None               # немає ярликів — нічого


def test_run_powershell_uses_encoded_command_and_env(monkeypatch):
    from uiux import shortcut_icons as si
    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"], seen["env"] = cmd, kw["env"]
    monkeypatch.setattr(si.subprocess, "run", fake_run)
    si._run_powershell("Write-Host 1", {"UKR_SHORTCUT_LNK_0": "C:\\Тека ’'\\a.lnk"})
    assert "-EncodedCommand" in seen["cmd"] and "-Command" not in seen["cmd"]
    assert seen["env"]["UKR_SHORTCUT_LNK_0"] == "C:\\Тека ’'\\a.lnk" and "PATH" in seen["env"]


def test_restart_command(monkeypatch):
    from uiux import settings_window as sw
    monkeypatch.setattr(sys, "executable", "/x/ukr-layout.exe")
    monkeypatch.setattr(sys, "argv", ["/x/ukr-layout.exe", "--a"])
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert sw.restart_command() == ["/x/ukr-layout.exe", "--a"]
    monkeypatch.setattr(sys, "frozen", False)
    monkeypatch.setattr(sys, "executable", "/v/python")
    monkeypatch.setattr(sys, "orig_argv", ["python3", "-m", "uiux.app"], raising=False)
    assert sw.restart_command() == ["/v/python", "-m", "uiux.app"]


def test_restart_drops_skin_env(monkeypatch):
    """Вибір у вікні після перезапуску не перекриває UKR_SKIN, з яким запустили (бага 2026-12-20)."""
    from uiux import settings_window as sw
    seen = {}
    monkeypatch.setenv("UKR_SKIN", "planet")
    monkeypatch.setenv("UKR_FEATURES", "all")
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(sw.os, "execve", lambda exe, cmd, env: seen.update(env=env))
    sw.restart_program(["/v/python", "ukr_layout.py"])
    assert "UKR_SKIN" not in seen["env"] and seen["env"]["UKR_FEATURES"] == "all"


# ------------------------------------------------------------------ GUI
tk = pytest.importorskip("tkinter")
needs_display = pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt",
                                   reason="немає дисплея (запусти через xvfb-run)")


@needs_display
def test_settings_window_saves_and_restarts(monkeypatch):
    from config import settings
    from uiux import settings_window as sw
    from uiux import shortcut_icons, theme
    synced = []
    monkeypatch.setattr(shortcut_icons, "request", lambda skin, on: synced.append((skin, on)))
    settings.save(skin=theme.SKIN, skin_icons=False)
    state = {"can": True, "prepared": 0, "restarted": 0, "ok": True}

    def before():
        state["prepared"] += 1
        return state["ok"]
    root = tk.Tk()
    try:
        w = sw.SettingsWindow.show(root, "ukr-layout", can_restart=lambda: state["can"], before_restart=before,
                                   restart=lambda: state.__setitem__("restarted", state["restarted"] + 1))
        assert sw.SettingsWindow.show(root) is w                       # друге натискання — те саме вікно
        assert w.win.title() == "Налаштування"
        assert list(w.radios) == ORDER
        root.update()
        assert w.note.cget("text") == "" and not w.button_restart.winfo_manager()
        other = next(n for n in ORDER if n != theme.SKIN)
        w._pick(other)
        assert settings.load()["skin"] == other
        assert synced == []           # галочка вимкнена й була вимкнена — ярлики не чіпаємо
        root.update()
        assert w.note.cget("text") == sw.RESTART_NOTE and w.button_restart.winfo_manager()
        w.icons_var.set(True)
        w._icons_changed()
        assert settings.load()["skin_icons"] is True and synced == [(other, True)]
        w._pick(theme.SKIN)                                          # з галочкою — скін теж міняє ярлики
        assert synced[-1] == (theme.SKIN, True)
        w._pick(other)
        state["can"] = False                                         # іде пошук — кнопка вимкнена
        w._update()
        assert w.button_restart.cget("state") == "disabled"
        w.on_restart()
        assert state["restarted"] == 0
        state["can"], state["ok"] = True, False                      # «Скасувати» в питанні про збереження
        w._update()
        w.on_restart()
        assert state["prepared"] == 1 and state["restarted"] == 0
        state["ok"] = True
        w.on_restart()
        assert state["restarted"] == 1
        w._pick(theme.SKIN)
        w.icons_var.set(theme.SKIN_ICONS_AT_START)
        w._icons_changed()
        assert synced[-1] == (theme.SKIN, False)                     # вимкнули — назад на звичні
        assert w.note.cget("text") == "" and not w.pending()         # повернули як було — перезапуск не треба
        w.close()
        assert not w.exists()
    finally:
        root.destroy()


SMOKE = r"""
import faulthandler, json, os, sys, tkinter as tk
faulthandler.dump_traceback_later(240, exit=True)   # зависло (Windows CI) — стек у stderr, а не мовчазний тайм-аут
tk.Menu.tk_popup = lambda self, *a, **k: None   # tk_popup на Windows — модальний цикл меню (як у test_gui.py)
sys.path.insert(0, os.getcwd())
results = {}
for skin in sys.argv[1:]:
    os.environ["UKR_SKIN"] = skin
    for name in [m for m in sys.modules if m == "uiux" or m.startswith("uiux.")]:
        del sys.modules[name]
    from uiux import app as A, theme
    root = tk.Tk()
    ui = A.LayoutBuilderApp(root, A.STATISTIC, A.MOVES_CONFIG, geometry_name="corne_42")
    root.update()
    p = ui.button_panel
    menu = None
    if ui.button_files is not None:
        menu = ui.show_file_menu(); menu.unpost()
        labels = [menu.entrycget(i, "label") for i in range(menu.index("end") + 1) if menu.type(i) in ("command", "cascade")]
    else:
        labels = []
    # FEATURES.md §4: Reheat лише під час пошуку, «Шари ▾», ⟳/↺ лише на шарі, CPU/«Статистика» — у «Налаштуваннях»
    extra = dict(reheat=bool(p.button_reheat.winfo_ismapped()), cpu=bool(ui.button_cpu.winfo_ismapped()),
                 tabs=sum(bool(b.winfo_ismapped()) for b in ui.tabs.values()),
                 refresh=bool(ui.button_refresh_layers.winfo_ismapped()))
    if A.NEW_LOOK:
        closed = sum(bool(b.winfo_ismapped()) for b in ui.tabs.values())
        ui.on_editor_tab(); root.update()        # «Редактор ▸» — відкрити ряд шарів
        opened = sum(bool(b.winfo_ismapped()) for b in ui.tabs.values())
        ui.show_tab("CYR"); root.update()
        extra.update(layers=(closed, opened), editor_title=ui.tabs["Редактор"].cget("text"),
                     refresh_on_layer=bool(ui.button_refresh_layers.winfo_ismapped()))
        ui.on_editor_tab(); root.update()        # з шару — назад до дошки
        extra.update(back=ui.current_tab)
        ui.on_editor_tab(); root.update()        # ще раз — сховати ряд
        extra.update(hidden=sum(bool(b.winfo_ismapped()) for b in ui.tabs.values()))
        ui.status_var.set("Штраф: 100.00"); root.update()   # велика цифра і рядок стану внизу (app_parts/score.py)
        extra.update(score=ui.score_number.cget("text"), line=ui.status_line.cget("text"),
                     caption=ui.board_title.cget("text"))
        sw = __import__("uiux.settings_window", fromlist=["x"]).SettingsWindow.show(root, sections=ui._settings_sections)
        root.update()
        extra.update(cpu_radios=sorted(ui.settings_cpu_buttons), stats=ui.settings_stats_button.cget("text"))
        sw.close()
    ui.on_mode("generic_105_alpha"); root.update()
    extra.update(ycuken_top=bool(ui.button_ycuken.winfo_ismapped()), top_w=ui.mode_bar.winfo_reqwidth())
    if ui.button_files is not None:
        m2 = ui.show_file_menu(); m2.unpost()
        labels2 = [m2.entrycget(i, "label") for i in range(m2.index("end") + 1) if m2.type(i) in ("command", "cascade")]
    else:
        labels2 = []
    w = p.button_frame.winfo_width()
    tx = p.button_train.winfo_rootx() - p.button_frame.winfo_rootx() + p.button_train.winfo_width() / 2
    caps = sum(1 for s in ui.slots if s.current_key is not None and s.current_key.find_withtag("cap"))
    mods = [s.current_key for s in ui.slots if s.current_key is not None and s.current_key.key.position_id in s.current_key.mod_ids]
    mod_look = sorted({(w.cget("bg"), w.cget("highlightbackground"), w.itemcget(w.text_id, "fill")) for w in mods})
    want_mod = [(theme.SLOT, theme.TEXT_DIM, theme.TEXT_DIM)] if A.NEW_LOOK else [(theme.FROZEN_BG, theme.FROZEN_FG, theme.FROZEN_FG)]
    results[skin] = dict(skin=theme.SKIN, new=A.NEW_LOOK, files=ui.button_files is not None,
                         gear=bool(ui.button_settings.winfo_ismapped()), open_mapped=bool(p.button_open.winfo_ismapped()),
                         train_center=abs(tx - w / 2), labels=labels, labels2=labels2, caps=caps,
                         keys=len(ui.slots), mods_ok=bool(mods) and mod_look == want_mod, mod_look=mod_look, **extra)
    root.destroy()
print(json.dumps(results))
"""


@needs_display
def test_main_window_builds_under_every_skin():
    """Головне вікно в кожному скіні (один підпроцес: скін читається під час імпорту)."""
    env = {**os.environ, "OPENBLAS_NUM_THREADS": "1"}
    out = subprocess.run([sys.executable, "-c", SMOKE, *ORDER], cwd=ROOT, env=env, capture_output=True,
                         text=True, timeout=300)
    assert out.returncode == 0, out.stderr[-6000:]
    res = json.loads(out.stdout.strip().splitlines()[-1])
    for skin in ORDER:
        r = res[skin]
        assert r["skin"] == skin and r["gear"], skin
        assert r["mods_ok"], (skin, r["mod_look"])        # службові: нові скіни — нейтральні, nostalgia — як було
        if skin == "nostalgia":
            assert not r["new"] and not r["files"] and r["open_mapped"] and r["caps"] == 0
        else:
            assert r["new"] and r["files"] and not r["open_mapped"], skin
            menu = ["Відкрити…", "Зберегти", "Зберегти як…", "ПОЧАТИ З…", "    ↺ ЙЦУКЕН", "    Інші українські",
                    "    ↺ За замовчуванням", "Скрін", "Експорт…"]
            assert r["labels"] == menu and r["labels2"] == menu, skin   # «Почати з…» замість ↺-кнопок
            assert not r["ycuken_top"] and r["top_w"] < 1000, (skin, r["top_w"])
            assert not r["reheat"] and not r["cpu"] and not r["refresh"], skin
            assert r["tabs"] == 1 and r["layers"] == [1, 12] and r["hidden"] == 1, (skin, r["layers"])
            assert r["score"] == "100.00" and r["line"].startswith("Штраф 100.00 — "), (skin, r["line"])
            assert r["caption"].startswith("Corne"), skin
            assert r["editor_title"] == "Редактор ▾" and r["refresh_on_layer"] and r["back"] == "Редактор", skin
            assert r["cpu_radios"] == [25, 50, 75, 100] and r["stats"].startswith("Вбудована"), skin
            assert r["train_center"] <= 2, (skin, r["train_center"])     # «Тренування» справді по центру
            assert r["caps"] > 0, skin                                     # ковпачки в стилі скіна


def test_shortcut_request_runs_in_background_latest_wins(monkeypatch):
    """Оновлення ярликів — у фоні, одне за раз; запити під час роботи зливаються в найсвіжіший."""
    import threading
    from uiux import shortcut_icons as si
    gate, started, done = threading.Event(), threading.Event(), []

    def slow(skin, on):
        started.set()
        gate.wait(5)
        done.append((skin, on, threading.current_thread() is threading.main_thread()))
    monkeypatch.setattr(si, "update", slow)
    t = si.request("paper", True)
    assert started.wait(5)                     # перше вже йде, головний потік не чекає
    assert si.request("riso", True) is t       # той самий потік, не другий
    si.request("relief", False)
    gate.set()
    t.join(5)
    assert not t.is_alive()
    assert done == [("paper", True, False), ("relief", False, False)]   # riso замінено свіжішим
    assert si._worker is None and si._pending is None


@needs_display
def test_before_restart_sees_altgr_and_frozen(monkeypatch, tmp_path):
    """Перезапуск питає «Зберегти?», якщо змінено лише AltGr (перетягнули ґ) чи заморожено клавішу."""
    from config import settings
    from uiux import app as A
    old_start = settings.load().get("start_files")
    settings.save(start_files={})
    asked = []
    answer = {"v": None}
    monkeypatch.setattr(A.messagebox, "askyesnocancel", lambda *a, **k: asked.append(a) or answer["v"])
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.MOVES_CONFIG, geometry_name="generic_105_alpha")
        root.update()
        assert not ui._unsaved_changes() and ui._before_restart() and not asked
        # лише AltGr: символ на іншу літеру
        altgr = ui.geometry["altgr"]
        src = next(iter(altgr))
        dst = next(k.char for k in ui.layout.keys if len(k.char) == 1 and k.char.isalpha() and k.char not in altgr)
        ui._altgr_move(src, dst)
        assert ui._unsaved_changes()
        assert ui._before_restart() is False and len(asked) == 1        # «Скасувати» — не перезапускати
        answer["v"] = False
        assert ui._before_restart() is True                              # «Ні» — перезапуск без збереження
        ui._altgr_move(dst, src)
        assert not ui._unsaved_changes()
        # лише заморожена клавіша
        key = next(k for k in ui.layout.keys if not k.is_frozen)
        key.is_frozen = True
        assert ui._unsaved_changes()
        # збережено — питати нема чого (наступний старт — з цього файлу)
        assert ui._save_to(tmp_path / "saved.json")
        assert not ui._unsaved_changes()
        ui._altgr_move(src, dst)
        assert ui._unsaved_changes()
        assert ui._save_to(tmp_path / "saved.json") and not ui._unsaved_changes()
    finally:
        root.destroy()
        settings.save(start_files=old_start or {})
