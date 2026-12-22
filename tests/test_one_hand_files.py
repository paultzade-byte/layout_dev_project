"""Файли, які пише застосунок, читаються назад і відповідають логіці, за якою їх формують.

1. Однією рукою — файл «Зберегти» (JSON з шарами): кожна літера рівно раз, позиції шарів — копії
   фізичних клавіш руки, що друкує, шари за частотою, клавіші шару — ті, що реально можна тримати
   (не Caps: без прошивки ОС не розрізняє тап і утримання — Caps Lock вмикався б), на TLDE (` ~ ' ʼ)
   однією рукою літер нема. Прочитаний файл дає ту саму дошку.
2. Експорт в ОС (.klc, .xkb, .keylayout) — розбір кожного файлу назад у таблицю рівнів і звірка з
   export.keymap; Caps Lock лишається звичайним (регістр), жодна службова клавіша не перевизначена.
   Однією рукою — файли Kanata і keyd (шари тримає програма), а не розкладка ОС без половини літер.
"""
import json
import re
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import pytest

from config.main_config import CONFIG_DIR, STATISTIC, geometry_config, start_layout
from core import export, personal
from core.layout_factory import build_layout
from uiux.app_parts.layout_data import layout_data_problem
from uiux.app_parts.modes import ModesMixin
from uiux.processors import OptimizationProcessor

ANSI, ISO, CORNE = "generic_105_alpha", "generic_105_iso", "corne_42"
ONE_HAND = [(g, off) for g in (ANSI, ISO, CORNE) for off in personal.HANDS]


def one_hand(geo, off, wanted=None):
    """(похідна геометрія, розкладка) — як «Руки ▾» у застосунку (ModesMixin._fit_hand)."""
    source = start_layout(geo)
    derived = personal.derive_geometry(geometry_config(geo), personal.HandProfile(disabled=off), geo,
                                       len(personal.movable_chars(source)), wanted)
    layout = personal.fit_chars(build_layout(derived), source, STATISTIC["unigrams"], derived)
    layout.layer_keys = dict(derived["layer_keys"])
    return derived, layout


def save(layout, derived, path):
    OptimizationProcessor.layout_save(layout, path, None, derived["layer_keys"])
    return json.loads(path.read_text(encoding="utf-8"))


def letters(chars):
    return sorted(c for c in chars if c and len(c) == 1 and not personal.is_filler(c))


# ---------------------------------------------------------------- 1. файл однієї руки

def check_one_hand_file(data, derived, geo, off):
    """Усе, що мусить бути правдою для збереженого файлу однієї руки; повертає {id: запис}."""
    assert isinstance(data, list) and all(isinstance(d, dict) for d in data)
    ids = [d["position_id"] for d in data]
    assert all(type(i) is int for i in ids) and len(ids) == len(set(ids))
    by_pos = {p["id"]: p for p in derived["positions"]}
    assert set(ids) == set(by_pos), "файл — рівно позиції похідної геометрії"
    by_id = {d["position_id"]: d for d in data}

    # абетка та сама, що в режимі обома руками (+ символи AltGr, коли AltGr тримає шар), кожна літера
    # рівно раз, заповнювачів у файлі нема
    expected = set(personal.movable_chars(start_layout(geo))) | set(personal.altgr_layer_pins(derived))
    assert letters(d["char"] for d in data) == letters(expected)
    assert not any(personal.is_filler(d["char"]) for d in data if d["char"])
    file_letters = [d["char"] for d in data if len(d["char"]) == 1]
    assert len(file_letters) == len(set(file_letters))

    active = "L" if off == "right" else "R"
    for d in data:
        pos = by_pos[d["position_id"]]
        layer = d.get("layer", 0)
        assert layer == pos.get("layer", 0)
        assert 0 <= layer < derived["layers"]
        if layer:
            # копія фізичної клавіші: id = шар * 1000 + id клавіші, клавіша — на основному шарі
            base = d["position_id"] - layer * personal.LAYER_ID_STEP
            assert base == pos["base"] and base in by_pos and not by_pos[base].get("layer")
        if len(d["char"]) == 1 and pos.get("role") != "mod":
            assert pos["hand"] == active, f"літера {d['char']!r} на вимкненій руці"
            assert pos["finger"].split("_")[1] != "thumb"
    # TLDE (` ~ ' ʼ) однією рукою — без літери: задалеко для мізинця
    assert not any(p.get("key") == "TLDE" for p in derived["positions"])

    # клавіші шару: у файлі ті самі, що в геометрії; кожну можна тримати; Caps — ніколи
    holders = {d["layer_key"]: d["position_id"] for d in data if "layer_key" in d}
    assert holders == derived["layer_keys"]
    assert sorted(holders) == list(range(1, derived["layers"]))
    for layer, pid in holders.items():
        pos = by_pos[pid]
        assert personal.can_hold_layer(pos) and pos.get("keysym") != "Caps_Lock"
        assert pos["hand"] == active
        if not pos["finger"].endswith("thumb"):
            # палець тримає шар — його клавіш на цьому шарі нема
            assert not any(p.get("layer") == layer and p["finger"] == pos["finger"]
                           for p in derived["positions"])

    # шари за частотою: найрідша літера шару частіша за найчастішу наступного (вільні — не рахуються);
    # символи AltGr (ї ґ ') — закріплені за шаром AltGr, поза частотою
    pins = personal.altgr_layer_pins(derived)
    for char, layer in pins.items():
        assert any(d["char"] == char and d.get("layer", 0) == layer for d in data)
    freq = STATISTIC["unigrams"]
    on_layer = {}
    for d in data:
        if len(d["char"]) == 1 and not d.get("is_frozen") and d["char"] not in pins:
            on_layer.setdefault(d.get("layer", 0), []).append(freq.get(d["char"], 0.0))
    for layer in range(1, derived["layers"]):
        if on_layer.get(layer):
            assert min(on_layer[layer - 1]) >= max(on_layer[layer])
    return by_id


@pytest.mark.parametrize("geo,off", ONE_HAND)
def test_one_hand_saved_file_follows_layer_logic(tmp_path, geo, off):
    derived, layout = one_hand(geo, off)
    data = save(layout, derived, tmp_path / "one.json")
    check_one_hand_file(data, derived, geo, off)


@pytest.mark.parametrize("geo,off", ONE_HAND)
def test_one_hand_file_reads_back_to_same_board(tmp_path, geo, off):
    derived, layout = one_hand(geo, off)
    # ручна правка (обмін двох літер основного шару) — має пережити запис і читання
    base = [k for k in layout.keys if not k.layer and len(k.char) == 1 and not k.is_frozen
            and not personal.is_filler(k.char)]
    base[0].char, base[1].char = base[1].char, base[0].char
    path = tmp_path / "one.json"
    data = save(layout, derived, path)
    assert layout_data_problem(data, layout) is None
    back, got = ModesMixin._fit_start_file(geo, off, path, start_layout(geo))
    assert got == path
    assert back.layer_keys == derived["layer_keys"]
    strip = lambda ch: "" if personal.is_filler(ch) else ch   # noqa: E731
    assert ({k.position_id: strip(k.char) for k in back.keys}
            == {k.position_id: strip(k.char) for k in layout.keys})


def test_left_hand_layers_ansi_iso():
    """Лише лівою на звичайній: 3 шари по 15 (ISO — 16) клавіш; шар 3 тримає AltGr (лівий Alt), не Caps."""
    for geo, per in ((ANSI, 15), (ISO, 16)):
        derived, layout = one_hand(geo, "right")
        assert derived["layers"] == 3 and derived["layer_keys"] == {1: 36, 2: 43}
        slots = {}
        for p in derived["positions"]:
            if personal.is_letter_slot(p):
                slots[p.get("layer", 0)] = slots.get(p.get("layer", 0), 0) + 1
        assert slots == {0: per, 1: per, 2: per}
        on3 = [k.char for k in layout.keys if k.layer == 2 and len(k.char) == 1 and not personal.is_filler(k.char)]
        extra = {"'"} - set(personal.movable_chars(start_layout(geo)))     # ANSI: апостроф був лише на AltGr
        assert len(on3) == len(personal.movable_chars(start_layout(geo))) + len(extra) - 2 * per
        assert {"'", "ї", "ґ"} <= set(on3)                               # те, що було на AltGr, — на шарі AltGr
        assert derived["altgr"] == {}                                     # AltGr+літера більше нічого не дає


def test_right_hand_keeps_altgr_symbols():
    """Лише правою AltGr шар не тримає: AltGr-символи лишаються, апострофа-літери не додаємо."""
    derived, layout = one_hand(ANSI, "left")
    assert derived["altgr"] == geometry_config(ANSI)["altgr"] and "altgr_layer" not in derived
    assert "'" not in {k.char for k in layout.keys}


@pytest.mark.parametrize("geo,off,own,other", [(ANSI, "right", 43, 37), (ANSI, "left", 37, 43),
                                               (ISO, "right", 43, 37), (ISO, "left", 37, 43)])
def test_one_hand_keeps_only_own_altgr(tmp_path, geo, off, own, other):
    """Однією рукою — лише AltGr руки, що друкує; у файлі другого AltGr нема, файл читається назад."""
    derived, layout = one_hand(geo, off)
    ids = {p["id"] for p in derived["positions"]}
    assert own in ids and other not in ids
    data = save(layout, derived, tmp_path / "x.json")
    assert other not in {d["position_id"] for d in data}
    check_one_hand_file(data, derived, geo, off)


def test_old_file_with_caps_layer_falls_back_to_altgr(tmp_path):
    """Файл, збережений, коли шар тримав Caps (до 2026-12-21): Caps не береться, шар — на AltGr."""
    derived, layout = one_hand(ANSI, "right")
    data = save(layout, derived, tmp_path / "x.json")
    for d in data:
        d.pop("layer_key", None)
        if d["position_id"] == 40:
            d["layer_key"] = 2
    assert personal.layer_keys_from_data(data) == {2: 40}
    again = personal.derive_geometry(geometry_config(ANSI), personal.HandProfile(disabled="right"), ANSI,
                                     len(personal.movable_chars(start_layout(ANSI))), {2: 40})
    assert again["layer_keys"] == {1: 36, 2: 43}


def test_caps_never_holds_a_layer():
    for geo in (ANSI, ISO):
        caps = next(p for p in geometry_config(geo)["positions"] if p.get("keysym") == "Caps_Lock")
        assert not personal.can_hold_layer(caps)
        for off in personal.HANDS:
            for want in ({1: caps["id"]}, {2: caps["id"]}):
                derived, _ = one_hand(geo, off, want)
                assert caps["id"] not in derived["layer_keys"].values()


def test_two_hands_board_unchanged():
    """Обома руками нічого не міняється: лівого AltGr (43) нема, TLDE — з літерою."""
    for geo in (ANSI, ISO):
        ids = {p["id"] for p in geometry_config(geo)["positions"]}
        assert 43 not in ids and 38 in ids
        assert any(k.position_id == 38 and k.char for k in start_layout(geo).keys)


# ---------------------------------------------------------------- 2. експорт в ОС: розбір назад

@pytest.fixture(scope="module", params=[ANSI, ISO])
def exported(request, tmp_path_factory):
    geo = request.param
    geometry = geometry_config(geo)
    if geo == ANSI:
        chars = export.load_chars(CONFIG_DIR / "layout_standard_A.json")
    else:
        chars = export.chars_from_keys(start_layout(geo).keys)
    out = tmp_path_factory.mktemp(geo)
    paths = {p.suffix: p for p in export.export_all(chars, geometry, out)}
    return SimpleNamespace(geo=geo, km=export.keymap(chars, geometry), paths=paths)


def _from_hex(cell):
    return None if cell == "-1" else chr(int(cell, 16))


def read_klc(path):
    """.klc -> ({xkb: [l1, l2, l3, l4]}, {VK: Cap}, усі скан-коди в LAYOUT)."""
    raw = path.read_bytes()
    assert raw[:2] == b"\xff\xfe"
    text = raw[2:].decode("utf-16-le")
    assert "\r\n" in text and "\n" not in text.replace("\r\n", "")
    layout = text.split("LAYOUT", 1)[1].split("KEYNAME", 1)[0]
    rows = re.findall(r"^([0-9a-f]{2})\t(\w+)\t\t(\d)\t(\S+)\t(\S+)\t(\S+)\t(\S+)\t(\S+)", layout, re.M)
    vk_to_name = {vk: name for name, (_, vk) in {**export.WIN_KEYS, "LSGT": export.LSGT_WIN}.items()}
    km, caps = {}, {}
    for sc, vk, cap, l1, l2, _ctrl, l3, l4 in rows:
        caps[vk] = int(cap)
        if vk in vk_to_name:
            km[vk_to_name[vk]] = [_from_hex(l1), _from_hex(l2), _from_hex(l3), _from_hex(l4)]
    shiftstate = text.split("SHIFTSTATE", 1)[1].split("LAYOUT", 1)[0]
    states = [int(s) for s in re.findall(r"^(\d)\t", shiftstate, re.M)]
    return km, caps, {int(r[0], 16) for r in rows}, states


def test_klc_reads_back(exported):
    km, caps, scancodes, states = read_klc(exported.paths[".klc"])
    want = dict(exported.km)
    if "LSGT" not in want:
        want["LSGT"] = export.LSGT_DEFAULT
    for name, levels in want.items():
        assert km[name] == [c if c is not None else None for c in levels], name
    # лише рівні Shift / Ctrl / AltGr (Ctrl+Alt) — без Kana / SGCaps-трюків
    assert states == [0, 1, 2, 6, 7]
    # службові клавіші не перевизначені: Caps (3a), Alt (38), Tab, Shift, Enter — не в LAYOUT
    assert not scancodes & {0x3A, 0x38, 0x0F, 0x2A, 0x36, 0x1C}
    # Caps Lock — лише регістр: 1 (літера), 5 (і AltGr-літера), 0 (знак); ніякого «шару»
    for name, levels in want.items():
        vk = {**export.WIN_KEYS, "LSGT": export.LSGT_WIN}[name][1]
        expected = 0
        if levels[0].isalpha():
            expected = 1 | (4 if levels[2] and levels[2].isalpha() else 0)
        assert caps[vk] == expected, name


_XKB_NAMES = {v: k for k, v in export.XKB_KEYSYMS.items()}


def _xkb_char(sym):
    if sym == "NoSymbol":
        return None
    if sym in _XKB_NAMES:
        return _XKB_NAMES[sym]
    if re.fullmatch(r"U[0-9A-F]{4,6}", sym):
        return chr(int(sym[1:], 16))
    assert len(sym) == 1, sym
    return sym


def read_xkb(path):
    text = path.read_text(encoding="utf-8")
    km = {}
    for name, kind, syms in re.findall(r'key <(\w+)> \{ type\[Group1\] = "(\w+)", \[ ([^\]]*) \] \};', text):
        levels = [_xkb_char(s.strip()) for s in syms.split(",")]
        km[name] = (levels + [None] * 4)[:4], kind
    return text, km


def test_xkb_reads_back(exported):
    text, km = read_xkb(exported.paths[".xkb"])
    assert set(km) == set(exported.km)
    for name, levels in exported.km.items():
        got, kind = km[name]
        assert got == levels, name
        assert kind == export._xkb_type(levels)
    # жодна службова клавіша не перевизначена: Caps лишається Caps Lock, AltGr — правий Alt
    for key in ("CAPS", "LALT", "RALT", "TAB", "SPCE", "LFSH", "RTSH", "RTRN"):
        assert f"<{key}>" not in text
    assert re.findall(r'include "([^"]+)"', text) == ["level3(ralt_switch)"]
    assert "caps" not in text.lower().replace("caps lock", "")


def read_keylayout(path):
    text = path.read_text(encoding="utf-8")
    plain = re.sub(r"&#x00[01][0-9A-F];", "X", text.replace('version="1.1"', 'version="1.0"', 1))
    root = ET.fromstring(plain.encode())
    selects = {int(s.get("mapIndex")): s.find("modifier").get("keys")
               for s in root.iter("keyMapSelect")}
    maps = {int(m.get("index")): {int(k.get("code")): k.get("output") for k in m.iter("key")}
            for m in root.iter("keyMap")}
    return selects, maps


def test_keylayout_reads_back(exported):
    selects, maps = read_keylayout(exported.paths[".keylayout"])
    assert selects[2] == "caps" and selects[3].startswith("anyOption")
    codes = {**export.MAC_VK, **(export.MAC_ISO_SWAP if "LSGT" in exported.km else {})}
    for name, (l1, l2, l3, l4) in exported.km.items():
        vk = codes[name]
        assert maps[0][vk] == l1, name
        assert maps[1][vk] == (l2 or l1)
        # Caps — лише регістр: велика літера, знак без змін
        assert maps[2][vk] == (l2 if l1.isalpha() else l1)
        assert maps[3][vk] == (l3 or l1)                        # Option = AltGr
        assert maps[4][vk] == (l4 or l3 or l2 or l1)
    assert maps[0][export.MAC_VK["SPCE"]] == " "


def test_readme_lists_altgr_of_geometry(exported):
    readme = exported.paths[".txt"].read_text(encoding="utf-8")
    for letter, extra in geometry_config(exported.geo).get("altgr", {}).items():
        assert f"{letter} → {extra}" in readme


@pytest.mark.parametrize("geo,off", [(ANSI, "left"), (ANSI, "right"), (ISO, "right")])
def test_one_hand_os_export_is_layers_only(tmp_path, geo, off):
    """Однією рукою — лише файли програм, що вміють шари (tests/test_export_layers.py), без .klc / .xkb /
    .keylayout, з якими половини літер нема. Corne без назв фізичних клавіш — без експорту."""
    derived, layout = one_hand(geo, off)
    paths = export.export_all(export.chars_from_keys(layout.keys), derived, tmp_path / "out")
    assert {p.suffix for p in paths} == {".kbd", ".conf", ".txt"} == {p.suffix for p in (tmp_path / "out").iterdir()}
    assert ModesMixin._export_mode(SimpleNamespace(hand_off=off, geometry=derived))
    assert ModesMixin._export_mode(SimpleNamespace(hand_off=None, geometry=geometry_config(geo)))
    corne, keys = one_hand(CORNE, off)
    assert not ModesMixin._export_mode(SimpleNamespace(hand_off=off, geometry=corne))
    with pytest.raises(ValueError):
        export.export_all(export.chars_from_keys(keys.keys), corne, tmp_path / "corne")
    assert not (tmp_path / "corne").exists()


# ---------------------------------------------------------------- вбудований старт однієї руки

@pytest.mark.parametrize("off,typing", [("left", "right"), ("right", "left")])
def test_one_hand_builtin_start_file(tmp_path, monkeypatch, off, typing):
    """Однією рукою на ANSI режим стартує з вбудованого файлу (one_hand_start, збережені автором
    2026-12-22), якщо свого збереженого нема; «↺ За замовчуванням» дає його ж; ISO файлу не має."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    name = geometry_config(ANSI)["one_hand_start"][typing]
    data = json.loads((CONFIG_DIR / name).read_text(encoding="utf-8"))
    want = {d["position_id"]: d["char"] for d in data if d["char"]}
    layout, path = ModesMixin._session_start_layout(ANSI, off)
    assert path is None
    got = {k.position_id: k.char for k in layout.keys if k.char and not personal.is_filler(k.char)}
    assert got == want
    derived, _ = one_hand(ANSI, off)
    assert layout_data_problem(data, layout) is None and layout.layer_keys == derived["layer_keys"]
    assert [k.char for k in ModesMixin.default_layout(ANSI, off).keys] == [k.char for k in layout.keys]
    check_one_hand_file(data, derived, ANSI, off)
    assert "one_hand_start" not in geometry_config(ISO)
