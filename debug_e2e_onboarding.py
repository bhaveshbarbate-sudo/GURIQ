#!/usr/bin/env python
import os
import sys
from pathlib import Path
import uuid

# Set test environment BEFORE any app imports
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["AUTH_COOKIE_SECURE"] = "false"
os.environ["AUTH_COOKIE_SAMESITE"] = "lax"
os.environ["SECRET_KEY"] = "test-secret-key-for-testing-purposes-only"
os.environ["DATABASE_URL"] = "sqlite:///./test_isolated.db"

# Add the backend directory to the path
backend_path = Path(__file__).parent / "backend"
if str(backend_path) not in sys.path:
    sys.path.insert(0, str(backend_path))

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

print("=== SIGNUP ===")
test_email = f"onboard_{uuid.uuid4().hex[:8]}@test.com"
signup_resp = client.post(
    "/api/v1/auth/signup",
    json={"email": test_email,
          "password": "password123",
          "full_name": "Onboard Test User"},
)
print(f'Signup status: {signup_resp.status_code}')
if signup_resp.status_code != 201:
    print(f'Signup failed: {signup_resp.json()}')
    exit(1)

signup_data = signup_resp.json()
token = signup_data["access_token"]
print(f'Got token: {token[:20]}...')

print("\n=== COMPLETE ONBOARDING ===")
response = client.post("/api/v1/onboarding/complete", headers={"Authorization": f"Bearer {token}"})
print(f'Onboarding complete status: {response.status_code}')
if response.status_code != 200:
    print(f'Onboarding complete failed: {response.json()}')
    # Let's also check the cookies to see if we're losing the session
    print(f'Cookies: {client.cookies}')
    exit(1)
else:
    print('Onboarding complete succeeded!')
    print(f'Response: {response.json()}')

print("\n=== GET ROADMAP ===")
response = client.get("/api/v1/roadmap", headers={"Authorization": f"Bearer {token}"})
print(f'Roadmap status: {response.status_code}')
if response.status_code != 200:
    print(f'Roadmap failed: {response.json()}')
    exit(1)
else:
    print('Roadmap succeeded!')
    roadmap = response.json()
    print(f'Roadmap has phases: {"phases" in roadmap}')
    if "phases" in roadmap:
        print(f'Number of phases: {len(roadmap["phases"])}')