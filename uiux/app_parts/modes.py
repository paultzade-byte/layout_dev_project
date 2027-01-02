"""Режими (геометрії) і «Руки»: перемикання, стартові файли режиму, ЙЦУКЕН / за замовчуванням."""

import copy
import tkinter as tk
from config import settings
from config.main_config import CONFIG_DIR, GEOMETRY_TITLES, geometry_config, load_moves, start_layout
from core import altgr, features, personal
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
        profile = self._personal()
        self.geometry = self._hand_geometry(name, profile.hand)
        if self.hand_off:
            self._layer_keys[self._mode_key()] = dict(self.geometry["layer_keys"])
        if "altgr" in self.geometry:
            # своя копія: мітку AltGr можна перетягнути на іншу літеру (_altgr_drop),
            # спільний GEOMETRIES не чіпаємо
            self.geometry["altgr"] = dict(self.geometry["altgr"])
        self.positions_by_id = {p["id"]: p for p in self.geometry["positions"]}  # для ресинку при свопах
        self.base_moves = moves if moves is not None else load_moves(name)  # ваги з файлу
        if self.hand_off or not profile.hand.fingers_default:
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

    def _hand_geometry(self, name: str, hand) -> dict:
        """Геометрія режиму name під профіль руки hand: обома руками — з вибраним боком AltGr; однією
        або з нетиповими силами пальців — похідна (personal.derive_geometry)."""
        geometry = dict(geometry_config(name))
        if not self.hand_off:
            geometry = altgr.with_side(geometry, self._altgr_side_for(name))
        if self.hand_off or not hand.fingers_default:
            # лише її половина + шари (та сама клавіша з утриманим шаром);
            # клавіші шару — перетягнуті / з файлу (_layer_keys), решта типові
            geometry = personal.derive_geometry(geometry, hand, name, max(self._n_chars(name), self._board_chars),
                                                self._layer_keys.get(self._mode_key(name)))
        return geometry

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
        return personal.Personal(hand=personal.HandProfile(disabled=self.hand_off, fingers=self._finger_specs()))

    # ------------------------------------------------------------------
    # «Пальці»: сила кожного пальця (людини, не розкладки — settings "finger_strength")
    # ------------------------------------------------------------------
    @staticmethod
    def _saved_strengths() -> dict:
        if not features.enabled("finger_strength"):   # фічафлаг: збережені сили не діють
            return {}
        data = settings.load().get("finger_strength")
        return personal.strengths_to_dict(personal.strengths_from_dict(data))

    @staticmethod
    def _finger_specs() -> dict:
        return personal.strengths_from_dict(ModesMixin._saved_strengths())

    def show_fingers(self):
        from uiux.fingers_window import FingersWindow
        return FingersWindow.show(self.root, self._saved_strengths(), self.set_finger_strengths,
                                  hand_off=self.hand_off)

    def set_finger_strengths(self, strengths: dict) -> bool:
        """Нові сили пальців ({"left.ring": 5, ...}, лише нетипові): зберегти й перебудувати геометрію
        і ваги (вимкнений палець — його клавіші беруть сусіди). False — іде пошук / прапорець вимкнено."""
        if not features.enabled("finger_strength"):
            return False
        if self.processor.is_running:
            self.status_var.set("Спершу зупини оптимізацію (Stop), потім міняй силу пальців.")
            return False
        clean = personal.strengths_to_dict(personal.strengths_from_dict(strengths))
        for hand in personal.HANDS:
            if all(clean.get(f"{hand}.{f}") == 0 for f in personal.FINGERS):
                self.status_var.set("Усю руку вимикає «Руки ▾»; тут лишіть хоча б один палець.")
                return False
        if clean == self._saved_strengths():
            return True
        settings.save(finger_strength=clean)
        source = personal.strip_fillers(copy.deepcopy(self.layout))
        self._rebuild_mode(self.geometry_name, source, self.current_file, self.geometry.get("altgr"))
        return True

    _board_chars = 0     # скільки символів має вмістити геометрія (_rebuild_mode): з доданими на шар AltGr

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
            # ті самі позиції, але палець / ціна клавіші могли змінитись («Пальці»: вимкнений палець,
            # сила) — беремо їх з геометрії, літери лишаються
            fresh = {k.position_id: k for k in build_layout(self.geometry).keys}
            for key in layout.keys:
                f = fresh[key.position_id]
                key.finger, key.hand, key.home_col = f.finger, f.hand, f.home_col
                key.base_cost, key.covers = f.base_cost, f.covers
            layout.layer_keys = dict(self.geometry.get("layer_keys") or {})
            return layout
        if self.hand_off and self._finger_specs():
            # спершу — на шари зі звичайними пальцями: куди лягають літери, не має залежати від сил
            # (інакше сама зміна сили робила б дошку «незбереженою»); потім — на поточні
            plain = self._hand_geometry(self.geometry_name, personal.HandProfile(disabled=self.hand_off))
            if {p["id"] for p in plain["positions"]} != {k.position_id for k in layout.keys}:
                source = personal.fit_chars(build_layout(plain), layout, self.statistic.get("unigrams"), plain)
                if {k.position_id for k in source.keys} == ids:
                    return self._fit_layout(source)
                layout = personal.strip_fillers(source)
        fitted = personal.fit_chars(build_layout(self.geometry), layout, self.statistic.get("unigrams"),
                                    self.geometry)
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
        return popup_below(menu, self.button_hands)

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
        # нова розкладка: та, що була для цієї руки в сесії; інакше — з чого режим стартує (свій файл /
        # вбудована однієї руки); нема ні того, ні того — поточна, перенесена на шари
        cached = self._mode_layouts.get(self._mode_key(hand_off=hand_off))
        if cached:
            source = cached[0]
        else:
            source = self._session_start_layout(self.geometry_name, hand_off)[0]
            if not self.hand_off and not getattr(source, "layer_keys", None):   # старту однієї руки нема
                source = personal.strip_fillers(copy.deepcopy(self.layout))
                source.layer_keys = {}
        self.hand_off = hand_off
        settings.save(hand_off=hand_off)
        self.button_hands.config(text=self._hands_title())
        fingers = getattr(self.root.winfo_toplevel(), "_fingers_window", None)
        if fingers is not None and fingers.exists():    # відкрите «Пальці»: вимкнена рука — нулі
            fingers.set_hand_off(hand_off)
        self._rebuild_mode(self.geometry_name, source, cached[1] if cached else None,
                           cached[2] if cached else None)
        what = {None: "обидві руки", "left": "лише права рука", "right": "лише ліва рука"}[hand_off]
        self.toasts.show(f"Руки: {what}." + (" Літери, що не влізли, — на шарі " + ("ліворуч" if hand_off == "left" else "праворуч")
                                             + " (та сама клавіша з утриманою клавішею шару)." if hand_off else ""))
        return True

    def set_geometry(self, name: str, layout: Layout | None = None, altgr: dict | None = None) -> bool:
        """Перемикає режим (геометрію): нова розкладка (типова для геометрії
        або передана, altgr — її AltGr-символи), ваги з її moves-файлу, свіжий оптимізатор і engine,
        перебудована сітка. False — якщо оптимізація ще йде."""
        if self.processor.is_running:
            return False
        if name == self.geometry_name and layout is None:
            return True
        self._mode_layouts[self._mode_key()] = (self.layout, self.current_file, self.geometry.get("altgr"))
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
        self._board_chars = sum(len(k.char) == 1 and not personal.is_filler(k.char) for k in layout.keys)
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
        self.button_compare.config(state="disabled" if self.hand_off else "normal")   # осі — про дві руки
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

    def _default_altgr(self) -> dict:
        """Типові AltGr-символи режиму: з geometry.json; однією рукою, коли AltGr тримає шар, — жодних
        (ї ґ ' — літери шару AltGr, personal.altgr_layer_pins)."""
        if self.geometry.get("altgr_layer") is not None:
            return {}
        return dict(geometry_config(self.geometry_name).get("altgr") or {})

    def _set_altgr(self, mapping: dict | None) -> None:
        """AltGr-символи дошки -> mapping (на місці: віджети тримають той самий словник). Однією
        рукою, коли AltGr тримає шар, AltGr-символів нема."""
        altgr = self.geometry.get("altgr")
        if mapping is None or altgr is None or self.geometry.get("altgr_layer") is not None:
            return
        altgr.clear()
        altgr.update(mapping)

    def _reset_board(self, layout, title: str, what: str, what_acc: str | None = None,
                     altgr: dict | None = None, note: str = "") -> bool:
        """Дошка -> layout, далі Start оптимізує від неї; питає про збереження, лише коли є що втратити.
        True — layout на дошці. altgr — її AltGr-символи (None —
        типові режиму); note — що ще сказати в плашці."""
        if self.processor.is_running:
            self.status_var.set(f"Спершу зупини оптимізацію (Stop), потім став {what_acc or what}.")
            return False
        if self._board_is(layout):
            self.toasts.show(f"На дошці вже {what}.")
            return True
        if not self._is_ready_board() and self._unsaved_changes():
            # Так — зберегти і скинути; Ні — скинути без збереження; Скасувати — нічого
            answer = messagebox.askyesnocancel(
                title, f"Зараз на дошку стане {what}.\n\nЗберегти поточну розкладку перед цим?")
            if answer is None:
                return False
            if answer and not self.on_save():
                return False  # збереження скасоване чи не вдалося — нічого не скидаємо
        if not self.set_geometry(self.geometry_name, layout=layout, altgr=altgr):
            return False
        self.toasts.show(f"На дошці {what} — Start оптимізує від неї." + (f"\n{note}" if note else ""))
        return True

    def on_ycuken(self) -> bool:
        """Дошка -> ЙЦУКЕН (`default` позицій)."""
        return self._reset_board(build_layout(self.geometry), "↺ ЙЦУКЕН", "ЙЦУКЕН")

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
        if hand_off:   # файл однієї руки — з позиціями шарів: читає _fit_start_file
            if path:
                layout, used = ModesMixin._fit_start_file(name, hand_off, path, layout)
                if used is not None:
                    return layout, used
            return ModesMixin.default_layout(name, hand_off), None
        if not path:
            return layout, None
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
        """Збережений файл режиму однієї руки -> (layout, файл): на похідній геометрії з поточними
        силами пальців або зі звичайними; збережено з іншими вимкненими пальцями — як у файлі
        (personal.layout_from_data), на дошку переносить _fit_layout."""
        try:
            data = OptimizationProcessor.layout_load(path)
        except (OSError, ValueError):
            return fallback, None
        specs = ModesMixin._finger_specs()
        for fingers in ([specs, {}] if specs else [{}]):
            layout = ModesMixin._start_file_on(name, personal.HandProfile(hand_off, fingers), data, fallback)
            if layout is not None:
                return layout, Path(path)
        base = geometry_config(name)
        for chars in (personal.movable_chars(fallback), ModesMixin._one_hand_chars(name, hand_off, fallback)):
            layout = personal.layout_from_data(data, base, chars)
            if layout is not None:
                return layout, Path(path)
        return fallback, None

    @staticmethod
    def _one_hand_chars(name: str, hand_off: str, fallback: Layout) -> list[str]:
        """Літери режиму однієї руки: стартові + ті, що з AltGr переїхали на його шар (ї ґ ')."""
        derived = personal.derive_geometry(geometry_config(name), personal.HandProfile(disabled=hand_off), name,
                                           len(personal.movable_chars(fallback)))
        chars = personal.movable_chars(fallback)
        return chars + [c for c in personal.altgr_layer_pins(derived) if c not in chars]

    @staticmethod
    def _start_file_on(name: str, hand, data, fallback: Layout) -> Layout | None:
        """Файл однієї руки на геометрії під hand; None — позиції чи літери не збігаються."""
        wanted = personal.layer_keys_from_data(data)     # клавіші шару, з якими файл збережено
        derived = personal.derive_geometry(geometry_config(name), hand, name,
                                           len(personal.movable_chars(fallback)), wanted)
        layout = personal.fit_chars(build_layout(derived), fallback, geometry=derived)
        layout.layer_keys = dict(derived["layer_keys"])
        try:
            if layout_data_problem(data, layout) is None:
                by_id = {d["position_id"]: d for d in data}
                for key in layout.keys:
                    entry = by_id.get(key.position_id)
                    if entry is not None and not (not entry["char"] and personal.is_filler(key.char)):
                        key.char = entry["char"]
                        key.is_frozen = bool(entry.get("is_frozen"))
                return personal.fill_empty(layout)
        except (ValueError, KeyError, TypeError):
            pass
        return None

    @staticmethod
    def default_layout(name: str, hand_off=None) -> Layout:
        """Вбудована розкладка за замовчуванням: обома руками — start_layout; однією рукою —
        файл one_hand_start геометрії для руки, що друкує (нема — start_layout, розкладена
        на шари вже на дошці, _fit_layout)."""
        fallback = start_layout(name)
        typing = {"left": "right", "right": "left"}.get(hand_off)
        file_name = (geometry_config(name).get("one_hand_start") or {}).get(typing) if typing else None
        if not file_name:
            return fallback
        layout, used = ModesMixin._fit_start_file(name, hand_off, CONFIG_DIR / file_name, fallback)
        return layout if used is not None else fallback

    def on_default_layout(self) -> bool:
        """Дошка -> розкладка за замовчуванням (з неї режим стартує)."""
        return self._reset_board(self.default_layout(self.geometry_name, self.hand_off), "↺ За замовчуванням",
                          "розкладка за замовчуванням", "розкладку за замовчуванням")

    def _export_mode(self) -> bool:
        """Експорт в ОС — для геометрій, де клавіші мають фізичні назви (`key`).
        З шарами (однією рукою) — файли Kanata / keyd (core/export_layers.py)."""
        return any(p.get("key") for p in self.geometry["positions"])
