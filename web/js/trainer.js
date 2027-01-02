// Логіка вправ — дзеркало core/trainer.py: рівні (порядок відкриття літер),
// генератор рядків (слова з цитат + псевдослова за біграмами), сесія, статистика.

import { ALPHABET, WORD_PUNCT } from "./text.js";
import { keysOf, isHomeKey, fingerOf } from "./codec.js";

export const STEP = 2;
export const LINE_CHARS = 55;
const FOCUS_WEIGHT = 4.0;
const WEAK_WEIGHT = 2.0;
export const WEAK_TOP = 3;
const MIN_REAL_WORDS = 12;
const MIN_ELAPSED_S = 1.0;
const PAUSE_S = 3.0;
const PUNCT_AFTER = { ",": 0.10, ".": 0.07 };
const PUNCT_FOCUS = 0.30;
export const MIN_SAMPLES = 15;
const LEVEL_UP_LINES = 3;
const LEVEL_UP_ACCURACY = 95.0;
const LEVEL_UP_SPREAD = 0.2;
const LEVEL_UP_WPM = 40;
export const STAT_FIELDS = ["hits", "misses", "ms", "timed"];
// «Слова»: скільки слів у рядку — одна кнопка-лічильник по колу (core/trainer.py: WORD_COUNTS)
export const WORD_COUNTS = [10, 20, 30, 40, 50];
export const DEFAULT_WORDS = 10;
// історія прогонів (графік «Усі прогони»): записів на розкладку в localStorage
export const HISTORY_MAX = 300;
export const HISTORY_MODES = ["words", "alternation", "rolls", "letters", "classic", "own"];
const MAX_CPM = 3000;
export const CURVE_MAX = 60;   // точок кривої «Останнього прогону» в записі
export const LAST_RUN_EMPTY = "Допиши рядок — тут буде, як мінялась швидкість від слова до слова.";
export const ALL_RUNS_EMPTY = "Кожен дописаний рядок — точка тут.";

const IN_ALPHABET = new Set(ALPHABET);
// «Літери»: що можна вибрати (літери, апостроф, кома, крапка); поєднань поспіль на літеру; частка триграм
export const DRILL_CHARS = [...ALPHABET, ...WORD_PUNCT];
const DRILL_REPEAT = [3, 4];
const DRILL_TRIGRAM = 0.5;

export function choices(rng, items, weights) {
  const total = weights.reduce((a, b) => a + b, 0);
  let r = rng() * total;
  for (let i = 0; i < items.length; i++) {
    r -= weights[i];
    if (r < 0) return items[i];
  }
  return items[items.length - 1];
}

const randint = (rng, a, b) => a + Math.floor(rng() * (b - a + 1));

// детермінований генератор для тестів
export function seeded(seed) {
  let s = seed >>> 0;
  return () => {
    s = (s + 0x6d2b79f5) >>> 0;
    let t = s;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// Порядок літер: домашній ряд (AC.. або ряд 1 на Corne) за частотою, далі решта за частотою разом із , і .,
// у кінці — AltGr-літери, яких нема на власних клавішах. -> {letters, restLen}
export function makeOrder(payload, unigrams) {
  const freq = (ch) => -(unigrams[ch] || 0);
  const byFreq = (a, b) => freq(a) - freq(b);
  const home = new Set();
  const all = new Set();
  keysOf(payload).forEach((key, i) => {
    const ch = payload.b[i];
    if (!IN_ALPHABET.has(ch) && !WORD_PUNCT.includes(ch)) return;
    all.add(ch);
    if (isHomeKey(key, payload.k) && IN_ALPHABET.has(ch)) home.add(ch);
  });
  const homeList = [...home].sort(byFreq);
  const rest = [...all].filter((c) => !home.has(c)).sort(byFreq);
  const letters = [...homeList, ...rest];
  for (const ch of Object.values(payload.g || {})) {
    if (IN_ALPHABET.has(ch) && !letters.includes(ch)) letters.push(ch);
  }
  return { letters, restLen: letters.length - homeList.length };
}

export const levelCount = (order) => 1 + Math.ceil(order.restLen / STEP);

export function lettersAt(order, level) {
  const home = order.letters.length - order.restLen;
  return order.letters.slice(0, Math.min(order.letters.length, home + Math.max(0, level) * STEP));
}

// Що затінити на клавіші з літерами base / alt (AltGr), поки відкрито не всі літери: "key" — усю клавішу,
// "alt" — лише AltGr-літеру, "main" — лише основну, null — нічого (і на останньому рівні теж).
export function keyShade(base, alt, order, level) {
  const open = lettersAt(order, level);
  if (open.length === order.letters.length) return null;
  const main = open.includes(base);
  if (!alt) return main ? null : "key";
  const second = open.includes(alt);
  if (main) return second ? null : "alt";
  return second ? "main" : "key";
}

export class WordSource {
  constructor(words, bigrams, rng = Math.random) {
    this.words = words;        // Map слово -> к-сть (з цитат)
    this.bigrams = bigrams;    // 'аб' -> к-сть
    this.rng = rng;
  }

  real(allowed) {
    const out = [];
    for (const [w, n] of this.words) if ([...w].every((c) => allowed.has(c))) out.push([w, n]);
    return out;
  }

  // start — готовий початок (пара «Перекатів»)
  pseudoWord(allowed, focus = null, start = "") {
    const letters = [...allowed].filter((c) => c !== "'" && !WORD_PUNCT.includes(c)).sort();
    if (!letters.length) return "";
    const length = Math.max(randint(this.rng, 3, 7), start.length + 1);
    let word = start || (focus && letters.includes(focus) && this.rng() < 0.5 ? focus : null);
    if (word === null) word = choices(this.rng, letters, letters.map((c) => (this.bigrams[" " + c] || 0) + 1));
    while (word.length < length) {
      const last = word[word.length - 1];
      let next = letters.map((c) => (this.bigrams[last + c] || 0) + 1);
      if (word.length >= 2 && word[word.length - 2] === last) next = next.map((n, i) => (letters[i] === last ? 0 : n));
      word += choices(this.rng, letters, next);
    }
    return word;
  }

  // words — рівно стільки слів (режим «Слова», кнопка «10 сл.»); null — до chars знаків, як раніше
  line(allowedList, focus = null, chars = LINE_CHARS, weak = [], words = null) {
    const allowed = new Set(allowedList);
    const weakSet = new Set(weak);
    const marks = Object.entries(PUNCT_AFTER).filter(([m]) => allowed.has(m))
      .map(([m, p]) => [m, m === focus || weakSet.has(m) ? PUNCT_FOCUS : p]);
    const weighted = this.real(allowed).map(([w, n]) => [w, n
      * (focus && w.includes(focus) ? FOCUS_WEIGHT : 1)
      * ([...w].some((c) => weakSet.has(c)) ? WEAK_WEIGHT : 1)]);
    const out = [];
    let length = 0;
    let last = null;
    let guard = 0;
    const more = () => (words ? out.length < words : length < chars);
    while (more() && guard++ < 1000) {
      const useReal = weighted.length && (weighted.length >= MIN_REAL_WORDS || this.rng() < 0.3);
      let w = useReal ? choices(this.rng, weighted.map((x) => x[0]), weighted.map((x) => x[1]))
        : this.pseudoWord(allowed, focus);
      if (!w) break;
      if (w === last && weighted.length > 1) continue;
      last = w;
      for (const [m, p] of marks) {
        if (this.rng() < p) { w += m; break; }
      }
      out.push(w);
      length += w.length + 1;
    }
    return out.join(" ");
  }

  // Псевдослово 3–7 літер, кожна наступна — на іншій руці; усі відкриті на одній руці — як pseudoWord
  alternatingWord(allowed, fingers, focus = null) {
    const letters = [...allowed].filter((c) => c !== "'" && !WORD_PUNCT.includes(c) && fingers.has(c)).sort();
    if (new Set(letters.map((c) => fingers.get(c)[0])).size < 2) return this.pseudoWord(allowed, focus);
    const length = randint(this.rng, 3, 7);
    let word = focus && letters.includes(focus) && this.rng() < 0.5 ? focus
      : choices(this.rng, letters, letters.map((c) => (this.bigrams[" " + c] || 0) + 1));
    while (word.length < length) {
      const last = word[word.length - 1];
      const other = letters.filter((c) => fingers.get(c)[0] !== fingers.get(last)[0]);
      word += choices(this.rng, other, other.map((c) => (this.bigrams[last + c] || 0) + 1));
    }
    return word;
  }

  // «Чергування»: справжні слова з чергуванням рук (частіші — частіше, з новою літерою — ×FOCUS_WEIGHT),
  // поки таких мало — і псевдослова зі строгим чергуванням. Дзеркало WordSource.alternation_line.
  alternationLine(allowedList, fingers, focus = null, chars = LINE_CHARS) {
    const allowed = new Set(allowedList);
    const real = alternationWords(this.words, fingers, allowed)
      .map(([w, n]) => [w, Math.sqrt(n) * (focus && w.includes(focus) ? FOCUS_WEIGHT : 1)]);
    const out = [];
    let length = 0;
    let last = null;
    let guard = 0;
    while (length < chars && guard++ < 1000) {
      const w = real.length && (real.length >= MIN_REAL_WORDS || this.rng() < 0.3)
        ? choices(this.rng, real.map((x) => x[0]), real.map((x) => x[1]))
        : this.alternatingWord(allowed, fingers, focus);
      if (!w) break;
      if (w === last && real.length > 1) continue;
      last = w;
      out.push(w);
      length += w.length + 1;
    }
    return out.join(" ");
  }

  // «Перекати»: на кожну вибрану (за вагою) пару — 2–3 слова поспіль, у яких вона є
  // (з цитат; нема — псевдослово, що з неї починається). Дзеркало WordSource.ngram_line.
  ngramLine(targets, allowedList, chars = LINE_CHARS) {
    const allowed = new Set(allowedList);
    const real = this.real(allowed);
    const byTarget = new Map(targets.map(([t]) => [t, real.filter(([w]) => w.includes(t))]));
    const out = [];
    let length = 0;
    let last = null;
    let guard = 0;
    while (length < chars && targets.length && guard++ < 1000) {
      const t = choices(this.rng, targets.map((x) => x[0]), targets.map((x) => x[1]));
      if (t === last && targets.length > 1) continue;
      last = t;
      const words = byTarget.get(t);
      for (let i = randint(this.rng, REPEAT[0], REPEAT[1]); i > 0; i--) {
        const w = words.length && this.rng() < 0.8
          ? choices(this.rng, words.map((x) => x[0]), words.map((x) => Math.sqrt(x[1])))
          : this.pseudoWord(allowed, null, t);
        out.push(w);
        length += w.length + 1;
      }
    }
    return out.join(" ");
  }

  // Випадкова бі/триграма з letter; сусіди — за коренем частоти біграм (+1: рідкісні теж можливі).
  // Дзеркало WordSource.drill_gram: , . — наприкінці, апостроф — не на початку.
  drillGram(letter, fillers, length) {
    let at = WORD_PUNCT.includes(letter) ? length - 1 : randint(this.rng, letter === "'" ? 1 : 0, length - 1);
    let gram = letter;
    const pick = (pair) => choices(this.rng, fillers, fillers.map((c) => Math.sqrt((this.bigrams[pair(c)] || 0) + 1)));
    while (gram.length < length) {
      if (at > 0) {
        gram = pick((c) => c + gram[0]) + gram;
        at -= 1;
      } else {
        gram += pick((c) => gram[gram.length - 1] + c);
      }
    }
    return gram;
  }

  // «Літери»: по 3–4 бі/триграми поспіль на кожну вибрану літеру, у кожній — рівно одна з вибраних
  // (вибрано всі — решта знаків з усіх). Дзеркало WordSource.letter_drill_line.
  letterDrillLine(chosen, allowedList, chars = LINE_CHARS) {
    const letters = [...new Set(chosen)].filter((c) => DRILL_CHARS.includes(c));
    const base = [...new Set(allowedList)].filter((c) => IN_ALPHABET.has(c) && c !== "'").sort();
    if (!letters.length || !base.length) return "";
    const rest = base.filter((c) => !letters.includes(c));
    const fillers = rest.length ? rest : base;
    for (let i = letters.length - 1; i > 0; i--) {
      const j = randint(this.rng, 0, i);
      [letters[i], letters[j]] = [letters[j], letters[i]];
    }
    const out = [];
    let length = 0;
    for (let i = 0; length < chars; i++) {
      for (let k = randint(this.rng, ...DRILL_REPEAT); k > 0; k--) {
        const gram = this.drillGram(letters[i % letters.length], fillers, this.rng() < DRILL_TRIGRAM ? 3 : 2);
        out.push(gram);
        length += gram.length + 1;
      }
    }
    return out.join(" ");
  }
}

// ---------------------------------------------------------------- «Чергування» і «Перекати»
export const ALT_MIN_SHARE = 0.75;   // частка пар різними руками
export const ALT_MIN_LEN = 3;
export const ROLL_TOP = 12;
const REPEAT = [2, 3];

// літера -> [рука, палець 1..4, ряд]; AltGr-літера — як її базова клавіша. Дзеркало trainer.key_fingers
export function keyFingers(payload) {
  const out = new Map();
  keysOf(payload).forEach((key, i) => {
    const ch = payload.b[i];
    const f = fingerOf(key, payload.k);
    if (f && (IN_ALPHABET.has(ch) || WORD_PUNCT.includes(ch))) out.set(ch, f);
  });
  for (const [base, ch] of Object.entries(payload.g || {})) {
    if (IN_ALPHABET.has(ch) && !out.has(ch) && out.has(base)) out.set(ch, out.get(base));
  }
  return out;
}

export function isAlternation(pair, fingers) {
  const a = fingers.get(pair[0]);
  const b = fingers.get(pair[1]);
  return Boolean(a && b) && a[0] !== b[0];
}

// перекат: одна рука, сусідні пальці (в обидва боки), без перескоку через ряд (нижній <-> верхній)
export const ROLL_MAX_ROWS = 2;
export function isRoll(pair, fingers) {
  const a = fingers.get(pair[0]);
  const b = fingers.get(pair[1]);
  return Boolean(a && b) && a[0] === b[0] && Math.abs(a[1] - b[1]) === 1
    && Math.abs(a[2] - b[2]) < ROLL_MAX_ROWS;
}

export function alternationShare(word, fingers) {
  const n = word.length - 1;
  if (n < 1) return 0;
  let k = 0;
  for (let i = 0; i < n; i++) if (isAlternation(word.slice(i, i + 2), fingers)) k += 1;
  return k / n;
}

export function alternationWords(words, fingers, allowedList) {
  const allowed = new Set(allowedList);
  const out = [];
  for (const [w, n] of words) {
    if (w.length >= ALT_MIN_LEN && [...w].every((c) => allowed.has(c))
      && alternationShare(w, fingers) >= ALT_MIN_SHARE) out.push([w, n]);
  }
  return out;
}

// найчастіші в корпусі пари-перекати з відкритих літер: [[пара, вага]], ваги в сумі 1
export function rollTargets(bigrams, fingers, allowedList, top = ROLL_TOP) {
  const allowed = new Set([...allowedList].filter((c) => c !== "'" && !WORD_PUNCT.includes(c)));
  const rolls = Object.entries(bigrams)
    .filter(([p]) => p.length === 2 && allowed.has(p[0]) && allowed.has(p[1]) && isRoll(p, fingers))
    .sort((a, b) => b[1] - a[1]).slice(0, top);
  const weights = rolls.map(([, n]) => Math.sqrt(n));
  const total = weights.reduce((a, b) => a + b, 0) || 1;
  return rolls.map(([p], i) => [p, weights[i] / total]);
}

// ---------------------------------------------------------------- сесія
export class Session {
  constructor(text) {
    this.text = [...text];
    this.pos = 0;
    this.errors = 0;
    this.wrongAt = new Set();
    this.hits = {};
    this.misses = {};
    this.timeMs = {};
    this.timed = {};
    this.started = null;
    this.finished = null;
    this.lastOk = null;
    this.stamps = [];       // час (с) кожного правильного натискання: stamps.length === pos
  }

  get done() { return this.pos >= this.text.length; }

  // now — секунди. true — правильний символ (курсор далі); неправильний — курсор стоїть
  type(ch, now) {
    if (this.done) return false;
    if (this.started === null) this.started = now;
    const want = this.text[this.pos];
    if (ch === want) {
      if (ch !== " ") {
        const key = ch.toLowerCase();
        if (!this.wrongAt.has(this.pos)) this.hits[key] = (this.hits[key] || 0) + 1;
        if (this.lastOk !== null && !this.wrongAt.has(this.pos) && now - this.lastOk <= PAUSE_S) {
          this.timeMs[key] = (this.timeMs[key] || 0) + 1000 * (now - this.lastOk);
          this.timed[key] = (this.timed[key] || 0) + 1;
        }
      }
      this.lastOk = now;
      this.stamps.push(now);
      this.pos += 1;
      if (this.done) this.finished = now;
      return true;
    }
    this.errors += 1;
    if (!this.wrongAt.has(this.pos) && want !== " ") {
      const key = want.toLowerCase();
      this.misses[key] = (this.misses[key] || 0) + 1;
    }
    this.wrongAt.add(this.pos);
    return false;
  }

  // правильно набраних знаків за хвилину
  cpm(now) {
    if (this.started === null || this.pos < 2) return 0;
    const elapsed = (this.finished ?? now) - this.started;
    return elapsed >= MIN_ELAPSED_S ? (60 * (this.pos - 1)) / elapsed : 0;
  }

  // слів за хвилину: зн/хв × слів / знаків рядка (дзеркало Session.wpm)
  wpm(now) {
    const words = wordCount(this.text);
    return words ? (this.cpm(now) * words) / this.text.length : 0;
  }

  accuracy() {
    const total = this.pos + this.errors;
    return total ? (100 * this.pos) / total : 100;
  }
}

// наступна кількість слів по колу 10 → 20 → … → 50 → 10; невідоме — 10
export function nextWordCount(n) {
  const i = WORD_COUNTS.indexOf(n);
  return i < 0 ? DEFAULT_WORDS : WORD_COUNTS[(i + 1) % WORD_COUNTS.length];
}

// ---------------------------------------------------------------- графіки
const round1 = (x) => Math.round(x * 10) / 10;

// Графік «Останній прогін»: зн/хв по словах. Межі — пробіли (пробіл належить слову перед ним) і останній
// набраний знак; час від першого знака. Дзеркало core/trainer.speed_curve.
export function speedCurve(text, stamps) {
  const chars = [...text];
  const typed = stamps.length;
  if (typed < 2) return [];
  const bounds = [];
  chars.forEach((c, i) => { if (c === " " && i < typed) bounds.push(i); });
  if (bounds[bounds.length - 1] !== typed - 1) bounds.push(typed - 1);
  const out = [];
  let prev = 0;
  for (const b of bounds) {
    const n = b - prev;
    const dt = stamps[b] - stamps[prev];
    if (n >= 1 && dt >= 0.05) out.push(round1((60 * n) / dt));
    prev = b;
  }
  return out;
}

// слів у тексті (між пробілами; як str.split() у Python); text — рядок або масив символів (Session.text)
export const wordCount = (text) => (Array.isArray(text) ? text.join("") : text).split(/\s+/).filter(Boolean).length;

export const WORD_CHARS = 6;   // знаків на слово з пробілом — для старих записів без w
export const UNITS = { cpm: "зн/хв", wpm: "сл/хв" };

// запис історії: дописаний рядок; i — номер прогону (nextRunIndex), curve — speedCurve рядка, words — слів у рядку
export function historyRecord(t, cpm, acc, mode, n, curve = [], i = 1, words = 0) {
  const rec = { i, t: Math.floor(t), cpm: round1(cpm), acc: round1(acc), mode, n, c: curve.slice(0, CURVE_MAX).map(round1) };
  if (words >= 1 && words <= n) rec.w = words;
  return rec;
}

// зн/хв × це = сл/хв прогону (дзеркало history.wpm_factor)
export const wpmFactor = (rec) => (rec.w && rec.n ? rec.w / rec.n : 1 / WORD_CHARS);
export const runSpeed = (rec, unit = "cpm") => (unit === "wpm" ? rec.cpm * wpmFactor(rec) : rec.cpm);
export function runCurve(rec, unit = "cpm") {
  const f = unit === "wpm" ? wpmFactor(rec) : 1;
  return (rec.c || []).map((v) => v * f);
}

// номер наступного прогону: найбільший наявний + 1
export function nextRunIndex(runs) {
  return runs.reduce((m, r) => Math.max(m, r.i), 0) + 1;
}

export function runByIndex(runs, i) {
  return runs.find((r) => r.i === i) ?? null;
}

// підписи графіків — ті самі рядки, що core/trainer.py last_run_caption / all_runs_caption
export function lastRunCaption(rec, unit = "cpm") {
  if (!rec || !rec.c || !rec.c.length) return LAST_RUN_EMPTY;
  const c = runCurve(rec, unit);
  return `Прогін №${rec.i} · слів ${c.length} · рядок ${Math.round(runSpeed(rec, unit))} · найшвидше ${Math.round(Math.max(...c))}`
    + ` · найповільніше ${Math.round(Math.min(...c))} ${UNITS[unit]}`;
}

export function allRunsCaption(runs, k = 10, unit = "cpm") {
  if (!runs.length) return ALL_RUNS_EMPTY;
  const s = runsSummary(runs.map((r) => runSpeed(r, unit)), k);
  return `Прогонів: ${s.count} (№${runs[0].i}–${runs[runs.length - 1].i}) · середнє ${Math.round(s.mean)}`
    + ` (останні ${Math.min(k, s.count)}) · найкраще ${Math.round(s.best)} ${UNITS[unit]}`;
}

// Історія зі сховища — недовірена: лише записи {i, t, cpm, acc, mode, n, c[, w]} з правильними типами, останні HISTORY_MAX
// (i — ціле ≥ 1; бита крива c — порожня, запис лишається; w — слів 1..n, бите — без w)
export function cleanHistory(data) {
  if (!Array.isArray(data)) return [];
  const num = (v, hi) => typeof v === "number" && Number.isFinite(v) && v >= 0 && v <= hi;
  const out = [];
  for (const r of data) {
    if (!r || typeof r !== "object" || Array.isArray(r)) continue;
    if (!Number.isInteger(r.i) || r.i < 1 || !Number.isInteger(r.t) || r.t < 0 || !num(r.cpm, MAX_CPM) || !num(r.acc, 100)
      || !HISTORY_MODES.includes(r.mode) || !Number.isInteger(r.n) || r.n < 0) continue;
    const c = Array.isArray(r.c) && r.c.length <= CURVE_MAX && r.c.every((v) => num(v, MAX_CPM)) ? r.c.map(round1) : [];
    const rec = { i: r.i, t: r.t, cpm: round1(r.cpm), acc: round1(r.acc), mode: r.mode, n: r.n, c };
    if (Number.isInteger(r.w) && r.w >= 1 && r.w <= r.n) rec.w = r.w;
    out.push(rec);
  }
  return out.slice(-HISTORY_MAX);
}

// ковзне середнє останніх k (тонка лінія на «Усі прогони»)
export function movingAverage(values, k = 10) {
  let sum = 0;
  return values.map((v, i) => {
    sum += v;
    if (i >= k) sum -= values[i - k];
    return sum / Math.min(i + 1, k);
  });
}

// підпис «Усі прогони»: {count, mean (останні 10), best}
export function runsSummary(values, k = 10) {
  const last = values.slice(-k);
  return {
    count: values.length,
    mean: last.length ? last.reduce((a, b) => a + b, 0) / last.length : 0,
    best: values.length ? Math.max(...values) : 0,
  };
}

// ---------------------------------------------------------------- статистика
// Дані зі сховища — недовірені: лише {літера: {hits, misses, ms, timed}} зі скінченних чисел ≥ 0
export function cleanStats(data) {
  const out = {};
  if (!data || typeof data !== "object" || Array.isArray(data)) return out;
  for (const [ch, rec] of Object.entries(data)) {
    if ([...ch].length !== 1 || !rec || typeof rec !== "object") continue;
    const clean = {};
    let ok = true;
    for (const f of STAT_FIELDS) {
      const v = rec[f] ?? 0;
      if (typeof v !== "number" || !Number.isFinite(v) || v < 0) { ok = false; break; }
      clean[f] = v;
    }
    if (ok) out[ch] = clean;
  }
  return out;
}

export function mergeStats(stats, session) {
  const chars = new Set([...Object.keys(session.hits), ...Object.keys(session.misses)]);
  for (const ch of chars) {
    const rec = stats[ch] || (stats[ch] = { hits: 0, misses: 0, ms: 0, timed: 0 });
    rec.hits += session.hits[ch] || 0;
    rec.misses += session.misses[ch] || 0;
    rec.ms += Math.round(session.timeMs[ch] || 0);
    rec.timed += session.timed[ch] || 0;
  }
  return stats;
}

// найслабші: [[літера, точність %, середній мс | null]] від найгіршої
export function weakLetters(stats, letters = null, n = 5) {
  const out = [];
  for (const [ch, rec] of Object.entries(stats)) {
    if (letters && !letters.includes(ch)) continue;
    const total = (rec.hits || 0) + (rec.misses || 0);
    if (total < MIN_SAMPLES || ch === " ") continue;
    out.push([ch, (100 * (rec.hits || 0)) / total, rec.timed ? rec.ms / rec.timed : null]);
  }
  const slow = out.map((x) => x[2]).filter((x) => x !== null).sort((a, b) => a - b);
  const median = slow.length ? slow[Math.floor(slow.length / 2)] : 1;
  const score = (x) => (100 - x[1]) + (x[2] ? 10 * (x[2] / median - 1) : 0);
  return out.sort((a, b) => score(b) - score(a)).slice(0, n);
}

// «Сам підвищуй»: останні 3 рядки рівня [зн/хв, точність, сл/хв] з точністю ≥ 95% і стабільною швидкістю,
// в середньому ≥ 40 сл/хв
export function shouldLevelUp(lines) {
  if (lines.length < LEVEL_UP_LINES) return false;
  const last = lines.slice(-LEVEL_UP_LINES);
  const cpms = last.map((x) => x[0]);
  const mean = cpms.reduce((a, b) => a + b, 0) / cpms.length;
  return last.every((x) => x[1] >= LEVEL_UP_ACCURACY) && mean > 0
    && last.reduce((a, x) => a + x[2], 0) / last.length >= LEVEL_UP_WPM
    && (Math.max(...cpms) - Math.min(...cpms)) / mean <= LEVEL_UP_SPREAD;
}

// цитата, яку можна набрати літерами розкладки (не та сама, що щойно)
export function pickQuote(quotes, textOf, letters, rng, last = null) {
  const allowed = new Set([...letters, " "]);
  let ok = quotes.filter((q) => [...textOf(q)].every((c) => allowed.has(c)));
  if (ok.length > 1 && last) ok = ok.filter((q) => q !== last);
  return ok.length ? ok[Math.floor(rng() * ok.length)] : null;
}
