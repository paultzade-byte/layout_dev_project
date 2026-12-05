"""Кольори й шрифт — спільні для GUI (uiux/app.py) і картинок (uiux/render.py)."""

import sys

from core.models import Finger

BG = "#16181d"            # вікно
PANEL = "#1f2229"         # дошка
SLOT = "#2a2e37"          # порожній слот
TEXT = "#e6e8ee"
TEXT_DIM = "#8b91a0"
ACCENT = "#7aa2f7"
BUTTON = "#2c313c"
BUTTON_HOVER = "#3a4050"
KEY_TEXT = "#16181d"
FROZEN_BG = "#2c313c"     # заморожена клавіша: темна з бурштиновою рамкою
FROZEN_FG = "#f6c177"
DROP_OK = "#ffffff"       # підсвітка цілі при перетягуванні
DROP_BLOCKED = "#eb6f92"
# зони пальців — однакові для обох рук
FINGER_COLORS = {
    Finger.PINKY: "#c4a7e7",
    Finger.RING: "#9ccfd8",
    Finger.MIDDLE: "#f6c177",
    Finger.INDEX: "#a6da95",
    Finger.THUMB: "#8b91a0",
}
# нижні кнопки головного вікна — кольори груп (рамка + текст; автор 2026-11-25)
GROUP_COLORS = {
    "open": "#f6c177",       # Відкрити… — жовтий
    "save": "#7aa2f7",       # Зберегти / Зберегти як… — синій
    "run": "#c4a7e7",        # Start/Stop, Reheat — фіолетовий
    "keyboard": "#a6da95",   # На клаву / З клави — зелений
    "picture": "#9ccfd8",    # Скрін / Експорт… — бірюзовий
    "train": "#eb6f92",      # Тренування — рожевий
}


def blend(color: str, base: str, share: float) -> str:
    """Суміш двох #rrggbb: share кольору color на тлі base."""
    a = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(base[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x * share + y * (1 - share)):02x}" for x, y in zip(a, b))


# шрифт інтерфейсу: на кожній ОС — штатний (Ubuntu на Windows/macOS немає,
# і Tk підставив би випадковий)
FONT = {"win32": "Segoe UI", "darwin": "Helvetica Neue"}.get(sys.platform, "Ubuntu")
KEY_FONT = (FONT, 17, "bold")

# Масштаб інтерфейсу. Шрифти Tk задано в пунктах — їх Tk сам збільшує на екрані з
# масштабом Windows 125–200% (апка DPI-aware, див. app._windows_setup). Розміри в
# пікселях (клавіші, відступи, кнопки) — ні, тож без цього множника текст вилазив
# за клавіші. init_ui_scale() — раз після tk.Tk(); px() — для всіх пікселів інтерфейсу.
# Картинки (render.py) — без множника: там свій масштаб.
_UI_SCALE = 1.0


def windows_dpi_aware() -> None:
    """Windows: брати системний масштаб (125–200%) — ДО tk.Tk(). Без цього Windows
    малює вікно в 96 dpi і розтягує картинкою: усе розмите, а Tk думає, що масштаб 100%
    (init_ui_scale -> 1.0). Діалоги «Відкрити / Зберегти» — теж розмиті. Не Windows — нічого."""
    if sys.platform != "win32":
        return
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # system DPI aware
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def init_ui_scale(root) -> float:
    """Множник = DPI екрана / 96 (1.0 на звичайному екрані), від 1 до 3, крок 0.05."""
    global _UI_SCALE
    try:
        dpi_scale = float(root.tk.call("tk", "scaling")) * 72 / 96
    except Exception:
        dpi_scale = 1.0
    _UI_SCALE = min(3.0, max(1.0, round(dpi_scale * 20) / 20))
    return _UI_SCALE


def ui_scale() -> float:
    return _UI_SCALE


def px(n: float) -> int:
    """Пікселі інтерфейсу з урахуванням масштабу екрана."""
    return int(round(n * _UI_SCALE))


def set_window_icon(root, name: str) -> None:
    """Іконка вікна Tk (заголовок, панель задач): packaging/icons/<name>.png;
    у зібраному exe — <_MEIPASS>/icons. Немає файлу чи Tk не зміг — без іконки."""
    import tkinter as tk
    from config.paths import PROJ_DIR
    for path in (PROJ_DIR / "icons" / f"{name}.png", PROJ_DIR / "packaging" / "icons" / f"{name}.png"):
        if path.exists():
            try:
                root._icon_image = tk.PhotoImage(file=str(path))  # посилання, щоб GC не з'їв
                root.iconphoto(True, root._icon_image)
            except tk.TclError:
                pass
            return
