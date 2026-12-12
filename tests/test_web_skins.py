"""web/css/skins.css і web/js/skins-data.js згенеровано з поточного config/skins.json."""

from scripts import build_web_skins as build


def test_web_skins_are_fresh():
    data = build.load()
    assert build.CSS_OUT.read_text(encoding="utf-8") == build.build_css(data), "запусти scripts/build_web_skins.py"
    assert build.JS_OUT.read_text(encoding="utf-8") == build.build_js(data), "запусти scripts/build_web_skins.py"
    assert build.BOOT_OUT.read_text(encoding="utf-8") == build.build_boot(data), "запусти scripts/build_web_skins.py"


def test_every_skin_has_web_styles():
    data = build.load()
    for skin_id in data["order"]:
        sk = data["skins"][skin_id]
        if skin_id == data["default"]:
            continue
        assert sk["key_style"] in build.KEY_STYLES, skin_id
        assert sk["button_style"] in build.BUTTON_STYLES, skin_id


def test_readable_only_moves_when_needed():
    assert build.readable("#000000", "#ffffff") == "#000000"
    out = build.readable("#1f8c85", "#ffffff")
    assert build.contrast(out, "#ffffff") >= 4.5
    assert build.contrast(build.readable("#777777", "#000000"), "#000000") >= 4.5
