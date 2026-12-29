"""Розкладки юзера в його теці (Документи/ukr-layout) з підтеками — для меню «Мої розкладки». Без Tk.

У тій самій теці лежать статистика (до 50 МБ), збірки й картинки, тож беремо лише малі .json, які підходять
до клавіатури (fits), а теки без жодної такої розкладки не показуємо.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

MAX_BYTES = 64 * 1024        # файл розкладки — кілька КБ
MAX_DEPTH = 3                # тека, підтека, підтека підтеки
MAX_FILES = 500              # більше не читаємо: меню має відкриватися одразу
SKIP_DIRS = {"_internal"}    # нутрощі збірок PyInstaller


@dataclass(frozen=True)
class Folder:
    name: str
    files: tuple[Path, ...]
    folders: tuple["Folder", ...]

    @property
    def empty(self) -> bool:
        return not self.files and not self.folders


def _natural(name: str) -> list:
    """«літер 9» перед «літер 21»."""
    return [(0, int(part), "") if part.isdigit() else (1, 0, part.casefold()) for part in re.split(r"(\d+)", name) if part]


def scan(root: Path, fits: Callable[[Path], bool]) -> Folder:
    """Дерево розкладок теки root; недоступні теки й файли пропускаємо."""
    left = MAX_FILES

    def folder(path: Path, depth: int) -> Folder:
        nonlocal left
        files, folders = [], []
        try:
            with os.scandir(path) as found:
                entries = sorted(found, key=lambda e: _natural(e.name))
        except OSError:
            return Folder(path.name, (), ())
        for entry in entries:
            try:
                if entry.is_dir(follow_symlinks=False):
                    if depth < MAX_DEPTH and not entry.name.startswith(".") and entry.name not in SKIP_DIRS:
                        folders.append(entry)
                elif entry.name.lower().endswith(".json") and entry.is_file() and entry.stat().st_size <= MAX_BYTES:
                    if left > 0:
                        left -= 1
                        if fits(Path(entry.path)):
                            files.append(Path(entry.path))
            except OSError:
                continue
        inner = (folder(Path(entry.path), depth + 1) for entry in folders)
        return Folder(path.name, tuple(files), tuple(f for f in inner if not f.empty))

    return folder(Path(root), 1)
