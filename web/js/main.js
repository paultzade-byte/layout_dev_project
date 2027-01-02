// Веб-тренажер: старт, режими, ввід, імпорт розкладки з посилання (#L=код).
// Правило безпеки: дані з URL, сховища і вставленого тексту — лише через textContent,
// без innerHTML / eval / inline-обробників (CSP і Trusted Types це й так забороняють).

import {
  parseHash, parsePasted, decode, decodeStats, encode, encodeStats, statsPayload, statsRecords, keymap, layoutId, KEYS,
  isCorne, isIso, CORNE_GRID, CORNE_THUMBS, CORNE_SPACE, fingerOf,
} from "./codec.js";
import { Translator, asIs, fit, readKey } from "./input.js";
import { CorneTranslator, DEFAULT_ROWS, keyboardRows, parseKeyboard } from "./corne.js";
import * as store from "./storage.js";
import {
  WordSource, Session, makeOrder, levelCount, lettersAt, keyShade, weakLetters, shouldLevelUp,
  mergeStats, cleanStats, pickQuote, LINE_CHARS, WEAK_TOP, WORD_COUNTS, DEFAULT_WORDS, nextWordCount,
  speedCurve, cleanHistory, historyRecord, nextRunIndex, lastRunCaption, allRunsCaption, HISTORY_MAX,
  wordCount, runSpeed, runCurve, UNITS,
  keyFingers, rollTargets, seeded, DRILL_CHARS, MIN_SAMPLES,
} from "./trainer.js";
import {
  FADE_MODES, FADE_STEPS, FADE_SPEEDS, FADE_WPM, BOARD_LINES, BOARD_ACCURACY,
  fadePlaces, fadeOrder, learn, letterStep, advance, boardStepUp, cleanFading,
} from "./fading.js";
import { drawChart } from "./charts.js";
import { quoteText, quoteWords, textChunks, samePlace, searchQuotes, quoteSource } from "./text.js";
import { startLayout, ownHash } from "./start.js";
import { fillAbout } from "./about.js";
import { SKINS, SKINS_ENABLED, cleanSkinSettings, applySkin } from "./skins.js";

const $ = (id) => document.getElementById(id);
const MODES = ["words", "alternation", "rolls", "letters", "classic", "own"];
// згенеровані рядки з рівнями (відкриті літери); «Великі» / «Розділові» не діють
const LEVELED = ["words", "alternation", "rolls"];
const isLeveled = (m) => LEVELED.includes(m);
const isGenerated = (m) => isLeveled(m) || m === "letters";   // «Літери» — теж згенеровані, але без рівнів
const INPUTS = ["translate", "asis"];
const SIZES = [18, 20, 22, 24, 27, 30, 34, 38];
const MAX_OWN = 150_000;      // символів свого тексту, що зберігаємо
const HISTORY = 200;

const S = {
  data: null,             // {default, corne, quotes, corpus}
  ask: false,             // PWA без розкладки: спитати «Звичайна чи Corne?»
  payload: null,          // активна розкладка
  source: "default",      // default | saved | test
  code: "",               // код активної розкладки
  order: null,
  fingers: new Map(),
  translator: null,
  keyboard: null,         // Corne: розкладка, що зараз на клавіатурі (з неї перекладаємо)
  levels: null,           // keymap
  stats: {},
  session: null,
  levelLines: [],
  history: [], hIdx: -1,  // «Класика»
  chunks: [], cIdx: 0,    // «Свій текст»
  quote: null,
  ws: null,
  timer: null,
  imported: {},           // статистика з інших пристроїв: {пристрій: {n, s}}
  offer: null,            // статистика з посилання (#S=), чекає на «Взяти статистику»
  lastLine: null,         // [зн/хв, точність, помилки, сл/хв] останнього завершеного рядка
  justDone: false,        // рядок щойно завершено: один пробіл «за інерцією» — не помилка
  runs: [],               // історія дописаних рядків цієї розкладки (графік «Усі прогони»)
  drillDraft: new Set(),  // «Ще ▾»: позначені літери, поки не натиснуто «Тренувати»
  fade: cleanFading(null),   // «Затінення»: {level, letters} цієї розкладки
  fadePlaces: new Map(), fadeOrder: [],
  fadeLines: [],          // рядки на поточному рівні затінення
  settings: {},
};

// ---------------------------------------------------------------- налаштування
function loadSettings() {
  const s = store.load("settings", {}) || {};
  S.settings = {
    mode: store.oneOf(s.mode, MODES, "words"),
    input: store.oneOf(s.input, INPUTS, "translate"),
    inputCorne: store.oneOf(s.inputCorne, INPUTS, "asis"),   // Corne — окремий вибір
    level: store.int(s.level, 0, 0, 100),
    autoLevel: store.bool(s.autoLevel, true),
    caps: store.bool(s.caps, false),
    punct: store.bool(s.punct, false),
    size: store.int(s.size, 3, 0, SIZES.length - 1),
    board: store.bool(s.board, true),
    words: store.oneOf(s.words, WORD_COUNTS, DEFAULT_WORDS),   // «Слова»: слів у рядку
    drill: store.str(s.drill, "", 64),                         // «Літери»: вибрані
    fade: store.oneOf(s.fade, FADE_MODES, "off"),              // «Затінення» — поверх будь-якого режиму
    fadeWpm: store.oneOf(s.fadeWpm, FADE_SPEEDS, FADE_WPM),
    chartUnit: store.oneOf(s.chartUnit, Object.keys(UNITS), "cpm"),   // 📈: зн/хв чи сл/хв
    ...cleanSkinSettings(s),   // skin, skinIcon — ⚙ → Вигляд (js/skins.js)
  };
}
const saveSettings = () => store.save("settings", S.settings);
// Звичайна й Corne — окремі вибори: Corne шле літери сама (прошивка + розкладка ОС), тож типово «Як є»,
// а «Перекладач» бере їх з розкладки, що на клавіатурі (S.keyboard), а не за фізичною клавішею.
const inputKey = () => (isCorne(S.payload) ? "inputCorne" : "input");
const inputMode = () => S.settings[inputKey()];

function loadKeyboard() {
  const code = store.str(store.load("corneKeyboard", null), null, 4096);
  const r = code ? decode(code) : { ok: false };
  return r.ok && isCorne(r.payload) ? r.payload : parseKeyboard(DEFAULT_ROWS).payload;
}

const makeTranslator = () => (isCorne(S.payload) ? new CorneTranslator(S.keyboard, S.payload) : new Translator(S.payload));

// ---------------------------------------------------------------- повідомлення
let msgTimer = null;
function say(text, kind = "info") {
  const box = $("msg");
  box.textContent = text;
  box.dataset.kind = kind;
  box.hidden = false;
  clearTimeout(msgTimer);
  msgTimer = setTimeout(() => { box.hidden = true; }, kind === "error" ? 7000 : 3500);
}

// ---------------------------------------------------------------- розкладка
function setLayout(payload, source) {
  S.payload = payload;
  S.source = source;
  S.code = encode(payload);
  S.order = makeOrder(payload, S.data.corpus.unigrams);
  S.fingers = keyFingers(payload);     // «Чергування» / «Перекати»
  S.keyboard = loadKeyboard();
  S.translator = makeTranslator();
  S.levels = keymap(payload);
  S.stats = cleanStats(store.load(`stats.${layoutId(payload)}`, {}));
  S.imported = loadImported();
  S.runs = cleanHistory(store.load(historyKey(), []));
  S.levelLines = [];
  S.lastLine = null;
  S.justDone = false;
  S.fade = cleanFading(store.load(fadingKey(), null));
  S.fadePlaces = fadePlaces(payload);
  S.fadeOrder = fadeOrder(S.fadePlaces, S.data.corpus.unigrams);
  S.fadeLines = [];
  S.settings.level = Math.min(S.settings.level, levelCount(S.order) - 1);
  if (S.settings.mode === "letters" && !drillLetters().length) S.settings.mode = "words";
  toggleMore(false);
  $("layoutName").textContent = payload.n;
  $("layoutName2").textContent = payload.n;
  renderBanner();
  renderBoard();
  renderSettings();
  if (!$("charts").hidden) renderCharts();
  newLine(true);
  scheduleFit();
}

function savedLayout() {
  const code = store.str(store.load("layout", null), null, 4096);
  if (!code) return null;
  const r = decode(code);
  return r.ok ? r.payload : null;
}

function baseLayout() {
  const saved = savedLayout();
  return saved ? [saved, "saved"] : [S.data.default, "default"];
}

function applyHash(initial) {
  const h = parseHash(location.hash);
  S.offer = null;
  if (h.L === null && h.S === null) {
    if (!initial && S.source === "test") setLayout(...baseLayout());
    else renderBanner();
    return;
  }
  let layout = null;
  if (h.L !== null) {
    const r = decode(h.L);
    if (r.ok) layout = r.payload;
    else say(`Посилання з розкладкою не підійшло: ${r.error}. Лишаю твою розкладку.`, "error");
  }
  if (h.S !== null) {
    const r = decodeStats(h.S);
    if (!r.ok) say(`Статистика в посиланні пошкоджена: ${r.error}.`, "error");
    else if (r.payload.d !== deviceId()) S.offer = r.payload;   // взяти — лише кнопкою
  }
  if (layout) {
    const st = startLayout({ hashLayout: layout, saved: savedLayout(), standalone: isStandalone(), def: S.data.default });
    if (st.save) store.save("layout", encode(st.payload));
    S.ask = false;
    setLayout(st.payload, st.source);
  } else if (initial || S.source === "test") {
    setLayout(...baseLayout());
  } else {
    renderBanner();
  }
  syncHash();
}

// ---------------------------------------------------------------- графіки
// Історія — history.<розкладка> у localStorage (як stats), до HISTORY_MAX записів: може зникнути разом з
// даними сайту, це ок. «Стерти статистику» її не чіпає — є своя кнопка «Очистити історію».
const historyKey = () => `history.${layoutId(S.payload)}`;
const nobreak = (unit) => unit.replace("/", "/\u2060");   // word joiner: підпис не рветься після «/»

function renderCharts() {
  const unit = S.settings.chartUnit;
  const label = UNITS[unit];
  const last = S.runs.length ? S.runs[S.runs.length - 1] : null;   // крива — у записі, переживає перезавантаження
  drawChart($("chartLast"), last ? runCurve(last, unit) : [], { xLabel: "слова", unit: label });
  $("lastCaption").textContent = lastRunCaption(last, unit).replace(label, nobreak(label));
  const values = S.runs.map((r) => runSpeed(r, unit));
  drawChart($("chartRuns"), values, { xLabel: "прогони (№)", avg: true, xNames: S.runs.map((r) => `№${r.i}`), unit: label });
  $("runsCaption").textContent = allRunsCaption(S.runs, 10, unit).replace(label, nobreak(label));
  $("clearHistory").disabled = !values.length;
  document.querySelectorAll("[data-unit]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.unit === unit)));
}

// Панелі ⚙ / 📈 / ⓘ: одна за раз — відкриття будь-якої ховає інші.
const PANELS = { settings: null, charts: "chartsBtn", about: "aboutBtn" };   // панель -> кнопка з aria-expanded
const anyPanelOpen = () => Object.keys(PANELS).some((id) => !$(id).hidden);

// лише ховає інші панелі: якщо якась отримає свою дію при закритті — викликати тут її toggle(false)
function closePanelsExcept(keep) {
  for (const [id, btn] of Object.entries(PANELS)) {
    if (id === keep) continue;
    $(id).hidden = true;
    if (btn) $(btn).setAttribute("aria-expanded", "false");
  }
}

function toggleCharts(open) {
  const panel = $("charts");
  const show = open ?? panel.hidden;
  panel.hidden = !show;
  if (show) closePanelsExcept("charts");
  $("chartsBtn").setAttribute("aria-expanded", String(show));
  if (show) {
    renderCharts();
    panel.scrollIntoView({ block: "start" });
  } else {
    focusSink();
  }
}

// ---------------------------------------------------------------- статистика з інших пристроїв
// Свої натискання — stats.<розкладка>; з інших пристроїв — statsIn.<розкладка> = {пристрій: {n, s}}.
// Пристрій передає лише свої, тож повторне перенесення замінює, а не подвоює.
function deviceId() {
  let d = store.load("device", null);
  if (typeof d !== "string" || !/^[0-9a-f]{8}$/.test(d)) {
    const b = crypto.getRandomValues(new Uint8Array(4));
    d = Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
    store.save("device", d);
  }
  return d;
}

const deviceName = () => (/iPhone|iPad|Android|Mobile/i.test(navigator.userAgent) ? "Телефон" : "Браузер");

function loadImported() {
  const raw = store.load(`statsIn.${layoutId(S.payload)}`, {});
  const out = {};
  if (raw && typeof raw === "object" && !Array.isArray(raw)) {
    for (const [dev, item] of Object.entries(raw)) {
      if (/^[0-9a-f]{8}$/.test(dev) && item && typeof item.n === "string" && item.n.length <= 32) {
        out[dev] = { n: item.n, s: cleanStats(item.s) };
      }
    }
  }
  return out;
}

function allStats() {
  const out = {};
  for (const src of [S.stats, ...Object.values(S.imported).map((x) => x.s)]) {
    for (const [ch, rec] of Object.entries(src)) {
      const acc = out[ch] || (out[ch] = { hits: 0, misses: 0, ms: 0, timed: 0 });
      for (const f of Object.keys(acc)) acc[f] += rec[f] || 0;
    }
  }
  return out;
}

function takeStats(payload) {
  S.imported[payload.d] = { n: payload.n, s: statsRecords(payload) };
  store.save(`statsIn.${layoutId(S.payload)}`, S.imported);
  const presses = Object.values(payload.s).reduce((a, r) => a + r[0] + r[1], 0);
  say(`Статистику «${payload.n}» додано: ${presses} натискань. Повторне перенесення її замінить.`);
  renderMeta();
  renderSettings();
}

async function copyText(text, done) {
  const out = $("codeOut");
  out.value = text;
  out.hidden = false;
  try {
    await navigator.clipboard.writeText(text);
    say(done);
  } catch {
    out.focus();
    out.select();
    say("Не вдалося скопіювати автоматично — код виділено, скопіюй його вручну.");
  }
}

function copyStats() {
  const payload = statsPayload(S.stats, deviceId(), deviceName());
  if (!Object.keys(payload.s).length) {
    say("Тут ще нема статистики — потренуйся трохи.", "error");
    return;
  }
  copyText(encodeStats(payload), "Код статистики скопійовано. Перешли собі й встав на комп'ютері: Тренування → Телефон → «З телефона».");
}

// Адреса = своя розкладка (#L=код; стандартна — без фрагмента), щоб «На початковий екран» забрав її
// в PWA. Тестову з посилання й нерозібрану статистику (#S=) не чіпаємо.
function syncHash() {
  if (S.source === "test" || S.offer) return;
  const want = ownHash(S.source, S.code);
  if (location.hash !== want) history.replaceState(null, "", location.pathname + location.search + want);
}

const isStandalone = () => window.matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;

function renderBanner() {
  const test = S.source === "test";
  $("banner").hidden = !test && !S.offer && !S.ask;
  $("pickBoard").hidden = !S.ask;
  $("bannerText").textContent = test ? `Тестова розкладка: ${S.payload.n}` : "";
  $("bannerText").hidden = !test;
  $("layoutButtons").hidden = !test;
  $("statsOffer").hidden = !S.offer;
  if (S.offer) {
    const presses = Object.values(S.offer.s).reduce((a, r) => a + r[0] + r[1], 0);
    $("statsOfferText").textContent = `Статистика з «${S.offer.n}»: ${presses} натискань.`;
  }
  // iOS: Safari і PWA з домашнього екрана мають різне сховище — PWA забере розкладку з адреси
  $("pwaHint").hidden = !(test && !isStandalone());
  $("resetLayout").disabled = S.source === "default";
  scheduleFit();
}

function copyCode() {
  copyText(S.code, "Код скопійовано. Встав його в «Налаштування → Вставити код» на іншому пристрої чи в PWA.");
}

function applyPasted() {
  const r = parsePasted($("pasteCode").value);
  if (!r.ok) {
    say(`Код не підійшов: ${r.error}.`, "error");
    return;
  }
  $("pasteCode").value = "";
  if (r.layout) {
    store.save("layout", encode(r.layout));
    S.ask = false;
    setLayout(r.layout, "saved");
    syncHash();
    say(`Розкладку «${r.layout.n}» збережено на цьому пристрої.`);
  }
  if (r.stats) {
    if (r.stats.d === deviceId()) say("Це статистика з цього ж пристрою — вона вже тут.");
    else takeStats(r.stats);
  }
}

// ---------------------------------------------------------------- вправи
const allLetters = () => S.order.letters;
const textOfQuote = (q) => quoteText(q.text, S.settings.caps, S.settings.punct);

function quotePool() {
  return S.data.quotes;
}

function lineForWords() {
  const letters = lettersAt(S.order, S.settings.level);
  const focus = S.settings.level > 0 ? letters[letters.length - 1] : null;
  const weak = weakLetters(allStats(), letters, WEAK_TOP).map((x) => x[0]);
  return S.ws.line(letters, focus, LINE_CHARS, weak, S.settings.words);
}

// «Літери»: вибрані, що є на цій розкладці
const drillLetters = () => DRILL_CHARS.filter((c) => S.settings.drill.includes(c) && S.order.letters.includes(c));

// рядок згенерованого режиму на рівні lv (ws — інший генератор для зразків висоти)
function lineFor(mode, lv = S.settings.level, ws = S.ws) {
  if (mode === "letters") return ws.letterDrillLine(drillLetters(), allLetters());
  const letters = lettersAt(S.order, lv);
  const focus = lv > 0 ? letters[letters.length - 1] : null;
  if (mode === "alternation") return ws.alternationLine(letters, S.fingers, focus);
  if (mode === "rolls") return ws.ngramLine(rollTargets(S.data.corpus.bigrams || {}, S.fingers, letters), letters);
  return ws.line(letters, focus, LINE_CHARS, [], S.settings.words);
}

// підпис над текстом «Перекатів»: які пари тренуються
function rollsCaption() {
  const pairs = rollTargets(S.data.corpus.bigrams || {}, S.fingers, lettersAt(S.order, S.settings.level)).map((x) => x[0]);
  if (!pairs.length) return "Перекатів з цих літер нема — відкрий більше літер (+).";
  return `Перекати: ${pairs.slice(0, 6).join(" ")}${pairs.length > 6 ? "…" : ""}`;
}

function pickNextQuote() {
  return pickQuote(quotePool(), (q) => quoteText(q.text), allLetters(), Math.random, S.quote);
}

// fresh — новий рядок; nav: "prev" | "next" | "restart" | null
function newLine(fresh = false, nav = null) {
  const m = S.settings.mode;
  let text = "";
  $("source").textContent = "";
  if (isGenerated(m)) {
    const same = nav === "restart" && S.session;
    text = same ? S.session.text.join("") : m === "words" ? lineForWords() : lineFor(m);
    if (m === "rolls") $("source").textContent = rollsCaption();
    else if (m === "alternation" && !text) $("source").textContent = "Відкриті літери лише на одній руці.";
  } else if (m === "classic") {
    if (nav === "prev" && S.hIdx > 0) S.hIdx -= 1;
    else if (nav === "next" || fresh || S.hIdx < 0) {
      if (S.hIdx < S.history.length - 1 && nav === "next") S.hIdx += 1;
      else if (nav !== "restart" || S.hIdx < 0) {
        const q = pickNextQuote();
        if (q) {
          S.history = S.history.slice(0, S.hIdx + 1).concat([q]).slice(-HISTORY);
          S.hIdx = S.history.length - 1;
        }
      }
    }
    S.quote = S.history[S.hIdx] || null;
    if (S.quote) {
      text = textOfQuote(S.quote);
      $("source").textContent = quoteSource(S.quote);
    } else {
      text = "";
      say("Немає цитат, які можна набрати цією розкладкою.", "error");
    }
  } else {
    if (!S.chunks.length) {
      $("ownRow").open = true;
      text = "";
    } else {
      if (nav === "prev") S.cIdx = Math.max(0, S.cIdx - 1);
      else if (nav === "next") S.cIdx = (S.cIdx + 1) % S.chunks.length;
      text = S.chunks[S.cIdx];
      $("source").textContent = `Уривок ${S.cIdx + 1} з ${S.chunks.length}`;
    }
  }
  S.session = new Session(text);
  reserveStage(text);
  renderText();
  renderMeta();
  renderBoardShade();
  renderBoardHighlight();
  updateNav();
}

function updateNav() {
  const m = S.settings.mode;
  $("prev").disabled = isGenerated(m) || (m === "classic" ? S.hIdx <= 0 : S.cIdx <= 0);
}

const now = () => performance.now() / 1000;

function typeChar(ch) {
  const s = S.session;
  if (!s || s.done || ch === null) return;
  const justDone = S.justDone;
  S.justDone = false;
  // пробіл після останнього слова попереднього рядка: без помилки і без старту таймера
  if (justDone && ch === " " && s.pos === 0 && s.errors === 0 && s.text[0] !== " ") return;
  s.type(fit(ch, !isGenerated(S.settings.mode) && S.settings.caps), now());
  renderText();
  renderBoardHighlight();
  renderMeta();
  if (!S.timer) S.timer = setInterval(renderMeta, 500);
  if (s.done) finishLine();
}

function finishLine() {
  clearInterval(S.timer);
  S.timer = null;
  const s = S.session;
  S.lastLine = [s.cpm(now()), s.accuracy(), s.errors, s.wpm(now())];
  S.justDone = true;
  renderMeta();
  mergeStats(S.stats, s);
  store.save(`stats.${layoutId(S.payload)}`, S.stats);
  S.runs.push(historyRecord(Date.now() / 1000, s.cpm(now()), s.accuracy(), S.settings.mode, s.text.length,
    speedCurve(s.text, s.stamps), nextRunIndex(S.runs), wordCount(s.text)));
  if (S.runs.length > HISTORY_MAX) S.runs = S.runs.slice(-HISTORY_MAX);
  store.save(historyKey(), S.runs);
  if (!$("charts").hidden) renderCharts();
  fadeLineDone(s);      // до «Сам підвищуй»: відкриті літери — ще цього рядка
  if (isLeveled(S.settings.mode)) {
    S.levelLines.push([s.cpm(now()), s.accuracy(), s.wpm(now())]);
    if (S.settings.autoLevel && shouldLevelUp(S.levelLines) && S.settings.level < levelCount(S.order) - 1) {
      S.settings.level += 1;
      S.levelLines = [];
      saveSettings();
      say(`Новий рівень: + «${lettersAt(S.order, S.settings.level).slice(-2).join(" ")}»`);
    }
  }
  if (S.settings.mode === "own") store.save("ownIdx", S.cIdx + 1);
  setTimeout(() => newLine(false, isGenerated(S.settings.mode) ? null : "next"), 350);
}

// ---------------------------------------------------------------- рендер
function renderText() {
  const box = $("text");
  const s = S.session;
  const frag = document.createDocumentFragment();
  s.text.forEach((ch, i) => {
    const span = document.createElement("span");
    span.textContent = ch;
    if (i < s.pos) span.className = s.wrongAt.has(i) ? "fixed" : "ok";
    else if (i === s.pos) span.className = s.wrongAt.has(i) ? "cur bad" : "cur";
    if (ch === " ") span.classList.add("sp");
    frag.appendChild(span);
  });
  box.replaceChildren(frag);
  box.style.fontSize = `${SIZES[S.settings.size]}px`;
  reserveStage();
  scrollText();
  if (!s.text.length) {
    const p = document.createElement("span");
    p.className = "empty";
    p.textContent = S.settings.mode === "own" ? "Встав свій текст нижче й натисни «Тренувати»." : "Тексту нема.";
    box.replaceChildren(p);
  }
}

// ---------------------------------------------------------------- сталі розміри
// Дошка під текстом не має стрибати ні під час друку, ні між рядками. Висоту тексту вправи й
// підпису резервуємо під найдовший текст режиму (міряє невидима «лінійка» тієї ж ширини й шрифту),
// резерв — min-height рамки #stage, порожнеча — над «Торкнись тексту». Текст вищий за textLines
// рядків не розтягує рамку, а прокручується в ній за курсором. Для «Слів» рядки випадкові — міряємо
// зразки на поточному й верхньому рівні; резерв лише росте, поки не зміниться режим, ширина чи вигляд.
const MAX_TEXT_LINES = 6;
const WORDS_TEXT_LINES = 3;   // «Слова» по 10 слів: рядки короткі й випадкові — вікно менше
// 20–50 слів — довгий текст, як цитата: до MAX_TEXT_LINES (fitScreen зменшить на низькому екрані)
const maxTextLines = () => (S.settings.mode === "words" && S.settings.words > DEFAULT_WORDS || !isGenerated(S.settings.mode)
  ? MAX_TEXT_LINES : WORDS_TEXT_LINES);   // «Чергування» / «Перекати» — короткі рядки, як «Слова» по 10
const MIN_TEXT_LINES = 3;
let textLines = MAX_TEXT_LINES;   // менше — коли екран низький (fitScreen)
const reserve = { key: "", stageKey: "", text: 0, source: 0, line: 0, cap: 0, chunks: null, chunksGen: 0 };
let ruler = null;

function measure(cls, fontSize, width, texts) {
  if (!ruler) {
    ruler = document.createElement("div");
    ruler.setAttribute("aria-hidden", "true");
    document.body.appendChild(ruler);
  }
  ruler.className = `ruler ${cls}`;
  ruler.style.width = `${width}px`;
  ruler.style.fontSize = fontSize;
  let max = 0;
  for (const t of texts) {
    ruler.textContent = t;
    max = Math.max(max, ruler.getBoundingClientRect().height);
  }
  ruler.textContent = "";
  return max;
}

function wordSamples() {
  const out = [];
  const ws = new WordSource(S.ws.words, S.ws.bigrams, seeded(S.settings.level + 1));   // зразки не чіпають вправи
  for (const lv of new Set([S.settings.level, levelCount(S.order) - 1])) {
    for (let i = 0; i < 30; i++) out.push(lineFor(S.settings.mode, lv, ws));
  }
  return out;
}

function stageTexts() {
  const m = S.settings.mode;
  if (m === "classic") return { texts: quotePool().map(textOfQuote), sources: quotePool().map(quoteSource) };
  if (m === "own") {
    const n = S.chunks.length;
    return { texts: [...S.chunks].sort((a, b) => b.length - a.length).slice(0, 40), sources: [`Уривок ${n} з ${n}`] };
  }
  return { texts: wordSamples(), sources: [m === "rolls" ? rollsCaption() : ""] };
}

// text — щойно вибраний текст: якщо він вищий за резерв, резерв підростає (до textLines рядків)
function reserveStage(text = null) {
  const box = $("text");
  const width = box.clientWidth;
  if (!S.order || !width) return;
  const font = `${SIZES[S.settings.size]}px`;
  if (reserve.chunks !== S.chunks) {     // новий «Свій текст» — новий масив уривків
    reserve.chunks = S.chunks;
    reserve.chunksGen += 1;
  }
  const key = [S.settings.mode, S.settings.size, S.settings.caps, S.settings.punct, width, S.settings.words, S.settings.mode === "letters" ? S.settings.drill : "",
    S.settings.mode === "own" ? reserve.chunksGen : "", S.code, textLines].join("|");
  const height = (texts) => Math.min(reserve.cap, Math.ceil(measure("text", font, width, texts)));
  if (key !== reserve.key) {
    reserve.key = key;
    reserve.line = measure("text", font, width, ["аі\nаі"]) - measure("text", font, width, ["аі"]);
    reserve.cap = Math.ceil(textLines * reserve.line);
    const { texts, sources } = stageTexts();
    const current = text ?? (S.session ? S.session.text.join("") : "");
    reserve.text = height(current ? texts.concat([current]) : texts);
    reserve.source = Math.ceil(measure("source", "", $("source").clientWidth || width, sources));
    box.style.maxHeight = `${reserve.cap}px`;
  }
  const grow = text ? height([text]) > reserve.text : false;
  if (grow) reserve.text = height([text]);
  if (key !== reserve.stageKey || grow) {
    // поля, відступи й підказка — з природної висоти рамки
    // у ландшафті рамку розтягує сітка (колонка з дошкою) — міряємо природну висоту
    const stage = $("stage");
    stage.style.minHeight = "0px";
    stage.style.alignSelf = "start";
    const h = (el) => el.getBoundingClientRect().height;
    const extra = h(stage) - h(box) - h($("source"));
    stage.style.alignSelf = "";
    reserve.stageKey = key;
    stage.style.minHeight = `${Math.ceil(extra + reserve.text + reserve.source)}px`;
  }
}

// довгий текст: прокрутка в рамці цілими рядками, щоб під рядком курсора було видно ще один
function scrollText() {
  const box = $("text");
  const cur = box.querySelector(".cur");
  if (!reserve.line || box.scrollHeight <= box.clientHeight) { box.scrollTop = 0; return; }
  if (!cur) return;            // рядок дописано: лишаємо, як є, до нового тексту
  const row = Math.round((cur.offsetTop - box.offsetTop) / reserve.line);
  const first = Math.round(box.scrollTop / reserve.line);
  const want = Math.min(Math.max(first, row - (textLines - 2)), row);
  box.scrollTop = Math.max(0, want * reserve.line);
}

// ---------------------------------------------------------------- під екран
// Усе (без налаштувань) має влазити у висоту вікна без прокрутки сторінки: спершу менше рядків тексту
// (до MIN_TEXT_LINES, далі текст прокручується в рамці), потім менші клавіші дошки (--k-fit, не менше
// MIN_K). Кожен крок лишаємо, лише якщо він справді зменшив перевищення (у ландшафті текст і дошка
// стоять поруч — зменшувати треба ту колонку, що вища). Перемір — лише на зміну вікна, режиму, вигляду,
// банера, розкладки, не під час друку: дошка не стрибає.
const MIN_K = 24;
const FLOW_SKIP = new Set(["settings", "charts", "about", "msg"]);

function flowOverflow() {
  let bottom = 0;
  for (const el of document.body.children) {
    if (el.hidden || FLOW_SKIP.has(el.id) || el.classList.contains("ruler") || el.tagName === "SCRIPT") continue;
    const r = el.getBoundingClientRect();
    if (r.height) bottom = Math.max(bottom, r.bottom + window.scrollY);
  }
  return Math.ceil(bottom + parseFloat(getComputedStyle(document.body).paddingBottom) - window.innerHeight);
}

function fitScreen() {
  if (!S.order || !S.data) return;
  const root = document.documentElement.style;
  root.removeProperty("--k-fit");
  textLines = maxTextLines();
  reserveStage();
  let over = flowOverflow();
  let textUseful = true;
  for (let i = 0; i < 16 && over > 0; i++) {
    if (textUseful && textLines > MIN_TEXT_LINES) {
      textLines -= 1;
      reserveStage();
      const now = flowOverflow();
      if (now < over) { over = now; continue; }
      textLines += 1;
      reserveStage();
      textUseful = false;
    }
    const key = S.settings.board ? $("board").querySelector(".key") : null;
    if (!key) break;
    const k = key.getBoundingClientRect().width;
    if (k <= MIN_K) break;
    // висота дошки ≈ perK·k: Corne — 4 ряди по 1.1k, звичайна — 3 ряди по 1.1k + пробіл 0.7k
    const perK = isCorne(S.payload) ? 4.4 : 4.0;
    const next = Math.max(MIN_K, Math.min(k - 1, Math.floor(k - over / perK)));
    root.setProperty("--k-fit", `${next}px`);
    reserveStage();
    const now = flowOverflow();
    if (now >= over) { root.setProperty("--k-fit", `${k}px`); reserveStage(); break; }
    over = now;
  }
  scrollText();
}

let fitFrame = 0;
function scheduleFit() {
  cancelAnimationFrame(fitFrame);
  fitFrame = requestAnimationFrame(fitScreen);
}

function renderMeta() {
  const s = S.session;
  if (!s) return;
  const t = now();
  // новий рядок ще не почато — показуємо попередній, а не нулі
  const last = s.pos === 0 && s.errors === 0 && S.lastLine;
  const [cpm, acc, errors, wpm] = last ? S.lastLine : [s.cpm(t), s.accuracy(), s.errors, s.wpm(t)];
  $("cpm").textContent = String(Math.round(cpm));
  $("wpm").textContent = String(Math.round(wpm));
  $("acc").textContent = `${acc.toFixed(acc === 100 ? 0 : 1)}%`;
  $("err").textContent = String(errors);
  $("lastNote").classList.toggle("off", !last);
  const m = S.settings.mode;
  $("levelRow").hidden = !isLeveled(m);
  $("wordsBtn").hidden = m !== "words";
  $("classicRow").hidden = m !== "classic";
  $("ownRow").hidden = m !== "own";
  $("lookRow").hidden = isLeveled(m);
  document.querySelectorAll("[data-look]").forEach((el) => { el.hidden = isGenerated(m); });
  $("drillBtn").hidden = m !== "letters";
  if (m === "letters") $("drillBtn").textContent = `Літери: ${drillLetters().join(" ")}`;
  syncMoreButton();
  placeSize(m);
  document.querySelectorAll("[data-mode]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mode === m)));
  if (isLeveled(m)) {
    const letters = lettersAt(S.order, S.settings.level);
    $("lvlText").textContent = `${S.settings.level + 1} / ${levelCount(S.order)}`;
    syncWords();
    const weak = new Set(weakLetters(allStats(), letters, WEAK_TOP).map((x) => x[0]));
    // усі літери, ще закриті — блідо: висота рядка не змінюється з рівнем (дошка не стрибає)
    const row = document.createDocumentFragment();
    allLetters().forEach((ch, i) => {
      const b = document.createElement("span");
      b.textContent = ch;
      if (i >= letters.length) b.className = "closed";
      else if (S.settings.level > 0 && i === letters.length - 1) b.className = "focus";
      else if (weak.has(ch)) b.className = "weak";
      row.appendChild(b);
    });
    $("letters").replaceChildren(row);
  }
}

const ROW_KEYS = (prefix) => KEYS.filter((k) => k.startsWith(prefix));
const BOARD_ROWS = [["TLDE", ...ROW_KEYS("AD"), "BKSL"], ROW_KEYS("AC"), ROW_KEYS("AB")];
// ISO: \ (BKSL) — у кінці домашнього ряду, 102-га клавіша (LSGT) — на початку нижнього
const ISO_ROWS = [["TLDE", ...ROW_KEYS("AD")], [...ROW_KEYS("AC"), "BKSL"], ["LSGT", ...ROW_KEYS("AB")]];
const HOMING = new Set(["AC04", "AC07"]);
// палець клавіші для скінів (css/skins.css: колір зони пальця); fingerOf: 1 мізинець … 4 вказівний
const FINGER_NAMES = ["thumb", "pinky", "ring", "middle", "index"];
const fingerName = (key) => FINGER_NAMES[fingerOf(key)?.[1] ?? 0] || "thumb";

function boardKey(key, base, alt) {
  const el = document.createElement("div");
  el.className = "key";
  el.dataset.key = key;
  el.dataset.finger = fingerName(key);   // SPACE і великі пальці Corne — thumb
  const main = document.createElement("span");
  main.textContent = base;
  el.appendChild(main);
  if (alt) {
    const a = document.createElement("small");
    a.textContent = alt;
    el.appendChild(a);
  }
  return el;
}

// Corne: дві половини 3x6 + по три клавіші під великі пальці, як uiux/render.py (права половина
// дзеркальна: col 1 — біля центру). Сітка: колонки 1–6 ліва, 7 — проміжок, 8–13 права.
function renderCorne(board) {
  const grid = document.createElement("div");
  grid.className = "corne";
  const place = (el, p) => {
    el.style.gridRow = String(p.row + 1);
    el.style.gridColumn = String(p.hand === "L" ? p.col + 1 : p.col + 7);
    grid.appendChild(el);
  };
  for (const p of CORNE_GRID) {
    const [base, , alt] = S.levels[`P${p.id}`];
    place(boardKey(`P${p.id}`, base, alt), p);
  }
  for (const t of CORNE_THUMBS) {
    const el = boardKey(t.id === CORNE_SPACE ? "SPACE" : `P${t.id}`, t.label, null);
    el.classList.add("mod");
    place(el, t);
  }
  board.replaceChildren(grid);
}

function renderBoard() {
  const board = $("board");
  board.hidden = !S.settings.board;
  if (isCorne(S.payload)) {
    renderCorne(board);
    renderBoardShade();
    return;
  }
  const iso = isIso(S.payload);
  board.classList.toggle("iso", iso);
  const frag = document.createDocumentFragment();
  (iso ? ISO_ROWS : BOARD_ROWS).forEach((keys, r) => {
    const row = document.createElement("div");
    row.className = `row r${r}`;
    for (const key of keys) {
      const [base, , alt] = S.levels[key];
      const el = boardKey(key, base, alt);
      if (HOMING.has(key)) el.classList.add("home");
      row.appendChild(el);
    }
    frag.appendChild(row);
  });
  const space = document.createElement("div");
  space.className = "row r3";
  const bar = document.createElement("div");
  bar.className = "key space";
  bar.dataset.key = "SPACE";
  bar.dataset.finger = "thumb";
  space.appendChild(bar);
  frag.appendChild(space);
  board.replaceChildren(frag);
  renderBoardShade();
}

// режими з рівнями: ще не відкриті літери на дошці затінені (у «Класиці» і «Своєму тексті» — жодної)
// «Затінення» стартує з повної клавіатури, тож з ним і закриті літери видно. У «Літерах» вибрані — в рамці.
function renderBoardShade() {
  const leveled = isLeveled(S.settings.mode) && S.settings.fade === "off";
  const drill = S.settings.mode === "letters" ? drillLetters() : [];
  for (const el of $("board").querySelectorAll(".key")) {
    const levels = S.levels[el.dataset.key];   // пробіл і великі пальці Corne літер не мають
    const shade = leveled && levels ? keyShade(levels[0], levels[2], S.order, S.settings.level) : null;
    if (shade) el.dataset.shade = shade;
    else delete el.dataset.shade;
    el.classList.toggle("drill", Boolean(levels) && (drill.includes(levels[0]) || drill.includes(levels[2])));
  }
}

// ---------------------------------------------------------------- «Затінення» (правила — js/fading.js)
const fadingKey = () => `fading.${layoutId(S.payload)}`;
const saveFading = () => store.save(fadingKey(), S.fade);

// щойно відкрита літера, яку ще майже не набирали: її місця людина знати не може
function isNewLetter(ch, stats) {
  const { mode, level } = S.settings;
  if (!isLeveled(mode) || level <= 0 || ch !== lettersAt(S.order, level).at(-1)) return false;
  const rec = stats[ch];
  return (rec ? rec.hits + rec.misses : 0) < MIN_SAMPLES;
}

// сходинка літери: 0 — видно повністю, FADE_STEPS — порожня клавіша
function fadeStep(ch, stats) {
  if (S.settings.fade === "all") return isNewLetter(ch, stats) ? 0 : S.fade.level;
  if (S.settings.fade === "letters") return letterStep(S.fade.letters[ch], S.fadePlaces.get(ch));
  return 0;
}

function setStep(el, name, step) {
  if (step) el.dataset[name] = String(step);
  else delete el.dataset[name];
}

// next — клавіша наступної літери ch; після помилки вона проявляється, доки її не натиснуто
function paintFade(next = null, ch = "") {
  const stats = S.settings.fade === "all" ? allStats() : {};
  const missed = S.session?.wrongAt.has(S.session.pos);
  for (const el of $("board").querySelectorAll(".key")) {
    const levels = S.levels[el.dataset.key];
    if (!levels) continue;
    const alt = el.querySelector("small");
    const shown = el === next && missed;
    const main = shown ? 0 : fadeStep(levels[0], stats);
    const second = shown || !alt ? 0 : fadeStep(levels[2], stats);
    setStep(el.querySelector("span"), "fade", main);
    if (alt) setStep(alt, "fade", second);
    const cap = el === next ? (shown ? 0 : fadeStep(ch, stats)) : alt ? Math.min(main, second) : main;
    setStep(el, "cap", cap);
    if (el === next && cap === FADE_STEPS) el.classList.remove("next", "shift");
    else if (el === next && cap > 1) el.classList.remove("shift");
  }
}

function fadeLineDone(s) {
  const { fade, fadeWpm, mode, level } = S.settings;
  const line = [s.cpm(now()), s.accuracy(), s.wpm(now())];
  if (fade === "letters") {
    const open = isLeveled(mode) ? lettersAt(S.order, level) : allLetters();
    learn(S.fade.letters, s, S.fadePlaces);
    advance(S.fade.letters, new Set(s.text.map((c) => c.toLowerCase())), S.fadeOrder.filter((c) => open.includes(c)),
      S.fadePlaces, line[2], fadeWpm);
    saveFading();
  } else if (fade === "all") {
    S.fadeLines.push(line);
    if (S.fade.level < FADE_STEPS && boardStepUp(S.fadeLines, fadeWpm)) setFadeLevel(S.fade.level + 1);
  }
}

function setFadeLevel(level) {
  S.fade.level = Math.max(0, Math.min(FADE_STEPS, level));
  S.fadeLines = [];
  saveFading();
  syncFade();
  renderBoardHighlight();
}

// ---------------------------------------------------------------- меню «Ще ▾»: літери й затінення
const moreOpen = () => !$("moreMenu").hidden;

function syncMoreButton() {
  const letters = S.settings.mode === "letters";
  const fade = S.settings.fade !== "off";
  $("moreText").textContent = letters ? "Літери" : "Ще";
  $("moreBtn").setAttribute("aria-pressed", String(letters));
  $("moreBtn").setAttribute("aria-label", `${letters ? "Тренування літер" : "Ще: тренування літер і затінення схеми"}${fade ? ", затінення увімкнено" : ""}`);
  $("moreBtn").classList.toggle("on", fade);
}

function syncFade() {
  const { fade, fadeWpm, board } = S.settings;
  document.querySelectorAll('input[name="fade"]').forEach((r) => { r.checked = r.value === fade; });
  $("fadeWpm").value = String(fadeWpm);
  $("fadeWpmBox").hidden = fade === "off";
  $("fadeLevelBox").hidden = fade !== "all";
  $("fadeLevel").textContent = `${S.fade.level} з ${FADE_STEPS}`;
  $("fadeLess").disabled = S.fade.level <= 0;
  $("fadeMore").disabled = S.fade.level >= FADE_STEPS;
  $("fadeHint").hidden = fade === "off";
  const rule = fade === "all"
    ? `На рівень блідіша після ${BOARD_LINES} рівних рядків поспіль від цієї швидкості, з точністю від ${BOARD_ACCURACY}%.`
    : "За рядок від цієї швидкості зникати починає одна нова літера. Почалися помилки — вона проявляється.";
  $("fadeHint").textContent = board ? `${rule} Після помилки потрібну клавішу видно.` : "Схему клавіатури сховано: увімкни її в ⚙ → Вигляд.";
}

function syncDrill() {
  const buttons = $("drillList").querySelectorAll("button");
  buttons.forEach((b) => b.setAttribute("aria-pressed", String(S.drillDraft.has(b.textContent))));
  $("drillStart").disabled = !S.drillDraft.size;
  $("drillClear").disabled = !S.drillDraft.size;
}

function placeMore() {
  if (!moreOpen()) return;
  const top = $("moreMenu").getBoundingClientRect().top;
  $("moreMenu").style.maxHeight = `${Math.max(160, Math.floor(window.innerHeight - top - 12))}px`;
}

function toggleMore(open) {
  const show = open ?? !moreOpen();
  $("moreMenu").hidden = !show;
  $("moreBtn").setAttribute("aria-expanded", String(show));
  if (!show) return;
  closeResults();
  S.drillDraft = new Set(drillLetters());
  $("drillList").replaceChildren(...DRILL_CHARS.filter((c) => S.order.letters.includes(c)).map((ch) => {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = ch;
    b.addEventListener("click", () => {
      if (!S.drillDraft.delete(ch)) S.drillDraft.add(ch);
      syncDrill();
    });
    return b;
  }));
  syncDrill();
  syncFade();
  $("moreMenu").scrollTop = 0;
  placeMore();
}

function bindMore() {
  for (const n of FADE_SPEEDS) $("fadeWpm").add(new Option(String(n), String(n)));
  $("moreBtn").addEventListener("click", () => { toggleMore(); if (!moreOpen()) focusSink(); });
  $("drillBtn").addEventListener("click", () => toggleMore(true));
  $("drillClear").addEventListener("click", () => { S.drillDraft.clear(); syncDrill(); });
  $("drillStart").addEventListener("click", () => {
    S.settings.drill = DRILL_CHARS.filter((c) => S.drillDraft.has(c)).join("");
    S.settings.mode = "letters";
    saveSettings();
    toggleMore(false);
    newLine(true);
    scheduleFit();
    focusSink();
  });
  document.querySelectorAll('input[name="fade"]').forEach((r) => r.addEventListener("change", () => {
    S.settings.fade = r.value;
    S.fadeLines = [];
    saveSettings();
    syncFade();
    syncMoreButton();
    renderBoardShade();
    renderBoardHighlight();
  }));
  $("fadeWpm").addEventListener("change", (e) => { S.settings.fadeWpm = Number(e.target.value); saveSettings(); });
  $("fadeLess").addEventListener("click", () => setFadeLevel(S.fade.level - 1));
  $("fadeMore").addEventListener("click", () => setFadeLevel(S.fade.level + 1));
  // тап поза меню закриває його; #drillBtn сам відкриває
  document.addEventListener("pointerdown", (e) => {
    if (moreOpen() && !e.target.closest("#moreMenu, #moreBtn, #drillBtn")) toggleMore(false);
  });
}

function renderBoardHighlight() {
  const s = S.session;
  document.querySelectorAll("#board .next").forEach((el) => el.classList.remove("next", "shift"));
  if (!S.settings.board) return;
  if (!s || s.done) { paintFade(); return; }
  const ch = s.text[s.pos];
  if (ch === " ") {
    paintFade();
    $("board").querySelector('[data-key="SPACE"]')?.classList.add("next");
    return;
  }
  for (const [key, levels] of Object.entries(S.levels)) {
    const level = levels.indexOf(ch);
    if (level < 0) continue;
    const el = $("board").querySelector(`[data-key="${key}"]`);
    if (el) {
      el.classList.add("next");
      if (level % 2 === 1) el.classList.add("shift");
    }
    paintFade(el, ch.toLowerCase());
    return;
  }
  paintFade();
}

// ⚙ → Вигляд: радіокнопки скінів (порядок і назви — js/skins-data.js), зразок кольорів — css/skins.css
function buildSkinList() {
  $("skinBox").hidden = !SKINS_ENABLED;   // фічафлаг skins (config/features.json)
  if (!SKINS_ENABLED) return;
  const list = $("skinList");
  const items = SKINS.map((sk) => {
    const label = document.createElement("label");
    label.className = "radio";
    const input = document.createElement("input");
    input.type = "radio";
    input.name = "skin";
    input.value = sk.id;
    input.addEventListener("change", () => {
      S.settings.skin = sk.id;
      saveSettings();
      applySkin(document, S.settings.skin, S.settings.skinIcon);
    });
    const sw = document.createElement("span");
    sw.className = "swatch";
    sw.dataset.swatch = sk.id;
    sw.setAttribute("aria-hidden", "true");
    for (let i = 0; i < 4; i++) sw.appendChild(document.createElement("i"));
    const name = document.createElement("span");
    name.textContent = sk.title;
    label.append(input, sw, name);
    return label;
  });
  list.replaceChildren(...items);
}

function renderSettings() {
  const corne = isCorne(S.payload);
  document.querySelectorAll('input[name="input"]').forEach((r) => {
    r.checked = r.value === inputMode();
  });
  $("trStd").hidden = corne;
  $("trCorne").hidden = !corne;
  $("keyboardBox").hidden = !corne || inputMode() !== "translate";
  $("keyboardRows").value = keyboardRows(S.keyboard);
  $("keyboardSame").hidden = !corne || !S.translator.same;
  $("caps").checked = S.settings.caps;
  $("punct").checked = S.settings.punct;
  $("autoLevel").checked = S.settings.autoLevel;
  $("showBoard").checked = S.settings.board;
  document.querySelectorAll('input[name="skin"]').forEach((r) => { r.checked = r.value === S.settings.skin; });
  $("skinIcon").checked = S.settings.skinIcon;
  const weak = weakLetters(allStats(), null, 8);
  const sources = Object.values(S.imported);
  $("sources").textContent = sources.length
    ? `Разом із: ${sources.map((x) => `${x.n} (${Object.values(x.s).reduce((a, r) => a + r.hits + r.misses, 0)} натискань)`).join(", ")}.`
    : "Лише з цього пристрою.";
  $("weak").textContent = weak.length
    ? weak.map(([ch, acc, ms]) => `${ch} ${acc.toFixed(0)}%${ms ? ` ${Math.round(ms)} мс` : ""}`).join(" · ")
    : `поки мало даних (потрібно від 15 натискань на літеру)`;
}

// ---------------------------------------------------------------- ввід
const sink = () => $("sink");
const isOwnField = (el) => el && el !== sink() && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.isContentEditable);

function onKeyDown(e) {
  if (moreOpen()) {          // меню «Ще ▾»: Esc закриває; клавіші в меню — не друк
    if (e.key === "Escape") { toggleMore(false); focusSink(); e.preventDefault(); return; }
    if (e.target !== sink()) return;
  }
  if (isOwnField(e.target)) return;
  // Esc закриває відкриту панель (⚙ / 📈 / ⓘ), навіть коли фокус лишився в полі друку (iOS: кнопка фокус не бере)
  if (anyPanelOpen() && e.key === "Escape") { toggleSettings(false); toggleCharts(false); toggleAbout(false); e.preventDefault(); return; }
  if (anyPanelOpen() && e.target !== sink()) return;
  if (e.key === "Escape") { newLine(false, "restart"); e.preventDefault(); return; }
  const k = readKey(e);
  if (!k) return;
  let ch = null;
  const corne = isCorne(S.payload);
  if (inputMode() === "translate" && !corne) {
    ch = S.translator.translate(k);
  } else if (corne && inputMode() === "translate") {
    if (k.key.length !== 1) return;
    ch = S.translator.translate(k.key) ?? "\u0000";      // чужий символ — помилка
  } else if (k.key.length === 1 || k.key === " ") {
    const chars = asIs(k.key);
    ch = chars.length === 1 ? chars[0] : (k.key === " " ? " " : null);
    if (ch === null) { e.preventDefault(); typeChar("\u0000"); return; }   // чужий символ — помилка
  } else {
    return;
  }
  if (ch === null) return;
  e.preventDefault();
  typeChar(ch);
}

// екранна клавіатура телефона (keyCode 229 / key "Unidentified") приходить через beforeinput
function onBeforeInput(e) {
  if (!e.inputType || !e.inputType.startsWith("insert")) {
    if (e.cancelable) e.preventDefault();
    return;
  }
  const data = e.data ?? "";
  if (!e.cancelable) return;      // композиція (IME) — розберемо в input
  e.preventDefault();
  feedText(data);
}

function onInput() {
  const el = sink();
  if (el.value) {
    const v = el.value;
    el.value = "";
    feedText(v);
  }
}

function feedText(data) {
  for (const c of [...data].slice(0, 64)) {
    if (inputMode() === "translate" && isCorne(S.payload)) {
      typeChar(S.translator.translate(c) ?? "\u0000");
    } else if (inputMode() === "translate") {
      const upper = c !== c.toLowerCase();
      typeChar(c === " " ? " " : S.translator.translate({ code: "", key: c, shift: upper, altgr: false, caps: false }) ?? "\u0000");
    } else {
      const chars = asIs(c);
      typeChar(chars[0] ?? "\u0000");
    }
  }
}

function focusSink() {
  const el = sink();
  el.value = "";
  el.focus({ preventScroll: true });
}

// ---------------------------------------------------------------- свій текст
function useOwn(text) {
  const t = text.slice(0, MAX_OWN);
  S.chunks = textChunks(t, S.settings.caps, S.settings.punct);
  if (!S.chunks.length) {
    say("У тексті нема українських літер.", "error");
    return;
  }
  store.save("ownText", t);
  S.cIdx = 0;
  store.save("ownIdx", 0);
  $("ownRow").open = false;
  newLine(true);
  focusSink();
}

function rechunkOwn() {
  const t = store.str(store.load("ownText", ""), "", MAX_OWN);
  const fresh = textChunks(t, S.settings.caps, S.settings.punct);
  S.cIdx = S.chunks.length ? samePlace(S.chunks, S.cIdx, fresh) : Math.min(store.int(store.load("ownIdx", 0), 0, 0, 1e6), Math.max(0, fresh.length - 1));
  S.chunks = fresh;
}

// ---------------------------------------------------------------- пошук цитат
function renderResults() {
  const list = $("results");
  const q = $("search").value;
  if (!q.trim()) { closeResults(); return; }
  const found = searchQuotes(quotePool(), q).slice(0, 30);
  const frag = document.createDocumentFragment();
  for (const quote of found) {
    const li = document.createElement("li");
    const b = document.createElement("button");
    b.type = "button";
    const t = document.createElement("span");
    t.textContent = quote.text.length > 90 ? `${quote.text.slice(0, 90)}…` : quote.text;
    const src = document.createElement("small");
    src.textContent = quoteSource(quote);
    b.append(t, src);
    b.addEventListener("click", () => {
      S.history = S.history.slice(0, S.hIdx + 1).concat([quote]).slice(-HISTORY);
      S.hIdx = S.history.length - 1;
      $("search").value = "";
      syncSearchClear();
      closeResults();
      newLine(false, "restart");
      focusSink();
    });
    li.appendChild(b);
    frag.appendChild(li);
  }
  if (!found.length) {
    const li = document.createElement("li");
    li.textContent = "Нічого не знайдено.";
    li.className = "none";
    frag.appendChild(li);
  }
  list.replaceChildren(frag);
  list.scrollTop = 0;
  openResults();
}

// Список знайдених — шар поверх сторінки: сторінка під ним стоїть (html.locked, на iOS ще й
// touchmove поза списком), прокручується лише список. ↑↓ — по результатах, Esc / тап поза — закрити.
const resultsOpen = () => !$("results").hidden;
const syncSearchClear = () => { $("searchClear").hidden = !$("search").value; };

function placeResults() {
  const list = $("results");
  if (list.hidden) return;
  const top = $("search").getBoundingClientRect().bottom;
  list.style.maxHeight = `${Math.max(120, Math.floor(window.innerHeight - top - 12))}px`;
}

function openResults() {
  $("results").hidden = false;
  $("search").setAttribute("aria-expanded", "true");
  document.documentElement.classList.add("locked");
  placeResults();
}

function closeResults() {
  const list = $("results");
  list.replaceChildren();
  list.hidden = true;
  $("search").setAttribute("aria-expanded", "false");
  document.documentElement.classList.remove("locked");
}

function resultButtons() {
  return [...$("results").querySelectorAll("button")];
}

function onSearchKey(e) {
  if (e.key === "ArrowDown" && resultsOpen()) {
    resultButtons()[0]?.focus();
    e.preventDefault();
  } else if (e.key === "Escape") {
    if (resultsOpen()) closeResults();
    else $("search").blur();
    e.preventDefault();
    e.stopPropagation();
  }
}

function onResultsKey(e) {
  const buttons = resultButtons();
  const i = buttons.indexOf(document.activeElement);
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    const j = i + (e.key === "ArrowDown" ? 1 : -1);
    if (j < 0) $("search").focus();
    else buttons[Math.min(j, buttons.length - 1)]?.focus();
    e.preventDefault();
  } else if (e.key === "Escape") {
    closeResults();
    $("search").focus();
    e.preventDefault();
  }
  e.stopPropagation();   // не друкувати в тренажер, поки фокус у списку
}

// ---------------------------------------------------------------- зв'язки
function bind() {
  document.addEventListener("keydown", onKeyDown);
  sink().addEventListener("beforeinput", onBeforeInput);
  sink().addEventListener("input", onInput);
  $("stage").addEventListener("click", focusSink);
  sink().addEventListener("focus", () => document.body.classList.add("typing"));
  sink().addEventListener("blur", () => document.body.classList.remove("typing"));

  bindMore();
  document.querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", () => {
    toggleMore(false);
    S.settings.mode = b.dataset.mode;
    closeResults();
    saveSettings();
    if (S.settings.mode === "own" && !S.chunks.length) rechunkOwn();
    newLine(true);
    scheduleFit();
    if (S.settings.mode !== "own" || S.chunks.length) focusSink();
  }));
  $("prev").addEventListener("click", () => { newLine(false, "prev"); focusSink(); });
  $("restart").addEventListener("click", () => { newLine(false, "restart"); focusSink(); });
  $("next").addEventListener("click", () => { newLine(false, "next"); focusSink(); });
  $("lvlDown").addEventListener("click", () => changeLevel(-1));
  $("lvlUp").addEventListener("click", () => changeLevel(1));
  $("wordsBtn").addEventListener("click", () => {
    S.settings.words = nextWordCount(S.settings.words);
    saveSettings();
    syncWords();
    newLine(true);
    scheduleFit();
    focusSink();
  });
  $("autoLevel").addEventListener("change", (e) => { S.settings.autoLevel = e.target.checked; saveSettings(); });

  const look = (name) => (e) => {
    S.settings[name] = e.target.checked;
    saveSettings();
    if (S.settings.mode === "own") rechunkOwn();
    newLine(false, "restart");
  };
  $("caps").addEventListener("change", look("caps"));
  $("punct").addEventListener("change", look("punct"));

  $("sizeDown").addEventListener("click", () => { changeSize(-1); focusSink(); });
  $("sizeUp").addEventListener("click", () => { changeSize(1); focusSink(); });
  $("showBoard").addEventListener("change", (e) => {
    S.settings.board = e.target.checked;
    saveSettings();
    renderBoard();
    renderBoardHighlight();
    scheduleFit();
  });
  buildSkinList();
  $("skinIcon").addEventListener("change", (e) => {
    S.settings.skinIcon = e.target.checked;
    saveSettings();
    applySkin(document, S.settings.skin, S.settings.skinIcon);
  });
  document.querySelectorAll('input[name="input"]').forEach((r) => r.addEventListener("change", () => {
    S.settings[inputKey()] = r.value;
    saveSettings();
    renderSettings();
  }));
  $("keyboardSave").addEventListener("click", () => {
    const r = parseKeyboard($("keyboardRows").value);
    if (!r.ok) { say(`Розкладка клавіатури не підійшла: ${r.error}.`, "error"); return; }
    store.save("corneKeyboard", encode(r.payload));
    S.keyboard = r.payload;
    S.translator = makeTranslator();
    renderSettings();
    say("Розкладку клавіатури збережено на цьому пристрої.");
  });

  $("settingsBtn").addEventListener("click", () => toggleSettings());
  $("layoutBtn").addEventListener("click", () => toggleSettings(true));
  $("closeSettings").addEventListener("click", () => toggleSettings(false));
  $("chartsBtn").addEventListener("click", () => toggleCharts());
  $("closeCharts").addEventListener("click", () => toggleCharts(false));
  $("aboutBtn").addEventListener("click", () => toggleAbout());
  $("closeAbout").addEventListener("click", () => toggleAbout(false));
  fillAbout(document);
  document.querySelectorAll("[data-unit]").forEach((b) => b.addEventListener("click", () => {
    S.settings.chartUnit = b.dataset.unit;
    saveSettings();
    renderCharts();
  }));
  $("clearHistory").addEventListener("click", () => {
    if (!window.confirm("Очистити історію прогонів для цієї розкладки на цьому пристрої?")) return;
    S.runs = [];
    store.remove(historyKey());
    renderCharts();
  });

  $("keepTest").addEventListener("click", () => {
    store.save("layout", S.code);
    S.source = "saved";
    syncHash();
    renderBanner();
    say(`Розкладку «${S.payload.n}» збережено на цьому пристрої.`);
  });
  $("backDefault").addEventListener("click", () => { S.offer = null; setLayout(...baseLayout()); syncHash(); });
  $("copyCode").addEventListener("click", copyCode);
  $("copyCode2").addEventListener("click", copyCode);
  $("copyStats").addEventListener("click", copyStats);
  $("takeStats").addEventListener("click", () => {
    if (S.offer) takeStats(S.offer);
    S.offer = null;
    syncHash();
    renderBanner();
  });
  $("applyCode").addEventListener("click", applyPasted);
  $("resetLayout").addEventListener("click", () => {
    store.remove("layout");
    S.offer = null;
    setLayout(S.data.default, "default");
    syncHash();
    say("Повернуто стандартну розкладку.");
  });
  $("resetCorne").addEventListener("click", () => useBuiltIn(S.data.corne));
  $("pickAnsi").addEventListener("click", () => useBuiltIn(S.data.default));
  $("pickCorne").addEventListener("click", () => useBuiltIn(S.data.corne));
  $("pickCode").addEventListener("click", () => {
    S.ask = false;
    renderBanner();
    toggleSettings(true);
    $("pasteCode").focus();
  });
  $("resetStats").addEventListener("click", () => {
    if (!window.confirm("Стерти статистику літер для цієї розкладки на цьому пристрої (і отриману з інших)?")) return;
    S.stats = {};
    S.imported = {};
    store.remove(`stats.${layoutId(S.payload)}`);
    store.remove(`statsIn.${layoutId(S.payload)}`);
    S.fade = cleanFading(null);      // без статистики схему знову видно повністю
    S.fadeLines = [];
    store.remove(fadingKey());
    renderBoardHighlight();
    renderSettings();
    renderMeta();
  });

  $("ownUse").addEventListener("click", () => useOwn($("ownInput").value));
  $("ownFile").addEventListener("change", async (e) => {
    const file = e.target.files && e.target.files[0];
    if (!file) return;
    if (file.size > 4_000_000) { say("Файл завеликий (до 4 МБ).", "error"); return; }
    const buf = await file.arrayBuffer();
    let text;
    try { text = new TextDecoder("utf-8", { fatal: true }).decode(buf); } catch { text = new TextDecoder("windows-1251").decode(buf); }
    useOwn(text.replace(/^﻿/, ""));
    e.target.value = "";
  });
  $("search").addEventListener("input", () => { syncSearchClear(); renderResults(); });
  $("searchClear").addEventListener("click", () => {
    $("search").value = "";
    syncSearchClear();
    closeResults();
    $("search").focus();
  });
  $("search").addEventListener("click", () => { if ($("search").value.trim() && !resultsOpen()) renderResults(); });
  $("search").addEventListener("keydown", onSearchKey);
  $("results").addEventListener("keydown", onResultsKey);
  document.addEventListener("pointerdown", (e) => {
    if (resultsOpen() && !e.target.closest("#results, #search")) closeResults();
  });
  document.addEventListener("touchmove", (e) => {
    if (resultsOpen() && !e.target.closest("#results")) e.preventDefault();
  }, { passive: false });
  $("ownRow").addEventListener("toggle", scheduleFit);
  window.addEventListener("hashchange", () => applyHash(false));
}

// вбудована розкладка (Звичайна / Corne) як своя: у сховище й в адресу
function useBuiltIn(payload) {
  store.save("layout", encode(payload));
  S.ask = false;
  S.offer = null;
  setLayout(payload, "saved");
  syncHash();
  say(`Розкладка «${payload.n}». Змінити — ⚙ → Розкладка.`);
}

function changeLevel(d) {
  const max = levelCount(S.order) - 1;
  S.settings.level = Math.max(0, Math.min(max, S.settings.level + d));
  S.levelLines = [];
  saveSettings();
  newLine(true);
}

// «10 сл.»: скільки слів у рядку «Слів»
function syncWords() {
  const n = S.settings.words;
  $("wordsBtn").textContent = `${n} сл.`;
  $("wordsBtn").setAttribute("aria-label", `Слів у рядку: ${n}. Натисни, щоб змінити`);
}

function changeSize(d) {
  S.settings.size = Math.max(0, Math.min(SIZES.length - 1, S.settings.size + d));
  saveSettings();
  renderText();
  syncSize();
  scheduleFit();
}

// − A + стоїть праворуч від рівня («Слова») або від «Великі / Розділові» (цитати, свій текст)
function placeSize(mode) {
  const box = $("sizeBox");
  if (isLeveled(mode)) {
    if (box.parentElement !== $("levelRow")) $("levelRow").insertBefore(box, $("letters"));
  } else if (box.parentElement !== $("lookRow")) {
    $("lookRow").appendChild(box);
  }
}

// − A + на головній: розмір тексту й дошки; на межах кнопка неактивна
function syncSize() {
  document.documentElement.style.setProperty("--board-scale", String(0.85 + S.settings.size * 0.05));
  $("sizeDown").disabled = S.settings.size <= 0;
  $("sizeUp").disabled = S.settings.size >= SIZES.length - 1;
}

function toggleSettings(open) {
  const panel = $("settings");
  const show = open ?? panel.hidden;
  panel.hidden = !show;
  if (show) closePanelsExcept("settings");
  if (show) {
    renderSettings();
    panel.scrollIntoView({ block: "start" });
  } else {
    focusSink();
  }
}

// «Про тренажер» (ⓘ): версія, ліцензія, приватність, подяки, посилання на документи
function toggleAbout(open) {
  const panel = $("about");
  const show = open ?? panel.hidden;
  panel.hidden = !show;
  if (show) closePanelsExcept("about");
  $("aboutBtn").setAttribute("aria-expanded", String(show));
  if (show) panel.scrollIntoView({ block: "start" });
  else focusSink();
}

// ---------------------------------------------------------------- старт
async function loadJson(path) {
  const r = await fetch(path, { credentials: "omit", cache: "no-cache" });
  if (!r.ok) throw new Error(path);
  return r.json();
}

function registerWorker() {
  if (!("serviceWorker" in navigator) || !window.isSecureContext) return;
  // Trusted Types (CSP require-trusted-types-for): єдиний дозволений URL воркера
  const policy = window.trustedTypes?.createPolicy("sw", {
    createScriptURL: (u) => { if (u !== "./sw.js") throw new TypeError("sw url"); return u; },
  });
  navigator.serviceWorker.register(policy ? policy.createScriptURL("./sw.js") : "./sw.js", { scope: "./" })
    .catch(() => { /* без офлайну — не біда */ });
}

async function main() {
  if (window.top !== window.self) {     // у чужій рамці не працюємо (frame-ancestors у meta не діє)
    document.body.replaceChildren();
    return;
  }
  loadSettings();
  applySkin(document, S.settings.skin, S.settings.skinIcon);
  try {
    const [def, corne, quotes, corpus] = await Promise.all([
      loadJson("./data/default_layout.json"), loadJson("./data/default_corne.json"),
      loadJson("./data/quotes.json"), loadJson("./data/corpus.json"),
    ]);
    const r = decode(encode(def));
    const rc = decode(encode(corne));
    if (!r.ok || !rc.ok) throw new Error("default layout");
    S.data = {
      default: r.payload,
      corne: rc.payload,
      quotes: Array.isArray(quotes) ? quotes.filter((q) => q && typeof q.text === "string") : [],
      corpus,
    };
  } catch {
    $("text").textContent = "Не вдалося завантажити дані тренажера. Онови сторінку.";
    return;
  }
  S.ws = new WordSource(quoteWords(S.data.quotes), S.data.corpus.bigrams || {});
  bind();
  $("autoLevel").checked = S.settings.autoLevel;
  $("caps").checked = S.settings.caps;
  $("punct").checked = S.settings.punct;
  syncSize();
  const saved = store.str(store.load("ownText", ""), "", MAX_OWN);
  if (saved) {
    S.chunks = textChunks(saved, S.settings.caps, S.settings.punct);
    S.cIdx = Math.min(store.int(store.load("ownIdx", 0), 0, 0, 1e6), Math.max(0, S.chunks.length - 1));
  }
  const h = parseHash(location.hash);
  if (h.L !== null || h.S !== null) applyHash(true);
  else {
    const st = startLayout({ hashLayout: null, saved: savedLayout(), standalone: isStandalone(), def: S.data.default });
    S.ask = st.ask;
    setLayout(st.payload, st.source);
    syncHash();
  }
  // поворот / зміна вікна: перемір раз після серії подій, курсор — знову в рамці
  let resizeTimer = null;
  window.addEventListener("resize", () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => { fitScreen(); placeResults(); placeMore(); if (!$("charts").hidden) renderCharts(); }, 120);
  });
  // iOS у PWA не завжди шле resize при повороті
  window.screen?.orientation?.addEventListener?.("change", () => setTimeout(fitScreen, 200));
  registerWorker();
}

main();
