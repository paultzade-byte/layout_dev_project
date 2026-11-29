// localStorage з try/catch: у приватному режимі він кидає винятки, iOS Safari чистить його
// після 7 днів без відвідин (PWA з домашнього екрана — ні). Усе прочитане — недовірене:
// виклики перевіряють тип і межі самі. Лише цей браузер на цьому пристрої, нікуди не шлеться.

const PREFIX = "ukr-trainer.v1.";
const MAX_VALUE = 200_000;   // символів на значення (свій текст — найбільше)

export function load(name, fallback) {
  try {
    const raw = window.localStorage.getItem(PREFIX + name);
    if (raw === null || raw.length > MAX_VALUE) return fallback;
    return JSON.parse(raw);
  } catch {
    return fallback;
  }
}

export function save(name, value) {
  try {
    const raw = JSON.stringify(value);
    if (raw.length > MAX_VALUE) return false;
    window.localStorage.setItem(PREFIX + name, raw);
    return true;
  } catch {
    return false;
  }
}

export function remove(name) {
  try { window.localStorage.removeItem(PREFIX + name); } catch { /* нема сховища */ }
}

export const bool = (v, d) => (typeof v === "boolean" ? v : d);
export const int = (v, d, lo, hi) => (Number.isInteger(v) && v >= lo && v <= hi ? v : d);
export const oneOf = (v, options, d) => (options.includes(v) ? v : d);
export const str = (v, d, max) => (typeof v === "string" && v.length <= max ? v : d);
