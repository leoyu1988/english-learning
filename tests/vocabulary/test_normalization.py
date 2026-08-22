from english_learning.vocabulary.normalization import normalize_english


def test_normalization_collapses_case_space_unicode_and_terminal_punctuation():
    assert normalize_english("  Ｔake   It Easy！ ") == "take it easy"


def test_normalization_preserves_word_forms():
    assert normalize_english("work") != normalize_english("works")
