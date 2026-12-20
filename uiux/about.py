"""Вікно «Про програму» (кнопка ⓘ) — спільне для всіх вікон набору (окрім самого «Про програму»).

ⓘ є в оптимізаторі і в його вікнах («Тренування», «Графіки», «Телефон», «Пошук цитати» — там
вікно каже, що це частина оптимізатора), у «Статистиці текстів» і в «Живому друку». Вікно
показує весь набір: ліцензія одна на всі частини. Закривається системним ✕ вікна або Esc.

Тексти й посилання — з core/about.py (одне джерело з вебом). Вікно не модальне (автор: інфо
ніколи не блокує роботу), друге натискання ⓘ лише піднімає вже відкрите. Документи (LICENSE,
TERMS.md…) відкриваються сторінкою в репо: локальний LICENSE без розширення і .md Windows
не відкриває браузером (питає «Чим відкрити?»). Копії все одно лежать у zip поруч з exe — так
вимагає ліцензія.
"""

from __future__ import annotations

import tkinter as tk
import webbrowser

from core import about
from uiux import tooltip
from uiux.theme import ACCENT, BG, FONT, LINK_HOVER, PANEL, TEXT, TEXT_DIM, px
from uiux.widgets import ScrollBody, place_over

WRAP = 520          # ширина тексту, px до масштабування
LINKS_PER_ROW = 4


def doc_target(path: str) -> str:
    """Що відкривати для документа — сторінку в репо (див. докстрінг модуля)."""
    return about.doc_url(path)


def open_url(url: str) -> None:
    try:
        webbrowser.open(url)
    except Exception:       # браузера нема / заборонено — мовчки, вікно лишається
        pass


class AboutWindow:
    """Одне вікно на вікно-власника: AboutWindow.show(root, program, part) — відкрити або підняти.

    part — назва вікна-частини програми («Тренування»…), None — головне вікно програми.
    Вікно — дочірнє до root (не до головного): grab модальних вікон тренажера його не блокує."""

    def __init__(self, root: tk.Misc, program: str = "ukr-layout", part: str | None = None):
        self.root = root
        self.program = program
        self.part = part
        name, description = about.PROGRAMS[program]
        owner = root.winfo_toplevel()
        self.win = win = tk.Toplevel(root, bg=BG)
        win.withdraw()
        win.title(f"Про програму — {name}")
        win.transient(owner)
        try:                    # над віджетом «Живий друк» (він -topmost) — і це вікно поверх
            if int(owner.attributes("-topmost")):
                win.attributes("-topmost", True)
        except tk.TclError:
            pass
        win.resizable(False, False)
        win.bind("<Escape>", lambda e: self.close())
        win.protocol("WM_DELETE_WINDOW", self.close)
        self.links: list[tk.Label] = []

        self.scroll = ScrollBody(win, BG)      # не влазить в екран (масштаб 200%) — прокрутка
        self.scroll.pack(fill="both", expand=True)
        body = tk.Frame(self.scroll.body, bg=BG)
        body.pack(fill="both", expand=True, padx=px(22), pady=(px(16), px(14)))

        # у вікні-частині — спершу де ви, сірим (text_dim скіна: контраст ≥ 5.6:1 в усіх скінах),
        # щоб заголовок і опис програми йшли поспіль (автор, 2026-12-20)
        self.part_label = None
        if part:
            self.part_label = self._text(body, f"Ви у вікні «{part}» — це частина програми «{name}».",
                                         fg=TEXT_DIM, size=9, pady=(0, px(6)))

        head = tk.Frame(body, bg=BG)
        head.pack(fill="x")
        self.title_label = tk.Label(head, text=name, bg=BG, fg=TEXT, font=(FONT, 15, "bold"), anchor="w")
        self.title_label.pack(side="left")
        self.version_label = tk.Label(head, text=f"версія {about.VERSION}", bg=BG, fg=TEXT_DIM,
                                      font=(FONT, 10), anchor="w")
        self.version_label.pack(side="left", padx=(px(10), 0), pady=(px(5), 0))
        # закрити — системним ✕ вікна або Esc (свого ✕ нема: автор, 2026-12-05)
        self._text(body, description, fg=TEXT, pady=(px(6), px(4)))

        def section(title, text=None):
            tk.Label(body, text=title, bg=BG, fg=ACCENT, font=(FONT, 10, "bold"),
                     anchor="w").pack(fill="x", pady=(px(10), 0))
            return self._text(body, text) if text else None

        section(f"Набір «{about.SUITE_NAME}»", about.SUITE_TEXT)
        self.suite_rows = self._suite(body)

        section(f"Ліцензія — {about.LICENSE_NAME}", about.LICENSE_TEXT)
        self._text(body, about.REQUIRED_NOTICE, fg=TEXT_DIM, size=9, pady=(px(2), 0))
        self._text(body, about.OFFICIAL_NOTICE, fg=TEXT_DIM, size=9, pady=(px(2), 0))
        section("Приватність", about.PRIVACY_TEXT)
        section("Подяки", about.CREDITS_TEXT)
        self._text(body, about.WARRANTY_TEXT, fg=TEXT_DIM, pady=(px(10), 0))

        links = tk.Frame(body, bg=PANEL)
        links.pack(fill="x", pady=(px(14), 0))
        inner = tk.Frame(links, bg=PANEL)
        inner.pack(fill="x", padx=px(12), pady=px(8))
        links = [(title, lambda p=path: doc_target(p),
                  f"Відкрити {path} у репозиторії (у браузері).")
                 for title, path in about.DOCS.items()]
        links += [("Код програми", lambda: about.REPO_URL,
                   f"Репозиторій з кодом і новими версіями:\n{about.REPO_URL}"),
                  ("Текст ліцензії (англ.)", lambda: about.LICENSE_URL,
                   f"Офіційний текст PolyForm Noncommercial 1.0.0:\n{about.LICENSE_URL}")]
        for i in range(0, len(links), LINKS_PER_ROW):      # рядами: вікно не ширше за текст
            row = tk.Frame(inner, bg=PANEL)
            row.pack(fill="x", pady=(px(4) if i else 0, 0))
            for title, url, tip in links[i:i + LINKS_PER_ROW]:
                self._link(row, title, url, tip)

        self.scroll.fit(win)
        place_over(win, root.winfo_toplevel())
        win.deiconify()
        win.lift()
        win.focus_force()       # Esc одразу закриває, без кліку по вікну

    def _suite(self, parent) -> dict[str, tk.Label]:
        """Усі частини набору; поточна — виділена й позначена «ви тут»."""
        grid = tk.Frame(parent, bg=BG)
        grid.pack(fill="x", pady=(px(4), 0))
        grid.columnconfigure(1, weight=1)
        rows = {}
        for r, (key, title, where, what) in enumerate(about.SUITE):
            here = key == self.program
            mark = tk.Label(grid, text="▸" if here else "·", bg=BG, fg=ACCENT if here else TEXT_DIM,
                            font=(FONT, 10, "bold"))
            mark.grid(row=r, column=0, sticky="nw", padx=(0, px(6)))
            label = tk.Label(grid, bg=BG, fg=TEXT if here else TEXT_DIM, justify="left", anchor="w",
                             font=(FONT, 10, "bold") if here else (FONT, 10), wraplength=px(WRAP - 20),
                             text=f"{title}{' — ви тут' if here else ''} ({where}): {what}")
            label.grid(row=r, column=1, sticky="w")
            rows[key] = label
        return rows

    def _text(self, parent, text, fg=TEXT_DIM, size=10, pady=(px(2), 0)):
        label = tk.Label(parent, text=text, bg=BG, fg=fg, font=(FONT, size), justify="left",
                         anchor="w", wraplength=px(WRAP))
        label.pack(fill="x", pady=pady)
        return label

    def _link(self, parent, title, url, tip):
        label = tk.Label(parent, text=title, bg=PANEL, fg=ACCENT, font=(FONT, 10, "underline"),
                         cursor="hand2")
        label.pack(side="left", padx=(0, px(16)))
        label.bind("<Button-1>", lambda e: open_url(url()))
        label.bind("<Enter>", lambda e: label.config(fg=LINK_HOVER), add="+")
        label.bind("<Leave>", lambda e: label.config(fg=ACCENT), add="+")
        tooltip.add(label, tip)
        label.url = url
        self.links.append(label)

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
    def show(cls, root: tk.Misc, program: str = "ukr-layout", part: str | None = None) -> "AboutWindow":
        """Кнопка ⓘ: відкрити вікно; якщо вже відкрите з цього вікна — лише підняти його."""
        top = root.winfo_toplevel()
        current = getattr(top, "_about_window", None)
        if current is not None and current.exists():
            current.raise_()
            return current
        top._about_window = cls(top, program, part)
        return top._about_window


INFO_TIP = "Про програму: версія, ліцензія, приватність"


def info_tip(program: str = "ukr-layout", part: str | None = None) -> str:
    """Підказка кнопки ⓘ; у вікні-частині — що це все ще та сама програма."""
    if part:
        return (f"{INFO_TIP}.\n«{part}» — частина програми «{about.PROGRAMS[program][0]}»: "
                "ліцензія та сама, на весь набір.")
    return INFO_TIP + "."


def info_button(parent: tk.Misc, make, program: str = "ukr-layout", part: str | None = None):
    """Кнопка ⓘ (make(parent, text, command) — кнопка в стилі вікна) з підказкою; не пакує."""
    button = make(parent, "ⓘ", lambda: AboutWindow.show(parent, program, part))
    tooltip.add(button, info_tip(program, part))
    return button
