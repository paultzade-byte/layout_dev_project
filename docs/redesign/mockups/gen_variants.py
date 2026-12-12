"""Генерує артборди-варіанти редизайну (Design canvas) з одного шаблону.

Спільне: дані розкладки автора (Corne, 2026-12-05), справжні метрики з
scripts/layout_report.py, структура вікна оптимізатора. Різне: тема.
"""
import json
import sys
from pathlib import Path

OUT = Path(sys.argv[1])

# справжні цифри: layout_report.py --geometry corne_42 - layout_paul_corne_2026-12-05.json
METRICS = [("Чергування рук", "51.3"), ("Перекати сусідніми", "29.1"),
           ("SFB, один палець", "2.5"), ("Домашній ряд", "61.2")]
LOADS = [("Мізинці", 15.7, "P"), ("Безіменні", 26.8, "R"), ("Середні", 26.1, "M"), ("Вказівні", 31.4, "I")]
KNOBS = [("k1", "Домашній ряд", "байдуже", "якомога більше", 70),
         ("k2", "Вертикальні переходи одним пальцем", "дозволити", "уникати", 50),
         ("k3", "Берегти мізинці", "менше", "більше", 64),
         ("k4", "Перекати ↔ чергування рук", "більше перекатів", "більше чергування", 38)]
GROUPS = [("open", ["Відкрити…"]), ("save", ["Зберегти", "Зберегти як…"]), ("run", ["Start", "Reheat"]),
          ("keyboard", ["На клаву", "З клави"]), ("picture", ["Скрін", "Експорт…"]), ("train", ["Тренування"])]

KEYS_JS = r"""
const LEFT = [[null,['ш','P',0.6],['б','R',1.5],['у','M',3.5],['д','I',3.4],['ї','I',0.8]],
 [['ж','P',0.7],['с','P',4.3],['н','R',7.2],['о','M',9.4,0,'',1],['к','I',3.8,1],['т','I',4.6,0,'ґ']],
 [['ʼ','P',0.3],['й','P',1.1],['п','R',3.0],['ь','M',1.6],['ч','I',1.1],['ц','I',0.9]]];
const RIGHT = [[['ю','I',0.7],['г','I',1.7],['л','M',3.3],['я','R',2.1],['х','P',0.9],null],
 [['и','I',5.4],['і','I',5.7,1],['р','M',5.2],['а','R',8.2,0,'',1],['в','P',5.4],['щ','P',0.4]],
 [['є','I',0.5],['з','I',2.2],['м','M',2.8],['е','R',4.5],[',','P',3.0],['ф','P',0.3]]];
"""

RENDER_JS = r"""
class Component extends DCLogic {
  keyStyle(f, p, empty) { @@KEYSTYLE@@ }
  half(rows) {
    const out = [];
    rows.forEach((row) => row.forEach((k) => {
      if (!k) { out.push({ ch: '', pct: '', alt: '', home: false, style: this.keyStyle(null, 0, true) }); return; }
      out.push({ ch: k[0], pct: k[2].toFixed(1), alt: k[4] || '', home: !!k[3], style: this.keyStyle(k[1], k[2], false) + (k[5] ? '; outline: 2px solid @@FROZEN@@; outline-offset: 2px' : '') });
    }));
    return out;
  }
  renderVals() {
    @@KEYS@@
    const thumb = (label) => ({ label: label, style: this.keyStyle('T', 0, false) });
    return {
      accent: this.props.accent ?? '@@ACCENT@@',
      left: this.half(LEFT), right: this.half(RIGHT),
      thumbsL: [thumb(''), thumb('␣'), thumb('')], thumbsR: [thumb(''), thumb(''), thumb('')],
    };
  }
}
"""


def page(v):
    p = v
    mono = p["mono"]
    keycell = f"""<div style="{{{{k.style}}}}">
<sc-if value="{{{{k.alt}}}}" hint-placeholder-val="{{{{ false }}}}"><span style="position: absolute; top: 4px; right: 6px; font-size: 11px; font-weight: 600; {p['alt_css']}">{{{{k.alt}}}}</span></sc-if>
<span style="font-size: 21px; line-height: 1; font-weight: {p['legend_weight']}">{{{{k.ch}}}}</span>
<span style="font-family: {mono}; font-size: 10px; line-height: 1; {p['pct_css']}">{{{{k.pct}}}}</span>
<sc-if value="{{{{k.home}}}}" hint-placeholder-val="{{{{ false }}}}"><span style="position: absolute; bottom: 5px; left: 50%; width: 14px; margin-left: -7px; height: 2px; border-radius: 1px; {p['homing_css']}"></span></sc-if>
</div>"""

    def half(name, thumbs, justify):
        return f"""<div style="display: flex; flex-direction: column; gap: {p['gap']}px">
<div style="display: grid; grid-template-columns: repeat(6, {p['key']}px); gap: {p['gap']}px">
<sc-for list="{{{{{name}}}}}" as="k" hint-placeholder-count="18">{keycell}</sc-for>
</div>
<div style="display: flex; justify-content: {justify}; gap: {p['gap']}px">
<sc-for list="{{{{{thumbs}}}}}" as="t" hint-placeholder-count="3"><div style="{{{{t.style}}}}; width: {p['key']}px"><span style="font-size: 16px">{{{{t.label}}}}</span></div></sc-for>
</div>
</div>"""

    metrics = "\n".join(
        f"""<div style="display: flex; justify-content: space-between; align-items: baseline; padding: 7px 0; {p['metric_row_css']}"><span style="font-size: 14px">{n}</span><span style="font-family: {mono}; font-size: 15px; font-weight: 600">{val}%</span></div>"""
        for n, val in METRICS)
    loads = "\n".join(
        f"""<div style="display: grid; grid-template-columns: 92px 1fr 44px; align-items: center; gap: 10px"><span style="font-size: 13px">{n}</span><span style="height: {p['bar_h']}px; background: {p['bar_track']}; border-radius: {p['bar_r']}px; overflow: hidden; display: block"><span style="display: block; height: 100%; width: {round(val / 35 * 100)}%; background: {p['fingers'][f]}; {p['bar_fill_css']}"></span></span><span style="font-family: {mono}; font-size: 13px; text-align: right">{val}</span></div>"""
        for n, val, f in LOADS)
    knobs = "\n".join(
        f"""<div style="display: flex; flex-direction: column; gap: 4px; min-width: 0">
<label for="{p['id']}-{kid}" style="font-size: 14px; font-weight: 600">{title}</label>
<input id="{p['id']}-{kid}" type="range" min="0" max="100" value="{val}" style="width: 100%; accent-color: {{{{accent}}}}; margin: 6px 0">
<div style="display: flex; justify-content: space-between; font-size: 12px; {p['dim_css']}"><span>{lo}</span><span>{hi}</span></div>
</div>""" for kid, title, lo, hi, val in KNOBS)
    btn = lambda g, label, extra="": f"""<button type="button" style="{p['button'](g, label)}{extra}">{label}</button>"""
    buttons = (f"""<div style="display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: center; gap: 12px">
<div style="display: flex; gap: 6px; justify-content: flex-start">{btn('run', 'Start')}</div>
<div style="display: flex">{btn('train', 'Тренування', '; padding: 0 30px; font-size: 15px')}</div>
<div style="display: flex; gap: 6px; justify-content: flex-end">{btn('keyboard', 'На клаву')}{btn('keyboard', 'З клави')}</div>
</div>""")
    modes = "".join(
        f"""<button type="button" style="{p['mode'](m == 'Corne')}">{m}</button>""" for m in ("Звичайна", "Corne", "Dactyl"))

    body = f"""<!doctype html>
<html lang="uk">
<head>
<meta charset="utf-8">
<title>{p['title']}</title>
<script src="./support.js"></script>
</head>
<body>
<x-dc>
<helmet>
<link rel="stylesheet" href="{p['fonts']}">
<style>
body{{margin:0}}
a{{color:#444}}a:hover{{color:#000}}
button{{font:inherit;cursor:pointer;min-height:44px}}
</style>
</helmet>
<div style="{p['root_css']}; font-family: {p['font']}; min-height: 860px; box-sizing: border-box; padding: 28px 32px 24px; display: flex; flex-direction: column; gap: 22px">
<div style="display: flex; flex-wrap: wrap; align-items: center; gap: 16px">
{p['brand']}
<div role="group" aria-label="Клавіатура" style="display: flex; gap: 4px; {p['modebar_css']}">{modes}</div>
<button type="button" title="Є заморожені клавіші — зняти заморозку з усіх" style="{p['mode'](False)}; min-height: 36px; font-size: 13px">Кинути локер</button>
<button type="button" aria-label="Файли" title="Файли: відкрити, зберегти, скрін, експорт" style="{p['info_css']}">{FILES_SVG}</button>
<button type="button" aria-label="Налаштування" title="Налаштування: скін, іконки" style="{p['info_css']}">{GEAR_SVG}</button>
<button type="button" aria-label="Про програму" style="{p['info_css']}"><svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="10" cy="10" r="8"></circle><path d="M10 9v5M10 6.2v.1"></path></svg></button>
</div>
<div style="display: flex; align-items: flex-end; gap: 16px; flex-wrap: wrap">
<div style="min-width: 300px">{p['score']}</div>
<div style="flex: 1"></div>
<div role="group" aria-label="Теплова мапа" style="display: flex; gap: 4px; {p['modebar_css']}"><button type="button" aria-pressed="true" style="{p['mode'](True)}; min-height: 36px; font-size: 13px">Частота</button><button type="button" aria-pressed="false" style="{p['mode'](False)}; min-height: 36px; font-size: 13px">Незручність</button></div>
</div>
<div style="display: flex; align-items: center; gap: 6px; flex-wrap: wrap">
<button type="button" aria-pressed="true" style="{p['mode'](True)}; min-height: 36px; font-size: 13px">Редактор</button>
<button type="button" aria-haspopup="menu" style="{p['mode'](False)}; min-height: 36px; font-size: 13px">Шари ▾</button>
<span style="font-size: 12px; {p['dim_css']}; margin-left: 8px">11 шарів клавіатури (GRAPH, CYR … BT) — у меню; «⟳ з клави» і «↺ скинути шар» з'являються на вкладці шару</span>
</div>
<div style="{p['board_css']}; display: flex; flex-direction: column; gap: 14px">
<div style="display: flex; justify-content: space-between; align-items: baseline; gap: 12px; flex-wrap: wrap">
<span style="{p['label_css']}">Corne 42 · розкладка автора, 2026-12-05</span>
<span style="font-family: {mono}; font-size: 12px; {p['dim_css']}">«Частота»: частка літери, % · рамка — заморожена клавіша (ПКМ)</span>
</div>
<div style="display: flex; justify-content: center; gap: {p['split']}px; flex-wrap: wrap">
{half('left', 'thumbsL', 'flex-end')}
{half('right', 'thumbsR', 'flex-start')}
</div>
</div>
<div style="display: flex; align-items: center; gap: 10px">
<button type="button" aria-expanded="false" style="{p['mode'](False)}; min-height: 36px; font-size: 13px">Детальніше ▸</button>
<span style="font-size: 12px; {p['dim_css']}">пресети, 4 повзунки з метриками — див. «Компоненти»</span>
</div>
{buttons}
<div style="font-family: {mono}; font-size: 12px; {p['status_css']}">{p['status']}</div>
</div>
</x-dc>
<script type="text/x-dc" data-dc-script data-props='{{"accent":{{"editor":"color","default":"{p['accent']}","options":["{p['accent']}","#2D5BFF","#E0662F"]}},"$preview":{{"width":1280,"height":{p['h']}}}}}'>
{RENDER_JS.replace('@@KEYSTYLE@@', p['keystyle_js']).replace('@@KEYS@@', KEYS_JS).replace('@@ACCENT@@', p['accent']).replace('@@FROZEN@@', p.get('frozen', '#C27C1E'))}
</script>
</body>
</html>
"""
    (OUT / f"{p['id']}.dc.html").write_text(body, encoding="utf-8")


def emblem_svg(cap, stroke, sw, stem, dots, square=False, shadow=None, rx=9, edge=None):
    """Емблема «Ї» на клавіші: дві крапки — дві половини спліта (колір акценту)."""
    parts = ['<svg width="40" height="40" viewBox="0 0 40 40" role="img" aria-label="Емблема Ї" style="flex: none">']
    if shadow:
        parts.append(f'<rect x="5" y="5" width="33" height="33" rx="{rx}" fill="{shadow}"></rect>')
    if edge:
        parts.append(f'<rect x="2" y="5" width="36" height="34" rx="{rx}" fill="{edge}"></rect>')
    if cap:
        parts.append(f'<rect x="{2 + sw / 2}" y="{2 + sw / 2}" width="{36 - sw}" height="{34 - sw}" rx="{rx}" fill="{cap}" stroke="{stroke}" stroke-width="{sw}"></rect>')
    if square:
        parts.append(f'<rect x="12" y="4" width="6" height="6" fill="{dots}"></rect><rect x="22" y="4" width="6" height="6" fill="{dots}"></rect>')
        parts.append(f'<rect x="16.5" y="13" width="7" height="23" fill="{stem}"></rect>')
    else:
        parts.append(f'<circle cx="15.5" cy="10" r="2.8" fill="{dots}"></circle><circle cx="24.5" cy="10" r="2.8" fill="{dots}"></circle>')
        parts.append(f'<rect x="17.5" y="15" width="5" height="15" rx="2" fill="{stem}"></rect>')
    parts.append('</svg>')
    return "".join(parts)


FILES_SVG = '<svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"><path d="M2.5 5.5v10h15v-8h-7l-2-2z"></path></svg>'
GEAR_SVG = '<svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><circle cx="10" cy="10" r="2.6"></circle><path d="M10 2.2v2.3M10 15.5v2.3M2.2 10h2.3M15.5 10h2.3M4.5 4.5l1.6 1.6M13.9 13.9l1.6 1.6M4.5 15.5l1.6-1.6M13.9 6.1l1.6-1.6"></path><circle cx="10" cy="10" r="5.4"></circle></svg>'


def js_fingers(d):
    return json.dumps(d, ensure_ascii=False)


STATUS = "Готово. Штраф 172.20 — на 20.2% менше за стартову розкладку Corne."

# ---------- V1 Папір ----------
F1 = {"P": "#7B5EA7", "R": "#2E8C9E", "M": "#C27C1E", "I": "#4C8A3A", "T": "#8A8780"}
V1 = dict(
    id="V1-Papir", frozen="#9A5B00", title="Варіант 1 — Папір", accent="#0E7C78", h=960,
    fonts="https://fonts.googleapis.com/css2?family=Golos+Text:wght@400;500;600;700&family=JetBrains+Mono:wght@400;600&display=swap",
    font="'Golos Text', system-ui, sans-serif", mono="'JetBrains Mono', ui-monospace, monospace",
    root_css="background-color: #F1EEE7; background-image: radial-gradient(rgba(27,28,30,0.05) 1px, transparent 1px); background-size: 4px 4px; color: #1B1C1E",
    brand=f"""<div style="display: flex; align-items: center; gap: 10px; flex: 1">{emblem_svg("#FFFFFF", "#1B1C1E", 2, "#1B1C1E", "#0E7C78")}<span style="font-size: 22px; font-weight: 700; letter-spacing: -0.01em">Розкладка</span><span style="font-size: 14px; color: #5E5B55">оптимізатор української розкладки</span></div>""",
    modebar_css="padding: 3px; border: 1px solid #1B1C1E; border-radius: 10px",
    mode=lambda on: ("border: 0; border-radius: 7px; padding: 0 16px; font-size: 14px; font-weight: 600; "
                     + ("background: #1B1C1E; color: #F1EEE7" if on else "background: transparent; color: #1B1C1E")),
    info_css="width: 44px; border: 1px solid #1B1C1E; border-radius: 10px; background: transparent; color: #1B1C1E; display: grid; place-items: center",
    board_css="background: #FBFAF6; border: 1px solid #1B1C1E; border-radius: 14px; padding: 22px",
    label_css="font-size: 12px; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: #5E5B55",
    dim_css="color: #5E5B55", key=58, gap=6, split=44, legend_weight=600,
    alt_css="color: #0E7C78", pct_css="color: #6B675F", homing_css="background: #1B1C1E",
    keystyle_js="const F = " + js_fingers(F1) + "; if (empty) return 'height: 58px; border: 1px dashed #CFCAC0; border-radius: 8px'; return 'position: relative; height: 58px; box-sizing: border-box; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; background: #FFFFFF; color: #1B1C1E; border: 1px solid #1B1C1E; border-radius: 8px; box-shadow: inset 0 -4px 0 ' + F[f];",
    side_css="padding: 4px 0",
    score="""<div style="display: flex; flex-direction: column; gap: 4px; padding-bottom: 14px; border-bottom: 1px solid #1B1C1E">
<span style="font-size: 12px; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: #5E5B55">Штраф</span>
<div style="display: flex; align-items: baseline; gap: 12px"><span style="font-family: 'JetBrains Mono', monospace; font-size: 52px; font-weight: 600; letter-spacing: -0.03em">172.20</span><span style="font-family: 'JetBrains Mono', monospace; font-size: 15px; font-weight: 600; color: #0E7C78">−20.2%</span></div>
<span style="font-size: 13px; color: #5E5B55">менше — краще; база — стартова розкладка Corne</span>
</div>""",
    metric_row_css="border-bottom: 1px solid #D9D4CA",
    bar_h=8, bar_r=4, bar_track="#E4DFD5", bar_fill_css="", fingers=F1,
    knobs_css="padding-top: 18px; border-top: 1px solid #1B1C1E",
    button=lambda g, l: ("padding: 0 16px; font-size: 14px; font-weight: 600; border-radius: 10px; "
                         + ("background: #0E7C78; color: #FFFFFF; border: 1px solid #0E7C78; box-shadow: inset 0 -4px 0 #0A5A57" if l == "Start"
                            else "background: #FFFFFF; color: #1B1C1E; border: 1px solid #1B1C1E; box-shadow: inset 0 -4px 0 " + {"run": "#7B5EA7", "keyboard": "#4C8A3A", "train": "#C4456F"}[g])),
    status_css="color: #5E5B55", status=STATUS,
)

# ---------- V2 Прилад ----------
F2 = {"P": "#B39DDB", "R": "#5FC9D3", "M": "#F2B866", "I": "#8FD18A", "T": "#6E6C68"}
V2 = dict(
    id="V2-Prylad", frozen="#F2B866", title="Варіант 2 — Прилад", accent="#5FD3C9", h=960,
    fonts="https://fonts.googleapis.com/css2?family=Geologica:wght@400;500;600;700&family=JetBrains+Mono:wght@400;600;700&display=swap",
    font="'Geologica', system-ui, sans-serif", mono="'JetBrains Mono', ui-monospace, monospace",
    root_css="background: #141516; color: #ECEAE4",
    brand=f"""<div style="display: flex; align-items: center; gap: 12px; flex: 1">{emblem_svg("#2A2B2E", "#2A2B2E", 0, "#F2F0EA", "#5FD3C9", edge="#0C0C0D")}<span style="font-family: 'JetBrains Mono', monospace; font-size: 15px; font-weight: 700; letter-spacing: 0.14em">РОЗКЛАДКА</span><span style="font-family: 'JetBrains Mono', monospace; font-size: 12px; color: #9C9A94">v0.1 · оптимізатор</span></div>""",
    modebar_css="padding: 4px; background: #0C0C0D; border-radius: 12px",
    mode=lambda on: ("border: 0; border-radius: 8px; padding: 0 16px; font-size: 13px; font-weight: 600; letter-spacing: 0.04em; "
                     + ("background: #2A2B2E; color: #5FD3C9; box-shadow: inset 0 -2px 0 #5FD3C9" if on else "background: transparent; color: #B5B3AD")),
    info_css="width: 44px; border: 0; border-radius: 12px; background: #202124; color: #ECEAE4; display: grid; place-items: center",
    board_css="background: #1C1D1F; border-radius: 18px; padding: 24px; box-shadow: inset 0 1px 0 #2B2C2F",
    label_css="font-family: 'JetBrains Mono', monospace; font-size: 11px; font-weight: 600; letter-spacing: 0.12em; text-transform: uppercase; color: #9C9A94",
    dim_css="color: #A3A19B", key=58, gap=7, split=48, legend_weight=500,
    alt_css="color: #5FD3C9", pct_css="color: #A8A6A0", homing_css="background: #5FD3C9",
    keystyle_js="const F = " + js_fingers(F2) + "; if (empty) return 'height: 58px; border-radius: 10px; background: #18191A'; return 'position: relative; height: 58px; box-sizing: border-box; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 5px; background: #2A2B2E; color: #F2F0EA; border-radius: 10px; box-shadow: inset 0 -3px 0 #1F2022, inset 3px 0 0 ' + F[f];",
    side_css="background: #1C1D1F; border-radius: 18px; padding: 22px",
    score="""<div style="display: flex; flex-direction: column; gap: 6px; padding: 14px 16px; background: #0C0C0D; border-radius: 12px">
<span style="font-family: 'JetBrains Mono', monospace; font-size: 11px; font-weight: 600; letter-spacing: 0.12em; color: #9C9A94">ШТРАФ · МЕНШЕ = КРАЩЕ</span>
<div style="display: flex; align-items: baseline; justify-content: space-between"><span style="font-family: 'JetBrains Mono', monospace; font-size: 44px; font-weight: 700; color: #5FD3C9; letter-spacing: 0.02em">172.20</span><span style="font-family: 'JetBrains Mono', monospace; font-size: 14px; font-weight: 600; color: #ECEAE4">−20.2%</span></div>
</div>""",
    metric_row_css="border-bottom: 1px solid #2B2C2F",
    bar_h=6, bar_r=1, bar_track="#2A2B2E", bar_fill_css="", fingers=F2,
    knobs_css="background: #1C1D1F; border-radius: 18px; padding: 20px 24px",
    button=lambda g, l: ("padding: 0 16px; font-size: 13px; font-weight: 600; border-radius: 10px; border: 0; "
                         + ("background: #5FD3C9; color: #0C2624" if l == "Start"
                            else "background: #2A2B2E; color: #ECEAE4; box-shadow: inset 0 -3px 0 #1F2022, inset 0 2px 0 " + {"open": "#F2B866", "save": "#7FA8F5", "run": "#B39DDB", "keyboard": "#8FD18A", "picture": "#5FC9D3", "train": "#F08BA8"}[g])),
    status_css="color: #9C9A94", status="● " + STATUS,
)

# ---------- V3 Редакція ----------
F3 = {"P": "#D9D2EC", "R": "#CFE6EA", "M": "#F3E2C4", "I": "#D5EACD", "T": "#DADCE0"}
F3BAR = {"P": "#6B4FA0", "R": "#1F7A8C", "M": "#A8661A", "I": "#3D7A2E"}
V3 = dict(
    id="V3-Redaktsiia", frozen="#8A4B00", title="Варіант 3 — Редакція", accent="#2D5BFF", h=960,
    fonts="https://fonts.googleapis.com/css2?family=Inter+Tight:wght@400;500;600;800&family=JetBrains+Mono:wght@400;600&display=swap",
    font="'Inter Tight', system-ui, sans-serif", mono="'JetBrains Mono', ui-monospace, monospace",
    root_css="background: #ECEDEF; color: #0F1012",
    brand=f"""<div style="display: flex; align-items: center; gap: 14px; flex: 1; border-bottom: 3px solid #0F1012; padding-bottom: 8px">{emblem_svg(None, None, 0, "#0F1012", "#2D5BFF", square=True)}<span style="font-size: 30px; font-weight: 800; letter-spacing: -0.03em">Розкладка.</span><span style="font-size: 14px; color: #4A4D55">№ 172.20 — Corne 42</span></div>""",
    modebar_css="",
    mode=lambda on: ("border: 0; padding: 0 14px; font-size: 15px; font-weight: 600; background: transparent; "
                     + ("color: #2D5BFF; box-shadow: inset 0 -3px 0 #2D5BFF" if on else "color: #0F1012")),
    info_css="width: 44px; border: 2px solid #0F1012; border-radius: 22px; background: transparent; color: #0F1012; display: grid; place-items: center",
    board_css="padding: 8px 0 0; border-top: 1px solid #0F1012",
    label_css="font-size: 12px; font-weight: 600; color: #4A4D55",
    dim_css="color: #4A4D55", key=60, gap=4, split=36, legend_weight=600,
    alt_css="color: #2D5BFF", pct_css="color: #3E4149", homing_css="background: #0F1012",
    keystyle_js="const F = " + js_fingers(F3) + "; if (empty) return 'height: 60px'; return 'position: relative; height: 60px; box-sizing: border-box; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; background: ' + F[f] + '; color: #0F1012; border-radius: 2px';",
    side_css="border-top: 1px solid #0F1012; padding-top: 8px",
    score="""<div style="display: flex; flex-direction: column">
<span style="font-size: 12px; font-weight: 600; color: #4A4D55">Штраф, менше — краще</span>
<span style="font-size: 88px; font-weight: 800; line-height: 0.9; letter-spacing: -0.05em; margin: 6px 0 8px">172<span style="color: #2D5BFF">.20</span></span>
<span style="font-size: 15px; font-weight: 600">На 20.2% менше за стартову розкладку</span>
</div>""",
    metric_row_css="border-bottom: 1px solid #B9BCC3",
    bar_h=10, bar_r=0, bar_track="#D7D9DD", bar_fill_css="", fingers=F3BAR,
    knobs_css="padding-top: 10px; border-top: 1px solid #0F1012",
    button=lambda g, l: ("padding: 0 16px; font-size: 14px; font-weight: 600; border-radius: 0; "
                         + ("background: #2D5BFF; color: #FFFFFF; border: 0" if l == "Start"
                            else "color: #0F1012; border: 0; background: " + {"run": "#D9D2EC", "keyboard": "#D5EACD", "train": "#F6D3DE"}[g])),
    status_css="color: #4A4D55; border-top: 1px solid #B9BCC3; padding-top: 8px", status=STATUS,
)

# ---------- V4 Ризограф ----------
F4 = {"P": "#FF5A8A", "R": "#00A39A", "M": "#FF5A8A", "I": "#00A39A", "T": "#C9C2B2"}
V4 = dict(
    id="V4-Ryzohraf", frozen="#9A5B00", title="Варіант 4 — Ризограф", accent="#00857D", h=960,
    fonts="https://fonts.googleapis.com/css2?family=Unbounded:wght@600;800&family=Golos+Text:wght@400;500;600&family=JetBrains+Mono:wght@400;600&display=swap",
    font="'Golos Text', system-ui, sans-serif", mono="'JetBrains Mono', ui-monospace, monospace",
    root_css="background-color: #F4EFE3; background-image: radial-gradient(rgba(0,133,125,0.09) 1.2px, transparent 1.3px); background-size: 6px 6px; color: #17233A",
    brand=f"""<div style="display: flex; align-items: center; gap: 14px; flex: 1">{emblem_svg("#FFE3EA", "#17233A", 2, "#17233A", "#00A39A", shadow="#00A39A", rx=10)}<span style="font-family: 'Unbounded', sans-serif; font-size: 28px; font-weight: 800; color: #17233A; text-shadow: 3px 2px 0 #FF5A8A">РОЗКЛАДКА</span><span style="font-size: 14px; color: #4B5468">друкуй рідною — швидше</span></div>""",
    modebar_css="",
    mode=lambda on: ("border: 2px solid #17233A; border-radius: 999px; padding: 0 16px; font-size: 14px; font-weight: 600; "
                     + ("background: #FF5A8A; color: #17233A; box-shadow: 2px 2px 0 #17233A" if on else "background: #F4EFE3; color: #17233A")),
    info_css="width: 44px; border: 2px solid #17233A; border-radius: 999px; background: #F4EFE3; color: #17233A; display: grid; place-items: center",
    board_css="background: #FBF8F1; border: 2px solid #17233A; border-radius: 20px; padding: 22px; box-shadow: 6px 6px 0 #00A39A",
    label_css="font-family: 'Unbounded', sans-serif; font-size: 11px; font-weight: 600; letter-spacing: 0.04em; color: #17233A",
    dim_css="color: #4B5468", key=58, gap=7, split=44, legend_weight=600,
    alt_css="color: #D63D6E", pct_css="color: #4B5468", homing_css="background: #17233A",
    keystyle_js="const F = " + js_fingers(F4) + "; if (empty) return 'height: 58px'; const pinkish = (f === 'P' || f === 'M'); const fill = f === 'T' ? '#EDE6D6' : (pinkish ? '#FFE3EA' : '#D4F0EC'); return 'position: relative; height: 58px; box-sizing: border-box; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; background: ' + fill + '; color: #17233A; border: 2px solid #17233A; border-radius: ' + (f === 'P' || f === 'R' ? '16px' : '6px') + '; box-shadow: 3px 3px 0 ' + F[f];",
    side_css="background: #FBF8F1; border: 2px solid #17233A; border-radius: 20px; padding: 20px",
    score="""<div style="display: flex; flex-direction: column; gap: 6px">
<span style="font-family: 'Unbounded', sans-serif; font-size: 11px; font-weight: 600">ШТРАФ</span>
<div style="display: flex; align-items: center; gap: 12px; flex-wrap: wrap"><span style="font-family: 'Unbounded', sans-serif; font-size: 44px; font-weight: 800; color: #17233A; text-shadow: 3px 3px 0 #FF5A8A">172.20</span><span style="font-size: 14px; font-weight: 600; background: #00A39A; color: #0B1F1E; padding: 4px 10px; border-radius: 999px">−20.2%</span></div>
<span style="font-size: 13px; color: #4B5468">менше — краще; рожеві й бірюзові клавіші чергуються пальцями</span>
</div>""",
    metric_row_css="border-bottom: 2px dotted #17233A",
    bar_h=12, bar_r=6, bar_track="#EDE6D6", bar_fill_css="border-right: 2px solid #17233A", fingers=F4,
    knobs_css="background: #FBF8F1; border: 2px solid #17233A; border-radius: 20px; padding: 18px 22px",
    button=lambda g, l: ("padding: 0 18px; font-size: 14px; font-weight: 600; border-radius: 999px; border: 2px solid #17233A; color: #17233A; "
                         + ("background: #FF5A8A; box-shadow: 3px 3px 0 #17233A" if l == "Start"
                            else "background: #FBF8F1; box-shadow: 3px 3px 0 " + {"open": "#F2B033", "save": "#4C7BF0", "run": "#FF5A8A", "keyboard": "#00A39A", "picture": "#00A39A", "train": "#FF5A8A"}[g])),
    status_css="color: #4B5468", status=STATUS,
)

# ---------- V5 Рельєф ----------
F5 = {"P": "#E4DDF0", "R": "#D8ECEE", "M": "#F4E7CF", "I": "#DDEED7", "T": "#DCD8D0"}
F5BAR = {"P": "#7457A6", "R": "#257F8F", "M": "#A86B16", "I": "#3E7D31"}
V5 = dict(
    id="V5-Reliief", frozen="#8A4B00", title="Варіант 5 — Рельєф", accent="#1F8C85", h=960,
    fonts="https://fonts.googleapis.com/css2?family=Manrope:wght@500;600;700;800&family=JetBrains+Mono:wght@400;600&display=swap",
    font="'Manrope', system-ui, sans-serif", mono="'JetBrains Mono', ui-monospace, monospace",
    root_css="background: #E7E4DE; color: #23211E",
    brand=f"""<div style="display: flex; align-items: center; gap: 12px; flex: 1">{emblem_svg("#FFFFFF", "#FFFFFF", 0, "#23211E", "#1F8C85", edge="#ADA79C", rx=10)}<span style="font-size: 21px; font-weight: 800">Розкладка</span></div>""",
    modebar_css="padding: 4px; background: #D9D5CD; border-radius: 14px; box-shadow: inset 0 2px 3px rgba(0,0,0,0.12)",
    mode=lambda on: ("border: 0; border-radius: 10px; padding: 0 16px; font-size: 14px; font-weight: 700; "
                     + ("background: #F7F5F1; color: #23211E; box-shadow: 0 2px 0 #B5B0A6" if on else "background: transparent; color: #4F4B45")),
    info_css="width: 44px; border: 0; border-radius: 12px; background: #F7F5F1; color: #23211E; box-shadow: 0 3px 0 #BDB8AE; display: grid; place-items: center",
    board_css="background: #D9D5CD; border-radius: 22px; padding: 24px; box-shadow: inset 0 2px 6px rgba(0,0,0,0.10)",
    label_css="font-size: 12px; font-weight: 700; color: #4F4B45",
    dim_css="color: #4F4B45", key=58, gap=7, split=48, legend_weight=700,
    alt_css="color: #1F8C85", pct_css="color: #5C574F", homing_css="background: #23211E",
    keystyle_js="const F = " + js_fingers(F5) + "; if (empty) return 'height: 58px'; return 'position: relative; height: 54px; margin-bottom: 4px; box-sizing: border-box; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 3px; background: linear-gradient(#FFFFFF, ' + F[f] + ' 70%); color: #23211E; border-radius: 11px; box-shadow: 0 4px 0 #ADA79C, 0 6px 10px rgba(0,0,0,0.10)';",
    side_css="background: #F2EFEA; border-radius: 22px; padding: 22px; box-shadow: 0 4px 0 #CFCAC1",
    score="""<div style="display: flex; flex-direction: column; gap: 4px; padding: 14px 16px; border-radius: 14px; background: #E7E4DE; box-shadow: inset 0 2px 4px rgba(0,0,0,0.10)">
<span style="font-size: 12px; font-weight: 700; color: #4F4B45">Штраф · менше — краще</span>
<div style="display: flex; align-items: baseline; gap: 12px"><span style="font-family: 'JetBrains Mono', monospace; font-size: 40px; font-weight: 600; letter-spacing: -0.02em">172.20</span><span style="font-family: 'JetBrains Mono', monospace; font-size: 15px; font-weight: 600; color: #1F6F69">−20.2%</span></div>
</div>""",
    metric_row_css="border-bottom: 1px solid #DCD7CE",
    bar_h=10, bar_r=5, bar_track="#E2DED6", bar_fill_css="", fingers=F5BAR,
    knobs_css="background: #F2EFEA; border-radius: 22px; padding: 20px 24px; box-shadow: 0 4px 0 #CFCAC1",
    button=lambda g, l: ("padding: 0 16px; font-size: 14px; font-weight: 700; border-radius: 12px; border: 0; margin-bottom: 4px; "
                         + ("background: #1F8C85; color: #FFFFFF; box-shadow: 0 4px 0 #13605B" if l == "Start"
                            else "background: #F7F5F1; color: #23211E; box-shadow: 0 4px 0 #BDB8AE, inset 0 -2px 0 " + {"open": "#E2A93B", "save": "#5B86E5", "run": "#9A7BD0", "keyboard": "#5FA052", "picture": "#3FA3B0", "train": "#D9668A"}[g])),
    status_css="color: #4F4B45", status=STATUS,
)

for v in (V1, V2, V3, V4, V5):
    page(v)
print("ok")
