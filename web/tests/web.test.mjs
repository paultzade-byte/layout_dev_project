// node --test web/tests — без залежностей. Вектори — з scripts/build_web_data.py (Python).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

import {
  KEYS, ISO_KEYS, decode, encode, keymap, parseHash, parsePasted, layoutId, CODE_TO_XKB,
  encodeStats, decodeStats, statsPayload, statsRecords,
} from "../js/codec.js";
import { quoteText, quoteWords, searchQuotes, textChunks, normalize } from "../js/text.js";
import { Translator, asIs, BY_CHAR } from "../js/input.js";
import {
  Session, WordSource, makeOrder, levelCount, lettersAt, keyShade, seeded, shouldLevelUp, weakLetters,
  cleanStats, mergeStats, pickQuote,
  WORD_COUNTS, DEFAULT_WORDS, HISTORY_MAX, nextWordCount, speedCurve, cleanHistory, historyRecord,
  movingAverage, runsSummary, nextRunIndex, runByIndex, lastRunCaption, allRunsCaption,
  LAST_RUN_EMPTY, ALL_RUNS_EMPTY, CURVE_MAX, wordCount, runSpeed, runCurve, WORD_CHARS,
} from "../js/trainer.js";
import { VERSION } from "../js/about.js";

const here = dirname(fileURLToPath(import.meta.url));
const web = join(here, "..");
const V = JSON.parse(readFileSync(join(here, "vectors.json"), "utf8"));
const DEF = JSON.parse(readFileSync(join(web, "data", "default_layout.json"), "utf8"));
const QUOTES = JSON.parse(readFileSync(join(web, "data", "quotes.json"), "utf8"));
const CORPUS = JSON.parse(readFileSync(join(web, "data", "corpus.json"), "utf8"));

test("keys order matches Python", () => assert.deepEqual(KEYS, V.keys));

test("ISO: LSGT in code, translator and home row", () => {
  assert.deepEqual(ISO_KEYS, V.iso_keys);
  const iso = V.good.find((g) => g.payload.k === "generic_105_iso").payload;
  const lsgt = iso.b[ISO_KEYS.indexOf("LSGT")];
  assert.equal(keymap(iso).LSGT[0], lsgt);
  const tr = new Translator(iso);
  assert.equal(tr.translate({ code: "IntlBackslash", key: "<" }), lsgt);
  // \ (BKSL) на ISO — у домашньому ряду: його літера серед перших
  const bksl = iso.b[ISO_KEYS.indexOf("BKSL")];
  const { letters, restLen } = makeOrder(iso, CORPUS.unigrams);
  assert.ok(letters.slice(0, letters.length - restLen).includes(bksl));
});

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

test("word count button cycles 10 → 20 → … → 50 → 10; unknown → 10", () => {
  assert.deepEqual(WORD_COUNTS, [10, 20, 30, 40, 50]);
  assert.equal(DEFAULT_WORDS, 10);
  const seen = [];
  let n = 10;
  for (let i = 0; i < 6; i++) { seen.push(n); n = nextWordCount(n); }
  assert.deepEqual(seen, [10, 20, 30, 40, 50, 10]);
  for (const bad of [0, 15, 60, -10, null, undefined, "20", NaN]) assert.equal(nextWordCount(bad), 10);
});

test("line(words=n): exactly n words, only opened letters; without words — by chars", () => {
  const order = makeOrder(DEF, CORPUS.unigrams);
  const ws = new WordSource(quoteWords(QUOTES), CORPUS.bigrams, seeded(3));
  for (const lvl of [0, 3, levelCount(order) - 1]) {
    const letters = lettersAt(order, lvl);
    const allowed = new Set([...letters, " "]);
    for (const n of WORD_COUNTS) {
      const line = ws.line(letters, letters[letters.length - 1], 55, [letters[0]], n);
      assert.equal(line.split(" ").length, n, `level ${lvl}, ${n}: ${line}`);
      for (const c of line) assert.ok(allowed.has(c), `level ${lvl}: ${c}`);
    }
  }
  const plain = ws.line(lettersAt(order, 2), null, 55, [], null);
  assert.ok(plain.length >= 55 && plain.length < 55 + 30, plain);
});

test("session stamps: one per correct keystroke", () => {
  const s = new Session("аб в");
  s.type("а", 0); s.type("х", 0.1); s.type("б", 0.3); s.type(" ", 0.4);
  assert.deepEqual(s.stamps, [0, 0.3, 0.4]);
  assert.equal(s.stamps.length, s.pos);
  s.type("в", 1);
  assert.equal(s.stamps.length, s.pos);
});

test("speedCurve: same vectors as tests/test_trainer.py", () => {
  assert.deepEqual(speedCurve("аб вг де", [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5]), [120.0, 120.0, 120.0]);
  assert.deepEqual(speedCurve("аб вг де", [0, 0.2, 0.4, 1.0, 1.2, 1.4, 3.0, 3.2]), [300.0, 180.0, 66.7]);
  assert.deepEqual(speedCurve("аб вг де", []), []);
  assert.deepEqual(speedCurve("аб вг де", [0]), []);
  // недописаний рядок: остання межа — останній набраний знак
  assert.deepEqual(speedCurve("аб вг де", [0, 0.5, 1, 1.5]), [120.0, 120.0]);
  // занадто швидко (dt < 0.05) — без точки
  assert.deepEqual(speedCurve("аб вг", [0, 0.01, 0.02, 1, 2]), [60.6]);   // межа не зсувається
  // через Session
  const s = new Session("аб вг де");
  [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5].forEach((t, i) => s.type("аб вг де"[i], t));
  assert.deepEqual(speedCurve(s.text, s.stamps), [120.0, 120.0, 120.0]);
});

test("history records are sanitized and capped", () => {
  const good = historyRecord(1764600000.7, 212.345, 97.06, "words", 61, [200.04, 300], 1);
  assert.deepEqual(good, { i: 1, t: 1764600000, cpm: 212.3, acc: 97.1, mode: "words", n: 61, c: [200, 300] });
  const dirty = [good, null, 5, "x", [1], { ...good, t: -1 }, { ...good, t: 1.5 }, { ...good, cpm: Infinity },
    { ...good, cpm: 3001 }, { ...good, cpm: "200" }, { ...good, acc: 100.1 }, { ...good, acc: -1 },
    { ...good, mode: "evil" }, { ...good, n: 2.5 }, { ...good, n: -3 }, { ...good, extra: "<b>", mode: "classic" },
    { ...good, i: 0 }, { ...good, i: true }, { ...good, i: 1.5 }, { ...good, i: undefined }];
  assert.deepEqual(cleanHistory(dirty), [good, { ...good, mode: "classic" }]);
  for (const bad of ["x", [1, "2"], [NaN], [-1], [3001], Array(CURVE_MAX + 1).fill(1)]) {
    assert.deepEqual(cleanHistory([{ ...good, c: bad }])[0].c, []);
  }
  assert.deepEqual(cleanHistory([{ ...good, c: undefined }])[0].c, []);
  assert.deepEqual(cleanHistory(null), []);
  assert.deepEqual(cleanHistory({ a: good }), []);
  const many = Array.from({ length: HISTORY_MAX + 5 }, (_, i) => ({ ...good, n: i }));
  const kept = cleanHistory(many);
  assert.equal(kept.length, HISTORY_MAX);
  assert.equal(kept[0].n, 5);
});

test("moving average and runs summary", () => {
  assert.deepEqual(movingAverage([10, 20, 30], 2), [10, 15, 25]);
  assert.deepEqual(movingAverage([], 10), []);
  const v = Array.from({ length: 12 }, (_, i) => i + 1);
  assert.deepEqual(runsSummary(v), { count: 12, mean: 7.5, best: 12 });
  assert.deepEqual(runsSummary([]), { count: 0, mean: 0, best: 0 });
});

test("level-up rule", () => {
  assert.equal(shouldLevelUp([[200, 99, 41], [205, 98, 42]]), false);
  assert.equal(shouldLevelUp([[200, 99, 41], [205, 98, 42], [210, 97, 43]]), true);
  assert.equal(shouldLevelUp([[200, 99, 41], [205, 90, 42], [210, 97, 43]]), false);
  assert.equal(shouldLevelUp([[100, 99, 41], [205, 98, 42], [210, 97, 43]]), false);
  assert.equal(shouldLevelUp([[80, 99, 16], [82, 99, 16], [81, 99, 16]]), false);   // рівно, але повільно
  assert.equal(shouldLevelUp([[195, 99, 39], [200, 99, 40], [205, 99, 41]]), true);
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
const REPO = "https://github.com/paultzade-byte/layout_dev_project";
const PAGES = "https://paultzade-byte.github.io/layout_dev_project/";   // сам тренажер (текст попередження в ⓘ)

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
    for (const m of src.matchAll(/https?:\/\/[^\s"')<]+/g)) {
      // виняток — лише свій репозиторій і сам тренажер у HTML (панель ⓘ): навігація чи текст, не ресурс
      const url = m[0].replace(/\.$/, "");   // крапка в кінці речення — не частина адреси
      if (name.endsWith(".html") && (url === REPO || url.startsWith(`${REPO}/`) || url === PAGES)) continue;
      assert.fail(`remote URL in ${name}: ${m[0]}`);
    }
    // зовнішні посилання — у новій вкладці, без opener і referrer
    for (const a of src.matchAll(/<a\s[^>]*href="https?:[^>]*>/g)) {
      assert.match(a[0], /target="_blank"/, `${name}: ${a[0]}`);
      assert.match(a[0], /rel="noopener noreferrer"/, `${name}: ${a[0]}`);
    }
  }
});

test("service worker precaches exactly the site files", () => {
  const sw = readFileSync(join(web, "sw.js"), "utf8");
  const listed = [...sw.matchAll(/"\.\/([^"]*)"/g)].map((m) => m[1]).filter(Boolean).sort();
  const actual = SITE.map((p) => relative(web, p)).filter((f) => f !== "sw.js").sort();
  assert.deepEqual(listed, actual);
});

test("run index and captions match Python (tests/test_trainer.py)", () => {
  assert.equal(nextRunIndex([]), 1);
  const runs = [100, 200, 300].map((cpm, k) => ({ i: k + 4, cpm }));
  assert.equal(nextRunIndex(runs), 7);
  assert.equal(runByIndex(runs, 5).cpm, 200);
  assert.equal(runByIndex(runs, 1), null);
  assert.equal(allRunsCaption([]), ALL_RUNS_EMPTY);
  assert.equal(allRunsCaption(runs), "Прогонів: 3 (№4–6) · середнє 200 (останні 3) · найкраще 300 зн/хв");
  assert.equal(allRunsCaption(runs, 2), "Прогонів: 3 (№4–6) · середнє 250 (останні 2) · найкраще 300 зн/хв");
  assert.equal(lastRunCaption(null), LAST_RUN_EMPTY);
  assert.equal(lastRunCaption({ i: 1, cpm: 0, c: [] }), LAST_RUN_EMPTY);
  assert.equal(lastRunCaption({ i: 7, cpm: 212.5, c: [180.5, 250.6, 199.5] }),
    "Прогін №7 · слів 3 · рядок 213 · найшвидше 251 · найповільніше 181 зн/хв");
});

test("words per minute: session, records, captions (mirror of test_wpm_session_records_and_captions)", () => {
  const s = new Session("аб вг де ");
  assert.equal(s.wpm(0), 0);
  [...s.text].forEach((ch, i) => s.type(ch, i * 0.25));
  assert.ok(Math.abs(s.wpm(99) - (s.cpm(99) * 3) / 9) < 1e-9);
  assert.equal(new Session("   ").wpm(1), 0);
  assert.equal(wordCount(" аб  вг\nде "), 3);
  const rec = historyRecord(1, 300, 97, "words", 60, [240, 360], 7, 10);
  assert.equal(rec.w, 10);
  assert.equal(cleanHistory([rec])[0].w, 10);
  assert.equal("w" in historyRecord(1, 300, 97, "words", 60, [], 1, 0), false);
  for (const bad of [0, 61, 2.5, true, "10", null]) assert.equal("w" in cleanHistory([{ ...rec, w: bad }])[0], false);
  assert.equal(runSpeed(rec, "wpm"), 50);
  assert.equal(runSpeed(rec), 300);
  assert.deepEqual(runCurve(rec, "wpm"), [40, 60]);
  const { w, ...old } = rec;
  assert.equal(runSpeed(old, "wpm"), 300 / WORD_CHARS);
  assert.equal(lastRunCaption(rec, "wpm"), "Прогін №7 · слів 2 · рядок 50 · найшвидше 60 · найповільніше 40 сл/хв");
  assert.equal(allRunsCaption([old, rec], 10, "wpm"), "Прогонів: 2 (№7–7) · середнє 50 (останні 2) · найкраще 50 сл/хв");
});

// ---------------------------------------------------------------- «Про тренажер» (ⓘ)
test("web VERSION equals core/about.py VERSION", () => {
  const py = readFileSync(join(web, "..", "core", "about.py"), "utf8");
  const m = py.match(/^VERSION = "([^"]+)"/m);
  assert.ok(m, "VERSION not found in core/about.py");
  assert.equal(VERSION, m[1]);
});

test("index.html has the ⓘ button and the about panel", () => {
  const html = readFileSync(join(web, "index.html"), "utf8");
  assert.match(html, /<button id="aboutBtn"[^>]*aria-controls="about"[^>]*aria-expanded="false"/);
  assert.match(html, /<section id="about"[^>]*hidden/);
  assert.match(html, /id="aboutVersion"/);
  assert.match(html, /id="closeAbout"/);
  assert.match(html, /Copyright 2026 Pavlo Diedik &lt;paultzade@gmail.com&gt; \(/);
  assert.equal((html.match(/keytest\.html/g) || []).length, 1, "keytest link only once (moved, not duplicated)");
});

test("keyShade: closed letters are shaded, AltGr letter separately, last level — nothing", () => {
  const order = { letters: ["о", "а", "е", "р", "ї"], restLen: 3 };   // рівні: 2 / 4 / 5 літер
  assert.equal(levelCount(order), 3);
  assert.equal(keyShade("о", undefined, order, 0), null);
  assert.equal(keyShade("о", "ї", order, 0), "alt");
  assert.equal(keyShade("е", undefined, order, 0), "key");
  assert.equal(keyShade("е", "ї", order, 0), "key");
  assert.equal(keyShade("е", "о", order, 0), "main");
  assert.equal(keyShade("е", undefined, order, 1), null);
  assert.equal(keyShade("\\", undefined, order, 1), "key");   // не літера: до останнього рівня не вживається
  for (const ch of ["о", "ї", "\\"]) assert.equal(keyShade(ch, "ї", order, 2), null);
});
