"""
Phase 3.5 Integration Tests
============================
Real FreeLLMAPI integration tests for:
1. Token usage persistence (including system-level calls with no user)
2. Automatic fallback behavior
3. Nova flow verification

Tests use the real FreeLLMAPI provider when FREELLM_API_KEY is configured.
"""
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

    def _make(email: str = "integration-test@example.com") -> User:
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
# 1. Real FreeLLMAPI token persistence
# ---------------------------------------------------------------------------

@pytest.mark.skipif(
    not os.getenv("FREELLM_API_KEY"),
    reason="FREELLM_API_KEY not configured"
)
def test_real_freellmapi_token_persistence(db_session, make_user):
    """
    Make a real request to FreeLLMAPI and verify token usage is persisted.
    """
    user = make_user()
    db_session.commit()

    # Configure for real FreeLLMAPI
    from app.modules.ai.providers import ProviderConfig, _freellmapi_direct_complete
    cfg = ProviderConfig(
        provider="freellmapi",
        model=os.getenv("AI_MODEL_NOVA_CONVERSATION", "command-a-reasoning"),
        temperature=0.3,
        max_tokens=50,
        timeout_seconds=30,
    )

    messages = [{"role": "user", "content": "Say: OK"}]
    result = _freellmapi_direct_complete(messages, cfg)

    assert result.content is not None
    assert result.provider == "freellmapi"

    # Track token usage
    providers._track_token_usage(
        user_id=user.id,
        feature="integration_test",
        provider=result.provider,
        model=result.model,
        usage=getattr(result, "_usage", None),
        duration_ms=100,
        success=True,
    )

    # Verify persisted
    row = db_session.query(TokenUsage).one()
    assert row.user_id == user.id
    assert row.feature == "integration_test"
    assert row.provider == "freellmapi"
    assert row.model == cfg.model
    assert row.success == 1


@pytest.mark.skipif(
    not os.getenv("FREELLM_API_KEY"),
    reason="FREELLM_API_KEY not configured"
)
def test_system_level_token_persistence(db_session):
    """
    Test that system-level calls (no user) persist correctly with user_id=0 sentinel.
    The _track_token_usage function uses 0 as a sentinel for system calls.
    """
    # Configure for real FreeLLMAPI
    from app.modules.ai.providers import ProviderConfig, _freellmapi_direct_complete
    cfg = ProviderConfig(
        provider="freellmapi",
        model=os.getenv("AI_MODEL_FALLBACK", "gpt-oss-20b"),
        temperature=0.3,
        max_tokens=50,
        timeout_seconds=30,
    )

    messages = [{"role": "user", "content": "Say: OK"}]
    result = _freellmapi_direct_complete(messages, cfg)

    assert result.content is not None

    # Track token usage WITHOUT user_id (system-level)
    providers._track_token_usage(
        user_id=None,
        feature="system_probe",
        provider=result.provider,
        model=result.model,
        usage=getattr(result, "_usage", None),
        duration_ms=100,
        success=True,
    )

    # Verify persisted with user_id=NULL for system calls (P0.5).
    # The old code wrote sentinel 0, which violated the FK to users.id.
    # The correct design: system-level calls store NULL.
    row = db_session.query(TokenUsage).one()
    assert row.user_id is None, (
        "system-level token usage must record user_id=NULL, "
        "not sentinel 0 (0 violates FK to users.id)"
    )
    assert row.feature == "system_probe"
    assert row.provider == "freellmapi"
    assert row.success == 1


# ---------------------------------------------------------------------------
# 2. Fallback behavior tests
# ---------------------------------------------------------------------------

def test_fallback_on_timeout(monkeypatch, db_session, make_user):
    """Primary timeout triggers fallback to configured model."""
    user = make_user()
    db_session.commit()

    monkeypatch.setenv("AI_PROVIDER", "freellmapi")
    monkeypatch.setenv("AI_MODEL_FALLBACK", "fallback-model")
    monkeypatch.setenv("FREELLM_API_KEY", "test-key-for-fallback")

    # Simulate timeout on primary, success on fallback
    call_count = [0]
    def mock_complete(*args, **kwargs):
        call_count[0] += 1
        if call_count[0] == 1:
            from app.modules.ai.providers import ProviderTimeoutError
            raise ProviderTimeoutError("timeout")
        from dataclasses import dataclass
        @dataclass
        class FakeResult:
            content: str = "fallback response"
            provider: str = "freellmapi"
            model: str = "fallback-model"
            _usage = None
        return FakeResult()

    with patch('app.modules.ai.providers._litellm_complete', side_effect=mock_complete):
        result = providers.complete(
            [{"role": "user", "content": "test"}],
            feature="test",
            user_id=user.id,
        )

    assert result.content == "fallback response"
    assert result.model == "fallback-model"


def test_no_fallback_on_auth_error(monkeypatch, db_session, make_user):
    """Auth errors should NOT trigger fallback."""
    user = make_user()
    db_session.commit()

    monkeypatch.setenv("AI_PROVIDER", "freellmapi")
    monkeypatch.setenv("FREELLM_API_KEY", "test-key")

    def mock_complete(*args, **kwargs):
        from app.modules.ai.providers import ProviderAuthError
        raise ProviderAuthError("invalid key")

    with patch('app.modules.ai.providers._litellm_complete', side_effect=mock_complete):
        with pytest.raises(providers.ProviderAuthError):
            providers.complete(
                [{"role": "user", "content": "test"}],
                feature="test",
                user_id=user.id,
            )


def test_no_fallback_on_invalid_request(monkeypatch, db_session, make_user):
    """Invalid request errors should NOT trigger fallback."""
    user = make_user()
    db_session.commit()

    monkeypatch.setenv("AI_PROVIDER", "freellmapi")
    monkeypatch.setenv("FREELLM_API_KEY", "test-key")

    def mock_complete(*args, **kwargs):
        from app.modules.ai.providers import ProviderConfigError
        raise ProviderConfigError("invalid model")

    with patch('app.modules.ai.providers._litellm_complete', side_effect=mock_complete):
        with pytest.raises(providers.ProviderConfigError):
            providers.complete(
                [{"role": "user", "content": "test"}],
                feature="test",
                user_id=user.id,
            )


# ---------------------------------------------------------------------------
# 3. Nova flow verification
# ---------------------------------------------------------------------------

@pytest.mark.skipif(
    not os.getenv("FREELLM_API_KEY"),
    reason="FREELLM_API_KEY not configured"
)
def test_nova_flow_integration(db_session, make_user):
    """
    Verify complete Nova flow with real FreeLLMAPI and token tracking.
    """
    user = make_user()
    db_session.commit()

    # Set provider to freellmapi for this test
    os.environ["AI_PROVIDER"] = "freellmapi"

    # Call complete with nova_conversation task type
    result = providers.complete(
        [{"role": "user", "content": "Hello, how are you?"}],
        feature="nova_chat",
        task_type="nova_conversation",
        user_id=user.id,
    )

    assert result is not None
    assert result.content  # Should have some content

    # Verify token usage was recorded
    row = db_session.query(TokenUsage).filter_by(user_id=user.id).first()
    assert row is not None
    assert row.provider == "freellmapi"
    assert row.success == 1


# ---------------------------------------------------------------------------
# 4. Error classification tests
# ---------------------------------------------------------------------------

def test_error_classification_timeout():
    """Verify timeout error is classified correctly."""
    from app.modules.ai.providers import _classify_litellm_error, ProviderTimeoutError
    exc = Exception("timeout")
    result = _classify_litellm_error(exc)
    assert isinstance(result, ProviderTimeoutError)


def test_error_classification_rate_limit():
    """Verify rate limit error is classified correctly."""
    from app.modules.ai.providers import _classify_litellm_error, ProviderRateLimitError
    exc = Exception("429 rate limit exceeded")
    result = _classify_litellm_error(exc)
    assert isinstance(result, ProviderRateLimitError)


def test_error_classification_unavailable():
    """Verify 5xx error is classified as unavailable."""
    from app.modules.ai.providers import _classify_litellm_error, ProviderUnavailableError
    exc = Exception("503 service unavailable")
    result = _classify_litellm_error(exc)
    assert isinstance(result, ProviderUnavailableError)


def test_error_classification_auth():
    """Verify auth error is classified correctly."""
    from app.modules.ai.providers import _classify_litellm_error, ProviderAuthError
    exc = Exception("invalid api key")
    result = _classify_litellm_error(exc)
    assert isinstance(result, ProviderAuthError)
