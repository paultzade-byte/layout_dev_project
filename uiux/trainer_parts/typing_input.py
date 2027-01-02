"""Натискання в тренажері: перекладач (друк на чужій розкладці ОС), перевірка символу, Esc."""

import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from config import settings
from core import trainer
from uiux import tooltip
from uiux.theme import BG, FONT, PANEL, TEXT, TEXT_DIM, px
from uiux.trainer_parts.consts import CAPS_MODES, NO_LEVEL_MODES, TEXT_MODES, _saved_dict


ZMK_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts" / "zmk"


class _Press:
    """Знімок натискання (Tk може перевикористати об'єкт події, а літера чекає рішення шару)."""
    __slots__ = ("keycode", "char", "state", "keysym")

    def __init__(self, event):
        self.keycode, self.char, self.state, self.keysym = event.keycode, event.char, event.state, event.keysym


ALT_KEYSYMS = ("Alt_L", "Meta_L", "Alt_R", "Meta_R")
SAME_REPORT = 0.05   # с: клавіша шару і її Shift приходять разом (Corne шле їх одним HID-звітом)


class InputMixin:
    """Клавіші: переклад фізичної клавіші в літеру дошки, перевірка, Esc — рядок спочатку."""

    # ------------------------------------------------------------------
    def _translate_tip(self):
        if self.corne:
            return ("Corne сама надсилає літери шару CYR зі своєї прошивки.\n"
                    "Перекладати: тренажер читає шар CYR з клавіатури (USB, вкладку zmk.studio закрити) "
                    "і бере літеру нової розкладки з тієї ж клавіші — можна вчити розкладку з дошки, "
                    "не записуючи її на клавіатуру. Без кабелю — останній прочитаний / записаний шар.\n"
                    "Dactyl: друкуй на Corne — літери беруться з розкладки Dactyl (ті самі клавіші).\n"
                    "Як є: розкладку з дошки вже записано («На клаву») — літери такі, як надсилає Corne.")
        if not self.can_translate:
            return ("Ця клавіатура сама надсилає літери з прошивки — друкуй як є. Перекладач фізичних "
                    "клавіш є для звичайної клавіатури.")
        return ("Перекладати: у системі стоїть звичайна розкладка (ЙЦУКЕН чи англійська), а тренажер "
                "бере літеру з цієї розкладки за фізичною клавішею — можна вчитись, не встановлюючи її. "
                "AltGr (будь-який Alt) — другий символ клавіші.\n"
                "Як є: розкладку вже встановлено в систему — літери беруться такі, як надсилає система.")

    def _update_translate_button(self):
        text = "Клавіші: перекладати" if self.translate else "Клавіші: як є"
        self.button_translate.config(text=text, state="normal" if self.can_translate else "disabled")

    def _toggle_translate(self):
        if self.corne:
            if self.translate:
                self._set_corne_translate(False)
            elif not self._corne_reading:
                self._read_corne()
            return
        self.translate = not self.translate
        settings.save(trainer_translate=self.translate)
        self._update_translate_button()

    def _set_corne_translate(self, on: bool):
        self.translate = on
        settings.save(trainer_translate_corne=on)
        self._update_translate_button()

    def _read_corne(self):
        """Шар CYR з Corne (ZMK Studio, у фоні) -> перекладач; не вийшло — останній відомий шар."""
        self._corne_reading = True
        self.button_translate.config(text="Читаю Corne…", state="disabled")
        box = {}

        def work():
            try:
                if str(ZMK_SCRIPTS) not in sys.path:
                    sys.path.insert(0, str(ZMK_SCRIPTS))
                import keyboard_sync
                box["items"] = keyboard_sync.read_layout()
            except Exception as error:  # noqa: BLE001 — порт, протокол, немає pyserial / скриптів
                box["error"] = error

        thread = threading.Thread(target=work, daemon=True)
        thread.start()

        def wait():
            if thread.is_alive():
                self.win.after(100, wait)
            else:
                self._corne_read(box.get("items"), box.get("error"))
        self.win.after(100, wait)

    def _corne_read(self, items, error):
        self._corne_reading = False
        if not self.win.winfo_exists():
            return
        if items is not None:
            installed = trainer.save_corne_keyboard(items)
            note = ""
        else:
            installed = trainer.load_corne_keyboard()
            if not installed:
                self._update_translate_button()
                messagebox.showerror(
                    "Перекладати", "Не вдалося прочитати шар CYR з Corne, а збереженого ще немає.\n\n"
                    f"{type(error).__name__}: {error}\n\n"
                    "Підключи Corne кабелем (USB) і закрий вкладку zmk.studio, тоді натисни ще раз.",
                    parent=self.win)
                return
            note = "Corne не прочитано — беру останній відомий шар CYR.\n"
        self.corne_tr = trainer.CharTranslator(installed, self.chars, self.geometry, self.corne_geometry)
        self._set_corne_translate(True)
        same = ("На Corne вже ця розкладка — переклад нічого не змінить."
                if self.corne_tr.same else "Друкуй на Corne — літери беруться з розкладки на дошці.")
        self.toasts.show(note + same)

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

    # ------------------------------------------------------------------
    def _on_escape(self, _event=None):
        """Esc — той самий рядок / цитата / уривок з початку (↻); фокус — назад на друк."""
        self._go(0)
        self.win.focus_set()
        return "break"

    # ------------------------------------------------------------------
    # Клавіша шару (однією рукою): утримання — літери шару, тап пробілу — пробіл
    # ------------------------------------------------------------------
    def _holding_layers(self) -> bool:
        """Шари діють лише з перекладачем: у системі шарів нема, їх «робить» тренажер."""
        return bool(self.layer_hold.holds) and self.translate

    def _grab_keyboard(self):
        """Поки шар тримає Alt — клавіатура лише тренажеру (X11): інакше Alt+літера забирає віконний
        менеджер (XFCE: Alt+A — розгорнути вікно, Alt+X — сховати під інші) і літера не друкується."""
        if self._keyboard_grabbed or self.translator.windowing != "x11":
            return
        try:
            self.win.grab_set_global()
            self._keyboard_grabbed = True
        except tk.TclError:                  # клавіатуру вже захопив хтось інший — друкуємо без захоплення
            self.win.grab_set()

    def _ungrab_keyboard(self):
        """Alt відпустили: знову звичайне модальне вікно (Alt+Tab і решта скорочень діють)."""
        if not self._keyboard_grabbed:
            return
        self._keyboard_grabbed = False
        if self.win.grab_status() == "global":   # інакше grab уже в діалогу — не забирати
            self.win.grab_set()

    def _on_key_release(self, event):
        if not self._holding_layers():
            self._ungrab_keyboard()          # «як є» увімкнули, поки тримали Alt
            return None
        # клавіша шару могла прийти з іншою назвою при відпусканні (Corne: Alt+Shift — Alt_L
        # натиснули, Meta_L відпустили) — шукаємо за кодом клавіші, інакше шар «залипає»
        keysym = self._hold_codes.get(event.keycode, event.keysym)
        if self.layer_hold.is_hold(keysym):
            self._hold_codes.pop(event.keycode, None)
            event.keysym = keysym
            # X11 без «detectable autorepeat» шле відпускання + натискання на кожен автоповтор:
            # справжнє відпускання — якщо слідом не прийшло натискання тієї ж клавіші
            old = self._hold_release_pending.pop(event.keysym, None)
            if old is not None:
                self.win.after_cancel(old)
            self._hold_release_pending[event.keysym] = self.win.after(
                25, lambda k=event.keysym: self._finish_hold_release(k))
            return "break"
        self._shifts.pop(event.keycode, None)
        self._emit(self.layer_hold.release(event.keysym, event.keycode))
        return "break"

    def _finish_hold_release(self, keysym):
        """Клавішу шару справді відпустили: тап (пробіл) і літери, що чекали рішення."""
        if self._hold_release_pending.pop(keysym, None) is not None and self.win.winfo_exists():
            if keysym in ALT_KEYSYMS:
                self._ungrab_keyboard()
            self._emit(self.layer_hold.release(keysym, None))

    def _flush_hold_releases(self):
        for keysym, after_id in list(self._hold_release_pending.items()):
            self.win.after_cancel(after_id)
            self._finish_hold_release(keysym)

    def _emit(self, actions):
        for action in actions:
            if action[0] == "tap":
                self._type_char(action[1])
            else:
                _, event, layer = action
                self._type_char(self._char_for(event, layer))

    def _modifier_mask(self) -> int:
        """Біти state, що їх дають клавіші шару (Shift / Caps / AltGr тримають шар — не модифікують)."""
        mask = 0
        for keysym in self.layer_hold.holds:
            if keysym.startswith("Shift"):
                mask |= trainer.SHIFT_MASK
            elif keysym == "Caps_Lock":
                mask |= trainer.LOCK_MASK
            elif keysym in ("ISO_Level3_Shift", "Alt_R", "Alt_L", "Meta_L", "Meta_R"):
                # AltGr / лівий Alt як AltGr (однією рукою): тримає шар — біт Alt (X11 Mod1,
                # Windows Alt) у state не AltGr-рівень, інакше літера шару не друкується
                mask |= trainer.ALTGR_MASK.get(self.translator.windowing, 0)
        return mask

    def _note_shift(self, event):
        """Shift, що прийшов разом із клавішею шару hold_shift (Corne 37: Alt+RShift одним звітом,
        у будь-якому порядку), — її; інший натиснутий Shift — людини (велика літера шару)."""
        now = time.monotonic()
        is_shift = event.keysym.startswith("Shift")
        if is_shift and event.keycode not in self._shifts:
            self._shifts[event.keycode] = [now, False]
        holder = self.layer_hold.holds.get(event.keysym)
        if holder in self.shift_layers or (is_shift and self._hold_shift_at is not None
                                           and now - self._hold_shift_at < SAME_REPORT):
            if holder in self.shift_layers:
                self._hold_shift_at = now
            for code, shift in self._shifts.items():
                if now - shift[0] < SAME_REPORT:
                    shift[1] = True

    def _user_shift(self) -> bool:
        return any(not from_holder for _, from_holder in self._shifts.values())

    def _char_for(self, event, layer: int = 0):
        caps = self.caps.get() and self.mode in CAPS_MODES
        shift_held = layer in self.shift_layers     # Shift від клавіші шару, не від людини
        if self.translate and self.corne:
            if shift_held:
                char = event.char.upper() if self._user_shift() else event.char.lower()
            else:
                char = event.char
            return trainer.fit(self.corne_tr.translate(char, layer), caps)
        if self.translate:
            state = event.state & ~self._modifier_mask() if self.layer_hold.holds else event.state
            if shift_held and not self._user_shift():
                state &= ~trainer.SHIFT_MASK
            return trainer.fit(self.translator.translate(event.keycode, event.char, state, layer), caps)
        return trainer.fit(trainer.as_is(event.char), caps)

    def _on_key(self, event):
        if event.keysym in ("Escape", "Tab", "ISO_Left_Tab") and not (
                self._holding_layers() and self.layer_hold.is_hold(event.keysym)):
            return None                  # Tab / Shift+Tab — штатний перехід між кнопками
        if self._holding_layers():
            if event.keysym in self._hold_release_pending:     # автоповтор утриманої клавіші шару
                self.win.after_cancel(self._hold_release_pending.pop(event.keysym))
                return "break"
            self._flush_hold_releases()      # клавішу шару вже відпустили — спершу її тап
            if self.layer_hold.is_hold(event.keysym):
                self._hold_codes[event.keycode] = event.keysym
                if event.keysym in ALT_KEYSYMS:
                    self._grab_keyboard()
            self._note_shift(event)
            self._emit(self.layer_hold.press(event.keysym, event.keycode, _Press(event)))
            return "break"
        return self._type_char(self._char_for(event))

    def _type_char(self, ch):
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
            wpm = s.wpm(time.monotonic())
            self.done_lines.append((*line, wpm))
            self.last_curve = trainer.speed_curve(s.text, s.stamps)
            self.history = trainer.append_history(
                self.geometry_name, trainer.history_record(line[0], line[1], self.mode, len(s.text),
                                                           curve=self.last_curve, words=len(s.text.split())))
            if self.charts_window is not None:
                self.charts_window.refresh()
            self._fade_line_done(self.done_lines[-1])
            if self.mode not in NO_LEVEL_MODES:      # цитата / свій текст / літери — рівень не міряє
                self.level_lines.append((*line, wpm))
            if self.mode not in NO_LEVEL_MODES and self.auto_level and self.level < self.levels - 1 and trainer.should_level_up(self.level_lines):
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
