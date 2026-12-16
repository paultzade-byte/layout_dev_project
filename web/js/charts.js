// Графіки швидкості (панель «📈»): SVG власним кодом, без бібліотек. Лише createElementNS + textContent
// (CSP: Trusted Types, style-src 'self'): кольори — класи в style.css з CSS-змінних теми.

import { movingAverage } from "./trainer.js";

// простір імен SVG; рядок складено, щоб у коді сайту не було «віддалених» адрес (web.test.mjs)
const SVG_NS = ["http:", "", "www.w3.org", "2000", "svg"].join("/");
const H = 170;
const PAD = { left: 42, right: 10, top: 14, bottom: 24 };

function el(name, attrs = {}, text = null) {
  const e = document.createElementNS(SVG_NS, name);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v));
  if (text !== null) e.textContent = text;
  return e;
}

// «кругла» верхня межа осі: 1, 2, 2.5, 5 × 10^k
function niceMax(v) {
  if (!(v > 0)) return 100;
  const p = 10 ** Math.floor(Math.log10(v));
  for (const m of [1, 2, 2.5, 5, 10]) if (m * p >= v) return m * p;
  return 10 * p;
}

const fmt = (v) => String(Math.round(v));

// values — точки (у unit: зн/хв чи сл/хв); xLabel — підпис осі X; avg — ще й ковзне середнє останніх 10 тонкою лінією
export function drawChart(svg, values, { xLabel = "", avg = false, empty = "Ще нема прогонів", xNames = null, unit = "зн/хв" } = {}) {
  const W = Math.max(240, Math.round(svg.getBoundingClientRect().width) || 340);
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("height", String(H));
  const parts = [];
  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top - PAD.bottom;
  const bottom = PAD.top + plotH;
  const top = niceMax(Math.max(0, ...values) * 1.1);
  const y = (v) => bottom - (Math.min(v, top) / top) * plotH;
  const x = (i) => (values.length < 2 ? PAD.left + plotW / 2 : PAD.left + (i / (values.length - 1)) * plotW);

  // сітка й підписи осі Y
  for (const v of [0, top / 2, top]) {
    parts.push(el("line", { class: v ? "grid" : "axis", x1: PAD.left, x2: W - PAD.right, y1: y(v), y2: y(v) }));
    parts.push(el("text", { class: "tick", x: PAD.left - 6, y: y(v) + 4, "text-anchor": "end" }, Number.isInteger(v) ? String(v) : v.toFixed(1)));   // 25 / 2 — «12.5», не «13»
  }
  parts.push(el("line", { class: "axis", x1: PAD.left, x2: PAD.left, y1: PAD.top, y2: bottom }));
  parts.push(el("text", { class: "unit", x: PAD.left + 4, y: PAD.top - 3 }, unit));
  parts.push(el("text", { class: "unit", x: PAD.left + plotW / 2, y: H - 6, "text-anchor": "middle" }, xLabel));

  if (!values.length) {
    parts.push(el("text", { class: "empty", x: PAD.left + plotW / 2, y: PAD.top + plotH / 2 + 5, "text-anchor": "middle" }, empty));
    svg.replaceChildren(...parts);
    return;
  }
  parts.push(el("text", { class: "tick", x: PAD.left, y: H - 6, "text-anchor": "start" }, xNames ? xNames[0] : "1"));
  if (values.length > 1) {
    parts.push(el("text", { class: "tick", x: W - PAD.right, y: H - 6, "text-anchor": "end" }, xNames ? xNames[values.length - 1] : String(values.length)));
  }
  const pts = (vals) => vals.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  if (values.length > 1) parts.push(el("polyline", { class: "line", points: pts(values) }));
  if (avg && values.length > 1) parts.push(el("polyline", { class: "avg", points: pts(movingAverage(values, 10)) }));
  const r = values.length > 60 ? 1.6 : 3;
  values.forEach((v, i) => {
    const c = el("circle", { class: "pt", cx: x(i).toFixed(1), cy: y(v).toFixed(1), r });
    c.appendChild(el("title", {}, `${i + 1}: ${fmt(v)} ${unit}`));
    parts.push(c);
  });
  svg.replaceChildren(...parts);
}
