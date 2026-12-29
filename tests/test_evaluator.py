"""Оціночник (core/evaluator.py) і scripts/layout_polar.py: осі, AltGr, шкала, HTML."""
import json
import sys
from pathlib import Path

import pytest

from config.main_config import STATISTIC, geometry_config
from core import evaluator as ev
from core.layout_factory import build_layout
from core.metrics import layout_metrics

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import layout_polar  # noqa: E402

from core import known_layouts as kl  # noqa: E402

GEO = "generic_105_alpha"
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def ansi():
    return ev.LayoutEvaluator(build_layout(geometry_config(GEO)).keys, STATISTIC)


def tiny(words, **grams):
    """Оцінювач на крихітній статистиці: {n-грама: частота}."""
    stat = {"unigrams": {}, "bigrams": {}, "trigrams": {}, "skipgrams": {}, "words": words, **grams}
    return ev.LayoutEvaluator(build_layout(geometry_config(GEO)).keys, stat)


def ycuken(evaluator):
    return evaluator.place(kl.default_chars(geometry_config(GEO)))[0]


def test_agrees_with_layout_metrics(ansi):
    """Незалежна реалізація (core/metrics.py) на тих самих літерах дає ті самі частки."""
    keys = build_layout(geometry_config(GEO)).keys
    letters = set(ev.LETTERS)
    stat = {name: {g: f for g, f in STATISTIC[name].items() if set(g) <= letters} for name in ("unigrams", "bigrams")}
    old, new = layout_metrics(keys, stat), ansi.values(ycuken(ansi))
    assert new["sfb"] == pytest.approx(old["sfb"])
    assert new["rolls"] == pytest.approx(old["rolls"])
    assert new["alternation"] == pytest.approx(old["alternation"])
    assert new["pinky"] == pytest.approx(old["pinky"])
    assert new["balance"] == pytest.approx(abs(old["left_hand"] - 50))


def test_axes_by_hand():
    # ЙЦУКЕН: «іва» — перекат усередину, «віа» — злам; «уям» нема: лише «ус» — верх і низ одним пальцем
    e = tiny({"іваф": 1.0, "іран": 1.0}, bigrams={"цс": 1.0, "ів": 3.0},
             trigrams={"іва": 1.0, "віа": 3.0, "вро": 4.0}, skipgrams={"ка": 1.0, "ко": 1.0, "аа": 2.0})
    where = ycuken(e)
    assert e.measure("row_jump", where) == 25.0     # «цс»: безіменний зверху, середній знизу
    assert e.measure("rolls", where) == 75.0
    assert e.measure("redirect", where) == 37.5
    assert e.measure("sfs", where) == 25.0          # «к_а»; та сама клавіша «а_а» — не повтор
    assert e.measure("runs", where) == 50.0         # «іваф» — уся лівою, «іран» — л п л п


@pytest.mark.parametrize("word, share", [("ів", 0), ("іва", 0), ("іваф", 100), ("івафр", 80), ("рівафів", 600 / 7),
                                         ("іварів", 0)])
def test_long_runs(word, share):
    e = tiny({word: 2.0})
    assert e.measure("runs", ycuken(e)) == pytest.approx(share)


def test_altgr_letter_sits_on_its_key(ansi):
    chars = kl.default_chars(geometry_config(GEO))
    base = {i: c for i, c in chars.items() if c not in "йї"}
    scale = {a.id: {"random": 0.0, "best": 1.0} for a in ev.AXES}
    i_key = next(i for i, c in chars.items() if c == "і")
    lost = ansi.evaluate(base, scale)
    assert lost["missing"] == ["ї", "й", "'"] and lost["altgr"] == []
    got = ansi.evaluate(base, scale, altgr={i_key: "ї", 5: "о"})     # «о» є на базовому — дубль не рахується
    assert got["altgr"] == ["ї"] and got["missing"] == ["й", "'"] and 0 < got["altgr_share"] < 2


def test_rejects_what_it_cannot_judge(ansi):
    chars = kl.default_chars(geometry_config(GEO))
    scale = {a.id: {"random": 0.0, "best": 1.0} for a in ev.AXES}
    with pytest.raises(ev.EvaluatorError, match="двічі"):
        ansi.evaluate({**chars, 38: "о"}, scale)
    with pytest.raises(ev.EvaluatorError, match="нема літер"):
        ansi.evaluate({i: c for i, c in chars.items() if c != "о"}, scale)
    with pytest.raises(kl.LayoutFileError, match="шарами"):
        kl.read_layout(ROOT / "config/layout_standard_one_hand_left.json", geometry_config(GEO), GEO)


def test_score_direction_and_clip():
    assert ev.to_score(5, {"random": 10, "best": 0}) == 50
    assert ev.to_score(30, {"random": 10, "best": 50}) == 50
    assert ev.to_score(12, {"random": 10, "best": 0}) == 0
    assert ev.to_score(-1, {"random": 10, "best": 0}) == 100


@pytest.mark.parametrize("geometry", ["generic_105_alpha", "generic_105_iso", "corne_42", "dactyl"])
def test_saved_scale_is_fresh_and_ordered(geometry):
    """Змінили корпус чи клавіатуру — шкалу треба перерахувати (--rescale)."""
    config = geometry_config(geometry)
    e = ev.LayoutEvaluator(build_layout(config).keys, STATISTIC)
    slots = ev.letter_slots(config)
    scale = ev.load_scale(ev.statistic_id(STATISTIC), ev.geometry_id(e, slots))
    assert scale, "config/evaluator_scale.json застарів"
    for axis in ev.AXES:
        bounds = scale[axis.id]
        assert (bounds["best"] > bounds["random"]) == axis.higher


def test_scale_round_trip_and_staleness(tmp_path):
    path = tmp_path / "scale.json"
    ev.save_scale("g", "stat", "geo", {"sfb": 1}, path)
    ev.save_scale("h", "stat", "geo2", {"sfb": 2}, path)
    assert ev.load_scale("stat", "geo2", path) == {"sfb": 2}
    assert ev.load_scale("stat", "geo", path) == {"sfb": 1}
    assert ev.load_scale("other", "geo", path) is None
    assert ev.load_scale("stat", "other", path) is None


def test_make_scale_finds_better_than_random(monkeypatch):
    monkeypatch.setattr(ev, "RANDOM_LAYOUTS", 10)
    monkeypatch.setattr(ev, "AXES", tuple(a for a in ev.AXES if a.id in ("pinky", "rolls")))
    e = tiny({"та": 1.0}, unigrams={"а": 3.0, "о": 2.0, "т": 1.0}, bigrams={"та": 1.0, "ов": 1.0})
    scale = e.make_scale(ev.letter_slots(geometry_config(GEO)), restarts=1)
    assert scale["pinky"]["best"] == 0 < scale["pinky"]["random"]
    assert scale["rolls"]["best"] == 100 > scale["rolls"]["random"]


def test_cli_json_and_html(tmp_path):
    evil = tmp_path / "x.json"
    chars = kl.default_chars(geometry_config(GEO))
    evil.write_text(json.dumps({str(i): c for i, c in chars.items() if len(c) == 1}, ensure_ascii=False), encoding="utf-8")
    out, page = tmp_path / "o.json", tmp_path / "o.html"
    name = "</script><b>"
    assert layout_polar.main(["-", f"{name}={evil}", "--json", str(out), "--html", str(page)]) == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    first, second = report["layouts"]
    assert first["name"] == "ЙЦУКЕН" and second["name"] == name and first["axes"] == second["axes"]
    assert set(first["axes"]) == {a["id"] for a in report["axes"]}
    assert page.read_text(encoding="utf-8").count("</script>") == 1
    assert layout_polar.main(["-", str(tmp_path / "нема.json")]) == 1


def test_monkeytype_rows(tmp_path):
    rows = {"row1": ["'"] + list("1234567890-="), "row2": list("йцукенгшщзхїґ"),
            "row3": list("фівапролджє"), "row4": list("ячсмитьбю.")}
    data = {"type": "ansi", "keys": {r: [[c, c.upper()] for c in cs] for r, cs in rows.items()}}
    data["keys"]["row2"][6] = ["г", "Г", "ґ", "Ґ"]
    path = tmp_path / "mt.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    chars, altgr = kl.read_layout(path, geometry_config(GEO), GEO)
    default = kl.default_chars(geometry_config(GEO))
    assert {i: c for i, c in chars.items() if i != 38} == {i: default[i] for i in chars if i != 38}
    assert chars[38] == "'" and altgr == {17: "ґ"}
    with pytest.raises(kl.LayoutFileError):
        kl.read_layout(path, geometry_config("corne_42"), "corne_42")
