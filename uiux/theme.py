"""Кольори й шрифт GUI — зі скіна (config/skins.json).

Активний скін — settings.json "skin" (вікно «Налаштування», uiux/settings_window.py); змінна
середовища UKR_SKIN перекриває (тести, скріни). Читається ОДИН раз — під час імпорту: зміна
скіна діє після перезапуску. Невідомий / відсутній — «nostalgia» (старий дизайн, кольори 1:1
з колишніх констант цього файлу).

Картинки (uiux/render.py: «Скрін», «На клаву») від скіна не залежать — там NOSTALGIA.
"""

import json
import os
import re
import sys

from core.models import Finger

DEFAULT_SKIN = "nostalgia"

# старий дизайн (до 2026-12-12) — запасний, якщо skins.json немає / зіпсований, і палітра картинок
NOSTALGIA = {
    "title": "Ностальгія", "dark": True,
    "bg": "#16181d", "panel": "#1f2229", "slot": "#2a2e37",
    "text": "#e6e8ee", "text_dim": "#8b91a0",
    "accent": "#7aa2f7", "accent_text": "#16181d",
    "button": "#2c313c", "button_hover": "#3a4050", "button_text": "#e6e8ee",
    "line": "#2c313c",
    "key_face": "#2a2e37", "key_text": "#16181d", "key_line": "#16181d",
    "frozen_bg": "#2c313c", "frozen_fg": "#f6c177",
    "drop_ok": "#ffffff", "drop_blocked": "#eb6f92",
    "fingers": {"pinky": "#c4a7e7", "ring": "#9ccfd8", "middle": "#f6c177", "index": "#a6da95",
                "thumb": "#8b91a0"},
    "groups": {"open": "#f6c177", "save": "#7aa2f7", "run": "#c4a7e7", "keyboard": "#a6da95",
               "picture": "#9ccfd8", "train": "#eb6f92"},
    "key_style": "fill", "button_style": "outline", "radius": 6,
    "font": {"linux": "Ubuntu", "win32": "Segoe UI", "darwin": "Helvetica Neue"},
    "mono": {"linux": "Ubuntu Mono", "win32": "Consolas", "darwin": "Menlo"},
}

KEY_STYLES = ("fill", "bar", "led", "tint", "ink", "relief")
BUTTON_STYLES = ("outline", "bar", "led", "tint", "ink", "relief")
_FINGERS = {"pinky": Finger.PINKY, "ring": Finger.RING, "middle": Finger.MIDDLE, "index": Finger.INDEX,
            "thumb": Finger.THUMB}


def skins_file():
    from config.paths import CONFIG_DIR
    return CONFIG_DIR / "skins.json"


def load_skins() -> tuple[list[str], dict]:
    """(порядок, {назва: скін}) з config/skins.json; немає / зіпсований — лише nostalgia."""
    try:
        data = json.loads(skins_file().read_text(encoding="utf-8"))
        skins = {k: v for k, v in data["skins"].items() if isinstance(v, dict)}
        order = [n for n in data.get("order", list(skins)) if n in skins]
        order += [n for n in skins if n not in order]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return [DEFAULT_SKIN], {DEFAULT_SKIN: NOSTALGIA}
    skins.setdefault(DEFAULT_SKIN, NOSTALGIA)
    if DEFAULT_SKIN not in order:
        order.insert(0, DEFAULT_SKIN)
    return order, skins


def chosen_skin(skins: dict | None = None) -> str:
    """UKR_SKIN > settings "skin" > nostalgia (невідома назва — теж nostalgia).
    Фічафлаг skins вимкнено (core/features.py) — завжди nostalgia."""
    from core import features
    if not features.enabled("skins"):
        return DEFAULT_SKIN
    if skins is None:
        skins = load_skins()[1]
    name = os.environ.get("UKR_SKIN")
    if not name:
        try:
            from config import settings
            name = settings.load().get("skin")
        except Exception:
            name = None
    return name if isinstance(name, str) and name in skins else DEFAULT_SKIN


_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


def _ok(value, fallback):
    """Значення скіна того ж виду, що й у nostalgia (колір #rrggbb — саме колір), інакше — nostalgia."""
    if isinstance(fallback, str) and _COLOR.fullmatch(fallback):
        return value if isinstance(value, str) and _COLOR.fullmatch(value) else fallback
    if isinstance(fallback, bool):
        return value if isinstance(value, bool) else fallback
    if isinstance(fallback, int):
        return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 30 else fallback
    return value if isinstance(value, type(fallback)) else fallback


def merged_skin(skin: dict) -> dict:
    """Скін поверх nostalgia ключ за ключем, і вкладені словники (fingers, groups, font, mono) теж:
    неповний чи зіпсований скін не валить імпорт. finger_bars / finger_fills — поверх fingers скіна."""
    skin = skin if isinstance(skin, dict) else {}
    out = {}
    for key, base in NOSTALGIA.items():
        value = skin.get(key)
        if isinstance(base, dict):
            value = value if isinstance(value, dict) else {}
            out[key] = {k: _ok(value.get(k), v) for k, v in base.items()}
        else:
            out[key] = base if value is None else _ok(value, base)
    for key in ("finger_bars", "finger_fills"):
        value = skin.get(key) if isinstance(skin.get(key), dict) else {}
        out[key] = {k: _ok(value.get(k), v) for k, v in out["fingers"].items()}
    if isinstance(skin.get("display"), dict):   # необов'язковий шрифт заголовка
        out["display"] = {k: _ok(skin["display"].get(k), v) for k, v in out["font"].items()}
    return out


SKIN_ORDER, SKINS = load_skins()
SKIN = chosen_skin(SKINS)
_S = merged_skin(SKINS[SKIN])
_PLATFORM = "win32" if sys.platform == "win32" else "darwin" if sys.platform == "darwin" else "linux"

SKIN_TITLE = _S["title"]
DARK = bool(_S["dark"])
BG = _S["bg"]                 # вікно
PANEL = _S["panel"]           # дошка
SLOT = _S["slot"]             # порожній слот
TEXT = _S["text"]
TEXT_DIM = _S["text_dim"]
ACCENT = _S["accent"]
ACCENT_TEXT = _S["accent_text"]   # текст на ACCENT (вибрана кнопка, курсор тренажера)
BUTTON = _S["button"]
BUTTON_HOVER = _S["button_hover"]
BUTTON_TEXT = _S["button_text"]
LINE = _S["line"]             # лінії / рамки
KEY_FACE = _S["key_face"]     # клавіша, якщо палець — не заливка (bar / led)
KEY_TEXT = _S["key_text"]
KEY_LINE = _S["key_line"]
FROZEN_BG = _S["frozen_bg"]   # заморожена клавіша: темна з бурштиновою рамкою
FROZEN_FG = _S["frozen_fg"]
DROP_OK = _S["drop_ok"]       # підсвітка цілі при перетягуванні
DROP_BLOCKED = _S["drop_blocked"]
KEY_STYLE = _S["key_style"] if _S["key_style"] in KEY_STYLES else "fill"
BUTTON_STYLE = _S["button_style"] if _S["button_style"] in BUTTON_STYLES else "outline"
RADIUS = int(_S["radius"])
# зони пальців — однакові для обох рук
FINGER_COLORS = {f: _S["fingers"][n] for n, f in _FINGERS.items()}
# смуги навантаження / мітки пальця (bar, led) — якщо скін не дав окремих, ті самі
FINGER_BARS = {f: _S["finger_bars"][n] for n, f in _FINGERS.items()}
# заливка клавіші в стилі ink (бліда); немає — кольори пальців
FINGER_FILLS = {f: _S["finger_fills"][n] for n, f in _FINGERS.items()}
# нижні кнопки головного вікна — кольори груп (open, save, run, keyboard, picture, train)
GROUP_COLORS = dict(_S["groups"])
# темний текст на яскравих фіксованих кольорах (жовті сповіщення й інвітейшн — свій жовтий у
# будь-якому скіні; кольори шарів клавіатури)
INK = "#16181d"
TOAST_TEXT = INK
_OLD = SKIN == DEFAULT_SKIN
# підказки (uiux/tooltip.py): у «Ностальгії» — старі темні, у нових — панель скіна з лінією
TIP_BG = "#2f3542" if _OLD else PANEL
TIP_BORDER = "#4a5263" if _OLD else LINE
# вимкнена кнопка без свого кольору (RoundButton за замовчуванням)
BUTTON_DISABLED = "#888888" if _OLD else TEXT_DIM


def blend(color: str, base: str, share: float) -> str:
    """Суміш двох #rrggbb: share кольору color на тлі base."""
    a = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(base[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x * share + y * (1 - share)):02x}" for x, y in zip(a, b))


def luminance(color: str) -> float:
    """Відносна яскравість (WCAG 2)."""
    def channel(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast(a: str, b: str) -> float:
    """Контраст WCAG (1..21)."""
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def ink_on(fill: str, *candidates: str) -> str:
    """З кандидатів — найконтрастніший на fill."""
    return max(candidates, key=lambda c: contrast(c, fill))


# текст на клавіші, залитій кольором пальця (стиль fill, схема шарів): KEY_TEXT, якщо читається
# (у nostalgia так і є), інакше — найконтрастніший з тла / тексту скіна
_finger_avg = blend(blend(FINGER_COLORS[Finger.PINKY], FINGER_COLORS[Finger.RING], 0.5),
                    blend(FINGER_COLORS[Finger.MIDDLE], FINGER_COLORS[Finger.INDEX], 0.5), 0.5)
FILL_TEXT = KEY_TEXT if contrast(KEY_TEXT, _finger_avg) >= 4.5 else ink_on(_finger_avg, KEY_TEXT, BG, TEXT)

def text_on(fill: str) -> str:
    """Текст на заливці fill (клавіша кольору пальця, схема шарів): FILL_TEXT, якщо читається
    (≥ 4.5:1; у «Ностальгії» — завжди), інакше найконтрастніший з FILL_TEXT / TEXT / білого."""
    return FILL_TEXT if contrast(FILL_TEXT, fill) >= 4.5 else ink_on(fill, FILL_TEXT, TEXT, "#ffffff")


# текст на DROP_BLOCKED (помилкова літера тренажера)
BLOCKED_TEXT = ink_on(DROP_BLOCKED, KEY_TEXT, BG, TEXT, "#ffffff")
# посилання під курсором (вікно ⓘ)
LINK_HOVER = "#a9c1fb" if _OLD else blend(ACCENT, TEXT, 0.6)
# текст на DROP_OK (тінь AltGr-символу, підсвічена мітка) — найконтрастніший
DROP_TEXT = ink_on(DROP_OK, KEY_TEXT, BG, TEXT)

# Шрифти, вбудовані в програму (assets/fonts/<тека>/<префікс>-Regular|Bold.ttf, OFL 1.1 — OFL.txt поруч;
# робить scripts/make_fonts.py): тека -> (назва родини, префікс файлу).
BUNDLED_FONTS = {
    "golostext": ("Golos Text", "GolosText"),
    "geologica": ("Geologica", "Geologica"),
    "intertight": ("Inter Tight", "InterTight"),
    "manrope": ("Manrope", "Manrope"),
    "jetbrainsmono": ("JetBrains Mono", "JetBrainsMono"),
    "unbounded": ("Unbounded", "Unbounded"),
}


def fonts_dir():
    from config.paths import PROJ_DIR
    return PROJ_DIR / "assets" / "fonts"


def register_fonts(root_dir=None) -> set:
    """Зробити вбудовані шрифти видимими для Tk цього процесу (у систему нічого не ставиться) — ДО того,
    як Tk шукатиме шрифт. Linux: fontconfig FcConfigAppFontAddDir; Windows: AddFontResourceExW(FR_PRIVATE);
    macOS — поки ні. Повертає назви родин, які вдалося підключити (решта скінів — на штатних шрифтах ОС)."""
    root_dir = fonts_dir() if root_dir is None else root_dir
    present = {family for folder, (family, prefix) in BUNDLED_FONTS.items()
               if (root_dir / folder / f"{prefix}-Regular.ttf").exists()}
    if not present:
        return set()
    try:
        import ctypes
        if sys.platform.startswith("linux"):
            import ctypes.util
            lib = ctypes.util.find_library("fontconfig")
            if not lib:
                return set()
            fc = ctypes.CDLL(lib)
            fc.FcConfigAppFontAddDir.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
            return present if fc.FcConfigAppFontAddDir(None, os.fsencode(root_dir)) else set()
        if sys.platform == "win32":
            add = ctypes.windll.gdi32.AddFontResourceExW
            add.argtypes = [ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]
            ok = set()
            for folder, (family, prefix) in BUNDLED_FONTS.items():
                files = sorted((root_dir / folder).glob(f"{prefix}-*.ttf"))
                if files and all(add(str(f), 0x10, None) > 0 for f in files):   # 0x10 = FR_PRIVATE
                    ok.add(family)
            return ok
    except Exception:
        pass
    return set()


REGISTERED_FONTS = register_fonts()
_BUNDLED_FAMILIES = {family for family, _prefix in BUNDLED_FONTS.values()}


def _font_or_default(name: str, key: str) -> str:
    """Вбудований шрифт, який не підключився (macOS, зламана збірка), — штатний шрифт ОС з «Ностальгії»:
    інакше Tk підставив би випадковий."""
    if name in _BUNDLED_FAMILIES and name not in REGISTERED_FONTS:
        return NOSTALGIA[key][_PLATFORM]
    return name


# шрифт інтерфейсу скіна; штатні ОС — свої на кожній (Ubuntu на Windows/macOS немає)
FONT = _font_or_default(_S["font"][_PLATFORM], "font")
MONO_FONT = _font_or_default(_S["mono"][_PLATFORM], "mono")
# заголовок «Розкладка» (у «Ризографі» — Unbounded, як у макеті); немає "display" — FONT
DISPLAY_FONT = _font_or_default(_S["display"][_PLATFORM], "font") if _S.get("display") else FONT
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


def skin_icons_on() -> bool:
    """Галочка «Іконки програм у стилі скіна» (settings "skin_icons", типово вимкнено);
    фічафлаг skins вимкнено — завжди False (старі іконки)."""
    from core import features
    if not features.enabled("skins"):
        return False
    try:
        from config import settings
        return settings.load().get("skin_icons") is True
    except Exception:
        return False


def _icon_dirs(skin: str):
    """Теки іконок скіна: у зібраному exe — <_MEIPASS>/icons/skins/<скін>, у репо — packaging/…"""
    from config.paths import PROJ_DIR
    return (PROJ_DIR / "icons" / "skins" / skin, PROJ_DIR / "packaging" / "icons" / "skins" / skin)


def _default_icon_dirs():
    from config.paths import PROJ_DIR
    return (PROJ_DIR / "icons", PROJ_DIR / "packaging" / "icons")


def skin_icon_path(app_name: str, skin: str | None = None, ext: str = "png"):
    """Файл іконки програми app_name (ukr-layout / ukr-stats / ukr-live) для скіна skin
    (None — активний). nostalgia чи немає файлу скіна — стара іконка; немає й її — None."""
    skin = SKIN if skin is None else skin
    dirs = (_icon_dirs(skin) if skin != DEFAULT_SKIN else ()) + _default_icon_dirs()
    for d in dirs:
        path = d / f"{app_name}.{ext}"
        if path.exists():
            return path
    return None


SKIN_ICONS_AT_START = skin_icons_on()   # з чим програма запущена (вікно «Налаштування»: чи треба перезапуск)


def window_icon_path(app_name: str):
    """Іконка вікна: у стилі скіна, якщо галочка увімкнена; інакше — стара."""
    return skin_icon_path(app_name, SKIN if skin_icons_on() else DEFAULT_SKIN)


def set_window_icon(root, name: str) -> None:
    """Іконка вікна Tk (заголовок, панель задач): packaging/icons/<name>.png (або іконка скіна —
    window_icon_path); у зібраному exe — <_MEIPASS>/icons. Немає файлу чи Tk не зміг — без іконки."""
    import tkinter as tk
    path = window_icon_path(name)
    if path is None:
        return
    try:
        root._icon_image = tk.PhotoImage(file=str(path))  # посилання, щоб GC не з'їв
        root.iconphoto(True, root._icon_image)
    except tk.TclError:
        pass
