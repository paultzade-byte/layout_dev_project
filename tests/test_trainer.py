"""Тренажер: генератор вправ, рівні, перекладач клавіш, сесія; вікно — з дисплеєм."""
import os
import random
from types import SimpleNamespace
from pathlib import Path

import pytest

from config.main_config import STATISTIC, geometry_config
from core import trainer as T


@pytest.fixture(autouse=True)
def _own_dialog_picks_file(monkeypatch):
    """«Свій текст…» тепер спершу питає вікном (вставити / з файлу); у старих тестах — «З файлу…»,
    далі askopenfilename, як і раніше. Вікно «Літери…» в тестах не відкривається."""
    from uiux.trainer_parts import sources
    monkeypatch.setattr(sources, "ask_own_text", lambda parent, initial="": ("file", None))
    monkeypatch.setattr(sources, "ask_letters", lambda parent, letters, chosen=(): None)


def _chars(geometry_name):
    from uiux.app import start_layout
    return {k.position_id: k.char for k in start_layout(geometry_name).keys}


def test_quotes_and_normalize():
    quotes = T.load_quotes()
    assert len(quotes) >= 50 and all(q["author"] and q["source"].startswith("https://uk.wikisource.org")
                                     for q in quotes)
    assert T.normalize("П’ять — «М'ясо», ʼї!") == "п'ять м'ясо 'ї"
    words = T.quote_words(quotes)
    assert words["сонце"] >= 2 and all(set(w) <= set(T.ALPHABET) for w in words)


@pytest.mark.parametrize("name", ["generic_105_alpha", "corne_42"])
def test_levels_start_from_home_row_and_reach_all(name):
    geometry, chars = geometry_config(name), _chars(name)
    order = T.make_order(chars, geometry, STATISTIC["unigrams"])
    home = {ch for pid, ch in chars.items() if ch in T.ALPHABET
            and next(p for p in geometry["positions"] if p["id"] == pid)["row"] == 1}
    assert set(T.letters_at(order, 0)) == home
    last = T.letters_at(order, T.level_count(order) - 1)
    assert len(last) == len(order) == len(set(order)) and "'" in order
    assert len(T.letters_at(order, 1)) == len(home) + T.STEP
    assert "ґ" in order and set(order) >= set(T.ALPHABET)   # ґ: AltGr (звичайна) / CYR_S (Corne)


@pytest.mark.parametrize("name", ["generic_105_iso", "corne_42"])
def test_one_hand_levels_start_from_base_layer_home_row(name):
    """Однією рукою: перший рівень — домашній ряд основного шару (не шару 2); далі — основний
    шар раніше за шар 2 (там рідші літери, personal.tier_by_frequency)."""
    from core import personal
    layout, _, derived = personal.personal_setup(
        name, personal.Personal(hand=personal.HandProfile(disabled="left")))
    personal.strip_fillers(layout)
    chars = {k.position_id: k.char for k in layout.keys}
    order = T.make_order(chars, derived, STATISTIC["unigrams"])
    layer_of = {k.char: k.layer for k in layout.keys if k.char}
    first = T.letters_at(order, 0)
    assert first and all(layer_of[ch] == 0 for ch in first)
    layers = [layer_of[ch] for ch in order if ch in layer_of]
    assert layers == sorted(layers)


def test_lines_use_only_unlocked_letters_and_focus():
    src = T.WordSource(T.quote_words(T.load_quotes()), STATISTIC["bigrams"], random.Random(3))
    allowed = list("оанівртк")              # мало слів — домішуються псевдослова
    for _ in range(20):
        line = src.line(allowed, "к")
        assert set(line) <= set(allowed) | {" "} and len(line) >= T.LINE_CHARS - 10
    # фокус підсилює нову літеру (порівняння з тим самим набором без фокуса — не залежить від словника)
    focused = sum(src.line(allowed, "к").count("к") for _ in range(40))
    plain = sum(src.line(allowed).count("к") for _ in range(40))
    assert focused > plain * 1.3


def test_translator_physical_keys():
    geometry = geometry_config("generic_105_alpha")
    chars = _chars("generic_105_alpha")
    by_key = {p["key"]: chars[p["id"]] for p in geometry["positions"] if p.get("key")}
    x11 = T.Translator(chars, geometry, "x11")
    win = T.Translator(chars, geometry, "win32")
    mac = T.Translator(chars, geometry, "aqua")
    assert x11.translate(24, "й", 0) == by_key["AD01"]          # фізична Q на ЙЦУКЕН
    assert x11.translate(24, "q", 0) == by_key["AD01"]          # та сама клавіша на QWERTY
    assert win.translate(ord("Q"), "й", 0) == by_key["AD01"]
    assert mac.translate(12, "й", 0) == by_key["AD01"]           # keycode незнайомий — за символом
    assert x11.translate(65, " ", 0) == " " and x11.translate(50, "", 1) is None   # Shift — нічого
    base, extra = next(iter(geometry["altgr"].items()))
    key = next(p["key"] for p in geometry["positions"] if chars[p["id"]] == base)
    assert x11.translate(T._ROWS[key][0], "?", 0x80) == extra
    assert win.translate(T._ROWS[key][1], "?", 0x20000 | 0x4) == extra
    assert T.as_is("’") == "'" and T.as_is("1") is None


def test_session_counts_errors_and_waits():
    s = T.Session("ab")
    assert not s.type("x", 0.0) and s.pos == 0 and s.errors == 1 and s.misses["a"] == 1
    assert s.type("a", 0.5) and s.type("b", 1.0) and s.done
    assert s.accuracy() == pytest.approx(200 / 3) and s.cpm(5.0) == pytest.approx(60.0)   # 1 знак після першого за 1 с


def test_session_letter_stats_and_merge(tmp_path, monkeypatch):
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    s = T.Session("аб ба")
    for ch, t in [("а", 0.0), ("х", 0.1), ("б", 0.3), (" ", 0.5), ("б", 0.7), ("а", 10.0)]:
        s.type(ch, t)
    assert s.done and s.hits == {"а": 2, "б": 1} and s.misses == {"б": 1}   # перша б з помилкою — не hit
    assert s.timed == {"б": 1} and s.time_ms["б"] == pytest.approx(200)   # а після паузи 9.3 с — без часу
    stats = T.merge_stats({}, s)
    T.save_stats("generic_105_alpha", stats)
    assert T.load_stats("generic_105_alpha")["б"] == {"hits": 1, "misses": 1, "ms": 200, "timed": 1}
    assert T.load_stats("corne_42") == {}
    many = {"а": {"hits": 50, "misses": 0, "ms": 5000, "timed": 50},
            "б": {"hits": 40, "misses": 10, "ms": 4000, "timed": 40},
            "в": {"hits": 50, "misses": 0, "ms": 15000, "timed": 50},
            "г": {"hits": 3, "misses": 5, "ms": 0, "timed": 0}}          # замало натискань
    assert [ch for ch, _, _ in T.weak_letters(many)] == ["б", "в", "а"]


def test_level_up_rule():
    assert not T.should_level_up([(200, 99, 41), (210, 99, 43)])
    assert T.should_level_up([(100, 50, 20), (200, 97, 41), (210, 99, 43), (205, 96, 42)])
    assert not T.should_level_up([(200, 97, 41), (210, 94, 43), (205, 96, 42)])      # точність
    assert not T.should_level_up([(150, 97, 41), (210, 99, 43), (205, 96, 42)])      # швидкість скаче
    assert not T.should_level_up([(80, 99, 16), (82, 99, 16), (81, 99, 16)])         # рівно, але повільно
    assert not T.should_level_up([(195, 99, 39), (200, 99, 40), (199, 99, 39.9)])    # у середньому < 40
    assert T.should_level_up([(195, 99, 39), (200, 99, 40), (205, 99, 41)])          # рівно 40


def test_hard_ngrams_lines():
    from config.main_config import load_moves
    from core.scorer import MovementScoringEngine
    from uiux.app import start_layout
    layout = start_layout("generic_105_alpha")
    engine = MovementScoringEngine(layout.keys, load_moves("generic_105_alpha"))
    engine.prepare_statistics(STATISTIC)
    engine.update_layout(layout.keys)
    pen = engine.ngram_penalty("bigrams", 50)
    assert len(pen) == 50 and all(len(g) == 2 for g, _ in pen) and pen[0][1] >= pen[-1][1] > 0
    allowed = list(T.ALPHABET)
    targets = T.hard_targets(pen + engine.ngram_penalty("trigrams", 50), allowed)
    assert len(targets) == T.HARD_TOP and sum(w for _, w in targets) == pytest.approx(1.0)
    src = T.WordSource(T.quote_words(T.load_quotes()), STATISTIC["bigrams"], random.Random(5))
    line = src.ngram_line(targets, allowed)
    assert len(line) >= T.LINE_CHARS - 10 and set(line) <= set(T.ALPHABET) | {" "}
    words = line.split()
    assert sum(any(g in w for g, _ in targets) for w in words) == len(words)   # кожне слово — з поєднанням
    few = T.hard_targets(pen, list("олнзср"))
    assert few and all(set(g) <= set("олнзср") for g, _ in few)



@pytest.mark.parametrize("name", ["generic_105_alpha", "corne_42"])
def test_alternation_and_roll_lines(name):
    geo = geometry_config(name)
    chars = _chars(name)
    fingers = T.key_fingers(chars, geo)
    pos = {p["id"]: p for p in geo["positions"]}
    for pid, ch in chars.items():
        if ch in fingers:
            assert fingers[ch][0] == pos[pid]["hand"] and 1 <= fingers[ch][1] <= 4
    assert all(ch in fingers for ch in T.ALPHABET if ch in chars.values())
    hands = {ch: f[0] for ch, f in fingers.items()}
    a, b = next(c for c in hands if hands[c] == "L"), next(c for c in hands if hands[c] == "R")
    assert T.is_alternation(a + b, fingers) and not T.is_roll(a + b, fingers)
    assert T.alternation_share(a + b + a, fingers) == 1.0 and T.alternation_share(a, fingers) == 0.0
    order = T.make_order(chars, geo, STATISTIC["unigrams"])
    src = T.WordSource(T.quote_words(T.load_quotes()), STATISTIC["bigrams"], random.Random(3))
    for level in (0, T.level_count(order) - 1):
        allowed = T.letters_at(order, level)
        words = T.alternation_words(src.words, fingers, allowed)
        assert words and all(len(w) >= T.ALT_MIN_LEN and set(w) <= set(allowed)
                             and T.alternation_share(w, fingers) >= T.ALT_MIN_SHARE for w, _ in words)
        line = src.alternation_line(allowed, fingers, allowed[-1])
        assert len(line) >= T.LINE_CHARS - 10 and set(line) <= set(allowed) | {" "}
        for w in line.split():          # справжнє слово з переліку або псевдослово зі строгим чергуванням
            assert w in dict(words) or T.alternation_share(w, fingers) == 1.0
        rolls = T.roll_targets(STATISTIC["bigrams"], fingers, allowed)
        assert len(rolls) == T.ROLL_TOP and sum(w for _, w in rolls) == pytest.approx(1.0)
        assert all(T.is_roll(p, fingers) and set(p) <= set(allowed) for p, _ in rolls)
        freq = [STATISTIC["bigrams"][p] for p, _ in rolls]
        assert freq == sorted(freq, reverse=True)
        line = src.ngram_line(rolls, allowed)
        assert all(any(p in w for p, _ in rolls) for w in line.split())
    # одна рука — псевдослова як звичайні, без зациклення
    left = [c for c, f in fingers.items() if f[0] == "L" and c in T.ALPHABET][:5]
    assert src.alternation_line(left, fingers).split()


def test_history_accepts_new_modes():
    recs = [T.history_record(300.0, 97.0, m, 50, now=1.0) for m in ("alternation", "rolls")]
    assert [r["mode"] for r in T.clean_history(recs)] == ["alternation", "rolls"]


def test_classics_and_weak_weighting():
    quotes = T.load_quotes()
    rng = random.Random(1)
    q = T.pick_quote(quotes, T.ALPHABET, rng)
    text = T.quote_text(q)
    assert set(text) <= set(T.ALPHABET) | {" "} and "  " not in text and not text.startswith("'")
    assert T.pick_quote(quotes, T.ALPHABET, rng, last=q) is not q
    assert T.pick_quote(quotes, "абв", rng) is None
    src = T.WordSource(T.quote_words(quotes), STATISTIC["bigrams"], random.Random(2))
    allowed = list(T.ALPHABET)
    count = lambda weak: sum(line.count("ш") for line in (src.line(allowed, weak=weak) for _ in range(40)))
    assert count(["ш"]) > count([])


def test_quote_caps_punct_and_shift():
    q = {"text": "Ой не даром! Знать, сумління: „Кривдив“ — п’ять …"}
    assert T.quote_text(q) == "ой не даром знать сумління кривдив п'ять"
    assert T.quote_text(q, caps=True) == "Ой не даром Знать сумління Кривдив п'ять"
    assert T.quote_text(q, punct=True) == 'ой не даром! знать, сумління: "кривдив" - п\'ять...'
    geometry = geometry_config("generic_105_alpha")
    chars = _chars("generic_105_alpha")
    x11 = T.Translator(chars, geometry, "x11")
    by_key = {p["key"]: chars[p["id"]] for p in geometry["positions"] if p.get("key")}
    assert x11.translate(24, "й", T.SHIFT_MASK) == by_key["AD01"].upper()
    assert x11.translate(10, "1", T.SHIFT_MASK) == "!" and x11.translate(20, "-", 0) == "-"
    assert x11.translate(11, "2", T.SHIFT_MASK) == '"'
    comma = next(k for k, ch in by_key.items() if ch == ",")
    assert x11.translate(T._ROWS[comma][0], "?", T.SHIFT_MASK) == ";"
    assert T.fit("Ж", caps=False) == "ж" and T.fit("Ж", caps=True) == "Ж"
    assert T.as_is("—") == "-" and T.as_is("«") == '"' and T.as_is("Ж") == "Ж"


def test_own_text_file_and_chunks(tmp_path):
    f = tmp_path / "мій.txt"
    f.write_bytes("Перше речення. Друге — довше: «так»! Latin 42.\n".encode("cp1251") * 20)
    text = T.read_text_file(f)
    assert text.startswith("Перше речення.")
    chunks = T.text_chunks(text, punct=True, caps=True)
    assert len(chunks) > 3 and all(len(c) <= T.OWN_CHARS for c in chunks)
    assert "".join(chunks).count("Latin") == 0 and "!." not in " ".join(chunks)
    assert " ".join(T.text_chunks(text)).split() == T.normalize(text.replace("Latin", "")).split()


tk = pytest.importorskip("tkinter")
needs_display = pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt",
                                   reason="немає дисплея (xvfb-run)")


@needs_display
def test_trainer_window_types_through_translator(tmp_path, monkeypatch):
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        tw = ui.on_train()
        root.update()
        assert tw.win.grab_current() is not None and tw.translate
        pos_of = {ch: p for p in tw.geometry["positions"] if p.get("key")
                  for ch in [tw.chars[p["id"]]]}
        if tw.translator.windowing != "x11":
            pytest.skip("перевірка keycode — для X11")
        for _ in range(12):                       # перші 12 знаків рядка — через фізичні клавіші
            ch = tw.session.text[tw.session.pos]
            code = 65 if ch == " " else T._ROWS[pos_of[ch]["key"]][0]
            tw._on_key(SimpleNamespace(keysym="x", keycode=code, char="?", state=0))
        assert tw.session.pos == 12 and tw.session.errors == 0
        tw._on_key(SimpleNamespace(keysym="x", keycode=65, char=" ", state=0)
                   if tw.session.text[12] != " " else SimpleNamespace(keysym="x", keycode=24, char="", state=0))
        assert tw.session.errors == 1 and tw.session.pos == 12
        tw.scale.set(2)
        root.update()
        assert len(tw.allowed) == len(T.letters_at(tw.order, 0)) + 2 * T.STEP
        tw._set_mode("ngrams")
        assert tw.hard_ngrams and any(g in tw.session.text for g, _ in T.hard_targets(tw.hard_ngrams, tw.allowed))
        tw._set_mode("alternation")
        words = tw.session.text.split()
        assert words and set(tw.session.text) <= set(tw.allowed) | {" "}
        assert sum(T.alternation_share(w, tw.fingers) >= T.ALT_MIN_SHARE for w in words) >= len(words) // 2
        tw._set_mode("rolls")
        rolls = T.roll_targets(tw.source.bigrams, tw.fingers, tw.allowed)
        assert rolls and all(any(p in w for p, _ in rolls) or w[:2] in dict(rolls) for w in tw.session.text.split())
        assert rolls[0][0] in tw.letters_label["text"]
        tw._set_mode("quotes")
        assert tw.quote and tw.session.text == T.quote_text(tw.quote) and str(tw.scale["state"]) == "disabled"
        assert tw.quote["author"] in tw._text_tip()
        tw.caps.set(True); tw.punct.set(True)
        tw._new_line()
        assert tw.session.text == T.quote_text(tw.quote, True, True)
        h, size, width = int(tw.text_box["height"]), tw.text_size, int(tw.board["width"])
        tw._resize("text", +1); tw._resize("board", -1)
        assert tw.text_size > size and int(tw.board["width"]) < width and int(tw.text_box["height"]) > h
        root.update()
        assert tw.text.dlineinfo(f"1.{len(tw.session.text) - 1}") is not None   # кінець тексту видно
        own = tmp_path / "own.txt"
        own.write_text("Свій текст для тренування. " * 30, encoding="utf-8")
        monkeypatch.setattr("tkinter.filedialog.askopenfilename", lambda **kw: str(own))
        tw._set_mode("own")
        assert tw.mode == "own" and tw.session.text == tw.own_chunks[0]
        tw._new_line(advance=True)
        assert tw.own_idx == 1 and tw.session.text == tw.own_chunks[1] and "own.txt" in tw._text_tip()
        tw._set_mode("ngrams")
        tw.close()
        from config import settings
        assert settings.load()["trainer_levels"]["generic_105_alpha"] == 2
        assert settings.load()["trainer_mode"] == "ngrams"
        assert settings.load()["trainer_own_pos"][str(own)] == 1
        assert sum(r["hits"] for r in T.load_stats("generic_105_alpha").values()) >= 8   # 12 знаків, слова від 2 літер — ≥ 8 літер
    finally:
        root.destroy()


@needs_display
def test_trainer_settings_keep_quote_and_own_place(tmp_path, monkeypatch):
    """«Великі» / «Розділові», «− +», переклад, рівень — та сама цитата в новому вигляді з початку;
    нова — лише «Інший рядок» / дописана / вхід у «Класику»; у «Своєму тексті» — те саме місце."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        tw = ui.on_train()
        root.update()
        tw._set_mode("quotes")
        quote = tw.quote
        assert quote

        def same(caps, punct):
            assert tw.quote is quote and tw.caps.get() is caps and tw.punct.get() is punct
            assert tw.session.text == T.quote_text(quote, caps, punct) and tw.session.pos == 0

        tw.session.type(tw.session.text[0], 0.0)        # почали набір — зміна вигляду починає з нуля
        tw.check_caps.invoke(); root.update()
        same(True, False)
        tw.check_punct.invoke(); root.update()
        same(True, True)
        tw.check_caps.invoke(); root.update()
        same(False, True)
        tw._resize("text", +1); tw._resize("board", -1); tw._resize("text", -1); tw._resize("board", +1)
        root.update()
        same(False, True)
        tw._toggle_translate(); tw._toggle_translate(); root.update()
        same(False, True)
        tw._toggle_auto(); tw._toggle_auto()
        tw.scale.set(1); tw._on_level(1); root.update()
        same(False, True)
        tw._set_mode("quotes")                           # повторний клік по «Класиці»
        same(False, True)
        tw._new_line(advance=True)                       # «Інший рядок»
        assert tw.quote is not quote and tw.session.text == T.quote_text(tw.quote, False, True)
        quote = tw.quote
        for ch in tw.session.text:                       # дописали цитату -> нова
            tw.session.type(ch, 0.0)
        tw._new_line(advance=True)
        assert tw.quote is not quote
        quote = tw.quote
        tw._set_mode("words"); tw._set_mode("quotes")    # вхід у «Класику» з іншого режиму
        assert tw.quote is not quote

        own = tmp_path / "own.txt"
        own.write_text("Свій текст для тренування, ось! Ще речення тут. " * 40, encoding="utf-8")
        monkeypatch.setattr("tkinter.filedialog.askopenfilename", lambda **kw: str(own))
        tw._set_mode("own")
        for _ in range(5):
            tw._new_line(advance=True)
        letters = lambda chunks, i: sum(ch.isalpha() for c in chunks[:i] for ch in c)
        for check in (tw.check_punct, tw.check_caps, tw.check_punct):
            start = letters(tw.own_chunks, tw.own_idx)
            check.invoke(); root.update()
            assert tw.session.text == tw.own_chunks[tw.own_idx] and tw.session.pos == 0
            i = tw.own_idx                               # уривок, де те саме місце тексту
            assert i > 0 and letters(tw.own_chunks, i) <= start < letters(tw.own_chunks, i + 1)
        from config import settings
        assert settings.load()["trainer_own_pos"][str(own)] == tw.own_idx
        tw.close()
    finally:
        root.destroy()


@needs_display
def test_own_text_follows_checks_changed_in_other_mode_and_reopen(tmp_path, monkeypatch):
    """«Великі» / «Розділові», змінені в іншому режимі, діють і на «Свій текст» (а не старі
    уривки); місце в тексті — те саме, і після повторного відкриття тренажера."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        tw = ui.on_train()
        root.update()
        own = tmp_path / "own.txt"
        own.write_text("Свій текст для тренування, ось! Ще речення тут. " * 40, encoding="utf-8")
        monkeypatch.setattr("tkinter.filedialog.askopenfilename", lambda **kw: str(own))
        tw._set_mode("own")
        for _ in range(4):
            tw._new_line(advance=True)
        letters = lambda chunks, i: sum(ch.isalpha() for c in chunks[:i] for ch in c)
        start = letters(tw.own_chunks, tw.own_idx)
        tw._set_mode("quotes")
        tw.check_caps.invoke(); tw.check_punct.invoke(); root.update()
        tw._set_mode("own")
        assert tw.own_chunks == T.text_chunks(T.read_text_file(own), True, True)
        assert tw.session.text == tw.own_chunks[tw.own_idx]
        i = tw.own_idx
        assert letters(tw.own_chunks, i) <= start < letters(tw.own_chunks, i + 1)
        tw.close()
        root.update()
        tw = ui.on_train()                              # знову відкрили — той самий уривок
        root.update()
        assert tw.mode == "own" and tw.own_idx == i and tw.session.text == tw.own_chunks[i]
        tw.close()
    finally:
        root.destroy()


def test_same_place_edge_cases():
    chunks = ["аб вг", "-", "де", "єж"]
    assert T.same_place([], 0, chunks) == 0 and T.same_place(chunks, 0, []) == 0
    assert T.same_place(chunks, 1, ["абвг", "деєж"]) == 1        # уривок без літер -> де наступна
    assert T.same_place(chunks, 1, ["абвгд", "еєж"]) == 0        # ... а «д» — ще в першому
    assert T.same_place(chunks, 3, ["абвгдеєж"]) == 0
    assert T.same_place(chunks, 99, ["аб", "вг"]) == 1           # індекс за межами -> останній


def test_same_place_maps_chunk_by_letters():
    text = "Перше речення тут. Друге, довше речення! Третє? " * 30
    plain, punct = T.text_chunks(text), T.text_chunks(text, punct=True)
    letters = lambda chunks, i: sum(ch.isalpha() for c in chunks[:i] for ch in c)
    assert len(plain) != len(punct)                     # межі уривків різні
    for old, new in ((plain, punct), (punct, plain)):
        for i in range(len(old)):                       # новий уривок містить початок старого
            j, start = T.same_place(old, i, new), letters(old, i)
            assert letters(new, j) <= start < letters(new, j + 1)


def test_comma_and_period_unlock_by_level_and_follow_words():
    geometry, chars = geometry_config("generic_105_alpha"), _chars("generic_105_alpha")
    order = T.make_order(chars, geometry, STATISTIC["unigrams"])
    on_board = set(chars.values()) & set(T.WORD_PUNCT)
    assert on_board and on_board <= set(order)                       # повзунок до них доходить
    assert not on_board & set(T.letters_at(order, 0))                # але не з першого рівня
    src = T.WordSource(T.quote_words(T.load_quotes()), STATISTIC["bigrams"], random.Random(5))
    lines = [src.line(list("оанівртк,."), ",") for _ in range(30)]
    text = " ".join(lines)
    assert text.count(",") > text.count(".") > 0
    assert all(w.rstrip(",.") and not set(w.rstrip(",.")) & set(",.") for w in text.split())
    assert "," not in " ".join(src.line(list("оанівртк"), "к") for _ in range(10))


def test_key_outputs_light_shifted_and_altgr():
    assert T.key_outputs(".", {}) == {".", ":"}
    assert T.key_outputs("г", {"г": "ґ"}) == {"г", "ґ"}


@needs_display
def test_auto_level_up_raises_by_one(tmp_path, monkeypatch):
    """QA 2026-11-26: «Сам підвищуй» піднімав на +2 (scale.set уже викликає _on_level)."""
    import tkinter as tk
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        tw = ui.on_train()
        root.update()
        tw._set_mode("words")
        tw.translate, tw.auto_level = False, True
        monkeypatch.setattr(T, "should_level_up", lambda lines: True)
        start = tw.level
        for ch in tw.session.text:
            tw._on_key(SimpleNamespace(keysym="x", keycode=0, char=ch, state=0))
        root.update()
        assert tw.level == start + 1
        assert int(float(tw.scale.get())) == start + 1
        tw.close()
    finally:
        root.destroy()


def test_weak_letters_count_misses_too():
    """QA 2026-11-26: відбір ішов за hits < MIN_SAMPLES -> літера з 5 влучаннями і 20
    помилками (найслабша) випадала."""
    stats = {"а": {"hits": 5, "misses": 20, "ms": 0, "timed": 0},
             "б": {"hits": T.MIN_SAMPLES, "misses": 0, "ms": 0, "timed": 0},
             "в": {"hits": 2, "misses": 2, "ms": 0, "timed": 0}}
    weak = T.weak_letters(stats)
    assert [ch for ch, _, _ in weak] == ["а", "б"]
    assert weak[0][1] == pytest.approx(20.0)


def test_own_text_over_limit_cut_mid_letter_stays_utf8(tmp_path, monkeypatch):
    """QA 2026-11-26: межа OWN_MAX_BYTES розрізала літеру -> utf-8 падав і текст читався як cp1251."""
    monkeypatch.setattr(T.quotes, "OWN_MAX_BYTES", 101)   # константа — у core/trainer/quotes.py
    path = tmp_path / "big.txt"
    path.write_text("ї" * 200, encoding="utf-8")       # 2 байти на літеру: 101 ріже посередині
    assert T.read_text_file(path) == "ї" * 50
    old = tmp_path / "old.txt"
    old.write_bytes("Старий файл".encode("cp1251"))
    assert T.read_text_file(old) == "Старий файл"


def test_load_stats_drops_broken_records(tmp_path, monkeypatch):
    """QA 2026-11-26: битий запис у trainer_stats.json (літера не dict, hits рядком) валив
    тренажер — load_stats перевіряв лише верхній рівень."""
    import json
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    good = {"hits": 30, "misses": 2, "ms": 6000, "timed": 30}
    (tmp_path / T.STATS_FILE).write_text(json.dumps({"corne_42": {
        "а": good, "б": 5, "в": {"hits": "10", "misses": 0}, "г": None, "ґ": {"hits": True},
        "д": {"hits": 12}, "е": {"hits": float("inf")}, "є": {"ms": float("nan")}}}), encoding="utf-8")
    stats = T.load_stats("corne_42")
    assert stats == {"а": good, "д": {"hits": 12, "misses": 0, "ms": 0, "timed": 0}}
    T.weak_letters(stats)
    s = T.Session("аб")
    s.type("а", 1.0); s.type("б", 1.2)
    T.merge_stats(stats, s)
    assert stats["а"]["hits"] == 31


def test_load_quotes_other_structure_and_broken_quotes(tmp_path):
    """QA 2026-11-26: файл цитат [] чи null -> AttributeError; цитати без тексту не відкидались,
    без author / work -> KeyError у тултіпах."""
    import json
    path = tmp_path / "q.json"
    for data in ([], None, {"quotes": None}, {"quotes": {"text": "а"}}, "рядок"):
        path.write_text(json.dumps(data), encoding="utf-8")
        assert T.load_quotes(path) == []
    path.write_text(json.dumps({"quotes": [
        {"text": "Без автора."}, {"author": "Хтось", "work": 5, "text": "Твір числом."},
        {"author": "Без тексту"}, {"text": 7}, {"text": "  "}, None, "рядок",
        {"author": "А", "work": "Б", "text": "Повна."}]}), encoding="utf-8")
    quotes = T.load_quotes(path)
    assert [q["text"] for q in quotes] == ["Без автора.", "Твір числом.", "Повна."]
    assert [T.quote_source(q) for q in quotes] == ["", "Хтось", "А — «Б»"]


@needs_display
def test_bad_saved_level_and_own_pos_fall_back(tmp_path, monkeypatch):
    """QA 2026-11-26: від'ємний / завеликий / нечисловий рівень із settings не обрізався,
    trainer_own_pos зі значенням-рядком -> TypeError, trainer_own_file не рядком -> TypeError."""
    import tkinter as tk
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from config import settings
    from uiux import app as A
    own = tmp_path / "own.txt"
    own.write_text("Свій текст для тренування. " * 30, encoding="utf-8")
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        for saved, expected in ((-3, 0), (10 ** 6, "max"), ("2", 0), (None, 0), (True, 0), (1.5, 0)):
            settings.save(trainer_levels={"generic_105_alpha": saved}, trainer_mode="words")
            tw = ui.on_train()
            root.update()
            top = tw.levels - 1
            assert tw.level == (top if expected == "max" else expected)
            assert int(float(tw.scale.get())) == tw.level
            tw.close()
        settings.save(trainer_levels=[1, 2], trainer_mode="own", trainer_own_file=str(own),
                      trainer_own_pos={str(own): "1"})
        tw = ui.on_train()
        root.update()
        assert tw.level == 0 and tw.mode == "own" and tw.own_idx == 0
        tw._new_line(advance=True)
        assert settings.load()["trainer_own_pos"][str(own)] == 1
        tw.close()
        settings.save(trainer_own_pos=["x"])
        tw = ui.on_train()
        root.update()
        assert tw.mode == "own" and tw.own_idx == 0
        tw.close()
        # trainer_own_file не рядок -> «Слова» (open(5) читав би й закривав дескриптор 5)
        for bad in (["x"], {"a": 1}, "", 5):
            settings.save(trainer_own_file=bad, trainer_mode="own")
            tw = ui.on_train()
            root.update()
            assert tw.mode == "words" and tw.own_file is None
            monkeypatch.setattr("tkinter.filedialog.askopenfilename", lambda **kw: "")
            assert tw._choose_own() is False          # «Свій текст…» — без Path(5).parent
            tw.close()
        settings.save(trainer_own_file=str(own), trainer_mode="own")
        tw = ui.on_train()
        root.update()
        tw._on_level(1)                          # у «Своєму тексті» повзунок вимкнено
        assert settings.load()["trainer_levels"] == {"generic_105_alpha": 1}
        tw.close()
    finally:
        root.destroy()


def test_translator_caps_lock_like_os():
    """QA 2026-11-26: Caps Lock у «перекладати» ігнорувався (перевірявся лише Shift).
    Caps — як Shift для літер (Shift+Caps — мала), цифри й розділові — без змін; на AltGr —
    лише якщо там теж літера (як .klc / xkb з експорту)."""
    geometry = geometry_config("generic_105_alpha")
    chars = _chars("generic_105_alpha")
    for windowing, code in (("x11", 0), ("win32", 1)):
        tr = T.Translator(chars, geometry, windowing)
        caps, shift = T.LOCK_MASK, T.SHIFT_MASK
        altgr = 0x80 if windowing == "x11" else 0x20000 | 0x4
        letter_key = next(k for k, l in tr.levels.items() if l[0].isalpha() and not l[2])
        letter = tr.levels[letter_key][0]
        press = lambda key, state: tr.translate(T._ROWS[key][code], "?", state)
        assert press(letter_key, caps) == letter.upper()
        assert press(letter_key, caps | shift) == letter
        assert press("AE01", caps) == tr.levels["AE01"][0]          # цифра — без Shift
        assert press("AE01", caps | shift) == tr.levels["AE01"][1]
        other = next(k for k, l in tr.levels.items() if not l[0].isalpha() and not k.startswith("AE"))
        assert press(other, caps) == tr.levels[other][0]          # розділовий — як без Caps
        alt_key = next(k for k, l in tr.levels.items() if l[0].isalpha() and l[2] and l[2].isalpha())
        assert press(alt_key, caps | altgr) == tr.levels[alt_key][3]
        assert press(alt_key, caps | shift | altgr) == tr.levels[alt_key][2]
    # macOS: keyMapSelect «anyShift caps?» — Shift+Caps дає Shift-мапу (велику), як і система
    mac = T.Translator(chars, geometry, "aqua")
    by_char = lambda key, state: mac.translate(0, T._ROWS[key][2], state)
    letter_key = next(k for k, l in mac.levels.items() if l[0].isalpha() and T.BY_CHAR[T._ROWS[k][2]] == k)
    letter = mac.levels[letter_key][0]
    assert by_char(letter_key, T.LOCK_MASK) == letter.upper()
    assert by_char(letter_key, T.LOCK_MASK | T.SHIFT_MASK) == letter.upper()
    assert by_char(letter_key, T.SHIFT_MASK) == letter.upper() and by_char(letter_key, 0) == letter
    assert by_char("AE01", T.LOCK_MASK) == mac.levels["AE01"][0]


@needs_display
def test_nav_prev_restart_next(tmp_path, monkeypatch):
    """← ↻ →: «Класика» ходить по історії цитат, ↻ — той самий текст з початку в усіх режимах."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        tw = ui.on_train()
        root.update()
        tw._set_mode("quotes")
        q1 = tw.quote
        assert tw.button_prev.cget("state") == "disabled"
        tw._go(+1); q2 = tw.quote
        tw._go(+1); q3 = tw.quote
        assert q1 is not q2 and q2 is not q3
        assert tw.button_prev.cget("state") == "normal"
        tw._go(-1); assert tw.quote is q2
        tw._go(-1); assert tw.quote is q1 and tw.button_prev.cget("state") == "disabled"
        tw._go(-1); assert tw.quote is q1                 # далі назад нема
        tw._go(+1); assert tw.quote is q2                 # вперед — по історії
        tw.session.type(tw.session.text[0], 0.0)
        tw._go(0); assert tw.quote is q2 and tw.session.pos == 0
        tw._go(+1); tw._go(+1); assert tw.quote is not q3 or len(tw.quote_hist) == 4

        tw._set_mode("words")
        text = tw.session.text
        tw.session.type(text[0], 0.0)
        tw._go(0); assert tw.session.text == text and tw.session.pos == 0
        tw._go(-1); assert tw.session.text == text        # у «Словах» назад нема
        tw._go(+1); assert tw.session.text != text

        own = tmp_path / "own.txt"
        own.write_text("Свій текст для тренування, ось! Ще речення тут. " * 40, encoding="utf-8")
        monkeypatch.setattr("tkinter.filedialog.askopenfilename", lambda **kw: str(own))
        tw._set_mode("own")
        tw._go(+1); tw._go(+1); assert tw.own_idx == 2
        tw._go(-1); assert tw.own_idx == 1 and tw.session.text == tw.own_chunks[1]
        tw._go(0); assert tw.own_idx == 1
        tw.close()
    finally:
        root.destroy()


def tw_sizes():
    from uiux.trainer import TEXT_SIZES
    return TEXT_SIZES


@needs_display
def test_window_does_not_jump(tmp_path, monkeypatch):
    """Вікно з'являється одразу на місці, а в «Класиці» висота тексту не міняється від цитати
    до цитати (схема під текстом не стрибає)."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        tw = ui.on_train()
        root.update()
        assert tw.win.winfo_ismapped()
        tw._set_mode("quotes")
        root.update()
        heights = set()
        for _ in range(30):
            tw._go(+1)
            root.update()
            heights.add((tw.win.winfo_height(), tw.text_lines))
        assert len(heights) == 1
        longest = max(tw._count_lines(T.quote_text(q, False, False)) for q in tw.quotes
                      if not T.missing_letters(q, tw.order))
        assert tw.text_lines == max(2, longest)
        # кожен розмір тексту — швидко (було ~20 с: міряли шрифтом, якого ще не мав віджет)
        import time
        for step in [+1] * len(tw_sizes()) + [-1] * len(tw_sizes()):
            t = time.perf_counter()
            tw._resize("text", step)
            root.update()
            assert time.perf_counter() - t < 2
        tw.close()
    finally:
        root.destroy()


@needs_display
def test_window_height_same_in_every_mode(tmp_path, monkeypatch):
    """Баг 2026-12-13: «Слова» / «Поєднання» мали 2 рядки тексту, «Класика» й «Свій текст» — 4,
    і вікно при перемиканні режимів міняло висоту (схема під текстом скакала)."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    own = tmp_path / "own.txt"
    own.write_text(" ".join(["пам'ять фронт подвір'я телефон"] * 200), encoding="utf-8")
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        tw = ui.on_train()
        assert tw._load_own(str(own))
        sizes = set()
        for mode in ["words", "ngrams", "alternation", "rolls", "quotes", "own", "words", "quotes"]:
            tw._set_mode(mode)
            root.update()
            sizes.add((tw.win.winfo_height(), tw.text_lines))
        assert len(sizes) == 1
        tw.close()
    finally:
        root.destroy()


@needs_display
@pytest.mark.parametrize("geometry_name", ["generic_105_alpha", "dactyl"])
def test_window_size_steady_while_typing(tmp_path, monkeypatch, geometry_name):
    """Баг 2026-12-05: під час друку вікно міняло ширину (рядок швидкості «Швидкість…» /
    «Останній рядок…» — 208 / 242 px) і висоту (з'являвся рядок «Сесія»), а в «Поєднаннях»
    текст між рядками ріс з 2 до 3 рядків. Розмір вікна — сталий у межах режиму."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves(geometry_name), geometry_name=geometry_name)
        root.update()
        tw = ui.on_train()
        root.update()
        tw.translate, tw.auto_level = False, False
        key = lambda ch: tw._on_key(SimpleNamespace(keysym="x", keycode=0, char=ch, state=0))
        for mode in ("words", "ngrams", "rolls", "quotes"):
            tw._set_mode(mode)
            tw.win.update_idletasks()
            sizes = {(tw.win.winfo_reqwidth(), tw.win.winfo_reqheight())}
            for _ in range(3):
                for i, ch in enumerate(tw.session.text):
                    key(ch)
                    if i % 7 == 0:
                        key("\x01" if ch != "\x01" else "\x02")   # і помилки (не з алфавіту — пропуск)
                    tw.win.update_idletasks()
                    sizes.add((tw.win.winfo_reqwidth(), tw.win.winfo_reqheight()))
            assert len(sizes) == 1, (mode, sizes)
        # довгий список слабких літер не розширює вікно
        width = tw.win.winfo_reqwidth()
        tw.weak_label.config(text="Слабкі літери: " + " · ".join(["ї 55% 1234 мс"] * 12))
        tw.win.update_idletasks()
        assert tw.win.winfo_reqwidth() == width
        tw.close()
    finally:
        root.destroy()


@needs_display
def test_new_line_shows_last_result_and_forgives_trailing_space(tmp_path, monkeypatch):
    """QA 2026-11-29: після рядка зверху було «0 зн/хв · 0%» — показувало новий рядок,
    а пробіл «за інерцією» після останнього слова йшов у нього помилкою."""
    import tkinter as tk
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        tw = ui.on_train()
        root.update()
        tw._set_mode("words")
        tw.translate, tw.auto_level = False, False
        key = lambda ch: tw._on_key(SimpleNamespace(keysym="x", keycode=0, char=ch, state=0))
        for ch in tw.session.text:
            key(ch)
        assert tw.session.pos == 0 and len(tw.done_lines) == 1
        assert tw.stats_label.cget("text").startswith("Останній рядок:")
        key(" ")                                   # зайвий пробіл — не помилка
        assert tw.session.errors == 0
        key(" ")                                   # другий — уже помилка
        assert tw.session.errors == 1
        assert tw.stats_label.cget("text").startswith("Швидкість: 0 зн/хв · 0 сл/хв · Точність: 0%")
        tw.close()
    finally:
        root.destroy()


@needs_display
def test_phone_window_qr_url_and_stats_import(tmp_path, monkeypatch):
    """«Телефон»: QR з розкладкою (і статистикою), вставка коду з телефона — окремо від своїх,
    повторна вставка не подвоює; неповна Corne — посилання без розкладки."""
    import tkinter as tk
    from core import layout_codec as codec, trainer
    from uiux import app as A, phone
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        tw = ui.on_train()
        root.update()
        tw.stats = {"а": {"hits": 30, "misses": 3, "ms": 4000, "timed": 20}}
        pw = phone.open_phone(tw)
        root.update()
        assert pw.qr.cget("image"), "QR не намальовано"
        found = codec.parse_pasted(pw.url_text)
        assert found["layout"]["b"] == [tw.chars[p["id"]] for k in codec.KEYS
                                        for p in tw.geometry["positions"] if p.get("key") == k]
        assert found["stats"]["s"]["а"] == [30, 3, 4000, 20]
        pw.with_stats.set(False)
        pw._refresh()
        assert "&S=" not in pw.url_text
        # з телефона
        code = codec.encode_stats(codec.stats_payload({"б": {"hits": 50, "misses": 10, "ms": 0, "timed": 0}},
                                                      "abcdef01", "Телефон"))
        for _ in range(2):
            pw.entry.insert(0, code)
            pw._import()
        imported = trainer.load_imported("generic_105_alpha")
        assert imported["abcdef01"]["s"]["б"]["hits"] == 50
        assert trainer.combined_stats(tw.stats, tw.imported)["б"]["hits"] == 50     # не 100
        assert "б" not in trainer.load_stats("generic_105_alpha")                     # свої окремо
        pw.entry.insert(0, "сміття")
        pw._import()                                                                   # без винятку
        pw.close()
        tw.close()
        tw.geometry, tw.geometry_name = geometry_config("corne_42"), "corne_42"
        tw.chars = {}                                   # неповна Corne — лише статистика
        url, has_layout = phone.phone_url(tw, True)
        assert not has_layout and "#S=" in url and "#L=" not in url
    finally:
        root.destroy()


def test_fit_on_screen():
    """Позиція вікна: влазить — без змін; біля правого / нижнього краю — зсув усередину
    (з запасом знизу); вище / ширше за екран — притиснуте до лівого / верхнього краю."""
    from uiux.widgets import fit_on_screen
    assert fit_on_screen(100, 100, 400, 300, 1920, 1080, 40) == (100, 100)
    assert fit_on_screen(1800, 900, 400, 300, 1920, 1080, 40) == (1520, 740)
    assert fit_on_screen(-50, -20, 400, 300, 1920, 1080, 40) == (0, 0)
    assert fit_on_screen(100, 500, 400, 1200, 1920, 1080, 40) == (100, 0)
    assert fit_on_screen(300, 0, 2500, 300, 1920, 1080, 40) == (0, 0)
    # тренажер на основному моніторі біля краю — обрізаємо; на другому (Windows: поза sw×sh,
    # зокрема ліворуч / вище з від'ємними координатами) — лишаємо по центру тренажера
    assert fit_on_screen(1800, 900, 400, 300, 1920, 1080, 40, anchor=(1900, 1000)) == (1520, 740)
    assert fit_on_screen(2500, 300, 400, 300, 1920, 1080, 40, anchor=(2700, 450)) == (2500, 300)
    assert fit_on_screen(-1500, 200, 400, 300, 1920, 1080, 40, anchor=(-1300, 350)) == (-1500, 200)
    assert fit_on_screen(300, -900, 400, 300, 1920, 1080, 40, anchor=(500, -750)) == (300, -900)
    # точка прив'язки: тренажер хоч частково на основному екрані -> на екрані (притиснути);
    # цілком на іншому моніторі -> поза ним (CI Windows 2026-11-30: центр на 11 px нижче краю)
    from types import SimpleNamespace
    from uiux.widgets import _anchor
    scr = SimpleNamespace(winfo_screenwidth=lambda: 1024, winfo_screenheight=lambda: 768)
    assert _anchor(scr, 0, 700, 900, 160) == (512, 700)
    assert _anchor(scr, 1100, 100, 600, 400) == (1100, 384)
    assert _anchor(scr, -800, 100, 600, 400) == (-201, 384)


@needs_display
def test_phone_window_fits_screen(tmp_path, monkeypatch):
    """«Телефон»: вікно цілком на екрані (навіть на низькому — QR дрібнішає) і по центру тренажера по x."""
    import tkinter as tk
    from uiux import app as A, phone, widgets
    from uiux.theme import px
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        tw = ui.on_train()
        root.update()
        sh = root.winfo_screenheight()
        # тренажер біля нижнього краю (центр ще на екрані, інакше це «інший монітор»)
        tw.win.geometry(f"+0+{max(0, sh - tw.win.winfo_height() // 2 - 20)}")
        root.update()
        pw = phone.open_phone(tw)
        root.update()
        win = pw.win
        x, y = win.winfo_rootx(), win.winfo_rooty()
        w, h = win.winfo_width(), win.winfo_height()
        assert x >= 0 and y >= 0
        assert x + w <= root.winfo_screenwidth()
        assert y + h <= sh - px(widgets.SCREEN_BOTTOM) + px(widgets.TITLE_BAR)
        if w < root.winfo_screenwidth():
            assert abs((x + w / 2) - (tw.win.winfo_rootx() + tw.win.winfo_width() / 2)) <= px(40) \
                or x == 0 or x + w == root.winfo_screenwidth()
        full = pw.win.winfo_reqheight()
        pw.close()
        # тренажер наполовину за нижнім краєм (центр поза екраном) — «Телефон» однаково на екрані
        tw.win.geometry(f"+0+{sh - tw.win.winfo_height() // 3}")
        root.update()
        pw = phone.open_phone(tw)
        root.update()
        assert pw.win.winfo_rooty() >= 0
        assert pw.win.winfo_rooty() + pw.win.winfo_height() <= sh - px(widgets.SCREEN_BOTTOM) + px(widgets.TITLE_BAR)
        pic = pw._photo.height()
        spare = pw._qr_border == 4        # низький екран (CI 768 px): крайній засіб уже витрачено
        pw.close()
        # великий QR (як при масштабі 200%) не влазить по висоті — картинка й вікно меншають
        monkeypatch.setattr(phone, "QR_PX", 2 * sh)
        pw = phone.open_phone(tw)
        root.update()
        assert pw.win.winfo_reqheight() <= widgets.screen_room(pw.win)
        assert pw._photo.height() < px(phone.QR_PX)
        assert pw.win.winfo_rooty() + pw.win.winfo_height() <= sh
        pw.close()
        monkeypatch.setattr(phone, "QR_PX", 360)
        # модуль уже 4 px (100%), а бракує ще кілька px — рамка QR 2 модулі замість 4
        monkeypatch.setattr(widgets, "screen_room", lambda win: full - 8)
        pw = phone.open_phone(tw)
        root.update()
        if spare:
            assert pw._photo.height() < pic
            assert pw.win.winfo_reqheight() <= full - 8
        # галочка «Зі статистикою» — інше посилання, вікно й далі влазить
        pw.with_stats.set(False)
        pw._toggle_stats()
        root.update()
        if spare:
            assert pw.win.winfo_reqheight() <= full - 8
        assert pw.win.winfo_rooty() + pw.win.winfo_height() <= sh
        pw.close()
        tw.close()
    finally:
        root.destroy()


def test_phone_url_corne_carries_layout():
    """Corne: посилання «Телефон» з #L=, код з k=corne_42 і літерами в порядку CORNE_IDS."""
    from core import layout_codec as codec
    from uiux import phone
    chars = _chars("corne_42")
    tw = SimpleNamespace(stats={"а": {"hits": 5, "misses": 1, "ms": 900, "timed": 4}}, chars=chars,
                         geometry=geometry_config("corne_42"), geometry_name="corne_42")
    url, has_layout = phone.phone_url(tw, True)
    assert has_layout and url.startswith(codec.TRAINER_URL + "#L=") and "&S=" in url
    found = codec.parse_pasted(url)
    assert found["layout"]["k"] == "corne_42"
    assert found["layout"]["b"] == [chars[i] for i in codec.CORNE_IDS]
    assert found["stats"]["s"]["а"] == [5, 1, 900, 4]
    # звичайна клавіатура — як і було, без k
    ansi = SimpleNamespace(stats={}, chars=_chars("generic_105_alpha"),
                           geometry=geometry_config("generic_105_alpha"), geometry_name="generic_105_alpha")
    url, has_layout = phone.phone_url(ansi, True)
    assert has_layout and "k" not in codec.parse_pasted(url)["layout"]


# ----------------------------------------------------------------------
# Кількість слів, час натискань, графіки, історія (2026-12-02; ті самі приклади — у web/tests)
# ----------------------------------------------------------------------
def test_next_word_count_cycles():
    assert T.WORD_COUNTS == (10, 20, 30, 40, 50) and T.DEFAULT_WORDS == 10
    seen, n = [], 10
    for _ in range(6):
        n = T.next_word_count(n)
        seen.append(n)
    assert seen == [20, 30, 40, 50, 10, 20]
    for bad in (None, 0, 15, "20", 20.5, True, 60):
        assert T.next_word_count(bad) == 10


def test_line_exact_word_count():
    src = T.WordSource(T.quote_words(T.load_quotes()), STATISTIC["bigrams"], random.Random(3))
    order = T.make_order(_chars("generic_105_alpha"), geometry_config("generic_105_alpha"), STATISTIC["unigrams"])
    for level in (0, 3, T.level_count(order) - 1):
        allowed = T.letters_at(order, level)
        for n in T.WORD_COUNTS:
            line = src.line(allowed, allowed[-1], words=n, weak=allowed[:1])
            assert len(line.split(" ")) == n
            assert set(line) <= set(allowed) | {" "}
    # без words — стара поведінка: ~LINE_CHARS знаків
    line = src.line(T.letters_at(order, 2))
    assert T.LINE_CHARS <= len(line) + 1 < T.LINE_CHARS + 30


@needs_display
def test_word_count_button_cycles_and_reserves_height(tmp_path, monkeypatch):
    """Кнопка «10 сл.»: клік — 20 … 50 — знову 10, новий рядок одразу, запам'ятовується; лише в
    «Словах». На 50 словах висота тексту — під найдовший рядок наперед (вікно не стрибає)."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from config import settings
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        tw = ui.on_train()
        root.update()
        tw._set_mode("words")
        root.update()
        assert tw.words == 10 and tw.button_words.winfo_ismapped()
        assert tw.button_words.cget("text") == "10 сл." and len(tw.session.text.split(" ")) == 10
        seen = []
        for _ in range(5):
            old = tw.session.text
            tw._cycle_words()
            seen.append(tw.words)
            assert tw.session.text != old and len(tw.session.text.split(" ")) == tw.words
            assert tw.button_words.cget("text") == f"{tw.words} сл."
        assert seen == [20, 30, 40, 50, 10]
        assert settings.load()["trainer_words"] == 10
        for _ in range(4):
            tw._cycle_words()
        assert tw.words == 50 and settings.load()["trainer_words"] == 50
        root.update()
        heights = []
        for _ in range(12):                       # 12 рядків по 50 слів
            tw._go(+1)
            root.update()
            assert tw._count_lines(tw.session.text) <= tw.text_lines    # без прокрутки
            heights.append(tw.win.winfo_height())
        assert heights == sorted(heights) and len(set(heights)) <= 2   # не стрибає (хіба раз — вгору)
        tw._set_mode("ngrams")
        root.update()
        assert not tw.button_words.winfo_ismapped()
        tw._set_mode("quotes")
        root.update()
        assert not tw.button_words.winfo_ismapped()
        tw.close()
        settings.save(trainer_words="сміття")
        tw = ui.on_train()
        root.update()
        assert tw.words == T.DEFAULT_WORDS
        tw._set_mode("words")
        root.update()
        assert tw.button_words.winfo_ismapped() and len(tw.session.text.split(" ")) == 10
        tw.close()
    finally:
        root.destroy()


@needs_display
def test_charts_window_history_and_clear(tmp_path, monkeypatch):
    """«Графіки»: порожньо — «Ще нема прогонів»; після дописаного рядка — точки на обох графіках,
    запис у trainer_history.json; «Скинути статистику» історію не чіпає; «Очистити історію» — так.
    Друк у вікні графіків іде в тренажер."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from uiux import app as A, trainer_charts as C
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        tw = ui.on_train()
        root.update()
        tw._set_mode("words")
        tw.translate, tw.auto_level = False, False
        cw = C.open_charts(tw)
        root.update()
        assert cw.win.winfo_ismapped() and tw.charts_window is cw
        assert C.open_charts(tw) is cw                                   # друге — те саме вікно
        for canvas in (cw.last_canvas, cw.all_canvas):
            assert canvas.find_withtag("empty") and not canvas.find_withtag("point")
            assert C.EMPTY_TEXT in canvas.itemcget(canvas.find_withtag("empty")[0], "text")
        import itertools
        clock = itertools.count()
        monkeypatch.setattr("uiux.trainer_parts.typing_input.time.monotonic", lambda: next(clock) * 0.25)
        text = tw.session.text
        key = lambda ch, w=tw: w._on_key(SimpleNamespace(keysym="x", keycode=0, char=ch, state=0))
        cw._on_key(SimpleNamespace(keysym="x", keycode=0, char=text[0], state=0))   # з вікна графіків
        for ch in text[1:]:
            key(ch)
        root.update()
        assert len(tw.done_lines) == 1 and tw.last_curve
        assert len(cw.last_canvas.find_withtag("point")) == len(tw.last_curve) == text.count(" ") + 1
        assert len(cw.all_canvas.find_withtag("point")) == 1 and not cw.all_canvas.find_withtag("empty")
        hist = T.load_history("generic_105_alpha")
        assert len(hist) == 1 and hist[0]["mode"] == "words" and hist[0]["n"] == len(text)
        assert "Прогонів: 1" in cw.captions[1].cget("text")
        for ch in tw.session.text:                   # другий рядок — середнє, дві точки
            key(ch)
        root.update()
        assert len(cw.all_canvas.find_withtag("point")) == 2 and cw.all_canvas.find_withtag("avg")
        from config import settings
        assert all(r["w"] >= 1 for r in T.load_history("generic_105_alpha"))   # число слів у записі
        assert cw.captions[1].cget("text").endswith("зн/хв")
        cw._toggle_unit()                            # сл/хв: підписи, вісь і збережений вибір
        assert cw.unit == "wpm" and cw.captions[1].cget("text").endswith("сл/хв")
        assert cw.captions[0].cget("text").endswith("сл/хв")
        assert any(cw.all_canvas.itemcget(i, "text") == "сл/хв" for i in cw.all_canvas.find_all()
                   if cw.all_canvas.type(i) == "text")
        assert settings.load().get("trainer_chart_unit") == "wpm"
        cw._toggle_unit()
        assert cw.unit == "cpm" and settings.load().get("trainer_chart_unit") == "cpm"
        monkeypatch.setattr("tkinter.messagebox.askyesno", lambda *a, **kw: True)
        tw._reset_stats()
        assert len(T.load_history("generic_105_alpha")) == 2                  # історію не чіпає
        cw._clear()
        assert T.load_history("generic_105_alpha") == [] and tw.history == []
        assert cw.all_canvas.find_withtag("empty")
        cw.close()
        assert tw.charts_window is None
        tw.close()
        tw = ui.on_train()                           # нове вікно — історія з файлу
        root.update()
        assert tw.history == []
        tw.close()
    finally:
        root.destroy()


def test_rolling_mean_and_captions():
    from uiux import trainer_charts as C
    assert C.rolling_mean([10, 20, 30], 2) == [10, 15, 25]
    assert C.rolling_mean([], 10) == []
    runs = [{"i": i + 4, "cpm": c} for i, c in enumerate((100.0, 200.0, 300.0))]
    assert T.all_runs_caption([]) == T.ALL_RUNS_EMPTY
    # ті самі рядки, що й у web/tests/web.test.mjs (lastRunCaption / allRunsCaption)
    assert T.all_runs_caption(runs) == "Прогонів: 3 (№4–6) · середнє 200 (останні 3) · найкраще 300 зн/хв"
    assert T.all_runs_caption(runs, 2) == "Прогонів: 3 (№4–6) · середнє 250 (останні 2) · найкраще 300 зн/хв"
    assert T.last_run_caption(None) == T.last_run_caption({"i": 1, "cpm": 0, "c": []}) == T.LAST_RUN_EMPTY
    assert (T.last_run_caption({"i": 7, "cpm": 212.5, "c": [180.5, 250.6, 199.5]})
            == "Прогін №7 · слів 3 · рядок 213 · найшвидше 251 · найповільніше 181 зн/хв")
    assert C._nice_max(0) == 12 and C._nice_max(270) == 300 and C._nice_max(950) == 1250
    assert C._nice_max(45) == 60 and C._nice_max(20) == 24 and C._nice_max(80) == 100


def test_wpm_session_records_and_captions():
    s = T.Session("аб вг де ")                  # 3 слова, 9 знаків
    assert s.wpm(0.0) == 0.0
    for i, ch in enumerate(s.text):
        s.type(ch, i * 0.25)
    assert s.wpm(99) == pytest.approx(s.cpm(99) * 3 / 9)
    assert T.Session("   ").wpm(1.0) == 0.0
    rec = T.history_record(300, 97, "words", 60, now=1, curve=[240, 360], i=7, words=10)
    assert rec["w"] == 10 and T.clean_history([rec])[0]["w"] == 10
    assert "w" not in T.history_record(300, 97, "words", 60, now=1, words=0)
    for bad in (0, 61, 2.5, True, "10", None):           # бите w — запис лишається, але без w
        assert "w" not in T.clean_history([{**rec, "w": bad}])[0]
    assert T.run_speed(rec, "wpm") == pytest.approx(50.0) and T.run_speed(rec) == 300
    assert T.run_curve(rec, "wpm") == pytest.approx([40.0, 60.0])
    old = {k: v for k, v in rec.items() if k != "w"}       # старий запис — 6 знаків на слово
    assert T.run_speed(old, "wpm") == pytest.approx(300 / T.WORD_CHARS)
    # ті самі рядки, що й у web/tests/web.test.mjs
    assert (T.last_run_caption(rec, "wpm")
            == "Прогін №7 · слів 2 · рядок 50 · найшвидше 60 · найповільніше 40 сл/хв")
    assert (T.all_runs_caption([old, rec], 10, "wpm")
            == "Прогонів: 2 (№7–7) · середнє 50 (останні 2) · найкраще 50 сл/хв")


def test_session_stamps_only_correct_keys():
    s = T.Session("аб в")
    s.type("а", 1.0)
    s.type("х", 1.2)               # помилка — без мітки
    s.type("б", 1.5)
    assert s.stamps == [1.0, 1.5] and len(s.stamps) == s.pos
    s.type(" ", 2.0)
    s.type("в", 2.5)
    assert s.done and s.stamps == [1.0, 1.5, 2.0, 2.5] and len(s.stamps) == s.pos


def test_speed_curve_examples():
    text = "аб вг де"
    assert T.speed_curve(text, [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5]) == [120.0, 120.0, 120.0]
    assert T.speed_curve(text, [0, 0.2, 0.4, 1.0, 1.2, 1.4, 3.0, 3.2]) == [300.0, 180.0, 66.7]
    assert T.speed_curve(text, []) == [] and T.speed_curve(text, [0]) == []
    # недодрукований рядок — до останнього набраного знака
    assert T.speed_curve(text, [0, 0.5, 1, 2.0]) == [120.0, 60.0]
    # надто швидкий відрізок (< 0,05 с) — без точки
    assert T.speed_curve("а б", [0, 0.01, 1.01]) == [60.0]


def test_clean_history_drops_broken():
    good = {"i": 1, "t": 1700000000, "cpm": 250.04, "acc": 97.26, "mode": "words", "n": 60, "c": [200.04, 300]}
    data = [good, "x", None, {**good, "t": -1}, {**good, "t": 1.5}, {**good, "t": True},
            {**good, "cpm": float("inf")}, {**good, "cpm": float("nan")}, {**good, "cpm": 3001},
            {**good, "cpm": -1}, {**good, "acc": 100.5}, {**good, "mode": "classic"},
            {**good, "mode": 5}, {**good, "n": "60"}, {**good, "n": 2.0}, {**good, "cpm": "250"},
            {**good, "cpm": 3000, "acc": 100, "extra": "<b>"}, {k: v for k, v in good.items() if k != "n"},
            {**good, "i": 0}, {**good, "i": True}, {**good, "i": 1.0}, {k: v for k, v in good.items() if k != "i"}]
    out = T.clean_history(data)
    assert out == [{"i": 1, "t": 1700000000, "cpm": 250.0, "acc": 97.3, "mode": "words", "n": 60, "c": [200.0, 300.0]},
                   {"i": 1, "t": 1700000000, "cpm": 3000.0, "acc": 100.0, "mode": "words", "n": 60,
                    "c": [200.0, 300.0]}]
    # бита крива — запис лишається, крива порожня
    for bad in ("x", [1, "2"], [float("nan")], [-1], [3001], [1.0] * (T.CURVE_MAX + 1)):
        assert T.clean_history([{**good, "c": bad}])[0]["c"] == []
    assert T.clean_history([{k: v for k, v in good.items() if k != "c"}])[0]["c"] == []
    assert T.clean_history({"a": 1}) == [] and T.clean_history(None) == []
    many = [{**good, "t": i} for i in range(T.HISTORY_MAX + 7)]
    out = T.clean_history(many)
    assert len(out) == T.HISTORY_MAX and out[0]["t"] == 7 and out[-1]["t"] == T.HISTORY_MAX + 6


def test_history_file_append_load_clear(tmp_path, monkeypatch):
    import json
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    assert T.load_history("corne_42") == []
    rec = T.history_record(312.345, 96.66, "quotes", 120, now=1700000000.9, curve=[300.04, 320])
    assert rec == {"i": 1, "t": 1700000000, "cpm": 312.3, "acc": 96.7, "mode": "quotes", "n": 120,
                   "c": [300.0, 320.0]}
    T.append_history("corne_42", {**rec, "i": 99})          # номер ставить append_history
    assert T.load_history("corne_42")[0]["i"] == 1
    T.append_history("corne_42", {"t": "bad"})              # битий — не додається
    T.append_history("generic_105_alpha", {**rec, "mode": "words"})
    assert T.load_history("corne_42") == [rec]
    assert T.load_history("generic_105_alpha")[0]["mode"] == "words"
    path = tmp_path / T.HISTORY_FILE
    assert path.exists() and not (tmp_path / (T.HISTORY_FILE + ".tmp")).exists()
    # обрізання до HISTORY_MAX
    monkeypatch.setattr(T.history, "HISTORY_MAX", 3)   # константа — у core/trainer/history.py
    for i in range(5):
        T.append_history("corne_42", {**rec, "t": i})
    assert [r["t"] for r in T.load_history("corne_42")] == [2, 3, 4]
    assert [r["i"] for r in T.load_history("corne_42")] == [4, 5, 6]        # номери не зсуваються
    assert T.run_by_index(T.load_history("corne_42"), 5)["t"] == 3
    assert T.run_by_index(T.load_history("corne_42"), 1) is None
    # скидання статистики по літерах історію не чіпає
    T.save_stats("corne_42", {})
    assert len(T.load_history("corne_42")) == 3
    T.clear_history("corne_42")
    assert T.load_history("corne_42") == [] and len(T.load_history("generic_105_alpha")) == 1
    # битий файл — порожньо, без винятку; відкладається в .bad, наступний запис — у новий файл
    path.write_text("{не json", encoding="utf-8")
    assert T.load_history("corne_42") == []
    assert (tmp_path / (T.HISTORY_FILE + ".bad")).read_text(encoding="utf-8") == "{не json"
    T.append_history("corne_42", rec)
    assert json.loads(path.read_text(encoding="utf-8"))["corne_42"] == [rec]


def test_history_unreadable_file_not_overwritten(tmp_path, monkeypatch):
    """Файл є, але не читається (антивірус, синхронізація, права) — історію не затираємо."""
    import json
    from pathlib import Path
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    rec = T.history_record(300, 98, "words", 60, now=1700000000)
    T.append_history("corne_42", rec)
    T.append_history("generic_105_alpha", rec)
    path = tmp_path / T.HISTORY_FILE
    before = path.read_text(encoding="utf-8")
    real = Path.read_text

    def locked(self, *a, **kw):
        if self == path:
            raise PermissionError("locked")
        return real(self, *a, **kw)

    monkeypatch.setattr(Path, "read_text", locked)
    assert T.append_history("corne_42", {**rec, "t": 5}) == [{**rec, "t": 5}]   # лише в пам'яті
    T.clear_history("corne_42")
    assert T.load_history("corne_42") == []
    monkeypatch.setattr(Path, "read_text", real)
    assert path.read_text(encoding="utf-8") == before
    assert json.loads(before)["corne_42"] == [rec]


def test_trainer_runs_cli(tmp_path, monkeypatch, capsys):
    """scripts/trainer_runs.py: список і прогін за номером (для «протестуй десктоп»)."""
    import importlib.util, json
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    for k in range(3):
        T.append_history("corne_42", T.history_record(200 + k, 99, "words", 50, now=1700000000 + k,
                                                      curve=[190.0 + k, 210.0]))
    spec = importlib.util.spec_from_file_location("trainer_runs", Path(__file__).parents[1] / "scripts" / "trainer_runs.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    assert cli.main(["--geometry", "corne_42", "--last", "2"]) == 0
    out = capsys.readouterr().out
    assert "Прогонів: 3 (№1–3)" in out and "№2" in out and "№3" in out and "№1 " not in out
    assert cli.main(["--run", "2", "--json"]) == 0
    rec = json.loads(capsys.readouterr().out)
    assert rec["geometry"] == "corne_42" and rec["i"] == 2 and rec["cpm"] == 201.0 and rec["c"] == [191.0, 210.0]
    assert cli.main(["--run", "9"]) == 1


@needs_display
def test_trainer_shrinks_to_screen(tmp_path, monkeypatch):
    """Dactyl на ноутбуці з масштабом 200%: збільшені схема й текст не влазять — фактичні
    розміри менші за бажані (у settings лишаються бажані), а «+» понад екран не росте."""
    import tkinter as tk
    from config import settings
    from uiux import app as A
    from uiux.trainer_parts import view as UT   # screen_room — у частині «вигляд»
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    settings.save(trainer_board_scale=1.0, trainer_text_size=28, trainer_mode="quotes")
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("dactyl"), geometry_name="dactyl")
        root.update()
        tw = ui.on_train()
        root.update()
        full = tw.win.winfo_reqheight()
        tw.close()
        room = int(full * 0.8)
        monkeypatch.setattr(UT, "screen_room", lambda win: room)
        tw = ui.on_train()
        root.update()
        assert tw.win.winfo_reqheight() <= room
        assert tw.board_scale < 1.0 or tw.text_size < 28
        assert (tw.board_want, tw.text_want) == (1.0, 28)
        assert settings.load()["trainer_board_scale"] == 1.0
        board, text = tw.board_scale, tw.text_size
        tw._resize("board", +1)                          # не влазить — лишається як було
        root.update()
        assert (tw.board_scale, tw.text_size) == (board, text)
        assert tw.win.winfo_reqheight() <= room
        tw._resize("text", -1)                           # «−» — від фактичного, і запам'ятовується
        assert settings.load()["trainer_text_size"] == TEXT_LESS(text)
        tw.close()
    finally:
        root.destroy()


def TEXT_LESS(size):
    from uiux.trainer import TEXT_SIZES
    return TEXT_SIZES[max(0, TEXT_SIZES.index(size) - 1)]


@needs_display
def test_wrong_space_is_visible(tmp_path, monkeypatch):
    """2026-12-08: кома замість пробілу рахувалась помилкою, але після виправлення пробіл
    фарбувався лише кольором літери — помилки не було видно."""
    import tkinter as tk
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("corne_42"), geometry_name="corne_42")
        root.update()
        tw = ui.on_train()
        root.update()
        tw._set_mode("words")
        tw.translate = False
        key = lambda ch: tw._on_key(SimpleNamespace(keysym="x", keycode=0, char=ch, state=0))
        s = tw.session
        sp = s.text.index(" ")
        for ch in s.text[:sp]:
            key(ch)
        key(",")
        assert s.errors == 1 and s.pos == sp            # кома на місці пробілу — помилка, курсор стоїть
        key(" ")
        assert tw.text.tag_ranges("wrong_space")         # виправлений пробіл лишається позначеним
        assert str(tw.text.tag_ranges("wrong_space")[0]) == f"1.{sp}"
        tw.close()
    finally:
        root.destroy()


def test_words_line_with_punct():
    """«Слова» з «Розділовими»: ! ? : ; - " ( ) між словами; без перемикача — лише відкриті , і ."""
    src = T.WordSource(T.quote_words(T.load_quotes()), STATISTIC["bigrams"], random.Random(7))
    allowed = list(T.ALPHABET)
    plain = " ".join(src.line(allowed, words=50) for _ in range(20))
    assert not set(plain) & set('!?:;-"()')
    lines = [src.line(allowed, words=50, punct=True) for _ in range(20)]
    text = " ".join(lines)
    assert set('!?:;-"(') <= set(text)
    assert set(text) <= set(T.ALPHABET) | set(T.PUNCT) | {" "}
    for line in lines:
        assert len([w for w in line.split(" ") if w != "-"]) == 50   # тире — не слово
        assert not line.endswith("-") and "  " not in line
        assert line.count("(") == line.count(")") and line.count('"') % 2 == 0


def test_words_line_with_caps():
    """«Слова» з «Великими»: деякі слова (~CAPS_WORD) з великої, лише перша літера; без — усе малими."""
    src = T.WordSource(T.quote_words(T.load_quotes()), STATISTIC["bigrams"], random.Random(7))
    allowed = list(T.ALPHABET)
    plain = " ".join(src.line(allowed, words=50) for _ in range(20))
    assert plain == plain.lower()
    words = " ".join(src.line(allowed, words=50, caps=True, punct=True) for _ in range(20)).split()
    letters = [w.strip('!?:;,."()') for w in words if w != "-"]
    big = [w for w in letters if w[:1].isupper()]
    assert 0.08 < len(big) / len(letters) < 0.25
    assert all(w[1:] == w[1:].lower() for w in letters)


@needs_display
def test_punct_checkbox_in_words_mode(tmp_path, monkeypatch):
    """«Розділові» і «Великі» діють і в «Словах» (новий рядок зі знаками / великими), в інших — ні."""
    import tkinter as tk
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("corne_42"), geometry_name="corne_42")
        root.update()
        tw = ui.on_train()
        root.update()
        tw._set_mode("words")
        assert str(tw.check_punct.cget("state")) == "normal"
        assert str(tw.check_caps.cget("state")) == "normal"
        tw._set_mode("ngrams")
        assert str(tw.check_punct.cget("state")) == "disabled"
        assert str(tw.check_caps.cget("state")) == "disabled"
        # не діє — виглядає знятим, а збережене не губиться
        tw._set_mode("quotes")
        tw.caps.set(True)
        tw._set_mode("ngrams")
        assert str(tw.check_caps.cget("variable")) == str(tw.check_caps.off)
        assert not tw.check_caps.off.get() and tw.caps.get()
        tw._set_mode("quotes")
        assert str(tw.check_caps.cget("variable")) == str(tw.caps)
        tw._set_mode("words")
        assert str(tw.check_caps.cget("variable")) == str(tw.caps)
        tw._set_mode("words")
        tw.check_punct.invoke()                       # увімкнути -> новий рядок
        assert tw.punct.get()
        seen = set()
        for _ in range(15):
            seen |= set(tw.session.text)
            tw._new_line()
        assert seen & set('!?:;-"(')
        assert any(ch.isupper() for ch in seen)       # «Великі» увімкнено вище
        tw.close()
    finally:
        root.destroy()


def test_letter_drill_line_one_chosen_letter_per_gram():
    """«Літери»: бі/триграми, у кожній рівно одна вибрана літера; кожна вибрана трапляється;
    решта — з allowed; літери йдуть блоками (кожна окремо)."""
    allowed = list(T.ALPHABET)
    src = T.WordSource(T.quote_words(T.load_quotes()), STATISTIC["bigrams"], random.Random(3))
    for chosen in (["ж"], ["ж", "ф", "щ"]):
        for _ in range(30):
            line = src.letter_drill_line(chosen, allowed)
            grams = line.split(" ")
            assert len(line) >= T.LINE_CHARS - 1 and all(len(g) in (2, 3) for g in grams)
            assert all(sum(ch in chosen for ch in g) == 1 for g in grams)
            assert set(line) <= set(allowed) | {" "} and "'" not in line
        assert all(c in line for c in chosen) or len(chosen) > 1
    # усі літери вибрано — заповнювачі все одно є (з усіх)
    line = src.letter_drill_line(list(T.ALPHABET), allowed)
    assert line and all(len(g) in (2, 3) for g in line.split(" "))
    assert src.letter_drill_line([], allowed) == "" and src.letter_drill_line(["ы"], allowed) == ""
    # позиція літери випадкова: і на початку, і в кінці
    grams = " ".join(src.letter_drill_line(["ж"], allowed) for _ in range(30)).split(" ")
    assert any(g[0] == "ж" for g in grams) and any(g[-1] == "ж" for g in grams)


def test_letter_drill_line_apostrophe_and_punct():
    """«Літери»: можна вибрати апостроф, кому й крапку — кома/крапка в кінці поєднання,
    апостроф не на початку; самі вони заповнювачами не стають."""
    allowed = list(T.ALPHABET) + list(T.WORD_PUNCT)
    src = T.WordSource(T.quote_words(T.load_quotes()), STATISTIC["bigrams"], random.Random(5))
    assert set("',.") <= set(T.DRILL_CHARS)
    for mark in ("'", ",", "."):
        grams = " ".join(src.letter_drill_line([mark], allowed) for _ in range(20)).split(" ")
        assert all(g.count(mark) == 1 and len(g) in (2, 3) for g in grams)
        assert all(g[0] != mark for g in grams)
        if mark != "'":
            assert all(g[-1] == mark for g in grams)
        assert all(set(g) - {mark} <= set(T.ALPHABET) - {"'"} for g in grams)
    line = src.letter_drill_line(["ж", ","], allowed)
    assert "ж" in line and "," in line and "'" not in line and "." not in line


@needs_display
def test_paste_own_text_and_letters_mode(tmp_path, monkeypatch):
    """«Свій текст…» — вставлений у поле текст одразу тренується (файл у теці налаштувань, місце
    запам'ятовується, новий текст — з початку); «Літери…» — вибрані літери, схема з рамками,
    повзунок вимкнено, вибір живе між запусками."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from config import settings
    from uiux import app as A
    from uiux.trainer_parts import sources
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        tw = ui.on_train()
        root.update()
        seen = []
        text1 = "Вставлений текст для тренування просто з буфера. " * 20
        monkeypatch.setattr(sources, "ask_own_text", lambda parent, initial="": seen.append(initial) or ("text", text1))
        tw._set_mode("own")
        assert tw.mode == "own" and tw.session.text == tw.own_chunks[0] and "вставлений текст" in tw._text_tip()
        assert "вставлений текст: 1 з" in tw.letters_label.cget("text")
        tw._go(+1); tw._go(+1)
        assert tw.own_idx == 2 and settings.load()["trainer_own_pos"][tw.own_file] == 2
        tw._set_mode("own")                                   # той самий текст ще раз — місце те саме
        assert seen[-1] == text1 and tw.own_idx == 2
        text2 = "Зовсім інший текст. " * 30
        monkeypatch.setattr(sources, "ask_own_text", lambda parent, initial="": ("text", text2))
        tw._set_mode("own")
        assert tw.own_idx == 0 and tw.session.text.startswith("зовсім інший текст")
        monkeypatch.setattr(sources, "ask_own_text", lambda parent, initial="": ("text", "123 456"))
        monkeypatch.setattr("tkinter.messagebox.showerror", lambda *a, **kw: None)
        tw._set_mode("own")                                   # нема що набрати — лишається попередній
        assert tw.session.text.startswith("зовсім інший текст")
        monkeypatch.setattr(sources, "ask_own_text", lambda parent, initial="": None)
        tw._set_mode("words"); tw._set_mode("own")             # скасовано, але текст є — просто вмикає
        assert tw.mode == "own"

        tw._set_mode("letters")                               # не вибрано нічого — режим не міняється
        assert tw.mode == "own"
        monkeypatch.setattr(sources, "ask_letters", lambda parent, letters, chosen=(): ["ж", "ф"])
        tw._set_mode("letters")
        assert tw.mode == "letters" and tw.drill == ["ж", "ф"] and tw.marked == {"ж", "ф"}
        assert tw.scale.cget("state") == "disabled" and "літери: ж ф" in tw.letters_label.cget("text")
        assert all(sum(c in "жф" for c in g) == 1 for g in tw.session.text.split(" "))
        for ch in tw.session.text[:10]:
            tw.session.type(ch, 0.0)
        tw._go(0)
        assert tw.session.pos == 0
        tw.close(); root.update()
        assert settings.load()["trainer_drill_letters"] == "жф" and settings.load()["trainer_mode"] == "letters"
        tw = ui.on_train(); root.update()
        assert tw.mode == "letters" and tw.drill == ["ж", "ф"]
        tw.close()
        settings.save(trainer_drill_letters=5)                # зіпсоване — «Слова»
        tw = ui.on_train(); root.update()
        assert tw.mode == "words" and tw.drill == []
        tw.close()
    finally:
        root.destroy()


def test_corne_char_translator_by_position(tmp_path, monkeypatch):
    """Corne надсилає літери свого шару CYR: літера -> позиція -> літера нової розкладки."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    geometry = geometry_config("corne_42")
    new = _chars("corne_42")
    ids = [p for p, c in sorted(new.items()) if c and c.isalpha()][:3]
    a, b, c = ids
    installed = dict(new)
    installed[a], installed[b], installed[c] = new[b], new[c], new[a]   # на клаві — інша розкладка
    tr = T.CharTranslator(installed, new, geometry)
    assert not tr.same and T.CharTranslator(new, new, geometry).same
    assert tr.translate(installed[a]) == new[a] and tr.translate(installed[b].upper()) == new[b].upper()
    assert tr.translate(" ") == " " and tr.translate("") is None and tr.translate("!") == "!"
    comma = next(p for p, ch in new.items() if ch == ",")
    moved = dict(new)
    moved[comma], moved[a] = new[a], ","                        # кома на новому місці
    tr = T.CharTranslator(new, moved, geometry)
    assert tr.translate(new[a]) == "," and tr.translate(new[a].upper()) == "."
    assert tr.translate(",") == new[a] and tr.translate(".") == new[a].upper()
    # збереження в settings (останній відомий шар Corne)
    assert T.load_corne_keyboard() == {}
    saved = T.save_corne_keyboard([{"position_id": p, "char": ch, "is_frozen": False}
                                   for p, ch in installed.items()])
    assert T.load_corne_keyboard() == saved == {p: ch for p, ch in installed.items() if ch}


@needs_display
def test_corne_trainer_reads_keyboard_and_translates(tmp_path, monkeypatch):
    """Corne: «Клавіші» активна; «перекладати» читає шар CYR (Studio), без кабелю — збережений."""
    import sys
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from uiux import app as A, trainer as TW
    root = tk.Tk()
    errors = []
    monkeypatch.setattr(__import__("tkinter.messagebox").messagebox, "showerror", lambda *a, **k: errors.append(a))
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("corne_42"), geometry_name="corne_42")
        root.update()
        tw = ui.on_train()
        root.update()
        assert str(tw.button_translate["state"]) == "normal" and not tw.translate

        def wait():
            for _ in range(100):
                root.update()
                if not tw._corne_reading:
                    return
                root.after(20)
            raise AssertionError("читання Corne не завершилось")

        def failing():
            raise RuntimeError("клавіатуру не знайдено")
        monkeypatch.setitem(sys.modules, "keyboard_sync", SimpleNamespace(read_layout=failing))
        tw._toggle_translate(); wait()
        assert errors and not tw.translate                 # ні клави, ні збереженого — як є

        letters = [p for p, c in sorted(tw.chars.items()) if c and c.isalpha()]
        installed = dict(tw.chars)
        installed[letters[0]], installed[letters[1]] = tw.chars[letters[1]], tw.chars[letters[0]]
        items = [{"position_id": p, "char": c, "is_frozen": False} for p, c in installed.items()]
        monkeypatch.setitem(sys.modules, "keyboard_sync", SimpleNamespace(read_layout=lambda: items))
        tw._toggle_translate(); wait()
        assert tw.translate and tw.button_translate["text"] == "Клавіші: перекладати"
        for _ in range(8):                                  # друкуємо «старими» літерами Corne
            ch = tw.session.text[tw.session.pos]
            sent = " " if ch == " " else installed[next(p for p, c in tw.chars.items() if c == ch)]
            tw._on_key(SimpleNamespace(keysym="x", keycode=0, char=sent, state=0))
        assert tw.session.pos == 8 and tw.session.errors == 0
        tw.close()

        # наступне вікно: без кабелю — останній прочитаний шар, перекладач одразу ввімкнено
        monkeypatch.setitem(sys.modules, "keyboard_sync", SimpleNamespace(read_layout=failing))
        tw = ui.on_train()
        root.update()
        assert tw.translate and tw.corne_tr and not tw.corne_tr.same
        tw._toggle_translate()
        assert not tw.translate
        tw._toggle_translate(); wait()
        assert tw.translate and len(errors) == 1            # збережений шар, без помилки
        tw.close()
    finally:
        root.destroy()


@needs_display
def test_own_text_and_letters_dialogs_real():
    """Справжні вікна: вставка + «Тренувати» / «З файлу…» / Esc; «Літери…» — клік, клавіша, «Тренувати»."""
    from uiux.trainer_parts import dialogs
    root = tk.Tk()
    try:
        def top():
            return [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)][-1]

        def widgets(w, cls):
            out = []
            for c in w.winfo_children():
                out += ([c] if isinstance(c, cls) else []) + widgets(c, cls)
            return out

        def paste_and_train():
            win = top()
            field = widgets(win, tk.Text)[0]
            assert field.get("1.0", "end-1c") == "старий"          # попередній текст — у полі
            field.delete("1.0", "end"); field.insert("1.0", "новий текст")
            field.event_generate("<Control-Return>")
        root.after(200, paste_and_train)
        assert dialogs.ask_own_text(root, "старий") == ("text", "новий текст")

        def from_file():
            b = [b for b in widgets(top(), tk.Canvas) if getattr(b, "_o", {}).get("text", "") == "З файлу…"]
            (b[0]._invoke() if b else top().destroy())
        root.after(200, from_file)
        assert dialogs.ask_own_text(root) == ("file", None)

        root.after(200, lambda: top().event_generate("<Escape>"))
        assert dialogs.ask_own_text(root) is None

        def pick():
            win = top()
            win.event_generate("<KeyPress>", keysym="x", when="now")   # не літера — нічого
            dialogs_buttons = [b for b in widgets(win, tk.Canvas) if getattr(b, "_o", {}).get("text", "").strip() == "ф"]
            dialogs_buttons[0]._invoke()
            win.event_generate("<Return>")
        root.after(200, pick)
        assert dialogs.ask_letters(root, ["ж", "ф", "щ"], ["щ"]) == ["ф", "щ"]
    finally:
        root.destroy()


def test_dactyl_translates_from_corne_layer(tmp_path, monkeypatch):
    """Dactyl (same_ids_as corne_42): друк на Corne -> літера розкладки Dactyl з тієї ж клавіші; ґ з CYR_S."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    corne, dactyl = geometry_config("corne_42"), geometry_config("dactyl")
    installed = _chars("corne_42")
    new = {p: c for p, c in _chars("dactyl").items() if c}
    tr = T.CharTranslator(installed, new, dactyl, corne)
    for p, ch in installed.items():
        if ch and ch.isalpha() and p in new and new[p].isalpha():
            assert tr.translate(ch) == new[p]
    assert tr.translate("ґ") == "ґ"          # Corne: CYR_S, Dactyl: AltGr+г


@needs_display
def test_second_click_does_not_open_second_trainer(tmp_path, monkeypatch):
    """Два вікна ділили б grab: у першому переставав працювати повзунок «Літери»."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from uiux import app as A, trainer as W
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("corne_42"), geometry_name="corne_42")
        root.update()
        button, seen = ui.button_panel.button_train, []
        wait = tk.Toplevel.wait_visibility

        def click_while_opening(win, *args):
            seen.append((button.cget("text"), button.cget("state"), ui.on_train()))
            return wait(win, *args)
        monkeypatch.setattr(tk.Toplevel, "wait_visibility", click_while_opening)
        tw = ui.on_train()
        root.update()
        assert seen == [("Відкриваю…", "disabled", None)]       # видно, що спрацювало; другий клік — нічого
        assert (button.cget("text"), button.cget("state")) == ("Тренування", "normal")
        assert ui.on_train() is tw and len(seen) == 1            # відкрите — те саме вікно
        assert len([w for w in root.winfo_children() if isinstance(w, tk.Toplevel) and w.title() == "Тренування"]) == 1
        # повзунок «Літери» — справжньою мишею
        x, y = tw.scale.coords()
        to, _ = tw.scale.coords(4)
        tw.scale.event_generate("<Enter>", x=x, y=y)
        tw.scale.event_generate("<ButtonPress-1>", x=x, y=y)
        for at in (x + 2, (x + to) // 2, to):
            tw.scale.event_generate("<B1-Motion>", x=at, y=y)
        tw.scale.event_generate("<ButtonRelease-1>", x=to, y=y)
        root.update()
        assert tw.level == 4
        tw.close()
        again = ui.on_train()
        assert again is not tw and again.win.winfo_exists()
        again.close()
        # вікно не відкрилось — кнопка знову жива
        monkeypatch.setattr(W.TrainerWindow, "__init__", lambda *a, **k: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            ui.on_train()
        assert button.cget("state") == "normal" and not ui._trainer_opening
    finally:
        root.destroy()


def test_word_choice_is_remembered_only_for_same_letters():
    from collections import Counter
    src = T.WordSource(Counter({"мама": 3, "тато": 2, "кіт": 1}), {})
    assert src._real(set("мат")) == [("мама", 3)] and src._real(set("мат")) is src._real(set("мат"))
    assert src._real(set("мато")) == [("мама", 3), ("тато", 2)]
