# Сторонні компоненти

Програма стоїть на плечах відкритих проєктів. Дякуємо їхнім авторам.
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

Повні тексти ліцензій лежать у пакетах цих бібліотек (каталоги
`*.dist-info`) та на їхніх сайтах.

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
  числа, текстів корпусу в програмі немає. Дякуємо команді lang-uk.
- **Тексти класики** для тренажера (`config/quotes_uk.json`,
  `web/data/quotes.json`): уривки творів української класики, що перейшли в
  суспільне надбання. Тексти взято з
  [Вікіджерел](https://uk.wikisource.org/), посилання на сторінку джерела
  збережено при кожній цитаті.
- **Клавіатура Corne.** Запис розкладки працює через протокол ZMK Studio
  прошивки [ZMK](https://zmk.dev/) (MIT). Код ZMK до програми не входить.
