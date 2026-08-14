"""
Onboarding Signal Extraction
----------------------------
Server-side, defensive extraction of structured onboarding signals
from Nova's reply text.

Design:
- Nova is instructed (via the system prompt) to optionally append a
  fenced JSON block to its reply when it has extracted useful signals.
- This module parses that block in isolation, validates every field
  against a strict allowlist, and returns a `Signals` dataclass with
  per-field `apply_*` flags.
- Persistence is delegated to the existing `upsert_profile_for_user`
  service, which already enforces ownership and the
  "omitted vs null" semantics.

Security:
- The parser NEVER trusts field names beyond the allowlist.
- The parser NEVER trusts types beyond str / int.
- The parser NEVER trusts values longer than the DB column limits.
- The parser NEVER executes or evaluates anything from the reply.
- The user-visible reply is the original reply with the JSON block
  stripped, so the client never sees internal extraction data.
- Extraction is ONLY triggered when the conversation is the
  authenticated user's own onboarding conversation (ownership gate
  enforced by the AI service before this module is called).

Failure isolation:
- Any exception raised by parsing, validation, or persistence is
  caught and logged. The chat flow always succeeds.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Optional, Tuple

from app.modules.users.models import User
from app.modules.users.service import upsert_profile_for_user


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Limits (mirror the Profile model / ProfileUpdate schema)
# ---------------------------------------------------------------------------

MAX_NAME_LEN = 100          # Profile.name VARCHAR(100)
MAX_AGE = 150               # ProfileUpdate.age le=150
MIN_AGE = 0                 # ProfileUpdate.age ge=0
MAX_TEXT_LEN = 2000         # Defensive cap for free-text fields


# ---------------------------------------------------------------------------
# Signals dataclass
# ---------------------------------------------------------------------------

@dataclass
class Signals:
    """
    Validated onboarding signals extracted from Nova's reply.

    Each field has a corresponding `apply_*` flag. The persistence
    layer only writes fields whose `apply_*` is True. This lets us
    distinguish "field omitted" (apply_* = False) from "field set to
    null" (apply_* = True with value None), so that explicit clears
    are honored.

    Fields:
    - name         : Display name (str, optional).
    - age          : Age in years (int, optional).
    - skills       : Free-text skills (str, optional).
    - interests    : Free-text interests (str, optional).
    - future_goal  : Free-text future goal (str, optional).
    """

    name: Optional[str] = None
    age: Optional[int] = None
    skills: Optional[str] = None
    interests: Optional[str] = None
    future_goal: Optional[str] = None

    apply_name: bool = False
    apply_age: bool = False
    apply_skills: bool = False
    apply_interests: bool = False
    apply_future_goal: bool = False

    def is_empty(self) -> bool:
        """Return True if no field is marked for application."""
        return not (
            self.apply_name
            or self.apply_age
            or self.apply_skills
            or self.apply_interests
            or self.apply_future_goal
        )


# ---------------------------------------------------------------------------
# JSON block detection
# ---------------------------------------------------------------------------

# Matches a fenced JSON block at the end of the reply:
#   ```json
#   {"signals": {...}}
#   ```
# The block is matched non-greedily and case-insensitively on the
# language tag. We anchor it to the END of the reply so we don't
# accidentally strip a JSON-looking snippet that the user might see
# in the middle of a normal reply.
_JSON_BLOCK_RE = re.compile(
    r"```(?:json|JSON)?\s*\n(\{.*?\})\s*```\s*\Z",
    re.DOTALL,
)

# Allowlist of signal field names. Anything else is silently dropped.
_ALLOWED_FIELDS = frozenset({"name", "age", "skills", "interests", "future_goal"})


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

def _strip_json_block(reply: str) -> str:
    """
    Remove a trailing fenced JSON block from the reply.

    If no block is found, the reply is returned unchanged.
    """
    if not isinstance(reply, str):
        return ""
    return _JSON_BLOCK_RE.sub("", reply).rstrip()


def _coerce_str(value) -> Optional[str]:
    """Coerce a value to a stripped string, or None if not possible."""
    if not isinstance(value, str):
        return None
    s = value.strip()
    if s == "":
        return None
    return s


def _coerce_int(value) -> Optional[int]:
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


def _validate_name(value) -> Optional[str]:
    s = _coerce_str(value)
    if s is None:
        return None
    if len(s) > MAX_NAME_LEN:
        s = s[:MAX_NAME_LEN]
    return s


def _validate_age(value) -> Optional[int]:
    n = _coerce_int(value)
    if n is None:
        return None
    if n < MIN_AGE or n > MAX_AGE:
        return None
    return n


def _validate_text(value) -> Optional[str]:
    s = _coerce_str(value)
    if s is None:
        return None
    if len(s) > MAX_TEXT_LEN:
        s = s[:MAX_TEXT_LEN]
    return s


def parse_signals(reply: str) -> Tuple[Signals, str]:
    """
    Parse a Nova reply for a trailing fenced JSON signals block.

    Returns:
        A tuple of (Signals, cleaned_reply).
        - Signals: validated signals with apply_* flags. Empty if no
          block was found or the block was malformed.
        - cleaned_reply: the reply with the JSON block stripped.
          If no block was found, this equals the input reply.

    The parser is defensive:
    - Malformed JSON is silently ignored.
    - Unknown fields are silently dropped.
    - Invalid values are silently dropped (the field is not applied).
    - Empty strings are treated as "no signal" (not applied).
    """
    if not isinstance(reply, str) or reply == "":
        return Signals(), reply or ""

    cleaned = _strip_json_block(reply)

    match = _JSON_BLOCK_RE.search(reply)
    if match is None:
        return Signals(), reply

    raw_json = match.group(1)
    try:
        data = json.loads(raw_json)
    except (ValueError, TypeError):
        logger.warning("Failed to parse signals JSON block; ignoring.")
        return Signals(), cleaned

    if not isinstance(data, dict):
        return Signals(), cleaned

    signals_obj = data.get("signals")
    if not isinstance(signals_obj, dict):
        return Signals(), cleaned

    signals = Signals()

    # name
    if "name" in signals_obj:
        v = _validate_name(signals_obj["name"])
        if v is not None:
            signals.name = v
            signals.apply_name = True

    # age
    if "age" in signals_obj:
        v = _validate_age(signals_obj["age"])
        if v is not None:
            signals.age = v
            signals.apply_age = True

    # skills
    if "skills" in signals_obj:
        v = _validate_text(signals_obj["skills"])
        if v is not None:
            signals.skills = v
            signals.apply_skills = True

    # interests
    if "interests" in signals_obj:
        v = _validate_text(signals_obj["interests"])
        if v is not None:
            signals.interests = v
            signals.apply_interests = True

    # future_goal
    if "future_goal" in signals_obj:
        v = _validate_text(signals_obj["future_goal"])
        if v is not None:
            signals.future_goal = v
            signals.apply_future_goal = True

    return signals, cleaned


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def apply_signals_to_profile(user: User, signals: Signals) -> bool:
    """
    Persist validated signals to the authenticated user's Profile.

    Ownership is enforced by `upsert_profile_for_user`, which always
    scopes the operation to `user.id`. The client cannot supply a
    user_id and there is no path through this function that touches
    another user's profile.

    Behavior:
    - Only fields with `apply_* = True` are written.
    - Fields with `apply_* = False` are left unchanged on the profile.
    - Existing profile data is preserved unless the AI explicitly
      provides a non-empty value for that field.

    Args:
        user: The authenticated User.
        signals: The validated signals to apply.

    Returns:
        True if any field was applied, False otherwise.
    """
    if user is None:
        return False
    if signals is None or signals.is_empty():
        return False

    try:
        upsert_profile_for_user(
            user=user,
            name=signals.name,
            age=signals.age,
            skills=signals.skills,
            interests=signals.interests,
            future_goal=signals.future_goal,
            apply_name=signals.apply_name,
            apply_age=signals.apply_age,
            apply_skills=signals.apply_skills,
            apply_interests=signals.apply_interests,
            apply_future_goal=signals.apply_future_goal,
        )
        return True
    except Exception:
        # Defensive: never let persistence errors break the chat flow.
        logger.warning("Failed to persist onboarding signals to profile.")
        return False


# ---------------------------------------------------------------------------
# Convenience entry point
# ---------------------------------------------------------------------------

def extract_and_apply(user: User, reply: str) -> Tuple[Signals, str]:
    """
    Parse signals from a Nova reply and persist them to the user's profile.

    This is the single entry point used by the AI service. It is
    fully defensive: any error is caught and logged, and the original
    reply is returned unchanged on failure.

    Args:
        user: The authenticated User.
        reply: Nova's reply text.

    Returns:
        A tuple of (Signals, cleaned_reply).
        - Signals: the validated signals that were applied (or empty).
        - cleaned_reply: the reply with the JSON block stripped.
    """
    try:
        signals, cleaned = parse_signals(reply)
    except Exception:
        logger.warning("Unexpected error parsing onboarding signals.")
        return Signals(), reply or ""

    if not signals.is_empty():
        apply_signals_to_profile(user, signals)

    return signals, cleaned
