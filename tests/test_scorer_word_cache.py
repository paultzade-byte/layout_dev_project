"""Кеш розбору слів (core/scorer.py _word_counters): ті самі літери — готове, а результат — як без кешу."""
import pytest

from config.main_config import STATISTIC, load_moves, start_layout
from core import personal, scorer
from core.scorer import MovementScoringEngine

CORNE = "corne_42"


def total(layout, moves):
    return MovementScoringEngine(layout.keys, moves).prepare_statistics(STATISTIC).score().total_penalty


def test_cache_reused_and_same_score():
    scorer._word_cache.clear()
    layout = start_layout(CORNE)
    cold = total(layout, load_moves(CORNE))
    assert len(scorer._word_cache) == 1
    parsed = scorer._word_cache[0][3]
    a, b = [k for k in layout.keys if len(k.char) == 1 and not k.is_frozen][:2]
    a.char, b.char = b.char, a.char                       # літери помінялись місцями — розбір той самий
    swapped = total(layout, load_moves(CORNE))
    strong = personal.Personal(hand=personal.HandProfile(fingers=personal.strengths_from_dict({"left.ring": 5})))
    personal_layout, moves, _ = personal.personal_setup(CORNE, strong)
    warm = total(personal_layout, moves)                  # інші ваги — теж
    assert len(scorer._word_cache) == 1 and scorer._word_cache[0][3] is parsed
    scorer._word_cache.clear()
    assert total(layout, load_moves(CORNE)) == pytest.approx(swapped, rel=1e-12)
    scorer._word_cache.clear()
    assert total(personal_layout, moves) == pytest.approx(warm, rel=1e-12)
    a.char, b.char = b.char, a.char
    assert total(layout, load_moves(CORNE)) == pytest.approx(cold, rel=1e-12)


def test_other_words_or_letters_are_parsed_again():
    scorer._word_cache.clear()
    index = {"а": 0, "б": 1, "в": 2}
    words = {"аб": 2.0, "бв": 1.0}
    assert scorer._word_counters(words, index)[1] == 3.0
    assert scorer._word_counters({"аб": 5.0}, index)[1] == 5.0
    assert scorer._word_counters(words, {"а": 0, "б": 1})[1] == 2.0
    for n in range(10):
        scorer._word_counters({"аб": float(n)}, index)
    assert len(scorer._word_cache) == scorer._WORD_CACHE_MAX
    scorer._word_cache.clear()
