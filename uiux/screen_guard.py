"""Вартовий екрана: жодне вікно апки не губиться поза моніторами.

Коли відключають монітор або перемикають «лише зовнішній» / «лише ноут», вікна, що стояли на
зниклому моніторі, лишаються за межами екрана. Звичайні вікна зазвичай підтягує віконний
менеджер, а вікна без рамки (overrideredirect: «Учень», «Живий друк», запрошення) — ніхто, і
перезапуск не допомагає, бо процес уже працює. Tk тут не підмога: winfo_screenwidth на X11 —
уся віртуальна площа (і може бути застарілою), на Windows — лише основний монітор.

install(root) — раз після tk.Tk(): кожні CHECK_MS перевіряє реальні монітори (Windows — WinAPI,
робоча область без панелі задач; Linux — XRandR через ctypes) і кожне показане вікно процесу
(root і всі Toplevel), яке видно менш ніж на MIN_VISIBLE px, ставить на найближчий монітор,
цілком у його межах (вікно з правого кута лишається в правому куті).
"""

from __future__ import annotations

import re
import sys
import tkinter as tk

CHECK_MS = 2000
MIN_VISIBLE = 60            # стільки px вікна (по ширині й висоті) має бути на якомусь моніторі

Rect = tuple[int, int, int, int]        # x, y, w, h

class _X11:
    """libXrandr через ctypes (XRRGetMonitors — свіжий запит до X-сервера, без запуску процесів:
    вартовий працює і в процесах, що читають клавіатуру, де subprocess заборонено тестом безпеки)."""
    lib = None

    @classmethod
    def monitors(cls) -> list[Rect]:
        import ctypes
        import ctypes.util
        if cls.lib is None:
            x11 = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
            xrr = ctypes.CDLL(ctypes.util.find_library("Xrandr") or "libXrandr.so.2")

            class Info(ctypes.Structure):
                _fields_ = [("name", ctypes.c_ulong), ("primary", ctypes.c_int),
                            ("automatic", ctypes.c_int), ("noutput", ctypes.c_int),
                            ("x", ctypes.c_int), ("y", ctypes.c_int),
                            ("width", ctypes.c_int), ("height", ctypes.c_int),
                            ("mwidth", ctypes.c_int), ("mheight", ctypes.c_int),
                            ("outputs", ctypes.c_void_p)]
            x11.XOpenDisplay.restype = ctypes.c_void_p
            x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
            x11.XDefaultRootWindow.restype = ctypes.c_ulong
            x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
            xrr.XRRGetMonitors.restype = ctypes.POINTER(Info)
            xrr.XRRGetMonitors.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int,
                                           ctypes.POINTER(ctypes.c_int)]
            xrr.XRRFreeMonitors.argtypes = [ctypes.POINTER(Info)]
            dpy = x11.XOpenDisplay(None)          # одне з'єднання на весь час роботи
            if not dpy:
                raise OSError("X display")
            cls.lib = (x11, xrr, dpy, x11.XDefaultRootWindow(dpy))
        x11, xrr, dpy, root = cls.lib
        n = ctypes.c_int(0)
        arr = xrr.XRRGetMonitors(dpy, root, 1, ctypes.byref(n))
        if not arr:
            return []
        try:
            return [(arr[i].x, arr[i].y, arr[i].width, arr[i].height) for i in range(n.value)]
        finally:
            xrr.XRRFreeMonitors(arr)


def _x11_monitors() -> list[Rect]:
    try:
        return _X11.monitors()
    except Exception:  # noqa: BLE001 — немає X11/Xrandr (Wayland без XWayland) — запасний варіант
        return []


def _win_monitors() -> list[Rect]:
    import ctypes
    from ctypes import wintypes

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    user32 = ctypes.windll.user32
    found: list[Rect] = []
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
                              ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def cb(hmon, _hdc, _rect, _data):
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
            r = info.rcWork                      # без панелі задач
            found.append((r.left, r.top, r.right - r.left, r.bottom - r.top))
        return True

    try:
        user32.EnumDisplayMonitors(None, None, proc(cb), 0)
    except Exception:  # noqa: BLE001 — не вийшло — запасний варіант нижче
        return []
    return found


def monitors(root) -> list[Rect]:
    """Прямокутники моніторів; не вдалося дізнатися — весь екран за версією Tk."""
    mons: list[Rect] = []
    if sys.platform == "win32":
        mons = _win_monitors()
    elif sys.platform.startswith("linux"):
        mons = _x11_monitors()
    mons = [m for m in mons if m[2] > 0 and m[3] > 0]
    return mons or [(0, 0, root.winfo_screenwidth(), root.winfo_screenheight())]


def _overlap(a0: int, a1: int, b0: int, b1: int) -> int:
    return max(0, min(a1, b1) - max(a0, b0))


def rescue(x: int, y: int, w: int, h: int, mons: list[Rect],
           min_visible: int = MIN_VISIBLE) -> tuple[int, int] | None:
    """None — вікно x,y,w,h досить видно на якомусь моніторі; інакше — новий лівий верхній кут:
    на найближчому моніторі (до центру вікна), цілком у його межах (не влазить — до лівого / верхнього краю)."""
    need_w, need_h = min(min_visible, w), min(min_visible, h)
    for mx, my, mw, mh in mons:
        if (_overlap(x, x + w, mx, mx + mw) >= need_w
                and _overlap(y, y + h, my, my + mh) >= need_h):
            return None
    cx, cy = x + w // 2, y + h // 2

    def dist(m: Rect) -> int:
        mx, my, mw, mh = m
        dx = max(mx - cx, 0, cx - (mx + mw))
        dy = max(my - cy, 0, cy - (my + mh))
        return dx * dx + dy * dy

    mx, my, mw, mh = min(mons, key=dist)
    nx = max(mx, min(x, mx + mw - w))
    ny = max(my, min(y, my + mh - h))
    return nx, ny


def frame_xy(win) -> tuple[int, int]:
    """Лівий верхній кут рамки вікна — у тих самих координатах, що й win.geometry("+x+y").
    Не winfo_x/winfo_y: на X11 (Xfwm4 та ін.) вони дають кут вмісту, тобто рамку + бордюр
    і заголовок, — і geometry(f"+{winfo_x}+…") щоразу зсуває вікно на ширину бордюру."""
    m = re.search(r"\+(-?\d+)\+(-?\d+)$", win.wm_geometry())    # «WxH+X+Y», від'ємне — «+-5»
    if m is None:                                  # рідкісне «-X» (від правого краю) — як раніше
        return win.winfo_x(), win.winfo_y()
    return int(m.group(1)), int(m.group(2))


def _windows(root) -> list:
    out, todo = [], [root]
    while todo:
        w = todo.pop()
        if isinstance(w, (tk.Tk, tk.Toplevel)):
            out.append(w)
        todo.extend(w.winfo_children())
    return out


def check(root) -> int:
    """Одна перевірка всіх вікон процесу; повертає, скільки вікон пересунуто."""
    mons, moved = None, 0
    for win in _windows(root):
        try:
            if not win.winfo_ismapped() or win.wm_state() in ("withdrawn", "iconic"):
                continue
            (x, y), w, h = frame_xy(win), win.winfo_width(), win.winfo_height()
            if mons is None:
                mons = monitors(root)
            new = rescue(x, y, w, h, mons)
            if new is not None:
                win.geometry(f"+{new[0]}+{new[1]}")
                moved += 1
        except tk.TclError:                       # вікно саме закривається
            continue
    return moved


def install(root, every_ms: int = CHECK_MS) -> None:
    """Раз після tk.Tk(): періодична перевірка, поки живе root."""
    def tick():
        try:
            check(root)
        except Exception:  # noqa: BLE001 — вартовий не має валити апку
            pass
        try:
            root.after(every_ms, tick)
        except tk.TclError:
            pass
    root.after(every_ms, tick)
