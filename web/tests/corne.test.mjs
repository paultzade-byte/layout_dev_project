// Corne (спліт 3x6+3, "k":"corne_42") на сайті: код, keymap, рівні, сітка. node --test web/tests
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import {
  decode, encode, keymap, layoutId, keysOf, CORNE_IDS, CORNE_GRID, CORNE_THUMBS, CORNE_SPACE,
} from "../js/codec.js";
import { makeOrder, lettersAt, levelCount } from "../js/trainer.js";

const here = dirname(fileURLToPath(import.meta.url));
const V = JSON.parse(readFileSync(join(here, "vectors.json"), "utf8"));
const DEF = JSON.parse(readFileSync(join(here, "..", "data", "default_layout.json"), "utf8"));
const CORPUS = JSON.parse(readFileSync(join(here, "..", "data", "corpus.json"), "utf8"));

// стартова розкладка corne_42 з geometry.json (default), у порядку CORNE_IDS
const CORNE_B = [..."хвс'шємрнтгбдплчфуокжьиаеізяцю,їйщ"];
const CORNE = { v: 1, n: "Спліт", k: "corne_42", b: CORNE_B, g: { "г": "ґ" } };
const raw = (obj) => Buffer.from(typeof obj === "string" ? obj : JSON.stringify(obj)).toString("base64url");

test("corne: field order v, n, k, b, g and round-trip", () => {
  const code = encode(CORNE);
  assert.equal(Buffer.from(code, "base64url").toString(),
    `{"v":1,"n":"Спліт","k":"corne_42","b":${JSON.stringify(CORNE_B)},"g":{"г":"ґ"}}`);
  const r = decode(code);
  assert.ok(r.ok, r.error);
  assert.deepEqual(r.payload, CORNE);
  const noG = { v: 1, n: "Спліт", k: "corne_42", b: CORNE_B };
  assert.deepEqual(decode(encode(noG)).payload, noG);
  // порядок полів у вхідному об'єкті не впливає на код
  assert.equal(encode({ b: CORNE_B, g: CORNE.g, k: "corne_42", n: "Спліт", v: 1 }), code);
});

test("old codes without k: byte-for-byte unchanged", () => {
  for (const { payload, code } of V.good.filter((x) => x.payload.k === undefined)) {
    assert.equal(encode(payload), code);
    assert.equal(Buffer.from(code, "base64url").toString().includes('"k"'), false);
  }
  assert.equal(encode(DEF), raw({ v: DEF.v, n: DEF.n, b: DEF.b, ...(DEF.g ? { g: DEF.g } : {}) }));
});

test("corne: bad codes rejected", () => {
  const bad = {
    "невідома клавіатура": { ...CORNE, k: "planck" },
    "k не рядок": { ...CORNE, k: 42 },
    "k порожній": { ...CORNE, k: "" },
    "k null": { ...CORNE, k: null },
    "35 клавіш у Corne": { ...CORNE, b: [...CORNE_B, "ґ"] },
    "33 клавіші в Corne": { ...CORNE, b: CORNE_B.slice(0, 33) },
    "34 клавіші без k": { v: 1, n: "x", b: CORNE_B },
    "дубль": { ...CORNE, b: [...CORNE_B.slice(0, 33), "х"] },
    "пробіл на клавіші": { ...CORNE, b: [...CORNE_B.slice(0, 33), " "] },
    "AltGr не з b": { ...CORNE, g: { "q": "ґ" } },
    "зайве поле": { ...CORNE, x: 1 },
  };
  for (const [why, payload] of Object.entries(bad)) {
    const r = decode(raw(payload));
    assert.equal(r.ok, false, why);
    assert.ok(!/[<>]/.test(r.error), why);
    assert.throws(() => encode(payload), undefined, why);
  }
  assert.equal(decode(raw({ ...CORNE, k: "planck" })).error, "невідома клавіатура");
});

test("corne keymap: P<id>, Shift rules, AltGr, no number row", () => {
  const km = keymap(CORNE);
  assert.deepEqual(Object.keys(km), CORNE_IDS.map((id) => `P${id}`));
  assert.deepEqual(km.P0, ["х", "Х", null, null]);
  assert.deepEqual(km.P30, [",", ".", null, null]);     // кома/крапка на одній клавіші
  assert.deepEqual(km.P3, ["'", "ʼ", null, null]);
  assert.deepEqual(km.P10, ["г", "Г", "ґ", "Ґ"]);
  assert.deepEqual(km.P39, ["щ", "Щ", null, null]);
  assert.equal(km.AE01, undefined);
  assert.equal(km.AC01, undefined);
  for (const name of ["corne_keymap", "keymap_corne"]) {
    if (V[name] && V.good.some((x) => x.payload.k)) {
      assert.deepEqual(keymap(V.good.find((x) => x.payload.k).payload), V[name], name);
    }
  }
});

test("layoutId: ANSI unchanged by the k extension, Corne differs from ANSI", () => {
  // значення FNV-1a для payload без k зафіксоване до розширення формату — ключі статистики
  // користувачів (stats.<id>) не мають змінитися
  const legacy = (p) => {
    let h = 0x811c9dc5;
    for (const x of new TextEncoder().encode(JSON.stringify([p.b, Object.entries(p.g || {}).sort()]))) {
      h ^= x; h = Math.imul(h, 0x01000193) >>> 0;
    }
    return h.toString(16).padStart(8, "0");
  };
  assert.equal(layoutId(DEF), legacy(DEF));
  for (const { payload } of V.good.filter((x) => x.payload.k === undefined)) assert.equal(layoutId(payload), legacy(payload));
  const same = { v: 1, n: "x", b: CORNE_B, g: CORNE.g };
  assert.notEqual(layoutId(CORNE), layoutId(same));
  assert.equal(layoutId(CORNE), layoutId({ ...CORNE, n: "інша" }));
});

test("corne levels: home row = row 1, all letters at the top", () => {
  const order = makeOrder(CORNE, CORPUS.unigrams);
  const home = CORNE_GRID.filter((p) => p.row === 1).map((p) => CORNE_B[CORNE_IDS.indexOf(p.id)])
    .filter((c) => /\p{L}/u.test(c));
  assert.equal(home.length, 12);
  assert.deepEqual(new Set(lettersAt(order, 0)), new Set(home));
  const top = lettersAt(order, levelCount(order) - 1);
  for (const ch of "абвгґдеєжзиіїйклмнопрстуфхцчшщьюя'") assert.ok(top.includes(ch), ch);
  assert.ok(top.includes(","));
});

test("corne grid: keysOf order, ids unique, halves mirrored", () => {
  assert.deepEqual(CORNE_GRID.map((p) => p.id), CORNE_IDS);
  assert.equal(keysOf(CORNE).length, 34);
  const ids = [...CORNE_GRID, ...CORNE_THUMBS].map((p) => p.id);
  assert.equal(new Set(ids).size, 40);
  assert.ok(CORNE_THUMBS.some((t) => t.id === CORNE_SPACE));
  for (const hand of ["L", "R"]) assert.equal(CORNE_GRID.filter((p) => p.hand === hand).length, 17);
});

test("corne grid matches geometry.json (vectors)", { skip: !V.corne_grid && "vectors.json без corne_grid" }, () => {
  assert.deepEqual(CORNE_GRID, V.corne_grid.map(({ id, row, col, hand }) => ({ id, row, col, hand })));
});

test("corne thumbs match geometry.json (vectors)", { skip: !V.corne_thumbs && "vectors.json без corne_thumbs" }, () => {
  const pick = (p) => (typeof p === "number" ? p : ({ id: p.id, row: p.row, col: p.col, hand: p.hand }));
  const mine = CORNE_THUMBS.map((t) => ({ id: t.id, row: t.row, col: t.col, hand: t.hand }));
  const theirs = V.corne_thumbs.map(pick);
  if (typeof theirs[0] === "number") assert.deepEqual(mine.map((t) => t.id), theirs);
  else {
    const strip = (t) => Object.fromEntries(Object.entries(t).filter(([, v]) => v !== undefined));
    assert.deepEqual(mine.map((t, i) => Object.fromEntries(Object.keys(strip(theirs[i])).map((k) => [k, t[k]]))),
      theirs.map(strip));
  }
});
