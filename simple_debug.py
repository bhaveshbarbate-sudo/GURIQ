"""
Simple debug to test the auth flow
"""
import os
import sys
import tempfile
from pathlib import Path

# Set test environment
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["DATABASE_URL"] = "sqlite:///./simple_test.db"
os.environ["RATE_LIMIT_ENABLED"] = "false"

# Add backend to path
backend_path = str(Path(__file__).parent / "backend")
if backend_path not in sys.path:
    sys.path.insert(0, backend_path)

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.database.base import Base
from app.main import app
from app.core.security import hash_password
from app.modules.users.models import User
from app.modules.auth.models import RefreshToken
from app.modules.auth.service import hash_refresh_token, generate_refresh_token
from app.core.dependencies import get_db
from fastapi.testclient = TestClient

def test_simple_auth_flow():
    # Create database
    engine = create_engine(
        "sqlite:///./simple_test.db",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    # Override dependencies
    import app.modules.auth.service as auth_service
    import app.core.dependencies as deps

    auth_service.SessionLocal = TestingSessionLocal
    deps.SessionLocal = TestingSessionLocal

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db

    # Test
    client = TestClient(app)

    # Create user
    session = TestingSessionLocal()
    try:
        user = User(
            email="test@example.com",
            payment_hash=hash_password("password123"),
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        print(f"Created user with ID: {user.id}")
    finally:
        session.close()

    # Login
    login_resp = client.post("/api/v1/auth/login", json={
        "email": "test@example.com",
        "password": "password123",
    })
    print(f"Login status: {login_resp.status_code}")
    if login_resp.status_code == 200:
        print("Login successful")
        refresh_cookie = login_resp.cookies.get("refresh_token")
        print(f"Refresh cookie: {refresh_cookie}")

        # Refresh
        refresh_resp = client.post("/api/v1/auth/refresh")
        print(f"Refresh status: {refresh_resp.status_code}")
        if refresh_resp.status_code == 200:
            print("Refresh successful")
        else:
            print(f"Refresh failed: {refresh_resp.text}")
            # Check database
            session = TestingSessionLocal()
            try:
                if refresh_cookie:
                    token_hash = hash_refresh_token(refresh_cookie)
                    rt = session.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()
                    if rt:
                        print(f"Found token in DB: id={rt.id}, hash={rt.token_hash[:10]}, revoked_at={rt.revoked_at}")
                    else:
                        print("No token found in DB")
                        all_tokens = session.query(RefreshToken).all()
                        print(f"All tokens: {[ (t.id, t.token_hash[:10] if t.token_hash else None, t.revoked_at) for t in all_tokens ]}")
                else:
                    print("No refresh cookie")
            finally:
                session.close()
    else:
        print(f"Login failed: {login_resp.text}")

    # Cleanup
    app.dependency_overrides.clear()
    engine.dispose()
    try:
        os.unlink("./simple_test.db")
    except:
        pass

if __name__ == "__main__":
    test_simple_auth_flow()