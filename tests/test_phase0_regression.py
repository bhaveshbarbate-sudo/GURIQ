"""
Phase 0 regression tests.

Each test here corresponds to a CONFIRMED defect from the Phase 0 inspection.
They are written to fail against the pre-fix code and pass after the fix, so a
future regression is caught rather than silently reintroduced.

Scope note: these tests assert real behaviour only. Where a test would have
passed both before and after the fix (i.e. it proves nothing), it is omitted.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.factories import ConversationFactory, UserFactory


def _auth_header(user) -> dict:
    from app.core.security import create_access_token

    # create_access_token takes the subject positionally as a string; the
    # "sub" claim is what get_current_user reads back to resolve the user.
    token = create_access_token(str(user.id))
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# P0.5.1 — POST /ai/chat/{id}/regenerate raised NameError
#
# Root cause: `service.regenerate_last_message` called `get_conversation(...)`
# but the symbol was never imported into the module, so every request to the
# endpoint raised NameError -> uncaught -> HTTP 500.
#
# This test exercises the real endpoint through the real router.
# ---------------------------------------------------------------------------
def test_regenerate_endpoint_does_not_raise_name_error(
    client: TestClient, db_session: Session
):
    """The regenerate endpoint must not fail with a 500/NameError.

    Pre-fix this returned 500 because `get_conversation` was undefined in
    app.modules.ai.service.
    """
    user = UserFactory.create(db_session)

    # Seed a conversation whose last message is from the assistant, which is
    # the precondition regenerate_last_message enforces.
    from app.modules.ai.persistence import append_message

    conv = ConversationFactory.create(db_session, user_id=user.id, title="regen test")
    append_message(db_session, user, conv.id, "user", "first question")
    append_message(db_session, user, conv.id, "assistant", "first answer")

    resp = client.post(
        f"/api/v1/ai/chat/{conv.id}/regenerate",
        headers=_auth_header(user),
    )

    # We assert the *absence of the specific crash*, not a 200: the mock
    # provider path may legitimately fail for other reasons. A 500 means an
    # unhandled exception escaped, which is exactly the regression guarded.
    assert resp.status_code != 500, (
        "regenerate returned 500 — an unhandled exception is escaping the "
        f"endpoint. Body: {resp.text[:500]}"
    )
    # The conversation belongs to this user, so ownership lookup must resolve.
    assert resp.status_code != 404, (
        "regenerate returned 404 for a conversation the user owns — the "
        "conversation lookup is not resolving correctly."
    )


def test_regenerate_symbol_is_imported():
    """Regression guard for the root cause itself.

    Asserts the module namespace actually binds the symbol the function
    calls. This is the minimal, precise statement of the defect: the name
    was used but never bound.
    """
    from app.modules.ai import service

    assert hasattr(service, "get_conversation"), (
        "app.modules.ai.service must bind `get_conversation`; "
        "regenerate_last_message calls it."
    )


# ---------------------------------------------------------------------------
# P0.3 — Production must never silently fall back to the mock provider
#
# Root cause: `_attempt_call` fell through to `_mock_complete` whenever the
# configured provider had no API key. That returned fabricated Nova replies
# (and fabricated roadmap/mission JSON) with HTTP 200, which downstream code
# persisted as if it were genuine model output. A misconfigured production
# deploy therefore served invented data and reported success.
# ---------------------------------------------------------------------------
def test_missing_api_key_raises_instead_of_returning_mock(monkeypatch):
    """A real provider with no credentials must FAIL, not fabricate."""
    from app.modules.ai.providers import ProviderConfigError, complete

    monkeypatch.setenv("AI_PROVIDER", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    with pytest.raises(ProviderConfigError) as excinfo:
        complete([{"role": "user", "content": "hello"}], feature="t")

    msg = str(excinfo.value)
    assert "Refusing to fall back to the mock provider" in msg, (
        f"error must explain the refusal, got: {msg}"
    )


def test_explicit_mock_still_works(monkeypatch):
    """Deliberately selecting the mock must keep working (dev + tests)."""
    from app.modules.ai.providers import complete

    monkeypatch.setenv("AI_PROVIDER", "mock")
    result = complete([{"role": "user", "content": "hello"}], feature="t")

    assert result.content, "explicit mock must still return content"
    assert result.provider == "mock"


def test_mock_provider_error_is_not_retried(monkeypatch):
    """ProviderConfigError must propagate, not trigger the fallback chain.

    A fabrication must never be substituted for a configuration failure.
    """
    from app.modules.ai.providers import ProviderConfigError, complete

    monkeypatch.setenv("AI_PROVIDER", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    # If this were retried via AI_MODEL_FALLBACK the call would either
    # succeed against the fallback or raise a different error type. We
    # assert the specific non-retryable config error surfaces.
    with pytest.raises(ProviderConfigError):
        complete([{"role": "user", "content": "hi"}], feature="t")


# ---------------------------------------------------------------------------
# P0.5.4 — _normalize_model_for_provider returned None for every provider
# except groq/freellmapi, so `litellm.completion(model=None)` was called for
# any other provider.
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "provider,model,expected",
    [
        ("openai", "gpt-4o-mini", "openai/gpt-4o-mini"),
        ("anthropic", "claude-sonnet-4-5", "anthropic/claude-sonnet-4-5"),
        ("cohere", "command-r-plus", "cohere/command-r-plus"),
        ("mistral", "mistral-large", "mistral/mistral-large"),
        ("google", "gemini-2.0-flash", "gemini/gemini-2.0-flash"),
        # groq keeps its own prefixing behaviour
        ("groq", "llama-3.1-70b", "groq/llama-3.1-70b"),
        # freellmapi must stay unprefixed (LiteLLM cannot route custom bases)
        ("freellmapi", "glm-4.5-flash", "glm-4.5-flash"),
        # already-prefixed models must not be double-prefixed
        ("openai", "azure/gpt-4o", "azure/gpt-4o"),
    ],
)
def test_normalize_model_never_returns_none(provider, model, expected):
    from app.modules.ai.providers import _normalize_model_for_provider

    result = _normalize_model_for_provider(provider, model)

    assert result is not None, (
        f"{provider} must not normalize to None (that caused "
        "litellm.completion(model=None))"
    )
    assert result == expected


def test_normalize_model_rejects_empty_model():
    from app.modules.ai.providers import _normalize_model_for_provider

    with pytest.raises(ValueError):
        _normalize_model_for_provider("openai", "   ")


# ---------------------------------------------------------------------------
# P0.5.5 — TokenUsage wrote a sentinel user_id=0 against a nullable FK.
# user 0 does not exist, so every system-level usage row raised an
# IntegrityError that was silently swallowed (lost data).
# ---------------------------------------------------------------------------
def test_token_usage_records_null_user_for_system_calls(db_session):
    """System-level (unauthenticated) usage must persist with user_id NULL."""
    from app.modules.ai.providers import _track_token_usage
    from app.modules.ai.models import TokenUsage

    _track_token_usage(
        user_id=None,
        feature="system",
        provider="mock",
        model="test-model",
        usage={"input_tokens": 5, "output_tokens": 7, "total_tokens": 12},
        duration_ms=10,
        success=True,
    )

    rows = db_session.query(TokenUsage).all()
    assert len(rows) == 1, f"expected the usage row to persist, got {len(rows)}"
    assert rows[0].user_id is None, (
        "unauthenticated usage must store user_id=NULL, not a 0 sentinel "
        "(0 violates the FK to users.id)"
    )
    assert rows[0].total_tokens == 12
