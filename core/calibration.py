"""Калібрувальний набір для «Учня» (docs/PLAN_personal.md, етап «калібрування»).

Звичний друк на оптимізованій розкладці майже не містить незручних рухів (оптимізатор їх
прибрав), тож ваги same_finger / row_shape / stretch / skip_row / layers з нього не навчити.
Калібрування — ритмічні патерни з 2 **позицій** (abab…, 8–10 повторів, рахуємо з 3-го), не
слова: звичка не заважає. Цей модуль вибирає пари позицій так, щоб кожну таку вагу покривали
кілька різних пар (різні пальці / руки / ряди), і віддає набір у JSON для «Учня».

Пара описується подіями скорера (``MovementScoringEngine.bigram_events``), тому набір
автоматично відповідає моделі: нова вага в moves — нові патерни.
"""

from __future__ import annotations

import random
from collections import defaultdict
from typing import Any, Dict, List

from core.scorer import MovementScoringEngine

# ваги, яких у звичному друці на оптимізованій розкладці майже нема (PLAN_MODEL.md «К4»)
CALIB_PREFIXES = ("same_finger.", "row_shape.", "stretch.", "layers.")
PER_LEAF = 3            # скільки різних пар на одну вагу
REPEATS = 10            # повторів патерну (перші WARMUP — розминка)
WARMUP = 2
FORMAT_VERSION = 1


def pair_leaves(engine: MovementScoringEngine, p1: int, p2: int) -> List[str]:
    """Ваги калібрування, які зачіпає перехід p1 -> p2 (без пригнічених бонусів)."""
    return sorted({e["leaf"] for e in engine.bigram_events(p1, p2)
                   if not e["suppressed"] and e["leaf"].startswith(CALIB_PREFIXES)})


def _letter_positions(engine: MovementScoringEngine, keys) -> List[int]:
    """Щільні індекси позицій, де може стояти літера (не великий палець, не мод-клавіша)."""
    out = []
    for key in keys:
        if key.finger.value == 5 or (key.is_frozen and key.char and len(key.char) > 1):
            continue
        out.append(engine._pos_index[key.position_id])
    return out


def build_set(engine: MovementScoringEngine, keys, per_leaf: int = PER_LEAF,
              seed: int = 0, skip=None) -> Dict[str, Any]:
    """Набір патернів: {"version", "repeats", "warmup", "patterns": [...], "coverage": {вага: n}}.
    Патерн: позиції (position_id), символи на поточній розкладці (лише підказка — «Учень»
    читає позиції), ваги, які він міряє. Пари без калібрувальних ваг — не беруться;
    з кількох кандидатів на вагу — різноманітні (жадібно: нова рука/палець/ряд).
    skip(id1, id2) -> True — пару не брати (калібратор: шари, натреновані у звичному друці)."""
    rng = random.Random(seed)
    by_dense = {engine._pos_index[k.position_id]: k for k in keys}
    letters = _letter_positions(engine, keys)
    candidates: Dict[str, List[tuple]] = defaultdict(list)
    for p1 in letters:
        for p2 in letters:
            if p1 >= p2:      # abab міряє обидва напрямки — неупорядкована пара
                continue
            if skip is not None and skip(by_dense[p1].position_id, by_dense[p2].position_id):
                continue
            leaves = set(pair_leaves(engine, p1, p2)) | set(pair_leaves(engine, p2, p1))
            for leaf in leaves:
                candidates[leaf].append((p1, p2))
    patterns, coverage, used = [], {}, set()
    for leaf in sorted(candidates):
        pool = candidates[leaf][:]
        rng.shuffle(pool)
        seen_traits, chosen = set(), []
        # спершу — пари з новими (рука, палець, ряд), потім будь-які
        for strict in (True, False):
            for pair in pool:
                if len(chosen) >= per_leaf:
                    break
                if pair in chosen:
                    continue
                trait = tuple((by_dense[p].hand.value, by_dense[p].finger.value, by_dense[p].row) for p in pair)
                if strict and trait in seen_traits:
                    continue
                seen_traits.add(trait)
                chosen.append(pair)
        coverage[leaf] = len(chosen)
        for pair in chosen:
            if pair in used:
                continue
            used.add(pair)
            k1, k2 = by_dense[pair[0]], by_dense[pair[1]]
            patterns.append({
                "positions": [k1.position_id, k2.position_id],
                "layers": [k1.layer, k2.layer],
                "chars": [k1.char, k2.char],
                "shape": "abab",
                "leaves": sorted(set(pair_leaves(engine, *pair)) | set(pair_leaves(engine, pair[1], pair[0]))),
            })
    rng.shuffle(patterns)     # не групувати однакові рухи підряд (втома одного пальця)
    return {"version": FORMAT_VERSION, "repeats": REPEATS, "warmup": WARMUP,
            "patterns": patterns, "coverage": coverage}
