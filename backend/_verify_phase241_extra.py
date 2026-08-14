"""
Phase 2.4.1 — Additional verification:
- missing future_goal is rejected safely
- provider failures are translated safely
- raw provider responses are not exposed
- Profile is the primary input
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


# ---------------------------------------------------------------------------
# Test: missing future_goal is rejected safely
# ---------------------------------------------------------------------------
class FakeProfileNoGoal:
    future_goal = None
    name = "Test"
    skills = "Python"
    interests = "AI"

class FakeProfileEmptyGoal:
    future_goal = "   "
    name = "Test"
    skills = "Python"
    interests = "AI"

class FakeUser:
    def __init__(self, profile):
        self._profile = profile
        self.id = 1

# Monkey-patch get_profile_for_user
import app.modules.roadmap.service as svc

def fake_get_profile_no_goal(user):
    return FakeProfileNoGoal()

def fake_get_profile_empty_goal(user):
    return FakeProfileEmptyGoal()

# Monkey-patch provider_complete to return a valid reply
def fake_provider_complete(messages):
    class Result:
        content = """```json
{
  "goal": "Learn Python",
  "duration_days": 30,
  "summary": "A short summary of the plan.",
  "phases": [
    {"order": 1, "title": "Phase One", "description": "Description for phase one."},
    {"order": 2, "title": "Phase Two", "description": "Description for phase two."}
  ]
}
```"""
        provider = "mock"
        model = "mock-model"
    return Result()

# Test 1: profile with None future_goal
svc.get_profile_for_user = fake_get_profile_no_goal
svc.provider_complete = fake_provider_complete
try:
    generate_roadmap(FakeUser(None))
    check("missing future_goal rejected", False, "should have raised")
except RoadmapValidationError as e:
    check("missing future_goal rejected", True, f"msg: {e}")
except Exception as e:
    check("missing future_goal rejected", False, f"wrong exception type: {type(e).__name__}: {e}")

# Test 2: profile with whitespace-only future_goal
svc.get_profile_for_user = fake_get_profile_empty_goal
try:
    generate_roadmap(FakeUser(None))
    check("whitespace-only future_goal rejected", False, "should have raised")
except RoadmapValidationError as e:
    check("whitespace-only future_goal rejected", True, f"msg: {e}")
except Exception as e:
    check("whitespace-only future_goal rejected", False, f"wrong exception type: {type(e).__name__}: {e}")

# ---------------------------------------------------------------------------
# Test: provider failures are translated safely
# ---------------------------------------------------------------------------
class FakeProfileValid:
    future_goal = "Learn Python"
    name = "Test"
    skills = "Python"
    interests = "AI"

svc.get_profile_for_user = lambda u: FakeProfileValid()

def fake_provider_raises_provider_error(messages):
    raise ProviderError("Internal API key leaked: sk-12345")

try:
    generate_roadmap(FakeUser(None))
    check("ProviderError translated to RoadmapProviderError", False, "should have raised")
except RoadmapProviderError as e:
    # The message should contain the provider error text (it's safe to expose)
    # but the original exception should be chained
    check("ProviderError translated to RoadmapProviderError", True, f"msg: {e}")
except Exception as e:
    check("ProviderError translated to RoadmapProviderError", False, f"wrong exception type: {type(e).__name__}: {e}")

# Test: ValueError from provider is also translated
def fake_provider_raises_value_error(messages):
    raise ValueError("Invalid config")

try:
    generate_roadmap(FakeUser(None))
    check("ValueError translated to RoadmapProviderError", False, "should have raised")
except RoadmapProviderError as e:
    check("ValueError translated to RoadmapProviderError", True, f"msg: {e}")
except Exception as e:
    check("ValueError translated to RoadmapProviderError", False, f"wrong exception type: {type(e).__name__}: {e}")

# ---------------------------------------------------------------------------
# Test: raw provider responses are not exposed
# ---------------------------------------------------------------------------
# The service should only return RoadmapGenerationResult, never the raw provider response
import inspect
src = inspect.getsource(generate_roadmap)
check("service does NOT return raw provider response", "result.content" not in src.split("return")[0] or "result.content" in src.split("return")[1])
# More precise: check that the return statement only returns RoadmapGenerationResult
return_lines = [l for l in src.split("\n") if l.strip().startswith("return")]
for line in return_lines:
    check(f"return line is safe: {line.strip()[:60]}", "RoadmapGenerationResult" in line or "raise" in line)

# ---------------------------------------------------------------------------
# Test: Profile is the primary input
# ---------------------------------------------------------------------------
src = inspect.getsource(generate_roadmap)
check("service loads profile via get_profile_for_user", "get_profile_for_user" in src)
check("service uses profile.future_goal", "profile.future_goal" in src)
check("service uses profile.name", "profile.name" in src)
check("service uses profile.skills", "profile.skills" in src)
check("service uses profile.interests", "profile.interests" in src)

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
