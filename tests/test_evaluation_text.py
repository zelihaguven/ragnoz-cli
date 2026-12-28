"""Cevap metni ile beklenen değerin karşılaştırılması (Türkçe ve sayı biçimleri)."""

from __future__ import annotations

import pytest

from ragnoz.evaluation import evaluate_item
from ragnoz.schemas import GoldenItem, QuestionTrace


def _evaluate(golden: dict, answer: str, **trace: object):
    item = GoldenItem.model_validate({"id": "Q", "question": "?", **golden})
    return evaluate_item(item, QuestionTrace.model_validate({"question_id": "Q", "answer": answer, **trace}))


@pytest.mark.parametrize(("expected", "answer", "correct"), [
    ("12", "2012 yılında", False),
    ("20", "Toplam 200 kişi", False),
    ("12", "Toplam 12 kişi", True),
    ("100", "100km sonra", True),
])
def test_expected_number_must_not_match_inside_a_longer_number(expected: str, answer: str, correct: bool):
    assert _evaluate({"expected_answer": expected}, answer).correct is correct


@pytest.mark.parametrize(("expected", "answer"), [("İstanbul", "istanbul'dur"), ("istanbul", "Cevap: İSTANBUL.")])
def test_turkish_dotted_capital_i_matches_its_lowercase(expected: str, answer: str):
    assert _evaluate({"expected_answer": expected}, answer).correct is True
