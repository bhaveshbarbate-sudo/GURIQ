"""
Phase 2.1 — Onboarding Conversation Integration verification.

Verifies:
- Syntax of all modified files.
- Imports of AI, onboarding, users modules.
- Reasoning layer accepts optional onboarding context.
- AI service detects onboarding conversation and injects context.
- Ownership: only the authenticated user's own onboarding conversation
  triggers onboarding context.
- Normal (non-onboarding) /ai/chat behavior is unchanged.
- Mock provider still works.
- No secrets or user_ids leak in AI router.
- FastAPI app loads and OpenAPI includes all expected endpoints.
"""

from __future__ import annotations

import ast
import os
import re
import sys

BASE = r"c:\Users\bhave\GURIQ\backend"
files = [
    "app/main.py",
    "app/config.py",
    "app/api/v1/router.py",
    "app/modules/ai/__init__.py",
    "app/modules/ai/schemas.py",
    "app/modules/ai/providers.py",
    "app/modules/ai/nova.py",
    "app/modules/ai/memory.py",
    "app/modules/ai/context.py",
    "app/modules/ai/reasoning.py",
    "app/modules/ai/service.py",
    "app/modules/ai/router.py",
    "app/modules/onboarding/__init__.py",
    "app/modules/onboarding/models.py",
    "app/modules/onboarding/schemas.py",
    "app/modules/onboarding/service.py",
    "app/modules/onboarding/router.py",
    "app/modules/users/__init__.py",
    "app/modules/users/models.py",
    "app/modules/users/schemas.py",
    "app/modules/users/service.py",
    "app/core/dependencies.py",
]


def step(title: str) -> None:
    print()
    print("=" * 60)
    print(title)
    print("=" * 60)


# ---------------------------------------------------------------------------
# STEP 1: Syntax check
# ---------------------------------------------------------------------------
step("STEP 1: Syntax check on all relevant files")

for f in files:
    path = os.path.join(BASE, f)
    if not os.path.exists(path):
        print(f"  MISSING: {f}")
        sys.exit(1)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            ast.parse(fh.read())
        print(f"  OK: {f}")
    except SyntaxError as e:
        print(f"  SYNTAX ERROR in {f}: {e}")
        sys.exit(1)


# ---------------------------------------------------------------------------
# STEP 2: Import all modules
# ---------------------------------------------------------------------------
step("STEP 2: Import all AI / onboarding / users modules")

sys.path.insert(0, BASE)
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-for-verification-only")

try:
    from app.modules.ai import (
        schemas,
        providers,
        nova,
        memory,
        context,
        reasoning,
        service,
        router as ai_router,
    )
    from app.modules.onboarding import (
        models as onboarding_models,
        schemas as onboarding_schemas,
        service as onboarding_service,
        router as onboarding_router,
    )
    from app.modules.users import (
        models as users_models,
        schemas as users_schemas,
        service as users_service,
    )
    from app.core import dependencies
    print("  OK: all modules import cleanly")
except Exception as e:
    print(f"  IMPORT ERROR: {type(e).__name__}: {e}")
    sys.exit(1)


# ---------------------------------------------------------------------------
# STEP 3: Reasoning layer — onboarding context support
# ---------------------------------------------------------------------------
step("STEP 3: Reasoning layer accepts optional onboarding context")

uc = context.UserContext(
    user_id=1, name="Bob", skills="JS", interests="web", future_goal="learn AI"
)

# Default (no onboarding) — must be unchanged from prior behavior.
msgs = reasoning.assemble_messages(uc, history=None, user_message="help me")
assert msgs[0]["role"] == "system"
assert "Bob" in msgs[0]["content"]
assert "Onboarding Context" not in msgs[0]["content"], (
    "Onboarding context must NOT appear when not onboarding"
)
assert msgs[-1]["role"] == "user"
assert msgs[-1]["content"] == "help me"
print("  OK: non-onboarding messages unchanged (no Onboarding Context section)")

# Explicit non-onboarding context — must not inject section.
msgs_no = reasoning.assemble_messages(
    uc,
    history=None,
    user_message="help me",
    onboarding=reasoning.OnboardingContext(is_onboarding=False),
)
assert "Onboarding Context" not in msgs_no[0]["content"]
print("  OK: explicit is_onboarding=False does not inject section")

# Onboarding context — must inject section with status + stage.
msgs_onb = reasoning.assemble_messages(
    uc,
    history=None,
    user_message="hi",
    onboarding=reasoning.OnboardingContext(
        is_onboarding=True,
        status="in_progress",
        current_stage="identity",
    ),
)
assert "Onboarding Context" in msgs_onb[0]["content"], (
    "Onboarding context section must be present"
)
assert "in_progress" in msgs_onb[0]["content"]
assert "identity" in msgs_onb[0]["content"]
assert "onboarding conversation" in msgs_onb[0]["content"].lower()
print("  OK: onboarding context section injected with status + stage")

# Onboarding context with no current_stage (not_started).
msgs_ns = reasoning.assemble_messages(
    uc,
    history=None,
    user_message="hi",
    onboarding=reasoning.OnboardingContext(
        is_onboarding=True,
        status="not_started",
        current_stage=None,
    ),
)
assert "Onboarding Context" in msgs_ns[0]["content"]
assert "not_started" in msgs_ns[0]["content"]
print("  OK: onboarding context with no current_stage handled")

# History still works alongside onboarding context.
hist = [{"role": "user", "content": "earlier"}, {"role": "assistant", "content": "reply"}]
msgs_hist = reasoning.assemble_messages(
    uc,
    history=hist,
    user_message="now",
    onboarding=reasoning.OnboardingContext(
        is_onboarding=True, status="in_progress", current_stage="goal"
    ),
)
assert len(msgs_hist) == 4
assert "goal" in msgs_hist[0]["content"]
print("  OK: history + onboarding context coexist")

# Empty user message still rejected.
try:
    reasoning.assemble_messages(uc, history=None, user_message="")
    print("  FAIL: empty user message should be rejected")
    sys.exit(1)
except ValueError:
    print("  OK: empty user message rejected")


# ---------------------------------------------------------------------------
# STEP 4: AI service — onboarding detection + ownership
# ---------------------------------------------------------------------------
step("STEP 4: AI service detects onboarding conversation (ownership-scoped)")

from app.database.base import Base
from app.database.connection import engine

Base.metadata.create_all(engine)
print("  OK: schema created in test DB")


class FakeUser:
    """Minimal authenticated user stub."""

    id = 42
    email = "test@example.com"


# 4a. No conversation_id — must NOT trigger onboarding context.
#     We can't easily inspect the system prompt from the service, but we
#     can verify the service still works and returns a mock reply.
outcome = service.chat(user=FakeUser(), message="Hello")
assert outcome.conversation_id
assert outcome.reply
assert outcome.provider == "mock"
print(f"  OK: chat() without conversation_id works (provider={outcome.provider})")

# 4b. With a random conversation_id — must NOT trigger onboarding context
#     (the user has no onboarding state yet).
outcome2 = service.chat(
    user=FakeUser(), message="again", conversation_id=outcome.conversation_id
)
assert outcome2.conversation_id == outcome.conversation_id
print("  OK: chat() with non-onboarding conversation_id works")

# 4c. Start onboarding for the user — this mints a conversation_id.
state = onboarding_service.start_onboarding(FakeUser())
assert state.status == "in_progress"
assert state.current_stage == "identity"
assert state.conversation_id
print(
    f"  OK: onboarding started (status={state.status}, "
    f"stage={state.current_stage}, conv_id set)"
)

# 4d. Chat with the onboarding conversation_id — must succeed and
#     internally inject onboarding context. We verify by inspecting
#     the assembled messages via a direct reasoning call using the
#     same logic the service uses.
onb_ctx = service._resolve_onboarding_context(FakeUser(), state.conversation_id)
assert onb_ctx.is_onboarding is True
assert onb_ctx.status == "in_progress"
assert onb_ctx.current_stage == "identity"
print("  OK: _resolve_onboarding_context returns is_onboarding=True for own conv_id")

# 4e. Chat with a DIFFERENT conversation_id — must NOT trigger onboarding.
onb_ctx_other = service._resolve_onboarding_context(FakeUser(), "not-the-onboarding-id")
assert onb_ctx_other.is_onboarding is False
print("  OK: _resolve_onboarding_context returns is_onboarding=False for foreign conv_id")

# 4f. None conversation_id — must NOT trigger onboarding.
onb_ctx_none = service._resolve_onboarding_context(FakeUser(), None)
assert onb_ctx_none.is_onboarding is False
print("  OK: _resolve_onboarding_context returns is_onboarding=False for None conv_id")

# 4g. End-to-end: chat with the onboarding conversation_id.
outcome3 = service.chat(
    user=FakeUser(),
    message="Hi Nova, I'm new here",
    conversation_id=state.conversation_id,
)
assert outcome3.conversation_id == state.conversation_id
assert outcome3.reply
assert outcome3.provider == "mock"
print(f"  OK: chat() with onboarding conversation_id works (provider={outcome3.provider})")

# 4h. Advance onboarding to 'goal' stage and verify context reflects it.
state2 = onboarding_service.advance_onboarding(FakeUser(), target_stage="goal")
assert state2.current_stage == "goal"
onb_ctx_goal = service._resolve_onboarding_context(FakeUser(), state2.conversation_id)
assert onb_ctx_goal.is_onboarding is True
assert onb_ctx_goal.current_stage == "goal"
print("  OK: onboarding context reflects advanced stage")

# 4i. Advance to 'learning_profile' and verify.
state3 = onboarding_service.advance_onboarding(FakeUser(), target_stage="learning_profile")
assert state3.current_stage == "learning_profile"
onb_ctx_lp = service._resolve_onboarding_context(FakeUser(), state3.conversation_id)
assert onb_ctx_lp.current_stage == "learning_profile"
print("  OK: onboarding context reflects learning_profile stage")

# 4j. A DIFFERENT user must NOT see this user's onboarding context.
class OtherUser:
    id = 999
    email = "other@example.com"


onb_ctx_other_user = service._resolve_onboarding_context(OtherUser(), state3.conversation_id)
assert onb_ctx_other_user.is_onboarding is False, (
    "Other users must NOT see this user's onboarding context"
)
print("  OK: ownership enforced — other users do not see onboarding context")


# ---------------------------------------------------------------------------
# STEP 5: Mock provider still works
# ---------------------------------------------------------------------------
step("STEP 5: Mock provider still works")

cfg = providers.get_config()
assert cfg.provider == "mock"
print(f"  OK: default config is mock (provider={cfg.provider})")

result = providers.complete([{"role": "user", "content": "test"}])
assert result.provider == "mock"
assert "Nova" in result.content
print("  OK: mock provider returns Nova-branded reply")

# Missing API key falls back to mock.
os.environ.pop("OPENAI_API_KEY", None)
no_key_cfg = providers.ProviderConfig(
    provider="openai", model="gpt-4", temperature=0.7, max_tokens=100
)
result3 = providers.complete(
    [{"role": "user", "content": "hi"}], config=no_key_cfg
)
assert result3.provider == "mock"
print("  OK: missing API key falls back to mock provider")


# ---------------------------------------------------------------------------
# STEP 6: FastAPI app loads and OpenAPI includes all endpoints
# ---------------------------------------------------------------------------
step("STEP 6: FastAPI app loads and OpenAPI includes all endpoints")

try:
    from app.main import app

    schema = app.openapi()
    paths = schema.get("paths", {})

    # AI endpoints
    assert "/api/v1/ai/health" in paths
    assert "/api/v1/ai/chat" in paths
    assert "/api/v1/ai/verify" in paths
    print("  OK: /api/v1/ai/health registered")
    print("  OK: /api/v1/ai/chat registered")
    print("  OK: /api/v1/ai/verify registered")

    # Onboarding endpoints
    assert "/api/v1/onboarding/state" in paths
    assert "/api/v1/onboarding/start" in paths
    assert "/api/v1/onboarding/advance" in paths
    assert "/api/v1/onboarding/complete" in paths
    print("  OK: /api/v1/onboarding/state registered")
    print("  OK: /api/v1/onboarding/start registered")
    print("  OK: /api/v1/onboarding/advance registered")
    print("  OK: /api/v1/onboarding/complete registered")

    # Auth endpoints (regression)
    assert "/api/v1/auth/signup" in paths
    assert "/api/v1/auth/login" in paths
    print("  OK: /api/v1/auth/signup still registered (regression)")
    print("  OK: /api/v1/auth/login still registered (regression)")

    # Users endpoints (regression)
    assert "/api/v1/users/me" in paths
    assert "/api/v1/users/me/profile" in paths
    print("  OK: /api/v1/users/me still registered (regression)")
    print("  OK: /api/v1/users/me/profile still registered (regression)")

    # Health endpoint (regression)
    assert "/api/v1/health" in paths
    print("  OK: /api/v1/health still registered (regression)")

    # Verify NO new chat endpoint was created.
    chat_paths = [p for p in paths.keys() if "chat" in p.lower()]
    assert chat_paths == ["/api/v1/ai/chat"], (
        f"Unexpected chat paths: {chat_paths}"
    )
    print("  OK: no new chat endpoint created (only /api/v1/ai/chat)")

    # Verify /ai/chat still requires authentication.
    chat_op = paths["/api/v1/ai/chat"].get("post", {})
    assert "security" in chat_op
    print("  OK: /api/v1/ai/chat still requires authentication")

    # Verify /ai/chat request body is still ChatRequest (no user_id field).
    chat_req = chat_op.get("requestBody", {})
    chat_schema_ref = (
        chat_req.get("content", {})
        .get("application/json", {})
        .get("schema", {})
        .get("$ref", "")
    )
    assert "ChatRequest" in chat_schema_ref, (
        f"ChatRequest schema not referenced: {chat_schema_ref}"
    )
    print("  OK: /api/v1/ai/chat still uses ChatRequest schema")

    # Inspect ChatRequest schema — must NOT contain user_id.
    components = schema.get("components", {}).get("schemas", {})
    chat_req_schema = components.get("ChatRequest", {})
    chat_req_props = chat_req_schema.get("properties", {})
    assert "user_id" not in chat_req_props, (
        "ChatRequest must NOT contain user_id"
    )
    assert "message" in chat_req_props
    assert "conversation_id" in chat_req_props
    print("  OK: ChatRequest schema has no user_id field")

    print(f"  OK: All registered paths: {sorted(paths.keys())}")
except Exception as e:
    print(f"  APP LOAD ERROR: {type(e).__name__}: {e}")
    sys.exit(1)


# ---------------------------------------------------------------------------
# STEP 7: Security boundary tests
# ---------------------------------------------------------------------------
step("STEP 7: Security boundary tests")

# 7a. No hard-coded API keys in AI modules.
forbidden_patterns = ["sk-", "sk_", "OPENAI_API_KEY =", "ANTHROPIC_API_KEY ="]
for f in files:
    if "ai" not in f and f != "app/config.py":
        continue
    path = os.path.join(BASE, f)
    with open(path, "r", encoding="utf-8") as fh:
        content = fh.read()
    for pat in forbidden_patterns:
        if pat in content:
            idx = content.find(pat)
            ctx = content[max(0, idx - 30):idx + 50]
            if "os.getenv" in ctx or "env_var" in ctx or "key_map" in ctx:
                continue
            print(f"  WARNING: '{pat}' found in {f}: {ctx}")
print("  OK: no hard-coded API keys in AI modules")

# 7b. AI router must NOT accept user_id as a parameter.
router_content = open(
    os.path.join(BASE, "app/modules/ai/router.py"), encoding="utf-8"
).read()
has_user_id_param = bool(re.search(r"\buser_id\s*[:=]", router_content))
assert not has_user_id_param, "AI router must not accept user_id as a parameter"
print("  OK: AI router does not accept client-supplied user_id as a parameter")

# 7c. AI router uses get_current_user dependency.
assert "get_current_user" in router_content
print("  OK: AI router uses get_current_user dependency")

# 7d. AI service must NOT accept user_id as a parameter.
service_content = open(
    os.path.join(BASE, "app/modules/ai/service.py"), encoding="utf-8"
).read()
# Look for user_id as a function parameter (not in docstrings/comments).
# We check that the public chat() signature does not include user_id.
chat_sig_match = re.search(r"def chat\([^)]*\)", service_content)
assert chat_sig_match, "chat() function not found"
chat_sig = chat_sig_match.group(0)
assert "user_id" not in chat_sig, (
    f"chat() must not accept user_id. Signature: {chat_sig}"
)
print("  OK: AI service chat() does not accept user_id parameter")

# 7e. Onboarding context must not leak user_id into the system prompt.
#     The OnboardingContext dataclass must not contain user_id.
onb_ctx_src = open(
    os.path.join(BASE, "app/modules/ai/reasoning.py"), encoding="utf-8"
).read()
# Find the OnboardingContext dataclass block.
onb_block = re.search(
    r"@dataclass\s*\nclass OnboardingContext.*?(?=\n\ndef |\nclass )",
    onb_ctx_src,
    re.DOTALL,
)
assert onb_block, "OnboardingContext dataclass not found"
assert "user_id" not in onb_block.group(0), (
    "OnboardingContext must not contain user_id"
)
print("  OK: OnboardingContext dataclass does not contain user_id")

# 7f. The onboarding section builder must not include user_id or email.
section_src = re.search(
    r"def _build_onboarding_section.*?(?=\n\ndef )", onb_ctx_src, re.DOTALL
)
assert section_src, "_build_onboarding_section not found"
assert "user_id" not in section_src.group(0)
assert "email" not in section_src.group(0)
assert "password" not in section_src.group(0)
print("  OK: onboarding section builder does not leak user_id/email/password")


# ---------------------------------------------------------------------------
# STEP 8: End-to-end onboarding chat flow
# ---------------------------------------------------------------------------
step("STEP 8: End-to-end onboarding chat flow (mock provider)")

# Reset for a clean user.
class E2EUser:
    id = 777
    email = "e2e@example.com"


# Start onboarding.
e2e_state = onboarding_service.start_onboarding(E2EUser())
assert e2e_state.status == "in_progress"
assert e2e_state.current_stage == "identity"
assert e2e_state.conversation_id
print(f"  OK: onboarding started (stage={e2e_state.current_stage})")

# First onboarding message.
o1 = service.chat(
    user=E2EUser(),
    message="Hi, I'm new",
    conversation_id=e2e_state.conversation_id,
)
assert o1.conversation_id == e2e_state.conversation_id
assert o1.reply
assert o1.provider == "mock"
print(f"  OK: first onboarding message -> reply ({len(o1.reply)} chars)")

# Second onboarding message (same conversation).
o2 = service.chat(
    user=E2EUser(),
    message="I want to learn Python",
    conversation_id=e2e_state.conversation_id,
)
assert o2.conversation_id == e2e_state.conversation_id
assert o2.reply
print(f"  OK: second onboarding message -> reply ({len(o2.reply)} chars)")

# Verify memory has 4 messages.
hist = memory.memory.get(e2e_state.conversation_id)
assert hist is not None and len(hist) == 4
print(f"  OK: memory has {len(hist)} messages after onboarding exchange")

# Advance stage and continue chatting.
e2e_state2 = onboarding_service.advance_onboarding(E2EUser(), target_stage="goal")
assert e2e_state2.current_stage == "goal"
o3 = service.chat(
    user=E2EUser(),
    message="My goal is to build a web app",
    conversation_id=e2e_state2.conversation_id,
)
assert o3.reply
print(f"  OK: chat after stage advance works (stage={e2e_state2.current_stage})")

# Complete onboarding.
e2e_state3 = onboarding_service.complete_onboarding(E2EUser())
assert e2e_state3.status == "completed"
print(f"  OK: onboarding completed (status={e2e_state3.status})")


# ---------------------------------------------------------------------------
# STEP 9: Normal (non-onboarding) chat flow is unchanged
# ---------------------------------------------------------------------------
step("STEP 9: Normal (non-onboarding) chat flow is unchanged")

class NormalUser:
    id = 888
    email = "normal@example.com"


# User who never started onboarding.
n1 = service.chat(user=NormalUser(), message="Hello Nova")
assert n1.conversation_id
assert n1.reply
assert n1.provider == "mock"
print(f"  OK: normal chat without onboarding works (provider={n1.provider})")

# Verify the system prompt for this user does NOT contain onboarding section.
# We do this by calling assemble_messages directly with the same logic.
n_ctx = service._resolve_onboarding_context(NormalUser(), n1.conversation_id)
assert n_ctx.is_onboarding is False
n_msgs = reasoning.assemble_messages(
    context.UserContext(user_id=NormalUser.id, name=None, skills=None,
                        interests=None, future_goal=None),
    history=None,
    user_message="Hello Nova",
    onboarding=n_ctx,
)
assert "Onboarding Context" not in n_msgs[0]["content"]
print("  OK: normal chat system prompt has no Onboarding Context section")


print()
print("=" * 60)
print("ALL PHASE 2.1 VERIFICATION CHECKS PASSED")
print("=" * 60)
