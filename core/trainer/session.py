"""Сесія одного рядка: набрані символи, помилки, швидкість (зн/хв) без пауз, точність."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field


MIN_ELAPSED_S = 1.0      # раніше швидкість не показуємо (з двох натискань — сміття)


PAUSE_S = 3.0            # довша пауза між натисканнями — не рахуємо в час літери


# ----------------------------------------------------------------------
# Сесія: поточний рядок, помилки, швидкість
# ----------------------------------------------------------------------
@dataclass
class Session:
    text: str
    pos: int = 0
    errors: int = 0
    wrong_at: set = field(default_factory=set)     # позиції з помилкою (червоні)
    misses: Counter = field(default_factory=Counter)  # літера -> скільки разів не та
    hits: Counter = field(default_factory=Counter)    # літера -> набрано правильно з першого разу
    time_ms: Counter = field(default_factory=Counter)  # літера -> сума часу до неї (мс)
    timed: Counter = field(default_factory=Counter)    # ... скільки натискань у цій сумі
    started: float | None = None
    finished: float | None = None
    last_ok: float | None = None
    stamps: list = field(default_factory=list)   # час кожного правильного натискання (len == pos)

    @property
    def done(self) -> bool:
        return self.pos >= len(self.text)

    def type(self, ch: str, now: float) -> bool:
        """Натиснута літера ch. True — правильна (курсор далі). Неправильна —
        курсор стоїть, позиція позначається помилкою (як у keybr)."""
        if self.done:
            return False
        if self.started is None:
            self.started = now
        if ch == self.text[self.pos]:
            if ch != " ":
                key = ch.lower()
                if self.pos not in self.wrong_at:
                    self.hits[key] += 1
                # час від попередньої правильної літери; після помилки чи паузи — не рахуємо
                if (self.last_ok is not None and self.pos not in self.wrong_at
                        and now - self.last_ok <= PAUSE_S):
                    self.time_ms[key] += 1000.0 * (now - self.last_ok)
                    self.timed[key] += 1
            self.last_ok = now
            self.stamps.append(now)
            self.pos += 1
            if self.done:
                self.finished = now
            return True
        self.errors += 1
        if self.pos not in self.wrong_at and self.text[self.pos] != " ":
            self.misses[self.text[self.pos].lower()] += 1       # одна позиція — одна помилка в статистиці
        self.wrong_at.add(self.pos)
        return False

    def cpm(self, now: float) -> float:
        """Знаків за хвилину (правильно набраних)."""
        if self.started is None or self.pos < 2:
            return 0.0
        elapsed = (self.finished or now) - self.started
        return 60.0 * (self.pos - 1) / elapsed if elapsed >= MIN_ELAPSED_S else 0.0

    def wpm(self, now: float) -> float:
        """Слів за хвилину: зн/хв × (слів у рядку / знаків у рядку) — середня довжина слова
        саме цього тексту з пробілом; для дописаного рядка ≈ слів / хвилин."""
        words = len(self.text.split())
        return self.cpm(now) * words / len(self.text) if words else 0.0

    def accuracy(self) -> float:
        total = self.pos + self.errors
        return 100.0 * self.pos / total if total else 100.0
