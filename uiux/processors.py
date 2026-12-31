import json

from core.personal import is_filler
import threading
from typing import Callable, Optional
from core.mutator import LayoutOptimizerSA
from core.models import Layout
from pathlib import Path
from config.main_config import MUTATOR_CONFIG as config
from config import settings

class OptimizationProcessor:
    """Driver for the optimization life cycle in the individual thread."""
    def __init__(self, statistic: dict, moves_config: dict):
        self.statistic = statistic
        self.moves_config = moves_config
        self.stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.is_running = False
        self.optimizer = None
        self.cpu_percent = settings.cpu_percent()

    def set_cpu_percent(self, percent: int) -> None:
        """Діє одразу, і на пошук, що вже йде."""
        self.cpu_percent = percent
        if self.optimizer is not None:
            self.optimizer.throttle.share = percent / 100

    def start(
        self,
        initial_layout: Layout,
        on_progress: Callable[[Layout, int, float], None],
        on_done: Callable[[Layout], None],
        n_iterations: int = 200000,
        on_error: Optional[Callable[[Exception], None]] = None,
        starts: int = 1,
    ):
        """starts > 1 — ті самі n_iterations на кілька стартів, результат — найкращий.
        on_error(error) — з потоку воркера, якщо пошук упав (напр. рухомих
        літер менше двох); is_running тоді вже скинуто, on_done не викликається."""
        if self.is_running:
            return  # already running/ignore the state

        self.stop_event.clear()
        self.is_running = True

        def worker():
            try:
                if self.optimizer is None:
                    self.optimizer = LayoutOptimizerSA(
                        initial_layout=initial_layout,
                        statistics=self.statistic,
                        moves_config=self.moves_config,
                        config=config,
                        stop_event=self.stop_event,
                        cpu_share=self.cpu_percent / 100,
                    )
                else:
                    # Resuming an existing optimizer: don't silently ignore
                    # initial_layout. The user may have frozen/unfrozen keys
                    # while paused (self.layout in the UI) -- pull that into
                    # the still-running optimizer's actual state so it's
                    # respected on the next run_optimization() call.
                    # print(initial_layout.keys, "-> in worker before sync")
                    self.optimizer.sync_full_state(initial_layout)
                    self.optimizer.tabu.clear()  # очистка кеша при рестарті
                    self.optimizer.tabu.append(self.optimizer._signature(initial_layout))
                result = self.optimizer.run_multistart(
                    self.optimizer.current_layout, n_iterations, starts, ui_callback=on_progress)
            except Exception as error:
                # спершу on_error, потім is_running=False: хто опитує
                # is_running, вже бачить помилку
                if on_error is not None:
                    on_error(error)
                self.is_running = False
                if on_error is None:
                    raise
                return
            self.is_running = False
            on_done(result)

        self._thread = threading.Thread(target=worker, daemon=True)
        self._thread.start()

    # «Зберегти» / «Зберегти як…»: розкладка у форматі, який читають і
    # scripts/ (multistart --from, layout_report, uiux.render)
    @staticmethod
    def layout_save(layout: Layout, path, altgr: dict | None = None,
                    layer_keys: dict | None = None, extra: dict | None = None) -> Path:
        """altgr — {літера: AltGr-символ} (звичайна клавіатура, мітку можна перетягувати):
        пишеться полем "altgr" у записі клавіші з цією літерою. layer_keys — {шар: id службової
        клавіші} (однією рукою): поле "layer_key" у її записі. extra — {id клавіші:
        {поле: значення}} (бік AltGr, core/altgr.py). altgr = {} (усі символи прибрано) — порожнє поле
        в першій літері, щоб файл не читався як старий. Старі версії поля ігнорують."""
        holders = {pid: layer for layer, pid in (layer_keys or {}).items()}
        data = []
        for key in layout.keys:
            # заповнювач порожнього місця на шарі (core/personal.py) — у файл не пишеться
            char = "" if is_filler(key.char) else key.char
            entry = {"position_id": key.position_id, "char": char, "is_frozen": key.is_frozen}
            if key.layer:
                entry["layer"] = key.layer
            if altgr and altgr.get(key.char):
                entry["altgr"] = altgr[key.char]
            if key.position_id in holders:
                entry["layer_key"] = holders[key.position_id]
            entry.update((extra or {}).get(key.position_id, {}))
            data.append(entry)
        if altgr is not None and not any("altgr" in entry for entry in data):
            letter = next((entry for entry in data if len(entry["char"]) == 1), None)
            if letter is not None:
                letter["altgr"] = ""
        path = Path(path)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return path

    # «Відкрити…»
    @staticmethod
    def layout_load(path) -> list[dict]:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)


    def stop(self):
        self.stop_event.set()

    def reset(self):
        """Discard in-progress optimizer state. Next start() begins fresh
        from whatever initial_layout is passed in, instead of resuming.
        Use this when loading a genuinely different layout/geometry, not for
        an ordinary pause/resume (that should go through sync_frozen_state).
        """
        self.optimizer = None

    def is_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()
