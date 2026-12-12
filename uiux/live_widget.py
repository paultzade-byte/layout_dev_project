"""Живий друк — напівпрозорий віджет поверх вікон: статистика, поки друкуєш (Linux X11, Windows).

    python -m uiux.live_widget        (або python ukr_live.py, ukr-live.exe)
    python ukr_live.py --smoke        — відкрити, підписатися на клавіатуру, закрити через 3 с (CI)

Читає клавіатури на вході в систему (Linux: core/live_keys.py — як keyd;
Windows: core/live_keys_win.py — Raw Input, лише читання), рахує в
пам'яті (core/live_stats.py) і показує: швидкість зараз / за сесію, ⌫,
темп, слова лише числами (сл/хв, довжина) і графік швидкості по словах.
Ні символи, ні слова не зберігаються й не показуються.
Нічого не зберігає: закрив — забулось. Мережі, сокетів, файлів — нема.

Керування: тягни мишею за будь-яке місце; коліщатко — прозорість;
⏸ — справжня пауза: усі клавіатури закриваються, читання нема; ▶ — відкрити знову; ↺ — забути все, ✕ — закрити.
"""

import ctypes
import queue
import sys
import threading
import tkinter as tk

from core.live_stats import LiveStats
from uiux import tooltip
from uiux.about import AboutWindow, info_tip
from uiux.theme import ACCENT, BG, FONT, FROZEN_FG, PANEL, TEXT, TEXT_DIM, px

REFRESH_MS = 250
WIDTH = 300
ALPHA = 0.82


def harden_process():
    """Linux: інші процеси того ж юзера не зможуть читати пам'ять (ptrace, /proc/PID/mem), core dump — нема.
    На Windows аналога немає (пам'ять процесу захищає лише межа облікового запису)."""
    if sys.platform == "win32":
        return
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
        self.ready = threading.Event()       # клавіатуру читаємо (для --smoke)
        self.paused_closed = False           # потік на паузі й пристрої закриті
        self._wake = threading.Event()       # будить потік, що спить на паузі

    def pause(self):
        """Справжня пауза: потік закриває всі /dev/input і нічого не читає до resume()."""
        self.paused.set()

    def resume(self):
        self.paused.clear()
        self._wake.set()

    def halt(self):
        self.stop.set()
        self._wake.set()

    def run(self):
        try:
            if sys.platform == "win32":
                from core.live_keys_win import KeyReader, WinChars as Chars
            else:
                from core.live_keys import KeyReader, XkbChars as Chars
            chars = Chars()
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
                if self.paused.is_set():
                    reader.close()               # жодного відкритого пристрою на паузі
                    self.paused_closed = True
                    self._wake.wait()
                    self._wake.clear()
                    self.paused_closed = False
                    if not self.stop.is_set() and not self.paused.is_set():
                        try:
                            reader.scan()            # Windows: підписка Raw Input заново
                        except OSError as e:
                            self.messages.put(f"Не вдалося відновити читання: {e}")
                    continue
                note = None
                if not reader.fds:
                    note = ("Нема доступу до клавіатури.\nПотрібна група input:\n"
                            "sudo usermod -aG input $USER\nі перезайти в систему."
                            if reader.denied else "Клавіатур не знайдено.")
                if note != said:
                    self.messages.put(note or "")
                    said = note
                if reader.fds:
                    self.ready.set()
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
                           "Ні символи, ні слова не зберігаються й не показуються —\nлише числа. Слово = між пробілами.\nГрафік — зн/хв останніх слів без виправлень.")
        # side=right: справа наліво ✕ ↺ ⏸ ⓘ
        self._button(head, "✕", self.close, "Закрити (статистика зникне)")
        self._button(head, "↺", self.reset, "Забути все й почати заново")
        self.pause_btn = self._button(head, "⏸", self.toggle_pause,
                                      "Пауза: клавіатури закриваються, нічого не читається\n(напр., вводиш пароль)")
        self.about_btn = self._button(head, "ⓘ", lambda: AboutWindow.show(root, "ukr-live"),
                                      info_tip("ukr-live"))

        self.note = tk.Label(root, text="", bg=BG, fg=FROZEN_FG, font=(FONT, 9), justify="left")
        self.canvas = tk.Canvas(root, width=px(WIDTH), height=px(120), bg=BG, highlightthickness=0)
        self.canvas.pack(padx=px(10), pady=(0, px(10)))

        for w in (root, head, title, self.canvas):
            w.bind("<ButtonPress-1>", self._drag_start, add="+")
            w.bind("<B1-Motion>", self._drag_move, add="+")
        root.bind_all("<Button-4>", lambda e: self._set_alpha(+0.06))
        root.bind_all("<Button-5>", lambda e: self._set_alpha(-0.06))
        root.bind_all("<MouseWheel>", lambda e: self._set_alpha(0.06 if e.delta > 0 else -0.06))   # Windows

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
            self.reader.resume()
            self.pause_btn.configure(text="⏸")
        else:
            self.reader.pause()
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
        self.reader.halt()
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
                    round(s.correction_share() * 100), round(s.mean_interval_ms()), int(s.active_s),
                    s.words, round(s.wpm_session(), 1), round(s.mean_word_len(), 1), round(s.cpm_in_words()),
                    tuple(round(v) for v in s.word_speeds), self.reader.paused.is_set())
        if snap != self._shown:
            self._shown = snap
            self._draw(*snap)
        self.root.after(REFRESH_MS, self._tick)

    def _draw(self, now, session, typed, bs, share, interval, active, n_words, wpm, word_len,
              cpm_words, curve, paused):
        c, W = self.canvas, px(WIDTH)
        c.delete("all")
        y = px(4)
        # великі числа, як у тренажері: значення + підпис
        cols = [(str(now), "зн/хв зараз"), (str(session), "зн/хв сесія"), (f"{share}%", "⌫ виправл.")]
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

        def rows(y, items):
            for label, val in items:
                c.create_text(0, y, text=label, anchor="nw", fill=TEXT, font=(FONT, 10))
                c.create_text(W, y, text=val, anchor="ne", fill=TEXT_DIM, font=(FONT, 10))
                y += px(18)
            return y

        y = self._section(c, y, "Темп", "лише числа")
        y = rows(y, (("час друку (без пауз)", f"{active // 60}:{active % 60:02d}"),
                     ("між натисканнями, мс", str(interval) if typed > 1 else "–")))
        y += px(8)
        y = self._section(c, y, "Слова", "слово = між пробілами")
        dash = (lambda v: v) if n_words else (lambda v: "–")
        y = rows(y, (("слів за хвилину", dash(f"{wpm:.1f}")), ("середня довжина", dash(f"{word_len:.1f}")),
                     ("зн/хв усередині слів", dash(str(cpm_words)) if cpm_words else "–")))
        y += px(8)
        y = self._section(c, y, "Швидкість по словах", f"останні {len(curve)}" if curve else "")
        y = self._curve(c, y, curve)
        c.configure(height=y + px(2))

    @staticmethod
    def _curve(c, y, curve):
        """Графік зн/хв останніх слів (без виправлень); пунктир — середнє."""
        W, H = px(WIDTH), px(54)
        if len(curve) < 2:
            c.create_text(0, y, text="з'явиться після кількох слів", anchor="nw", fill=TEXT_DIM, font=(FONT, 9))
            return y + px(20)
        top = max(curve) * 1.1
        step = W / (len(curve) - 1)
        pts = []
        for i, v in enumerate(curve):
            pts += [i * step, y + H - H * v / top]
        mean = sum(curve) / len(curve)
        my = y + H - H * mean / top
        c.create_line(0, my, W, my, fill=TEXT_DIM, dash=(2, 3))
        c.create_text(W, my - px(2), text=f"сер. {mean:.0f}", anchor="se", fill=TEXT_DIM, font=(FONT, 8))
        c.create_line(*pts, fill=ACCENT, width=2, smooth=True)
        return y + H + px(4)

    @staticmethod
    def _section(c, y, title, hint):
        c.create_text(0, y, text=title, anchor="nw", fill=TEXT, font=(FONT, 10, "bold"))
        c.create_text(px(WIDTH), y + px(2), text=hint, anchor="ne", fill=TEXT_DIM, font=(FONT, 8))
        c.create_line(0, y + px(18), px(WIDTH), y + px(18), fill=PANEL)
        return y + px(24)


def dpi_aware():
    """Windows: чіткий текст на екранах з масштабом 125–200% (як в оптимізаторі)."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass


def main(argv=None) -> int:
    """0 — добре; з --smoke: 1, якщо за 3 с не вдалося підписатися на клавіатуру."""
    argv = sys.argv[1:] if argv is None else argv
    smoke = "--smoke" in argv
    harden_process()
    dpi_aware()
    root = tk.Tk()
    disable_tk_send(root)
    from uiux.theme import init_ui_scale, set_window_icon
    init_ui_scale(root)
    set_window_icon(root, "ukr-live")
    from uiux import screen_guard
    screen_guard.install(root)       # не губитися поза екраном після зміни моніторів
    widget = LiveWidget(root)
    result = {"code": 0}
    if smoke:
        def finish():
            result["code"] = 0 if widget.reader.ready.is_set() else 1
            widget.close()
        root.after(3000, finish)
    root.mainloop()
    return result["code"]


if __name__ == "__main__":
    sys.exit(main())
