"""
Tests for database session module.
"""

import os
from pathlib import Path

# Set test environment BEFORE any imports
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["AUTH_COOKIE_SECURE"] = "false"
os.environ["SECRET_KEY"] = "test-secret-key-for-database-session-tests"

backend_path = str(Path(__file__).parent.parent / "backend")
import sys
if backend_path not in sys.path:
    sys.path.insert(0, backend_path)


def test_get_user_scoped_session_creates_session():
    """Test that get_user_scoped_session creates a new session."""
    from unittest.mock import Mock, patch
    from app.database.session import get_user_scoped_session

    with patch('app.database.session.SessionLocal') as mock_session_local:
        mock_session = Mock()
        mock_session_local.return_value = mock_session

        with get_user_scoped_session() as session:
            assert session == mock_session
            mock_session_local.assert_called_once()


def test_get_user_scoped_session_sets_context_when_user_id_provided():
    """Test that get_user_scoped_session sets RLS context when user_id is provided."""
    from unittest.mock import Mock, patch
    from app.database.session import get_user_scoped_session

    with patch('app.database.session.SessionLocal') as mock_session_local:
        mock_session = Mock()
        mock_session_local.return_value = mock_session

        with patch('app.database.context.set_user_context') as mock_set_context:
            user_id = 42
            with get_user_scoped_session(user_id=user_id) as session:
                assert session == mock_session
                mock_session_local.assert_called_once()
                mock_set_context.assert_called_once_with(mock_session, user_id)


def test_get_user_scoped_session_does_not_set_context_when_user_id_none():
    """Test that get_user_scoped_session doesn't set RLS context when user_id is None."""
    from unittest.mock import Mock, patch
    from app.database.session import get_user_scoped_session

    with patch('app.database.session.SessionLocal') as mock_session_local:
        mock_session = Mock()
        mock_session_local.return_value = mock_session

        with patch('app.database.context.set_user_context') as mock_set_context:
            with get_user_scoped_session(user_id=None) as session:
                assert session == mock_session
                mock_session_local.assert_called_once()
                mock_set_context.assert_not_called()


def test_get_user_scoped_session_defaults_to_none_user_id():
    """Test that get_user_scoped_session defaults to None user_id when not provided."""
    from unittest.mock import Mock, patch
    from app.database.session import get_user_scoped_session

    with patch('app.database.session.SessionLocal') as mock_session_local:
        mock_session = Mock()
        mock_session_local.return_value = mock_session

        with patch('app.database.context.set_user_context') as mock_set_context:
            with get_user_scoped_session() as session:
                assert session == mock_session
                mock_session_local.assert_called_once()
                mock_set_context.assert_not_called()
