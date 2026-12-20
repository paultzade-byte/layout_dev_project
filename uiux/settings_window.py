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
    # перезапуск — щоб застосувати вибране у вікні; UKR_SKIN (скрін, запуск з консолі) інакше перекрив би вибір
    env.pop("UKR_SKIN", None)
    if getattr(sys, "frozen", False):
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    if sys.platform == "win32":
        subprocess.Popen(command, env=env, close_fds=True)   # noqa: S603 — та сама програма
        os._exit(0)
    os.execve(command[0], command, env)


def section(parent, title: str) -> tk.Frame:
    """Заголовок розділу: моноширинні великі літери і лінія до правого краю (як на макетах C1–C5).
    Ним же користуються розділи програми (оптимізатор: «Обчислення», «Статистика текстів»)."""
    row = tk.Frame(parent, bg=BG)
    row.pack(fill="x", pady=(px(14), px(6)))
    tk.Label(row, text=title.upper(), bg=BG, fg=TEXT_DIM, font=(theme.MONO_FONT, 9, "bold")).pack(side="left")
    line = tk.Frame(row, bg=theme.LINE, height=1)
    line.pack(side="left", fill="x", expand=True, padx=(px(6), 0))
    return row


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
        body.pack(fill="both", expand=True, padx=px(22), pady=(px(14), px(16)))
        # шапка: лише назва (закривається системним ✕ або Esc — пояснювати не треба, автор 2026-12-15)
        head = tk.Frame(body, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text="Налаштування", bg=BG, fg=TEXT, font=(FONT, 15, "bold"), anchor="w").pack(side="left")
        self._rule(body, dash=True).pack(fill="x", pady=(px(8), 0))
        section(body, "Вигляд")

        self.skin_var = tk.StringVar(value=saved_skin())
        self.radios: dict[str, tk.Radiobutton] = {}
        self.cards: dict[str, tk.Frame] = {}
        grid = tk.Frame(body, bg=BG)
        grid.pack(fill="x")
        grid.columnconfigure((0, 1), weight=1, uniform="card")
        for i, name in enumerate(theme.SKIN_ORDER):
            skin = theme.SKINS[name]
            # картка скіна: рамка (вибраний — кольору акценту, товща), кружечок, зразок, назва
            card = tk.Frame(grid, bg=BG, highlightthickness=1, highlightbackground=TEXT, highlightcolor=TEXT)
            card.grid(row=i // 2, column=i % 2, sticky="ew", padx=(0 if i % 2 == 0 else px(4), px(4) if i % 2 == 0 else 0),
                      pady=px(3))
            r = tk.Radiobutton(card, variable=self.skin_var, value=name, command=self._skin_changed,
                               bg=BG, fg=TEXT, selectcolor=PANEL, activebackground=BG, activeforeground=TEXT,
                               highlightthickness=0, bd=0, takefocus=0)
            r.pack(side="left", padx=(px(8), 0), pady=px(6))
            sw = self._swatch(card, skin)
            sw.pack(side="left", padx=(px(4), px(10)))
            label = tk.Label(card, text=skin.get("title", name) + (" (зараз)" if name == theme.SKIN else ""),
                             bg=BG, fg=TEXT, font=(FONT, 11, "bold"), anchor="w")
            label.pack(side="left", padx=(0, px(10)))
            for w in (card, sw, label):        # клік по картці / зразку / назві — як по кружечку
                w.bind("<Button-1>", lambda e, n=name: self._pick(n))
            self.radios[name] = r
            self.cards[name] = card
        self._style_cards()

        self.icons_var = tk.BooleanVar(value=theme.skin_icons_on())
        self._icons_last = self.icons_var.get()     # з чим ярлики зараз (для _icons_sync)
        self.icons_check = tk.Checkbutton(
            body, text="Іконки програм у стилі скіна", variable=self.icons_var, command=self._icons_changed,
            bg=BG, fg=TEXT, selectcolor=PANEL, activebackground=BG, activeforeground=TEXT,
            disabledforeground=TEXT_DIM, highlightthickness=0, bd=0, font=(FONT, 10, "bold"), takefocus=0)
        self.icons_check.pack(anchor="w", pady=(px(10), 0))
        tooltip.add(self.icons_check, "Іконки вікон і ярликів (меню застосунків, робочий стіл, «Пуск»), "
                                      "створених нашим інсталятором, — у кольорах скіна.\n"
                                      "Вимкнено — звичні іконки.")
        if sections is not None:
            sections(body)

        # низ: лінія, ліворуч — «застосується після перезапуску», праворуч — «Перезапустити зараз»
        self._rule(body).pack(fill="x", pady=(px(14), px(8)))
        foot = tk.Frame(body, bg=BG)
        foot.pack(fill="x")
        self.note = tk.Label(foot, text="", bg=BG, fg=TEXT_DIM, font=(FONT, 10), anchor="w", justify="left")
        self.note.pack(side="left", fill="x", expand=True)
        self.button_restart = RoundButton(foot, text="Перезапустити зараз", command=self.on_restart,
                                          font=(FONT, 10, "bold"), bg=ACCENT, fg=theme.ACCENT_TEXT,
                                          activebackground=theme.blend(TEXT, ACCENT, 0.12),
                                          disabledforeground=TEXT_DIM,
                                          padx=12, pady=4, radius=theme.RADIUS, parent_bg=BG)
        tooltip.add(self.button_restart, self._restart_tip)
        self._update()

        place_over(win, owner)
        win.deiconify()
        win.lift()
        win.focus_force()
        self._poll()

    @staticmethod
    def _rule(parent, dash: bool = False) -> tk.Canvas:
        """Горизонтальна лінія (макет: «лінія важливіша за картку»); dash — пунктир під шапкою."""
        c = tk.Canvas(parent, height=2, bg=BG, highlightthickness=0, bd=0)
        c.bind("<Configure>", lambda e: (c.delete("all"), c.create_line(
            0, 1, e.width, 1, fill=TEXT if dash else theme.LINE, dash=(2, 3) if dash else None)))
        return c

    def _style_cards(self) -> None:
        """Вибраний скін — рамка кольору акценту, товща."""
        chosen = self.skin_var.get()
        for name, card in self.cards.items():
            on = name == chosen
            card.config(highlightthickness=2 if on else 1, highlightbackground=ACCENT if on else theme.LINE)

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
        self._style_cards()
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
                self.button_restart.pack(side="right")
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
