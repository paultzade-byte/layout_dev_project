"""Клавіатура Corne (ZMK Studio по USB): вкладки шарів, «На клаву» / «З клави», запис шарів."""

import sys
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox
from uiux import layer_view
from uiux.app_parts.consts import SCORE_SCALE, ZMK_SCRIPTS
from uiux.theme import ACCENT, ACCENT_TEXT, BUTTON, BUTTON_HOVER, FONT, INK, TEXT, px


class ZmkMixin:
    """Вкладки шарів Corne і запис / читання клавіатури (scripts/zmk, у фоні)."""

    # ------------------------------------------------------------------
    # Tabs: editor / read-only keyboard layers
    # ------------------------------------------------------------------
    def _style_tabs(self):
        pending = self.layer_view.pending()
        for name, b in self.tabs.items():
            on = name == self.current_tab
            color = layer_view.LAYER_COLORS.get(name, ACCENT)
            b.config(bg=color if on else BUTTON, fg=INK if on else TEXT,
                     activebackground=color if on else BUTTON_HOVER,
                     text=name + (" •" if name in pending else ""))
        b = getattr(self, "button_layers", None)
        if b is not None:   # нові скіни: «Шари ▾» показує вибраний шар і його колір
            on = self.current_tab != "Редактор"
            color = layer_view.LAYER_COLORS.get(self.current_tab, ACCENT)
            title = (self.current_tab + (" •" if self.current_tab in pending else "")) if on else \
                "Шари" + (" •" if pending else "")
            b.config(text=title + " ▾", bg=color if on else BUTTON, fg=INK if on else TEXT,
                     activebackground=color if on else BUTTON_HOVER)

    def show_layers_menu(self):
        """«Шари ▾» (нові скіни): 11 шарів клавіатури; ✓ — відкритий, • — є незаписані зміни."""
        pending = self.layer_view.pending()
        menu = tk.Menu(self.root, tearoff=0, bg=BUTTON, fg=TEXT, activebackground=ACCENT,
                       activeforeground=ACCENT_TEXT, font=(FONT, 10), bd=0)
        for name in layer_view.lh.ORDER:
            mark = "✓ " if name == self.current_tab else "    "
            menu.add_command(label=mark + name + ("  •" if name in pending else ""),
                             command=lambda n=name: self.show_tab(n))
        b = self.button_layers
        menu.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())
        return menu

    def _sync_layer_tools(self):
        """Нові скіни: «⟳ з клави» і «↺ скинути шар» — лише на вкладці шару (FEATURES.md §4)."""
        if getattr(self, "button_layers", None) is None:
            return
        tools = (self.button_refresh_layers, self.button_reset_layer)
        if self.current_tab == "Редактор":
            for b in tools:
                b.pack_forget()
        elif not self.button_refresh_layers.winfo_manager():
            self.button_refresh_layers.pack(side="right")
            self.button_reset_layer.pack(side="right", padx=(0, px(4)))

    def _layers_changed(self):
        if hasattr(self, "button_panel"):
            self._style_tabs()
            self._notify_layout_changed()

    def _set_editor_buttons(self):
        """Start/Reheat/Rec — лише для розкладки в «Редакторі»."""
        if self.processor.is_running:
            return
        state = "normal" if self.current_tab == "Редактор" else "disabled"
        run_state = "disabled" if self._weights_busy else state
        for b in (self.button_panel.button_start, self.button_panel.button_reheat):
            b.config(state=run_state)
        self._set_file_buttons(state)
        self.button_reset_layer.config(state="normal" if self.layer_view.editable(self.current_tab)
                                       and self.current_tab != "Редактор" else "disabled")

    def on_layer_reset(self):
        if self.current_tab != "Редактор" and self.layer_view.pending().get(self.current_tab):
            self.layer_view.reset_layer(self.current_tab)

    def _confirm_discard(self):
        pending = self.layer_view.pending()
        if not pending:
            return True
        n = sum(len(v) for v in pending.values())
        return messagebox.askyesno("Незаписані зміни",
                                   f"Відкинути незаписані зміни ({n} клавіш у {', '.join(pending)})?")

    def show_tab(self, name):
        if name == "Редактор":
            self.layer_view.pack_forget()
            # над «Детальніше ▸» (knob_bar), а не просто над кнопками —
            # інакше після зміни вкладки панель повзунків стрибала вгору
            self.board_area.pack(fill="both", expand=True, padx=px(20), pady=px(10),
                                 before=self.knob_bar)
        else:
            self.board_area.pack_forget()
            self.layer_view.pack(fill="both", expand=True, padx=px(20), pady=px(10),
                                 before=self.knob_bar)
            self.layer_view.show(name)
        previous, self.current_tab = self.current_tab, name
        self._style_tabs()
        self._sync_layer_tools()
        self._set_editor_buttons()
        self._notify_layout_changed()
        if (previous == "Редактор") != (name == "Редактор"):
            self._fit_window(exact_height=True)  # дошка і шари — різної висоти

    def _set_layers_dump(self, dump, source):
        self.layer_view.set_dump(dump, source)
        if self.current_tab != "Редактор":
            self.layer_view.show(self.current_tab)
        self._fit_window()  # інше джерело / шари — підпис може стати довшим

    def on_layers_refresh(self):
        if not self._confirm_discard():
            return
        ks = self._keyboard_sync()

        def done(dump):
            self._set_keyboard_buttons("normal")
            self._notify_layout_changed()
            self._set_layers_dump(dump, f"клавіатура, {self._now()}")
        self._keyboard_task("Читаю клавіатуру...", ks.read_dump, done)

    @staticmethod
    def _now():
        from datetime import datetime
        return datetime.now().strftime("%H:%M")

    # ------------------------------------------------------------------
    # Keyboard: write the layout to the CYR layer / read it back
    # ------------------------------------------------------------------
    def _set_keyboard_buttons(self, state):
        self.button_panel.button_kb_write.config(state=state)
        self.button_panel.button_kb_read.config(state=state)
        self.button_refresh_layers.config(state=state)

    def _layout_items(self):
        return [{"position_id": k.position_id, "char": k.char, "is_frozen": k.is_frozen}
                for k in self.layout.keys]

    def _current_score(self):
        self.engine.update_layout(self.layout.keys)
        return self.engine.score().total_penalty / SCORE_SCALE

    def _keyboard_task(self, status, work, done):
        """work() — у фоновому потоці (порт, inkscape), done(result) — в UI-потоці."""
        if self.processor.is_running:
            return
        self._set_keyboard_buttons("disabled")
        self.status_var.set(status)

        def run():
            try:
                result = work()
            except Exception as e:  # noqa: BLE001 — показати автору будь-яку помилку
                self._from_worker(lambda e=e: self._keyboard_failed(e))
                return
            self._from_worker(lambda: done(result))
        threading.Thread(target=run, daemon=True).start()

    def _keyboard_failed(self, error):
        self._set_keyboard_buttons("normal")
        self._notify_layout_changed()
        messagebox.showerror("Клавіатура", f"{type(error).__name__}: {error}")

    @staticmethod
    def _remember_keyboard(items):
        """Що зараз у шарі CYR на Corne — для перекладача тренажера (trainer.CharTranslator)."""
        from core import trainer
        try:
            trainer.save_corne_keyboard(items)
        except (OSError, KeyError, TypeError, ValueError):
            pass                        # лише підказка тренажеру: не завадити записові

    @staticmethod
    def _keyboard_sync():
        if str(ZMK_SCRIPTS) not in sys.path:
            sys.path.insert(0, str(ZMK_SCRIPTS))
        import keyboard_sync
        return keyboard_sync

    def on_keyboard_write(self):
        if self.current_tab != "Редактор":
            return self.on_layers_write()
        items = self._layout_items()
        score = self._current_score()
        ks = self._keyboard_sync()
        self._keyboard_task("Читаю клавіатуру...", lambda: ks.prepare(items),
                            lambda plan: self._confirm_keyboard_write(ks, plan, items, score))

    def _confirm_keyboard_write(self, ks, plan, items, score):
        if not plan.changes:
            self._set_keyboard_buttons("normal")
            self._notify_layout_changed()
            self.toasts.show("Клавіатура вже збігається з розкладкою на екрані.")
            return
        question = (f"Записати {len(plan.changes)} клавіш у шар CYR ({plan.port})?\n\n"
                    f"{plan.diff_text}\n\nШтраф розкладки: {score:.2f}")
        if not messagebox.askyesno("На клаву", question):
            self._set_keyboard_buttons("normal")
            self._notify_layout_changed()
            return
        self._keyboard_task("Записую на клавіатуру...", lambda: ks.apply(plan, items, score),
                            lambda out: self._keyboard_written(plan, out))

    def _keyboard_written(self, plan, out):
        self._set_keyboard_buttons("normal")
        cyr = next(l for l in plan.target["layers"] if l["name"] == "CYR")["bindings"]
        self.layer_view.sync_layer("CYR", cyr)  # незаписані зміни інших шарів лишаються
        self._remember_keyboard(self._keyboard_sync().cfl.extract(plan.target))
        self._notify_layout_changed()
        root = Path(__file__).resolve().parents[2]   # uiux/app_parts/ -> корінь репо
        rel = lambda p: str(p.relative_to(root)) if root in p.parents else str(p)  # noqa: E731
        lines = [f"Записано {len(plan.changes)} клавіш у CYR.", "",
                 f"відкат: {rel(out['before'])}", f"розкладка: {rel(out['layout'])}"]
        lines += [f"{k}: {rel(out[k])}" for k in ("png", "svg", "html") if k in out]
        self.status_var.set(self.status_var.get() + f"   · на клаві з {plan.stamp[-4:-2]}:{plan.stamp[-2:]}")
        self.toasts.show("\n".join(lines), ms=12000)

    def on_layers_write(self):
        if not self.layer_view.pending():
            self.toasts.show("Незаписаних змін у шарах немає.")
            return
        ks = self._keyboard_sync()
        working, base = self.layer_view.dump, self.layer_view.base
        self._keyboard_task("Читаю клавіатуру...", lambda: ks.prepare_layers(working, base),
                            lambda plan: self._confirm_layers_write(ks, plan))

    def _confirm_layers_write(self, ks, plan):
        self._set_keyboard_buttons("normal")
        self._notify_layout_changed()
        if not plan.count:
            self.toasts.show("Клавіатура вже має ці зміни.")
            return
        warn = ""
        if plan.conflicts:
            where = ", ".join(f"{n}[{p}]" for n, p in plan.conflicts)
            warn = (f"\n\nУВАГА: на клавіатурі ці клавіші вже не такі, як при читанні: {where}. "
                    "Запис їх перезапише.")
        question = (f"Записати {plan.count} клавіш у {', '.join(plan.changes)} ({plan.port})?\n\n"
                    f"{plan.diff_text}{warn}")
        if not messagebox.askyesno("На клаву", question):
            return
        self._keyboard_task("Записую на клавіатуру...", lambda: ks.apply_layers(plan),
                            lambda out: self._layers_written(plan, out))

    def _layers_written(self, plan, out):
        self._set_keyboard_buttons("normal")
        self._set_layers_dump(out["dump"], f"{out['written'].name} (щойно записано)")
        self._remember_keyboard(self._keyboard_sync().cfl.extract(out["dump"]))
        root = Path(__file__).resolve().parents[2]   # uiux/app_parts/ -> корінь репо
        rel = lambda p: str(p.relative_to(root)) if root in p.parents else str(p)  # noqa: E731
        self.toasts.show("\n".join([
            f"Записано {plan.count} клавіш у {', '.join(plan.changes)}.",
            f"відкат: {rel(out['before'])}", f"html: {rel(out['html'])}"]), ms=12000)

    def on_keyboard_read(self):
        if not self._confirm_discard():
            return
        ks = self._keyboard_sync()
        self._keyboard_task("Читаю клавіатуру...", ks.read_dump, self._keyboard_loaded)

    def _keyboard_loaded(self, dump):
        self._set_keyboard_buttons("normal")
        self._set_layers_dump(dump, f"клавіатура, {self._now()}")
        items = self._keyboard_sync().cfl.extract(dump)
        self._remember_keyboard(items)
        # тхамби/порожні кути на клавіатурі не мають літер — лишаємо, як на екрані
        frozen = {k.position_id: k.is_frozen for k in self.layout.keys}
        data = [{"position_id": d["position_id"], "char": d["char"],
                 "is_frozen": frozen.get(d["position_id"], False)}
                for d in items if d["char"]]
        incoming = {d["char"] for d in data}
        clash = [k.char for k in self.layout.keys
                 if k.char and k.char in incoming
                 and k.position_id not in {d["position_id"] for d in data}]
        if clash:
            messagebox.showerror("З клави", f"літери з клавіатури дублюють клавіші поза шаром: {clash}")
            self._notify_layout_changed()
            return
        self._apply_recorded_state(data)
