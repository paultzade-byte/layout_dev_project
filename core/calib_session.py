"""Сесія калібратора: план рядків, запис натискань, чисті інтервали (docs/CALIBRATOR_REQUIREMENTS.md §4, §8).

Без Tk: вікно (uiux) лише подає натискання й оцінки. Підгонка ваг — core/calib_fit.py.

Сесія — 45 рядків × 20 токенів; токен — пара позицій, набрана тричі (`ababab`). Токен має тип
``calib`` (пара з калібрувальною вагою, core/calibration.py) або ``normal`` (без жодної — з них
пряма «штраф → час»). Частка калібрувальних росте кожні 5 рядків від 1:5 до 5:1 (RAMP),
у вікні нічого не позначено. Переривання — дані лишаються (complete=False), наступна сесія
починається з першого рядка.
"""

from __future__ import annotations

import json
import random
import statistics
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from core import calibration

FORMAT_VERSION = 1
RAMP: Tuple[Tuple[int, int], ...] = ((1, 5), (1, 4), (1, 3), (1, 2), (1, 1), (2, 1), (3, 1), (4, 1), (5, 1))
LINES_PER_STAGE = 5
TOKENS_PER_LINE = 20
TOKEN_REPEATS = 3            # ababab
COUNT_FROM_PRESS = 2         # інтервали, що закінчуються на 3-му натисканні токена й далі (0-based)
MAX_INTERVAL_MS = 1000       # довше — пауза, а не рух
NORMAL_PAIRS = 40            # скільки різних звичайних пар на сесію (розкид штрафу)
RATED_PER_LINE = 4           # скільки токенів рядка оцінити (1–5 / «боляче»)
PAIN = "pain"
CALIB, NORMAL = "calib", "normal"
TOTAL_LINES = len(RAMP) * LINES_PER_STAGE


# ---------------------------------------------------------------- частки
def stage_calib_total(stage: int) -> int:
    """Скільки калібрувальних токенів на всі рядки етапу (округлення частки)."""
    c, n = RAMP[stage]
    return round(LINES_PER_STAGE * TOKENS_PER_LINE * c / (c + n))


def calib_count(line: int) -> int:
    """Калібрувальних токенів у рядку line (0-based): залишок етапу — рівномірно по рядках,
    тож у межах етапу рядки різняться щонайбільше на 1."""
    stage, i = divmod(line, LINES_PER_STAGE)
    total = stage_calib_total(stage)
    base, extra = divmod(total, LINES_PER_STAGE)
    # extra «додаткових» рядків рівномірно: i отримує +1, якщо лічильник перейшов ціле число
    bonus = (i + 1) * extra // LINES_PER_STAGE - i * extra // LINES_PER_STAGE
    return base + bonus


# ---------------------------------------------------------------- пари
def _letter_keys(keys) -> List[Any]:
    """Клавіші основного шару з однією літерою (шари поки не набрати — §10)."""
    return [k for k in keys if getattr(k, "layer", 0) == 0 and k.char and len(k.char) == 1
            and k.finger.value != 5]


def calib_pairs(engine, keys, seed: int, avoid: Set[frozenset] = frozenset()) -> List[Dict[str, Any]]:
    """Калібрувальні пари сесії: нові випадкові для тих самих ваг (seed сесії), без шарів і натренованих."""
    letter_ids = {k.position_id for k in _letter_keys(keys)}

    def skip(a, b):
        return a not in letter_ids or b not in letter_ids or frozenset((a, b)) in avoid
    data = calibration.build_set(engine, keys, seed=seed, skip=skip)
    return [{"positions": p["positions"], "leaves": p["leaves"]} for p in data["patterns"]]


def transition_cost(engine, p1: int, p2: int) -> float:
    """Штраф переходу за стандартними вагами (щільні індекси): base_effort другої + біграма."""
    cost = engine.position_events(p2)["effort"]
    for e in engine.bigram_events(p1, p2):
        if not e["suppressed"]:
            cost += engine.moves_value(e["leaf"]) * e["coeff"]
    return cost


def normal_pairs(engine, keys, rng: random.Random, n: int = NORMAL_PAIRS) -> List[Dict[str, Any]]:
    """Звичайні пари: без калібрувальних ваг в обидва боки; n штук з різним штрафом
    (по одній випадковій з кожного з n кошиків за штрафом), щоб пряма мала нахил."""
    idx = engine._pos_index
    keys_ = _letter_keys(keys)
    cand = []
    for i, k1 in enumerate(keys_):
        for k2 in keys_[i + 1:]:
            p1, p2 = idx[k1.position_id], idx[k2.position_id]
            if calibration.pair_leaves(engine, p1, p2) or calibration.pair_leaves(engine, p2, p1):
                continue
            cost = (transition_cost(engine, p1, p2) + transition_cost(engine, p2, p1)) / 2
            cand.append((cost, k1.position_id, k2.position_id))
    if not cand:
        return []
    cand.sort()
    n = min(n, len(cand))
    out = []
    for b in range(n):
        lo, hi = b * len(cand) // n, (b + 1) * len(cand) // n
        _, a, c = cand[rng.randrange(lo, max(lo + 1, hi))]
        pair = [a, c] if rng.random() < 0.5 else [c, a]
        out.append({"positions": pair, "leaves": []})
    return out


class _Deck:
    """Колода: кожна пара виходить однаково часто (перемішали — роздали — знову)."""
    def __init__(self, items, rng):
        self.items, self.rng, self.left = list(items), rng, []

    def draw(self):
        if not self.left:
            self.left = self.items[:]
            self.rng.shuffle(self.left)
        return self.left.pop()


def plan_lines(calib: List[dict], normal: List[dict], rng: random.Random,
               lines: int = TOTAL_LINES) -> List[List[Dict[str, Any]]]:
    """Рядки сесії: у рядку i — calib_count(i) калібрувальних (якщо пари є), решта звичайні,
    перемішано; однакові токени не стоять поруч."""
    cdeck, ndeck = _Deck(calib, rng), _Deck(normal, rng)
    out = []
    for i in range(lines):
        k = calib_count(i) if calib else 0
        tokens = ([{"type": CALIB, **cdeck.draw()} for _ in range(k)]
                  + [{"type": NORMAL, **ndeck.draw()} for _ in range(TOKENS_PER_LINE - k)])
        for _ in range(50):
            rng.shuffle(tokens)
            if all(a["positions"] != b["positions"] for a, b in zip(tokens, tokens[1:])):
                break
        out.append([{**t, "positions": list(t["positions"]), "leaves": list(t["leaves"])} for t in tokens])
    return out


def pick_rated(tokens: List[dict], rng: random.Random, n: int = RATED_PER_LINE) -> List[int]:
    """Індекси токенів рядка для оцінки: вперемішку калібрувальні й звичайні (хоча б по одному,
    якщо є), щоб оцінка не видавала, які з них калібрувальні."""
    by = {CALIB: [], NORMAL: []}
    for i, t in enumerate(tokens):
        if t["type"] in by:
            by[t["type"]].append(i)
    chosen = [rng.choice(v) for v in by.values() if v]
    rest = [i for i in range(len(tokens)) if i not in chosen]
    rng.shuffle(rest)
    chosen += rest[:max(0, n - len(chosen))]
    rng.shuffle(chosen)
    return chosen[:n]


# ---------------------------------------------------------------- набір токена
def expected(token: dict) -> List[int]:
    a, b = token["positions"]
    return [a, b] * TOKEN_REPEATS


def feed(token: dict, pos: int, t_ms: int) -> Optional[bool]:
    """Натискання позиції pos у токені: True — правильно (і токен рушив далі), False — помилка
    (записано, токен стоїть), None — токен уже набрано."""
    presses = token.setdefault("presses", [])
    done = sum(1 for p in presses if p[2])
    seq = expected(token)
    if done >= len(seq):
        return None
    ok = pos == seq[done]
    presses.append([pos, int(t_ms), ok])
    return ok


def token_done(token: dict) -> bool:
    return sum(1 for p in token.get("presses", []) if p[2]) >= len(expected(token))


def token_intervals(token: dict) -> List[Tuple[int, int, int]]:
    """Чисті інтервали токена: (позиція_від, позиція_до, мс). Рахуємо з COUNT_FROM_PRESS-го
    правильного натискання; інтервал відкидаємо, якщо між натисканнями чи одразу перед першим
    була помилка (ритм зламано) або він довший за MAX_INTERVAL_MS."""
    out, prev, prev_clean, n_ok, err_since = [], None, True, 0, False
    for pos, t, ok in token.get("presses", []):
        if not ok:
            err_since = True
            continue
        clean_now = not err_since
        if prev is not None and n_ok >= COUNT_FROM_PRESS and clean_now and prev_clean:
            dt = t - prev[1]
            if 0 < dt <= MAX_INTERVAL_MS:
                out.append((prev[0], pos, dt))
        prev, prev_clean, err_since = (pos, t), clean_now, False
        n_ok += 1
    return out


# ---------------------------------------------------------------- сесія
def new_session(engine, keys, geometry: str, hand_off: Optional[str], seed: Optional[int] = None,
                avoid: Iterable[Iterable[int]] = (), now: Optional[datetime] = None) -> Dict[str, Any]:
    """Нова сесія з повним планом рядків (завжди з першого рядка)."""
    now = now or datetime.now()
    seed = seed if seed is not None else random.SystemRandom().randrange(2 ** 31)
    rng = random.Random(seed)
    avoid_set = {frozenset(p) for p in avoid}
    calib = calib_pairs(engine, keys, seed, avoid_set)
    normal = normal_pairs(engine, keys, rng)
    return {"version": FORMAT_VERSION, "source": "calib", "geometry": geometry, "hand_off": hand_off,
            "created": now.isoformat(timespec="seconds"), "seed": seed, "complete": False,
            "layout": {str(k.position_id): k.char for k in keys if k.char},
            "lines": [{"index": i, "tokens": t, "ratings": {}} for i, t in enumerate(plan_lines(calib, normal, rng))]}


def rate(session: dict, line: int, token: int, value) -> None:
    """Оцінка токена рядка: 1–5, PAIN («боляче / не можу») або None (пропущено)."""
    if value is not None and value != PAIN and value not in (1, 2, 3, 4, 5):
        raise ValueError(value)
    session["lines"][line]["ratings"][str(token)] = value


def typed_lines(session: dict) -> List[dict]:
    return [ln for ln in session["lines"] if any(t.get("presses") for t in ln["tokens"])]


def intervals(session: dict) -> List[Dict[str, Any]]:
    """Усі чисті інтервали сесії: {type, pair (позиції токена), p1, p2, ms, line, leaves, pain}.
    Токени з оцінкою «боляче» позначено pain=True — у підгонку не йдуть (питання в звіті)."""
    out = []
    for ln in session["lines"]:
        for ti, token in enumerate(ln["tokens"]):
            pain = ln["ratings"].get(str(ti)) == PAIN
            for p1, p2, ms in token_intervals(token):
                out.append({"type": token["type"], "pair": tuple(token["positions"]), "p1": p1, "p2": p2,
                            "ms": ms, "line": ln["index"], "leaves": token["leaves"], "pain": pain})
    return out


def summary(session: dict) -> Dict[str, Any]:
    """Скільки набрано: рядків, токенів кожного типу, чистих інтервалів кожного типу (окремо!)."""
    tokens = {CALIB: 0, NORMAL: 0}
    for ln in session["lines"]:
        for t in ln["tokens"]:
            if token_done(t):
                tokens[t["type"]] += 1
    iv = {CALIB: 0, NORMAL: 0}
    for x in intervals(session):
        iv[x["type"]] += 1
    return {"lines": len(typed_lines(session)), "tokens": tokens, "intervals": iv,
            "median_ms": statistics.median([x["ms"] for x in intervals(session)]) if any(iv.values()) else None}


# ---------------------------------------------------------------- файли
def sessions_dir(geometry: str, hand_off: Optional[str], base: Optional[Path] = None) -> Path:
    """<тека налаштувань>/calib/<клавіатура>/<both|left|right>/ (Windows — %APPDATA%\\ukr-layout)."""
    if base is None:
        from config.paths import user_data_dir
        base = user_data_dir()
    return Path(base) / "calib" / geometry / (hand_off or "both")


def save(session: dict, base: Optional[Path] = None) -> Path:
    """Записати сесію (лише набрані рядки — план решти не потрібен). Той самий файл перезаписується."""
    folder = sessions_dir(session["geometry"], session["hand_off"], base)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"session_{session['created'].replace(':', '-')}.json"
    data = {**session, "lines": typed_lines(session)}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    return path


def load_sessions(geometry: str, hand_off: Optional[str], base: Optional[Path] = None) -> List[dict]:
    """Усі сесії клавіатури й режиму рук; зіпсовані / чужої версії файли пропускаються."""
    folder = sessions_dir(geometry, hand_off, base)
    out = []
    for path in sorted(folder.glob("session_*.json")) if folder.is_dir() else []:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("version") == FORMAT_VERSION and data.get("source") == "calib":
            out.append(data)
    return out


def delete_all(base: Optional[Path] = None) -> int:
    """«Видалити мої калібрування»: усі файли сесій; повертає кількість."""
    if base is None:
        from config.paths import user_data_dir
        base = user_data_dir()
    n = 0
    for path in (Path(base) / "calib").rglob("session_*.json"):
        path.unlink()
        n += 1
    return n

