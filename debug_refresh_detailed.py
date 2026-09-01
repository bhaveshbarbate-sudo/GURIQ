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

from fastapi.testclient import TestClient
from app.main import app
from app.config import Settings
import uuid

# Let's patch the refresh endpoint to add some debug prints
from app.modules.auth import router as auth_router
original_refresh = auth_router.refresh

def debug_refresh(response, request):
    print(f"=== DEBUG REFRESH ENDPOINT ===")
    print(f"Request cookies: {request.cookies}")
    from app.modules.auth.router import _get_refresh_token_from_request, REFRESH_COOKIE_NAME
    raw_token = _get_refresh_token_from_request(request)
    print(f"Extracted raw_token: {raw_token}")
    print(f"Cookie name '{REFRESH_COOKIE_NAME}' in cookies: {REFRESH_COOKIE_NAME in request.cookies}")
    if REFRESH_COOKIE_NAME in request.cookies:
        print(f"Cookie value: {request.cookies.get(REFRESH_COOKIE_NAME)}")
    print(f"================================")
    return original_refresh(response, request)

# Monkey patch for debugging
auth_router.refresh = debug_refresh

client = TestClient(app)

print("=== SIGNUP ===")
signup_resp = client.post(
    '/api/v1/auth/signup',
    json={'email': f'test_{uuid.uuid4().hex[:8]}@test.com',
          'password': 'password123',
          'full_name': 'Test User'}
)
print(f'Signup status: {signup_resp.status_code}')
print(f'Cookies after signup: {client.cookies}')

if signup_resp.status_code != 201:
    print(f'Signup failed: {signup_resp.json()}')
    exit(1)

print('\n=== SET PROFILE ===')
profile_resp = client.put(
    '/api/v1/users/me/profile',
    json={'future_goal': 'Learn Python programming fundamentals'},
    headers={'Authorization': f'Bearer {signup_resp.json()["access_token"]}'}
)
print(f'Profile set status: {profile_resp.status_code}')

print('\n=== REFRESH TOKEN (WITH DEBUG) ===')
refresh_resp = client.post('/api/v1/auth/refresh')
print(f'Refresh status: {refresh_resp.status_code}')
print(f'Refresh response: {refresh_resp.json()}')
print(f'Cookies after refresh: {client.cookies}')