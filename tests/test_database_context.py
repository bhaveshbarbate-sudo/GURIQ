"""
Tests for database context module.
"""

import os
from pathlib import Path

# Set test environment BEFORE any imports
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["AUTH_COOKIE_SECURE"] = "false"
os.environ["SECRET_KEY"] = "test-secret-key-for-database-context-tests"

backend_path = str(Path(__file__).parent.parent / "backend")
import sys
if backend_path not in sys.path:
    sys.path.insert(0, backend_path)


def test_set_user_context_with_user_id():
    """Test setting user context with a valid user_id."""
    from app.database.context import set_user_context
    from unittest.mock import Mock

    mock_session = Mock()
    set_user_context(mock_session, user_id=123)
    assert mock_session.execute.called


def test_set_user_context_clears_context():
    """Test setting user context with None (clear)."""
    from app.database.context import set_user_context
    from unittest.mock import Mock

    mock_session = Mock()
    set_user_context(mock_session, user_id=None)
    assert mock_session.execute.called


def test_get_user_context_valid():
    """Test getting user context when it's valid."""
    from app.database.context import get_user_context
    from unittest.mock import Mock

    mock_session = Mock()
    mock_result = Mock()
    mock_result.fetchone.return_value = (42,)
    mock_session.execute.return_value = mock_result

    user_id = get_user_context(mock_session)
    assert user_id == 42


def test_get_user_context_empty():
    """Test getting user context when it returns empty."""
    from app.database.context import get_user_context
    from unittest.mock import Mock

    mock_session = Mock()
    mock_result = Mock()
    mock_result.fetchone.return_value = ("",)
    mock_session.execute.return_value = mock_result

    user_id = get_user_context(mock_session)
    assert user_id is None


def test_get_user_context_exception():
    """Test getting user context when it raises."""
    from app.database.context import get_user_context
    from unittest.mock import Mock

    mock_session = Mock()
    mock_session.execute.side_effect = Exception("DB error")

    user_id = get_user_context(mock_session)
    assert user_id is None