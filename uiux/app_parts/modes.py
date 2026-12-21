"""Режими (геометрії) і «Руки»: перемикання, стартові файли режиму, ЙЦУКЕН / за замовчуванням."""

import copy
import tkinter as tk
from config import settings
from config.main_config import GEOMETRY_TITLES, geometry_config, load_moves, start_layout
from core import features, personal
from core.layout_factory import build_layout
from core.models import Layout
from core.scorer import MovementScoringEngine
from pathlib import Path
from tkinter import messagebox
from uiux.app_parts.buttons import make_menu, popup_below
from uiux.app_parts.consts import (
    GEOMETRIES_ORDER, NEW_LOOK, YCUKEN_GEOMETRIES, ZMK_GEOMETRY, ZMK_SCRIPTS, geometry_enabled,
)
from uiux.app_parts.layout_data import altgr_from_data, layout_data_problem, make_score_display
from uiux.processors import OptimizationProcessor
from uiux import render
from uiux.theme import px, ui_scale
from uiux.widgets import board_height_room, board_width_room


class ModesMixin:
    """Режим клавіатури (Звичайна / Corne / Dactyl), однією рукою, стартова розкладка режиму, AltGr файлу."""

    # ------------------------------------------------------------------
    # Геометрія: спліт / звичайна, перемикається в рантаймі
    # ------------------------------------------------------------------
    def _load_geometry(self, name: str, moves: dict | None = None):
        """Атрибути геометрії: позиції, розміри клавіш, ваги."""
        self.geometry_name = name
        self.geometry = dict(geometry_config(name))
        profile = self._personal()
        if self.hand_off:
            # геометрія під руку: лише її половина + шари (та сама клавіша з утриманим шаром);
            # клавіші шару — перетягнуті / з файлу (_layer_keys), решта типові
            wanted = self._layer_keys.get(self._mode_key())
            self.geometry = personal.derive_geometry(self.geometry, profile.hand, name, self._n_chars(name),
                                                     wanted)
            self._layer_keys[self._mode_key()] = dict(self.geometry["layer_keys"])
        if "altgr" in self.geometry:
            # своя копія: мітку AltGr можна перетягнути на іншу літеру (_altgr_drop),
            # спільний GEOMETRIES не чіпаємо
            self.geometry["altgr"] = dict(self.geometry["altgr"])
        self.positions_by_id = {p["id"]: p for p in self.geometry["positions"]}  # для ресинку при свопах
        self.base_moves = moves if moves is not None else load_moves(name)  # ваги з файлу
        if self.hand_off:
            self.base_moves = personal.layer_moves(personal.personal_moves(self.base_moves, profile, name),
                                                   self.geometry)
        self.moves = self._effective_moves()                                # + повзунки
        # однією рукою: розстановка шарів і зменшення дошки, щоб влізла в екран (render.layer_arrangement)
        self.layer_per_row, fit = render.layer_arrangement(
            self.geometry, name, ui_scale(), board_width_room(self.root), board_height_room(self.root))
        self.board_scale = ui_scale() * fit
        self.key_width = round(self.geometry["key_width"] * self.board_scale)
        self.key_height = round(self.geometry["key_height"] * self.board_scale)
        self.tolerance = round(self.geometry["tolerance_x"] * self.board_scale)
        self.stages = self.geometry["stages"]

    def _build_engine(self):
        # heavy / depends on statistic / once per geometry
        self.engine = MovementScoringEngine(self.layout.keys, self.moves)
        self.engine.prepare_statistics(self.statistic)
        # refreshing after mutation/swap
        self.engine.update_layout(self.layout.keys)

    # ------------------------------------------------------------------
    # «Руки»: однією рукою (персональний профіль, core/personal.py)
    # ------------------------------------------------------------------
    def _personal(self) -> "personal.Personal":
        return personal.Personal(hand=personal.HandProfile(disabled=self.hand_off))

    @staticmethod
    def _n_chars(name: str) -> int:
        return len(personal.movable_chars(start_layout(name)))

    @property
    def _layer_keys(self) -> dict:
        """{(режим, рука): {шар: id службової клавіші}} — клавіші шару, вибрані в цій сесії."""
        return self.__dict__.setdefault("_layer_keys_by_mode", {})

    def _fit_layout(self, layout: Layout) -> Layout:
        """Розкладка -> позиції поточної геометрії: вже під неї — як є; інакше (повна розкладка
        в режимі однієї руки, або інша клавіша шару) — літери вимкненої руки / зайнятого пальця
        йдуть на вільні місця шарів (personal.fit_chars)."""
        ids = {p["id"] for p in self.geometry["positions"]}
        if {k.position_id for k in layout.keys} == ids and not any(
                k.layer and not k.char for k in layout.keys):
            layout.layer_keys = dict(self.geometry.get("layer_keys") or {})
            return layout
        fitted = personal.fit_chars(build_layout(self.geometry), layout, self.statistic.get("unigrams"))
        fitted.layer_keys = dict(self.geometry.get("layer_keys") or {})
        return fitted

    def set_layer_key(self, layer: int, position_id: int) -> bool:
        """Мітку «шар N» перетягнули на службову клавішу position_id: вона тепер тримає шар
        (там уже був інший шар — поміняються). Літери з клавіш пальця, що тепер тримає шар
        (не великий), переїжджають на вільні місця. False — пошук іде / нічого не змінилось."""
        current = dict(self.geometry.get("layer_keys") or {})
        if self.processor.is_running or not self.hand_off or current.get(layer) == position_id:
            return False
        target = next((p for p in self.geometry["positions"] if p["id"] == position_id), None)
        if target is None or not personal.can_hold_layer(target):
            return False                          # Caps (holds_layer: false), літера, копія шару
        wanted = dict(current)
        other = next((l for l, pid in current.items() if pid == position_id), None)
        if other is not None:
            wanted[other] = current[layer]
        wanted[layer] = position_id
        self._layer_keys[self._mode_key()] = wanted
        source = personal.strip_fillers(copy.deepcopy(self.layout))
        source.layer_keys = wanted
        self._rebuild_mode(self.geometry_name, source, self.current_file, self.geometry.get("altgr"))
        got = self.geometry.get("layer_keys") or {}
        names = {p["id"]: self._mod_title(p) for p in self.geometry["positions"]}
        self.toasts.show("; ".join(f"шар {l + 1} — тримає {names.get(pid, pid)}" for l, pid in sorted(got.items()))
                         + ".")
        return True

    def _mod_title(self, position: dict) -> str:
        """Назва службової клавіші для повідомлень: «пробіл», «Caps»…"""
        from uiux import render
        label = render.holder_name(position, self.geometry_name)
        if position.get("types_space"):
            return "пробіл"
        has_label = render.MOD_LABELS.get(self.geometry_name, {}).get(position.get("default", ""), position.get("default"))
        return f"«{label}»" if has_label else "порожній великий" if "thumb" in position.get("finger", "") else "клавіша"

    def _mode_key(self, name: str | None = None, hand_off=...):
        return (name or self.geometry_name, self.hand_off if hand_off is ... else hand_off)

    def _hands_title(self) -> str:
        return {None: "Руки: обидві ▾", "left": "Руки: лише права ▾",
                "right": "Руки: лише ліва ▾"}[self.hand_off]

    def show_hands_menu(self):
        menu = make_menu(self.root)
        self._hands_var = tk.StringVar(value=str(self.hand_off))   # тримати посилання: інакше GC
        for value, title in ((None, "Обидві руки"), ("left", "Лише права (ліва вимкнена)"),
                             ("right", "Лише ліва (права вимкнена)")):
            menu.add_radiobutton(label=title, value=str(value), variable=self._hands_var,
                                 command=lambda v=value: self.set_hand(v))
        side = self.altgr_side()
        if side:
            # шар, що тримає AltGr: лівий Alt як AltGr або правий — як зручніше руці
            menu.add_separator()
            self._altgr_side_var = tk.StringVar(value=side)
            for value, title in (("left", "AltGr зліва (лівий Alt)"), ("right", "AltGr справа")):
                menu.add_radiobutton(label=title, value=value, variable=self._altgr_side_var,
                                     command=lambda v=value: self.set_altgr_side(v))
        return popup_below(menu, self.button_hands)

    def _altgr_layer(self) -> tuple[int, str] | None:
        """(шар, сторона) — шар однієї руки, який тримає AltGr; None — такого нема."""
        if not self.hand_off:
            return None
        holders = personal.altgr_holders(self.geometry)
        if len(holders) < 2:
            return None
        sides = {pid: side for side, pid in holders.items()}
        for layer, pid in sorted((self.geometry.get("layer_keys") or {}).items()):
            if pid in sides:
                return int(layer), sides[pid]
        return None

    def altgr_side(self) -> str | None:
        """"left" / "right" — з якого боку AltGr, що тримає шар; None — шар не на AltGr."""
        found = self._altgr_layer()
        return found[1] if found else None

    def set_altgr_side(self, side: str) -> bool:
        """Шар на AltGr — лівий Alt (як AltGr) або правий Alt. False — нема такого шару / пошук іде."""
        found = self._altgr_layer()
        if found is None or side not in personal.HANDS:
            return False
        layer, current = found
        if side == current:
            return True
        return self.set_layer_key(layer, personal.altgr_holders(self.geometry)[side])

    # «Клавіатура ▾»: одна кнопка з назвою поточної, у меню — усі (GEOMETRIES_ORDER)
    def _mode_title(self) -> str:
        return f"{GEOMETRY_TITLES.get(self.geometry_name, self.geometry_name)} ▾"

    def _mode_menu(self) -> tk.Menu:
        """Меню вибору клавіатури: поточна — з «✓» (як CPU / пресети); вимкнена фічафлагом — видно,
        але «незабаром». Пункти — у порядку GEOMETRIES_ORDER."""
        menu = make_menu(self.root)
        for name in GEOMETRIES_ORDER:
            title = GEOMETRY_TITLES.get(name, name)
            on = geometry_enabled(name)
            mark = "✓ " if name == self.geometry_name else "    "
            menu.add_command(label=mark + (title if on else features.coming_soon(title)),
                             state="normal" if on else "disabled", command=lambda n=name: self.on_mode(n))
        return menu

    def show_mode_menu(self):
        return popup_below(self._mode_menu(), self.button_mode)

    def set_hand(self, hand_off) -> bool:
        """Вимикає руку (None — обидві): похідна геометрія з шарами, ваги під одну руку,
        тренажер бачить те саме. False — якщо оптимізація ще йде."""
        if hand_off not in (None, *personal.HANDS):
            raise ValueError(hand_off)
        if hand_off and not features.enabled("hand_select"):   # фічафлаг (core/features.py)
            return False
        if self.processor.is_running:
            self.status_var.set("Спершу зупини оптимізацію (Stop), потім міняй руки.")
            return False
        if hand_off == self.hand_off:
            return True
        self._mode_layouts[self._mode_key()] = (self.layout, self.current_file, self.geometry.get("altgr"))
        # нова розкладка: збережена для цієї руки в сесії, інакше — поточна, перенесена на шари
        cached = self._mode_layouts.get(self._mode_key(hand_off=hand_off))
        source = cached[0] if cached else personal.strip_fillers(copy.deepcopy(self.layout))
        if not cached and self.hand_off:   # з однієї руки на іншу/обидві — від стартової режиму
            source = self._session_start_layout(self.geometry_name, hand_off)[0]
        elif not cached:
            source.layer_keys = {}          # клавіші шару іншої руки сюди не переносяться
        self.hand_off = hand_off
        settings.save(hand_off=hand_off)
        self.button_hands.config(text=self._hands_title())
        self._rebuild_mode(self.geometry_name, source, cached[1] if cached else None,
                           cached[2] if cached else None)
        what = {None: "обидві руки", "left": "лише права рука", "right": "лише ліва рука"}[hand_off]
        self.toasts.show(f"Руки: {what}." + (" Літери, що не влізли, — на шарі " + ("ліворуч" if hand_off == "left" else "праворуч")
                                             + " (та сама клавіша з утриманою клавішею шару)." if hand_off else ""))
        return True

    def set_geometry(self, name: str, layout: Layout | None = None) -> bool:
        """Перемикає режим (геометрію): нова розкладка (типова для геометрії
        або передана), ваги з її moves-файлу, свіжий оптимізатор і engine,
        перебудована сітка. False — якщо оптимізація ще йде."""
        if self.processor.is_running:
            return False
        if name == self.geometry_name and layout is None:
            return True
        self._mode_layouts[self._mode_key()] = (self.layout, self.current_file, self.geometry.get("altgr"))
        altgr = None
        if layout is not None:
            current_file = None
        elif self._mode_key(name) in self._mode_layouts:
            layout, current_file, altgr = self._mode_layouts[self._mode_key(name)]
        else:
            layout, current_file = self._session_start_layout(name, self.hand_off)
            altgr = self._file_altgr(current_file, layout)
        self._rebuild_mode(name, layout, current_file, altgr)
        return True

    def _rebuild_mode(self, name: str, layout: Layout, current_file, altgr) -> None:
        """Геометрія name (з урахуванням рук) + layout на дошці, свіжі ваги, engine, сітка."""
        if self.hand_off and getattr(layout, "layer_keys", None):   # клавіші шару — з розкладки (файлу)
            self._layer_keys[(name, self.hand_off)] = dict(layout.layer_keys)
        self._load_geometry(name)
        if altgr is not None and "altgr" in self.geometry:
            self.geometry["altgr"] = dict(altgr)
        self._set_current_file(current_file)  # файл — свого режиму
        self.layout = self._fit_layout(layout)
        self.keys_by_position = {key.position_id: key for key in self.layout.keys}
        for widget in self.board.winfo_children():
            widget.destroy()
        self.slots = []
        self.build_grid()
        self.populate_initial_keys()
        self._weights_gen += 1  # перерахунок ваг попереднього режиму вже не потрібен
        self._weights_busy = False
        self.processor = OptimizationProcessor(self.statistic, self.moves)
        self._build_engine()
        if self.on_layout_changed is not None:
            self.on_layout_changed = make_score_display(self.statistic, self.moves, engine=self.engine)
        self._build_knob_rows()
        self._notify_layout_changed()
        self._apply_mode_ui()
        self._fit_window(exact_height=True)

    def on_mode(self, name: str):
        """Пункт меню «Клавіатура ▾»: міняє геометрію і запам'ятовує вибір."""
        if name == self.geometry_name or not geometry_enabled(name):
            return
        if not self.set_geometry(name):
            self.status_var.set("Спершу зупини оптимізацію (Stop), потім перемикай клавіатуру.")
            return
        settings.save(mode=name)

    def _zmk_mode(self) -> bool:
        """Шари клавіатури й «На клаву» — лише для спліта і коли є ZMK-скрипти
        (у зібраному exe їх нема)."""
        # однією рукою (шари) прошивка CYR не підходить — поки без «На клаву»
        return self.geometry_name == ZMK_GEOMETRY and ZMK_SCRIPTS.is_dir() and not self.hand_off

    def _apply_mode_ui(self):
        """Що видно в режимі: на перемикачі — назва поточної клавіатури; ZMK-вкладки шарів
        і кнопки клавіатури — лише в режимі спліта."""
        self.button_mode.config(text=self._mode_title())
        if self._zmk_mode():
            if not self.tab_bar.winfo_manager():
                self.tab_bar.pack(fill="x", padx=px(20), pady=(px(8), 0), before=self.board_area)
        else:
            if self.current_tab != "Редактор":
                self.show_tab("Редактор")
            self.tab_bar.pack_forget()
        if NEW_LOOK:
            pass   # нові скіни: «↺ ЙЦУКЕН» / «↺ За замовчуванням» — у меню «Файли» → «Почати з…» (FEATURES.md §4)
        elif self._ycuken_mode():
            if not self.button_ycuken.winfo_manager():
                self.button_ycuken.pack(side="right")
                self.button_default.pack(side="right", padx=(0, px(4)))
        else:
            self.button_ycuken.pack_forget()
            self.button_default.pack_forget()
        self.button_panel.arrange(keyboard=self._zmk_mode(), export=self._export_mode())
        self._fit_window()

    def _ycuken_mode(self) -> bool:
        """«↺ ЙЦУКЕН» — лише там, де типова розкладка геометрії і є ЙЦУКЕН
        (звичайна клавіатура; на спліті default — не ЙЦУКЕН)."""
        return self.geometry_name in YCUKEN_GEOMETRIES and not self.hand_off

    def _board_is(self, layout) -> bool:
        # заповнювачі порожніх місць шару (однією рукою) — як порожньо
        char = lambda k: "" if personal.is_filler(k.char) else k.char   # noqa: E731
        target = {k.position_id: char(k) for k in layout.keys}
        return all(target.get(k.position_id) == char(k) for k in self.layout.keys)

    def _is_ycuken(self) -> bool:
        return self._board_is(build_layout(self.geometry))

    @staticmethod
    def _file_altgr(path, layout) -> dict | None:
        """AltGr-символи з файлу розкладки (None — файлу нема або в ньому їх нема)."""
        if not path:
            return None
        try:
            return altgr_from_data(OptimizationProcessor.layout_load(path), layout)
        except (OSError, ValueError, TypeError):
            return None

    def _set_altgr(self, mapping: dict | None) -> None:
        """AltGr-символи дошки -> mapping (на місці: віджети тримають той самий словник)."""
        altgr = self.geometry.get("altgr")
        if mapping is None or altgr is None:
            return
        altgr.clear()
        altgr.update(mapping)

    def _reset_board(self, layout, title: str, what: str, what_acc: str | None = None) -> None:
        """Дошка -> layout (з підтвердженням), далі Start оптимізує від неї."""
        if self.processor.is_running:
            self.status_var.set(f"Спершу зупини оптимізацію (Stop), потім став {what_acc or what}.")
            return
        if self._board_is(layout):
            self.toasts.show(f"На дошці вже {what}.")
            return
        # Так — зберегти і скинути; Ні — скинути без збереження; Скасувати — нічого
        answer = messagebox.askyesnocancel(
            title, f"Зараз на дошку стане {what}.\n\nЗберегти поточну розкладку перед цим?")
        if answer is None:
            return
        if answer and not self.on_save():
            return  # збереження скасоване чи не вдалося — нічого не скидаємо
        self.set_geometry(self.geometry_name, layout=layout)
        self.toasts.show(f"На дошці {what} — Start оптимізує від неї.")

    def on_ycuken(self):
        """Дошка -> ЙЦУКЕН (`default` позицій)."""
        self._reset_board(build_layout(self.geometry), "↺ ЙЦУКЕН", "ЙЦУКЕН")

    @staticmethod
    def _start_files_key(name: str, hand_off=None) -> str:
        """Ключ settings start_files: режим, а однією рукою — ще й рука (свої файли)."""
        return f"{name}:{hand_off}" if hand_off else name

    @staticmethod
    def _session_start_layout(name: str, hand_off=None):
        """Розкладка режиму на старті сесії -> (layout, файл або None).
        Останній файл, збережений «Зберегти»/«Зберегти як…» у цьому режимі
        (settings.json → start_files), якщо він є і підходить; інакше —
        вбудована за замовчуванням (сам її файл не чіпаємо)."""
        layout = start_layout(name)
        path = (settings.load().get("start_files") or {}).get(ModesMixin._start_files_key(name, hand_off))
        if not path:
            return layout, None
        if hand_off:   # файл однієї руки — з позиціями шарів: читає _fit_start_file
            return ModesMixin._fit_start_file(name, hand_off, path, layout)
        try:
            data = OptimizationProcessor.layout_load(path)
            if layout_data_problem(data, layout) is None:
                by_id = {d["position_id"]: d for d in data}
                for key in layout.keys:
                    if key.position_id in by_id:
                        key.char = by_id[key.position_id]["char"]
                        key.is_frozen = bool(by_id[key.position_id].get("is_frozen"))
                return layout, Path(path)
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return start_layout(name), None   # файл зник/зіпсований — вбудована

    @staticmethod
    def _fit_start_file(name: str, hand_off: str, path, fallback: Layout):
        """Збережений файл режиму однієї руки -> (layout на похідній геометрії, файл)."""
        hand = personal.HandProfile(disabled=hand_off)
        try:
            data = OptimizationProcessor.layout_load(path)
        except (OSError, ValueError):
            return fallback, None
        wanted = personal.layer_keys_from_data(data)     # клавіші шару, з якими файл збережено
        derived = personal.derive_geometry(geometry_config(name), hand, name,
                                           len(personal.movable_chars(fallback)), wanted)
        layout = personal.fit_chars(build_layout(derived), fallback)
        layout.layer_keys = dict(derived["layer_keys"])
        try:
            if layout_data_problem(data, layout) is None:
                by_id = {d["position_id"]: d for d in data}
                for key in layout.keys:
                    entry = by_id.get(key.position_id)
                    if entry is not None and not (not entry["char"] and personal.is_filler(key.char)):
                        key.char = entry["char"]
                        key.is_frozen = bool(entry.get("is_frozen"))
                return layout, Path(path)
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return fallback, None

    def on_default_layout(self):
        """Дошка -> розкладка за замовчуванням (з неї режим стартує)."""
        self._reset_board(start_layout(self.geometry_name), "↺ За замовчуванням",
                          "розкладка за замовчуванням", "розкладку за замовчуванням")

    def _export_mode(self) -> bool:
        """Експорт в ОС — для геометрій, де клавіші мають фізичні назви (`key`)."""
        # однією рукою — шари ще не експортуються в ОС
        return not self.hand_off and any(p.get("key") for p in self.geometry["positions"])
