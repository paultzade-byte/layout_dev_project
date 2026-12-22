"""Згладжені (антиаліасинг) фігури на tk.Canvas через PIL.

Tk на X11 не згладжує create_polygon(smooth=True): заокруглені кути — «сходинками», тонкі рамки ламаються.
Тут ті самі фігури (заокруглений прямокутник, прямокутник) збираються в Shape, малюються PIL у SS разів
більшими і зменшуються з LANCZOS — виходить одна згладжена картинка, яку Shape.put кладе на canvas.

Фон під картинкою — колір canvas (bg), кути змішуються з ним (без прозорості — однаково на X11 / Windows / macOS).
Картинки кешуються (однакові клавіші / кнопки — одна картинка). Вимкнути: UKR_SMOOTH=0 (тоді — старі полігони).
"""

from __future__ import annotations

import os
import tkinter as tk
from collections import OrderedDict

SS = 4                      # у скільки разів більше малюємо перед зменшенням
_CACHE_MAX = 512
_cache: OrderedDict = OrderedDict()


def enabled() -> bool:
    if os.environ.get("UKR_SMOOTH", "1") == "0":
        return False
    try:
        import PIL.Image  # noqa: F401
        import PIL.ImageTk  # noqa: F401
    except ImportError:
        return False
    return True


class Shape:
    """Набір фігур у координатах canvas. rrect / rect — як create_polygon(_rounded) / create_rectangle:
    fill — заливка ("" — без), outline + width — рамка всередині box."""

    def __init__(self):
        self.ops = []

    def rrect(self, box, r, fill="", outline="", width=1):
        self.ops.append(("r", tuple(float(v) for v in box), float(r), fill or "", outline or "", float(width)))

    def gradient(self, box, r, top, bottom):
        """Заокруглений прямокутник з вертикальним градієнтом top -> bottom."""
        self.ops.append(("g", tuple(float(v) for v in box), float(r), top, bottom, 0.0))

    def rect(self, box, fill):
        self.ops.append(("r", tuple(float(v) for v in box), 0.0, fill, "", 0.0))

    def polygon(self, points, fill):
        """Довільний залитий контур (векторні піктограми: шестерня)."""
        pts = tuple((float(x), float(y)) for x, y in points)
        box = (min(x for x, _ in pts), min(y for _, y in pts), max(x for x, _ in pts), max(y for _, y in pts))
        self.ops.append(("p", box, 0.0, fill, pts, 0.0))

    def hatch(self, box, r, color, step, width):
        """Діагональний штрих у межах заокругленого прямокутника (клавіша вимкненого пальця)."""
        self.ops.append(("h", tuple(float(v) for v in box), float(r), color, float(step), float(width)))

    def ellipse(self, box, fill):
        self.ops.append(("e", tuple(float(v) for v in box), 0.0, fill, "", 0.0))

    def bounds(self):
        xs0 = min(op[1][0] for op in self.ops)
        ys0 = min(op[1][1] for op in self.ops)
        xs1 = max(op[1][2] for op in self.ops)
        ys1 = max(op[1][3] for op in self.ops)
        return int(xs0 // 1), int(ys0 // 1), int(-(-xs1 // 1)), int(-(-ys1 // 1))

    def put(self, canvas, tag: str, bg: str | None = None):
        """Намалювати на canvas одним image-об'єктом з тегом tag; посилання на картинку тримає canvas."""
        if not self.ops:
            return None
        x0, y0, x1, y1 = self.bounds()
        w, h = max(1, x1 - x0), max(1, y1 - y0)
        bg = bg or tk.Canvas.cget(canvas, "bg")   # не canvas.cget: RoundButton.cget("bg") — колір кнопки
        ops = tuple((k, (b[0] - x0, b[1] - y0, b[2] - x0, b[3] - y0), r, f,
                     tuple((x - x0, y - y0) for x, y in o) if k == "p" else o, wd)
                    for k, b, r, f, o, wd in self.ops)
        image = photo(canvas, w, h, bg, ops)
        canvas.__dict__.setdefault("_smooth_images", {})[tag] = image
        return canvas.create_image(x0, y0, anchor="nw", image=image, tags=(tag,))


def forget(canvas, tag: str) -> None:
    """Відпустити картинки тегу (перед canvas.delete(tag))."""
    store = canvas.__dict__.get("_smooth_images")
    if store:
        store.clear() if tag == "all" else store.pop(tag, None)


def photo(canvas, w, h, bg, ops):
    key = (w, h, bg, ops, id(canvas.tk))
    image = _cache.get(key)
    if image is not None:
        _cache.move_to_end(key)
        return image
    from PIL import ImageTk
    image = ImageTk.PhotoImage(render(w, h, _rgb(canvas, bg), ops), master=canvas)
    _cache[key] = image
    while len(_cache) > _CACHE_MAX:
        _cache.popitem(last=False)
    return image


def render(w, h, bg_rgb, ops):
    """PIL-картинка w×h: фон bg_rgb, фігури ops (координати відносно картинки)."""
    from PIL import Image, ImageDraw
    big = Image.new("RGB", (w * SS, h * SS), bg_rgb)
    draw = ImageDraw.Draw(big)
    for kind, (bx0, by0, bx1, by1), r, fill, outline, width in ops:
        if kind == "p":    # outline = точки контуру
            draw.polygon([(x * SS, y * SS) for x, y in outline], fill=fill)
            continue
        if kind == "e":
            draw.ellipse([bx0 * SS, by0 * SS, bx1 * SS - 1, by1 * SS - 1], fill=fill)
            continue
        box = [round(bx0 * SS), round(by0 * SS), round(bx1 * SS) - 1, round(by1 * SS) - 1]
        if box[2] <= box[0] or box[3] <= box[1]:
            continue
        rad = max(0.0, min(r * SS, (box[2] - box[0]) / 2, (box[3] - box[1]) / 2))
        if kind == "h":    # outline = крок штриха
            paste_hatch(big, box, rad, fill, outline * SS, width * SS)
            continue
        if kind == "g":    # fill = верхній колір, outline = нижній
            bw, bh = box[2] - box[0] + 1, box[3] - box[1] + 1
            grad = Image.linear_gradient("L").resize((bw, bh))
            colored = Image.composite(Image.new("RGB", (bw, bh), _hex(outline)),
                                      Image.new("RGB", (bw, bh), _hex(fill)), grad)
            mask = Image.new("L", (bw, bh), 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, bw - 1, bh - 1], radius=rad, fill=255)
            big.paste(colored, (box[0], box[1]), mask)
            continue
        lw = max(1, round(width * SS)) if outline else 0
        draw.rounded_rectangle(box, radius=rad, fill=fill or None, outline=outline or None, width=lw)
    return big.resize((w, h), Image.LANCZOS)


def paste_hatch(image, box, radius, color, step, width) -> None:
    """Штрих «/» кольору color на PIL-картинці в межах box (заокруглений на radius); і для «Скріну»."""
    from PIL import Image, ImageChops, ImageDraw
    w, h = box[2] - box[0] + 1, box[3] - box[1] + 1
    lines, mask = Image.new("L", (w, h), 0), Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(lines)
    x = 0.0
    while x < w + h:
        draw.line([(x, 0), (x - h, h)], fill=255, width=max(1, round(width)))
        x += step
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    image.paste(Image.new("RGB", (w, h), _hex(color)), (box[0], box[1]), ImageChops.multiply(lines, mask))


def _hex(color: str):
    color = color.lstrip("#")
    if len(color) == 3:
        color = "".join(c * 2 for c in color)
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


_rgb_cache: dict = {}


def _rgb(widget, color: str):
    rgb = _rgb_cache.get(color)
    if rgb is None:
        r, g, b = widget.winfo_rgb(color)
        rgb = _rgb_cache[color] = (r >> 8, g >> 8, b >> 8)
    return rgb
