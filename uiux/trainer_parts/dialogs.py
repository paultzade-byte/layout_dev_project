"""Маленькі модальні вікна тренажера: «Свій текст…» (вставити або з файлу) і «Літери…» (які тренувати).

    ask_own_text(parent, initial="")        -> ("text", рядок) | ("file", None) | None (скасовано)
    ask_letters(parent, letters, chosen=()) -> [вибрані літери] | None (скасовано)

Обидва чекають, доки вікно закриють (wait_window), і повертають grab тренажеру (він сам
модальний над головним вікном). Тести підміняють ці функції в uiux.trainer_parts.sources.
"""

from __future__ import annotations

import tkinter as tk

from core.trainer.alphabet import _APOSTROPHES
from uiux import tooltip
from uiux.theme import ACCENT, ACCENT_TEXT, BG, BUTTON, BUTTON_HOVER, FONT, PANEL, TEXT, TEXT_DIM, px
from uiux.trainer_parts.consts import _button
from uiux.widgets import place_over

LETTER_COLS = 11        # «Літери…»: стільки кнопок у ряду


def _modal(parent, title: str) -> tk.Toplevel:
    win = tk.Toplevel(parent)
    win.withdraw()
    win.title(title)
    win.configure(bg=BG)
    win.resizable(False, False)
    win.transient(parent)
    return win


def _show_and_wait(win, parent, focus) -> None:
    place_over(win, parent.winfo_toplevel())
    win.deiconify()
    win.wait_visibility()
    win.grab_set()
    focus.focus_force()
    win.wait_window()
    try:                                   # тренажер знову модальний над головним вікном
        parent.winfo_toplevel().grab_set()
        parent.winfo_toplevel().focus_force()
    except tk.TclError:
        pass


def ask_own_text(parent, initial: str = ""):
    """Вікно «Свій текст»: поле, куди вставити текст (Ctrl+V), і «Тренувати»; або «З файлу…»."""
    result = []
    win = _modal(parent, "Свій текст")
    tk.Label(win, text="Встав текст (Ctrl+V) і натисни «Тренувати» — або візьми .txt з диска.",
             bg=BG, fg=TEXT_DIM, font=(FONT, 10), anchor="w").pack(fill="x", padx=px(16), pady=(px(14), px(6)))
    box = tk.Frame(win, bg=PANEL)
    box.pack(fill="both", expand=True, padx=px(16))
    field = tk.Text(box, width=70, height=14, wrap="word", bg=PANEL, fg=TEXT, insertbackground=TEXT,
                    bd=0, highlightthickness=0, font=(FONT, 11), padx=px(8), pady=px(6), undo=True)
    bar = tk.Scrollbar(box, command=field.yview)
    field.config(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    field.pack(side="left", fill="both", expand=True)
    if initial:
        field.insert("1.0", initial)
        field.tag_add("sel", "1.0", "end-1c")   # вставка одразу замінить попередній текст
    field.mark_set("insert", "end-1c")
    note = tk.Label(win, text="", bg=BG, fg=TEXT_DIM, font=(FONT, 10), anchor="w")
    note.pack(fill="x", padx=px(16), pady=(px(4), 0))

    def done(kind, text=None):
        result.append((kind, text))
        win.destroy()

    def train(_event=None):
        text = field.get("1.0", "end-1c")
        if not text.strip():
            note.config(text="Поле порожнє — встав текст.")
            return "break"
        done("text", text)
        return "break"

    row = tk.Frame(win, bg=BG)
    row.pack(fill="x", padx=px(16), pady=(px(8), px(14)))
    go = _button(row, "Тренувати", train, small=False)
    go.config(bg=ACCENT, fg=ACCENT_TEXT, activebackground=ACCENT)
    go.pack(side="left")
    tooltip.add(go, "Тренувати вставлений текст (Ctrl+Enter). Він запам'ятовується: наступного разу "
                    "«Свій текст…» продовжить з того ж уривка.")
    from_file = _button(row, "З файлу…", lambda: done("file"), small=False)
    from_file.pack(side="left", padx=(px(8), 0))
    tooltip.add(from_file, "Вибрати .txt на диску (як раніше).")
    _button(row, "Скасувати", win.destroy, small=False).pack(side="right")
    field.bind("<Control-Return>", train)
    win.bind("<Escape>", lambda e: win.destroy())
    _show_and_wait(win, parent, field)
    return result[0] if result else None


def ask_letters(parent, letters, chosen=()):
    """Вікно «Літери»: кнопка на кожну літеру розкладки, клік (чи сама літера з клавіатури) —
    вибрати / зняти. «Тренувати» — список вибраних у порядку letters."""
    result = []
    picked = set(chosen) & set(letters)
    win = _modal(parent, "Літери для тренування")
    tk.Label(win, text="Вибери одну чи кілька літер — тренажер складе з кожною випадкові\n"
                       "поєднання з двох і трьох літер. Можна просто натискати літери на клавіатурі.",
             bg=BG, fg=TEXT_DIM, font=(FONT, 10), justify="left", anchor="w").pack(
        fill="x", padx=px(16), pady=(px(14), px(8)))
    grid = tk.Frame(win, bg=BG)
    grid.pack(padx=px(16))
    buttons = {}

    def paint(ch):
        on = ch in picked
        buttons[ch].config(bg=ACCENT if on else BUTTON, fg=ACCENT_TEXT if on else TEXT,
                           activebackground=ACCENT if on else BUTTON_HOVER)

    def toggle(ch):
        picked.symmetric_difference_update({ch})
        paint(ch)
        count.config(text=f"Вибрано: {' '.join(c for c in letters if c in picked) or '—'}")

    for i, ch in enumerate(letters):
        b = _button(grid, f" {ch} ", lambda c=ch: toggle(c), small=False)
        b.grid(row=i // LETTER_COLS, column=i % LETTER_COLS, padx=px(2), pady=px(2), sticky="we")
        buttons[ch] = b
        paint(ch)
    count = tk.Label(win, text="", bg=BG, fg=TEXT, font=(FONT, 10), anchor="w")
    count.pack(fill="x", padx=px(16), pady=(px(8), 0))
    count.config(text=f"Вибрано: {' '.join(c for c in letters if c in picked) or '—'}")

    def train():
        if not picked:
            count.config(text="Вибери хоч одну літеру.")
            return
        result.append([c for c in letters if c in picked])
        win.destroy()

    def clear():
        for ch in list(picked):
            toggle(ch)

    def on_key(event):
        ch = (event.char or "").lower().translate(_APOSTROPHES)     # ʼ ’ з клавіатури — це '
        if ch in buttons:
            toggle(ch)
            return "break"
        return None

    row = tk.Frame(win, bg=BG)
    row.pack(fill="x", padx=px(16), pady=(px(8), px(14)))
    go = _button(row, "Тренувати", train, small=False)
    go.config(bg=ACCENT, fg=ACCENT_TEXT, activebackground=ACCENT)
    go.pack(side="left")
    _button(row, "Зняти всі", clear, small=False).pack(side="left", padx=(px(8), 0))
    _button(row, "Скасувати", win.destroy, small=False).pack(side="right")
    win.bind("<KeyPress>", on_key)
    win.bind("<Return>", lambda e: train())
    win.bind("<Escape>", lambda e: win.destroy())
    _show_and_wait(win, parent, win)
    return result[0] if result else None
