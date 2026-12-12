// Скін до першого малювання (звичайний скрипт у <head>, без import): лише data-skin на <html>.
// Решту (іконки, колір смуги, перевірку за списком) робить js/skins.js з main.js.
// Сховище недовірене: беремо тільки коротке слово з латинських літер, інакше — нічого.
(function () {
  "use strict";
  try {
    var raw = window.localStorage.getItem("ukr-trainer.v1.settings");
    if (!raw || raw.length > 200000) return;
    var skin = JSON.parse(raw).skin;
    if (typeof skin === "string" && /^[a-z]{1,20}$/.test(skin) && skin !== "nostalgia") {
      document.documentElement.setAttribute("data-skin", skin);
    }
  } catch (e) { /* нема сховища чи зіпсоване — «Ностальгія» */ }
}());
