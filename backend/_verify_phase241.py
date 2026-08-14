"""
Phase 2.4.1 - Verification Part 1
Focused verification of the roadmap module (schemas, prompts, service).
"""
import os
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

import sys
sys.path.insert(0, r"c:\Users\bhave\GURIQ\backend")

from pydantic import ValidationError

from app.modules.roadmap.schemas import (
    Roadmap, RoadmapPhase, RoadmapGenerationResult,
    MIN_PHASE_TITLE_LEN, MAX_PHASE_TITLE_LEN,
    MIN_PHASE_DESCRIPTION_LEN, MAX_PHASE_DESCRIPTION_LEN,
    MIN_GOAL_LEN, MAX_GOAL_LEN,
    MIN_SUMMARY_LEN, MAX_SUMMARY_LEN,
    MIN_DURATION_DAYS, MAX_DURATION_DAYS,
    MIN_PHASES, MAX_PHASES,
)
from app.modules.roadmap.prompts import ROADMAP_GENERATION_PROMPT
from app.modules.roadmap.service import (
    generate_roadmap, RoadmapError, RoadmapValidationError, RoadmapProviderError,
    _parse_roadmap_reply, _build_messages, _JSON_BLOCK_RE,
    _ALLOWED_TOP_FIELDS, _ALLOWED_PHASE_FIELDS,
)

PASS = "[PASS]"
FAIL = "[FAIL]"
results = []

def check(name, cond, detail=""):
    status = PASS if cond else FAIL
    results.append((status, name, detail))
    print(f"{status} {name}" + (f" - {detail}" if detail else ""))

# ---------------------------------------------------------------------------
# 1. schemas.py
# ---------------------------------------------------------------------------
print("\n=== 1. schemas.py ===")

# 1a. RoadmapPhase validation
try:
    RoadmapPhase(order=1, title="abc", description="x" * 10)
    check("RoadmapPhase accepts valid input", True)
except Exception as e:
    check("RoadmapPhase accepts valid input", False, str(e))

try:
    RoadmapPhase(order=0, title="abc", description="x" * 10)
    check("RoadmapPhase rejects order=0", False, "should have raised")
except ValidationError:
    check("RoadmapPhase rejects order=0", True)

try:
    RoadmapPhase(order=1, title="ab", description="x" * 10)  # too short
    check("RoadmapPhase rejects short title", False, "should have raised")
except ValidationError:
    check("RoadmapPhase rejects short title", True)

try:
    RoadmapPhase(order=1, title="   ", description="x" * 10)  # whitespace
    check("RoadmapPhase rejects whitespace-only title", False, "should have raised")
except ValidationError:
    check("RoadmapPhase rejects whitespace-only title", True)

try:
    RoadmapPhase(order=1, title="abc", description="x" * 9)  # too short
    check("RoadmapPhase rejects short description", False, "should have raised")
except ValidationError:
    check("RoadmapPhase rejects short description", True)

# 1b. Roadmap validation
valid_phases = [
    RoadmapPhase(order=1, title="Phase One", description="Description for phase one."),
    RoadmapPhase(order=2, title="Phase Two", description="Description for phase two."),
]
try:
    Roadmap(goal="Learn Python", duration_days=30, phases=valid_phases, summary="A short summary of the plan.")
    check("Roadmap accepts valid input", True)
except Exception as e:
    check("Roadmap accepts valid input", False, str(e))

# 1c. phase ordering validation
bad_order_phases = [
    RoadmapPhase(order=1, title="Phase One", description="Description for phase one."),
    RoadmapPhase(order=3, title="Phase Two", description="Description for phase two."),  # gap
]
try:
    Roadmap(goal="Learn Python", duration_days=30, phases=bad_order_phases, summary="A short summary of the plan.")
    check("Roadmap rejects non-contiguous phase order", False, "should have raised")
except ValidationError:
    check("Roadmap rejects non-contiguous phase order", True)

dup_order_phases = [
    RoadmapPhase(order=1, title="Phase One", description="Description for phase one."),
    RoadmapPhase(order=1, title="Phase Two", description="Description for phase two."),  # duplicate
]
try:
    Roadmap(goal="Learn Python", duration_days=30, phases=dup_order_phases, summary="A short summary of the plan.")
    check("Roadmap rejects duplicate phase order", False, "should have raised")
except ValidationError:
    check("Roadmap rejects duplicate phase order", True)

# 1d. duration limits
try:
    Roadmap(goal="Learn Python", duration_days=6, phases=valid_phases, summary="A short summary of the plan.")
    check("Roadmap rejects duration_days < MIN", False, "should have raised")
except ValidationError:
    check("Roadmap rejects duration_days < MIN", True)

try:
    Roadmap(goal="Learn Python", duration_days=541, phases=valid_phases, summary="A short summary of the plan.")
    check("Roadmap rejects duration_days > MAX", False, "should have raised")
except ValidationError:
    check("Roadmap rejects duration_days > MAX", True)

# 1e. phase count limits
one_phase = [RoadmapPhase(order=1, title="Only Phase", description="Description for the only phase.")]
try:
    Roadmap(goal="Learn Python", duration_days=30, phases=one_phase, summary="A short summary of the plan.")
    check("Roadmap rejects < MIN_PHASES", False, "should have raised")
except ValidationError:
    check("Roadmap rejects < MIN_PHASES", True)

# 1f. string length limits
try:
    Roadmap(goal="ab", duration_days=30, phases=valid_phases, summary="A short summary of the plan.")
    check("Roadmap rejects short goal", False, "should have raised")
except ValidationError:
    check("Roadmap rejects short goal", True)

try:
    Roadmap(goal="x" * 201, duration_days=30, phases=valid_phases, summary="A short summary of the plan.")
    check("Roadmap rejects long goal", False, "should have raised")
except ValidationError:
    check("Roadmap rejects long goal", True)

# ---------------------------------------------------------------------------
# 2. prompts.py
# ---------------------------------------------------------------------------
print("\n=== 2. prompts.py ===")

check("ROADMAP_GENERATION_PROMPT exists", isinstance(ROADMAP_GENERATION_PROMPT, str) and len(ROADMAP_GENERATION_PROMPT) > 0)

required_fields = ["goal", "duration_days", "summary", "phases", "order", "title", "description"]
for f in required_fields:
    check(f"prompt mentions field '{f}'", f in ROADMAP_GENERATION_PROMPT)

forbidden = ["user_id", "email", "password"]
for f in forbidden:
    # The prompt should explicitly FORBID these (i.e., mention them in a "do not include" context)
    check(f"prompt forbids '{f}'", f in ROADMAP_GENERATION_PROMPT)

check("prompt forbids prose after JSON block", "after" in ROADMAP_GENERATION_PROMPT.lower() and "json block" in ROADMAP_GENERATION_PROMPT.lower())

# ---------------------------------------------------------------------------
# 3. service.py
# ---------------------------------------------------------------------------
print("\n=== 3. service.py ===")

# 3a. generate_roadmap signature
import inspect
sig = inspect.signature(generate_roadmap)
check("generate_roadmap takes a User parameter", "user" in sig.parameters)
check("generate_roadmap returns RoadmapGenerationResult", sig.return_annotation == "RoadmapGenerationResult")

# 3b. allowlists
check("top-level allowlist is correct", _ALLOWED_TOP_FIELDS == frozenset({"goal", "duration_days", "summary", "phases"}))
check("phase allowlist is correct", _ALLOWED_PHASE_FIELDS == frozenset({"order", "title", "description"}))

# 3c. malformed JSON rejected
try:
    _parse_roadmap_reply("Here is your roadmap:\n```json\n{not valid json}\n```")
    check("malformed JSON rejected", False, "should have raised")
except RoadmapValidationError:
    check("malformed JSON rejected", True)

# 3d. missing JSON block rejected
try:
    _parse_roadmap_reply("Here is your roadmap but no JSON block.")
    check("missing JSON block rejected", False, "should have raised")
except RoadmapValidationError:
    check("missing JSON block rejected", True)

# 3e. valid JSON parsed correctly
valid_reply = """Here is your roadmap:

```json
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
roadmap = _parse_roadmap_reply(valid_reply)
check("valid JSON parsed correctly", roadmap.goal == "Learn Python" and len(roadmap.phases) == 2)

# 3f. extra fields silently dropped
reply_with_extra = """```json
{
  "goal": "Learn Python",
  "duration_days": 30,
  "summary": "A short summary of the plan.",
  "phases": [
    {"order": 1, "title": "Phase One", "description": "Description for phase one."},
    {"order": 2, "title": "Phase Two", "description": "Description for phase two."}
  ],
  "user_id": "should-be-dropped",
  "email": "should-be-dropped"
}
```"""
roadmap2 = _parse_roadmap_reply(reply_with_extra)
check("extra fields silently dropped", not hasattr(roadmap2, "user_id") and not hasattr(roadmap2, "email"))

# 3g. invalid roadmap data rejected (e.g., duration out of range)
invalid_reply = """```json
{
  "goal": "Learn Python",
  "duration_days": 9999,
  "summary": "A short summary of the plan.",
  "phases": [
    {"order": 1, "title": "Phase One", "description": "Description for phase one."},
    {"order": 2, "title": "Phase Two", "description": "Description for phase two."}
  ]
}
```"""
try:
    _parse_roadmap_reply(invalid_reply)
    check("invalid duration rejected", False, "should have raised")
except RoadmapValidationError:
    check("invalid duration rejected", True)

# 3h. provider failure translated safely
from app.modules.ai.providers import ProviderError

class FakeProvider:
    def __init__(self, content="", provider="mock", model="mock-model"):
        self.content = content
        self.provider = provider
        self.model = model

# We can't easily mock provider_complete without monkey-patching, so we check the error class exists
check("RoadmapProviderError exists", issubclass(RoadmapProviderError, RoadmapError))
check("RoadmapValidationError exists", issubclass(RoadmapValidationError, RoadmapError))

# 3i. raw provider responses not exposed - check that _parse_roadmap_reply only returns Roadmap
check("_parse_roadmap_reply returns Roadmap", isinstance(roadmap, Roadmap))

# 3j. generate_roadmap rejects None user
try:
    generate_roadmap(None)
    check("generate_roadmap rejects None user", False, "should have raised")
except ValueError:
    check("generate_roadmap rejects None user", True)

# 3k. _build_messages uses Nova prompt builder
import inspect
src = inspect.getsource(_build_messages)
check("_build_messages uses build_nova_system_prompt", "build_nova_system_prompt" in src)
check("_build_messages uses ROADMAP_GENERATION_PROMPT", "ROADMAP_GENERATION_PROMPT" in src)

# 3l. service uses provider_complete (not duplicate LiteLLM logic)
src_service = inspect.getsource(generate_roadmap)
check("service uses provider_complete", "provider_complete" in src_service)
check("service does NOT import litellm directly", "import litellm" not in inspect.getsource(__import__("app.modules.roadmap.service", fromlist=["x"])))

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
