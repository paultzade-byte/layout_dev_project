// Corne: переклад з розкладки на клавіатурі в розкладку на дошці (js/corne.js)
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { decode, encode, keymap } from "../js/codec.js";
import { CorneTranslator, DEFAULT_ROWS, keyboardRows, parseKeyboard } from "../js/corne.js";

const read = (name) => JSON.parse(readFileSync(new URL(`../data/${name}`, import.meta.url), "utf8"));
const CORNE = read("default_corne.json");
const TYPED = " Шбудї      юглях\nжснокт    иіравщ\nФ,пьчц      єзмейʼ\n";
// інша розкладка на дошці: стартова Corne до 2026-12-30 (й , ф ' на інших місцях)
const OTHER = parseKeyboard("шбудї юглях\nжснокт иіравщ\n'йпьчц єзме,ф").payload;

test("rows as the author typed them -> positions; round-trip through text and code", () => {
  const r = parseKeyboard(TYPED);
  assert.ok(r.ok, r.error);
  const km = keymap(r.payload);
  const at = { P0: "ш", P4: "ї", P5: "ж", P10: "т", P38: "ф", P11: ",", P15: "ц", P16: "ю", P20: "х", P21: "и", P31: "щ", P26: "є", P30: "й", P39: "'" };
  for (const [key, ch] of Object.entries(at)) assert.equal(km[key][0], ch, key);
  assert.equal(km.P10[2], "ґ");
  assert.equal(keyboardRows(r.payload), DEFAULT_ROWS);
  assert.deepEqual(parseKeyboard(DEFAULT_ROWS).payload, r.payload);
  assert.deepEqual(decode(encode(r.payload)).payload, r.payload);
  assert.deepEqual(parseKeyboard(encode(CORNE)).payload, decode(encode(CORNE)).payload);
});

test("bad keyboard layouts are refused with a reason", () => {
  assert.match(parseKeyboard("").error, /34/);
  assert.match(parseKeyboard(TYPED.replace("ю", "")).error, /33/);
  assert.match(parseKeyboard(TYPED.replace("ю", "г")).error, /бракує: ю/);
  assert.match(parseKeyboard(encode(read("default_layout.json"))).error, /не для Corne/);
});

test("every key gives the letter of the same position, with Shift and AltGr", () => {
  const from = parseKeyboard(TYPED).payload;
  const tr = new CorneTranslator(from, OTHER);
  const a = keymap(from);
  const b = keymap(OTHER);
  for (const key of Object.keys(a)) assert.equal(tr.translate(a[key][0]), b[key][0], key);
  assert.equal(tr.translate("ʼ"), "ф");          // прошивка шле ʼ
  assert.equal(tr.translate("Ф"), "'");
  assert.equal(tr.translate("Й"), ".");          // Shift+кома на новій розкладці
  assert.equal(tr.translate("."), "Й");
  assert.equal(tr.translate("ґ"), "ґ");
  assert.equal(tr.translate("Ґ"), "Ґ");
  assert.equal(tr.translate(" "), " ");
  assert.equal(tr.translate("-"), "-");
  assert.equal(tr.translate("q"), null);
  assert.equal(tr.same, false);
  assert.equal(new CorneTranslator(from, from).same, true);
  assert.equal(new CorneTranslator(from, CORNE).same, true);   // стартова = та, що на клавіатурі автора
  const { g, ...noAltgr } = OTHER;
  assert.equal(new CorneTranslator(from, noAltgr).translate("ґ"), "ґ");
});
