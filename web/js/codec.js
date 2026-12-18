// Код розкладки (формат v1, docs/WEB_TRAINER.md) — дзеркало core/layout_codec.py.
// Будь-хто може скласти будь-яке посилання, тож усе з URL і сховища — недовірене:
// decode() перевіряє кожне поле, а показуємо лише через textContent.

export const VERSION = 1;
export const KEYS = [
  ...Array.from({ length: 12 }, (_, i) => `AD${String(i + 1).padStart(2, "0")}`),
  ...Array.from({ length: 11 }, (_, i) => `AC${String(i + 1).padStart(2, "0")}`),
  ...Array.from({ length: 10 }, (_, i) => `AB${String(i + 1).padStart(2, "0")}`),
  "BKSL", "TLDE",
];
// ISO (звичайна європейська, `"k":"generic_105_iso"`): `b` — 36 символів, KEYS + LSGT (102-га клавіша
// між лівим Shift і Z); \ (BKSL) — у домашньому ряду. Решта — як у звичайної.
export const ISO = "generic_105_iso";
export const ISO_KEYS = [...KEYS, "LSGT"];
// Corne (спліт 3x6+3, `"k":"corne_42"`): `b` — 34 символи в порядку CORNE_IDS (id позицій
// config/geometry.json layouts.corne_42.positions без role "mod"). Ключі keymap — `P<id>`.
export const CORNE = "corne_42";
export const CORNE_IDS = [...Array.from({ length: 32 }, (_, i) => i), 38, 39];
// [id, ряд, колонка, рука] — як у geometry.json (права рука: col 1 — біля центру, 6 — крайня)
export const CORNE_GRID = [
  [0, 0, 1, "L"], [1, 0, 2, "L"], [2, 0, 3, "L"], [3, 0, 4, "L"], [4, 0, 5, "L"],
  [5, 1, 0, "L"], [6, 1, 1, "L"], [7, 1, 2, "L"], [8, 1, 3, "L"], [9, 1, 4, "L"], [10, 1, 5, "L"],
  [11, 2, 1, "L"], [12, 2, 2, "L"], [13, 2, 3, "L"], [14, 2, 4, "L"], [15, 2, 5, "L"],
  [16, 0, 1, "R"], [17, 0, 2, "R"], [18, 0, 3, "R"], [19, 0, 4, "R"], [20, 0, 5, "R"],
  [21, 1, 1, "R"], [22, 1, 2, "R"], [23, 1, 3, "R"], [24, 1, 4, "R"], [25, 1, 5, "R"],
  [26, 2, 1, "R"], [27, 2, 2, "R"], [28, 2, 3, "R"], [29, 2, 4, "R"], [30, 2, 5, "R"],
  [31, 1, 6, "R"], [38, 2, 0, "L"], [39, 2, 6, "R"],
].map(([id, row, col, hand]) => ({ id, row, col, hand }));
// великі пальці (ряд 3, без літер): пробіл — id 36 («CE», ␣), ⌫ — id 33 («SPA»), як uiux/render.py
export const CORNE_THUMBS = [
  [32, 3, "L", ""], [33, 4, "L", "⌫"], [34, 5, "L", ""], [35, 1, "R", ""], [36, 2, "R", "␣"], [37, 3, "R", ""],
].map(([id, col, hand, label]) => ({ id, row: 3, col, hand, label }));
export const CORNE_SPACE = 36;
const CORNE_KEYS = CORNE_IDS.map((id) => `P${id}`);
const CORNE_HOME = new Set(CORNE_GRID.filter((p) => p.row === 1).map((p) => `P${p.id}`));
const CORNE_SHIFT = { ",": ".", "'": "ʼ" };   // прошивка: кома/крапка на одній клавіші

export const isCorne = (payload) => payload?.k === CORNE;
export const isIso = (payload) => payload?.k === ISO;

// Рука, палець і ряд клавіші (1 мізинець, 2 безіменний, 3 середній, 4 вказівний) — як `finger` у geometry.json
// (тест звіряє з vectors.fingers). Звичайна: за номером колонки xkb; Corne: за колонкою CORNE_GRID.
const STD_FINGER = [0, 1, 2, 3, 4, 4, 4, 4, 3, 2, 1, 1, 1];          // колонка 1..12
const STD_ROW = { D: 0, C: 1, B: 2 };                                // AD / AC / AB — ряд як у geometry.json
const CORNE_FINGER = { L: [1, 1, 2, 3, 4, 4], R: [0, 4, 4, 3, 2, 1, 1] };   // колонка 0..5 / 1..6
const CORNE_BY_KEY = new Map(CORNE_GRID.map((p) => [`P${p.id}`, p]));
// kind — `k` коду: на ISO \ (BKSL) — у домашньому ряду.
export function fingerOf(key, kind) {
  if (key === "TLDE") return ["L", 1, -1];
  if (key === "BKSL") return ["R", 1, kind === ISO ? 1 : 0];
  if (key === "LSGT") return ["L", 1, 2];
  const p = CORNE_BY_KEY.get(key);
  if (p) return [p.hand, CORNE_FINGER[p.hand][p.col], p.row];
  const col = Number(key.slice(2));
  return /^A[DCB]\d\d$/.test(key) && col >= 1 && col <= 12
    ? [col <= 5 ? "L" : "R", STD_FINGER[col], STD_ROW[key[1]]] : null;
}
// назви клавіш у порядку `b`: xkb (звичайна, ISO) або P<id> (Corne)
export const keysOf = (payload) => (isCorne(payload) ? CORNE_KEYS : isIso(payload) ? ISO_KEYS : KEYS);
// домашній ряд: AC.. (звичайна; ISO — ще й BKSL) або ряд 1 (Corne)
export const isHomeKey = (key, kind) => key.startsWith("AC") || CORNE_HOME.has(key) || (kind === ISO && key === "BKSL");

export const MAX_CODE = 2048;
export const MAX_NAME = 32;
export const MAX_ALTGR = 12;

// xkb-назва -> KeyboardEvent.code (фізична клавіша, не залежить від розкладки ОС)
export const XKB_TO_CODE = {
  BKSL: "Backslash", TLDE: "Backquote", LSGT: "IntlBackslash",
  AD11: "BracketLeft", AD12: "BracketRight", AC10: "Semicolon", AC11: "Quote",
  AB08: "Comma", AB09: "Period", AB10: "Slash", AE11: "Minus", AE12: "Equal",
};
"QWERTYUIOP".split("").forEach((c, i) => { XKB_TO_CODE[`AD${String(i + 1).padStart(2, "0")}`] = `Key${c}`; });
"ASDFGHJKL".split("").forEach((c, i) => { XKB_TO_CODE[`AC0${i + 1}`] = `Key${c}`; });
"ZXCVBNM".split("").forEach((c, i) => { XKB_TO_CODE[`AB0${i + 1}`] = `Key${c}`; });
"1234567890".split("").forEach((c, i) => { XKB_TO_CODE[`AE${String(i + 1).padStart(2, "0")}`] = `Digit${c}`; });
export const CODE_TO_XKB = Object.fromEntries(Object.entries(XKB_TO_CODE).map(([k, v]) => [v, k]));

// як core/export.py: цифровий ряд Ukrainian (Enhanced), Shift розділових, Shift+AltGr
export const NUMBER_ROW = {
  AE01: ["1", "!"], AE02: ["2", '"'], AE03: ["3", "№"], AE04: ["4", ";", "₴"],
  AE05: ["5", "%"], AE06: ["6", ":"], AE07: ["7", "?"], AE08: ["8", "*"],
  AE09: ["9", "("], AE10: ["0", ")"], AE11: ["-", "_"], AE12: ["=", "+"],
};
const PUNCT_SHIFT = { ",": ";", ".": ":", "'": "ʼ", "/": "?", "\\": "/" };
const ALTGR_SHIFT = { "'": "ʼ" };

const BAD_SYMBOL = /[\p{C}\p{Z}\p{M}]/u;          // керівні, bidi, zero-width, пробіли, комбіновані
const NAME_OK = /^[\p{L}\p{N} '’ʼ._()+\-]+$/u;   // білий список: без < > & " ` і керівних

class CodecError extends Error {}

function isSymbol(ch) {
  return typeof ch === "string" && [...ch].length === 1 && !BAD_SYMBOL.test(ch);
}

const isPlainObject = (x) => x !== null && typeof x === "object" && !Array.isArray(x)
  && Object.getPrototypeOf(x) === Object.prototype;

export function validate(data) {
  if (!isPlainObject(data) || Object.keys(data).some((k) => !["v", "n", "k", "b", "g"].includes(k))) {
    throw new CodecError("це не код розкладки");
  }
  if (data.v !== VERSION) throw new CodecError("код іншої версії — онови тренажер або десктоп");
  if (data.k !== undefined && data.k !== CORNE && data.k !== ISO) throw new CodecError("невідома клавіатура");
  const n = data.n;
  if (typeof n !== "string" || [...n].length < 1 || [...n].length > MAX_NAME || !NAME_OK.test(n) || n !== n.trim()) {
    throw new CodecError("назва розкладки некоректна");
  }
  const b = data.b;
  const count = keysOf(data).length;
  if (!Array.isArray(b) || b.length !== count) throw new CodecError(`має бути рівно ${count} клавіш`);
  if (!b.every(isSymbol)) throw new CodecError("на клавіші має бути рівно один видимий символ");
  if (new Set(b).size !== b.length) throw new CodecError("той самий символ на двох клавішах");
  const g = data.g === undefined ? {} : data.g;
  if (!isPlainObject(g) || Object.keys(g).length > MAX_ALTGR) throw new CodecError("биті AltGr-символи");
  for (const [k, v] of Object.entries(g)) {
    if (!b.includes(k) || !isSymbol(v)) throw new CodecError("биті AltGr-символи");
  }
  return data;
}

function toBase64Url(bytes) {
  let bin = "";
  for (const x of bytes) bin += String.fromCharCode(x);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function encode(payload) {
  validate(payload);
  // той самий порядок полів, що й у Python (v, n, k, b, g) — код байт-у-байт
  const obj = { v: payload.v, n: payload.n };
  if (payload.k !== undefined) obj.k = payload.k;
  obj.b = payload.b;
  if (payload.g !== undefined) obj.g = payload.g;
  return toBase64Url(new TextEncoder().encode(JSON.stringify(obj)));
}

// -> {ok: true, payload} | {ok: false, error}
export function decode(code) {
  try {
    if (typeof code !== "string" || !code || code.length > MAX_CODE) throw new CodecError("код порожній або задовгий");
    if (!/^[A-Za-z0-9_-]+$/.test(code)) throw new CodecError("у коді зайві символи");
    if (code.length % 4 === 1) throw new CodecError("код пошкоджений");
    let bin;
    try {
      bin = atob(code.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (code.length % 4)) % 4));
    } catch { throw new CodecError("код пошкоджений"); }
    const bytes = Uint8Array.from(bin, (c) => c.charCodeAt(0));
    let data;
    try {
      data = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
    } catch { throw new CodecError("код пошкоджений"); }
    return { ok: true, payload: validate(data) };
  } catch (e) {
    if (e instanceof CodecError) return { ok: false, error: e.message };
    return { ok: false, error: "код пошкоджений" };
  }
}

function upper(ch) {
  const up = ch.toUpperCase();
  return [...up].length === 1 ? up : ch;
}

function shifted(ch) {
  return /\p{L}/u.test(ch) ? upper(ch) : (PUNCT_SHIFT[ch] ?? ch);
}

// {xkb: [без модифікатора, Shift, AltGr, Shift+AltGr]} — як core/export.keymap.
// Corne: {P<id>: …} без цифрового ряду; Shift — велика літера, `,` -> `.`, `'` -> `ʼ`.
export function keymap(payload) {
  const out = {};
  const corne = isCorne(payload);
  if (!corne) for (const [k, levels] of Object.entries(NUMBER_ROW)) out[k] = [...levels, null, null].slice(0, 4);
  const g = payload.g || {};
  keysOf(payload).forEach((key, i) => {
    const ch = payload.b[i];
    const third = g[ch] ?? null;
    const fourth = third ? (ALTGR_SHIFT[third] ?? upper(third)) : null;
    const shift = corne ? (/\p{L}/u.test(ch) ? upper(ch) : (CORNE_SHIFT[ch] ?? ch)) : shifted(ch);
    out[key] = [ch, shift, third, fourth];
  });
  return out;
}

// стабільний ідентифікатор вмісту розкладки (ключ статистики): FNV-1a 32 біт.
// Без `k` — як і раніше (збережена статистика не губиться); з `k` — клавіатура теж у хеші.
export function layoutId(payload) {
  const parts = [payload.b, Object.entries(payload.g || {}).sort()];
  if (payload.k !== undefined) parts.push(payload.k);
  const s = JSON.stringify(parts);
  let h = 0x811c9dc5;
  for (const x of new TextEncoder().encode(s)) {
    h ^= x;
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return h.toString(16).padStart(8, "0");
}

// ---------------------------------------------------------------- статистика
// {"v":1,"t":"s","d":"<пристрій 8 hex>","n":"<підпис>","s":{"а":[hits,misses,ms,timed],...}}
// Кожен пристрій передає лише свої натискання; одержувач тримає їх окремо за `d` і замінює
// при повторному імпорті — туди-назад нічого не подвоюється (як core/layout_codec.py).
export const STATS_CHARS = "абвгґдеєжзиіїйклмнопрстуфхцчшщьюя',.";
export const MAX_STATS_CODE = 4096;
const MAX_COUNT = 1e9;
const FIELDS = ["hits", "misses", "ms", "timed"];

export function validateStats(data) {
  const keys = isPlainObject(data) ? Object.keys(data).sort().join(",") : "";
  if (keys !== "d,n,s,t,v" || data.t !== "s") throw new CodecError("це не код статистики");
  if (data.v !== VERSION) throw new CodecError("код іншої версії — онови тренажер або десктоп");
  if (typeof data.d !== "string" || !/^[0-9a-f]{8}$/.test(data.d)) throw new CodecError("биті дані пристрою");
  const n = data.n;
  if (typeof n !== "string" || [...n].length < 1 || [...n].length > MAX_NAME || !NAME_OK.test(n) || n !== n.trim()) {
    throw new CodecError("назва пристрою некоректна");
  }
  const s = data.s;
  if (!isPlainObject(s) || Object.keys(s).length > STATS_CHARS.length) throw new CodecError("биті лічильники");
  for (const [ch, rec] of Object.entries(s)) {
    if ([...ch].length !== 1 || !STATS_CHARS.includes(ch) || !Array.isArray(rec) || rec.length !== 4
      || !rec.every((v) => Number.isInteger(v) && v >= 0 && v <= MAX_COUNT)) {
      throw new CodecError("биті лічильники");
    }
  }
  return data;
}

// {літера: {hits, misses, ms, timed}} -> payload (лише літери STATS_CHARS, без нулів)
export function statsPayload(stats, device, name) {
  const s = {};
  for (const ch of STATS_CHARS) {
    const rec = stats[ch];
    if (!rec) continue;
    const vals = FIELDS.map((f) => Math.min(MAX_COUNT, Math.max(0, Math.round(rec[f] || 0))));
    if (vals.some(Boolean)) s[ch] = vals;
  }
  return validateStats({ v: VERSION, t: "s", d: device, n: name, s });
}

export const statsRecords = (payload) => Object.fromEntries(Object.entries(payload.s)
  .map(([ch, rec]) => [ch, Object.fromEntries(FIELDS.map((f, i) => [f, rec[i]]))]));

export function encodeStats(payload) {
  validateStats(payload);
  const s = {};
  for (const ch of STATS_CHARS) if (payload.s[ch]) s[ch] = payload.s[ch];
  return toBase64Url(new TextEncoder().encode(JSON.stringify({ v: payload.v, t: "s", d: payload.d, n: payload.n, s })));
}

function unpack(code, limit) {
  if (typeof code !== "string" || !code || code.length > limit) throw new CodecError("код порожній або задовгий");
  if (!/^[A-Za-z0-9_-]+$/.test(code) || code.length % 4 === 1) throw new CodecError("код пошкоджений");
  try {
    const bin = atob(code.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (code.length % 4)) % 4));
    return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(Uint8Array.from(bin, (c) => c.charCodeAt(0))));
  } catch { throw new CodecError("код пошкоджений"); }
}

const wrap = (fn) => {
  try { return fn(); } catch (e) { return { ok: false, error: e instanceof CodecError ? e.message : "код пошкоджений" }; }
};

export const decodeStats = (code) => wrap(() => ({ ok: true, payload: validateStats(unpack(code, MAX_STATS_CODE)) }));

// фрагмент "#L=…&S=…" (будь-яка з частин може бути відсутня) -> {L, S} рядки або null
export function parseHash(hash) {
  const out = { L: null, S: null };
  if (typeof hash !== "string" || !hash.startsWith("#") || hash.length > MAX_CODE + MAX_STATS_CODE + 8) return out;
  for (const part of hash.slice(1).split("&")) {
    const at = part.indexOf("=");
    const key = part.slice(0, at);
    if (at > 0 && (key === "L" || key === "S")) out[key] = part.slice(at + 1);
  }
  return out;
}

// вставлене людиною: код розкладки, код статистики або посилання -> {ok, layout, stats} | {ok:false, error}
export function parsePasted(text) {
  return wrap(() => {
    const t = String(text || "").trim();
    let layout = null;
    let stats = null;
    if (t.includes("#")) {
      const h = parseHash(t.slice(t.indexOf("#")));
      if (h.L !== null) { const r = decode(h.L); if (!r.ok) throw new CodecError(r.error); layout = r.payload; }
      if (h.S !== null) { const r = decodeStats(h.S); if (!r.ok) throw new CodecError(r.error); stats = r.payload; }
    } else {
      const data = unpack(t, MAX_STATS_CODE);
      if (isPlainObject(data) && data.t === "s") stats = validateStats(data);
      else layout = validate(data);
    }
    if (!layout && !stats) throw new CodecError("тут нема ні розкладки, ні статистики");
    return { ok: true, layout, stats };
  });
}
