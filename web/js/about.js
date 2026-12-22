// «Про тренажер» (ⓘ): версія сайту. Єдине джерело версії — core/about.py (VERSION);
// тут мусить бути те саме значення (тести web/tests/web.test.mjs і tests/test_web_version.py).
// Перед релізом — підняти в обох місцях.
export const VERSION = "0.1.0-beta.10";

// Вписати версію в панель «Про тренажер» (лише textContent — CSP + Trusted Types).
export function fillAbout(doc) {
  const el = doc.getElementById("aboutVersion");
  if (el) el.textContent = `Версія ${VERSION}`;
}
