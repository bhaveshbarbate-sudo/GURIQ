"""
AI Reasoning Layer
------------------
Assembles the final message list sent to the provider.

Responsibilities:
- Prepend the Nova system prompt (personalized with user context).
- Append the conversation history (if any).
- Append the current user message.
- Enforce a hard cap on total messages to bound provider payloads.

This module is pure: it does not call any provider or database.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from app.modules.ai.context import UserContext
from app.modules.ai.nova import build_nova_system_prompt


# Maximum total messages (system + history + current) sent to the provider.
MAX_TOTAL_MESSAGES = 30


@dataclass
class OnboardingContext:
    """
    Onboarding context for the AI reasoning layer.

    This is a pure data carrier. It is populated by the AI service
    ONLY when the supplied conversation_id matches the authenticated
    user's onboarding conversation_id. It is NEVER populated from
    client-supplied data.

    Fields:
    - is_onboarding: True if this conversation is an onboarding conversation.
    - status: Onboarding lifecycle status (not_started / in_progress / completed).
    - current_stage: Current discovery stage (identity / goal / learning_profile).
                     May be None when status is not_started.
    """

    is_onboarding: bool
    status: Optional[str] = None
    current_stage: Optional[str] = None


def _build_onboarding_section(onboarding: OnboardingContext) -> str:
    """
    Build the onboarding context section appended to the system prompt.

    Returns an empty string when the conversation is not an onboarding
    conversation. Otherwise returns a clearly delimited block describing
    the onboarding state so Nova can adapt its behavior.
    """
    if not onboarding or not onboarding.is_onboarding:
        return ""

    lines = ["Onboarding Context:"]
    lines.append("- This conversation is an onboarding conversation.")
    lines.append(f"- Onboarding status: {onboarding.status or 'unknown'}")
    if onboarding.current_stage:
        lines.append(f"- Current stage: {onboarding.current_stage}")
    else:
        lines.append("- Current stage: (not yet started)")
    lines.append(
        "- Guide the user through the current stage. Do not advance stages automatically."
    )
    return "\n".join(lines)


def assemble_messages(
    user_context: UserContext,
    history: Optional[List[dict]],
    user_message: str,
    onboarding: Optional[OnboardingContext] = None,
) -> List[dict]:
    """
    Assemble the message list for a provider call.

    Structure:
      1. System message (Nova persona + user context + optional onboarding context).
      2. Conversation history (most recent first if truncated).
      3. Current user message.

    Args:
        user_context: The loaded user context.
        history: Optional prior messages for this conversation.
        user_message: The current user message.
        onboarding: Optional onboarding context. When provided and
            is_onboarding is True, an "Onboarding Context" section is
            appended to the system prompt so Nova can adapt its
            behavior, and the per-stage conversational guidance is
            included so Nova knows what each stage needs. When None
            or is_onboarding is False, the system prompt is unchanged
            from the normal Nova persona.

    Returns:
        A list of {"role", "content"} dicts ready for the provider.
    """
    if user_context is None:
        raise ValueError("user_context must not be None.")
    if not isinstance(user_message, str) or user_message.strip() == "":
        raise ValueError("user_message must be a non-empty string.")

    is_onboarding = bool(onboarding and onboarding.is_onboarding)

    system_prompt = build_nova_system_prompt(
        name=user_context.name,
        skills=user_context.skills,
        interests=user_context.interests,
        future_goal=user_context.future_goal,
        skills_practiced=user_context.skills_practiced,
        growth_score=user_context.growth_score,
        level=user_context.level,
        include_signal_instructions=is_onboarding,
        include_stage_guidance=is_onboarding,
    )

    onboarding_section = _build_onboarding_section(
        onboarding or OnboardingContext(is_onboarding=False)
    )
    if onboarding_section:
        system_prompt = system_prompt + "\n\n" + onboarding_section

    messages: List[dict] = [
        {"role": "system", "content": system_prompt},
    ]

    if history:
        # Only include well-formed entries.
        for m in history:
            if (
                isinstance(m, dict)
                and isinstance(m.get("role"), str)
                and isinstance(m.get("content"), str)
                and m["role"] in {"user", "assistant", "system"}
            ):
                messages.append({"role": m["role"], "content": m["content"]})

    messages.append({"role": "user", "content": user_message})

    # Trim to the most recent MAX_TOTAL_MESSAGES, always keeping the
    # system prompt at index 0.
    if len(messages) > MAX_TOTAL_MESSAGES:
        system_msg = messages[0]
        tail = messages[-(MAX_TOTAL_MESSAGES - 1):]
        messages = [system_msg] + tail

    return messages
