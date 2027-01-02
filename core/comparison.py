"""Дані вікна «Порівняння»: дошка й готові розкладки режиму за осями core/evaluator.py. Без Tk.

Рахується за вбудованою статистикою (UberText) і звичайними пальцями: шкала 0–100 порахована для них
заздалегідь (config/evaluator_scale.json), для інших її довелося б шукати хвилинами.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from config.main_config import STATISTIC, YCUKEN_GEOMETRIES, geometry_config, start_layout
from core import evaluator, known_layouts
from core.evaluator import EvaluatorError, LayoutEvaluator
from core.layout_factory import build_layout

# назви стартових розкладок (автор, 2026-12-29); на Dactyl — та сама, що й на Corne
DEFAULT_NAMES = {"generic_105_alpha": "Мастіка", "generic_105_iso": "Мастіка",
                 "corne_42": "Мастіка-Корне", "dactyl": "Мастіка-Корне"}


@lru_cache(maxsize=1)
def _statistic_hash() -> str:
    return evaluator.statistic_id(STATISTIC)


class Comparison:
    """Оцінки для однієї клавіатури; готові розкладки рахуються раз, на першу потребу."""

    def __init__(self, geometry_name: str):
        self.geometry_name = geometry_name
        self.default = DEFAULT_NAMES[geometry_name]
        self.geometry = geometry_config(geometry_name)
        self.evaluator = LayoutEvaluator(build_layout(self.geometry).keys, STATISTIC)
        geometry_hash = evaluator.geometry_id(self.evaluator, evaluator.letter_slots(self.geometry))
        self.scale = evaluator.load_scale(_statistic_hash(), geometry_hash)
        if self.scale is None:
            raise EvaluatorError("для цієї клавіатури ще нема шкали порівняння")
        self.sources = {}      # {назва: (літери, AltGr)} — у порядку показу
        if geometry_name in YCUKEN_GEOMETRIES:
            self.sources[known_layouts.YCUKEN] = (known_layouts.default_chars(self.geometry), {})
        start = {k.position_id: k.char for k in start_layout(geometry_name).keys}
        self.sources[self.default] = (start, self.altgr_by_id(start, self.geometry))
        for known in known_layouts.for_geometry(geometry_name):
            self.sources[known.name] = (known.chars, self._known_altgr(known))
        self._results = {}
        self._files = {}        # {(шлях, час зміни): назва}

    @staticmethod
    def altgr_by_id(chars: dict[int, str], geometry: dict) -> dict[int, str]:
        """AltGr-символи геометрії ({літера: символ} + закріплені за клавішами) -> {id клавіші: символ}."""
        symbols = geometry.get("altgr") or {}
        fixed = {int(pid): ch for pid, ch in (geometry.get("altgr_positions") or {}).items()}
        return {**{pid: symbols[ch] for pid, ch in chars.items() if ch in symbols}, **fixed}

    def _known_altgr(self, known) -> dict[int, str]:
        """AltGr готової розкладки: лише власні символи; для Corne / Dactyl — ґ там, де її тримає клавіатура."""
        if known.keyboard == known_layouts.CORNE:
            return self.altgr_by_id(known.chars, self.geometry)
        return known.altgr_by_id

    def add_file(self, path, name: str) -> str:
        """Розкладка з файлу -> її назва у списку (той самий незмінений файл — та сама назва, без копії).
        EvaluatorError / LayoutFileError — не підходить."""
        try:
            key = (Path(path).resolve(), Path(path).stat().st_mtime_ns)
        except OSError as error:
            raise known_layouts.LayoutFileError(f"файл не читається: {error}") from error
        if key in self._files:
            return self._files[key]
        source = known_layouts.read_layout(path, self.geometry, self.geometry_name)
        result = self.evaluator.evaluate(source[0], self.scale, name, source[1])   # спершу чи оцінюється
        unique, n = name, 2
        while unique in self.sources:
            unique, n = f"{name} ({n})", n + 1
        self.sources[unique] = source
        self._results[unique] = {**result, "name": unique}
        self._files[key] = unique
        return unique

    def from_file(self, name: str) -> bool:
        return name in self._files.values()

    def fits(self, path) -> bool:
        """Чи це файл розкладки для цієї клавіатури (без оцінки — швидко)."""
        try:
            known_layouts.read_layout(path, self.geometry, self.geometry_name)
        except known_layouts.LayoutFileError:
            return False
        return True

    def result(self, name: str) -> dict:
        if name not in self._results:
            chars, altgr = self.sources[name]
            self._results[name] = self.evaluator.evaluate(chars, self.scale, name, altgr)
        return self._results[name]

    def scored_layout(self, name: str):
        """Розкладка зі списку для скорера: літери лише з AltGr — ще й на вільних клавішах, як на дошці."""
        known = next((k for k in known_layouts.for_geometry(self.geometry_name) if k.name == name), None)
        if known is not None:
            return known_layouts.board_layout(known, self.geometry)
        layout, chars = build_layout(self.geometry), self.sources[name][0]
        for key in layout.keys:
            key.char = chars.get(key.position_id, key.char)
        return layout

    def board(self, chars: dict[int, str], geometry: dict, name: str) -> dict:
        """Оцінка дошки; geometry — жива (з AltGr-символами, які поставив юзер)."""
        known = known_layouts.match_board(chars, self.geometry_name)
        if known is not None:
            return {**self.result(known.name), "name": name}
        return self.evaluator.evaluate(chars, self.scale, name, self.altgr_by_id(chars, geometry))


@lru_cache(maxsize=4)
def for_geometry(geometry_name: str) -> Comparison:
    return Comparison(geometry_name)
