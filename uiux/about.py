"""Вікно «Про програму» (кнопка ⓘ) — спільне для оптимізатора і «Статистики текстів».

Тексти й посилання — з core/about.py (одне джерело з вебом). Вікно не модальне (автор: інфо
ніколи не блокує роботу), друге натискання ⓘ лише піднімає вже відкрите. Документи (LICENSE,
TERMS.md…) відкриваються локальним файлом поруч з програмою, якщо він є (у zip exe лежать
поруч з ukr-layout.exe; з коду — корінь репо), інакше — сторінкою в репо.
"""

from __future__ import annotations

import sys
import tkinter as tk
import webbrowser
from pathlib import Path

from core import about
from uiux import tooltip
from uiux.theme import ACCENT, BG, FONT, PANEL, TEXT, TEXT_DIM, px
from uiux.widgets import place_over

WRAP = 520          # ширина тексту, px до масштабування
LINK_HOVER = "#a9c1fb"


def docs_dir() -> Path:
    """Де шукати LICENSE / *.md: зібраний exe — тека exe, з коду — корінь репо."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def doc_target(path: str) -> str:
    """Що відкривати для документа: локальний файл (file://…), якщо є, інакше сторінка в репо."""
    local = docs_dir() / path
    return local.resolve().as_uri() if local.is_file() else about.doc_url(path)


def open_url(url: str) -> None:
    try:
        webbrowser.open(url)
    except Exception:       # браузера нема / заборонено — мовчки, вікно лишається
        pass


class AboutWindow:
    """Одне вікно на root: AboutWindow.show(root, program) — відкрити або підняти вже відкрите."""

    def __init__(self, root: tk.Misc, program: str = "ukr-layout"):
        self.root = root
        self.program = program
        name, description = about.PROGRAMS[program]
        self.win = win = tk.Toplevel(root, bg=BG)
        win.withdraw()
        win.title(f"Про програму — {name}")
        win.transient(root.winfo_toplevel())
        win.resizable(False, False)
        win.bind("<Escape>", lambda e: self.close())
        win.protocol("WM_DELETE_WINDOW", self.close)
        self.links: list[tk.Label] = []

        body = tk.Frame(win, bg=BG)
        body.pack(fill="both", expand=True, padx=px(22), pady=(px(16), px(14)))

        head = tk.Frame(body, bg=BG)
        head.pack(fill="x")
        self.title_label = tk.Label(head, text=name, bg=BG, fg=TEXT, font=(FONT, 15, "bold"), anchor="w")
        self.title_label.pack(side="left")
        self.version_label = tk.Label(head, text=f"версія {about.VERSION}", bg=BG, fg=TEXT_DIM,
                                      font=(FONT, 10), anchor="w")
        self.version_label.pack(side="left", padx=(px(10), 0), pady=(px(5), 0))
        self.close_button = tk.Label(head, text="✕", bg=BG, fg=TEXT_DIM, font=(FONT, 12), cursor="hand2")
        self.close_button.pack(side="right")
        self.close_button.bind("<Button-1>", lambda e: self.close())
        self.close_button.bind("<Enter>", lambda e: self.close_button.config(fg=TEXT))
        self.close_button.bind("<Leave>", lambda e: self.close_button.config(fg=TEXT_DIM))
        tooltip.add(self.close_button, "Закрити (Esc).")

        self._text(body, description, fg=TEXT, pady=(px(6), px(4)))

        def section(title, text):
            tk.Label(body, text=title, bg=BG, fg=ACCENT, font=(FONT, 10, "bold"),
                     anchor="w").pack(fill="x", pady=(px(10), 0))
            return self._text(body, text)

        section(f"Ліцензія — {about.LICENSE_NAME}", about.LICENSE_TEXT)
        self._text(body, about.REQUIRED_NOTICE, fg=TEXT_DIM, size=9, pady=(px(2), 0))
        section("Приватність", about.PRIVACY_TEXT)
        section("Подяки", about.CREDITS_TEXT)
        self._text(body, about.WARRANTY_TEXT, fg=TEXT_DIM, pady=(px(10), 0))

        links = tk.Frame(body, bg=PANEL)
        links.pack(fill="x", pady=(px(14), 0))
        inner = tk.Frame(links, bg=PANEL)
        inner.pack(fill="x", padx=px(12), pady=px(8))
        row = tk.Frame(inner, bg=PANEL)
        row.pack(fill="x")
        for title, path in about.DOCS.items():
            self._link(row, title, lambda p=path: doc_target(p),
                       lambda p=path: f"Відкрити {p}" + (" (файл поруч з програмою)."
                                                         if (docs_dir() / p).is_file() else " у репозиторії."))
        row = tk.Frame(inner, bg=PANEL)
        row.pack(fill="x", pady=(px(4), 0))
        self._link(row, "Код програми", lambda: about.REPO_URL,
                   f"Репозиторій з кодом і новими версіями:\n{about.REPO_URL}")
        self._link(row, "Текст ліцензії (англ.)", lambda: about.LICENSE_URL,
                   f"Офіційний текст PolyForm Noncommercial 1.0.0:\n{about.LICENSE_URL}")

        place_over(win, root.winfo_toplevel())
        win.deiconify()
        win.lift()
        win.focus_force()       # Esc одразу закриває, без кліку по вікну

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
    def show(cls, root: tk.Misc, program: str = "ukr-layout") -> "AboutWindow":
        """Кнопка ⓘ: відкрити вікно; якщо вже відкрите — лише підняти його."""
        top = root.winfo_toplevel()
        current = getattr(top, "_about_window", None)
        if current is not None and current.exists():
            current.raise_()
            return current
        top._about_window = cls(root, program)
        return top._about_window


INFO_TIP = "Про програму: версія, ліцензія, приватність"
