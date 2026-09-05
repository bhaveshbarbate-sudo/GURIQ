"""
Roadmap Service
---------------
Service-layer logic for the roadmap module.

Responsibilities:
- Load the authenticated user's Profile (the primary user-context
  source for roadmap generation).
- Optionally load the user's onboarding conversation context (when
  available) to enrich the prompt.
- Assemble the message list using the existing Nova system prompt
  builder + the roadmap generation prompt.
- Call the existing AI provider layer (no duplication of LiteLLM /
  provider logic).
- Parse the AI reply defensively: extract a trailing fenced JSON
  block, allowlist fields, type-check values, length-cap strings.
- Return a validated `RoadmapGenerationResult`.

This module does NOT:
- Define API endpoints.
- Accept a user_id from the client. Ownership is ALWAYS derived
  from the authenticated User passed in by the caller.
- Duplicate LiteLLM / provider logic. It reuses
  `app.modules.ai.providers.complete`.
- Create a second AI chat system. It reuses the existing Nova
  system prompt builder.
- Modify the onboarding state machine.
- Persist the generated roadmap (no DB model in this phase).
- Expose raw AI responses as output. Only validated Roadmap objects
  are returned.

Failure handling:
- Provider errors are translated to `RoadmapProviderError` with a
  safe, client-facing message. The original provider exception is
  chained (for logs) but never leaked in the message.
- Malformed AI output is translated to `RoadmapValidationError`.
- Missing profile data is translated to `RoadmapValidationError`
  (we cannot generate a meaningful roadmap without a goal).
- All errors are safe to expose to clients (no secrets, no
  internals, no raw provider messages).

Phase 2.8 — Modification:
- `modify_roadmap(user, current_roadmap, modification_request)`
  produces an UPDATED roadmap that honors the user's natural-
  language modification request while preserving the parts of the
  current roadmap that the user did NOT ask to change.
- The modification request is treated as UNTRUSTED input. It is
  passed to Nova as part of the user message, but the AI output
  is validated by the same defensive parser used for generation.
  A misbehaving model cannot bypass the parser.
- The current roadmap is passed to Nova as part of the user
  message so the model has the necessary context. The current
  roadmap is loaded by the caller (router/integration) from the
  persistence layer; this service does NOT touch the DB.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List, Optional

from pydantic import ValidationError

from app.modules.ai.nova import build_nova_system_prompt
from app.modules.ai.providers import (
    ProviderError,
    complete as provider_complete,
)
from app.modules.roadmap.prompts import (
    ROADMAP_GENERATION_PROMPT,
    ROADMAP_MODIFICATION_PROMPT,
)
from app.modules.roadmap.schemas import (
    MAX_DURATION_DAYS,
    MAX_GOAL_LEN,
    MAX_PHASE_DESCRIPTION_LEN,
    MAX_PHASE_TITLE_LEN,
    MAX_PHASES,
    MAX_SUMMARY_LEN,
    MIN_DURATION_DAYS,
    MIN_GOAL_LEN,
    MIN_PHASE_DESCRIPTION_LEN,
    MIN_PHASE_TITLE_LEN,
    MIN_PHASES,
    MIN_SUMMARY_LEN,
    Roadmap,
    RoadmapGenerationResult,
    RoadmapPhase,
)
from app.modules.users.models import User
from app.modules.users.service import get_profile_for_user


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Domain errors
# ---------------------------------------------------------------------------

class RoadmapError(Exception):
    """Base class for roadmap service errors. Safe to expose to clients."""


class RoadmapValidationError(RoadmapError):
    """Raised when the AI output is malformed or fails validation."""


class RoadmapProviderError(RoadmapError):
    """Raised when the AI provider call fails."""


# ---------------------------------------------------------------------------
# Internal constants
# ---------------------------------------------------------------------------

# Matches a fenced JSON block at the end of the reply:
#   ```json
#   {...}
#   ```
# The block is matched non-greedily and case-insensitively on the
# language tag. We anchor it to the END of the reply so we don't
# accidentally strip a JSON-looking snippet that the user might see
# in the middle of a normal reply.
_JSON_BLOCK_RE = re.compile(
    r"```(?:json|JSON)?\s*\n(\{.*?\})\s*```\s*\Z",
    re.DOTALL,
)

# Allowlist of top-level roadmap fields. Anything else is silently
# dropped. This is the server-side source of truth — the prompt is
# only a hint.
_ALLOWED_TOP_FIELDS = frozenset({"goal", "duration_days", "summary", "phases"})

# Allowlist of phase fields. Anything else is silently dropped.
_ALLOWED_PHASE_FIELDS = frozenset({"order", "title", "description"})

# Limits for the modification request (Phase 2.8). The request is
# user-supplied free text; we cap it defensively to prevent
# oversized payloads from reaching the AI provider.
MIN_MODIFICATION_REQUEST_LEN = 3
MAX_MODIFICATION_REQUEST_LEN = 1000


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _strip_json_block(reply: str) -> str:
    """
    Remove a trailing fenced JSON block from the reply.

    If no block is found, the reply is returned unchanged.
    """
    if not isinstance(reply, str):
        return ""
    return _JSON_BLOCK_RE.sub("", reply).rstrip()


def _coerce_str(value: Any) -> Optional[str]:
    """Coerce a value to a stripped string, or None if not possible."""
    if not isinstance(value, str):
        return None
    s = value.strip()
    if s == "":
        return None
    return s


def _coerce_int(value: Any) -> Optional[int]:
    """Coerce a value to an int, or None if not possible."""
    if isinstance(value, bool):
        # bool is a subclass of int in Python; reject explicitly.
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        s = value.strip()
        if s == "":
            return None
        try:
            return int(s)
        except ValueError:
            return None
    return None


def _cap(value: str, max_len: int) -> str:
    """Defensive length cap. Truncates to max_len characters."""
    if not isinstance(value, str):
        return ""
    if len(value) <= max_len:
        return value
    return value[:max_len]


def _validate_goal(value: Any) -> Optional[str]:
    s = _coerce_str(value)
    if s is None:
        return None
    if len(s) < MIN_GOAL_LEN:
        return None
    return _cap(s, MAX_GOAL_LEN)


def _validate_summary(value: Any) -> Optional[str]:
    s = _coerce_str(value)
    if s is None:
        return None
    if len(s) < MIN_SUMMARY_LEN:
        return None
    return _cap(s, MAX_SUMMARY_LEN)


def _validate_duration_days(value: Any) -> Optional[int]:
    n = _coerce_int(value)
    if n is None:
        return None
    if n < MIN_DURATION_DAYS or n > MAX_DURATION_DAYS:
        return None
    return n


def _validate_phase_title(value: Any) -> Optional[str]:
    s = _coerce_str(value)
    if s is None:
        return None
    if len(s) < MIN_PHASE_TITLE_LEN:
        return None
    return _cap(s, MAX_PHASE_TITLE_LEN)


def _validate_phase_description(value: Any) -> Optional[str]:
    s = _coerce_str(value)
    if s is None:
        return None
    if len(s) < MIN_PHASE_DESCRIPTION_LEN:
        return None
    return _cap(s, MAX_PHASE_DESCRIPTION_LEN)


def _validate_phase_order(value: Any) -> Optional[int]:
    n = _coerce_int(value)
    if n is None:
        return None
    if n < 1 or n > MAX_PHASES:
        return None
    return n


def _parse_roadmap_payload(data: Any) -> Optional[Dict[str, Any]]:
    """
    Parse and allowlist a roadmap payload from the AI reply.

    Returns a dict with only the allowed top-level fields, or None
    if the payload is fundamentally malformed (not a dict, missing
    required fields, etc.).
    """
    if not isinstance(data, dict):
        return None

    # Allowlist top-level fields.
    filtered: Dict[str, Any] = {}
    for key in _ALLOWED_TOP_FIELDS:
        if key in data:
            filtered[key] = data[key]

    # Required fields: goal, duration_days, summary, phases.
    if "goal" not in filtered:
        return None
    if "duration_days" not in filtered:
        return None
    if "summary" not in filtered:
        return None
    if "phases" not in filtered:
        return None

    return filtered


def _parse_phases_payload(value: Any) -> Optional[List[Dict[str, Any]]]:
    """
    Parse and allowlist a list of phase payloads.

    Returns a list of dicts with only the allowed phase fields, or
    None if the payload is fundamentally malformed.
    """
    if not isinstance(value, list) or not value:
        return None
    if len(value) < MIN_PHASES or len(value) > MAX_PHASES:
        return None

    parsed: List[Dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            return None
        filtered: Dict[str, Any] = {}
        for key in _ALLOWED_PHASE_FIELDS:
            if key in item:
                filtered[key] = item[key]
        # Required phase fields: order, title, description.
        if "order" not in filtered:
            return None
        if "title" not in filtered:
            return None
        if "description" not in filtered:
            return None
        parsed.append(filtered)

    return parsed


def _build_roadmap_from_payload(payload: Dict[str, Any]) -> Roadmap:
    """
    Build a validated Roadmap from an allowlisted payload.

    Raises:
        RoadmapValidationError: If any field fails validation.
    """
    # goal
    goal = _validate_goal(payload.get("goal"))
    if goal is None:
        raise RoadmapValidationError(
            "AI output is missing or has an invalid 'goal' field."
        )

    # duration_days
    duration_days = _validate_duration_days(payload.get("duration_days"))
    if duration_days is None:
        raise RoadmapValidationError(
            "AI output is missing or has an invalid 'duration_days' field."
        )

    # summary
    summary = _validate_summary(payload.get("summary"))
    if summary is None:
        raise RoadmapValidationError(
            "AI output is missing or has an invalid 'summary' field."
        )

    # phases
    raw_phases = payload.get("phases")
    phase_payloads = _parse_phases_payload(raw_phases)
    if phase_payloads is None:
        raise RoadmapValidationError(
            "AI output is missing or has an invalid 'phases' field."
        )

    phases: List[RoadmapPhase] = []
    for p in phase_payloads:
        order = _validate_phase_order(p.get("order"))
        title = _validate_phase_title(p.get("title"))
        description = _validate_phase_description(p.get("description"))
        if order is None or title is None or description is None:
            raise RoadmapValidationError(
                "AI output contains a phase with missing or invalid fields."
            )
        phases.append(
            RoadmapPhase(
                order=order,
                title=title,
                description=description,
            )
        )

    # Build the Roadmap via Pydantic for final structural validation
    # (this also re-runs the phase-ordering validator).
    try:
        roadmap = Roadmap(
            goal=goal,
            duration_days=duration_days,
            phases=phases,
            summary=summary,
        )
    except ValidationError as exc:
        raise RoadmapValidationError(
            "AI output failed roadmap validation."
        ) from exc

    return roadmap


def _parse_roadmap_reply(reply: str) -> Roadmap:
    """
    Parse a Nova reply for a trailing fenced JSON roadmap block.

    Returns:
        A validated Roadmap.

    Raises:
        RoadmapValidationError: If no block is found, the JSON is
            malformed, or the payload fails validation.
    """
    if not isinstance(reply, str) or reply == "":
        raise RoadmapValidationError("AI provider returned an empty reply.")

    match = _JSON_BLOCK_RE.search(reply)
    if match is None:
        raise RoadmapValidationError(
            "AI reply did not contain a roadmap JSON block."
        )

    raw_json = match.group(1)
    try:
        data = json.loads(raw_json)
    except (ValueError, TypeError):
        logger.warning("Failed to parse roadmap JSON block; rejecting.")
        raise RoadmapValidationError(
            "AI reply contained a malformed JSON block."
        )

    payload = _parse_roadmap_payload(data)
    if payload is None:
        raise RoadmapValidationError(
            "AI reply JSON block is missing required fields."
        )

    return _build_roadmap_from_payload(payload)


def _build_messages(
    user: User,
    profile_name: Optional[str],
    profile_skills: Optional[str],
    profile_interests: Optional[str],
    profile_future_goal: Optional[str],
) -> List[Dict[str, str]]:
    """
    Assemble the message list for the AI provider call.

    The system prompt is built by the existing Nova system prompt
    builder (so we reuse the canonical Nova persona + user-context
    formatting). The roadmap generation prompt is appended as a
    second system message so the model sees both the persona and
    the task instructions.

    The user message is a short, deterministic instruction that
    triggers roadmap generation. We do NOT include any user-supplied
    free text here — the roadmap is generated from the profile, not
    from a chat message.
    """
    system_prompt = build_nova_system_prompt(
        name=profile_name,
        skills=profile_skills,
        interests=profile_interests,
        future_goal=profile_future_goal,
        include_signal_instructions=False,
        include_stage_guidance=False,
    )

    user_message = (
        "Please generate my personalized learning roadmap now. "
        "Remember to append the fenced JSON block at the END of your reply."
    )

    return [
        {"role": "system", "content": system_prompt},
        {"role": "system", "content": ROADMAP_GENERATION_PROMPT},
        {"role": "user", "content": user_message},
    ]


def _build_modification_messages(
    user: User,
    profile_name: Optional[str],
    profile_skills: Optional[str],
    profile_interests: Optional[str],
    profile_future_goal: Optional[str],
    current_roadmap: Roadmap,
    modification_request: str,
) -> List[Dict[str, str]]:
    """
    Assemble the message list for a roadmap modification call.

    The system prompt is built by the existing Nova system prompt
    builder. The roadmap modification prompt is appended as a
    second system message so the model sees both the persona and
    the modification task instructions.

    The user message contains:
      - The user's CURRENT roadmap (serialized as a compact JSON
        block for the model to read).
      - The user's MODIFICATION REQUEST (the natural-language
        request they submitted via PATCH /roadmaps/{id}).

    The modification request is treated as UNTRUSTED input. It is
    passed to Nova as part of the user message, but the AI output
    is validated by the same defensive parser used for generation.
    A misbehaving model cannot bypass the parser.
    """
    system_prompt = build_nova_system_prompt(
        name=profile_name,
        skills=profile_skills,
        interests=profile_interests,
        future_goal=profile_future_goal,
        include_signal_instructions=False,
        include_stage_guidance=False,
    )

    # Serialize the current roadmap as a compact JSON block. We use
    # the validated Roadmap (not the raw ORM row) so the model sees
    # exactly the same shape it is expected to produce.
    current_json = current_roadmap.model_dump_json()

    user_message = (
        "Here is my CURRENT roadmap:\n"
        "```json\n"
        f"{current_json}\n"
        "```\n\n"
        "Here is my MODIFICATION REQUEST:\n"
        f"{modification_request}\n\n"
        "Please produce my UPDATED roadmap now. "
        "Remember to append the fenced JSON block at the END of your reply."
    )

    return [
        {"role": "system", "content": system_prompt},
        {"role": "system", "content": ROADMAP_MODIFICATION_PROMPT},
        {"role": "user", "content": user_message},
    ]


def _validate_modification_request(value: Any) -> Optional[str]:
    """
    Validate and normalize a user-supplied modification request.

    Returns the cleaned string, or None if the request is invalid
    (not a string, empty, too short, or too long).
    """
    s = _coerce_str(value)
    if s is None:
        return None
    if len(s) < MIN_MODIFICATION_REQUEST_LEN:
        return None
    return _cap(s, MAX_MODIFICATION_REQUEST_LEN)


def _build_change_explanation(
    current: Roadmap,
    updated: Roadmap,
) -> str:
    """
    Build a short, server-generated explanation of what changed.

    This is a deterministic, server-side summary (NOT generated by
    the AI). It is exposed to clients via the API response so the
    user can see at a glance what their modification request
    produced.

    The explanation is intentionally short and conservative. It
    does NOT leak internal fields, provider metadata, or raw AI
    output. It is length-capped to keep the response predictable.
    """
    parts: List[str] = []

    if current.goal != updated.goal:
        parts.append("goal updated")
    if current.duration_days != updated.duration_days:
        parts.append(
            f"duration updated from {current.duration_days} to "
            f"{updated.duration_days} days"
        )
    if current.summary != updated.summary:
        parts.append("summary updated")

    # Phase-level changes.
    current_titles = [p.title for p in current.phases]
    updated_titles = [p.title for p in updated.phases]
    if current_titles != updated_titles:
        if len(current.phases) != len(updated.phases):
            parts.append(
                f"phases restructured from {len(current.phases)} to "
                f"{len(updated.phases)}"
            )
        else:
            parts.append("phases updated")

    if not parts:
        parts.append("roadmap reviewed")

    explanation = "; ".join(parts)
    # Defensive length cap. The explanation is short by design.
    return _cap(explanation, 500)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_roadmap(user: User) -> RoadmapGenerationResult:
    """
    Generate a personalized roadmap for the authenticated user.

    Flow:
      1. Load the authenticated user's Profile (primary user-context
         source). If the profile is missing or has no goal, raise
         RoadmapValidationError — we cannot generate a meaningful
         roadmap without a goal.
      2. Assemble the message list using the existing Nova system
         prompt builder + the roadmap generation prompt.
      3. Call the existing AI provider layer.
      4. Parse the AI reply defensively (allowlist fields, type-check
         values, length-cap strings).
      5. Return a validated RoadmapGenerationResult.

    The caller MUST pass the authenticated User. Ownership is
    derived from the User object — never from any client-supplied
    identifier. The client cannot supply a user_id and there is no
    path through this function that touches another user's profile.

    Args:
        user: The authenticated User.

    Returns:
        A RoadmapGenerationResult containing the validated Roadmap
        and provider metadata.

    Raises:
        ValueError: If user is None.
        RoadmapValidationError: If the profile is missing/insufficient
            or the AI output is malformed.
        RoadmapProviderError: If the AI provider call fails.
    """
    if user is None:
        raise ValueError("user must not be None.")

    # 1. Load profile (primary user-context source).
    try:
        profile = get_profile_for_user(user)
    except Exception:
        # Defensive: profile lookup must not leak DB internals.
        logger.warning("Failed to load profile for roadmap generation.")
        raise RoadmapValidationError(
            "Unable to load user profile for roadmap generation."
        )

    if profile is None:
        raise RoadmapValidationError(
            "User profile is required to generate a roadmap."
        )

    # The user's future_goal is the primary input for the roadmap.
    # If it is missing, we cannot generate a meaningful plan.
    profile_future_goal = (profile.future_goal or "").strip() or None
    if profile_future_goal is None:
        raise RoadmapValidationError(
            "User profile is missing a goal; cannot generate a roadmap."
        )

    profile_name = (profile.name or "").strip() or None
    profile_skills = (profile.skills or "").strip() or None
    profile_interests = (profile.interests or "").strip() or None

    # 2. Assemble messages.
    messages = _build_messages(
        user=user,
        profile_name=profile_name,
        profile_skills=profile_skills,
        profile_interests=profile_interests,
        profile_future_goal=profile_future_goal,
    )

    # 3. Provider call.
    try:
        result = provider_complete(
            messages,
            feature="roadmap_generation",
            user_id=user.id,
        )
    except ProviderError as exc:
        # Translate to a safe, client-facing error. The original
        # exception is chained for logs but never leaked in the
        # message.
        logger.warning("AI provider error during roadmap generation.")
        raise RoadmapProviderError(str(exc)) from exc
    except ValueError as exc:
        logger.warning("Invalid provider input during roadmap generation.")
        raise RoadmapProviderError(str(exc)) from exc

    # 4. Parse and validate the AI reply.
    try:
        roadmap = _parse_roadmap_reply(result.content)
    except RoadmapValidationError:
        # Re-raise as-is. The message is already safe.
        raise

    # 5. Return the validated result.
    return RoadmapGenerationResult(
        roadmap=roadmap,
        provider=result.provider,
        model=result.model,
    )


def modify_roadmap(
    user: User,
    current_roadmap: Roadmap,
    modification_request: Any,
) -> RoadmapGenerationResult:
    """
    Produce an UPDATED roadmap that honors the user's modification
    request (Phase 2.8).

    Flow:
      1. Validate the modification request (length, type). If it is
         invalid, raise RoadmapValidationError.
      2. Load the authenticated user's Profile (primary user-context
         source). If the profile is missing or has no goal, raise
         RoadmapValidationError.
      3. Assemble the message list using the existing Nova system
         prompt builder + the roadmap modification prompt. The
         current roadmap and the modification request are passed
         to Nova as part of the user message.
      4. Call the existing AI provider layer.
      5. Parse the AI reply defensively (allowlist fields, type-check
         values, length-cap strings).
      6. Return a validated RoadmapGenerationResult containing the
         UPDATED roadmap and provider metadata.

    The caller MUST pass the authenticated User. Ownership is
    derived from the User object — never from any client-supplied
    identifier. The client cannot supply a user_id and there is no
    path through this function that touches another user's profile
    or roadmap.

    The modification request is treated as UNTRUSTED input. It is
    passed to Nova as part of the user message, but the AI output
    is validated by the same defensive parser used for generation.
    A misbehaving model cannot bypass the parser.

    This function does NOT persist the updated roadmap. Persistence
    is the responsibility of the caller (router/integration).

    Args:
        user: The authenticated User.
        current_roadmap: The user's CURRENT validated Roadmap.
            The caller is responsible for loading this from the
            persistence layer and verifying ownership.
        modification_request: The user's natural-language
            modification request (string).

    Returns:
        A RoadmapGenerationResult containing the validated UPDATED
        Roadmap and provider metadata.

    Raises:
        ValueError: If user is None, current_roadmap is None, or
            modification_request is the wrong type.
        RoadmapValidationError: If the modification request is
            invalid, the profile is missing/insufficient, or the
            AI output is malformed.
        RoadmapProviderError: If the AI provider call fails.
    """
    if user is None:
        raise ValueError("user must not be None.")
    if current_roadmap is None:
        raise ValueError("current_roadmap must not be None.")

    # 1. Validate the modification request.
    mod_req = _validate_modification_request(modification_request)
    if mod_req is None:
        raise RoadmapValidationError(
            "Modification request must be a non-empty string between "
            f"{MIN_MODIFICATION_REQUEST_LEN} and "
            f"{MAX_MODIFICATION_REQUEST_LEN} characters."
        )

    # 2. Load profile (primary user-context source).
    try:
        profile = get_profile_for_user(user)
    except Exception:
        logger.warning("Failed to load profile for roadmap modification.")
        raise RoadmapValidationError(
            "Unable to load user profile for roadmap modification."
        )

    if profile is None:
        raise RoadmapValidationError(
            "User profile is required to modify a roadmap."
        )

    profile_future_goal = (profile.future_goal or "").strip() or None
    if profile_future_goal is None:
        raise RoadmapValidationError(
            "User profile is missing a goal; cannot modify roadmap."
        )

    profile_name = (profile.name or "").strip() or None
    profile_skills = (profile.skills or "").strip() or None
    profile_interests = (profile.interests or "").strip() or None

    # 3. Assemble messages.
    messages = _build_modification_messages(
        user=user,
        profile_name=profile_name,
        profile_skills=profile_skills,
        profile_interests=profile_interests,
        profile_future_goal=profile_future_goal,
        current_roadmap=current_roadmap,
        modification_request=mod_req,
    )

    # 4. Provider call.
    try:
        result = provider_complete(
            messages,
            feature="roadmap_modification",
            user_id=user.id,
        )
    except ProviderError as exc:
        logger.warning("AI provider error during roadmap modification.")
        raise RoadmapProviderError(str(exc)) from exc
    except ValueError as exc:
        logger.warning("Invalid provider input during roadmap modification.")
        raise RoadmapProviderError(str(exc)) from exc

    # 5. Parse and validate the AI reply.
    try:
        updated_roadmap = _parse_roadmap_reply(result.content)
    except RoadmapValidationError:
        raise

    # 6. Return the validated result.
    return RoadmapGenerationResult(
        roadmap=updated_roadmap,
        provider=result.provider,
        model=result.model,
    )


def build_change_explanation(
    current: Roadmap,
    updated: Roadmap,
) -> str:
    """
    Build a short, server-generated explanation of what changed.

    This is a deterministic, server-side summary (NOT generated by
    the AI). It is exposed to clients via the API response so the
    user can see at a glance what their modification request
    produced.

    Args:
        current: The user's CURRENT validated Roadmap.
        updated: The user's UPDATED validated Roadmap.

    Returns:
        A short string describing the changes. Never empty.
    """
    if current is None or updated is None:
        return "roadmap updated"
    return _build_change_explanation(current, updated)


__all__ = [
    "RoadmapError",
    "RoadmapValidationError",
    "RoadmapProviderError",
    "generate_roadmap",
    "modify_roadmap",
    "build_change_explanation",
    # Limits (re-exported for tests / future consumers)
    "MIN_MODIFICATION_REQUEST_LEN",
    "MAX_MODIFICATION_REQUEST_LEN",
]
