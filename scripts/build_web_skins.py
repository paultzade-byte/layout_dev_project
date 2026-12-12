"""Скіни веб-тренажера з config/skins.json: web/css/skins.css, web/js/skins-data.js і web/js/skin-boot.js.

    python scripts/build_web_skins.py            # перезаписує обидва файли
    python scripts/build_web_skins.py --check    # код 1, якщо файли застарілі

«Ностальгія» — теперішній вигляд сайту (web/css/style.css, світла/темна за системою): для неї
блоку змінних нема, лише зразок кольорів у налаштуваннях. Інші скіни — блок
`:root[data-skin="<скін>"]` зі змінними, які бере style.css, плюс стилі клавіш дошки (key_style)
і кнопок режимів / ← ↻ → (button_style, колір — groups). Значення key_style / button_style —
у `_comment` config/skins.json. Шрифт — web_font (лише системні, без завантаження: якщо шрифту
нема, браузер бере наступний зі списку).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKINS_JSON = ROOT / "config" / "skins.json"
CSS_OUT = ROOT / "web" / "css" / "skins.css"
JS_OUT = ROOT / "web" / "js" / "skins-data.js"
BOOT_OUT = ROOT / "web" / "js" / "skin-boot.js"

FINGERS = ("pinky", "ring", "middle", "index", "thumb")
GROUPS = ("open", "save", "run", "keyboard", "picture", "train")
HEADER = "згенеровано scripts/build_web_skins.py — не редагувати (джерело: config/skins.json)"
# «Ностальгія» на сайті — це style.css (темна гама), не десктопні кольори з skins.json
NOSTALGIA_SWATCH = ("#12171d", "#252e39", "#5b8def", "#e6ebf0")


def _rgb(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def mix(a: str, b: str, t: float) -> str:
    """Колір a, змішаний з b у частці t (0 — a, 1 — b)."""
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(_rgb(a), _rgb(b)))


def luminance(c: str) -> float:
    def ch(x: int) -> float:
        x /= 255
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(x) for x in _rgb(c))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def readable(color: str, against: str, target: float = 4.5) -> str:
    """color, зсунутий до чорного чи білого (від against) рівно настільки, щоб контраст ≥ target.

    Веб вимагає 4.5:1 для всього тексту (тест web/tests/skins.test.mjs); кілька кольорів
    skins.json трохи не дотягують (напр. білий на акценті «Рельєфу» — 4.1), тож на сайті їх
    злегка притемнено/висвітлено. Колір, що вже читається, не змінюється.
    """
    away = "#000000" if luminance(against) > luminance(color) else "#ffffff"
    for step in range(0, 101):
        out = mix(color, away, step / 100)
        if contrast(out, against) >= target:
            return out
    return away


def load() -> dict:
    return json.loads(SKINS_JSON.read_text(encoding="utf-8"))


def variables(sk: dict) -> list[tuple[str, str]]:
    fingers = sk["fingers"]
    bars = sk.get("finger_bars", fingers)
    fills = sk.get("finger_fills", fingers)
    # акцент — заливка під accent_text; посилання на панелі — окремий --link
    accent = readable(sk["accent"], sk["accent_text"])
    bad_bg = mix(sk["panel"], sk["drop_blocked"], 0.30 if sk["dark"] else 0.10)
    bad = readable(readable(sk["drop_blocked"], sk["panel"]), bad_bg)
    out = [
        ("--bg", sk["bg"]), ("--fg", sk["text"]), ("--muted", sk["text_dim"]),
        ("--card", sk["panel"]), ("--line", sk["line"]),
        ("--accent", accent), ("--accent-fg", sk["accent_text"]), ("--link", readable(accent, sk["panel"])),
        # --ok — лінія графіка (не текст): WCAG 1.4.11, ≥ 3:1 і до панелі, і до сторінки
        ("--ok", readable(readable(bars["index"], sk["panel"], 3.0), sk["bg"], 3.0)), ("--bad", bad), ("--bad-bg", bad_bg),
        ("--focus", accent), ("--focus-fg", sk["accent_text"]),
        ("--key", sk["slot"]),
        ("--key-face", sk["key_face"]), ("--key-fg", sk["key_text"]), ("--key-line", sk["key_line"]),
        ("--btn", sk["button"]), ("--btn-hover", sk["button_hover"]), ("--btn-fg", sk["button_text"]),
        ("--radius", f'{sk["radius"]}px'),
        ("--font", sk["web_font"]),
    ]
    out += [(f"--f-{f}", fingers[f]) for f in FINGERS]
    out += [(f"--fb-{f}", bars[f]) for f in FINGERS]
    out += [(f"--ff-{f}", fills[f]) for f in FINGERS]
    out += [(f"--g-{g}", sk["groups"][g]) for g in GROUPS]
    out.append(("color-scheme", "dark" if sk["dark"] else "light"))
    return out


# Клавіші дошки: --kf — колір пальця, --kb — смуга пальця, --kfill — заливка пальця (з finger_*).
# Порожні місця Corne (.mod, пунктир) лишаються як є.
KEY_STYLES = {
    "bar": "background: var(--key-face); color: var(--key-fg); border: 1px solid var(--key-line);"
           " box-shadow: inset 0 -4px 0 var(--kb);",
    "led": "background: var(--key-face); color: var(--key-fg); border: 1px solid transparent;"
           " box-shadow: inset 0 -3px 0 var(--key-line), inset 3px 0 0 var(--kb);",
    "tint": "background: var(--kf); color: var(--key-fg); border: 1px solid transparent;",
    "ink": "background: var(--kfill); color: var(--key-fg); border: 2px solid var(--key-line);"
           " box-shadow: 3px 3px 0 var(--kf);",
    "relief": "background: linear-gradient(var(--key-face), var(--kf) 70%); color: var(--key-fg);"
              " border: 1px solid transparent; box-shadow: 0 3px 0 var(--key-line), 0 5px 8px rgba(0, 0, 0, .10);",
}
# Кнопки з data-group (режими, ← ↻ →); --g — колір групи. Фон — через --btn, щоб натиснутий
# режим (.modes [aria-pressed]) і .primary лишались кольору акценту.
BUTTON_STYLES = {
    "bar": "box-shadow: inset 0 -3px 0 var(--g);",
    "led": "box-shadow: inset 3px 0 0 var(--g);",
    "tint": "--btn: var(--g); border-color: transparent;",
    "ink": "border: 2px solid var(--line); box-shadow: 3px 3px 0 var(--g);",
    "relief": "--btn: linear-gradient(var(--btn-hover), var(--g) 240%); border-color: transparent;"
              " box-shadow: 0 3px 0 var(--key-line);",
}

COMMON = """/* спільне для всіх нових скінів (не «Ностальгії») */
:root[data-skin] .board .key[data-finger="pinky"] { --kf: var(--f-pinky); --kb: var(--fb-pinky); --kfill: var(--ff-pinky); }
:root[data-skin] .board .key[data-finger="ring"] { --kf: var(--f-ring); --kb: var(--fb-ring); --kfill: var(--ff-ring); }
:root[data-skin] .board .key[data-finger="middle"] { --kf: var(--f-middle); --kb: var(--fb-middle); --kfill: var(--ff-middle); }
:root[data-skin] .board .key[data-finger="index"] { --kf: var(--f-index); --kb: var(--fb-index); --kfill: var(--ff-index); }
:root[data-skin] .board .key[data-finger="thumb"] { --kf: var(--f-thumb); --kb: var(--fb-thumb); --kfill: var(--ff-thumb); }
:root[data-skin] button[data-group="open"] { --g: var(--g-open); }
:root[data-skin] button[data-group="save"] { --g: var(--g-save); }
:root[data-skin] button[data-group="run"] { --g: var(--g-run); }
:root[data-skin] button[data-group="keyboard"] { --g: var(--g-keyboard); }
:root[data-skin] button[data-group="picture"] { --g: var(--g-picture); }
:root[data-skin] button[data-group="train"] { --g: var(--g-train); }
"""

SKIN_COMMON = """:root[data-skin="{id}"] button:hover:not(:disabled) {{ --btn: var(--btn-hover); }}
:root[data-skin="{id}"] .board .key:not(.mod) {{ border-radius: min(var(--radius), calc(var(--k) * .2)); {key} }}
:root[data-skin="{id}"] button[data-group] {{ {button} }}
:root[data-skin="{id}"] .modes button[aria-pressed="true"] {{ border-color: var(--accent); }}
:root[data-skin="{id}"] .board .key.next {{ background: var(--focus); color: var(--focus-fg); border-color: var(--focus); }}
:root[data-skin="{id}"] .board .next.shift {{ box-shadow: 0 0 0 2px var(--fg); }}
:root[data-skin="{id}"] .emblem {{ display: block; }}
"""


def swatch(skin_id: str, sk: dict) -> tuple[str, ...]:
    if skin_id == "nostalgia":
        return NOSTALGIA_SWATCH
    return sk["bg"], sk["key_face"] if sk["key_face"] != sk["bg"] else sk["slot"], sk["accent"], sk["text"]


def build_css(data: dict) -> str:
    out = [f"/* {HEADER} */", "", COMMON]
    for skin_id in data["order"]:
        if skin_id == data["default"]:
            continue
        sk = data["skins"][skin_id]
        body = "\n".join(f"  {k}: {v};" for k, v in variables(sk))
        out.append(f'/* {sk["title"]} */\n:root[data-skin="{skin_id}"] {{\n{body}\n}}')
        out.append(SKIN_COMMON.format(id=skin_id, key=KEY_STYLES[sk["key_style"]],
                                      button=BUTTON_STYLES[sk["button_style"]]))
    out.append("/* зразки кольорів у налаштуваннях (⚙ → Вигляд) */")
    for skin_id in data["order"]:
        for i, c in enumerate(swatch(skin_id, data["skins"][skin_id]), 1):
            out.append(f'.swatch[data-swatch="{skin_id}"] i:nth-child({i}) {{ background: {c}; }}')
    return "\n".join(out) + "\n"


def build_js(data: dict) -> str:
    skins = [{"id": s, "title": data["skins"][s]["title"], "dark": data["skins"][s]["dark"],
              "bg": data["skins"][s]["bg"] if s != data["default"] else None}
             for s in data["order"]]
    body = ",\n".join("  " + json.dumps(s, ensure_ascii=False) for s in skins)
    return (f"// {HEADER}\n"
            f"export const DEFAULT_SKIN = {json.dumps(data['default'])};\n"
            f"// порядок — як у налаштуваннях; bg — колір смуги браузера (theme-color), null — як у index.html\n"
            f"export const SKINS = [\n{body},\n];\n"
            f"// фічафлаг skins (config/features.json): false — лише «Ностальгія», «Вигляд» у ⚙ сховано\n"
            f"export const SKINS_ENABLED = {json.dumps(skins_enabled())};\n")


BOOT = """// {header}
// Скін до першого малювання (звичайний скрипт у <head>, без import): data-skin на <html> та іконки
// скіна, якщо їх увімкнено. На index.html далі все одно js/skins.js (колір смуги, зміни в ⚙). Сховище недовірене: лише назва
// зі списку нових скінів, інакше — нічого («Ностальгія»).
(function () {{
  "use strict";
  var SKINS = {ids};
  try {{
    var raw = window.localStorage.getItem("ukr-trainer.v1.settings");
    if (!raw || raw.length > 200000) return;
    var s = JSON.parse(raw);
    var skin = s && s.skin;
    if (typeof skin !== "string" || SKINS.indexOf(skin) < 0) return;
    document.documentElement.setAttribute("data-skin", skin);
    if (s.skinIcon === true) {{   // «Іконка в стилі скіна» (і на keytest.html, де main.js нема)
      var dir = "./icons/skins/" + skin + "/";
      var icon = document.querySelector('link[rel="icon"]');
      var apple = document.querySelector('link[rel="apple-touch-icon"]');
      if (icon) icon.setAttribute("href", dir + "icon-192.png");
      if (apple) apple.setAttribute("href", dir + "apple-touch-icon.png");
    }}
  }} catch (e) {{ /* нема сховища чи зіпсоване — «Ностальгія» */ }}
}}());
"""


def skins_enabled() -> bool:
    """Фічафлаг skins для сайту — лише з config/features.json (без UKR_FEATURES: файли в git)."""
    try:
        return json.loads((ROOT / "config" / "features.json").read_text(encoding="utf-8")).get("skins") is True
    except (OSError, ValueError, AttributeError):
        return False


def build_boot(data: dict) -> str:
    # фічафлаг вимкнено — порожній список: жоден збережений скін не застосовується
    ids = [s for s in data["order"] if s != data["default"]] if skins_enabled() else []
    return BOOT.format(header=HEADER, ids=json.dumps(ids))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="лише перевірити, що файли свіжі")
    args = ap.parse_args(argv)
    data = load()
    stale = []
    for path, text in ((CSS_OUT, build_css(data)), (JS_OUT, build_js(data)), (BOOT_OUT, build_boot(data))):
        old = path.read_text(encoding="utf-8") if path.exists() else None
        if old == text:
            continue
        stale.append(path.relative_to(ROOT))
        if not args.check:
            path.write_text(text, encoding="utf-8")
    if args.check and stale:
        print("застарілі:", *stale, "— запусти scripts/build_web_skins.py", file=sys.stderr)
        return 1
    for p in stale:
        print("записано", p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
