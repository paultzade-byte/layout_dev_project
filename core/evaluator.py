"""Оціночник розкладок: сильні та слабкі сторони по осях для полярного графіка.

Осі — вимірювані частки (натискань, біграм, триграм), БЕЗ ваг moves.yaml: інакше розкладка,
яку оптимізатор шукав під ці самі ваги, вигравала б за побудовою. Штраф моделі — scripts/layout_report.py.

Шкала кожної осі своя для кожної клавіатури: 0 — середня випадкова розкладка, 100 — найкраще, що
знайшов пошук ЛИШЕ за цією віссю. Усі 100 разом недосяжні (перекати й чергування рук
сперечаються), тож дивитися треба на форму, а не чекати повного круга. Гірше за випадкову — теж 0,
справжнє число — у `value`. Шкала лежить у config/evaluator_scale.json (scripts/layout_polar.py --rescale).

Рахуються лише літери й апостроф: розділові на різних розкладках то на базовому шарі, то на Shift.
Літера на AltGr стоїть на своїй фізичній клавіші, тож осі НЕ бачать, що треба ще тримати AltGr:
ця ціна окремо — `altgr` і `altgr_share`. Літери, якої нема зовсім, в осях нема — `missing`, `coverage`.
Дворукі розкладки без шарів; для однієї руки половина осей не має змісту.
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

import numpy as np

from config.paths import CONFIG_DIR
from core.models import Finger, Hand, Key

LETTERS = "абвгґдеєжзиіїйклмнопрстуфхцчшщьюя'"
SCALE_PATH = CONFIG_DIR / "evaluator_scale.json"
SCALE_VERSION = 1
LONG_RUN = 4          # серія однією рукою від 4 натискань — довга (hand_runs у moves: 2-3 — ідеал)
RANDOM_LAYOUTS = 400
STRONG, WEAK = 60, 40


@dataclass(frozen=True)
class Axis:
    id: str
    title: str       # підпис на графіку: більше = краще
    measure: str     # що означає value
    unit: str
    higher: bool     # True — більше value краще


# Порядок = порядок по колу: робота пальців -> один палець -> потік
AXES = (
    Axis("travel", "Близько до дому", "середня відстань від домашньої клавіші пальця до літери", "u", False),
    Axis("pinky", "Легко мізинцям", "натискання мізинцями", "%", False),
    Axis("balance", "Рівні руки", "відхилення лівої руки від 50% натискань", "в.п.", False),
    Axis("sfb", "Без повтору пальця", "біграми одним пальцем на різних клавішах", "%", False),
    Axis("sfs", "Без повтору через одну", "пари через одну літеру тим самим пальцем на різних клавішах", "%", False),
    Axis("row_jump", "Без стрибків через ряд", "біграми однією рукою різними пальцями через ряд (верхній з нижнім)", "%", False),
    Axis("redirect", "Без зламів", "триграми трьома пальцями однієї руки зі зміною напрямку", "%", False),
    Axis("rolls", "Перекати", "біграми сусідніми пальцями однієї руки без стрибка через ряд", "%", True),
    Axis("alternation", "Чергування рук", "біграми різними руками", "%", True),
    Axis("runs", "Без довгих серій", f"літери слів у серіях від {LONG_RUN} натискань однією рукою", "%", False),
)


class EvaluatorError(ValueError):
    """Розкладку не можна оцінити (одна рука, шари, мало літер)."""


class LayoutEvaluator:
    """Позиції беруться з клавіатури (build_layout(geometry).keys), статистика — формат STATISTIC."""

    def __init__(self, keys: List[Key], statistic: Dict):
        self.keys = [k for k in keys if k.finger != Finger.THUMB]
        if any(k.layer for k in self.keys):
            raise EvaluatorError("клавіатура з шарами (однією рукою) не оцінюється")
        self.index = {k.position_id: i for i, k in enumerate(self.keys)}
        self._tables()
        self._statistics(statistic)

    # --- таблиці за позиціями; останній індекс (N) — «літери нема»
    def _tables(self) -> None:
        keys, n = self.keys, len(self.keys)
        self.none = n
        hand = np.array([0 if k.hand == Hand.LEFT else 1 for k in keys])
        finger = np.array([k.finger.value for k in keys])
        row = np.array([k.row for k in keys])
        home = {(k.hand, k.finger): k for k in keys if k.row == 1 and k.home_col == 1}
        self.travel = np.zeros(n + 1)
        for i, k in enumerate(keys):
            h = home[(k.hand, k.finger)]
            self.travel[i] = float(np.hypot(k.x - h.x, k.row - h.row))
        pad = lambda a, v: np.append(a, v)
        self.hand = pad(hand, -1)
        self.pinky = pad(finger == Finger.PINKY.value, False)

        same_hand = hand[:, None] == hand[None, :]
        df = np.abs(finger[:, None] - finger[None, :])
        dr = np.abs(row[:, None] - row[None, :])
        other_key = ~np.eye(n, dtype=bool)

        def table2(mask):
            out = np.zeros((n + 1, n + 1), dtype=bool)
            out[:n, :n] = mask
            return out
        self.same_finger = table2(same_hand & (df == 0) & other_key)
        self.row_jump = table2(same_hand & (df > 0) & (dr >= 2))
        self.roll = table2(same_hand & (df == 1) & (dr < 2))
        self.other_hand = table2(~same_hand)

        f1, f2, f3 = finger[:, None, None], finger[None, :, None], finger[None, None, :]
        one_hand = same_hand[:, :, None] & same_hand[None, :, :]
        turn = np.sign(f2 - f1) * np.sign(f3 - f2) < 0
        self.redirect = np.zeros((n + 1,) * 3, dtype=bool)
        self.redirect[:n, :n, :n] = one_hand & turn & (f1 != f3)

    def _statistics(self, statistic: Dict) -> None:
        ids = {c: i for i, c in enumerate(LETTERS)}
        self.unigrams = np.array([statistic["unigrams"].get(c, 0.0) for c in LETTERS], dtype=float)

        def grams(name, size):
            rows = [([ids[c] for c in g], f) for g, f in statistic[name].items()
                    if len(g) == size and all(c in ids for c in g)]
            return (np.array([r[0] for r in rows], dtype=np.intp).reshape(-1, size).T,
                    np.array([r[1] for r in rows], dtype=float))
        self.bigrams, self.bigram_freq = grams("bigrams", 2)
        self.skipgrams, self.skipgram_freq = grams("skipgrams", 2)
        self.trigrams, self.trigram_freq = grams("trigrams", 3)

        words = [(w, f) for w, f in (statistic.get("words") or {}).items() if w and all(c in ids for c in w)]
        width = max((len(w) for w, _ in words), default=1)
        blank = len(LETTERS)
        self.words = np.full((len(words), width), blank, dtype=np.intp)
        for i, (w, _) in enumerate(words):
            self.words[i, :len(w)] = [ids[c] for c in w]
        self.word_freq = np.array([f for _, f in words], dtype=float)
        if not len(words):
            raise EvaluatorError("у статистиці нема слів (words) — вісь серій не порахувати")

    # --- виміри
    def place(self, chars: Dict[int, str], altgr: Dict[int, str] | None = None):
        """{position_id: літера} -> (позиція кожної літери LETTERS, self.none — нема; літери лише на AltGr)."""
        where = np.full(len(LETTERS), self.none, dtype=np.intp)
        only_altgr = []
        for layer, source in enumerate((chars, altgr or {})):
            for pid, ch in source.items():
                ch = {"ʼ": "'", "’": "'"}.get(ch, ch)
                if len(ch) != 1 or ch not in LETTERS or pid not in self.index:
                    continue
                i = LETTERS.index(ch)
                if where[i] != self.none:
                    if layer:
                        continue            # дубль базової літери на AltGr — друкують базову
                    raise EvaluatorError(f"літера «{ch}» стоїть двічі")
                where[i] = self.index[pid]
                if layer:
                    only_altgr.append(ch)
        return where, only_altgr

    def _share(self, table, grams, freq, where) -> float:
        at = tuple(where[g] for g in grams)
        known = np.logical_and.reduce([p != self.none for p in at])
        total = freq[known].sum()
        return 100.0 * float(freq[table[at]].sum() / total) if total else 0.0

    def measure(self, axis_id: str, where: np.ndarray) -> float:
        if axis_id in ("travel", "pinky", "balance"):
            freq = np.where(where != self.none, self.unigrams, 0.0)
            total = freq.sum()
            if axis_id == "travel":
                return float((freq * self.travel[where]).sum() / total)
            if axis_id == "pinky":
                return 100.0 * float(freq[self.pinky[where]].sum() / total)
            return abs(100.0 * float(freq[self.hand[where] == 0].sum() / total) - 50.0)
        if axis_id == "sfs":
            return self._share(self.same_finger, self.skipgrams, self.skipgram_freq, where)
        if axis_id == "redirect":
            return self._share(self.redirect, self.trigrams, self.trigram_freq, where)
        if axis_id == "runs":
            return self._long_runs(where)
        table = {"sfb": self.same_finger, "row_jump": self.row_jump, "rolls": self.roll,
                 "alternation": self.other_hand}[axis_id]
        return self._share(table, self.bigrams, self.bigram_freq, where)

    def _long_runs(self, where) -> float:
        # рука кожної літери слова; -1 — кінець слова або літера без місця (рве серію)
        hands = np.append(self.hand[where], -1)[self.words]
        run = np.zeros(hands.shape[0], dtype=int)
        previous = np.full(hands.shape[0], -1)
        long = 0.0
        for column in hands.T:
            typed = column >= 0
            run = np.where(typed, np.where(column == previous, run + 1, 1), 0)
            # 4-та літера робить довгою всю серію, кожна наступна додає одну
            long += (self.word_freq * np.where(run == LONG_RUN, LONG_RUN, run > LONG_RUN)).sum()
            previous = column
        return 100.0 * float(long / (self.word_freq * (hands >= 0).sum(axis=1)).sum())

    def values(self, where: np.ndarray) -> Dict[str, float]:
        return {a.id: self.measure(a.id, where) for a in AXES}

    # --- шкала
    def make_scale(self, letter_slots: List[int], seed: int = 1, restarts: int = 4) -> Dict[str, Dict[str, float]]:
        """{вісь: {random, best}}: середня випадкова і найкраща за самою віссю (спуск обмінами)."""
        rng = np.random.default_rng(seed)
        slots = np.array([self.index[p] for p in letter_slots])
        count = len(LETTERS)
        randoms = [rng.permutation(slots) for _ in range(RANDOM_LAYOUTS)]   # перші count — літери, далі порожні
        scale = {}
        for axis in AXES:
            sign = -1.0 if axis.higher else 1.0
            values = [self.measure(axis.id, r[:count]) for r in randoms]
            order = np.argsort(sign * np.array(values))
            best = min(self._descend(axis.id, sign, randoms[i].copy(), rng) for i in order[:restarts])
            scale[axis.id] = {"random": round(float(np.mean(values)), 4), "best": round(sign * best, 4)}
        return scale

    def _descend(self, axis_id: str, sign: float, slots: np.ndarray, rng) -> float:
        count = len(LETTERS)
        pairs = [(i, j) for i in range(count) for j in range(i + 1, len(slots))]
        cost = sign * self.measure(axis_id, slots[:count])
        improved = True
        while improved:
            improved = False
            for k in rng.permutation(len(pairs)):
                i, j = pairs[k]
                slots[[i, j]] = slots[[j, i]]
                new = sign * self.measure(axis_id, slots[:count])
                if new < cost - 1e-9:
                    cost, improved = new, True
                else:
                    slots[[i, j]] = slots[[j, i]]
        return cost

    def evaluate(self, chars: Dict[int, str], scale: Dict[str, Dict[str, float]], name: str = "",
                 altgr: Dict[int, str] | None = None) -> Dict:
        """Один запис для графіка / JSON."""
        where, on_altgr = self.place(chars, altgr)
        missing = [c for c, p in zip(LETTERS, where) if p == self.none]
        coverage = 100.0 * float(self.unigrams[where != self.none].sum() / self.unigrams.sum())
        if coverage < 95.0:
            raise EvaluatorError(f"нема літер: {' '.join(missing)}")
        if len({self.hand[p] for p in where if p != self.none}) < 2:
            raise EvaluatorError("розкладка для однієї руки — осі рук не мають змісту")
        altgr_presses = sum(self.unigrams[LETTERS.index(c)] for c in on_altgr)
        axes = {}
        for axis_id, value in self.values(where).items():
            axes[axis_id] = {"value": round(value, 3), "score": round(to_score(value, scale[axis_id]), 1)}
        ranked = sorted(AXES, key=lambda a: -axes[a.id]["score"])
        return {
            "name": name, "axes": axes, "missing": missing, "coverage": round(coverage, 2),
            "altgr": on_altgr, "altgr_share": round(100.0 * float(altgr_presses / self.unigrams.sum()), 2),
            "strong": [a.id for a in ranked if axes[a.id]["score"] >= STRONG],
            "weak": [a.id for a in reversed(ranked) if axes[a.id]["score"] <= WEAK],
        }


def to_score(value: float, bounds: Dict[str, float]) -> float:
    span = bounds["best"] - bounds["random"]
    return float(np.clip(100.0 * (value - bounds["random"]) / span, 0.0, 100.0)) if span else 0.0


def statistic_id(statistic: Dict) -> str:
    """Відбиток статистики: шкала дійсна лише для того корпусу, на якому порахована."""
    digest = hashlib.sha256()
    for name in ("unigrams", "bigrams", "trigrams", "skipgrams", "words"):
        digest.update(json.dumps(sorted((statistic.get(name) or {}).items()), ensure_ascii=False).encode())
    return digest.hexdigest()[:16]


def letter_slots(geometry: Dict) -> List[int]:
    """id клавіш, між якими шукається шкала: де в клавіатури типово стоять символи."""
    return [p["id"] for p in geometry["positions"] if p.get("role") != "mod" and p.get("default")]


def geometry_id(evaluator: LayoutEvaluator, letter_slots: List[int]) -> str:
    """Відбиток літерних клавіш. Решта клавіатури на шкалу не впливає: Dactyl з тим самим літерним блоком,
    що й Corne, бере її шкалу."""
    slots = set(letter_slots)
    rows = [(k.position_id, k.x, k.row, k.home_col, k.hand.value, k.finger.value) for k in evaluator.keys
            if k.position_id in slots]
    return hashlib.sha256(json.dumps([rows, sorted(letter_slots)]).encode()).hexdigest()[:16]


def load_scale(statistic_hash: str, geometry_hash: str, path: Path = SCALE_PATH) -> Dict | None:
    """Збережена шкала або None, якщо її нема чи вона від іншої моделі, корпусу або клавіатури."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    entries = data.values() if isinstance(data, dict) else ()
    return next((e["axes"] for e in entries if isinstance(e, dict) and e.get("version") == SCALE_VERSION
                 and e.get("statistic") == statistic_hash and e.get("geometry") == geometry_hash), None)


def save_scale(geometry: str, statistic_hash: str, geometry_hash: str, axes: Dict, path: Path = SCALE_PATH) -> None:
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data[geometry] = {"version": SCALE_VERSION, "statistic": statistic_hash, "geometry": geometry_hash, "axes": axes}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
