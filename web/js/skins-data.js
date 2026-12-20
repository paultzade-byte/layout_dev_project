// згенеровано scripts/build_web_skins.py — не редагувати (джерело: config/skins.json)
export const DEFAULT_SKIN = "nostalgia";
// порядок — як у налаштуваннях; bg — колір смуги браузера (theme-color), null — як у index.html
export const SKINS = [
  {"id": "nostalgia", "title": "Ностальгія", "dark": true, "bg": null},
  {"id": "paper", "title": "Папір", "dark": false, "bg": "#ede3cf"},
  {"id": "instrument", "title": "Прилад", "dark": true, "bg": "#141516"},
  {"id": "editorial", "title": "Редакція", "dark": false, "bg": "#ecedef"},
  {"id": "riso", "title": "Ризограф", "dark": false, "bg": "#f4efe3"},
  {"id": "relief", "title": "Рельєф", "dark": false, "bg": "#e7e4de"},
  {"id": "planet", "title": "Планета", "dark": true, "bg": "#0b1a2e"},
  {"id": "matrix", "title": "Матриця", "dark": true, "bg": "#050806"},
];
// фічафлаг skins (config/features.json): false — лише «Ностальгія», «Вигляд» у ⚙ сховано
export const SKINS_ENABLED = true;
