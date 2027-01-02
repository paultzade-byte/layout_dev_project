"""Файли розкладки: Відкрити / Зберегти / Зберегти як, меню «Файли», незбережене перед перезапуском."""

import copy
from config import settings
from config.main_config import GEOMETRY_TITLES, geometry_config
from config.paths import layouts_dir
from core import altgr as core_altgr
from core import personal
from core.about import VERSION
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox
from uiux.app_parts.buttons import make_menu, popup_below
from uiux.app_parts.keys import style_key
from uiux.app_parts.layout_data import OTHER_KEYBOARD, adapt_layout_data, altgr_from_data, layout_data_problem
from uiux.theme import FONT


class FilesMixin:
    """Відкрити й зберегти розкладку; стартовий файл режиму; меню «Файли» нових скінів."""

    # ------------------------------------------------------------------
    # Файли розкладки: «Відкрити…», «Зберегти», «Зберегти як…»
    # ------------------------------------------------------------------
    # гарячі клавіші «Файлів»: (літера, Shift) -> дія; підписи — у меню
    FILE_KEYS = {("o", False): ("button_open", "Ctrl+O"), ("s", False): ("button_save", "Ctrl+S"),
                 ("s", True): ("button_save_as", "Ctrl+Shift+S")}
    # код фізичної клавіші O / S — щоб Ctrl+O працював і з українською розкладкою (keysym тоді «щ» / «і»)
    FILE_KEYCODES = {"x11": {32: "o", 39: "s"}, "win32": {0x4F: "o", 0x53: "s"}, "aqua": {}}

    def _bind_file_keys(self):
        """Ctrl+O / Ctrl+S / Ctrl+Shift+S — у всіх скінах; діють, як і кнопки, лише коли ті доступні."""
        self.root.bind("<Control-KeyPress>", self._on_file_key, add="+")

    def _file_key_target(self, event):
        letter = (event.keysym or "").lower()
        if letter not in ("o", "s"):
            letter = self.FILE_KEYCODES.get(self.root.tk.call("tk", "windowingsystem"), {}).get(event.keycode)
        if letter is None:
            return None
        return self.FILE_KEYS.get((letter, bool(event.state & 0x1)))

    def _on_file_key(self, event):
        target = self._file_key_target(event)
        if target is None:
            return None
        button = getattr(self.button_panel, target[0])
        if str(button.cget("state")) != "disabled":
            button.cget("command")()
        return "break"

    def show_file_menu(self):
        """Меню «Файли» (нові скіни): ті самі дії й той самий стан, що й у файлових кнопок;
        «Почати з…» — ↺ ЙЦУКЕН (лише «Звичайна») і ↺ За замовчуванням замість кнопок над дошкою."""
        p = self.button_panel
        menu = make_menu(self.root)
        keys = {name: label for name, label in self.FILE_KEYS.values()}
        for label, name in (("Відкрити…", "button_open"), ("Зберегти", "button_save"),
                            ("Зберегти як…", "button_save_as")):
            b = getattr(p, name)
            menu.add_command(label=label, accelerator=keys[name], command=b.cget("command"), state=b.cget("state"))
        menu.add_separator()
        # «Почати з…» — заголовок розділу (неактивний пункт), далі дві дії; під час пошуку / на вкладці шару — ні
        board_state = p.button_open.cget("state")
        only = "лише «Звичайна»"   # як на макеті: чому пункт неактивний — видно одразу
        menu.add_command(label="ПОЧАТИ З…", state="disabled", font=(FONT, 8, "bold"))
        menu.add_command(label="    ↺ ЙЦУКЕН", command=self.on_ycuken, accelerator=only,
                         state=board_state if self._ycuken_mode() else "disabled")
        menu.add_cascade(label="    Інші українські", menu=self._ukrainian_items(make_menu(menu), ycuken=False),
                         state=board_state if self._has_known_layouts() else "disabled")
        menu.add_command(label="    ↺ За замовчуванням", command=self.on_default_layout, state=board_state)
        menu.add_separator()
        menu.add_command(label="Скрін", command=p.button_screenshot.cget("command"),
                         state=p.button_screenshot.cget("state"))
        # експорт в ОС — лише «Звичайна»: в інших режимах видно, але неактивний (як ↺ ЙЦУКЕН)
        menu.add_command(label="Експорт…", command=p.button_export.cget("command"), accelerator=only,
                         state=p.button_export.cget("state") if self._export_mode() else "disabled")
        b = self.button_files or self.button_settings
        popup_below(menu, b)
        return menu

    def _can_restart(self) -> bool:
        """Перезапуск з «Налаштувань»: не під час пошуку й перерахунку ваг."""
        return not self.processor.is_running and not self._weights_busy

    def _unsaved_changes(self) -> bool:
        """Чи відрізняється дошка від того, з чим режим стартує наступного разу (тобто чи загубить
        щось перезапуск): літери, заморожені клавіші й AltGr-символи — усе, що пише «Зберегти»."""
        start, path = self._session_start_layout(self.geometry_name, self.hand_off)
        if self.hand_off:
            start_keys = dict(start.layer_keys)
            # однією рукою: старт — на тих самих шарах; клавіші шару — теж частина файлу
            if {k.position_id for k in start.keys} != {k.position_id for k in self.layout.keys}:
                start = self._fit_layout(start)
            if path is not None and start_keys != dict(self.geometry.get("layer_keys") or {}):
                return True
        side = (core_altgr.side_from_file(path) if path else None) or core_altgr.DEFAULT_SIDE
        return not self._board_same(start, self._file_altgr(path, start), side)

    def _board_same(self, layout, altgr: dict | None = None, side: str = core_altgr.DEFAULT_SIDE) -> bool:
        """Дошка — рівно layout: літери, заморожені клавіші, бік AltGr і його символи (None — типові режиму)."""
        if not self._board_is(layout):
            return False
        frozen = {k.position_id: bool(k.is_frozen) for k in layout.keys}
        if any(frozen.get(k.position_id) != bool(k.is_frozen) for k in self.layout.keys):
            return False
        if not self.hand_off and core_altgr.side_of(self.geometry) != side:
            return False
        return dict(self.geometry.get("altgr") or {}) == dict(self._default_altgr() if altgr is None else altgr)

    def _before_restart(self) -> bool:
        """Перед перезапуском: якщо на дошці не те, з чого режим стартує, — спитати, чи зберегти
        (як ↺ ЙЦУКЕН). Решта (режим, повзунки, CPU, статистика) і так уже в settings.json."""
        if not self._unsaved_changes():
            return True
        answer = messagebox.askyesnocancel(
            "Перезапуск", "Розкладка на дошці не збережена.\n\nЗберегти її перед перезапуском?",
            parent=self.root)
        if answer is None:
            return False
        return self.on_save() if answer else True

    def _set_file_buttons(self, state):
        panel = self.button_panel
        for b in (panel.button_open, panel.button_save, panel.button_save_as, panel.button_screenshot,
                  panel.button_export, panel.button_train, *getattr(self, "heat_buttons", {}).values()):
            b.config(state=state)
        if state == "disabled" and getattr(self, "heat_shown", None):
            self.heat_latched = None   # пошук / вкладка шару — мапу знімаємо
            self._show_heat(None)

    def _dialog_dir(self):
        return str(self._last_dir or layouts_dir())

    def _set_current_file(self, path):
        self.current_file = Path(path) if path else None
        self._last_dir = self.current_file.parent if self.current_file else self._last_dir
        name = f" — {self.current_file.name}" if self.current_file else ""
        self.root.title(f"Оптимізатор розкладки {VERSION}{name}")
        if hasattr(self, "board_title"):
            self._sync_board_caption()

    def on_save(self):
        """Перезаписує відкритий/збережений файл; якщо його ще нема — як «Зберегти як…»."""
        if self.processor.is_running:
            return False
        if self.current_file is None:
            return self.on_save_as()
        return self._save_to(self.current_file)

    def on_save_as(self) -> bool:
        """True — збережено; False — скасовано діалог або помилка."""
        if self.processor.is_running:
            return False
        stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
        path = filedialog.asksaveasfilename(
            parent=self.root, title="Зберегти розкладку",
            initialdir=self._dialog_dir(), initialfile=f"layout_{self.geometry_name}_{stamp}.json",
            defaultextension=".json", filetypes=[("Розкладка (JSON)", "*.json")])
        return bool(path) and self._save_to(path)

    def _save_to(self, path) -> bool:
        symbols = self.geometry.get("altgr")
        if self.geometry.get("altgr_layer") is not None:
            symbols = None       # AltGr тримає шар: {} — не «усе прибрано», символи — літери цього шару
        try:
            saved = self.processor.layout_save(self.layout, path, symbols,
                                               self.geometry.get("layer_keys"), self._altgr_file_fields())
        except OSError as error:
            messagebox.showerror("Зберегти", f"Не вдалося зберегти:\n{error}")
            return False
        self._set_current_file(saved)
        # наступний сеанс цього режиму стартує з цього файлу (вбудована лишається на «↺ За замовчуванням»)
        start_files = settings.load().get("start_files") or {}
        settings.save(start_files={**start_files,
                                   self._start_files_key(self.geometry_name, self.hand_off): str(Path(saved).resolve())})
        self.status_var.set(f"Збережено: {saved}")
        self.toasts.show(f"Збережено: {saved}")
        return True

    def on_open(self):
        if self.processor.is_running:
            return
        path = filedialog.askopenfilename(
            parent=self.root, title="Відкрити розкладку", initialdir=self._dialog_dir(),
            filetypes=[("Розкладка (JSON)", "*.json"), ("Усі файли", "*")])
        if not path:
            return
        try:
            raw = self.processor.layout_load(path)
            data = adapt_layout_data(raw, self.geometry)
            self._use_file_layer_keys(data)
            problem = self.layout_file_problem(data)
            if problem and self.hand_off:
                data, problem = self._refit_one_hand(data, problem)
        except (OSError, ValueError, KeyError, TypeError) as error:
            problem = f"файл не читається як розкладка: {error}"
        if problem:
            messagebox.showerror("Відкрити", f"{Path(path).name}: {problem}")
            return
        side = core_altgr.side_from_data(raw)     # старий файл боку не каже — лишається поточний
        if side:
            self.place_altgr(side)
        # старий файл без AltGr — типові з геометрії; {} — усі символи прибрано
        symbols = altgr_from_data(raw if self.hand_off else data, self.layout)
        self._set_altgr(self._default_altgr() if symbols is None else symbols)
        self._apply_recorded_state(data)
        self._set_current_file(path)
        self.status_var.set(f"Відкрито: {path} · {self.status_var.get()}")

    def _refit_one_hand(self, data, problem: str):
        """Файл однієї руки, збережений з іншими вимкненими пальцями (на шарах інші клавіші), ->
        (записи під поточну дошку, None); не підходить — (data, problem) як було."""
        source = personal.layout_from_data(data, geometry_config(self.geometry_name), self._required_chars())
        if source is None:
            return data, problem
        fitted = self._fit_layout(source)
        return [{"position_id": k.position_id, "char": k.char, "is_frozen": k.is_frozen}
                for k in fitted.keys], None

    def _use_file_layer_keys(self, data) -> None:
        """Однією рукою: файл збережено з іншими клавішами шару — спершу перебудувати шари під них
        (інакше позиції шарів не збіжуться з файлом)."""
        wanted = personal.layer_keys_from_data(data)
        if not self.hand_off or not wanted or wanted == dict(self.geometry.get("layer_keys") or {}):
            return
        self._layer_keys[self._mode_key()] = wanted
        source = personal.strip_fillers(copy.deepcopy(self.layout))
        source.layer_keys = wanted
        self._rebuild_mode(self.geometry_name, source, self.current_file, self.geometry.get("altgr"))

    def layout_file_problem(self, data) -> str | None:
        """Чи підходить файл до поточного режиму (див. layout_data_problem)."""
        problem = layout_data_problem(data, self.layout, self._required_chars() if self.hand_off else None)
        if problem == OTHER_KEYBOARD:
            return (f"це розкладка для іншої клавіатури (режим зараз — "
                    f"{GEOMETRY_TITLES.get(self.geometry_name, self.geometry_name)})")
        return problem

    def _apply_recorded_state(self, data: list[dict]):
        state_by_position = {
            p["position_id"]: (p["char"], bool(p.get("is_frozen", False))) for p in data
        }
        before = {k.char for k in self.layout.keys}
        # rewrite the layout
        for key in self.layout.keys:
            if key.position_id in state_by_position:
                char, is_frozen = state_by_position[key.position_id]
                if not char and personal.is_filler(key.char):
                    continue     # порожнє місце шару у файлі — лишається заповнювачем
                key.char = char
                key.is_frozen = is_frozen
        if self.hand_off:
            personal.fill_empty(self.layout)
            if {k.char for k in self.layout.keys} != before:     # у файлі інші додані символи
                return self._rebuild_same_board()
        # rebuild the layout UI matrix
        for slot in self.slots:
            widget = slot.current_key
            if widget is None:
                continue
            key = widget.key
            widget.is_frozen = key.is_frozen
            style_key(widget)
        self._notify_layout_changed()
