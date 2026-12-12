"""Вікно «Тренування»: модальне, поверх головного, з розкладкою з дошки.

    TrainerWindow(root, keys, geometry, geometry_name, statistic, hard_ngrams)

Логіка (тексти, рівні, перекладач, статистика) — core/trainer.py. Режими «Слова» і
«Поєднання» (hard_ngrams — найдорожчі для розкладки бі/триграми з engine головного
вікна) і «Класика» (цитата цілком; автор і твір — у підказці над текстом).
Налаштування (переклад, режим, «Сам підвищуй», рівень на кожну геометрію) — settings.json;
статистика по літерах — trainer_stats.json поруч.
"""

from __future__ import annotations

import random
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from config import settings
from core import features, layout_codec as codec, trainer
from uiux import quote_search, tooltip
from uiux.about import info_button
from uiux.phone import open_phone
from uiux.trainer_charts import open_charts
from uiux import render
from uiux.render import key_cells
from uiux.toast import Toasts
from uiux.theme import (ACCENT, BG, BUTTON, BUTTON_HOVER, DROP_BLOCKED, FINGER_COLORS, FONT, KEY_TEXT,
                        PANEL, SLOT, TEXT, TEXT_DIM, px, ui_scale, ACCENT_TEXT, BLOCKED_TEXT, FILL_TEXT, KEY_STYLE)
from uiux import keycap
from uiux import keynav
from uiux.widgets import RoundButton, keep_on_screen, place_over, screen_room

TEXT_SIZES = (14, 16, 18, 20, 22, 24, 28)            # кнопки «Текст − +»
TEXT_SIZE = 18
BOARD_SCALES = (0.45, 0.5, 0.55, 0.6, 0.65, 0.7, 0.8, 0.9, 1.0)   # «Схема − +»
BOARD_SCALE = 0.65
MIN_TEXT_PX = 560           # текст не вужчий за це, інакше — по ширині схеми
TEXT_PAD_X, TEXT_PAD_Y, TEXT_SPACING = 14, 12, 6
MAX_RESERVE_CHUNKS = 300    # «Свій текст»: висоту рамки міряємо по стількох перших уривках
RESERVE_SAMPLES = 200       # «Слова»: висоту рамки міряємо по стількох пробних рядках
PROBE_LINES = 60            # «Поєднання» / «Чергування» / «Перекати»: ... по стількох
REROLLS = 20                # ... а задовгий рядок генеруємо заново до стількох разів
GENERATED_MODES = ("words", "ngrams", "alternation", "rolls")   # рядки генеруються, не з тексту
MODES = (("words", "Слова", "Слова з цитат української класики (поки мало літер — і псевдослова "
                            "з них). Слова з новою літерою трапляються частіше, а зі слабкими "
                            "(див. «Слабкі літери») — теж частіше."),
         ("ngrams", "Поєднання", "Найважчі для цієї розкладки пари й трійки літер (ті, що найбільше "
                                 "додають до штрафу): по кілька слів поспіль на кожне поєднання. "
                                 "Лише з відкритих літер."),
         ("alternation", "Чергування", "Слова, у яких руки чергуються (ліва-права-ліва…) — щонайменше "
                                       "3 з 4 пар літер різними руками на цій розкладці. Тренує ритм. "
                                       "Поки таких слів мало — і псевдослова зі строгим чергуванням."),
         ("rolls", "Перекати", "Найчастіші в мові пари літер, що на цій розкладці йдуть сусідніми "
                               "пальцями однієї руки (в обидва боки): по кілька слів поспіль на кожну. "
                               "Лише з відкритих літер."),
         ("quotes", "Класика", "Цілі цитати української класики (Франко, Леся Українка, Коцюбинський, "
                               "Стефаник, Нечуй-Левицький…) — усі літери, малими, без розділових. "
                               "Хто й звідки — наведи мишу на текст."),
         ("own", "Свій текст…", "Свій .txt: уривками по черзі, з того місця, де зупинився минулого разу "
                                "(запам'ятовується). «Великі» й «Розділові» — як у «Класиці». "
                                "Клацни ще раз, коли вже вибрано, — інший файл."))
TEXT_MODES = ("quotes", "own")     # усі літери, рівень не діє, діють «Великі» / «Розділові»
# «Руки» з оптимізатора: яка рука вимкнена -> підпис у заголовку
HAND_TITLES = {"left": "лише права рука", "right": "лише ліва рука"}
STUDENT_TIP = ("Учень — режим, що вчиться твоєї руки: ритмічні вправи з позицій клавіш (не слова), "
               "щоб звичка не заважала, і оцінка зручності 1–5. З цього — персональні ваги, "
               "а оптимізатор підганяє розкладку під твою руку на кожній клавіатурі окремо "
               "(і однією рукою).\nПоки що заглушка: справжній «Учень» живе окремою програмою.")
STUDENT_STUB = ("«Учень» ще не тут: поки він окрема програма і збирає дані окремо. "
                "Коли модель буде готова, тут з'являться калібрувальні вправи.")


def _saved_dict(name: str, saved: dict | None = None) -> dict:
    """Словник із settings (рівні, місця в текстах); зіпсоване значення — порожній."""
    value = (settings.load() if saved is None else saved).get(name)
    return value if isinstance(value, dict) else {}


def _saved_int(value, default: int = 0) -> int:
    """Ціле із settings; рядок, дріб, None… — типове."""
    return value if isinstance(value, int) and not isinstance(value, bool) else default


def _button(parent, text, command, small=True):
    return RoundButton(parent, text=text, command=command, font=(FONT, 9 if small else 11, "bold"),
                       bg=BUTTON, fg=TEXT, activebackground=BUTTON_HOVER, disabledforeground=TEXT_DIM,
                       padx=8 if small else 14, pady=3 if small else 5, radius=6)


class TrainerWindow:
    def __init__(self, root: tk.Misc, keys, geometry: dict, geometry_name: str, statistic: dict,
                 hard_ngrams: list[tuple[str, float]] | None = None, hand_off: str | None = None):
        self.geometry, self.geometry_name = geometry, geometry_name
        self.hand_off = hand_off if hand_off in HAND_TITLES else None   # «Руки» з оптимізатора
        self.chars = {k.position_id: k.char for k in keys}
        self.altgr = codec.altgr_map(self.chars, geometry)   # {літера: AltGr-символ}, і Corne (ґ)
        self.rng = random.Random()
        self.quotes = trainer.load_quotes()
        self.quote = None
        self.quote_hist: list[dict] = []   # цитати «Класики» в порядку показу (для ← →)
        self.quote_at = -1                 # поточна в quote_hist
        self.source = trainer.WordSource(trainer.quote_words(self.quotes),
                                         statistic.get("bigrams", {}), self.rng)
        self.order = trainer.make_order(self.chars, geometry, statistic.get("unigrams", {}))
        self.levels = trainer.level_count(self.order)
        saved = settings.load()
        self.can_translate = trainer.can_translate(geometry)
        self.translate = self.can_translate and saved.get("trainer_translate", True)
        level = _saved_int(_saved_dict("trainer_levels", saved).get(geometry_name))
        self.level = max(0, min(level, self.levels - 1))
        self.hard_ngrams = hard_ngrams or []
        self.fingers = trainer.key_fingers(self.chars, geometry)   # «Чергування» / «Перекати»
        self.mode = saved.get("trainer_mode", "words")
        if (self.mode not in {m for m, _, _ in MODES} or (self.mode == "ngrams" and not self.hard_ngrams)
                or (self.mode == "alternation" and self.hand_off)):
            self.mode = "words"
        self.auto_level = saved.get("trainer_auto_level", True)
        words = saved.get("trainer_words")       # «Слова»: скільки слів у рядку (кнопка «10 сл.»)
        self.words = words if words in trainer.WORD_COUNTS and not isinstance(words, bool) else trainer.DEFAULT_WORDS
        self.caps = tk.BooleanVar(value=saved.get("trainer_caps", False))
        self.punct = tk.BooleanVar(value=saved.get("trainer_punct", False))
        own_file = saved.get("trainer_own_file")
        self.own_file = own_file if isinstance(own_file, str) and own_file else None   # зіпсоване — нема
        self.own_chunks, self.own_idx = [], 0
        if self.mode == "own" and not self._load_own(self.own_file):
            self.mode = "words"
        size = saved.get("trainer_text_size", TEXT_SIZE)
        self.text_size = size if size in TEXT_SIZES else TEXT_SIZE
        scale = saved.get("trainer_board_scale", BOARD_SCALE)
        self.board_scale = scale if scale in BOARD_SCALES else BOARD_SCALE
        # бажані розміри (кнопки «− +», settings); board_scale / text_size — фактичні: менші,
        # якщо з бажаними вікно не влазить в екран (Dactyl, масштаб Windows 200%), див. _fit_screen
        self.board_want, self.text_want = self.board_scale, self.text_size
        self._fit_ctx = None
        self.done_lines = []        # (cpm, accuracy) завершених рядків цієї сесії
        self.level_lines = []       # ... лише на поточному рівні (для «Сам підвищуй»)
        self._just_done = False     # рядок щойно завершено: перший зайвий пробіл у новому — не помилка
        self.stats = trainer.load_stats(geometry_name)          # лише натискання на цьому комп'ютері
        self.imported = trainer.load_imported(geometry_name)    # ... і з телефона (вікно «Телефон»)
        self.phone_window = None
        self.charts_window = None   # «Графіки» (uiux/trainer_charts.py), немодальне
        self.history = trainer.load_history(geometry_name)   # дописані рядки між запусками
        self.last_curve = []        # швидкість по словах останнього дописаного рядка
        self._merged = True         # поточну сесію вже додано до статистики
        self._sticky_lines = {}     # _layout_key() -> висота тексту в рядках (без стрибків)
        self._measured = {}         # розмір тексту -> {слово: ширина в px} (_count_lines)
        self._sample_lines = {}     # (_layout_key(), рівень) -> висота найдовшого пробного рядка «Слів»

        self.win = tk.Toplevel(root)
        self.win.withdraw()                   # показати вже зібраним і на місці — без стрибка
        self.win.title("Тренування" + (f" — {HAND_TITLES[self.hand_off]}" if self.hand_off else ""))
        self.win.configure(bg=BG)
        self.win.resizable(False, False)
        self.win.transient(root)
        self._build()
        self.toasts = Toasts(self.win)
        self.translator = trainer.Translator(self.chars, geometry, self.win.tk.call("tk", "windowingsystem"))
        self.win.bind("<KeyPress>", self._on_key)
        self.win.bind("<Escape>", self._on_escape)      # Esc — набір рядка з початку (як ↻)
        keynav.typing_window(self.win)                   # пробіл — друк, не кнопка у фокусі
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self._new_line()
        self._center(root)
        self.win.deiconify()
        self.win.wait_visibility()
        self.win.grab_set()                   # модальне: головне вікно чекає
        self.win.focus_force()

    # ------------------------------------------------------------------
    def _build(self):
        w = self.win
        top = tk.Frame(w, bg=BG)
        top.pack(fill="x", padx=px(16), pady=(px(14), px(6)))
        self.mode_buttons = {}
        for mode, title, tip in MODES:
            b = _button(top, title, lambda m=mode: self._set_mode(m))
            b.pack(side="left", padx=(0, px(6)))
            if mode == "ngrams" and not self.hard_ngrams:
                b.config(state="disabled")
            if mode == "alternation" and self.hand_off:   # одна рука — чергувати нічим
                b.config(state="disabled")
                tip += "\n(Вимкнено: в оптимізаторі обрано одну руку.)"
            tooltip.add(b, tip)
            self.mode_buttons[mode] = b
        # «Учень» — поки заглушка (справжній — окрема програма, docs/PLAN_personal.md)
        self.button_student = _button(top, "Учень", self._on_student)
        self.button_student.pack(side="left", padx=(0, px(6)))
        if features.enabled("hand_select"):
            tooltip.add(self.button_student, STUDENT_TIP)
        else:   # фічафлаг (core/features.py): «незабаром»
            self.button_student.config(state="disabled")
            tooltip.add(self.button_student, features.coming_soon("Учень — вправи, що вчаться твоєї руки") + ".")
        quote_search.search_button(top, lambda: quote_search.open_search(self)).pack(side="left", padx=(px(6), 0))

        # ⓘ — найправіша, як в оптимізаторі: тренажер — частина оптимізатора
        self.button_about = info_button(top, _button, "ukr-layout", "Тренування")
        self.button_about.pack(side="right", padx=(px(8), 0))
        self.button_translate = _button(top, "", self._toggle_translate)
        self.button_translate.pack(side="right")
        tooltip.add(self.button_translate, self._translate_tip)

        lv = tk.Frame(w, bg=BG)
        lv.pack(fill="x", padx=px(16), pady=(px(4), px(4)))
        tk.Label(lv, text="Літери", bg=BG, fg=TEXT_DIM, font=(FONT, 10)).pack(side="left")
        self.scale = tk.Scale(lv, from_=0, to=self.levels - 1, orient="horizontal", showvalue=False,
                              length=px(220), bg=BG, fg=TEXT, troughcolor=PANEL, highlightthickness=0,
                              bd=0, sliderlength=px(18), command=self._on_level,
                              takefocus=0)      # клавіатурою поки лише кнопки
        self.scale.set(self.level)
        self.scale.pack(side="left", padx=px(8))
        self.button_words = _button(lv, "", self._cycle_words)
        self.button_words.pack(side="left", padx=(0, px(8)))
        tooltip.add(self.button_words, "Скільки слів у рядку «Слів»: клік — більше "
                    f"({' → '.join(str(n) for n in trainer.WORD_COUNTS)} → знову {trainer.WORD_COUNTS[0]}), "
                    "одразу новий рядок. Запам'ятовується.")
        self.letters_label = tk.Label(lv, bg=BG, fg=TEXT, font=(FONT, 10))
        self.letters_label.pack(side="left")
        self.button_auto = _button(lv, "", self._toggle_auto)
        self.button_auto.pack(side="right")
        tooltip.add(self.button_auto, "Сам підвищуй: коли останні "
                    f"{trainer.LEVEL_UP_LINES} рядки на рівні — з точністю від "
                    f"{trainer.LEVEL_UP_ACCURACY:.0f}% і рівною швидкістю (розкид до "
                    f"{trainer.LEVEL_UP_SPREAD * 100:.0f}%), відкривається наступна порція літер.\n"
                    "Вимкнено — рівень лише повзунком.")
        tip = ("Складність: скільки літер у вправах. Ліворуч — лише домашній ряд, "
               f"кожен крок праворуч додає {trainer.STEP} клавіші (за частотою; кома й крапка — теж), "
               "до кінця — усі.\n"
               "Нова літера підсвічена — на ній варто зосередитись.")
        tooltip.add(self.scale, tip)
        tooltip.add(self.letters_label, tip)

        opts = tk.Frame(w, bg=BG)
        opts.pack(fill="x", padx=px(16), pady=(px(2), px(2)))
        self.check_caps = self._check(opts, "Великі", self.caps, "trainer_caps",
                                      "«Класика» з великими літерами, як в оригіналі (Shift). "
                                      "Вимкнено — усе малими, Shift не потрібен.")
        self.check_punct = self._check(opts, "Розділові", self.punct, "trainer_punct",
                                       "«Класика» з розділовими: , . ! ? : ; - \" ( ). Тире стає -, "
                                       "лапки — \", три крапки — ... Вимкнено — без розділових.\n"
                                       "У «Словах» — ще ! ? : ; - \" ( ) між словами; кома й крапка "
                                       "з'являються самі, коли повзунок дійде до їхніх клавіш.",
                                       modes=TEXT_MODES + ("words",),
                                       where="«Класики», «Свого тексту» і «Слів»")
        for label, attr, tip in (("Схема", "board", "Розмір схеми клавіатури: менше / більше."),
                                 ("Текст", "text", "Розмір тексту вправи: менше / більше.")):
            plus = _button(opts, "+", lambda a=attr: self._resize(a, +1))
            plus.pack(side="right")
            minus = _button(opts, "−", lambda a=attr: self._resize(a, -1))
            minus.pack(side="right", padx=(0, px(3)))
            name = tk.Label(opts, text=label, bg=BG, fg=TEXT_DIM, font=(FONT, 10))
            name.pack(side="right", padx=(px(12), px(4)))
            for widget in (plus, minus, name):
                tooltip.add(widget, tip + " Запам'ятовується.")

        # рамка з точним розміром у пікселях (_fit_text): Text сам не враховує spacing2 у висоті
        self.text_box = tk.Frame(w, bg=PANEL)
        self.text_box.pack(padx=px(16), pady=(px(6), px(8)))
        self.text_box.pack_propagate(False)
        self.text = tk.Text(self.text_box, height=1, width=1, wrap="word", bg=PANEL, fg=TEXT_DIM, bd=0,
                            font=(FONT, self.text_size), padx=px(TEXT_PAD_X), pady=px(TEXT_PAD_Y),
                            highlightthickness=0, cursor="arrow", spacing2=px(TEXT_SPACING),
                            takefocus=0)
        self.text.pack(fill="both", expand=True)
        self.text.tag_configure("done", foreground=TEXT)
        self.text.tag_configure("wrong", foreground=DROP_BLOCKED)
        # пробіл без кольору літери — помилку на ньому (кома замість пробілу) видно лише фоном
        self.text.tag_configure("wrong_space", background=DROP_BLOCKED)
        self.text.tag_configure("cursor", background=ACCENT, foreground=ACCENT_TEXT)
        self.text.tag_configure("cursor_wrong", background=DROP_BLOCKED, foreground=BLOCKED_TEXT)
        self.text.bind("<Button-1>", lambda e: "break")
        tooltip.add(self.text, self._text_tip)

        nav = tk.Frame(w, bg=BG)                 # ← ↻ → посередині, під текстом
        nav.pack(pady=(0, px(8)))
        self.button_prev = _button(nav, "←", lambda: self._go(-1), small=False)
        self.button_prev.pack(side="left")
        tooltip.add(self.button_prev, self._prev_tip)
        again_same = _button(nav, "↻", lambda: self._go(0), small=False)
        again_same.pack(side="left", padx=px(8))
        tooltip.add(again_same, "Почати цей самий рядок заново (набране й помилки скидаються). Клавіша — Esc.")
        self.button_next = _button(nav, "→", lambda: self._go(+1), small=False)
        self.button_next.pack(side="left")
        tooltip.add(self.button_next, self._next_tip)

        self.board = tk.Canvas(w, bg=BG, highlightthickness=0)
        self.board.pack(padx=px(16), pady=(0, px(8)))
        self._draw_board()
        tooltip.add(self.board, "Розкладка з дошки головного вікна. Синім — клавіша, яку натиснути "
                                "зараз; сірі — літери, яких ще нема у вправах. Риски — F і J "
                                "(на справжній клавіатурі там пухирці): тут лежать вказівні.",
                    at_pointer=True)

        bottom = tk.Frame(w, bg=BG)
        bottom.pack(fill="x", padx=px(16), pady=(0, px(14)))
        # розмір — під найширший можливий текст і завжди 2 рядки: інакше «Швидкість…» /
        # «Останній рядок…» і поява рядка «Сесія» міняли ширину й висоту вікна під час друку
        self.stats_label = tk.Label(bottom, bg=BG, fg=TEXT, font=(FONT, 10), anchor="nw", justify="left",
                                    width=self._stats_chars(), height=2)
        self.stats_label.pack(side="left")
        tooltip.add(self.stats_label, "Швидкість — правильних знаків за хвилину (зн/хв). Точність — "
                                      "частка натискань без помилки. «Сесія» — середнє за всі "
                                      "завершені рядки, відколи відкрито вікно. Поки новий рядок "
                                      "не почато — зверху результат попереднього.")
        # width=1: довжина списку слабких літер не розширює вікно (ширина — від решти, fill="x")
        self.weak_label = tk.Label(w, bg=BG, fg=TEXT_DIM, font=(FONT, 10), anchor="w", justify="left",
                                   width=1)
        self.weak_label.pack(fill="x", padx=px(16), pady=(0, px(6)), before=bottom)
        tooltip.add(self.weak_label, "Найслабші літери за всі тренування на цій клавіатурі "
                                     f"(від {trainer.MIN_SAMPLES} натискань): точність і середній час "
                                     "від попередньої літери. Слабкість — помилки, потім повільність.")
        close = _button(bottom, "Закрити", self.close, small=False)
        close.pack(side="right")
        tooltip.add(close, "Закрити тренування. Рівень і переклад запам'ятовуються.")
        again = _button(bottom, "Інший рядок", lambda: self._go(+1), small=False)
        again.pack(side="right", padx=(0, px(8)))
        tooltip.add(again, "Пропустити цей рядок і взяти новий.")
        phone = _button(bottom, "Телефон", lambda: open_phone(self), small=False)
        phone.pack(side="right", padx=(0, px(8)))
        tooltip.add(phone, "QR з цією розкладкою для веб-тренажера на телефоні (Bluetooth-клавіатура) "
                           "і обмін статистикою по літерах з телефоном.")
        reset = _button(bottom, "Скинути статистику", self._reset_stats, small=False)
        reset.pack(side="right", padx=(0, px(8)))
        tooltip.add(reset, "Забути статистику по літерах для цієї клавіатури (спитає ще раз). "
                           "Варто, коли розкладку суттєво змінено. Історію прогонів (графіки) не чіпає.")
        charts = _button(bottom, "Графіки", lambda: open_charts(self), small=False)
        charts.pack(side="right", padx=(0, px(8)))
        tooltip.add(charts, "Графіки швидкості: як мінялась у щойно дописаному рядку і по всіх прогонах "
                            "(зберігаються між запусками). Окреме вікно — можна друкувати далі.")
        self._update_translate_button()
        self._update_auto_button()
        self._update_mode_buttons()
        self._update_checks()

    def _stats_chars(self) -> int:
        """Ширина stats_label у «знаках» Tk (ширина «0» шрифту) — під найширший текст _show_stats."""
        font = (FONT, 10)
        widest = max(int(self.win.tk.call("font", "measure", font, t)) for t in (
            "Останній рядок: 9999 зн/хв · 100%",
            "Швидкість: 9999 зн/хв · Точність: 100%",
            "Сесія (9999 ряд.): 9999 зн/хв · 100%"))
        zero = max(1, int(self.win.tk.call("font", "measure", font, "0")))
        return -(-widest // zero) + 1

    # ------------------------------------------------------------------
    def _translate_tip(self):
        if not self.can_translate:
            return ("Corne сама надсилає літери з прошивки — друкуй як є. Перекладач фізичних клавіш "
                    "є для звичайної клавіатури.")
        return ("Перекладати: у системі стоїть звичайна розкладка (ЙЦУКЕН чи англійська), а тренажер "
                "бере літеру з цієї розкладки за фізичною клавішею — можна вчитись, не встановлюючи її. "
                "AltGr (правий Alt) — другий символ клавіші.\n"
                "Як є: розкладку вже встановлено в систему — літери беруться такі, як надсилає система.")

    def _update_translate_button(self):
        text = "Клавіші: перекладати" if self.translate else "Клавіші: як є"
        self.button_translate.config(text=text, state="normal" if self.can_translate else "disabled")

    def _toggle_translate(self):
        self.translate = not self.translate
        settings.save(trainer_translate=self.translate)
        self._update_translate_button()

    def _check(self, parent, text, var, key, tip, modes=TEXT_MODES, where="«Класики» і «Свого тексту»"):
        def changed():
            settings.save(**{key: var.get()})
            if self.own_chunks:                         # і з «Класики»: інакше «Свій текст» лишиться старим
                old, idx = self.own_chunks, self.own_idx
                if self._load_own(self.own_file):       # уривки інші — лишаємось на тому ж місці тексту
                    self.own_idx = trainer.same_place(old, idx, self.own_chunks)
                    pos = {**_saved_dict("trainer_own_pos"), self.own_file: self.own_idx}
                    settings.save(trainer_own_pos=pos)
            if self.mode in TEXT_MODES:
                self._new_line(keep_quote=True)      # та сама цитата, лише в новому вигляді
            elif self.mode in modes:
                self._new_line()                     # «Слова» з / без розділових — новий рядок
        c = tk.Checkbutton(parent, text=text, variable=var, command=changed, bg=BG, fg=TEXT,
                           selectcolor=PANEL, activebackground=BG, activeforeground=TEXT,
                           disabledforeground=TEXT_DIM, highlightthickness=0, bd=0, font=(FONT, 10),
                           takefocus=0)
        c.pack(side="left", padx=(0, px(12)))
        c.modes, c.var, c.off = modes, var, tk.BooleanVar(value=False)
        tooltip.add(c, lambda: tip if self.mode in modes else tip + f"\n(Лише для {where}.)")
        return c

    def _draw_board(self):
        """Схема клавіатури в масштабі self.board_scale (і після «Схема − +»)."""
        # s — пікселі (з масштабом екрана), шрифти — у пунктах, їх масштабує сам Tk
        b, s, fs = self.board, self.board_scale * ui_scale(), self.board_scale
        b.delete("all")
        cells = key_cells(self.geometry, self.geometry_name)
        kh = self.geometry["key_height"]
        width = max(x + cw for _, x, _, cw in cells) * s
        height = max(y for _, _, y, _ in cells) * s + kh * s
        b.config(width=width + 4, height=height + 4)
        self.board_keys = {}
        self.board_boxes = {}      # pid -> (x0, y0, x1, y1, [написи]) — ковпачки скіна (uiux/keycap.py)
        ink = FILL_TEXT if KEY_STYLE == "fill" else KEY_TEXT
        lift = keycap.BOTTOM.get(KEY_STYLE, 0) * s if KEY_STYLE != "fill" else 0
        big, small = max(8, round(17 * fs)), max(6, round(11 * fs))
        for pos, x, y, cw in cells:
            ch = self.chars.get(pos["id"], "")
            x0, y0 = x * s + 2, y * s + 2
            x1, y1 = x0 + cw * s, y0 + kh * s
            rect = b.create_rectangle(x0, y0, x1, y1, outline="", width=0)
            label = ch if len(ch) == 1 else ""
            texts = [b.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=label, fill=ink, font=(FONT, big, "bold"))]
            alt = self.altgr.get(ch, "")
            if alt:
                texts.append(b.create_text(x1 - px(small), y0 + px(small + 1), text=alt, fill=ink,
                                           font=(FONT, small)))
            if pos.get("homing"):  # риска під вказівний (F/J), як на справжній клавіатурі
                hw, hh = render.HOMING_W * s / 2, max(2, render.HOMING_H * s)
                hb = render.HOMING_BOTTOM * s + lift
                b.create_rectangle((x0 + x1) / 2 - hw, y1 - hb - hh, (x0 + x1) / 2 + hw, y1 - hb,
                                   fill=ink, outline="", width=0)
            self.board_keys[pos["id"]] = (rect, ch, pos.get("finger", ""))
            self.board_boxes[pos["id"]] = (x0, y0, x1, y1, texts)
        # ширина тексту — як схема (але не вужча за MIN_TEXT_PX)
        self.text_px = max(width, px(MIN_TEXT_PX))

    def _resize(self, what, step):
        # від фактичного розміру: якщо його вже зменшено під екран, «−» одразу дає менше
        sizes, attr = (TEXT_SIZES, "text_size") if what == "text" else (BOARD_SCALES, "board_scale")
        before = getattr(self, attr)
        i = max(0, min(len(sizes) - 1, sizes.index(before) + step))
        want_before = (self.board_want, self.text_want)
        if what == "text":
            self.text_want = sizes[i]
        else:
            self.board_want = sizes[i]
        self._fit_ctx = None
        self._fit_text()
        if step > 0 and getattr(self, attr) <= before:
            # більше не влазить на екран — лишаємо як було, у settings не пишемо
            self.board_want, self.text_want = want_before
            self._fit_ctx = None
            self._fit_text()
            self.toasts.show("Більше не влазить на екран")
        elif what == "text":
            settings.save(trainer_text_size=self.text_want)
        else:
            settings.save(trainer_board_scale=self.board_want)
        self._render()

    def _too_big(self) -> bool:
        """Вікно з поточними розмірами не влазить в екран (висота — без заголовка й панелі задач)."""
        self.win.update_idletasks()
        return (self.win.winfo_reqheight() > screen_room(self.win)
                or self.win.winfo_reqwidth() > self.win.winfo_screenwidth())

    def _set_sizes(self, board: float, text: int) -> None:
        if board != self.board_scale:
            self.board_scale = board
            self._draw_board()
            self._paint_board()
        self.text_size = text
        self._size_text()

    def _fit_text(self):
        """Розміри тексту й схеми — бажані, а якщо вікно з ними не влазить в екран (Dactyl на
        ноутбуці з масштабом 200%, «Класика» з найдовшою цитатою), — менші: по кроку то схема, то
        текст, без запису в settings. Підбираємо заново лише коли змінився режим / вигляд / рівень
        (інакше — з уже підібраних, щоб не перемальовувати схему на кожен рядок)."""
        ctx = (self.mode, self.caps.get(), self.punct.get(), self.own_file if self.mode == "own" else None,
               self.words if self.mode == "words" else None, self.level, self.board_want, self.text_want)
        if ctx != self._fit_ctx:
            self._fit_ctx = ctx
            self._set_sizes(self.board_want, self.text_want)
        else:
            self._size_text()
        shrink_board = True
        while self._too_big():
            bi, ti = BOARD_SCALES.index(self.board_scale), TEXT_SIZES.index(self.text_size)
            if (shrink_board or ti == 0) and bi > 0:
                self._set_sizes(BOARD_SCALES[bi - 1], self.text_size)
            elif ti > 0:
                self._set_sizes(self.board_scale, TEXT_SIZES[ti - 1])
            else:
                break                               # менше нікуди — хай буде як є
            shrink_board = not shrink_board
        if self.win.winfo_ismapped():
            keep_on_screen(self.win)                # виросло на місці — не вилазити за край

    def _size_text(self):
        """Шрифт, ширина (як схема) і висота тексту — без прокрутки. Висота — під найдовший
        текст режиму (усі цитати, усі уривки свого тексту; у «Словах» — найдовший рядок,
        відколи відкрито вікно), щоб схема під текстом не стрибала від рядка до рядка."""
        font = (FONT, self.text_size)
        # спершу шрифт віджету: поки (FONT, size) ніким не вживаний, Tk шукає його заново на
        # кожен «font measure» — і 199 цитат на новому розмірі міряються ~20 с замість мілісекунд
        self.text.config(font=font)
        lines = max(2, self._count_lines(self.session.text), self._reserved_lines())
        self._sticky_lines[self._layout_key()] = lines
        linespace = int(self.win.tk.call("font", "metrics", font, "-linespace"))
        height = 2 * px(TEXT_PAD_Y) + lines * linespace + (lines - 1) * px(TEXT_SPACING) + px(4)
        self.text_box.config(width=self.text_px, height=height)
        self.text_lines = lines

    def _count_lines(self, text: str) -> int:
        """Скільки рядків займе text (перенос по словах) за поточного шрифту й ширини."""
        # міряємо командами Tk, не tkfont.Font: такі об'єкти, зібрані після закриття вікна,
        # валять процес (див. uiux/widgets.py)
        font = (FONT, self.text_size)
        cache = self._measured.setdefault(self.text_size, {})   # слова повторюються — міряємо раз

        def measure(t):
            if t not in cache:
                cache[t] = int(self.win.tk.call("font", "measure", font, t))
            return cache[t]
        width_px = self.text_px - 2 * px(TEXT_PAD_X) - px(4)          # 4 — запас на внутрішні відступи Tk
        lines, cur = 1, 0
        for word in text.split(" "):
            if cur and cur + measure(word) > width_px:
                lines, cur = lines + 1, 0
            cur += measure(word + " ")
        return lines

    def _layout_key(self):
        own = self.own_file if self.mode == "own" else None
        words = self.words if self.mode == "words" else None
        return (self.mode, self.text_size, self.text_px, self.caps.get(), self.punct.get(), own, words)

    def _reserved_lines(self) -> int:
        """Найбільша висота (у рядках) серед текстів режиму; рахується раз на вигляд."""
        key = self._layout_key()
        if key not in self._sticky_lines:
            if self.mode == "quotes" and self.quote:
                texts = [trainer.quote_text(q, self.caps.get(), self.punct.get()) for q in self.quotes
                         if not trainer.missing_letters(q, self.order)]
            elif self.mode == "own" and self.own_chunks:
                texts = self.own_chunks[:MAX_RESERVE_CHUNKS]
            else:
                texts = []
            self._sticky_lines[key] = max((self._count_lines(t) for t in texts), default=0)
        if self.mode in GENERATED_MODES:
            # рядки різної довжини (2 чи 3 рядки на екрані): висоту беремо за найдовшим з пробних
            # рядків цього рівня (окремий rng — вправи не міняються), щоб вікно не стрибало
            # від рядка до рядка (раніше — лише в «Словах», «Поєднання» росли з 2 до 3 рядків)
            sample_key = (key, self.level)
            if sample_key not in self._sample_lines:
                self._sample_lines[sample_key] = max(
                    (self._count_lines(t) for t in self._probe_lines()), default=0)
            return max(self._sticky_lines[key], self._sample_lines[sample_key])
        return self._sticky_lines[key]

    def _probe_lines(self) -> list[str]:
        """Пробні рядки поточного режиму й рівня (як у _new_line, але з окремим rng)."""
        allowed = trainer.letters_at(self.order, self.level)
        focus = allowed[-1] if self.level > 0 else None
        probe = trainer.WordSource(self.source.words, self.source.bigrams, random.Random(self.level))
        if self.mode == "ngrams":
            targets = trainer.hard_targets(self.hard_ngrams, allowed)
        elif self.mode == "rolls":
            targets = trainer.roll_targets(self.source.bigrams, self.fingers, allowed)
        else:
            targets = []
        if targets:
            return [probe.ngram_line(targets, allowed) for _ in range(PROBE_LINES)]
        if self.mode == "alternation" and len({self.fingers[c][0] for c in allowed if c in self.fingers}) > 1:
            return [probe.alternation_line(allowed, self.fingers, focus) for _ in range(PROBE_LINES)]
        if self.mode == "words":
            n = self.words
            # один довгий пробний рядок, нарізаний по n слів (вибір слів — один раз, швидко)
            many = probe.line(allowed, focus, words=n * RESERVE_SAMPLES, punct=self.punct.get()).split(" ")
            return [" ".join(many[i:i + n]) for i in range(0, len(many), n)]
        return [probe.line(allowed, focus) for _ in range(PROBE_LINES)]   # запасний рядок режиму

    def _text_tip(self):
        if self.mode == "quotes" and self.quote and trainer.quote_source(self.quote):
            return trainer.quote_source(self.quote)
        if self.mode == "own" and self.own_chunks:
            return f"{Path(self.own_file).name} — уривок {self.own_idx + 1} з {len(self.own_chunks)}"
        return ("Друкуй підсвічену літеру. Помилка — літера червоніє, курсор чекає "
                "правильну. Рядок закінчився — одразу наступний.")

    def _update_auto_button(self):
        self.button_auto.config(text="Сам підвищуй: так" if self.auto_level else "Сам підвищуй: ні")

    def _toggle_auto(self):
        self.auto_level = not self.auto_level
        settings.save(trainer_auto_level=self.auto_level)
        self._update_auto_button()

    def _update_checks(self):
        """Де опція не діє — сіра і знята (ні на що не впливає); збережене значення вертається
        в режимах, де діє. Інакше сіра галочка, яку не зняти, — наче «Великі» є і в «Словах»."""
        for c in (self.check_caps, self.check_punct):
            on = self.mode in c.modes
            c.config(state="normal" if on else "disabled", variable=c.var if on else c.off)

    def _update_mode_buttons(self):
        for mode, b in self.mode_buttons.items():
            on = mode == self.mode
            b.config(bg=ACCENT if on else BUTTON, fg=ACCENT_TEXT if on else TEXT,
                     activebackground=ACCENT if on else BUTTON_HOVER)
        self._update_words_button()

    def _update_words_button(self):
        """«10 сл.» — лише в «Словах» (в інших режимах сховано, щоб не плутала)."""
        self.button_words.config(text=f"{self.words} сл.")
        if self.mode == "words":
            if not self.button_words.winfo_manager():
                self.button_words.pack(side="left", padx=(0, px(8)), after=self.scale)
        elif self.button_words.winfo_manager():
            self.button_words.pack_forget()

    def _cycle_words(self):
        self.words = trainer.next_word_count(self.words)
        settings.save(trainer_words=self.words)
        self._update_words_button()
        if self.mode == "words":
            self._new_line()

    def _load_own(self, path) -> bool:
        """Уривки файлу path під поточні «Великі» / «Розділові»; місце — з settings."""
        if not path:
            return False
        try:
            text = trainer.read_text_file(path)
        except OSError:
            return False
        letters = set(self.order)
        text = "".join(ch for ch in text if not ch.isalpha() or ch.lower() in letters)   # чого нема на розкладці
        chunks = trainer.text_chunks(text, self.caps.get(), self.punct.get())
        if not chunks:
            return False
        self.own_file, self.own_chunks = str(path), chunks
        self.own_idx = _saved_int(_saved_dict("trainer_own_pos").get(self.own_file)) % len(chunks)
        return True

    def _choose_own(self) -> bool:
        from config.paths import layouts_dir
        initial = Path(self.own_file).parent if self.own_file else layouts_dir()
        path = filedialog.askopenfilename(parent=self.win, title="Свій текст для тренування",
                                          initialdir=str(initial),
                                          filetypes=[("Текст", "*.txt"), ("Усі файли", "*")])
        if not path:
            return False
        if not self._load_own(path):
            messagebox.showerror("Свій текст", "У файлі нема тексту, який можна набрати цією розкладкою.",
                                 parent=self.win)
            return False
        settings.save(trainer_own_file=self.own_file)
        return True

    def _on_student(self):
        self.toasts.show(STUDENT_STUB)

    def _set_mode(self, mode):
        if mode == "own" and (self.mode == "own" or not self.own_chunks) and not self._choose_own():
            return                              # файл не вибрано — режим не міняємо
        keep = mode == self.mode                # повторний клік по «Класиці» цитату не міняє
        self.mode = mode
        settings.save(trainer_mode=mode)
        self._update_mode_buttons()
        self._update_checks()
        self._new_line(keep_quote=keep)

    def _select_quote(self, quote):
        """Цитата з пошуку (uiux/quote_search.py) — друкувати саме її, у «Класиці»."""
        self.mode = "quotes"
        settings.save(trainer_mode=self.mode)
        self._update_mode_buttons()
        self._update_checks()
        self.quote = quote
        self._new_line(keep_quote=True)

    def _go(self, step: int):
        """← (step −1) / ↻ (0) / → (+1). «Класика» — по історії показаних цитат (далі за
        останню — нова випадкова), «Свій текст» — по уривках, «Слова»/«Поєднання» — ←
        нема, → — новий рядок. ↻ — той самий текст з початку в будь-якому режимі."""
        if step == 0:
            self._new_line(keep_quote=True, same_text=True)
        elif self.mode == "quotes" and 0 <= self.quote_at + step < len(self.quote_hist):
            self.quote_at += step
            self.quote = self.quote_hist[self.quote_at]
            self._new_line(keep_quote=True)
        elif step < 0 and self.mode == "own" and self.own_chunks:
            if self.own_idx > 0:
                self.own_idx -= 1
                settings.save(trainer_own_pos={**_saved_dict("trainer_own_pos"), self.own_file: self.own_idx})
                self._new_line()
        elif step > 0:
            self._new_line(advance=True)

    def _can_prev(self) -> bool:
        if self.mode == "quotes":
            return self.quote_at > 0
        return self.mode == "own" and bool(self.own_chunks) and self.own_idx > 0

    def _prev_tip(self):
        if self.mode == "quotes":
            return ("Попередня цитата." if self._can_prev()
                    else "Попередня цитата — це перша, яку показано в цьому вікні.")
        if self.mode == "own":
            return "Попередній уривок тексту." if self._can_prev() else "Це перший уривок тексту."
        return "Назад — лише в «Класиці» та «Своєму тексті»; тут рядки щоразу нові."

    def _next_tip(self):
        if self.mode == "quotes":
            return ("Наступна цитата (вперед після «←»)." if self.quote_at < len(self.quote_hist) - 1
                    else "Наступна цитата — нова випадкова.")
        if self.mode == "own":
            return "Наступний уривок тексту."
        return "Новий рядок."

    def _remember_quote(self, quote):
        """Нова показана цитата -> історія (як у браузері: після «←» гілку вперед замінює)."""
        if quote is None or (0 <= self.quote_at < len(self.quote_hist) and self.quote_hist[self.quote_at] is quote):
            return
        self.quote_hist = self.quote_hist[:self.quote_at + 1] + [quote]
        if len(self.quote_hist) > 200:
            self.quote_hist = self.quote_hist[-200:]
        self.quote_at = len(self.quote_hist) - 1

    def _reset_stats(self):
        if not messagebox.askyesno("Статистика", "Забути статистику по літерах для цієї клавіатури (і отриману з телефона)?",
                                   parent=self.win):
            return
        self.stats = {}
        self._merged = True                     # і поточний рядок не рахувати
        trainer.save_stats(self.geometry_name, self.stats)
        trainer.clear_imported(self.geometry_name)   # і отримане з телефона
        self.imported = {}
        self._show_weak()

    def _merge_session(self):
        """Натискання поточного рядка -> статистика (раз на рядок, і для недодрукованого)."""
        if self._merged or not hasattr(self, "session"):
            return
        self._merged = True
        if self.session.pos or self.session.errors:
            trainer.merge_stats(self.stats, self.session)
            trainer.save_stats(self.geometry_name, self.stats)

    def _show_weak(self):
        weak = trainer.weak_letters(trainer.combined_stats(self.stats, self.imported), set(self.order))
        if not weak:
            self.weak_label.config(text="Слабкі літери: ще замало натискань")
            return
        parts = [f"{ch} {acc:.0f}%" + (f" {ms:.0f} мс" if ms else "") for ch, acc, ms in weak]
        self.weak_label.config(text="Слабкі літери: " + " · ".join(parts))

    def _on_level(self, value):
        level = int(float(value))
        if level == self.level and hasattr(self, "session"):
            return
        self.level = level
        self.level_lines = []
        levels = {**_saved_dict("trainer_levels"), self.geometry_name: level}
        settings.save(trainer_levels=levels)
        if hasattr(self, "session"):
            self._new_line(keep_quote=True)

    # ------------------------------------------------------------------
    def _new_line(self, advance: bool = False, keep_quote: bool = False, same_text: bool = False):
        """advance — до наступного уривка «Свого тексту» (рядок дописано чи «Інший рядок»).
        keep_quote — у «Класиці» лишити поточну цитату (змінено лише вигляд: «Великі»,
        «Розділові», рівень…): той самий текст у новому вигляді, набір — з початку.
        same_text — «Слова»/«Поєднання»/«Чергування»/«Перекати»: той самий рядок з початку (↻)."""
        old_text = self.session.text if same_text and hasattr(self, "session") else None
        self._merge_session()
        if advance and self.mode == "own" and self.own_chunks:
            self.own_idx += 1
            if self.own_idx >= len(self.own_chunks):
                self.own_idx = 0
                self.toasts.show("Текст закінчився — знову з початку")
            pos = {**_saved_dict("trainer_own_pos"), self.own_file: self.own_idx}
            settings.save(trainer_own_pos=pos)
        self.allowed = trainer.letters_at(self.order, self.level)
        self.focus = self.allowed[-1] if self.level > 0 else None
        quote = None
        if self.mode == "quotes":
            quote = (self.quote if keep_quote and self.quote
                     else trainer.pick_quote(self.quotes, self.order, self.rng, self.quote))
        own = self.mode == "own" and bool(self.own_chunks)
        self.scale.config(state="disabled" if quote or own else "normal")
        n, total = len(self.allowed), len(self.order)
        if self.mode == "ngrams":
            targets = trainer.hard_targets(self.hard_ngrams, self.allowed)
        elif self.mode == "rolls":
            targets = trainer.roll_targets(self.source.bigrams, self.fingers, self.allowed)
        else:
            targets = []
        alternation = self.mode == "alternation" and len({self.fingers[c][0] for c in self.allowed
                                                          if c in self.fingers}) > 1
        if own:
            self.allowed, self.focus = list(self.order), None
            text = self.own_chunks[self.own_idx]
            n, info = total, f" · {Path(self.own_file).name}: {self.own_idx + 1} з {len(self.own_chunks)}"
        elif quote:
            self.quote, self.allowed, self.focus = quote, list(self.order), None
            self._remember_quote(quote)
            text = trainer.quote_text(quote, self.caps.get(), self.punct.get())
            n, info = total, " · цитата: усі літери"
        elif targets:
            text = old_text or self._generate(targets, alternation)
            info = " · " + " ".join(g for g, _ in targets[:6]) + ("…" if len(targets) > 6 else "")
        elif alternation:
            text = old_text or self._generate(targets, alternation)
            info = f" · нова: «{self.focus}»" if self.focus else " · домашній ряд"
        else:
            text = old_text or self._generate(targets, alternation)
            info = f" · нова: «{self.focus}»" if self.focus else " · домашній ряд"
            if self.mode == "ngrams":
                info += " · важких поєднань з цих літер нема"
            elif self.mode == "rolls":
                info += " · перекатів з цих літер нема"
            elif self.mode == "alternation":
                info += " · відкриті літери лише на одній руці"
            elif self.mode == "quotes":
                info += " · цитат, що набираються цією розкладкою, нема"
        if not (own or quote or old_text) and self.mode in GENERATED_MODES:
            # рідкісний задовгий рядок (на рядок вище за пробні) — інший, щоб рамка не росла
            limit = self._reserved_lines()
            for _ in range(REROLLS):
                if self._count_lines(text) <= limit:
                    break
                text = self._generate(targets, alternation)
        self.session = trainer.Session(text)
        self._merged = False
        self.letters_label.config(text=f"{n} з {total}{info}")
        self._paint_board()
        self._fit_text()
        self._render()
        self._show_stats()
        self._show_weak()
        self.button_prev.config(state="normal" if self._can_prev() else "disabled")

    def _generate(self, targets, alternation: bool) -> str:
        """Новий рядок «Слів» / «Поєднань» / «Чергування» / «Перекатів» (і запасний — «Класики»)."""
        if targets:
            return self.source.ngram_line(targets, self.allowed)
        if alternation:
            return self.source.alternation_line(self.allowed, self.fingers, self.focus)
        weak = [ch for ch, _, _ in trainer.weak_letters(trainer.combined_stats(self.stats, self.imported),
                                                        set(self.allowed), trainer.WEAK_TOP)]
        words = self.mode == "words"
        return self.source.line(self.allowed, self.focus, weak=weak,
                                words=self.words if words else None, punct=words and self.punct.get())

    def _paint_board(self):
        nxt = self.session.text[self.session.pos] if not self.session.done else ""
        altgr = self.altgr
        for pid, (rect, ch, finger) in self.board_keys.items():
            if KEY_STYLE != "fill":
                self._paint_cap(pid, ch, finger, nxt)
                continue
            if ch in trainer.ALPHABET or ch in trainer.WORD_PUNCT:
                on = ch in self.allowed
                base = FINGER_COLORS.get(_finger(finger), SLOT) if on else SLOT
                if nxt and nxt != " " and nxt.lower() in trainer.key_outputs(ch, altgr):
                    base = ACCENT
                if self.focus and ch == self.focus and ch != nxt:
                    self.board.itemconfigure(rect, fill=base, outline=ACCENT, width=px(2))
                    continue
                self.board.itemconfigure(rect, fill=base, outline="", width=0)
            else:
                self.board.itemconfigure(rect, fill=PANEL, outline="", width=0)

    def _paint_cap(self, pid, ch, finger, nxt):
        """Клавіша схеми в стилі скіна (не fill): ковпачок uiux/keycap.py; наступна літера — ACCENT,
        закрита — SLOT без мітки пальця, фокус — рамка ACCENT."""
        x0, y0, x1, y1, texts = self.board_boxes[pid]
        tag = f"cap{pid}"
        if not (ch in trainer.ALPHABET or ch in trainer.WORD_PUNCT):
            self.board.delete(tag)
            return
        on = ch in self.allowed
        is_next = bool(nxt and nxt != " " and nxt.lower() in trainer.key_outputs(ch, self.altgr))
        face = ACCENT if is_next else None if on else SLOT
        outline = ACCENT if self.focus and ch == self.focus and ch != nxt else None
        keycap.draw(self.board, x0, y0, x1, y1, _finger(finger) if on else None, tag=tag,
                    face=face, outline=outline)
        for t in texts:
            self.board.itemconfigure(t, fill=ACCENT_TEXT if is_next else KEY_TEXT if on else TEXT_DIM)

    def _render(self):
        s = self.session
        t = self.text
        t.config(state="normal")
        t.delete("1.0", "end")
        t.insert("1.0", s.text)
        for tag in ("done", "wrong", "wrong_space", "cursor", "cursor_wrong"):
            t.tag_remove(tag, "1.0", "end")
        if s.pos:
            t.tag_add("done", "1.0", f"1.{s.pos}")
        for i in s.wrong_at:
            if i < s.pos:
                t.tag_add("wrong_space" if s.text[i] == " " else "wrong", f"1.{i}", f"1.{i + 1}")
        if not s.done:
            t.tag_add("cursor_wrong" if s.pos in s.wrong_at else "cursor", f"1.{s.pos}", f"1.{s.pos + 1}")
            t.see(f"1.{s.pos}")
        t.config(state="disabled")

    def _show_stats(self):
        s = self.session
        now = time.monotonic()
        if s.pos == 0 and s.errors == 0 and self.done_lines:
            cpm, acc = self.done_lines[-1]       # новий рядок ще не почато — не нулі, а попередній
            line = f"Останній рядок: {cpm:.0f} зн/хв · {acc:.0f}%"
        else:
            line = f"Швидкість: {s.cpm(now):.0f} зн/хв · Точність: {s.accuracy():.0f}%"
        if self.done_lines:
            cpm = sum(c for c, _ in self.done_lines) / len(self.done_lines)
            acc = sum(a for _, a in self.done_lines) / len(self.done_lines)
            line += f"\nСесія ({len(self.done_lines)} ряд.): {cpm:.0f} зн/хв · {acc:.0f}%"
        self.stats_label.config(text=line)

    # ------------------------------------------------------------------
    def _on_escape(self, _event=None):
        """Esc — той самий рядок / цитата / уривок з початку (↻); фокус — назад на друк."""
        self._go(0)
        self.win.focus_set()
        return "break"

    def _on_key(self, event):
        if event.keysym in ("Escape", "Tab", "ISO_Left_Tab"):
            return None                  # Tab / Shift+Tab — штатний перехід між кнопками
        if self.translate:
            ch = trainer.fit(self.translator.translate(event.keycode, event.char, event.state),
                             self.caps.get() and self.mode in TEXT_MODES)
        else:
            ch = trainer.fit(trainer.as_is(event.char), self.caps.get() and self.mode in TEXT_MODES)
        if ch is None:
            return "break"
        if self.win.focus_get() is not self.win:
            self.win.focus_set()         # почав друкувати — рамка фокусу з кнопки зникає
        s = self.session
        just_done, self._just_done = self._just_done, False
        if just_done and ch == " " and s.pos == 0 and s.errors == 0 and not s.text.startswith(" "):
            return "break"               # пробіл «за інерцією» після останнього слова рядка
        s.type(ch, time.monotonic())
        if s.done:
            self._just_done = True
            line = (s.cpm(time.monotonic()), s.accuracy())
            self.done_lines.append(line)
            self.last_curve = trainer.speed_curve(s.text, s.stamps)
            self.history = trainer.append_history(
                self.geometry_name, trainer.history_record(line[0], line[1], self.mode, len(s.text),
                                                           curve=self.last_curve))
            if self.charts_window is not None:
                self.charts_window.refresh()
            if self.mode not in TEXT_MODES:          # цитата / свій текст — усі літери, рівень не міряє
                self.level_lines.append(line)
            if self.mode not in TEXT_MODES and self.auto_level and self.level < self.levels - 1 and trainer.should_level_up(self.level_lines):
                level = self.level + 1
                self.scale.set(level)                # може сам викликати _on_level
                self.win.update_idletasks()
                self._on_level(level)                # повторний виклик з тим самим рівнем — no-op
                self.toasts.show(f"Рівень вище: нова літера «{self.allowed[-1]}»"
                                 if self.focus else "Рівень вище")
                return "break"
            self._go(+1)
            return "break"
        self._paint_board()
        self._render()
        self._show_stats()
        return "break"

    def _center(self, root):
        self.win.update_idletasks()
        top = root.winfo_toplevel()
        y = top.winfo_rooty() + max(0, (top.winfo_height() - self.win.winfo_reqheight()) // 3)
        place_over(self.win, top, y=y)

    def close(self):
        self._merge_session()
        try:
            self.win.grab_release()
        except tk.TclError:
            pass
        self.win.destroy()


def _finger(name: str):
    """'L_index' -> Finger.INDEX (кольори пальців з теми)."""
    from core.models import Finger
    part = name.split("_", 1)[-1].upper()
    return getattr(Finger, part, None)
