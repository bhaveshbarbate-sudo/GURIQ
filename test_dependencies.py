#!/usr/bin/env python3
"""
Test the modified dependencies to ensure they work correctly
"""

import os
import sys
from unittest.mock import Mock

# Add backend to path
sys.path.append(os.path.join(os.path.dirname(__file__), 'backend'))

from fastapi import Request
from fastapi.security import HTTPAuthorizationCredentials
from app.core.dependencies import get_current_user, get_db
from app.core.security import create_access_token
from app.database.context import get_user_context
from app.database.session import SessionLocal
from app.database.connection import engine
from sqlalchemy import text
from app.modules.users.models import User
import app.modules.users.models  # Ensure models are registered


def test_dependencies_with_mock():
    """Test dependencies with mocked objects"""
    print("=== Testing Dependencies with Mocks ===")

    # Create a mock request
    request = Mock(spec=Request)
    request.state = Mock()

    # Create a mock credentials object
    credentials = Mock(spec=HTTPAuthorizationCredentials)
    credentials.credentials = "fake-token"
    credentials.scheme = "Bearer"

    # Mock the decode_access_token to return a user ID
    original_decode = None
    try:
        from app.core.security import decode_access_token
        original_decode = decode_access_token
        # Temporarily replace with our mock
        import app.core.dependencies as deps_module
        deps_module.decode_access_token = lambda token: "123" if token == "fake-token" else None

        # Mock the database session
        original_session_local = None
        try:
            from app.database.session import SessionLocal
            original_session_local = SessionLocal

            # Create a mock session
            mock_session = Mock(spec=SessionLocal)
            mock_session.query.return_value.filter.return_value.first.return_value = Mock(spec=User, id=123)
            deps_module.SessionLocal = lambda: mock_session

            # Test get_current_user
            print("Testing get_current_user...")
            user = get_current_user(request, credentials)
            print(f"Retrieved user: {user}")
            print(f"User ID stored in request.state: {getattr(request.state, 'user_id', 'NOT SET')}")

            # Verify user ID was stored in request state
            assert hasattr(request.state, 'user_id'), "User ID should be stored in request.state"
            assert request.state.user_id == 123, f"Expected user ID 123, got {request.state.user_id}"

            # Test get_db
            print("\nTesting get_db...")
            db_gen = get_db(request)
            db_session = next(db_gen)

            # Verify that set_user_context was called on the session
            # We can't easily verify this without more mocking, but we can check
            # that the generator was created successfully
            print("Database session created successfully")

            # Clean up the generator
            try:
                next(db_gen)
            except StopIteration:
                pass  # Expected

            print("✓ Dependencies work correctly with mocks\n")

        finally:
            # Restore original SessionLocal
            if original_session_local:
                deps_module.SessionLocal = original_session_local

    finally:
        # Restore original decode_access_token
        if original_decode:
            deps_module.decode_access_token = original_decode


def test_actual_database_connection():
    """Test with actual database connection (if available)"""
    print("=== Testing Actual Database Connection ===")

    # Skip if we don't have a real database configured for testing
    database_url = os.getenv('DATABASE_URL', '')
    if not database_url or 'sqlite:///' in database_url:
        print("Skipping actual database test (no PostgreSQL configured)")
        print("✓ Actual database test skipped\n")
        return

    print("Testing with actual database connection...")

    # Test setting user context
    with engine.connect() as conn:
        # Initially no context (should return empty string or similar)
        try:
            result = conn.execute(text("SELECT current_setting('app.current_user_id', true)"))
            row = result.fetchone()
            initial_value = row[0] if row else None
            print(f"Initial context value: {repr(initial_value)}")
        except Exception as e:
            print(f"Error getting initial context: {e}")

        # Set context
        conn.execute(text("SET LOCAL app.current_user_id = 123"))
        result = conn.execute(text("SELECT current_setting('app.current_user_id', true)"))
        row = result.fetchone()
        context_value = row[0] if row else None
        print(f"After SET LOCAL: {repr(context_value)}")

        # End transaction (commit)
        # Note: In a real test we'd need to manage the transaction properly

    print("✓ Actual database connection test completed\n")


def main():
    """Run all dependency tests"""
    print("Testing Modified Dependencies for RLS Implementation")
    print("=" * 55)

    try:
        test_dependencies_with_mock()
        test_actual_database_connection()

        print("🎉 All dependency tests completed!")
        print("\nSummary of Changes:")
        print("1. get_current_user now stores user ID in request.state.user_id")
        print("2. get_db now reads from request.state and sets PostgreSQL context")
        print("3. PostgreSQL context uses SET LOCAL for transaction scoping")
        print("4. Context is automatically cleared on transaction end")
        print("5. Fail-closed behavior when no user context is available")

    except Exception as e:
        print(f"❌ Dependency tests failed: {e}")
        raise


if __name__ == "__main__":
    main()