"""Статичні шрифти скінів (assets/fonts/<родина>/) зі змінних (variable) TTF з github.com/google/fonts.

Tk бачить лише normal / bold, а у змінних шрифтах типовий екземпляр буває тонким і зветься «Regular»
(Manrope — ExtraLight, Geologica — Thin): fontconfig / GDI тоді беруть не ту насиченість. Тому — по два
статичні файли: Regular (wght 400) і Bold (wght 700); інші осі — типові значення. Назви родин лишаються
(у OFL цих шрифтів немає Reserved Font Name). OFL.txt копіюється поруч.

Запуск (лише розробка; потрібен fontTools, у збірку не входить):
    python scripts/make_fonts.py ТЕКА_З_ofl/<родина>/...
ТЕКА — копія потрібних тек ofl/<родина> з google/fonts (variable TTF + OFL.txt).
"""

import shutil
import sys
from pathlib import Path

# тека в google/fonts -> (назва родини, префікс файлу); те саме, що uiux.theme.BUNDLED_FONTS (тест звіряє)
FAMILIES = {
    "golostext": ("Golos Text", "GolosText"),
    "geologica": ("Geologica", "Geologica"),
    "intertight": ("Inter Tight", "InterTight"),
    "manrope": ("Manrope", "Manrope"),
    "jetbrainsmono": ("JetBrains Mono", "JetBrainsMono"),
    "unbounded": ("Unbounded", "Unbounded"),
}
WEIGHTS = {"Regular": 400, "Bold": 700}
OUT = Path(__file__).resolve().parents[1] / "assets" / "fonts"


def make(src: Path, out: Path = OUT) -> list[Path]:
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer
    made = []
    for folder, (_family, prefix) in FAMILIES.items():
        d = src / folder
        variable = sorted(p for p in d.glob("*.ttf") if "Italic" not in p.name)
        if not variable:
            raise SystemExit(f"немає змінного TTF у {d}")
        target = out / folder
        target.mkdir(parents=True, exist_ok=True)
        for style, wght in WEIGHTS.items():
            font = TTFont(variable[0])
            pins = {a.axisTag: a.defaultValue for a in font["fvar"].axes}
            pins["wght"] = wght
            static = instancer.instantiateVariableFont(font, pins, updateFontNames=True)
            path = target / f"{prefix}-{style}.ttf"
            static.save(path)
            made.append(path)
        shutil.copyfile(d / "OFL.txt", target / "OFL.txt")
    return made


if __name__ == "__main__":
    for p in make(Path(sys.argv[1])):
        print(p.relative_to(OUT.parent.parent), p.stat().st_size)
