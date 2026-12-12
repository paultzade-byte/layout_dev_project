// згенеровано scripts/build_web_skins.py — не редагувати (джерело: config/skins.json)
// Скін до першого малювання (звичайний скрипт у <head>, без import): data-skin на <html>.
// Решту (іконки, колір смуги) робить js/skins.js з main.js. Сховище недовірене: лише назва
// зі списку нових скінів, інакше — нічого («Ностальгія»).
(function () {
  "use strict";
  var SKINS = ["paper", "instrument", "editorial", "riso", "relief"];
  try {
    var raw = window.localStorage.getItem("ukr-trainer.v1.settings");
    if (!raw || raw.length > 200000) return;
    var s = JSON.parse(raw);
    var skin = s && s.skin;
    if (typeof skin !== "string" || SKINS.indexOf(skin) < 0) return;
    document.documentElement.setAttribute("data-skin", skin);
  } catch (e) { /* нема сховища чи зіпсоване — «Ностальгія» */ }
}());
