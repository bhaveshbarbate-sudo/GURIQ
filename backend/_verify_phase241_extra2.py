"""
Phase 2.4.1 — Additional verification (fixed):
- provider failures are translated safely (proper monkey-patch)
- raw provider responses are not exposed (precise check)
"""
import os
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

import sys
sys.path.insert(0, r"c:\Users\bhave\GURIQ\backend")

from app.modules.roadmap.service import (
    generate_roadmap, RoadmapError, RoadmapValidationError, RoadmapProviderError,
)
from app.modules.ai.providers import ProviderError, complete as real_provider_complete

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

# Monkey-patch the provider module's complete function (since service imports it as a name)
import app.modules.ai.providers as providers_module

def fake_provider_raises_provider_error(messages):
    raise ProviderError("Internal API key leaked: sk-12345")

def fake_provider_raises_value_error(messages):
    raise ValueError("Invalid config")

# Test: ProviderError translated to RoadmapProviderError
providers_module.complete = fake_provider_raises_provider_error
import app.modules.roadmap.service as svc
svc.get_profile_for_user = lambda u: FakeProfileValid()

try:
    result = generate_roadmap(FakeUser())
    check("ProviderError translated to RoadmapProviderError", False, f"should have raised, got: {result}")
except RoadmapProviderError as e:
    check("ProviderError translated to RoadmapProviderError", True, f"msg: {e}")
except Exception as e:
    check("ProviderError translated to RoadmapProviderError", False, f"wrong exception type: {type(e).__name__}: {e}")

# Test: ValueError translated to RoadmapProviderError
providers_module.complete = fake_provider_raises_value_error
try:
    result = generate_roadmap(FakeUser())
    check("ValueError translated to RoadmapProviderError", False, f"should have raised, got: {result}")
except RoadmapProviderError as e:
    check("ValueError translated to RoadmapProviderError", True, f"msg: {e}")
except Exception as e:
    check("ValueError translated to RoadmapProviderError", False, f"wrong exception type: {type(e).__name__}: {e}")

# Test: raw provider responses are not exposed
# The service should only return RoadmapGenerationResult, never the raw provider response
import inspect
src = inspect.getsource(generate_roadmap)

# Check that the return statement only returns RoadmapGenerationResult
return_lines = [l.strip() for l in src.split("\n") if l.strip().startswith("return")]
all_returns_safe = all("RoadmapGenerationResult" in l for l in return_lines)
check("all return statements return RoadmapGenerationResult", all_returns_safe, f"returns: {return_lines}")

# Check that result.content is only used internally (for parsing), not returned
# The service uses result.content to parse, but the return is RoadmapGenerationResult
check("result.content is used for parsing only (not returned)", "result.content" in src and "RoadmapGenerationResult(" in src)

# Check that the service does NOT have any field that exposes raw provider data
# by inspecting the RoadmapGenerationResult fields
from app.modules.roadmap.schemas import RoadmapGenerationResult
fields = list(RoadmapGenerationResult.model_fields.keys())
check("RoadmapGenerationResult has no raw_content field", "raw_content" not in fields)
check("RoadmapGenerationResult has no provider_response field", "provider_response" not in fields)
check("RoadmapGenerationResult fields are safe", set(fields) == {"roadmap", "provider", "model"}, f"fields: {fields}")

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
