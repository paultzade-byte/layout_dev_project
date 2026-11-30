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


@pytest.mark.parametrize("item", VECTORS["stats_good"], ids=lambda i: i["payload"]["n"])
def test_stats_vectors_roundtrip(item):
    assert codec.encode_stats(item["payload"]) == item["code"]
    assert codec.decode_stats(item["code"]) == item["payload"]


@pytest.mark.parametrize("item", VECTORS["stats_bad"], ids=lambda i: i["why"])
def test_stats_bad_vectors_rejected(item):
    with pytest.raises(codec.CodecError):
        codec.decode_stats(item["code"])


def test_stats_payload_rounds_and_drops_zero_and_foreign():
    p = codec.stats_payload({"а": {"hits": 1, "misses": 0, "ms": 10.6, "timed": 1},
                             "б": {"hits": 0, "misses": 0, "ms": 0, "timed": 0}, "q": {"hits": 5}}, "00000000", "X")
    assert p["s"] == {"а": [1, 0, 11, 1]}
    assert codec.stats_records(p) == {"а": {"hits": 1, "misses": 0, "ms": 11, "timed": 1}}


def test_parse_pasted_link_code_and_garbage():
    layout = VECTORS["good"][0]["code"]
    stats = VECTORS["stats_good"][0]["code"]
    both = codec.parse_pasted(f"https://x/#L={layout}&S={stats}")
    assert both["layout"]["n"] and both["stats"]["n"] == "Комп'ютер"
    assert codec.parse_pasted(stats)["stats"] and codec.parse_pasted(stats)["layout"] is None
    assert codec.parse_pasted(layout)["layout"] and codec.parse_pasted(layout)["stats"] is None
    for bad in ("", "https://x/#foo=1", "!!!"):
        with pytest.raises(codec.CodecError):
            codec.parse_pasted(bad)


def test_imported_stats_replace_not_double(tmp_path, monkeypatch):
    """Перенесення з того самого пристрою вдруге замінює, не додає; combined = свої + чужі."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    rec = {"hits": 10, "misses": 2, "ms": 100, "timed": 5}
    trainer.save_imported("generic_105_alpha", "aaaaaaaa", "Телефон", {"а": rec})
    trainer.save_imported("generic_105_alpha", "aaaaaaaa", "Телефон", {"а": rec})
    imported = trainer.load_imported("generic_105_alpha")
    assert list(imported) == ["aaaaaaaa"]
    total = trainer.combined_stats({"а": dict(rec)}, imported)
    assert total["а"]["hits"] == 20
    assert trainer.load_stats("generic_105_alpha") == {}          # свої не зачеплені
    trainer.clear_imported("generic_105_alpha")
    assert trainer.load_imported("generic_105_alpha") == {}


def test_device_id_is_stable(tmp_path, monkeypatch):
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    first = trainer.device_id()
    assert len(first) == 8 and trainer.device_id() == first
