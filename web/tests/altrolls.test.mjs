// «Чергування» і «Перекати» на сайті — ті самі слова й пари, що в десктопі (vectors.alt_rolls). node --test web/tests
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { keysOf, fingerOf, KEYS, ISO_KEYS, CORNE_IDS } from "../js/codec.js";
import { quoteWords } from "../js/text.js";
import {
  WordSource, makeOrder, lettersAt, levelCount, seeded, keyFingers, isAlternation, isRoll,
  alternationShare, alternationWords, rollTargets, ALT_MIN_SHARE, ALT_MIN_LEN, ROLL_TOP, LINE_CHARS,
  cleanHistory, historyRecord,
} from "../js/trainer.js";

const here = dirname(fileURLToPath(import.meta.url));
const read = (...p) => JSON.parse(readFileSync(join(here, ...p), "utf8"));
const V = read("vectors.json");
const PAYLOADS = { generic_105_alpha: read("..", "data", "default_layout.json"), corne_42: read("..", "data", "default_corne.json") };
const QUOTES = read("..", "data", "quotes.json");
const CORPUS = read("..", "data", "corpus.json");
const WORDS = quoteWords(QUOTES);

test("fingerOf: every key, as geometry.json", () => {
  const keys = { generic_105_alpha: KEYS, generic_105_iso: ISO_KEYS, corne_42: CORNE_IDS.map((i) => `P${i}`) };
  for (const [name, table] of Object.entries(V.fingers)) {
    assert.deepEqual(Object.keys(table).sort(), [...keys[name]].sort(), name);
    for (const [key, f] of Object.entries(table)) assert.deepEqual(fingerOf(key, name), f, `${name} ${key}`);
  }
  assert.equal(fingerOf("AE01"), null);
  assert.equal(fingerOf("P33"), null);
});

test("alternation words and roll pairs match Python", () => {
  assert.equal(V.alt_rolls.length, 4);
  for (const v of V.alt_rolls) {
    const p = PAYLOADS[v.k];
    const fingers = keyFingers(p);
    assert.deepEqual(Object.fromEntries([...fingers].sort()), v.fingers, v.k);
    const order = makeOrder(p, CORPUS.unigrams);
    const level = v.level === 0 ? 0 : levelCount(order) - 1;
    const allowed = lettersAt(order, level);
    assert.deepEqual(alternationWords(WORDS, fingers, allowed).map(([w]) => w).sort(), v.alternation, `${v.k} ${v.level}`);
    const rolls = rollTargets(CORPUS.bigrams, fingers, allowed);
    assert.deepEqual(rolls.map(([g]) => g), v.rolls, `${v.k} ${v.level}`);
    assert.equal(rolls.length, ROLL_TOP);
    assert.ok(Math.abs(rolls.reduce((a, [, w]) => a + w, 0) - 1) < 1e-9);
  }
});

test("lines: only opened letters; alternation words or strict pseudo; every word has a roll", () => {
  for (const [name, p] of Object.entries(PAYLOADS)) {
    const fingers = keyFingers(p);
    const order = makeOrder(p, CORPUS.unigrams);
    const ws = new WordSource(WORDS, CORPUS.bigrams, seeded(11));
    for (const level of [0, 3, levelCount(order) - 1]) {
      const allowed = lettersAt(order, level);
      const ok = new Set([...allowed, " "]);
      const real = new Set(alternationWords(WORDS, fingers, allowed).map(([w]) => w));
      const alt = ws.alternationLine(allowed, fingers, allowed[allowed.length - 1]);
      assert.ok(alt.length >= LINE_CHARS - 10, `${name} ${level}: ${alt}`);
      for (const c of alt) assert.ok(ok.has(c), `${name} ${level}: ${c}`);
      for (const w of alt.split(" ")) {
        assert.ok(real.has(w) || alternationShare(w, fingers) === 1, `${name} ${level}: ${w}`);
        if (real.has(w)) assert.ok(w.length >= ALT_MIN_LEN && alternationShare(w, fingers) >= ALT_MIN_SHARE);
      }
      const targets = rollTargets(CORPUS.bigrams, fingers, allowed);
      const rolls = ws.ngramLine(targets, allowed);
      assert.ok(rolls.length >= LINE_CHARS - 10, `${name} ${level}: ${rolls}`);
      for (const c of rolls) assert.ok(ok.has(c), `${name} ${level}: ${c}`);
      for (const w of rolls.split(" ")) assert.ok(targets.some(([g]) => w.includes(g)), `${name} ${level}: ${w}`);
      for (const [g] of targets) assert.ok(isRoll(g, fingers) && !isAlternation(g, fingers));
    }
  }
});

test("one hand only: no endless loop, no empty line; no targets — empty line", () => {
  const p = PAYLOADS.generic_105_alpha;
  const fingers = keyFingers(p);
  const left = keysOf(p).map((k, i) => p.b[i]).filter((c, i) => fingers.get(c)?.[0] === "L" && /\p{L}/u.test(c)).slice(0, 5);
  const ws = new WordSource(WORDS, CORPUS.bigrams, seeded(3));
  assert.ok(ws.alternationLine(left, fingers).split(" ").length > 3);
  assert.equal(ws.ngramLine([], left), "");
});

test("history keeps alternation and rolls runs", () => {
  const recs = ["alternation", "rolls"].map((m, i) => historyRecord(1000, 300, 97, m, 50, [], i + 1));
  assert.deepEqual(cleanHistory(recs).map((r) => r.mode), ["alternation", "rolls"]);
});
