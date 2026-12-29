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


@pytest.mark.parametrize(("value", "answer"), [
    (1234.56, "Toplam 1.234,56 lira"),
    (1234.56, "Total 1,234.56 lira"),
    (1234567, "Nüfus 1.234.567"),
    (1234567, "Population 1,234,567"),
    (3.14, "Yaklaşık 3,14"),
])
def test_turkish_and_english_number_separators_are_read_the_same(value: float, answer: str):
    assert _evaluate({"type": "numeric", "expected_values": [value]}, answer).correct is True


def test_wrong_number_with_expected_value_in_context_is_an_extraction_error():
    chunks = [{"doc_id": "d", "text": "Boyu 8849 metredir."}]
    result = _evaluate({"type": "numeric", "expected_values": [8849.0], "evidence": [{"doc_id": "d", "quote": "8849"}]},
                       "8000 metre", candidates=chunks, ranked=chunks, context=chunks)
    assert result.attribution == "GEN_NUMBER_EXTRACTION"


@pytest.mark.parametrize("numeric", [{"expected_values": [5]}, {"expected_min": 4, "expected_max": 6}])
def test_numeric_match_still_respects_required_and_forbidden_phrases(numeric: dict):
    assert _evaluate({**numeric, "must_include": ["metre"]}, "5 kilo").correct is False
    assert _evaluate({**numeric, "must_not_include": ["tahminen"]}, "tahminen 5").correct is False
    assert _evaluate({**numeric, "must_include": ["metre"]}, "5 metre").correct is True
    assert _evaluate({**numeric, "must_include": ["metre"]}, "9 metre").correct is False


def test_evidence_quote_split_by_a_line_break_is_still_found():
    chunks = [{"doc_id": "d", "text": "Kutup ayısı\n  deniz buzunda avlanır."}]
    result = _evaluate({"expected_answer": "fok", "evidence": [{"doc_id": "d", "quote": "Kutup ayısı deniz buzunda"}]},
                       "balık", candidates=chunks, ranked=chunks, context=chunks)
    assert result.evidence_in_context is True
    assert result.attribution == "GEN_WRONG_OTHER"


@pytest.mark.parametrize(("expected", "answer", "correct"), [
    ("12", "Oran 12,5", False),
    ("12", "Oran 12.5", False),
    ("5", "Oran 12,5", False),
    ("12", "Toplam 12.500 lira", False),
    ("1.234", "Toplam 1.234,56 lira", False),
    ("12", "Toplam 12,00 lira", True),
    ("12", "Sayılar 12, 5 ve 7", True),
    ("12,5", "Oran 12.5", True),
    ("1 234", "Toplam 1.234 kişi", True),
    ("2024", "12.05.2024 günü", True),
    ("3", "Sürüm 3.12.1", True),
])
def test_expected_number_must_not_match_part_of_a_decimal_or_grouped_number(expected: str, answer: str, correct: bool):
    assert _evaluate({"expected_answer": expected}, answer).correct is correct


@pytest.mark.parametrize(("expected", "answer", "correct"), [
    ("possible", "This is impossible", False),
    ("şık", "Bir ışık yandı", False),
    ("possible", "Yes, possible.", True),
    ("İstanbul", "Başkent İstanbul'dadır", True),
    ("kitap", "Raftaki kitaplar", True),
    ("km", "100km", True),
    ("возможно", "Это невозможно", False),
    ("возможно", "Да, возможно.", True),
    ("Москв", "Он живёт в Москве", True),
    ("δύναμη", "Μια υπερδύναμη", False),
    ("δύναμη", "Η δύναμη", True),
    ("北京", "首都是北京市", True),
    ("東京", "首都は東京です", True),
    ("กรุงเทพ", "เมืองกรุงเทพมหานคร", True),
    ("كتاب", "هذا الكتاب", True),
    ("iPhone", "我的iPhone", True),
])
def test_expected_word_must_not_match_from_the_middle_of_a_word(expected: str, answer: str, correct: bool):
    assert _evaluate({"expected_answer": expected}, answer).correct is correct


def test_forbidden_word_is_not_found_inside_another_word():
    golden = {"expected_answer": "karar", "must_not_include": ["possible"]}
    assert _evaluate(golden, "karar: impossible").correct is True
    assert _evaluate(golden, "karar: possible").correct is False


def test_unit_must_not_match_the_end_of_another_unit():
    golden = {"type": "numeric", "expected_values": [5], "unit": "g"}
    assert _evaluate(golden, "5 kg").correct is False
    assert _evaluate(golden, "5g").correct is True


@pytest.mark.parametrize(("expected", "answer", "correct"), [
    ("ışık", "Cevap: IŞIK", True),
    ("IŞIK", "ışıktır", True),
    ("IBM", "ibm", True),
    ("Iowa", "IOWA", True),
    ("sınır", "sinir", False),
])
def test_turkish_capital_dotless_i_matches_its_lowercase(expected: str, answer: str, correct: bool):
    assert _evaluate({"expected_answer": expected}, answer).correct is correct


@pytest.mark.parametrize(("expected", "answer", "correct"), [
    ("12", "Toplantı 12.30'da", True),
    ("12", "Toplantı 12.30’dan sonra", True),
    ("12", "Toplantı saat 12.30", True),
    ("12", "At 12.30 pm", True),
    ("12.30", "Toplantı 12:30'da", True),
    ("12:30", "Toplantı 12.30'da", True),
    ("12.30", "Toplantı saat 12.30", True),
    ("12", "Oran 12.30", False),
    ("12", "Oran %12.50'de kaldı", False),
    ("12", "Oran 12.75'te kaldı", False),
])
def test_dotted_clock_time_is_not_read_as_a_decimal(expected: str, answer: str, correct: bool):
    assert _evaluate({"expected_answer": expected}, answer).correct is correct


@pytest.mark.parametrize(("value", "answer", "correct"), [
    (1234, "Toplam 1.234 kişi", True),
    (1.234, "Yaklaşık 1.234", True),
    ("1.234", "Toplam 1234 kişi", True),
    (1.234, "Yaklaşık 1,234", True),
    (1234, "Population 1,234", True),
    (0.125, "Oran 0,125", True),
    (1.5, "Oran 1.234", False),
    (1.234, "Toplam 1234 kişi", False),
    (125, "Oran 0,125", False),
    (125, "Oran 0.125", False),
])
def test_ambiguous_thousands_separator_matches_either_reading(value: object, answer: str, correct: bool):
    assert _evaluate({"type": "numeric", "expected_values": [value]}, answer).correct is correct
