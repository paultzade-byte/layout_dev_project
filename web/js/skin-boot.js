// згенеровано scripts/build_web_skins.py — не редагувати (джерело: config/skins.json)
// Скін до першого малювання (звичайний скрипт у <head>, без import): data-skin на <html> та іконки
// скіна, якщо їх увімкнено. На index.html далі все одно js/skins.js (колір смуги, зміни в ⚙). Сховище недовірене: лише назва
// зі списку нових скінів, інакше — нічого («Ностальгія»).
(function () {
  "use strict";
  var SKINS = ["paper", "instrument", "editorial", "riso", "relief", "planet", "matrix"];
  try {
    var raw = window.localStorage.getItem("ukr-trainer.v1.settings");
    if (!raw || raw.length > 200000) return;
    var s = JSON.parse(raw);
    var skin = s && s.skin;
    if (typeof skin !== "string" || SKINS.indexOf(skin) < 0) return;
    document.documentElement.setAttribute("data-skin", skin);
    if (s.skinIcon === true) {   // «Іконка в стилі скіна» (і на keytest.html, де main.js нема)
      var dir = "./icons/skins/" + skin + "/";
      var icon = document.querySelector('link[rel="icon"]');
      var apple = document.querySelector('link[rel="apple-touch-icon"]');
      if (icon) icon.setAttribute("href", dir + "icon-192.png");
      if (apple) apple.setAttribute("href", dir + "apple-touch-icon.png");
    }
  } catch (e) { /* нема сховища чи зіпсоване — «Ностальгія» */ }
}());
