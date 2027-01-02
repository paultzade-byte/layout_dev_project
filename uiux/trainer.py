"""Вікно «Тренування»: модальне, поверх головного, з розкладкою з дошки.

    TrainerWindow(root, keys, geometry, geometry_name, statistic, hard_ngrams)

Логіка (тексти, рівні, перекладач, статистика) — core/trainer.py. Режими «Слова» і
«Поєднання» (hard_ngrams — найдорожчі для розкладки бі/триграми з engine головного
вікна) і «Класика» (цитата цілком; автор і твір — у підказці над текстом).
Налаштування (переклад, режим, «Сам підвищуй», рівень на кожну геометрію) — settings.json;
статистика по літерах — trainer_stats.json поруч.

Тут — побудова вікна (__init__, _build) і закриття; решта — mixin-и з uiux/trainer_parts/:
    view.py          розміри тексту й схеми, рамка під найдовший рядок, малювання
    sources.py       режими і наступний рядок (цитати, «Свій текст», «10 сл.»)
    stats.py         статистика по літерах, рівень, «Сам підвищуй»
    typing_input.py  натискання, перекладач, Esc
    fading.py        «Затінення»: схема зникає з рівнем чи по літерах
    consts.py        константи й помічники (_button — і для інших вікон)
"""

from __future__ import annotations

import random
import tkinter as tk

from config import settings
from config.main_config import geometry_config
from core import features, layout_codec as codec, trainer
from uiux import quote_search, tooltip
from uiux.about import info_button
from uiux.phone import open_phone
from uiux.trainer_charts import open_charts
from uiux.toast import Toasts
from uiux.theme import ACCENT, BG, DROP_BLOCKED, FONT, PANEL, TEXT, TEXT_DIM, px, ACCENT_TEXT, BLOCKED_TEXT
from uiux import keynav
from core.trainer import layer_hold
# частини тренажера — uiux/trainer_parts/
from uiux.trainer_parts.consts import (
    CORNE, BOARD_SCALE, BOARD_SCALES, CAPS_MODES, HAND_TITLES, MODES, STUDENT_TIP, TEXT_MODES, TEXT_PAD_X, TEXT_PAD_Y,
    TEXT_SIZE,
    TEXT_SPACING, _saved_dict, _saved_int,
)
from uiux.trainer_parts.fading import FadingMixin
from uiux.trainer_parts.sources import SourcesMixin
from uiux.trainer_parts.stats import StatsMixin
from uiux.trainer_parts.typing_input import InputMixin
from uiux.trainer_parts.view import ViewMixin
# імена, які беруть з uiux.trainer інші вікна (_button) і тести (TEXT_SIZES)
from uiux.trainer_parts.consts import TEXT_SIZES, _button  # noqa: F401


class TrainerWindow(FadingMixin, ViewMixin, SourcesMixin, StatsMixin, InputMixin):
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
        # Corne: перекладати з шару CYR, що зараз на клавіатурі (_toggle_translate читає його).
        # Dactyl (same_ids_as Corne) — так само: друкуєш на Corne, літери — з розкладки Dactyl на дошці
        self.corne = geometry_name == CORNE or geometry.get("same_ids_as") == CORNE
        self.corne_geometry = geometry_config(CORNE) if self.corne else None
        installed = trainer.load_corne_keyboard() if self.corne else {}
        self.corne_tr = (trainer.CharTranslator(installed, self.chars, geometry, self.corne_geometry)
                         if installed else None)
        self._corne_reading = False
        self.can_translate = trainer.can_translate(geometry) or self.corne
        if self.corne:
            self.translate = bool(self.corne_tr) and saved.get("trainer_translate_corne", False) is True
        else:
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
        drill = saved.get("trainer_drill_letters")    # «Літери…»: вибрані літери (рядок)
        self.drill = [c for c in dict.fromkeys(drill) if c in trainer.DRILL_CHARS and c in self.order] \
            if isinstance(drill, str) else []
        if self.mode == "letters" and not self.drill:
            self.mode = "words"
        self.marked: set[str] = set()     # літери з рамкою на схемі (нова літера / вибрані в «Літерах»)
        size = saved.get("trainer_text_size", TEXT_SIZE)
        self.text_size = size if size in TEXT_SIZES else TEXT_SIZE
        scale = saved.get("trainer_board_scale", BOARD_SCALE)
        self.board_scale = scale if scale in BOARD_SCALES else BOARD_SCALE
        # бажані розміри (кнопки «− +», settings); board_scale / text_size — фактичні: менші,
        # якщо з бажаними вікно не влазить в екран (Dactyl, масштаб Windows 200%), див. _fit_screen
        self.board_want, self.text_want = self.board_scale, self.text_size
        self._fit_ctx = None
        self.done_lines = []        # (cpm, accuracy, wpm) завершених рядків цієї сесії
        self.level_lines = []       # ... лише на поточному рівні (для «Сам підвищуй»)
        self._just_done = False     # рядок щойно завершено: перший зайвий пробіл у новому — не помилка
        self.stats = trainer.load_stats(geometry_name)          # лише натискання на цьому комп'ютері
        self.imported = trainer.load_imported(geometry_name)    # ... і з телефона (вікно «Телефон»)
        self.phone_window = None
        self.charts_window = None   # «Графіки» (uiux/trainer_charts.py), немодальне
        self.history = trainer.load_history(geometry_name)   # дописані рядки між запусками
        self.last_curve = []        # швидкість по словах останнього дописаного рядка
        self._init_fading(saved, statistic.get("unigrams", {}))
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
        # однією рукою: клавіша шару (пробіл, ⌫, Caps…) — утримання; core/trainer/layer_hold.py
        self.layer_hold = layer_hold.LayerHold(layer_hold.hold_keysyms(geometry))
        self.shift_layers = layer_hold.shift_layers(geometry)   # шар, чия клавіша шле й Shift
        self._hold_shift_at = None         # коли натиснули клавішу шару hold_shift
        self._shifts = {}                  # keycode Shift -> [час натискання, чи це Shift клавіші шару]
        self._hold_codes = {}              # keycode -> keysym натиснутої клавіші шару
        self._hold_release_pending = {}    # keysym -> after id: відпускання, що може бути автоповтором
        self._keyboard_grabbed = False     # Alt тримає шар: клавіатура лише тренажеру (_grab_keyboard)
        self.char_layer = layer_hold.char_layers(self.chars, geometry)   # літера -> шар (підсвітка)
        self.layer_holder = {int(l): pid for l, pid in (geometry.get("layer_keys") or {}).items()}
        self.win.bind("<KeyRelease>", self._on_key_release)
        unseen = layer_hold.unseen_layers(geometry)
        if unseen:
            self.toasts.show(f"Шар {', '.join(str(l + 1) for l in unseen)} тримає клавіша, якої тренажер не бачить "
                             "(шар прошивки). Перетягни мітку шару в оптимізаторі на клавішу-модифікатор.")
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
        if features.enabled("calibration"):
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
                    f"{trainer.LEVEL_UP_ACCURACY:.0f}%, не повільніше {trainer.LEVEL_UP_WPM:.0f} сл/хв і рівною швидкістю (розкид до "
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
                                      "Вимкнено — усе малими, Shift не потрібен.\n"
                                      "У «Словах» — деякі слова (кожне ~7-ме) з великої літери.",
                                      modes=CAPS_MODES, where="«Класики», «Свого тексту» і «Слів»")
        self.check_punct = self._check(opts, "Розділові", self.punct, "trainer_punct",
                                       "«Класика» з розділовими: , . ! ? : ; - \" ( ). Тире стає -, "
                                       "лапки — \", три крапки — ... Вимкнено — без розділових.\n"
                                       "У «Словах» — ще ! ? : ; - \" ( ) між словами; кома й крапка "
                                       "з'являються самі, коли повзунок дійде до їхніх клавіш.",
                                       modes=TEXT_MODES + ("words",),
                                       where="«Класики», «Свого тексту» і «Слів»")
        if features.enabled("fading"):
            self._build_fading(opts)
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
        tooltip.add(self.stats_label, "Швидкість — правильних знаків за хвилину (зн/хв) і слів за хвилину "
                                      "(сл/хв = зн/хв × слів / знаків рядка). Точність — "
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

    def close(self):
        self._merge_session()
        try:
            self.win.grab_release()
        except tk.TclError:
            pass
        self.win.destroy()


