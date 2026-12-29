# Сторонні компоненти

Програма стоїть на плечах відкритих проєктів. Автор дякує їхнім авторам.
Кожен компонент поширюється за власною ліцензією. Ліцензія PolyForm
Noncommercial цього проєкту (`LICENSE`) стосується лише коду автора і
не змінює умов сторонніх компонентів.

## У програмах для комп'ютера (входять до збірки exe)

| Компонент | Ліцензія | Звідки |
|---|---|---|
| Python | PSF License 2.0 | <https://www.python.org/> |
| Tcl/Tk (tkinter) | Tcl/Tk License (BSD-подібна) | <https://www.tcl-lang.org/> |
| NumPy | BSD-3-Clause | <https://numpy.org/> |
| Numba | BSD-2-Clause | <https://numba.pydata.org/> |
| llvmlite (+ LLVM) | BSD-2-Clause (LLVM — Apache-2.0 with LLVM Exceptions) | <https://github.com/numba/llvmlite> |
| Pillow | MIT-CMU (HPND) | <https://python-pillow.org/> |
| PyYAML | MIT | <https://pyyaml.org/> |
| pySerial | BSD-3-Clause | <https://github.com/pyserial/pyserial> |
| qrcode | BSD-3-Clause | <https://github.com/lincolnloop/python-qrcode> |
| PyInstaller (збирає exe) | GPL-2.0 з винятком для bootloader: дозволяє поширювати зібрані програми на будь-яких умовах | <https://pyinstaller.org/> |

Ці бібліотеки містять вбудовані сторонні бібліотеки: NumPy — OpenBLAS і LAPACK
(BSD-3-Clause); Pillow — FreeType, libjpeg-turbo, libpng, zlib, libwebp, OpenJPEG,
LittleCMS та інші; Python — OpenSSL (Apache-2.0), libffi (MIT), zlib, Tcl/Tk.
Portions of this software are copyright © The FreeType Project
(<https://freetype.org>). All rights reserved.

Повні тексти ліцензій усіх цих компонентів, разом із вбудованими бібліотеками, лежать
у збірці в теці `licenses\` поруч з exe (їх туди кладе `scripts/collect_licenses.py`),
ліцензія Tk — у `_internal\_tk_data\license.terms`.

### Шрифти скінів

Шрифти інтерфейсу для скінів (крім «Ностальгії») вбудовані в програму:
`assets/fonts/<родина>/` у репозиторії, так само в теці збірки. Програма підключає
їх лише для себе, у систему нічого не встановлюється. Усі шість родин поширюються
за **SIL Open Font License 1.1**. Повний текст ліцензії з копірайтом кожної
родини — файл `OFL.txt` поруч зі шрифтами. Reserved Font Name ці шрифти не мають.

| Шрифт | Скін | Копірайт | Звідки |
|---|---|---|---|
| Golos Text | Папір, Ризограф | © 2019 The Golos Text Project Authors | <https://github.com/googlefonts/golos-text> |
| Geologica | Прилад | © 2020 The Geologisk Project Authors | <https://github.com/monokromskriftforlag/geologisk> |
| Inter Tight | Редакція | © 2022 The Inter Project Authors | <https://github.com/rsms/inter-tight> |
| Manrope | Рельєф | © 2018 The Manrope Project Authors | <https://github.com/googlefonts/manrope> |
| JetBrains Mono | моноширинний, усі нові скіни | © 2020 The JetBrains Mono Project Authors | <https://github.com/JetBrains/JetBrainsMono> |
| Unbounded | заголовок «Ризографа» | © 2022 The Unbounded Project Authors | <https://github.com/googlefonts/unbounded> |

Файли взято зі змінних (variable) TTF репозиторію <https://github.com/google/fonts>
(теки `ofl/<родина>`). Скрипт `scripts/make_fonts.py` нарізав із них статичні
Regular (400) і Bold (700). Це змінена версія в розумінні OFL, назви родин лишились
без змін. Шрифти не продаються окремо від програми.

Лише для розробки й тестів (у збірку не входять): pytest (MIT), Playwright
(Apache-2.0) та їхні залежності.

## Веб-тренажер

Написаний без сторонніх бібліотек: чистий HTML, CSS і JavaScript. Нічого не
підвантажує з інших сайтів.

## Дані

- **Статистика мови.** Частоти літер, біграм, триграм і слів
  (`config/statistic.json`, `config/word_stats.json`, `web/data/corpus.json`)
  обчислено з корпусу української мови **UberText** проєкту
  [lang-uk](https://lang.org.ua/uk/corpora/). Поширюються лише агреговані
  числа, текстів корпусу в програмі немає. Автор дякує команді lang-uk.
- **Тексти класики** для тренажера (`config/quotes_uk.json`,
  `web/data/quotes.json`): уривки творів української класики, що перейшли в
  суспільне надбання. Тексти взято з
  [Вікіджерел](https://uk.wikisource.org/), посилання на сторінку джерела
  збережено при кожній цитаті.
- **Готові українські розкладки** (`config/ukrainian_layouts.json`): розміщення літер переписано з відкритих
  описів. [ergoLAY](https://github.com/SABERBIRD/ergoLAY) 1ґ4 і 2а18 — © 2026 SABERBIRD, ліцензія MIT;
  КПІ — [стаття](https://jrnl.kai.edu.ua/index.php/ESU/article/download/17665/24926); Шарапівка —
  [диплом КПІ](https://ela.kpi.ua/bitstreams/72a0272d-a41b-4dbe-a5a9-24daca3c90a6/download); Манжара — Вікіпедія.
- **Клавіатура Corne.** Запис розкладки працює через протокол ZMK Studio
  прошивки [ZMK](https://zmk.dev/) (MIT). Код ZMK до програми не входить.
