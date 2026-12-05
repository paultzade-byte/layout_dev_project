"""Windows-читач «Живого друку» (core/live_keys_win.py): переклад скан-кодів, AltGr, символ, Raw Input.

Усе — на підміненому user32, тож тести йдуть і на Linux; справжній Raw Input — лише на Windows.
"""

import ctypes
import sys

import pytest

from core import live_keys_win as w
from core.live_stats import LiveStats

E0, BRK = w.RI_KEY_E0, w.RI_KEY_BREAK


def test_scan_codes_match_evdev():
    assert [w.to_evdev(m, 0) for m in (0x10, 0x1E, 0x2C, 0x39, 0x0E, 0x1C, 0x2A, 0x36, 0x1D, 0x38, 0x3A, 0x01)] == \
        [16, 30, 44, 57, 14, 28, 42, 54, 29, 56, 58, 1]
    assert [w.to_evdev(m, E0) for m in (0x38, 0x1D, 0x1C, 0x5B, 0x5C, 0x47, 0x48, 0x4B, 0x4D, 0x53)] == \
        [100, 97, 96, 125, 126, 102, 103, 105, 106, 111]
    assert w.to_evdev(0x2A, E0) is None          # «фальшивий Shift» перед стрілками з NumLock
    assert w.to_evdev(0x1D, w.RI_KEY_E1) is None  # Pause
    assert w.to_evdev(0x70, 0) is None           # японські/медіа — не рахуємо


def test_break_and_autorepeat():
    tr = w.ScanTranslator()
    assert tr.feed(0x1E, 0, 1.0) == [(30, 1, 1.0)]
    assert tr.feed(0x1E, 0, 1.5) == [(30, 2, 1.5)]   # Raw Input повторює натискання — автоповтор
    assert tr.feed(0x1E, BRK, 1.6) == [(30, 0, 1.6)]
    assert tr.feed(0x48, E0, 2.0) == [(103, 1, 2.0)]


def test_phantom_ctrl_before_altgr_dropped():
    tr = w.ScanTranslator()
    assert tr.feed(0x1D, 0, 5.0) == []               # чекаємо: може, це фантом
    assert tr.feed(0x38, E0, 5.0) == [(100, 1, 5.0)]  # так — AltGr, Ctrl викинуто
    assert tr.feed(0x1D, BRK, 5.2) == []             # і його відпускання теж
    assert tr.feed(0x38, E0 | BRK, 5.2) == [(100, 0, 5.2)]
    assert tr.held == set()


def test_real_ctrl_kept():
    tr = w.ScanTranslator()
    assert tr.feed(0x1D, 0, 1.0) == []
    assert tr.feed(0x2E, 0, 1.1) == [(29, 1, 1.0), (46, 1, 1.1)]   # Ctrl+C
    assert tr.feed(0x1D, 0, 1.2) == [(29, 2, 1.2)]                 # затиснутий — автоповтор
    assert tr.feed(0x1D, BRK, 1.3) == [(29, 0, 1.3)]
    assert tr.feed(0x1D, 0, 2.0) == []
    assert tr.flush() == [(29, 1, 2.0)]                            # тиша — справжній Ctrl
    assert tr.feed(0x38, E0, 2.5) == [(100, 1, 2.5)]               # AltGr пізніше — не плутаємо


def test_altgr_does_not_break_words():
    """Слово з AltGr (ґ на розкладці з AltGr) не рветься фантомним Ctrl."""
    chars = {16: "й", 30: "ф", 34: "г"}
    stats = LiveStats(lambda code, level: chars.get(code))
    tr = w.ScanTranslator()
    t = 10.0
    seq = [(0x10, 0), (0x10, BRK), (0x1D, 0), (0x38, E0), (0x22, 0), (0x22, BRK), (0x1D, BRK), (0x38, E0 | BRK),
           (0x1E, 0), (0x1E, BRK), (0x39, 0), (0x39, BRK)]
    for make, flags in seq:
        if not flags & BRK and not (make == 0x38 and flags & E0):
            t += 0.2
        for ev in tr.feed(make, flags, t):
            stats.key(*ev)
    assert stats.words == 1 and stats.word_chars == 3


class FakeUser32:
    """Мінімум user32: розкладка вікна у фокусі, MapVirtualKeyExW, приховане вікно, черга WM_INPUT."""

    VK = {0x10: 0x51, 0x1E: 0x41, 0x39: 0x20, 0x1C: 0x0D, 0x0D: 0xBB, 0x29: 0xC0, 0xE048: 0x26}
    CHARS = {0x51: ord("Q"), 0x41: ord("A"), 0x20: 0x20, 0x0D: 0x0D, 0xBB: ord("="), 0xC0: 0x80000000 | ord("`")}

    def __init__(self):
        self.calls, self.queue, self.registered = [], [], []
        self.hkl = 0x04220422

    def GetForegroundWindow(self):
        return 77

    def GetWindowThreadProcessId(self, hwnd, pid):
        return 5

    def GetKeyboardLayout(self, tid):
        return self.hkl

    def MapVirtualKeyExW(self, code, kind, hkl):
        self.calls.append((code, kind))
        return (self.VK if kind == w.MAPVK_VSC_TO_VK_EX else self.CHARS).get(code, 0)

    def CreateWindowExW(self, *a):
        self.parent = a[8]
        return 1234

    def DestroyWindow(self, hwnd):
        self.destroyed = hwnd
        return 1

    def RegisterRawInputDevices(self, dev, n, size):
        d = dev._obj
        self.registered.append((d.usUsagePage, d.usUsage, d.dwFlags, d.hwndTarget))
        return 1

    def MsgWaitForMultipleObjectsEx(self, *a):
        return 0

    def PeekMessageW(self, msg, *a):
        if not self.queue:
            return 0
        make, flags, tick = self.queue.pop(0)
        m = msg._obj
        m.message, m.lParam, m.time = w.WM_INPUT, (make << 16) | flags, tick
        return 1

    def DispatchMessageW(self, msg):
        return 0

    def GetRawInputData(self, lparam, cmd, buf, size, header):
        raw = buf._obj
        raw.header.dwType = w.RIM_TYPEKEYBOARD
        raw.keyboard.MakeCode, raw.keyboard.Flags = lparam >> 16, lparam & 0xFFFF
        return ctypes.sizeof(raw)


def test_char_of_printable_only():
    u = FakeUser32()
    ch = w.WinChars(u)
    assert ch(16, 0) == "Q" and ch(30, 1) == "A" and ch(57, 0) == " "
    assert ch(28, 0) is None          # Enter — не друковне
    assert ch(41, 0) is None          # мертва клавіша — сама нічого не друкує
    assert ch(103, 0) is None         # ↑
    n = len(u.calls)
    ch(16, 0)
    assert len(u.calls) == n          # кеш за (клавіша, розкладка)
    u.hkl = 0x04090409
    ch(16, 0)
    assert len(u.calls) > n           # інша розкладка — заново


def test_reader_with_fake_user32():
    u = FakeUser32()
    r = w.KeyReader(u)
    r.scan()
    assert r.fds and not r.denied
    assert u.parent == w.HWND_MESSAGE
    assert u.registered == [(1, 6, w.RIDEV_INPUTSINK, 1234)]
    u.queue += [(0x1E, 0, 1000), (0x1E, BRK, 1080), (0x1D, 0, 2000)]
    assert r.poll(10) == [(30, 1, 1.0), (30, 0, 1.08)]   # Ctrl ще чекає
    assert r.poll(10) == [(29, 1, 2.0)]                  # тиша — віддали
    u.queue += [(0x10, 0, 2 ** 32 - 10), (0x10, BRK, 5)]   # лічильник мс обнулився
    (_, _, t1), (_, _, t2) = r.poll(10)
    assert t2 - t1 == pytest.approx(0.015)
    r.close()                                            # ⏸: підписку знято, вікна нема
    assert u.registered[-1][2] == w.RIDEV_REMOVE and u.destroyed == 1234 and not r.fds
    assert r._tr.held == set()
    r.scan()                                             # ▶: підписка заново
    assert r.fds and u.registered[-1] == (1, 6, w.RIDEV_INPUTSINK, 1234)
    r.close()


@pytest.mark.skipif(sys.platform != "win32", reason="справжній Raw Input — лише Windows")
def test_real_raw_input_registers():
    r = w.KeyReader()
    r.scan()
    try:
        assert r.fds
        assert isinstance(r.poll(10), list)
    finally:
        r.close()
