# layout_dev_project

Оптимізатор української розкладки для спліт-клавіатури Corne 42 (є також
`generic_105_alpha`). Мова спілкування з автором — українська.

## Продовження роботи

Якщо користувач каже «продовжуємо роботу над оптимізатором» (або подібне):
1. Прочитай `docs/WORKLOG.md` — там стан, ухвалені рішення, відкриті питання
   і наступні кроки з попередніх сесій.
2. Перевір гілку і останні коміти: `git branch`, `git log --oneline -15`.
3. Коротко підсумуй користувачу, де зупинились, і запропонуй наступний крок
   зі списку «Наступні кроки».

Опис для людей і переваги — `README.md`.

Поточний великий напрям (з 2026-11-14) — звичайна ANSI-клавіатура, тогл
режиму, скрін, повзунки, exe: план і рішення в `docs/PLAN_standard.md`.

В кінці кожної робочої сесії (або коли користувач просить зафіксувати
контекст) — онови `docs/WORKLOG.md`: новий розділ сесії з датою, оновлені
«Відкриті питання» і «Наступні кроки». Закоміть разом з роботою.

## Структура

- `core/scorer.py` — `MovementScoringEngine`: `prepare_statistics()` (дорого,
  раз на запуск) → `update_layout()` (дешево, після мутації) → `score()`
  (NumPy, розбивка по компонентах). Менше = краще. Для SA — delta-оцінка:
  `load()` → `try_layout()` (лише n-грами з переміщеними літерами) →
  `accept()`. Штрафи бі/три/скіп-грам — з таблиць за кортежами позицій,
  побудованих у `__init__` тими ж `_*_terms`; `moves` після створення
  engine не змінювати. Після зміни моделі — `scripts/check_delta.py`.
  `bigram_events(p1, p2)` / `position_events(p)` — розклад штрафу на ваги moves (персональне
  калібрування під руку); повторює класифікацію `_bigram_terms`: міняєш одну — міняй другу
  (тест `tests/test_bigram_events.py` звіряє з таблицями на всіх P² парах).
- `core/personal.py` — персональний профіль (рука + ваги «Учня» по клавіатурах, формат —
  `docs/PERSONAL_FORMAT.md`, план — `docs/PLAN_personal.md`): похідна геометрія (вимкнена рука,
  палець-замінник, заблоковані клавіші, **шари** — віртуальні позиції `шар*1000+id`, `Key.layer`;
  скорер: moves `layers.press_mult/switch`, `layer_penalty`), `fit_chars` (заповнювачі з PUA для
  порожніх місць шару — `is_filler`, у файл не пишуться). Клавіша шару — службова позиція (`layer_keys`, `layer_key_defaults`
  у geometry.json; `keysym` — що бачить ОС при утриманні, `types_space`, `shared`; ANSI/ISO: `one_hand_positions` — лівий Alt як AltGr, `either_thumb`/`altgr_side` — однією рукою лишається лише AltGr руки, що друкує (лише лівою — лівий Alt як AltGr, лише правою — правий AltGr), вибору сторони нема; Caps `holds_layer: false`, TLDE `one_hand: false`; тести файлів — `tests/test_one_hand_files.py`), перетягується міткою «шар N»
  (`set_layer_key`), у файлі — поле `layer_key`; скорер: межі слів (`_layer_edge`, `space_hold`); тренажер — `core/trainer/layer_hold.py`. GUI «Руки ▾» (settings `hand_off`, start_files
  `режим:рука`), тренажер `hand_off` + заглушка «Учень». Сила пальця 0..5 (`hand.fingers.*.strength`, 0 — вимкнений,
  клавіші ділять сусіди): base_cost × `STRENGTH_EFFORT`, ліміт × `STRENGTH_LOAD` окремо для руки (moves
  `finger_load.hand_scale` -> скорер `_load_scale`); GUI — вікно «Пальці» `uiux/fingers_window.py` (кнопка біля «Руки ▾»,
  прапорець `finger_strength`, settings `finger_strength`, `ModesMixin.set_finger_strengths`); сила кольором (дошка, тренажер, «Скрін») — `uiux/finger_marks.py` (без Tk) +
  `uiux/keycap.py`: міра — від звичайної сили пальця, вимкнений — штрих і крапка пальця, що бере клавішу. `scripts/calib_patterns.py` — калібрувальний
  набір для «Учня» (`core/calibration.py`), `scripts/personal_check.py` — профіль: ваги було→стало +
  рейтинг розкладок. CLI: `main.py --hand left|right --profile P.json`.
- `core/altgr.py` + `uiux/app_parts/altgr.py` — AltGr **обома руками** (ANSI/ISO): бік (клік по клавіші AltGr; та сама
  позиція id 37, ліворуч — місце й палець з `one_hand_positions`; у файлі поле `altgr_side` її запису) і символи
  (клік у правий верхній кут літери: «+» / змінити / порожньо — прибрати; до 12, `layout_codec.MAX_ALTGR`).
  Експорт бере бік з геометрії (`level3(lalt_switch)`, README). Тести — `tests/test_two_hand_altgr.py`.
  **Однією рукою:** AltGr вільний (лише права) — символи так само, лише на літерах основного шару; AltGr тримає шар
  (лише ліва) — клік по вільному місцю цього шару (`put_on_layer`, `set_layer_symbol`), набір символів дошки міняється, тож
  рушій збирається наново (`_rebuild_same_board`). Тести — `tests/test_one_hand_altgr_add.py`.
- `core/mutator.py` — `LayoutOptimizerSA`: simulated annealing із сумішшю
  мутацій (`mutation_mix`: 85% swap / 15% 3-цикл; `null` — стара драбина
  swap → 3-цикл → подвійний swap) + рестарт з best/reheat + фінальне
  дотюнювання `_polish` (усі swap, потім 3-цикли, до локального оптимуму).
  Tabu за станом вимкнено (`tabu_size: 0`, див. WORKLOG 2026-11-19).
  Мутації — на місці з undo-списком (без клонування розкладки).
  Температура калібрується за реальними delta на першому прогоні
  (`_calibrate`); параметри — імовірності прийняття в `mutator_config.json`.
  Частка CPU — `core/throttle.py` (`cpu_share`, паузи між шматками роботи;
  GUI-меню «CPU: 25% ▾», запам'ятовується в settings.json, типово 25%).
- `core/heat.py` — теплові мапи: частота натискань і «незручність» (частка штрафу
  на клавішу — `MovementScoringEngine.per_char_penalty()`), кольори шкал. GUI: кнопки
  «Частота» / «Незручність» біля штрафу (затиснути — поки тримаєш, клік — лишити);
  «Скрін» зберігає те, що на дошці (`render.save(..., heat=, footer=)`).
- **«Порівняння»** — `core/evaluator.py` (10 вимірюваних осей БЕЗ ваг moves; бал 0 — випадкова, 100 — найкраща лише за
  віссю; шкала `config/evaluator_scale.json`, після зміни корпусу чи клавіатури — `scripts/layout_polar.py --geometry … --rescale`,
  ~5–8 хв) -> `core/comparison.py` (без Tk) -> `uiux/compare_window.py` + `uiux/polar.py` (графік) + `uiux/mini_board.py` (мініатюри);
  «На дошку» ховає вікно (`hide` / `raise_`, вибір лишається); «Частота» / «Незручність» — мапи мініатюр (кнопки — `uiux/heat_switch.py`,
  спільні з головним вікном); питання про збереження — лише коли є що втратити (`_is_ready_board`, `_unsaved_changes`);
  «Мої розкладки ▾» — `core/user_layouts.py` (дерево теки `layouts_dir()`, лише файли цієї клавіатури); кнопка біля «Частота», mixin
  `app_parts/compare.py`, `_notify_layout_changed` оновлює відкрите вікно. Готові українські розкладки —
  `config/ukrainian_layouts.json` + `core/known_layouts.py` (`spare` — літери ergoLAY лише з AltGr на порожніх клавішах
  дошки: скорер вимагає той самий набір символів; порівняння рахує справжню). Нова розкладка = запис у JSON.
- `core/models.py` — `Key`, `Layout`, `ScoreMetrics`.
- `core/layout_factory.py` — `build_layout(geometry)`.
- `uiux/app.py` — головне вікно: `LayoutBuilderApp` збирається з mixin-ів `uiux/app_parts/` (рефакторинг 2026-12-12;
  кожна частина — одна відповідальність, методи того ж `self`): `tips` (підказки, теплова карта), `modes` (режими,
  «Руки», стартові файли), `window` (розмір), `search` (Start/Stop, черга воркера), `board` (дошка, drag&drop, AltGr,
  заморожування), `menus` (CPU, «Статистика»), `knobs` (повзунки, пресети, ваги), `files` (Відкрити/Зберегти, меню
  «Файли»), `zmk` (шари Corne, «На клаву»); без класу — `consts`, `keys` (`KeyLabel`, `Slot`), `buttons` (`ButtonPanel`),
  `layout_data`. В `app.py` — `__init__`, «Скрін»/«Тренування»/«Експорт», `main()` і блок імен для тестів (`A.messagebox`…).
  Нове — у відповідну частину, не в `app.py`. Що вміє вікно: drag&drop, freeze (ПКМ), Start/Stop, Reheat,
  клавіші дошки — `KeyLabel(tk.Canvas)`: усі написи — фігури (`style_key` / `layout_key`), без дочірніх віджетів (Windows),
  «Відкрити… / Зберегти / Зберегти як…», «Скрін»; `set_geometry(name)` перемикає геометрію в рантаймі.
  Збережений файл стає стартовим для режиму наступного запуску (settings `start_files`,
  `_session_start_layout`); «↺ За замовчуванням» — завжди вбудована `start_layout`.
  Пресети повзунків — всередині панелі «Детальніше» (видалення — підменю «Видалити пресет ▸»).
- **Фічафлаги** — `config/features.json` -> `core/features.py` (`enabled(name)`): `skins`, `hand_select`, `dactyl`,
  `calibration`, `finger_strength`, `fading`;
  у main/збірці `skins` (з 2026-12-13), `hand_select` і `finger_strength` (з 2026-12-22) — `true`, `dactyl` і `calibration` — `false` (незавершене сховане, «незабаром»), розробка — `UKR_FEATURES=all` (або `skins,dactyl`).
  Тести: `conftest.py` ставить `UKR_FEATURES=all`, вимкнений стан — `tests/test_features.py`. Веб: прапорець `skins`
  потрапляє в `web/js/skins-data.js` (`SKINS_ENABLED`) через `scripts/build_web_skins.py`. Функцію готово — увімкнути у файлі.
- Скіни — `config/skins.json` (8 шт., «Планета» і «Матриця» додані 2026-12-20, порядок `order`; `nostalgia` = старий дизайн 1:1) -> `uiux/theme.py`: активний —
  settings `skin` (env `UKR_SKIN` перекриває), читається ОДИН раз під час імпорту (зміна — після перезапуску);
  старі назви констант + `KEY_STYLE` / `BUTTON_STYLE` / `ACCENT_TEXT` / `BUTTON_TEXT` / `FINGER_BARS` / `FINGER_FILLS` / `INK`…
  Текст на ACCENT — `ACCENT_TEXT`, не `KEY_TEXT`; нові кольори — лише з теми (тест контрасту в `tests/test_skins.py`).
  Клавіші в стилі скіна — `uiux/keycap.py` (fill / bar / led / tint / ink / relief; дошка й схема тренажера), кнопки —
  `RoundButton(style=…)`; обидва малюються згладжено через `uiux/smooth.py` (PIL, ×4 + LANCZOS, кеш;
  фон кутів — `tk.Canvas.cget(canvas, "bg")`, бо `RoundButton.cget("bg")` = колір кнопки; `UKR_SMOOTH=0` — старі полігони Tk).
  Шрифти скінів вбудовані: `assets/fonts/<родина>/<Префікс>-Regular|Bold.ttf` + `OFL.txt` (статичні 400/700, нарізані
  `scripts/make_fonts.py` зі змінних TTF google/fonts, потрібен fontTools лише для розробки: у змінних типовий
  екземпляр буває тонким, і fontconfig бере не ту насиченість). `theme.register_fonts()` під час імпорту: Linux —
  `FcConfigAppFontAddDir`, Windows — `AddFontResourceExW(FR_PRIVATE)`, macOS — ні (штатні шрифти). Не підключився —
  `_font_or_default` бере шрифт «Ностальгії». Ключі скіна `font` / `mono` / `display` (заголовок «Розкладка»,
  `DISPLAY_FONT`). Новий шрифт: `BUNDLED_FONTS` у theme + `FAMILIES` у make_fonts (тест звіряє) + THIRD_PARTY_NOTICES. Картинки `uiux/render.py` — у кольорах і стилі клавіш увімкненого скіна (`cap_layers`), без службових клавіш великих пальців (`without_thumbs`; лишаються ті, що тримають шар). Нові скіни: емблема «Ї», меню «Файли»
  (піктограма; файлові кнопки — невидимі атрибути), «Тренування» по центру (`NEW_LOOK` в app.py).
  `uiux/settings_window.py` — вікно «Налаштування» (шестерня; оптимізатор і «Статистика текстів»): скін, «Іконки програм у
  стилі скіна» (`skin_icons`), «Перезапустити зараз». Іконки скінів — `packaging/icons/skins/<скін>/`, `theme.skin_icon_path`;
  наші ярлики (Linux .desktop / Windows .lnk) переписує `uiux/shortcut_icons.py`.
- `core/export.py` — експорт розкладки в ОС: `.klc` (MSKLC), xkb, `.keylayout`
  + README; кнопка «Експорт…» (лише «Звичайна»), CLI
  `python -m core.export LAYOUT.json OUT_DIR`. Фізичні клавіші — `key` у geometry.json.
  З шарами (однією рукою) — `core/export_layers.py`: `.kbd` (Kanata: Windows / Linux / macOS) + `.conf` (keyd) + README, CLI
  `--hand left|right`. Файли переставляють клавіші, літери дає штатна українська ОС (`STOCK` — де в ній знаки); нема — Unicode.
  keyd: символ поза штатною — послідовність Cancel + цифри і файл `.XCompose` (`compose_text`).
  Режими en / uk, перемикач — `TOGGLES`; тести розбирають файли назад — `tests/test_export_layers.py`.
- `uiux/render.py` — картинка розкладки (PNG через Pillow / SVG) для будь-якої
  геометрії; `key_cells()` — сітка, спільна з GUI. Для картинок у чат —
  `python -m uiux.render LAYOUT.json OUT.png [--geometry ...]` (той самий код,
  що й кнопка «Скрін» і «На клаву»). Кольори — `uiux/theme.py`. Окремих слайдерів ваг немає — є 5 повзунків
  впливу (`core/knobs.py`, панель «Детальніше ▸»), що множать групи ваг з
  moves-файлу. Інфо-повідомлення — `uiux/toast.py` (жовті плашки, не модальні). Інвітейшн при вході
  (кампанія «Пізнай себе», одна фраза на день: лічильник — дні з запуском, `next_launch`) — `uiux/invite.py`, з `main()`. Кольори груп
  нижніх кнопок — `theme.GROUP_COLORS`. `uiux/processors.py` — оптимізація в окремому потоці
  (`on_error` — якщо воркер упав). Tkinter (і `root.after`) з фонових потоків не чіпати —
  лише `self._from_worker(fn)`: черга, яку розбирає `_pump_worker_calls` в UI-потоці.
  Поки фоном перераховуються ваги (`_weights_busy`), Start/Reheat вимкнені.
- `config/moves.yaml` — усі ваги штрафів (з коментарями) для спліта
  (`corne_42`); `config/moves_standard.yaml` — для звичайної клавіатури
  (`generic_105_alpha`). Відповідність — `MOVES_FILES` у `main_config.py`.
  `column_multiplier`: `col_index` / `col_pinky` — дотичні колонки вказівного
  і мізинця окремо.
- `config/geometry.json` — фізичні позиції (`active_layout`). Кожна геометрія описує себе: `title` (назва в GUI),
  `moves` (файл ваг), `ycuken` (`default` = ЙЦУКЕН) — `MOVES_FILES` / `GEOMETRY_TITLES` / `YCUKEN_GEOMETRIES` у main_config
  виводяться звідси; нова клавіатура = блок тут + місце в `GEOMETRIES_ORDER` (app_parts/consts.py).
  `generic_105_iso` — ISO: id ANSI + LSGT (42), `\` у домашньому ряду, Enter «Г» (`h`, `shape: iso_enter` —
  `render.cell_height/cell_notch`), ваги клавіш — `base_cost` позицій; файли ANSI відкриваються тут (`same_ids_as`).
  `dactyl` — класична Dactyl (34 клавіші на половину, для одного користувача): літерний блок 3x6 з тими
  самими id/row/col, що й `corne_42` (розкладка 1:1), ряд цифр (row -1), нижній ряд (row 3) і кути — порожні;
  `offset_y` — стаггер колонок, `split_gap` — зсув правої половини (`render.key_cells`). Ваги — `moves.yaml`.
  Файл Corne відкривається в режимі Dactyl (`same_ids_as`, `uiux.app.adapt_layout_data`); ґ — AltGr+г.
  Варіанти для людей (Corne / ANSI -> Dactyl, файли + PNG): `scripts/dactyl_variants.py --corne F --ansi F --out ТЕКА`.
- `config/statistic.json` — уні/бі/три/скіп-грами корпусу UberText.
- `config/word_stats.json` — частоти слів (для `hand_runs`); генерується разом
  зі `statistic.json` (див. `core/corpus.py`).
- `config/main_config.py` — завантажує конфіги, домішує `words` у `STATISTIC`;
  `geometry_config(name)` / `load_moves(name)`; активна геометрія —
  `active_layout` або змінна `LAYOUT_GEOMETRY` (для скриптів).
- `config/settings.py` — налаштування юзера між запусками (режим GUI),
  `user_data_dir()/settings.json`; `initial_mode()`: LAYOUT_GEOMETRY >
  запам'ятований > типовий («Звичайна» в exe).
- `config/paths.py` — ресурси (з урахуванням PyInstaller), тека налаштувань
  юзера (`~/.config/ukr-layout`, `%APPDATA%\ukr-layout`; перекриває
  `LAYOUT_USER_DIR`) і `layouts_dir()` — Документи/ukr-layout, типова тека
  діалогів «Відкрити… / Зберегти як… / Скрін».
- `scripts/compare_reference.py` — оптимізатор vs еталон автора
  (`config/reference_layout.json`); `scripts/sa_bench.py` — параметри SA на
  кількох seed (дивись середнє: розкид між seed 3–4 пункти);
  `scripts/multistart.py` — N стартів, найкраща розкладка (`--out` у
  форматі Rec>>, `--from` — старт із замороженими клавішами);
  `scripts/check_delta.py` — delta-оцінка == повний `score()`.
- `core/corpus.py` — статистика корпусу одним проходом: n-грами -> `statistic.json`,
  вибірка слів -> `word_stats.json`; мова/алфавіт — параметр (`LANGUAGES`: uk/be/pl,
  `detect_language`), апострофи ’ ‘ ʼ ` між літерами зводяться до `'`; CPU — `cpu_share`
  (воркери + паузи). CLI — `scripts/ngram_counter.py ТЕКА --out config [--lang] [--cpu]`;
  міні-апка — `python -m uiux.stats_app` / `ukr_stats.py` (вибір теки з .txt, CPU) пише один
  файл `ukr_<тека>_<дата>.json` (мова в назві: ukr/bel/pol; n-грами + words + meta) у
  Документи/ukr-layout/статистика. CLI з `--out config` — вбудована пара statistic.json + word_stats.json.
- Тренажер — пакет `core/trainer/` (без Tk: `alphabet`, `quotes`, `words` — рівні й `WordSource`, `stats`, `history`,
  `translate` — перекладач, `session`; `__init__` збирає імена, `trainer.X` як раніше; константу в тесті підміняти
  в підмодулі: `trainer.history.HISTORY_MAX`) + вікно `uiux/trainer.py` (`__init__`, `_build`) з mixin-ами
  `uiux/trainer_parts/` (`view`, `sources`, `stats`, `typing_input`, `consts`) — тренажер друку (кнопка «Тренування», модальне вікно з
  розкладкою з дошки): слова з цитат `config/quotes_uk.json` + псевдослова за біграмами, рівні =
  скільки літер відкрито (домашній ряд -> усі), перекладач фізичних клавіш для звичайної клавіатури;
  «Поєднання» — найдорожчі бі/триграми розкладки (`MovementScoringEngine.ngram_penalty`); «Чергування» — слова з
  чергуванням рук, «Перекати» — найчастіші пари сусідніми пальцями (`key_fingers`, `alternation_line`, `roll_targets`; у вебі — те саме); статистика
  по літерах між сесіями (`trainer_stats.json` у теці налаштувань), «Сам підвищуй»; «Класика» (цитати,
  автор тултіпом) і «Свій текст…» (вставити в поле або .txt; уривками; вікна — `uiux/trainer_parts/dialogs.py`) з «Великі» / «Розділові» (зміна вигляду не міняє цитату / місце в тексті — `keep_quote`, `same_place`);
  «Літери…» — вибрані літери -> випадкові бі/триграми з кожною окремо (`letter_drill_line`);
  розмір тексту/схеми — «− +»; лупа — пошук цитати (`uiux/quote_search.py`, `trainer.search_quotes`: префікси слів, І).
  Кількість слів у «Словах» — кнопка «10 сл.» (10→50 по колу); історія прогонів `trainer_history.json` і вікно
  «Графіки» (`uiux/trainer_charts.py`: останній прогін по словах — `speed_curve`, усі прогони); веб — те саме (`web/js/charts.js`, 📈).
  «Затінення» (прапорець `fading`, експеримент): `core/trainer/fading.py` + `uiux/trainer_parts/fading.py` — схема зникає вся за
  рівнем або по літерах (від найчастішої), від порога на вибір 30/40/50/60 сл/хв (типово 60; `UKR_FADE_WPM=20` — проба з нижчим); свій файл `trainer_fading.json`.
  Веб (без прапорця): `web/js/fading.js` — дзеркало правил, приклади — `vectors.json` «fading» (`build_web_data.py`).
  Кожен прогін має номер № і криву: «протестуй десктоп» → `scripts/trainer_runs.py --last N` / `--run №`.
  Стан — WORKLOG «Наступні кроки» -9.
- `web/` — веб-тренажер для телефона (GitHub Pages, статичний, без залежностей): опис, формат коду v1,
  безпека — `docs/WEB_TRAINER.md`. Код розкладки — `core/layout_codec.py` (дзеркало `web/js/codec.js`);
  дані сайту й спільні вектори — `scripts/build_web_data.py` (перезапускати після зміни розкладки «Звичайної» чи Corne,
  цитат чи статистики). Тести: `node --test web/tests/*.test.mjs`, браузерний смоук `scripts/web_smoke.py`.
  Будь-які дані з URL / сховища — лише через textContent (CSP + Trusted Types, тест забороняє innerHTML).
  Corne: «Перекладач» — `web/js/corne.js` (розкладка на клавіатурі -> на дошці, як `CharTranslator`; окремий вибір `inputCorne`).
- `uiux/phone.py` — вікно «Телефон» з тренажера: QR (`qrcode`) з посиланням `#L=розкладка&S=статистика`
  (і для Corne: код з `k: "corne_42"`, `make_payload(..., geometry_name)`; неповна розкладка — лише статистика),
  вставка коду статистики з телефона. Чужа статистика — окремо (`trainer.save_imported` /
  `load_imported` / `combined_stats`, файл `trainer_stats_imported.json`), заміна за пристроєм, без подвоєння.
- `core/live_keys.py` + `core/live_stats.py` + `uiux/live_widget.py` (`ukr_live.py`) — віджет «Живий друк» (Linux/X11):
  читання клавіатур як у keyd (без захоплення), статистика лише в пам'яті; ⏸ закриває всі /dev/input (`Reader.pause/resume/halt`). Безпека — тест
  `tests/test_live_stats.py` забороняє мережу, запис файлів, EVIOCGRAB, uinput; не послаблювати.
  Windows (`ukr-live.exe`, третій exe у spec): `core/live_keys_win.py` — Raw Input (`RIDEV_INPUTSINK`, лише
  підписка), скан-коди → evdev, фільтр фантомного LCtrl перед AltGr, символ через `MapVirtualKeyEx`;
  тест безпеки ще забороняє хуки, `SendInput`/`keybd_event`, `BlockInput`, `ToUnicode*`, `RIDEV_NOLEGACY`.
  Юніт-тести — на підміненому user32 (`tests/test_live_keys_win.py`, ідуть і на Linux); `--smoke` у CI.
- `config/stats_files.py` — файли статистики для оптимізатора: список у теці статистики,
  `load()`, підписи. GUI: «Статистика: … ▾» біля CPU (вбудована / файли з теки / «Вибрати
  файл…»; лише українська), вибір у settings.json `statistic_file`, `startup_statistic()`.
- `scripts/zmk/` — клавіатура (Eyelash Corne, ZMK Studio по USB): `studio.py`
  (протокол; порт `auto`), `cyr_from_layout.py` (розкладка <-> шар CYR),
  `keyboard_sync.py` (запис/читання одним викликом — кнопки «На клаву» /
  «З клави» в GUI; автознімки — `config/zmk/snapshots/`, у .gitignore; у `config/zmk`
  лише віхи, архів — `~/Documents/layout/zmk_snapshots/`), `layers_html.py` (схема шарів для артефакту). Після
  кожної зміни розкладки на клавіатурі — оновити артефакт шарів (див. WORKLOG).
- `core/about.py` — версія (`VERSION`, єдине джерело; CI на тегі `v*` вимагає тег == v+VERSION) і тексти
  «Про програму»; `uiux/about.py` — вікно ⓘ (не модальне) в оптимізаторі й «Статистиці текстів».
  Ліцензія PolyForm Noncommercial 1.0.0 — `LICENSE` (+ `TERMS.md`, `PRIVACY.md`, `THIRD_PARTY_NOTICES.md`
  у корені; у zip exe — поруч з програмою).
  Тексти ліцензій сторонніх пакетів — у zip теці `licenses\` (`scripts/collect_licenses.py`, крок CI; нова
  бібліотека в збірці — додати в `PACKAGES` і в таблицю THIRD_PARTY_NOTICES). Тексти для людей — від імені «автор», не «я/ми».
  Реліз: підняти `VERSION` у `core/about.py` і `web/js/about.js` + розділ `## v<VERSION>` у `CHANGELOG.md`
  («Що нового» для тестерів; CI ставить його на початок нотаток релізу, без нього тег не пройде,
  `scripts/changelog_section.py`) → тег `v<VERSION>` → після публікації
  релізу `python scripts/official_builds.py` (переписує `OFFICIAL_BUILDS.md`: коміт + SHA-256 з релізів) і
  закомітити; `--check` — чи актуальний. Нова програма в наборі — додати в `TERMS.md` §0, `PRIVACY.md`,
  `core/about.py` `PROGRAMS`.
- `.ignore*` — локальні файли автора (корпус ~16 ГБ у `.ignore_storage/`,
  нотатки, старі тести). У git не потрапляють.

## Запуск

```bash
source .venv/bin/activate
python -m uiux.app            # GUI (з кореня проєкту)
python main.py --geometry generic_105_alpha --iterations 20000   # без GUI
python ukr_layout.py          # GUI через точку входу exe (--smoke — закрити через 3 с)
```

Збірка exe (фаза 6; в одній теці `ukr-layout.exe` + `ukr-stats.exe` + `ukr-live.exe`): Windows — GitHub Actions `Build Windows` (автоматично на кожен пуш/PR, крім змін лише в docs/*.md; вручну або тег `v*` — реліз;
з гілки: `gh workflow run build-windows.yml --ref ГІЛКА`).
Локально (Linux, перевірка spec):
```bash
systemd-run --user --scope -q -p CPUQuota=60% nice -n 10 .venv/bin/python -m PyInstaller \
  --noconfirm --distpath dist --workpath build packaging/ukr_layout.spec
```
Тести (`tests/`, разом ~4 хв, 501 тест; GUI-тест потребує дисплея):
```bash
systemd-run --user --scope -q -p CPUQuota=60% nice -n 10 \
  xvfb-run -a env OPENBLAS_NUM_THREADS=1 .venv/bin/python -m pytest -q -p no:cacheprovider
```
Навіть без xvfb-run вікна тестів на Linux — на власному невидимому Xvfb (`tests/conftest.py`
`_hidden_display`, 2026-12-13: тести не блимають на екрані автора); `UKR_TEST_DISPLAY=real` — на екрані.

Покриття (dev, `coverage` лише в .venv, не в requirements.txt; налаштування — `.coveragerc`; ~10 хв):
```bash
systemd-run --user --scope -q -p CPUQuota=75% -p MemoryMax=2G nice -n 10 \
  xvfb-run -a env OPENBLAS_NUM_THREADS=1 .venv/bin/python -m coverage run -m pytest -q -p no:cacheprovider
.venv/bin/python -m coverage report --sort=miss      # 2026-12-09: 76% загалом (скрипти й numba-ядра — 0–30%)
```

## Правила роботи

- **Підтримуваність (автор, 2026-12-12).** Код пишемо так, щоб його легко було підтримувати: невеликі модулі з
  однією відповідальністю, логіка без Tk у `core/`, вікна в `uiux/`, кожен модуль зі своїми тестами. Якщо бачимо, що
  модуль став складним (сотні рядків, тягне чужі внутрішності, зміна в одному місці ламає інше) або задача
  вимагає багато ресурсів, **повідомляємо автору, що потрібен рефакторинг**, окремим кроком, а не мовчки
  нарощуємо. Модулів уже забагато, щоб тримати все в голові.
- Один коміт на один пункт/виправлення. Не пушити без дозволу.
- Кілька незалежних частин в одному запиті (з 2026-11-26, прохання автора) — окремі субагенти, кожен у
  своєму git worktree, паралельно; потім кожен ретестить на баги диф ІНШОГО. Злиття, повний прогін тестів
  і коміт — основна сесія. Тести субагентів — лише цільові файли, по черзі: `flock` на спільний lock-файл +
  квота CPU (див. нижче). Субагенти не пушать і не чіпають `config/recorded_layout.json` та чужі незакомічені зміни.
  `git stash` у worktree НЕ використовувати (стек спільний для всіх worktree — субагенти вже підхоплювали
  чужий stash); перевірка «тест без фіксу» — через `git show HEAD:шлях` у тимчасову копію.
- Обмеження CPU (60% — побажання автора) — **через cgroup, не cpulimit** (з 2026-11-19):
  `systemd-run --user --scope -q -p CPUQuota=60% nice -n 10 env OPENBLAS_NUM_THREADS=1 .venv/bin/python ...`
  Квоту тримає ядро для всієї групи (дочірні процеси й потоки теж), процес
  ніхто не зупиняє. cpulimit шле SIGSTOP/SIGCONT і тричі підвів: 2026-11-02
  `cpulimit -m bash ...` — fork bomb (load ~3800); 2026-11-15 збірка exe і
  2026-11-19 pytest лишились зупиненими (стан `T`). Ніколи не вертатись до нього.
  **Будь-які** обчислення, крім миттєвих перевірок, — під квотою, по одному
  процесу, без паралельних прогонів (одна квота на один запуск). Воркери
  multiprocessing — з `os.nice()`.
- Згенеровані текстові файли (статистика, звіти) — не більше 50 МБ.
- Нові ваги — у `moves.yaml` з коментарем, що вони означають; схема
  обов'язкових ключів — `_REQUIRED_MOVES_SCHEMA` у `core/scorer.py`.
