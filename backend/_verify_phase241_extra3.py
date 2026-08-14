"""
Phase 2.4.1 — Provider error translation verification (corrected).
The service imports `complete as provider_complete` at module load time,
so we must patch the name in the service module's namespace.
"""
import os
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

import sys
sys.path.insert(0, r"c:\Users\bhave\GURIQ\backend")

from app.modules.roadmap.service import (
    generate_roadmap, RoadmapError, RoadmapValidationError, RoadmapProviderError,
)
from app.modules.ai.providers import ProviderError

PASS = "[PASS]"
FAIL = "[FAIL]"
results = []

def check(name, cond, detail=""):
    status = PASS if cond else FAIL
    results.append((status, name, detail))
    print(f"{status} {name}" + (f" - {detail}" if detail else ""))


class FakeProfileValid:
    future_goal = "Learn Python"
    name = "Test"
    skills = "Python"
    interests = "AI"

class FakeUser:
    def __init__(self):
        self.id = 1

# Patch the name in the service module's namespace (where it was imported)
import app.modules.roadmap.service as svc
svc.get_profile_for_user = lambda u: FakeProfileValid()

def fake_provider_raises_provider_error(messages):
    raise ProviderError("Internal API key leaked: sk-12345")

def fake_provider_raises_value_error(messages):
    raise ValueError("Invalid config")

# Test 1: ProviderError translated to RoadmapProviderError
svc.provider_complete = fake_provider_raises_provider_error
try:
    result = generate_roadmap(FakeUser())
    check("ProviderError translated to RoadmapProviderError", False, f"should have raised, got: {result}")
except RoadmapProviderError as e:
    check("ProviderError translated to RoadmapProviderError", True, f"msg: {e}")
except Exception as e:
    check("ProviderError translated to RoadmapProviderError", False, f"wrong exception type: {type(e).__name__}: {e}")

# Test 2: ValueError translated to RoadmapProviderError
svc.provider_complete = fake_provider_raises_value_error
try:
    result = generate_roadmap(FakeUser())
    check("ValueError translated to RoadmapProviderError", False, f"should have raised, got: {result}")
except RoadmapProviderError as e:
    check("ValueError translated to RoadmapProviderError", True, f"msg: {e}")
except Exception as e:
    check("ValueError translated to RoadmapProviderError", False, f"wrong exception type: {type(e).__name__}: {e}")

# Test 3: Verify the original exception is chained (for logs)
svc.provider_complete = fake_provider_raises_provider_error
try:
    generate_roadmap(FakeUser())
except RoadmapProviderError as e:
    check("original exception is chained (__cause__)", e.__cause__ is not None, f"cause: {e.__cause__}")

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
print("\n=== SUMMARY ===")
passed = sum(1 for s, _, _ in results if s == PASS)
failed = sum(1 for s, _, _ in results if s == FAIL)
print(f"Passed: {passed}/{len(results)}")
print(f"Failed: {failed}/{len(results)}")
if failed:
    print("\nFailures:")
    for s, n, d in results:
        if s == FAIL:
            print(f"  {n}: {d}")
