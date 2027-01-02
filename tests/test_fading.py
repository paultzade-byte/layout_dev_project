"""«Затінення» схеми тренажера: правила (без Tk) і вікно."""
import json
from types import SimpleNamespace

import pytest

from core import trainer as T

PLACES = {"о": 1, "а": 2, "ф": 3}
ORDER = ["о", "а", "ф"]


def _typed(text, step_s=0.15, wrong=""):
    """Сесія тексту: step_s секунд на знак; літери з wrong — спершу з помилкою."""
    s, now = T.Session(text), 0.0
    for ch in text:
        now += step_s
        if ch in wrong:
            s.type("#", now)
        s.type(ch, now)
    return s


def _line(letters, text, wpm=70, **kw):
    T.learn(letters, _typed(text, **kw), PLACES)
    T.advance(letters, set(text), ORDER, PLACES, wpm)


def _steps(letters):
    return [T.letter_step(letters.get(ch), PLACES[ch]) for ch in ORDER]


def test_letters_fade_from_most_frequent_one_per_line():
    letters = {}
    seen = []
    for _ in range(7):
        _line(letters, "оаф" * 20)
        seen.append(_steps(letters))
    assert seen[:3] == [[1, 0, 0], [2, 1, 0], [3, 2, 1]]
    assert seen[-1] == [T.FADE_STEPS] * 3


def test_rare_letter_waits_for_frequent():
    letters = {}
    for _ in range(4):
        _line(letters, "ф" * 30)
    assert _steps(letters) == [0, 0, 0]          # «о» й «а» ще не набирали


def test_no_fading_below_speed():
    letters = {}
    for _ in range(4):
        _line(letters, "оаф" * 20, wpm=T.FADE_WPM - 1)
    assert _steps(letters) == [0, 0, 0]
    _line(letters, "оаф" * 20, wpm=T.FADE_WPM)
    assert _steps(letters) == [1, 0, 0]


def test_failing_letter_comes_back_alone():
    letters = {}
    for _ in range(7):
        _line(letters, "оаф" * 20)
    for _ in range(T.FADE_STEPS):
        _line(letters, "оаф" * 20, wrong="о")
    assert _steps(letters) == [0, T.FADE_STEPS, T.FADE_STEPS]


def test_moved_letter_is_visible_again():
    letters = {}
    for _ in range(4):
        _line(letters, "оаф" * 20)
    assert T.letter_step(letters["о"], 1) > 0 and T.letter_step(letters["о"], 9) == 0
    T.learn(letters, _typed("оо"), {**PLACES, "о": 9})
    assert letters["о"]["n"] == 2 and letters["о"]["step"] == 0


def test_board_steps_only_from_speed():
    fast, slow = [(330, 98.0, T.FADE_WPM)] * 3, [(330, 98.0, T.FADE_WPM - 1)] * 3
    assert T.board_step_up(fast) and not T.board_step_up(slow) and not T.board_step_up(fast[:2])


def test_lower_threshold_fades():
    lines = [(210, 98.0, 35)] * 3
    assert T.board_step_up(lines, 30) and not T.board_step_up(lines, 40)
    for need, step in ((30, 1), (40, 0)):
        letters = {}
        T.learn(letters, _typed("о" * 20, step_s=0.35), PLACES)     # 0,35 с на знак — ~34 сл/хв
        T.advance(letters, {"о"}, ORDER, PLACES, 35, need)
        assert _steps(letters)[0] == step


def test_threshold_choice(monkeypatch):
    monkeypatch.delenv("UKR_FADE_WPM", raising=False)
    for saved, wpm in ((30, 30), (None, T.FADE_WPM), (35, T.FADE_WPM), ("40", T.FADE_WPM), ([], T.FADE_WPM)):
        assert T.start_fade_wpm(saved) == wpm
    assert [T.next_fade_wpm(n) for n in (30, 40, 50, 60, 20)] == [40, 50, 60, 30, 30]
    for value, wpm in (("20", 20), ("", 50), ("0", 50), ("nan", 50), ("x", 50)):
        monkeypatch.setenv("UKR_FADE_WPM", value)
        assert T.start_fade_wpm(50) == wpm


def test_fading_file_roundtrip_and_broken(tmp_path, monkeypatch):
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    letters = {}
    _line(letters, "оаф" * 20)
    T.save_fading("corne_42", 3, letters)
    assert T.load_fading("corne_42") == (3, letters) and T.load_fading("dactyl") == (0, {})
    path = tmp_path / T.FADE_FILE
    path.write_text(json.dumps({"corne_42": {"level": 99, "letters": {"о": {"n": "x"}, "а": 5}}}), encoding="utf-8")
    assert T.load_fading("corne_42") == (T.FADE_STEPS, {})
    path.write_text("[", encoding="utf-8")
    assert T.load_fading("corne_42") == (0, {})


@pytest.fixture
def window(tmp_path, monkeypatch):
    import tkinter as tk
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from uiux import app as A
    root = tk.Tk()
    ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"), geometry_name="generic_105_alpha")
    root.update()

    def open_trainer():
        tw = ui.on_train()
        root.update()
        tw.translate = False
        return tw
    yield open_trainer
    root.destroy()


def _press(tw, ch):
    tw._on_key(SimpleNamespace(keysym="x", keycode=0, char=ch, state=0))


def _letter_color(tw, ch):
    pid = tw.fade_places[ch]
    return tw.board.itemcget(tw.board_boxes[pid][4][0], "fill")


def test_window_threshold_button(window):
    """Поріг видно лише з увімкненим затіненням; вибір запам'ятовується."""
    tw = window()
    assert tw.fade_mode == "off" and not tw.button_fade_wpm.winfo_manager()
    assert str(tw.button_fade.cget("state")) == "normal"          # увімкнути можна на будь-якій швидкості
    tw._cycle_fade()
    assert tw.button_fade_wpm.winfo_manager() and tw.button_fade_wpm.cget("text") == "від 60 сл/хв"
    tw._cycle_fade_wpm()
    assert tw.button_fade_wpm.cget("text") == "від 30 сл/хв"
    tw._cycle_fade()
    assert tw.fade_mode == "letters" and tw.button_fade_wpm.winfo_manager()
    tw._cycle_fade()
    assert tw.fade_mode == "off" and not tw.button_fade_wpm.winfo_manager() and not tw.fade_box.winfo_manager()
    tw.close()
    tw = window()                                                 # запам'яталось
    assert tw.fade_wpm == 30 and not tw.button_fade_wpm.winfo_manager()
    tw._cycle_fade()
    order = [w for w in tw.button_fade.master.pack_slaves() if w in (tw.button_fade, tw.button_fade_wpm, tw.fade_box)]
    assert order == [tw.button_fade, tw.button_fade_wpm, tw.fade_box]
    tw.close()


def test_window_slow_lines_do_not_fade(window, monkeypatch):
    tw = window()
    tw._cycle_fade()
    monkeypatch.setattr(type(tw.session), "cpm", lambda self, now: 100.0)
    for _ in range(4):
        for ch in tw.session.text:
            _press(tw, ch)
    assert tw.fade_mode == "all" and tw.fade_level == 0
    tw.close()


def test_window_board_fades_and_error_reveals(window):
    from uiux.theme import SLOT
    tw = window()
    before = {ch: _letter_color(tw, ch) for ch in tw.fade_places if ch in tw.chars.values()}
    tw._cycle_fade()
    assert tw.fade_mode == "all" and tw.fade_level == 0
    nxt = tw.session.text[0]
    full = _letter_color(tw, nxt)
    # старт — повна клавіатура: і ще закриті літери такі, як відкриті
    closed = next(ch for ch in before if ch not in tw.allowed)
    opened = next(ch for ch in before if ch in tw.allowed and ch != nxt)
    assert _letter_color(tw, closed) == _letter_color(tw, opened)
    tw._set_fade_level(T.FADE_STEPS)
    assert {_letter_color(tw, ch) for ch in before} == {SLOT}     # жодної підказки, і підсвітки теж
    _press(tw, next(ch for ch in "абвг" if ch != nxt))
    assert _letter_color(tw, nxt) == full and _letter_color(tw, closed) == SLOT
    _press(tw, nxt)
    assert {_letter_color(tw, ch) for ch in before} == {SLOT}
    tw.close()
    tw = window()                                                 # запам'яталось
    assert tw.fade_mode == "all" and tw.fade_level == T.FADE_STEPS
    tw._cycle_fade()
    tw._cycle_fade()
    assert tw.fade_mode == "off"
    other = next(ch for ch in before if ch in tw.allowed and ch != tw.session.text[0])
    assert _letter_color(tw, other) != SLOT
    tw.close()


def test_window_auto_step_and_letters(window, monkeypatch):
    tw = window()
    monkeypatch.setattr(type(tw.session), "cpm", lambda self, now: 480.0)
    tw._cycle_fade()
    for _ in range(3):
        for ch in tw.session.text:
            _press(tw, ch)
    assert tw.fade_level == 1
    tw._cycle_fade()
    assert tw.fade_mode == "letters" and not tw.fade_box.winfo_manager()
    for _ in range(8):
        for ch in tw.session.text:
            _press(tw, ch)
    first = next(ch for ch in tw.fade_order if ch in tw.allowed)
    assert tw.fade_letters[first]["step"] > 0 and tw.fade_visibility(first) < 1
    tw.close()


def test_reset_stats_clears_fading_even_when_off(window, monkeypatch):
    from uiux.trainer_parts import stats
    tw = window()
    tw._set_fade_level(3)
    tw.fade_letters = {"о": {"n": 20, "acc": 99, "ms": 300, "key": 1, "step": 2, "started": True}}
    monkeypatch.setattr(stats.messagebox, "askyesno", lambda *a, **kw: True)
    tw._reset_stats()
    assert tw.fade_mode == "off" and T.load_fading(tw.geometry_name) == (0, {})
    tw.close()


def test_window_without_flag_has_no_button(window, monkeypatch):
    monkeypatch.setenv("UKR_FEATURES", "")
    tw = window()
    assert not hasattr(tw, "button_fade") and tw.fade_mode == "off"
    for ch in tw.session.text:
        _press(tw, ch)
    tw.close()


def test_board_rule_is_not_the_new_letters_rule():
    """Поріг 30 працює й там, де «Сам підвищуй» чекає LEVEL_UP_WPM."""
    lines = [(210, 98.0, 35)] * T.BOARD_LINES
    assert 35 < T.LEVEL_UP_WPM and not T.should_level_up(lines) and T.board_step_up(lines, 30)
    assert not T.board_step_up([(210, T.BOARD_ACCURACY - 1, 35), *lines[1:]], 30)
    assert not T.board_step_up([(300, 98.0, 50), *lines[1:]], 30)                  # нерівний темп


def test_window_fades_without_auto_level(window, monkeypatch):
    """35 сл/хв, поріг 30, «Сам підвищуй» вимкнено: схема блідне, літер не додається."""
    tw = window()
    tw.auto_level = False
    tw._cycle_fade()
    tw.fade_wpm = 30
    level = tw.level
    monkeypatch.setattr(type(tw.session), "cpm", lambda self, now: 210.0)
    monkeypatch.setattr(type(tw.session), "wpm", lambda self, now: 35.0)
    for _ in range(T.BOARD_LINES):
        for ch in tw.session.text:
            _press(tw, ch)
    assert tw.fade_level == 1 and tw.level == level
    tw.close()
