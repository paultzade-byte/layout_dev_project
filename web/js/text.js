// Тексти вправ — дзеркало core/trainer.py (normalize, quote_text, quote_words,
// text_chunks, search_quotes). Спільні вектори: web/tests/vectors.json.

export const ALPHABET = "абвгґдеєжзиіїйклмнопрстуфхцчшщьюя'";
export const PUNCT = ',.!?:;-"()';
export const WORD_PUNCT = ",.";
const LETTERS = new Set(ALPHABET);
const APOS = { "’": "'", "ʼ": "'", "‘": "'", "`": "'" };
const PUNCT_MAP = {
  "—": "-", "–": "-", "‑": "-", "„": '"', "“": '"', "”": '"', "«": '"', "»": '"', "…": "...",
};

const mapChars = (text, table) => Array.from(text, (c) => table[c] ?? c).join("");
export const fixApostrophes = (text) => mapChars(text, APOS);
export const fixPunct = (text) => mapChars(text, PUNCT_MAP);

export function normalize(text) {
  const t = Array.from(fixApostrophes(text.toLowerCase()), (c) => (LETTERS.has(c) ? c : " ")).join("");
  return t.replace(/\s+/g, " ").trim();
}

// caps — великі як в оригіналі, punct — розділові (тире -> -, лапки -> ", … -> ...)
export function quoteText(text, caps = false, punct = false) {
  let t;
  if (!caps && !punct) {
    t = normalize(text);
  } else {
    t = fixPunct(fixApostrophes(text));
    const keep = new Set([...ALPHABET, ...ALPHABET.toUpperCase(), ...(punct ? PUNCT : "")]);
    t = Array.from(t, (c) => (keep.has(c) ? c : " ")).join("");
    if (!caps) t = t.toLowerCase();
    if (punct) {
      t = t.replace(/([,.!?:;])(?:\s+[,.!?:;]+)+/g, "$1");
      t = t.replace(/(^|\s)-(?=\s*(-|$))/g, "$1");
      t = t.replace(/\s+([,.!?:;)])/g, "$1");
      t = t.replace(/\(\s+/g, "(");
    }
  }
  t = t.replace(/(?<!\p{L})'|'(?!\p{L})/gu, "");
  return t.replace(/\s+/g, " ").trim();
}

export function quoteWords(quotes) {
  const words = new Map();
  for (const q of quotes) {
    for (let w of normalize(q.text).split(" ")) {
      w = w.replace(/^'+|'+$/g, "");
      if (w.length >= 2) words.set(w, (words.get(w) || 0) + 1);
    }
  }
  return words;
}

export function textChunks(text, caps = false, punct = false, size = 110) {
  const clean = quoteText(text, caps, punct);
  const out = [];
  let cur = "";
  for (const w of clean.split(" ")) {
    if (!w) continue;
    if (cur && cur.length + 1 + w.length > size) {
      out.push(cur);
      cur = w;
    } else {
      cur = cur ? `${cur} ${w}` : w;
    }
    if (punct && cur.length >= size * 0.7 && ".!?".includes(cur[cur.length - 1])) {
      out.push(cur);
      cur = "";
    }
  }
  if (cur) out.push(cur);
  return out;
}

const letterCount = (s) => Array.from(s).filter((c) => /\p{L}/u.test(c)).length;

// номер уривка в fresh, де той самий початок тексту, що й old[idx]
export function samePlace(old, idx, fresh) {
  const before = old.slice(0, idx).reduce((n, c) => n + letterCount(c), 0);
  let seen = 0;
  for (let i = 0; i < fresh.length; i++) {
    seen += letterCount(fresh[i]);
    if (seen > before) return i;
  }
  return Math.max(0, fresh.length - 1);
}

const searchWords = (text) => normalize(text).replace(/'/g, "").split(" ").filter(Boolean);

// кожне слово запиту — початок якогось слова тексту, автора чи твору
export function searchQuotes(quotes, query) {
  if (query.split(/\s+/).some((t) => t && !searchWords(t).length && /\p{L}/u.test(t))) return [];
  const words = searchWords(query);
  if (!words.length) return [...quotes];
  return quotes.filter((q) => {
    const hay = searchWords([q.text, q.author || "", q.work || ""].join(" "));
    return words.every((w) => hay.some((h) => h.startsWith(w)));
  });
}

export function quoteSource(q) {
  return [q.author || "", q.work ? `«${q.work}»` : ""].filter(Boolean).join(" — ");
}
