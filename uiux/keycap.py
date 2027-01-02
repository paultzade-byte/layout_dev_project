"""Ковпачок клавіші на tk.Canvas у стилі скіна (theme.KEY_STYLE) — для дошки (uiux/app.py
KeyLabel) і схеми тренажера (uiux/trainer.py).

fill   — залита кольором пальця (старий вигляд; тут нічого не малюється — колір дає сам віджет)
bar    — KEY_FACE + рамка KEY_LINE 1 px + смужка знизу 4 px кольору пальця
led    — KEY_FACE, темніший нижній борт, смужка 3 px зліва кольору пальця
tint   — залита кольором пальця (у скіні він блідий), без рамки
ink    — бліда заливка (FINGER_FILLS) + рамка KEY_LINE 2 px + зсунута на 3 px тінь кольору пальця
relief — «градієнт» KEY_FACE -> колір пальця (дві смуги) + нижній борт KEY_LINE 4 px

Сила пальця (mark, uiux/finger_marks.py): сильніший — густіша заливка, товща смужка / глибша тінь / вищий борт,
слабший — навпаки; клавіша вимкненого — штрих і крапка кольору пальця, що її бере (однаково в усіх стилях).

Усі фігури — з тегом tag і опущені під решту (літера, AltGr, відсоток, риска орієнтира).
"""

from uiux import finger_marks, smooth, theme
from uiux.finger_marks import PLAIN, Mark
from uiux.theme import KEY_FACE, KEY_LINE, KEY_STYLE, KEY_TEXT, RADIUS, SLOT, TEXT, TEXT_DIM, blend, px


# на скільки px (до масштабу) нижній борт / смужка стилю піднімає риску орієнтира і відсоток
BOTTOM = {"bar": 4, "led": 3, "ink": 3, "relief": 4}
# те саме для вимкненого пальця: фон, штрих, літера
OFF_FACE, OFF_STRIPE, OFF_TEXT = SLOT, blend(TEXT_DIM, SLOT, 0.25), theme.ink_on(SLOT, TEXT, theme.FILL_TEXT, KEY_TEXT)


def accent_size(style: str, step: int = 0) -> float:
    """Товщина мітки пальця (смужка / тінь / борт; до масштабу) за силою step."""
    base = {"bar": 4, "led": 3, "ink": 3, "relief": 4}.get(style, 0)
    if not base or not step:
        return base
    grow = {"bar": 1.5, "led": 1.5, "relief": 1.0}.get(style, 0.7) if step > 0 else 0.7
    return base + grow * step


def lift(mark: Mark = PLAIN, style: str = KEY_STYLE) -> float:
    """На скільки px (до масштабу) підняти риску орієнтира над низом ковпачка."""
    if mark.cover is not None:
        return 0
    return BOTTOM.get(style, 0) if style == "led" else accent_size(style, mark.step)


def _rounded(x1, y1, x2, y2, r):
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    return [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
            x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]


def fade(color: str, visibility: float, base: str = SLOT) -> str:
    """Колір затіненої клавіші (тренажер, «Затінення»): 1 — як є, 0 — порожній слот."""
    return color if visibility >= 1 or not color else blend(color, base, visibility)


class _Pen:
    """Куди малювати ковпачок: згладжено через uiux/smooth.py (одна картинка) або, якщо PIL / UKR_SMOOTH=0
    не дають, — полігонами Tk, як раніше."""

    def __init__(self, canvas, tag, visibility=1.0):
        self.canvas, self.tag, self.visibility = canvas, tag, visibility
        self.shape = smooth.Shape() if smooth.enabled() else None

    def _c(self, color):
        return fade(color, self.visibility)

    def poly(self, box, r, fill="", outline="", width=1):
        fill, outline = self._c(fill), self._c(outline)
        if self.shape is not None:
            self.shape.rrect(box, r, fill=fill, outline=outline, width=width)
        else:
            self.canvas.create_polygon(_rounded(*box, r), smooth=True, tags=(self.tag,), fill=fill,
                                       outline=outline, width=width)

    def rect(self, box, fill):
        fill = self._c(fill)
        if self.shape is not None:
            self.shape.rect(box, fill)
        else:
            self.canvas.create_rectangle(*box, fill=fill, outline="", width=0, tags=(self.tag,))

    def hatch(self, box, r, color, step, width):
        color = self._c(color)
        if self.shape is not None:
            self.shape.hatch(box, r, color, step, width)
            return
        x0, y0, x1, y1 = box          # без PIL: лінії, обрізані прямокутником клавіші
        x = x0 + step
        while x < x1 + (y1 - y0):
            top, bottom = (min(x, x1), y0 + max(0, x - x1)), (max(x - (y1 - y0), x0), min(y1, y0 + x - x0))
            self.canvas.create_line(*top, *bottom, fill=color, width=width, tags=(self.tag,))
            x += step

    def gradient(self, box, r, top, bottom):
        self.shape.gradient(box, r, self._c(top), self._c(bottom))

    def dot(self, box, fill):
        fill = self._c(fill)
        if self.shape is not None:
            self.shape.ellipse(box, fill)
        else:
            self.canvas.create_oval(*box, fill=fill, outline="", tags=(self.tag,))

    def done(self):
        if self.shape is not None:
            self.shape.put(self.canvas, self.tag)


def face_color(finger, style: str = KEY_STYLE, step: int = 0) -> str:
    """Колір обличчя клавіші пальця finger (core.models.Finger) у стилі style; step — на скільки
    палець сильніший / слабший за звичайного."""
    color, bar = theme.FINGER_COLORS.get(finger, KEY_FACE), theme.FINGER_BARS.get(finger, KEY_FACE)
    if style == "fill":
        return finger_marks.shade(color, step, finger_marks.vivid(color), SLOT, theme.FILL_TEXT)
    if style in ("bar", "led"):          # обличчя нейтральне; сильний палець його трохи підфарбовує
        return finger_marks.shade(KEY_FACE, step, blend(bar, KEY_FACE, 0.4), KEY_FACE, KEY_TEXT)
    if style == "ink":
        return finger_marks.shade(theme.FINGER_FILLS.get(finger, KEY_FACE), step, color, KEY_FACE, KEY_TEXT)
    return finger_marks.shade(color, step, bar, KEY_FACE, KEY_TEXT)


def _draw_off(pen, x0, y0, x1, y1, r, cover, outline) -> None:
    """Клавіша вимкненого пальця: штрих і крапка кольору пальця cover, що її бере."""
    pen.poly((x0, y0, x1, y1), r, fill=OFF_FACE, outline="")
    pen.hatch((x0, y0, x1, y1), r, OFF_STRIPE, px(finger_marks.HATCH_STEP), px(finger_marks.HATCH_WIDTH))
    pen.poly((x0, y0, x1, y1), r, fill="", outline=outline or TEXT_DIM, width=px(2) if outline else 1)
    d, inset = px(finger_marks.DOT), px(4)
    pen.dot((x1 - inset - d, y1 - inset - d, x1 - inset, y1 - inset), theme.FINGER_BARS.get(cover, TEXT_DIM))


def draw(canvas, x0, y0, x1, y1, finger, tag: str = "cap", style: str = KEY_STYLE,
         face: str | None = None, outline: str | None = None, mark: Mark = PLAIN,
         visibility: float = 1.0) -> None:
    """Перемалювати ковпачок у прямокутнику (x0, y0)-(x1, y1).
    finger — палець (кольори з theme; None — без мітки пальця);
    face — свій колір обличчя (наступна літера тренажера, вимкнена клавіша), мітка пальця лишається;
    outline — рамка поверх (фокус тренажера), 2 px;
    mark — сила пальця / клавіша вимкненого (uiux/finger_marks.py);
    visibility — затінення (тренажер): 0 — порожня клавіша кольору SLOT."""
    canvas.delete(tag)
    smooth.forget(canvas, tag)
    off = mark.cover is not None and face is None
    if style == "fill" and not off:
        return
    r = px(min(RADIUS, 8))
    pen = _Pen(canvas, tag, visibility)
    if off:
        _draw_off(pen, x0, y0, x1, y1, r, mark.cover, outline)
        pen.done()
        canvas.tag_lower(tag)
        return
    step = mark.step if finger is not None else 0
    size = px(accent_size(style, step))
    if face is None and step and finger is not None and style in ("bar", "led"):
        face = face_color(finger, style, step)
    mark = None if finger is None else theme.FINGER_BARS.get(finger)
    if style == "bar":
        bar = size
        pen.poly((x0, y0, x1, y1), r, fill=mark or KEY_LINE, outline=KEY_LINE, width=1)
        f = face or KEY_FACE
        pen.poly((x0 + 1, y0 + 1, x1 - 1, y1 - bar), r, fill=f, outline="")
        pen.rect((x0 + 1, (y0 + y1) / 2, x1 - 1, y1 - bar), f)
        if mark is None:   # без пальця — звичайна рамка без смужки
            pen.rect((x0 + 1, y1 - bar, x1 - 1, y1 - 1), f)
    elif style == "led":
        edge = px(3)
        f = face or KEY_FACE
        pen.poly((x0, y0, x1, y1), r, fill=blend("#000000", f, 0.35), outline="")
        pen.poly((x0, y0, x1, y1 - edge), r, fill=f, outline="")
        pen.rect((x0, (y0 + y1) / 2, x1, y1 - edge), f)
        if mark:
            pen.poly((x0 + px(2), y0 + r / 2 + px(3), x0 + px(2) + size, y1 - edge - r / 2 - px(2)), px(1.5), fill=mark)
    elif style == "tint":
        pen.poly((x0, y0, x1, y1), r, fill=face or face_color(finger, style, step), outline="")
    elif style == "ink":
        pen.poly((x0 + size, y0 + size, x1, y1), r,
                 fill=theme.FINGER_COLORS.get(finger, KEY_LINE) if finger is not None else KEY_LINE, outline="")
        pen.poly((x0 + 1, y0 + 1, x1 - size, y1 - size), r, fill=face or face_color(finger, style, step),
                 outline=KEY_LINE, width=px(2))
    elif style == "relief":
        edge = size
        f = face or face_color(finger, style, step)
        # сильний палець — ще й борт його кольору (на темних скінах заливку густішою не зробиш)
        side = blend(mark, KEY_LINE, 0.3 * step) if mark and step > 0 else KEY_LINE
        pen.poly((x0, y0, x1, y1), r, fill=side, outline="")
        pen.poly((x0, y0, x1, y1 - edge), r, fill=f, outline="")
        pen.rect((x0, (y0 + y1) / 2, x1, y1 - edge), f)
        if face is None and pen.shape is not None:   # справжній градієнт: світлий верх -> колір пальця
            pen.gradient((x0, y0, x1, y1 - edge), r, blend(KEY_FACE, f, 0.55), f)
        elif face is None:   # без PIL: верхня половина світліша — замість градієнта
            top = blend(KEY_FACE, f, 0.55)
            mid = y0 + (y1 - edge - y0) * 0.45
            pen.poly((x0, y0, x1, mid), r, fill=top, outline="")
            pen.rect((x0, (y0 + mid) / 2, x1, mid), top)
    if outline:
        pen.poly((x0 + 1, y0 + 1, x1 - 1, y1 - 1), r, fill="", outline=outline, width=px(2))
    pen.done()
    canvas.tag_lower(tag)


def draw_shape(canvas, x0, y0, rects, fill, outline: str = "", width: float = 1, tag: str = "shape") -> None:
    """Клавіша непрямокутної форми (ISO Enter «Г») як об'єднання прямокутників rects (render.cell_rects,
    від (x0, y0)): спершу всі кольором рамки outline, потім звужені на width — заливкою fill; без шва
    всередині. Згладжено (smooth) або полігонами Tk, як draw."""
    from uiux.render import inset_rects
    canvas.delete(tag)
    smooth.forget(canvas, tag)
    r = px(min(RADIUS, 8))
    pen = _Pen(canvas, tag)
    boxes = [(x0 + a, y0 + b, x0 + c, y0 + d) for a, b, c, d in rects]
    if outline and width:
        for box in boxes:
            pen.poly(box, r, fill=outline)
        boxes = inset_rects(boxes, width)
    for box in boxes:
        pen.poly(box, max(0, r - (width if outline else 0)), fill=fill)
    pen.done()
    canvas.tag_lower(tag)

