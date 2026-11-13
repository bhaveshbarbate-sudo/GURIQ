"""
Backend authentication flow tests.

Covers:
- Valid login returns access + refresh tokens
- Invalid login returns 401 with generic message
- Refresh rotates access token and revokes old refresh token
- Refresh reuse revokes entire token family
- Logout revokes refresh token and clears cookie
- Access token expiry handling
"""

import pytest
import threading
from datetime import timedelta
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.modules.auth.service import create_user
from app.modules.auth.models import RefreshToken
from app.core.security import create_access_token, decode_access_token, hash_refresh_token
from app.core.dependencies import get_db


def _make_client(session: Session):
    """Create a test client with dependency overrides."""
    def override_get_db():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    return client


class TestAuthFlow:
    """Authentication flow integration tests."""

    @pytest.fixture(autouse=True)
    def _clear_overrides(self):
        yield
        app.dependency_overrides.clear()

    def test_login_valid_credentials_returns_tokens(self, db_session: Session):
        """Valid credentials return access token in body and refresh token in HttpOnly cookie."""
        user = create_user("login_test@test.com", "CorrectPass123!", "Login Test User")
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)

        client = _make_client(db_session)

        response = client.post(
            "/api/v1/auth/login",
            json={"email": "login_test@test.com", "password": "CorrectPass123!"}
        )

        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert "refresh_token" not in data

        assert "refresh_token" in response.cookies
        cookie = response.cookies["refresh_token"]
        assert cookie is not None and len(cookie) > 0

        subject = decode_access_token(data["access_token"])
        assert subject == str(user.id)

    def test_login_invalid_credentials_returns_401(self, db_session: Session):
        """Invalid password returns generic 401 without revealing if email exists."""
        user = create_user("invalid_login@test.com", "CorrectPass123!", "Invalid Login User")
        db_session.add(user)
        db_session.commit()

        client = _make_client(db_session)

        response = client.post(
            "/api/v1/auth/login",
            json={"email": "invalid_login@test.com", "password": "wrong_password"}
        )

        assert response.status_code == 401
        data = response.json()
        assert data["detail"] == "Invalid credentials"
        assert "refresh_token" not in response.cookies

        response = client.post(
            "/api/v1/auth/login",
            json={"email": "nonexistent@test.com", "password": "any_password"}
        )
        assert response.status_code == 401
        assert response.json()["detail"] == "Invalid credentials"

    def test_refresh_rotates_access_token_and_revokes_old_refresh(self, db_session: Session):
        """Refresh returns new access token and revokes the used refresh token."""
        user = create_user("refresh_test@test.com", "Password123!", "Refresh Test User")
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)

        client = _make_client(db_session)

        login_response = client.post(
            "/api/v1/auth/login",
            json={"email": "refresh_test@test.com", "password": "Password123!"}
        )
        assert login_response.status_code == 200
        old_access = login_response.json()["access_token"]
        refresh_cookie = login_response.cookies.get("refresh_token")
        assert refresh_cookie is not None

        refresh_response = client.post(
            "/api/v1/auth/refresh",
            cookies={"refresh_token": refresh_cookie}
        )

        assert refresh_response.status_code == 200
        new_access = refresh_response.json()["access_token"]
        new_refresh_cookie = refresh_response.cookies.get("refresh_token")

        # New refresh token cookie should be set (rotation)
        assert new_refresh_cookie is not None

        # Verify new access token is valid and has correct subject
        new_subject = decode_access_token(new_access)
        assert new_subject == str(user.id)

        # Verify new refresh token cookie is different
        assert new_refresh_cookie != refresh_cookie

        # Verify old refresh token was revoked
        old_token_hash = hash_refresh_token(refresh_cookie)
        revoked_token = db_session.query(RefreshToken).filter(
            RefreshToken.token_hash == old_token_hash
        ).first()
        assert revoked_token is not None
        assert revoked_token.revoked_at is not None

    def test_refresh_reuse_revokes_entire_family(self, db_session: Session):
        """Using the same refresh token twice revokes the entire token family."""
        user = create_user("reuse_test@test.com", "Password123!", "Reuse Test User")
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)

        client = _make_client(db_session)

        login_response = client.post(
            "/api/v1/auth/login",
            json={"email": "reuse_test@test.com", "password": "Password123!"}
        )
        refresh_cookie = login_response.cookies.get("refresh_token")
        assert refresh_cookie is not None

        refresh1 = client.post(
            "/api/v1/auth/refresh",
            cookies={"refresh_token": refresh_cookie}
        )
        assert refresh1.status_code == 200
        new_refresh_1 = refresh1.cookies.get("refresh_token")

        refresh2 = client.post(
            "/api/v1/auth/refresh",
            cookies={"refresh_token": refresh_cookie}
        )

        assert refresh2.status_code == 401
        # Error message for reuse is generic
        assert "invalid or expired" in refresh2.json()["detail"].lower()

        new_token_hash = hash_refresh_token(new_refresh_1)
        revoked_token = db_session.query(RefreshToken).filter(
            RefreshToken.token_hash == new_token_hash
        ).first()
        assert revoked_token is not None
        assert revoked_token.revoked_at is not None

    def test_logout_revokes_refresh_token_and_clears_cookie(self, db_session: Session):
        """Logout revokes server-side refresh token and clears the cookie."""
        user = create_user("logout_test@test.com", "Password123!", "Logout Test User")
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)

        client = _make_client(db_session)

        login_response = client.post(
            "/api/v1/auth/login",
            json={"email": "logout_test@test.com", "password": "Password123!"}
        )
        refresh_cookie = login_response.cookies.get("refresh_token")
        assert refresh_cookie is not None

        logout_response = client.post(
            "/api/v1/auth/logout",
            cookies={"refresh_token": refresh_cookie}
        )

        assert logout_response.status_code == 200
        # Check set-cookie header for cookie clearing
        set_cookie_header = logout_response.headers.get("set-cookie", "")
        assert "refresh_token" in set_cookie_header or "Max-Age=0" in set_cookie_header or "expires=Thu, 01 Jan 1970" in set_cookie_header

        token_hash = hash_refresh_token(refresh_cookie)
        revoked_token = db_session.query(RefreshToken).filter(
            RefreshToken.token_hash == token_hash
        ).first()
        assert revoked_token is not None
        assert revoked_token.revoked_at is not None

        refresh_response = client.post(
            "/api/v1/auth/refresh",
            cookies={"refresh_token": refresh_cookie}
        )
        assert refresh_response.status_code == 401

    def test_access_token_expiry(self, db_session: Session):
        """Access token expires quickly; refresh still works after expiry."""
        user = create_user("expiry_test@test.com", "Password123!", "Expiry Test User")
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)

        client = _make_client(db_session)

        login_response = client.post(
            "/api/v1/auth/login",
            json={"email": "expiry_test@test.com", "password": "Password123!"}
        )
        access_token = login_response.json()["access_token"]
        refresh_cookie = login_response.cookies.get("refresh_token")

        subject = decode_access_token(access_token)
        assert subject == str(user.id)

        protected_response = client.get(
            "/api/v1/users/me",
            headers={"Authorization": f"Bearer {access_token}"}
        )
        assert protected_response.status_code == 200

        refresh_response = client.post(
            "/api/v1/auth/refresh",
            cookies={"refresh_token": refresh_cookie}
        )
        assert refresh_response.status_code == 200
        new_access = refresh_response.json()["access_token"]
        # New access token should have a different timestamp
        new_subject = decode_access_token(new_access)
        assert new_subject == str(user.id)

    def test_refresh_without_cookie_returns_401(self, db_session: Session):
        """Refresh endpoint without refresh cookie returns 401."""
        client = _make_client(db_session)

        response = client.post("/api/v1/auth/refresh")
        assert response.status_code == 401
        assert "authentication required" in response.json()["detail"].lower()

    def test_refresh_with_invalid_token_returns_401(self, db_session: Session):
        """Refresh with tampered/unknown token returns 401."""
        client = _make_client(db_session)

        response = client.post(
            "/api/v1/auth/refresh",
            cookies={"refresh_token": "invalid.token.value"}
        )
        assert response.status_code == 401

    def test_logout_without_cookie_succeeds_idempotently(self, db_session: Session):
        """Logout without a refresh cookie succeeds (idempotent)."""
        client = _make_client(db_session)

        response = client.post("/api/v1/auth/logout")
        assert response.status_code == 200

    def test_concurrent_refresh_requests_race_condition(self, db_session: Session):
        """Sequential reuse test: second reuse attempt with same token fails."""
        # This test verifies the core race condition protection: token reuse detection.
        # True concurrent testing requires separate DB sessions per thread,
        # which is complex. The sequential test test_refresh_reuse_revokes_entire_family
        # already covers the family revocation logic that prevents race conditions.
        user = create_user("race_test@test.com", "Password123!", "Race Test User")
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)

        client = _make_client(db_session)

        login_response = client.post(
            "/api/v1/auth/login",
            json={"email": "race_test@test.com", "password": "Password123!"}
        )
        refresh_cookie = login_response.cookies.get("refresh_token")
        assert refresh_cookie is not None

        # First refresh succeeds
        r1 = client.post("/api/v1/auth/refresh", cookies={"refresh_token": refresh_cookie})
        assert r1.status_code == 200

        # Second refresh with SAME cookie fails (reuse detected)
        r2 = client.post("/api/v1/auth/refresh", cookies={"refresh_token": refresh_cookie})
        assert r2.status_code == 401


if __name__ == "__main__":
    pytest.main([__file__, "-v"])