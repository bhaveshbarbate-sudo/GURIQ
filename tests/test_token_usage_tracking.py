"""
Token Usage Tracking Tests
==========================
Tests for the LLM token usage instrumentation added to GURIQ.

Verifies:
  1. LLM requests record token usage when usage metadata is returned.
  2. input/output/total tokens are recorded correctly.
  3. feature name is recorded.
  4. provider/model are recorded.
  5. Failed requests don't create misleading successful usage records.
  6. Existing AI behavior remains unchanged.
  7. Requests where the provider does NOT return usage metadata are handled safely.

Uses the mock provider (set in conftest) and an in-memory SQLite database.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import patch

# Set test environment BEFORE imports
os.environ["DEBUG"] = os.environ.get("DEBUG", "true")
if "AI_PROVIDER" not in os.environ:
    os.environ["AI_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_ENABLED"] = os.environ.get("RATE_LIMIT_ENABLED", "false")

backend_path = str(Path(__file__).parent.parent / "backend")
if backend_path not in sys.path:
    sys.path.insert(0, backend_path)

import pytest
from sqlalchemy import text

from app.modules.ai import providers
from app.modules.ai.models import TokenUsage


# ---------------------------------------------------------------------------
# Helpers — dict-shaped LiteLLM response fakes
# ---------------------------------------------------------------------------


def _make_response(content: str = "ok",
                   prompt_tokens: int = 10,
                   completion_tokens: int = 5,
                   total_tokens: int = 15,
                   include_usage: bool = True):
    """Build a dict-shaped LiteLLM response (matches what _litellm_complete reads)."""
    resp = {
        "choices": [{"message": {"content": content}}],
    }
    if include_usage:
        resp["usage"] = {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
        }
    return resp


def _fake_litellm_module(response):
    """Build a fake 'litellm' module whose completion() returns the given response."""
    mod = type("FakeLiteLLM", (), {})
    mod.completion = lambda **kwargs: response
    return mod


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _clean_token_usage(db_session):
    """Make sure no token_usage rows leak between tests."""
    db_session.execute(text("DELETE FROM token_usage"))
    db_session.commit()
    yield
    db_session.execute(text("DELETE FROM token_usage"))
    db_session.commit()


@pytest.fixture
def make_user(db_session):
    """Factory that creates a User row and returns it."""
    from app.modules.users.models import User
    from app.core.security import hash_password

    def _make(email: str = "token-test@example.com") -> User:
        user = User(
            email=email,
            password_hash=hash_password("Password123!"),
        )
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
        return user

    return _make


# ---------------------------------------------------------------------------
# 1. LLM request records token usage when usage metadata is returned
# ---------------------------------------------------------------------------


def test_real_provider_records_token_usage_when_usage_returned(
    db_session, make_user, monkeypatch
):
    """
    When a real LiteLLM call returns usage metadata, the central
    complete() function must persist a TokenUsage row.
    """
    user = make_user()
    db_session.commit()

    monkeypatch.setenv("AI_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-key-for-token-tracking")

    fake_response = _make_response(
        content="Hello from fake provider.",
        prompt_tokens=100,
        completion_tokens=50,
        total_tokens=150,
    )
    fake_litellm = _fake_litellm_module(fake_response)

    with patch.object(providers, "_has_provider_key", return_value=True), \
         patch.dict(sys.modules, {"litellm": fake_litellm}):
        result = providers.complete(
            [{"role": "user", "content": "hi"}],
            feature="nova_chat",
            user_id=user.id,
        )

    assert result.content == "Hello from fake provider."
    rows = db_session.query(TokenUsage).all()
    assert len(rows) == 1, f"Expected 1 TokenUsage row, got {len(rows)}"

    row = rows[0]
    assert row.user_id == user.id
    assert row.feature == "nova_chat"
    assert row.provider == "groq"
    assert row.success == 1
    assert row.request_duration_ms is not None
    assert row.request_duration_ms >= 0


# ---------------------------------------------------------------------------
# 2. input/output/total tokens are recorded correctly
# ---------------------------------------------------------------------------


def test_token_counts_are_recorded_correctly(
    db_session, make_user, monkeypatch
):
    """
    input_tokens, output_tokens, and total_tokens must be persisted
    exactly as the provider returned them.
    """
    user = make_user()
    db_session.commit()

    monkeypatch.setenv("AI_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    fake_response = _make_response(prompt_tokens=1234, completion_tokens=567, total_tokens=1801)
    fake_litellm = _fake_litellm_module(fake_response)

    with patch.object(providers, "_has_provider_key", return_value=True), \
         patch.dict(sys.modules, {"litellm": fake_litellm}):
        providers.complete(
            [{"role": "user", "content": "hi"}],
            feature="nova_chat",
            user_id=user.id,
        )

    row = db_session.query(TokenUsage).one()
    assert row.input_tokens == 1234
    assert row.output_tokens == 567
    assert row.total_tokens == 1801


# ---------------------------------------------------------------------------
# 3. feature name is recorded
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "feature_label",
    [
        "nova_chat",
        "nova_chat_onboarding",
        "roadmap_generation",
        "roadmap_modification",
        "mission_generation",
        "mission_evaluation_attempt",
        "mission_evaluation_reflection",
        "provider_verify",
    ],
)
def test_feature_name_is_recorded(
    db_session, make_user, monkeypatch, feature_label
):
    """Each LLM call must persist its feature label verbatim."""
    user = make_user()
    db_session.commit()

    monkeypatch.setenv("AI_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    fake_response = _make_response(prompt_tokens=10, completion_tokens=10, total_tokens=20)
    fake_litellm = _fake_litellm_module(fake_response)

    with patch.object(providers, "_has_provider_key", return_value=True), \
         patch.dict(sys.modules, {"litellm": fake_litellm}):
        providers.complete(
            [{"role": "user", "content": "hi"}],
            feature=feature_label,
            user_id=user.id,
        )

    row = db_session.query(TokenUsage).one()
    assert row.feature == feature_label


# ---------------------------------------------------------------------------
# 4. provider/model are recorded
# ---------------------------------------------------------------------------


def test_provider_and_model_are_recorded(
    db_session, make_user, monkeypatch
):
    """Provider and model identifiers must be persisted on every row."""
    user = make_user()
    db_session.commit()

    monkeypatch.setenv("AI_PROVIDER", "groq")
    monkeypatch.setenv("AI_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    fake_response = _make_response(prompt_tokens=1, completion_tokens=1, total_tokens=2)
    fake_litellm = _fake_litellm_module(fake_response)

    with patch.object(providers, "_has_provider_key", return_value=True), \
         patch.dict(sys.modules, {"litellm": fake_litellm}):
        providers.complete(
            [{"role": "user", "content": "hi"}],
            feature="nova_chat",
            user_id=user.id,
        )

    row = db_session.query(TokenUsage).one()
    assert row.provider == "groq"
    # Model is stored as configured (the LiteLLM prefix normalization
    # is an internal detail; we persist what the user configured).
    assert row.model == "openai/gpt-oss-120b"


# ---------------------------------------------------------------------------
# 5. Failed requests don't create misleading successful records
# ---------------------------------------------------------------------------


def test_failed_provider_call_creates_failure_record_not_success(
    db_session, make_user, monkeypatch
):
    """
    When the LLM provider raises, complete() must persist exactly
    one row with success=0 and no usage metadata. There must NOT
    be a row with success=1 for the same call.
    """
    user = make_user()
    db_session.commit()

    monkeypatch.setenv("AI_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    fake_litellm = type("FakeLiteLLM", (), {})
    fake_litellm.completion = lambda **kwargs: (_ for _ in ()).throw(
        RuntimeError("simulated upstream 500")
    )

    with patch.object(providers, "_has_provider_key", return_value=True), \
         patch.dict(sys.modules, {"litellm": fake_litellm}):
        with pytest.raises(providers.ProviderError):
            providers.complete(
                [{"role": "user", "content": "hi"}],
                feature="nova_chat",
                user_id=user.id,
            )

    rows = db_session.query(TokenUsage).all()
    assert len(rows) == 1, f"Expected exactly 1 row on failure, got {len(rows)}"
    row = rows[0]
    assert row.success == 0, f"Failed call must have success=0, got {row.success}"
    assert row.input_tokens is None
    assert row.output_tokens is None
    assert row.total_tokens is None
    assert row.feature == "nova_chat"
    assert row.provider == "groq"


def test_failed_provider_call_does_not_swallow_exception(
    db_session, make_user, monkeypatch
):
    """
    Even though we record the failure, the exception must still
    propagate to the caller (so service-layer error handling works).
    """
    user = make_user()
    db_session.commit()

    monkeypatch.setenv("AI_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    fake_litellm = type("FakeLiteLLM", (), {})
    fake_litellm.completion = lambda **kwargs: (_ for _ in ()).throw(
        RuntimeError("invalid api key")
    )

    with patch.object(providers, "_has_provider_key", return_value=True), \
         patch.dict(sys.modules, {"litellm": fake_litellm}):
        # Must raise a ProviderAuthError (the classifier maps "invalid api key"
        # to ProviderAuthError), proving that exceptions still propagate
        # through our instrumentation.
        with pytest.raises(providers.ProviderAuthError):
            providers.complete(
                [{"role": "user", "content": "hi"}],
                feature="nova_chat",
                user_id=user.id,
            )

    # And the failure was recorded correctly.
    row = db_session.query(TokenUsage).one()
    assert row.success == 0


# ---------------------------------------------------------------------------
# 6. Existing AI behavior remains unchanged (mock mode)
# ---------------------------------------------------------------------------


def test_mock_provider_records_usage_with_null_tokens(
    db_session, make_user, monkeypatch
):
    """
    The mock provider never returns usage data. The instrumentation
    must still record a row (duration + provider/model), but token
    fields should be NULL — not estimated from characters.
    """
    user = make_user()
    db_session.commit()

    monkeypatch.setenv("AI_PROVIDER", "mock")

    result = providers.complete(
        [{"role": "user", "content": "hi"}],
        feature="nova_chat",
        user_id=user.id,
    )
    assert result.content  # mock returns content

    row = db_session.query(TokenUsage).one()
    assert row.user_id == user.id
    assert row.feature == "nova_chat"
    assert row.provider == "mock"
    assert row.success == 1
    # Token fields are null when the provider doesn't return usage —
    # we never estimate from character counts.
    assert row.input_tokens is None
    assert row.output_tokens is None
    assert row.total_tokens is None


def test_existing_callers_unchanged_signature(
    db_session, make_user, monkeypatch
):
    """
    Calling complete() without feature/user_id must still work exactly
    as before — the new kwargs are optional.
    """
    monkeypatch.setenv("AI_PROVIDER", "mock")

    # Old calling convention: just messages.
    result = providers.complete([{"role": "user", "content": "hi"}])
    assert result.content

    # Verify a row was still recorded with feature="system" sentinel
    # and user_id=NULL (P0.5). The old code wrote sentinel 0, which
    # violated the FK to users.id. Correct design: system calls store NULL.
    row = db_session.query(TokenUsage).one()
    assert row.feature == "system"
    assert row.user_id is None, (
        "system-level calls must record user_id=NULL, not sentinel 0 "
        "(0 violates FK to users.id)"
    )
    assert row.success == 1


# ---------------------------------------------------------------------------
# 7. Provider returns NO usage metadata -> safe, no crash
# ---------------------------------------------------------------------------


def test_provider_without_usage_metadata_handled_safely(
    db_session, make_user, monkeypatch
):
    """
    If the provider response has no usage metadata at all, the request
    must still succeed and a TokenUsage row must be recorded with
    null token counts (not an error).
    """
    user = make_user()
    db_session.commit()

    monkeypatch.setenv("AI_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    # Response has NO usage key at all.
    fake_response = _make_response(content="ok", include_usage=False)
    fake_litellm = _fake_litellm_module(fake_response)

    with patch.object(providers, "_has_provider_key", return_value=True), \
         patch.dict(sys.modules, {"litellm": fake_litellm}):
        result = providers.complete(
            [{"role": "user", "content": "hi"}],
            feature="nova_chat",
            user_id=user.id,
        )

    assert result.content == "ok"
    row = db_session.query(TokenUsage).one()
    assert row.success == 1
    # Tokens are null when no usage metadata was returned.
    assert row.input_tokens is None
    assert row.output_tokens is None
    assert row.total_tokens is None
    # Provider/model and duration are still captured.
    assert row.provider == "groq"
    assert row.request_duration_ms is not None


# ---------------------------------------------------------------------------
# 8. Duration is recorded
# ---------------------------------------------------------------------------


def test_request_duration_is_recorded(
    db_session, make_user, monkeypatch
):
    """Request duration must be a non-negative integer in ms."""
    user = make_user()
    db_session.commit()

    monkeypatch.setenv("AI_PROVIDER", "mock")

    providers.complete(
        [{"role": "user", "content": "hi"}],
        feature="nova_chat",
        user_id=user.id,
    )

    row = db_session.query(TokenUsage).one()
    assert isinstance(row.request_duration_ms, int)
    assert row.request_duration_ms >= 0


# ---------------------------------------------------------------------------
# 9. _extract_usage helper handles malformed inputs
# ---------------------------------------------------------------------------


def test_extract_usage_handles_missing_keys():
    """_extract_usage must never raise, regardless of input shape."""
    from app.modules.ai.providers import _extract_usage

    # No usage at all.
    assert _extract_usage({}) is None
    assert _extract_usage(object()) is None

    # Partial usage.
    partial = {"usage": {"prompt_tokens": 10}}
    result = _extract_usage(partial)
    assert result == {"input_tokens": 10, "output_tokens": None, "total_tokens": None}

    # Garbage values should be coerced to None rather than crashing.
    garbage = {"usage": {"prompt_tokens": "not-an-int", "completion_tokens": None, "total_tokens": 5}}
    result = _extract_usage(garbage)
    assert result["input_tokens"] is None
    assert result["output_tokens"] is None
    assert result["total_tokens"] == 5


# ---------------------------------------------------------------------------
# 10. Verify endpoint also records token usage
# ---------------------------------------------------------------------------


def test_verify_real_provider_records_usage(
    db_session, make_user, monkeypatch
):
    """The AI provider connectivity probe must also be tracked."""
    user = make_user()
    db_session.commit()

    monkeypatch.setenv("AI_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    fake_response = _make_response(content="OK", prompt_tokens=5, completion_tokens=1, total_tokens=6)
    fake_litellm = _fake_litellm_module(fake_response)

    with patch.object(providers, "_has_provider_key", return_value=True), \
         patch.dict(sys.modules, {"litellm": fake_litellm}):
        providers.verify_real_provider(user_id=user.id)

    row = db_session.query(TokenUsage).one()
    assert row.feature == "provider_verify"
    assert row.user_id == user.id
    assert row.success == 1


# ---------------------------------------------------------------------------
# 11. Per-call feature isolation — multiple features stack correctly
# ---------------------------------------------------------------------------


def test_multiple_calls_create_separate_rows_with_correct_features(
    db_session, make_user, monkeypatch
):
    """
    Multiple complete() calls in sequence must each produce their own
    row with the correct feature label (no overwrites).
    """
    user = make_user()
    db_session.commit()

    monkeypatch.setenv("AI_PROVIDER", "mock")

    providers.complete([{"role": "user", "content": "hi"}], feature="nova_chat", user_id=user.id)
    providers.complete([{"role": "user", "content": "hi"}], feature="roadmap_generation", user_id=user.id)
    providers.complete([{"role": "user", "content": "hi"}], feature="mission_generation", user_id=user.id)

    rows = db_session.query(TokenUsage).order_by(TokenUsage.id).all()
    assert len(rows) == 3
    assert [r.feature for r in rows] == ["nova_chat", "roadmap_generation", "mission_generation"]
