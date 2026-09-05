"""
Evaluation Service
------------------
Service-layer logic for Phase 2.9c AI evaluations.

This module orchestrates the full evaluation lifecycle:

  1. Create a PENDING AIEvaluation row (idempotent).
  2. Build the prompt for the AI provider.
  3. Call the AI provider.
  4. Defensively validate the AI output against the Pydantic schema.
  5. Transition the AIEvaluation row to COMPLETED (with validated
     output and score) or FAILED (with a safe error message).

Strict invariants:
- The evaluation is IDEMPOTENT. If a row already exists for the
  (mission_attempt_id, evaluation_type) tuple, the existing row is
  returned without re-running the AI. A COMPLETED row stays
  COMPLETED. A FAILED row stays FAILED. There is no retry.
- The AI output is UNTRUSTED. It is parsed as JSON and validated
  against the Pydantic schema. If parsing or validation fails, the
  row is transitioned to FAILED with a safe error message.
- The raw AI output is ALWAYS persisted (even on failure) for
  auditability.
- The validated output and score are persisted ONLY on successful
  validation.
- The error_message is persisted ONLY on failure. It is truncated
  to fit the DB column.
- The model_version and prompt_version are persisted on the row so
  historical evaluations can be re-interpreted.

Failure handling:
- All AI provider errors are caught and translated to a safe
  EvaluationServiceError. The original exception is chained (for
  logs) but never leaked in the message.
- All Pydantic validation errors are caught and translated to a
  safe EvaluationServiceError.
- All persistence errors are caught and translated to a safe
  EvaluationServiceError.
- The caller (integration layer) is responsible for failure
  isolation: an EvaluationServiceError must NOT roll back any
  persisted lifecycle state (mission completion, reflection).

This module does NOT:
- Accept a user_id from the client. Ownership is ALWAYS derived
  from the authenticated User passed in by the caller.
- Implement API endpoints, background jobs, or frontend integration.
- Implement retry logic. A FAILED row remains FAILED.
- Call the AI provider in a background task. The call is
  synchronous and bounded by the provider's timeout.
"""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Optional

from pydantic import ValidationError

from app.modules.ai import providers as ai_providers
from app.modules.ai.providers import (
    ProviderError,
    ProviderResult,
    get_config as get_provider_config,
)
from app.modules.evaluations.models import (
    AIEvaluation,
    EVAL_TYPE_ATTEMPT_QUALITY,
    EVAL_TYPE_REFLECTION_QUALITY,
    STATUS_COMPLETED,
    STATUS_FAILED,
)
from app.modules.evaluations.persistence import (
    EvaluationLifecycleError,
    EvaluationNotFoundError,
    EvaluationPersistenceError,
    create_pending_evaluation,
    get_evaluation_by_type,
    update_evaluation_status,
)
from app.modules.evaluations.prompts import (
    PROMPT_VERSION_ATTEMPT_QUALITY,
    PROMPT_VERSION_REFLECTION_QUALITY,
    build_attempt_quality_prompt,
    build_reflection_quality_prompt,
)
from app.modules.evaluations.schemas import (
    AttemptQualityOutput,
    ReflectionQualityOutput,
)
from app.modules.users.models import User

if TYPE_CHECKING:
    # Imported only for type hints to avoid circular imports at runtime.
    from app.modules.missions.models import Mission, MissionAttempt, Reflection


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Domain errors
# ---------------------------------------------------------------------------


class EvaluationServiceError(Exception):
    """
    Raised when an evaluation cannot be completed.

    Safe to expose to clients. The original exception is chained
    (for logs) but never leaked in the message.

    This is the umbrella error for all evaluation failures:
    - AI provider errors (auth, rate limit, timeout, unavailable,
      response error).
    - AI output validation errors (malformed JSON, schema mismatch).
    - Persistence errors (DB failure during status update).
    """


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _safe_error_message(exc: Exception, max_len: int = 500) -> str:
    """
    Build a safe, client-facing error message from an exception.

    The message is truncated to fit the DB column. The original
    exception class name is included for log correlation, but the
    original message is NOT included (it may contain sensitive
    details or partial prompts).
    """
    cls_name = type(exc).__name__
    msg = f"AI evaluation failed: {cls_name}"
    if len(msg) > max_len:
        msg = msg[: max_len - 3] + "..."
    return msg


def _parse_ai_output(content: str) -> dict:
    """
    Parse the AI provider's raw output as JSON.

    The model is asked to return STRICT JSON. We accept:
    - A pure JSON object.
    - A JSON object wrapped in ```json ... ``` fences.
    - A JSON object preceded by prose (we extract the first {...}
      block).

    Args:
        content: The raw AI output string.

    Returns:
        The parsed JSON object as a dict.

    Raises:
        EvaluationServiceError: If the content cannot be parsed as
            a JSON object.
    """
    if not isinstance(content, str):
        raise EvaluationServiceError("AI output is not a string.")

    text = content.strip()
    if not text:
        raise EvaluationServiceError("AI output is empty.")

    # Strip markdown code fences if present.
    if text.startswith("```"):
        # Remove the opening fence (with optional language tag).
        first_newline = text.find("\n")
        if first_newline != -1:
            text = text[first_newline + 1 :]
        # Remove the closing fence.
        if text.endswith("```"):
            text = text[: -3]
        text = text.strip()

    # Try direct parse first.
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except (json.JSONDecodeError, ValueError):
        pass

    # Fallback: extract the first {...} block.
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidate = text[start : end + 1]
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return parsed
        except (json.JSONDecodeError, ValueError):
            pass

    raise EvaluationServiceError("AI output is not valid JSON.")


def _call_provider(messages: list, *, feature: str, user_id: Optional[int] = None) -> ProviderResult:
    """
    Call the AI provider with the given messages.

    Wraps the provider call in a try/except that translates all
    provider errors to EvaluationServiceError.

    NOTE: We call `ai_providers.complete(...)` (the module
    attribute) rather than a locally-bound reference. This is so
    that tests can monkeypatch `app.modules.ai.providers.complete`
    and have the change take effect here.

    Args:
        messages: The message list to send to the provider.
        feature: Token tracking feature label (e.g.,
            "mission_evaluation_attempt" or "mission_evaluation_reflection").
        user_id: Optional user ID for token usage tracking.

    Returns:
        The ProviderResult from the provider.

    Raises:
        EvaluationServiceError: If the provider call fails.
    """
    try:
        return ai_providers.complete(messages, feature=feature, user_id=user_id)
    except ProviderError as exc:
        logger.warning("AI provider error during evaluation.")
        raise EvaluationServiceError(
            "AI evaluation failed: provider error."
        ) from exc
    except Exception as exc:
        # Defensive: any unexpected error from the provider layer
        # is translated to a safe domain error.
        logger.warning("Unexpected error during AI provider call.")
        raise EvaluationServiceError(
            "AI evaluation failed: provider error."
        ) from exc


def _validate_attempt_output(parsed: dict) -> AttemptQualityOutput:
    """
    Validate parsed AI output against the AttemptQualityOutput schema.

    Args:
        parsed: The parsed JSON dict.

    Returns:
        A validated AttemptQualityOutput.

    Raises:
        EvaluationServiceError: If validation fails.
    """
    try:
        return AttemptQualityOutput.model_validate(parsed)
    except ValidationError as exc:
        logger.warning("Attempt-quality output validation failed.")
        raise EvaluationServiceError(
            "AI evaluation failed: invalid output."
        ) from exc


def _validate_reflection_output(parsed: dict) -> ReflectionQualityOutput:
    """
    Validate parsed AI output against the ReflectionQualityOutput schema.

    Args:
        parsed: The parsed JSON dict.

    Returns:
        A validated ReflectionQualityOutput.

    Raises:
        EvaluationServiceError: If validation fails.
    """
    try:
        return ReflectionQualityOutput.model_validate(parsed)
    except ValidationError as exc:
        logger.warning("Reflection-quality output validation failed.")
        raise EvaluationServiceError(
            "AI evaluation failed: invalid output."
        ) from exc


def _persist_completed(
    user: User,
    evaluation_id: int,
    raw_ai_output: dict,
    validated: dict,
    score: int,
) -> AIEvaluation:
    """
    Transition an evaluation row to COMPLETED.

    Wraps the persistence call in a try/except that translates
    persistence errors to EvaluationServiceError.

    Args:
        user: The authenticated User.
        evaluation_id: The AIEvaluation row id.
        raw_ai_output: The raw AI output (always persisted).
        validated: The validated AI output (persisted on success).
        score: The evaluation score 0..100.

    Returns:
        The updated AIEvaluation ORM object.

    Raises:
        EvaluationServiceError: If the persistence call fails.
    """
    try:
        return update_evaluation_status(
            user=user,
            evaluation_id=evaluation_id,
            new_status=STATUS_COMPLETED,
            raw_ai_output=raw_ai_output,
            validated_output=validated,
            score=score,
        )
    except (EvaluationNotFoundError, EvaluationLifecycleError) as exc:
        # These are programming/data errors, not transient failures.
        logger.warning("Failed to persist COMPLETED evaluation.")
        raise EvaluationServiceError(
            "AI evaluation failed: persistence error."
        ) from exc
    except EvaluationPersistenceError as exc:
        logger.warning("Failed to persist COMPLETED evaluation.")
        raise EvaluationServiceError(
            "AI evaluation failed: persistence error."
        ) from exc


def _persist_failed(
    user: User,
    evaluation_id: int,
    raw_ai_output: dict,
    error_message: str,
) -> AIEvaluation:
    """
    Transition an evaluation row to FAILED.

    Wraps the persistence call in a try/except that translates
    persistence errors to EvaluationServiceError.

    Args:
        user: The authenticated User.
        evaluation_id: The AIEvaluation row id.
        raw_ai_output: The raw AI output (always persisted).
        error_message: A safe error message.

    Returns:
        The updated AIEvaluation ORM object.

    Raises:
        EvaluationServiceError: If the persistence call fails.
    """
    try:
        return update_evaluation_status(
            user=user,
            evaluation_id=evaluation_id,
            new_status=STATUS_FAILED,
            raw_ai_output=raw_ai_output,
            error_message=error_message,
        )
    except (EvaluationNotFoundError, EvaluationLifecycleError) as exc:
        logger.warning("Failed to persist FAILED evaluation.")
        raise EvaluationServiceError(
            "AI evaluation failed: persistence error."
        ) from exc
    except EvaluationPersistenceError as exc:
        logger.warning("Failed to persist FAILED evaluation.")
        raise EvaluationServiceError(
            "AI evaluation failed: persistence error."
        ) from exc


# ---------------------------------------------------------------------------
# Public API: Attempt quality evaluation
# ---------------------------------------------------------------------------


def evaluate_attempt_quality(
    user: User,
    mission: "Mission",
    attempt: "MissionAttempt",
) -> AIEvaluation:
    """
    Evaluate the quality of a completed mission attempt.

    This is the canonical entry point for attempt-quality
    evaluation. It is IDEMPOTENT: if an evaluation already exists
    for the (attempt.id, ATTEMPT_QUALITY) tuple, the existing row
    is returned without re-running the AI.

    Flow:
      1. Create (or fetch) a PENDING AIEvaluation row.
      2. If the row is already COMPLETED or FAILED, return it
         unchanged (no retry).
      3. Build the prompt.
      4. Call the AI provider.
      5. Parse and validate the AI output.
      6. Transition the row to COMPLETED (with validated output and
         score) or FAILED (with a safe error message).

    The caller MUST pass the authenticated User. Ownership is
    derived from the User object — never from any client-supplied
    identifier.

    Args:
        user: The authenticated User.
        mission: The Mission ORM object.
        attempt: The MissionAttempt ORM object.

    Returns:
        The AIEvaluation ORM object (refreshed). The row's status
        is COMPLETED on success, FAILED on validation/provider
        failure, or PENDING if the AI call is still in progress
        (which should not happen in the synchronous flow).

    Raises:
        ValueError: If user, mission, or attempt is None.
        EvaluationServiceError: If the evaluation cannot be
            completed for any reason.
    """
    if user is None:
        raise ValueError("User must not be None.")
    if mission is None:
        raise ValueError("mission must not be None.")
    if attempt is None:
        raise ValueError("attempt must not be None.")

    # Step 1: Create or fetch the PENDING row.
    try:
        row = create_pending_evaluation(
            user=user,
            mission_attempt_id=int(attempt.id),
            evaluation_type=EVAL_TYPE_ATTEMPT_QUALITY,
            model_version=str(get_provider_config().model),
            prompt_version=PROMPT_VERSION_ATTEMPT_QUALITY,
        )
    except EvaluationPersistenceError as exc:
        logger.warning("Failed to create pending attempt-quality evaluation.")
        raise EvaluationServiceError(
            "AI evaluation failed: persistence error."
        ) from exc

    # Step 2: Idempotency check. If the row is already in a terminal
    # state, return it unchanged.
    if row.status != "PENDING":
        return row

    # Step 3: Build the prompt.
    try:
        messages = build_attempt_quality_prompt(mission, attempt)
    except ValueError as exc:
        # Programming error: invalid input. Mark FAILED.
        logger.warning("Failed to build attempt-quality prompt.")
        return _persist_failed(
            user=user,
            evaluation_id=int(row.id),
            raw_ai_output={"error": "prompt_build_failed"},
            error_message=_safe_error_message(exc),
        )

    # Step 4: Call the AI provider.
    try:
        result = _call_provider(messages, feature="mission_evaluation_attempt", user_id=user.id)
    except EvaluationServiceError as exc:
        # Provider failure. Mark FAILED with the raw output as None
        # (we never got a response).
        return _persist_failed(
            user=user,
            evaluation_id=int(row.id),
            raw_ai_output={"error": "provider_call_failed"},
            error_message=_safe_error_message(exc),
        )

    # Step 5: Parse and validate the AI output.
    raw_content = result.content if isinstance(result.content, str) else str(result.content)
    try:
        parsed = _parse_ai_output(raw_content)
    except EvaluationServiceError as exc:
        return _persist_failed(
            user=user,
            evaluation_id=int(row.id),
            raw_ai_output={"raw": raw_content},
            error_message=_safe_error_message(exc),
        )

    try:
        validated = _validate_attempt_output(parsed)
    except EvaluationServiceError as exc:
        return _persist_failed(
            user=user,
            evaluation_id=int(row.id),
            raw_ai_output=parsed,
            error_message=_safe_error_message(exc),
        )

    # Step 6: Persist COMPLETED.
    validated_dict = validated.model_dump()
    return _persist_completed(
        user=user,
        evaluation_id=int(row.id),
        raw_ai_output=parsed,
        validated=validated_dict,
        score=int(validated.score),
    )


# ---------------------------------------------------------------------------
# Public API: Reflection quality evaluation
# ---------------------------------------------------------------------------


def evaluate_reflection_quality(
    user: User,
    mission: "Mission",
    attempt: "MissionAttempt",
    reflection: "Reflection",
) -> AIEvaluation:
    """
    Evaluate the quality of a user-authored reflection.

    This is the canonical entry point for reflection-quality
    evaluation. It is IDEMPOTENT: if an evaluation already exists
    for the (attempt.id, REFLECTION_QUALITY) tuple, the existing
    row is returned without re-running the AI.

    Flow:
      1. Create (or fetch) a PENDING AIEvaluation row.
      2. If the row is already COMPLETED or FAILED, return it
         unchanged (no retry).
      3. Build the prompt.
      4. Call the AI provider.
      5. Parse and validate the AI output.
      6. Transition the row to COMPLETED (with validated output and
         score) or FAILED (with a safe error message).

    The caller MUST pass the authenticated User. Ownership is
    derived from the User object — never from any client-supplied
    identifier.

    Args:
        user: The authenticated User.
        mission: The Mission ORM object.
        attempt: The MissionAttempt ORM object.
        reflection: The Reflection ORM object.

    Returns:
        The AIEvaluation ORM object (refreshed). The row's status
        is COMPLETED on success, FAILED on validation/provider
        failure, or PENDING if the AI call is still in progress
        (which should not happen in the synchronous flow).

    Raises:
        ValueError: If user, mission, attempt, or reflection is None.
        EvaluationServiceError: If the evaluation cannot be
            completed for any reason.
    """
    if user is None:
        raise ValueError("User must not be None.")
    if mission is None:
        raise ValueError("mission must not be None.")
    if attempt is None:
        raise ValueError("attempt must not be None.")
    if reflection is None:
        raise ValueError("reflection must not be None.")

    # Step 1: Create or fetch the PENDING row.
    try:
        row = create_pending_evaluation(
            user=user,
            mission_attempt_id=int(attempt.id),
            evaluation_type=EVAL_TYPE_REFLECTION_QUALITY,
            model_version=str(get_provider_config().model),
            prompt_version=PROMPT_VERSION_REFLECTION_QUALITY,
        )
    except EvaluationPersistenceError as exc:
        logger.warning("Failed to create pending reflection-quality evaluation.")
        raise EvaluationServiceError(
            "AI evaluation failed: persistence error."
        ) from exc

    # Step 2: Idempotency check.
    if row.status != "PENDING":
        return row

    # Step 3: Build the prompt.
    try:
        messages = build_reflection_quality_prompt(mission, attempt, reflection)
    except ValueError as exc:
        logger.warning("Failed to build reflection-quality prompt.")
        return _persist_failed(
            user=user,
            evaluation_id=int(row.id),
            raw_ai_output={"error": "prompt_build_failed"},
            error_message=_safe_error_message(exc),
        )

    # Step 4: Call the AI provider.
    try:
        result = _call_provider(messages, feature="mission_evaluation_reflection", user_id=user.id)
    except EvaluationServiceError as exc:
        return _persist_failed(
            user=user,
            evaluation_id=int(row.id),
            raw_ai_output={"error": "provider_call_failed"},
            error_message=_safe_error_message(exc),
        )

    # Step 5: Parse and validate the AI output.
    raw_content = result.content if isinstance(result.content, str) else str(result.content)
    try:
        parsed = _parse_ai_output(raw_content)
    except EvaluationServiceError as exc:
        return _persist_failed(
            user=user,
            evaluation_id=int(row.id),
            raw_ai_output={"raw": raw_content},
            error_message=_safe_error_message(exc),
        )

    try:
        validated = _validate_reflection_output(parsed)
    except EvaluationServiceError as exc:
        return _persist_failed(
            user=user,
            evaluation_id=int(row.id),
            raw_ai_output=parsed,
            error_message=_safe_error_message(exc),
        )

    # Step 6: Persist COMPLETED.
    validated_dict = validated.model_dump()
    return _persist_completed(
        user=user,
        evaluation_id=int(row.id),
        raw_ai_output=parsed,
        validated=validated_dict,
        score=int(validated.score),
    )


# ---------------------------------------------------------------------------
# Public API: Read helpers (re-exported for convenience)
# ---------------------------------------------------------------------------


def get_evaluation_for_user(
    user: User,
    mission_attempt_id: int,
    evaluation_type: str,
) -> Optional[AIEvaluation]:
    """
    Return a specific AIEvaluation row ONLY if it belongs to the user.

    Thin wrapper around `persistence.get_evaluation_by_type`. This
    exists so the integration layer can import a single service
    module.

    The caller MUST pass the authenticated User. Ownership is
    derived from the User object — never from any client-supplied
    identifier.

    Args:
        user: The authenticated User.
        mission_attempt_id: The internal DB id of the MissionAttempt.
        evaluation_type: One of EVALUATION_TYPES.

    Returns:
        The AIEvaluation ORM object if it belongs to the user,
        else None.

    Raises:
        ValueError: If user is None, mission_attempt_id is not an
            int, or evaluation_type is unknown.
        EvaluationPersistenceError: If the database read fails.
    """
    return get_evaluation_by_type(user, mission_attempt_id, evaluation_type)


__all__ = [
    "EvaluationServiceError",
    "evaluate_attempt_quality",
    "evaluate_reflection_quality",
    "get_evaluation_for_user",
]
