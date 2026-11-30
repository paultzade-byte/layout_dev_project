// Стартова розкладка й адреса (web/js/start.js): PWA з домашнього екрана має відкриватись
// з тією розкладкою, з якої її додали (баг 2026-11-30: Corne -> відкривалась звичайна).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { decode, encode, isCorne } from "../js/codec.js";
import { startLayout, ownHash } from "../js/start.js";

const here = dirname(fileURLToPath(import.meta.url));
const V = JSON.parse(readFileSync(join(here, "vectors.json"), "utf8"));
const data = (f) => JSON.parse(readFileSync(join(here, "..", "data", f), "utf8"));
const DEF = decode(encode(data("default_layout.json"))).payload;
const CORNE = decode(V.good[3].code).payload;

test("вбудована Corne на сайті = Corne з векторів (scripts/build_web_data.py)", () => {
  const c = data("default_corne.json");
  assert.deepEqual(c, V.good[3].payload);
  assert.ok(decode(encode(c)).ok);
  assert.ok(isCorne(c));
});

test("sw.js кешує вбудовану Corne (без неї офлайн PWA не стартує)", () => {
  assert.match(readFileSync(join(here, "..", "sw.js"), "utf8"), /"\.\/data\/default_corne\.json"/);
});

test("manifest без start_url: PWA відкривається адресою, з якої її додали (з #L=)", () => {
  const m = JSON.parse(readFileSync(join(here, "..", "manifest.webmanifest"), "utf8"));
  assert.equal(m.start_url, undefined);
  assert.equal(m.scope, "./");
});

test("гола адреса: збережена, інакше стандартна; у PWA без збереженої — спитати", () => {
  assert.deepEqual(startLayout({ hashLayout: null, saved: null, standalone: false, def: DEF }),
    { payload: DEF, source: "default", save: false, ask: false });
  assert.deepEqual(startLayout({ hashLayout: null, saved: null, standalone: true, def: DEF }),
    { payload: DEF, source: "default", save: false, ask: true });
  assert.deepEqual(startLayout({ hashLayout: null, saved: CORNE, standalone: true, def: DEF }),
    { payload: CORNE, source: "saved", save: false, ask: false });
});

test("#L=Corne у Safari — тестова; у PWA з порожнім сховищем — одразу своя й зберігається", () => {
  assert.deepEqual(startLayout({ hashLayout: CORNE, saved: null, standalone: false, def: DEF }),
    { payload: CORNE, source: "test", save: false, ask: false });
  assert.deepEqual(startLayout({ hashLayout: CORNE, saved: null, standalone: true, def: DEF }),
    { payload: CORNE, source: "saved", save: true, ask: false });
});

test("#L= збереженої — не тестова; #L= іншої при збереженій — тестова навіть у PWA", () => {
  for (const standalone of [false, true]) {
    assert.equal(startLayout({ hashLayout: CORNE, saved: CORNE, standalone, def: DEF }).source, "saved");
    const r = startLayout({ hashLayout: DEF, saved: CORNE, standalone, def: DEF });
    assert.equal(r.source, "test");
    assert.equal(r.save, false);
  }
});

test("адреса своєї розкладки: збережена — #L=код, стандартна й тестова — без", () => {
  assert.equal(ownHash("saved", "abc"), "#L=abc");
  assert.equal(ownHash("default", "abc"), "");
  assert.equal(ownHash("test", "abc"), "");
});
