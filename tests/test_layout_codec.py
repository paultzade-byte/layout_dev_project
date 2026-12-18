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


def test_corne_geometry_without_name_is_refused():
    """Без geometry_name — як раніше, лише звичайна клавіатура; порожня Corne — теж помилка."""
    from config.main_config import geometry_config
    with pytest.raises(codec.CodecError):
        codec.make_payload({}, geometry_config("corne_42"))
    with pytest.raises(codec.CodecError):
        codec.make_payload({}, geometry_config("corne_42"), geometry_name="corne_42")


def test_corne_ids_are_non_mod_positions():
    from config.main_config import geometry_config
    positions = geometry_config("corne_42")["positions"]
    assert codec.CORNE_IDS == sorted(p["id"] for p in positions if p.get("role") != "mod")
    assert VECTORS["corne_ids"] == codec.CORNE_IDS
    by_id = {p["id"]: p for p in positions}
    assert [c["id"] for c in VECTORS["corne_grid"]] == codec.CORNE_IDS
    for cell in VECTORS["corne_grid"] + VECTORS["corne_thumbs"]:
        p = by_id[cell["id"]]
        assert (cell["row"], cell["col"], cell["hand"]) == (p["row"], p["col"], p["hand"])
    assert sorted(c["id"] for c in VECTORS["corne_thumbs"]) == sorted(
        p["id"] for p in positions if p.get("role") == "mod")


def test_corne_make_payload_roundtrip():
    from config.main_config import geometry_config, start_layout
    chars = {k.position_id: k.char for k in start_layout("corne_42").keys}
    payload = codec.make_payload(chars, geometry_config("corne_42"), "Corne", "corne_42")
    assert payload["k"] == "corne_42" and payload["b"] == [chars[i] for i in codec.CORNE_IDS]
    code = codec.encode(payload)
    assert list(codec._unpack(code, codec.MAX_CODE)) == ["v", "n", "k", "b", "g"]  # порядок полів
    assert codec.decode(code) == payload
    assert any(item["payload"] == payload for item in VECTORS["good"])


def test_corne_g_letter_follows_position():
    """ґ на Corne прив'язана до позиції (шар CYR_S прошивки, id 10): у коді — AltGr тієї літери,
    що стоїть на id 10, хоч би яку туди поставив оптимізатор."""
    from config.main_config import geometry_config, start_layout
    geometry = geometry_config("corne_42")
    assert geometry["altgr_positions"] == {"10": "ґ"}
    chars = {k.position_id: k.char for k in start_layout("corne_42").keys}
    assert codec.make_payload(chars, geometry, "Corne", "corne_42")["g"] == {chars[10]: "ґ"}
    chars[10], chars[0] = chars[0], chars[10]
    assert codec.make_payload(chars, geometry, "Corne", "corne_42")["g"] == {chars[10]: "ґ"}
    assert codec.altgr_map(chars, geometry_config("generic_105_alpha")) == geometry_config(
        "generic_105_alpha")["altgr"]                     # звичайна — без змін
    del chars[39]
    with pytest.raises(codec.CodecError):
        codec.make_payload(chars, geometry_config("corne_42"), "Corne", "corne_42")


def test_iso_make_payload_roundtrip_keeps_lsgt():
    """ISO (k generic_105_iso): b — KEYS + LSGT, символ 102-ї клавіші не губиться."""
    from config.main_config import geometry_config, start_layout
    name = "generic_105_iso"
    chars = {k.position_id: k.char for k in start_layout(name).keys}
    payload = codec.make_payload(chars, geometry_config(name), "ISO", name)
    assert payload["k"] == name and len(payload["b"]) == len(codec.KEYS) + 1
    assert payload["b"][codec.ISO_KEYS.index("LSGT")] == chars[42]
    assert codec.decode(codec.encode(payload)) == payload
    assert any(item["payload"] == payload for item in VECTORS["good"])
    with pytest.raises(codec.CodecError):                       # 35 клавіш з k ISO — ні
        codec.validate({**payload, "b": payload["b"][:-1]})


def test_ansi_codes_unchanged_without_k():
    """Старі коди звичайної клавіатури — байт-у-байт ті самі (поля k нема)."""
    from scripts import build_web_data as build
    payload = build.default_payload()
    assert "k" not in payload
    assert list(codec._unpack(codec.encode(payload), codec.MAX_CODE)) == ["v", "n", "b", "g"]
    assert codec.encode(payload) == VECTORS["good"][0]["code"]
    explicit = {**payload, "k": None}
    with pytest.raises(codec.CodecError):
        codec.validate(explicit)


@pytest.mark.parametrize("kind", ["ergodox", 42, None, ["corne_42"], "generic_105_alpha"])
def test_unknown_kind_rejected(kind):
    payload = {**VECTORS["good"][3]["payload"], "k": kind}
    with pytest.raises(codec.CodecError):
        codec.validate(payload)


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
