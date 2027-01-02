// Офлайн: усі файли сайту кешуються при встановленні, далі віддаються з кешу.
// BUILD підставляє деплой (.github/workflows/pages.yml — хеш коміту): новий sw.js ->
// браузер ставить нову версію, а activate стирає старі кеші. Чужі адреси не кешуємо.
// Версію кешу вручну не піднімати: її міняє кожен деплой. Новий файл сайту — додати у FILES
// (тест «service worker precaches exactly the site files»).
const BUILD = "__BUILD__";
const CACHE = `ukr-trainer-${BUILD}`;
const FILES = [
  "./",
  "./index.html",
  "./keytest.html",
  "./manifest.webmanifest",
  "./css/style.css",
  "./css/skins.css",
  "./js/main.js",
  "./js/about.js",
  "./js/charts.js",
  "./js/codec.js",
  "./js/corne.js",
  "./js/fading.js",
  "./js/input.js",
  "./js/start.js",
  "./js/storage.js",
  "./js/text.js",
  "./js/trainer.js",
  "./js/keytest.js",
  "./js/skins-data.js",
  "./js/skins.js",
  "./js/skin-boot.js",
  "./data/default_layout.json",
  "./data/default_corne.json",
  "./data/quotes.json",
  "./data/corpus.json",
  "./icons/icon-192.png",
  "./icons/icon-512.png",
  "./icons/icon-maskable-512.png",
  "./icons/apple-touch-icon.png",
  // іконки скінів (⚙ → «Іконка в стилі скіна»)
  "./icons/skins/paper/icon-192.png",
  "./icons/skins/paper/icon-512.png",
  "./icons/skins/paper/icon-maskable-512.png",
  "./icons/skins/paper/apple-touch-icon.png",
  "./icons/skins/instrument/icon-192.png",
  "./icons/skins/instrument/icon-512.png",
  "./icons/skins/instrument/icon-maskable-512.png",
  "./icons/skins/instrument/apple-touch-icon.png",
  "./icons/skins/editorial/icon-192.png",
  "./icons/skins/editorial/icon-512.png",
  "./icons/skins/editorial/icon-maskable-512.png",
  "./icons/skins/editorial/apple-touch-icon.png",
  "./icons/skins/riso/icon-192.png",
  "./icons/skins/riso/icon-512.png",
  "./icons/skins/riso/icon-maskable-512.png",
  "./icons/skins/riso/apple-touch-icon.png",
  "./icons/skins/relief/icon-192.png",
  "./icons/skins/relief/icon-512.png",
  "./icons/skins/relief/icon-maskable-512.png",
  "./icons/skins/relief/apple-touch-icon.png",
  "./icons/skins/planet/icon-192.png",
  "./icons/skins/planet/icon-512.png",
  "./icons/skins/planet/icon-maskable-512.png",
  "./icons/skins/planet/apple-touch-icon.png",
  "./icons/skins/matrix/icon-192.png",
  "./icons/skins/matrix/icon-512.png",
  "./icons/skins/matrix/icon-maskable-512.png",
  "./icons/skins/matrix/apple-touch-icon.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(FILES.map((f) => new Request(f, { cache: "reload" }))))
    .then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k.startsWith("ukr-trainer-") && k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== self.location.origin || !url.pathname.startsWith(new URL("./", self.location).pathname)) return;
  // фрагмент (#L=...) у запит не потрапляє; query відкидаємо — сайт статичний
  event.respondWith(caches.open(CACHE).then(async (cache) => {
    const hit = await cache.match(req, { ignoreSearch: true });
    if (hit) return hit;
    const res = await fetch(req);
    if (res.ok && res.type === "basic" && FILES.includes(`.${url.pathname.slice(new URL("./", self.location).pathname.length - 1)}`)) {
      cache.put(req, res.clone());
    }
    return res;
  }));
});
