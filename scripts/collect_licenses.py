"""Тексти ліцензій сторонніх компонентів -> тека licenses/ у збірці exe.

BSD, MIT, Apache і PSF вимагають класти текст ліцензії в кожну бінарну копію, тож таблиці
в THIRD_PARTY_NOTICES.md замало. Беремо файли ліцензій з метаданих встановлених пакетів
(dist-info) — ті самі версії, що PyInstaller поклав у збірку. Чого в пакеті нема — лежить
у packaging/licenses/<пакет>/ (pySerial 3.5 не кладе LICENSE у wheel).

Python: LICENSE.txt з теки інтерпретатора (на Windows там і ліцензії вбудованих OpenSSL,
libffi, zlib, Tcl/Tk). Шрифти (OFL.txt) і NumPy вже лежать у збірці, але копія тут не шкодить:
усе в одному місці.

    python scripts/collect_licenses.py dist/ukr-layout/licenses [--require-python]

Нема ліцензії хоч для одного пакета — код 1 (збірка не повинна піти без неї).
"""

from __future__ import annotations

import argparse
import importlib.metadata as metadata
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTRA = ROOT / "packaging" / "licenses"

# пакети, що входять у збірку exe (THIRD_PARTY_NOTICES.md, таблиця «У програмах для комп'ютера»)
PACKAGES = ("numpy", "numba", "llvmlite", "pillow", "PyYAML", "pyserial", "qrcode", "pyinstaller")
MARKERS = ("LICEN", "COPYING", "NOTICE")


def license_files(dist: metadata.Distribution) -> list[Path]:
    """Файли ліцензій пакета з його dist-info (не з глибини коду)."""
    out = []
    for f in dist.files or []:
        parts = Path(str(f)).parts
        if parts and parts[0].endswith(".dist-info") and any(m in f.name.upper() for m in MARKERS):
            out.append(Path(dist.locate_file(f)))
    return out


def collect(dest: Path, require_python: bool = False) -> dict[str, list[str]]:
    """Скопіювати ліцензії в dest/<пакет>/. -> {пакет: [імена файлів]}; нема — SystemExit."""
    dest.mkdir(parents=True, exist_ok=True)
    found: dict[str, list[str]] = {}
    missing = []
    for name in PACKAGES:
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            missing.append(f"{name} (не встановлено)")
            continue
        key = dist.metadata["Name"].lower()
        files = license_files(dist) + sorted((EXTRA / key).glob("*"))   # нема теки — порожньо
        if not files:
            missing.append(name)
            continue
        out = dest / f"{key}-{dist.version}"
        out.mkdir(exist_ok=True)
        for f in files:
            shutil.copyfile(f, out / f.name)
        found[key] = [f.name for f in files]
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    if python_license.is_file():
        out = dest / f"python-{sys.version.split()[0]}"
        out.mkdir(exist_ok=True)
        shutil.copyfile(python_license, out / "LICENSE.txt")
        found["python"] = ["LICENSE.txt"]
    elif require_python:
        missing.append(f"Python ({python_license})")
    if missing:
        raise SystemExit("нема ліцензії: " + ", ".join(missing))
    return found


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("dest", type=Path)
    parser.add_argument("--require-python", action="store_true",
                        help="помилка, якщо нема LICENSE.txt інтерпретатора (Windows-збірка)")
    args = parser.parse_args(argv)
    for key, files in collect(args.dest, args.require_python).items():
        print(f"{key}: {', '.join(files)}")


if __name__ == "__main__":
    main()
