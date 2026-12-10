"""Жива статистика друку: підрахунок (core/live_stats.py), читач (core/live_keys.py), безпека."""

import ast
import os
import re
import struct
from pathlib import Path

import sys

import pytest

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
    assert s.words == 3 and s.mean_word_len() == pytest.approx(14 / 3)
    assert s.typed == 17
    assert s.cpm_session() == pytest.approx(300)            # крок 0,2 с → 300 зн/хв
    assert s.cpm_now() == pytest.approx(300)
    assert s.cpm_in_words() == pytest.approx(300)
    assert s.wpm_session() == pytest.approx(3 / (16 * 0.2) * 60)
    assert s.mean_interval_ms() == pytest.approx(200)
    assert list(s.word_speeds) == pytest.approx([300, 300, 300])


def test_pause_not_counted_words_only_by_spaces():
    s = LiveStats(char_of)
    t = typed(s, "як")
    typed(s, "як, так.", t=t + 30)                        # 30 с перерви — не час друку
    assert s.cpm_session() == pytest.approx(300)
    assert s.words == 1 and s.word_chars == 5            # «якяк,» — слово лише між пробілами; «так.» ще не скінчене


def test_backspace_and_chords():
    s = LiveStats(char_of)
    typed(s, "якк\b ")
    assert s.backspaces == 1 and s.words == 1 and s.word_chars == 2
    assert s.word_timed == 0                               # з виправленням — без швидкості
    s.key(29, 1, 200.0)                                    # Ctrl+C — скорочення, не друк
    n = s.typed
    s.key(UA_CODE["с"], 1, 200.1)
    s.key(29, 0, 200.2)
    assert s.typed == n
    s.key(UA_CODE["т"], 2, 200.3)                          # автоповтор
    assert s.typed == n


def test_no_text_is_ever_kept():
    """Слова й символи можуть бути паролем: у пам'яті статистики — лише числа, жодного рядка."""
    s = LiveStats(char_of)
    typed(s, "Секрет тайна, Секрет ")

    def strings(obj, seen=()):
        if isinstance(obj, str):
            yield obj
        elif isinstance(obj, dict):
            for k, v in obj.items():
                yield from strings(k)
                yield from strings(v)
        elif isinstance(obj, (list, tuple, set, frozenset)) or type(obj).__name__ == "deque":
            for v in obj:
                yield from strings(v)
    found = [x for x in strings([v for k, v in vars(s).items() if k != "char_of"]) ]
    assert found == []


def test_reset_forgets_everything():
    s = LiveStats(char_of)
    typed(s, "привіт ")
    s.reset()
    assert not s.word_speeds and s.words == 0 and s.typed == 0 and s.cpm_session() == 0


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="читач клавіатур — лише Linux (evdev)")
def test_reader_reads_events_from_any_device(tmp_path, monkeypatch):
    from core import live_keys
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


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="читач клавіатур — лише Linux (evdev)")
def test_pause_really_closes_keyboards(tmp_path, monkeypatch):
    """⏸ — не «читати й викидати», а закрити всі /dev/input; ▶ — відкрити знову; ✕ — потік завершується."""
    import queue
    import threading
    import time
    from core import live_keys
    from uiux.live_widget import Reader

    monkeypatch.setattr(live_keys, "_is_keyboard", lambda fd: True)
    dev = tmp_path / "event3"
    os.mkfifo(dev)
    w = os.open(dev, os.O_RDWR)          # тримає fifo живим; O_RDWR — лише в тесті
    real = live_keys.KeyReader
    made = []

    def reader_on_tmp():
        r = real(str(tmp_path))
        made.append(r)
        return r

    class NoX:
        def __call__(self, code, level):
            return None

        def close(self):
            pass

    monkeypatch.setattr(live_keys, "KeyReader", reader_on_tmp)
    monkeypatch.setattr(live_keys, "XkbChars", NoX)

    def open_on_dev():
        n = 0
        for fd in os.listdir("/proc/self/fd"):
            if int(fd) == w:
                continue
            try:
                n += os.readlink(f"/proc/self/fd/{fd}") == str(dev)
            except OSError:
                pass
        return n

    def until(cond):
        end = time.monotonic() + 5
        while not cond():
            assert time.monotonic() < end, "не дочекались"
            time.sleep(0.02)

    stats = LiveStats(char_of)
    rd = Reader((threading.Lock(), stats), queue.Queue())
    rd.start()
    try:
        until(lambda: made and made[0].fds)
        assert open_on_dev() == 1
        rd.pause()
        until(lambda: rd.paused_closed)
        assert open_on_dev() == 0 and not made[0].fds
        ev = struct.Struct("llHHi")
        os.write(w, ev.pack(1, 0, 1, 30, 1) + ev.pack(1, 50000, 1, 30, 0))
        time.sleep(0.3)
        assert stats.typed == 0 and open_on_dev() == 0
        rd.resume()
        until(lambda: made[0].fds)
        assert open_on_dev() == 1
        rd.pause()
        until(lambda: rd.paused_closed)
        rd.halt()
        rd.join(5)
        assert not rd.is_alive() and open_on_dev() == 0
    finally:
        rd.halt()
        os.close(w)


SOURCES = ["core/live_keys.py", "core/live_keys_win.py", "core/live_stats.py", "uiux/live_widget.py", "uiux/screen_guard.py", "ukr_live.py"]
FORBIDDEN_IMPORTS = {"socket", "ssl", "http", "urllib", "requests", "asyncio", "xmlrpc", "ftplib",
                     "smtplib", "subprocess", "multiprocessing", "dbus", "pickle", "logging", "shutil"}
# Windows: хук стоїть у ланцюжку і може ковтати клавіші (так працюють кейлогери); створення подій;
# блокування вводу; глобальні гарячі клавіші; ToUnicode* ламає мертві клавіші в чужій програмі;
# RIDEV_NOLEGACY / CAPTUREMOUSE / NOHOTKEYS змінюють, як клавіатура працює.
FORBIDDEN_WIN = {"SetWindowsHookExW", "SetWindowsHookExA", "SetWindowsHookEx", "SendInput", "keybd_event",
                 "mouse_event", "BlockInput", "RegisterHotKey", "AttachThreadInput", "ToUnicode", "ToUnicodeEx",
                 "ToAscii", "ToAsciiEx", "RIDEV_NOLEGACY", "RIDEV_CAPTUREMOUSE", "RIDEV_NOHOTKEYS",
                 "RIDEV_APPKEYS", "WH_KEYBOARD_LL", "WH_KEYBOARD"}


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
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
            and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
    win_word = re.compile(r"\b(" + "|".join(sorted(FORBIDDEN_WIN)) + r")\b")
    for node in ast.walk(tree):
        if isinstance(node, (ast.Name, ast.Attribute)):
            ident = node.id if isinstance(node, ast.Name) else node.attr
            assert ident not in ("O_WRONLY", "O_RDWR", "O_CREAT", "write_text", "write_bytes"), f"{rel}: {ident}"
            assert ident not in FORBIDDEN_WIN, f"{rel}: {ident}"
        elif isinstance(node, ast.Constant):
            # getattr(user32, "SendInput") тощо; документація (docstring) може про них розповідати
            assert not (isinstance(node.value, str) and id(node) not in docs and win_word.search(node.value)), \
                f"{rel}: {node.value!r}"
            assert node.value != 0x40044590, f"{rel}: EVIOCGRAB"
            assert not (isinstance(node.value, str) and "/dev/uinput" in node.value), f"{rel}: uinput"


def test_raw_input_flags_only_listen():
    """Підписка Raw Input — лише RIDEV_INPUTSINK (події у фоні); жодних прапорців, що змінюють клавіатуру."""
    from core import live_keys_win as w
    assert w.RIDEV_FLAGS == 0x100
