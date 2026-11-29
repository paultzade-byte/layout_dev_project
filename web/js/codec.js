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
export const MAX_CODE = 2048;
export const MAX_NAME = 32;
export const MAX_ALTGR = 12;

// xkb-назва -> KeyboardEvent.code (фізична клавіша, не залежить від розкладки ОС)
export const XKB_TO_CODE = {
  BKSL: "Backslash", TLDE: "Backquote",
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
  if (!isPlainObject(data) || Object.keys(data).some((k) => !["v", "n", "b", "g"].includes(k))) {
    throw new CodecError("це не код розкладки");
  }
  if (data.v !== VERSION) throw new CodecError("код іншої версії — онови тренажер або десктоп");
  const n = data.n;
  if (typeof n !== "string" || [...n].length < 1 || [...n].length > MAX_NAME || !NAME_OK.test(n) || n !== n.trim()) {
    throw new CodecError("назва розкладки некоректна");
  }
  const b = data.b;
  if (!Array.isArray(b) || b.length !== KEYS.length) throw new CodecError(`має бути рівно ${KEYS.length} клавіш`);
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
  // той самий порядок полів, що й у Python (v, n, b, g) — код байт-у-байт
  const obj = { v: payload.v, n: payload.n, b: payload.b };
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

// код із фрагмента URL: "#L=..." -> рядок або null
export function codeFromHash(hash) {
  if (typeof hash !== "string" || hash.length > MAX_CODE + 3) return hash ? "" : null;
  const m = /^#L=(.*)$/s.exec(hash);
  return m ? m[1] : null;
}

function upper(ch) {
  const up = ch.toUpperCase();
  return [...up].length === 1 ? up : ch;
}

function shifted(ch) {
  return /\p{L}/u.test(ch) ? upper(ch) : (PUNCT_SHIFT[ch] ?? ch);
}

// {xkb: [без модифікатора, Shift, AltGr, Shift+AltGr]} — як core/export.keymap
export function keymap(payload) {
  const out = {};
  for (const [k, levels] of Object.entries(NUMBER_ROW)) out[k] = [...levels, null, null].slice(0, 4);
  const g = payload.g || {};
  KEYS.forEach((key, i) => {
    const ch = payload.b[i];
    const third = g[ch] ?? null;
    const fourth = third ? (ALTGR_SHIFT[third] ?? upper(third)) : null;
    out[key] = [ch, shifted(ch), third, fourth];
  });
  return out;
}

// стабільний ідентифікатор вмісту розкладки (ключ статистики): FNV-1a 32 біт
export function layoutId(payload) {
  const s = JSON.stringify([payload.b, Object.entries(payload.g || {}).sort()]);
  let h = 0x811c9dc5;
  for (const x of new TextEncoder().encode(s)) {
    h ^= x;
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return h.toString(16).padStart(8, "0");
}
