"""Експорт однієї руки (core/export_layers.py): .kbd і .conf читаються назад і друкують усе, що на дошці.

Перевірка — від файлу: натискаємо фізичну клавішу на шарі, беремо з файлу, яку клавішу видає програма,
і дивимось, що на ній у штатній українській ОС (таблиці нижче — незалежні від коду експорту).
"""
import ctypes
import ctypes.util
import json
import re
import shutil
import subprocess

import pytest

from config.main_config import CONFIG_DIR, STATISTIC, geometry_config, start_layout
from core import export, export_layers, personal
from core.layout_factory import build_layout

ANSI, ISO = "generic_105_alpha", "generic_105_iso"
# (геометрія, рука, вимкнений палець цієї руки)
CASES = [(geo, hand, None) for geo in (ANSI, ISO) for hand in personal.HANDS]
CASES += [(ANSI, "left", "pinky"), (ANSI, "right", "ring")]
ALPHABET = "абвгґдеєжзиіїйклмнопрстуфхцчшщьюя"

# штатна українська: клавіша -> (без Shift, з Shift). Назви — як у keyd; Kanata — через KANATA
UA = {k: (c, c.upper()) for k, c in zip(
    "q w e r t y u i o p leftbrace rightbrace a s d f g h j k l semicolon apostrophe z x c v b n m comma dot".split(),
    "йцукенгшщзхїфівапролджєячсмитьбю")}
UA |= {k: pair for k, pair in zip("1234567890", ["1!", '2"', "3№", "4;", "5%", "6:", "7?", "8*", "9(", "0)"])}
UA |= {"slash": (".", ","), "space": (" ", " ")}
UA_LINUX = {**UA, "grave": ("'", "ʼ"), "backslash": ("ґ", "Ґ")}
UA_ALTGR = {"minus": ("—", "–"), "3": ("§", "₴"), "4": ("$", "€")}      # Linux: з AltGr
UA_WINDOWS = {**UA, "grave": ("'", "₴"), "backslash": ("\\", "/")}
KANATA = {"lbrc": "leftbrace", "rbrc": "rightbrace", "scln": "semicolon", "apo": "apostrophe", "comm": "comma",
          ".": "dot", "/": "slash", "grv": "grave", "bksl": "backslash", "102d": "102nd", "spc": "space",
          "ret": "enter", "caps": "capslock", "ralt": "rightalt", "lalt": "leftalt"}
SHIFTED = {",": ";", ".": ":", "'": "ʼ"}


def one_hand(geo, hand, no_finger=None):
    off = {"left": "right", "right": "left"}[hand]
    source = start_layout(geo)
    fingers = {(hand, no_finger): personal.FingerSpec(available=False, strength=0)} if no_finger else {}
    derived = personal.derive_geometry(geometry_config(geo), personal.HandProfile(off, fingers), geo,
                                       len(personal.movable_chars(source)))
    layout = personal.fit_chars(build_layout(derived), source, STATISTIC["unigrams"], derived)
    return export.chars_from_keys(layout.keys), derived


@pytest.fixture(params=CASES, ids=lambda c: f"{c[0].split('_')[-1]}-{c[1]}-{c[2]}")
def lm(request):
    return export_layers.layer_map(*one_hand(*request.param))


def parse_sexpr(text):
    """Мінімальний читач s-виразів Kanata (рядків і блокових коментарів у наших файлах нема)."""
    text = re.sub(r";;.*", "", text)
    stack = [[]]
    for token in re.findall(r"[()]|[^\s()]+", text):
        if token == "(":
            stack.append([])
        elif token == ")":
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(token)
    assert len(stack) == 1, "дужки не збігаються"
    return stack[0]


class Kanata:
    def __init__(self, text, platform):
        self.layers, self.alias, self.cfg = {}, {}, None
        for form in parse_sexpr(text):
            if form[0] == "deflayermap":
                pairs = form[2:]
                assert len(pairs) % 2 == 0
                keys = pairs[::2]
                assert len(keys) == len(set(keys)), "клавіша двічі в шарі"
                self.layers[form[1][0]] = dict(zip(keys, pairs[1::2]))
            elif form[0] == "platform" and platform in form[1]:
                for block in form[2:]:
                    self.alias |= dict(zip(block[1::2], block[2::2]))
            elif form[0] == "defcfg":
                self.cfg = dict(zip(form[1::2], form[2::2]))
        self.table = {"linux": UA_LINUX, "win": UA_WINDOWS, "macos": UA}[platform]

    def typed(self, action, shift):
        if isinstance(action, str) and action.startswith("@"):
            return self.typed(self.alias[action[1:]], shift)
        if isinstance(action, list):
            if action[0] == "unicode":
                return chr(int(action[1][2:], 16))
            if action[0] == "unshift":
                return self.typed("".join("RA-" if a == "ralt" else a for a in action[1:]), False)
            assert action[0] == "fork" and action[3] == ["lsft", "rsft"]
            return self.typed(action[2] if shift else action[1], shift)
        if action == "XX":
            return None
        mods, key = re.fullmatch(r"((?:S-|RA-)*)(.+)", action).groups()
        if "RA-" in mods:
            return UA_ALTGR[KANATA.get(key, "minus" if key == "min" else key)][bool(shift or "S-" in mods)]
        return self.table[KANATA.get(key, key)][bool(shift or "S-" in mods)]


@pytest.mark.parametrize("platform", ["linux", "win", "macos"])
def test_kanata_types_every_char(lm, platform):
    kanata = Kanata(export_layers.kanata_text(lm), platform)
    typed = set()
    for number, keys in lm.layers.items():
        layer = kanata.layers[f"uk{number or ''}"]
        for key, ch in keys.items():
            action = layer[export_layers.KEY_NAMES[key][0]]
            assert kanata.typed(action, False) == ch
            if ch:
                typed.add(ch)
                assert kanata.typed(action, True) == SHIFTED.get(ch, ch.upper())
    assert set(ALPHABET) | {"'", ",", "."} <= typed


def test_kanata_layers_reachable_and_back(lm):
    kanata = Kanata(export_layers.kanata_text(lm), "linux")
    assert list(kanata.layers)[0] == "en"                       # стартовий шар — звичайна клавіатура
    uk = str(kanata.layers["uk"])
    for number in lm.layers:
        assert not number or f"'layer-while-held', 'uk{number}'" in uk
    assert uk.count("layer-while-held', 'raw'") == 4            # Ctrl / Win — фізичні клавіші
    assert all(key == action for key, action in kanata.layers["raw"].items())
    assert "layer-switch', 'uk'" in str(kanata.layers["en"])
    assert "layer-switch', 'en'" in str({k: v for k, v in kanata.layers.items() if k != "en"})
    assert kanata.cfg == {"process-unmapped-keys": "yes", "windows-altgr": "cancel-lctl-press"}


def read_keyd(text):
    sections, current = {}, None
    for line in text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        if match := re.fullmatch(r"\[(.+)\]", line):
            assert match[1] not in sections
            current = sections[match[1]] = {}
        elif " = " in line:
            key, value = line.split(" = ")
            assert key not in current
            current[key] = value
        else:
            assert line == "*"
    return sections


def test_keyd_types_every_char(lm):
    sections = read_keyd(export_layers.keyd_text(lm))
    order = list(sections)

    def typed(value, shift):
        if value == "noop":
            return None
        if value.startswith("macro(cancel cancel "):
            ch = chr(int(value[20:-1].replace(" ", "")))
            return ch.upper() if shift else ch
        chord, key = re.fullmatch(r"((?:S-|G-)*)(.+)", value).groups()
        if "G-" in chord:
            return UA_ALTGR[key][bool(shift or "S-" in chord)]
        return UA_LINUX[key][bool(shift or chord)]
    for number, keys in lm.layers.items():
        name = f"uk{number}" if number else "uk"
        combo = f"uk+uk{number}+shift" if number else "uk+shift"
        if combo in sections:
            assert order.index(combo) > order.index(name)       # keyd: складений шар — після частин
        for key, ch in keys.items():
            code = export_layers.KEY_NAMES[key][1]
            assert typed(sections[name][code], False) == ch
            if ch:
                own = sections.get(combo, {}).get(code)        # складений шар Shift знімає
                assert (typed(own, False) if own else typed(sections[name][code], True)) == SHIFTED.get(ch, ch.upper())
    assert sections["uk"]["space"] == f"overloadt2(uk1, space, {export_layers.HOLD_MS})"
    assert "main" not in sections                               # вимкнена розкладка нічого не міняє


@pytest.mark.skipif(not shutil.which("keyd"), reason="keyd не встановлено")
def test_keyd_check_accepts(lm, tmp_path):
    path = tmp_path / "ukr.conf"
    path.write_text(export_layers.keyd_text(lm), encoding="utf-8")
    result = subprocess.run(["keyd", "check", str(path)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("hand", personal.HANDS)
def test_cli_exports_saved_file(tmp_path, hand):
    source = CONFIG_DIR / geometry_config(ANSI)["one_hand_start"][hand]
    out = tmp_path / "out"
    export.main([str(source), str(out), "--hand", hand])
    assert {p.suffix for p in out.iterdir()} == {".kbd", ".conf", ".txt"}
    readme = (out / "README.txt").read_text(encoding="utf-8")
    assert "{" not in readme
    for entry in json.loads(source.read_text(encoding="utf-8")):
        if len(entry["char"]) == 1:
            assert entry["char"] in readme


def test_foreign_symbol_unicode_in_kanata_reported_in_keyd(tmp_path):
    """Символ, якого штатна українська не має: Kanata — Unicode, keyd — послідовність і файл .XCompose."""
    chars, derived = one_hand(ANSI, "left")
    pid = next(i for i, ch in chars.items() if i >= 1000 and personal.is_filler(ch or " ") or i >= 1000 and not ch)
    export_layers.export_layers(chars | {pid: "→"}, derived, tmp_path)
    assert "(unicode U+2192)" in (tmp_path / f"{export.FILE_STEM}.kbd").read_text(encoding="utf-8")
    assert "macro(cancel cancel 0 8 5 9 4)" in (tmp_path / f"{export.FILE_STEM}.conf").read_text(encoding="utf-8")
    assert "XCompose >> ~/.XCompose" in (tmp_path / "README.txt").read_text(encoding="utf-8")
    assert (tmp_path / f"{export.FILE_STEM}.XCompose").exists()


def _composed(path, keysyms):
    """Що дає libxkbcommon (як GTK / Qt / Wayland) за файлом .XCompose на цю послідовність."""
    x = ctypes.CDLL("libxkbcommon.so.0")
    for name in ("xkb_context_new", "xkb_compose_table_new_from_buffer", "xkb_compose_state_new"):
        getattr(x, name).restype = ctypes.c_void_p
    table = x.xkb_compose_table_new_from_buffer(ctypes.c_void_p(x.xkb_context_new(0)), path.read_bytes(),
                                                ctypes.c_size_t(path.stat().st_size), b"uk_UA.UTF-8", 1, 0)
    assert table
    state = ctypes.c_void_p(x.xkb_compose_state_new(ctypes.c_void_p(table), 0))
    for name in keysyms:
        x.xkb_compose_state_feed(state, x.xkb_keysym_from_name(name.encode(), 0))
    buffer = ctypes.create_string_buffer(16)
    x.xkb_compose_state_get_utf8(state, buffer, ctypes.c_size_t(16))
    return buffer.value.decode()


@pytest.mark.skipif(not ctypes.util.find_library("xkbcommon"), reason="нема libxkbcommon")
def test_compose_file_gives_the_symbols(tmp_path):
    path = tmp_path / "c.XCompose"
    path.write_text(export_layers.compose_text(["→", "é", "“", "\\"]), encoding="utf-8")
    shifted = dict(zip("0123456789", export_layers._SHIFTED_DIGITS))
    for ch, big in (("→", "→"), ("é", "É"), ("“", "“"), ("\\", "\\")):
        digits = export_layers._compose_digits(ch)
        assert _composed(path, ["Cancel", "Cancel", *digits]) == ch
        assert _composed(path, ["Cancel", "Cancel", *(shifted[d] for d in digits)]) == big


def _altgr_case(marks):
    """Права рука, AltGr вільний: символи marks(літери основного шару, верхнього) на AltGr."""
    chars, derived = one_hand(ANSI, "right")
    slots = {layer: [(p["id"], chars[p["id"]]) for p in derived["positions"]
                     if export_layers.is_letter_slot(p) and p.get("layer", 0) == layer
                     and chars.get(p["id"]) and not personal.is_filler(chars[p["id"]])] for layer in (0, 1)}
    return chars, {**derived, "altgr": marks(slots[0], slots[1])}


def test_every_altgr_symbol_reaches_both_files(tmp_path):
    """Символ, що вже є на шарі; символ літери верхнього шару; символ не зі штатної — усе у файлах."""
    def marks(base, upper):
        free = next(ch for pid, ch in upper if pid % 1000 not in {base[i][0] for i in range(5)})
        return {base[0][1]: "ї", base[1][1]: "щ", base[2][1]: "—", base[3][1]: "→", base[4][1]: "'", free: "€"}
    chars, geometry = _altgr_case(marks)
    lm = export_layers.layer_map(chars, geometry)
    altgr = lm.layers[lm.holder("ISO_Level3_Shift").layer]
    assert sorted(altgr.values()) == sorted("їщ—→€'")
    test_kanata_layers_reachable_and_back(lm)
    for platform in ("linux", "win", "macos"):
        test_kanata_types_every_char(lm, platform)
    test_keyd_types_every_char(lm)
    if shutil.which("keyd"):
        test_keyd_check_accepts(lm, tmp_path)


def test_two_symbols_on_one_key_are_not_lost_silently():
    def marks(symbol):
        return lambda base, upper: {base[0][1]: "—", next(c for p, c in upper if p == 1000 + base[0][0]): symbol}
    with pytest.raises(ValueError, match="→"):
        export_layers.layer_map(*_altgr_case(marks("→")))
    export_layers.layer_map(*_altgr_case(marks("ї")))               # ї є на дошці й так — не заважає


@pytest.mark.parametrize("hand", [None, "right"])
def test_cli_takes_altgr_symbols_from_file(tmp_path, hand):
    source = CONFIG_DIR / (geometry_config(ANSI)["one_hand_start"][hand] if hand else "layout_standard_A.json")
    data = json.loads(source.read_text(encoding="utf-8"))
    for entry in data:
        entry.pop("altgr", None)
    next(d for d in data if d["char"] == "о")["altgr"] = "§"
    (tmp_path / "in.json").write_text(json.dumps(data), encoding="utf-8")
    export.main([str(tmp_path / "in.json"), str(tmp_path / "out"), *(["--hand", hand] if hand else [])])
    assert "§" in (tmp_path / "out" / "README.txt").read_text(encoding="utf-8")


def test_bad_input_writes_nothing(tmp_path):
    chars, derived = one_hand(ANSI, "right")
    first = next(iter(chars))
    for bad in (chars | {first: ""}, chars | {first: chars[first + 1]}):
        with pytest.raises(ValueError):
            export_layers.export_layers(bad, derived, tmp_path / "out")
    assert not (tmp_path / "out").exists()
