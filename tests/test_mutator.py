"""Мутації SA (core/mutator.py): на місці з undo, лише рухомі клавіші, набір літер зберігається;
драбина мутацій під кількість рухомих; валідація конфігу; sync_full_state; reheat з іншого потоку."""

import copy
from collections import Counter

import pytest

from config.main_config import STATISTIC, geometry_config, load_moves
from core.layout_factory import build_layout
from core.models import Layout, clone_layout
from core.mutator import LayoutOptimizerSA

NAME = "corne_42"


@pytest.fixture(scope="module")
def opt():
    layout = build_layout(geometry_config(NAME))
    return LayoutOptimizerSA(layout, STATISTIC, load_moves(NAME), config={"seed": 3})


def _layout(movable=None):
    layout = build_layout(geometry_config(NAME))
    if movable is not None:
        letters = [k for k in layout.keys if k.char and not k.is_frozen]
        for k in letters[movable:]:
            k.is_frozen = True
    return layout


def _chars(layout):
    return [k.char for k in layout.keys]


@pytest.mark.parametrize("fn,moved", [("_mutate_single_swap", 2), ("_mutate_segment_shift", 3),
                                      ("_mutate_double_swap", 4)])
def test_mutation_moves_only_free_keys_and_undo_restores(opt, fn, moved):
    layout = _layout(movable=8)
    before = _chars(layout)
    frozen = {k.position_id: k.char for k in layout.keys if k.is_frozen}
    for _ in range(50):
        undo = getattr(opt, fn)(layout)
        after = _chars(layout)
        assert Counter(after) == Counter(before)                       # перестановка, не заміна
        assert {k.position_id: k.char for k in layout.keys if k.is_frozen} == frozen
        changed = sum(a != b for a, b in zip(before, after))
        assert changed == moved                                        # усі задіяні реально рухаються
        assert len(undo) == moved
        opt._undo(undo)
        assert _chars(layout) == before


def test_segment_shift_is_cycle_not_swap(opt):
    layout = _layout(movable=3)
    before = {k.position_id: k.char for k in layout.keys}
    opt._mutate_segment_shift(layout)
    moved = [pid for pid, c in before.items() if layout.keys[[k.position_id for k in layout.keys].index(pid)].char != c]
    assert len(moved) == 3                                            # жодна з трьох не лишилась на місці


@pytest.mark.parametrize("movable,ladder,expected", [(2, 2, 2), (3, 2, 3), (4, 2, 4), (8, 1, 3), (8, 0, 2)])
def test_ladder_clamped_by_mutable_count(opt, movable, ladder, expected):
    layout = _layout(movable=movable)
    before = _chars(layout)
    opt._unfrozen_cache = None
    undo = opt._apply_mutation(layout, ladder)
    assert len(undo) == expected
    opt._undo(undo)
    assert _chars(layout) == before


def test_mutation_needs_enough_free_keys(opt):
    layout = _layout(movable=1)
    opt._unfrozen_cache = None
    with pytest.raises(ValueError, match="mutable keys"):
        opt._apply_mutation(layout, 0)


@pytest.mark.parametrize("bad", [
    {"mutation_mix": [1, 1]}, {"mutation_mix": [1, -1, 1]}, {"mutation_mix": [0, 0, 0]},
    {"accept_end": 0}, {"accept_end": 1}, {"accept_reheat": 0.9, "accept_start": 0.5},
    {"end_quantile": 0.6}, {"stall_window": 0}, {"restart_window": -1}, {"tabu_size": -1},
])
def test_bad_config_rejected(bad):
    with pytest.raises(ValueError):
        LayoutOptimizerSA(build_layout(geometry_config(NAME)), STATISTIC, load_moves(NAME), config=bad)


def test_sync_full_state_pulls_chars_and_freeze(opt):
    ref = clone_layout(opt.current_layout)
    a, b = [k for k in ref.keys if k.char][:2]
    a.char, b.char = b.char, a.char
    a.is_frozen = True
    opt.sync_full_state(ref)
    for target in (opt.current_layout, opt.best_layout):
        assert _chars(target) == _chars(ref)
        assert [k.is_frozen for k in target.keys] == [k.is_frozen for k in ref.keys]
    assert opt._unfrozen_cache is None                                # кеш рухомих скинуто


def test_reheat_is_request_only(opt):
    temp = opt.temp
    opt.reheat()
    assert opt._pending_reheat == 1.0 and opt.temp == temp            # застосує цикл, не UI-потік
    opt.reheat(2.5)
    assert opt._pending_reheat == 2.5
    opt._pending_reheat = None


def test_signature_follows_chars(opt):
    layout = _layout()
    sig = opt._signature(layout)
    k1, k2 = [k for k in layout.keys if k.char][:2]
    k1.char, k2.char = k2.char, k1.char
    assert opt._signature(layout) != sig
    k1.char, k2.char = k2.char, k1.char
    assert opt._signature(layout) == sig


def test_clone_layout_is_independent():
    layout = _layout()
    layout.score, layout.iteration_number = 123.0, 7
    copy_ = clone_layout(layout)
    copy_.keys[0].char = "Ж"
    copy_.keys[0].is_frozen = not layout.keys[0].is_frozen
    assert layout.keys[0].char != "Ж"
    assert (copy_.score, copy_.iteration_number) == (123.0, 7)


def test_get_key_by_char():
    layout = _layout()
    key = next(k for k in layout.keys if k.char)
    assert layout.get_key_by_char(key.char) is key
    assert layout.get_key_by_char("☃") is None
    assert isinstance(copy.deepcopy(layout), Layout)
