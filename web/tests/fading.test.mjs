// «Затінення» (js/fading.js — дзеркало core/trainer/fading.py) і «Літери» (letterDrillLine).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { fadePlaces, fadeOrder, learn, letterStep, advance, boardStepUp, cleanFading } from "../js/fading.js";
import { WordSource, DRILL_CHARS, seeded, cleanHistory } from "../js/trainer.js";

const read = (p) => JSON.parse(readFileSync(new URL(p, import.meta.url), "utf8"));
const V = read("./vectors.json").fading;
const DEF = read("../data/default_layout.json");
const CORPUS = read("../data/corpus.json");

test("fading by letters: same records as Python after every line", () => {
  const places = new Map(Object.entries(V.places));
  const letters = {};
  const seen = new Set();
  for (const [i, line] of V.lines.entries()) {
    const timeMs = Object.fromEntries(Object.entries(line.hits).map(([c, n]) => [c, n * line.ms]));
    learn(letters, { hits: line.hits, misses: line.misses, timed: line.hits, timeMs }, places);
    advance(letters, new Set(Object.keys(line.hits)), V.order, places, line.wpm, V.need);
    assert.deepEqual(Object.keys(letters).sort(), Object.keys(line.letters).sort());
    for (const [ch, want] of Object.entries(line.letters)) {
      const got = letters[ch];
      for (const f of ["n", "key", "step", "started"]) assert.equal(got[f], want[f], `line ${i} ${ch} ${f}`);
      assert.ok(Math.abs(got.acc - want.acc) < 0.03 && Math.abs(got.ms - want.ms) < 0.3, `line ${i} ${ch}`);
      seen.add(got.step);
    }
  }
  assert.deepEqual([...seen].sort(), [0, 1, 2, 3, 4], "приклад проходить усі сходинки");
});

test("fading of the whole board: same rule as Python", () => {
  for (const { lines, up } of V.board) assert.equal(boardStepUp(lines, V.need), up, JSON.stringify(lines));
});

test("places: AltGr letter lives on its base key; moved letter is visible again; order by frequency", () => {
  const places = fadePlaces(DEF);
  const free = Object.entries(DEF.g).filter(([, ch]) => !DEF.b.includes(ch));   // є й власна клавіша — головна вона
  assert.ok(free.length);
  for (const [base, ch] of free) assert.equal(places.get(ch), places.get(base));
  assert.equal(letterStep({ key: "AD01", step: 3 }, "AD01"), 3);
  assert.equal(letterStep({ key: "AD01", step: 3 }, "AD02"), 0);
  assert.equal(letterStep(undefined, "AD01"), 0);
  const order = fadeOrder(places, CORPUS.unigrams);
  assert.equal(order.length, places.size);
  assert.ok(CORPUS.unigrams[order[0]] >= CORPUS.unigrams[order[1]]);
});

test("fading from storage is untrusted", () => {
  const ok = { n: 20, acc: 95, ms: null, key: "AD01", step: 2, started: true };
  for (const bad of [null, [], "x", 5]) assert.deepEqual(cleanFading(bad), { level: 0, letters: {} });
  const data = JSON.parse(JSON.stringify({ level: 99, letters: { а: ok, б: { ...ok, step: 9 }, q: ok, в: { ...ok, acc: "1" }, аб: ok, г: null } }));
  assert.deepEqual(cleanFading(data), { level: 4, letters: { а: ok } });
  assert.equal(cleanFading({ level: 1.5 }).level, 0);
});

test("letters drill: 2–3 chars, exactly one chosen letter in each, 3–4 in a row, every letter used", () => {
  const ws = new WordSource(new Map(), CORPUS.bigrams, seeded(7));
  const chosen = ["ж", "ф", "'", ","];
  for (let i = 0; i < 50; i++) {
    const grams = ws.letterDrillLine(chosen, DRILL_CHARS, 200).split(" ");
    const hit = grams.map((g) => {
      assert.ok(g.length === 2 || g.length === 3, g);
      const found = [...g].filter((c) => chosen.includes(c));
      assert.equal(found.length, 1, g);
      if (found[0] === "'") assert.ok(!g.startsWith("'"), g);
      if (found[0] === ",") assert.ok(g.endsWith(","), g);
      return found[0];
    });
    assert.equal(new Set(hit).size, chosen.length);
    const runs = hit.join("").match(/(.)\1*/gu).map((r) => r.length);
    assert.ok(runs.every((n) => n === 3 || n === 4), runs.join());
  }
  assert.equal(ws.letterDrillLine([], DRILL_CHARS), "");
  assert.equal(ws.letterDrillLine(["q"], DRILL_CHARS), "");
  assert.ok(ws.letterDrillLine(DRILL_CHARS, DRILL_CHARS).length >= 50);   // вибрано всі
});

test("history keeps runs of «Літери»", () => {
  assert.equal(cleanHistory([{ i: 1, t: 1, cpm: 100, acc: 99, mode: "letters", n: 50, c: [] }]).length, 1);
});
