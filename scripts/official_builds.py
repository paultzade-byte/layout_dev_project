"""Перелік офіційних збірок -> OFFICIAL_BUILDS.md (відбитки SHA-256 з релізів GitHub).

    python scripts/official_builds.py            # переписати OFFICIAL_BUILDS.md
    python scripts/official_builds.py --check    # лише перевірити, що файл актуальний (код виходу 1 — ні)

Запускати після кожного релізу (тег v* -> CI публікує реліз із SHA256SUMS.txt) і комітити файл.
Джерело правди — релізи цього репо: для кожного беремо тег, коміт тегу і SHA256SUMS.txt.
Потрібен gh з доступом до репо. Нічого, крім SHA256SUMS.txt (кілька рядків), не завантажує.
"""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = "paultzade-byte/layout_dev_project"
OUT = Path(__file__).resolve().parents[1] / "OFFICIAL_BUILDS.md"

HEADER = f"""# Офіційні збірки

Ліцензія і авторство (див. [`LICENSE`](LICENSE), [`TERMS.md`](TERMS.md)) стосуються **лише** коду з
репозиторію <https://github.com/{REPO}> і збірок, перелічених нижче. Будь-який інший набір файлів —
інший архів, exe з іншим відбитком, «перепакована» версія — **не є офіційним**, навіть якщо в ньому
правильно вказано автора.

Як перевірити свій файл:

- Windows (PowerShell): `Get-FileHash ukr-layout-windows.zip` — має збігтися з SHA-256 нижче;
- Linux / macOS: `sha256sum ukr-layout-windows.zip`;
- підпис походження (що архів зібрав саме GitHub з цього репо): `gh attestation verify ukr-layout-windows.zip -R {REPO}`;
- код з git: коміт тегу має збігатися з колонкою «Коміт».

Цей файл має силу лише в офіційному репозиторії: копія, що лежить поруч зі сторонньою збіркою, нічого
не доводить. Веб-тренажер офіційний лише за адресою <https://paultzade-byte.github.io/layout_dev_project/>.

Файл генерує `scripts/official_builds.py` з релізів GitHub — руками не редагувати.
"""


def gh(*args: str) -> str:
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def tag_commit(tag: str) -> str:
    ref = json.loads(gh("api", f"repos/{REPO}/git/ref/tags/{tag}"))
    obj = ref["object"]
    if obj["type"] == "tag":          # анотований тег -> коміт
        obj = json.loads(gh("api", f"repos/{REPO}/git/tags/{obj['sha']}"))["object"]
    return obj["sha"]


def sums(tag: str) -> list[tuple[str, str]] | None:
    with tempfile.TemporaryDirectory() as tmp:
        try:
            gh("release", "download", tag, "-R", REPO, "-p", "SHA256SUMS.txt", "-D", tmp)
        except subprocess.CalledProcessError:
            return None                # ранні релізи — без SHA256SUMS.txt
        rows = []
        for line in (Path(tmp) / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 2 and len(parts[0]) == 64:
                rows.append((parts[1].lstrip("*"), parts[0].lower()))
        return rows


def render() -> str:
    # gh api, а не `gh release list --json`: старі gh його не знають
    releases = json.loads(gh("api", f"repos/{REPO}/releases?per_page=100"))
    releases = [{"tagName": r["tag_name"], "publishedAt": r["published_at"]}
                for r in releases if not r["draft"] and r["published_at"]]
    releases.sort(key=lambda r: r["publishedAt"], reverse=True)
    out = [HEADER]
    for r in releases:
        tag = r["tagName"]
        out.append(f"\n## {tag} — {r['publishedAt'][:10]}\n")
        out.append(f"Коміт: `{tag_commit(tag)}` · реліз: <https://github.com/{REPO}/releases/tag/{tag}>\n")
        rows = sums(tag)
        if rows is None:
            out.append("\nSHA256SUMS.txt у цьому релізі нема — відбиток архіву див. в описі релізу.\n")
            continue
        out.append("\n| Файл | SHA-256 |\n|---|---|\n")
        out.extend(f"| `{name}` | `{digest}` |\n" for name, digest in rows)
    return "".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="лише перевірити, що OFFICIAL_BUILDS.md актуальний")
    args = ap.parse_args()
    text = render()
    if args.check:
        same = OUT.is_file() and OUT.read_text(encoding="utf-8") == text
        print("актуальний" if same else "ЗАСТАРІВ: запусти scripts/official_builds.py і закоміть")
        return 0 if same else 1
    OUT.write_text(text, encoding="utf-8")
    print(f"записано {OUT.name}: {text.count(chr(10) + '## ')} релізів")
    return 0


if __name__ == "__main__":
    sys.exit(main())
