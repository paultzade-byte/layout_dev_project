"""Дрібні функції без власних тестів (знайдено аналізом 2026-12-09): експорт, кодек статистики,
«Живий друк» — частка виправлень."""

import pytest

from core import export as E
from core import layout_codec as C
from core.live_stats import LiveStats


# --- core/export ---------------------------------------------------------------

def test_one_line_name():
    assert E._one_line_name("моя\nрозкладка\t1") == "моя розкладка 1"
    assert E._one_line_name("a b") == "a b"
    assert E._one_line_name("   ") == E.DEFAULT_NAME
    assert E._one_line_name("") == E.DEFAULT_NAME


def test_quoted_name_has_no_quotes_or_backslash():
    q = E._quoted_name('a"b\\c')
    assert '"' not in q and "\\" not in q
    assert q == "a'b/c"


def test_upper_and_shifted():
    assert E._upper("ї") == "Ї" and E._upper("ґ") == "Ґ"
    assert E._upper("ß") == "ß"                     # «SS» — два знаки, лишаємо як є
    assert E._shifted("я") == "Я"
    assert E._shifted("1") == E.PUNCT_SHIFT.get("1", "1")


def test_klc_char():
    assert E._klc_char(None) == "-1"
    assert E._klc_char("ї") == "0457"
    assert E._klc_char("a") == "0061"


def test_klc_comment_hides_invisible():
    assert E._klc_comment(["а", "А", None, " "]) == " // а, А"


def test_xkb_keysym():
    assert E.xkb_keysym(None) == "NoSymbol"
    assert E.xkb_keysym("5") == "5"
    assert E.xkb_keysym("ʼ") == "U02BC"
    for ch, sym in E.XKB_KEYSYMS.items():
        assert E.xkb_keysym(ch) == sym


def test_mac_esc_and_control():
    assert E.mac_esc("а") == "а"
    assert E.mac_esc('<&>"\'') == "&#x003C;&#x0026;&#x003E;&#x0022;&#x0027;"
    assert E.mac_esc("́") == "&#x0301;"         # комбінований наголос — кодом
    assert E.mac_esc(" ") == "&#x0020;"
    assert E.mac_control_char("c") == "\x03"
    assert E.mac_control_char("[") == "\x1b"
    assert E.mac_control_char("ж") == "ж"


def test_chars_from_keys():
    class K:
        def __init__(self, p, c):
            self.position_id, self.char = p, c
    assert E.chars_from_keys([K(1, "а"), K(2, "")]) == {1: "а", 2: ""}


# --- core/layout_codec: код статистики з телефона (дані ззовні) -------------------

def _stats(**over):
    data = {"v": C.VERSION, "t": "s", "d": "0123abcd", "n": "Телефон", "s": {"а": [3, 1, 900, 2]}}
    data.update(over)
    return data


def test_validate_stats_ok():
    assert C.validate_stats(_stats()) == _stats()


@pytest.mark.parametrize("bad", [
    None, [], "s",
    {**_stats(), "x": 1},                                # зайве поле
    _stats(t="l"), _stats(v=2), _stats(v=True), _stats(v=1.0),
    _stats(d="0123ABCD"), _stats(d="0123abc"), _stats(d=12345678),
    _stats(n=""), _stats(n=" a"), _stats(n="a<b"), _stats(n="x" * 1000),
    _stats(s=[]), _stats(s={"q": [1, 0, 0, 0]}), _stats(s={"а": [1, 0, 0]}),
    _stats(s={"а": [1, 0, 0, -1]}), _stats(s={"а": [1.0, 0, 0, 0]}), _stats(s={"а": [True, 0, 0, 0]}),
    _stats(s={"а": [C.MAX_COUNT + 1, 0, 0, 0]}), _stats(s={"а": "1,0,0,0"}),
    _stats(s={ch: [1, 0, 0, 0] for ch in C.STATS_CHARS} | {"x": [1, 0, 0, 0]}),
])
def test_validate_stats_rejects(bad):
    with pytest.raises(C.CodecError):
        C.validate_stats(bad)


def test_stats_payload_clamps_and_drops_empty():
    p = C.stats_payload({"а": {"hits": 5, "misses": -3, "ms": 1e12, "timed": 2.6},
                         "б": {"hits": 0}, "Q": {"hits": 9}, "в": "битий"}, "0123abcd", "Мій")
    assert p["s"] == {"а": [5, 0, C.MAX_COUNT, 3]}


# --- core/live_stats -------------------------------------------------------------

def test_correction_share_zero_safe():
    s = LiveStats(lambda *a: None)
    assert s.correction_share() == 0.0
    s.typed, s.backspaces = 40, 10
    assert s.correction_share() == 0.25
