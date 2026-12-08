from tools import validation


def test_front_equals_back_flags_exact_match():
    assert validation.front_equals_back({"Front": "X", "Back": "X"}, "Front", "Back") is not None


def test_front_equals_back_ignores_different_text():
    assert validation.front_equals_back({"Front": "X", "Back": "Y"}, "Front", "Back") is None


def test_find_near_duplicates_above_threshold():
    existing = [{"noteId": 1, "text": "O que e TCP"}]
    result = validation.find_near_duplicates("O que e TCP?", existing, threshold=0.85)
    assert result[0]["noteId"] == 1


def test_find_near_duplicates_below_threshold_excluded():
    existing = [{"noteId": 1, "text": "completely unrelated content"}]
    assert validation.find_near_duplicates("O que e TCP?", existing) == []


def test_missing_field_warning_flags_empty():
    assert validation.missing_field_warning({"Fonte": "  "}, "Fonte") is not None


def test_missing_field_warning_ignores_present():
    assert validation.missing_field_warning({"Fonte": "Lei 8112"}, "Fonte") is None
