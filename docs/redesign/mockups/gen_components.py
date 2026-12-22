"""Артборди «Компоненти — <скін>»: дропдаун «Файли», вікно «Налаштування», меню пресетів,
панель «Детальніше» згорнута / розгорнута (повзунки + метрики під назвами). Дані — справжні:
підписи з uiux/app.py, core/knobs.py; метрики розкладки автора (Corne 2026-12-05)."""
import json
import sys
from pathlib import Path

OUT = Path(sys.argv[1])
SK = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))

FONTS = {
    "paper": ("Golos+Text:wght@400;500;600;700", "'Golos Text'"),
    "instrument": ("Geologica:wght@400;500;600;700", "'Geologica'"),
    "editorial": ("Inter+Tight:wght@400;500;600;800", "'Inter Tight'"),
    "riso": ("Golos+Text:wght@400;500;600;700&family=Unbounded:wght@600;800", "'Golos Text'"),
    "relief": ("Manrope:wght@500;600;700;800", "'Manrope'"),
    "planet": ("Geologica:wght@400;500;600;700&family=Unbounded:wght@600;800", "'Geologica'"),
    "matrix": ("JetBrains+Mono:wght@400;500;600;700", "'JetBrains Mono'"),
}
TITLES = {"paper": "Папір", "instrument": "Прилад", "editorial": "Редакція", "riso": "Ризограф", "relief": "Рельєф",
          "planet": "Планета", "matrix": "Матриця"}
IDS = {"paper": "C1-Papir", "instrument": "C2-Prylad", "editorial": "C3-Redaktsiia", "riso": "C4-Ryzohraf", "relief": "C5-Reliief",
       "planet": "C6-Planeta", "matrix": "C7-Matrytsia"}


def style(name, s):
    """Стилі компонентів скіна: поверхня спливаючих меню/вікон, рядок під курсором, кнопка, роздільник."""
    a, line, text, dim = s["accent"], s["line"], s["text"], s["text_dim"]
    if name == "paper":
        return dict(
            pop=f"background: #FFFFFF; border: 1px solid {line}; border-radius: 12px; box-shadow: 4px 4px 0 {s['slot']}",
            win=f"background: {s['panel']}; border: 1px solid {line}; border-radius: 14px",
            winbar=f"border-bottom: 1px solid {line}",
            hover=f"background: {s['bg']}; box-shadow: inset 3px 0 0 {a}",
            btn=f"background: #FFFFFF; color: {text}; border: 1px solid {line}; border-radius: 10px; box-shadow: inset 0 -3px 0 #D9D4CA",
            btn_on=f"background: {text}; color: {s['bg']}; border: 1px solid {text}; border-radius: 10px",
            primary=f"background: {a}; color: #FFFFFF; border: 1px solid {a}; border-radius: 10px; box-shadow: inset 0 -4px 0 #0A5A57",
            sep="#D9D4CA", panel=f"background: #FFFFFF; border: 1px solid {line}; border-radius: 12px",
            opt=f"background: #FFFFFF; border: 1px solid #CFCAC0; border-radius: 10px", opt_on=f"border: 2px solid {a}",
            track=s["slot"])
    if name == "instrument":
        return dict(
            pop="background: #202124; border-radius: 12px; box-shadow: 0 10px 30px rgba(0,0,0,0.5), inset 0 1px 0 #2F3034",
            win="background: #1C1D1F; border-radius: 16px; box-shadow: inset 0 1px 0 #2B2C2F",
            winbar="border-bottom: 1px solid #2B2C2F",
            hover=f"background: #2A2B2E; color: {a}; box-shadow: inset 3px 0 0 {a}",
            btn=f"background: #2A2B2E; color: {text}; border: 0; border-radius: 10px; box-shadow: inset 0 -3px 0 #1F2022",
            btn_on=f"background: #2A2B2E; color: {a}; border: 0; border-radius: 10px; box-shadow: inset 0 -2px 0 {a}",
            primary=f"background: {a}; color: {s['accent_text']}; border: 0; border-radius: 10px",
            sep="#2F3034", panel="background: #1C1D1F; border-radius: 14px",
            opt="background: #202124; border: 1px solid #2F3034; border-radius: 10px", opt_on=f"border: 1px solid {a}; box-shadow: 0 0 0 1px {a}",
            track="#2A2B2E")
    if name == "editorial":
        return dict(
            pop=f"background: {s['bg']}; border-top: 3px solid {line}; border-bottom: 1px solid {line}; box-shadow: 0 8px 24px rgba(15,16,18,0.12)",
            win=f"background: {s['bg']}; border-top: 3px solid {line}",
            winbar=f"border-bottom: 1px solid {line}",
            hover=f"background: #DFE1E5; color: {a}",
            btn=f"background: transparent; color: {text}; border: 2px solid {line}; border-radius: 0",
            btn_on=f"background: transparent; color: {a}; border: 0; border-radius: 0; box-shadow: inset 0 -3px 0 {a}",
            primary=f"background: {a}; color: #FFFFFF; border: 0; border-radius: 0",
            sep="#B9BCC3", panel=f"border-top: 1px solid {line}; border-bottom: 1px solid {line}",
            opt=f"background: transparent; border-top: 1px solid #B9BCC3; border-radius: 0", opt_on=f"box-shadow: inset 4px 0 0 {a}",
            track="#D7D9DD")
    if name == "riso":
        return dict(
            pop=f"background: {s['panel']}; border: 2px solid {line}; border-radius: 16px; box-shadow: 5px 5px 0 #00A39A",
            win=f"background: {s['panel']}; border: 2px solid {line}; border-radius: 20px; box-shadow: 6px 6px 0 #FF5A8A",
            winbar=f"border-bottom: 2px dotted {line}",
            hover=f"background: #FFE3EA",
            btn=f"background: {s['panel']}; color: {text}; border: 2px solid {line}; border-radius: 999px; box-shadow: 3px 3px 0 #00A39A",
            btn_on=f"background: #FF5A8A; color: {text}; border: 2px solid {line}; border-radius: 999px; box-shadow: 2px 2px 0 {line}",
            primary=f"background: #FF5A8A; color: {text}; border: 2px solid {line}; border-radius: 999px; box-shadow: 3px 3px 0 {line}",
            sep=line, panel=f"background: {s['panel']}; border: 2px solid {line}; border-radius: 18px",
            opt=f"background: {s['panel']}; border: 2px solid {line}; border-radius: 14px", opt_on="box-shadow: 3px 3px 0 #FF5A8A",
            track="#EDE6D6")
    if name == "planet":     # темний relief: опуклі поверхні, нижній борт key_line
        kl, btn, hov = s["key_line"], s["button"], s["button_hover"]
        return dict(
            pop=f"background: {btn}; border-radius: 14px; box-shadow: 0 4px 0 {kl}, 0 14px 30px rgba(0,0,0,0.45)",
            win=f"background: {s['panel']}; border-radius: 20px; box-shadow: 0 5px 0 {kl}, 0 16px 36px rgba(0,0,0,0.4)",
            winbar=f"border-bottom: 1px solid {line}",
            hover=f"background: {hov}; box-shadow: inset 3px 0 0 {a}",
            btn=f"background: linear-gradient({hov}, {btn}); color: {text}; border: 0; border-radius: 12px; box-shadow: 0 4px 0 {kl}",
            btn_on=f"background: {s['slot']}; color: {a}; border: 0; border-radius: 12px; box-shadow: inset 0 2px 5px rgba(0,0,0,0.5)",
            primary=f"background: {a}; color: {s['accent_text']}; border: 0; border-radius: 12px; box-shadow: 0 4px 0 #1b6e48",
            sep=line, panel=f"background: {s['panel']}; border-radius: 18px; box-shadow: 0 4px 0 {kl}",
            opt=f"background: {btn}; border: 0; border-radius: 12px; box-shadow: 0 3px 0 {kl}", opt_on=f"box-shadow: 0 3px 0 {a}, inset 0 0 0 2px {a}",
            track=s["slot"])
    if name == "matrix":     # термінал: темні поверхні, тонкі зелені лінії, без тіней
        return dict(
            pop=f"background: {s['panel']}; border: 1px solid {a}; border-radius: 4px; box-shadow: 0 0 18px rgba(34,211,95,0.18)",
            win=f"background: {s['panel']}; border: 1px solid {line}; border-radius: 6px",
            winbar=f"border-bottom: 1px solid {line}",
            hover=f"background: {s['button_hover']}; color: {a}; box-shadow: inset 3px 0 0 {a}",
            btn=f"background: {s['button']}; color: {text}; border: 1px solid {line}; border-radius: 4px; box-shadow: inset 3px 0 0 {s['text_dim']}",
            btn_on=f"background: {s['button']}; color: {a}; border: 1px solid {a}; border-radius: 4px; box-shadow: inset 3px 0 0 {a}",
            primary=f"background: {a}; color: {s['accent_text']}; border: 1px solid {a}; border-radius: 4px",
            sep=line, panel=f"background: {s['panel']}; border: 1px solid {line}; border-radius: 6px",
            opt=f"background: {s['button']}; border: 1px solid {line}; border-radius: 4px", opt_on=f"border: 1px solid {a}; box-shadow: inset 3px 0 0 {a}",
            track=s["slot"])
    return dict(  # relief
        pop="background: #F7F5F1; border-radius: 14px; box-shadow: 0 5px 0 #CFCAC1, 0 12px 24px rgba(0,0,0,0.14)",
        win="background: #F2EFEA; border-radius: 22px; box-shadow: 0 5px 0 #CFCAC1, 0 14px 30px rgba(0,0,0,0.12)",
        winbar="border-bottom: 1px solid #DCD7CE",
        hover=f"background: #E7E4DE; box-shadow: inset 0 2px 3px rgba(0,0,0,0.08)",
        btn=f"background: #F7F5F1; color: {text}; border: 0; border-radius: 12px; box-shadow: 0 4px 0 #BDB8AE",
        btn_on=f"background: #E7E4DE; color: {text}; border: 0; border-radius: 12px; box-shadow: inset 0 2px 4px rgba(0,0,0,0.14)",
        primary=f"background: {a}; color: #FFFFFF; border: 0; border-radius: 12px; box-shadow: 0 4px 0 #13605B",
        sep="#DCD7CE", panel="background: #F2EFEA; border-radius: 18px; box-shadow: 0 4px 0 #CFCAC1",
        opt="background: #F7F5F1; border: 0; border-radius: 12px; box-shadow: 0 3px 0 #CFCAC1", opt_on=f"box-shadow: 0 3px 0 {a}, inset 0 0 0 2px {a}",
        track="#E2DED6")


FILES_SVG = '<svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"><path d="M2.5 5.5v10h15v-8h-7l-2-2z"></path></svg>'
# контур — uiux.widgets.gear_points(10, 10, 8.6, steps=3), як шестерня програми
GEAR_SVG = '<svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"><path d="M6.31 4.19 L7.01 3.81 L7.74 3.50 L8.50 3.29 L8.92 1.47 L11.08 1.47 L11.50 3.29 L12.26 3.50 L12.99 3.81 L13.69 4.19 L15.27 3.20 L16.80 4.73 L15.81 6.31 L16.19 7.01 L16.50 7.74 L16.71 8.50 L18.53 8.92 L18.53 11.08 L16.71 11.50 L16.50 12.26 L16.19 12.99 L15.81 13.69 L16.80 15.27 L15.27 16.80 L13.69 15.81 L12.99 16.19 L12.26 16.50 L11.50 16.71 L11.08 18.53 L8.92 18.53 L8.50 16.71 L7.74 16.50 L7.01 16.19 L6.31 15.81 L4.73 16.80 L3.20 15.27 L4.19 13.69 L3.81 12.99 L3.50 12.26 L3.29 11.50 L1.47 11.08 L1.47 8.92 L3.29 8.50 L3.50 7.74 L3.81 7.01 L4.19 6.31 L3.20 4.73 L4.73 3.20Z"></path><circle cx="10" cy="10" r="2.6"></circle></svg>'
INFO_SVG = '<svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="10" cy="10" r="8"></circle><path d="M10 9v5M10 6.2v.1"></path></svg>'

KNOBS = [("Домашній ряд", "зараз 61% натискань", "байдуже", "якомога більше", 50),
         ("Вертикальні переходи одним пальцем", "зараз 2.5% пар літер одним пальцем", "дозволити", "уникати", 50),
         ("Берегти мізинці", "зараз лівий 7.1% · правий 8.6%", "менше", "більше", 75),
         ("Перекати ↔ чергування рук", "зараз чергування 51% · перекати 29%", "більше перекатів", "більше чергування", 50)]


def page(name):
    s = SK["skins"][name]
    st = style(name, s)
    fam, font = FONTS[name]
    text, dim, a, bg = s["text"], s["text_dim"], s["accent"], s["bg"]
    mono = "'JetBrains Mono', ui-monospace, monospace"
    lbl = f"font-family: {mono}; font-size: 12px; font-weight: 600; letter-spacing: 0.06em; color: {dim}"
    small = "min-height: 34px; padding: 0 12px; font-size: 13px; font-weight: 600"

    def ibtn(svg, label, on=False):
        return f'<button type="button" aria-label="{label}" title="{label}" style="width: 44px; display: grid; place-items: center; {st["btn_on"] if on else st["btn"]}">{svg}</button>'

    def item(t, hint="", hover=False, disabled=False, check=False, sub=False):
        color = dim if disabled else "inherit"
        mark = f'<span style="width: 16px; color: {a}; font-weight: 700">{"✓" if check else ""}</span>'
        right = f'<span style="font-family: {mono}; font-size: 11px; color: {dim}">{hint}</span>' if hint else ""
        if sub:
            right = f'<span style="color: {dim}">▸</span>'
        return (f'<button type="button" role="menuitem"{" disabled" if disabled else ""} style="display: flex; align-items: center; gap: 8px; width: 100%; min-height: 38px; '
                f'padding: 0 14px 0 10px; border: 0; background: transparent; color: {color}; font-size: 14px; text-align: left; {st["hover"] if hover else ""}">'
                f'{mark}<span style="flex: 1">{t}</span>{right}</button>')

    sep = f'<div role="separator" style="height: 1px; background: {st["sep"]}; margin: 6px 0"></div>'
    file_menu = (f'<div role="menu" aria-label="Файли" style="width: 250px; padding: 6px 0; display: flex; flex-direction: column; color: {text}; {st["pop"]}">'
                 + item("Відкрити…", "Ctrl+O", hover=True) + item("Зберегти", "Ctrl+S") + item("Зберегти як…", "Ctrl+Shift+S") + sep
                 + f'<span style="padding: 2px 14px 4px 34px; font-size: 11px; font-weight: 600; letter-spacing: 0.06em; color: {dim}">ПОЧАТИ З…</span>'
                 + item("↺ ЙЦУКЕН", "лише «Звичайна»", disabled=True) + item("↺ За замовчуванням") + sep + item("Скрін")
                 + item("Експорт…", "лише «Звичайна»", disabled=True) + '</div>')
    layers = ["GRAPH", "CYR", "GRAPH_ALT", "CYR_S", "DIGITS", "SYMBOL", "FN", "FN_C", "EMOJI", "EMOJI_TXT", "BT"]
    layer_menu = (f'<div role="menu" aria-label="Шари" style="width: 220px; padding: 6px 0; display: flex; flex-direction: column; color: {text}; {st["pop"]}">'
                  + "".join(item(l, hover=(l == "CYR")) for l in layers) + '</div>')
    preset_menu = (f'<div role="menu" aria-label="Пресети" style="width: 250px; padding: 6px 0; display: flex; flex-direction: column; color: {text}; {st["pop"]}">'
                   + item("Рекомендовано", check=True) + item("Бережу мізинці", hover=True) + item("Більше перекатів") + sep
                   + item("Мій для Corne") + sep + item("Зберегти пресет…") + item("Видалити пресет", sub=True) + '</div>')

    opts = []
    for sid in SK["order"]:
        o = SK["skins"][sid]
        f = o["fingers"]
        on = sid == name
        chips = "".join(f'<span style="width: 8px; height: 8px; border-radius: 2px; background: {f[k]}"></span>' for k in ("pinky", "ring", "middle", "index"))
        opts.append(f'''<label style="display: flex; align-items: center; gap: 10px; padding: 8px 10px; min-height: 44px; box-sizing: border-box; cursor: pointer; {st["opt"]}; {st["opt_on"] if on else ""}">
<input type="radio" name="skin-{name}" value="{sid}"{" checked" if on else ""} style="accent-color: {a}; width: 18px; height: 18px; margin: 0">
<span style="width: 44px; height: 30px; border-radius: 5px; background: {o["bg"]}; border: 1px solid rgba(127,127,127,0.4); box-sizing: border-box; padding: 4px; display: flex; flex-direction: column; justify-content: space-between"><span style="width: 14px; height: 5px; border-radius: 3px; background: {o["accent"]}"></span><span style="display: flex; gap: 2px">{chips}</span></span>
<span style="font-size: 14px; font-weight: 600">{o["title"]}</span>
</label>''')

    settings = f'''<div role="dialog" aria-label="Налаштування" style="width: 560px; color: {text}; overflow: hidden; {st["win"]}">
<div style="display: flex; align-items: center; justify-content: space-between; padding: 12px 18px; {st["winbar"]}"><b style="font-size: 16px">Налаштування</b></div>
<div style="padding: 16px 18px 18px; display: flex; flex-direction: column; gap: 18px">
<fieldset style="border: 0; margin: 0; padding: 0"><legend style="{lbl}; padding: 0; margin-bottom: 10px">ВИГЛЯД</legend>
<div style="display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px">{"".join(opts)}</div></fieldset>
<label style="display: flex; align-items: center; gap: 10px; font-size: 14px; font-weight: 600"><input type="checkbox" style="accent-color: {a}; width: 18px; height: 18px; margin: 0">Іконки програм у стилі скіна</label>
<fieldset style="border: 0; margin: 0; padding: 14px 0 0; border-top: 1px solid {st["sep"]}; display: flex; flex-direction: column; gap: 8px"><legend style="{lbl}; padding: 0; margin-bottom: 8px">ОБЧИСЛЕННЯ</legend>
<div style="display: flex; align-items: center; gap: 6px; flex-wrap: wrap"><span style="font-size: 14px; margin-right: 6px">Частка процесора для пошуку</span>{"".join(f'<button type="button" aria-pressed="{str(c == 25).lower()}" style="{small}; min-height: 36px; {st["btn_on"] if c == 25 else st["btn"]}">{c}%</button>' for c in (25, 50, 75, 100))}</div>
</fieldset>
<fieldset style="border: 0; margin: 0; padding: 14px 0 0; border-top: 1px solid {st["sep"]}; display: flex; flex-direction: column; gap: 8px"><legend style="{lbl}; padding: 0; margin-bottom: 8px">СТАТИСТИКА ТЕКСТІВ</legend>
<div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap"><button type="button" aria-haspopup="menu" style="{small}; min-height: 36px; {st["btn"]}">Вбудована — UberText, українська ▾</button><span style="font-size: 12px; color: {dim}">або файл зі «Статистики текстів»</span></div>
</fieldset>
<div style="display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; padding-top: 14px; border-top: 1px solid {st["sep"]}">
<span style="font-size: 13px; color: {dim}">Скін застосується після перезапуску.</span>
<button type="button" style="{small}; {st["primary"]}">Перезапустити зараз</button></div>
</div></div>'''

    def bar(open_):
        arrow = "▾" if open_ else "▸"
        reset = f'<button type="button" style="{small}; {st["btn"]}; margin-left: auto">Скинути до рекомендованих</button>' if open_ else ""
        return (f'<div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap">'
                f'<button type="button" aria-expanded="{"true" if open_ else "false"}" style="{small}; {st["btn_on"] if open_ else st["btn"]}">Детальніше {arrow}</button>'
                f'{reset}</div>')

    rows = "".join(f'''<div style="display: grid; grid-template-columns: minmax(200px, 1.3fr) 120px minmax(160px, 2fr) 140px; align-items: center; gap: 4px 12px; padding: 8px 0; border-top: 1px solid {st["sep"]}">
<div style="display: flex; flex-direction: column; gap: 2px"><label for="{name}-k{i}" style="font-size: 14px; font-weight: 600">{t}</label><span style="font-family: {mono}; font-size: 12px; color: {dim}">{m}</span></div>
<span style="font-size: 12px; color: {dim}; text-align: right">{lo}</span>
<input id="{name}-k{i}" type="range" min="0" max="100" value="{v}" style="width: 100%; accent-color: {a}; margin: 0">
<span style="font-size: 12px; color: {dim}">{hi}</span>
</div>''' for i, (t, m, lo, hi, v) in enumerate(KNOBS))

    expanded = f'''<div style="padding: 12px 16px 6px; display: flex; flex-direction: column; color: {text}; {st["panel"]}">
<div style="display: flex; align-items: flex-start; gap: 16px; padding-bottom: 10px">
<div style="display: flex; flex-direction: column; gap: 6px"><button type="button" aria-expanded="true" style="{small}; {st["btn_on"]}">Пресет: Рекомендовано ▾</button>{preset_menu}</div>
<p style="margin: 6px 0 0; font-size: 13px; line-height: 1.45; color: {dim}; max-width: 360px">Меню пресетів розкривається під кнопкою, поверх повзунків. «Видалити пресет ▸» з'являється, лише коли є свої пресети. Під час пошуку (Start) повзунки й пресети вимкнені.</p>
</div>
{rows}
</div>'''

    h = 1760
    body = f'''<!doctype html>
<html lang="uk">
<head>
<meta charset="utf-8">
<title>Компоненти — {TITLES[name]}</title>
<script src="./support.js"></script>
</head>
<body>
<x-dc>
<helmet>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family={fam}&family=JetBrains+Mono:wght@400;600&display=swap">
<style>
body{{margin:0}}
a{{color:{a}}}a:hover{{color:{text}}}
button{{font:inherit;cursor:pointer;min-height:44px}}
button:disabled{{cursor:default}}
</style>
</helmet>
<div style="background: {bg}; color: {text}; font-family: {font}, system-ui, sans-serif; box-sizing: border-box; padding: 40px 48px 48px; display: flex; flex-direction: column; gap: 32px">
<div style="display: flex; flex-direction: column; gap: 6px">
<span style="{lbl}">КОМПОНЕНТИ · {TITLES[name].upper()}</span>
<h1 style="margin: 0; font-size: 36px; letter-spacing: -0.02em">Меню, налаштування і панелі, що розгортаються</h1>
</div>

<div style="display: flex; flex-wrap: wrap; gap: 40px; align-items: flex-start">
<div style="display: flex; flex-direction: column; gap: 10px">
<span style="{lbl}">МЕНЮ «ФАЙЛИ» · ВЕРХНІЙ РЯД, ПРАВОРУЧ</span>
<div style="display: flex; gap: 6px">{ibtn(FILES_SVG, "Файли", on=True)}{ibtn(GEAR_SVG, "Налаштування")}{ibtn(INFO_SVG, "Про програму")}</div>
{file_menu}
<span style="font-size: 12px; color: {dim}; max-width: 250px; line-height: 1.4">Відкривається під кнопкою, лівим краєм до неї. Стан пунктів — як у колишніх кнопок. ↺ ЙЦУКЕН і «Експорт…» активні лише в «Звичайній». ↺ — замість двох кнопок над дошкою.</span>
</div>
<div style="display: flex; flex-direction: column; gap: 10px">
<span style="{lbl}">«ШАРИ ▾» · ЛИШЕ CORNE</span>
<div style="display: flex; gap: 6px"><button type="button" style="{small}; {st["btn"]}">Редактор</button><button type="button" aria-expanded="true" style="{small}; {st["btn_on"]}">Шари ▾</button></div>
{layer_menu}
</div>
<div style="display: flex; flex-direction: column; gap: 10px">
<span style="{lbl}">ВІКНО «НАЛАШТУВАННЯ» · ШЕСТЕРНЯ</span>
{settings}
</div>
</div>

<div style="display: flex; flex-direction: column; gap: 12px">
<span style="{lbl}">«ДЕТАЛЬНІШЕ» · ЗГОРНУТО (ЗА ЗАМОВЧУВАННЯМ)</span>
{bar(False)}
<span style="{lbl}; margin-top: 12px">«ДЕТАЛЬНІШЕ» · РОЗГОРНУТО: ПРЕСЕТИ, ПОВЗУНКИ, МЕТРИКА ПІД КОЖНОЮ НАЗВОЮ</span>
{bar(True)}
{expanded}
<span style="font-size: 13px; color: {dim}">Вікно росте на висоту панелі, дошку не стискає. «Близькість до ЙЦУКЕН» (з галочкою) — п'ятий рядок, лише у «Звичайній». Метрики рахуються, лише поки панель відкрита.</span>
</div>
</div>
</x-dc>
<script type="text/x-dc" data-dc-script data-props='{{"$preview":{{"width":1280,"height":{h}}}}}'>
class Component extends DCLogic {{
  renderVals() {{ return {{}}; }}
}}
</script>
</body>
</html>
'''
    (OUT / f"{IDS[name]}.dc.html").write_text(body, encoding="utf-8")


for n in IDS:
    page(n)
print("ok")
