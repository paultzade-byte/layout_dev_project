"""Дошка: сітка слотів, клавіші, drag&drop, AltGr-позначки, заморожування (ПКМ)."""

import math
import tkinter as tk
from core.layout_factory import build_key_from_position
from uiux import finger_marks, layer_view, render, tooltip
from core import personal
from uiux.app_parts import keys as keys_mod
from uiux.app_parts.keys import KeyLabel, Slot, _extra_char, layer_mark, layout_key, style_key
from uiux.theme import DROP_BLOCKED, DROP_OK, DROP_TEXT, FONT, SLOT, TEXT_DIM, px, ui_scale


class BoardMixin:
    """Дошка з клавішами: побудова, перетягування літер і AltGr-символів, заморожування."""

    def redraw_keys(self):
        """Перемальовує клавіші на дошці згідно з поточним self.layout після оптимізації."""
        for pos, slot in zip(self.geometry["positions"], self.slots):
            key = self.keys_by_position[pos["id"]]
            widget = slot.current_key
            if widget is None:
                continue
            widget.key = key
            widget.is_frozen = key.is_frozen
            style_key(widget)

    def build_grid(self):
        """Побудова сітки слотів на основі геометрії"""
        base_x, base_y = px(layer_view.BASE_X), px(layer_view.BASE_Y)  # та сама сітка, що й у вкладках шарів
        gap = round(render.GAP * self.board_scale)  # Відстань між кнопками (дошка однієї руки буває зменшена)
        # відпущена клавіша прилипає до найближчого слота в межах усієї його
        # клітинки (з проміжками), а не лише tolerance_x від центру
        self.tolerance = max(self.tolerance, math.hypot(self.key_width + gap, self.key_height + gap) / 2)

        cells = render.key_cells(self.geometry, self.geometry_name, self.board_scale, self.layer_per_row)
        keys_mod.set_font_fit(self.board_scale / ui_scale())   # зменшена дошка — дрібніші написи
        # ширина вікна під дошку й кнопки — _fit_window()
        for pos, x, y, width in cells:
            x, y = base_x + x, base_y + y
            height = render.cell_height(pos, self.geometry, self.board_scale)   # ISO Enter — на два ряди
            slot = Slot(pos, x, y, width, height)
            slot.notch = render.cell_notch(pos, self.geometry, self.board_scale)

            # Малюємо заглушку (контур слота) для візуалізації; «Г» (ISO Enter) — колоною, без вирізу
            left = slot.notch[0] if slot.notch else 0
            tk.Frame(self.board, bg=SLOT, width=width - left, height=height).place(x=x + left, y=y)
            self.slots.append(slot)
        # однією рукою: над кожним шаром — що він і яку клавішу тримати (інакше шар — як друга рука)
        for text, cx, top in render.layer_captions(self.geometry, self.geometry_name, self.board_scale,
                                                     self.layer_per_row):
            tk.Label(self.board, text=text, bg=self.board.cget("bg"), fg=TEXT_DIM,
                     font=(FONT, 9, "bold")).place(x=base_x + cx, y=base_y + top - px(3), anchor="s")

    def populate_initial_keys(self):
        """Автоматична прив'язка літер до гріда
        Прив'язує кожен tkinter-віджет до реального доменного Key."""
        homing_ids = {p["id"] for p in self.geometry["positions"] if p.get("homing")}
        # однією рукою: {id службової клавіші: шар, який вона тримає} — спільний для всіх клавіш
        layer_holds = {pid: layer for layer, pid in (self.geometry.get("layer_keys") or {}).items()}
        holder_ids = {p["id"] for p in self.geometry["positions"] if personal.can_hold_layer(p)}
        mod_ids = {p["id"] for p in self.geometry["positions"] if p.get("role") == "mod"}
        marks = finger_marks.marks(self.geometry)      # сила пальців кольором — спільне для всіх клавіш
        for pos, slot in zip(self.geometry["positions"], self.slots):
            key = self.keys_by_position[pos["id"]]
            #char = pos.get("default", "")
            widget = KeyLabel(self.board, slot.width, slot.height, slot.notch)
            widget.place(x=slot.x, y=slot.y, width=slot.width, height=slot.height)

            # Внутрішній стан кнопки
            widget.labels = render.MOD_LABELS.get(self.geometry_name, {})
            widget.altgr = self.geometry.get("altgr", {})
            widget.altgr_fixed = {int(pid): ch for pid, ch in self.geometry.get("altgr_positions", {}).items()}
            widget.homing_ids = homing_ids
            widget.mod_ids = mod_ids
            widget.marks = marks
            widget.layer_holds = layer_holds
            widget.can_hold = pos["id"] in holder_ids
            widget.key = key
            widget.is_frozen = key.is_frozen
            style_key(widget)
            widget.current_slot = slot
            slot.current_key = widget
            # довша пауза, ніж у кнопок: дошку часто просто розглядають
            tooltip.add(widget, lambda w=widget: self._key_tip(w), delay=1500)

            # Бінди подій / Binds
            widget.bind("<Button-3>", self.toggle_freeze)
            # мітка AltGr — фігура на полотні клавіші: наведення на неї підсвічує, затиснути й
            # тягнути — несеться сам символ на іншу літеру; в решті клавіші — звичайне перетягування
            widget.bind("<Motion>", lambda e: self._altgr_hover(e.widget, e.x, e.y), add="+")
            widget.bind("<Leave>", lambda e: self._altgr_hover(e.widget, -1, -1), add="+")
            widget.bind("<Button-1>", self._key_press)
            widget.bind("<B1-Motion>", self._key_motion)
            widget.bind("<ButtonRelease-1>", self._key_release)
        # «Г» (ISO Enter) — прямокутний віджет із порожнім вирізом, що заходить під сусіда (BKSL):
        # під усі клавіші, але над контурами слотів
        first = self.slots[0].current_key if self.slots else None
        for slot in self.slots:
            if slot.notch and slot.current_key is not first:
                tk.Misc.lower(slot.current_key, first)

    # ------------------------------------------------------------------
    # AltGr-мітка: перетягування символу (ґ, ї, ') на іншу літеру
    # ------------------------------------------------------------------
    def _altgr_draggable(self, widget) -> bool:
        """Мітку можна тягнути: AltGr прив'язаний до літери (не до позиції, як ґ на Corne),
        клавіша не заморожена, пошук не йде."""
        return (not self.processor.is_running and not widget.is_frozen
                and bool(widget.altgr.get(widget.key.char)))

    @staticmethod
    def _altgr_hit(widget, x: float, y: float) -> bool:
        """Точка (x, y) полотна клавіші — на AltGr-символі в куті (з запасом, щоб влучити)."""
        if not widget.shown(widget.altgr_id):
            return False
        box = widget.bbox(widget.altgr_id)
        if not box:
            return False
        pad = px(4)
        return box[0] - pad <= x <= box[2] + pad and box[1] - pad <= y <= box[3] + pad

    def _altgr_under_pointer(self, widget) -> bool:
        try:
            x, y = widget.winfo_pointerxy()
            return self._altgr_hit(widget, x - widget.winfo_rootx(), y - widget.winfo_rooty())
        except tk.TclError:
            return False

    def _altgr_tip(self, widget) -> str:
        extra = _extra_char(widget, widget.key)
        return (f"AltGr+«{widget.key.char}» = «{extra}».\nТягни цей символ на іншу літеру — "
                "AltGr переїде туди (якщо там уже є свій — поміняються)."
                + ("\nКлацни — змінити або прибрати." if self._altgr_editable(widget) else ""))

    def _altgr_hover(self, widget, x: float, y: float) -> None:
        """Підсвітка мітки під курсором (прямокутник під символом) і курсор «тягнути»."""
        if self._altgr_drag is not None:
            return
        add = self._altgr_addable(widget, x, y)      # порожній кут: «+» (app_parts/altgr.py)
        on = add or self._altgr_draggable(widget) and self._altgr_hit(widget, x, y)
        if on == getattr(widget, "altgr_hot", False):
            return
        widget.altgr_hot = on
        if on:
            if add:
                widget.itemconfig(widget.altgr_id, text="+", state="normal")
            box = widget.bbox(widget.altgr_id)
            pad = px(2)
            widget.coords(widget.altgr_bg_id, box[0] - pad, box[1], box[2] + pad, box[3])
            widget.itemconfig(widget.altgr_bg_id, fill=DROP_OK, state="normal")
            widget.itemconfig(widget.altgr_id, fill=DROP_TEXT)
            widget.config(cursor="hand2" if add else "fleur")
        else:
            widget.itemconfig(widget.altgr_bg_id, state="hidden")
            widget.config(cursor="hand2")
            style_key(widget)

    # ------------------------------------------------------------------
    # Мітка «шар N» (однією рукою): яка службова клавіша тримає шар
    # ------------------------------------------------------------------
    def _layer_draggable(self, widget) -> bool:
        return (not self.processor.is_running and bool(self.hand_off)
                and widget.key.position_id in getattr(widget, "layer_holds", {}))

    def _layer_target(self, source, x_root, y_root):
        """(клавіша під курсором або None, чи може вона тримати шар)."""
        target, _ = self._altgr_target(source, x_root, y_root)
        return target, target is not None and getattr(target, "can_hold", False)

    def _layer_press(self, event):
        widget = event.widget
        layer = widget.layer_holds[widget.key.position_id]
        ghost = tk.Label(self.board, text=layer_mark(layer), font=(FONT, 12, "bold"),
                         bg=DROP_OK, fg=DROP_TEXT, bd=0, padx=px(4), pady=0)
        self._layer_drag = {"source": widget, "layer": layer, "ghost": ghost, "target": None}
        self._layer_motion(event)

    def _layer_motion(self, event):
        drag = self._layer_drag
        ghost = drag["ghost"]
        ghost.place(x=event.x_root - self.board.winfo_rootx(), y=event.y_root - self.board.winfo_rooty(),
                    anchor="center")
        ghost.lift()
        target, ok = self._layer_target(drag["source"], event.x_root, event.y_root)
        if target is not drag["target"]:
            if drag["target"] is not None and drag["target"].winfo_exists():
                style_key(drag["target"])
            if target is not None:
                style_key(target, DROP_OK if ok else DROP_BLOCKED)
            drag["target"] = target
        ghost.config(bg=DROP_BLOCKED if target is not None and not ok else DROP_OK)

    def _layer_release(self, event):
        drag, self._layer_drag = self._layer_drag, None
        drag["ghost"].destroy()
        target, ok = self._layer_target(drag["source"], event.x_root, event.y_root)
        for slot in self.slots:
            if slot.current_key is not None:
                style_key(slot.current_key)
        if ok:
            # дошку буде перебудовано (інший палець тримає шар — інші місця на шарі)
            self.root.after_idle(lambda: self.set_layer_key(drag["layer"], target.key.position_id))
        elif target is not None:
            self.toasts.show("Шар тримає службова клавіша (пробіл, великий палець, Caps, Tab, Shift…), "
                             "не літера.")

    def _key_press(self, event):
        widget = event.widget
        self._altgr_note_press(event)
        if self._layer_draggable(widget):
            return self._layer_press(event)
        if not (self._altgr_draggable(widget) and self._altgr_hit(widget, event.x, event.y)):
            return self.on_drag_start(event)
        # тінь символу — окремий віджет поверх дошки (сусід клавіш, не їхній нащадок)
        ghost = tk.Label(self.board, text=widget.altgr[widget.key.char], font=(FONT, 14, "bold"),
                         bg=DROP_OK, fg=DROP_TEXT, bd=0, padx=px(4), pady=0)
        self._altgr_drag = {"source": widget, "ghost": ghost, "target": None}
        # символ «піднято» з клавіші; захоплення миші лишається на самій клавіші
        widget.itemconfig(widget.altgr_id, state="hidden")
        widget.itemconfig(widget.altgr_bg_id, state="hidden")
        widget.altgr_hot = False
        self._altgr_motion(event)

    def _key_motion(self, event):
        if self._layer_drag is not None:
            return self._layer_motion(event)
        if self._altgr_drag is None:
            return self.on_drag_motion(event)
        self._altgr_motion(event)

    def _key_release(self, event):
        click = self._altgr_click(event)      # клік по AltGr / куті клавіші (app_parts/altgr.py)
        if self._layer_drag is not None:
            self._layer_release(event)
        elif self._altgr_drag is None:
            self.on_drag_release(event)
        else:
            self._altgr_release(event)
        if click:
            click()

    def _altgr_target(self, source, x_root, y_root):
        """(клавіша під курсором або None, чи можна туди покласти)."""
        x = x_root - self.board.winfo_rootx()
        y = y_root - self.board.winfo_rooty()
        slot = min(self.slots, key=lambda s: math.hypot(x - s.center_x, y - s.center_y), default=None)
        if slot is None or math.hypot(x - slot.center_x, y - slot.center_y) >= self.tolerance:
            return None, False
        target = slot.current_key
        if target is None or target is source:
            return None, False
        char = target.key.char
        letter = len(char) == 1 and bool(char.strip()) and char not in target.labels
        above = bool(self.hand_off and target.key.layer)     # AltGr разом з клавішею шару не натиснути
        return target, letter and not above and not target.is_frozen

    def _altgr_motion(self, event):
        drag = self._altgr_drag
        ghost = drag["ghost"]
        ghost.place(x=event.x_root - self.board.winfo_rootx(), y=event.y_root - self.board.winfo_rooty(),
                    anchor="center")
        ghost.lift()
        target, ok = self._altgr_target(drag["source"], event.x_root, event.y_root)
        if target is not drag["target"]:
            if drag["target"] is not None and drag["target"].winfo_exists():
                style_key(drag["target"])
            if target is not None:
                style_key(target, DROP_OK if ok else DROP_BLOCKED)
            drag["target"] = target
        ghost.config(bg=DROP_BLOCKED if target is not None and not ok else DROP_OK)

    def _altgr_release(self, event):
        drag, self._altgr_drag = self._altgr_drag, None
        drag["ghost"].destroy()
        source = drag["source"]
        target, ok = self._altgr_target(source, event.x_root, event.y_root)
        if ok:
            self._altgr_move(source.key.char, target.key.char)
        for slot in self.slots:
            if slot.current_key is not None:
                style_key(slot.current_key)

    def _altgr_move(self, src: str, dst: str) -> None:
        """AltGr-символ літери src -> на літеру dst; свій символ dst (якщо був) — на src."""
        altgr = self.geometry["altgr"]
        symbol = altgr.pop(src)
        other = altgr.pop(dst, None)
        altgr[dst] = symbol
        if other:
            altgr[src] = other
        swap = f", «{other}» — на «{src}»" if other else ""
        self._notify_layout_changed()
        self.toasts.show(f"AltGr: «{symbol}» тепер на «{dst}»{swap}.")

    def on_drag_start(self, event):
        widget = event.widget
        if widget.is_frozen or self.processor.is_running: return
        # позиція рахується від точки старту в екранних координатах:
        # winfo_x() оновлюється лише на idle і при швидкому русі відстає
        widget.start_root = (event.x_root, event.y_root)
        widget.start_pos = (widget.current_slot.x, widget.current_slot.y)
        widget.drag_pos = widget.start_pos
        widget.lift()

    def on_drag_motion(self, event):
        widget = event.widget
        if widget.is_frozen or self.processor.is_running: return

        # 1. Рухаємо перетягувану кнопку
        new_x = widget.start_pos[0] + event.x_root - widget.start_root[0]
        new_y = widget.start_pos[1] + event.y_root - widget.start_root[1]
        widget.place(x=new_x, y=new_y)
        widget.drag_pos = (new_x, new_y)

        # 2. Розраховуємо центр
        current_center_x = new_x + self.key_width / 2
        current_center_y = new_y + self.key_height / 2

        closest_slot = None
        min_distance = float('inf')

        # 3. Шукаємо найближчий слот
        for slot in self.slots:
            dist = math.hypot(current_center_x - slot.center_x, current_center_y - slot.center_y)
            if dist < min_distance:
                min_distance = dist
                closest_slot = slot

        # 4. Визначаємо цільову кнопку
        target_key = None
        if closest_slot and min_distance < self.tolerance:
            target_key = closest_slot.current_key
            # Якщо ціль — це слот, з якого ми щойно підняли кнопку, ігноруємо
            if target_key == widget:
                target_key = None

        # 5. Візуальний фідбек для цільової кнопки
        if self.hovered_key != target_key:
            # Спочатку "змиваємо" колір з попередньої підсвіченої кнопки (якщо вона була)
            if self.hovered_key and self.hovered_key.winfo_exists():
                style_key(self.hovered_key)

            # Ціль закрита перетягуваною клавішею, тож фідбек — на ній самій:
            # рамка (біла — можна, червона — ціль заморожена) і колір зони
            # пальця, куди вона потрапить
            if target_key and not target_key.is_frozen:
                style_key(target_key, DROP_OK)
                style_key(widget, DROP_OK, slot=closest_slot)
            elif target_key:
                style_key(target_key, DROP_BLOCKED)
                style_key(widget, DROP_BLOCKED)
            else:
                style_key(widget)

            # Запам'ятовуємо поточну ціль
            self.hovered_key = target_key

    def on_drag_release(self, event):
        # state_hasher(self.layout, "app.on_drag_release." + a)

        widget = event.widget
        # don't allow drag release if frozen or running
        if widget.is_frozen or self.processor.is_running: return

        # Скидаємо підсвічування цільової кнопки
        if self.hovered_key and self.hovered_key.winfo_exists():
            style_key(self.hovered_key)
            self.hovered_key = None  # Очищаємо пам'ять

        drop_x, drop_y = getattr(widget, "drag_pos", (widget.current_slot.x, widget.current_slot.y))
        drop_center_x = drop_x + self.key_width / 2
        drop_center_y = drop_y + self.key_height / 2

        closest_slot = None
        min_distance = float('inf')

        for slot in self.slots:
            dist = math.hypot(
                drop_center_x - slot.center_x,
                drop_center_y - slot.center_y
            )
            if dist < min_distance:
                min_distance = dist
                closest_slot = slot

        # Логіка заміни
        if closest_slot and min_distance < self.tolerance:
            target_key = closest_slot.current_key

            if target_key and target_key.is_frozen:
                self.snap_to_slot(widget, widget.current_slot)
                style_key(widget)
                return

            original_slot = widget.current_slot


            if target_key:
                self.snap_to_slot(target_key, original_slot)

            else:
                original_slot.current_key = None

            self.snap_to_slot(widget, closest_slot)

        else:
            self.snap_to_slot(widget, widget.current_slot)

        self._sync_layout_from_ui()

        # state_hasher(self.layout, "app.on_drag_release." + a)

    def _sync_layout_from_ui(self):
        updated_keys = []
        for slot in self.slots:
            if slot.current_key is None:
                continue
            widget = slot.current_key
            if widget is not None:
                widget.key.position_id = slot.id
                self._resync_key_geometry(widget.key)
                updated_keys.append(widget.key)

        # гарантуємо, що ключі відсортовані за position_id
        sorted_keys = sorted(updated_keys, key=lambda k: k.position_id)
        self.layout.keys = sorted_keys
        self.keys_by_position = {key.position_id: key for key in self.layout.keys}
        # палець клавіші міг змінитись разом зі слотом -> колір зони
        for slot in self.slots:
            if slot.current_key is not None:
                style_key(slot.current_key)
        self._notify_layout_changed()

    def _resync_key_geometry(self, key):
        """Оновлює геометричні поля key під його поточний position_id,
        зберігаючи char/is_frozen (доменний, а не геометричний стан)."""
        fresh = build_key_from_position(self.positions_by_id[key.position_id])
        key.x = fresh.x
        key.y = fresh.y
        key.row = fresh.row
        key.home_row = fresh.home_row
        key.col = fresh.col
        key.home_col = fresh.home_col
        key.hand = fresh.hand
        key.finger = fresh.finger
        key.base_cost = fresh.base_cost
        key.covers = fresh.covers
        key.layer = fresh.layer

    def snap_to_slot(self, widget, slot):
        """Жорстка прив'язка віджета до координат слота"""
        widget.place(x=slot.x, y=slot.y, width=slot.width)
        layout_key(widget, slot.width, widget.size[1])   # ширина слота могла змінитись
        widget.current_slot = slot
        slot.current_key = widget

    def _fixed_ids(self) -> set:
        """Позиції, заморожені самою програмою (core/layout_factory): службові (role mod — Shift, пробіл,
        Tab…); порожні (без літери) — за k.char. Їх не розморожують ні ПКМ, ні «Кинути локер» — інакше пошук пересуне Shift на літеру."""
        return {p["id"] for p in self.geometry["positions"] if p.get("role") == "mod"}

    def _user_frozen(self) -> list:
        """Клавіші, заморожені користувачем (ПКМ / з файлу), без службових."""
        fixed = self._fixed_ids()
        return [k for k in self.layout.keys if k.is_frozen and k.position_id not in fixed and k.char]

    def toggle_freeze(self, event):
        # early exit
        if self.processor.is_running:
            return
        widget = event.widget
        if widget.key.position_id in self._fixed_ids() or not widget.key.char:
            return                       # службова чи порожня — завжди на місці
        widget.is_frozen = not widget.is_frozen
        widget.key.is_frozen = widget.is_frozen
        style_key(widget)
        self._notify_layout_changed()

    def on_unfreeze_all(self):
        """«Кинути локер»: зняти заморозку з усіх клавіш дошки."""
        if self.processor.is_running:
            self.status_var.set("Спершу зупини оптимізацію (Stop), потім знімай заморозку.")
            return
        frozen = self._user_frozen()
        if not frozen:
            self.toasts.show("Заморожених клавіш нема.")
            return
        for key in frozen:
            key.is_frozen = False
        for slot in self.slots:
            widget = slot.current_key
            if widget is not None and widget.is_frozen and not widget.key.is_frozen:
                widget.is_frozen = False
                style_key(widget)
        self._notify_layout_changed()
        self.toasts.show(f"Розморожено клавіш: {len(frozen)}.")

    def _sync_unfreeze_button(self):
        """«Кинути локер» — лише коли є заморожені клавіші (FEATURES.md §4: менше кнопок у верхньому ряду).
        Повертається на своє місце: одразу лівіше від ⓘ / ⚙ / «Файли», до ↺-кнопок. -> чи змінилась видимість."""
        button = getattr(self, "button_unfreeze", None)
        if button is None or not hasattr(self, "layout"):
            return False
        want = bool(self._user_frozen())
        if want == bool(button.winfo_manager()):
            return False
        if want:
            right = [w for w in (self.button_about, self.button_settings, self.button_files)
                     if w is not None and w.winfo_manager()]
            button.pack(side="right", padx=(px(6), 0), after=right[-1])
        else:
            button.pack_forget()
        return True

    def _notify_layout_changed(self):
        """Рядок стану: штраф у «Редакторі», незаписані зміни — на вкладках шарів."""
        if self._sync_unfreeze_button() and getattr(self, "_size", None):
            self._fit_window()     # ряд кнопок став ширшим / вужчим — вікно за ним
        tab = getattr(self, "current_tab", "Редактор")
        if tab != "Редактор":
            pending = self.layer_view.pending()
            here, total = len(pending.get(tab, [])), sum(len(v) for v in pending.values())
            text = f"Шар {tab}" + (f" · не записано: {here}" if here else "")
            if total > here:
                text += f" · усього не записано: {total} ({', '.join(pending)})"
            self.status_var.set(text)
        elif self.on_layout_changed:
            self.status_var.set(self.on_layout_changed(self.layout))
        if tab == "Редактор":
            self._update_knob_metrics()
            if getattr(self, "heat_shown", None):
                self._show_heat(self.heat_shown)   # розкладка змінилась — перерахувати
            self._sync_comparison()
