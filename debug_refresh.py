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
import uuid

client = TestClient(app)

print("=== SIGNUP ===")
signup_resp = client.post(
    '/api/v1/auth/signup',
    json={'email': f'test_{uuid.uuid4().hex[:8]}@test.com',
          'password': 'password123',
          'full_name': 'Test User'}
)
print(f'Signup status: {signup_resp.status_code}')
if signup_resp.status_code != 201:
    print(f'Signup failed: {signup_resp.json()}')
    exit(1)

signup_data = signup_resp.json()
access_token = signup_data['access_token']
print(f'Got access token: {access_token[:20]}...')

# Check cookies
print(f'Cookies after signup: {client.cookies}')

print('\n=== SET PROFILE ===')
profile_resp = client.put(
    '/api/v1/users/me/profile',
    json={'future_goal': 'Learn Python programming fundamentals'},
    headers={'Authorization': f'Bearer {access_token}'}
)
print(f'Profile set status: {profile_resp.status_code}')
if profile_resp.status_code != 200:
    print(f'Profile set failed: {profile_resp.json()}')
    exit(1)

print('\n=== REFRESH TOKEN ===')
refresh_resp = client.post('/api/v1/auth/refresh')
print(f'Refresh status: {refresh_resp.status_code}')
print(f'Refresh response: {refresh_resp.json()}')
print(f'Cookies after refresh: {client.cookies}')

if refresh_resp.status_code != 200:
    print('Refresh failed - checking why...')

    # Let's manually check what cookie is being sent
    refresh_token = client.cookies.get('refresh_token')
    print(f'Refresh token in cookie jar: {refresh_token}')

    # Let's also check if we can directly inspect the request
    from app.core.security import hash_refresh_token
    if refresh_token:
        hashed = hash_refresh_token(refresh_token)
        print(f'Hashed refresh token: {hashed[:20]}...')
else:
    print('Refresh succeeded!')
    new_token = refresh_resp.json()['access_token']
    print(f'New access token: {new_token[:20]}...')

    print('\n=== START ONBOARDING WITH NEW TOKEN ===')
    start_resp = client.post('/api/v1/onboarding/start', headers={'Authorization': f'Bearer {new_token}'})
    print(f'Start onboarding status: {start_resp.status_code}')
    if start_resp.status_code != 200:
        print(f'Start onboarding failed: {start_resp.json()}')
    else:
        print('Start onboarding succeeded!')