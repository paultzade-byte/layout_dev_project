"""Кодек розкладки для веб-тренажера: ті самі вектори, що й web/tests (node --test)."""

import json
from pathlib import Path

import pytest

from core import layout_codec as codec, trainer

VECTORS = json.loads((Path(__file__).resolve().parent.parent / "web" / "tests" / "vectors.json")
                     .read_text(encoding="utf-8"))


@pytest.mark.parametrize("item", VECTORS["good"], ids=lambda i: i["payload"]["n"])
def test_good_vectors_roundtrip_byte_for_byte(item):
    assert codec.encode(item["payload"]) == item["code"]
    assert codec.decode(item["code"]) == item["payload"]


@pytest.mark.parametrize("item", VECTORS["bad"], ids=lambda i: i["why"])
def test_bad_vectors_rejected(item):
    with pytest.raises(codec.CodecError):
        codec.decode(item["code"])


def test_vectors_are_fresh():
    """vectors.json згенеровано з поточних розкладки і цитат (інакше — scripts/build_web_data.py)."""
    from scripts import build_web_data as build
    assert VECTORS["good"][0]["payload"] == build.default_payload()
    assert VECTORS["keys"] == codec.KEYS
    data = Path(build.WEB / "data" / "default_layout.json").read_text(encoding="utf-8")
    assert json.loads(data) == build.default_payload()
    quotes = json.loads(Path(build.WEB / "data" / "quotes.json").read_text(encoding="utf-8"))
    assert quotes == build.quotes()


def test_texts_vectors_match_trainer():
    for item in VECTORS["texts"]:
        for flags, out in item["out"].items():
            assert trainer.quote_text({"text": item["text"]}, flags[0] == "1", flags[1] == "1") == out


def test_url_uses_fragment():
    code = VECTORS["good"][0]["code"]
    url = codec.trainer_url(code)
    assert url.startswith(codec.TRAINER_URL) and url.endswith("#L=" + code)


def test_corne_geometry_is_refused():
    from config.main_config import geometry_config
    with pytest.raises(codec.CodecError):
        codec.make_payload({}, geometry_config("corne_42"))


def test_cli_prints_url(capsys):
    assert codec.main(["config/layout_standard_A.json", "--base", "http://localhost:8000/"]) == 0
    url = capsys.readouterr().out.strip()
    assert url.startswith("http://localhost:8000/#L=")
    assert codec.decode(url.split("#L=")[1])["b"][0] == "ю"
