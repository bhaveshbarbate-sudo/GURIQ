"""Tests for the deterministic exercise evaluator.

Tests all three exercise types: multiple_choice, exact_short_answer,
and keyword_criteria.
"""

import pytest

from app.modules.content.evaluator import (
    evaluate_keyword_criteria,
    evaluate_exact_short_answer,
    evaluate_multiple_choice,
    evaluate_exercise,
    EvaluationResult,
)


# ---------------------------------------------------------------------------
# Multiple Choice Tests
# ---------------------------------------------------------------------------


class TestEvaluateMultipleChoice:
    def test_correct_single_answer(self):
        """Single correct option selected."""
        result = evaluate_multiple_choice([0], [0])
        assert result.correct is True
        assert result.score == 1.0
        assert result.evaluation["matched"] is True

    def test_incorrect_single_answer(self):
        """Wrong option selected."""
        result = evaluate_multiple_choice([1], [0])
        assert result.correct is False
        assert result.score == 0.0
        assert result.evaluation["matched"] is False

    def test_correct_multiple_answers(self):
        """Multiple correct options selected in different order."""
        result = evaluate_multiple_choice([1, 0], [0, 1])
        assert result.correct is True
        assert result.score == 1.0

    def test_incorrect_multiple_answers(self):
        """Extra wrong option selected."""
        result = evaluate_multiple_choice([0, 1, 2], [0, 1])
        assert result.correct is False
        assert result.score == 0.0

    def test_empty_vs_empty(self):
        """Both empty lists match."""
        result = evaluate_multiple_choice([], [])
        assert result.correct is True
        assert result.score == 1.0

    def test_empty_vs_nonempty(self):
        """Empty vs nonempty doesn't match."""
        result = evaluate_multiple_choice([], [0])
        assert result.correct is False
        assert result.score == 0.0

    def test_evaluation_dict_structure(self):
        """Evaluation dict has required keys."""
        result = evaluate_multiple_choice([0], [0])
        assert "type" in result.evaluation
        assert result.evaluation["type"] == "multiple_choice"
        assert "user_answer" in result.evaluation
        assert "correct_answer" in result.evaluation
        assert "matched" in result.evaluation


# ---------------------------------------------------------------------------
# Exact Short Answer Tests
# ---------------------------------------------------------------------------


class TestEvaluateExactShortAnswer:
    def test_exact_match(self):
        """Exact string match."""
        result = evaluate_exact_short_answer("hello", "hello")
        assert result.correct is True
        assert result.score == 1.0

    def test_case_insensitive_match(self):
        """Default trim_case_unicode lowercases."""
        result = evaluate_exact_short_answer("HELLO", "hello")
        assert result.correct is True
        assert result.score == 1.0

    def test_whitespace_stripped(self):
        """Leading/trailing whitespace stripped."""
        result = evaluate_exact_short_answer("  hello  ", "hello")
        assert result.correct is True
        assert result.score == 1.0

    def test_no_match(self):
        """Different answer."""
        result = evaluate_exact_short_answer("wrong", "hello")
        assert result.correct is False
        assert result.score == 0.0

    def test_numeric_answer(self):
        """Numeric answer converted to string."""
        result = evaluate_exact_short_answer(42, "42")
        assert result.correct is True
        assert result.score == 1.0

    def test_trim_mode_only_strips_whitespace(self):
        """trim mode preserves case."""
        result = evaluate_exact_short_answer("Hello", "hello", normalization="trim")
        assert result.correct is False

    def test_trim_case_mode(self):
        """trim_case strips + lowercases."""
        result = evaluate_exact_short_answer("Hello", "hello", normalization="trim_case")
        assert result.correct is True

    def test_unicode_normalization(self):
        """NFKC normalization handles composed/decomposed forms."""
        # e.g., é (U+00E9) vs e + ́ (U+0065 U+0301)
        result = evaluate_exact_short_answer("café", "café")
        assert result.correct is True
        assert result.score == 1.0

    def test_empty_answer(self):
        """Empty strings match."""
        result = evaluate_exact_short_answer("", "")
        assert result.correct is True
        assert result.score == 1.0

    def test_none_answer(self):
        """None becomes empty string."""
        result = evaluate_exact_short_answer(None, "")
        assert result.correct is True

    def test_evaluation_dict_structure(self):
        """Evaluation dict has required keys."""
        result = evaluate_exact_short_answer("hello", "hello")
        assert result.evaluation["type"] == "exact_short_answer"
        assert "user_answer" in result.evaluation
        assert "correct_answer" in result.evaluation
        assert "normalized_user" in result.evaluation
        assert "normalized_correct" in result.evaluation


# ---------------------------------------------------------------------------
# Keyword Criteria Tests
# ---------------------------------------------------------------------------


class TestEvaluateKeywordCriteria:
    def test_all_mode_all_matched(self):
        """All keywords present in all mode."""
        result = evaluate_keyword_criteria(
            "I want to reuse and test code",
            ["reuse", "test"],
            mode="all",
        )
        assert result.correct is True
        assert result.score == 1.0

    def test_all_mode_some_missing(self):
        """Missing keyword fails all mode."""
        result = evaluate_keyword_criteria(
            "I want to reuse code",
            ["reuse", "test"],
            mode="all",
        )
        assert result.correct is False
        assert result.score == 0.0

    def test_any_mode_one_matched(self):
        """At least one keyword present passes any mode."""
        result = evaluate_keyword_criteria(
            "I want to reuse code",
            ["reuse", "test"],
            mode="any",
        )
        assert result.correct is True
        assert result.score == 1.0

    def test_any_mode_none_matched(self):
        """No keywords present fails any mode."""
        result = evaluate_keyword_criteria(
            "This has nothing",
            ["reuse", "test"],
            mode="any",
        )
        assert result.correct is False
        assert result.score == 0.0

    def test_weighted_mode_partial_match(self):
        """Weighted score is partial based on match count."""
        result = evaluate_keyword_criteria(
            "reuse",
            ["reuse", "test", "readable"],
            mode="weighted",
        )
        assert result.score == 1/3
        assert result.correct is False  # below 0.5 threshold

    def test_weighted_mode_full_match(self):
        """All keywords matched = full score."""
        result = evaluate_keyword_criteria(
            "reuse test readable",
            ["reuse", "test", "readable"],
            mode="weighted",
        )
        assert result.correct is True
        assert result.score == 1.0

    def test_weighted_mode_threshold(self):
        """Score at 0.5 threshold is correct."""
        result = evaluate_keyword_criteria(
            "reuse test",
            ["reuse", "test", "readable", "clean"],
            mode="weighted",
        )
        assert result.score == 0.5
        assert result.correct is True

    def test_case_insensitive_matching(self):
        """Keywords matched case-insensitively."""
        result = evaluate_keyword_criteria(
            "REUSE AND TEST CODE",
            ["reuse", "test"],
            mode="all",
        )
        assert result.correct is True

    def test_substring_matching(self):
        """Keywords are substring matches."""
        result = evaluate_keyword_criteria(
            "I like to use functions",
            ["use"],
            mode="any",
        )
        assert result.correct is True

    def test_empty_keywords_returns_correct(self):
        """No keywords specified passes."""
        result = evaluate_keyword_criteria("anything", [], mode="all")
        assert result.correct is True
        assert result.score == 1.0

    def test_invalid_mode_raises(self):
        """Invalid mode raises ValueError."""
        with pytest.raises(ValueError):
            evaluate_keyword_criteria("test", ["reuse"], mode="invalid")

    def test_evaluation_dict_structure(self):
        """Evaluation dict has required keys."""
        result = evaluate_keyword_criteria("reuse", ["reuse", "test"], mode="weighted")
        assert result.evaluation["type"] == "keyword_criteria"
        assert result.evaluation["mode"] == "weighted"
        assert "matched_keywords" in result.evaluation
        assert "total_keywords" in result.evaluation
        assert "matched_count" in result.evaluation


# ---------------------------------------------------------------------------
# Dispatch Tests
# ---------------------------------------------------------------------------


class TestEvaluateExercise:
    def test_dispatch_multiple_choice(self):
        """Dispatch to multiple_choice evaluator."""
        result = evaluate_exercise("multiple_choice", [0], [0])
        assert result.correct is True

    def test_dispatch_exact_short_answer(self):
        """Dispatch to exact_short_answer evaluator."""
        result = evaluate_exercise("exact_short_answer", "hello", "hello")
        assert result.correct is True

    def test_dispatch_keyword_criteria(self):
        """Dispatch to keyword_criteria evaluator."""
        result = evaluate_exercise(
            "keyword_criteria",
            "reuse test",
            ["reuse", "test"],
            mode="all",
        )
        assert result.correct is True

    def test_dispatch_unknown_type_raises(self):
        """Unknown type raises ValueError."""
        with pytest.raises(ValueError):
            evaluate_exercise("unknown", "data", {})

    def test_dispatch_with_kwargs(self):
        """Extra kwargs passed through correctly."""
        result = evaluate_exercise(
            "keyword_criteria",
            "reuse",
            ["reuse", "test"],
            mode="any",
        )
        assert result.correct is True