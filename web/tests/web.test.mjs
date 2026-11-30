// node --test web/tests — без залежностей. Вектори — з scripts/build_web_data.py (Python).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

import {
  KEYS, decode, encode, keymap, parseHash, parsePasted, layoutId, CODE_TO_XKB,
  encodeStats, decodeStats, statsPayload, statsRecords,
} from "../js/codec.js";
import { quoteText, quoteWords, searchQuotes, textChunks, normalize } from "../js/text.js";
import { Translator, asIs, BY_CHAR } from "../js/input.js";
import {
  Session, WordSource, makeOrder, levelCount, lettersAt, seeded, shouldLevelUp, weakLetters,
  cleanStats, mergeStats, pickQuote,
} from "../js/trainer.js";

const here = dirname(fileURLToPath(import.meta.url));
const web = join(here, "..");
const V = JSON.parse(readFileSync(join(here, "vectors.json"), "utf8"));
const DEF = JSON.parse(readFileSync(join(web, "data", "default_layout.json"), "utf8"));
const QUOTES = JSON.parse(readFileSync(join(web, "data", "quotes.json"), "utf8"));
const CORPUS = JSON.parse(readFileSync(join(web, "data", "corpus.json"), "utf8"));

test("keys order matches Python", () => assert.deepEqual(KEYS, V.keys));

test("good vectors: byte-for-byte with Python", () => {
  for (const { payload, code } of V.good) {
    assert.equal(encode(payload), code);
    const r = decode(code);
    assert.ok(r.ok, r.error);
    assert.deepEqual(r.payload, payload);
  }
});

test("bad vectors: rejected with a human message", () => {
  for (const { why, code } of V.bad) {
    const r = decode(code);
    assert.equal(r.ok, false, why);
    assert.equal(typeof r.error, "string");
    assert.ok(!/[<>]/.test(r.error), why);
  }
});

test("prototype pollution payload is refused", () => {
  const raw = `{"v":1,"n":"x","b":${JSON.stringify(DEF.b)},"g":{"__proto__":{"a":1}}}`;
  const code = Buffer.from(raw).toString("base64url");
  assert.equal(decode(code).ok, false);
  assert.equal({}.a, undefined);
});

test("keymap (Shift / AltGr) matches core/export.keymap", () => {
  assert.deepEqual(keymap(V.good[0].payload), V.keymap);
});

test("hash parsing: L and S in any order, junk ignored", () => {
  assert.deepEqual(parseHash(""), { L: null, S: null });
  assert.deepEqual(parseHash("#x"), { L: null, S: null });
  assert.deepEqual(parseHash("#L=abc"), { L: "abc", S: null });
  assert.deepEqual(parseHash("#S=q&L=w&z=1"), { L: "w", S: "q" });
  assert.deepEqual(parseHash("#L=" + "A".repeat(9000)), { L: null, S: null });
});

test("stats vectors: byte-for-byte with Python", () => {
  for (const { payload, code } of V.stats_good) {
    assert.equal(encodeStats(payload), code);
    const r = decodeStats(code);
    assert.ok(r.ok, r.error);
    assert.deepEqual(r.payload, payload);
  }
});

test("stats bad vectors rejected", () => {
  for (const { why, code } of V.stats_bad) assert.equal(decodeStats(code).ok, false, why);
});

test("stats payload from local records", () => {
  const p = statsPayload({ а: { hits: 1, misses: 0, ms: 10.6, timed: 1 }, б: { hits: 0, misses: 0, ms: 0, timed: 0 },
    q: { hits: 5, misses: 0, ms: 0, timed: 0 } }, "00000000", "X");
  assert.deepEqual(p.s, { а: [1, 0, 11, 1] });
  assert.deepEqual(statsRecords(p), { а: { hits: 1, misses: 0, ms: 11, timed: 1 } });
});

test("pasted: link with both, bare codes, garbage", () => {
  const layout = V.good[0].code;
  const stats = V.stats_good[0].code;
  const both = parsePasted(`https://x/#L=${layout}&S=${stats}`);
  assert.ok(both.ok && both.layout && both.stats);
  assert.ok(parsePasted(stats).stats && !parsePasted(stats).layout);
  assert.ok(parsePasted(layout).layout && !parsePasted(layout).stats);
  for (const bad of ["", "https://x/#foo=1", "!!!", `https://x/#L=${layout}&S=AAAA`]) assert.equal(parsePasted(bad).ok, false, bad);
});

test("layoutId: stable, differs by content", () => {
  assert.equal(layoutId(DEF), layoutId({ ...DEF, n: "інша назва" }));
  const swapped = { ...DEF, b: [DEF.b[1], DEF.b[0], ...DEF.b.slice(2)] };
  assert.notEqual(layoutId(DEF), layoutId(swapped));
});

test("quote_text vectors match core/trainer.quote_text", () => {
  for (const item of V.texts) {
    for (const [flags, out] of Object.entries(item.out)) {
      assert.equal(quoteText(item.text, flags[0] === "1", flags[1] === "1"), out, `${flags}: ${item.text}`);
    }
  }
});

test("quote_words top matches Python", () => {
  const words = quoteWords(QUOTES);
  for (const [w, n] of V.words_top) assert.equal(words.get(w), n, w);
});

test("search: prefixes, author, apostrophes", () => {
  assert.ok(searchQuotes(QUOTES, "франко").length > 0);
  assert.equal(searchQuotes(QUOTES, "zzz").length, 0);
  assert.equal(searchQuotes(QUOTES, "").length, QUOTES.length);
  assert.equal(normalize("П’ять"), "п'ять");
});

test("text chunks keep size", () => {
  const chunks = textChunks("Слово ".repeat(100), false, false, 50);
  assert.ok(chunks.length > 5 && chunks.every((c) => c.length <= 50));
});

test("translator: physical key -> layout char, Shift, Caps, AltGr", () => {
  const t = new Translator(DEF);
  const at = (xkb) => DEF.b[KEYS.indexOf(xkb)];
  assert.equal(t.translate({ code: "KeyQ", key: "й" }), at("AD01"));
  assert.equal(t.translate({ code: "KeyQ", key: "q", shift: true }), at("AD01").toUpperCase());
  assert.equal(t.translate({ code: "KeyQ", key: "q", caps: true }), at("AD01").toUpperCase());
  assert.equal(t.translate({ code: "KeyQ", key: "Q", caps: true, shift: true }), at("AD01"));
  assert.equal(t.translate({ code: "Space", key: " " }), " ");
  // AltGr на клавіші з «о» — апостроф (geometry.json altgr)
  const oKey = KEYS[DEF.b.indexOf("о")];
  const code = Object.entries(CODE_TO_XKB).find(([, x]) => x === oKey)[0];
  assert.equal(t.translate({ code, key: "x", altgr: true }), "'");
  assert.equal(t.translate({ code, key: "x", altgr: true, shift: true }), "ʼ");
  // без code (екранна клава) — за символом QWERTY / ЙЦУКЕН
  assert.equal(t.translate({ code: "", key: "q" }), at("AD01"));
  assert.equal(t.translate({ code: "", key: "й" }), at("AD01"));
  assert.equal(BY_CHAR["'"], "TLDE");
  assert.equal(t.translate({ code: "ShiftLeft", key: "Shift" }), null);
});

test("asIs normalizes apostrophes and dashes, drops latin", () => {
  assert.deepEqual(asIs("’"), ["'"]);
  assert.deepEqual(asIs("—"), ["-"]);
  assert.deepEqual(asIs("q"), []);
  assert.deepEqual(asIs("Ї"), ["Ї"]);
});

test("session: errors keep cursor, stats count once per position", () => {
  const s = new Session("аб в");
  assert.equal(s.type("а", 0), true);
  assert.equal(s.type("х", 0.2), false);
  assert.equal(s.type("х", 0.3), false);
  assert.equal(s.pos, 1);
  assert.equal(s.misses["б"], 1);
  s.type("б", 0.5); s.type(" ", 0.7); s.type("в", 1.5);
  assert.ok(s.done);
  assert.equal(s.errors, 2);
  assert.equal(Math.round(s.accuracy()), 67);
  assert.equal(Math.round(s.cpm(9)), Math.round((60 * 3) / 1.5));
  const stats = mergeStats({}, s);
  assert.equal(stats["а"].hits, 1);
  assert.equal(stats["б"].hits, 0);   // після помилки — не «з першого разу»
  assert.equal(stats["б"].misses, 1);
});

test("levels: home row first, all letters at the top level", () => {
  const order = makeOrder(DEF, CORPUS.unigrams);
  const home = KEYS.map((k, i) => [k, DEF.b[i]]).filter(([k]) => k.startsWith("AC")).map(([, c]) => c)
    .filter((c) => /\p{L}/u.test(c));
  assert.deepEqual(new Set(lettersAt(order, 0)), new Set(home));
  const top = lettersAt(order, levelCount(order) - 1);
  for (const ch of "абвгґдеєжзиіїйклмнопрстуфхцчшщьюя'") assert.ok(top.includes(ch), ch);
});

test("lines use only opened letters", () => {
  const order = makeOrder(DEF, CORPUS.unigrams);
  const ws = new WordSource(quoteWords(QUOTES), CORPUS.bigrams, seeded(7));
  for (let lvl = 0; lvl < levelCount(order); lvl++) {
    const letters = new Set([...lettersAt(order, lvl), " "]);
    const line = ws.line([...letters].filter((c) => c !== " "), null, 55, []);
    assert.ok(line.length >= 40, `level ${lvl}: ${line}`);
    for (const c of line) assert.ok(letters.has(c), `level ${lvl}: ${c} in ${line}`);
  }
});

test("level-up rule", () => {
  assert.equal(shouldLevelUp([[200, 99], [205, 98]]), false);
  assert.equal(shouldLevelUp([[200, 99], [205, 98], [210, 97]]), true);
  assert.equal(shouldLevelUp([[200, 99], [205, 90], [210, 97]]), false);
  assert.equal(shouldLevelUp([[100, 99], [205, 98], [210, 97]]), false);
});

test("stored stats are sanitized", () => {
  const dirty = { а: { hits: 3, misses: 1, ms: 10, timed: 1 }, б: { hits: -1 }, в: "x", гг: { hits: 1 },
    д: { hits: Infinity }, е: { hits: "5" } };
  assert.deepEqual(Object.keys(cleanStats(dirty)), ["а"]);
  assert.deepEqual(cleanStats(null), {});
  assert.deepEqual(cleanStats([1, 2]), {});
});

test("weak letters need samples", () => {
  const stats = { а: { hits: 10, misses: 10, ms: 0, timed: 0 }, б: { hits: 5, misses: 5, ms: 0, timed: 0 } };
  assert.deepEqual(weakLetters(stats).map((x) => x[0]), ["а"]);
});

test("every quote is typeable with the default layout", () => {
  const letters = makeOrder(DEF, CORPUS.unigrams).letters;
  assert.ok(pickQuote(QUOTES, (q) => quoteText(q.text), letters, seeded(1)));
  const allowed = new Set([...letters, " "]);
  const bad = QUOTES.filter((q) => ![...quoteText(q.text)].every((c) => allowed.has(c)));
  assert.equal(bad.length, 0);
});

// ---------------------------------------------------------------- безпека і PWA
function files(dir) {
  return readdirSync(dir).flatMap((f) => {
    const p = join(dir, f);
    return statSync(p).isDirectory() ? files(p) : [p];
  });
}
const SITE = files(web).filter((p) => !relative(web, p).startsWith("tests"));

test("no dangerous sinks or remote URLs in site code", () => {
  for (const p of SITE.filter((f) => /\.(js|html|css)$/.test(f))) {
    const src = readFileSync(p, "utf8");
    const name = relative(web, p);
    assert.ok(!/\.innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(|new Function|setTimeout\(\s*["'`]/.test(src), name);
    assert.ok(!/\son[a-z]+\s*=\s*["']/i.test(src.replace(/addEventListener/g, "")), `inline handler in ${name}`);
    if (name.endsWith(".html")) {
      assert.ok(!/<script(?![^>]*\bsrc=)/.test(src), `inline script in ${name}`);
      assert.ok(!/\sstyle=/.test(src), `inline style in ${name}`);
      assert.match(src, /Content-Security-Policy/, name);
      assert.match(src, /default-src 'none'/, name);
    }
    for (const m of src.matchAll(/https?:\/\/[^\s"')]+/g)) assert.fail(`remote URL in ${name}: ${m[0]}`);
  }
});

test("service worker precaches exactly the site files", () => {
  const sw = readFileSync(join(web, "sw.js"), "utf8");
  const listed = [...sw.matchAll(/"\.\/([^"]*)"/g)].map((m) => m[1]).filter(Boolean).sort();
  const actual = SITE.map((p) => relative(web, p)).filter((f) => f !== "sw.js").sort();
  assert.deepEqual(listed, actual);
});
