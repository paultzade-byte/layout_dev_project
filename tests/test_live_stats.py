"""Жива статистика друку: підрахунок (core/live_stats.py), читач (core/live_keys.py), безпека."""

import ast
import os
import struct
from pathlib import Path

import pytest

from core import live_keys
from core.live_stats import LiveStats

ROOT = Path(__file__).resolve().parent.parent
LETTERS = dict(zip("qwertyuiopasdfghjklzxcvbnm",
                   [16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 30, 31, 32, 33, 34, 35, 36, 37, 38, 44, 45, 46, 47, 48, 49, 50]))
UA = dict(zip("qwertyuiopasdfghjklzxcvbnm", "йцукенгшщзфівапролджячсмить"))
CODE_UA = {LETTERS[k]: v for k, v in UA.items()}
UA_CODE = {v: k for k, v in CODE_UA.items()}


def char_of(code, level):
    ch = CODE_UA.get(code)
    if ch is None:
        return {(51, 0): ",", (52, 0): "."}.get((code, level))
    return ch.upper() if level & 1 else ch


def typed(stats, text, t=100.0, step=0.2):
    for ch in text:
        code = {" ": 57, ",": 51, ".": 52, "\b": 14}.get(ch) or UA_CODE[ch.lower()]
        if ch.isupper():
            stats.key(42, 1, t)
        stats.key(code, 1, t)
        stats.key(code, 0, t + 0.05)
        if ch.isupper():
            stats.key(42, 0, t + 0.06)
        t += step
    return t


def test_chars_words_speed():
    s = LiveStats(char_of)
    typed(s, "Привіт як привіт ")
    assert s.words == {"привіт": 2, "як": 1}
    assert s.chars["п"] == 2 and "П" not in s.chars        # великі — разом з малими
    assert s.typed == 17
    assert s.cpm_session() == pytest.approx(300)            # крок 0,2 с → 300 зн/хв
    assert s.cpm_now() == pytest.approx(300)
    (_w, n, cpm), = [w for w in s.top_words(5) if w[0] == "привіт"]
    assert n == 2 and cpm == pytest.approx(300)
    ch, n, part, ms = s.top_chars(1)[0]
    assert ms == pytest.approx(200)


def test_pause_not_counted_and_punctuation_ends_word():
    s = LiveStats(char_of)
    t = typed(s, "як")
    typed(s, "як, так.", t=t + 30)                        # 30 с перерви — не час друку
    assert s.cpm_session() == pytest.approx(300)
    assert s.words == {"якяк": 1, "так": 1}
    assert s.chars[","] == 1


def test_backspace_and_chords():
    s = LiveStats(char_of)
    typed(s, "якк\b ")
    assert s.backspaces == 1 and s.words == {"як": 1}
    assert s.top_words(1)[0][2] is None                    # з виправленням — без швидкості
    s.key(29, 1, 200.0)                                    # Ctrl+C — скорочення, не друк
    s.key(UA_CODE["с"], 1, 200.1)
    s.key(29, 0, 200.2)
    assert s.chars["с"] == 0
    s.key(UA_CODE["т"], 2, 200.3)                          # автоповтор
    assert s.chars["т"] == 0


def test_reset_forgets_everything():
    s = LiveStats(char_of)
    typed(s, "привіт ")
    s.reset()
    assert not s.chars and not s.words and s.typed == 0 and s.cpm_session() == 0


def test_reader_reads_events_from_any_device(tmp_path, monkeypatch):
    monkeypatch.setattr(live_keys, "_is_keyboard", lambda fd: True)
    os.mkfifo(tmp_path / "event7")
    (tmp_path / "mouse0").write_text("")
    r = live_keys.KeyReader(str(tmp_path))
    r.scan()
    assert list(r.fds) == [str(tmp_path / "event7")]
    w = os.open(tmp_path / "event7", os.O_WRONLY)
    try:
        ev = struct.Struct("llHHi")
        os.write(w, ev.pack(5, 500000, 1, 30, 1) + ev.pack(5, 500000, 0, 0, 0) + ev.pack(5, 600000, 1, 30, 0))
        assert r.poll(1000) == [(30, 1, 5.5), (30, 0, 5.6)]
    finally:
        os.close(w)
        r.close()


SOURCES = ["core/live_keys.py", "core/live_stats.py", "uiux/live_widget.py", "ukr_live.py"]
FORBIDDEN_IMPORTS = {"socket", "ssl", "http", "urllib", "requests", "asyncio", "xmlrpc", "ftplib",
                     "smtplib", "subprocess", "multiprocessing", "dbus", "pickle", "logging", "shutil"}


@pytest.mark.parametrize("rel", SOURCES)
def test_live_code_has_no_network_files_or_grab(rel):
    """Мінімальна поверхня: ні мережі, ні процесів, ні запису файлів, ні захоплення/емуляції клавіатури."""
    src = (ROOT / rel).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        else:
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in ("open", "exec", "eval", "print"), f"{rel}: {node.func.id}()"
            continue
        for n in names:
            assert n.split(".")[0] not in FORBIDDEN_IMPORTS, f"{rel}: import {n}"
    for node in ast.walk(tree):
        if isinstance(node, (ast.Name, ast.Attribute)):
            ident = node.id if isinstance(node, ast.Name) else node.attr
            assert ident not in ("O_WRONLY", "O_RDWR", "O_CREAT", "write_text", "write_bytes"), f"{rel}: {ident}"
        elif isinstance(node, ast.Constant):
            assert node.value != 0x40044590, f"{rel}: EVIOCGRAB"
            assert not (isinstance(node.value, str) and "/dev/uinput" in node.value), f"{rel}: uinput"
