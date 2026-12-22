"""Розділ версії з CHANGELOG.md -> stdout (для нотаток релізу в CI).

    python scripts/changelog_section.py v0.1.0-beta.9      # текст розділу без заголовка
    python scripts/changelog_section.py 0.1.0-beta.9       # те саме

Розділ — від рядка «## vX …» до наступного «## ». Немає розділу або він порожній — код виходу 1:
реліз без «Що нового» не публікуємо.
"""

import sys
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parents[1] / "CHANGELOG.md"


def section(text: str, version: str) -> str:
    """Тіло розділу «## v<version>» (без заголовка, обрізане); немає — ''."""
    tag = "v" + version.lstrip("v")
    lines, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            if inside:
                break
            head = line[3:].split()
            inside = bool(head) and head[0] == tag
            continue
        if inside:
            lines.append(line)
    return "\n".join(lines).strip()


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    body = section(CHANGELOG.read_text(encoding="utf-8"), args[0])
    if not body:
        print(f"у CHANGELOG.md немає розділу «## v{args[0].lstrip('v')}» — допиши «Що нового» перед тегом",
              file=sys.stderr)
        return 1
    sys.stdout.reconfigure(encoding="utf-8")
    print(body)
    return 0


if __name__ == "__main__":
    sys.exit(main())
