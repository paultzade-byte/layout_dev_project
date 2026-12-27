"""Config-driven movement scoring for keyboard layouts.

The scorer detects events from physical keys and applies the numeric policy in
``config/moves.yaml``.  Lower scores represent easier layouts.

PERFORMANCE NOTE
-----------------
There are two very different costs hiding in this file:

1. Turning the statistics dict (``config/statistic.json`` — thousands of
   bigrams/trigrams/skipgrams) into index arrays. This is a pure-Python loop
   over the whole corpus and is *expensive*. It only needs to happen ONCE per
   optimization run, because the statistics never change while SA is running.

2. Reading the *current* position/hand/finger of every character. This is
   cheap (O(number of characters), ~30-40), because it only touches the
   layout, not the corpus. It has to happen on every mutation, because that's
   exactly what a mutation changes.

The old version mixed these two together inside ``score_from_statistics`` and
``calculate_total_penalty`` (called fresh every SA iteration), so cost #1 was
being paid on every single iteration instead of once. That's what made NumPy
vectorization a no-op in practice: the vectorized math was fast, but it was
preceded by a full corpus-sized Python loop every time.

``MovementScoringEngine`` now exposes:

- ``prepare_statistics(statistics)`` — call once, does the expensive part.
- ``update_layout(layout_keys)`` — call on every mutation, cheap.
- ``score()`` — pure NumPy, uses whatever was cached by the two calls above.

Для SA — delta-оцінка: ``load(keys)`` рахує розкладку повністю і кешує
внесок кожної n-грами; ``try_layout(keys)`` перераховує лише n-грами з
переміщеними літерами; ``accept()`` робить кандидата новою базою. Внески
бі/три/скіп-грам беруться з таблиць за кортежами позицій, побудованих у
``__init__`` з ``moves`` — тому ``moves`` після створення engine не міняти.

``score_from_statistics(statistics)`` and ``calculate_total_penalty(...)`` are
kept as slow, self-contained convenience wrappers for one-off scoring (tests,
scripts) — they rebuild everything from scratch every call, same as before.
Do NOT use them inside a hot loop.
"""

import math
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Tuple
import numpy as np

import yaml

from core import kernels
from core.models import Finger, Key, Layout, ScoreMetrics

# Скомпільовані ядра delta-оцінки (core/kernels.py), якщо є numba.
# LAYOUT_NO_NUMBA=1 — примусово NumPy-шлях (порівняння, діагностика).
USE_KERNELS = kernels.AVAILABLE and os.environ.get("LAYOUT_NO_NUMBA") != "1"


# Символи, які не оцінюються ніколи, навіть якщо стоять на розкладці.
# Enter: частота '\n' у корпусі неадекватна (Telegram-новини, чати,
# розмовний стиль у книжках — переноси довільні), рішення автора 2026-11-14.
UNSCORED_CHARS = frozenset({"\n"})


_REQUIRED_MOVES_SCHEMA = {
    "base_effort": {
        "row_multiplier": ("top", "home_row", "bottom", "other"),
        "finger_multiplier": ("pinky", "ring", "middle", "index", "thumb"),
        "column_multiplier": ("home_col", "col_index", "col_pinky", "other"),
    },
    # None = числовий лист; tuple = вкладена секція з числовими листами
    "same_finger": {
        "same_key": None,
        "lateral": None,
        "lateral_pinky": None,
        "diagonal_down": None,
        "diagonal_up": None,
        "vertical": None,
        "skip_row": {
            "max": None,
            "ratio": ("pinky", "ring", "middle", "index"),
        },
    },
    "roll": ("inward", "outward", "awkward"),
    "roll_rows": ("natural_arc", "bottom_step", "row_skip", "drop_jump"),
    "row_shape": (
        "ring_over_middle", "pinky_over_ring", "pinky_over_middle",
        "pinky_over_index", "index_over_middle", "index_over_ring", "curl_ratio",
        "ring_curl_ratio", "curl_keeps_bonus",
    ),
    "stretch": ("per_column",),
    "hand": ("left_mult", "right_mult"),
    "hand_runs": ("single", "balanced", "overload", "overload_step"),
    "finger_load": {
        "cap": ("pinky", "ring", "middle", "index"),
        "over_cap": None,
    },
    "finger_alternation": (
            "brother_finger", "nextdoor_finger", "foreign_finger",
            "ring_pinky_crash", "ring_pinky_roll", "thumb_mult",
        ),
}

_FINGER_PAIR_CATEGORY = {
    frozenset({Finger.RING.value, Finger.MIDDLE.value }): "brother_finger",
    frozenset({Finger.MIDDLE.value, Finger.INDEX.value }): "brother_finger",
    frozenset({Finger.PINKY.value, Finger.MIDDLE.value }): "nextdoor_finger",
    frozenset({Finger.RING.value, Finger.INDEX.value }): "nextdoor_finger",
    frozenset({Finger.PINKY.value, Finger.INDEX.value }): "foreign_finger",
    frozenset({Finger.PINKY.value, Finger.RING.value }): "ring_pinky_crash",

}
# (верхній палець, нижній) -> вага row_shape; той самий перелік, що в _scissor_mult
_SCISSOR_LEAF = {
    (Finger.RING.value, Finger.MIDDLE.value): "ring_over_middle",
    (Finger.PINKY.value, Finger.RING.value): "pinky_over_ring",
    (Finger.PINKY.value, Finger.MIDDLE.value): "pinky_over_middle",
    (Finger.PINKY.value, Finger.INDEX.value): "pinky_over_index",
    (Finger.INDEX.value, Finger.MIDDLE.value): "index_over_middle",
    (Finger.INDEX.value, Finger.RING.value): "index_over_ring",
}


def load_moves_config(path: str | Path) -> Dict[str, Any]:
    """Load and validate the numeric movement-policy YAML file."""
    with Path(path).open(encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file)
    return validate_moves_config(config)


# Необов'язкові секції: перевіряються, лише якщо є у файлі (старі пресети без них працюють).
# layers — потрібна лише розкладкам з шарами (Key.layer > 0, core/hand_profile.py).
_OPTIONAL_MOVES_SCHEMA = {
    "layers": ("press_mult", "switch"),
}


def validate_moves_config(config: Any) -> Dict[str, Any]:
    """Reject incomplete or non-numeric policies before scoring starts."""
    if not isinstance(config, dict) or config.get("version") != 1:
        raise ValueError("moves config must be a mapping with version: 1")

    _validate_section(config, _REQUIRED_MOVES_SCHEMA, "")
    optional = {name: spec for name, spec in _OPTIONAL_MOVES_SCHEMA.items() if name in config}
    _validate_section(config, optional, "")
    return config


def _validate_section(value: Any, spec: Any, path: str) -> None:
    """spec: dict -> секція з іменованими полями, tuple -> секція з числовими
    листами, None -> одне числове значення."""
    if spec is None:
        if not _is_finite_number(value):
            raise ValueError(f"moves config value '{path}' must be a finite number")
        return
    if not isinstance(value, dict):
        raise ValueError(f"moves config section '{path}' must be a mapping")
    if isinstance(spec, tuple):
        _validate_numeric_values(value, spec, path)
        return
    for name, sub_spec in spec.items():
        _validate_section(value.get(name), sub_spec, f"{path}.{name}" if path else name)

def _validate_numeric_values(values: Dict[str, Any], names: Tuple[str, ...], path: str) -> None:
    for name in names:
        value = values.get(name)
        if not _is_finite_number(value):
            raise ValueError(f"moves config value '{path}.{name}' must be a finite number")


def _is_finite_number(value: Any) -> bool:
    """Число, але не bool і не NaN/inf (YAML .nan / .inf ламають усі штрафи)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:   # int, більший за float (10**400), — теж не скінченне для штрафів
        return False

def calculate_total_penalty(
    layout: Layout,
    statistics: Dict[str, Any],
    moves_config: Optional[Dict[str, Any]] = None,
) -> float:
    """Slow, self-contained one-off scorer. Rebuilds everything from scratch.

    Fine for tests/scripts/one-shot calls. Do NOT call this inside an SA loop —
    use a single long-lived ``MovementScoringEngine`` with ``prepare_statistics``
    + ``update_layout`` + ``score`` instead (see ``LayoutOptimizerSA``).
    """
    if moves_config is None:
        from config.paths import CONFIG_DIR
        moves_config = load_moves_config(CONFIG_DIR / "moves.yaml")
    engine = MovementScoringEngine(layout.keys, moves_config)
    engine.prepare_statistics(statistics)
    return engine.score().total_penalty / 1000000000


class _Family(NamedTuple):
    """Сімейство n-грам з однаковим правилом оцінки."""
    keys: np.ndarray           # (k, N) char-індекси (транспоновано) або (N,) маски літер
    weight: np.ndarray         # (N,) частоти
    code: Callable             # keys -> код (позицій або рук) для таблиць
    tables: Dict[str, np.ndarray]  # поле ScoreMetrics -> штраф за одиницю частоти
    total: np.ndarray          # сума tables
    masks: np.ndarray          # (N,) uint64: біт c — літера c є в n-грамі
    by_hand: bool              # залежить лише від рук літер (hand_runs)
    by_char: Tuple[np.ndarray, ...]  # [c] -> відсортовані індекси n-грам з літерою c
    scratch: np.ndarray        # (N,) bool, завжди False між викликами — для об'єднання by_char
    kind: str                  # "position" / "hand" / "same_hand" — яке ядро (core/kernels.py)
    indptr: np.ndarray         # by_char у форматі CSR для ядер
    indices: np.ndarray
    sub_buf: np.ndarray        # (N,) int64 — буфер ядра для індексів n-грам
    new_buf: np.ndarray        # (N,) float64 — буфер ядра для нових внесків


# Розбір слів корпусу (~1.5 с) залежить лише від слів і нумерації літер, не від ваг: зміна сили пальця,
# повзунків чи Start з тими самими літерами беруть готове. Ключ слів — сам словник (`is`): після
# розбору його не змінюють. Останні кілька — бо режими перемикають туди й назад.
_WORD_CACHE_MAX = 4
_word_cache: List[tuple] = []


def _word_counters(words: Dict[str, float], char_to_idx: Dict[str, int]):
    """({inner2, first2, last2, inner3..5: {індекси літер: частота}}, сума частот слів). Лише читати."""
    chars = tuple(char_to_idx.items())
    for entry in list(_word_cache):
        if entry[0] is words and entry[1] == len(words) and entry[2] == chars:
            return entry[3]
    counters: Dict[str, Dict[Tuple[int, ...], float]] = {
        name: {} for name in ("inner2", "first2", "last2", "inner3", "inner4", "inner5")
    }

    def add(name, ids, freq):
        bucket = counters[name]
        bucket[ids] = bucket.get(ids, 0.0) + freq

    total = 0.0
    for word, freq in words.items():
        if len(word) < 2 or not UNSCORED_CHARS.isdisjoint(word):
            continue
        ids = [char_to_idx.get(ch) for ch in word]
        if None in ids:
            continue
        total += freq
        add("first2", tuple(ids[:2]), freq)
        add("last2", tuple(ids[-2:]), freq)
        for n in (2, 3, 4, 5):
            for i in range(len(ids) - n + 1):
                add(f"inner{n}", tuple(ids[i:i + n]), freq)
    result = counters, total
    _word_cache.append((words, len(words), chars, result))
    del _word_cache[:-_WORD_CACHE_MAX]
    return result


class MovementScoringEngine:
    def __init__(self, layout_keys: List[Key], moves_config: Dict[str, Any]):
        self.moves = validate_moves_config(moves_config)

        # Vocabulary: the SET of chars never changes during optimization —
        # only WHICH position each char sits at changes. So the char->index
        # mapping is fixed for the engine's whole lifetime.
        # Унікальні: на звичайній клавіатурі дві клавіші "Shft" (role: mod) —
        # з дублем частина char-масивів лишалась неініціалізованою.
        # За абеткою — щоб нумерація не залежала від місць літер (кеш _word_counters після перестановок).
        self.chars = sorted({key.char for key in layout_keys if key.char})
        self.char_to_idx = {c: i for i, c in enumerate(self.chars)}
        n = len(self.chars)

        # Геометрія фізичних позицій (не змінюється). Позиції нумеруються
        # щільно 0..P-1 у порядку layout_keys.
        self._pos_index = {key.position_id: i for i, key in enumerate(layout_keys)}
        self._pos = SimpleNamespace(
            row=np.array([key.row for key in layout_keys], dtype=np.int64),
            home_row=np.array([key.home_row for key in layout_keys], dtype=np.int64),
            col=np.array([key.col for key in layout_keys], dtype=np.int64),
            # фізична позиція по горизонталі в одиницях клавіші: на спліті = col,
            # на звичайній — зі зсувом ряду (стаггер 0 / 0.25 / 0.75)
            x=np.array([key.x for key in layout_keys], dtype=np.float64),
            home_col=np.array([key.home_col for key in layout_keys], dtype=np.int64),
            hand=np.array([key.hand.value == "right" for key in layout_keys], dtype=np.int8),  # 0 = ліва, 1 = права
            finger=np.array([key.finger.value for key in layout_keys], dtype=np.int64),
            base_cost=np.array([key.base_cost for key in layout_keys], dtype=np.float64),
            layer=np.array([key.layer for key in layout_keys], dtype=np.int64),
            # чия клавіша, якщо її палець вимкнено (Finger.value); 0 — рідна
            covers=np.array([key.covers.value if key.covers else 0 for key in layout_keys], dtype=np.int64),
        )
        # Шари (однією рукою / без пальця — core/hand_profile.py): та сама фізична клавіша
        # з утриманою клавішею шару. Без шарів — жодних нових полів і внесків.
        self._layered = bool((self._pos.layer > 0).any())
        if self._layered and "layers" not in self.moves:
            raise ValueError("layout has layer keys, but moves config has no 'layers' section")

        # Per-char geometry arrays. These DO depend on current positions,
        # so they get refreshed by update_layout() — cheaply (O(n) here).
        self.position = np.empty(n, dtype=np.int64)  # щільний індекс позиції
        self.row = np.empty(n, dtype=np.int64)
        self.col = np.empty(n, dtype=np.int64)
        self.home_row = np.empty(n, dtype=np.int64)
        self.home_col = np.empty(n, dtype=np.int64)
        self.hand = np.empty(n, dtype=np.int8)  # 0 = ліва, 1 = права
        self.finger = np.empty(n, dtype=np.int64)
        self.base_cost = np.empty(n, dtype=np.float64)
        # біт літери для масок n-грам (hand_runs); 36 літер вміщаються в 64 біти
        if n > 64:
            raise ValueError("hand_runs masks support at most 64 chars")
        self._char_bits = np.left_shift(np.uint64(1), np.arange(n, dtype=np.uint64))

        col_cfg = self.moves["base_effort"]["column_multiplier"]
        # індекс 0 -> flag=0 (розтяг) -> "col_index"; індекс 1 -> flag=1 (домашня) -> "home_col";
        # дотична колонка мізинця -> "col_pinky" (див. _position_effort)
        self._column_mult_by_flag = np.array(
            [col_cfg["col_index"], col_cfg["home_col"], col_cfg["other"]], dtype=np.float64
        )
        self._column_mult_pinky = col_cfg["col_pinky"]
        # Small lookup tables derived from moves_config only (never change).
        finger_mult = self.moves["base_effort"]["finger_multiplier"]
        # index by Finger.value (1..5); index 0 unused.
        self._finger_mult_by_value = np.zeros(6, dtype=np.float64)
        for finger in Finger:
            self._finger_mult_by_value[finger.value] = finger_mult[
                self._get_finger_name(finger.value)
            ]

        # SFS ratio по Finger.value; thumb перескоків не має -> 0
        skip_ratio = self.moves["same_finger"]["skip_row"]["ratio"]
        self._skip_ratio_by_value = np.zeros(6, dtype=np.float64)
        for finger in (Finger.PINKY, Finger.RING, Finger.MIDDLE, Finger.INDEX):
            self._skip_ratio_by_value[finger.value] = skip_ratio[self._get_finger_name(finger.value)]

        # Ліміт навантаження пальця (частка всіх натискань) по Finger.value;
        # thumb не обмежується -> 1.0
        load_cap = self.moves["finger_load"]["cap"]
        self._load_cap_by_value = np.ones(6, dtype=np.float64)
        for finger in (Finger.PINKY, Finger.RING, Finger.MIDDLE, Finger.INDEX):
            self._load_cap_by_value[finger.value] = load_cap[self._get_finger_name(finger.value)]
        # Необов'язково (персональний профіль, сила пальця — core/personal.py): множник ліміту
        # окремо для кожної руки, {"left": {"pinky": 1.4, ...}, "right": {...}}; слот = рука * 6 + палець
        self._load_scale = np.ones(12, dtype=np.float64)
        hand_scale = self.moves["finger_load"].get("hand_scale")
        if hand_scale is not None:
            for h, hand_name in enumerate(("left", "right")):
                for finger in (Finger.PINKY, Finger.RING, Finger.MIDDLE, Finger.INDEX):
                    name = self._get_finger_name(finger.value)
                    value = (hand_scale.get(hand_name) or {}).get(name, 1.0)
                    if not _is_finite_number(value) or value <= 0:
                        raise ValueError(f"moves config value 'finger_load.hand_scale.{hand_name}.{name}' "
                                         "must be a positive finite number")
                    self._load_scale[h * 6 + finger.value] = value

        # finger alternation
        finger_alt_cfg = self.moves["finger_alternation"]
        self._finger_alt_mult = np.ones((6, 6), dtype=np.float64)
        for a in range (1, 6):
            for b in range(1, 6):
                if a == b:
                    continue
                if a == Finger.THUMB.value or b == Finger.THUMB.value:
                    self._finger_alt_mult[a, b] = finger_alt_cfg["thumb_mult"]
                else:
                    category = _FINGER_PAIR_CATEGORY.get(frozenset({a, b}))
                    if category is None:
                        raise ValueError(f"finger_alternation: no category for pair ({a}, {b}")
                    self._finger_alt_mult[a, b] = finger_alt_cfg[category]

        # "Ножиці" (row_shape): вага за пару (верхній палець, нижній палець),
        # якщо коротший палець стоїть вище за довший. Thumb не бере участі.
        shape_cfg = self.moves["row_shape"]
        self._scissor_mult = np.zeros((6, 6), dtype=np.float64)
        for upper, lower, name in (
            (Finger.RING, Finger.MIDDLE, "ring_over_middle"),
            (Finger.PINKY, Finger.RING, "pinky_over_ring"),
            (Finger.PINKY, Finger.MIDDLE, "pinky_over_middle"),
            (Finger.PINKY, Finger.INDEX, "pinky_over_index"),
            (Finger.INDEX, Finger.MIDDLE, "index_over_middle"),
            (Finger.INDEX, Finger.RING, "index_over_ring"),
        ):
            self._scissor_mult[upper.value, lower.value] = shape_cfg[name]

        # Внесок бі/три/скіп-грами залежить лише від позицій її літер, тому
        # штраф за одиницю частоти рахується наперед для кожного кортежу
        # позицій (P^2 / P^3) — тими самими *_terms, що описують модель.
        # Оцінка далі = таблиця[код позицій] * частота.
        self._pos_effort = self._position_effort(self._pos)
        self._closeness_weight, self._closeness_cost = self._closeness_table(layout_keys)
        self._pos_slot = self._pos.hand.astype(np.int64) * 6 + self._pos.finger  # палець з рукою, 0..11
        self._load_cap = np.zeros(12)
        self._position_tables = {
            "bigrams": self._build_position_tables(self._bigram_terms, 2),
            "trigrams": self._build_position_tables(self._trigram_terms, 3),
            "skipgrams": self._build_position_tables(self._skipgram_terms, 2),
        }

        self.update_layout(layout_keys)

        # Statistics-derived index arrays — expensive to build, so they are
        # cached and only rebuilt when prepare_statistics() is called again.
        self._families: Dict[str, _Family] = {}
        self._unigram_idx: Optional[np.ndarray] = None
        self._unigram_weight: Optional[np.ndarray] = None
        self._word_total = 0.0
        self._hand_run_const = 0.0
        self._edge_weight: Optional[np.ndarray] = None
        self._statistics_prepared = False

        # Delta-стан (load / try_layout / accept): внесок кожної n-грами для
        # завантаженої розкладки; при мутації перераховуються лише n-грами
        # з переміщеними літерами.
        self._cost: Dict[str, np.ndarray] = {}
        self._loaded_position: Optional[np.ndarray] = None
        self._loaded_hand: Optional[np.ndarray] = None
        self._ngram_total = 0.0
        self._pending = None

    def _build_position_tables(self, terms, k: int) -> Dict[str, np.ndarray]:
        """{поле ScoreMetrics: штраф за одиницю частоти} для всіх P^k
        кортежів позицій; індекс — код позицій (див. _position_code)."""
        p = len(self._pos.row)
        idx = np.indices((p,) * k).reshape(k, -1)
        return terms(self._pos, idx, np.ones(idx.shape[1]))

    # -----------------------------------------------------------
    # Expensive, one-time-per-run setup
    # -----------------------------------------------------------

    def prepare_statistics(self, statistics: Dict[str, Any]) -> "MovementScoringEngine":
        """Convert the statistics dict into cached index arrays.

        This is the part that walks the whole corpus (thousands of entries)
        with a plain Python loop, so it is deliberately NOT called from
        update_layout()/score(). Call it once per optimization run (or
        whenever the statistics themselves change, which they don't during
        a single SA run).
        """
        self._families = {}
        for name, n in (("bigrams", 2), ("trigrams", 3), ("skipgrams", 2)):
            idx, weight = self._prepare_ngram_arrays(statistics.get(name, {}), n)
            self._add_family(name, idx, self._char_masks(idx), weight, self._position_code,
                             self._position_tables[name], by_hand=False)

        uni_idx, uni_w = [], []
        for char, freq in statistics.get("unigrams", {}).items():
            if char in UNSCORED_CHARS:
                continue
            i = self.char_to_idx.get(char)
            if i is None:
                continue
            uni_idx.append(i)
            uni_w.append(freq)
        self._unigram_idx = np.array(uni_idx, dtype=np.int64)
        self._unigram_weight = np.array(uni_w, dtype=np.float64)
        self._load_cap = np.tile(self._load_cap_by_value, 2) * self._load_scale * self._unigram_weight.sum()

        self._prepare_word_ngrams(statistics.get("words", {}))
        self._edge_weight = self._word_edges(statistics.get("words", {}))

        self._loaded_position = None
        self._statistics_prepared = True
        return self

    def _add_family(self, name, keys, masks, weight, code, tables, by_hand) -> None:
        if len(weight) == 0:
            return
        # Інвертований індекс «літера -> n-грами»: try_layout бере n-грами
        # переміщених літер без сканування масок усіх ~59k n-грам.
        by_char = tuple(np.flatnonzero((masks & bit) != 0) for bit in self._char_bits)
        self._families[name] = _Family(
            keys, weight, code, tables, sum(tables.values()), masks, by_hand, by_char,
            np.zeros(len(weight), dtype=bool),
            {"_position_code": "position", "_hand_code": "hand",
             "_same_hand_code": "same_hand"}[code.__name__],
            *kernels.csr(by_char),
            np.empty(len(weight), dtype=np.int64), np.empty(len(weight), dtype=np.float64),
        )

    def _char_masks(self, idx: np.ndarray) -> np.ndarray:
        return np.bitwise_or.reduce(self._char_bits[idx], axis=0)

    def _prepare_word_ngrams(self, words: Dict[str, float]) -> None:
        """Баланс альтернації рук по словах.

        Слово розбивається на серії — підряд натискання однією рукою
        ("берилій" цілком однією рукою = одна серія з 7). Ідеал — серії по
        2-3 (2-2, 3-3, 2-3...): лишають місце для перекатів і не
        перевантажують руку. Штраф за серію:
          1     -> single (пінбол L-R-L), лише всередині слова: одиночна
                   літера на краю слова не є пінболом
          2..3  -> balanced
          4+    -> overload + (довжина - 4) * overload_step

        Без циклу по серіях — через вікна. Серія довжини n містить n-3 вікон
        "4 підряд однією рукою" і n-4 вікон "5 підряд", тому:
          кількість серій 4+   = C4 - C5
          сума (n - 4) по ним  = C5
        Пінбол = вікно з 3, де середня літера іншою рукою, ніж обидві сусідні
        (вони тоді гарантовано існують, тобто серія всередині слова).
        Усього серій = кількість слів + змін руки всередині слів.
        Серії 2-3 = усі - (4+) - пінбол - одиночні на краях слова.

        Підставивши все, штраф лінійний за частотами n-грам:
          константа (_hand_run_constant)
          + сума по n-грамах w * coef, якщо n-грама спрацьовує (одна рука /
            зміна руки / пінбол).
        Тому слова розкладаються на агреговані унікальні n-грами (у ~10
        разів дешевше за матрицю слів):
          inner2 — усі пари всередині слова (зміни руки)
          first2 / last2 — перша / остання пара слова (одиночні серії на краю)
          inner3 / inner4 / inner5 — вікна з 3 / 4 / 5 літер
        Слова з символами, яких немає на розкладці, пропускаються.
        """
        counters, self._word_total = _word_counters(words, self.char_to_idx)

        cfg = self.moves["hand_runs"]
        balanced = cfg["balanced"]
        # Пари і вікна 4-5 залежать лише від того, чи всі літери на одній руці
        # (same). Зміна руки в парі = 1 - same, тож balanced * w * switch =
        # balanced * w - balanced * w * same: перша частина — константа, друга
        # разом з вікнами 4-5 — одне сімейство "набір літер -> вага" (same).
        same_coef = {
            "inner2": -balanced,                                         # +серія на кожну зміну руки
            "first2": balanced,                                          # одиночна на краю слова
            "last2": balanced,
            "inner4": cfg["overload"] - balanced,                        # C4
            "inner5": balanced - cfg["overload"] + cfg["overload_step"], # C5
        }
        self._hand_run_const = balanced * self._word_total
        by_set: Dict[int, float] = {}
        for name, coef in same_coef.items():
            for ids, freq in counters[name].items():
                if name in ("inner2", "first2", "last2"):
                    self._hand_run_const -= coef * freq
                mask = 0
                for c in ids:
                    mask |= 1 << c
                by_set[mask] = by_set.get(mask, 0.0) + coef * freq
        masks = np.array(list(by_set.keys()), dtype=np.uint64)
        self._add_family(
            "words_same_hand", masks, masks, np.array(list(by_set.values()), dtype=np.float64),
            self._same_hand_code, {"hand_run_penalty": np.array([0.0, 1.0])}, by_hand=True,
        )

        # Пінбол залежить від порядку рук (010 / 101) — бітовий код рук.
        bucket = counters["inner3"]
        idx = np.ascontiguousarray(np.array(list(bucket.keys()), dtype=np.int64).reshape(-1, 3).T)
        pinball = np.zeros(8)
        pinball[[0b010, 0b101]] = cfg["single"] - balanced
        self._add_family(
            "words_pinball", idx, self._char_masks(idx),
            np.array(list(bucket.values()), dtype=np.float64),
            self._hand_code, {"hand_run_penalty": pinball}, by_hand=True,
        )

    def _prepare_ngram_arrays(self, ngrams: Dict[str, float], n: int):
        """-> (idx (n, N) char-індекси, weight (N,)). idx транспоновано: кожна
        позиція n-грами — суцільний масив, щоб коди збиралися поелементно."""
        rows, w = [], []
        for ngram, freq in ngrams.items():
            if len(ngram) != n or not UNSCORED_CHARS.isdisjoint(ngram):
                continue
            ids = [self.char_to_idx.get(ch) for ch in ngram]
            if None in ids:
                continue
            rows.append(ids)
            w.append(freq)
        idx = np.array(rows, dtype=np.int64).reshape(-1, n)
        return np.ascontiguousarray(idx.T), np.array(w, dtype=np.float64)

    # -----------------------------------------------------------
    # Cheap, per-mutation update
    # -----------------------------------------------------------

    def update_layout(self, layout_keys: List[Key]) -> "MovementScoringEngine":
        """Refresh per-char geometry after a mutation. O(number of chars).

        IMPORTANT: the set of chars in ``layout_keys`` must be exactly the
        vocabulary this engine was built with — mutations may move chars
        between positions, but must not introduce or remove chars.
        """
        char_to_idx = self.char_to_idx
        pos_index = self._pos_index
        for key in layout_keys:
            if key.char:
                self.position[char_to_idx[key.char]] = pos_index[key.position_id]
        pos = self._pos
        self.row = pos.row[self.position]
        self.home_row = pos.home_row[self.position]
        self.col = pos.col[self.position]
        self.home_col = pos.home_col[self.position]
        self.hand = pos.hand[self.position]
        self.finger = pos.finger[self.position]
        self.base_cost = pos.base_cost[self.position]
        self._hand64 = self.hand.astype(np.int64)
        self._right_mask = np.bitwise_or.reduce(self._char_bits[self.hand == 1])
        return self

    def _position_code(self, idx: np.ndarray) -> np.ndarray:
        """Код кортежу позицій n-грами: p1*P^(k-1) + ... + pk."""
        p = len(self._pos.row)
        code = self.position[idx[0]]
        for j in range(1, idx.shape[0]):
            code = code * p + self.position[idx[j]]
        return code

    def _same_hand_code(self, masks: np.ndarray) -> np.ndarray:
        """1, якщо всі літери n-грами (маска по char-індексах) на одній руці."""
        right = self._right_mask
        return (((masks & right) == 0) | ((masks & ~right) == 0)).astype(np.int64)

    def _hand_code(self, idx: np.ndarray) -> np.ndarray:
        """Бітовий код рук n-грами: біт j = рука j-ї літери."""
        hand = self._hand64
        code = hand[idx[0]]
        for j in range(1, idx.shape[0]):
            code = code | (hand[idx[j]] << j)
        return code

    # -----------------------------------------------------------
    # Scoring — pure NumPy, no Python-level loop over the corpus
    # -----------------------------------------------------------

    def _require_statistics(self) -> None:
        if not self._statistics_prepared:
            raise RuntimeError(
                "prepare_statistics() must be called at least once before score()"
            )

    def score(self) -> ScoreMetrics:
        """Fast path: score the layout currently loaded via update_layout(),
        against the statistics currently cached via prepare_statistics().
        Повна розбивка по компонентах; для SA-циклу — load/try_layout.
        """
        self._require_statistics()
        metrics = ScoreMetrics()
        metrics.base_effort, metrics.finger_load_penalty, metrics.closeness_penalty = self._unigram_terms()
        metrics.hand_run_penalty = self._hand_run_constant()
        metrics.layer_penalty = self._layer_edge()
        for fam in self._families.values():
            code = fam.code(fam.keys)
            for field, table in fam.tables.items():
                # не np.dot: багатопотоковий BLAS під обмеженням CPU у рази повільніший
                setattr(metrics, field, getattr(metrics, field) + float((table[code] * fam.weight).sum()))

        metrics.total_penalty = sum((
            metrics.base_effort, metrics.sfb_penalty, metrics.sfs_penalty,
            metrics.double_tap_penalty, metrics.oht_inward_penalty,
            metrics.oht_outward_penalty, metrics.oht_awkward_penalty,
            metrics.hand_run_penalty, metrics.finger_load_penalty,
            metrics.skipgram_same_finger_penalty, metrics.skipgram_same_hand_penalty,
            metrics.finger_alternation_penalty, metrics.roll_row_penalty,
            metrics.row_shape_penalty, metrics.stretch_penalty, metrics.closeness_penalty,
            metrics.layer_penalty,
        ))
        return metrics

    def per_char_penalty(self) -> Dict[str, float]:
        """Штраф поточної розкладки, розкладений по літерах (теплова мапа
        «Незручність», core/heat.py). Внесок n-грами ділиться порівну між її
        різними літерами; навантаження пальця понад ліміт — між літерами цього
        пальця пропорційно частоті. Сталу частину hand_runs (не залежить від
        розкладки) не розкладаємо: сума = total_penalty - стала."""
        self._require_statistics()
        out = np.zeros(len(self.chars), dtype=np.float64)
        idx = self._unigram_idx
        if idx is not None and len(idx):
            pos = self.position[idx]
            weight = self._unigram_weight
            np.add.at(out, idx, self._pos_effort[pos] * weight)
            slot = self._pos_slot[pos]
            load = np.bincount(slot, weights=weight, minlength=12)
            over = self.moves["finger_load"]["over_cap"] * np.maximum(load - self._load_cap, 0.0)
            share = np.divide(over, load, out=np.zeros_like(over), where=load > 0)
            np.add.at(out, idx, share[slot] * weight)
            if self._closeness_cost is not None:
                np.add.at(out, idx, self._closeness_weight * self._closeness_cost[idx, pos] * weight)
        if self._edge_weight is not None:   # межі слів з літерою шару — цілком цій літері
            out += self._edge_cost()
        for fam in self._families.values():
            contrib = fam.total[fam.code(fam.keys)] * fam.weight
            per_letter = contrib / np.maximum(np.bitwise_count(fam.masks), 1)
            for c, ngrams in enumerate(fam.by_char):
                if len(ngrams):
                    out[c] += per_letter[ngrams].sum()
        return {char: float(out[i]) for i, char in enumerate(self.chars)}

    def ngram_penalty(self, name: str = "bigrams", top: int = 200) -> List[Tuple[str, float]]:
        """Найдорожчі n-грами сімейства (bigrams / trigrams / skipgrams) для поточної
        розкладки: [(n-грама, внесок у штраф)], за спаданням; внесок = частота × штраф
        за одиницю частоти. Для тренажера (режим «Поєднання»)."""
        self._require_statistics()
        fam = self._families.get(name)
        if fam is None or fam.keys.ndim != 2:
            return []
        contrib = fam.total[fam.code(fam.keys)] * fam.weight
        best = np.argsort(-contrib)[:top]
        return [("".join(self.chars[i] for i in fam.keys[:, j]), float(contrib[j]))
                for j in best if contrib[j] > 0]

    def score_from_statistics(self, statistics: Dict[str, Any]) -> ScoreMetrics:
        """Slow, self-contained convenience path for one-off calls (tests,
        scripts). Re-does the expensive statistics prep every call — do not
        use this inside the SA loop.
        """
        self.prepare_statistics(statistics)
        return self.score()

    # -----------------------------------------------------------
    # Delta-оцінка для SA: load -> (try_layout -> accept?)*
    # -----------------------------------------------------------

    def load(self, layout_keys: List[Key]) -> float:
        """Повністю оцінює розкладку і запам'ятовує внесок кожної n-грами —
        база для try_layout. Повертає total_penalty."""
        self._require_statistics()
        self.update_layout(layout_keys)
        self._cost = {
            name: fam.total[fam.code(fam.keys)] * fam.weight
            for name, fam in self._families.items()
        }
        self._loaded_position = self.position.copy()
        self._loaded_hand = self.hand.copy()
        self._ngram_total = sum(float(c.sum()) for c in self._cost.values())
        self._pending = None
        return sum(self._unigram_terms()) + self._layer_edge() + self._hand_run_constant() + self._ngram_total

    def try_layout(self, layout_keys: List[Key]) -> float:
        """total_penalty кандидата, рахуючи заново лише n-грами з літерами,
        що змінили позицію (для hand_runs — руку) відносно load()/accept().
        Кеш не змінюється, поки не викликано accept(). Після try_layout
        геометрія (row, hand, ...) відповідає кандидату."""
        if self._loaded_position is None:
            raise RuntimeError("load() must be called before try_layout()")
        self.update_layout(layout_keys)
        moved = self.position != self._loaded_position
        moved_chars = np.flatnonzero(moved)
        moved_hand_chars = np.flatnonzero(moved & (self.hand != self._loaded_hand))
        global USE_KERNELS
        if USE_KERNELS:
            try:
                return self._try_kernels(moved_chars, moved_hand_chars)
            except Exception as error:  # компіляція не вдалась — далі NumPy
                USE_KERNELS = False
                print(f"numba kernels disabled: {type(error).__name__}: {error}")
        ngram_total = self._ngram_total
        changes = []
        for name, fam in self._families.items():
            chars = moved_hand_chars if fam.by_hand else moved_chars
            if len(chars) == 0:
                continue
            if len(chars) == 1:
                sub = fam.by_char[chars[0]]
            else:   # об'єднання без сортування; порядок той самий, що й flatnonzero по масках
                mark = fam.scratch
                for c in chars:
                    mark[fam.by_char[c]] = True
                sub = np.flatnonzero(mark)
                mark[sub] = False
            new = fam.total[fam.code(fam.keys[..., sub])] * fam.weight[sub]
            ngram_total += float(new.sum()) - float(self._cost[name][sub].sum())
            changes.append((name, sub, new))
        self._pending = (self.position.copy(), self.hand.copy(), changes, ngram_total)
        return sum(self._unigram_terms()) + self._layer_edge() + self._hand_run_constant() + ngram_total

    def _try_kernels(self, moved_chars: np.ndarray, moved_hand_chars: np.ndarray) -> float:
        """try_layout через скомпільовані ядра (core/kernels.py)."""
        ngram_total = self._ngram_total
        changes = []
        n_pos = len(self._pos.row)
        for name, fam in self._families.items():
            chars = moved_hand_chars if fam.by_hand else moved_chars
            if len(chars) == 0:
                continue
            args = (fam.indptr, fam.indices, chars, fam.scratch, fam.sub_buf, fam.new_buf,
                    fam.keys, fam.weight, fam.total, self._cost[name])
            if fam.kind == "position":
                m, delta = kernels.delta_position(*args, self.position, n_pos)
            elif fam.kind == "hand":
                m, delta = kernels.delta_hand(*args, self._hand64)
            else:
                m, delta = kernels.delta_same_hand(*args, self._right_mask)
            ngram_total += delta
            # без копій: буфери перепише лише наступний try_layout, а accept()
            # застосовує саме останній
            changes.append((name, fam.sub_buf[:m], fam.new_buf[:m]))
        self._pending = (self.position.copy(), self.hand.copy(), changes, ngram_total)
        return sum(self._unigram_terms()) + self._layer_edge() + self._hand_run_constant() + ngram_total

    def accept(self) -> None:
        """Робить останній try_layout базою для наступних."""
        if self._pending is None:
            raise RuntimeError("accept() without a preceding try_layout()")
        position, hand, changes, ngram_total = self._pending
        for name, sub, new in changes:
            self._cost[name][sub] = new
        self._loaded_position = position
        self._loaded_hand = hand
        self._ngram_total = ngram_total
        self._pending = None

    def _hand_run_constant(self) -> float:
        # частина hand_runs, що не залежить від розкладки (див. _prepare_word_ngrams)
        return self._hand_run_const

    def _closeness_table(self, layout_keys: List[Key]):
        """Необов'язкова секція moves `closeness` (повзунок «Близькість до
        ЙЦУКЕН», лише звичайна клавіатура):
            enabled: bool, weight: float, same_finger: 0..1,
            reference: {літера: position_id} — де літера стоїть на ЙЦУКЕН.
        Штраф за одиницю частоти: 0 — літера на своїй клавіші, same_finger —
        на іншій клавіші того самого пальця («палець пам'ятає»), 1 — інакше.
        -> (weight, таблиця [літера, позиція]) або (0.0, None)."""
        cfg = self.moves.get("closeness") or {}
        weight = float(cfg.get("weight", 0.0)) if cfg.get("enabled") else 0.0
        if not weight:
            return 0.0, None
        reference = cfg.get("reference") or {}
        same_finger = float(cfg.get("same_finger", 0.5))
        pos = self._pos
        cost = np.ones((len(self.chars), len(pos.row)), dtype=np.float64)
        for char, i in self.char_to_idx.items():
            ref = self._pos_index.get(reference.get(char))
            if ref is None:  # літери нема на ЙЦУКЕН (службові) — не штрафуємо
                cost[i] = 0.0
                continue
            cost[i, (pos.finger == pos.finger[ref]) & (pos.hand == pos.hand[ref])] = same_finger
            cost[i, ref] = 0.0
        return weight, cost

    def _word_edges(self, words: Dict[str, float]) -> Optional[np.ndarray]:
        """Шари: [літера] -> частота, з якою вона стоїть на межі слова (першою + останньою;
        однолітерне слово — обидва рази), у масштабі уніграм. Пробіл — на базовому шарі,
        тож літера шару на межі = перемикання шару (_layer_edge). Без шарів — None."""
        if not self._layered or self._unigram_weight is None or not len(self._unigram_weight):
            return None
        edges = np.zeros(len(self.chars), dtype=np.float64)
        letters = 0.0
        for word, freq in words.items():
            if not word or not UNSCORED_CHARS.isdisjoint(word):
                continue
            first, last = self.char_to_idx.get(word[0]), self.char_to_idx.get(word[-1])
            if first is None or last is None:
                continue
            edges[first] += freq
            edges[last] += freq
            letters += len(word) * freq
        if not letters:
            return None
        return edges * (self._unigram_weight.sum() / letters)

    def _layer_edge(self) -> float:
        """Межі слів з літерою шару: switch за кожну (+ space_hold, якщо цей шар тримає
        сам пробіл, moves layers.space_hold_layer). Частина layer_penalty."""
        if self._edge_weight is None:
            return 0.0
        return float(self._edge_cost().sum())

    def _edge_cost(self) -> np.ndarray:
        """[літера] -> її внесок у _layer_edge."""
        cfg = self.moves["layers"]
        layer = self._pos.layer[self.position]
        cost = np.where(layer > 0, cfg["switch"], 0.0)
        space_layer = int(cfg.get("space_hold_layer", 0) or 0)
        if space_layer:
            cost = cost + np.where(layer == space_layer, cfg.get("space_hold", 0.0), 0.0)
        return cost * self._edge_weight

    def _unigram_terms(self) -> Tuple[float, float, float]:
        """(base_effort, finger_load_penalty, closeness_penalty) — по ~36
        літерах, дешевше рахувати завжди повністю, ніж інкрементально."""
        idx = self._unigram_idx
        if idx is None or len(idx) == 0:
            return 0.0, 0.0, 0.0
        pos = self.position[idx]
        weight = self._unigram_weight
        base_effort = float((self._pos_effort[pos] * weight).sum())

        # Навантаження пальців: натискання понад ліміт (cap — частка від усіх)
        # штрафуються по over_cap кожне. Розподіляє роботу між пальцями, щоб
        # часті літери не збиралися на одному (напр. "а" на мізинці).
        load = np.bincount(self._pos_slot[pos], weights=weight, minlength=12)
        finger_load = float(
            self.moves["finger_load"]["over_cap"] * np.maximum(load - self._load_cap, 0.0).sum()
        )
        closeness = 0.0
        if self._closeness_cost is not None:
            closeness = self._closeness_weight * float((self._closeness_cost[idx, pos] * weight).sum())
        return base_effort, finger_load, closeness

    def _position_effort(self, g) -> np.ndarray:
        """base_effort за одиницю частоти для кожної позиції."""
        # чужа клавіша (палець вимкнено, бере сусід): колонка — як для її пальця, сила — слабшого з двох,
        # тож разом з reassign_cost у base_cost вона не дешевша, ніж була для свого пальця
        owner = np.where(g.covers > 0, g.covers, g.finger)
        # home_col: 0 = дотична колонка, 1 = домашня, інше (напр. 3 у thumb) -> "other"
        column_weight = self._column_mult_by_flag[np.minimum(g.home_col, 2)]
        column_weight = np.where(
            (g.home_col == 0) & (owner == Finger.PINKY.value), self._column_mult_pinky, column_weight
        )
        hand_weight = np.where(g.hand == 0, self.moves["hand"]["left_mult"], self.moves["hand"]["right_mult"])
        row_cfg = self.moves["base_effort"]["row_multiplier"]
        # необов'язкові (лише звичайна клавіатура): bottom_left — лівий нижній
        # ряд окремо (стаггер іде всупереч куту лівої кисті); number — цифровий
        # ряд (row -1, клавіша `)
        bottom = np.where(g.hand == 0, row_cfg.get("bottom_left", row_cfg["bottom"]), row_cfg["bottom"])
        row_weight = np.select(
            [g.row == 0, g.row == 1, g.row == 2, g.row == -1],
            [row_cfg["top"], row_cfg["home_row"], bottom, row_cfg.get("number", row_cfg["other"])],
            default=row_cfg["other"],
        )
        finger_weight = np.maximum(self._finger_mult_by_value[g.finger], self._finger_mult_by_value[owner])
        effort = g.base_cost * row_weight * column_weight * finger_weight * hand_weight
        if self._layered:   # клавіша на шарі: великий палець тримає шар — множник, як решта
            effort = effort * np.where(g.layer > 0, self.moves["layers"]["press_mult"], 1.0)
        return effort

    def _scissor_weight(self, g, idx1, idx2) -> np.ndarray:
        """Штраф "ножиць" за одиницю частоти для пари натискань (0 — форма
        нормальна). Однією рукою, різними пальцями, коротший палець вище
        довшого: вага пари x кількість рядів між ними; якщо верхній палець
        лише на домашньому (довший провалюється вниз) — x curl_ratio."""
        r1, r2 = g.row[idx1], g.row[idx2]
        f1, f2 = g.finger[idx1], g.finger[idx2]
        first_up = r1 < r2
        upper = np.where(first_up, f1, f2)
        lower = np.where(first_up, f2, f1)
        upper_row = np.minimum(r1, r2)
        mult = self._scissor_mult[upper, lower] * np.abs(r1 - r2)
        shape = self.moves["row_shape"]
        # безіменний над середнім — власний коефіцієнт (автор 2026-11-19:
        # «ма»/«ам» так само незручні, як «об»/«бо»)
        ring_middle = (upper == Finger.RING.value) & (lower == Finger.MIDDLE.value)
        curl = np.where(ring_middle, shape["ring_curl_ratio"], shape["curl_ratio"])
        mult = np.where(upper_row <= 0, mult, mult * curl)
        valid = (g.hand[idx1] == g.hand[idx2]) & (f1 != f2) & (r1 != r2) & (r1 <= 2) & (r2 <= 2)
        return np.where(valid, mult, 0.0)

    def _bigram_terms(self, g, idx, weight):
        idx1, idx2 = idx
        hand1, hand2 = g.hand[idx1], g.hand[idx2]
        finger1, finger2 = g.finger[idx1], g.finger[idx2]
        row1, row2 = g.row[idx1], g.row[idx2]
        col1, col2 = g.col[idx1], g.col[idx2]
        x1, x2 = g.x[idx1], g.x[idx2]
        dx = np.abs(x1 - x2)

        same_hand = hand1 == hand2
        same_finger = same_hand & (finger1 == finger2)

        # Чергування рук тут не оцінюється — його баланс рахує
        # _prepare_word_ngrams по цілих словах.

        # --- same finger: класифікація руху пальця між двома клавішами ---
        # row: 0 = верхній, 1 = домашній, 2 = нижній (більше = нижче)
        row_diff = np.abs(row1 - row2)
        # «та сама колонка» — фізично: на звичайній клавіатурі Й->Ф (зсув 0.25)
        # вертикаль, К->П... за відстанню; на спліті x = col, тобто як раніше
        same_col = dx <= 0.5

        sf_cfg = self.moves["same_finger"]
        # Одна клавіша двічі ("нн") — палець не переміщується, це не SFB.
        same_key_mask = same_finger & (row_diff == 0) & same_col
        # SFB на сусідній ряд або в сусідню колонку. Шкала від легкого до важкого:
        #   lateral (горизонталь, напр. вказівний 4<->5)  <  diagonal_down  <  diagonal_up
        #   vertical — той самий стовпчик, сусідній ряд.
        #   lateral_pinky — горизонталь мізинцем (у дотичну колонку): розтяг,
        #   а не легкий зсув, як у вказівного.
        lateral_mask = same_finger & (row_diff == 0) & ~same_col
        #   Те саме — будь-яким пальцем на клавішу вимкненого сусіда (covers).
        lateral_pinky_mask = lateral_mask & (
            (finger1 == Finger.PINKY.value) | (g.covers[idx1] > 0) | (g.covers[idx2] > 0))
        lateral_mask = lateral_mask & ~lateral_pinky_mask
        vertical_mask = same_finger & (row_diff == 1) & same_col
        diagonal_down_mask = same_finger & (row_diff == 1) & ~same_col & (row2 > row1)
        diagonal_up_mask = same_finger & (row_diff == 1) & ~same_col & (row2 < row1)
        sfb_weight = np.select(
            [lateral_mask, lateral_pinky_mask, vertical_mask, diagonal_down_mask, diagonal_up_mask],
            [sf_cfg["lateral"], sf_cfg["lateral_pinky"], sf_cfg["vertical"],
             sf_cfg["diagonal_down"], sf_cfg["diagonal_up"]],
            default=0.0,
        )
        # для одно-рядних рухів зберігається множник сили пальця
        finger_mult = self._finger_mult_by_value[finger1]

        # Необов'язково (звичайна клавіатура): SFB/SFS дорожчають чи дешевшають
        # пропорційно реальній відстані відносно «сіткової» (вертикаль 1,
        # діагональ √2, перескок 2): factor = 1 + k * (dist / nominal - 1).
        distance_k = sf_cfg.get("distance_mult", 0.0)
        if distance_k:
            dist = np.hypot(dx, row_diff)
            nominal = np.where(row_diff >= 2, row_diff,
                               np.where(same_col | (row_diff == 0), 1.0, np.sqrt(2.0)))
            nominal = np.where(row_diff == 0, np.maximum(dx, 1.0), nominal)
            distance_factor = np.where(same_finger & ~same_key_mask,
                                       1.0 + distance_k * (dist / nominal - 1.0), 1.0)
        else:
            distance_factor = 1.0

        # SFS — перескок через домашній ряд (нижній <-> верхній).
        # Абсолютна шкала, без множника пальця: max — мізинець з дотичної
        # (розтягнутої, home_col == 0) колонки на домашню; решта перескоків =
        # ratio[палець] * max (за замовчуванням 90%).
        skip_mask = same_finger & (row_diff >= 2)
        skip_cfg = sf_cfg["skip_row"]
        skip_weight = skip_cfg["max"] * self._skip_ratio_by_value[finger1]
        pinky_stretch_to_home = (
            (finger1 == Finger.PINKY.value)
            & (g.home_col[idx1] == 0)
            & (g.home_col[idx2] == 1)
        )
        skip_weight = np.where(pinky_stretch_to_home, skip_cfg["max"], skip_weight)

        # same hand, different finger — finger_alternation
        alt_mask = same_hand & (finger1 != finger2)
        hand_mult = np.where(
            hand1 == 0, self.moves["hand"]["left_mult"], self.moves["hand"]["right_mult"]
        )

        # "Ножиці": коротший палець вище довшого (по, ер). Бонус сусідніх
        # пальців (від'ємний brother_finger) не дається лише тоді, коли
        # безіменний/мізинець тягнеться на верхній ряд ("по", "ле"); "об",
        # "ам" (вказівний вище або довший провалюється вниз) бонус зберігають.
        scissor = self._scissor_weight(g, idx1, idx2)
        upper_finger = np.where(row1 < row2, finger1, finger2)
        # curl_keeps_bonus = 0: бонус знімається і тоді, коли довший палець
        # провалюється вниз ("ма", "ам"), не лише при тягненні на верх
        reach_up = (
            (scissor > 0)
            & ((np.minimum(row1, row2) <= 0) | (self.moves["row_shape"]["curl_keeps_bonus"] == 0))
            & ((upper_finger == Finger.RING.value) | (upper_finger == Finger.PINKY.value))
        )
        alt_weight = self._finger_alt_mult[finger1, finger2]
        # Безіменний + мізинець в одному чи сусідніх рядах («жб») — перекат, як
        # інші сусідні пальці, але з меншим бонусом (ring_pinky_roll); ring_pinky_crash —
        # лише через домашній ряд (верх <-> низ, «бʼ»). Винятки нижче (ножиці, розтяг) — ті самі.
        ring_pinky = (np.minimum(finger1, finger2) == Finger.PINKY.value) \
            & (np.maximum(finger1, finger2) == Finger.RING.value)
        alt_weight = np.where(ring_pinky & (row_diff < 2),
                              self.moves["finger_alternation"]["ring_pinky_roll"], alt_weight)
        alt_weight = np.where(reach_up & (alt_weight < 0), 0.0, alt_weight)
        # Перескок через ряд (нижній <-> верхній, «ьд», «бʼ») — не перекат:
        # бонус сусідніх пальців не дається (як core.metrics / тренажер «Перекати»)
        alt_weight = np.where((row_diff >= 2) & (alt_weight < 0), 0.0, alt_weight)

        # Розтяг кисті: пальці однієї руки розведені ширше за сусідні колонки
        # (дотична вказівного або зовнішня мізинця в парі з іншим пальцем: "ри"
        # дотична+середній, "ий" дотична вказівного -> зовнішня мізинця = 2).
        # Штраф за кожну зайву колонку; бонус сусідніх пальців з розтягом не дається.
        # фізична відстань: на звичайній клавіатурі ряди зсунуті, тож дрібні
        # зсуви (< 0.3 u) — не розтяг; на спліті різниця ціла, як раніше
        extra_cols = dx - np.abs(finger1 - finger2)
        stretch_mask = alt_mask & (extra_cols > 0.3) & (row1 <= 2) & (row2 <= 2) \
            & (finger1 != Finger.THUMB.value) & (finger2 != Finger.THUMB.value)
        alt_weight = np.where(stretch_mask & (alt_weight < 0), 0.0, alt_weight)
        stretch = np.where(stretch_mask, extra_cols * self.moves["stretch"]["per_column"], 0.0)

        terms = {
            "row_shape_penalty": weight * scissor * hand_mult,
            "stretch_penalty": weight * stretch * hand_mult,
            "double_tap_penalty": np.where(same_key_mask, weight * finger_mult * sf_cfg["same_key"], 0.0),
            "sfb_penalty": weight * sfb_weight * finger_mult * distance_factor,
            "sfs_penalty": np.where(skip_mask, weight * skip_weight * distance_factor, 0.0),
            "finger_alternation_penalty": np.where(
                alt_mask, weight * alt_weight * hand_mult, 0.0
            ),
        }
        if self._layered:
            # перемикання шару між літерами (натиснути / відпустити клавішу шару) —
            # незалежно від рук і пальців; дві літери на тому самому шарі — без штрафу
            terms["layer_penalty"] = np.where(
                g.layer[idx1] != g.layer[idx2], weight * self.moves["layers"]["switch"], 0.0)
        return terms

    # -----------------------------------------------------------
    # Розклад штрафу на події ваг (персональне калібрування ваг під руку)
    # -----------------------------------------------------------

    def moves_value(self, path: str) -> float:
        """Значення ваги moves за шляхом через крапку ("same_finger.skip_row.max")."""
        node: Any = self.moves
        for part in path.split("."):
            node = node[part]
        return float(node)

    def position_events(self, p: int) -> Dict[str, Any]:
        """base_effort позиції p (щільний індекс, див. _pos_index) як добуток:
        {"base_cost": ..., "factors": {шлях у moves: множник}, "effort": добуток}.
        effort == self._pos_effort[p] (тест). Добуток — тож у лог-просторі адитивний."""
        g = self._pos
        row, hand, finger, home_col = int(g.row[p]), int(g.hand[p]), int(g.finger[p]), int(g.home_col[p])
        owner = int(g.covers[p]) or finger     # чужа клавіша — як у _position_effort
        weaker = max((finger, owner), key=lambda f: self._finger_mult_by_value[f])
        row_cfg = self.moves["base_effort"]["row_multiplier"]
        if row == 0:
            row_leaf = "top"
        elif row == 1:
            row_leaf = "home_row"
        elif row == 2:
            row_leaf = "bottom_left" if hand == 0 and "bottom_left" in row_cfg else "bottom"
        elif row == -1:
            row_leaf = "number" if "number" in row_cfg else "other"
        else:
            row_leaf = "other"
        if home_col >= 2:
            col_leaf = "other"
        elif home_col == 0:
            col_leaf = "col_pinky" if owner == Finger.PINKY.value else "col_index"
        else:
            col_leaf = "home_col"
        paths = (
            f"base_effort.row_multiplier.{row_leaf}",
            f"base_effort.column_multiplier.{col_leaf}",
            f"base_effort.finger_multiplier.{self._get_finger_name(weaker)}",
            "hand.left_mult" if hand == 0 else "hand.right_mult",
        )
        if g.layer[p] > 0:
            paths = paths + ("layers.press_mult",)
        factors = {path: self.moves_value(path) for path in paths}
        effort = float(g.base_cost[p])
        for value in factors.values():
            effort *= value
        return {"base_cost": float(g.base_cost[p]), "factors": factors, "effort": effort}

    def bigram_events(self, p1: int, p2: int) -> List[Dict[str, Any]]:
        """Розклад біграмного штрафу пари позицій p1 -> p2 (щільні індекси) на
        події ваг moves. Подія: {"field": поле ScoreMetrics, "leaf": шлях ваги,
        "coeff": множник, "factors": {шлях: значення}, "suppressed": bool}.
        Внесок події = moves_value(leaf) * coeff; coeff уже містить решту
        множників (factors: сила пальця, рука, відстань, curl) за поточних ваг.
        Σ внесків по field == self._position_tables["bigrams"][field][p1*P + p2]
        (тест на всі P² пари). Повторює класифікацію _bigram_terms — міняючи
        одну, міняй і другу. Чергування рук -> [] (його тут не оцінюють), крім події перемикання шару."""
        g = self._pos
        events: List[Dict[str, Any]] = []
        if g.layer[p1] != g.layer[p2]:
            events.append({"field": "layer_penalty", "leaf": "layers.switch", "coeff": 1.0,
                           "factors": {}, "suppressed": False})
        if g.hand[p1] != g.hand[p2]:
            return events
        f1, f2 = int(g.finger[p1]), int(g.finger[p2])
        r1, r2 = int(g.row[p1]), int(g.row[p2])
        dx = abs(float(g.x[p1]) - float(g.x[p2]))
        row_diff = abs(r1 - r2)

        def add(field, leaf, coeff, factors=None, suppressed=False):
            events.append({"field": field, "leaf": leaf, "coeff": float(coeff),
                           "factors": factors or {}, "suppressed": suppressed})

        if f1 == f2:
            sf = self.moves["same_finger"]
            same_col = dx <= 0.5
            fm_path = f"base_effort.finger_multiplier.{self._get_finger_name(f1)}"
            fm = float(self._finger_mult_by_value[f1])
            if row_diff == 0 and same_col:
                add("double_tap_penalty", "same_finger.same_key", fm, {fm_path: fm})
                return events
            distance_factor = 1.0
            distance_k = sf.get("distance_mult", 0.0)
            if distance_k:
                dist = float(np.hypot(dx, row_diff))
                if row_diff == 0:
                    nominal = max(dx, 1.0)
                elif row_diff >= 2:
                    nominal = float(row_diff)
                else:
                    nominal = 1.0 if same_col else float(np.sqrt(2.0))
                distance_factor = 1.0 + distance_k * (dist / nominal - 1.0)
            dist_factors = {"same_finger.distance_mult": distance_factor} if distance_k else {}
            if row_diff <= 1:
                if row_diff == 0:
                    stretched = f1 == Finger.PINKY.value or g.covers[p1] > 0 or g.covers[p2] > 0
                    leaf = "lateral_pinky" if stretched else "lateral"
                elif same_col:
                    leaf = "vertical"
                else:
                    leaf = "diagonal_down" if r2 > r1 else "diagonal_up"
                add("sfb_penalty", f"same_finger.{leaf}", fm * distance_factor,
                    {fm_path: fm, **dist_factors})
            else:
                pinky_to_home = (f1 == Finger.PINKY.value and g.home_col[p1] == 0 and g.home_col[p2] == 1)
                if pinky_to_home:
                    add("sfs_penalty", "same_finger.skip_row.max", distance_factor, dist_factors)
                else:
                    ratio = float(self._skip_ratio_by_value[f1])
                    ratio_factors = ({f"same_finger.skip_row.ratio.{self._get_finger_name(f1)}": ratio}
                                     if f1 != Finger.THUMB.value else {})
                    add("sfs_penalty", "same_finger.skip_row.max", ratio * distance_factor,
                        {**ratio_factors, **dist_factors})
            return events

        hand_path = "hand.left_mult" if g.hand[p1] == 0 else "hand.right_mult"
        hm = self.moves_value(hand_path)
        shape = self.moves["row_shape"]

        # "ножиці" — як _scissor_weight
        scissor = float(self._scissor_weight(g, np.array([p1]), np.array([p2]))[0])
        if scissor:
            upper, lower = (f1, f2) if r1 < r2 else (f2, f1)
            ring_middle = upper == Finger.RING.value and lower == Finger.MIDDLE.value
            mult = float(abs(r1 - r2))
            curl_factors = {}
            if min(r1, r2) > 0:
                curl_leaf = "row_shape.ring_curl_ratio" if ring_middle else "row_shape.curl_ratio"
                curl = self.moves_value(curl_leaf)
                mult *= curl
                curl_factors = {curl_leaf: curl}
            leaf = next(name for (u, lo), name in _SCISSOR_LEAF.items() if u == upper and lo == lower)
            add("row_shape_penalty", f"row_shape.{leaf}", mult * hm, {hand_path: hm, **curl_factors})

        upper_finger = f1 if r1 < r2 else f2
        reach_up = (scissor > 0
                    and (min(r1, r2) <= 0 or shape["curl_keeps_bonus"] == 0)
                    and upper_finger in (Finger.RING.value, Finger.PINKY.value))
        extra_cols = dx - abs(f1 - f2)
        stretch = (extra_cols > 0.3 and r1 <= 2 and r2 <= 2
                   and Finger.THUMB.value not in (f1, f2))
        if Finger.THUMB.value in (f1, f2):
            alt_leaf = "finger_alternation.thumb_mult"
        else:
            alt_leaf = f"finger_alternation.{_FINGER_PAIR_CATEGORY[frozenset({f1, f2})]}"
        alt_value = self._finger_alt_mult[f1, f2]
        # як у _bigram_terms: безіменний+мізинець без перескоку через ряд — ring_pinky_roll
        if {f1, f2} == {Finger.PINKY.value, Finger.RING.value} and row_diff < 2:
            alt_leaf = "finger_alternation.ring_pinky_roll"
            alt_value = self.moves["finger_alternation"]["ring_pinky_roll"]
        # перескок через ряд — бонус сусідніх пальців не дається
        suppressed = (reach_up or stretch or row_diff >= 2) and alt_value < 0
        add("finger_alternation_penalty", alt_leaf, 0.0 if suppressed else hm, {hand_path: hm}, suppressed)
        if stretch:
            add("stretch_penalty", "stretch.per_column", extra_cols * hm,
                {hand_path: hm, "extra_cols": extra_cols})
        return events

    def _trigram_terms(self, g, idx, weight):
        idx1, idx2, idx3 = idx
        hand1, hand2, hand3 = g.hand[idx1], g.hand[idx2], g.hand[idx3]
        f1, f2, f3 = g.finger[idx1], g.finger[idx2], g.finger[idx3]

        # Пінбол (L-R-L) тепер частина hand_runs (серія довжиною 1).

        # same-hand triples only (усі три на одній руці)
        same_hand_mask = (hand1 == hand2) & (hand2 == hand3)

        inward_mask = same_hand_mask & (f1 <= f2) & (f2 <= f3) & ((f1 != f2) | (f2 != f3))
        outward_mask = same_hand_mask & (f1 >= f2) & (f2 >= f3) & ((f1 != f2) | (f2 != f3))
        awkward_mask = same_hand_mask & (((f1 < f2) & (f2 > f3)) | ((f1 > f2) & (f2 < f3)))

        roll_cfg = self.moves["roll"]
        terms = {
            "oht_inward_penalty": np.where(inward_mask, weight * roll_cfg["inward"], 0.0),
            "oht_outward_penalty": np.where(outward_mask, weight * roll_cfg["outward"], 0.0),
            "oht_awkward_penalty": np.where(awkward_mask, weight * roll_cfg["awkward"], 0.0),
        }

        # --- форма перекату по рядах (додається до штрафу напрямку вище) ---
        # Лише справжні перекати: сусідні натискання різними пальцями.
        roll_mask = same_hand_mask & (f1 != f2) & (f2 != f3)
        r1, r2, r3 = g.row[idx1], g.row[idx2], g.row[idx3]

        has_top = (r1 <= 0) | (r2 <= 0) | (r3 <= 0)  # цифровий ряд (-1) — теж «верх»
        has_bottom = (r1 == 2) | (r2 == 2) | (r3 == 2)
        # Довгі пальці (середній, безіменний) природно дістають верхній ряд.
        short1 = (f1 == Finger.INDEX.value) | (f1 == Finger.PINKY.value)
        short2 = (f2 == Finger.INDEX.value) | (f2 == Finger.PINKY.value)
        short3 = (f3 == Finger.INDEX.value) | (f3 == Finger.PINKY.value)
        top_by_short_finger = ((r1 <= 0) & short1) | ((r2 <= 0) & short2) | ((r3 <= 0) & short3)
        # 1) Провал і перескок: проміжна літера скидає палець на нижній ряд,
        #    а наступна змушує стрибнути з нижнього на верхній. Найгірше.
        drop_jump = roll_mask & (r1 != 2) & (r2 == 2) & (r3 <= 0)
        # 2) Перекат через ряд: є і верхній, і нижній (напр. третя літера внизу
        #    після верхнього ряду). Трохи гірше.
        row_skip = roll_mask & has_top & has_bottom & ~drop_jump
        # 3) Природна дуга: домашній ряд + верхній лише довгими пальцями
        #    (мізинець home, середній top, вказівний home). Зручно -> бонус.
        #    Без "ножиць" між сусідніми натисканнями: ЕРЕ (безіменний вгорі,
        #    середній вдома) — не дуга.
        no_scissor = (self._scissor_weight(g, idx1, idx2) == 0) & (self._scissor_weight(g, idx2, idx3) == 0)
        natural_arc = roll_mask & has_top & ~has_bottom & ~top_by_short_finger & no_scissor
        # 4) Домашній + нижній без верхнього (дві на home, третя внизу). Нормально.
        bottom_step = roll_mask & has_bottom & ~has_top

        rows_cfg = self.moves["roll_rows"]
        terms["roll_row_penalty"] = weight * np.select(
            [drop_jump, row_skip, natural_arc, bottom_step],
            [rows_cfg["drop_jump"], rows_cfg["row_skip"], rows_cfg["natural_arc"], rows_cfg["bottom_step"]],
            default=0.0,
        )
        return terms

    def _skipgram_terms(self, g, idx, weight):
        idx1, idx2 = idx
        same_hand = g.hand[idx1] == g.hand[idx2]
        same_finger = same_hand & (g.finger[idx1] == g.finger[idx2])
        skip_cfg = self.moves.get("skip_bigram", {})
        return {
            "skipgram_same_finger_penalty": np.where(
                same_finger, weight * skip_cfg.get("same_finger", 1.0), 0.0
            ),
            "skipgram_same_hand_penalty": np.where(
                same_hand & ~same_finger, weight * skip_cfg.get("same_hand", 0.1), 0.0
            ),
        }

    @staticmethod
    def _get_finger_name(finger_value) -> str:
        if isinstance(finger_value, Finger):
            finger_value = finger_value.value
        return {
            Finger.PINKY.value: "pinky",
            Finger.RING.value: "ring",
            Finger.MIDDLE.value: "middle",
            Finger.INDEX.value: "index",
            Finger.THUMB.value: "thumb",
        }[int(finger_value)]
