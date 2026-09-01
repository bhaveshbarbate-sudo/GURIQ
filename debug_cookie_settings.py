#!/usr/bin/env python
import os
import sys
from pathlib import Path

# Set test environment BEFORE any app imports
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["AUTH_COOKIE_SECURE"] = "true"
os.environ["AUTH_COOKIE_SAMESITE"] = "lax"
os.environ["SECRET_KEY"] = "test-secret-key-for-testing-purposes-only"
os.environ["DATABASE_URL"] = "sqlite:///./test_isolated.db"

# Add the backend directory to the path
backend_path = Path(__file__).parent / "backend"
if str(backend_path) not in sys.path:
    sys.path.insert(0, str(backend_path))

from app.config import Settings

settings = Settings()
print("=== SETTINGS VALUES ===")
print(f"DEBUG: {settings.DEBUG}")
print(f"AI_PROVIDER: {settings.AI_PROVIDER}")
print(f"DATABASE_URL: {settings.DATABASE_URL}")
print(f"SECRET_KEY: {settings.SECRET_KEY}")
print(f"ACCESS_TOKEN_EXPIRE_MINUTES: {settings.ACCESS_TOKEN_EXPIRE_MINUTES}")
print(f"REFRESH_TOKEN_EXPIRE_DAYS: {settings.REFRESH_TOKEN_EXPIRE_DAYS}")
print(f"AUTH_COOKIE_SECURE: {settings.AUTH_COOKIE_SECURE}")
print(f"AUTH_COOKIE_SAMESITE: {settings.AUTH_COOKIE_SAMESITE}")
print(f"AUTH_COOKIE_DOMAIN: {settings.AUTH_COOKIE_DOMAIN}")
print(f"AUTH_COOKIE_PATH: {settings.AUTH_COOKIE_PATH}")

print("\n=== COOKIE SETTINGS ===")
cookie_settings = {
    "httponly": True,
    "secure": settings.AUTH_COOKIE_SECURE,
    "samesite": settings.AUTH_COOKIE_SAMESITE if settings.AUTH_COOKIE_SAMESITE in ("lax", "strict", "none") else "lax",
    "path": settings.AUTH_COOKIE_PATH,
    "domain": settings.AUTH_COOKIE_DOMAIN,
    "max_age": settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
}
for key, value in cookie_settings.items():
    print(f"{key}: {value}")

# Now let's test with TestClient
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

print("\n=== TESTING WITH TESTCLIENT ===")
# Signup
signup_resp = client.post(
    '/api/v1/auth/signup',
    json={'email': 'test@example.com', 'password': 'password123', 'full_name': 'Test User'}
)
print(f'Signup status: {signup_resp.status_code}')
print(f'Signup cookies: {client.cookies}')

# Set profile
profile_resp = client.put(
    '/api/v1/users/me/profile',
    json={'future_goal': 'Learn Python programming fundamentals'},
    headers={'Authorization': f'Bearer {signup_resp.json()["access_token"]}'}
)
print(f'Profile status: {profile_resp.status_code}')

# Refresh
refresh_resp = client.post('/api/v1/auth/refresh')
print(f'Refresh status: {refresh_resp.status_code}')
print(f'Refresh cookies: {client.cookies}')
print(f'Refresh response: {refresh_resp.json()}')