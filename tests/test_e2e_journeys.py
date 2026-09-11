import os
import sys
import uuid
import pytest
from fastapi.testclient import TestClient

# Import and use the conftest fixtures (db_session, client)
# The conftest handles all database setup properly


def test_onboarding_then_roadmap(client: TestClient):
    """Test onboarding completion generates roadmap."""
    # Create user and set profile with future_goal (required for roadmap)
    test_email = f"onboard_{uuid.uuid4().hex[:8]}@test.com"
    signup_resp = client.post(
        "/api/v1/auth/signup",
        json={"email": test_email,
              "password": "Password123!",
              "full_name": "Onboard Test User"},
    )
    assert signup_resp.status_code == 201
    signup_data = signup_resp.json()
    token = signup_data["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Set future_goal (required for roadmap generation)
    client.put(
        "/api/v1/users/me/profile",
        json={"future_goal": "Learn Python programming fundamentals"},
        headers=headers,
    )

    # Complete onboarding (no need to start first - complete starts if not started)
    response = client.post("/api/v1/onboarding/complete", headers=headers)
    assert response.status_code == 200

    # Verify roadmap was generated
    response = client.get("/api/v1/roadmap", headers=headers)
    assert response.status_code == 200
    roadmap = response.json()
    assert "phases" in roadmap
    assert len(roadmap["phases"]) > 0

    # Verify roadmap ownership
    assert roadmap.get("id") is not None