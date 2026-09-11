#!/usr/bin/env python3
import os
import sys
import json
import requests

# Set environment for FreeLLMAPI
os.environ["AI_PROVIDER"] = "freellmapi"
os.environ["AI_MODEL"] = "glm-4.5-flash"
os.environ["FREELLM_API_KEY"] = "dummy"
os.environ["FREELLM_API_BASE"] = "http://localhost:3001/v1"

print("Testing FreeLLMAPI integration...")
print("=" * 50)

# Test health endpoint
print("\n1. Testing /ai/health:")
try:
    resp = requests.get("http://127.0.0.1:8000/api/v1/ai/health", timeout=5)
    print(f"   Status: {resp.status_code}")
    data = resp.json()
    print(f"   Response: {json.dumps(data, indent=4)}")
    health_ok = resp.status_code == 200 and data.get("status") == "ok"
    print(f"   Result: {'PASS' if health_ok else 'FAIL'}")
except Exception as e:
    print(f"   Error: {e}")
    health_ok = False

# Test signup endpoint
print("\n2. Testing /auth/signup:")
try:
    resp = requests.post(
        "http://127.0.0.1:8000/api/v1/auth/signup",
        headers={"Content-Type": "application/json"},
        json={"email": "test@example.com", "password": "TestPass123!"},
        timeout=10
    )
    print(f"   Status: {resp.status_code}")
    if resp.status_code == 200:
        data = resp.json()
        print(f"   Response: {json.dumps(data, indent=2)[:200]}...")
        signup_ok = True
    elif resp.status_code == 400 and "already registered" in resp.text:
        print("   User already exists - continuing...")
        signup_ok = True
    else:
        print(f"   Response: {resp.text[:200]}")
        signup_ok = False
except Exception as e:
    print(f"   Error: {e}")
    signup_ok = False

# Test login endpoint
print("\n3. Testing /auth/login:")
try:
    resp = requests.post(
        "http://127.0.0.1:8000/api/v1/auth/login",
        headers={"Content-Type": "application/json"},
        json={"email": "test@example.com", "password": "TestPass123!"},
        timeout=10
    )
    print(f"   Status: {resp.status_code}")
    if resp.status_code == 200:
        data = resp.json()
        access_token = data.get("access_token")
        print(f"   Got access token: {access_token[:20] if access_token else None}...")
        login_ok = bool(access_token)
    else:
        print(f"   Response: {resp.text[:200]}")
        login_ok = False
except Exception as e:
    print(f"   Error: {e}")
    login_ok = False
    access_token = None

# Test verify endpoint if we have a token
print("\n4. Testing /ai/verify:")
verify_ok = False
if login_ok and access_token:
    try:
        resp = requests.post(
            "http://127.0.0.1:8000/api/v1/ai/verify",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=30
        )
        print(f"   Status: {resp.status_code}")
        data = resp.json()
        print(f"   Response: {json.dumps(data, indent=2)}")
        verify_ok = resp.status_code == 200
    except Exception as e:
        print(f"   Error: {e}")
else:
    print("   Skipped - no access token")

# Test chat endpoint if we have a token
print("\n5. Testing /ai/chat:")
chat_ok = False
if login_ok and access_token:
    try:
        resp = requests.post(
            "http://127.0.0.1:8000/api/v1/ai/chat",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json"
            },
            json={
                "message": "Hello, how are you today?",
                "conversation_id": None
            },
            timeout=60
        )
        print(f"   Status: {resp.status_code}")
        if resp.status_code == 200:
            data = resp.json()
            print(f"   Provider: {data.get('provider')}")
            print(f"   Model: {data.get('model')}")
            reply = data.get('reply', '')
            print(f"   Reply preview: {reply[:100]}...")
            chat_ok = True
        else:
            print(f"   Response: {resp.text[:200]}")
    except Exception as e:
        print(f"   Error: {e}")
else:
    print("   Skipped - no access token")

print("\n" + "=" * 50)
print("SUMMARY:")
print(f"  Health endpoint: {'PASS' if health_ok else 'FAIL'}")
print(f"  Signup endpoint: {'PASS' if signup_ok else 'FAIL'}")
print(f"  Login endpoint: {'PASS' if login_ok else 'FAIL'}")
print(f"  Verify endpoint: {'PASS' if verify_ok else 'FAIL'}")
print(f"  Chat endpoint: {'PASS' if chat_ok else 'FAIL'}")

all_critical = health_ok and login_ok and verify_ok and chat_ok
print(f"\nOverall: {'ALL CRITICAL TESTS PASSED' if all_critical else 'SOME TESTS FAILED'}")

sys.exit(0 if all_critical else 1)