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

from uiux import theme
from uiux.theme import KEY_FACE, KEY_LINE, KEY_STYLE, RADIUS, blend, px


# на скільки px (до масштабу) нижній борт / смужка стилю піднімає риску орієнтира і відсоток
BOTTOM = {"bar": 4, "led": 3, "ink": 3, "relief": 4}


def _rounded(x1, y1, x2, y2, r):
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    return [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
            x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]


def _poly(canvas, box, r, tag, **kw):
    return canvas.create_polygon(_rounded(*box, r), smooth=True, tags=(tag,), **kw)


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
    if style == "fill":
        return
    r = px(min(RADIUS, 8))
    mark = None if finger is None else theme.FINGER_BARS.get(finger)
    if style == "bar":
        bar = px(4)
        _poly(canvas, (x0, y0, x1, y1), r, tag, fill=mark or KEY_LINE,
              outline=KEY_LINE, width=1)
        f = face or KEY_FACE
        _poly(canvas, (x0 + 1, y0 + 1, x1 - 1, y1 - bar), r, tag, fill=f, outline="")
        canvas.create_rectangle(x0 + 1, (y0 + y1) / 2, x1 - 1, y1 - bar, fill=f, outline="", width=0, tags=(tag,))
        if mark is None:   # без пальця — звичайна рамка без смужки
            canvas.create_rectangle(x0 + 1, y1 - bar, x1 - 1, y1 - 1, fill=f, outline="", width=0, tags=(tag,))
    elif style == "led":
        edge = px(3)
        f = face or KEY_FACE
        _poly(canvas, (x0, y0, x1, y1), r, tag, fill=blend("#000000", f, 0.35), outline="")
        _poly(canvas, (x0, y0, x1, y1 - edge), r, tag, fill=f, outline="")
        canvas.create_rectangle(x0, (y0 + y1) / 2, x1, y1 - edge, fill=f, outline="", width=0, tags=(tag,))
        if mark:
            canvas.create_rectangle(x0 + px(2), y0 + r / 2 + px(3), x0 + px(5), y1 - edge - r / 2 - px(2),
                                    fill=mark, outline="", width=0, tags=(tag,))
    elif style == "tint":
        _poly(canvas, (x0, y0, x1, y1), r, tag, fill=face or face_color(finger, style), outline="")
    elif style == "ink":
        off = px(3)
        _poly(canvas, (x0 + off, y0 + off, x1, y1), r, tag,
              fill=theme.FINGER_COLORS.get(finger, KEY_LINE) if finger is not None else KEY_LINE, outline="")
        _poly(canvas, (x0 + 1, y0 + 1, x1 - off, y1 - off), r, tag, fill=face or face_color(finger, style),
              outline=KEY_LINE, width=px(2))
    elif style == "relief":
        edge = px(4)
        f = face or face_color(finger, style)
        _poly(canvas, (x0, y0, x1, y1), r, tag, fill=KEY_LINE, outline="")
        _poly(canvas, (x0, y0, x1, y1 - edge), r, tag, fill=f, outline="")
        canvas.create_rectangle(x0, (y0 + y1) / 2, x1, y1 - edge, fill=f, outline="", width=0, tags=(tag,))
        if face is None:   # верхня половина світліша — замість градієнта
            top = blend(KEY_FACE, f, 0.55)
            mid = y0 + (y1 - edge - y0) * 0.45
            _poly(canvas, (x0, y0, x1, mid), r, tag, fill=top, outline="")
            canvas.create_rectangle(x0, (y0 + mid) / 2, x1, mid, fill=top, outline="", width=0, tags=(tag,))
    if outline:
        _poly(canvas, (x0 + 1, y0 + 1, x1 - 1, y1 - 1), r, tag, fill="", outline=outline, width=px(2))
    canvas.tag_lower(tag)
