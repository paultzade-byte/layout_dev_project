// Ввід: «Перекладач» (фізична клавіша -> символ розкладки, як core/trainer.Translator)
// і «Як є» (символ, який дала ОС чи прошивка клавіатури — напр. Corne або екранна клава).

import { CODE_TO_XKB, keymap } from "./codec.js";
import { ALPHABET, PUNCT, fixApostrophes, fixPunct } from "./text.js";

// Запасний шлях, коли event.code порожній (деякі екранні/старі клавіатури):
// фізична клавіша за символом штатних QWERTY / ЙЦУКЕН — як BY_CHAR у core/trainer.py
const ROWS = [   // [xkb, QWERTY, ЙЦУКЕН]
  ["TLDE", "`", "'"], ["BKSL", "\\", "ґ"],
];
[["AD", "qwertyuiop[]", "йцукенгшщзхї"], ["AC", "asdfghjkl;'", "фівапролджє"], ["AB", "zxcvbnm,./", "ячсмитьбю."]]
  .forEach(([row, qwerty, ycuken]) => [...qwerty].forEach((q, i) => {
    ROWS.push([`${row}${String(i + 1).padStart(2, "0")}`, q, ycuken[i]]);
  }));
export const BY_CHAR = {};
for (const [key, q] of ROWS) BY_CHAR[q] = key;
for (const [key, , y] of ROWS) BY_CHAR[y] = key;        // ЙЦУКЕН перекриває QWERTY (' -> TLDE)
"1234567890-=".split("").forEach((c, i) => { BY_CHAR[c] = `AE${String(i + 1).padStart(2, "0")}`; });
for (const [ch, key] of Object.entries(BY_CHAR)) {
  if (/\p{L}/u.test(ch)) BY_CHAR[ch.toUpperCase()] = key;
}

export class Translator {
  constructor(payload) {
    this.levels = keymap(payload);
  }

  physicalKey(code, key) {
    return CODE_TO_XKB[code] || (typeof key === "string" ? BY_CHAR[key] : undefined) || null;
  }

  // ev — {code, key, shift, altgr, caps}; -> символ нової розкладки або null
  translate(ev) {
    if (ev.code === "Space" || ev.key === " ") return " ";
    const xkb = this.physicalKey(ev.code, ev.key);
    const levels = xkb ? this.levels[xkb] : null;
    if (!levels) return null;
    let shift = Boolean(ev.shift);
    const altgr = Boolean(ev.altgr);
    if (ev.caps && capsApplies(levels, altgr)) shift = !shift;   // Caps — як Shift для літер
    const level = (shift ? 1 : 0) + (altgr ? 2 : 0);
    const ch = levels[level] || (level === 3 ? levels[2] : null);
    return ch || null;
  }
}

function capsApplies(levels, altgr) {
  const base = levels[0] || "";
  if (!/\p{L}/u.test(base)) return false;
  return !altgr || Boolean(levels[2] && /\p{L}/u.test(levels[2]));
}

const ALLOWED = new Set([...ALPHABET, ...ALPHABET.toUpperCase(), " ", ...PUNCT]);

// «Як є»: символ від ОС, з нормалізованими апострофами й тире
export function asIs(data) {
  if (typeof data !== "string" || !data) return [];
  return [...fixPunct(fixApostrophes(data))].filter((c) => ALLOWED.has(c.toLowerCase()) || ALLOWED.has(c));
}

// без «Великих» велика = мала (зайвий Shift не карається)
export const fit = (ch, caps) => (ch === null ? null : caps ? ch : ch.toLowerCase());

// KeyboardEvent -> {code, key, shift, altgr, caps} або null (скорочення, IME, невідома клавіша)
export function readKey(e) {
  if (e.isComposing || e.keyCode === 229 || e.key === "Unidentified" || e.key === "Dead") return null;
  const altGraph = e.getModifierState && e.getModifierState("AltGraph");
  // Ctrl/Cmd-скорочення — браузеру (AltGr на Windows приходить як Ctrl+Alt — це не скорочення)
  if (e.metaKey || (e.ctrlKey && !e.altKey && !altGraph)) return null;
  if (e.key && e.key.length > 1 && e.code !== "Space") {
    // Shift, Tab, стрілки… — не символ; але Option/AltGr-символи бувають з key довжиною 1
    if (!CODE_TO_XKB[e.code]) return null;
  }
  return {
    code: e.code || "",
    key: e.key || "",
    shift: e.shiftKey,
    altgr: Boolean(altGraph || e.altKey),
    caps: Boolean(e.getModifierState && e.getModifierState("CapsLock")),
  };
}
