"""Start / Stop пошуку (OptimizationProcessor) і доставка результатів з воркера в Tk."""

import queue
import sys
from core import personal
from core.models import Layout
from core.mutator import MISSING_FINGER_STARTS
from uiux.app_parts.consts import SCORE_SCALE


class SearchMixin:
    """Пошук розкладки: потік воркера -> черга -> головний потік Tk."""

    # ------------------------------------------------------------------
    # Start / Stop
    # ------------------------------------------------------------------
    def toggle_optimization(self):
        if not self.processor.is_running and self._weights_busy:
            return  # ще рахуються нові ваги: done() підмінить processor
        if not self.processor.is_running:
            self.button_panel.button_start.config(text="Stop")
            self.button_panel.show_reheat(True)
            self._set_file_buttons("disabled")
            self._set_keyboard_buttons("disabled")
            self._set_knobs_state("disabled")
            self.status_var.set("Оптимізую...")
            self.processor.start(
                self.layout,
                on_progress=self._on_progress,
                on_done=self._on_done,
                on_error=self._on_failed,
                starts=MISSING_FINGER_STARTS if personal.has_missing_finger(self.geometry) else 1,
            )
        else:
            # кнопки і score оновить _update_layout, коли воркер віддасть результат
            self.processor.stop()
            self.status_var.set("Зупиняю...")

    def _from_worker(self, fn, kind: str = "call"):
        """Потокобезпечно: fn() виконається в UI-потоці. kind="progress" — з кількох
        поспіль виконається лише останній."""
        self._worker_calls.put((kind, fn))

    def _pump_worker_calls(self):
        calls = []
        try:
            while True:
                calls.append(self._worker_calls.get_nowait())
        except queue.Empty:
            pass
        for i, (kind, fn) in enumerate(calls):
            if kind == "progress" and i + 1 < len(calls) and calls[i + 1][0] == "progress":
                continue
            try:
                fn()
            except Exception:  # noqa: BLE001 — один збій не має зупинити насос
                self.root.report_callback_exception(*sys.exc_info())
        self.root.after(50, self._pump_worker_calls)

    def _on_progress(self, layout, score, current_iteration):
        # з робочого потоку
        text = f"Оптимізую... ітерація {current_iteration}, штраф {score / SCORE_SCALE:.2f}"
        self._from_worker(lambda: self.status_var.set(text), kind="progress")

    def _update_layout(self, result_layout: Layout):
        self.layout = result_layout
        self.keys_by_position = {key.position_id: key for key in self.layout.keys}
        self.redraw_keys()
        self.button_panel.button_start.config(text="Start")
        self.button_panel.show_reheat(False)
        self._set_file_buttons("normal")
        self._set_keyboard_buttons("normal")
        self._set_knobs_state("normal")
        self._set_editor_buttons()
        self._notify_layout_changed()

    def _on_done(self, result_layout: Layout):
        self._from_worker(lambda: self._update_layout(result_layout))

    def _on_failed(self, error: Exception):
        self._from_worker(lambda: self._search_failed(error))

    def _search_failed(self, error: Exception):
        """Пошук упав у воркері: назад у стан простою + плашка з причиною."""
        self._update_layout(self.layout)
        movable = sum(1 for k in self.layout.keys
                      if not k.is_frozen and k.char and len(k.char) == 1)
        if movable < 2:
            text = ("Нічого оптимізувати: рухомих літер менше двох.\n"
                    "Розморозь хоча б дві клавіші (ПКМ).")
        else:
            text = f"Оптимізація зупинилась з помилкою: {error}"
        self.status_var.set(text.splitlines()[0])
        self.toasts.show(text, kind="error")
