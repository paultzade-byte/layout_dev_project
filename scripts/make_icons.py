"""Іконки застосунків: оптимізатор (ukr-layout), статистика (ukr-stats), «Живий друк» (ukr-live)
і веб-тренажера (web/icons — та сама картинка, що й оптимізатор).

    python scripts/make_icons.py

Пише в packaging/icons/: <name>.png (256×256 — вікно Tk і ярлик Linux) і
<name>.ico (16–256 — exe і ярлики Windows); у web/icons/: icon-192.png, icon-512.png,
apple-touch-icon.png (180, без прозорості — кути iOS обрізає сам) і icon-maskable-512.png
(тло на весь квадрат, малюнок у безпечному колі Android). Готові файли лежать у git,
тож збірка (CI) шрифтів і цього скрипта не потребує. Кольори — uiux/theme.py.
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.models import Finger  # noqa: E402
from uiux.theme import ACCENT, BG, FINGER_COLORS, TEXT_DIM  # noqa: E402

OUT = ROOT / "packaging" / "icons"
WEB_OUT = ROOT / "web" / "icons"
S = 1024                     # малюємо великим, потім зменшуємо (згладжування)
FONTS = ["/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
PINKY, RING, MIDDLE, INDEX = (FINGER_COLORS[f] for f in
                              (Finger.PINKY, Finger.RING, Finger.MIDDLE, Finger.INDEX))

# Тло оптимізатора й статистики: темно-синій градієнт (згори світліше).
NAVY_TOP, NAVY_BOTTOM = "#22385f", "#121b30"
# Клавіша «Ї»: від небесного до ACCENT, знизу — темніший «борт» (висота клавіші).
KEY_TOP, KEY_BOTTOM, KEY_EDGE = "#a6e3ff", ACCENT, "#4a6cc0"
INK = NAVY_BOTTOM            # літера на клавіші
STATS_LABEL = "#a6c8ff"      # «аб» на іконці статистики


def _font(size: int) -> ImageFont.FreeTypeFont:
    for path in FONTS:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    raise SystemExit("немає жирного шрифту з кирилицею (Ubuntu / DejaVu)")


def _rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def _gradient(size: tuple[int, int], top: str, bottom: str) -> Image.Image:
    """Вертикальний градієнт top -> bottom розміром size."""
    w, h = size
    t, b = _rgb(top), _rgb(bottom)
    column = Image.new("RGB", (1, h))
    for y in range(h):
        k = y / max(h - 1, 1)
        column.putpixel((0, y), tuple(round(t[i] * (1 - k) + b[i] * k) for i in range(3)))
    return column.resize((w, h))


def _rounded(img: Image.Image, box, radius: int, top: str, bottom: str | None = None) -> None:
    """Заокруглений прямокутник з градієнтом (або суцільний, якщо bottom не задано)."""
    x0, y0, x1, y1 = (int(v) for v in box)
    mask = Image.new("L", (x1 - x0, y1 - y0), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, x1 - x0 - 1, y1 - y0 - 1), radius=radius, fill=255)
    img.paste(_gradient((x1 - x0, y1 - y0), top, bottom or top), (x0, y0), mask)


def _base() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    """Пласке темне тло — для «Живого друку» (його іконку не міняли)."""
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((32, 32, S - 32, S - 32), radius=200, fill=BG)
    return img, draw


def _navy(bleed: bool = False) -> Image.Image:
    """Синє тло: заокруглений квадрат або (bleed) на весь квадрат — для iOS і maskable."""
    if bleed:
        return _gradient((S, S), NAVY_TOP, NAVY_BOTTOM).convert("RGBA")
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    _rounded(img, (32, 32, S - 32, S - 32), 200, NAVY_TOP, NAVY_BOTTOM)
    return img


def _compose(content: Image.Image, bleed: bool = False, scale: float = 1.0) -> Image.Image:
    """Тло + малюнок (прозорий шар S×S), за потреби зменшений до scale по центру."""
    img = _navy(bleed)
    if scale != 1.0:
        n = round(S * scale)
        content = content.resize((n, n), Image.LANCZOS)
        layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        layer.paste(content, ((S - n) // 2, (S - n) // 2))
        content = layer
    return Image.alpha_composite(img, content)


def _yi(draw: ImageDraw.ImageDraw, cx: float, top: float, color: str) -> None:
    """Літера «Ї» фігурами (не шрифтом): однакова на будь-якій машині.
    Дві крапки r=38 і стовпчик 100×360 із заокругленням; top — верх крапок."""
    r, dx, gap, stem_w, stem_h = 38, 64, 36, 100, 360
    cy = top + r
    for sign in (-1, 1):
        x = cx + sign * dx
        draw.ellipse((x - r, cy - r, x + r, cy + r), fill=color)
    y0 = top + 2 * r + gap
    draw.rounded_rectangle((cx - stem_w / 2, y0, cx + stem_w / 2, y0 + stem_h), radius=26, fill=color)


def optimizer_content() -> Image.Image:
    """Велика клавіша «Ї» (з бортом) над рядком клавіш у кольорах пальців."""
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    _rounded(img, (170, 132, 854, 712), 96, KEY_EDGE)                 # борт
    _rounded(img, (170, 100, 854, 672), 96, KEY_TOP, KEY_BOTTOM)      # верх клавіші
    draw = ImageDraw.Draw(img)
    _yi(draw, S / 2, 150, INK)                                        # літера 150..622, клавіша 100..672
    w, gap, y = 150, 28, 760
    x = (S - 4 * w - 3 * gap) / 2
    for color in (PINKY, RING, MIDDLE, INDEX):
        draw.rounded_rectangle((x, y, x + w, y + 110), radius=40, fill=color)
        x += w + gap
    return img


def optimizer() -> Image.Image:
    return _compose(optimizer_content())


def stats() -> Image.Image:
    """Стовпчики частот у кольорах пальців і «аб» — статистика тексту."""
    img = _navy()
    draw = ImageDraw.Draw(img)
    w, gap, bottom = 150, 40, 870
    x = (S - 4 * w - 3 * gap) / 2
    for color, h in zip((INDEX, MIDDLE, RING, PINKY), (560, 420, 300, 190)):
        draw.rounded_rectangle((x, bottom - h, x + w, bottom), radius=40, fill=color)
        x += w + gap
    draw.text((S - 150, 170), "аб", font=_font(250), fill=STATS_LABEL, anchor="rm")
    return img


def live() -> Image.Image:
    """Крива швидкості, що йде вгору, і точка «зараз» — живий друк."""
    img, draw = _base()
    for y in (330, 530, 730):                       # тьмяна сітка
        draw.line((170, y, S - 170, y), fill=TEXT_DIM + "55", width=10)
    pts = [(170, 760), (300, 640), (420, 690), (550, 500), (680, 560), (810, 330)]
    draw.line(pts, fill=ACCENT, width=64, joint="curve")
    x, y = pts[-1]
    draw.ellipse((x - 70, y - 70, x + 70, y + 70), fill=FINGER_COLORS[Finger.INDEX])
    return img


def web_icons() -> None:
    """Іконки веб-тренажера — той самий малюнок, що й в оптимізатора."""
    WEB_OUT.mkdir(parents=True, exist_ok=True)
    big = optimizer()
    for size in (192, 512):
        big.resize((size, size), Image.LANCZOS).save(WEB_OUT / f"icon-{size}.png")
    # iOS: без прозорості (прозоре стає чорним), кути заокруглює сама
    _compose(optimizer_content(), bleed=True).convert("RGB").resize(
        (180, 180), Image.LANCZOS).save(WEB_OUT / "apple-touch-icon.png")
    # Android maskable: обрізає до кола/сквіркла — малюнок у колі r = 40% (зменшуємо до 78%)
    _compose(optimizer_content(), bleed=True, scale=0.78).resize(
        (512, 512), Image.LANCZOS).save(WEB_OUT / "icon-maskable-512.png")
    print(WEB_OUT)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, make in (("ukr-layout", optimizer), ("ukr-stats", stats), ("ukr-live", live)):
        img = make().resize((256, 256), Image.LANCZOS)
        img.save(OUT / f"{name}.png")
        img.save(OUT / f"{name}.ico", sizes=ICO_SIZES)
        print(OUT / f"{name}.png")
    web_icons()


if __name__ == "__main__":
    main()
