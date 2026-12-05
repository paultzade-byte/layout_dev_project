"""Читання клавіатур для живої статистики — Windows (Raw Input). Пара до core/live_keys.py (Linux).

Raw Input (RegisterRawInputDevices) — це підписка: Windows надсилає копію кожного
натискання ще й нашому прихованому вікну, а сама подія йде в програму у фокусі
як завжди. Заблокувати чи змінити її звідси неможливо, тож «клавіатура не
перехоплюється» — за дизайном. Хуків (SetWindowsHookEx) свідомо немає: хук
стоїть у ланцюжку і може ковтати клавіші, так працюють кейлогери. Подій не
створюємо (SendInput / keybd_event). Це перевіряє тест безпеки.

Байдуже, яка клавіатура — вбудована, USB, Bluetooth, Corne: Raw Input дає їх
однаково, нові підхоплюються самі.

Скан-коди Windows (PS/2 set 1) перекладаються в коди evdev, тож core/live_stats.py
той самий, що й на Linux. Основний блок збігається, розширені (E0) — за таблицею.
Пастка AltGr: на розкладках з AltGr Windows перед правим Alt шле фантомний
лівий Ctrl з тим самим часом; без фільтра це був би «Ctrl» і слова рвалися б.

Символ — лише «друковне чи ні»: MapVirtualKeyEx з розкладкою вікна у фокусі.
Не ToUnicodeEx: він може зіпсувати мертві клавіші в програмі, де ви друкуєте.

Жодних сокетів, файлів, логів: події йдуть лише в LiveStats у пам'яті.
"""

import ctypes
import sys

# ---- скан-код → evdev (чиста логіка, перевіряється і на Linux) ---------------------------------

RI_KEY_BREAK, RI_KEY_E0, RI_KEY_E1 = 1, 2, 4
_PLAIN_MAX = 0x58                    # 1..0x58 (Esc … F12, разом з цифровим блоком) — коди ті самі, що в evdev
E0_TO_EVDEV = {
    0x1C: 96,    # Enter цифрового блоку
    0x1D: 97,    # правий Ctrl
    0x35: 98,    # / цифрового блоку
    0x38: 100,   # правий Alt (AltGr)
    0x47: 102,   # Home
    0x48: 103,   # ↑
    0x49: 104,   # PgUp
    0x4B: 105,   # ←
    0x4D: 106,   # →
    0x4F: 107,   # End
    0x50: 108,   # ↓
    0x51: 109,   # PgDn
    0x52: 110,   # Insert
    0x53: 111,   # Delete
    0x5B: 125,   # лівий Win
    0x5C: 126,   # правий Win
    0x5D: 127,   # Menu
}
EVDEV_TO_SCAN = {v: 0xE000 | k for k, v in E0_TO_EVDEV.items()}
LCTRL, RALT_E0 = 0x1D, 0x38
PHANTOM_S = 0.002                    # фантомний Ctrl і AltGr приходять з однаковим часом


def to_evdev(make: int, flags: int) -> int | None:
    """Скан-код Raw Input → код evdev; None — клавіша, яку не рахуємо (Pause, медіа, невідомі)."""
    if flags & RI_KEY_E1:
        return None                  # Pause/Break: E1 1D 45
    if flags & RI_KEY_E0:
        return E0_TO_EVDEV.get(make)
    return make if 0 < make <= _PLAIN_MAX else None


class ScanTranslator:
    """Потік подій Raw Input (make, flags, t) → [(code evdev, value, t)] як у KeyReader.poll().

    value: 1 — натиснуто, 0 — відпущено, 2 — автоповтор (Raw Input повторює натискання).
    Фантомний лівий Ctrl перед AltGr відкидається: його тримаємо, доки не прийде наступна
    подія, і викидаємо, якщо це AltGr за ≤ PHANTOM_S.
    """

    def __init__(self):
        self.held: set[int] = set()
        self._pending = None             # (t) відкладеного лівого Ctrl

    def feed(self, make: int, flags: int, t: float) -> list:
        out = []
        down = not flags & RI_KEY_BREAK
        if self._pending is not None:
            pt = self._pending
            self._pending = None
            if not (down and flags & RI_KEY_E0 and make == RALT_E0 and t - pt <= PHANTOM_S):
                out += self._emit(29, True, pt)
        if down and make == LCTRL and not flags & (RI_KEY_E0 | RI_KEY_E1) and 29 not in self.held:
            self._pending = t
            return out
        if not down and make == LCTRL and not flags & (RI_KEY_E0 | RI_KEY_E1) and 29 not in self.held:
            return out                   # відпускання фантомного Ctrl
        code = to_evdev(make, flags)
        if code is not None:
            out += self._emit(code, down, t)
        return out

    def flush(self) -> list:
        """Подій більше нема (тиша) — відкладений Ctrl був справжнім."""
        if self._pending is None:
            return []
        t, self._pending = self._pending, None
        return self._emit(29, True, t)

    def _emit(self, code, down, t):
        if not down:
            self.held.discard(code)
            return [(code, 0, t)]
        value = 2 if code in self.held else 1
        self.held.add(code)
        return [(code, value, t)]


# ---- символ поточної розкладки ------------------------------------------------------------------

MAPVK_VK_TO_CHAR, MAPVK_VSC_TO_VK_EX = 2, 3
_DEAD = 0x80000000


class WinChars:
    """char_of(code evdev, level) → символ розкладки вікна у фокусі або None. Лише «друковне чи ні».

    level не враховується: MapVirtualKeyEx дає базовий символ клавіші (Shift/AltGr на
    «друковне чи ні» не впливають). Мертва клавіша — None (сама нічого не друкує).
    """

    def __init__(self, user32=None):
        self._u = user32 or _user32()
        self._cache: dict = {}

    def layout(self):
        u = self._u
        tid = u.GetWindowThreadProcessId(u.GetForegroundWindow(), None)
        return u.GetKeyboardLayout(tid)

    def __call__(self, code: int, level: int) -> str | None:
        hkl = self.layout()
        key = (code, hkl)
        if key not in self._cache:
            self._cache[key] = self._lookup(code, hkl)
        return self._cache[key]

    def _lookup(self, code, hkl):
        scan = EVDEV_TO_SCAN.get(code, code if 0 < code <= _PLAIN_MAX else 0)
        if not scan:
            return None
        vk = self._u.MapVirtualKeyExW(scan, MAPVK_VSC_TO_VK_EX, hkl)
        if not vk:
            return None
        ch = self._u.MapVirtualKeyExW(vk, MAPVK_VK_TO_CHAR, hkl)
        if not ch or ch & _DEAD:
            return None
        ch &= 0xFFFF
        return chr(ch) if ch >= 0x20 and ch != 0x7F else None

    def close(self):
        pass


# ---- Raw Input ----------------------------------------------------------------------------------

WM_INPUT, RID_INPUT, RIM_TYPEKEYBOARD = 0x00FF, 0x10000003, 1
RIDEV_INPUTSINK, RIDEV_REMOVE = 0x00000100, 0x00000001
RIDEV_FLAGS = RIDEV_INPUTSINK        # події і тоді, коли фокус в іншій програмі; більше нічого
HWND_MESSAGE = -3
PM_REMOVE, QS_ALLINPUT, MWMO_INPUTAVAILABLE = 1, 0x04FF, 4
_TICK_WRAP = 2 ** 32 / 1000          # час повідомлень — мс від старту, 32 біти


class _RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", ctypes.c_ushort), ("usUsage", ctypes.c_ushort),
                ("dwFlags", ctypes.c_uint32), ("hwndTarget", ctypes.c_void_p)]


class _RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [("dwType", ctypes.c_uint32), ("dwSize", ctypes.c_uint32),
                ("hDevice", ctypes.c_void_p), ("wParam", ctypes.c_size_t)]


class _RAWKEYBOARD(ctypes.Structure):
    _fields_ = [("MakeCode", ctypes.c_ushort), ("Flags", ctypes.c_ushort), ("Reserved", ctypes.c_ushort),
                ("VKey", ctypes.c_ushort), ("Message", ctypes.c_uint32), ("ExtraInformation", ctypes.c_uint32)]


class _RAWINPUT(ctypes.Structure):
    _fields_ = [("header", _RAWINPUTHEADER), ("keyboard", _RAWKEYBOARD)]


class _MSG(ctypes.Structure):
    _fields_ = [("hwnd", ctypes.c_void_p), ("message", ctypes.c_uint), ("wParam", ctypes.c_size_t),
                ("lParam", ctypes.c_ssize_t), ("time", ctypes.c_uint32), ("x", ctypes.c_long), ("y", ctypes.c_long)]


def _user32():
    u = ctypes.WinDLL("user32", use_last_error=True)
    vp, ui = ctypes.c_void_p, ctypes.c_uint
    sig = {
        "CreateWindowExW": (vp, [ctypes.c_uint32, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32,
                                 ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, vp, vp, vp, vp]),
        "DestroyWindow": (ctypes.c_int, [vp]),
        "RegisterRawInputDevices": (ctypes.c_int, [ctypes.POINTER(_RAWINPUTDEVICE), ui, ui]),
        "GetRawInputData": (ui, [vp, ui, vp, ctypes.POINTER(ui), ui]),
        "MsgWaitForMultipleObjectsEx": (ctypes.c_uint32, [ctypes.c_uint32, vp, ctypes.c_uint32,
                                                           ctypes.c_uint32, ctypes.c_uint32]),
        "PeekMessageW": (ctypes.c_int, [ctypes.POINTER(_MSG), vp, ui, ui, ui]),
        "DispatchMessageW": (ctypes.c_ssize_t, [ctypes.POINTER(_MSG)]),
        "GetForegroundWindow": (vp, []),
        "GetWindowThreadProcessId": (ctypes.c_uint32, [vp, vp]),
        "GetKeyboardLayout": (vp, [ctypes.c_uint32]),
        "MapVirtualKeyExW": (ui, [ui, ui, vp]),
    }
    for name, (res, args) in sig.items():
        f = getattr(u, name)
        f.restype, f.argtypes = res, args
    return u


class KeyReader:
    """Усі клавіатури разом через Raw Input. Той самий інтерфейс, що й core.live_keys.KeyReader:
    scan() / poll(timeout_ms) → [(code evdev, value, t)] / close() / fds / denied.

    Усі виклики — з одного потоку: приховане вікно отримує події в черзі того потоку, що його створив.
    """

    def __init__(self, user32=None):
        self._u = user32
        self._hwnd = None
        self.fds: dict = {}              # {"raw-input": hwnd}, коли підписка є
        self.denied = False              # на Windows прав не потрібно
        self._tr = ScanTranslator()
        self._msg = _MSG()
        self._last_tick = None
        self._wraps = 0

    def scan(self):
        if self.fds:
            return
        if sys.platform != "win32" and self._u is None:
            raise OSError("Raw Input — лише Windows")
        u = self._u = self._u or _user32()
        hwnd = u.CreateWindowExW(0, "STATIC", "ukr-live", 0, 0, 0, 0, 0, HWND_MESSAGE, None, None, None)
        if not hwnd:
            raise ctypes.WinError(ctypes.get_last_error())
        dev = _RAWINPUTDEVICE(1, 6, RIDEV_FLAGS, hwnd)      # Generic Desktop / Keyboard
        if not u.RegisterRawInputDevices(ctypes.byref(dev), 1, ctypes.sizeof(dev)):
            err = ctypes.get_last_error()
            u.DestroyWindow(hwnd)
            raise ctypes.WinError(err)
        self._hwnd = hwnd
        self.fds = {"raw-input": hwnd}

    def _time(self, tick: int) -> float:
        if self._last_tick is not None and tick < self._last_tick - 2 ** 31:
            self._wraps += 1             # 49,7 доби від старту — лічильник обнулився
        self._last_tick = tick
        return tick / 1000 + self._wraps * _TICK_WRAP

    def _read(self, lparam) -> tuple | None:
        raw = _RAWINPUT()
        size = ctypes.c_uint(ctypes.sizeof(raw))
        n = self._u.GetRawInputData(lparam, RID_INPUT, ctypes.byref(raw), ctypes.byref(size),
                                    ctypes.sizeof(_RAWINPUTHEADER))
        if n in (0, 0xFFFFFFFF) or raw.header.dwType != RIM_TYPEKEYBOARD:
            return None
        kb = raw.keyboard
        if kb.MakeCode in (0, 0xFF):     # 0xFF — переповнення буфера клавіатури
            return None
        return kb.MakeCode, kb.Flags

    def poll(self, timeout_ms: int = 500) -> list:
        if not self.fds:
            self.scan()
        u, msg = self._u, self._msg
        out = []
        u.MsgWaitForMultipleObjectsEx(0, None, timeout_ms, QS_ALLINPUT, MWMO_INPUTAVAILABLE)
        while u.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
            if msg.message == WM_INPUT:
                key = self._read(msg.lParam)
                if key:
                    out += self._tr.feed(*key, self._time(msg.time))
            u.DispatchMessageW(ctypes.byref(msg))   # WM_INPUT теж: система звільняє дані
        if not out:
            out = self._tr.flush()
        return out

    def close(self):
        if self._hwnd:
            dev = _RAWINPUTDEVICE(1, 6, RIDEV_REMOVE, None)
            self._u.RegisterRawInputDevices(ctypes.byref(dev), 1, ctypes.sizeof(dev))
            self._u.DestroyWindow(self._hwnd)
            self._hwnd = None
        self.fds = {}
        self._tr = ScanTranslator()      # пауза/закриття: затиснуті клавіші й відкладений Ctrl — забути
