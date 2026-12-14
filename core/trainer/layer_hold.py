"""Клавіша шару в тренажері (однією рукою): утримуєш її — інші клавіші дають літери шару.

Без Tk: тренажер передає натискання / відпускання (keysym + ідентифікатор фізичної клавіші),
отримує, що надрукувати. Клавіша з тапом (пробіл, як Half-QWERTY): натиснув і відпустив
без інших клавіш — пробіл; утримав і натиснув клавішу — літера шару.

Хто швидко друкує, натискає наступну літеру ще до того, як відпустив пробіл між словами.
Тому, поки шар з тапом не вирішено, натиснута клавіша чекає (як balanced hold у ZMK):
- її відпустили раніше за клавішу шару — це утримання: літера шару;
- клавішу шару відпустили раніше — це був тап: пробіл, потім звичайна літера.
Клавіша без тапу (Caps, Tab, Shift…) — шар одразу.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Hashable


# Tk keysym службових клавіш, що можуть тримати шар (geometry.json "keysym") -> що дає тап.
# ⌫ тренажер не обробляє (помилки не стираються), тож тап ⌫ — нічого.
TAPS = {"space": " "}
# ті самі клавіші під іншими іменами: AltGr на Windows — Alt_R (з фантомним Control_L)
# Alt з Shift X11 називає Meta (Corne 37 шле Alt+RShift: натиснули Alt_L або Meta_L — як ляже порядок)
ALIASES = {"ISO_Level3_Shift": ("ISO_Level3_Shift", "Alt_R"),
           "Alt_L": ("Alt_L", "Meta_L"), "Alt_R": ("Alt_R", "Meta_R")}


def hold_keysyms(geometry: dict) -> dict[str, int]:
    """{keysym: шар} — клавіші, що тримають шари в геометрії (однією рукою); порожньо — шарів нема.
    Клавіша без keysym (порожній великий на Corne — ОС її не бачить) сюди не потрапляє."""
    by_id = {p["id"]: p for p in geometry.get("positions", [])}
    out: dict[str, int] = {}
    for layer, pid in (geometry.get("layer_keys") or {}).items():
        keysym = by_id.get(pid, {}).get("keysym")
        for name in ALIASES.get(keysym, (keysym,)) if keysym else ():
            out[name] = int(layer)
    return out


def shift_layers(geometry: dict) -> set[int]:
    """Шари, чия клавіша при утриманні шле ще й Shift ("hold_shift"): Shift тут — не регістр."""
    by_id = {p["id"]: p for p in geometry.get("positions", [])}
    return {int(layer) for layer, pid in (geometry.get("layer_keys") or {}).items()
            if by_id.get(pid, {}).get("hold_shift")}


def unseen_layers(geometry: dict) -> list[int]:
    """Шари, чию клавішу тренажер не бачить (без keysym): їхні літери не надрукувати."""
    by_id = {p["id"]: p for p in geometry.get("positions", [])}
    return sorted(int(layer) for layer, pid in (geometry.get("layer_keys") or {}).items()
                  if not by_id.get(pid, {}).get("keysym"))


@dataclass
class _Held:
    layer: int
    tap: str | None
    used: bool = False                      # уже дав літеру шару — тапу не буде
    pending: list = field(default_factory=list)   # [(клавіша, payload)] чекають рішення


class LayerHold:
    """Стан клавіш шару. press / release повертають, що надрукувати: список
    ("key", payload, шар) — перекласти payload на цьому шарі, або ("tap", символ)."""

    def __init__(self, holds: dict[str, int], taps: dict[str, str] | None = None):
        self.holds = dict(holds)
        self.taps = TAPS if taps is None else taps
        self.held: dict[str, _Held] = {}

    def is_hold(self, keysym: str) -> bool:
        return keysym in self.holds

    @property
    def layer(self) -> int:
        """Шар, який зараз тримають (найвищий з утриманих), 0 — жоден."""
        return max((h.layer for h in self.held.values()), default=0)

    def _top(self) -> _Held | None:
        return max(self.held.values(), key=lambda h: h.layer, default=None)

    def press(self, keysym: str, key: Hashable, payload: Any) -> list[tuple]:
        if keysym in self.holds:
            if keysym not in self.held:     # повтор утриманої клавіші (автоповтор) — нічого
                self.held[keysym] = _Held(self.holds[keysym], self.taps.get(keysym))
            return []
        top = self._top()
        if top is None:
            return [("key", payload, 0)]
        if top.tap is None or top.used:
            top.used = True
            return [("key", payload, top.layer)]
        if all(k != key for k, _ in top.pending):   # автоповтор літери, поки чекає, — не дублювати
            top.pending.append((key, payload))
        return []

    def release(self, keysym: str, key: Hashable) -> list[tuple]:
        if keysym in self.holds:
            held = self.held.pop(keysym, None)
            if held is None or held.used:
                return []
            # відпустили раніше за літери, що чекали, — то був тап: пробіл, потім звичайні літери
            out: list[tuple] = [("tap", held.tap)] if held.tap else []
            return out + [("key", p, self.layer) for _, p in held.pending]
        for held in self.held.values():
            if any(k == key for k, _ in held.pending):
                # літеру відпустили раніше за клавішу шару — утримання: усі, що чекали, — з шару
                held.used = True
                out = [("key", p, held.layer) for _, p in held.pending]
                held.pending.clear()
                return out
        return []

    def reset(self) -> None:
        self.held.clear()


def char_layers(chars: dict[int, str], geometry: dict) -> dict[str, int]:
    """{літера: шар} для літер на шарах 1+ (підсвітка клавіші шару на схемі тренажера)."""
    layer_of = {p["id"]: p.get("layer", 0) for p in geometry.get("positions", [])}
    return {ch.lower(): layer_of[pid] for pid, ch in chars.items()
            if ch and layer_of.get(pid, 0) > 0}
