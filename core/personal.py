"""Персональний профіль: рука людини + її ваги -> похідна геометрія і moves.

Один файл профілю (JSON, приватний, лежить у людини — у репо лише приклади
`config/profiles/`) описує:

- ``hand`` — що може рука (анатомія; однакова для всіх клавіатур):
  ``disabled`` — "left" / "right" (однорукий режим: друга рука не друкує),
  ``fingers`` — {"left.ring": {"available": false}, "right.pinky": {"cost": 1.3}},
  ``blocked_positions`` — {"corne_42": [id, ...]} клавіші, до яких рука не дістає,
  ``reassign_cost`` — множник base_cost клавіші, яку бере сусідній палець замість
  відсутнього, ``max_layers`` — скільки шарів можна (1 + шари з утриманням).
- ``weights`` — персональні ваги moves (вихід «Учня», docs/PERSONAL_FORMAT.md):
  {"all": {"same_finger.vertical": 3.1}, "corne_42": {...}}; "all" — для всіх
  клавіатур (ваги прив'язані до типів рухів, тож переносяться), потім — своєї.

Похідна геометрія: позиції вимкненої руки, заблоковані й ті, що нікому взяти, —
прибираються; позиції відсутнього пальця бере найближчий доступний палець тієї ж
руки (як дотичну колонку: home_col = 0). Якщо літер більше, ніж клавіш, додаються
шари: та сама фізична клавіша з ``layer`` 1, 2 (id = layer * LAYER_ID_STEP + id),
скорер рахує їх через moves ``layers`` (press_mult, switch).

Порожні місця на шарах заповнюються «заповнювачами» (символи з Private Use Area,
частоти нуль), щоб оптимізатор міг переставляти літери і в порожні клавіші;
``strip_fillers`` прибирає їх перед записом / показом.
"""

from __future__ import annotations

import copy
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from core.layout_factory import build_layout
from core.models import Layout

PROFILE_VERSION = 1
LAYER_ID_STEP = 1000
FILLER_BASE = 0xE000           # Private Use Area: таких символів у корпусі немає
MAX_ENGINE_CHARS = 64          # ліміт MovementScoringEngine (маски hand_runs)
HANDS = ("left", "right")
FINGERS = ("pinky", "ring", "middle", "index")
_FINGER_ORDER = {"pinky": 1, "ring": 2, "middle": 3, "index": 4}
_HAND_PREFIX = {"left": "L", "right": "R"}


@dataclass
class FingerSpec:
    available: bool = True
    cost: float = 1.0          # множник base_cost клавіш пальця (слабкий / маленький палець > 1)


@dataclass
class HandProfile:
    disabled: Optional[str] = None
    fingers: Dict[Tuple[str, str], FingerSpec] = field(default_factory=dict)
    blocked_positions: Dict[str, List[int]] = field(default_factory=dict)
    reassign_cost: float = 1.5
    max_layers: int = 3

    def finger(self, hand: str, name: str) -> FingerSpec:
        return self.fingers.get((hand, name), FingerSpec())

    @property
    def is_default(self) -> bool:
        return (self.disabled is None and not self.blocked_positions
                and all(s.available and s.cost == 1.0 for s in self.fingers.values()))


@dataclass
class Personal:
    name: str = ""
    hand: HandProfile = field(default_factory=HandProfile)
    weights: Dict[str, Dict[str, float]] = field(default_factory=dict)
    meta: Dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------- читання / перевірка

def _number(value: Any, where: str, minimum: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{where}: має бути число, а не {value!r}")
    if minimum is not None and value < minimum:
        raise ValueError(f"{where}: має бути не менше {minimum}, а не {value}")
    return float(value)


def profile_from_dict(data: Any) -> Personal:
    if not isinstance(data, dict) or data.get("version") != PROFILE_VERSION:
        raise ValueError(f"профіль: потрібен об'єкт з version: {PROFILE_VERSION}")
    hand_data = data.get("hand") or {}
    if not isinstance(hand_data, dict):
        raise ValueError("профіль: hand має бути об'єктом")
    disabled = hand_data.get("disabled")
    if disabled not in (None, *HANDS):
        raise ValueError(f"hand.disabled: left / right / null, а не {disabled!r}")
    fingers: Dict[Tuple[str, str], FingerSpec] = {}
    for key, spec in (hand_data.get("fingers") or {}).items():
        hand, _, name = str(key).partition(".")
        if hand not in HANDS or name not in FINGERS:
            raise ValueError(f"hand.fingers: ключ «рука.палець» (left.ring), а не {key!r}")
        if not isinstance(spec, dict):
            raise ValueError(f"hand.fingers.{key}: має бути об'єктом")
        unknown = set(spec) - {"available", "cost"}
        if unknown:
            raise ValueError(f"hand.fingers.{key}: невідомі поля {sorted(unknown)}")
        available = spec.get("available", True)
        if not isinstance(available, bool):
            raise ValueError(f"hand.fingers.{key}.available: true / false")
        fingers[(hand, name)] = FingerSpec(available, _number(spec.get("cost", 1.0), f"hand.fingers.{key}.cost", 0.1))
    blocked = {}
    for geometry, ids in (hand_data.get("blocked_positions") or {}).items():
        if not isinstance(ids, list) or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
            raise ValueError(f"hand.blocked_positions.{geometry}: список id позицій")
        blocked[str(geometry)] = list(ids)
    max_layers = hand_data.get("max_layers", 3)
    if not isinstance(max_layers, int) or isinstance(max_layers, bool) or not 1 <= max_layers <= 4:
        raise ValueError(f"hand.max_layers: ціле 1..4, а не {max_layers!r}")
    hand = HandProfile(disabled, fingers, blocked,
                       _number(hand_data.get("reassign_cost", 1.5), "hand.reassign_cost", 1.0), max_layers)

    weights: Dict[str, Dict[str, float]] = {}
    for scope, overrides in (data.get("weights") or {}).items():
        if not isinstance(overrides, dict):
            raise ValueError(f"weights.{scope}: має бути об'єктом «шлях: значення»")
        weights[str(scope)] = {str(path): _number(v, f"weights.{scope}.{path}") for path, v in overrides.items()}
    meta = data.get("meta") or {}
    if not isinstance(meta, dict):
        raise ValueError("профіль: meta має бути об'єктом")
    return Personal(str(data.get("name", "")), hand, weights, meta)


def load_profile(path: str | Path) -> Personal:
    with Path(path).open(encoding="utf-8") as file:
        return profile_from_dict(json.load(file))


# ---------------------------------------------------------------- ваги

def _leaf(moves: Dict[str, Any], path: str) -> Tuple[Dict[str, Any], str]:
    node: Any = moves
    parts = path.split(".")
    for part in parts[:-1]:
        if not isinstance(node, dict) or part not in node:
            raise KeyError(path)
        node = node[part]
    if not isinstance(node, dict) or parts[-1] not in node or isinstance(node[parts[-1]], (dict, list)):
        raise KeyError(path)
    return node, parts[-1]


def personal_moves(moves: Dict[str, Any], personal: Personal, geometry: str) -> Dict[str, Any]:
    """Копія moves з персональними вагами ("all", потім ваги цієї клавіатури) і
    поправками під руку. Невідомий шлях — ValueError (одрук не мовчить)."""
    out = copy.deepcopy(moves)
    for scope in ("all", geometry):
        for path, value in personal.weights.get(scope, {}).items():
            try:
                node, leaf = _leaf(out, path)
            except KeyError:
                raise ValueError(f"weights.{scope}: у moves немає числової ваги {path!r}") from None
            node[leaf] = value
    if personal.hand.disabled:
        # одна рука несе всі натискання: ліміти навантаження пальців — частка всіх натискань,
        # тож для однієї руки вдвічі вищі (інакше штраф за перевантаження сталий і великий)
        caps = out["finger_load"]["cap"]
        for name in FINGERS:
            caps[name] = min(1.0, caps[name] * 2)
    return out


# ---------------------------------------------------------------- геометрія

def _hand_of(position: Dict[str, Any]) -> str:
    return "left" if position["hand"] == "L" else "right"


def _finger_of(position: Dict[str, Any]) -> str:
    return position["finger"].split("_", 1)[1]


def _cover_finger(hand: HandProfile, hand_name: str, missing: str) -> Optional[str]:
    """Найближчий доступний палець тієї ж руки; при рівній відстані — ближчий до
    вказівного (сильніший)."""
    order = _FINGER_ORDER[missing]
    candidates = [f for f in FINGERS if f != missing and hand.finger(hand_name, f).available]
    if not candidates:
        return None
    return min(candidates, key=lambda f: (abs(_FINGER_ORDER[f] - order), -_FINGER_ORDER[f]))


def is_letter_slot(position: Dict[str, Any]) -> bool:
    return position.get("role") != "mod"


def derive_geometry(geometry: Dict[str, Any], hand: HandProfile, geometry_name: str,
                    n_chars: int) -> Dict[str, Any]:
    """Геометрія під руку: див. докстрінг модуля. n_chars — скільки літер (рухомих
    символів) треба розмістити; від нього залежить кількість шарів."""
    blocked = set(hand.blocked_positions.get(geometry_name, ()))
    positions = []
    for source in geometry["positions"]:
        position = dict(source)
        hand_name = _hand_of(position)
        if hand_name == hand.disabled or position["id"] in blocked:
            continue
        finger = _finger_of(position)
        if finger != "thumb":
            spec = hand.finger(hand_name, finger)
            if not spec.available:
                cover = _cover_finger(hand, hand_name, finger)
                if cover is None:
                    continue
                position["finger"] = f"{_HAND_PREFIX[hand_name]}_{cover}"
                position["home_col"] = 0          # чужа колонка: для пальця-замінника — дотична
                position["base_cost"] = position.get("base_cost", 1.0) * hand.reassign_cost
                spec = hand.finger(hand_name, cover)
            position["base_cost"] = position.get("base_cost", 1.0) * spec.cost
        positions.append(position)

    slots = [p for p in positions if is_letter_slot(p)]
    if not slots:
        raise ValueError("профіль не лишає жодної клавіші для літер")
    layers = max(1, math.ceil(n_chars / len(slots)))
    if layers > hand.max_layers:
        raise ValueError(f"{n_chars} літер на {len(slots)} клавішах потребують {layers} шарів, "
                         f"а профіль дозволяє {hand.max_layers} (hand.max_layers)")
    for layer in range(1, layers):
        for slot in slots:
            virtual = dict(slot, id=layer * LAYER_ID_STEP + slot["id"], layer=layer, default="")
            # фізичної клавіші (export / перекладач тренажера) і риски F/J у копії шару нема
            virtual.pop("key", None)
            virtual.pop("homing", None)
            positions.append(virtual)

    derived = {k: v for k, v in geometry.items() if k not in ("positions", "start_layout")}
    kept_ids = {p["id"] for p in positions}
    if "altgr_positions" in derived:
        derived["altgr_positions"] = {k: v for k, v in derived["altgr_positions"].items() if int(k) in kept_ids}
    derived["positions"] = positions
    derived["layers"] = layers
    return derived


def movable_chars(layout: Layout) -> List[str]:
    """Символи, які оптимізатор переставляє (як LayoutOptimizerSA._unfrozen)."""
    return [k.char for k in layout.keys if k.char and len(k.char) == 1 and not k.is_frozen]


def fit_chars(layout: Layout, source: Layout) -> Layout:
    """Розставляє символи source на похідну розкладку: що має свою позицію — там
    і лишається; решта — у вільні клавіші від найдешевших (шар, base_cost); порожні
    літерні клавіші — заповнювачі. Мод-клавіші (SPA, CE) лишаються, де є."""
    by_id = {k.position_id: k for k in layout.keys}
    for key in layout.keys:
        if not key.is_frozen or key.layer > 0:
            key.char, key.is_frozen = "", False
    placed = set()
    homeless = []
    for key in source.keys:
        if not key.char:
            continue
        target = by_id.get(key.position_id)
        if len(key.char) == 1 and not key.is_frozen:
            if target is not None and not target.char and _slot_key(target):
                target.char, target.is_frozen = key.char, False
                placed.add(key.char)
            else:
                homeless.append(key.char)
    free = sorted((k for k in layout.keys if not k.char and _slot_key(k)),
                  key=lambda k: (k.layer, k.base_cost, k.row != k.home_row, k.position_id))
    if len(homeless) > len(free):
        raise ValueError(f"не вистачає клавіш: {len(homeless)} символів, вільних {len(free)}")
    for char, key in zip(homeless, free):
        key.char, key.is_frozen = char, False
    used_chars = {k.char for k in layout.keys if k.char}
    budget = MAX_ENGINE_CHARS - len(used_chars)
    fillers = 0
    for key in free[len(homeless):]:
        if fillers >= budget:
            key.is_frozen = True
            continue
        key.char, key.is_frozen = chr(FILLER_BASE + fillers), False
        fillers += 1
    for key in layout.keys:
        if not key.char:
            key.is_frozen = True
    return layout


def _slot_key(key) -> bool:
    # thumb-клавіші (row 3 на спліті) — модифікатори, не для літер
    return key.finger.value != 5


def is_filler(char: str) -> bool:
    return len(char) == 1 and FILLER_BASE <= ord(char) < FILLER_BASE + MAX_ENGINE_CHARS


def strip_fillers(layout: Layout) -> Layout:
    for key in layout.keys:
        if is_filler(key.char):
            key.char = ""
    return layout


def personal_setup(geometry_name: str, personal: Personal):
    """(layout, moves, derived_geometry) для оптимізатора: стартова розкладка
    режиму, перенесена на геометрію під руку, і персональні ваги."""
    from config.main_config import geometry_config, load_moves, start_layout
    source = start_layout(geometry_name)
    derived = derive_geometry(geometry_config(geometry_name), personal.hand, geometry_name,
                              len(movable_chars(source)))
    layout = fit_chars(build_layout(derived), source)
    moves = personal_moves(load_moves(geometry_name), personal, geometry_name)
    return layout, moves, derived
