"""Живий друк — напівпрозорий віджет поверх вікон: статистика, поки друкуєш (Linux, X11).

    python -m uiux.live_widget        (або python ukr_live.py)

Читає клавіатури на вході в систему (core/live_keys.py — як keyd), рахує в
пам'яті (core/live_stats.py) і показує: швидкість зараз / за сесію, ⌫,
найчастіші символи (частка, середній інтервал) і слова лише числами
(скільки, сл/хв, довжина) — текст слів не зберігається й не показується.
Нічого не зберігає: закрив — забулось. Мережі, сокетів, файлів — нема.

Керування: тягни мишею за будь-яке місце; коліщатко — прозорість;
⏸ — пауза (події не читаються в статистику), ↺ — забути все, ✕ — закрити.
"""

import ctypes
import queue
import threading
import tkinter as tk

from core.live_stats import LiveStats
from uiux import tooltip
from uiux.theme import ACCENT, BG, FONT, PANEL, TEXT, TEXT_DIM, px

REFRESH_MS = 250
WIDTH = 300
TOP_CHARS = 10
ALPHA = 0.82


def harden_process():
    """Інші процеси того ж юзера не зможуть читати пам'ять (ptrace, /proc/PID/mem), core dump — нема."""
    try:
        ctypes.CDLL(None, use_errno=True).prctl(4, 0, 0, 0, 0)   # PR_SET_DUMPABLE = 0
    except (OSError, AttributeError):
        pass


def disable_tk_send(root: tk.Tk):
    """Tk вміє виконувати команди, надіслані іншими X-програмами (`send`). Вимикаємо:
    з видаленням команди Tk знімає апку з реєстру, і чужий send її не знаходить."""
    try:
        root.tk.call("rename", "send", "")
    except tk.TclError:
        pass


class Reader(threading.Thread):
    """Фоновий потік: клавіатури → LiveStats (під lock). Tk не чіпає."""

    def __init__(self, stats_box, messages: queue.Queue):
        super().__init__(daemon=True)
        self.box, self.messages = stats_box, messages
        self.paused = threading.Event()
        self.stop = threading.Event()

    def run(self):
        try:
            from core.live_keys import KeyReader, XkbChars
            chars = XkbChars()
            reader = KeyReader()
            reader.scan()
        except Exception as e:  # noqa: BLE001 — показати у віджеті, а не впасти мовчки
            self.messages.put(f"Не вдалося почати: {e}")
            return
        lock, stats = self.box
        stats.char_of = chars
        said = None
        try:
            while not self.stop.is_set():
                note = None
                if not reader.fds:
                    note = ("Нема доступу до клавіатури.\nПотрібна група input:\n"
                            "sudo usermod -aG input $USER\nі перезайти в систему."
                            if reader.denied else "Клавіатур не знайдено.")
                if note != said:
                    self.messages.put(note or "")
                    said = note
                events = reader.poll(500)
                if self.paused.is_set() or not events:
                    continue
                with lock:
                    for code, value, t in events:
                        stats.key(code, value, t)
        finally:
            reader.close()
            chars.close()


class LiveWidget:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.lock = threading.Lock()
        self.stats = LiveStats(lambda _c, _l: None)
        self.messages: queue.Queue = queue.Queue()
        self.reader = Reader((self.lock, self.stats), self.messages)
        self.alpha = ALPHA
        self._drag = (0, 0)
        self._shown = None

        root.title("Живий друк")
        root.configure(bg=BG)
        root.overrideredirect(True)          # без рамки; фокус не забирає
        root.attributes("-topmost", True)
        root.attributes("-alpha", self.alpha)
        sw = root.winfo_screenwidth()
        root.geometry(f"+{sw - px(WIDTH) - px(24)}+{px(60)}")

        head = tk.Frame(root, bg=BG)
        head.pack(fill="x", padx=px(10), pady=(px(8), px(2)))
        title = tk.Label(head, text="Живий друк", bg=BG, fg=TEXT_DIM, font=(FONT, 10, "bold"))
        title.pack(side="left")
        tooltip.add(title, "Лише поки друкуєш: нічого не зберігається\nі нікуди не йде. Тягни — перемістити,\nколіщатко — прозорість.\n\n"
                           "зн/хв — символів за хвилину з пробілами,\nпаузи понад 1,5 с не рахуються;\n"
                           "зараз — останні 40 символів.\n⌫ — частка виправлень.\n"
                           "Символи: скільки · частка · мс до натискання.\nСлова — лише числа: слово = між пробілами;\nсамі слова не зберігаються й не показуються.")
        # side=right: справа наліво ✕ ↺ ⏸
        self._button(head, "✕", self.close, "Закрити (статистика зникне)")
        self._button(head, "↺", self.reset, "Забути все й почати заново")
        self.pause_btn = self._button(head, "⏸", self.toggle_pause,
                                      "Пауза: не рахувати (напр., вводиш пароль)")

        self.note = tk.Label(root, text="", bg=BG, fg="#f6c177", font=(FONT, 9), justify="left")
        self.canvas = tk.Canvas(root, width=px(WIDTH), height=px(120), bg=BG, highlightthickness=0)
        self.canvas.pack(padx=px(10), pady=(0, px(10)))

        for w in (root, head, title, self.canvas):
            w.bind("<ButtonPress-1>", self._drag_start, add="+")
            w.bind("<B1-Motion>", self._drag_move, add="+")
        root.bind_all("<Button-4>", lambda e: self._set_alpha(+0.06))
        root.bind_all("<Button-5>", lambda e: self._set_alpha(-0.06))

        self.reader.start()
        self._tick()

    # ---- кнопки ------------------------------------------------------------
    def _button(self, parent, text, cmd, tip):
        b = tk.Label(parent, text=text, bg=BG, fg=TEXT_DIM, font=(FONT, 11), cursor="hand2", padx=px(4))
        b.bind("<Button-1>", lambda e: (cmd(), "break")[1])
        b.bind("<Enter>", lambda e: b.configure(fg=TEXT), add="+")
        b.bind("<Leave>", lambda e: b.configure(fg=TEXT_DIM), add="+")
        b.pack(side="right")
        tooltip.add(b, tip)
        return b

    def toggle_pause(self):
        if self.reader.paused.is_set():
            self.reader.paused.clear()
            self.pause_btn.configure(text="⏸")
        else:
            self.reader.paused.set()
            with self.lock:
                self.stats.held.clear()
                self.stats._break_word()
            self.pause_btn.configure(text="▶")
        self._shown = None

    def reset(self):
        with self.lock:
            self.stats.reset()
        self._shown = None

    def close(self):
        self.reader.stop.set()
        with self.lock:
            self.stats.reset()
        self.root.destroy()

    def _set_alpha(self, d):
        self.alpha = min(1.0, max(0.3, self.alpha + d))
        self.root.attributes("-alpha", self.alpha)

    def _drag_start(self, e):
        self._drag = (e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y())

    def _drag_move(self, e):
        self.root.geometry(f"+{e.x_root - self._drag[0]}+{e.y_root - self._drag[1]}")

    # ---- малювання ---------------------------------------------------------
    def _tick(self):
        try:
            while True:
                msg = self.messages.get_nowait()
                if msg:
                    self.note.configure(text=msg)
                    self.note.pack(before=self.canvas, anchor="w", padx=px(10))
                else:
                    self.note.pack_forget()
        except queue.Empty:
            pass
        with self.lock:
            s = self.stats
            snap = (round(s.cpm_now()), round(s.cpm_session()), s.typed, s.backspaces,
                    s.correction_share(), s.top_chars(TOP_CHARS), s.words,
                    round(s.wpm_session(), 1), round(s.mean_word_len(), 1), round(s.cpm_in_words()),
                    self.reader.paused.is_set())
        if snap != self._shown:
            self._shown = snap
            self._draw(*snap)
        self.root.after(REFRESH_MS, self._tick)

    def _draw(self, now, session, typed, bs, share, chars, n_words, wpm, word_len, cpm_words, paused):
        c, W = self.canvas, px(WIDTH)
        c.delete("all")
        y = px(4)
        # великі числа, як у тренажері: значення + підпис
        cols = [(str(now), "зн/хв зараз"), (str(session), "зн/хв сесія"), (f"{share * 100:.0f}%", "⌫ виправл.")]
        cw = W / len(cols)
        for i, (val, cap) in enumerate(cols):
            x = cw * i + cw / 2
            c.create_text(x, y, text=val, anchor="n", fill=ACCENT if i == 0 else TEXT,
                          font=(FONT, 20, "bold"))
            c.create_text(x, y + px(32), text=cap, anchor="n", fill=TEXT_DIM, font=(FONT, 8))
        y += px(52)
        line = f"символів {typed} · слів {n_words} · ⌫ {bs}" + ("   ⏸ пауза" if paused else "")
        c.create_text(0, y, text=line, anchor="nw", fill=TEXT_DIM, font=(FONT, 9))
        y += px(24)

        y = self._section(c, y, "Символи", "скільки · частка · мс")
        if not chars:
            c.create_text(0, y, text="почни друкувати…", anchor="nw", fill=TEXT_DIM, font=(FONT, 9))
            y += px(20)
        top = chars[0][1] if chars else 1
        bar_x, bar_w = px(26), W - px(140)
        for ch, n, part, ms in chars:
            label = "␣" if ch == " " else ch
            c.create_text(px(8), y + px(8), text=label, fill=TEXT, font=(FONT, 11, "bold"))
            c.create_rectangle(bar_x, y + px(3), bar_x + max(2, bar_w * n / top), y + px(14),
                               fill=ACCENT, outline="")
            ms_txt = f"{ms:.0f}" if ms is not None else "–"
            c.create_text(W, y + px(8), anchor="e", fill=TEXT_DIM, font=(FONT, 9),
                          text=f"{n} · {part * 100:.1f}% · {ms_txt}")
            y += px(18)
        y += px(8)

        y = self._section(c, y, "Слова", "лише числа")
        for label, val in (("слів за хвилину", f"{wpm:.1f}"), ("середня довжина", f"{word_len:.1f}"),
                           ("зн/хв усередині слів", str(cpm_words))):
            c.create_text(0, y, text=label, anchor="nw", fill=TEXT, font=(FONT, 10))
            c.create_text(W, y, text=val if n_words else "–", anchor="ne", fill=TEXT_DIM, font=(FONT, 10))
            y += px(18)
        c.configure(height=y + px(2))

    @staticmethod
    def _section(c, y, title, hint):
        c.create_text(0, y, text=title, anchor="nw", fill=TEXT, font=(FONT, 10, "bold"))
        c.create_text(px(WIDTH), y + px(2), text=hint, anchor="ne", fill=TEXT_DIM, font=(FONT, 8))
        c.create_line(0, y + px(18), px(WIDTH), y + px(18), fill=PANEL)
        return y + px(24)


def main():
    harden_process()
    root = tk.Tk()
    disable_tk_send(root)
    from uiux.theme import init_ui_scale
    init_ui_scale(root)
    LiveWidget(root)
    root.mainloop()


if __name__ == "__main__":
    main()
