"""Смоук веб-тренажера в справжньому Chrome (Playwright): CSP, ввід, імпорт посилання, шкідливе
посилання, «Вставити код», офлайн, «Як є», рамка, keytest, дошка не стрибає під час друку,
кнопка «10 сл.» (10 → … → 50 → 10), «Чергування» / «Перекати» (два ряди режимів), панель графіків, панель «Про тренажер» (ⓘ). Скріни — у теку OUT.

    .venv/bin/python scripts/web_smoke.py [OUT]      # потрібні playwright і google-chrome
"""
import json, re, sys, base64, subprocess, time, pathlib, tempfile
from playwright.sync_api import sync_playwright
WEB = pathlib.Path(__file__).resolve().parent.parent / "web"
SCR = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="web_smoke_"))
SCR.mkdir(parents=True, exist_ok=True)
(SCR / "site" / "evil").mkdir(parents=True, exist_ok=True)
link = SCR / "site" / "layout_dev_project"
if not link.exists():
    link.symlink_to(WEB)
(SCR / "site" / "evil" / "frame.html").write_text('<!doctype html><iframe id="f" src="/layout_dev_project/" width="400" height="400"></iframe>')
V = json.loads((WEB/"tests/vectors.json").read_text())
KEYS = V["keys"]
X2C = {"BKSL":"Backslash","TLDE":"Backquote","AD11":"BracketLeft","AD12":"BracketRight","AC10":"Semicolon","AC11":"Quote","AB08":"Comma","AB09":"Period","AB10":"Slash"}
for i,c in enumerate("QWERTYUIOP"): X2C[f"AD{i+1:02d}"]=f"Key{c}"
for i,c in enumerate("ASDFGHJKL"): X2C[f"AC{i+1:02d}"]=f"Key{c}"
for i,c in enumerate("ZXCVBNM"): X2C[f"AB{i+1:02d}"]=f"Key{c}"
QUOTES = json.loads((WEB/"data/quotes.json").read_text())
# версія — з core/about.py (єдине джерело), панель ⓘ має показати саме її
VERSION = re.search(r'^VERSION = "([^"]+)"', (WEB.parent/"core/about.py").read_text(encoding="utf-8"), re.M)[1]
# дошка під час друку не зсувається: позиція й розмір #board у координатах документа
BOX_JS = """()=>{const r=document.getElementById('board').getBoundingClientRect();
  return [r.top+scrollY, r.left+scrollX, r.height, r.width]}"""
PARTS_JS = """()=>['banner','levelRow','lookRow','classicRow','text','source','stage','letters','lvlText']
  .map(id=>{const e=document.getElementById(id);return id+'='+(e?Math.round(e.getBoundingClientRect().height*10)/10+'x'+Math.round(e.getBoundingClientRect().width):'-')})
  .concat(['metrics='+document.querySelector('.metrics').getBoundingClientRect().height]).join(' ')"""
CUR_JS = """()=>{const c=document.querySelector('#text .cur');if(!c)return true;
  const r=c.getBoundingClientRect(),b=document.getElementById('text').getBoundingClientRect();
  return r.top>=b.top-1&&r.bottom<=b.bottom+1}"""
def board_still(b, cdump, w, h, tag):
    """Друк кількох рядків (з помилками й без, перехід рядка, рівень, «Класика» з довгою й короткою
    цитатою, Corne): після кожного символу #board має стояти на місці (top/left/height/width)."""
    ctx = b.new_context(viewport={"width":w,"height":h}, device_scale_factor=2, has_touch=w<500)
    pg = ctx.new_page()
    pg.goto(BASE); pg.wait_for_selector("#text span")
    pg.click("#settingsBtn"); pg.check('input[name="input"][value="asis"]'); pg.click("#closeSettings")
    pg.click('[data-mode="words"]'); pg.wait_for_timeout(100)
    moved = []; unseen = []
    state = {"base": None, "where": ""}
    def look(what):
        box = pg.evaluate(BOX_JS)
        if not pg.evaluate(CUR_JS) and len(unseen) < 3: unseen.append(f"{state['where']} {what}")
        if state["base"] is None:
            state["base"], state["parts"] = box, pg.evaluate(PARTS_JS)
        elif any(abs(a-c) > 0.01 for a, c in zip(box, state["base"])) and len(moved) < 3:
            moved.append(f"{state['where']} {what}: {[round(x,1) for x in state['base']]} -> {[round(x,1) for x in box]}"
                         f"\n        before: {state['parts']}\n        after:  {pg.evaluate(PARTS_JS)}")
    def rebase(where):
        state["base"] = None; state["where"] = where; look("start")
    def type_line(errors=0, per_char=True):
        pg.focus("#sink")
        t = "".join(pg.eval_on_selector_all("#text span", "els=>els.map(e=>e.textContent)"))
        bad = set(range(3, len(t), max(1, len(t)//(errors+1)))) if errors else set()
        i = 0
        while i < len(t):
            if i in bad:
                pg.keyboard.insert_text("q"); look(f"error at {i}"); bad.discard(i)
            step = 1 if per_char else 7
            pg.keyboard.insert_text(t[i:i+step]); i += step
            look(f"char {i}/{len(t)}")
        pg.wait_for_timeout(450); look("next line")
        pg.wait_for_timeout(600); look("idle")
        return t
    rebase(f"{tag} words")
    type_line()
    type_line(errors=3)
    type_line(errors=1, per_char=False)
    pg.click("#lvlUp"); look("level up"); pg.click("#lvlUp"); look("level up 2")
    type_line(errors=2, per_char=False)
    # 50 слів у рядку: довгий текст, дошка теж не рухається (зміна кількості — дія користувача, не друк)
    for _ in range(4): pg.click("#wordsBtn")
    pg.wait_for_timeout(100)
    rebase(f"{tag} 50 words")
    type_line(errors=2, per_char=False)
    type_line(per_char=False)
    pg.click("#wordsBtn"); pg.wait_for_timeout(100)
    # «Чергування» і «Перекати»: рівні діють, «10 сл.» сховано, дошка не рухається
    for mode in ("alternation", "rolls"):
        pg.click(f'[data-mode="{mode}"]'); pg.wait_for_timeout(100)
        check(pg.is_visible("#levelRow") and pg.is_hidden("#wordsBtn") and pg.is_hidden("#lookRow"),
              f"{tag} {mode}: level row, no word-count button, no caps/punct")
        if mode == "rolls":
            check(pg.inner_text("#source").startswith("Перекати:"), f"{tag} rolls: pairs shown ({pg.inner_text('#source')})")
        rebase(f"{tag} {mode}")
        type_line(); type_line(errors=2, per_char=False)
        pg.click("#lvlUp"); look("level up")
        type_line(errors=1, per_char=False)
        pg.click("#lvlDown"); look("level down")
    # «Класика»: найдовша й найкоротша цитата через пошук (список результатів — дія користувача, не друк)
    pg.click('[data-mode="classic"]'); pg.wait_for_timeout(100)
    rebase(f"{tag} classic")
    by_len = sorted(QUOTES, key=lambda q: len(q["text"]))
    for q in (by_len[-1], by_len[0], by_len[-2], by_len[1]):
        query = " ".join(q["text"].split()[:4])
        pg.fill("#search", query); pg.wait_for_timeout(50)
        pg.locator("#results button").first.click(); pg.wait_for_timeout(50)
        look(f"picked {len(q['text'])}-char quote")
        type_line(errors=1, per_char=len(q["text"]) < 100)
    # поворот телефона / зміна вікна посеред довгої цитати: курсор знову в рамці
    q = by_len[-1]
    pg.fill("#search", " ".join(q["text"].split()[:4])); pg.locator("#results button").first.click()
    pg.focus("#sink")
    t = "".join(pg.eval_on_selector_all("#text span", "els=>els.map(e=>e.textContent)"))
    for i in range(0, len(t)-3, 7): pg.keyboard.insert_text(t[i:min(i+7, len(t)-3)])
    for vw, vh in ((h, w), (w, h)):
        pg.set_viewport_size({"width": vw, "height": vh}); pg.wait_for_timeout(300)
        check(pg.evaluate(CUR_JS), f"{tag}: cursor visible after resize to {vw}x{vh}")
    # Corne
    pg.goto(BASE+"#L="+cdump); pg.wait_for_selector("#board .corne"); pg.wait_for_timeout(200)
    pg.click('[data-mode="words"]'); pg.wait_for_timeout(100)
    rebase(f"{tag} corne words")
    type_line(); type_line(errors=2, per_char=False)
    pg.click('[data-mode="classic"]'); pg.wait_for_timeout(100)
    rebase(f"{tag} corne classic")
    type_line(errors=1, per_char=False); type_line(per_char=False)
    sw = pg.evaluate("document.documentElement.scrollWidth")
    check(sw <= w, f"{tag}: no horizontal scroll ({sw})")
    pg.screenshot(path=str(SCR/f"{tag}_still_corne.png"), full_page=True)
    ctx.close()
    check(not unseen, f"{tag}: cursor stays visible in the text box {unseen}")
    check(not moved, f"{tag}: board stays put while typing" + "".join("\n      " + m for m in moved))
PORT=8765
srv = subprocess.Popen([sys.executable,"-m","http.server",str(PORT),"-d",str(SCR/"site"),"-b","127.0.0.1"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
time.sleep(0.8)
BASE=f"http://127.0.0.1:{PORT}/layout_dev_project/"
fails=[]
def check(cond,msg):
    print(("ok   " if cond else "FAIL ")+msg)
    if not cond: fails.append(msg)
# Відомі телефони (CSS px, портрет): усе влазить по ширині, рівень/слова/розмір — в один ряд,
# шапка й режими в межах екрана, панель графіків без горизонтальної прокрутки; і ландшафт iPhone 11.
# Звичайна і Corne.
DEVICES = [("iPhone SE 1", 320, 568), ("Galaxy S", 360, 780), ("iPhone SE 2-3", 375, 667),
           ("iPhone mini-X-11 Pro", 375, 812), ("iPhone 12-14", 390, 844), ("iPhone 15-16", 393, 852),
           ("iPhone 16 Pro", 402, 874), ("Pixel", 412, 915), ("iPhone 11-XR", 414, 896),
           ("iPhone Plus-Pro Max", 428, 926), ("iPhone 15-16 Plus", 430, 932), ("iPhone 16 Pro Max", 440, 956)]
def devices_fit(b, cdump):
    for name, w, h in DEVICES + [("iPhone 11 landscape", 896, 414)]:
        for kind, url in (("ansi", BASE), ("corne", BASE + "#L=" + cdump)):
            ctx = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2, has_touch=True)
            pg = ctx.new_page()
            pg.goto(url); pg.wait_for_selector("#text span"); pg.wait_for_timeout(150)
            pg.click('[data-mode="words"]'); pg.wait_for_timeout(100)
            tag = f"{name} {w}x{h} {kind}"
            sw = pg.evaluate("document.documentElement.scrollWidth")
            check(sw <= w, f"fits width: {tag} (scrollWidth {sw})")
            if w < h:
                lr = [pg.eval_on_selector(f"#{i}", "e=>Math.round(e.getBoundingClientRect().top)")
                      for i in ("lvlDown", "wordsBtn", "sizeDown")]
                check(len(set(lr)) == 1, f"level/words/size one row: {tag} ({lr})")
            right = pg.eval_on_selector_all("header button, nav.modes > button",
                                            "els=>Math.max(...els.filter(e=>e.offsetParent).map(e=>e.getBoundingClientRect().right))")
            check(right <= w + 0.5, f"header and modes inside screen: {tag} ({right:.0f})")
            rows = pg.eval_on_selector_all("nav.modes > button", "els=>els.map(e=>[e.dataset.mode||'more',"
                                            "Math.round(e.getBoundingClientRect().top),e.scrollWidth<=e.clientWidth+1])")
            tops = {m: t for m, t, _ in rows}
            check(tops["words"] == tops["classic"] == tops["own"] < tops["alternation"] == tops["rolls"] == tops["more"]
                  and all(fit for _, _, fit in rows), f"modes in two rows, labels not clipped: {tag} ({rows})")
            mids = pg.eval_on_selector_all("header.bar > *", "els=>els.map(e=>{const r=e.getBoundingClientRect();return (r.top+r.bottom)/2})")
            check(max(mids) - min(mids) <= 2 and pg.evaluate("document.querySelector('header.bar h1').scrollWidth <= "
                                                      "document.querySelector('header.bar h1').clientWidth + 1"),
                  f"header one row, title not clipped: {tag} ({[round(m) for m in mids]})")
            pg.click("#moreBtn"); pg.check('input[name="fade"][value="all"]')
            box = pg.eval_on_selector("#moreMenu", "e=>{const r=e.getBoundingClientRect();return [r.left,r.right,r.bottom,e.scrollWidth-e.clientWidth]}")
            check(box[0] >= 0 and box[1] <= w and box[2] <= h and box[3] <= 1, f"more menu inside screen: {tag} ({box})")
            if name.startswith("iPhone 11") and kind == "ansi":
                pg.screenshot(path=str(SCR / f"more_{name.replace(' ', '_')}.png"))
            pg.check('input[name="fade"][value="off"]'); pg.click("#moreBtn")
            pg.click("#chartsBtn"); pg.wait_for_timeout(150)
            sw = pg.evaluate("document.documentElement.scrollWidth")
            check(sw <= w, f"charts fit width: {tag} (scrollWidth {sw})")
            pg.click("#aboutBtn"); pg.wait_for_timeout(150)
            sw = pg.evaluate("document.documentElement.scrollWidth")
            check(pg.is_visible("#about") and pg.is_hidden("#charts") and sw <= w,
                  f"about opens, closes charts, fits width: {tag} (scrollWidth {sw})")
            if kind == "ansi" and (w == 320 or name.startswith("iPhone 11")):
                pg.screenshot(path=str(SCR / f"about_{name.replace(' ', '_')}.png"), full_page=True)
            if name.startswith("iPhone 11") and kind == "ansi":
                pg.screenshot(path=str(SCR / f"{name.replace(' ', '_')}.png"), full_page=True)
            ctx.close()
def code_for(ch, payload):
    km = V["keymap"]
    for k,lv in km.items():
        if k in X2C and ch in lv[:2]:
            return X2C[k], lv.index(ch)==1
    return None, False
try:
  with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    ctx = b.new_context(viewport={"width":390,"height":844}, device_scale_factor=2, has_touch=True)
    page = ctx.new_page()
    logs=[]; reqs=[]
    page.on("console", lambda m: logs.append(f"{m.type}: {m.text}"))
    page.on("pageerror", lambda e: logs.append(f"pageerror: {e}"))
    page.on("request", lambda r: reqs.append(r.url))
    page.goto(BASE); page.wait_for_selector("#text span")
    page.wait_for_timeout(800)
    check(not [l for l in logs if "error" in l.lower() or "violat" in l.lower()], f"no console errors/CSP: {logs}")
    check(all(u.startswith(f"http://127.0.0.1:{PORT}/") for u in reqs), f"only same-origin requests ({len(reqs)})")
    check(page.text_content("#layoutName")=="Звичайна A", "default layout name")
    page.screenshot(path=str(SCR/"phone_words.png"), full_page=True)
    # ще не відкриті літери на дошці затінені: разом з рівнем відкриваються, у «Класиці» — повна дошка
    shade = """()=>{const open=[...document.querySelectorAll('#letters span:not(.closed)')].map(e=>e.textContent);
      const keys=[...document.querySelectorAll('#board .key')].filter(k=>k.querySelector('span'));
      const dim=keys.filter(k=>getComputedStyle(k).opacity<1);
      return {dim:dim.length, wrong:keys.filter(k=>dim.includes(k)===open.includes(k.querySelector('span').textContent)).length}}"""
    d0 = page.evaluate(shade)
    page.click("#lvlUp"); d1 = page.evaluate(shade)
    check(d0["wrong"]==0 and d1["wrong"]==0 and d0["dim"]>d1["dim"]>0, f"closed letters are dimmed on the board: {d0} -> {d1}")
    page.click('[data-mode="classic"]'); dc = page.evaluate(shade)["dim"]
    page.click('[data-mode="words"]'); page.click("#lvlDown")
    check(dc==0 and page.evaluate(shade)==d0, "classic: full board; back in words: dimmed again")
    # «Ще ▾»: «Літери» (вибір, рядок, рамка на дошці) і «Затінення» (рівень, підсвітка, помилка, перезавантаження)
    page.click("#moreBtn")
    check(page.is_disabled("#drillStart"), "more menu: nothing chosen, no start")
    for ch in "жф": page.click(f'#drillList button:text-is("{ch}")')
    page.click("#drillStart")
    grams = "".join(page.eval_on_selector_all("#text span", "els=>els.map(e=>e.textContent)")).split(" ")
    check(page.is_hidden("#moreMenu") and all(len(g) in (2, 3) and sum(c in "жф" for c in g) == 1 for g in grams),
          f"letters: each group has one chosen letter ({grams[:6]})")
    check(page.text_content("#drillBtn") == "Літери: ж ф" and page.text_content("#moreText") == "Літери"
          and page.is_hidden("#levelRow") and page.is_hidden("#caps"), "letters: own row, no level, no caps")
    check(page.eval_on_selector_all("#board .drill", "e=>e.length") == 2, "letters: chosen keys framed")
    page.click("#drillBtn"); page.check('input[name="fade"][value="all"]')
    for _ in range(4): page.click("#fadeMore")
    check(page.text_content("#fadeLevel") == "4 з 4" and page.is_disabled("#fadeMore"), "fading: manual level up to 4")
    page.keyboard.press("Escape")
    vis = "()=>[...document.querySelectorAll('#board .key span')].filter(e=>getComputedStyle(e).opacity!=='0').length"
    check(page.is_hidden("#moreMenu") and page.evaluate(vis) == 0 and page.query_selector("#board .next") is None,
          "fading 4: empty keys, next key not revealed")
    page.keyboard.press("KeyZ" if code_for(grams[0][0], None)[0] != "KeyZ" else "KeyX")
    check(page.evaluate(vis) == 1 and page.text_content("#board .next span") == grams[0][0], "fading: mistake reveals the needed key")
    page.keyboard.press(code_for(grams[0][0], None)[0])
    check(page.evaluate(vis) == 0, "fading: hidden again after the right key")
    page.screenshot(path=str(SCR/"phone_fading.png"))
    page.reload(); page.wait_for_selector("#text span"); page.wait_for_timeout(200)
    check(page.evaluate(vis) == 0 and page.text_content("#drillBtn") == "Літери: ж ф", "letters and fading persist")
    page.click("#moreBtn")
    for lvl in (3, 2, 1, 0):
        page.click("#fadeLess")
        page.screenshot(path=str(SCR/f"fade_{lvl}.png"))
    page.check('input[name="fade"][value="letters"]')
    check(page.is_hidden("#fadeLevelBox") and page.is_visible("#fadeWpmBox"), "fading by letters: threshold, no level")
    page.check('input[name="fade"][value="off"]')
    page.mouse.click(195, 830); page.wait_for_timeout(50)
    check(page.is_hidden("#moreMenu"), "tap outside closes the menu")
    page.click('[data-mode="words"]')
    check(page.evaluate(shade) == d0, "fading off: closed letters dimmed as before")
    # друк перекладачем: правильно весь рядок
    page.click("#stage")
    text = "".join(page.eval_on_selector_all("#text span", "els=>els.map(e=>e.textContent)"))
    for ch in text:
        if ch==" ": page.keyboard.press("Space", delay=25); continue
        code, sh = code_for(ch, None)
        page.keyboard.press(("Shift+" if sh else "")+code, delay=25)
    page.wait_for_timeout(100)
    check(page.text_content("#err")=="0", f"typed line with 0 errors ({text[:30]}…)")
    check(int(page.text_content("#cpm"))>0, "cpm > 0")
    page.wait_for_timeout(500)
    check(page.is_visible("#lastNote") and int(page.text_content("#cpm"))>0 and page.text_content("#acc")=="100%",
          f"new line shows last result ({page.text_content('#cpm')} / {page.text_content('#acc')})")
    # графіки: після дописаного рядка обидва SVG мають точки; Esc закриває панель
    page.click("#chartsBtn"); page.wait_for_timeout(150)
    npl = page.eval_on_selector_all("#chartLast circle.pt", "e=>e.length")
    npr = page.eval_on_selector_all("#chartRuns circle.pt", "e=>e.length")
    check(page.is_visible("#charts") and npl >= 2 and npr == 1, f"charts: last run {npl} points, all runs {npr} point")
    check("Прогонів: 1" in page.text_content("#runsCaption"), f"charts caption: {page.text_content('#runsCaption')!r}")
    check(page.evaluate("document.documentElement.scrollWidth") <= 390, "charts fit phone width")
    page.screenshot(path=str(SCR/"phone_charts.png"), full_page=True)
    page.keyboard.press("Escape"); page.wait_for_timeout(100)
    check(page.is_hidden("#charts"), "Esc closes charts")
    # «Про тренажер» (ⓘ): версія з core/about.py, ліцензія, посилання; одна панель за раз; Esc закриває
    page.click("#settingsBtn"); page.click("#aboutBtn"); page.wait_for_timeout(150)
    check(page.is_visible("#about") and page.is_hidden("#settings") and page.get_attribute("#aboutBtn", "aria-expanded") == "true",
          "about opens and closes settings")
    check(page.text_content("#aboutVersion") == f"Версія {VERSION}", f"about version: {page.text_content('#aboutVersion')!r}")
    txt = page.text_content("#about")
    check("PolyForm Noncommercial 1.0.0" in txt and "Copyright 2026 Pavlo Diedik <paultzade@gmail.com>" in txt and "Офіційні версії" in txt and "Перевірка клавіатури" in txt,
          "about: license, required notice, keytest link")
    check(page.eval_on_selector_all("#about a[target=_blank]", "e=>e.length") == 7, "about: notice + 4 docs + official builds + repo links")
    check(page.evaluate("document.documentElement.scrollWidth") <= 390, "about fits phone width")
    check(page.eval_on_selector_all("#settings .about", "e=>e.length") == 0, "about text moved out of settings")
    page.screenshot(path=str(SCR/"phone_about.png"), full_page=True)
    page.click("#chartsBtn"); page.wait_for_timeout(100)
    check(page.is_hidden("#about") and page.get_attribute("#aboutBtn", "aria-expanded") == "false", "charts close about")
    page.click("#aboutBtn"); page.wait_for_timeout(100)
    check(page.is_hidden("#charts") and page.get_attribute("#chartsBtn", "aria-expanded") == "false", "about closes charts")
    page.keyboard.press("Escape"); page.wait_for_timeout(100)
    check(page.is_hidden("#about") and page.get_attribute("#aboutBtn", "aria-expanded") == "false", "Esc closes about")
    page.click("#stage")
    page.keyboard.press("Space")
    check(page.text_content("#err")=="0", "one trailing space after a line is forgiven")
    page.keyboard.press("Space")
    check(page.text_content("#err")=="1" and not page.is_visible("#lastNote"), "second space is an error")
    page.click("#restart")
    text2 = "".join(page.eval_on_selector_all("#text span", "els=>els.map(e=>e.textContent)"))
    check(text2!=text, "new line after finishing")
    page.click("#stage")
    page.keyboard.press("KeyZ" if code_for(text2[0],None)[0]!="KeyZ" else "KeyX")
    check(page.text_content("#err")=="1", f"wrong key = error (err={page.text_content('#err')}, first={text2[:5]!r}, focused={page.evaluate('document.activeElement.id')})")
    stats = page.evaluate("Object.keys(localStorage)")
    check(any("stats." in k for k in stats), f"stats saved {stats}")
    # класика
    page.click('[data-mode="classic"]')
    check(len(page.text_content("#source"))>3, "classic shows source")
    page.check("#punct"); page.check("#caps")
    page.screenshot(path=str(SCR/"phone_classic.png"), full_page=True)
    # тестова розкладка з посилання
    good = V["good"][1]
    swapped = dict(V["good"][0]["payload"]); swapped["n"]="Тест свап"; b2=list(swapped["b"]); b2[0],b2[1]=b2[1],b2[0]; swapped["b"]=b2
    raw=json.dumps(swapped,ensure_ascii=False,separators=(",",":")).encode()
    code=base64.urlsafe_b64encode(raw).decode().rstrip("=")
    page.goto(BASE+"#L="+code); page.wait_for_timeout(500)
    check(page.is_visible("#banner") and "Тест свап" in page.text_content("#bannerText"), "test layout banner")
    keys = page.eval_on_selector_all("#board .key span", "els=>els.map(e=>e.textContent)")
    check(keys[1]==b2[0], f"board shows swapped layout {keys[:4]}")
    page.screenshot(path=str(SCR/"phone_test_layout.png"), full_page=True)
    page.click("#backDefault"); page.wait_for_timeout(200)
    check(not page.is_visible("#banner") and "#L=" not in page.url, "back to own layout clears hash")
    # шкідливе посилання
    bad = [x for x in V["bad"] if x["why"]=="script у назві"][0]["code"]
    page.goto(BASE+"#L="+bad); page.wait_for_timeout(400)
    check(page.is_visible("#msg") and "не підійшло" in page.text_content("#msg"), "bad link -> message")
    check(page.text_content("#layoutName")=="Звичайна A" and not page.is_visible("#banner"), "bad link -> default layout")
    # свої скрипти: js/skin-boot.js (скін до першого малювання) і js/main.js — і більше нічого
    check(page.evaluate("[...document.scripts].map(s=>s.getAttribute('src'))")==["./js/skin-boot.js","./js/main.js"], "no injected scripts")
    # вставити код
    page.click("#settingsBtn"); page.fill("#pasteCode", BASE+"#L="+code); page.click("#applyCode"); page.wait_for_timeout(200)
    check(page.text_content("#layoutName")=="Тест свап", "pasted code applied")
    page.reload(); page.wait_for_timeout(500)
    check(page.text_content("#layoutName")=="Тест свап", "pasted layout persists")
    page.click("#settingsBtn"); page.click("#resetLayout"); page.wait_for_timeout(200)
    check(page.text_content("#layoutName")=="Звичайна A", "reset to default")
    page.screenshot(path=str(SCR/"phone_settings.png"), full_page=True)
    # офлайн
    page.goto(BASE); page.wait_for_function("navigator.serviceWorker && navigator.serviceWorker.controller !== null || new Promise(r=>navigator.serviceWorker.ready.then(()=>setTimeout(()=>r(true),300)))")
    page.reload(); page.wait_for_timeout(600)
    ctrl = page.evaluate("!!navigator.serviceWorker.controller")
    ctx.set_offline(True)
    page.reload(); page.wait_for_selector("#text span", timeout=5000)
    check(ctrl and page.text_content("#layoutName")=="Звичайна A", "works offline after first visit")
    ctx.set_offline(False)
    # рамка
    # «Як є»: екранна клавіатура (insertText)
    page.goto(BASE); page.wait_for_selector("#text span")
    page.click("#settingsBtn"); page.check('input[name="input"][value="asis"]'); page.click("#closeSettings")
    page.click('[data-mode="words"]')
    t3 = "".join(page.eval_on_selector_all("#text span", "els=>els.map(e=>e.textContent)"))
    page.focus("#sink"); page.keyboard.insert_text(t3[:3])
    pos = page.eval_on_selector_all("#text span.ok", "e=>e.length")
    check(pos==3 and page.text_content("#err")=="0", f"asis via insertText advances (ok={pos}, err={page.text_content('#err')})")
    page.keyboard.insert_text("q")
    check(page.text_content("#err")=="1", "asis: latin = error")
    check(page.input_value("#sink")=="", "sink stays empty")
    page.click("#settingsBtn"); page.check('input[name="input"][value="translate"]'); page.click("#closeSettings")
    check(page.is_checked("#autoLevel"), "auto level checked by default")
    # «10 сл.»: одна кнопка по колу 10 → 20 → … → 50 → 10, рядок — рівно стільки слів, запам'ятовується
    seen = []
    for _ in range(6):
        words = len("".join(page.eval_on_selector_all("#text span", "els=>els.map(e=>e.textContent)")).split(" "))
        seen.append((page.text_content("#wordsBtn"), words))
        page.click("#wordsBtn"); page.wait_for_timeout(50)
    check([x[0] for x in seen] == ["10 сл.", "20 сл.", "30 сл.", "40 сл.", "50 сл.", "10 сл."]
          and all(int(t.split()[0]) == n for t, n in seen), f"words button cycles: {seen}")
    lr = [page.eval_on_selector(f"#{i}", "e=>Math.round(e.getBoundingClientRect().top)") for i in ("lvlDown", "wordsBtn", "sizeDown")]
    check(len(set(lr)) == 1, f"level, words and size fit one row at 390 px ({lr})")
    page.reload(); page.wait_for_selector("#text span")
    check(page.text_content("#wordsBtn") == "20 сл.", "words count persists")
    page.click("#wordsBtn"); page.click("#wordsBtn"); page.click("#wordsBtn"); page.click("#wordsBtn")
    # рамка
    page.goto(f"http://127.0.0.1:{PORT}/evil/frame.html"); page.wait_for_timeout(800)
    inner = page.frame_locator("#f").locator("body").inner_text()
    check(inner.strip()=="", f"site refuses to run in a frame ({inner[:30]!r})")
    # статистика з комп'ютера в посиланні: банер «Взяти статистику», без подвоєння
    sg = V["stats_good"][0]
    page.goto(BASE+"#L="+V["good"][0]["code"]+"&S="+sg["code"]); page.wait_for_timeout(400)
    check(page.is_visible("#statsOffer") and "Комп'ютер" in page.text_content("#statsOfferText"), "stats offer in banner")
    page.click("#takeStats"); page.wait_for_timeout(200)
    page.click("#takeStats") if page.is_visible("#takeStats") else None
    page.click("#settingsBtn")
    check("Комп'ютер (141 натискань)" in page.text_content("#sources"), f"imported stats shown once: {page.text_content('#sources')!r}")
    page.fill("#pasteCode", sg["code"]); page.click("#applyCode"); page.wait_for_timeout(200)
    check("Комп'ютер (141 натискань)" in page.text_content("#sources"), "pasting the same stats again replaces, not doubles")
    page.click("#copyStats"); page.wait_for_timeout(200)
    out = page.input_value("#codeOut")
    check(len(out) > 20 and out != sg["code"], "copy stats gives own code")
    bad = [x for x in V["stats_bad"] if x["why"]=="script у назві"][0]["code"]
    page.goto(BASE+"#S="+bad); page.wait_for_timeout(400)
    check("пошкоджена" in page.text_content("#msg") and not page.is_visible("#statsOffer"), "bad stats link -> message, no offer")
    # Corne ("k":"corne_42"): дві половини, типово «Як є», «Перекладач» — з розкладки на клавіатурі, вибір вводу для звичайної не затирається
    cb = list("хвс'шємрнтгбдплчфуокжьиаеізяцю,їйщ")
    cids = list(range(32)) + [38, 39]
    corne = {"v":1,"n":"Спліт тест","k":"corne_42","b":cb,"g":{"г":"ґ"}}
    ccode = base64.urlsafe_b64encode(json.dumps(corne,ensure_ascii=False,separators=(",",":")).encode()).decode().rstrip("=")
    page.goto(BASE); page.wait_for_selector("#text span")
    page.goto(BASE+"#L="+ccode); page.wait_for_timeout(500)
    check("Спліт тест" in page.text_content("#bannerText"), "corne link -> test banner")
    check(page.eval_on_selector_all("#board .corne .key", "e=>e.length")==40, "corne board: 34 + 6 thumb keys")
    check(page.text_content('#board [data-key="P39"] span')=="щ" and page.text_content('#board [data-key="P5"] span')=="є", "corne board: outer keys")
    check(page.is_visible('#board [data-key="SPACE"]'), "corne board: space on thumb")
    sw = page.evaluate("document.documentElement.scrollWidth")
    check(sw<=390, f"corne board fits phone width ({sw})")
    page.click("#settingsBtn")
    check(page.is_checked('input[name="input"][value="asis"]') and not page.is_disabled('input[name="input"][value="translate"]')
          and not page.is_visible("#keyboardBox"), "corne: «as is» by default, translator available")
    page.screenshot(path=str(SCR/"phone_corne_settings.png"), full_page=True)
    page.click("#closeSettings"); page.click('[data-mode="words"]')
    t4 = "".join(page.eval_on_selector_all("#text span", "els=>els.map(e=>e.textContent)"))
    nxt = page.get_attribute("#board .next", "data-key")
    want = "SPACE" if t4[0]==" " else f"P{cids[cb.index(t4[0])]}"
    check(nxt == want, f"corne: next key highlighted ({nxt} for {t4[0]!r})")
    page.focus("#sink"); page.keyboard.type(t4[:4], delay=25)
    check(page.eval_on_selector_all("#text span.ok", "e=>e.length")==4 and page.text_content("#err")=="0",
          f"corne: keyboard sends letters as is ({t4[:4]!r}, err={page.text_content('#err')})")
    page.screenshot(path=str(SCR/"phone_corne.png"), full_page=True)
    # «Перекладач» на Corne: клавіатура шле літеру своєї розкладки, рядок рухається за новою
    page.click("#settingsBtn"); page.check('input[name="input"][value="translate"]')
    rows = page.input_value("#keyboardRows")
    check(rows == "шбудї юглях\nжснокт иіравщ\nф,пьчц єзмей'", f"corne: keyboard layout shown ({rows!r})")
    page.fill("#keyboardRows", "абв"); page.click("#keyboardSave")
    check("34" in page.text_content("#msg"), "corne: bad keyboard layout refused")
    page.fill("#keyboardRows", " Шбудї      юглях\nжснокт    иіравщ\nФ,пьчц      єзмейʼ"); page.click("#keyboardSave")
    check("збережено" in page.text_content("#msg") and page.input_value("#keyboardRows") == rows, "corne: keyboard layout saved")
    page.screenshot(path=str(SCR/"phone_corne_translate.png"), full_page=True)
    page.click("#closeSettings"); page.click("#next")
    order = [0,1,2,3,4,16,17,18,19,20, 5,6,7,8,9,10,21,22,23,24,25,31, 38,11,12,13,14,15,26,27,28,29,30,39]
    installed = dict(zip(order, "".join(rows.split())))
    t5 = "".join(page.eval_on_selector_all("#text span", "els=>els.map(e=>e.textContent)"))[:6]
    sent = "".join(" " if c==" " else installed[cids[cb.index(c)]] for c in t5)
    page.focus("#sink"); page.keyboard.type(sent[:3], delay=25); page.keyboard.insert_text(sent[3:])
    check(page.eval_on_selector_all("#text span.ok", "e=>e.length")==6 and page.text_content("#err")=="0",
          f"corne: translated {sent!r} -> {t5!r} (err={page.text_content('#err')})")
    page.click("#backDefault"); page.wait_for_timeout(200); page.click("#settingsBtn")
    check(page.is_checked('input[name="input"][value="translate"]') and not page.is_disabled('input[name="input"][value="translate"]')
          and not page.is_visible("#keyboardBox"), "back to ANSI: saved input choice kept")
    page.click("#closeSettings")
    # keytest
    page.goto(BASE+"keytest.html"); page.click("#field"); page.keyboard.press("KeyQ")
    check(page.eval_on_selector("#log tbody", "t=>t.rows.length")>=2, "keytest logs events")
    check(not [l for l in logs if "pageerror" in l or "violat" in l.lower()], f"no errors overall: {logs}")
    devices_fit(b, ccode)
    board_still(b, ccode, 390, 844, "phone")
    board_still(b, ccode, 1280, 900, "desktop")
    # десктоп-вигляд
    d = b.new_page(viewport={"width":1280,"height":900}); d.goto(BASE); d.wait_for_selector("#text span"); d.wait_for_timeout(300)
    d.screenshot(path=str(SCR/"desktop.png"), full_page=True)
    b.close()
finally:
    srv.terminate()
print("FAILS:", len(fails), "| screenshots:", SCR)
sys.exit(1 if fails else 0)
