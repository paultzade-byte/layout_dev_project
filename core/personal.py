"""Персональний профіль: рука людини + її ваги -> похідна геометрія і moves.

Один файл профілю (JSON, приватний, лежить у людини — у репо лише приклади
`config/profiles/`) описує:

- ``hand`` — що може рука (анатомія; однакова для всіх клавіатур):
  ``disabled`` — "left" / "right" (однорукий режим: друга рука не друкує),
  ``fingers`` — {"left.ring": {"strength": 5}, "right.pinky": {"strength": 0}} — сила пальця
  0..5 (вікно «Пальці»; 0 = вимкнено, як ``available: false``; без поля — типова «Звичайні»:
  мізинець 2, безіменний 3, середній 4, вказівний 4) і ``cost`` — додатковий множник base_cost,
  ``blocked_positions`` — {"corne_42": [id, ...]} клавіші, до яких рука не дістає,
  ``reassign_cost`` — множник base_cost клавіші, яку бере сусідній палець замість
  відсутнього, ``max_layers`` — скільки шарів можна (1 + шари з утриманням).
- ``weights`` — персональні ваги moves (вихід «Учня», docs/PERSONAL_FORMAT.md):
  {"all": {"same_finger.vertical": 3.1}, "corne_42": {...}}; "all" — для всіх
  клавіатур (ваги прив'язані до типів рухів, тож переносяться), потім — своєї.

Похідна геометрія: позиції вимкненої руки, заблоковані й ті, що нікому взяти, —
прибираються; позиції відсутнього пальця беруть найближчі доступні пальці тієї ж
руки (``covers`` — чия клавіша; вона завжди дорожча, ніж була для свого пальця, а рух на неї вбік —
розтяг, як у мізинця): якщо сусідів двоє — ділять клавіші навпіл.
Сила пальця стає вагами: base_cost його клавіш × ``effort_factor`` і ліміт навантаження
``finger_load.cap`` × ``load_factor`` (окремо для кожної руки — moves ``finger_load.hand_scale``). Якщо літер більше, ніж клавіш, додаються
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

from core.layout_codec import is_symbol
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

# Сила пальця (вікно «Пальці», рішення автора 2026-12-19): 0 — вимкнено, 1 — слабкий … 5 — сильний.
# Типова («Звичайні») відповідає стандартним вагам moves — з нею нічого не змінюється.
STRENGTH_LEVELS = (0, 1, 2, 3, 4, 5)
DEFAULT_STRENGTH = {"pinky": 2, "ring": 3, "middle": 4, "index": 4}
# Зусилля натискання пальцем такої сили (як base_effort.finger_multiplier: мізинець 1.40 при 2,
# безіменний 1.15 при 3, середній 1.05 при 4). Множник клавіш пальця = EFFORT[сила] / EFFORT[типова]:
# мізинець сили 4 тисне, як середній.
STRENGTH_EFFORT = {1: 1.70, 2: 1.40, 3: 1.15, 4: 1.05, 5: 0.92}
# Частка натискань, яку палець такої сили несе без штрафу (як finger_load.cap: мізинець 0.10,
# решта 0.16). Множник ліміту = LOAD[сила] / LOAD[типова].
STRENGTH_LOAD = {1: 0.05, 2: 0.10, 3: 0.14, 4: 0.16, 5: 0.20}

# У скільки разів чужа клавіша (палець-замінник замість вимкненого) дорожча, ніж була для свого пальця.
# Оцінка, не вимір (автор, 2026-12-27; раніше 1.5 — часті літери лишались на клавішах вимкненого мізинця);
# точне число дасть калібратор.
DEFAULT_REASSIGN_COST = 2.0


@dataclass
class FingerSpec:
    available: bool = True
    cost: float = 1.0          # множник base_cost клавіш пальця (слабкий / маленький палець > 1)
    strength: Optional[int] = None   # 0..5; None — типова для цього пальця (DEFAULT_STRENGTH)

    def level(self, name: str) -> int:
        """Сила 0..5 (0 — вимкнений)."""
        if not self.available:
            return 0
        return DEFAULT_STRENGTH[name] if self.strength is None else self.strength

    def effort_factor(self, name: str) -> float:
        """Множник base_cost клавіш пальця: сила + cost."""
        level = self.level(name)
        if level == 0:
            return self.cost
        return self.cost * STRENGTH_EFFORT[level] / STRENGTH_EFFORT[DEFAULT_STRENGTH[name]]

    def load_factor(self, name: str) -> float:
        """Множник ліміту навантаження пальця (finger_load.cap)."""
        level = self.level(name)
        if level == 0:
            return 1.0
        return STRENGTH_LOAD[level] / STRENGTH_LOAD[DEFAULT_STRENGTH[name]]


@dataclass
class HandProfile:
    disabled: Optional[str] = None
    fingers: Dict[Tuple[str, str], FingerSpec] = field(default_factory=dict)
    blocked_positions: Dict[str, List[int]] = field(default_factory=dict)
    reassign_cost: float = DEFAULT_REASSIGN_COST
    max_layers: int = 3

    def finger(self, hand: str, name: str) -> FingerSpec:
        return self.fingers.get((hand, name), FingerSpec())

    def level(self, hand: str, name: str) -> int:
        return self.finger(hand, name).level(name)

    @property
    def is_default(self) -> bool:
        return (self.disabled is None and not self.blocked_positions
                and all(s.available and s.cost == 1.0 and s.level(name) == DEFAULT_STRENGTH[name]
                        for (_, name), s in self.fingers.items()))

    @property
    def fingers_default(self) -> bool:
        """Сили й наявність пальців — типові (вимкнена рука / заблоковані клавіші не враховуються)."""
        return all(s.available and s.cost == 1.0 and s.level(name) == DEFAULT_STRENGTH[name]
                   for (_, name), s in self.fingers.items())


def strengths_from_dict(data: Any) -> Dict[Tuple[str, str], FingerSpec]:
    """{"left.ring": 5, ...} (settings / вікно «Пальці») -> fingers для HandProfile. Биті й типові
    записи пропускаються (налаштування не мають ламати запуск)."""
    out: Dict[Tuple[str, str], FingerSpec] = {}
    if not isinstance(data, dict):
        return out
    for key, value in data.items():
        hand, _, name = str(key).partition(".")
        if (hand in HANDS and name in FINGERS and isinstance(value, int) and not isinstance(value, bool)
                and value in STRENGTH_LEVELS and value != DEFAULT_STRENGTH[name]):
            out[(hand, name)] = FingerSpec(available=value > 0, strength=value)
    return out


def strengths_to_dict(fingers: Dict[Tuple[str, str], FingerSpec]) -> Dict[str, int]:
    """Зворотне до strengths_from_dict: лише нетипові сили."""
    return {f"{hand}.{name}": spec.level(name) for (hand, name), spec in sorted(fingers.items())
            if spec.level(name) != DEFAULT_STRENGTH[name]}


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
        unknown = set(spec) - {"available", "cost", "strength"}
        if unknown:
            raise ValueError(f"hand.fingers.{key}: невідомі поля {sorted(unknown)}")
        available = spec.get("available", True)
        if not isinstance(available, bool):
            raise ValueError(f"hand.fingers.{key}.available: true / false")
        strength = spec.get("strength")
        if strength is not None:
            if isinstance(strength, bool) or not isinstance(strength, int) or strength not in STRENGTH_LEVELS:
                raise ValueError(f"hand.fingers.{key}.strength: ціле 0..5, а не {strength!r}")
            if strength > 0 and not available:
                raise ValueError(f"hand.fingers.{key}: available: false, але strength {strength}")
            available = strength > 0
        fingers[(hand, name)] = FingerSpec(available, _number(spec.get("cost", 1.0), f"hand.fingers.{key}.cost", 0.1),
                                           strength)
    blocked = {}
    for geometry, ids in (hand_data.get("blocked_positions") or {}).items():
        if not isinstance(ids, list) or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
            raise ValueError(f"hand.blocked_positions.{geometry}: список id позицій")
        blocked[str(geometry)] = list(ids)
    max_layers = hand_data.get("max_layers", 3)
    if not isinstance(max_layers, int) or isinstance(max_layers, bool) or not 1 <= max_layers <= 4:
        raise ValueError(f"hand.max_layers: ціле 1..4, а не {max_layers!r}")
    hand = HandProfile(disabled, fingers, blocked,
                       _number(hand_data.get("reassign_cost", DEFAULT_REASSIGN_COST), "hand.reassign_cost", 1.0), max_layers)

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
    scale = {h: {f: personal.hand.finger(h, f).load_factor(f) for f in FINGERS} for h in HANDS}
    if any(v != 1.0 for by_finger in scale.values() for v in by_finger.values()):
        # сила пальця -> ліміт його навантаження, окремо для кожної руки (скорер: _load_scale)
        out["finger_load"]["hand_scale"] = scale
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


def _cover_fingers(hand: HandProfile, hand_name: str, missing: str) -> List[str]:
    """Найближчі доступні пальці тієї ж руки (один або два сусіди на рівній відстані):
    сильніший першим, при рівній силі — ближчий до вказівного."""
    order = _FINGER_ORDER[missing]
    candidates = [f for f in FINGERS if f != missing and hand.finger(hand_name, f).available]
    if not candidates:
        return []
    nearest = min(abs(_FINGER_ORDER[f] - order) for f in candidates)
    return sorted((f for f in candidates if abs(_FINGER_ORDER[f] - order) == nearest),
                  key=lambda f: (-hand.level(hand_name, f), -_FINGER_ORDER[f]))


def _cover_plan(geometry: Dict[str, Any], hand: HandProfile) -> Dict[int, str]:
    """{id позиції вимкненого пальця: палець, що її бере}. Двоє сусідів ділять клавіші по черзі:
    домашній ряд — сильнішому, далі верхній, нижній, решта (у межах ряду — за колонкою).
    Точніший розподіл — справа калібратора (рішення автора 2026-12-19)."""
    plan: Dict[int, str] = {}
    groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for position in geometry["positions"]:
        if position.get("layer"):
            continue
        finger = _finger_of(position)
        if finger != "thumb" and not hand.finger(_hand_of(position), finger).available:
            groups.setdefault((_hand_of(position), finger), []).append(position)
    for (hand_name, finger), positions in groups.items():
        covers = _cover_fingers(hand, hand_name, finger)
        if not covers:
            continue
        rank = lambda p: (p.get("home_row") != 1, {0: 0, 2: 1}.get(p["row"], 2), p["row"],
                          p.get("home_col") != 1, p["col"])
        for i, position in enumerate(sorted(positions, key=rank)):
            plan[position["id"]] = covers[i % len(covers)]
    return plan


def has_missing_finger(geometry: Dict[str, Any]) -> bool:
    """Чи є в похідній геометрії клавіші вимкненого пальця, які бере сусід."""
    return any(p.get("covers") for p in geometry["positions"])


def is_letter_slot(position: Dict[str, Any]) -> bool:
    return position.get("role") != "mod"


def derive_geometry(geometry: Dict[str, Any], hand: HandProfile, geometry_name: str,
                    n_chars: int, layer_keys: Optional[Dict[int, int]] = None) -> Dict[str, Any]:
    """Геометрія під руку (_derive). Бажані клавіші шару лишають замало місця (палець, що тримає
    шар, — один з небагатьох увімкнених) — тоді типові: вимкнений палець не має ламати режим."""
    if layer_keys:
        try:
            return _derive(geometry, hand, geometry_name, n_chars, layer_keys)
        except ValueError:
            pass
    return _derive(geometry, hand, geometry_name, n_chars, None)


def _derive(geometry: Dict[str, Any], hand: HandProfile, geometry_name: str,
            n_chars: int, layer_keys: Optional[Dict[int, int]]) -> Dict[str, Any]:
    """Див. докстрінг модуля. n_chars — скільки літер (рухомих
    символів) треба розмістити; від нього залежить кількість шарів.

    layer_keys — {шар: id службової клавіші, що його тримає} (перетягнута мітка «шар» на
    дошці / поле "layer_key" у файлі); чого нема або не підходить — типові
    (``layer_key_defaults`` геометрії). Палець, що тримає шар (не великий), не натискає
    клавіші цього шару — їх у шарі немає.

    Для показу (uiux/finger_marks.py): позиція вимкненого пальця має ``covers`` — чия вона була
    (``finger`` — хто її тепер бере); ``finger_levels`` геометрії — нетипові сили {"left.ring": 5}."""
    blocked = set(hand.blocked_positions.get(geometry_name, ()))
    active = _active_hand(hand)
    covers = _cover_plan(geometry, hand)
    positions = []
    sources = list(geometry["positions"])
    if hand.disabled:
        # однією рукою: лівий Alt як AltGr (на звичайній клавіатурі; обома руками його нема на дошці)
        sources += geometry.get("one_hand_positions", [])
    for source in sources:
        position = dict(source)
        hand_name = _hand_of(position)
        if position["id"] in blocked:
            continue
        if hand.disabled and position.get("one_hand") is False:
            continue                              # TLDE: однією рукою задалеко для літери
        if hand.disabled and altgr_side(position) not in (None, active):
            continue                              # однією рукою — лише AltGr з боку руки, що друкує
        if hand_name == hand.disabled:
            if not (_either_thumb(position) and _finger_of(position) == "thumb"):
                continue
            # пробіл звичайної клавіатури — під обома великими, AltGr — під будь-яким: лишається руці,
            # що друкує
            position["hand"] = _HAND_PREFIX[active]
            position["finger"] = f"{_HAND_PREFIX[active]}_thumb"
        finger = _finger_of(position)
        if finger != "thumb":
            if not hand.finger(hand_name, finger).available:
                cover = covers.get(position["id"])
                if cover is None:
                    continue
                position["covers"] = finger
                position["finger"] = f"{_HAND_PREFIX[hand_name]}_{cover}"
                # колонку й силу рідного пальця скорер бере з covers (_position_effort); сильний
                # замінник здешевлює чужу клавішу, але не нижче, ніж вона була для свого пальця
                factor = max(1.0, hand.reassign_cost * hand.finger(hand_name, cover).effort_factor(cover))
            else:
                factor = hand.finger(hand_name, finger).effort_factor(finger)
            position["base_cost"] = position.get("base_cost", 1.0) * factor
        positions.append(position)

    slots = [p for p in positions if is_letter_slot(p)]
    if not slots:
        raise ValueError("профіль не лишає жодної клавіші для літер")
    holders = _layer_holders(geometry, positions, layer_keys or {}, active)
    chosen: Dict[int, Dict[str, Any]] = {}
    capacity, layers = len(slots), 1
    while capacity < n_chars:
        if layers >= hand.max_layers:
            raise ValueError(f"{n_chars} літер на {len(slots)} клавішах потребують більше шарів, "
                             f"ніж дозволяє профіль ({hand.max_layers}, hand.max_layers)")
        holder = holders(layers, chosen)
        if holder is None:
            raise ValueError(f"немає службової клавіші, щоб тримати шар {layers}")
        chosen[layers] = holder
        capacity += sum(1 for s in slots if not _busy(s, holder))
        layers += 1
    for layer, holder in chosen.items():
        holder["layer_key"] = layer
        for slot in slots:
            if _busy(slot, holder):
                continue                          # цей палець тримає шар — його клавіш на шарі нема
            virtual = dict(slot, id=layer * LAYER_ID_STEP + slot["id"], layer=layer, default="",
                           base=slot["id"])
            # фізичної клавіші (export) і риски F/J у копії шару нема; base — id фізичної клавіші
            virtual.pop("key", None)
            virtual.pop("homing", None)
            positions.append(virtual)

    derived = {k: v for k, v in geometry.items() if k not in ("positions", "start_layout")}
    kept_ids = {p["id"] for p in positions}
    if "altgr_positions" in derived:
        derived["altgr_positions"] = {k: v for k, v in derived["altgr_positions"].items() if int(k) in kept_ids}
    derived["positions"] = positions
    derived["finger_levels"] = strengths_to_dict(hand.fingers)
    derived["layers"] = layers
    derived["layer_keys"] = {layer: holder["id"] for layer, holder in chosen.items()}
    altgr_layer = next((layer for layer, holder in chosen.items() if altgr_side(holder)), None)
    if altgr_layer is not None and derived.get("altgr"):
        # AltGr тримає шар: AltGr+літера більше не дає символ — ї ґ ' стають літерами цього шару
        derived["altgr_layer"] = altgr_layer
        derived["altgr_layer_chars"] = sorted(set(derived["altgr"].values()))
        derived["altgr"] = {}
    return derived


def altgr_layer_pins(geometry: Dict[str, Any]) -> Dict[str, int]:
    """{символ: шар} — символи, що були на AltGr (ї ґ '), однією рукою живуть на шарі AltGr."""
    layer = geometry.get("altgr_layer")
    if layer is None:
        return {}
    return {char: int(layer) for char in geometry.get("altgr_layer_chars", [])}


def _active_hand(hand: HandProfile) -> str:
    """Рука, що друкує: "left" / "right", обидві — "both"."""
    if hand.disabled is None:
        return "both"
    return "right" if hand.disabled == "left" else "left"


def _busy(slot: Dict[str, Any], holder: Dict[str, Any]) -> bool:
    """Палець тримає клавішу шару (не великий: Caps, Tab, Shift…) — тією ж клавішею шару
    він не натисне свою клавішу."""
    return (_finger_of(holder) != "thumb" and slot["hand"] == holder["hand"]
            and slot["finger"] == holder["finger"])


def _either_thumb(position: Dict[str, Any]) -> bool:
    """Клавіша під великим, якою однією рукою користується рука, що друкує, хоч би з якого боку
    вона була: пробіл (shared — під обома великими) і AltGr (either_thumb — правий чи лівий Alt)."""
    return bool(position.get("shared") or position.get("either_thumb"))


def altgr_side(position: Dict[str, Any]) -> Optional[str]:
    """"left" / "right" — AltGr однієї руки (лівий Alt як AltGr / правий Alt), None — не AltGr."""
    side = position.get("altgr_side")
    return side if side in HANDS else None


def can_hold_layer(position: Dict[str, Any]) -> bool:
    """Чи може клавіша тримати шар: службова (role mod) фізична клавіша, не копія шару. Caps — ні
    (holds_layer: false): ОС без прошивки не розрізняє тап і утримання, Caps Lock вмикався б."""
    return (position.get("role") == "mod" and not position.get("layer")
            and position.get("holds_layer", True) is not False)


def _layer_holders(geometry, positions, wanted: Dict[int, int], active: str):
    """-> функція (шар, вже вибрані) -> позиція-утримувач: бажана (layer_keys), якщо вона є
    й вільна; інакше перша вільна з layer_key_defaults[активна рука]; інакше — великі пальці,
    потім решта службових."""
    by_id = {p["id"]: p for p in positions if can_hold_layer(p)}
    defaults = (geometry.get("layer_key_defaults") or {}).get(active, [])
    fallback = sorted(by_id.values(), key=lambda p: (_finger_of(p) != "thumb", p["id"]))

    def pick(layer: int, chosen: Dict[int, Dict[str, Any]]):
        taken = {h["id"] for h in chosen.values()}
        # бажані інших шарів не займаємо типовими
        reserved = {int(v) for k, v in wanted.items() if int(k) != layer}
        want = wanted.get(layer, wanted.get(str(layer)))
        if want is not None and int(want) in by_id and int(want) not in taken:
            return by_id[int(want)]
        for p in [by_id.get(i) for i in defaults] + fallback:
            if p is not None and p["id"] not in taken and p["id"] not in reserved:
                return p
        return None
    return pick


def layer_keys_from_data(data: Any) -> Dict[int, int]:
    """{шар: id} з файлу розкладки (поле "layer_key" запису службової клавіші); біте — пропускається."""
    out: Dict[int, int] = {}
    if not isinstance(data, list):
        return out
    for entry in data:
        if not isinstance(entry, dict):
            continue
        layer, pid = entry.get("layer_key"), entry.get("position_id")
        if (isinstance(layer, int) and not isinstance(layer, bool) and layer > 0
                and isinstance(pid, int) and not isinstance(pid, bool)):
            out[layer] = pid
    return out


def extra_symbols(entries: List[Tuple[str, int]], required: List[str]) -> Optional[List[str]]:
    """entries — [(символ, шар)] розкладки -> символи понад required (додані на вільні місця шарів,
    core/altgr.py). None — бракує літери, щось двічі, або зайве — на основному шарі / не символ."""
    placed = [(char, layer) for char, layer in entries if len(char) == 1 and not is_filler(char)]
    left = sorted(char for char, _ in placed)
    for char in required:
        if char not in left:
            return None
        left.remove(char)
    if len(set(left)) != len(left) or set(left) & set(required):
        return None
    if any(char in left and (not layer or not is_symbol(char)) for char, layer in placed):
        return None
    return left


def layout_from_data(data: Any, geometry: Dict[str, Any], chars: List[str]) -> Optional[Layout]:
    """Файл однієї руки, позиції якого не збігаються з поточними (збережено з іншими вимкненими
    пальцями, тож шари мають інші клавіші) -> Layout з його літерами там, де вони у файлі; на
    поточну геометрію його переносить fit_chars. geometry — базова; chars — літери режиму.
    None — файл іншої клавіатури / з іншими літерами / зіпсований."""
    known = {p["id"]: p for p in [*geometry["positions"], *geometry.get("one_hand_positions", [])]}
    positions, by_id = [], {}
    if not isinstance(data, list):
        return None
    for entry in data:
        pid = entry.get("position_id") if isinstance(entry, dict) else None
        if not isinstance(pid, int) or pid % LAYER_ID_STEP not in known or pid in by_id \
                or not isinstance(entry.get("char"), str):
            return None
        by_id[pid] = entry
        positions.append(dict(known[pid % LAYER_ID_STEP], id=pid, layer=pid // LAYER_ID_STEP))
    if extra_symbols([(e["char"], e["position_id"] // LAYER_ID_STEP) for e in data], chars) is None:
        return None
    layout = build_layout({**geometry, "positions": positions})
    for key in layout.keys:
        entry = by_id[key.position_id]
        key.char, key.is_frozen = entry["char"], bool(entry.get("is_frozen"))
    layout.layer_keys = layer_keys_from_data(data)
    return layout


def layer_moves(moves: Dict[str, Any], geometry: Dict[str, Any]) -> Dict[str, Any]:
    """moves під клавіші шару геометрії: ``layers.space_hold_layer`` — шар, який тримає пробіл
    (Half-QWERTY: тап — пробіл, утримання — шар), 0 — жоден. Скорер тоді додає space_hold
    за кожну межу слова з літерою цього шару."""
    if "layers" not in moves or not geometry.get("layer_keys"):
        return moves
    out = copy.deepcopy(moves)
    by_id = {p["id"]: p for p in geometry["positions"]}
    space = [layer for layer, pid in (geometry.get("layer_keys") or {}).items()
             if by_id.get(pid, {}).get("types_space")]
    out["layers"]["space_hold_layer"] = float(space[0]) if space else 0.0
    return out


def movable_chars(layout: Layout) -> List[str]:
    """Символи, які оптимізатор переставляє (як LayoutOptimizerSA._unfrozen)."""
    return [k.char for k in layout.keys if k.char and len(k.char) == 1 and not k.is_frozen]


def fit_chars(layout: Layout, source: Layout, unigrams: Optional[Dict[str, float]] = None,
              geometry: Optional[Dict[str, Any]] = None) -> Layout:
    """Розставляє символи source на похідну розкладку: що має свою позицію — там
    і лишається; решта — у вільні клавіші від найдешевших (шар, base_cost); порожні
    літерні клавіші — заповнювачі. Мод-клавіші (SPA, CE) лишаються, де є.
    unigrams (частоти корпусу) — потім tier_by_frequency: найчастіші на основному шарі.
    geometry (похідна) — якщо шар тримає AltGr: символи, що були на AltGr (ї ґ '), стають
    літерами цього шару (яких у source нема — додаються)."""
    pins = altgr_layer_pins(geometry or {})
    by_id = {k.position_id: k for k in layout.keys}
    for key in layout.keys:
        if not key.is_frozen or key.layer > 0:
            key.char, key.is_frozen = "", False
    homeless = []
    for key in source.keys:
        if not key.char or is_filler(key.char):
            continue
        target = by_id.get(key.position_id)
        if len(key.char) == 1:
            if target is not None and not target.char and _slot_key(target):
                # заморожена літера лишається замороженою, якщо її місце є й тут
                target.char, target.is_frozen = key.char, key.is_frozen
            else:
                homeless.append(key.char)
    present = {k.char for k in source.keys if k.char}
    homeless += [char for char in pins if char not in present]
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
    if unigrams:
        tier_by_frequency(layout, unigrams, pins)
    return layout


def tier_by_frequency(layout: Layout, unigrams: Dict[str, float],
                      pins: Optional[Dict[str, int]] = None) -> Layout:
    """Шари за частотою (правило автора 2026-12-21): на основному шарі — найчастіші рухомі
    літери, на шарі 1 — наступні, і т.д.; заповнювачі — в кінці. Літера, що вже у своєму
    шарі, лишається на місці; решта займає звільнені клавіші свого шару — частіша на
    дешевшу. Заморожені не рухаються (займають місце свого шару). Далі оптимізатор
    переставляє літери лише в межах шару (LayoutOptimizerSA, _groups). pins — {символ: шар}:
    ці символи йдуть на свій шар першими (ї ґ ' — на шар AltGr), решта — за частотою."""
    slots = [k for k in layout.keys if not k.is_frozen and k.char and len(k.char) == 1 and _slot_key(k)]
    if len({k.layer for k in slots}) < 2:
        return layout

    def freq(char: str) -> float:
        return -1.0 if is_filler(char) else float(unigrams.get(char, 0.0))
    chars = sorted((k.char for k in slots), key=lambda c: (-freq(c), c))
    capacity: Dict[int, int] = {}
    for key in slots:
        capacity[key.layer] = capacity.get(key.layer, 0) + 1
    target: Dict[str, int] = {}
    room = dict(capacity)
    for char in chars:
        layer = (pins or {}).get(char)
        if layer is not None and room.get(layer, 0) > 0:
            target[char] = layer
            room[layer] -= 1
    rest = iter(c for c in chars if c not in target)
    for layer in sorted(room):
        for _ in range(room[layer]):
            target[next(rest)] = layer
    moving, vacated = [], {layer: [] for layer in capacity}
    for key in slots:
        if target[key.char] != key.layer:
            moving.append(key.char)
            vacated[key.layer].append(key)
    moving.sort(key=lambda c: (-freq(c), c))
    for layer, keys in vacated.items():
        keys.sort(key=lambda k: (k.base_cost, k.row != k.home_row, k.position_id))
    for char in moving:
        vacated[target[char]].pop(0).char = char
    return layout


def _slot_key(key) -> bool:
    # thumb-клавіші (row 3 на спліті) — модифікатори, не для літер
    return key.finger.value != 5


def is_filler(char: str) -> bool:
    return len(char) == 1 and FILLER_BASE <= ord(char) < FILLER_BASE + MAX_ENGINE_CHARS


def fill_empty(layout: Layout) -> Layout:
    """Порожні місця шарів (у файлі — без символу) -> заповнювачі: туди знову можна класти літеру."""
    used = {k.char for k in layout.keys if k.char}
    free = (chr(FILLER_BASE + i) for i in range(MAX_ENGINE_CHARS) if chr(FILLER_BASE + i) not in used)
    budget = MAX_ENGINE_CHARS - len(used)
    for key in layout.keys:
        if key.layer and not key.char and _slot_key(key) and budget > 0:
            key.char, key.is_frozen = next(free), False
            budget -= 1
    return layout


def strip_fillers(layout: Layout) -> Layout:
    for key in layout.keys:
        if is_filler(key.char):
            key.char = ""
    return layout


def personal_setup(geometry_name: str, personal: Personal):
    """(layout, moves, derived_geometry) для оптимізатора: стартова розкладка
    режиму, перенесена на геометрію під руку, і персональні ваги."""
    from config.main_config import STATISTIC, geometry_config, load_moves, start_layout
    source = start_layout(geometry_name)
    derived = derive_geometry(geometry_config(geometry_name), personal.hand, geometry_name,
                              len(movable_chars(source)))
    layout = fit_chars(build_layout(derived), source, STATISTIC["unigrams"], derived)
    moves = layer_moves(personal_moves(load_moves(geometry_name), personal, geometry_name), derived)
    return layout, moves, derived
