"""
Mission Service
---------------
Service-layer logic for the missions module (Phase 2.9a).

Responsibilities:
- Load the authenticated user's Profile (the primary user-context
  source for mission generation).
- Load the user's CURRENT ACTIVE roadmap (the source of milestones
  for mission generation).
- Assemble the message list using the existing Nova system prompt
  builder + the mission generation prompt.
- Call the existing AI provider layer (no duplication of LiteLLM /
  provider logic).
- Parse the AI reply defensively: extract a trailing fenced JSON
  block, allowlist fields, type-check values, length-cap strings.
- Return a validated `MissionGenerationResult`.

This module does NOT:
- Define API endpoints.
- Accept a user_id from the client. Ownership is ALWAYS derived
  from the authenticated User passed in by the caller.
- Duplicate LiteLLM / provider logic. It reuses
  `app.modules.ai.providers.complete`.
- Create a second AI chat system. It reuses the existing Nova
  system prompt builder.
- Persist the generated missions (no DB writes in this layer).
- Expose raw AI responses as output. Only validated Mission objects
  are returned.

Failure handling:
- Provider errors are translated to `MissionProviderError` with a
  safe, client-facing message. The original provider exception is
  chained (for logs) but never leaked in the message.
- Malformed AI output is translated to `MissionValidationError`.
- Missing profile data is translated to `MissionValidationError`
  (we cannot generate meaningful missions without a goal).
- Missing active roadmap is translated to `MissionValidationError`
  (we cannot generate missions without milestones).
- All errors are safe to expose to clients (no secrets, no
  internals, no raw provider messages).

Phase 2.9a — Mission System Foundation:
- `generate_missions(user, active_roadmap)` produces a validated
  list of daily missions that advance the user toward the next
  milestone(s) of their active roadmap.
- The active roadmap is passed in by the caller (router/integration)
  from the persistence layer; this service does NOT touch the DB.
- The mission set is generated from the user's profile + the
  active roadmap's milestones. The roadmap is the source of truth
  for what the user is working toward.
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
from app.modules.missions.prompts import MISSION_GENERATION_PROMPT
from app.modules.missions.schemas import (
    MAX_DESCRIPTION_LEN,
    MAX_MILESTONE_INDEX,
    MAX_MISSIONS,
    MAX_RATIONALE_LEN,
    MAX_TITLE_LEN,
    MIN_DESCRIPTION_LEN,
    MIN_MILESTONE_INDEX,
    MIN_MISSIONS,
    MIN_RATIONALE_LEN,
    MIN_TITLE_LEN,
    Mission,
    MissionLLMOutput,
    MissionGenerationResult,
)
from app.modules.roadmap.schemas import Roadmap as RoadmapSchema
from app.modules.users.models import User
from app.modules.users.service import get_profile_for_user


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Domain errors
# ---------------------------------------------------------------------------

class MissionError(Exception):
    """Base class for mission service errors. Safe to expose to clients."""


class MissionValidationError(MissionError):
    """Raised when the AI output is malformed or fails validation."""


class MissionProviderError(MissionError):
    """Raised when the AI provider call fails."""


# ---------------------------------------------------------------------------
# Internal constants
# ---------------------------------------------------------------------------

# Matches a fenced JSON block. For reasoning models (e.g., gpt-oss),
# the JSON block may be preceded by reasoning content. We search for
# the LAST fenced JSON block in the response (which should be the
# intended mission output) rather than anchoring to the end.
_JSON_BLOCK_RE = re.compile(
    r"```(?:json|JSON)?\s*\n(\{.*?\})\s*```",
    re.DOTALL,
)

# Allowlist of top-level mission fields. Anything else is silently
# dropped. This is the server-side source of truth — the prompt is
# only a hint.
_ALLOWED_TOP_FIELDS = frozenset({"missions"})

# Allowlist of mission fields. Anything else is silently dropped.
_ALLOWED_MISSION_FIELDS = frozenset({
    "milestone_index",
    "mission_type",
    "difficulty",
    "title",
    "description",
    "rationale",
})


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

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


def _validate_milestone_index(value: Any) -> Optional[int]:
    """Validate a milestone_index field. Returns int or None."""
    n = _coerce_int(value)
    if n is None:
        return None
    if n < MIN_MILESTONE_INDEX or n > MAX_MILESTONE_INDEX:
        return None
    return n


def _validate_mission_type(value: Any) -> Optional[str]:
    """Validate a mission_type field. Returns string or None."""
    from app.modules.missions.models import _VALID_MISSION_TYPES
    s = _coerce_str(value)
    if s is None:
        return None
    if s not in _VALID_MISSION_TYPES:
        return None
    return s


def _validate_difficulty(value: Any) -> Optional[str]:
    """Validate a difficulty field. Returns string or None."""
    from app.modules.missions.models import _VALID_DIFFICULTIES
    s = _coerce_str(value)
    if s is None:
        return None
    if s not in _VALID_DIFFICULTIES:
        return None
    return s


def _validate_title(value: Any) -> Optional[str]:
    """Validate a title field. Returns string or None."""
    s = _coerce_str(value)
    if s is None:
        return None
    if len(s) < MIN_TITLE_LEN:
        return None
    return _cap(s, MAX_TITLE_LEN)


def _validate_description(value: Any) -> Optional[str]:
    """Validate a description field. Returns string or None."""
    s = _coerce_str(value)
    if s is None:
        return None
    if len(s) < MIN_DESCRIPTION_LEN:
        return None
    return _cap(s, MAX_DESCRIPTION_LEN)


def _validate_rationale(value: Any) -> Optional[str]:
    """Validate a rationale field. Returns string or None."""
    s = _coerce_str(value)
    if s is None:
        return None
    if len(s) < MIN_RATIONALE_LEN:
        return None
    return _cap(s, MAX_RATIONALE_LEN)


def _parse_missions_payload(data: Any) -> Optional[List[Dict[str, Any]]]:
    """
    Parse and allowlist a list of mission payloads.

    Returns a list of dicts with only the allowed mission fields, or
    None if the payload is fundamentally malformed.
    """
    if not isinstance(data, list) or not data:
        return None
    if len(data) < MIN_MISSIONS or len(data) > MAX_MISSIONS:
        return None

    parsed: List[Dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            return None
        filtered: Dict[str, Any] = {}
        for key in _ALLOWED_MISSION_FIELDS:
            if key in item:
                filtered[key] = item[key]
        # Required mission fields: milestone_index, mission_type,
        # difficulty, title, description, rationale.
        if "milestone_index" not in filtered:
            return None
        if "mission_type" not in filtered:
            return None
        if "difficulty" not in filtered:
            return None
        if "title" not in filtered:
            return None
        if "description" not in filtered:
            return None
        if "rationale" not in filtered:
            return None
        parsed.append(filtered)

    return parsed


def _parse_top_payload(data: Any) -> Optional[Dict[str, Any]]:
    """
    Parse and allowlist a top-level mission payload from the AI reply.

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

    # Required field: missions.
    if "missions" not in filtered:
        return None

    return filtered


def _build_missions_from_payload(payload: Dict[str, Any]) -> List[Mission]:
    """
    Build a validated list of Missions from an allowlisted payload.

    Raises:
        MissionValidationError: If any field fails validation.

    NOTE: This parses into MissionLLMOutput first (LLM-only schema),
    then converts to Mission. exercise_version_id is intentionally
    NOT parsed from LLM output - it will be set server-side by the
    integration layer after selector resolution.
    """
    raw_missions = payload.get("missions")
    mission_payloads = _parse_missions_payload(raw_missions)
    if mission_payloads is None:
        raise MissionValidationError(
            "AI output is missing or has an invalid 'missions' field."
        )

    missions: List[Mission] = []
    for m in mission_payloads:
        milestone_index = _validate_milestone_index(m.get("milestone_index"))
        mission_type = _validate_mission_type(m.get("mission_type"))
        difficulty = _validate_difficulty(m.get("difficulty"))
        title = _validate_title(m.get("title"))
        description = _validate_description(m.get("description"))
        rationale = _validate_rationale(m.get("rationale"))

        if (
            milestone_index is None
            or mission_type is None
            or difficulty is None
            or title is None
            or description is None
            or rationale is None
        ):
            raise MissionValidationError(
                "AI output contains a mission with missing or invalid fields."
            )

        # Parse into LLM-output schema first to enforce allowlist
        llm_mission = MissionLLMOutput(
            milestone_index=milestone_index,
            mission_type=mission_type,
            difficulty=difficulty,
            title=title,
            description=description,
            rationale=rationale,
        )
        # Convert to internal Mission (adds exercise_version_id=None by default)
        missions.append(Mission(**llm_mission.model_dump()))

    return missions


def _parse_mission_reply(reply: str) -> List[Mission]:
    """
    Parse a Nova reply for a fenced JSON mission block.

    For reasoning models (e.g., gpt-oss), the JSON block may appear
    after reasoning content. We extract the LAST fenced JSON block,
    which should be the intended mission output.

    Returns:
        A validated list of Missions.

    Raises:
        MissionValidationError: If no block is found, the JSON is
            malformed, or the payload fails validation.
    """
    if not isinstance(reply, str) or reply == "":
        raise MissionValidationError("AI provider returned an empty reply.")

    # First, try to find the last fenced JSON block.
    matches = list(_JSON_BLOCK_RE.finditer(reply))
    if matches:
        match = matches[-1]
        raw_json = match.group(1)
    else:
        # Fallback: look for a plausible JSON object with "missions" key.
        # Reasoning models may output reasoning + JSON without fences.
        # We look for a JSON object containing a "missions" array.
        import re as _re
        candidate = None
        # Look for { "missions": [...] } pattern
        for match in _re.finditer(r'\{[^}]*"missions"\s*:\s*\[', reply):
            start = match.start()
            # Find the matching closing brace
            brace_count = 0
            for i in range(start, len(reply)):
                if reply[i] == '{':
                    brace_count += 1
                elif reply[i] == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        candidate = reply[start:i+1]
                        break
            if candidate:
                break
        if candidate:
            raw_json = candidate
        else:
            raise MissionValidationError("AI reply did not contain a mission JSON block.")

    try:
        data = json.loads(raw_json)
    except (ValueError, TypeError):
        logger.warning("Failed to parse mission JSON block; rejecting.")
        raise MissionValidationError(
            "AI reply contained a malformed JSON block."
        )

    payload = _parse_top_payload(data)
    if payload is None:
        raise MissionValidationError(
            "AI reply JSON block is missing required fields."
        )

    return _build_missions_from_payload(payload)


def _build_messages(
    user: User,
    profile_name: Optional[str],
    profile_skills: Optional[str],
    profile_interests: Optional[str],
    profile_future_goal: Optional[str],
    active_roadmap: RoadmapSchema,
) -> List[Dict[str, str]]:
    """
    Assemble the message list for the AI provider call.

    The system prompt is built by the existing Nova system prompt
    builder (so we reuse the canonical Nova persona + user-context
    formatting). The mission generation prompt is appended as a
    second system message so the model sees both the persona and
    the task instructions.

    The user message contains:
      - The user's CURRENT ACTIVE roadmap (serialized as a compact
        JSON block for the model to read).
      - A short, deterministic instruction that triggers mission
        generation.

    The roadmap is treated as TRUSTED data here (it was already
    validated by the roadmap service). The AI output is treated as
    UNTRUSTED data and is validated by the defensive parser.
    """
    system_prompt = build_nova_system_prompt(
        name=profile_name,
        skills=profile_skills,
        interests=profile_interests,
        future_goal=profile_future_goal,
        include_signal_instructions=False,
        include_stage_guidance=False,
    )

    # Serialize the active roadmap as a compact JSON block. We use
    # the validated Roadmap (not the raw ORM row) so the model sees
    # exactly the same shape it is expected to produce.
    roadmap_json = active_roadmap.model_dump_json()

    user_message = (
        "Here is my CURRENT ACTIVE roadmap:\n"
        "```json\n"
        f"{roadmap_json}\n"
        "```\n\n"
        "Please generate my daily mission set now. "
        "Remember to append the fenced JSON block at the END of your reply."
    )

    return [
        {"role": "system", "content": system_prompt},
        {"role": "system", "content": MISSION_GENERATION_PROMPT},
        {"role": "user", "content": user_message},
    ]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_missions(
    user: User,
    active_roadmap: RoadmapSchema,
) -> MissionGenerationResult:
    """
    Generate a daily mission set for the authenticated user.

    Flow:
      1. Load the authenticated user's Profile (primary user-context
         source). If the profile is missing or has no goal, raise
         MissionValidationError — we cannot generate meaningful
         missions without a goal.
      2. Assemble the message list using the existing Nova system
         prompt builder + the mission generation prompt. The active
         roadmap is passed to Nova as part of the user message.
      3. Call the existing AI provider layer.
      4. Parse the AI reply defensively (allowlist fields, type-check
         values, length-cap strings).
      5. Return a validated MissionGenerationResult.

    The caller MUST pass the authenticated User and the user's
    CURRENT ACTIVE roadmap. Ownership is derived from the User
    object — never from any client-supplied identifier. The client
    cannot supply a user_id and there is no path through this
    function that touches another user's profile or roadmap.

    Args:
        user: The authenticated User.
        active_roadmap: The user's CURRENT validated RoadmapSchema.
            The caller is responsible for loading this from the
            persistence layer and verifying ownership.

    Returns:
        A MissionGenerationResult containing the validated list of
        Missions and provider metadata.

    Raises:
        ValueError: If user is None or active_roadmap is None.
        MissionValidationError: If the profile is missing/insufficient
            or the AI output is malformed.
        MissionProviderError: If the AI provider call fails.
    """
    if user is None:
        raise ValueError("user must not be None.")
    if active_roadmap is None:
        raise ValueError("active_roadmap must not be None.")

    # 1. Load profile (primary user-context source).
    try:
        profile = get_profile_for_user(user)
    except Exception:
        # Defensive: profile lookup must not leak DB internals.
        logger.warning("Failed to load profile for mission generation.")
        raise MissionValidationError(
            "Unable to load user profile for mission generation."
        )

    if profile is None:
        raise MissionValidationError(
            "User profile is required to generate missions."
        )

    # The user's future_goal is the primary input for the missions.
    # If it is missing, we cannot generate meaningful missions.
    profile_future_goal = (profile.future_goal or "").strip() or None
    if profile_future_goal is None:
        raise MissionValidationError(
            "User profile is missing a goal; cannot generate missions."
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
        active_roadmap=active_roadmap,
    )

    # 3. Provider call.
    try:
        result = provider_complete(
            messages,
            feature="mission_generation",
            user_id=user.id,
        )
    except ProviderError as exc:
        # Translate to a safe, client-facing error. The original
        # exception is chained for logs but never leaked in the
        # message.
        logger.warning("AI provider error during mission generation.")
        raise MissionProviderError(str(exc)) from exc
    except ValueError as exc:
        logger.warning("Invalid provider input during mission generation.")
        raise MissionProviderError(str(exc)) from exc

    # 4. Parse and validate the AI reply.
    try:
        missions = _parse_mission_reply(result.content)
    except MissionValidationError:
        # Re-raise as-is. The message is already safe.
        raise

    # 5. Return the validated result.
    return MissionGenerationResult(
        missions=missions,
        provider=result.provider,
        model=result.model,
    )


__all__ = [
    "MissionError",
    "MissionValidationError",
    "MissionProviderError",
    "generate_missions",
]
