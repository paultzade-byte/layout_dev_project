"""CHANGELOG.md і scripts/changelog_section.py (розділ версії -> нотатки релізу в CI)."""
import importlib.util
import re
from pathlib import Path

from core import about

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("changelog_section", ROOT / "scripts" / "changelog_section.py")
cs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cs)

SAMPLE = """# Що нового

## v1.0-beta.2 — 2026-01-02

- друге

## v1.0-beta.1 — 2026-01-01

- перше
  ще рядок
"""


def test_section_between_headers():
    assert cs.section(SAMPLE, "v1.0-beta.2") == "- друге"
    assert cs.section(SAMPLE, "1.0-beta.1") == "- перше\n  ще рядок"


def test_section_exact_version_only():
    assert cs.section(SAMPLE, "1.0-beta") == ""
    assert cs.section(SAMPLE, "1.0-beta.3") == ""


def test_current_version_has_section():
    """Тег v<VERSION> без розділу в CHANGELOG.md CI не випустить — ловимо раніше."""
    assert cs.section(cs.CHANGELOG.read_text(encoding="utf-8"), about.VERSION)


def test_versions_newest_first_and_unique():
    tags = re.findall(r"^## v(\S+)", cs.CHANGELOG.read_text(encoding="utf-8"), re.M)
    assert len(tags) == len(set(tags))
    beta = [int(t.rsplit(".", 1)[1]) for t in tags if "-beta." in t]
    assert beta == sorted(beta, reverse=True)


def test_main_exit_codes(capsys):
    assert cs.main([about.VERSION]) == 0
    assert capsys.readouterr().out.strip()
    assert cs.main(["0.0.0-nope"]) == 1
    assert cs.main([]) == 2
