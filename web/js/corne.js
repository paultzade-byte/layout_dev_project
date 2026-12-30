// Corne: переклад з розкладки, що зараз на клавіатурі, у розкладку на дошці — як CharTranslator у
// core/trainer/translate.py. Фізичних клавіш сайт не бачить: надрукована літера -> позиція на
// клавіатурі -> літера нової розкладки на тій самій позиції й рівні (Shift / AltGr).
// Прочитати шар з клавіатури сайт не може, тож її розкладку вписують у ⚙ (рядами або кодом).

import { CORNE, CORNE_GRID, CORNE_IDS, isCorne, keymap, parsePasted } from "./codec.js";
import { asIs } from "./input.js";
import { ALPHABET, fixApostrophes } from "./text.js";

// позиції в порядку читання: ряд за рядом, ліва половина, потім права
const READING = [...CORNE_GRID].sort((a, b) => a.row - b.row || a.hand.localeCompare(b.hand) || a.col - b.col);
const LETTERS = [...ALPHABET].filter((c) => c !== "ґ").concat(",");   // 34 клавіші; ґ — AltGr
const ALTGR_ID = 10;                                                    // altgr_positions у geometry.json
const NAME = "На клавіатурі";

// типова розкладка клавіатури — автора (2026-12-30)
export const DEFAULT_ROWS = "шбудї юглях\nжснокт иіравщ\nф,пьчц єзмей'";

// текст рядами (34 символи, пробіли й регістр не важать) або код розкладки -> {ok, payload} | {ok: false, error}
export function parseKeyboard(text) {
  const chars = [...fixApostrophes(String(text).toLowerCase())].filter((c) => !/\s/.test(c));
  const missing = LETTERS.filter((c) => !chars.includes(c));
  if (chars.length === LETTERS.length && !missing.length) {
    const at = new Map(READING.map((p, i) => [p.id, chars[i]]));
    return { ok: true, payload: { v: 1, n: NAME, k: CORNE, b: CORNE_IDS.map((id) => at.get(id)), g: { [at.get(ALTGR_ID)]: "ґ" } } };
  }
  const { layout } = parsePasted(text);
  if (layout) return isCorne(layout) ? { ok: true, payload: layout } : { ok: false, error: "це розкладка не для Corne" };
  if (chars.length !== LETTERS.length) return { ok: false, error: `має бути 34 клавіші, а тут ${chars.length}` };
  return { ok: false, error: `бракує: ${missing.join(" ")}` };
}

// розкладка -> три ряди тексту, як її читають на клавіатурі
export function keyboardRows(payload) {
  const levels = keymap(payload);
  return [0, 1, 2].map((row) => ["L", "R"].map((hand) => READING
    .filter((p) => p.row === row && p.hand === hand).map((p) => levels[`P${p.id}`][0]).join("")).join(" ")).join("\n");
}

export class CorneTranslator {
  constructor(installed, target) {
    const from = keymap(installed);
    const to = keymap(target);
    this.table = new Map();
    for (const [key, levels] of Object.entries(from)) {
      levels.forEach((ch, i) => {
        const sent = ch && fixApostrophes(ch);
        if (!sent || this.table.has(sent)) return;
        const out = to[key][i] ?? (i >= 2 ? sent : null);     // ґ без пари на новій розкладці — лишається ґ
        this.table.set(sent, out && fixApostrophes(out));
      });
    }
  }

  // на клавіатурі вже ця розкладка — перекладати нічого
  get same() { return [...this.table].every(([a, b]) => a === b); }

  // символ від клавіатури -> символ нової розкладки; чого в розкладці нема (- ! ?) — як є; чуже — null
  translate(data) {
    if (data === " ") return " ";
    const [ch] = asIs(data);
    if (ch === undefined) return null;
    return this.table.has(ch) ? this.table.get(ch) : ch;
  }
}
