"""Вікно «Налаштування» (кнопка-шестерня) — в оптимізаторі й у «Статистиці текстів».

Не модальне, як «Про програму» (uiux/about.py): друге натискання лише піднімає відкрите.
Розділ «Скін» — 6 скінів з config/skins.json у порядку `order` (зразок кольорів + назва) і
галочка «Іконки програм у стилі скіна». Вибір пишеться в settings.json одразу ("skin",
"skin_icons"); скін діє після перезапуску (uiux/theme.py читає його раз, під час імпорту) —
тому рядок «Застосується після перезапуску» і кнопка «Перезапустити зараз».
Іконки ярликів (Linux .desktop, Windows .lnk нашого інсталятора) — uiux/shortcut_icons.py.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tkinter as tk

from config import settings
from uiux import theme, tooltip
from uiux.theme import ACCENT, BG, BUTTON, BUTTON_HOVER, BUTTON_TEXT, FONT, PANEL, TEXT, TEXT_DIM, px
from uiux.widgets import RoundButton, place_over

SWATCH_FINGERS = ("pinky", "ring", "middle", "index")
RESTART_NOTE = "Застосується після перезапуску"
POLL_MS = 500       # як часто перевіряти, чи можна перезапустити (пошук міг почати / закінчитись)


def saved_skin(skins: dict | None = None) -> str:
    """Скін з settings.json (без UKR_SKIN): що вибрано у вікні."""
    skins = theme.SKINS if skins is None else skins
    name = settings.load().get("skin")
    return name if isinstance(name, str) and name in skins else theme.DEFAULT_SKIN


def restart_command() -> list[str]:
    """Команда, якою запустити цю саму програму ще раз.
    Зібраний exe (PyInstaller): sys.executable — сам exe, аргументи — sys.argv[1:].
    З Python: ті самі аргументи інтерпретатора (sys.orig_argv: і `-m uiux.app`, і `ukr_layout.py`)."""
    if getattr(sys, "frozen", False):
        return [sys.executable, *sys.argv[1:]]
    orig = getattr(sys, "orig_argv", None)
    if orig:
        return [sys.executable, *orig[1:]]
    return [sys.executable, *sys.argv]


def restart_program(command: list[str] | None = None) -> None:
    """Замінити процес новим запуском. Windows: os.execv ламає аргументи з пробілами й лишає
    консоль батька — тож новий процес (Popen) і вихід. PyInstaller: новий екземпляр має
    розпакувати / знайти своє оточення сам (PYINSTALLER_RESET_ENVIRONMENT)."""
    command = command or restart_command()
    env = dict(os.environ)
    if getattr(sys, "frozen", False):
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    if sys.platform == "win32":
        subprocess.Popen(command, env=env, close_fds=True)   # noqa: S603 — та сама програма
        os._exit(0)
    os.execve(command[0], command, env)


class SettingsWindow:
    """SettingsWindow.show(root, program, can_restart=, before_restart=) — відкрити або підняти.

    can_restart() -> bool — чи можна зараз перезапустити (оптимізатор: не йде пошук);
    before_restart() -> bool — підготуватись (зберегти розкладку…); False — не перезапускати;
    restart — сам перезапуск (тести підміняють);
    sections(body) — дописати розділи програми під скіном (оптимізатор: «Обчислення», «Статистика текстів»)."""

    def __init__(self, root: tk.Misc, program: str = "ukr-layout", can_restart=None, before_restart=None,
                 restart=None, sections=None):
        self.root = root
        self.program = program
        self.can_restart = can_restart or (lambda: True)
        self.before_restart = before_restart or (lambda: True)
        self.restart = restart or restart_program
        owner = root.winfo_toplevel()
        self.win = win = tk.Toplevel(root, bg=BG)
        win.withdraw()
        win.title("Налаштування")
        win.transient(owner)
        win.resizable(False, False)
        win.bind("<Escape>", lambda e: self.close())
        win.protocol("WM_DELETE_WINDOW", self.close)
        theme.set_window_icon(win, program)

        body = tk.Frame(win, bg=BG)
        body.pack(fill="both", expand=True, padx=px(22), pady=(px(16), px(16)))
        tk.Label(body, text="Налаштування", bg=BG, fg=TEXT, font=(FONT, 15, "bold"),
                 anchor="w").pack(fill="x")
        tk.Label(body, text="Скін", bg=BG, fg=ACCENT, font=(FONT, 10, "bold"),
                 anchor="w").pack(fill="x", pady=(px(10), px(4)))

        self.skin_var = tk.StringVar(value=saved_skin())
        self.radios: dict[str, tk.Radiobutton] = {}
        for name in theme.SKIN_ORDER:
            skin = theme.SKINS[name]
            row = tk.Frame(body, bg=BG)
            row.pack(fill="x", pady=px(2))
            r = tk.Radiobutton(row, variable=self.skin_var, value=name, command=self._skin_changed,
                               bg=BG, fg=TEXT, selectcolor=PANEL, activebackground=BG, activeforeground=TEXT,
                               highlightthickness=0, bd=0, takefocus=0)
            r.pack(side="left")
            sw = self._swatch(row, skin)
            sw.pack(side="left", padx=(px(2), px(10)))
            label = tk.Label(row, text=skin.get("title", name) + (" (зараз)" if name == theme.SKIN else ""),
                             bg=BG, fg=TEXT, font=(FONT, 11), anchor="w")
            label.pack(side="left")
            for w in (sw, label):        # клік по зразку / назві — як по кружечку
                w.bind("<Button-1>", lambda e, n=name: self._pick(n))
            self.radios[name] = r

        self.icons_var = tk.BooleanVar(value=theme.skin_icons_on())
        self._icons_last = self.icons_var.get()     # з чим ярлики зараз (для _icons_sync)
        self.icons_check = tk.Checkbutton(
            body, text="Іконки програм у стилі скіна", variable=self.icons_var, command=self._icons_changed,
            bg=BG, fg=TEXT, selectcolor=PANEL, activebackground=BG, activeforeground=TEXT,
            disabledforeground=TEXT_DIM, highlightthickness=0, bd=0, font=(FONT, 10), takefocus=0)
        self.icons_check.pack(anchor="w", pady=(px(10), 0))
        tooltip.add(self.icons_check, "Іконки вікон і ярликів (меню застосунків, робочий стіл, «Пуск»), "
                                      "створених нашим інсталятором, — у кольорах скіна.\n"
                                      "Вимкнено — звичні іконки.")
        if sections is not None:
            sections(body)

        self.note = tk.Label(body, text="", bg=BG, fg=TEXT_DIM, font=(FONT, 10), anchor="w", justify="left")
        self.note.pack(fill="x", pady=(px(10), 0))
        self.button_restart = RoundButton(body, text="Перезапустити зараз", command=self.on_restart,
                                          font=(FONT, 10, "bold"), bg=BUTTON, fg=BUTTON_TEXT,
                                          activebackground=BUTTON_HOVER, disabledforeground=TEXT_DIM,
                                          padx=12, pady=4, radius=theme.RADIUS, parent_bg=BG)
        tooltip.add(self.button_restart, self._restart_tip)
        self._update()

        place_over(win, owner)
        win.deiconify()
        win.lift()
        win.focus_force()
        self._poll()

    @staticmethod
    def _swatch(parent, skin: dict) -> tk.Canvas:
        """Зразок скіна: тло, акцент і 4 кольори пальців."""
        w, h = px(84), px(20)
        c = tk.Canvas(parent, width=w, height=h, bg=skin.get("bg", BG), highlightthickness=1,
                      highlightbackground=skin.get("line", TEXT_DIM), bd=0, cursor="hand2")
        c.create_rectangle(px(4), px(4), px(22), h - px(4), fill=skin.get("accent", ACCENT), outline="")
        fingers = skin.get("finger_bars") or skin.get("fingers", {})
        for i, f in enumerate(SWATCH_FINGERS):
            x = px(28) + i * px(13)
            c.create_rectangle(x, px(5), x + px(10), h - px(5), fill=fingers.get(f, TEXT_DIM), outline="")
        return c

    def _pick(self, name: str) -> None:
        self.skin_var.set(name)
        self._skin_changed()

    def _skin_changed(self) -> None:
        settings.save(skin=self.skin_var.get())
        self._icons_sync()
        self._update()

    def _icons_changed(self) -> None:
        settings.save(skin_icons=bool(self.icons_var.get()))
        self._icons_sync()
        self._update()

    def _icons_sync(self) -> None:
        """Ярлики нашого інсталятора — на іконку вибраного скіна (або назад на звичну), у фоні.
        Галочка вимкнена і була вимкнена — ярлики й так звичні, робити нічого."""
        on = bool(self.icons_var.get())
        if not on and not self._icons_last:
            return
        self._icons_last = on
        try:
            from uiux import shortcut_icons
            shortcut_icons.request(self.skin_var.get(), on)
        except Exception:
            pass      # ярлики — не привід ламати вікно

    def pending(self) -> bool:
        """Вибране відрізняється від того, з чим програма запущена."""
        return self.skin_var.get() != theme.SKIN or bool(self.icons_var.get()) != theme.SKIN_ICONS_AT_START

    def _restart_tip(self) -> str:
        if not self.can_restart():
            return "Спершу зупини пошук (Stop) — тоді можна перезапустити."
        return "Закрити й одразу знову відкрити програму — з новим скіном."

    def _update(self) -> None:
        if self.pending():
            self.note.config(text=RESTART_NOTE)
            if not self.button_restart.winfo_manager():
                self.button_restart.pack(anchor="w", pady=(px(6), 0))
            self.button_restart.config(state="normal" if self.can_restart() else "disabled")
        else:
            self.note.config(text="")
            self.button_restart.pack_forget()

    def _poll(self) -> None:
        if not self.exists():
            return
        self._update()
        self.win.after(POLL_MS, self._poll)

    def on_restart(self) -> None:
        if not self.can_restart() or not self.before_restart():
            self._update()
            return
        self.restart()

    def exists(self) -> bool:
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def close(self) -> None:
        if self.exists():
            self.win.destroy()

    def raise_(self) -> None:
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()

    @classmethod
    def show(cls, root: tk.Misc, program: str = "ukr-layout", **kw) -> "SettingsWindow":
        """Кнопка-шестерня: відкрити вікно; якщо вже відкрите з цього вікна — лише підняти."""
        top = root.winfo_toplevel()
        current = getattr(top, "_settings_window", None)
        if current is not None and current.exists():
            current.raise_()
            return current
        top._settings_window = cls(top, program, **kw)
        return top._settings_window


SETTINGS_TIP = "Налаштування: скін (вигляд програми), іконки"


def gear_button(parent, program: str = "ukr-layout", small: bool = True, **kw):
    """Кнопка-шестерня (не пакує): відкриває SettingsWindow; kw — до SettingsWindow."""
    from uiux.widgets import IconButton
    b = IconButton(parent, "gear", command=lambda: SettingsWindow.show(parent, program, **kw),
                   font=(FONT, 9 if small else 10, "bold"), bg=BUTTON, fg=BUTTON_TEXT,
                   activebackground=BUTTON_HOVER, disabledforeground=TEXT_DIM, padx=6 if small else 8,
                   pady=3 if small else 4, radius=6 if theme.BUTTON_STYLE == "outline" else theme.RADIUS)
    tooltip.add(b, SETTINGS_TIP + ".")
    return b
