// Яку розкладку брати на старті й що тримати в адресі. Без DOM — тестується в node.
//
// Чому так: на iPhone Safari і тренажер з домашнього екрана (PWA) мають окремі сховища, а PWA
// відкривається тією адресою, з якої її додали. Тож код своєї розкладки завжди лежить в адресі
// (#L=…), і PWA на першому запуску бере його звідти та зберігає в себе.

import { encode } from "./codec.js";

// hashLayout — розкладка з #L= (уже перевірена decode) або null; saved — збережена або null.
// -> {payload, source: default|saved|test, save: записати payload у сховище, ask: спитати, яка клава}
export function startLayout({ hashLayout, saved, standalone, def }) {
  if (hashLayout) {
    if (saved && encode(saved) === encode(hashLayout)) return { payload: saved, source: "saved", save: false, ask: false };
    // PWA з порожнім сховищем: адреса з кодом — це адреса, з якої її встановили, тобто вибір людини
    if (standalone && !saved) return { payload: hashLayout, source: "saved", save: true, ask: false };
    return { payload: hashLayout, source: "test", save: false, ask: false };
  }
  if (saved) return { payload: saved, source: "saved", save: false, ask: false };
  // PWA без коду в адресі й без збереженої — спитати Звичайна / Corne, а не мовчки дати Звичайну
  return { payload: def, source: "default", save: false, ask: Boolean(standalone) };
}

// фрагмент адреси для своєї розкладки: збережена — #L=код, стандартна — без фрагмента
export const ownHash = (source, code) => (source === "saved" && code ? `#L=${code}` : "");
