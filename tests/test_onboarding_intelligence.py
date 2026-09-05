import pytest
from unittest.mock import Mock, patch, MagicMock
from app.modules.onboarding.intelligence import (
    _has_text,
    is_identity_complete,
    is_goal_complete,
    is_learning_profile_complete,
    evaluate_stage_completion,
    _next_stage_name,
    evaluate_and_advance,
)
from app.modules.onboarding.models import (
    ONBOARDING_STAGE_IDENTITY,
    ONBOARDING_STAGE_GOAL,
    ONBOARDING_STAGE_LEARNING_PROFILE,
    ONBOARDING_STAGE_ORDER,
    ONBOARDING_STATUS_COMPLETED,
    ONBOARDING_STATUS_IN_PROGRESS,
    OnboardingState,
)
from app.modules.users.models import Profile, User


class TestHasText:
    """Tests for the _has_text helper function."""

    def test_has_text_with_valid_string(self):
        assert _has_text("hello") is True
        assert _has_text("  hello  ") is True

    def test_has_text_with_empty_string(self):
        assert _has_text("") is False
        assert _has_text("   ") is False

    def test_has_text_with_none(self):
        assert _has_text(None) is False

    def test_has_text_with_non_string(self):
        assert _has_text(123) is False
        assert _has_text([]) is False
        assert _has_text({}) is False


class TestIsIdentityComplete:
    """Tests for is_identity_complete function."""

    def test_identity_complete_with_name(self):
        profile = Mock(spec=Profile)
        profile.name = "John Doe"
        assert is_identity_complete(profile) is True

    def test_identity_complete_with_whitespace_name(self):
        profile = Mock(spec=Profile)
        profile.name = "  Jane  "
        assert is_identity_complete(profile) is True

    def test_identity_incomplete_with_empty_name(self):
        profile = Mock(spec=Profile)
        profile.name = ""
        assert is_identity_complete(profile) is False

    def test_identity_incomplete_with_whitespace_only_name(self):
        profile = Mock(spec=Profile)
        profile.name = "   "
        assert is_identity_complete(profile) is False

    def test_identity_incomplete_with_none_name(self):
        profile = Mock(spec=Profile)
        profile.name = None
        assert is_identity_complete(profile) is False

    def test_identity_incomplete_with_none_profile(self):
        assert is_identity_complete(None) is False

    def test_identity_incomplete_without_name_attribute(self):
        profile = Mock(spec=Profile)
        del profile.name
        assert is_identity_complete(profile) is False


class TestIsGoalComplete:
    """Tests for is_goal_complete function."""

    def test_goal_complete_with_future_goal(self):
        profile = Mock(spec=Profile)
        profile.future_goal = "Become a developer"
        assert is_goal_complete(profile) is True

    def test_goal_complete_with_whitespace_future_goal(self):
        profile = Mock(spec=Profile)
        profile.future_goal = "  Learn Python  "
        assert is_goal_complete(profile) is True

    def test_goal_incomplete_with_empty_future_goal(self):
        profile = Mock(spec=Profile)
        profile.future_goal = ""
        assert is_goal_complete(profile) is False

    def test_goal_incomplete_with_none_future_goal(self):
        profile = Mock(spec=Profile)
        profile.future_goal = None
        assert is_goal_complete(profile) is False

    def test_goal_incomplete_with_none_profile(self):
        assert is_goal_complete(None) is False


class TestIsLearningProfileComplete:
    """Tests for is_learning_profile_complete function."""

    def test_learning_complete_with_skills(self):
        profile = Mock(spec=Profile)
        profile.skills = "Python, JavaScript"
        profile.interests = ""
        assert is_learning_profile_complete(profile) is True

    def test_learning_complete_with_interests(self):
        profile = Mock(spec=Profile)
        profile.skills = ""
        profile.interests = "AI, Machine Learning"
        assert is_learning_profile_complete(profile) is True

    def test_learning_complete_with_both(self):
        profile = Mock(spec=Profile)
        profile.skills = "Python"
        profile.interests = "AI"
        assert is_learning_profile_complete(profile) is True

    def test_learning_incomplete_with_empty_both(self):
        profile = Mock(spec=Profile)
        profile.skills = ""
        profile.interests = ""
        assert is_learning_profile_complete(profile) is False

    def test_learning_incomplete_with_none_both(self):
        profile = Mock(spec=Profile)
        profile.skills = None
        profile.interests = None
        assert is_learning_profile_complete(profile) is False

    def test_learning_incomplete_with_none_profile(self):
        assert is_learning_profile_complete(None) is False


class TestEvaluateStageCompletion:
    """Tests for evaluate_stage_completion function."""

    def test_evaluate_identity_stage(self):
        profile = Mock(spec=Profile)
        profile.name = "John"
        assert evaluate_stage_completion(profile, ONBOARDING_STAGE_IDENTITY) is True

    def test_evaluate_goal_stage(self):
        profile = Mock(spec=Profile)
        profile.future_goal = "Become a dev"
        assert evaluate_stage_completion(profile, ONBOARDING_STAGE_GOAL) is True

    def test_evaluate_learning_profile_stage(self):
        profile = Mock(spec=Profile)
        profile.skills = "Python"
        assert evaluate_stage_completion(profile, ONBOARDING_STAGE_LEARNING_PROFILE) is True

    def test_evaluate_unknown_stage(self):
        profile = Mock(spec=Profile)
        profile.name = "John"
        assert evaluate_stage_completion(profile, "unknown_stage") is False

    def test_evaluate_none_stage(self):
        profile = Mock(spec=Profile)
        profile.name = "John"
        assert evaluate_stage_completion(profile, None) is False

    def test_evaluate_empty_stage(self):
        profile = Mock(spec=Profile)
        profile.name = "John"
        assert evaluate_stage_completion(profile, "") is False

    def test_evaluate_with_incomplete_profile(self):
        profile = Mock(spec=Profile)
        profile.name = ""
        assert evaluate_stage_completion(profile, ONBOARDING_STAGE_IDENTITY) is False


class TestNextStageName:
    """Tests for _next_stage_name function."""

    def test_next_stage_from_identity(self):
        assert _next_stage_name(ONBOARDING_STAGE_IDENTITY) == ONBOARDING_STAGE_GOAL

    def test_next_stage_from_goal(self):
        assert _next_stage_name(ONBOARDING_STAGE_GOAL) == ONBOARDING_STAGE_LEARNING_PROFILE

    def test_next_stage_from_learning_profile(self):
        assert _next_stage_name(ONBOARDING_STAGE_LEARNING_PROFILE) is None

    def test_next_stage_from_none(self):
        assert _next_stage_name(None) == ONBOARDING_STAGE_ORDER[0]

    def test_next_stage_from_unknown(self):
        assert _next_stage_name("unknown") == ONBOARDING_STAGE_ORDER[0]


class TestEvaluateAndAdvance:
    """Tests for evaluate_and_advance function."""

    def test_evaluate_and_advance_with_none_user(self):
        result = evaluate_and_advance(None)
        assert result is None

    def test_evaluate_and_advance_with_none_state(self):
        user = Mock(spec=User)
        user.id = 1
        with patch('app.modules.onboarding.intelligence._load_state', return_value=None):
            result = evaluate_and_advance(user)
            assert result is None

    def test_evaluate_and_advance_already_completed(self):
        user = Mock(spec=User)
        user.id = 1
        state = Mock(spec=OnboardingState)
        state.status = ONBOARDING_STATUS_COMPLETED
        with patch('app.modules.onboarding.intelligence._load_state', return_value=state):
            result = evaluate_and_advance(user)
            assert result == state

    def test_evaluate_and_advance_not_in_progress(self):
        user = Mock(spec=User)
        user.id = 1
        state = Mock(spec=OnboardingState)
        state.status = "not_started"
        with patch('app.modules.onboarding.intelligence._load_state', return_value=state):
            result = evaluate_and_advance(user)
            assert result == state

    def test_evaluate_and_advance_no_current_stage(self):
        user = Mock(spec=User)
        user.id = 1
        state = Mock(spec=OnboardingState)
        state.status = ONBOARDING_STATUS_IN_PROGRESS
        state.current_stage = None
        with patch('app.modules.onboarding.intelligence._load_state', return_value=state):
            result = evaluate_and_advance(user)
            assert result == state

    def test_evaluate_and_advance_stage_incomplete(self):
        user = Mock(spec=User)
        user.id = 1
        state = Mock(spec=OnboardingState)
        state.status = ONBOARDING_STATUS_IN_PROGRESS
        state.current_stage = ONBOARDING_STAGE_IDENTITY
        profile = Mock(spec=Profile)
        profile.name = ""
        with patch('app.modules.onboarding.intelligence._load_state', return_value=state):
            with patch('app.modules.onboarding.intelligence._load_profile', return_value=profile):
                result = evaluate_and_advance(user)
                assert result == state

    def test_evaluate_and_advance_advances_to_next_stage(self):
        user = Mock(spec=User)
        user.id = 1
        state = Mock(spec=OnboardingState)
        state.status = ONBOARDING_STATUS_IN_PROGRESS
        state.current_stage = ONBOARDING_STAGE_IDENTITY
        profile = Mock(spec=Profile)
        profile.name = "John"
        new_state = Mock(spec=OnboardingState)
        with patch('app.modules.onboarding.intelligence._load_state', return_value=state):
            with patch('app.modules.onboarding.intelligence._load_profile', return_value=profile):
                with patch('app.modules.onboarding.intelligence.advance_onboarding', return_value=new_state):
                    result = evaluate_and_advance(user)
                    assert result == new_state

    def test_evaluate_and_advance_completes_onboarding(self):
        user = Mock(spec=User)
        user.id = 1
        state = Mock(spec=OnboardingState)
        state.status = ONBOARDING_STATUS_IN_PROGRESS
        state.current_stage = ONBOARDING_STAGE_LEARNING_PROFILE
        profile = Mock(spec=Profile)
        profile.skills = "Python"
        new_state = Mock(spec=OnboardingState)
        with patch('app.modules.onboarding.intelligence._load_state', return_value=state):
            with patch('app.modules.onboarding.intelligence._load_profile', return_value=profile):
                with patch('app.modules.onboarding.intelligence.complete_onboarding', return_value=new_state):
                    result = evaluate_and_advance(user)
                    assert result == new_state

    def test_evaluate_and_advance_handles_exception_in_advance(self):
        user = Mock(spec=User)
        user.id = 1
        state = Mock(spec=OnboardingState)
        state.status = ONBOARDING_STATUS_IN_PROGRESS
        state.current_stage = ONBOARDING_STAGE_IDENTITY
        profile = Mock(spec=Profile)
        profile.name = "John"
        with patch('app.modules.onboarding.intelligence._load_state', return_value=state):
            with patch('app.modules.onboarding.intelligence._load_profile', return_value=profile):
                with patch('app.modules.onboarding.intelligence.advance_onboarding', side_effect=Exception("DB error")):
                    result = evaluate_and_advance(user)
                    assert result == state  # Returns original state on error

    def test_evaluate_and_advance_handles_exception_in_complete(self):
        user = Mock(spec=User)
        user.id = 1
        state = Mock(spec=OnboardingState)
        state.status = ONBOARDING_STATUS_IN_PROGRESS
        state.current_stage = ONBOARDING_STAGE_LEARNING_PROFILE
        profile = Mock(spec=Profile)
        profile.skills = "Python"
        with patch('app.modules.onboarding.intelligence._load_state', return_value=state):
            with patch('app.modules.onboarding.intelligence._load_profile', return_value=profile):
                with patch('app.modules.onboarding.intelligence.complete_onboarding', side_effect=Exception("DB error")):
                    result = evaluate_and_advance(user)
                    assert result == state  # Returns original state on error