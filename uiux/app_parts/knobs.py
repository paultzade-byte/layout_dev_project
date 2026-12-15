"""Панель «Детальніше»: 5 повзунків ваг, пресети, перерахунок ваг (core/knobs.py)."""

import copy
import threading
import tkinter as tk
from config import settings
from core import knobs
from core.metrics import layout_metrics
from core.scorer import MovementScoringEngine
from tkinter import messagebox, simpledialog
from types import SimpleNamespace
from uiux import tooltip
from uiux.app_parts.buttons import make_button
from uiux.app_parts.consts import KNOB_TIPS, NEW_LOOK
from uiux.app_parts.layout_data import make_score_display
from uiux.processors import OptimizationProcessor
from uiux.theme import ACCENT, ACCENT_TEXT, BG, BUTTON, FONT, PANEL, SLOT, TEXT, TEXT_DIM, px


class KnobsMixin:
    """Повзунки ваг, пресети (вбудовані й свої), перерахунок moves у фоні."""

    # ------------------------------------------------------------------
    # Повзунки впливу (core/knobs.py): «Детальніше ▸» під клавіатурою
    # ------------------------------------------------------------------
    def _knob_state(self, name=None) -> dict:
        """{"values": {id: положення}, "closeness": bool} режиму (з settings)."""
        name = name or self.geometry_name
        state = settings.load().get("knobs", {}).get(name) or {}
        return {"values": dict(state.get("values") or {}), "closeness": bool(state.get("closeness"))}

    def _save_knob_state(self, state) -> None:
        all_states = settings.load().get("knobs") or {}
        settings.save(knobs={**all_states, self.geometry_name: state})
        self._update_preset_button()

    # --- пресети: меню «Пресет: … ▾» біля «Детальніше» ---------------
    def _custom_presets(self) -> dict:
        """Свої пресети режиму {назва: стан} (settings.json → presets)."""
        return dict((settings.load().get("presets") or {}).get(self.geometry_name) or {})

    def _save_custom_presets(self, presets: dict) -> None:
        all_presets = settings.load().get("presets") or {}
        settings.save(presets={**all_presets, self.geometry_name: presets})

    def _current_preset(self):
        return knobs.matching_preset(self._knob_state(), self.geometry_name, self._custom_presets())

    def _update_preset_button(self):
        if hasattr(self, "button_preset"):
            self.button_preset.config(text=f"Пресет: {self._current_preset() or 'свій'} ▾")

    def show_preset_menu(self):
        menu = tk.Menu(self.root, tearoff=0, bg=BUTTON, fg=TEXT, activebackground=ACCENT,
                       activeforeground=ACCENT_TEXT, font=(FONT, 10), bd=0)
        current = self._current_preset()
        custom = self._custom_presets()

        def item(title, state):
            mark = "✓ " if title == current else "    "
            menu.add_command(label=mark + title, command=lambda: self.apply_preset(title, state))
        for p in knobs.presets_for(self.geometry_name):
            item(p.title, p.state())
        if custom:
            menu.add_separator()
            for name, state in custom.items():
                item(name, state)
        menu.add_separator()
        menu.add_command(label="    Зберегти пресет…", command=self.on_preset_save)
        if custom:
            delete_menu = tk.Menu(menu, tearoff=0, bg=BUTTON, fg=TEXT, activebackground=ACCENT,
                                  activeforeground=ACCENT_TEXT, font=(FONT, 10), bd=0)
            for name in custom:
                delete_menu.add_command(label=name, command=lambda n=name: self.on_preset_delete(n))
            menu.add_cascade(label="    Видалити пресет", menu=delete_menu)
        b = self.button_preset
        menu.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    def apply_preset(self, title: str, state: dict):
        if self.processor.is_running:
            self.status_var.set("Спершу зупини оптимізацію (Stop), потім міняй пресет.")
            return
        old = self._knob_state()
        new = {"values": dict(state.get("values") or {}), "closeness": bool(state.get("closeness"))}
        self._save_knob_state(new)
        self._build_knob_rows()
        if knobs.state_key(old, self.geometry_name) != knobs.state_key(new, self.geometry_name):
            self._rebuild_weights(f"пресет «{title}»")
        if new["closeness"] and self._ycuken_mode() and not self._is_ycuken():
            self.toasts.show("Щоб стартувати саме від ЙЦУКЕН — «↺ ЙЦУКЕН» вгорі справа.")

    def on_preset_save(self):
        name = simpledialog.askstring("Зберегти пресет", "Назва пресету:", parent=self.root)
        name = (name or "").strip()
        if not name:
            return
        if name in {p.title for p in knobs.PRESETS} or name == "свій":
            self.toasts.show(f"«{name}» — уже вбудований пресет, обери іншу назву.")
            return
        custom = self._custom_presets()
        if name in custom and not messagebox.askyesno("Зберегти пресет", f"Замінити пресет «{name}»?"):
            return
        custom[name] = self._knob_state()
        self._save_custom_presets(custom)
        self._update_preset_button()
        self.toasts.show(f"Пресет «{name}» збережено.")

    def on_preset_delete(self, name: str):
        custom = self._custom_presets()
        if custom.pop(name, None) is not None:
            self._save_custom_presets(custom)
            self._update_preset_button()
            self.toasts.show(f"Пресет «{name}» видалено (повзунки лишились як були).")

    def _effective_moves(self) -> dict:
        state = self._knob_state()
        return knobs.apply(self.base_moves, state["values"], self.geometry, state["closeness"])

    def _build_knob_panel(self):
        self.knobs_open = False
        self.knob_bar = tk.Frame(self.root, bg=BG)
        self.knob_bar.pack(fill="x", padx=px(20), pady=(0, px(6)), before=self.button_panel.button_frame)
        self.button_knobs = make_button(self.knob_bar, "Детальніше ▸", self.toggle_knobs, small=True)
        self.button_knobs.pack(side="left")
        # CPU і «Статистика»: у «Ностальгії» — тут; у нових скінах — у вікні «Налаштування»
        # (FEATURES.md §4, menus._settings_sections). Кнопки є завжди — стан і підказки спільні.
        self.button_cpu = make_button(self.knob_bar, "", self.show_cpu_menu, small=True)
        self._update_cpu_button()
        self.button_stats = make_button(self.knob_bar, "", self.show_stats_menu, small=True)
        self._update_stats_button()
        if not NEW_LOOK:
            self.button_cpu.pack(side="left", padx=(px(8), 0))
            self.button_stats.pack(side="left", padx=(px(8), 0))
        self.button_knobs_reset = make_button(self.knob_bar, "Скинути до рекомендованих",
                                              self.on_knobs_reset, small=True)
        self.knob_frame = tk.Frame(self.root, bg=PANEL)
        # пресети — всередині панелі повзунків: поки повзунків не видно, вони не потрібні
        preset_row = tk.Frame(self.knob_frame, bg=PANEL)
        preset_row.pack(fill="x", padx=px(12), pady=(px(8), px(2)))
        self.button_preset = make_button(preset_row, "Пресет: ▾", self.show_preset_menu, small=True)
        self.button_preset.pack(side="left")
        self.knob_grid = tk.Frame(self.knob_frame, bg=PANEL)
        self.knob_grid.pack(fill="x")
        self.knob_rows = {}
        self._build_knob_rows()

    def _build_knob_rows(self):
        """Рядки повзунків поточного режиму (близькість — лише «Звичайна»)."""
        if not hasattr(self, "knob_grid"):
            return
        for widget in self.knob_grid.winfo_children():
            widget.destroy()
        self.knob_rows = {}
        state = self._knob_state()
        self.closeness_var = tk.BooleanVar(value=state["closeness"])
        label_opts = dict(bg=PANEL, font=(FONT, 10, "bold"))
        for row, knob in enumerate(knobs.knobs_for(self.geometry_name)):
            # назва, під нею дрібно — цифра, на яку повзунок впливає
            cell = tk.Frame(self.knob_grid, bg=PANEL)
            cell.grid(row=row, column=0, sticky="w", padx=(px(12), px(10)), pady=(px(4), px(2)))
            if knob.id == "closeness":
                title = tk.Checkbutton(cell, text=knob.title, variable=self.closeness_var,
                                       command=self.on_closeness_toggle, fg=TEXT, selectcolor=SLOT,
                                       activebackground=PANEL, activeforeground=TEXT, bd=0,
                                       highlightthickness=0, takefocus=0, **label_opts)
            else:
                title = tk.Label(cell, text=knob.title, fg=TEXT, **label_opts)
            title.pack(anchor="w")
            tip = KNOB_TIPS.get(knob.id, "")
            tooltip.add(title, tip)
            metric = tk.Label(cell, fg=TEXT_DIM, anchor="w", bg=PANEL, font=(FONT, 9))
            metric.pack(anchor="w")
            tooltip.add(metric, "Як зараз у розкладці на дошці (за текстами корпусу).")
            left = tk.Label(self.knob_grid, text=knob.left, fg=TEXT_DIM, **label_opts)
            left.grid(row=row, column=1, sticky="e")
            scale = tk.Scale(self.knob_grid, from_=-knobs.LIMIT, to=knobs.LIMIT, resolution=0.05,
                             orient="horizontal", showvalue=0, length=px(220), sliderlength=px(18), width=px(12),
                             bg=PANEL, fg=TEXT, troughcolor=SLOT, activebackground=ACCENT,
                             highlightthickness=0, bd=0, takefocus=0)   # клавіатурою поки лише кнопки
            scale.set(state["values"].get(knob.id, 0.0))
            scale.grid(row=row, column=2, padx=px(6), sticky="ew")
            scale.bind("<ButtonRelease-1>", lambda _e, k=knob.id: self.on_knob_release(k))
            right = tk.Label(self.knob_grid, text=knob.right, fg=TEXT_DIM, **label_opts)
            # без підпису кроку («дуже мало»… «максимум»): на двосторонніх повзунках
            # він двозначний (до якого краю?) — положення й так видно
            right.grid(row=row, column=3, sticky="w", padx=(0, px(12)))
            for widget in (left, right):
                tooltip.add(widget, tip)
            tooltip.add(scale, lambda t=tip, k=knob.id: self._knob_scale_tip(t, k))
            self.knob_rows[knob.id] = SimpleNamespace(scale=scale, metric=metric)
        # повзунки забирають вільну ширину — праворуч не лишається порожнього місця
        self.knob_grid.grid_columnconfigure(2, weight=1)
        self._set_knobs_state("disabled" if self.processor.is_running else "normal")
        self._update_knob_metrics()
        self._update_preset_button()

    def _knob_scale_tip(self, tip: str, knob_id: str) -> str:
        text = tip + "\nТягни мишкою; штраф перерахується, коли відпустиш."
        if self.processor.is_running:
            return text + "\nЗараз недоступно: іде пошук — спершу Stop."
        if knob_id == "closeness" and not self.closeness_var.get():
            return text + "\nЗараз недоступно: спершу постав галочку ліворуч."
        return text

    def toggle_knobs(self):
        self.knobs_open = not self.knobs_open
        if self.knobs_open:
            self.knob_frame.pack(fill="x", padx=px(20), pady=(0, px(8)), before=self.button_panel.button_frame)
            self.button_knobs_reset.pack(side="right")
            self.button_knobs.config(text="Детальніше ▾")
            self._update_knob_metrics()
        else:
            self.knob_frame.pack_forget()
            self.button_knobs_reset.pack_forget()
            self.button_knobs.config(text="Детальніше ▸")
        # вікно росте/зменшується на висоту панелі, щоб клавіатуру не стискало
        self.root.update_idletasks()
        extra = self.knob_frame.winfo_reqheight() + 8
        height = self.root.winfo_height()
        if self.knobs_open:
            height = max(height, self.heigh) + extra
        else:
            height = max(self.heigh, height - extra)
        self._fit_window(height=height)

    def _set_knobs_state(self, state):
        for row in getattr(self, "knob_rows", {}).values():
            disabled = state == "disabled" or (row is self.knob_rows.get("closeness")
                                               and not self.closeness_var.get())
            row.scale.config(state="disabled" if disabled else "normal")

    def _knob_values(self) -> dict:
        return {k: round(float(r.scale.get()), 2) for k, r in self.knob_rows.items()}

    def on_knob_release(self, knob_id):
        if self.processor.is_running:
            return
        old = self._knob_state()
        values = self._knob_values()
        self._save_knob_state({"values": values, "closeness": old["closeness"]})
        if knobs.step(old["values"].get(knob_id, 0.0)) != knobs.step(values[knob_id]):
            knob = knobs.KNOBS_BY_ID[knob_id]
            self._rebuild_weights(knob.title)

    def on_closeness_toggle(self):
        if self.processor.is_running:
            self.closeness_var.set(not self.closeness_var.get())
            return
        on = self.closeness_var.get()
        self._save_knob_state({"values": self._knob_values(), "closeness": on})
        self._set_knobs_state("normal")
        self._rebuild_weights("Близькість до ЙЦУКЕН: " + ("увімкнено" if on else "вимкнено"))

    def on_knobs_reset(self):
        if self.processor.is_running:
            return
        old = self._knob_state()
        changed = old["closeness"] or any(knobs.step(v) for v in old["values"].values())
        self._save_knob_state({"values": {}, "closeness": False})
        self._build_knob_rows()
        if changed:
            self._rebuild_weights("Ваги — рекомендовані")

    def _rebuild_weights(self, what: str, head: str = "Ваги змінено"):
        """Нові ваги -> новий engine (prepare_statistics ~2 с) у фоні. Розкладка
        не змінюється — лише штраф; юзер сам тисне Start. Нічого не блокує."""
        self._weights_gen += 1
        gen, name = self._weights_gen, self.geometry_name
        moves = self._effective_moves()
        snapshot = [copy.copy(k) for k in self.layout.keys]
        self._weights_busy = True
        self.button_panel.button_start.config(state="disabled")
        self.status_var.set("Перераховую штраф за новими вагами…")

        result = {}

        def work():  # без tkinter: з фонового потоку його чіпати не можна
            engine = MovementScoringEngine(snapshot, moves)
            engine.prepare_statistics(self.statistic)
            result["engine"] = engine

        def poll():
            if "engine" not in result:
                self.root.after(100, poll)
                return
            done(result["engine"])

        def done(engine):
            if gen != self._weights_gen or name != self.geometry_name:
                return  # прийшли новіші ваги або інший режим (той сам скине _weights_busy)
            if self.processor.is_running:   # не підміняти processor під живим пошуком
                self.root.after(100, lambda: done(engine))
                return
            self._weights_busy = False
            self.moves, self.engine = moves, engine
            self.processor = OptimizationProcessor(self.statistic, moves)
            if self.on_layout_changed is not None:
                self.on_layout_changed = make_score_display(self.statistic, moves, engine=engine)
            self._set_editor_buttons()
            self._notify_layout_changed()
            self.toasts.show(f"{head} — {what}.\n"
                             f"Штраф поточної розкладки: {self._current_score():.2f}. "
                             "Натисни Start, щоб підлаштувати розкладку.")

        threading.Thread(target=work, daemon=True).start()
        self.root.after(100, poll)

    def _update_knob_metrics(self):
        """Цифри біля повзунків (лише коли панель відкрита — метрики не безкоштовні)."""
        if not getattr(self, "knobs_open", False) or not self.knob_rows:
            return
        m = layout_metrics(self.layout.keys, self.statistic)
        text = {
            "home_row": f"зараз {m['home_row']:.0f}% натискань",
            "vertical": f"зараз {m['sfb']:.1f}% пар літер одним пальцем",
            "pinky": f"зараз лівий {m['pinky_left']:.1f}% · правий {m['pinky_right']:.1f}%",
            "alternation": f"зараз чергування {m['alternation']:.0f}% · перекати {m['rolls']:.0f}%",
        }
        if "closeness" in self.knob_rows:
            c = knobs.closeness_metrics(self.layout.keys, self.geometry, self.statistic)
            text["closeness"] = f"на своїх місцях {c['in_place']} з {c['of']} ({c['share']:.0f}% тексту)"
        for knob_id, row in self.knob_rows.items():
            row.metric.config(text=text.get(knob_id, ""))
