"""Вікно «Телефон» у тренажері: QR для веб-тренажера і обмін статистикою.

    open_phone(tw)   — з кнопки «Телефон» тренажера (uiux/trainer.py)

Згори — QR з посиланням `TRAINER_URL#L=<розкладка>[&S=<статистика>]` (core/layout_codec):
камера телефона відкриває сайт уже з цією розкладкою, а статистику там можна взяти кнопкою.
Для Corne у коді є `k: "corne_42"` (core/layout_codec): сайт малює сітку Corne і сам вмикає ввід
«Як є» (прошивка шле літери); для ISO — `k: "generic_105_iso"` (+ 102-га клавіша LSGT). Лише якщо розкладка неповна (порожні клавіші) — тільки статистика.
Знизу — «З телефона»: вставити код зі сайту (⚙ → «Скопіювати статистику») — натискання телефона
лягають окремо (trainer.save_imported) і при повторному перенесенні замінюються, не подвоюються.
Поки вікно відкрите, тренажер чекає (grab), як і з пошуком цитат.
"""

from __future__ import annotations

import tkinter as tk

from core import layout_codec as codec, trainer
from uiux import tooltip, widgets
from uiux.about import info_button
from uiux.theme import BG, FONT, PANEL, TEXT, TEXT_DIM, px
from uiux.toast import Toasts

QR_PX = 360          # бажаний розмір QR на екрані (без рамки), px до масштабування DPI
DESKTOP_NAME = "Комп'ютер"        # підпис статистики з цього комп'ютера на телефоні
LAYOUT_NAME = "З комп'ютера"       # назва розкладки в банері «Тестова розкладка»


def qr_image(text: str, size: int, border: int = 4, min_box: int = 4):
    """PIL-картинка QR (корекція M, рамка border модулів, модуль ≥ min_box px) — None, якщо нема qrcode."""
    try:
        import qrcode
        from qrcode.constants import ERROR_CORRECT_M
    except ImportError:
        return None
    qr = qrcode.QRCode(error_correction=ERROR_CORRECT_M, border=border)
    qr.add_data(text)
    qr.make(fit=True)
    box = max(min_box, size // (qr.modules_count + 2 * border))
    qr.box_size = box
    return qr.make_image(fill_color="black", back_color="white").get_image().convert("RGB")


def phone_url(tw, with_stats: bool) -> tuple[str, bool]:
    """(посилання, чи є в ньому розкладка) для розкладки тренажера і (за бажанням) статистики."""
    stats_code = None
    if with_stats and tw.stats:
        payload = codec.stats_payload(tw.stats, trainer.device_id(), DESKTOP_NAME)
        if payload["s"]:
            stats_code = codec.encode_stats(payload)
    try:
        layout = codec.encode(codec.make_payload(tw.chars, tw.geometry, LAYOUT_NAME, tw.geometry_name))
    except codec.CodecError:                       # неповна розкладка — лише статистика
        return codec.TRAINER_URL + (f"#S={stats_code}" if stats_code else ""), False
    return codec.trainer_url(layout, stats_code=stats_code), True


class PhoneWindow:
    def __init__(self, tw):
        from uiux.trainer import _button
        self.tw = tw
        self._button = _button
        self.win = tk.Toplevel(tw.win)
        tw.phone_window = self
        self.win.title("Телефон")
        self.win.configure(bg=BG)
        self.win.resizable(False, False)
        self.win.transient(tw.win)
        self.with_stats = tk.BooleanVar(value=True)
        self._photo = None
        self._qr_size = px(QR_PX)
        self._qr_border = 4      # 2 — крайній засіб, коли й модуль 4 px не влазить по висоті
        self._qr_min_box = 4     # 3 — останній (екран 768 px: бракує кількох px і з рамкою 2)
        self._build()
        self.toasts = Toasts(self.win)
        self._refresh()
        self.win.bind("<Escape>", lambda e: self.close())
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self._center()
        self.win.wait_visibility()
        self.win.grab_set()

    # ------------------------------------------------------------------
    def _build(self):
        w = self.win
        pad = px(16)
        tk.Label(w, text="На телефон", bg=BG, fg=TEXT, font=(FONT, 13, "bold")).pack(anchor="w", padx=pad, pady=(pad, px(2)))
        self.hint = tk.Label(w, bg=BG, fg=TEXT_DIM, font=(FONT, 10), justify="left", wraplength=px(420))
        self.hint.pack(anchor="w", padx=pad)
        self.qr = tk.Label(w, bg="white", bd=0)
        self.qr.pack(padx=pad, pady=px(10))
        tooltip.add(self.qr, "Наведи камеру телефона: відкриється веб-тренажер з цією розкладкою "
                             "(і кнопкою «Взяти статистику», якщо галочка нижче).")
        row = tk.Frame(w, bg=BG)
        row.pack(fill="x", padx=pad)
        self.check = tk.Checkbutton(row, text="Зі статистикою літер", variable=self.with_stats,
                                    command=self._toggle_stats, bg=BG, fg=TEXT, selectcolor=PANEL,
                                    activebackground=BG, activeforeground=TEXT, font=(FONT, 10),
                                    highlightthickness=0, bd=0)
        self.check.pack(side="left")
        tooltip.add(self.check, "Додати в посилання твою статистику по літерах з цього комп'ютера: "
                                "на телефоні «слабкі літери» враховуватимуть і її. QR стає щільнішим.")
        copy = self._button(row, "Скопіювати посилання", self._copy_url)
        copy.pack(side="right")
        tooltip.add(copy, "Те саме посилання в буфер обміну — щоб переслати собі в месенджер, "
                          "якщо камера не бере QR.")
        self.url = tk.Entry(w, bg=PANEL, fg=TEXT_DIM, font=(FONT, 9), relief="flat", readonlybackground=PANEL,
                            highlightthickness=0, width=60)
        self.url.pack(fill="x", padx=pad, pady=(px(6), 0))
        tooltip.add(self.url, "Посилання з QR. Розкладка й статистика — після #: ця частина не "
                              "надсилається на сервер.")

        tk.Frame(w, bg=PANEL, height=1).pack(fill="x", padx=pad, pady=px(12))
        tk.Label(w, text="З телефона", bg=BG, fg=TEXT, font=(FONT, 13, "bold")).pack(anchor="w", padx=pad)
        tk.Label(w, text="На сайті: ⚙ → «Скопіювати статистику», перешли собі й встав сюди.",
                 bg=BG, fg=TEXT_DIM, font=(FONT, 10), justify="left", wraplength=px(420)).pack(anchor="w", padx=pad)
        paste = tk.Frame(w, bg=BG)
        paste.pack(fill="x", padx=pad, pady=(px(6), 0))
        self.entry = tk.Entry(paste, bg=PANEL, fg=TEXT, insertbackground=TEXT, font=(FONT, 10), relief="flat",
                              highlightthickness=0)
        self.entry.pack(side="left", fill="x", expand=True, ipady=px(4))
        self.entry.bind("<Return>", lambda e: self._import())
        tooltip.add(self.entry, "Код статистики з телефона (або все посилання з ним).")
        add = self._button(paste, "Додати", self._import)
        add.pack(side="left", padx=(px(8), 0))
        tooltip.add(add, "Натискання з телефона лягають окремо від твоїх: повторне перенесення "
                         "з того самого телефона замінює попереднє, нічого не рахується двічі.")
        self.devices = tk.Label(w, bg=BG, fg=TEXT_DIM, font=(FONT, 10), justify="left", anchor="w")
        self.devices.pack(fill="x", padx=pad, pady=(px(6), 0))
        tooltip.add(self.devices, "Звідки вже є статистика для цієї клавіатури (крім цього комп'ютера).")
        bottom = tk.Frame(w, bg=BG)
        bottom.pack(fill="x", padx=pad, pady=pad)
        self.button_about = info_button(bottom, lambda p, t, c: self._button(p, t, c, small=False),
                                        "ukr-layout", "Телефон")
        self.button_about.pack(side="right", padx=(px(8), 0))
        close = self._button(bottom, "Закрити", self.close, small=False)
        close.pack(side="right")
        tooltip.add(close, "Повернутися до тренування (Esc).")

    def _refresh(self):
        url, has_layout = phone_url(self.tw, self.with_stats.get())
        self.url_text = url
        self.url.config(state="normal")
        self.url.delete(0, "end")
        self.url.insert(0, url)
        self.url.config(state="readonly")
        if has_layout and self.tw.geometry_name == "corne_42":
            self.hint.config(text="Наведи камеру телефона на код: тренажер відкриється з розкладкою "
                                  "Corne з дошки. Друкуй з Corne по Bluetooth — вона сама шле літери "
                                  "(ввід «Як є»).")
        elif has_layout:
            self.hint.config(text="Наведи камеру телефона на код: тренажер відкриється з розкладкою "
                                  "з дошки. Друкуй з Bluetooth-клавіатури (режим «Перекладач»).")
        else:
            self.hint.config(text="На дошці є порожні клавіші, тож розкладки в посиланні нема — лише "
                                  "статистика. Заповни всі клавіші, щоб передати й розкладку.")
        image = qr_image(url, self._qr_size, self._qr_border, self._qr_min_box)
        if image is None:
            self.qr.config(image="", text="Нема пакета qrcode —\nскопіюй посилання нижче", fg="black",
                           font=(FONT, 11), width=30, height=8)
            return
        from PIL import ImageTk
        self._photo = ImageTk.PhotoImage(image, master=self.win)
        self.qr.config(image=self._photo, text="", width=0, height=0)
        self._show_devices()

    def _show_devices(self):
        imported = trainer.load_imported(self.tw.geometry_name)
        if not imported:
            self.devices.config(text="Статистики з інших пристроїв ще нема.")
            return
        parts = []
        for item in imported.values():
            presses = sum(r["hits"] + r["misses"] for r in item["s"].values())
            parts.append(f"{item['n']}: {presses} натискань")
        self.devices.config(text="Уже є: " + " · ".join(parts))

    def _copy_url(self):
        self.win.clipboard_clear()
        self.win.clipboard_append(self.url_text)
        self.toasts.show("Посилання скопійовано.")

    def _import(self):
        try:
            found = codec.parse_pasted(self.entry.get())
        except codec.CodecError as error:
            self.toasts.show(f"Код не підійшов: {error}.")
            return
        stats = found["stats"]
        if not stats:
            self.toasts.show("Тут лише розкладка — статистики нема. На сайті: ⚙ → «Скопіювати статистику».")
            return
        if stats["d"] == trainer.device_id():
            self.toasts.show("Це статистика з цього ж комп'ютера — вона вже тут.")
            return
        trainer.save_imported(self.tw.geometry_name, stats["d"], stats["n"], codec.stats_records(stats))
        self.entry.delete(0, "end")
        self.tw.imported = trainer.load_imported(self.tw.geometry_name)
        self.tw._show_weak()
        self._show_devices()
        presses = sum(r[0] + r[1] for r in stats["s"].values())
        self.toasts.show(f"Додано: {stats['n']}, {presses} натискань.")

    def _fit_qr(self):
        """Вікно вище за екран — QR дрібніший: від фактичної висоти картинки (розмір кратний модулю),
        модуль ≥ 4 px; і цього мало — рамка QR 2 модулі замість 4, далі — модуль 3 px."""
        for _ in range(6):
            self.win.update_idletasks()
            over = self.win.winfo_reqheight() - widgets.screen_room(self.win)
            if over <= 0 or self._photo is None:
                return
            height = self._photo.height()
            self._qr_size = max(1, height - over)
            self._refresh()
            if self._photo.height() >= height:          # модуль уже мінімальний
                if self._qr_border > 2:
                    self._qr_border = 2
                elif self._qr_min_box > 3:
                    self._qr_min_box = 3
                else:
                    return
                self._refresh()

    def _center(self):
        """По центру тренажера, цілком на екрані (QR дрібнішає, якщо вікно вище за екран)."""
        self._fit_qr()
        widgets.place_over(self.win, self.tw.win)

    def _toggle_stats(self):
        self._refresh()                 # інше посилання — інша щільність QR і висота вікна
        self._fit_qr()
        widgets.keep_on_screen(self.win)

    def close(self):
        try:
            self.win.grab_release()
        except tk.TclError:
            pass
        self.win.destroy()
        self.tw.phone_window = None
        try:
            self.tw.win.grab_set()
            self.tw.win.focus_force()
        except tk.TclError:
            pass


def open_phone(tw) -> PhoneWindow:
    pw = getattr(tw, "phone_window", None)
    try:
        if pw is not None and pw.win.winfo_exists():
            pw.win.lift()
            return pw
    except tk.TclError:
        pass
    return PhoneWindow(tw)
