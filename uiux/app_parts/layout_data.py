"""Файл розкладки -> дошка: чи підходить (layout_data_problem), Dactyl <- Corne (adapt_layout_data), AltGr; показ штрафу."""

from config.main_config import GEOMETRIES
from core import personal
from core.scorer import MovementScoringEngine
from uiux.app_parts.consts import SCORE_SCALE


OTHER_KEYBOARD = "це розкладка для іншої клавіатури"


def adapt_layout_data(data, geometry: dict):
    """Файл іншої геометрії з тими самими id літер (`same_ids_as`, Dactyl <- Corne) —
    лише його літерні позиції (великі пальці Corne на Dactyl — інші клавіші). Інакше — як є."""
    other = geometry.get("same_ids_as")
    if not other or not isinstance(data, list) or not all(isinstance(d, dict) for d in data):
        return data
    positions = GEOMETRIES[other]["positions"]
    if {d.get("position_id") for d in data} != {p["id"] for p in positions}:
        return data
    letter_ids = {p["id"] for p in positions if p.get("role") != "mod"}
    adapted = [d for d in data if d["position_id"] in letter_ids]
    # клавіші, яких у тієї геометрії нема (ISO: LSGT), — символи, яких бракує файлу, у порядку
    # `default` (ANSI -> ISO: апостроф на LSGT); інакше там лишився б символ з дошки
    have = {d.get("char") for d in adapted}
    missing = [p["default"] for p in geometry["positions"]
               if p.get("role") != "mod" and p.get("default") and p["default"] not in have]
    extra = [p["id"] for p in geometry["positions"] if p.get("role") != "mod" and p["id"] not in letter_ids
             and p.get("default")]
    return adapted + [{"position_id": pid, "char": ch} for pid, ch in zip(extra, missing)]


def altgr_from_data(data, layout) -> dict | None:
    """AltGr-символи з файлу розкладки ({літера: символ}, поле "altgr" запису клавіші) або None —
    файл без них (старий / з клави). Біті записи (не літера дошки, не 1 символ) — пропускаються."""
    if not isinstance(data, list):
        return None
    entries = [d for d in data if isinstance(d, dict) and "altgr" in d]
    if not entries:
        return None
    letters = {k.char for k in layout.keys if len(k.char) == 1 and k.char.strip()}
    return {d["char"]: d["altgr"] for d in entries
            if d.get("char") in letters and isinstance(d["altgr"], str) and len(d["altgr"]) == 1
            and d["altgr"].strip()}


def layout_data_problem(data, layout, required=None) -> str | None:
    """Чи підходить файл розкладки до layout: ті самі позиції (не позиції іншої
    геометрії) й той самий набір літер (інакше — розкладка іншої клавіатури або
    зіпсований файл). Однією рукою на вільних місцях шарів можуть бути ще додані символи.
    required — потрібні літери, якщо на дошці є й додані (типово — усі з дошки)."""
    if not isinstance(data, list) or not all(isinstance(d, dict) for d in data):
        return "очікується список клавіш"
    ids = {k.position_id for k in layout.keys}
    file_ids = {d["position_id"] for d in data}
    if not file_ids <= ids:
        return OTHER_KEYBOARD
    # позиції Corne — підмножина ANSI: файл, що точно збігається з позиціями іншої
    # геометрії, — розкладка для неї (старі неповні файли цього режиму сюди не потрапляють)
    if file_ids != ids and any(file_ids == {q["id"] for q in g.get("positions", [])}
                               for g in GEOMETRIES.values()):
        return OTHER_KEYBOARD
    if required is not None and file_ids != ids:     # на клавішах, яких у файлі нема, лишились би старі літери
        return "набір клавіш не збігається з поточним режимом"
    if required is None:
        required = [k.char for k in layout.keys if k.position_id in file_ids and len(k.char) == 1
                    and not personal.is_filler(k.char)]
    extra = personal.extra_symbols([(d["char"], d["position_id"] // personal.LAYER_ID_STEP) for d in data], required)
    # додані символи — лише коли позиції ті самі; інакше «зайве» — літера, чиєї клавіші у файлі нема
    if extra is None or extra and file_ids != ids:
        return "набір символів не збігається з поточним режимом"
    return None


def make_score_display(statistic, moves_config, engine=None):
    """engine — уже підготовлений (prepare_statistics) — щоб не рахувати двічі."""
    engine_holder = {"engine": engine} if engine is not None else {}

    def on_layout_changed(layout):
        engine = engine_holder.get("engine")
        if engine is None:
             # дорогий prepare_statistics() — рівно один раз, на перший виклик
             engine = MovementScoringEngine(layout.keys, moves_config)
             engine.prepare_statistics(statistic)
             engine_holder["engine"] = engine
        else:
            # усі наступні виклики — дешевий шлях, той самий, що і в SA-циклі
            engine.update_layout(layout.keys)
        score = engine.score().total_penalty

        return f"Штраф: {score / SCORE_SCALE:.2f}"
    return on_layout_changed
