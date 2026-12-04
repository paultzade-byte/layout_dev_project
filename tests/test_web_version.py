"""Версія веб-тренажера (web/js/about.js) == core/about.py VERSION; у index.html є ⓘ і панель."""
import html as htmllib
import re
from pathlib import Path

from core.about import OFFICIAL_NOTICE, REQUIRED_NOTICE, VERSION

ROOT = Path(__file__).resolve().parents[1]


def test_web_version_matches_core():
    js = (ROOT / "web" / "js" / "about.js").read_text(encoding="utf-8")
    m = re.search(r'^export const VERSION = "([^"]+)";', js, re.M)
    assert m, "VERSION not found in web/js/about.js"
    assert m[1] == VERSION


def test_index_has_about_panel():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert 'id="aboutBtn"' in html
    assert re.search(r'<section id="about"[^>]*hidden', html)


def test_index_has_required_notice():
    """Рядок «Required Notice» з LICENSE (умова ліцензії) — у панелі ⓘ дослівно (теги прибрано)."""
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    text = re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", "", html)))
    assert REQUIRED_NOTICE in text
    assert OFFICIAL_NOTICE in text
