"""Тека розкладок юзера для меню «Мої розкладки» (core/user_layouts.py)."""
import os

import pytest

from core import user_layouts as ul


def make(root, *names, text="{}"):
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def test_tree_order_and_empty_folders(tmp_path):
    make(tmp_path, "б 10.json", "б 9.json", "нотатки.txt", "тека/x.JSON", "тека/глибше/y.json", "порожня/лише.png")
    tree = ul.scan(tmp_path, lambda p: True)
    assert [p.name for p in tree.files] == ["б 9.json", "б 10.json"]
    assert [f.name for f in tree.folders] == ["тека"]
    assert [p.name for p in tree.folders[0].folders[0].files] == ["y.json"]


def test_skips_what_does_not_fit_or_is_not_a_layout(tmp_path):
    make(tmp_path, "ні.json", "так.json", "_internal/a.json", ".git/b.json", "1/2/3/надто глибоко.json")
    make(tmp_path, "статистика.json", text=" " * (ul.MAX_BYTES + 1))
    asked = []
    tree = ul.scan(tmp_path, lambda p: asked.append(p.name) or p.name == "так.json")
    assert [p.name for p in tree.files] == ["так.json"] and not tree.folders
    assert sorted(asked) == ["ні.json", "так.json"]            # велике, глибоке й службове навіть не читали


def test_limits_and_missing_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(ul, "MAX_FILES", 3)
    make(tmp_path, *(f"{i}.json" for i in range(9)))
    assert len(ul.scan(tmp_path, lambda p: True).files) == 3
    assert ul.scan(tmp_path / "нема", lambda p: True).empty


@pytest.mark.skipif(os.name == "nt", reason="посилання на Windows — з правами адміністратора")
def test_link_loops_do_not_hang(tmp_path):
    make(tmp_path, "a.json")
    (tmp_path / "коло").symlink_to(tmp_path)
    (tmp_path / "бите.json").symlink_to(tmp_path / "нема")
    tree = ul.scan(tmp_path, lambda p: True)
    assert [p.name for p in tree.files] == ["a.json"] and not tree.folders
