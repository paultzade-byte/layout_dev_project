"""uiux.screen_guard: вікно поза моніторами — назад на найближчий, у межах екрана."""

from uiux.screen_guard import rescue

LAPTOP = (0, 0, 1920, 1080)
EXT = (1920, 0, 2560, 1440)


def test_visible_window_untouched():
    assert rescue(100, 100, 340, 500, [LAPTOP]) is None
    assert rescue(3000, 60, 340, 500, [LAPTOP, EXT]) is None
    assert rescue(1900, 60, 340, 500, [LAPTOP, EXT]) is None          # на межі двох моніторів


def test_partly_visible_enough_untouched():
    assert rescue(1920 - 80, 100, 340, 500, [LAPTOP]) is None         # 80 px видно — можна схопити


def test_lost_after_only_external():
    # «Учень» у правому куті зовнішнього (сумарно 4480 px), лишився лише зовнішній на 0..2560
    assert rescue(4116, 60, 340, 508, [(0, 0, 2560, 1440)]) == (2220, 60)


def test_lost_after_monitor_unplugged_goes_to_nearest():
    assert rescue(3000, 60, 340, 500, [LAPTOP]) == (1580, 60)
    assert rescue(-1500, 900, 340, 500, [LAPTOP]) == (0, 580)          # був лівіше й нижче
    assert rescue(100, -900, 340, 500, [LAPTOP]) == (100, 0)


def test_nearest_of_several():
    left = (-1920, 0, 1920, 1080)
    assert rescue(5000, 100, 300, 300, [left, LAPTOP]) == (1620, 100)
    assert rescue(-5000, 100, 300, 300, [left, LAPTOP]) == (-1920, 100)


def test_bigger_than_monitor_pinned_top_left():
    assert rescue(5000, 50, 3000, 2000, [LAPTOP]) == (0, 0)


def test_tiny_window_needs_only_own_size():
    assert rescue(1890, 10, 30, 30, [LAPTOP]) is None           # видно цілком
    assert rescue(1900, 10, 30, 30, [LAPTOP]) == (1890, 10)


# --- справжні вікна Tk (потрібен дисплей: xvfb-run) ---------------------------

import os  # noqa: E402
import sys  # noqa: E402

import pytest  # noqa: E402

from uiux import screen_guard  # noqa: E402

needs_display = pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt",
                                   reason="немає дисплея (xvfb-run)")


@pytest.fixture
def tkroot():
    tk = pytest.importorskip("tkinter")
    root = tk.Tk()
    yield root
    try:
        root.destroy()
    except tk.TclError:
        pass


def _show(win, x, y):
    win.geometry(f"200x150+{x}+{y}")
    win.update()


@needs_display
def test_check_moves_lost_windows_back(tkroot, monkeypatch):
    import tkinter as tk
    monkeypatch.setattr(screen_guard, "monitors", lambda root: [(0, 0, 800, 600)])
    tkroot.overrideredirect(True)                 # як «Учень»: WM його не підтягує
    _show(tkroot, 3000, 40)
    frame = tk.Frame(tkroot)
    frame.pack()
    nested = tk.Toplevel(frame)                   # Toplevel усередині Frame теж знаходиться
    nested.overrideredirect(True)
    _show(nested, -900, 700)
    hidden = tk.Toplevel(tkroot)
    _show(hidden, 5000, 5000)
    hidden.withdraw()                             # сховане не чіпаємо
    tkroot.update()
    assert screen_guard.check(tkroot) == 2
    tkroot.update()
    assert (tkroot.winfo_x(), tkroot.winfo_y()) == (600, 40)    # у правий край, висота та сама
    assert (nested.winfo_x(), nested.winfo_y()) == (0, 450)
    assert screen_guard.check(tkroot) == 0                       # уже на екрані — більше не рухаємо


@needs_display
def test_check_leaves_visible_windows(tkroot, monkeypatch):
    monkeypatch.setattr(screen_guard, "monitors", lambda root: [(0, 0, 800, 600), (800, 0, 1920, 1080)])
    tkroot.overrideredirect(True)
    _show(tkroot, 1500, 300)
    assert screen_guard.check(tkroot) == 0


@needs_display
def test_install_ticks_and_survives_destroy(tkroot, monkeypatch):
    calls = []
    monkeypatch.setattr(screen_guard, "check", lambda root: calls.append(1))
    screen_guard.install(tkroot, every_ms=10)
    for _ in range(50):
        tkroot.update()
        if len(calls) >= 2:
            break
        import time
        time.sleep(0.01)
    assert len(calls) >= 2                        # перевіряє періодично
    tkroot.destroy()                              # і не падає після закриття


@needs_display
def test_install_swallows_errors(tkroot, monkeypatch):
    def boom(root):
        raise OSError("немає X")
    monkeypatch.setattr(screen_guard, "check", boom)
    screen_guard.install(tkroot, every_ms=5)
    import time
    for _ in range(10):
        tkroot.update()
        time.sleep(0.01)                          # виняток у вартовому апку не валить


@needs_display
def test_monitors_fallback_to_tk(tkroot, monkeypatch):
    monkeypatch.setattr(screen_guard, "_x11_monitors", lambda: [])
    monkeypatch.setattr(screen_guard, "_win_monitors", lambda: [])
    assert screen_guard.monitors(tkroot) == [(0, 0, tkroot.winfo_screenwidth(), tkroot.winfo_screenheight())]
    monkeypatch.setattr(screen_guard, "_x11_monitors", lambda: [(0, 0, 0, 0), (0, 0, 640, 480)])
    monkeypatch.setattr(screen_guard, "_win_monitors", lambda: [(0, 0, 0, 0), (0, 0, 640, 480)])
    assert screen_guard.monitors(tkroot) == [(0, 0, 640, 480)]   # порожні прямокутники відкидаються


@needs_display
@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="X11")
def test_x11_monitors_real_display():
    mons = screen_guard._x11_monitors()
    assert mons and all(w > 0 and h > 0 for _, _, w, h in mons)


# --- uiux.widgets: place_over / keep_on_screen --------------------------------

@needs_display
def test_keep_on_screen_pulls_grown_window_in(tkroot):
    import tkinter as tk
    from uiux.widgets import keep_on_screen
    sw, sh = tkroot.winfo_screenwidth(), tkroot.winfo_screenheight()
    win = tk.Toplevel(tkroot)
    win.overrideredirect(True)
    tk.Frame(win, width=300, height=200).pack()
    win.geometry(f"+{sw - 100}+{sh - 100}")       # виріс на місці — вилазить за правий нижній край
    win.update()
    keep_on_screen(win)
    win.update()
    assert win.winfo_x() + 300 <= sw and win.winfo_y() + 200 <= sh


class _XfwmWin:
    """Вікно як під Xfwm4: winfo_x/y — кут вмісту (рамка + бордюр 2 і заголовок 30),
    wm_geometry / geometry("+x+y") — кут рамки."""
    def __init__(self, x, y, w=300, h=900):
        self.x, self.y, self.w, self.h = x, y, w, h

    def update_idletasks(self):
        pass

    def wm_geometry(self):
        return f"{self.w}x{self.h}+{self.x}+{self.y}"

    def geometry(self, spec):
        _, x, y = spec.split("+")
        self.x, self.y = int(x), int(y)

    def winfo_x(self):
        return self.x + 2

    def winfo_y(self):
        return self.y + 30

    winfo_width = winfo_reqwidth = lambda self: self.w
    winfo_height = winfo_reqheight = lambda self: self.h
    winfo_screenwidth = lambda self: 1920
    winfo_screenheight = lambda self: 1080


def test_keep_on_screen_does_not_drift_right():
    """Esc у тренажері -> _fit_text -> keep_on_screen: вікно, притиснуте до низу екрана, щоразу
    їхало вправо на бордюр (бралось winfo_x — кут вмісту — і писалось як кут рамки)."""
    from uiux.widgets import keep_on_screen
    win = _XfwmWin(500, 300)                      # високе: низ вилазить — y підтягується
    keep_on_screen(win)
    first = (win.x, win.y)
    for _ in range(5):
        keep_on_screen(win)
    assert win.x == 500 and (win.x, win.y) == first


def test_frame_xy_negative_and_fallback():
    from uiux.screen_guard import frame_xy
    win = _XfwmWin(-40, 10)
    assert frame_xy(win) == (-40, 10)             # Tk пише «+-40»
    win.wm_geometry = lambda: "300x900-5+10"      # відлік від правого краю — як раніше, winfo
    assert frame_xy(win) == (-38, 40)


@needs_display
def test_place_over_centers_and_fits(tkroot):
    import tkinter as tk
    from uiux.widgets import place_over
    tkroot.geometry("400x300+100+100")
    tkroot.update()
    win = tk.Toplevel(tkroot)
    tk.Frame(win, width=100, height=50).pack()
    place_over(win, tkroot)
    win.update()
    cx = win.winfo_x() + win.winfo_reqwidth() // 2
    assert abs(cx - (tkroot.winfo_rootx() + 200)) <= 2
    assert win.winfo_x() >= 0 and win.winfo_y() >= 0


# --- Windows-частина на підробленому WinAPI (іде й на Linux) ------------------------

def test_win_monitors_with_fake_user32(monkeypatch):
    import ctypes

    rects = {11: (0, 0, 1920, 1040), 12: (-1280, 100, 0, 1124)}     # робочі області (без панелі)

    class FakeUser32:
        def EnumDisplayMonitors(self, hdc, clip, proc, data):
            for h in rects:
                if not proc(h, None, None, 0):
                    break
            return True

        def GetMonitorInfoW(self, hmon, ref):
            info = ref._obj
            info.rcWork.left, info.rcWork.top, info.rcWork.right, info.rcWork.bottom = rects[hmon]
            return True

    monkeypatch.setattr(ctypes, "windll", type("W", (), {"user32": FakeUser32()})(), raising=False)
    monkeypatch.setattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE, raising=False)
    assert screen_guard._win_monitors() == [(0, 0, 1920, 1040), (-1280, 100, 1280, 1024)]


def test_win_monitors_failure_is_empty(monkeypatch):
    import ctypes

    class Broken:
        def EnumDisplayMonitors(self, *a):
            raise OSError("нема")
    monkeypatch.setattr(ctypes, "windll", type("W", (), {"user32": Broken()})(), raising=False)
    monkeypatch.setattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE, raising=False)
    assert screen_guard._win_monitors() == []


def test_monitors_dispatch_by_platform(monkeypatch):
    class Root:
        def winfo_screenwidth(self):
            return 800

        def winfo_screenheight(self):
            return 600
    monkeypatch.setattr(screen_guard, "_win_monitors", lambda: [(0, 0, 1920, 1040)])
    monkeypatch.setattr(screen_guard, "_x11_monitors", lambda: [(0, 0, 2560, 1440)])
    monkeypatch.setattr(screen_guard.sys, "platform", "win32")
    assert screen_guard.monitors(Root()) == [(0, 0, 1920, 1040)]
    monkeypatch.setattr(screen_guard.sys, "platform", "linux")
    assert screen_guard.monitors(Root()) == [(0, 0, 2560, 1440)]
    monkeypatch.setattr(screen_guard.sys, "platform", "darwin")
    assert screen_guard.monitors(Root()) == [(0, 0, 800, 600)]


def test_x11_failure_is_empty(monkeypatch):
    def boom():
        raise OSError("нема libXrandr")
    monkeypatch.setattr(screen_guard._X11, "monitors", staticmethod(boom))
    assert screen_guard._x11_monitors() == []
