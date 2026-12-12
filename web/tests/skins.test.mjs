// Скіни сайту: css/skins.css і js/skins-data.js з config/skins.json, контраст, налаштування, іконки.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

import { SKINS, DEFAULT_SKIN, SKIN_IDS, SKINS_ENABLED, cleanSkinSettings, iconHrefs, applySkin } from "../js/skins.js";
import * as store from "../js/storage.js";

const here = dirname(fileURLToPath(import.meta.url));
const web = join(here, "..");
const CONFIG = JSON.parse(readFileSync(join(web, "..", "config", "skins.json"), "utf8"));
const CSS = readFileSync(join(web, "css", "skins.css"), "utf8");
const INDEX = readFileSync(join(web, "index.html"), "utf8");

// змінні блоку :root[data-skin="id"] { … }
function vars(id) {
  const m = CSS.match(new RegExp(`:root\\[data-skin="${id}"\\] \\{([^}]*)\\}`));
  if (!m) return null;
  return Object.fromEntries([...m[1].matchAll(/((?:--)?[\w-]+): ([^;]+);/g)].map((x) => [x[1], x[2].trim()]));
}

function lum(hex) {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((x) => (x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
}
const contrast = (a, b) => {
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

// ---------------------------------------------------------------- згенероване
test("skins-data.js: order, titles and default from config/skins.json", () => {
  assert.equal(DEFAULT_SKIN, CONFIG.default);
  assert.deepEqual(SKIN_IDS, CONFIG.order);
  for (const s of SKINS) {
    assert.equal(s.title, CONFIG.skins[s.id].title);
    assert.equal(s.dark, CONFIG.skins[s.id].dark);
  }
});

test("skins.css: generated header, one block per new skin, nostalgia untouched", () => {
  assert.match(CSS, /згенеровано scripts\/build_web_skins\.py — не редагувати/);
  assert.equal(vars(DEFAULT_SKIN), null, "«Ностальгія» — це style.css, без блоку змінних");
  for (const id of CONFIG.order.filter((s) => s !== CONFIG.default)) {
    const v = vars(id);
    assert.ok(v, id);
    const sk = CONFIG.skins[id];
    assert.equal(v["--bg"], sk.bg, id);
    assert.equal(v["--fg"], sk.text, id);
    assert.equal(v["--card"], sk.panel, id);
    assert.equal(v["color-scheme"], sk.dark ? "dark" : "light", id);
    assert.equal(v["--radius"], `${sk.radius}px`, id);
    for (const f of ["pinky", "ring", "middle", "index", "thumb"]) assert.equal(v[`--f-${f}`], sk.fingers[f], `${id} ${f}`);
    for (const [g, c] of Object.entries(sk.groups)) assert.equal(v[`--g-${g}`], c, `${id} ${g}`);
    assert.ok(CSS.includes(`.swatch[data-swatch="${id}"] i:nth-child(4)`), id);
  }
  assert.ok(CSS.includes(`.swatch[data-swatch="${DEFAULT_SKIN}"] i:nth-child(1)`));
  // усе, що бере style.css від скіна, визначено в кожному блоці
  const used = new Set([...readFileSync(join(web, "css", "style.css"), "utf8").matchAll(/var\((--[\w-]+)/g)].map((m) => m[1]));
  for (const id of CONFIG.order.filter((s) => s !== CONFIG.default)) {
    for (const name of used) if (!["--k", "--k-fit", "--board-w", "--board-scale"].includes(name)) assert.ok(name in vars(id), `${id} ${name}`);
  }
});

test("board key radius scales with key size (small phone keys stay keys, not circles)", () => {
  for (const id of CONFIG.order.filter((s) => s !== CONFIG.default)) {
    const m = CSS.match(new RegExp(`:root\\[data-skin="${id}"\\] \\.board \\.key:not\\(\\.mod\\) \\{ border-radius: ([^;]+);`));
    assert.ok(m, id);
    assert.equal(m[1], "min(var(--radius), calc(var(--k) * .2))", id);
  }
});

test("pressed mode button keeps the accent border in every skin (ink sets its own border)", () => {
  for (const id of CONFIG.order.filter((s) => s !== CONFIG.default)) {
    const group = CSS.indexOf(`:root[data-skin="${id}"] button[data-group] {`);
    const pressed = CSS.indexOf(`:root[data-skin="${id}"] .modes button[aria-pressed="true"] { border-color: var(--accent); }`);
    assert.ok(group >= 0 && pressed > group, id);   // більша специфічність і нижче за стиль групи
  }
});

test("every skin's text/background contrast ≥ 4.5:1", () => {
  for (const id of CONFIG.order.filter((s) => s !== CONFIG.default)) {
    const v = vars(id);
    const sk = CONFIG.skins[id];
    const pairs = [
      ["--fg", "--bg"], ["--fg", "--card"], ["--muted", "--bg"], ["--muted", "--card"],
      ["--accent-fg", "--accent"], ["--focus-fg", "--focus"], ["--link", "--card"],
      ["--btn-fg", "--btn"], ["--btn-fg", "--btn-hover"], ["--fg", "--key"],
      ["--key-fg", "--key-face"], ["--bad", "--card"], ["--bad", "--bad-bg"],
    ];
    const fingers = ["pinky", "ring", "middle", "index", "thumb"];
    if (sk.key_style === "tint") pairs.push(...fingers.map((f) => ["--key-fg", `--f-${f}`]));
    if (sk.key_style === "ink") pairs.push(...fingers.map((f) => ["--key-fg", `--ff-${f}`]));
    if (sk.button_style === "tint") pairs.push(...Object.keys(sk.groups).map((g) => ["--btn-fg", `--g-${g}`]));
    for (const bg of ["--bg", "--card"]) {      // лінія «середнє» на графіку — графіка, ≥ 3:1
      const r = contrast(v["--ok"], v[bg]);
      assert.ok(r >= 3, `${id}: --ok ${v["--ok"]} on ${bg} = ${r.toFixed(2)}`);
    }
    for (const [fg, bg] of pairs) {
      const r = contrast(v[fg], v[bg]);
      assert.ok(r >= 4.5, `${id}: ${fg} ${v[fg]} on ${bg} ${v[bg]} = ${r.toFixed(2)}`);
    }
  }
});

// ---------------------------------------------------------------- налаштування
test("skin settings from storage are sanitized", () => {
  assert.deepEqual(cleanSkinSettings(null, true), { skin: DEFAULT_SKIN, skinIcon: false });
  assert.deepEqual(cleanSkinSettings({ skin: "riso", skinIcon: true }, true), { skin: "riso", skinIcon: true });
  assert.deepEqual(cleanSkinSettings({ skin: "<img>", skinIcon: "yes" }, true), { skin: DEFAULT_SKIN, skinIcon: false });
  assert.deepEqual(cleanSkinSettings({ skin: "__proto__", skinIcon: 1 }, true), { skin: DEFAULT_SKIN, skinIcon: false });
  assert.deepEqual(cleanSkinSettings("paper", true), { skin: DEFAULT_SKIN, skinIcon: false });
});

// фічафлаг skins (config/features.json): вимкнено — збережений скін ігнорується всюди
test("skins feature flag off: nostalgia only, «Вигляд» hidden, skin-boot applies nothing", () => {
  const flags = JSON.parse(readFileSync(join(web, "..", "config", "features.json"), "utf8"));
  assert.equal(SKINS_ENABLED, flags.skins === true, "запусти scripts/build_web_skins.py");
  assert.deepEqual(cleanSkinSettings({ skin: "riso", skinIcon: true }, false), { skin: DEFAULT_SKIN, skinIcon: false });
  if (SKINS_ENABLED) return;
  assert.deepEqual(cleanSkinSettings({ skin: "riso", skinIcon: true }), { skin: DEFAULT_SKIN, skinIcon: false });
  const l = { 'link[rel="icon"]': link("./icons/icon-192.png") };
  assert.equal(boot(JSON.stringify({ skin: "riso", skinIcon: true }), l), null);
  assert.equal(l['link[rel="icon"]'].href, "./icons/icon-192.png");
  assert.match(readFileSync(join(web, "index.html"), "utf8"), /<div id="skinBox">/);
});

test("icon hrefs: skin icons only when on and not nostalgia; files exist", () => {
  assert.deepEqual(iconHrefs("paper", false), { icon: "./icons/icon-192.png", apple: "./icons/apple-touch-icon.png" });
  assert.deepEqual(iconHrefs(DEFAULT_SKIN, true), { icon: "./icons/icon-192.png", apple: "./icons/apple-touch-icon.png" });
  assert.deepEqual(iconHrefs("../x", true), { icon: "./icons/icon-192.png", apple: "./icons/apple-touch-icon.png" });
  for (const id of SKIN_IDS) {
    for (const on of [true, false]) {
      const h = iconHrefs(id, on);
      if (on && id !== DEFAULT_SKIN) assert.equal(h.icon, `./icons/skins/${id}/icon-192.png`);
      for (const p of Object.values(h)) assert.ok(existsSync(join(web, p)), p);
    }
  }
  // index.html стартує зі старих іконок — їх і повертаємо
  assert.match(INDEX, /<link rel="icon" href="\.\/icons\/icon-192\.png"/);
  assert.match(INDEX, /<link rel="apple-touch-icon" href="\.\/icons\/apple-touch-icon\.png">/);
});

// підробка документа: лише те, що чіпає applySkin
function fakeDoc() {
  const el = (attrs) => ({
    attrs: { ...attrs }, dataset: {},
    getAttribute(k) { return this.attrs[k] ?? null; },
    setAttribute(k, v) { this.attrs[k] = String(v); },
  });
  const nodes = {
    'link[rel="icon"]': el({ href: "./icons/icon-192.png" }),
    'link[rel="apple-touch-icon"]': el({ href: "./icons/apple-touch-icon.png" }),
    'meta[name="theme-color"]': el({ content: "#1f2a37" }),
  };
  return { documentElement: { dataset: {} }, querySelector: (q) => nodes[q] ?? null, nodes };
}

test("applySkin: data-skin, icons and theme-color, and back to nostalgia", () => {
  const d = fakeDoc();
  assert.equal(applySkin(d, "instrument", true), "instrument");
  assert.equal(d.documentElement.dataset.skin, "instrument");
  assert.equal(d.nodes['link[rel="icon"]'].attrs.href, "./icons/skins/instrument/icon-192.png");
  assert.equal(d.nodes['link[rel="apple-touch-icon"]'].attrs.href, "./icons/skins/instrument/apple-touch-icon.png");
  assert.equal(d.nodes['meta[name="theme-color"]'].attrs.content, CONFIG.skins.instrument.bg);
  applySkin(d, "instrument", false);
  assert.equal(d.nodes['link[rel="icon"]'].attrs.href, "./icons/icon-192.png");
  assert.equal(applySkin(d, "evil\"]", true), DEFAULT_SKIN);
  assert.equal("skin" in d.documentElement.dataset, false);
  assert.equal(d.nodes['link[rel="apple-touch-icon"]'].attrs.href, "./icons/apple-touch-icon.png");
  assert.equal(d.nodes['meta[name="theme-color"]'].attrs.content, "#1f2a37");
});

// skin-boot.js — звичайний скрипт: запускаємо у vm з підробленими window / document
function boot(raw, links = null) {
  const attrs = {};
  const ctx = {
    window: { localStorage: { getItem: (k) => (k === "ukr-trainer.v1.settings" ? raw : null) } },
    document: {
      documentElement: { setAttribute: (k, v) => { attrs[k] = v; } },
      querySelector: (q) => (links && links[q]) || null,
    },
  };
  vm.runInNewContext(readFileSync(join(web, "js", "skin-boot.js"), "utf8"), ctx);
  return attrs["data-skin"] ?? null;
}

function link(href) {
  return { href, setAttribute(k, v) { if (k === "href") this.href = v; } };
}

test("skin-boot.js swaps icons only when «Іконка в стилі скіна» is on (keytest.html has no main.js)", { skip: !SKINS_ENABLED && "фічафлаг skins вимкнено (config/features.json)" }, () => {
  const mk = () => ({ 'link[rel="icon"]': link("./icons/icon-192.png"), 'link[rel="apple-touch-icon"]': link("./icons/apple-touch-icon.png") });
  let l = mk();
  assert.equal(boot(JSON.stringify({ skin: "riso", skinIcon: true }), l), "riso");
  assert.equal(l['link[rel="icon"]'].href, "./icons/skins/riso/icon-192.png");
  assert.equal(l['link[rel="apple-touch-icon"]'].href, "./icons/skins/riso/apple-touch-icon.png");
  assert.ok(existsSync(join(web, l['link[rel="icon"]'].href)));
  for (const s of [{ skin: "riso", skinIcon: false }, { skin: "riso", skinIcon: "true" }, { skin: "nostalgia", skinIcon: true }, { skin: "x/../", skinIcon: true }]) {
    l = mk();
    boot(JSON.stringify(s), l);
    assert.equal(l['link[rel="icon"]'].href, "./icons/icon-192.png", JSON.stringify(s));
    assert.equal(l['link[rel="apple-touch-icon"]'].href, "./icons/apple-touch-icon.png", JSON.stringify(s));
  }
  const kt = { 'link[rel="icon"]': link("./icons/icon-192.png") };          // keytest.html: лише icon
  assert.equal(boot(JSON.stringify({ skin: "paper", skinIcon: true }), kt), "paper");
  assert.equal(kt['link[rel="icon"]'].href, "./icons/skins/paper/icon-192.png");
});

test("settings persist: saved skin is applied by skin-boot.js before first paint", { skip: !SKINS_ENABLED && "фічафлаг skins вимкнено (config/features.json)" }, () => {
  const mem = new Map();
  globalThis.window = { localStorage: { getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, v), removeItem: (k) => mem.delete(k) } };
  try {
    assert.ok(store.save("settings", { mode: "words", skin: "relief", skinIcon: true }));
    assert.deepEqual(cleanSkinSettings(store.load("settings", {})), { skin: "relief", skinIcon: true });
    assert.equal(boot(mem.get("ukr-trainer.v1.settings")), "relief");
  } finally {
    delete globalThis.window;
  }
  assert.equal(boot(null), null);
  assert.equal(boot("{не json"), null);
  assert.equal(boot(JSON.stringify({ skin: "nostalgia" })), null);
  assert.equal(boot(JSON.stringify({ skin: '"]<script>' })), null);
  assert.equal(boot(JSON.stringify({ skin: 5 })), null);
  assert.equal(boot("null"), null);
  assert.equal(boot(JSON.stringify({ skin: "unknown" })), null, "схоже на назву, але не скін — нічого");
  assert.equal(boot(JSON.stringify({ skin: "constructor" })), null);
  for (const id of SKIN_IDS) assert.equal(boot(JSON.stringify({ skin: id })), id === DEFAULT_SKIN ? null : id, id);
});

test("index.html: boot script in head, skins.css, gear, skin list, icon toggle, emblem", () => {
  const head = INDEX.slice(0, INDEX.indexOf("</head>"));
  assert.match(head, /<link rel="stylesheet" href="\.\/css\/skins\.css">/);
  assert.match(head, /<script src="\.\/js\/skin-boot\.js"><\/script>/);
  assert.match(INDEX, /<button id="settingsBtn"[^>]*aria-label="Налаштування"[^>]*>[\s\S]*?<svg class="ico"/);
  assert.match(INDEX, /id="skinList"[^>]*role="radiogroup"/);
  assert.match(INDEX, /<input id="skinIcon" type="checkbox"> Іконка в стилі скіна/);
  assert.match(INDEX, /<svg class="emblem"[\s\S]*?class="dot"[\s\S]*?class="dot"[\s\S]*?class="stem"/);
  const keytest = readFileSync(join(web, "keytest.html"), "utf8");
  assert.match(keytest, /css\/skins\.css/);
  assert.match(keytest, /js\/skin-boot\.js/);
});
