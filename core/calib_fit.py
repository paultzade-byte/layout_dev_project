"""Підгонка ваг з сесій калібратора (docs/CALIBRATOR_REQUIREMENTS.md §2, §5–§7).

Без Tk, чисті функції. Модель (у лозі часу):

    log ms = b_сесії + τ·(рядок/45) + α·штраф_пари(w0 + δ)

0. τ (втома / розігрів по ходу сесії) — з окремих інтервалів звичайних пар, усередині кожної пари
   (estimate_tau): калібрувальних пар більше в кінці сесії, тож по середньому рядку групи τ змішалась
   би з вагами (симуляція показала зсув усіх ваг угору). Далі всі інтервали — без тренду τ.
1. Звичайні пари (без калібрувальних ваг) → пряма: b_сесії (базовий темп кожної сесії), α (скільки
   коштує одиниця штрафу). Зважені найменші квадрати.
2. Калібрувальні пари → залишок над/під прямою = α·Σ δ_k·x_k; δ — ridge до стандартних ваг
   (σ_k = SIGMA_FRAC·|w0|): що переконливіші дані, то далі від стандарту.
3. Вага йде в профіль, лише коли: ≥ MIN_DAYS різних днів, ≥ MIN_INTERVALS інтервалів, зсув поза 99% ДІ,
   оцінка 1–5 не суперечить (або автор відповів «прийняти»). Решта — стандартна, з поясненням.
Похибка α входить у ДІ ваг: δ перераховується з α ± похибка, різниця додається до sd.
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any, Dict, List, Optional

import numpy as np

from core import calib_session as cs

MIN_N = 8                 # менше інтервалів у групі (сесія × напрямок пари) — групу не беремо
MIN_INTERVALS = 100       # на вагу, щоб її записати
MIN_DAYS = 2              # різних днів сесій з цією вагою
SIGMA_FRAC = 0.5          # апріорний розкид ваги: 50% стандартної
SIGMA_FLOOR = 0.05
Z_CI = 2.576            # 99% ДІ (автор, 2026-12-12: менше хибних ваг; симуляція — вимоги §13)
RATING_CONFLICT = 0.5     # бала: оцінка «зручніше / незручніше, ніж очікувалось» проти часу
MIN_RATINGS = 6
ALPHA_MIN_T = 2.0         # α / похибка α: інакше пряма ненадійна, ваги не пишемо

# статуси ваги у звіті
WRITTEN, FEW_DATA, FEW_DAYS, IN_NOISE, CONFLICT, KEPT, NO_LINE = (
    "записано", "мало даних", "потрібен ще день", "в межах шуму", "суперечність з оцінкою",
    "лишили стандартну (відповідь)", "пряма ненадійна")
ANSWERS = ("accept", "keep", "recalibrate")   # варіанти відповіді на питання звіту


def _features(engine, p1: int, p2: int):
    """(штраф за стандартними вагами, {калібрувальна вага: x}) переходу p1 -> p2 (щільні індекси)."""
    x: Dict[str, float] = defaultdict(float)
    for e in engine.bigram_events(p1, p2):
        if not e["suppressed"] and e["leaf"].startswith(cs.calibration.CALIB_PREFIXES):
            x[e["leaf"]] += e["coeff"]
    return cs.transition_cost(engine, p1, p2), dict(x)


def _groups(sessions: List[dict], engine) -> Dict[tuple, List[dict]]:
    idx = engine._pos_index
    groups: Dict[tuple, List[dict]] = defaultdict(list)
    for si, s in enumerate(sessions):
        for iv in cs.intervals(s):
            if iv["pain"] or iv["p1"] not in idx or iv["p2"] not in idx:
                continue
            groups[(si, iv["type"], iv["p1"], iv["p2"])].append(iv)
    return groups


def estimate_tau(groups: Dict[tuple, List[dict]]) -> float:
    """Тренд лога часу по рядку (частка сесії) усередині кожної звичайної пари: Σxy / Σxx
    по відхиленнях від середніх групи (пара сама по собі не впливає)."""
    sxy = sxx = 0.0
    for (_, kind, _, _), ivs in groups.items():
        if kind != cs.NORMAL or len(ivs) < 2:
            continue
        x = np.array([iv["line"] for iv in ivs], dtype=float) / cs.TOTAL_LINES
        y = np.log([iv["ms"] for iv in ivs])
        x -= x.mean()
        sxy += float((x * (y - y.mean())).sum())
        sxx += float((x * x).sum())
    return sxy / sxx if sxx > 0 else 0.0


def observations(sessions: List[dict], engine, tau: Optional[float] = None) -> List[Dict[str, Any]]:
    """Групи (сесія, тип, напрямок пари): медіана лога часу без тренду τ, її дисперсія, ознаки.
    tau=None — оцінити з цих же сесій (estimate_tau)."""
    idx = engine._pos_index
    groups = _groups(sessions, engine)
    if tau is None:
        tau = estimate_tau(groups)
    out = []
    for (si, kind, p1, p2), ivs in groups.items():
        if len(ivs) < MIN_N:
            continue
        logs = np.log([iv["ms"] for iv in ivs]) - tau * np.array([iv["line"] for iv in ivs]) / cs.TOTAL_LINES
        med = float(np.median(logs))
        mad = float(np.median(np.abs(logs - med))) * 1.4826
        var = max(mad, 0.02) ** 2 * (math.pi / 2) / len(logs)     # дисперсія медіани
        cost, x = _features(engine, idx[p1], idx[p2])
        out.append({"session": si, "day": sessions[si]["created"][:10], "type": kind, "p1": p1, "p2": p2,
                    "y": med, "var": var, "n": len(logs), "tau": tau, "cost": cost, "x": x})
    return out


def fit_line(obs: List[dict], n_sessions: int) -> Optional[Dict[str, Any]]:
    """Пряма за звичайними парами (τ уже знято): {b: [по сесіях], tau, alpha, alpha_se, phi} або None."""
    normal = [o for o in obs if o["type"] == cs.NORMAL]
    sessions = sorted({o["session"] for o in normal})
    if len(normal) < len(sessions) + 3:
        return None
    col = {s: i for i, s in enumerate(sessions)}
    k = len(sessions)
    X = np.zeros((len(normal), k + 1))
    for r, o in enumerate(normal):
        X[r, col[o["session"]]] = 1.0
        X[r, k] = o["cost"]
    y = np.array([o["y"] for o in normal])
    w = 1.0 / np.array([o["var"] for o in normal])
    XtW = X.T * w
    cov = np.linalg.pinv(XtW @ X)
    beta = cov @ XtW @ y
    resid = y - X @ beta
    dof = max(1, len(normal) - X.shape[1])
    phi = max(1.0, float((w * resid ** 2).sum()) / dof)          # надлишковий розкид
    b = [None] * n_sessions
    for s, i in col.items():
        b[s] = float(beta[i])
    return {"b": b, "tau": normal[0]["tau"], "alpha": float(beta[k]),
            "alpha_se": float(math.sqrt(cov[k, k] * phi)), "phi": phi}


def fit_weights(obs: List[dict], line: Dict[str, Any], moves_value) -> Dict[str, Dict[str, Any]]:
    """δ калібрувальних ваг (ridge до стандартних): {вага: {prior, delta, sd, n, sessions, days}}.
    sd містить і похибку α (δ з α ± alpha_se)."""
    out = _fit_weights(obs, line, moves_value)
    se = line.get("alpha_se", 0.0)
    if out and se > 0 and line["alpha"] - se > 0:
        lo = _fit_weights(obs, {**line, "alpha": line["alpha"] - se}, moves_value)
        hi = _fit_weights(obs, {**line, "alpha": line["alpha"] + se}, moves_value)
        for leaf, f in out.items():
            sd_alpha = abs(hi[leaf]["delta"] - lo[leaf]["delta"]) / 2
            f["sd"] = math.sqrt(f["sd"] ** 2 + sd_alpha ** 2)
    return out


def _fit_weights(obs: List[dict], line: Dict[str, Any], moves_value) -> Dict[str, Dict[str, Any]]:
    calib = [o for o in obs if o["type"] == cs.CALIB and line["b"][o["session"]] is not None]
    leaves = sorted({leaf for o in calib for leaf in o["x"]})
    if not leaves:
        return {}
    col = {leaf: i for i, leaf in enumerate(leaves)}
    a = line["alpha"]
    A = np.zeros((len(calib), len(leaves)))
    z = np.zeros(len(calib))
    w = np.zeros(len(calib))
    stats = {leaf: {"n": 0, "sessions": set(), "days": set()} for leaf in leaves}
    for r, o in enumerate(calib):
        for leaf, xv in o["x"].items():
            A[r, col[leaf]] = a * xv
            st = stats[leaf]
            st["n"] += o["n"]
            st["sessions"].add(o["session"])
            st["days"].add(o["day"])
        z[r] = o["y"] - line["b"][o["session"]] - a * o["cost"]
        w[r] = 1.0 / (o["var"] * line["phi"])
    prior = np.array([moves_value(leaf) for leaf in leaves])
    lam = 1.0 / np.maximum(SIGMA_FRAC * np.abs(prior), SIGMA_FLOOR) ** 2
    AtW = A.T * w
    cov = np.linalg.inv(AtW @ A + np.diag(lam))
    delta = cov @ AtW @ z
    out = {}
    for leaf, i in col.items():
        st = stats[leaf]
        out[leaf] = {"prior": float(prior[i]), "delta": float(delta[i]), "sd": float(math.sqrt(cov[i, i])),
                     "n": st["n"], "sessions": len(st["sessions"]), "days": len(st["days"])}
    return out


def rating_residuals(sessions: List[dict], engine) -> Dict[str, float]:
    """Середній залишок оцінки по вагах: оцінка мінус очікувана зі стандартного штрафу токена
    (пряма «оцінка ~ штраф» по всіх оцінених токенах). > 0 — людині зручніше, ніж каже модель."""
    idx = engine._pos_index
    rows = []
    for s in sessions:
        for ln in s["lines"]:
            for ti, value in ln.get("ratings", {}).items():
                if value in (None, cs.PAIN):
                    continue
                token = ln["tokens"][int(ti)]
                a, b = token["positions"]
                if a not in idx or b not in idx:
                    continue
                cost = (cs.transition_cost(engine, idx[a], idx[b]) + cs.transition_cost(engine, idx[b], idx[a])) / 2
                rows.append((float(value), cost, token["leaves"]))
    if len(rows) < MIN_RATINGS or len({c for _, c, _ in rows}) < 2:
        return {}
    r = np.array([v for v, _, _ in rows])
    c = np.array([c for _, c, _ in rows])
    slope, icept = np.polyfit(c, r, 1)
    res = r - (icept + slope * c)
    by: Dict[str, List[float]] = defaultdict(list)
    for (_, _, leaves), e in zip(rows, res):
        for leaf in leaves:
            by[leaf].append(float(e))
    return {leaf: float(np.mean(v)) for leaf, v in by.items()}


def pain_pairs(sessions: List[dict]) -> List[Dict[str, Any]]:
    """Токени з позначкою «боляче / не можу»: позиції, ваги, скільки разів."""
    seen: Dict[tuple, Dict[str, Any]] = {}
    for s in sessions:
        for ln in s["lines"]:
            for ti, value in ln.get("ratings", {}).items():
                if value == cs.PAIN:
                    token = ln["tokens"][int(ti)]
                    key = tuple(sorted(token["positions"]))
                    seen.setdefault(key, {"positions": list(key), "leaves": token["leaves"], "times": 0})["times"] += 1
    return list(seen.values())


def report(sessions: List[dict], engine, decisions: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """Повний звіт: {line, rows: [...], questions: [...], weights: {вага: нова} — лише записані, pain}.
    decisions — відповіді людини з минулих звітів (meta.decisions профілю): accept / keep / recalibrate."""
    decisions = decisions or {}
    obs = observations(sessions, engine)
    line = fit_line(obs, len(sessions))
    rows, questions, weights = [], [], {}
    line_ok = bool(line) and line["alpha"] > 0 and line["alpha"] / max(line["alpha_se"], 1e-12) >= ALPHA_MIN_T
    fitted = fit_weights(obs, line, engine.moves_value) if line_ok else {}
    ratings = rating_residuals(sessions, engine)
    for leaf, f in sorted(fitted.items()):
        new = f["prior"] + f["delta"]
        if f["prior"] >= 0:
            new = max(0.0, new)
        lo, hi = new - Z_CI * f["sd"], new + Z_CI * f["sd"]
        res = ratings.get(leaf)
        conflict = res is not None and ((f["delta"] > 0 and res >= RATING_CONFLICT)
                                        or (f["delta"] < 0 and res <= -RATING_CONFLICT))
        answer = decisions.get(leaf)
        if f["n"] < MIN_INTERVALS:
            status = FEW_DATA
        elif f["days"] < MIN_DAYS:
            status = FEW_DAYS
        elif lo <= f["prior"] <= hi:
            status = IN_NOISE
        elif answer == "keep":
            status = KEPT
        elif conflict and answer != "accept":
            status = CONFLICT
        else:
            status = WRITTEN
        row = {"leaf": leaf, "prior": f["prior"], "new": new, "ci95": [lo, hi], "n": f["n"],
               "sessions": f["sessions"], "days": f["days"], "rating_residual": res, "status": status}
        rows.append(row)
        if status == WRITTEN:
            weights[leaf] = round(new, 4)
        if status == CONFLICT:
            harder = f["delta"] > 0
            questions.append({"leaf": leaf, "answers": list(ANSWERS),
                              "text": (f"{leaf}: за часом {'важче' if harder else 'легше'}, ніж стандартна вага "
                                       f"({f['prior']:.3g} → {new:.3g}), а оцінка — "
                                       f"{'зручніше' if res > 0 else 'незручніше'}, ніж очікувалось. Що робимо?")})
    pains = pain_pairs(sessions)
    for p in pains:
        questions.append({"pain": p, "answers": ["avoid", "ignore"],
                          "text": f"Пара позицій {p['positions']} позначена «боляче / не можу» ({p['times']}×). "
                                  "Не ставити на ці рухи часті пари (avoid) чи ігнорувати?"})
    return {"line": line, "line_ok": line_ok, "rows": rows, "questions": questions, "weights": weights}


def merge_profile(profile: Dict[str, Any], geometry: str, rep: Dict[str, Any],
                  student: Optional[Dict[str, Any]] = None, created: str = "") -> Dict[str, Any]:
    """Новий словник профілю (PERSONAL_FORMAT.md): ваги калібрування в weights[geometry] замість
    попередніх калібрувальних; ваги звички від «Учня» (student, якщо є) — як є, крім калібрувальних
    шляхів (тих — питання, якщо різняться). meta.learned[шлях] = {n_pairs, ci95, from}."""
    out = {"version": 1, "name": profile.get("name", "мій профіль"), "hand": profile.get("hand", {}),
           "weights": {k: dict(v) for k, v in profile.get("weights", {}).items()},
           "meta": {**profile.get("meta", {})}}
    learned = {k: v for k, v in out["meta"].get("learned", {}).items()
               if not (isinstance(v, dict) and v.get("from") == "calib" and v.get("geometry") == geometry)}
    scope = out["weights"].setdefault(geometry, {})
    for leaf in [k for k in scope if k.startswith(cs.calibration.CALIB_PREFIXES)]:
        del scope[leaf]
    conflicts = []
    if student:
        for sc, ws in student.get("weights", {}).items():
            for leaf, value in ws.items():
                if leaf.startswith(cs.calibration.CALIB_PREFIXES) and leaf in rep["weights"]:
                    if abs(value - rep["weights"][leaf]) > 1e-9:
                        conflicts.append({"leaf": leaf, "habit": value, "calib": rep["weights"][leaf]})
                    continue
                out["weights"].setdefault(sc, {})[leaf] = value
        for leaf, v in student.get("meta", {}).get("learned", {}).items():
            learned.setdefault(leaf, v)
    row_by = {r["leaf"]: r for r in rep["rows"]}
    for leaf, value in rep["weights"].items():
        scope[leaf] = value
        r = row_by[leaf]
        learned[leaf] = {"n_pairs": r["n"], "ci95": [round(x, 4) for x in r["ci95"]], "from": "calib",
                         "geometry": geometry}
    out["meta"]["learned"] = learned
    out["meta"]["source"] = "ukr-layout calibrator"
    if created:
        out["meta"]["created"] = created
    if conflicts:
        out["meta"]["habit_vs_calib"] = conflicts
    if not scope:
        del out["weights"][geometry]
    return out
