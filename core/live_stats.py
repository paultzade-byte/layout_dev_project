"""Жива статистика друку — лише в пам'яті, поки апка відкрита (uiux/live_widget.py).

Нічого не пише на диск і нікуди не шле. На вхід — події клавіш (код evdev,
натиснуто/відпущено, час) і функція char_of(code, level) → символ або None,
яка знає поточну розкладку (core/live_keys.py). Тут — чиста логіка, без ОС:
її перевіряють тести з вигаданою розкладкою.

Що рахуємо:
  • символи — кількість, частка, середній інтервал до символу (мс);
  • слова — лише рахуємо, примітивно: слово = символи між пробілами (Enter, Tab).
    Текст слів НЕ зберігається й ніде не показується — серед них можуть бути паролі.
    Від слова лишаються тільки числа: його довжина й час;
  • швидкість зн/хв — «зараз» (останні RECENT символів) і за сесію;
    паузи довші за PAUSE_S не рахуються як час друку;
  • ⌫ — скільки разів, частка від надрукованих символів.

Літери рахуються малими (Ф і ф — одна літера). Поки затиснуто Ctrl, лівий Alt
чи Super — це скорочення, а не друк: символ не рахуємо, слово обриваємо.
Автоповтор (затиснута клавіша) не рахується.
"""

from collections import Counter, deque

PAUSE_S = 1.5        # довша пауза — перерва, не час друку
RECENT = 40          # «зараз» — по стількох останніх символах
WORD_MAX = 40        # довше «слово» — не слово (затиснута клавіша, сміття), не рахуємо

# коди evdev (linux/input-event-codes.h)
KEY_BACKSPACE, KEY_ENTER, KEY_KPENTER, KEY_SPACE, KEY_TAB = 14, 28, 96, 57, 15
SHIFTS = {42, 54}                  # LEFTSHIFT, RIGHTSHIFT
ALTGR = {100}                      # RIGHTALT — третій рівень (lv3:ralt_switch)
CHORD = {29, 97, 56, 125, 126}     # CTRL L/R, LEFTALT, META L/R — скорочення
MODIFIERS = SHIFTS | ALTGR | CHORD | {58}   # + CAPSLOCK
# клавіші, після яких курсор деінде — поточне слово обриваємо, не рахуючи
BREAKERS = {1, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111}  # Esc, Home, ↑, PgUp, ←, →, End, ↓, PgDn, Ins, Del


class LiveStats:
    def __init__(self, char_of):
        self.char_of = char_of
        self.held: set[int] = set()
        self.reset()

    def reset(self):
        """Забути все (кнопка ↺ і вихід)."""
        self.chars = Counter()                 # символ → скільки
        self.char_time = Counter()             # символ → сума інтервалів, с
        self.char_timed = Counter()            # символ → скільки інтервалів у сумі
        self.words = 0                         # скільки слів (лише число)
        self.word_chars = 0                    # сума довжин слів
        self.word_time = 0.0                   # сума інтервалів усередині слів без виправлень
        self.word_timed = 0                    # скільки інтервалів у word_time
        self.typed = 0                         # усі надруковані символи, з пробілами
        self.backspaces = 0
        self.active_s = 0.0                    # час друку без пауз
        self.live_typed = 0                    # символів, чий інтервал увійшов у active_s
        self.recent: deque = deque(maxlen=RECENT)   # (інтервал) останніх символів
        self.last_t = None
        self._word_len = 0                     # поточне слово — лише довжина, без символів
        self._word_t = 0.0
        self._word_n = 0
        self._word_clean = True                # без ⌫ усередині

    # ---- події -------------------------------------------------------------
    def key(self, code: int, value: int, t: float):
        """value: 1 — натиснуто, 0 — відпущено, 2 — автоповтор (ігноруємо)."""
        if value == 0:
            self.held.discard(code)
            return
        if value != 1:
            return
        if code in MODIFIERS:
            self.held.add(code)
            return
        if self.held & CHORD:
            self._break_word()
            return
        gap = None if self.last_t is None else t - self.last_t
        self.last_t = t
        live = gap is not None and gap <= PAUSE_S
        if code == KEY_BACKSPACE:
            self.backspaces += 1
            if self._word_len:
                self._word_len -= 1
                self._word_clean = False
            return
        if code in (KEY_SPACE, KEY_ENTER, KEY_KPENTER, KEY_TAB):
            self._count_typed(gap, live)
            self._end_word()
            return
        if code in BREAKERS:
            self._break_word()
            return
        level = (1 if self.held & SHIFTS else 0) + (2 if self.held & ALTGR else 0)
        ch = self.char_of(code, level)
        if not ch or not ch.isprintable():
            return
        ch = ch.lower()
        self._count_typed(gap, live)
        self.chars[ch] += 1
        if live:
            self.char_time[ch] += gap
            self.char_timed[ch] += 1
        if live and self._word_len:
            self._word_t += gap
            self._word_n += 1
        self._word_len += 1
        if self._word_len > WORD_MAX:
            self._break_word()

    def _count_typed(self, gap, live):
        self.typed += 1
        if live:
            self.active_s += gap
            self.live_typed += 1
            self.recent.append(gap)

    def _end_word(self):
        if 0 < self._word_len <= WORD_MAX:
            self.words += 1
            self.word_chars += self._word_len
            if self._word_clean and self._word_n:
                self.word_time += self._word_t
                self.word_timed += self._word_n
        self._break_word()

    def _break_word(self):
        self._word_len, self._word_t, self._word_n, self._word_clean = 0, 0.0, 0, True

    # ---- що показати -------------------------------------------------------
    def cpm_now(self) -> float:
        s = sum(self.recent)
        return len(self.recent) / s * 60 if s > 0 else 0.0

    def cpm_session(self) -> float:
        return self.live_typed / self.active_s * 60 if self.active_s > 0 else 0.0

    def top_chars(self, n: int):
        """[(символ, скільки, частка 0..1, мс або None)] — найчастіші, без пробілу."""
        total = sum(self.chars.values())
        out = []
        for ch, c in self.chars.most_common(n):
            k = self.char_timed[ch]
            out.append((ch, c, c / total, self.char_time[ch] / k * 1000 if k else None))
        return out

    def wpm_session(self) -> float:
        """Слів за хвилину друку (паузи не рахуються)."""
        return self.words / self.active_s * 60 if self.active_s > 0 else 0.0

    def mean_word_len(self) -> float:
        return self.word_chars / self.words if self.words else 0.0

    def cpm_in_words(self) -> float:
        """Швидкість усередині слів без виправлень (без пробілів між ними)."""
        return self.word_timed / self.word_time * 60 if self.word_time > 0 else 0.0

    def correction_share(self) -> float:
        return self.backspaces / self.typed if self.typed else 0.0
