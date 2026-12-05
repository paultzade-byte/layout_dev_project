# Хендоф: віджет «Живий друк» на Windows (окрема сесія)

Створено 2026-12-05 після релізу `v0.1.0-beta.7`. У релізі віджета немає: у `ukr-layout-windows.zip` лише
`ukr-layout.exe` і `ukr-stats.exe`; віджет — `python ukr_live.py`, лише Linux/X11.
Мета: `ukr-live.exe` у тому ж zip, з тими самими обіцянками приватності, що й на Linux.

Як почати сесію: «продовжуємо роботу над оптимізатором, хендоф віджета для Windows» → прочитати цей файл,
`CLAUDE.md`, розділ віджета у `docs/WORKLOG.md` (сесія 2026-12-04 «Живий друк») і `PRIVACY.md` § «Живий друк».
Працювати в окремому worktree від свіжого `main`, гілка `feat/live-windows`, окремий PR.

## Правила автора (не порушувати, не послаблювати)

- Статистика лише під час роботи, лише числа, лише в пам'яті. Зберегти хоч одне число на диск — уже наступна версія,
  тільки з окремої згоди автора.
- Будь-яка клавіатура: вбудована, USB, Bluetooth, Corne.
- Жодної мережі, сокетів, файлів, логів, підпроцесів. Клавіатура не перехоплюється (подію не можна заблокувати),
  подій не створюємо.
- Тест безпеки `tests/test_live_stats.py::test_live_code_has_no_network_files_or_grab` **не послаблювати**:
  новий файл — додати в `SOURCES`, нові заборони для Windows — додати (див. нижче).
- Кожен елемент GUI має тултіп. Інфо — не модальні тости.
- Тексти `PRIVACY.md` / `TERMS.md` / `core/about.py` — змінювати лише в межах фактів. Нову обіцянку
  не дописувати без згоди автора.

## Як влаштовано зараз (Linux)

- `core/live_keys.py`: `KeyReader` читає `/dev/input/event*` (O_RDONLY, без EVIOCGRAB/uinput), `poll()` → `[(code, value, t)]`
  з **evdev-кодами** (value 1 натиснуто / 0 відпущено / 2 автоповтор). `XkbChars(code, level)` → символ поточної
  розкладки X (ctypes до libX11/libxkbcommon). Використовується лише для «чи надруковано щось друковне».
- `core/live_stats.py`: `LiveStats(char_of).key(code, value, t)` — уся логіка на evdev-кодах:
  `KEY_BACKSPACE 14, KEY_ENTER 28, KEY_KPENTER 96, KEY_SPACE 57, KEY_TAB 15`, `SHIFTS {42, 54}`, `ALTGR {100}`,
  `CHORD {29, 97, 56, 125, 126}`, `CAPSLOCK 58`, `BREAKERS {1, 102..111}`. Символів не зберігає.
  **Платформонезалежний — не чіпати**, лише подавати йому evdev-коди.
- `uiux/live_widget.py`: потік `Reader` (KeyReader + XkbChars → LiveStats під lock), Tk-вікно поверх інших,
  `harden_process()` (prctl PR_SET_DUMPABLE=0, на Windows тихо нічого), `disable_tk_send()` (лише X11, на Windows
  нешкідливо).

## Що зробити

1. **`core/live_keys_win.py`: читання клавіатур через Raw Input** (`RegisterRawInputDevices`, usage page 1 /
   usage 6, `RIDEV_INPUTSINK`, щоб отримувати події й тоді, коли фокус в іншій програмі), ctypes до user32.
   Окремий потік з **message-only вікном** (`HWND_MESSAGE`) і своїм `GetMessage`-циклом, `WM_INPUT` →
   `GetRawInputData`. Raw Input лише читає: подію заблокувати не можна, тож обіцянка «не перехоплюється»
   справджується за дизайном.
   **Не** використовувати `SetWindowsHookEx(WH_KEYBOARD_LL)`: хук може блокувати події, і так працюють
   кейлогери (антивіруси реагують). Хук і `SendInput` / `keybd_event` — додати в заборони тесту безпеки.
   Інтерфейс — такий самий, як у `KeyReader`: `scan()` / `poll(timeout_ms)` / `close()` / `fds` / `denied`
   (`denied` на Windows — False; `fds` — чи зареєстровано пристрій), щоб `Reader` у віджеті лише вибирав клас.
2. **Скан-коди → evdev.** `RAWKEYBOARD.MakeCode` — PS/2 set 1. Основний блок **збігається з evdev**
   (Q 16, A 30, Z 44, Space 57, ⌫ 14, Enter 28, Shift 42/54, LCtrl 29, LAlt 56, Caps 58, Esc 1).
   Розширені (`RI_KEY_E0`) — переклад: RAlt E0 38 → 100, RCtrl E0 1D → 97, KP Enter E0 1C → 96,
   LWin E0 5B → 125, RWin E0 5C → 126, Home E0 47 → 102, ↑ E0 48 → 103, PgUp E0 49 → 104, ← E0 4B → 105,
   → E0 4D → 106, End E0 4F → 107, ↓ E0 50 → 108, PgDn E0 51 → 109, Ins E0 52 → 110, Del E0 53 → 111.
   Відпускання — `RI_KEY_BREAK` → value 0. Автоповтор: Raw Input повторює make-подію → value 2, якщо клавіша
   вже в натиснутих. Таблиця — чиста функція з юніт-тестом (працює і на Linux у pytest).
   Увага: на розкладках з AltGr Windows шле фантомний LCtrl (скан 1D з тим самим часом) перед RAlt. Без
   фільтра LiveStats побачить Ctrl (`CHORD`) і рватиме слова. Відкидати LCtrl, за яким за ≤ 2 мс іде E0 38.
3. **Символ.** `char_of(code, level)` через `MapVirtualKeyEx(vk, MAPVK_VK_TO_CHAR, hkl)` з розкладкою
   вікна у фокусі (`GetKeyboardLayout(GetWindowThreadProcessId(GetForegroundWindow()))`), vk — з
   `RAWKEYBOARD.VKey` або `MapVirtualKeyEx(scan, MAPVK_VSC_TO_VK_EX)`. Не використовувати `ToUnicodeEx`
   без прапорця 0x4: він ламає мертві клавіші в програмі користувача. Потрібно лише «друковне чи ні».
4. **Віджет.** У `uiux/live_widget.py` `Reader` бере `live_keys_win` на `sys.platform == "win32"`. Повідомлення
   «Потрібна група input» — лише для Linux. Перевірити `-topmost` і `-alpha` на Windows і масштаб 125–200%
   (`theme.ui_scale()`, як у решті програм).
5. **Збірка.** `packaging/ukr_layout.spec` — третій `EXE` `ukr-live` (іконка — **як на Linux**: уже наявна
   `packaging/icons/ukr-live.ico` в `icon=`, `ukr-live.png` у `datas` для вікна Tk; рішення автора 2026-12-05). `ukr_live.py --smoke`: відкрити вікно, зареєструвати Raw Input, закрити, exit 0.
   `.github/workflows/build-windows.yml`: крок перевірки `ukr-live.exe --smoke`, exe у списку SHA256 і в
   release-файлах. Ярлик — `packaging/windows/shortcuts.ps1` (спитати автора, чи потрібен).
6. **Документи.** `TERMS.md` §0 (рядок «Живий друк»: `ukr-live.exe`), `PRIVACY.md` § віджета: Windows-частина
   (Raw Input, лише читання; що на Windows немає аналога PR_SET_DUMPABLE), `core/about.py` `PROGRAMS["ukr-live"]`
   (зараз «Linux, X11»), `README.md`, `scripts/official_builds.py` (якщо список exe там зашитий), текст тестерам.
7. **Тести.** Тест безпеки: `SOURCES` + `core/live_keys_win.py`; заборонити `SetWindowsHookExW/A`, `SendInput`,
   `keybd_event`, `BlockInput`, `RegisterHotKey`. Юніт: таблиця скан-кодів (E0, break, автоповтор, фантомний
   LCtrl), `char_of` через підмінений user32 — ці тести мають проходити і на Linux. CI windows-runner: лише
   `--smoke` (друкувати там нема кому).

## Питання до автора на старті

- Антивірус: непідписаний exe, що читає всі натискання, Defender може позначити. Перевірити на справжньому
  Windows (автор / тестери). Завантаження на VirusTotal — це публікація файлу: лише з дозволу автора.
- ~~Іконка~~ — вирішено: як на Linux (`packaging/icons/ukr-live.*`). Чи потрібен ярлик; чи віджет має бути в тому самому zip (типово так).
- Хто тестує руками на Windows: Corne по BT, вбудована клава ноутбука, розкладки UA/US, AltGr.

## Готово, коли

- `ukr-live.exe` у zip релізу, `--smoke` зелений у CI, тест безпеки з новими заборонами зелений.
- На справжньому Windows: швидкість рахується в будь-якій програмі, ⏸ і ↺ працюють, клавіатура працює як без
  віджета, слова не рвуться на AltGr.
- Документи оновлені. PR відкрито. Злиття і реліз — за рішенням автора.
