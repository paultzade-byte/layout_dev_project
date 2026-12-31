"""Підказки при наведенні й теплова карта клавіш («мануал мало хто читає»)."""

import time
from core import features, heat, personal
from core.models import Finger, Hand
from uiux import layer_view, tooltip
from uiux.about import INFO_TIP
from uiux.app_parts.keys import _extra_char, style_key
from uiux.theme import ACCENT, ACCENT_TEXT, BUTTON, BUTTON_HOVER, TEXT
from uiux.widgets import RoundButton


# підказка перемикача «Клавіатура ▾» — про поточну клавіатуру
GEOMETRY_TIPS = {
    "generic_105_alpha": "Звичайна клавіатура ANSI (рядами сходинками, як на ноутбуці чи ПК).",
    "generic_105_iso": "Звичайна клавіатура ISO (європейська): 102-га клавіша між лівим Shift і Я, "
                       "\\ у домашньому ряду.",
    "corne_42": "Розділена клавіатура Corne (42 клавіші).",
    "dactyl": "Розділена клавіатура Dactyl (68 клавіш): літери як на Corne, ряд цифр і нижній ряд поки порожні.",
}


class TipsMixin:
    """Підказки кнопок, повзунків і клавіш; «Частота» / «Незручність» — теплова карта поверх дошки."""

    def _add_tooltips(self):
        """Підказки до кнопок верхнього ряду, панелі повзунків і нижнього ряду."""
        p = self.button_panel
        tips = {
            self.mode_label: "Для якої клавіатури шукати розкладку: у кожної свої клавіші, "
                             "штрафи й збережені файли.",
            self.button_mode: lambda: GEOMETRY_TIPS.get(self.geometry_name, ""),   # про поточну клавіатуру
            self.button_hands: ("Друк однією рукою: розкладка під одну руку, решта літер — на шарі."
                                if features.enabled("hand_select")
                                else features.coming_soon("Друк однією рукою") + "."),
            self.button_about: INFO_TIP + ".",
            self.button_files: "Файли: відкрити / зберегти розкладку, картинка (Скрін), експорт у систему.",
            self.button_unfreeze: "Розморозити всі клавіші (заморожені правою кнопкою): "
                                  "пошук знову зможе їх переставляти.",
            self.button_ycuken: "Поставити на дошку ЙЦУКЕН або іншу готову українську розкладку. "
                                "Спершу спитає, чи зберегти поточну.",
            self.button_compare: ("Сильні й слабкі сторони розкладки на дошці поруч з ЙЦУКЕН та іншими "
                                  "українськими розкладками."),
            self.button_default: "Повернути вбудовану рекомендовану розкладку. "
                                 "Спершу спитає, чи зберегти поточну.\n"
                                 "Програма стартує з останнього збереженого тобою файлу, "
                                 "а вбудована лишається тут.",
            self.status_label: "Штраф — наскільки незручно друкувати українські тексти "
                               "цією розкладкою. Менше — краще.\n"
                               "Клавіші на дошці можна перетягувати мишкою; "
                               "права кнопка — заморозити клавішу на місці.",
            self.button_knobs: "Повзунки: що для тебе важливіше — домашній ряд, мізинці, перекати…\n"
                               "Повзунки лише перераховують штраф; щоб розкладка змінилась — Start.",
            self.button_preset: "Готові набори повзунків. Свій набір можна зберегти під назвою, "
                                "а непотрібний — прибрати: «Видалити пресет» у цьому ж меню.",
            self.button_cpu: "Скільки процесора бере пошук (Start): частка одного ядра. "
                             "Менше — комп'ютер тихіший і не гріється, але пошук повільніший.\n"
                             "Можна міняти й під час пошуку. Запам'ятовується.",
            self.button_stats: lambda: (
                "Статистика текстів, за якою рахується штраф: які літери й пари літер "
                "трапляються найчастіше.\nВбудована — великий корпус UberText. Свою можна "
                "порахувати програмою «Статистика текстів» (ukr-stats) з власних текстів — "
                "файли з'являються тут у меню.\n"
                f"Зараз: {self._stats_title(full=True)}"),
            self.button_knobs_reset: "Усі повзунки посередині, близькість до ЙЦУКЕН вимкнена.",
            p.button_start: "Start — шукати кращу розкладку, починаючи з тієї, що на дошці. "
                            "Ще раз — зупинити.\nЗаморожені клавіші (права кнопка миші) "
                            "лишаються на місці.",
            p.button_reheat: "Під час пошуку: «струснути» оптимізатор, якщо він застряг. "
                             "Найкраще знайдене не губиться.",
            self.heat_buttons["freq"]: lambda: self._heat_tip(
                "freq", "Теплова мапа частоти: що світліша клавіша, то частіше її натискають; "
                        "на клавіші — % натискань."),
            self.heat_buttons["pain"]: lambda: self._heat_tip(
                "pain", "Теплова мапа незручності: що світліша клавіша, то більше штрафу набігає "
                        "через неї (стрибки одним пальцем, ножиці, мізинці…); на клавіші — % штрафу."),
            p.button_open: "Відкрити збережену розкладку (.json).",
            p.button_save: "Зберегти розкладку в той самий файл (вперше — спитає куди).\n"
                           "Наступного запуску програма стартує з цього файлу.",
            p.button_save_as: "Зберегти розкладку в новий файл.\n"
                              "Наступного запуску програма стартує з нього.",
            p.button_screenshot: "Зберегти картинку розкладки (.png).",
            p.button_train: "Тренажер друку на розкладці, що зараз на дошці: слова з української "
                            "класики, складність — скільки літер відкрито. На звичайній клавіатурі "
                            "можна вчитись, не встановлюючи розкладку в систему.",
            p.button_export: "Файли, щоб встановити розкладку в систему: Windows (.klc для MSKLC), "
                             "Linux (xkb), macOS (.keylayout) і README, як встановити.",
            p.button_kb_write: "Записати літери з дошки на клавіатуру Corne (шар CYR).",
            p.button_kb_read: "Прочитати розкладку з клавіатури Corne на дошку.",
            self.button_refresh_layers: "Перечитати шари з клавіатури.",
            self.button_reset_layer: "Відкинути незаписані зміни цього шару.",
        }
        for name, b in self.tabs.items():
            if name == "Редактор":
                tips[b] = ("Редактор розкладки: тут літери переставляються (мишкою або Start), "
                           "тут рахується штраф.")
            else:
                how = ("лише перегляд — кирилиця редагується в «Редакторі»" if name in layer_view.READ_ONLY
                       else "клавіші можна переставляти мишкою, Shift — разом з утриманням, "
                            "права кнопка — скасувати; «На клаву» — записати")
                tips[b] = f"Шар {name} клавіатури Corne: {layer_view.lh.ABOUT.get(name, '')}\n({how})"
        for widget, text in tips.items():
            if isinstance(widget, RoundButton):
                tooltip.add(widget, lambda w=widget, t=text: self._button_tip(w, t() if callable(t) else t))
            elif widget is not None:
                tooltip.add(widget, text)

    # ------------------------------------------------------------------
    # Теплові мапи (core/heat.py): затиснути — поки тримаєш; клік — лишити
    # ------------------------------------------------------------------
    HEAT_CLICK_S = 0.35  # коротше — клік (перемикач), довше — «подивитись і відпустити»

    def _heat_values(self, kind: str) -> dict:
        if kind == "freq":
            return heat.frequency(self.layout.keys, self.statistic)
        return heat.discomfort(self.engine, self.layout.keys)

    def _show_heat(self, kind):
        """Дошка в кольорах мапи kind (None — кольори пальців)."""
        self.heat_shown = kind
        cells = heat.cells(self._heat_values(kind), kind) if kind else None
        for slot in self.slots:
            widget = slot.current_key
            if widget is not None:
                widget.heat_map = cells
                style_key(widget)
        if hasattr(self, "board_legend"):
            self._sync_board_caption()
        for k, b in self.heat_buttons.items():
            on = k == self.heat_latched
            b.config(bg=ACCENT if on else BUTTON, fg=ACCENT_TEXT if on else TEXT,
                     activebackground=ACCENT if on else BUTTON_HOVER)

    def _heat_press(self, kind):
        if self.heat_buttons[kind].cget("state") == "disabled":
            return
        self._heat_pressed = (kind, time.monotonic())
        self._show_heat(kind)

    def _heat_release(self, kind):
        pressed = getattr(self, "_heat_pressed", None)
        self._heat_pressed = None
        if pressed is None or pressed[0] != kind:
            return
        if time.monotonic() - pressed[1] < self.HEAT_CLICK_S:   # клік — перемикач
            self.heat_latched = None if self.heat_latched == kind else kind
        self._show_heat(self.heat_latched)

    def _heat_tip(self, kind: str, text: str) -> str:
        text += ("\nЗатисни — мапа, поки тримаєш (ліва чи права кнопка миші); "
                 "клік — лишити увімкненою, ще клік — вимкнути. «Скрін» збереже те, що на дошці.")
        if self.heat_buttons[kind].cget("state") != "disabled":
            values = self._heat_values(kind)
            text += "\n\n" + heat.loads_text(self.layout.keys, values)
        return text

    def _button_tip(self, button, text: str) -> str:
        """Підказка кнопки; недоступна — ще й чому."""
        if button.cget("state") != "disabled":
            return text
        if self.processor.is_running:
            why = "іде пошук — спершу Stop"
        elif self.current_tab != "Редактор" and button not in self.tabs.values():
            why = "лише у вкладці «Редактор»"
        elif button is self.button_reset_layer:
            why = "у цьому шарі нема незаписаних змін (або шар лише для перегляду)"
        else:
            why = "не в цьому стані"
        return f"{text}\nЗараз недоступно: {why}."

    def _key_tip(self, widget) -> str:
        """Підказка клавіші на дошці: що це за клавіша і що з нею можна зробити."""
        if self._altgr_draggable(widget) and self._altgr_under_pointer(widget):
            return self._altgr_tip(widget)      # курсор на AltGr-символі в куті
        key = widget.key
        holds = getattr(widget, "layer_holds", {})
        label = widget.labels.get(key.char)
        if label is not None or key.position_id in getattr(widget, "mod_ids", ()):
            position = self.positions_by_id.get(key.position_id, {})
            name = self._mod_title(position).strip("«»") if position else (label or "Пробіл")
            name = name[:1].upper() + name[1:]
            if key.position_id in holds:
                layer = holds[key.position_id]
                text = (f"{name} — тримає шар {layer + 1}: утримуй її й тисни клавішу — буде літера "
                        f"з шару {layer + 1}.")
                if key.finger != Finger.THUMB:
                    text += " Цей палець тримає шар, тож його клавіш на шарі нема."
                if position.get("types_space"):
                    text += " Тап (натиснути й відпустити без іншої клавіші) — пробіл, як і раніше."
                if not position.get("keysym"):
                    text += (" Тренажер цю клавішу не бачить (її утримання — шар прошивки), тож літери "
                             "цього шару в ньому не надрукувати.")
                return text + ("\nТягни її на іншу службову клавішу (пробіл, великий палець, Caps, Tab, "
                               "Shift…) — шар триматиме вона; літери з клавіш зайнятого пальця переїдуть.")
            if self.hand_off and getattr(widget, "can_hold", False) and holds:
                return (f"{name} — службова клавіша. Сюди можна перетягнути клавішу шару "
                        "(мітку «шар N»), і шар триматиме ця.")
            if self._is_altgr_key(widget):
                return f"{name}. Клацни — вибрати бік: правий AltGr чи лівий Alt."
            return f"{name} — службова клавіша, стоїть на своєму місці."
        holder = {layer: pid for pid, layer in holds.items()}.get(key.layer)
        layer_note = (f"\nШар {key.layer + 1}: та сама клавіша, що й на основному шарі, з утриманою клавішею "
                      f"шару ({self._mod_title(self.positions_by_id[holder]) if holder in self.positions_by_id else 'великий палець'})."
                      if key.layer else "")
        if personal.is_filler(key.char):
            return ("Вільне місце на шарі: сюди можна перетягнути літеру"
                    + (" або клацнути (+) і вписати символ." if self._altgr_layer_spot(widget) else ".") + layer_note)
        if not key.char.strip():
            return "Порожня клавіша — літер тут нема."
        finger = {Finger.PINKY: "мізинець", Finger.RING: "безіменний", Finger.MIDDLE: "середній",
                  Finger.INDEX: "вказівний", Finger.THUMB: "великий"}[key.finger]
        hand = "лівий" if key.hand == Hand.LEFT else "правий"
        text = f"«{key.char}» — {hand} {finger}."
        extra = _extra_char(widget, key)
        if extra and key.char in widget.altgr:
            text += f" З AltGr — «{extra}» (мітку в куті можна перетягнути на іншу літеру, клацнути — змінити)."
        elif extra:
            text += f" Через шар символів (CYR_S, правий внутрішній тхамб) — «{extra}»."
        elif self._altgr_editable(widget):
            text += " Клацни в правому верхньому куті (+) — додати символ на AltGr."
        elif self._altgr_layer_spot(widget):
            text += " Доданий символ: клацни — змінити або прибрати."
        text += layer_note
        if key.position_id in widget.homing_ids:
            text += "\nРиска — як пухирець на F/J справжньої клавіатури: тут лежить вказівний."
        if self.processor.is_running:
            return text + "\nІде пошук — дошка заблокована, спершу Stop."
        if widget.is_frozen:
            return text + "\nЗаморожена: оптимізатор її не рухає. Права кнопка — розморозити."
        return text + ("\nПеретягни на іншу клавішу — поміняються місцями. "
                       "Права кнопка — заморозити на місці.")
