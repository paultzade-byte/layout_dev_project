"""Версія і тексти «Про програму» (кнопка ⓘ) — спільні для оптимізатора і «Статистики текстів».

VERSION — єдине джерело версії: веб (web/js/about.js) мусить збігатися (tests/test_web_version.py,
web/tests/web.test.mjs),
а CI на тегу v* перевіряє, що тег == v + VERSION. Перед релізом — підняти тут і у вебі.
"""

VERSION = "0.1.0-beta.7"

REPO_URL = "https://github.com/paultzade-byte/layout_dev_project"
TRAINER_URL = "https://paultzade-byte.github.io/layout_dev_project/"
LICENSE_NAME = "PolyForm Noncommercial 1.0.0"
LICENSE_URL = "https://polyformproject.org/licenses/noncommercial/1.0.0"
# рядок «Required Notice» з LICENSE — його мусить зберігати кожна копія (умова ліцензії);
# дослівно й у web/index.html (тест tests/test_web_version.py)
AUTHOR = "Pavlo Diedik"
EMAIL = "paultzade@gmail.com"
REQUIRED_NOTICE = f"Copyright 2026 {AUTHOR} <{EMAIL}> ({REPO_URL})"

DOCS = {   # підпис -> файл у репо (у zip exe лежать поруч з програмою)
    "Ліцензія": "LICENSE",
    "Умови використання": "TERMS.md",
    "Приватність": "PRIVACY.md",
    "Сторонні компоненти": "THIRD_PARTY_NOTICES.md",
}

PROGRAMS = {
    "ukr-layout": ("Оптимізатор розкладки",
                   "Шукає зручнішу українську розкладку для звичайної клавіатури і для Corne: "
                   "оцінює, наскільки незручно друкувати справжні українські тексти, і перебирає варіанти."),
    "ukr-stats": ("Статистика текстів",
                  "Рахує частоти літер і їхніх поєднань у ваших власних текстах (.txt), "
                  "щоб оптимізатор підібрав розкладку саме під них."),
}

LICENSE_TEXT = (
    "Відкритий код для некомерційного використання. "
    "Можна безкоштовно користуватися, вивчати, змінювати й ділитися — для себе, навчання, "
    "досліджень, громадських і благодійних справ. Кожна копія мусить зберігати ліцензію "
    "і згадку про джерело. Продаж і використання в комерційних продуктах — лише з письмового "
    "дозволу автора. Програма не продається."
)

PRIVACY_TEXT = (
    "Без акаунтів, реклами, аналітики й телеметрії. Програма нічого не надсилає в інтернет: "
    "налаштування, розкладки й статистика лежать лише на вашому комп'ютері."
)

CREDITS_TEXT = (
    "Зроблено на відкритих бібліотеках: Python, Tk, NumPy, Numba, Pillow, PyYAML, pySerial, qrcode. "
    "Статистика мови — з корпусу UberText (lang-uk), уривки класики — з Вікіджерел (суспільне надбання)."
)

WARRANTY_TEXT = "Надається «як є», без гарантій."


def doc_url(path: str) -> str:
    """Посилання на документ у репо (main) — відкривається в браузері."""
    return f"{REPO_URL}/blob/main/{path}"
