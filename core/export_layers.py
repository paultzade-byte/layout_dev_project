"""Експорт розкладки з шарами (однією рукою): Kanata (.kbd) і keyd (.conf).

Файл розкладки ОС не розрізняє дотик і утримання, тому шар на пробілі тримає програма, що працює
у фоні: Kanata (Windows, Linux, macOS) або keyd (Linux). Наші файли переставляють КЛАВІШІ, а літери дає
штатна українська ОС: щоб надрукувати «к», програма натискає клавішу, на якій у ЙЦУКЕН стоїть «к».
Так Shift, Caps Lock і автоповтор працюють самі, а Unicode-ввід (Kanata: без автоповтору, на Linux — лише
через Ctrl+Shift+U; keyd: лише з латиницею в ОС) потрібен тільки для знаків, яких штатна розкладка не має.
Для keyd такий знак — послідовність Cancel Cancel + 5 цифр коду (цифри в «ua» ті самі), а в знак її перетворює
файл .XCompose, що лежить поруч (compose_text).

Режимів два: «en» (клавіатура як завжди, з нього все стартує) і «uk» (наша розкладка). Перемикає
комбінація під рукою, що друкує (TOGGLES); мову ОС людина перемикає сама. З Ctrl / Win у режимі «uk»
клавіші — фізичні, як і в решті експорту (Ctrl+C лишається на C).

Модуль без GUI: вхід — {position_id: символ} і похідна геометрія (personal.derive_geometry).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from core import altgr as altgr_key
from core.export import DEFAULT_NAME, FILE_STEM, NUMBER_ROW, PUNCT_SHIFT, one_line_name
from core.personal import HANDS, is_filler, is_letter_slot

HOLD_MS = 250          # довше за це без інших клавіш — утримання, а не пробіл

# xkb-назва фізичної клавіші -> (назва в Kanata, назва в keyd)
_PLAIN = {
    **{f"AE{i:02d}": c for i, c in enumerate("1234567890", 1)},
    **{f"AD{i:02d}": c for i, c in enumerate("qwertyuiop", 1)},
    **{f"AC{i:02d}": c for i, c in enumerate("asdfghjkl", 1)},
    **{f"AB{i:02d}": c for i, c in enumerate("zxcvbnm", 1)},
}
KEY_NAMES = {
    **{xkb: (c, c) for xkb, c in _PLAIN.items()},
    "TLDE": ("grv", "grave"), "AE11": ("min", "minus"), "AE12": ("eql", "equal"),
    "AD11": ("lbrc", "leftbrace"), "AD12": ("rbrc", "rightbrace"), "BKSL": ("bksl", "backslash"),
    "AC10": ("scln", "semicolon"), "AC11": ("apo", "apostrophe"),
    "AB08": ("comm", "comma"), "AB09": (".", "dot"), "AB10": ("/", "slash"), "LSGT": ("102d", "102nd"),
}

# keysym службової клавіші (geometry.json) -> (Kanata, keyd, чи має дотик власну дію)
HOLDERS = {
    "space": ("spc", "space", True), "Tab": ("tab", "tab", True), "Return": ("ret", "enter", True),
    "ISO_Level3_Shift": ("ralt", "rightalt", False), "Alt_L": ("lalt", "leftalt", False),
    "Shift_L": ("lsft", "leftshift", False), "Shift_R": ("rsft", "rightshift", False),
}

# рука, що друкує -> перемикач en/uk: (keysym утримуваної, (Kanata, keyd) другої, як це назвати людині)
TOGGLES = {
    "left": ("Alt_L", ("caps", "capslock"), "лівий Alt + Caps Lock"),
    "right": ("ISO_Level3_Shift", ("ret", "enter"), "правий Alt (AltGr) + Enter"),
}

# Українська ЙЦУКЕН: де в ній кожна літера (однаково у Windows, Linux і macOS; ґ і знаки — нижче)
_YCUKEN = dict(zip("йцукенгшщзхїфівапролджєячсмитьбю",
                   [f"AD{i:02d}" for i in range(1, 13)] + [f"AC{i:02d}" for i in range(1, 12)]
                   + [f"AB{i:02d}" for i in range(1, 10)]))
_DIGITS = {ch: ("S" if level else "", key)
           for key, levels in NUMBER_ROW.items() for level, ch in enumerate(levels[:2])}

LINUX, WINDOWS, MACOS = "linux", "windows", "macos"
# знак -> (модифікатори S / G, клавіша) у штатній українській; чого нема — Unicode.
# Linux — xkb «ua», Windows — «Українська (розширена)». На macOS знаки й ґ стоять інакше — усі через Unicode
STOCK = {
    LINUX: {**_DIGITS, "ґ": ("", "BKSL"), "'": ("", "TLDE"), "ʼ": ("S", "TLDE"), ".": ("", "AB10"),
            ",": ("S", "AB10"), "/": ("G", "AB10"), "\\": ("G", "BKSL"), "|": ("GS", "BKSL"),
            "₴": ("GS", "AE03"), "§": ("G", "AE03"), "$": ("G", "AE04"), "€": ("GS", "AE04"),
            "°": ("G", "AE05"), "<": ("G", "AE06"), ">": ("G", "AE07"), "[": ("G", "AE09"), "]": ("G", "AE10"),
            "{": ("GS", "AE09"), "}": ("GS", "AE10"), "—": ("G", "AE11"), "–": ("GS", "AE11"),
            "«": ("G", "AB08"), "»": ("G", "AB09"), "„": ("GS", "AB08"), "“": ("GS", "AB09"),
            "…": ("GS", "AB10")},
    WINDOWS: {**_DIGITS, "'": ("", "TLDE"), "₴": ("S", "TLDE"), ".": ("", "AB10"), ",": ("S", "AB10"),
              "\\": ("", "BKSL"), "/": ("S", "BKSL")},
    MACOS: {},
}
_KANATA_PLATFORMS = {WINDOWS: "win winiov2 wintercept", LINUX: "linux", MACOS: "macos"}


def stock_key(ch: str, system: str) -> tuple[str, str] | None:
    """(модифікатори, xkb-клавіша), що дають символ у штатній українській; None — лише Unicode."""
    if ch in _YCUKEN:
        return "", _YCUKEN[ch]
    return STOCK[system].get(ch)


@dataclass(frozen=True)
class LayerHolder:
    keysym: str
    layer: int


@dataclass(frozen=True)
class LayerMap:
    """Розкладка з шарами: layers[0] — без утримання; решта — {номер: {xkb-клавіша: символ | None}}."""
    layers: dict[int, dict[str, str | None]]
    holders: tuple[LayerHolder, ...]
    hand: str                                   # рука, що друкує (HANDS), або "both"
    toggle_side: str                            # під якою рукою перемикач en/uk (TOGGLES)

    @property
    def keys(self) -> list[str]:
        return list(self.layers[0])

    def holder(self, keysym: str) -> LayerHolder | None:
        return next((h for h in self.holders if h.keysym == keysym), None)


def has_layers(geometry: dict) -> bool:
    return bool(geometry.get("layer_keys"))


def layer_map(chars: dict[int, str], geometry: dict) -> LayerMap:
    """chars + похідна геометрія -> LayerMap; невідповідність -> ValueError."""
    by_id = {p["id"]: p for p in geometry["positions"]}
    slots = [p for p in geometry["positions"] if is_letter_slot(p)]
    base = {p["id"]: p.get("key") for p in slots if not p.get("layer")}
    if not base or not all(key in KEY_NAMES for key in base.values()):
        raise ValueError("геометрія не описує фізичні клавіші (поле key) — експорт лише для звичайної клавіатури")
    layers: dict[int, dict[str, str | None]] = {0: {}}
    seen: dict[str, int] = {}
    for pos in slots:
        layer, ch = pos.get("layer", 0), chars.get(pos["id"]) or None
        if ch is not None and (len(ch) != 1 or is_filler(ch)):
            ch = None
        key = base[pos.get("base", pos["id"])]
        if ch is None and not layer:
            raise ValueError(f"клавіша {key} (позиція {pos['id']}) без символу")
        if ch in seen:
            raise ValueError(f"символ {ch!r} двічі: позиції {seen[ch]} і {pos['id']}")
        if ch is not None:
            seen[ch] = pos["id"]
        layers.setdefault(layer, {})[key] = ch
    holders = []
    for layer, pid in sorted(geometry["layer_keys"].items()):
        keysym = by_id.get(pid, {}).get("keysym")
        if keysym not in HOLDERS:
            raise ValueError(f"клавішу, що тримає шар {layer} (позиція {pid}), не можна описати в Kanata / keyd")
        holders.append(LayerHolder(keysym, int(layer)))
    # AltGr не зайнятий шаром — його символи (і -> ї, г -> ґ…) теж шар, лише на кількох клавішах
    # (навіть якщо символ є ще й на шарі: що видно на дошці, те й у файлі)
    altgr = altgr_key.symbols_by_key(chars, geometry)
    hands = {p["hand"][0] for p in slots}
    hand = {("L",): "left", ("R",): "right"}.get(tuple(sorted(hands)), "both")
    toggle_side = altgr_key.side_of(geometry) if hand == "both" else hand
    if altgr:
        side = TOGGLES[toggle_side][0]
        if any(h.keysym == side for h in holders):
            raise ValueError("AltGr водночас тримає шар і дає символи")
        number = max(layers) + 1
        layers[number] = altgr
        holders.append(LayerHolder(side, number))
    return LayerMap(layers, tuple(holders), hand, toggle_side)


def _toggle(lm: LayerMap) -> tuple[str, tuple[str, str], str]:
    """Перемикач en/uk; Enter сам тримає шар — замість нього Backspace."""
    keysym, second, title = TOGGLES[lm.toggle_side]
    if second[1] == "enter" and lm.holder("Return"):
        return keysym, ("bspc", "backspace"), title.replace("Enter", "Backspace")
    return keysym, second, title


def _title(ch: str | None) -> str:
    return ch or "—"


# ---------------------------------------------------------------- Kanata

def _kanata_chord(mods: str, key: str) -> str:
    return "".join({"G": "RA-", "S": "S-"}[m] for m in mods) + KEY_NAMES[key][0]


def _kanata_action(ch: str, system: str) -> str:
    """Дія Kanata, що друкує ch, а з Shift — його пару (велика літера / PUNCT_SHIFT)."""
    plain = stock_key(ch, system)
    base = _kanata_chord(*plain) if plain else f"(unicode U+{ord(ch):04X})"
    upper = ch.upper() if ch.isalpha() and len(ch.upper()) == 1 else PUNCT_SHIFT.get(ch, ch)
    if plain and plain[0] == "" and (ch.isalpha() or stock_key(upper, system) == ("S", plain[1])):
        return base                              # Shift ОС сам дає правильну пару
    shifted = stock_key(upper, system)
    if shifted is None:
        other = f"(unicode U+{ord(upper):04X})"
    elif "S" in shifted[0]:                      # Shift уже натиснуто людиною
        other = _kanata_chord(shifted[0].replace("S", ""), shifted[1])
    else:
        mods = ["ralt"] if "G" in shifted[0] else []
        other = f"(unshift {' '.join(mods + [KEY_NAMES[shifted[1]][0]])})"
    return base if other == base else f"(fork {base} {other} (lsft rsft))"


def _kanata_layer(name: str, rows: list[tuple[str, str, str]]) -> str:
    body = "\n".join(f"  {key:<5}{action}" + (f"  ;; {note}" if note else "") for key, action, note in rows)
    return f"(deflayermap ({name})\n{body}\n)"


def kanata_text(lm: LayerMap, name: str = DEFAULT_NAME) -> str:
    chars = sorted({ch for keys in lm.layers.values() for ch in keys.values() if ch})
    actions = {ch: {s: _kanata_action(ch, s) for s in _KANATA_PLATFORMS} for ch in chars}
    alias = {ch: f"c{ord(ch):04x}" for ch in chars if len(set(actions[ch].values())) > 1}
    blocks = []
    for system, platforms in _KANATA_PLATFORMS.items():
        rows = "\n".join(f"    {alias[ch]} {actions[ch][system]}  ;; {ch}" for ch in alias)
        if rows:
            blocks.append(f"(platform ({platforms})\n  (defalias\n{rows}\n  )\n)")

    def output(ch):
        return "XX" if ch is None else f"@{alias[ch]}" if ch in alias else actions[ch][LINUX]

    mod, (second, _), title = _toggle(lm)
    mod_key = HOLDERS[mod][0]
    # Alt, відпущений без інших клавіш, відкрив би меню вікна (Windows) — Ctrl між ними це знімає
    enter_uk = "(multi lctl (layer-switch uk))" if mod == "Alt_L" else "(layer-switch uk)"
    layers = [_kanata_layer("en", [(second, f"(fork {second} {enter_uk} ({mod_key}))", "увімкнути uk")])]
    rows = [(KEY_NAMES[key][0], output(ch), _title(ch)) for key, ch in lm.layers[0].items()]
    for holder in lm.holders:
        key, _, taps = HOLDERS[holder.keysym]
        hold = f"(layer-while-held uk{holder.layer})"
        rows.append((key, f"(tap-hold-release $hold $hold {key} {hold})" if taps else hold,
                     f"шар {holder.layer + 1}"))
    if not lm.holder(mod):
        rows.append((second, f"(fork {second} (layer-switch en) ({mod_key}))", "назад до en"))
    rows += [(key, f"(multi {key} (layer-while-held raw))", "") for key in ("lctl", "rctl", "lmet", "rmet")]
    layers.append(_kanata_layer("uk", rows))
    for number in sorted(lm.layers):
        if not number:
            continue
        rows = [(KEY_NAMES[key][0], output(ch), _title(ch)) for key, ch in lm.layers[number].items()]
        holder = lm.holder(mod)
        if holder and holder.layer == number:
            rows.append((second, "(layer-switch en)", "назад до en"))
        layers.append(_kanata_layer(f"uk{number}", rows))
    raw = [KEY_NAMES[key][0] for key in lm.keys] + [HOLDERS[h.keysym][0] for h in lm.holders]
    layers.append(_kanata_layer("raw", [(key, key, "") for key in raw]))
    return f""";; {one_line_name(name)} — Kanata, згенеровано оптимізатором розкладки (core/export_layers.py)
;; Мова в ОС — штатна українська. Перемкнути en / uk: {title}
;; Аварійно вимкнути Kanata: лівий Ctrl + пробіл + Esc

(defcfg
  process-unmapped-keys yes
  windows-altgr cancel-lctl-press
)
(defvar hold {HOLD_MS})  ;; мс: довше — це утримання (шар), а не пробіл
(defsrc)

{chr(10).join(blocks)}

;; en — клавіатура як завжди (стартовий); uk — розкладка; raw — фізичні клавіші для Ctrl / Win
{(chr(10) * 2).join(layers)}
"""


# ---------------------------------------------------------------- keyd

def _keyd_output(ch: str | None) -> str:
    """Права частина прив'язки keyd; нема у штатній українській Linux — послідовність для .XCompose."""
    if ch is None:
        return "noop"
    key = stock_key(ch, LINUX)
    if key is None:
        return f"macro(cancel cancel {' '.join(_compose_digits(ch))})"
    return "".join(f"{m}-" for m in key[0]) + KEY_NAMES[key[1]][1]


def _compose_digits(ch: str) -> str:
    return f"{ord(ch):05d}"          # однакова довжина: жодна послідовність не є початком іншої


def composed_in_keyd(lm: LayerMap) -> list[str]:
    """Символи, які keyd друкує лише разом із файлом .XCompose."""
    return sorted({ch for keys in lm.layers.values() for ch in keys.values() if ch and stock_key(ch, LINUX) is None})


# цифри з Shift у штатній українській: keyd надсилає послідовність з утриманим людиною Shift
_SHIFTED_DIGITS = ("parenright", "exclam", "quotedbl", "numerosign", "semicolon", "percent", "colon", "question",
                   "asterisk", "parenleft")


def compose_text(chars: list[str]) -> str:
    """Файл .XCompose: послідовності keyd -> символи (Cancel двічі — щоб не збігтись із keyd.compose)."""
    lines = []
    for ch in chars:
        digits = _compose_digits(ch)
        upper = ch.upper() if len(ch.upper()) == 1 else ch
        for names, out in ((digits, ch), ([_SHIFTED_DIGITS[int(d)] for d in digits], upper)):
            text = out.replace("\\", "\\\\").replace('"', '\\"')
            lines.append(" ".join(f"<{n}>" for n in ("Cancel", "Cancel", *names)) + f' : "{text}"')
    return ('# Символи, яких нема у штатній українській, для keyd (core/export_layers.py)\n'
            'include "%L"\n' + "\n".join(lines) + "\n")


def keyd_text(lm: LayerMap, name: str = DEFAULT_NAME) -> str:
    mod, (_, second), title = _toggle(lm)
    sections: list[tuple[str, list[str]]] = [("alt" if mod == "Alt_L" else "altgr", [f"{second} = toggle(uk)"])]

    def bindings(keys):
        out = []
        for key, ch in keys.items():
            value = _keyd_output(ch)
            # коментар у keyd — лише окремим рядком
            out += [f"# {_title(ch)}" + (" — через .XCompose" if value.startswith("macro") else ""),
                    f"{KEY_NAMES[key][1]} = {value}"]
        return out

    def shifted(keys):
        """Знаки, чия пара з Shift у штатній розкладці інша."""
        out = []
        for key, ch in keys.items():
            # без своєї пари знак лишається собою (як у Kanata), а не «—» -> «–»
            pair = PUNCT_SHIFT.get(ch, None if ch.isalpha() else ch) if ch else None
            plain, want = stock_key(ch, LINUX) if ch else None, stock_key(pair, LINUX) if pair else None
            if want and want != ("S", plain[1] if plain else None):
                out += [f"# Shift: {ch} -> {pair}", f"{KEY_NAMES[key][1]} = {_keyd_output(pair)}"]
        return out

    main = bindings(lm.layers[0])
    for holder in lm.holders:
        _, key, taps = HOLDERS[holder.keysym]
        main += [f"# шар {holder.layer + 1}",
                 f"{key} = " + (f"overloadt2(uk{holder.layer}, {key}, {HOLD_MS})" if taps else f"layer(uk{holder.layer})")]
    sections.append(("uk", main))
    toggled = lm.holder(mod)
    for number in sorted(lm.layers):
        if number:
            extra = [f"{second} = toggle(uk)"] if toggled and toggled.layer == number else []
            sections.append((f"uk{number}", bindings(lm.layers[number]) + extra))
    # складені шари — після своїх частин; довший складений шар у keyd головніший
    for number in sorted(lm.layers):
        if rows := shifted(lm.layers[number]):
            sections.append((f"uk+uk{number}+shift" if number else "uk+shift", rows))
    physical = [KEY_NAMES[key][1] for key in lm.keys]
    for layer, letter in (("control", "C"), ("meta", "M")):
        sections.append((layer, [f"{key} = {letter}-{key}" for key in physical]))
    body = "\n\n".join(f"[{title_}]\n" + "\n".join(rows) for title_, rows in sections)
    return f"""# {one_line_name(name)} — keyd, згенеровано оптимізатором розкладки (core/export_layers.py)
# Мова в ОС — штатна українська (xkb: ua). Увімкнути / вимкнути розкладку: {title}
# Аварійно вимкнути keyd: Backspace + Esc + Enter
# {HOLD_MS} нижче — мс: довше — це утримання (шар), а не пробіл

[ids]
*

{body}
"""


# ---------------------------------------------------------------- разом + інструкція

_HOLD_TITLES = {"space": "утримувати пробіл", "Tab": "утримувати Tab", "Return": "утримувати Enter",
                "ISO_Level3_Shift": "утримувати правий Alt (AltGr)", "Alt_L": "утримувати лівий Alt",
                "Shift_L": "утримувати лівий Shift", "Shift_R": "утримувати правий Shift"}

_HAND_TITLES = {"left": "друкує лише ліва рука", "right": "друкує лише права рука", "both": "обома руками"}

README = """{name} — як встановити
{line}

Розкладка з шарами ({hand}). Літери стоять на {count} шарах:
{layers}

Звичайний файл розкладки не вміє відрізнити дотик пробілу від утримання, тому
потрібна безкоштовна програма, що працює у фоні: Kanata (Windows, Linux, macOS)
або keyd (лише Linux). Досить однієї з них.

Як користуватись
  1. У системі має бути штатна українська розкладка, і вона має бути ввімкнена:
     Windows — «Українська (розширена)», Linux — «Українська» (ua).
  2. Увімкнути нашу розкладку: {toggle}. Ще раз — вимкнути.
     Після запуску програми вона вимкнена: клавіатура працює як завжди.
  3. Для англійської вимкніть нашу розкладку і перемкніть мову, як звично.
  Ctrl і Win з літерами — на звичних місцях (Ctrl+C — на клавіші C).{alt_note}

Windows — {stem}.kbd
  1. Завантажте Kanata: https://github.com/jtroo/kanata/releases
     (windows-binaries-x64.zip) і розпакуйте поруч із {stem}.kbd.
  2. У цій теці відкрийте термінал і запустіть програму з архіву:
       НАЗВА_ПРОГРАМИ.exe --cfg {stem}.kbd
  3. Щоб працювало після входу — покладіть ярлик з цією командою в
     автозапуск (Win+R → shell:startup).
  У вікнах, запущених від адміністратора, розкладка діятиме, лише якщо й
  Kanata запущено від адміністратора.

Linux, Kanata (linux-binaries-x64.zip) — {stem}.kbd
    sudo ./НАЗВА_ПРОГРАМИ --cfg {stem}.kbd

Linux, keyd — {stem}.conf
    sudo cp {stem}.conf /etc/keyd/
    sudo keyd check
    sudo keyd reload
  Якщо в /etc/keyd/ вже є файл із «*» у розділі [ids], двом файлам одну
  клавіатуру не поділити: впишіть у [ids] код своєї (sudo keyd monitor).{compose}

macOS — {stem}.kbd (не перевірено)
  Kanata потребує драйвера Karabiner-VirtualHIDDevice і дозволу «Моніторинг
  вводу» — див. сторінку Kanata. Запуск:
    sudo ./НАЗВА_ПРОГРАМИ --cfg {stem}.kbd

Якщо щось пішло не так
  Kanata: лівий Ctrl + пробіл + Esc — програма закриється.
  keyd: Backspace + Esc + Enter — програма закриється.
  Пробіл не встигає або, навпаки, вмикає шар випадково — змініть число
  {hold} (мілісекунди) у файлі: більше — пробіл можна тримати довше.
"""


COMPOSE_NOTE = """
  Символів {chars} у штатній українській нема. Щоб keyd їх друкував, один раз
  додайте файл {stem}.XCompose до свого і перезапустіть програми:
    cat {stem}.XCompose >> ~/.XCompose"""


def _layer_lines(lm: LayerMap) -> str:
    lines = ["  1 — просто натиснути: " + " ".join(lm.layers[0].values())]
    for holder in lm.holders:
        shown = " ".join(ch for ch in lm.layers[holder.layer].values() if ch)
        lines.append(f"  {holder.layer + 1} — {_HOLD_TITLES[holder.keysym]}: {shown}")
    return "\n".join(lines)


def export_layers(chars: dict[int, str], geometry: dict, out_dir, name: str = DEFAULT_NAME) -> list[Path]:
    """Записує .kbd, .conf і README в out_dir; повертає шляхи. Помилка — до запису файлів."""
    lm = layer_map(chars, geometry)
    name = one_line_name(name)
    title = f"{name} — як встановити"
    composed = composed_in_keyd(lm)
    readme = README.format(
        name=name, line="=" * len(title), hand=_HAND_TITLES[lm.hand], count=len(lm.layers),
        layers=_layer_lines(lm), toggle=_toggle(lm)[2], stem=FILE_STEM, hold=HOLD_MS,
        alt_note="\n  Лівий Alt тримає шар; Alt для меню й Alt+Tab — правий." if lm.holder("Alt_L") else "",
        compose=COMPOSE_NOTE.format(chars=" ".join(composed), stem=FILE_STEM) if composed else "")
    texts = {f"{FILE_STEM}.kbd": kanata_text(lm, name), f"{FILE_STEM}.conf": keyd_text(lm, name),
             "README.txt": readme}
    if composed:
        texts[f"{FILE_STEM}.XCompose"] = compose_text(composed)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for file_name, text in texts.items():
        (out / file_name).write_text(text, encoding="utf-8")
    return [out / file_name for file_name in texts]


def geometry_for_file(data, geometry: dict, geometry_name: str, hand: str) -> dict:
    """Похідна геометрія для збереженого файлу однієї руки (CLI). hand — рука, що друкує."""
    from core import personal
    slots = {p["id"] for p in geometry["positions"] if is_letter_slot(p)}
    letters = [d for d in data if d.get("char") and len(d["char"]) == 1
               and d["position_id"] % personal.LAYER_ID_STEP in slots]
    off = HANDS[1 - HANDS.index(hand)]
    return personal.derive_geometry(geometry, personal.HandProfile(disabled=off), geometry_name,
                                    len(letters), personal.layer_keys_from_data(data))
