"""Content Foundation Deterministic Evaluator

Phase 1: Deterministic evaluation for exercise types.
NO AI involved in evaluation path.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set


# ---------------------------------------------------------------------------
# Result Type
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EvaluationResult:
    """Result of deterministic exercise evaluation."""
    correct: bool
    score: float  # 0.0 to 1.0
    evaluation: Dict[str, Any]


# ---------------------------------------------------------------------------
# Normalization Utilities
# ---------------------------------------------------------------------------

def _normalize_text(text: str, mode: str = "trim_case_unicode") -> str:
    """Normalize text for comparison.

    Modes:
    - "trim": strip whitespace only
    - "trim_case": strip + lower
    - "trim_case_unicode": strip + lower + NFKC unicode normalization
    """
    if not isinstance(text, str):
        return ""

    s = text.strip()

    if mode in ("trim_case", "trim_case_unicode"):
        s = s.lower()

    if mode == "trim_case_unicode":
        s = unicodedata.normalize("NFKC", s)

    return s


def _normalize_answer(answer: Any, mode: str = "trim_case_unicode") -> str:
    """Normalize an answer value to string for comparison."""
    if answer is None:
        return ""
    if isinstance(answer, (int, float)):
        return str(answer)
    if isinstance(answer, bool):
        return str(answer).lower()
    if isinstance(answer, str):
        return _normalize_text(answer, mode)
    # For lists/dicts, use string representation
    return _normalize_text(str(answer), mode)


# ---------------------------------------------------------------------------
# Multiple Choice Evaluation
# ---------------------------------------------------------------------------

def evaluate_multiple_choice(
    user_answer: List[int],
    correct_answer: List[int],
) -> EvaluationResult:
    """Evaluate multiple choice answer.

    Exact set match - order doesn't matter, no partial credit.
    Both user_answer and correct_answer are lists of option indices (0-based).
    """
    # Normalize to sets for exact match
    user_set: Set[int] = set(int(x) for x in user_answer) if user_answer else set()
    correct_set: Set[int] = set(int(x) for x in correct_answer) if correct_answer else set()

    is_correct = user_set == correct_set

    return EvaluationResult(
        correct=is_correct,
        score=1.0 if is_correct else 0.0,
        evaluation={
            "type": "multiple_choice",
            "user_answer": sorted(user_set),
            "correct_answer": sorted(correct_set),
            "matched": is_correct,
        }
    )


# ---------------------------------------------------------------------------
# Exact Short Answer Evaluation
# ---------------------------------------------------------------------------

def evaluate_exact_short_answer(
    user_answer: Any,
    correct_answer: Any,
    normalization: str = "trim_case_unicode",
) -> EvaluationResult:
    """Evaluate exact short answer.

    Normalization modes:
    - "trim": strip whitespace only
    - "trim_case": strip + lower
    - "trim_case_unicode": strip + lower + NFKC unicode normalization (default)

    Returns exact match (1.0) or no match (0.0) - no partial credit.
    """
    normalized_user = _normalize_answer(user_answer, normalization)
    normalized_correct = _normalize_answer(correct_answer, normalization)

    is_correct = normalized_user == normalized_correct

    return EvaluationResult(
        correct=is_correct,
        score=1.0 if is_correct else 0.0,
        evaluation={
            "type": "exact_short_answer",
            "user_answer": user_answer,
            "correct_answer": correct_answer,
            "normalization": normalization,
            "normalized_user": normalized_user,
            "normalized_correct": normalized_correct,
            "matched": is_correct,
        }
    )


# ---------------------------------------------------------------------------
# Keyword Criteria Evaluation
# ---------------------------------------------------------------------------

def evaluate_keyword_criteria(
    user_answer: str,
    keywords: List[str],
    mode: str = "all",
    normalization: str = "trim_case_unicode",
) -> EvaluationResult:
    """Evaluate keyword-based criteria.

    Modes:
    - "all": ALL keywords must be present (AND logic)
    - "any": AT LEAST ONE keyword must be present (OR logic)
    - "weighted": each keyword contributes equally to score

    Keyword matching is case-insensitive substring search after normalization.
    """
    if not keywords:
        return EvaluationResult(
            correct=True,
            score=1.0,
            evaluation={
                "type": "keyword_criteria",
                "mode": mode,
                "matched": True,
                "reason": "no keywords specified",
            }
        )

    normalized_answer = _normalize_text(user_answer, normalization)
    normalized_keywords = [_normalize_text(k, normalization) for k in keywords]

    # Check each keyword as substring
    matched_keywords = []
    for kw in normalized_keywords:
        if kw in normalized_answer:
            matched_keywords.append(kw)

    if mode == "all":
        is_correct = len(matched_keywords) == len(normalized_keywords)
        score = 1.0 if is_correct else 0.0
    elif mode == "any":
        is_correct = len(matched_keywords) > 0
        score = 1.0 if is_correct else 0.0
    elif mode == "weighted":
        # Each keyword contributes equally
        score = len(matched_keywords) / len(normalized_keywords)
        is_correct = score >= 0.5  # Threshold for "correct"
    else:
        raise ValueError(f"Invalid keyword mode: {mode}. Must be 'all', 'any', or 'weighted'.")

    return EvaluationResult(
        correct=is_correct,
        score=score,
        evaluation={
            "type": "keyword_criteria",
            "mode": mode,
            "keywords": keywords,
            "matched_keywords": matched_keywords,
            "total_keywords": len(normalized_keywords),
            "matched_count": len(matched_keywords),
            "matched": is_correct,
        }
    )


# ---------------------------------------------------------------------------
# Main Evaluation Dispatcher
# ---------------------------------------------------------------------------

def evaluate_exercise(
    exercise_type: str,
    user_answer: Any,
    correct_answer: Any,
    **kwargs,
) -> EvaluationResult:
    """Dispatch to appropriate evaluator based on exercise type.

    Args:
        exercise_type: One of "multiple_choice", "exact_short_answer", "keyword_criteria"
        user_answer: User's submitted answer
        correct_answer: Correct answer from exercise version
        **kwargs: Additional parameters (normalization, mode, etc.)

    Returns:
        EvaluationResult with correct, score, and evaluation details.
    """
    if exercise_type == "multiple_choice":
        return evaluate_multiple_choice(user_answer, correct_answer)
    elif exercise_type == "exact_short_answer":
        normalization = kwargs.get("normalization", "trim_case_unicode")
        return evaluate_exact_short_answer(user_answer, correct_answer, normalization)
    elif exercise_type == "keyword_criteria":
        mode = kwargs.get("mode", "all")
        normalization = kwargs.get("normalization", "trim_case_unicode")
        return evaluate_keyword_criteria(user_answer, correct_answer, mode, normalization)
    else:
        raise ValueError(f"Unknown exercise type: {exercise_type}")


# ---------------------------------------------------------------------------
# Validation Helpers
# ---------------------------------------------------------------------------

def validate_multiple_choice_answer(answer: Any) -> List[int]:
    """Validate and coerce multiple choice answer to list of ints."""
    if not isinstance(answer, list):
        raise ValueError("Multiple choice answer must be a list of option indices")
    return [int(x) for x in answer]


def validate_short_answer(answer: Any) -> str:
    """Validate and coerce short answer to string."""
    if answer is None:
        return ""
    return str(answer)


def validate_keyword_answer(answer: Any) -> str:
    """Validate and coerce keyword answer to string."""
    if answer is None:
        return ""
    return str(answer)