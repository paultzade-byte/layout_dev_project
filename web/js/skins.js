// Скіни сайту (⚙ → Вигляд): який скін, чи брати його іконку. Без власного стану — значення живуть
// у налаштуваннях (storage.js, ключ settings: skin, skinIcon). Список і назви — js/skins-data.js
// (генерує scripts/build_web_skins.py з config/skins.json). Ранній показ без «блимання» —
// js/skin-boot.js у <head> (та сама перевірка, без import).

import { SKINS, DEFAULT_SKIN, SKINS_ENABLED } from "./skins-data.js";
import { oneOf, bool } from "./storage.js";

export { SKINS, DEFAULT_SKIN, SKINS_ENABLED };
export const SKIN_IDS = SKINS.map((s) => s.id);

// налаштування зі сховища (недовірені) -> {skin, skinIcon}; enabled — фічафлаг skins
// (config/features.json): вимкнено — завжди «Ностальгія», стара іконка
export function cleanSkinSettings(s, enabled = SKINS_ENABLED) {
  const o = s && typeof s === "object" ? s : {};
  if (!enabled) return { skin: DEFAULT_SKIN, skinIcon: false };
  return { skin: oneOf(o.skin, SKIN_IDS, DEFAULT_SKIN), skinIcon: bool(o.skinIcon, false) };
}

// адреси іконок: «Ностальгія» або вимкнена галочка — старі icons/*.png
export function iconHrefs(skin, styled) {
  const dir = styled && skin !== DEFAULT_SKIN && SKIN_IDS.includes(skin) ? `./icons/skins/${skin}/` : "./icons/";
  return { icon: `${dir}icon-192.png`, apple: `${dir}apple-touch-icon.png` };
}

// Застосувати до документа: data-skin на <html> («Ностальгія» — без атрибута, тобто style.css як є),
// іконки вкладки / домашнього екрана, колір смуги браузера. doc — document (або підробка в тестах).
export function applySkin(doc, skin, styled) {
  const id = oneOf(skin, SKIN_IDS, DEFAULT_SKIN);
  const root = doc.documentElement;
  if (id === DEFAULT_SKIN) delete root.dataset.skin;
  else root.dataset.skin = id;
  const hrefs = iconHrefs(id, styled);
  const icon = doc.querySelector('link[rel="icon"]');
  const apple = doc.querySelector('link[rel="apple-touch-icon"]');
  if (icon) icon.setAttribute("href", hrefs.icon);
  if (apple) apple.setAttribute("href", hrefs.apple);
  const meta = doc.querySelector('meta[name="theme-color"]');
  if (meta) {
    if (!meta.dataset.base) meta.dataset.base = meta.getAttribute("content") || "";
    meta.setAttribute("content", SKINS.find((s) => s.id === id).bg || meta.dataset.base);
  }
  return id;
}
