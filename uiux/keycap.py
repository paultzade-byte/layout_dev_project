"""Ковпачок клавіші на tk.Canvas у стилі скіна (theme.KEY_STYLE) — для дошки (uiux/app.py
KeyLabel) і схеми тренажера (uiux/trainer.py).

fill   — залита кольором пальця (старий вигляд; тут нічого не малюється — колір дає сам віджет)
bar    — KEY_FACE + рамка KEY_LINE 1 px + смужка знизу 4 px кольору пальця
led    — KEY_FACE, темніший нижній борт, смужка 3 px зліва кольору пальця
tint   — залита кольором пальця (у скіні він блідий), без рамки
ink    — бліда заливка (FINGER_FILLS) + рамка KEY_LINE 2 px + зсунута на 3 px тінь кольору пальця
relief — «градієнт» KEY_FACE -> колір пальця (дві смуги) + нижній борт KEY_LINE 4 px

Усі фігури — з тегом tag і опущені під решту (літера, AltGr, відсоток, риска орієнтира).
"""

from uiux import smooth, theme
from uiux.theme import KEY_FACE, KEY_LINE, KEY_STYLE, RADIUS, blend, px


# на скільки px (до масштабу) нижній борт / смужка стилю піднімає риску орієнтира і відсоток
BOTTOM = {"bar": 4, "led": 3, "ink": 3, "relief": 4}


def _rounded(x1, y1, x2, y2, r):
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    return [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
            x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]


class _Pen:
    """Куди малювати ковпачок: згладжено через uiux/smooth.py (одна картинка) або, якщо PIL / UKR_SMOOTH=0
    не дають, — полігонами Tk, як раніше."""

    def __init__(self, canvas, tag):
        self.canvas, self.tag = canvas, tag
        self.shape = smooth.Shape() if smooth.enabled() else None

    def poly(self, box, r, fill="", outline="", width=1):
        if self.shape is not None:
            self.shape.rrect(box, r, fill=fill, outline=outline, width=width)
        else:
            self.canvas.create_polygon(_rounded(*box, r), smooth=True, tags=(self.tag,), fill=fill,
                                       outline=outline, width=width)

    def rect(self, box, fill):
        if self.shape is not None:
            self.shape.rect(box, fill)
        else:
            self.canvas.create_rectangle(*box, fill=fill, outline="", width=0, tags=(self.tag,))

    def done(self):
        if self.shape is not None:
            self.shape.put(self.canvas, self.tag)


def face_color(finger, style: str = KEY_STYLE) -> str:
    """Колір обличчя клавіші пальця finger (core.models.Finger) у стилі style."""
    if style in ("bar", "led"):
        return KEY_FACE
    if style == "ink":
        return theme.FINGER_FILLS.get(finger, KEY_FACE)
    return theme.FINGER_COLORS.get(finger, KEY_FACE)


def draw(canvas, x0, y0, x1, y1, finger, tag: str = "cap", style: str = KEY_STYLE,
         face: str | None = None, outline: str | None = None) -> None:
    """Перемалювати ковпачок у прямокутнику (x0, y0)-(x1, y1).
    finger — палець (кольори з theme; None — без мітки пальця);
    face — свій колір обличчя (наступна літера тренажера, вимкнена клавіша), мітка пальця лишається;
    outline — рамка поверх (фокус тренажера), 2 px."""
    canvas.delete(tag)
    smooth.forget(canvas, tag)
    if style == "fill":
        return
    r = px(min(RADIUS, 8))
    pen = _Pen(canvas, tag)
    mark = None if finger is None else theme.FINGER_BARS.get(finger)
    if style == "bar":
        bar = px(4)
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
            pen.poly((x0 + px(2), y0 + r / 2 + px(3), x0 + px(5), y1 - edge - r / 2 - px(2)), px(1.5), fill=mark)
    elif style == "tint":
        pen.poly((x0, y0, x1, y1), r, fill=face or face_color(finger, style), outline="")
    elif style == "ink":
        off = px(3)
        pen.poly((x0 + off, y0 + off, x1, y1), r,
                 fill=theme.FINGER_COLORS.get(finger, KEY_LINE) if finger is not None else KEY_LINE, outline="")
        pen.poly((x0 + 1, y0 + 1, x1 - off, y1 - off), r, fill=face or face_color(finger, style),
                 outline=KEY_LINE, width=px(2))
    elif style == "relief":
        edge = px(4)
        f = face or face_color(finger, style)
        pen.poly((x0, y0, x1, y1), r, fill=KEY_LINE, outline="")
        pen.poly((x0, y0, x1, y1 - edge), r, fill=f, outline="")
        pen.rect((x0, (y0 + y1) / 2, x1, y1 - edge), f)
        if face is None and pen.shape is not None:   # справжній градієнт: світлий верх -> колір пальця
            pen.shape.gradient((x0, y0, x1, y1 - edge), r, blend(KEY_FACE, f, 0.55), f)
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

