"""Simulated annealing optimizer
with tabu search and ladder cooling(escalation mechanism)."""

import copy
import math
import random
import uuid
import json
import threading
import time

from pathlib import Path
from typing import Any, Callable, Dict, Optional, List
# keep this row for possible debugging process
# from log.loggers.state_hasher import StateHasher

import core.scorer as scoring
from core.models import Layout, Key, clone_layout
from core.throttle import Throttle
from config.main_config import MUTATOR_CONFIG as mutator_config


# Стартів на один пошук, коли палець вимкнено (run_multistart)
MISSING_FINGER_STARTS = 4


class LayoutOptimizerSA:
    """Simulated-annealing optimizer for a validated keyboard ``Layout``."""

    def __init__(
        self,
        initial_layout: Layout,
        statistics: Dict[str, Any],
        moves_config: Dict[str, Any],
        config: Optional[Dict[str, Any]] = None,
        stop_event: Optional[threading.Event] = None,
        cpu_share: float = 1.0,
    ):
        self.stop_event = stop_event
        # частка ядра для пошуку (GUI: меню «CPU»); 1.0 — без пауз (скрипти)
        self.throttle = Throttle(cpu_share, stop_event)
        self._unfrozen_cache = None  # (layout, [рухомі Key]) — див. _unfrozen
        self._groups_cache = None    # (рухомі Key, [групи за шаром]) — див. _groups
        self.moves_config = moves_config
        self.best_layout = copy.deepcopy(initial_layout)
        self.statistics = statistics
        self.config = config if config is not None else mutator_config

        # One long-lived scoring engine for the whole run: the expensive
        # corpus-parsing step (prepare_statistics) happens exactly once here,
        # not on every iteration. Кандидати оцінюються інкрементально
        # (engine.try_layout) відносно поточного стану (engine.load / accept).
        self.engine = scoring.MovementScoringEngine(self.best_layout.keys, moves_config)
        self.engine.prepare_statistics(statistics)

        self.best_score = self._load(self.best_layout)
        self.best_id = str(uuid.uuid4())[:8]
        # Температура калібрується за реальними delta (_calibrate): задаємо
        # імовірність прийняти медіанний погіршувальний swap на початку і після
        # reheat, а в кінці — дрібний (end_quantile) погіршувальний swap.
        self.accept_start = self.config.get("accept_start", 0.5)
        self.accept_end = self.config.get("accept_end", 0.001)
        self.accept_reheat = self.config.get("accept_reheat", 0.1)
        self.end_quantile = self.config.get("end_quantile", 0.1)
        self.calibration_samples = self.config.get("calibration_samples", 200)
        self.stall_window = self.config.get("stall_window", 300)
        self.restart_window = self.config.get("restart_window", 2000)
        self.tabu_size = self.config.get("tabu_size", 50)
        # фінальне дотюнювання (_polish): найкращий swap, поки покращує;
        # потім 3-цикли (polish_cycles), якщо swap уже нічого не дають
        self.polish = self.config.get("polish", True)
        self.polish_cycles = self.config.get("polish_cycles", True)
        # фіксована суміш мутацій [swap, 3-цикл, подвійний swap] замість
        # драбини (escalate після застою); None — драбина
        self.mutation_mix = self.config.get("mutation_mix")
        if self.mutation_mix is not None:
            if len(self.mutation_mix) != 3 or min(self.mutation_mix) < 0 or sum(self.mutation_mix) <= 0:
                raise ValueError("mutation_mix must be 3 non-negative weights [swap, cycle, double]")
        self.tabu_hits = 0
        if not 0 < self.accept_end < 1 or not 0 < self.accept_reheat <= self.accept_start < 1:
            raise ValueError("need 0 < accept_end < 1 and 0 < accept_reheat <= accept_start < 1")
        if not 0 <= self.end_quantile <= 0.5:
            raise ValueError("end_quantile must be within [0, 0.5]")
        if self.stall_window <= 0 or self.restart_window <= 0 or self.tabu_size < 0:
            raise ValueError("stall/restart windows must be positive and tabu_size cannot be negative")
        self.rng = random.Random(self.config.get("seed", 42))

        # поточний "робочий" стан SA (окремо від best — SA інколи стоїть
        # на гіршому за best стані, це механізм проти цугцвангу)
        self.current_layout = copy.deepcopy(initial_layout)
        self.current_score = self.best_score

        self.history = [{"iter": 0, "id": self.best_id, "score": self.best_score, "event": "seed"}]
        self.tabu = [self._signature(self.current_layout)]

        # для основного циклу оптимізації
        self.stall_counter = 0  # ітерацій без покращення best
        self.ladder_index = 0  # чим він більше, тим масштабніша мутація (0 = swap двох клавіш, 1 = потрійна перестановка, 2 = подвійний swap)
        # температури (відносна delta, див. run_optimization); None — ще не
        # калібровано, це робить перший run_optimization
        self.start_temp: Optional[float] = None
        self.end_temp: Optional[float] = None
        self.reheat_temp: Optional[float] = None
        self.temp: Optional[float] = None  # поточна; чим вища, тим легше прийняти гірший стан
        self.accepted_count = 0  # лічильник прийнятих станів
        self.improved_count = 0  # лічильник покращених станів
        # запит на reheat з UI-потоку; цикл забирає його на початку ітерації,
        # інакше локальна temp у run_optimization перетерла б зміну
        self._pending_reheat: Optional[float] = None

    # access to current layout keys
    @property
    def keys(self) -> List[Key]:
        return self.current_layout.keys

    # -----------------------------------------------------------
    # Sync UI-side edits (e.g. freeze toggles made while paused)
    # -----------------------------------------------------------

    def _load(self, layout: Layout) -> float:
        """Повна оцінка; layout стає базою для engine.try_layout."""
        return self.engine.load(layout.keys)

    def sync_full_state(self, reference_layout: Layout) -> None:
        """Тягне і char, і is_frozen з reference_layout (копії UI) у робочі
            копії оптимізатора, за position_id. Потрібно тому що drag/freeze на
            паузі міняють self.layout в App, а не внутрішні current_layout/
            best_layout оптимізатора."""
        self._unfrozen_cache = None
        state_by_position = {
            key.position_id: (key.char, key.is_frozen)
            for key in reference_layout.keys
        }
        for target in (self.current_layout, self.best_layout):
            for key in target.keys:
                if key.position_id in state_by_position:
                    char, frozen = state_by_position[key.position_id]
                    key.char = char
                    key.is_frozen = frozen
            # безумовно — стан гарантовано змінився; current — останнім,
            # бо він база для delta-оцінки
            self.best_score = self._load(self.best_layout)
            self.current_score = self._load(self.current_layout)
            self.tabu.clear()
            self.tabu.append(self._signature(self.current_layout))

    # -----------------------------------------------------------
    # Мутаційні оператори — усі працюють у форматі (list[Key])
    # -----------------------------------------------------------

    def _unfrozen(self, layout: Layout):
        """Return only characters the optimizer is allowed to relocate.

        Кешується для об'єкта layout: під час прогону freeze не змінюється
        (GUI блокує його, поки йде оптимізація), а мутації лише міняють
        місцями однолітерні char. Нова розкладка (deepcopy при старті /
        рестарті) — інший об'єкт, тож кеш перебудовується сам; правки з GUI
        приходять через sync_full_state, який кеш скидає."""
        cached = self._unfrozen_cache
        if cached is not None and cached[0] is layout:
            return cached[1]
        keys = [
            key
            for key in layout.keys
            if key.is_frozen == False and key.char and len(key.char) == 1
        ]
        self._unfrozen_cache = (layout, keys)
        self._groups_cache = None
        return keys

    def _groups(self, layout: Layout):
        """Рухомі клавіші, згруповані за шаром: літери переставляються лише в межах свого
        шару (однією рукою основний шар — найчастіші, personal.tier_by_frequency).
        Без шарів — одна група (той самий порядок, що _unfrozen: rng і старі прогони не міняються)."""
        keys = self._unfrozen(layout)
        cached = getattr(self, "_groups_cache", None)
        if cached is not None and cached[0] is keys:
            return cached[1]
        by_layer = {}
        for key in keys:
            by_layer.setdefault(key.layer, []).append(key)
        groups = [keys] if len(by_layer) < 2 else [g for _, g in sorted(by_layer.items())]
        self._groups_cache = (keys, groups)
        return groups

    def _sample(self, layout: Layout, n: int):
        """n різних рухомих клавіш з одного шару (група — пропорційно розміру)."""
        groups = self._groups(layout)
        if len(groups) == 1:
            self._require_mutable_keys(groups[0], n)
            return self.rng.sample(groups[0], n)
        fit = [g for g in groups if len(g) >= n]
        self._require_mutable_keys(max(groups, key=len), n)
        group = self.rng.choices(fit, weights=[len(g) for g in fit])[0] if len(fit) > 1 else fit[0]
        return self.rng.sample(group, n)

    @staticmethod
    def _require_mutable_keys(keys, required):
        if len(keys) < required:
            raise ValueError(
                f"mutation requires {required} mutable keys; found {len(keys)}"
            )

    # Мутації змінюють layout на місці й повертають undo — список
    # (key, старий char) для _undo, щоб не клонувати розкладку щоітерації.

    def _mutate_single_swap(self, layout: Layout):
        k1, k2 = self._sample(layout, 2)
        undo = [(k1, k1.char), (k2, k2.char)]
        k1.char, k2.char = k2.char, k1.char
        return undo

    def _mutate_segment_shift(self, layout: Layout):
        """3-циклічний зсув: недосяжний одним swap."""
        k1, k2, k3 = self._sample(layout, 3)
        undo = [(k1, k1.char), (k2, k2.char), (k3, k3.char)]
        k1.char, k2.char, k3.char = k3.char, k1.char, k2.char
        return undo

    def _mutate_double_swap(self, layout: Layout):
        """Два незалежні swap за один хід (4 позиції рухаються разом)."""
        k1, k2, k3, k4 = self._sample(layout, 4)
        undo = [(k1, k1.char), (k2, k2.char), (k3, k3.char), (k4, k4.char)]
        k1.char, k2.char = k2.char, k1.char
        k3.char, k4.char = k4.char, k3.char
        return undo

    @staticmethod
    def _undo(undo) -> None:
        for key, char in undo:
            key.char = char

    MUTATION_LADDER_NAMES = ["single_swap", "segment_shift", "double_swap"]

    def _apply_mutation(self, layout: Layout, ladder_index: int):
        fn = [self._mutate_single_swap, self._mutate_segment_shift, self._mutate_double_swap]
        mutable_count = max(len(g) for g in self._groups(layout))
        max_ladder_index = 2 if mutable_count >= 4 else 1 if mutable_count >= 3 else 0
        fn = fn[min(ladder_index, max_ladder_index)]
        return fn(layout)

    def _signature(self, layout: Layout):
        """Компактний підпис стану для tabu-списку (порядок char по позиціях)."""
        return tuple(k.char for k in layout.keys)

    def _calibrate(self, layout: Layout) -> None:
        """Температури з реального масштабу delta: розподіл відносного
        погіршення від випадкових swap навколо layout. T = d / ln(1/p) дає
        імовірність p прийняти погіршення d. Старт і reheat — за медіаною,
        кінець — за дрібним погіршенням (end_quantile), щоб наприкінці
        прогону SA фактично дотюнював жадібно."""
        base = self._load(layout)
        worse = []
        for _ in range(self.calibration_samples):
            undo = self._mutate_single_swap(layout)
            delta = self.engine.try_layout(layout.keys) - base
            self._undo(undo)
            if delta > 0:
                worse.append(delta / max(abs(base), 1.0))
        worse.sort()
        median = worse[len(worse) // 2] if worse else 1e-3
        small = worse[int(len(worse) * self.end_quantile)] if worse else 1e-4
        self.start_temp = median / math.log(1 / self.accept_start)
        self.end_temp = min(small / math.log(1 / self.accept_end), self.start_temp)
        self.reheat_temp = median / math.log(1 / self.accept_reheat)
        self.temp = self.start_temp
        self.history.append({
            "iter": 0, "id": None, "score": base,
            "event": f"calibrate: median worse {median:.4f}, small {small:.4f} -> temp {self.start_temp:.5f}..{self.end_temp:.6f}"
        })

    # button reheat
    def reheat(self, factor: float | None = None):
        """Up the tempeature without loosing best_layout, tabu, history.
            This is not full restart but only out from the stall-plato.
            factor — множник до reheat_temp (за замовчуванням 1).
            Safe to call from another thread: the request is applied by
            run_optimization at the start of its next iteration."""
        self._pending_reheat = factor if factor is not None else 1.0

    # -----------------------------------------------------------
    # Основний цикл
    # -----------------------------------------------------------

    def run_optimization(
        self,
        layout: Layout,
        iterations: int = 10000,
        ui_callback: Optional[Callable[..., None]] = None,
    ) -> Layout:
        # аргументи — до будь-якої зміни стану: після ValueError best
        # попереднього прогону має лишитися (QA 2026-11-26)
        if iterations < 1:
            raise ValueError("iterations must be at least 1")
        current = copy.deepcopy(layout)
        self._require_mutable_keys(max(self._groups(current), key=len), 2)

        self.current_layout = current
        self.best_layout = copy.deepcopy(layout)
        # delta і порівняння з best мають рахуватися від переданого layout,
        # а не від score, що залишився з __init__ / попереднього запуску
        self.current_score = self.best_score = self._load(self.current_layout)

        # state_hasher(self.current_layout, f"run_optimization.{a} Score from mutator._score(): {self.current_score}")

        # перший запуск калібрує і стартує з start_temp; продовження після
        # Stop/Start тягне температуру далі до end_temp за новий прогін
        if self.temp is None:
            self._calibrate(self.current_layout)
        elif self.temp < self.reheat_temp:
            # попередній прогін (майже) дохолов — новий почнеться з reheat,
            # а не жадібно біля end_temp
            self.temp = self.reheat_temp
        temp = self.temp
        cooling = (self.end_temp / temp) ** (1 / iterations) if temp > self.end_temp else 1.0
        stall_counter = self.stall_counter
        ladder_index = self.ladder_index
        accepted_count = self.accepted_count
        improved_count = self.improved_count

        self.throttle.reset()
        for i in range(1, iterations + 1):

            self.throttle.tick()
            if self.stop_event is not None and self.stop_event.is_set():
                break

            factor, self._pending_reheat = self._pending_reheat, None
            if factor is not None:
                temp = min(self.reheat_temp * factor, self.start_temp)
                stall_counter = 0
                self.history.append({
                    "iter": i, "id": None, "score": self.current_score,
                    "event": f"manual reheat -> temp={temp:.5f}"
                })

            # кандидат — current_layout після мутації на місці; якщо його не
            # прийнято, _undo повертає current_layout назад
            if self.mutation_mix is not None:
                ladder_index = self.rng.choices((0, 1, 2), weights=self.mutation_mix)[0]
            undo = self._apply_mutation(self.current_layout, ladder_index)
            sig = self._signature(self.current_layout) if self.tabu_size else None

            if sig is not None and sig in self.tabu:
                # цей стан вже недавно відвідували — пропускаємо ітерацію,
                # без витрати на переоцінку
                self._undo(undo)
                self.tabu_hits += 1
                continue

            candidate_score = self.engine.try_layout(self.current_layout.keys)
            delta = candidate_score - self.current_score

            accepted = False
            if delta < 0:
                accepted = True
            else:
                relative_delta = delta / max(abs(self.current_score), 1.0)
                p = math.exp(-relative_delta / max(temp, 1e-9))
                if self.rng.random() < p:
                    accepted = True

            if accepted:
                accepted_count += 1
                self.engine.accept()
                self.current_score = candidate_score
                if sig is not None:
                    self.tabu.append(sig)
                    if len(self.tabu) > self.tabu_size:
                        self.tabu.pop(0)

            if candidate_score < self.best_score:
                improved_count += 1
                # покращення best завжди прийняте (candidate < best <= current)
                self.best_layout = clone_layout(self.current_layout)
                self.best_score = candidate_score
                self.best_id = str(uuid.uuid4())[:8]
                self.history.append({
                    "iter": i, "id": self.best_id, "score": self.best_score,
                    "event": f"improve via {self.MUTATION_LADDER_NAMES[ladder_index]}"
                })
                stall_counter = 0
                if self.mutation_mix is None:
                    ladder_index = 0
            else:
                stall_counter += 1

            if not accepted:
                self._undo(undo)

            if self.mutation_mix is None and stall_counter > 0 and stall_counter % self.stall_window == 0:
                mutable_count = len(self._unfrozen(self.current_layout))
                max_ladder_index = 2 if mutable_count >= 4 else 1 if mutable_count >= 3 else 0
                if ladder_index < max_ladder_index:
                    ladder_index += 1
                    self.history.append({
                        "iter": i, "id": None, "score": self.current_score,
                        "event": f"escalate -> {self.MUTATION_LADDER_NAMES[ladder_index]}"
                    })
            if stall_counter >= self.restart_window:
                # довгий застій: повернення до best — шукаємо інший шлях від
                # найкращого стану, а не блукаємо від поточного. Reheat лише в
                # першій половині прогону: пізніше не встигне охолонути.
                self.current_layout = copy.deepcopy(self.best_layout)
                self.current_score = self._load(self.current_layout)
                if i < iterations // 2:
                    temp = max(temp, self.reheat_temp)
                stall_counter = 0
                ladder_index = 0
                self.history.append({
                    "iter": i, "id": None, "score": self.current_score,
                    "event": f"restart from best, reheat -> temp={temp:.5f}"
                })

            self.temp = temp
            self.stall_counter = stall_counter
            self.ladder_index = ladder_index
            self.accepted_count = accepted_count
            self.improved_count = improved_count

            temp = max(temp * cooling, self.end_temp)

            if ui_callback and i % 50 == 0:
                ui_callback(self.best_layout, self.best_score, current_iteration=i)

            #     print(f"accepted_count: {self.accepted_count}, improved_count: {self.improved_count}")

            #if i < 10:
            #    print(f"i={i} ... candidate_score={candidate_score} ... self.current_score={self.current_score} ... self.best_score={self.best_score} ... delta={delta}")

        if self.polish and not (self.stop_event is not None and self.stop_event.is_set()):
            self._polish(self.best_layout, iteration=i, ui_callback=ui_callback)

        self.engine.update_layout(self.best_layout.keys)
        self.best_layout.score = self.engine.score()
        return copy.deepcopy(self.best_layout)

    def run_multistart(
        self,
        layout: Layout,
        iterations: int,
        starts: int,
        ui_callback: Optional[Callable[..., None]] = None,
    ) -> Layout:
        """Кілька стартів за ті самі iterations разом: перший — від layout, решта — з випадково
        перемішаних рухомих літер (кожна у своєму шарі). Результат — найкращий з усіх, тож не гірший
        за layout. Stop віддає найкраще знайдене. Для вимкненого пальця: один старт часто лишається
        в посередньому локальному оптимумі (WORKLOG 2026-12-27)."""
        if starts < 1:
            raise ValueError("starts must be at least 1")
        per_start = max(1, iterations // starts)
        found = None                          # (score, layout, id) — найкраще з завершених стартів
        for n in range(starts):
            if n:
                if self.stop_event is not None and self.stop_event.is_set():
                    break
                self.temp, self.stall_counter = self.start_temp, 0
                layout = self._shuffled(layout)

            def progress(run_layout, run_score, current_iteration, offset=n * per_start):
                if found is not None and found[0] <= run_score:
                    run_layout, run_score = found[1], found[0]
                ui_callback(run_layout, run_score, current_iteration=offset + current_iteration)

            result = self.run_optimization(layout, per_start, progress if ui_callback else None)
            if found is None or self.best_score < found[0]:
                found = (self.best_score, result, self.best_id)
        self.best_score, best, self.best_id = found
        self.best_layout = copy.deepcopy(best)
        self.current_layout = copy.deepcopy(best)
        self.current_score = self._load(self.current_layout)
        return best

    def _shuffled(self, layout: Layout) -> Layout:
        """Копія layout з перемішаними рухомими літерами (в межах шару)."""
        out = copy.deepcopy(layout)
        for group in self._groups(out):
            chars = [key.char for key in group]
            self.rng.shuffle(chars)
            for key, char in zip(group, chars):
                key.char = char
        return out

    def _polish(self, layout: Layout, iteration: int = 0,
                ui_callback: Optional[Callable[..., None]] = None) -> None:
        """Спуск до локального оптимуму: перебрати всі swap рухомих клавіш,
        застосувати найкращий покращувальний, повторювати, поки є. Коли swap
        не дають нічого — те саме для 3-циклів (обидва напрямки), і назад до
        swap. Детермінований (без rng). Міняє layout на місці; якщо це
        best_layout — оновлює best_score (і GUI через ui_callback після
        кожного ходу) і пише подію "polish" в history."""
        stop = self.stop_event
        keys = list(self._unfrozen(layout))
        n = len(keys)
        score = self._load(layout)
        start = score
        swaps = cycles = 0
        started = time.perf_counter()

        def evaluate(group, chars):
            self.throttle.tick()
            old = [k.char for k in group]
            for k, c in zip(group, chars):
                k.char = c
            value = self.engine.try_layout(layout.keys)
            for k, c in zip(group, old):
                k.char = c
            return value

        def apply(group, chars):
            for k, c in zip(group, chars):
                k.char = c
            value = self.engine.try_layout(layout.keys)
            self.engine.accept()
            if layout is self.best_layout:
                self.best_score = value
                if ui_callback:
                    ui_callback(layout, value, current_iteration=iteration)
            return value

        while True:
            if stop is not None and stop.is_set():
                break
            best = (score, None, None)
            for a in range(n):
                for b in range(a + 1, n):
                    if keys[a].layer != keys[b].layer:
                        continue          # між шарами не переставляємо (_groups)
                    group = (keys[a], keys[b])
                    chars = (keys[b].char, keys[a].char)
                    value = evaluate(group, chars)
                    if value < best[0]:
                        best = (value, group, chars)
            if best[1] is not None:
                score = apply(best[1], best[2])
                swaps += 1
                continue
            if not self.polish_cycles or n < 3:
                break
            # 3-циклів у ~25 разів більше, ніж swap, тож тут — перше
            # покращення: застосувати одразу і перебирати далі; після проходу
            # з покращеннями — знову swap
            found = 0
            for a in range(n):
                if stop is not None and stop.is_set():
                    break
                for b in range(a + 1, n):
                    if keys[a].layer != keys[b].layer:
                        continue
                    for c in range(b + 1, n):
                        if keys[c].layer != keys[a].layer:
                            continue
                        ka, kb, kc = keys[a], keys[b], keys[c]
                        group = (ka, kb, kc)
                        for chars in ((kc.char, ka.char, kb.char), (kb.char, kc.char, ka.char)):
                            if evaluate(group, chars) < score:
                                score = apply(group, chars)
                                found += 1
                                break
            if not found:
                break
            cycles += found

        if layout is self.best_layout:
            if score < start:
                self.best_id = str(uuid.uuid4())[:8]
            self.history.append({
                "iter": iteration, "id": self.best_id, "score": score,
                "event": f"polish: {swaps} swap, {cycles} cycle, {start / 1e8:.2f} -> {score / 1e8:.2f}, {time.perf_counter() - started:.1f}s",
            })
