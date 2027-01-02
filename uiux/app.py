"""Головне вікно оптимізатора: LayoutBuilderApp збирається з частин uiux/app_parts/ (кожна —
одна відповідальність, mixin з методами того ж self) і main() — запуск програми.

    tips.py    підказки й теплова карта        modes.py   режими, «Руки», стартові файли
    window.py  розмір і положення вікна        search.py  Start / Stop пошуку, черга воркера
    altgr.py   бік AltGr і символи на ньому (дві руки)
    board.py   дошка, drag&drop, AltGr, замороз. menus.py   меню CPU і «Статистика»
    knobs.py   повзунки, пресети, ваги          files.py   Відкрити / Зберегти, меню «Файли»
    compare.py вікно «Порівняння», готові українські розкладки
    zmk.py     шари Corne, «На клаву» / «З клави»
    consts.py, keys.py (KeyLabel, Slot), buttons.py (ButtonPanel), layout_data.py — без класу вікна.

Тут лишились __init__ (побудова вікна), «Скрін», «Тренування», «Експорт» і запуск.
"""

import copy
import queue
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, filedialog

from config import settings
from config import stats_files
from config.main_config import ACTIVE, GEOMETRIES, STATISTIC, load_moves
from core import export, features, heat, personal
from core.about import VERSION
from core.models import Finger, Layout
from uiux import layer_view, render, settings_window
from uiux.about import AboutWindow
from uiux.processors import OptimizationProcessor
from uiux.heat_switch import HEAT_KINDS
from uiux.theme import (
    BG, BUTTON, BUTTON_HOVER, BUTTON_TEXT, DISPLAY_FONT, FILL_TEXT, FINGER_COLORS, FONT, PANEL, RADIUS, SLOT, TEXT, TEXT_DIM,
    init_ui_scale, px, set_window_icon, text_on, windows_dpi_aware,
)
from uiux.toast import Toasts
from uiux.widgets import IconButton, emblem
from uiux.app_parts.altgr import AltgrMixin
from uiux.app_parts.board import BoardMixin
from uiux.app_parts.buttons import ButtonPanel, make_button
from uiux.app_parts.compare import CompareMixin
from uiux.app_parts.consts import HEAT_TITLES, NEW_LOOK, geometry_enabled
from uiux.app_parts.files import FilesMixin
from uiux.app_parts.score import ScoreMixin
from uiux.app_parts.knobs import KnobsMixin
from uiux.app_parts.menus import MenusMixin
from uiux.app_parts.modes import ModesMixin
from uiux.app_parts.search import SearchMixin
from uiux.app_parts.tips import TipsMixin
from uiux.app_parts.window import WindowMixin
from uiux.app_parts.zmk import ZmkMixin
# keeping this dead import for possible bedugging process
#from log.loggers.state_hasher import StateHasher

# Імена, які тести й скрипти беруть з uiux.app (A.messagebox, A.tooltip, …: модулі — ті самі
# об'єкти, тож monkeypatch на них діє й у частинах uiux/app_parts/). Тут не використовуються.
from tkinter import ttk, simpledialog  # noqa: E402,F401
from config.main_config import MOVES_CONFIG, geometry_config, start_layout  # noqa: E402,F401
from core import knobs, throttle  # noqa: E402,F401
from uiux import tooltip  # noqa: E402,F401
from uiux.theme import KEY_FONT  # noqa: E402,F401
from uiux.app_parts.consts import ZMK_SCRIPTS  # noqa: E402,F401
from uiux.app_parts.keys import HEAT_KEY_FONT  # noqa: E402,F401
from uiux.app_parts.layout_data import (  # noqa: E402,F401
    OTHER_KEYBOARD, adapt_layout_data, altgr_from_data, layout_data_problem, make_score_display,
)


class LayoutBuilderApp(TipsMixin, ModesMixin, WindowMixin, SearchMixin, BoardMixin, AltgrMixin, MenusMixin, KnobsMixin,
                       FilesMixin, ZmkMixin, ScoreMixin, CompareMixin):
    def __init__(
        self,
        root,
        statistic: dict,
        moves_config: dict,
        layout: Layout | None = None,
        on_layout_changed=None,
        geometry_name: str | None = None,
        statistic_file=None,
    ):
        self.root = root
        self.root.title(f"Оптимізатор розкладки {VERSION}")
        self._altgr_drag = None      # перетягування AltGr-символу (_key_press)
        self._layer_drag = None      # перетягування мітки «шар N» (однією рукою, _key_press)
        set_window_icon(self.root, "ukr-layout")
        self.width = 900
        self.heigh = 470
        self.root.geometry(f"{self.width}x{self.heigh}")
        # розмір вікна веде програма (_fit_window) — без «розгорнути» і
        # без розтягування мишкою; лишаються «згорнути» і «закрити»
        self.root.resizable(False, False)
        self.root.configure(bg=BG)
        self.toasts = Toasts(self.root)  # неблокувальні жовті сповіщення
        self._weights_gen = 0            # номер перерахунку ваг (старі результати відкидаються)
        self._weights_busy = False       # іде перерахунок -> Start вимкнено (і вкладки його не вмикають)
        # виклики з фонових потоків: tkinter чіпати там не можна (і root.after теж —
        # RuntimeError, коли mainloop уже нема) -> черга, яку розбирає _pump_worker_calls
        self._worker_calls = queue.SimpleQueue()
        self.root.after(50, self._pump_worker_calls)

        # the real domain object -- drag/drop mutates this directly, so
        # whatever the UI shows is exactly what a headless run would score
        self.statistic = statistic
        self.statistic_file = Path(statistic_file) if statistic_file else stats_files.BUILTIN
        self._last_dir = None      # остання тека діалогів (у межах сесії)
        self.current_file = None   # файл розкладки для «Зберегти» (None — ще не збережено)
        self._mode_layouts = {}    # розкладка кожного (режиму, руки) в межах сесії (перемикач не губить її)
        # «Руки» (однією рукою): None — обидві; "left" / "right" — ця рука вимкнена (core/personal.py)
        hand_off = settings.load().get("hand_off") if features.enabled("hand_select") else None
        self.hand_off = hand_off if hand_off in personal.HANDS else None
        self._load_geometry(geometry_name or ACTIVE, moves_config)
        start_file = None
        if layout is None:
            layout, start_file = self._session_start_layout(self.geometry_name, self.hand_off)
        if self.hand_off and getattr(layout, "layer_keys", None):   # клавіші шару — з файлу, як у _rebuild_mode
            self._layer_keys[self._mode_key()] = dict(layout.layer_keys)
            self._load_geometry(self.geometry_name, moves_config)
        self.layout = self._fit_layout(layout)
        self.keys_by_position = {key.position_id: key for key in self.layout.keys}
        if start_file:
            self._set_current_file(start_file)   # «Зберегти» далі пише в той самий файл
            self._set_altgr(self._file_altgr(start_file, self.layout))

        self.on_layout_changed = on_layout_changed

        # --- оптимізатор живе тут, а не на рівні модуля ---
        self.processor = OptimizationProcessor(statistic, self.moves)

        # перемикач режиму — у самому верху, щоб його бачив будь-хто
        self.mode_bar = tk.Frame(self.root, bg=BG)
        self.mode_bar.pack(fill="x", padx=px(20), pady=(px(12), 0))
        self.mode_label = tk.Label(self.mode_bar, text="Клавіатура:", bg=BG, fg=TEXT_DIM,
                                   font=(FONT, 11, "bold"))
        if NEW_LOOK:
            # емблема «Ї» (дві крапки — дві половинки спліта) і назва замість «Клавіатура:»
            self.emblem = emblem(self.mode_bar, 30)
            self.emblem.pack(side="left", padx=(0, px(8)))
            self.title_label = tk.Label(self.mode_bar, text="Розкладка", bg=BG, fg=TEXT, font=(DISPLAY_FONT, 14, "bold"))
            self.title_label.pack(side="left", padx=(0, px(14)))
        else:
            self.mode_label.pack(side="left", padx=(px(2), px(8)))
        # «<назва> ▾»: вибір клавіатури (меню — ModesMixin.show_mode_menu)
        self.button_mode = make_button(self.mode_bar, self._mode_title(), self.show_mode_menu)
        self.button_mode.pack(side="left", padx=(0, px(6)))
        # «Руки ▾»: обидві / лише ліва / лише права — оптимізація під одну руку з шарами
        self.button_hands = make_button(self.mode_bar, self._hands_title(), self.show_hands_menu, small=True)
        self.button_hands.pack(side="left", padx=(px(8), px(6)))
        if not features.enabled("hand_select"):   # фічафлаг (core/features.py): «незабаром»
            self.button_hands.config(text=features.coming_soon("Руки"), state="disabled")
        # «Пальці»: сила кожного пальця 0..5 (вікно uiux/fingers_window.py, ModesMixin.show_fingers)
        self.button_fingers = make_button(self.mode_bar, "Пальці", self.show_fingers, small=True)
        self.button_fingers.pack(side="left", padx=(0, px(6)))
        if not features.enabled("finger_strength"):
            self.button_fingers.config(text=features.coming_soon("Пальці"), state="disabled")
        # справа (як «⟳ з клави» на спліті): поставити на дошку ЙЦУКЕН або іншу готову українську
        self.button_ycuken = make_button(self.mode_bar, "Українські ▾", self.show_ukrainian_menu, small=True)
        # і до стартової розкладки режиму (start_layout у geometry.json, для ANSI — A)
        self.button_default = make_button(self.mode_bar, "↺ За замовчуванням", self.on_default_layout,
                                          small=True)
        # ⓘ «Про програму» — найправіша: пакується першою, тож ↺-кнопки (_apply_mode_ui) стають лівіше
        self.button_about = make_button(self.mode_bar, "ⓘ", lambda: AboutWindow.show(self.root, "ukr-layout"),
                                        small=True)
        self.button_about.pack(side="right", padx=(px(6), 0))
        # шестерня «Налаштування» (скін) — ліворуч від ⓘ, у всіх скінах (інакше скін не повернути)
        # нові скіни: CPU і «Статистика» — розділами цього вікна (FEATURES.md §4)
        self.button_settings = settings_window.gear_button(
            self.mode_bar, "ukr-layout", can_restart=self._can_restart, before_restart=self._before_restart,
            sections=self._settings_sections if NEW_LOOK else None)
        if features.enabled("skins"):   # без скінів у «Налаштуваннях» нічого нема (core/features.py)
            self.button_settings.pack(side="right", padx=(px(6), 0))
        self.button_files = None
        if NEW_LOOK:   # меню «Файли»: Відкрити… / Зберегти / Зберегти як… / Скрін / Експорт…
            self.button_files = IconButton(self.mode_bar, "files", command=self.show_file_menu,
                                           font=(FONT, 9, "bold"), bg=BUTTON, fg=BUTTON_TEXT,
                                           activebackground=BUTTON_HOVER, disabledforeground=TEXT_DIM,
                                           padx=6, pady=3, radius=RADIUS)
            self.button_files.pack(side="right", padx=(px(6), 0))
        # зняти заморозку (ПКМ) з усіх клавіш — у будь-якому режимі, але лише коли є заморожені
        # (FEATURES.md §4); місце — одразу лівіше від ⓘ / ⚙ / «Файли» (_sync_unfreeze_button)
        self.button_unfreeze = make_button(self.mode_bar, "Кинути локер", self.on_unfreeze_all, small=True)

        # tkinter / buttons
        self.status_var = tk.StringVar(value="Штраф: -")
        self.status_row = tk.Frame(self.root, bg=BG)
        self.status_row.pack(fill="x", padx=(px(22), px(20)), pady=(px(10), 0))
        # теплові мапи: затиснути — показати, поки тримаєш; клік — лишити увімкненою
        self._trainer_window, self._trainer_opening = None, False     # on_train
        self._init_heat()
        for kind, title in HEAT_KINDS:
            self._add_heat_button(kind, make_button(self.status_row, title, None, small=True)).pack(
                side="right", padx=(px(6), 0))
        # «Порівняння»: сильні й слабкі сторони дошки поруч з іншими розкладками (app_parts/compare.py)
        self.button_compare = make_button(self.status_row, "Порівняння", self.show_comparison, small=True)
        self.button_compare.pack(side="right", padx=(px(6), 0))
        self.status_label = tk.Label(
            self.status_row,
            textvariable=self.status_var,
            bg=BG,
            fg=TEXT,
            font=(FONT, 13, "bold"),
            anchor="w"
        )
        if NEW_LOOK:   # макети: «ШТРАФ», велика цифра, «−N%»; рядок стану — внизу (app_parts/score.py)
            self._build_score_block(self.status_row)
        else:
            self.status_label.pack(side="left", fill="x", expand=True)

        # вкладки: редактор розкладки (CYR з оптимізатора) або перегляд шару клавіатури
        self.tab_bar = tk.Frame(self.root, bg=BG)
        self.tab_bar.pack(fill="x", padx=px(20), pady=(px(8), 0))
        self.tabs = {}
        for name in ["Редактор"] + layer_view.lh.ORDER:
            command = self.on_editor_tab if NEW_LOOK and name == "Редактор" else (lambda n=name: self.show_tab(n))
            b = make_button(self.tab_bar, name, command, small=True)
            if not NEW_LOOK or name == "Редактор":
                b.pack(side="left", padx=(0, px(4)))
            self.tabs[name] = b
        # нові скіни: «Редактор ▸» відкриває / ховає ряд шарів (за замовчуванням закритий) — шарів буває
        # багато на будь-якій клавіатурі, а потрібні вони не щодня (_set_layers_row)
        self.layers_open = False
        # справа: скинути зміни шару / перечитати клавіатуру (нові скіни — лише на вкладці шару, _sync_layer_tools)
        self.button_refresh_layers = make_button(self.tab_bar, "⟳ з клави", self.on_layers_refresh, small=True)
        self.button_reset_layer = make_button(self.tab_bar, "↺ скинути шар", self.on_layer_reset, small=True)
        if not NEW_LOOK:
            self.button_refresh_layers.pack(side="right")
            self.button_reset_layer.pack(side="right", padx=(0, px(4)))

        # frame main
        # board_area тягнеться на всю ширину вікна (вікно буває ширше за дошку — верхній ряд кнопок
        # у нових скінах), а self.board — рівно під клавіші, по центру: інакше праворуч від клавіш
        # лишалась порожня смуга. Клавіші стоять через place() у self.board.
        self.board_area = tk.Frame(self.root, bg=PANEL, bd=0)
        self.board_area.pack(fill="both", expand=True, padx=px(20), pady=px(10))
        self.board = tk.Frame(self.board_area, bg=PANEL, bd=0)
        self.board.pack(expand=True)
        fingers = {"pinky": FINGER_COLORS[Finger.PINKY], "ring": FINGER_COLORS[Finger.RING],
                   "middle": FINGER_COLORS[Finger.MIDDLE], "index": FINGER_COLORS[Finger.INDEX],
                   "thumb": FINGER_COLORS[Finger.THUMB]}
        self.layer_view = layer_view.LayerView(self.root, on_change=self._layers_changed, colors=dict(
            PANEL=PANEL, SLOT=SLOT, TEXT_DIM=TEXT_DIM, KEY_TEXT=FILL_TEXT, FONT=FONT, FINGER=fingers,
            FINGER_TEXT={name: text_on(color) for name, color in fingers.items()}))
        dump_path = layer_view.latest_dump()
        if dump_path:
            self.layer_view.set_dump(layer_view.load_dump(dump_path), f"{dump_path.name} (файл)")
        self.current_tab = "Редактор"

        # button frame
        self.button_panel = ButtonPanel(self.root, self)
        if NEW_LOOK:
            self._build_board_caption()
            self._build_status_line()
        self._build_knob_panel()
        self._style_tabs()
        self.button_reset_layer.config(state="disabled")

        # layout
        self.slots = []
        self.HAND_GAP_KEYS = 4
        self.build_grid()
        self.populate_initial_keys()
        self.hovered_key = None  # Пам'ять для кнопки, на яку зараз наведено
        self._build_engine()
        # штраф — за тими ж вагами (з повзунками), що й в оптимізатора;
        # переданий ззовні дисплей рахує за сирими вагами з файлу
        if self.on_layout_changed is not None:
            self.on_layout_changed = make_score_display(self.statistic, self.moves, engine=self.engine)
        self._notify_layout_changed()
        self._apply_mode_ui()
        self._add_tooltips()
        self._bind_file_keys()
        self._center_window()

    # ------------------------------------------------------------------
    # Record the layout into different formats
    # ------------------------------------------------------------------
    def screenshot_name(self):
        stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
        return f"layout_{self.geometry_name}_{stamp}.png"

    def save_screenshot(self, path):
        """Картинка поточної розкладки «Редактора» (PNG або SVG за розширенням)."""
        title, subtitle = render.default_title(self.geometry_name, self._current_score())
        cells, footer = None, ""
        if self.heat_shown:
            values = self._heat_values(self.heat_shown)
            cells, footer = heat.cells(values, self.heat_shown), heat.loads_text(self.layout.keys, values)
            title += " · " + HEAT_TITLES[self.heat_shown]
        return render.save(self.layout.keys, self.geometry, self.geometry_name, path, title, subtitle,
                           heat=cells, footer=footer)

    def on_screenshot(self):
        initial_dir = self._dialog_dir()
        path = filedialog.asksaveasfilename(
            parent=self.root, title="Зберегти картинку розкладки",
            initialdir=str(initial_dir), initialfile=self.screenshot_name(), defaultextension=".png",
            filetypes=[("PNG", "*.png"), ("SVG", "*.svg")])
        if not path:
            return
        try:
            saved = self.save_screenshot(path)
        except OSError as error:
            messagebox.showerror("Скрін", f"Не вдалося зберегти: {error}")
            return
        self._last_dir = saved.parent
        self.status_var.set(f"Картинка: {saved}")
        self.toasts.show(f"Картинка: {saved}")

    def on_train(self):
        """Вікно «Тренування» з розкладкою, що зараз на дошці (знімок; модальне) — завжди одне.

        Відкривається помітний час: кнопка одразу показує, що спрацювала. Другий клік у цей час доходить ще до
        grab_set першого вікна (wait_visibility крутить події) — друге вікно забрало б у нього мишу."""
        if self.processor.is_running or self._trainer_opening:
            return None
        window = self._trainer_window
        if window is not None and window.win.winfo_exists():
            window.win.lift()
            window.win.focus_force()
            return window
        button = self.button_panel.button_train
        title, self._trainer_opening = button.cget("text"), True
        button.config(text="Відкриваю…", state="disabled")
        self.root.update_idletasks()
        try:
            self._trainer_window = self._open_trainer()
        finally:
            self._trainer_opening = False
            button.config(text=title, state="normal")
        return self._trainer_window

    def _open_trainer(self):
        from uiux.trainer import TrainerWindow
        # найдорожчі для цієї розкладки бі/триграми — режим «Поєднання»
        self.engine.update_layout(self.layout.keys)
        hard = self.engine.ngram_penalty("bigrams") + self.engine.ngram_penalty("trigrams")
        keys = personal.strip_fillers(copy.deepcopy(self.layout)).keys
        return TrainerWindow(self.root, keys, self.geometry, self.geometry_name,
                             self.statistic, sorted(hard, key=lambda x: -x[1]), hand_off=self.hand_off)

    def on_export(self):
        """Файли розкладки для Windows / Linux / macOS + README у вибрану теку
        (підтека ukr-layout_<дата_час>)."""
        if self.processor.is_running or not self._export_mode():
            return
        # вибір теки показує лише теки — файли видно вже в Провіднику, який відкриваємо після
        base = filedialog.askdirectory(parent=self.root,
                                       title="Виберіть теку: у ній з'явиться тека ukr-layout_… з файлами",
                                       initialdir=self._dialog_dir(), mustexist=True)
        if not base:
            return
        out = Path(base) / f"ukr-layout_{datetime.now().strftime('%Y-%m-%d_%H%M')}"
        try:
            export.export_all(export.chars_from_keys(self.layout.keys), self.geometry, out)
        except (OSError, ValueError) as error:
            messagebox.showerror("Експорт", f"Не вдалося експортувати:\n{error}")
            return
        self._last_dir = Path(base)
        self.status_var.set(f"Експорт: {out}")
        files = ("Windows, Linux, macOS — .kbd (програма Kanata), Linux — ще й .conf (keyd)" if self.geometry.get("layer_keys")
                 else "Windows — .klc (MSKLC), Linux — .xkb, macOS — .keylayout")
        self.toasts.show(f"Розкладку експортовано: {out}\n"
                         f"{files};\n"
                         "як встановити — README.txt там же.", ms=12000)
        reveal_in_file_manager(out)


def reveal_in_file_manager(path) -> None:
    """Відкрити теку в Провіднику / Finder / файловому менеджері (не вийшло — мовчки)."""
    import os
    import subprocess
    try:
        if sys.platform == "win32":
            os.startfile(str(path))  # noqa: S606
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, AttributeError):
        pass


def _windows_setup():
    """Windows: чіткий текст на екранах з масштабом 125–200% (інакше Tk
    розмиває вікно) і знижений пріоритет процесу — оптимізація не гальмує
    решту системи."""
    if sys.platform != "win32":
        return
    import ctypes
    windows_dpi_aware()
    try:
        BELOW_NORMAL_PRIORITY_CLASS = 0x4000
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(),
                                                BELOW_NORMAL_PRIORITY_CLASS)
    except Exception:
        pass


def startup_statistic():
    """Запам'ятована статистика (settings "statistic_file"), якщо файл є і мова
    українська; інакше — вбудована. -> (statistic, файл або None)."""
    chosen = settings.load().get("statistic_file")
    # лише рядок: true у файлі -> open(True) відкрив би і закрив stdout (вихід з кодом 120)
    if isinstance(chosen, str) and chosen:
        try:
            if stats_files.language(chosen) in stats_files.OPTIMIZER_LANGS:
                return stats_files.load(chosen), Path(chosen)
        except (OSError, ValueError, TypeError, AttributeError):
            pass   # зіпсований файл не має валити старт — беремо вбудовану
    return STATISTIC, stats_files.BUILTIN


def main(smoke_ms: int | None = None):
    """Запуск GUI. smoke_ms — закрити вікно через стільки мс (перевірка
    зібраного exe в CI: вікно будується повністю і процес виходить з кодом 0)."""
    _windows_setup()
    statistic, statistic_file = startup_statistic()
    mode = settings.initial_mode([g for g in GEOMETRIES if geometry_enabled(g)])  # запам'ятований режим; в exe типово «Звичайна»
    moves_config = load_moves(mode)
    root = tk.Tk()
    init_ui_scale(root)          # до побудови вікон: розміри в px — під масштаб екрана
    from uiux import screen_guard
    screen_guard.install(root)   # усі вікна (і без рамки) — назад на екран після зміни моніторів
    # головне вікно будується сховане, поверх — інвітейшн (uiux/invite.py): старт без мигання
    root.withdraw()
    from uiux.invite import Invite, next_launch
    invite = Invite(root, next_launch())
    app = LayoutBuilderApp(
        root,
        statistic=statistic,
        moves_config=moves_config,
        on_layout_changed=make_score_display(statistic, moves_config),
        geometry_name=mode,
        statistic_file=statistic_file)
    root.update_idletasks()

    def show():
        root.deiconify()
        invite.lift()            # інвітейшн лишається зверху, доки не клацнуть
    root.after(150, show)
    if smoke_ms:
        root.after(smoke_ms, root.destroy)
    root.mainloop()
    return app


if __name__ == "__main__":
    main()
