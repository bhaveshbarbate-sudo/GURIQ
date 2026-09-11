import os
import sys
import json
import requests
from datetime import datetime

# Set environment for FreeLLMAPI
os.environ["AI_PROVIDER"] = "freellmapi"
os.environ["AI_MODEL"] = "glm-4.5-flash"
os.environ["FREELLM_API_KEY"] = "dummy"
os.environ["FREELLM_API_BASE"] = "http://localhost:3001/v1"

sys.path.insert(0, 'C:/Users/bhave/GURIQ/backend')

from app.database.session import SessionLocal
from app.models.user_progress import UserProgress, UserAchievement, WeeklyReview
from app.modules.users.models import User
from app.core.security import hash_password, create_access_token

def setup_test_user():
    """Create or get test user and return (user, db_session) tuple"""
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "integration_test@example.com").first()
        if not user:
            user = User(
                email="integration_test@example.com",
                password_hash=hash_password("TestPass123!"),
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        else:
            # Update password in case it's different
            user.password_hash = hash_password("TestPass123!")
            db.commit()
        # Expunge to avoid detached instance issues when accessing attributes later
        db.expunge(user)
        return user, db
    except Exception:
        db.close()
        raise

def test_health():
    """Test AI health endpoint"""
    print("\n=== Testing /ai/health ===")
    try:
        resp = requests.get("http://127.0.0.1:8000/api/v1/ai/health", timeout=5)
        data = resp.json()
        print(f"Status: {resp.status_code}")
        print(f"Response: {json.dumps(data, indent=2)}")
        return resp.status_code == 200 and data.get("status") == "ok"
    except Exception as e:
        print(f"Failed: {e}")
        return False

def test_verify():
    """Test AI verify endpoint"""
    print("\n=== Testing /ai/verify ===")
    user, db = setup_test_user()
    try:
        token = create_access_token(user.email)
        headers = {"Authorization": f"Bearer {token}"}

        resp = requests.post(
            "http://127.0.0.1:8000/api/v1/ai/verify",
            headers=headers,
            timeout=30
        )
        data = resp.json()
        print(f"Status: {resp.status_code}")
        print(f"Response: {json.dumps(data, indent=2)}")
        return resp.status_code == 200
    except Exception as e:
        print(f"Failed: {e}")
        return False
    finally:
        db.close()

def test_chat():
    """Test AI chat endpoint"""
    print("\n=== Testing /ai/chat ===")
    user, db = setup_test_user()
    try:
        token = create_access_token(user.email)
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

        payload = {
            "message": "Hello, this is a test message.",
            "conversation_id": None
        }

        resp = requests.post(
            "http://127.0.0.1:8000/api/v1/ai/chat",
            json=payload,
            headers=headers,
            timeout=60
        )
        data = resp.json()
        print(f"Status: {resp.status_code}")
        if resp.status_code == 200:
            print(f"Conversation ID: {data.get('conversation_id')}")
            print(f"Provider: {data.get('provider')}")
            print(f"Model: {data.get('model')}")
            reply = data.get('reply', '')
            print(f"Reply: {reply[:200]}...")
            return True
        else:
            print(f"Error: {data}")
            return False
    except Exception as e:
        print(f"Failed: {e}")
        return False
    finally:
        db.close()

def check_token_usage():
    """Check if token usage was recorded"""
    print("\n=== Checking Token Usage ===")
    db = SessionLocal()
    try:
        from app.modules.ai.models import TokenUsage
        rows = db.query(TokenUsage).filter(
            TokenUsage.provider == "freellmapi"
        ).all()
        print(f"Found {len(rows)} token usage records for freellmapi")
        if rows:
            latest = rows[-1]
            print(f"Latest record:")
            print(f"  Provider: {latest.provider}")
            print(f"  Model: {latest.model}")
            print(f"  Input tokens: {latest.input_tokens}")
            print(f"  Output tokens: {latest.output_tokens}")
            print(f"  Total tokens: {latest.total_tokens}")
            print(f"  Feature: {latest.feature}")
            print(f"  Success: {latest.success}")
        return len(rows) > 0
    finally:
        db.close()

if __name__ == "__main__":
    print("Testing FreeLLMAPI integration end-to-end...")
    print("=" * 60)

    results = {
        "health": test_health(),
        "verify": test_verify(),
        "chat": test_chat(),
        "token_usage": check_token_usage(),
    }

    print("\n" + "=" * 60)
    print("RESULTS:")
    for test, passed in results.items():
        status = "PASS" if passed else "FAIL"
        print(f"  {test}: {status}")

    all_passed = all(results.values())
    print(f"\nOverall: {'ALL TESTS PASSED' if all_passed else 'SOME TESTS FAILED'}")
    sys.exit(0 if all_passed else 1)
