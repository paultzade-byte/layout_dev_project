// «Затінення» схеми: підказка зникає сходинками, коли клавіші вже знайомі. Дзеркало core/trainer/fading.py
// (ті самі пороги; спільні приклади — tests/vectors.json, "fading").
// "all" — блідне вся клавіатура, окремий рівень 0..FADE_STEPS; "letters" — літери по черзі, від найчастішої.
// Запис — fading.<розкладка> у localStorage: {level, letters: {літера: {n, acc, ms, key, step, started}}}.

import { ALPHABET, WORD_PUNCT } from "./text.js";
import { keysOf } from "./codec.js";
import { MIN_SAMPLES, WORD_CHARS } from "./trainer.js";

export const FADE_MODES = ["off", "all", "letters"];
export const FADE_STEPS = 4;                    // сходинки видимості 100 / 65 / 40 / 20 / 0 % — css/style.css, data-fade
export const FADE_SPEEDS = [30, 40, 50, 60];    // сл/хв: від якої швидкості рядка схема блідне
export const FADE_WPM = 60;
export const BOARD_LINES = 3;
export const BOARD_ACCURACY = 95;
export const BOARD_SPREAD = 0.2;
const RECENT = 0.08;
const ACC_KNOWN = 90;
const ACC_LOST = 80;
const SLOW_KNOWN = 1.5;
const SLOW_LOST = 3;

const round = (x, digits) => Math.round(x * 10 ** digits) / 10 ** digits;
const letterMs = (slow, need) => (slow * 60000) / (need * WORD_CHARS);

// літера -> клавіша, де її набирають (AltGr-літера — на клавіші своєї основної)
export function fadePlaces(payload) {
  const out = new Map();
  keysOf(payload).forEach((key, i) => {
    const ch = payload.b[i];
    if (ch && (ALPHABET.includes(ch) || WORD_PUNCT.includes(ch))) out.set(ch, key);
  });
  for (const [base, ch] of Object.entries(payload.g || {})) {
    if (ALPHABET.includes(ch) && out.has(base) && !out.has(ch)) out.set(ch, out.get(base));
  }
  return out;
}

export const fadeOrder = (places, unigrams) => [...places.keys()].sort((a, b) => (unigrams[b] || 0) - (unigrams[a] || 0));

// ковзне середнє: count нових натискань після seen (спочатку — звичайне середнє)
function blend(old, value, count, seen) {
  return old === null ? value : old + (value - old) * Math.max(1 - (1 - RECENT) ** count, count / (seen + count));
}

// натискання дописаного рядка -> записи літер (на місці)
export function learn(letters, session, places) {
  for (const ch of new Set([...Object.keys(session.hits), ...Object.keys(session.misses)])) {
    if (!places.has(ch)) continue;
    const key = places.get(ch);
    if (!letters[ch] || letters[ch].key !== key) letters[ch] = { n: 0, acc: null, ms: null, key, step: 0, started: false };
    const rec = letters[ch];
    const hits = session.hits[ch] || 0;
    const timed = session.timed[ch] || 0;
    const count = hits + (session.misses[ch] || 0);
    rec.acc = round(blend(rec.acc, (100 * hits) / count, count, rec.n), 2);
    if (timed) rec.ms = round(blend(rec.ms, session.timeMs[ch] / timed, timed, rec.n), 1);
    rec.n += count;
  }
  return letters;
}

export const letterStep = (rec, key) => (rec && rec.key === key ? rec.step : 0);

const known = (rec, need) => rec.n >= MIN_SAMPLES && rec.acc >= ACC_KNOWN && rec.ms !== null && rec.ms <= letterMs(SLOW_KNOWN, need);
const lost = (rec, need) => rec.acc < ACC_LOST || (rec.ms !== null && rec.ms > letterMs(SLOW_LOST, need));

// Рядок дописано на швидкості wpm. typed — літери рядка; order — відкриті літери від найчастішої:
// за рядок починає бліднути щонайбільше одна нова, і лише коли почали всі частіші за неї.
export function advance(letters, typed, order, places, wpm, need = FADE_WPM) {
  const current = new Map(order.filter((ch) => letters[ch] && letters[ch].key === places.get(ch)).map((ch) => [ch, letters[ch]]));
  for (const [ch, rec] of current) {
    if (!typed.has(ch) || !rec.started) continue;
    if (lost(rec, need)) rec.step = Math.max(0, rec.step - 1);
    else if (wpm >= need && known(rec, need)) rec.step = Math.min(FADE_STEPS, rec.step + 1);
  }
  if (wpm < need) return;
  const first = current.get(order.find((ch) => !current.get(ch)?.started));
  if (first && known(first, need)) Object.assign(first, { step: 1, started: true });
}

// Вся клавіатура — на сходинку блідіша. lines — [зн/хв, точність, сл/хв] на поточному рівні затінення
export function boardStepUp(lines, need = FADE_WPM) {
  const last = lines.slice(-BOARD_LINES);
  if (last.length < BOARD_LINES || last.some(([, acc, wpm]) => acc < BOARD_ACCURACY || wpm < need)) return false;
  const speeds = last.map((x) => x[0]);
  const mean = speeds.reduce((a, b) => a + b, 0) / speeds.length;
  return Math.max(...speeds) - Math.min(...speeds) <= BOARD_SPREAD * mean;
}

// Дані зі сховища — недовірені: биті записи відкидаємо (літеру знову видно)
export function cleanFading(data) {
  const out = { level: 0, letters: {} };
  if (!data || typeof data !== "object" || Array.isArray(data)) return out;
  if (Number.isInteger(data.level)) out.level = Math.max(0, Math.min(data.level, FADE_STEPS));
  const num = (v) => typeof v === "number" && Number.isFinite(v) && v >= 0;
  if (!data.letters || typeof data.letters !== "object" || Array.isArray(data.letters)) return out;
  for (const [ch, r] of Object.entries(data.letters)) {
    if (!(ALPHABET + WORD_PUNCT).includes(ch) || [...ch].length !== 1 || !r || typeof r !== "object") continue;
    if (!num(r.n) || !num(r.acc) || !(r.ms === null || num(r.ms)) || typeof r.key !== "string" || typeof r.started !== "boolean"
      || !Number.isInteger(r.step) || r.step < 0 || r.step > FADE_STEPS) continue;
    out.letters[ch] = { n: r.n, acc: r.acc, ms: r.ms, key: r.key, step: r.step, started: r.started };
  }
  return out;
}
