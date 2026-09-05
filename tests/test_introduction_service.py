import pytest
from unittest.mock import Mock, patch, MagicMock
from sqlalchemy.exc import SQLAlchemyError
from app.modules.introduction.service import (
    get_intro_state,
    submit_intro_data,
    IntroductionError,
    IntroductionPersistenceError
)
from app.modules.users.models import User
from app.modules.onboarding.models import OnboardingState


class TestGetIntroState:
    """Tests for get_intro_state function."""

    def test_get_intro_state_with_none_user(self):
        """Test that get_intro_state raises ValueError when user is None."""
        with pytest.raises(ValueError, match="User must not be None"):
            get_intro_state(None)

    def test_get_intro_state_when_no_onboarding_state_exists(self):
        """Test get_intro_state when no onboarding state exists for user."""
        user = Mock(spec=User)
        user.id = 1

        with patch('app.modules.introduction.service.SessionLocal') as mock_session_local:
            mock_session = Mock()
            mock_session_local.return_value = mock_session

            # Mock query to return None (no state found)
            mock_query = Mock()
            mock_session.query.return_value = mock_query
            mock_query.filter.return_value = mock_query
            mock_query.first.return_value = None

            result = get_intro_state(user)

            expected = {
                "completed": False,
                "name": None,
                "focus_area": None,
                "goal": None,
                "challenge": None,
                "daily_time": None,
            }
            assert result == expected
            mock_session.close.assert_called_once()

    def test_get_intro_state_when_onboarding_state_exists(self):
        """Test get_intro_state when onboarding state exists for user."""
        user = Mock(spec=User)
        user.id = 1

        # Mock onboarding state with intro data
        mock_state = Mock(spec=OnboardingState)
        mock_state.intro_completed = True
        mock_state.intro_data = {
            "name": "John Doe",
            "focus_area": "Backend Development",
            "goal": "Build a web app",
            "challenge": "Time management",
            "daily_time": "2 hours"
        }

        with patch('app.modules.introduction.service.SessionLocal') as mock_session_local:
            mock_session = Mock()
            mock_session_local.return_value = mock_session

            # Mock query to return the state
            mock_query = Mock()
            mock_session.query.return_value = mock_query
            mock_query.filter.return_value = mock_query
            mock_query.first.return_value = mock_state

            result = get_intro_state(user)

            expected = {
                "completed": True,
                "name": "John Doe",
                "focus_area": "Backend Development",
                "goal": "Build a web app",
                "challenge": "Time management",
                "daily_time": "2 hours",
            }
            assert result == expected
            mock_session.close.assert_called_once()

    def test_get_intro_state_when_onboarding_state_exists_but_no_intro_data(self):
        """Test get_intro_state when onboarding state exists but intro_data is None."""
        user = Mock(spec=User)
        user.id = 1

        # Mock onboarding state with no intro data
        mock_state = Mock(spec=OnboardingState)
        mock_state.intro_completed = False
        mock_state.intro_data = None

        with patch('app.modules.introduction.service.SessionLocal') as mock_session_local:
            mock_session = Mock()
            mock_session_local.return_value = mock_session

            # Mock query to return the state
            mock_query = Mock()
            mock_session.query.return_value = mock_query
            mock_query.filter.return_value = mock_query
            mock_query.first.return_value = mock_state

            result = get_intro_state(user)

            expected = {
                "completed": False,
                "name": None,
                "focus_area": None,
                "goal": None,
                "challenge": None,
                "daily_time": None,
            }
            assert result == expected
            mock_session.close.assert_called_once()

    def test_get_intro_state_handles_sqlalchemy_error(self):
        """Test that get_intro_state handles SQLAlchemy errors properly."""
        user = Mock(spec=User)
        user.id = 1

        with patch('app.modules.introduction.service.SessionLocal') as mock_session_local:
            mock_session = Mock()
            mock_session_local.return_value = mock_session

            # Mock query to raise SQLAlchemyError
            mock_query = Mock()
            mock_session.query.return_value = mock_query
            mock_query.filter.return_value = mock_query
            mock_query.first.side_effect = SQLAlchemyError("Database error")

            with pytest.raises(IntroductionPersistenceError, match="Could not load introduction state"):
                get_intro_state(user)

            mock_session.close.assert_called_once()


class TestSubmitIntroData:
    """Tests for submit_intro_data function."""

    def test_submit_intro_data_with_none_user(self):
        """Test that submit_intro_data raises ValueError when user is None."""
        with pytest.raises(ValueError, match="User must not be None"):
            submit_intro_data(None, {})

    def test_submit_intro_data_creates_new_onboarding_state(self):
        """Test submit_intro_data when no onboarding state exists (creates new)."""
        user = Mock(spec=User)
        user.id = 1
        data = {
            "name": "John Doe",
            "focus_area": "Backend",
            "goal": "Learn Python",
            "challenge": "Stay motivated",
            "daily_time": "1 hour"
        }

        with patch('app.modules.introduction.service.SessionLocal') as mock_session_local:
            mock_session = Mock()
            mock_session_local.return_value = mock_session

            # Mock query to return None (no existing state)
            mock_query = Mock()
            mock_session.query.return_value = mock_query
            mock_query.filter.return_value = mock_query
            mock_query.first.return_value = None

            submit_intro_data(user, data)

            # Verify that a new OnboardingState was created and added to session
            mock_session.add.assert_called_once()
            added_arg = mock_session.add.call_args[0][0]
            assert isinstance(added_arg, OnboardingState)
            assert added_arg.user_id == user.id
            assert added_arg.intro_completed is True
            assert added_arg.intro_data == data

            mock_session.commit.assert_called_once()
            mock_session.close.assert_called_once()

    def test_submit_intro_data_updates_existing_onboarding_state(self):
        """Test submit_intro_data when onboarding state already exists (updates existing)."""
        user = Mock(spec=User)
        user.id = 1
        data = {
            "name": "Jane Smith",
            "focus_area": "Frontend",
            "goal": "Master React",
            "challenge": "Complex state management",
            "daily_time": "3 hours"
        }

        # Mock existing onboarding state
        mock_existing_state = Mock(spec=OnboardingState)
        mock_existing_state.intro_data = {"name": "Old Name"}
        mock_existing_state.intro_completed = False

        with patch('app.modules.introduction.service.SessionLocal') as mock_session_local:
            mock_session = Mock()
            mock_session_local.return_value = mock_session

            # Mock query to return existing state
            mock_query = Mock()
            mock_session.query.return_value = mock_query
            mock_query.filter.return_value = mock_query
            mock_query.first.return_value = mock_existing_state

            submit_intro_data(user, data)

            # Verify that existing state was updated, not a new one created
            mock_session.add.assert_not_called()  # Should not add new state

            # Verify that the existing state's data was updated
            expected_data = {"name": "Old Name", "name": "Jane Smith", "focus_area": "Frontend",
                           "goal": "Master React", "challenge": "Complex state management", "daily_time": "3 hours"}
            # Note: The update logic does current_data.update(data), so existing keys are overwritten
            assert mock_existing_state.intro_data == {
                "name": "Jane Smith",  # Overwritten
                "focus_area": "Frontend",
                "goal": "Master React",
                "challenge": "Complex state management",
                "daily_time": "3 hours"
            }
            assert mock_existing_state.intro_completed is True

            mock_session.commit.assert_called_once()
            mock_session.close.assert_called_once()

    def test_submit_intro_data_handles_sqlalchemy_error(self):
        """Test that submit_intro_data handles SQLAlchemy errors properly."""
        user = Mock(spec=User)
        user.id = 1
        data = {"name": "Test"}

        with patch('app.modules.introduction.service.SessionLocal') as mock_session_local:
            mock_session = Mock()
            mock_session_local.return_value = mock_session

            # Mock query to return None (no existing state) but commit to fail
            mock_query = Mock()
            mock_session.query.return_value = mock_query
            mock_query.filter.return_value = mock_query
            mock_query.first.return_value = None

            # Make commit raise SQLAlchemyError
            mock_session.commit.side_effect = SQLAlchemyError("Database error")

            with pytest.raises(IntroductionPersistenceError, match="Could not persist introduction data"):
                submit_intro_data(user, data)

            mock_session.rollback.assert_called_once()  # Should rollback on error
            mock_session.close.assert_called_once()


class TestIntroductionExceptions:
    """Tests for introduction service exception classes."""

    def test_introduction_error_is_base_exception(self):
        """Test that IntroductionError is a base Exception."""
        exc = IntroductionError()
        assert isinstance(exc, Exception)

    def test_introduction_persistence_error_inherits_from_introduction_error(self):
        """Test that IntroductionPersistenceError inherits from IntroductionError."""
        exc = IntroductionPersistenceError()
        assert isinstance(exc, IntroductionError)
        assert isinstance(exc, Exception)