"""Перекладач: фізична клавіша (X11 keycode / Windows VK / символ) -> літера розкладки на дошці."""

from __future__ import annotations

from core.trainer.alphabet import ALPHABET, PUNCT, _APOSTROPHES, _PUNCT_MAP
from dataclasses import dataclass


SHIFT_MASK = 0x01         # біт Shift у event.state (X11 і Windows)


LOCK_MASK = 0x02          # біт Caps Lock у event.state (X11 і Windows)


# ----------------------------------------------------------------------
# Перекладач фізичних клавіш
# ----------------------------------------------------------------------
_ROWS = {  # XKB-назва -> (X11 keycode, Windows VK, QWERTY, ЙЦУКЕН)
    "TLDE": (49, 0xC0, "`", "'"),
    "BKSL": (51, 0xDC, "\\", "ґ"),
    # ISO: 102-га клавіша між лівим Shift і Z (evdev KEY_102ND = 86, скан-код 0x56, VK_OEM_102);
    # на ANSI її нема — у geometry generic_105_alpha без LSGT вона нічого не дає
    "LSGT": (94, 0xE2, "<", "<"),
}


for i, (q, y) in enumerate(zip("qwertyuiop[]", "йцукенгшщзхї")):
    vk = ord(q.upper()) if q.isalpha() else {"[": 0xDB, "]": 0xDD}[q]
    _ROWS[f"AD{i + 1:02d}"] = (24 + i, vk, q, y)


for i, (q, y) in enumerate(zip("asdfghjkl;'", "фівапролджє")):
    vk = ord(q.upper()) if q.isalpha() else {";": 0xBA, "'": 0xDE}[q]
    _ROWS[f"AC{i + 1:02d}"] = (38 + i, vk, q, y)


for i, (q, y) in enumerate(zip("zxcvbnm,./", "ячсмитьбю.")):
    vk = ord(q.upper()) if q.isalpha() else {",": 0xBC, ".": 0xBE, "/": 0xBF}[q]
    _ROWS[f"AB{i + 1:02d}"] = (52 + i, vk, q, y)


for i, q in enumerate("1234567890-="):
    vk = ord(q) if q.isdigit() else {"-": 0xBD, "=": 0xBB}[q]
    _ROWS[f"AE{i + 1:02d}"] = (10 + i, vk, q, q)


X11_KEYCODES = {v[0]: k for k, v in _ROWS.items()}


WIN_VK = {v[1]: k for k, v in _ROWS.items()}


# за символом (macOS: лише символ) — без LSGT: її «<» = Shift+кома на US, тоді Shift+, давав би LSGT
# (як і web/js/input.js — там LSGT у BY_CHAR теж нема)
_BY_CHAR_ROWS = {k: v for k, v in _ROWS.items() if k != "LSGT"}


BY_CHAR = {**{v[2]: k for k, v in _BY_CHAR_ROWS.items() if not k.startswith("AE")},
           **{v[3]: k for k, v in _BY_CHAR_ROWS.items() if not k.startswith("AE")},
           **{v[2]: k for k, v in _BY_CHAR_ROWS.items() if k.startswith("AE")}}


BY_CHAR.update({ch.upper(): k for ch, k in list(BY_CHAR.items()) if ch.isalpha()})


# біти event.state, що означають AltGr / Alt (Tk): X11 — Mod1 (Alt) і Mod5 (ISO_Level3);
# Windows — Alt (0x20000; AltGr приходить як Ctrl+Alt)
ALTGR_MASK = {"x11": 0x08 | 0x80, "win32": 0x20000}


SPACE_KEYCODE = {"x11": 65, "win32": 0x20}


def key_outputs(ch: str, altgr: dict) -> set[str]:
    """Що дає клавіша з символом ch (без Shift, з Shift, AltGr) — для підсвітки на схемі
    наступного знака (: — це Shift на клавіші з ., ґ — AltGr на г). Малими: схема без регістру."""
    from core import export
    out = {ch, export._shifted(ch)} if ch else set()
    if altgr.get(ch):
        out.add(altgr[ch])
    return {c.lower() for c in out if c}


def can_translate(geometry: dict) -> bool:
    return any(p.get("key") for p in geometry["positions"])


@dataclass
class Translator:
    chars: dict[int, str]            # {position_id: літера} з дошки
    geometry: dict
    windowing: str = "x11"           # root.tk.call("tk", "windowingsystem"): x11 / win32 / aqua

    def __post_init__(self):
        from core import export
        try:   # {клавіша: [без модифікатора, Shift, AltGr, Shift+AltGr]} — як в експорті
            self.levels = export.keymap(self.chars, self.geometry)
        except ValueError:   # розкладка неповна — лише літерні клавіші
            altgr = self.geometry.get("altgr", {})
            self.levels = {}
            for p in self.geometry["positions"]:
                ch = self.chars.get(p["id"], "")
                if p.get("key") and ch:
                    third = altgr.get(ch)
                    self.levels[p["key"]] = [ch, ch.upper(), third, third.upper() if third else None]
        # однією рукою: {шар: {клавіша: рівні}} — копія шару несе id фізичної клавіші в "base"
        by_id = {p["id"]: p for p in self.geometry["positions"]}
        self.layer_levels: dict[int, dict[str, list]] = {}
        for p in self.geometry["positions"]:
            ch = self.chars.get(p["id"], "")
            key = by_id.get(p.get("base"), {}).get("key")
            if p.get("layer") and key and ch:
                self.layer_levels.setdefault(p["layer"], {})[key] = [ch, ch.upper(), None, None]

        if self.layer_levels and self.geometry.get("altgr"):
            # символ літери верхнього шару — AltGr + її клавіша, як в експорті (export_layers.layer_map)
            from core import altgr
            try:
                by_key = altgr.symbols_by_key(self.chars, self.geometry)
            except ValueError:          # дві позначки на одній клавіші: діє основний шар
                by_key = {}
            for key, symbol in by_key.items():
                if key in self.levels and not self.levels[key][2]:
                    self.levels[key][2:] = [symbol, symbol.upper()]

    def physical_key(self, keycode: int, char: str) -> str | None:
        table = X11_KEYCODES if self.windowing == "x11" else WIN_VK if self.windowing == "win32" else {}
        return table.get(keycode) or BY_CHAR.get(char)

    def translate(self, keycode: int, char: str, state: int, layer: int = 0) -> str | None:
        """Символ нової розкладки для натискання (з урахуванням Shift, Caps Lock і AltGr)
        або None (клавіша без символу: Shift, Ctrl…). layer — утриманий шар (однією рукою)."""
        if char == " " or keycode == SPACE_KEYCODE.get(self.windowing):
            return " "
        key = self.physical_key(keycode, char)
        table = self.layer_levels.get(layer, {}) if layer else self.levels
        levels = table.get(key) if key else None
        if not levels:
            return None
        shift = bool(state & SHIFT_MASK)
        altgr = bool(state & ALTGR_MASK.get(self.windowing, 0))
        if state & LOCK_MASK and _caps_applies(levels, altgr):
            if self.windowing == "aqua":      # macOS (і наш .keylayout): Shift+Caps — теж велика
                shift = shift or not altgr    # на Option-рівнях Caps не діє
            else:
                shift = not shift             # Caps — як Shift для літер (Shift+Caps — мала)
        level = (1 if shift else 0) + (2 if altgr else 0)
        ch = levels[level] or (levels[level - 1] if level == 3 else None)
        return ch or None


# ----------------------------------------------------------------------
# Corne: клавіатура сама надсилає літери свого шару CYR
# ----------------------------------------------------------------------
CORNE_KEYBOARD = "trainer_corne_keyboard"   # settings: шар CYR, що зараз на Corne {id: літера}


def _key_levels(chars: dict[int, str], geometry: dict) -> dict[int, tuple]:
    """{позиція: (тап, Shift, AltGr)} — як надсилає Corne: Shift на комі — крапка (ua_comma_dot)."""
    from core import layout_codec as codec
    alt = codec.altgr_map(chars, geometry)
    return {p: (c, "." if c == "," else c.upper(), alt.get(c)) for p, c in chars.items() if c}


@dataclass
class CharTranslator:
    """Corne: клавіатура надсилає готові літери свого шару CYR (installed), фізичних клавіш
    тренажер не бачить. Тож: надрукована літера -> позиція на клавіатурі -> літера нової
    розкладки (chars) на тій самій позиції, на тому ж рівні (Shift / AltGr).
    Чого в шарі CYR немає (пробіл, розділові з інших шарів) — як є."""
    installed: dict[int, str]
    chars: dict[int, str]
    geometry: dict
    installed_geometry: dict | None = None   # геометрія шару на клаві (Corne), якщо дошка — інша
                                             # з тими самими id (Dactyl: same_ids_as); None — та сама

    def __post_init__(self):
        new = _key_levels(self.chars, self.geometry)
        new_altgr = {lv[2] for lv in new.values() if lv[2]}
        self.table: dict[str, str | None] = {}
        # однією рукою: {шар: {літера на клавіатурі: літера шару тієї ж клавіші}} (копія шару — "base")
        self.layers: dict[int, dict[str, str | None]] = {}
        layer_of = {p["id"]: (p.get("layer", 0), p.get("base")) for p in self.geometry["positions"]}
        on_layer: dict[int, dict[int, str]] = {}
        for pid, ch in self.chars.items():
            layer, base = layer_of.get(pid, (0, None))
            if layer and base is not None and ch:
                on_layer.setdefault(layer, {})[base] = ch
        for p, levels in _key_levels(self.installed, self.installed_geometry or self.geometry).items():
            target = new.get(p, (None, None, None))
            for i, ch in enumerate(levels):
                if ch:
                    to = target[i]
                    if to is None and i == 2 and ch in new_altgr:
                        to = ch          # ґ: на Corne — клавіша CYR_S, на Dactyl — AltGr+г; лишаємо ґ
                    self.table.setdefault(ch, to)
            for layer, chars in on_layer.items():
                ch = chars.get(p)
                for i, sent in enumerate(levels[:2]):     # шар — без AltGr
                    if sent:
                        self.layers.setdefault(layer, {}).setdefault(sent, (ch if i == 0 else ch.upper()) if ch else None)

    @property
    def same(self) -> bool:
        """На клавіатурі вже ця розкладка — перекладати нічого."""
        return all(k == v for k, v in self.table.items())

    def translate(self, char: str, layer: int = 0) -> str | None:
        if not char:
            return None
        ch = char.translate(_APOSTROPHES)
        if layer:
            return self.layers.get(layer, {}).get(ch)
        if ch in self.table:
            return self.table[ch]
        return as_is(char)


def load_corne_keyboard() -> dict[int, str]:
    """Останній відомий шар CYR на Corne (прочитаний тренажером або записаний / прочитаний
    кнопками «На клаву» / «З клави»); зіпсоване або немає — {}."""
    from config import settings
    raw = settings.load().get(CORNE_KEYBOARD)
    if not isinstance(raw, dict):
        return {}
    out = {}
    for k, v in raw.items():
        if isinstance(v, str) and v and str(k).isdigit():
            out[int(k)] = v
    return out


def save_corne_keyboard(items) -> dict[int, str]:
    """items — [{position_id, char, …}] (формат Rec>> / cyr_from_layout.extract)."""
    from config import settings
    chars = {int(d["position_id"]): d["char"] for d in items if d.get("char")}
    settings.save(**{CORNE_KEYBOARD: {str(k): v for k, v in sorted(chars.items())}})
    return chars


def _caps_applies(levels: list, altgr: bool) -> bool:
    """Чи діє Caps Lock на клавішу — як в експорті (.klc: прапорці 1 / 4, xkb: *_ALPHABETIC):
    на літерну клавішу; на рівні AltGr — лише якщо й там літера (ї -> Ї)."""
    base = levels[0] or ""
    if not base.isalpha():
        return False
    return not altgr or bool(levels[2] and levels[2].isalpha())


def as_is(char: str) -> str | None:
    """Без перекладу: символ, який дала система (нормалізовані апострофи)."""
    if not char:
        return None
    ch = char.translate(_APOSTROPHES).translate(_PUNCT_MAP)
    return ch if ch.lower() in ALPHABET or ch == " " or ch in PUNCT else None


def fit(ch: str | None, caps: bool) -> str | None:
    """Натиснутий символ під налаштування вправи: без «Великих» велика = мала
    (зайвий Shift не карається). Розділовий лишається як є — у тексті без них це помилка."""
    if ch is None:
        return None
    return ch if caps else ch.lower()
