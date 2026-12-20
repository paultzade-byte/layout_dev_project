"""Іконки скінів (config/skins.json): оптимізатор (емблема «Ї»), «Статистика текстів», «Живий друк»,
«Учень» (окремий репозиторій ../layout_student, лише ярлик Linux) і веб-тренажер — для кожного нового скіна. «Ностальгія» — старі іконки (scripts/make_icons.py),
їх цей скрипт не чіпає.

    python scripts/make_skin_icons.py [--skin paper ...]

Пише packaging/icons/skins/<скін>/<name>.png (256) + .ico (16–256) і
web/icons/skins/<скін>/icon-192.png, icon-512.png, apple-touch-icon.png (180, без прозорості),
icon-maskable-512.png. Емблема — «горде Ї»: дві крапки — дві половини спліта, завжди кольором акценту.
Літера малюється фігурами (scripts/make_icons._yi), не шрифтом — однакова на будь-якій машині.
"""

import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.make_icons import ICO_SIZES, S, _font, _gradient, _rounded  # noqa: E402

SKINS = json.loads((ROOT / "config" / "skins.json").read_text(encoding="utf-8"))
OUT = ROOT / "packaging" / "icons" / "skins"
WEB_OUT = ROOT / "web" / "icons" / "skins"
FINGERS = ("pinky", "ring", "middle", "index")


def blend(a, b, t=0.5):
    """Суміш #rrggbb: t — частка b."""
    x, y = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (a, b))
    return "#" + "".join(f"{round(p + (q - p) * t):02x}" for p, q in zip(x, y))


def yi(draw, cx, top, ink, dots, scale=1.0, square=False):
    """«Ї»: стовпчик кольором ink, дві крапки кольором dots (square — квадратні, «Редакція»)."""
    r, dx, gap, stem_w, stem_h = (v * scale for v in (38, 64, 36, 100, 360))
    cy = top + r
    for sign in (-1, 1):
        x = cx + sign * dx
        box = (x - r, cy - r, x + r, cy + r)
        (draw.rectangle if square else draw.ellipse)(box, fill=dots)
    y0 = top + 2 * r + gap
    draw.rounded_rectangle((cx - stem_w / 2, y0, cx + stem_w / 2, y0 + stem_h),
                           radius=4 if square else 26 * scale, fill=ink)


def tile(sk, bleed=False):
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    if bleed:
        img.paste(sk["bg"], (0, 0, S, S))
    else:
        ImageDraw.Draw(img).rounded_rectangle((32, 32, S - 32, S - 32), radius=200, fill=sk["bg"])
    return img


def soft_shadow(img, box, radius, offset=24, blur=30, alpha=70):
    sh = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    x0, y0, x1, y1 = box
    ImageDraw.Draw(sh).rounded_rectangle((x0, y0 + offset, x1, y1 + offset), radius=radius, fill=(0, 0, 0, alpha))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))


def globe(img, box, sk, orbit=True):
    """«Планета»: куля (градієнт key_face -> глибокий бірюзовий) з тонкою орбітою кольору акценту;
    орбіта — еліпс за кулею зліва і перед нею справа (нахил дає хвилясту межу без складної геометрії)."""
    x0, y0, x1, y1 = box
    cx, cy, rx = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2
    ring = (cx - rx * 1.42, cy - rx * 0.36, cx + rx * 1.42, cy + rx * 0.36)
    w = max(8, round(rx * 0.06))
    if orbit:
        ImageDraw.Draw(img).ellipse(ring, outline=sk["accent"], width=w)
    soft_shadow(img, box, round(rx), offset=round(rx * 0.12), blur=round(rx * 0.12), alpha=90)
    _rounded(img, box, round(rx), sk["key_face"], sk["fingers"]["ring"])
    if orbit:   # передня половина орбіти — поверх кулі
        front = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(front).arc(ring, 0, 180, fill=sk["accent"], width=w)
        img.alpha_composite(front)


# ---------- емблема (оптимізатор, веб) по скінах ----------

def emblem(name):
    sk = SKINS["skins"][name]
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = sk["fingers"]
    bars = sk.get("finger_bars", f)
    key = (170, 110, 854, 690)
    chips_y, cw, cg = 760, 150, 28
    cx0 = (S - 4 * cw - 3 * cg) / 2
    chips = [(cx0 + i * (cw + cg), chips_y, cx0 + i * (cw + cg) + cw, chips_y + 110) for i in range(4)]

    if name == "paper":
        d.rounded_rectangle(key, radius=90, fill="#ffffff", outline=sk["line"], width=24)
        d.rounded_rectangle((key[0] + 70, key[3] - 78, key[2] - 70, key[3] - 40), radius=19, fill=sk["accent"])
        yi(d, S / 2, 150, sk["text"], sk["accent"], scale=0.95)
        for box, fn in zip(chips, FINGERS):
            d.rounded_rectangle(box, radius=30, fill="#ffffff", outline=sk["line"], width=14)
            d.rectangle((box[0] + 7, box[3] - 34, box[2] - 7, box[3] - 7), fill=f[fn])
            d.rounded_rectangle(box, radius=30, outline=sk["line"], width=14)
    elif name in ("instrument", "matrix"):
        _rounded(img, (key[0], key[1] + 36, key[2], key[3] + 36), 90, sk["key_line"])
        _rounded(img, key, 90, "#34353a" if name == "instrument" else blend(sk["key_face"], "#ffffff", 0.1), sk["key_face"])
        glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        yi(ImageDraw.Draw(glow), S / 2, 150, (0, 0, 0, 0), sk["accent"], scale=1.25)
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(28)))
        d = ImageDraw.Draw(img)
        yi(d, S / 2, 160, sk["key_text"], sk["accent"])
        for box, fn in zip(chips, FINGERS):
            cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            d.rounded_rectangle((box[0], cy - 22, box[2], cy + 22), radius=22, fill=f[fn])
    elif name == "editorial":
        yi(d, S / 2, 110, sk["text"], sk["accent"], scale=1.3, square=True)
        d.rectangle((150, 758, S - 150, 782), fill=sk["text"])
        for i, fn in enumerate(FINGERS):
            x0 = 150 + i * ((S - 300) / 4)
            d.rectangle((x0, 806, x0 + (S - 300) / 4 - 10, 880), fill=bars[fn])
    elif name == "riso":
        off = 34
        d.rounded_rectangle((key[0] + off, key[1] + off, key[2] + off, key[3] + off), radius=90, fill=sk["accent"])
        d.rounded_rectangle(key, radius=90, fill=sk["finger_fills"]["pinky"], outline=sk["line"], width=22)
        yi(d, S / 2 + 18, 168, sk["fingers"]["pinky"], sk["fingers"]["pinky"])     # зсув фарби
        yi(d, S / 2, 150, sk["line"], sk["accent"])
        for i, (box, fn) in enumerate(zip(chips, FINGERS)):
            d.rounded_rectangle((box[0] + 12, box[1] + 12, box[2] + 12, box[3] + 12), radius=55, fill=f[fn])
            d.rounded_rectangle(box, radius=55, fill=sk["panel"], outline=sk["line"], width=14)
    elif name == "relief":
        soft_shadow(img, key, 100, offset=56, blur=36, alpha=80)
        _rounded(img, (key[0], key[1] + 44, key[2], key[3] + 44), 100, sk["key_line"])
        _rounded(img, key, 100, "#ffffff", f["middle"])
        d = ImageDraw.Draw(img)
        yi(d, S / 2, 150, sk["text"], sk["accent"])
        for box, fn in zip(chips, FINGERS):
            _rounded(img, (box[0], box[1] + 18, box[2], box[3] + 18), 34, sk["key_line"])
            _rounded(img, box, 34, "#ffffff", f[fn])
    elif name == "planet":
        globe(img, (232, 90, 792, 650), sk)
        d = ImageDraw.Draw(img)
        yi(d, S / 2, 170, sk["key_text"], sk["accent"], scale=0.95)
        for box, fn in zip(chips, FINGERS):
            _rounded(img, (box[0], box[1] + 18, box[2], box[3] + 18), 40, sk["key_line"])
            _rounded(img, box, 40, blend(sk["key_face"], f[fn]), bars[fn])
    return img


# ---------- «Статистика текстів» і «Живий друк» по скінах ----------

def stats_content(name):
    sk = SKINS["skins"][name]
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    bars = sk.get("finger_bars", sk["fingers"])
    w, gap, bottom = 150, 40, 870
    x = (S - 4 * w - 3 * gap) / 2
    for fn, h in zip(("index", "middle", "ring", "pinky"), (560, 420, 300, 190)):
        box = (x, bottom - h, x + w, bottom)
        if name == "paper":
            d.rounded_rectangle(box, radius=24, fill="#ffffff", outline=sk["line"], width=16)
            d.rectangle((box[0] + 8, box[3] - 44, box[2] - 8, box[3] - 8), fill=bars[fn])
        elif name == "riso":
            d.rounded_rectangle((box[0] + 16, box[1] + 16, box[2] + 16, box[3] + 16), radius=40, fill=sk["fingers"][fn])
            d.rounded_rectangle(box, radius=40, fill=sk["panel"], outline=sk["line"], width=14)
        elif name in ("relief", "planet"):
            _rounded(img, (box[0], box[1] + 18, box[2], box[3] + 18), 40, sk["key_line"])
            _rounded(img, box, 40, sk["fingers"][fn], bars[fn])
            d = ImageDraw.Draw(img)
        else:
            d.rounded_rectangle(box, radius=0 if name == "editorial" else 30, fill=bars[fn])
        x += w + gap
    label = sk["accent"] if name in ("instrument", "editorial", "matrix") else sk["text"]
    d.text((S - 150, 170), "аб", font=_font(250), fill=label, anchor="rm")
    if name == "editorial":
        d.rectangle((150, 890, S - 150, 906), fill=sk["text"])
    return img


def live_content(name):
    sk = SKINS["skins"][name]
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    grid = sk["text_dim"] + "66"
    for y in (330, 530, 730):
        d.line((170, y, S - 170, y), fill=grid, width=10 if name != "editorial" else 6)
    pts = [(170, 760), (300, 640), (420, 690), (550, 500), (680, 560), (810, 330)]
    if name == "riso":
        d.line([(x + 22, y + 22) for x, y in pts], fill=sk["fingers"]["pinky"], width=64, joint="curve")
    if name in ("instrument", "matrix"):
        glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        ImageDraw.Draw(glow).line(pts, fill=sk["accent"], width=110, joint="curve")
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(30)))
        d = ImageDraw.Draw(img)
    ink = sk["text"] if name in ("paper", "editorial") else sk["accent"]
    d.line(pts, fill=ink, width=48 if name == "editorial" else 64, joint="curve")
    x, y = pts[-1]
    dot = sk["accent"] if name in ("paper", "editorial") else sk.get("finger_bars", sk["fingers"])["index"]
    if name == "editorial":
        d.rectangle((x - 66, y - 66, x + 66, y + 66), fill=dot)
    else:
        d.ellipse((x - 70, y - 70, x + 70, y + 70), fill=dot)
    return img


def student_content(name):
    """«Учень»: клавіша «У» над стовпчиками-інтервалами між натисканнями (як ukr-student.png у ../layout_student)."""
    sk = SKINS["skins"][name]
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = sk["fingers"]
    bars = sk.get("finger_bars", f)
    key = (190, 120, 834, 640)
    ink = sk["text"]
    if name == "paper":
        d.rounded_rectangle(key, radius=90, fill="#ffffff", outline=sk["line"], width=24)
        d.rounded_rectangle((key[0] + 70, key[3] - 78, key[2] - 70, key[3] - 40), radius=19, fill=sk["accent"])
    elif name in ("instrument", "matrix"):
        _rounded(img, (key[0], key[1] + 36, key[2], key[3] + 36), 90, sk["key_line"])
        _rounded(img, key, 90, "#34353a" if name == "instrument" else blend(sk["key_face"], "#ffffff", 0.1), sk["key_face"])
        d = ImageDraw.Draw(img)
        ink = sk["key_text"]
    elif name == "editorial":
        d.rectangle((key[0], key[3] - 12, key[2], key[3] + 12), fill=sk["text"])
    elif name == "riso":
        off = 34
        d.rounded_rectangle((key[0] + off, key[1] + off, key[2] + off, key[3] + off), radius=90, fill=sk["accent"])
        d.rounded_rectangle(key, radius=90, fill=sk["finger_fills"]["pinky"], outline=sk["line"], width=22)
        ink = sk["line"]
    elif name == "relief":
        soft_shadow(img, key, 100, offset=56, blur=36, alpha=80)
        _rounded(img, (key[0], key[1] + 44, key[2], key[3] + 44), 100, sk["key_line"])
        _rounded(img, key, 100, "#ffffff", f["middle"])
        d = ImageDraw.Draw(img)
    elif name == "planet":
        globe(img, (252, 70, 772, 590), sk, orbit=False)
        key = (252, 70, 772, 590)
        d = ImageDraw.Draw(img)
        ink = sk["key_text"]
    letter_y = (key[1] + key[3]) / 2 - (10 if name == "editorial" else 20)
    if name in ("instrument", "matrix"):
        glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        ImageDraw.Draw(glow).text((S / 2, letter_y), "У", font=_font(430), fill=sk["accent"], anchor="mm")
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(24)))
        d = ImageDraw.Draw(img)
    d.text((S / 2, letter_y), "У", font=_font(430), fill=ink, anchor="mm")
    w, gap, base = 110, 32, 900
    x = (S - 5 * w - 4 * gap) / 2
    for fn, h in zip(("pinky", "ring", "middle", "index", "middle"), (110, 170, 80, 140, 60)):
        box = (x, base - h, x + w, base)
        if name == "paper":
            d.rounded_rectangle(box, radius=20, fill="#ffffff", outline=sk["line"], width=12)
            d.rectangle((box[0] + 6, box[3] - 30, box[2] - 6, box[3] - 6), fill=bars[fn])
        elif name == "riso":
            d.rounded_rectangle((box[0] + 12, box[1] + 12, box[2] + 12, box[3] + 12), radius=30, fill=f[fn])
            d.rounded_rectangle(box, radius=30, fill=sk["panel"], outline=sk["line"], width=12)
        elif name in ("relief", "planet"):
            _rounded(img, (box[0], box[1] + 14, box[2], box[3] + 14), 28, sk["key_line"])
            _rounded(img, box, 28, f[fn], bars[fn])
            d = ImageDraw.Draw(img)
        else:
            d.rounded_rectangle(box, radius=0 if name == "editorial" else 24, fill=bars[fn])
        x += w + gap
    return img


def compose(name, content, bleed=False, scale=1.0):
    img = tile(SKINS["skins"][name], bleed)
    if scale != 1.0:
        n = round(S * scale)
        small = content.resize((n, n), Image.LANCZOS)
        content = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        content.paste(small, ((S - n) // 2, (S - n) // 2))
    return Image.alpha_composite(img, content)


def build(name):
    out, web = OUT / name, WEB_OUT / name
    out.mkdir(parents=True, exist_ok=True)
    web.mkdir(parents=True, exist_ok=True)
    em = emblem(name)
    for app, content in (("ukr-layout", em), ("ukr-stats", stats_content(name)), ("ukr-live", live_content(name)),
                         ("ukr-student", student_content(name))):
        img = compose(name, content).resize((256, 256), Image.LANCZOS)
        img.save(out / f"{app}.png")
        if app != "ukr-student":            # «Учень» — лише Linux (.png), у exe не йде
            img.save(out / f"{app}.ico", sizes=ICO_SIZES)
    big = compose(name, em)
    for size in (192, 512):
        big.resize((size, size), Image.LANCZOS).save(web / f"icon-{size}.png")
    compose(name, em, bleed=True).convert("RGB").resize((180, 180), Image.LANCZOS).save(web / "apple-touch-icon.png")
    compose(name, em, bleed=True, scale=0.78).resize((512, 512), Image.LANCZOS).save(web / "icon-maskable-512.png")
    print(out, web)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skin", action="append", help="лише ці скіни (типово — усі, крім nostalgia)")
    args = ap.parse_args()
    for name in args.skin or [n for n in SKINS["order"] if n != "nostalgia"]:
        build(name)


if __name__ == "__main__":
    main()
