"""Читання клавіатур на вході в систему — для живої статистики (Linux).

Те саме, що робить keyd (src/device.c): відкрити /dev/input/event*, лишити ті,
де є літерні клавіші, і читати struct input_event. Тому байдуже, яка клавіатура —
вбудована в ноут, USB чи Bluetooth: ядро дає їх однаково, а нові (підключив
Corne) підхоплюються повторним скануванням раз на RESCAN_S.

Безпека — свідомо мінімально:
  • лише читання (O_RDONLY); пристрій НЕ захоплюється (EVIOCGRAB, як у keyd, не
    робимо) і подій не створюємо (жодного uinput) — клавіатура працює як була;
  • жодних сокетів, D-Bus, файлів, логів: події йдуть лише в LiveStats у пам'яті;
  • до /dev/input потрібен доступ (група input). Якщо його нема — повідомляємо,
    root не просимо.
Якщо клавіатуру захопив keyd чи input-remapper, фізичний пристрій мовчить, а
говорить їхній віртуальний — його й читаємо, тож подвійного рахунку нема.

Символ — з поточної розкладки X (група us/ua з XkbGetState, keysym клавіші
на рівні Shift/AltGr) і keysym → Unicode через libxkbcommon. Без Xlib-пакетів:
ctypes до системних libX11 / libxkbcommon. Тільки X11 (на Wayland група недоступна).
"""

import ctypes
import ctypes.util
import errno
import fcntl
import os
import select
import struct
import time

INPUT_DIR = "/dev/input"
RESCAN_S = 2.0
EV_KEY = 1
_EVENT = struct.Struct("llHHi")          # struct input_event (64-біт): timeval, type, code, value
_LETTERS = (16, 30, 44, 57)              # Q, A, Z, SPACE — «це клавіатура»
_DUP_S = 0.003                           # та сама подія з двох пристроїв за 3 мс — одна


def _ioc_read(nr: int, size: int) -> int:
    return (2 << 30) | (size << 16) | (ord("E") << 8) | nr


def _is_keyboard(fd: int) -> bool:
    bits = bytearray(96)                 # KEY_MAX/8 + 1
    try:
        fcntl.ioctl(fd, _ioc_read(0x20 + EV_KEY, len(bits)), bits)   # EVIOCGBIT(EV_KEY)
    except OSError:
        return False
    return all(bits[k // 8] >> (k % 8) & 1 for k in _LETTERS)


def device_name(fd: int) -> str:
    buf = bytearray(256)
    try:
        fcntl.ioctl(fd, _ioc_read(0x06, len(buf)), buf)               # EVIOCGNAME
    except OSError:
        return "?"
    return buf.split(b"\0", 1)[0].decode("utf-8", "replace")


class KeyReader:
    """Усі клавіатури разом. poll(timeout) → [(code, value, t)] лише EV_KEY."""

    def __init__(self, input_dir: str = INPUT_DIR):
        self.input_dir = input_dir
        self.fds: dict[str, int] = {}        # шлях → fd (лише клавіатури)
        self.skipped: set[str] = set()       # не клавіатури — не відкриваємо знову
        self.denied = 0                      # скільки event* без доступу
        self._next_scan = 0.0
        self._poll = select.poll()
        self._last: tuple | None = None

    def scan(self):
        self._next_scan = time.monotonic() + RESCAN_S
        try:
            names = [n for n in os.listdir(self.input_dir) if n.startswith("event")]
        except OSError:
            return
        denied = 0
        for n in names:
            path = os.path.join(self.input_dir, n)
            if path in self.fds or path in self.skipped:
                continue
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
            except PermissionError:
                denied += 1
                continue
            except OSError:
                continue
            if _is_keyboard(fd):
                self.fds[path] = fd
                self._poll.register(fd, select.POLLIN)
            else:
                os.close(fd)
                self.skipped.add(path)
        self.denied = denied
        self.skipped &= {os.path.join(self.input_dir, n) for n in names}

    def _drop(self, path: str):
        fd = self.fds.pop(path)
        try:
            self._poll.unregister(fd)
        except KeyError:
            pass
        os.close(fd)

    def poll(self, timeout_ms: int = 500) -> list:
        if time.monotonic() >= self._next_scan:
            self.scan()
        out = []
        by_fd = {fd: p for p, fd in self.fds.items()}
        for fd, _ in self._poll.poll(timeout_ms):
            path = by_fd.get(fd)
            if path is None:
                continue
            try:
                data = os.read(fd, _EVENT.size * 64)
            except OSError as e:
                if e.errno != errno.EAGAIN:
                    self._drop(path)             # від'єднали (Bluetooth заснув тощо)
                continue
            for i in range(0, len(data) - _EVENT.size + 1, _EVENT.size):
                sec, usec, typ, code, value = _EVENT.unpack_from(data, i)
                if typ != EV_KEY:
                    continue
                t = sec + usec / 1e6
                last = self._last
                if last and last[0] != fd and last[1:3] == (code, value) and t - last[3] < _DUP_S:
                    continue
                self._last = (fd, code, value, t)
                out.append((code, value, t))
        return out

    def close(self):
        for path in list(self.fds):
            self._drop(path)


class _XkbState(ctypes.Structure):
    _fields_ = [("group", ctypes.c_ubyte), ("locked_group", ctypes.c_ubyte),
                ("base_group", ctypes.c_ushort), ("latched_group", ctypes.c_short),
                ("mods", ctypes.c_ubyte), ("base_mods", ctypes.c_ubyte),
                ("latched_mods", ctypes.c_ubyte), ("locked_mods", ctypes.c_ubyte),
                ("compat_state", ctypes.c_ubyte), ("grab_mods", ctypes.c_ubyte),
                ("compat_grab_mods", ctypes.c_ubyte), ("lookup_mods", ctypes.c_ubyte),
                ("compat_lookup_mods", ctypes.c_ubyte), ("ptr_buttons", ctypes.c_ushort)]


class XkbChars:
    """char_of(code evdev, level 0..3) → символ поточної розкладки X або None.

    Своє з'єднання з X — лише для читання розкладки; викликати з одного потоку.
    """

    def __init__(self):
        x11 = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
        xkb = ctypes.CDLL(ctypes.util.find_library("xkbcommon") or "libxkbcommon.so.0")
        x11.XOpenDisplay.restype = ctypes.c_void_p
        x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x11.XkbGetState.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(_XkbState)]
        x11.XkbKeycodeToKeysym.restype = ctypes.c_ulong
        x11.XkbKeycodeToKeysym.argtypes = [ctypes.c_void_p, ctypes.c_ubyte, ctypes.c_int, ctypes.c_int]
        x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
        xkb.xkb_keysym_to_utf32.restype = ctypes.c_uint32
        xkb.xkb_keysym_to_utf32.argtypes = [ctypes.c_uint32]
        self._x11, self._xkb = x11, xkb
        self._dpy = x11.XOpenDisplay(None)
        if not self._dpy:
            raise OSError("немає з'єднання з X (DISPLAY) — потрібен X11")
        self._state = _XkbState()
        self._cache: dict = {}

    def group(self) -> int:
        self._x11.XkbGetState(self._dpy, 0x100, ctypes.byref(self._state))   # XkbUseCoreKbd
        return self._state.group

    def __call__(self, code: int, level: int) -> str | None:
        key = (code, self.group(), level)
        if key not in self._cache:
            self._cache[key] = self._lookup(*key)
        return self._cache[key]

    def _lookup(self, code, group, level):
        if code + 8 > 255:
            return None
        sym = self._x11.XkbKeycodeToKeysym(self._dpy, code + 8, group, level)
        if not sym and level >= 2:
            return None                       # AltGr на клавіші без 3-го рівня — нічого
        u = self._xkb.xkb_keysym_to_utf32(sym) if sym else 0
        return chr(u) if u >= 0x20 and u != 0x7F else None

    def close(self):
        if self._dpy:
            self._x11.XCloseDisplay(self._dpy)
            self._dpy = None
