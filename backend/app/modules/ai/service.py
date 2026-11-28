"""
AI Service
----------
Service-layer orchestration for the AI module.

Responsibilities:
- Load user context.
- Retrieve / create conversation memory (database-backed).
- Detect whether the conversation is the authenticated user's
  onboarding conversation and, if so, load onboarding context.
- Assemble the message list via the reasoning layer.
- Call the provider via the providers module.
- Persist the exchange back into database.
- Return a structured result to the router.

This module does NOT:
- Define API endpoints.
- Accept a user_id from the client.
- Log API keys or full prompts.
- Implement automatic stage advancement directly (delegated to
  app.modules.onboarding.intelligence).
- Implement AI profile extraction directly (delegated to
  app.modules.ai.extraction).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

from app.database.session import get_user_scoped_session
from app.modules.ai.context import load_user_context
from app.modules.ai import extraction
from app.modules.ai.persistence import (
    append_message,
    get_conversation,
    get_conversation_messages,
    get_or_create_conversation,
)
from app.modules.ai.providers import (
    ProviderError,
    complete as provider_complete,
    get_config,
)
from app.modules.ai.reasoning import OnboardingContext, assemble_messages
from app.modules.onboarding import intelligence
from app.modules.onboarding.service import (
    OnboardingPersistenceError,
    get_state_for_user,
)
from app.modules.users.models import User


logger = logging.getLogger(__name__)


@dataclass
class ChatOutcome:
    """Result of a chat service call."""

    conversation_id: str
    reply: str
    provider: str
    model: str


class AIServiceError(Exception):
    """Raised when the AI service fails."""


def _resolve_onboarding_context(
    user: User,
    conversation_id: Optional[str],
) -> OnboardingContext:
    """
    Resolve whether the given conversation is the authenticated user's
    onboarding conversation.

    Ownership rule:
    - The supplied conversation_id is matched ONLY against the
      authenticated user's own OnboardingState.conversation_id.
    - The client cannot supply a user_id. Ownership is always derived
      from the authenticated User.
    - If the user has no onboarding state, or the conversation_id does
      not match, the conversation is treated as a normal (non-onboarding)
      conversation and no onboarding context is injected.

    Args:
        user: The authenticated User.
        conversation_id: The conversation ID supplied by the client
            (may be None for a new conversation).

    Returns:
        An OnboardingContext. is_onboarding is True only when the
        conversation_id matches the user's own onboarding conversation_id.
    """
    if not conversation_id or not isinstance(conversation_id, str):
        return OnboardingContext(is_onboarding=False)

    try:
        state = get_state_for_user(user)
    except OnboardingPersistenceError:
        # Onboarding state is unavailable; treat as non-onboarding.
        # Do not leak DB internals.
        logger.warning("Onboarding state unavailable while resolving AI context.")
        return OnboardingContext(is_onboarding=False)
    except Exception:
        # Defensive: any unexpected error must not break the chat flow.
        logger.warning("Unexpected error resolving onboarding context.")
        return OnboardingContext(is_onboarding=False)

    if state is None:
        return OnboardingContext(is_onboarding=False)

    if state.conversation_id and state.conversation_id == conversation_id:
        return OnboardingContext(
            is_onboarding=True,
            status=state.status,
            current_stage=state.current_stage,
        )

    return OnboardingContext(is_onboarding=False)


def chat(user: User, message: str, conversation_id: Optional[str] = None) -> ChatOutcome:
    """
    Process a chat message from the authenticated user.

    Flow:
      1. Load user context (profile-based personalization).
      2. Resolve or create a conversation ID (database-backed).
      3. Resolve onboarding context (if the conversation is the user's
         own onboarding conversation).
      4. Retrieve prior history from database.
      5. Assemble the message list (system + history + user).
      6. Call the provider.
      6.5. Onboarding signal extraction (Phase 2.2) — only when this
           is the user's own onboarding conversation.
      6.6. Onboarding stage intelligence (Phase 2.3) — only when this
           is the user's own onboarding conversation. Evaluates whether
           the current stage has gathered sufficient information and,
           if so, advances the existing onboarding state machine.
      7. Persist the exchange in database.
      8. Return the outcome.

    Args:
        user: The authenticated User.
        message: The user's message.
        conversation_id: Optional existing conversation ID.

    Returns:
        A ChatOutcome with the reply and metadata.

    Raises:
        ValueError: If user or message is invalid.
        AIServiceError: If the provider call fails.
    """
    if user is None:
        raise ValueError("user must not be None.")
    if not isinstance(message, str) or message.strip() == "":
        raise ValueError("message must be a non-empty string.")

    # Get database session with RLS context for this user
    db = get_user_scoped_session(user.id)

    try:
        # 1. User context.
        user_context = load_user_context(user)

        # 2. Conversation ID (database-backed).
        # Convert string conversation_id to int if provided
        conv_id_int = None
        if conversation_id:
            if not isinstance(conversation_id, str) or conversation_id == "":
                raise ValueError("conversation_id must be a non-empty string when provided.")
            try:
                conv_id_int = int(conversation_id)
            except ValueError:
                raise ValueError("conversation_id must be a valid integer.")

        conversation = get_or_create_conversation(db, user, conv_id_int)
        conv_id = str(conversation.id)

        # 3. Onboarding context (only when the conversation matches the
        #    authenticated user's own onboarding conversation).
        onboarding = _resolve_onboarding_context(user, conv_id)

        # 4. History from database.
        history_messages = get_conversation_messages(db, user, conversation.id)
        history = [{"role": m.role, "content": m.content} for m in history_messages]

        # 5. Assemble messages.
        messages = assemble_messages(
            user_context=user_context,
            history=history,
            user_message=message,
            onboarding=onboarding,
        )

        # 6. Provider call.
        try:
            # Feature label for token usage tracking. Onboarding conversations
            # use a distinct label so we can measure onboarding token cost
            # separately from regular Nova chat.
            feature = "nova_chat_onboarding" if (onboarding and onboarding.is_onboarding) else "nova_chat"
            import traceback
            try:
                logger.info(f"AI service: calling provider_complete, feature={feature}, user_id={user.id}, messages_count={len(messages)}")
                result = provider_complete(
                    messages,
                    feature=feature,
                    user_id=user.id,
                )
                logger.info(f"AI service: provider_complete succeeded, feature={feature}, provider={result.provider}, model={result.model}")
            except Exception as exc:
                logger.error(f"AI service provider_complete failed: {exc}")
                logger.error(traceback.format_exc())
                raise
        except ProviderError as exc:
            raise AIServiceError(str(exc)) from exc
        except ValueError as exc:
            raise AIServiceError(str(exc)) from exc

        logger.info(f"AI service: after provider_complete, reply length={len(result.content) if result.content else 0}")

        # 6.5. Onboarding signal extraction (Phase 2.2).
        # Only runs when this conversation is the authenticated user's own
        # onboarding conversation (ownership gate enforced above). The
        # extraction module is fully defensive: any error is caught and
        # logged, and the chat flow always succeeds. The cleaned reply
        # (with the JSON block stripped) is what we persist and return.
        reply_text = result.content
        if onboarding and onboarding.is_onboarding:
            try:
                _signals, reply_text = extraction.extract_and_apply(
                    user=user,
                    reply=result.content,
                )
            except Exception:
                # Defensive: extraction must never break the chat flow.
                logger.warning("Unexpected error during onboarding signal extraction.")
                reply_text = result.content

            # 6.6. Onboarding stage intelligence (Phase 2.3).
            # Only runs when this conversation is the authenticated user's
            # own onboarding conversation. The intelligence module reads
            # the user's Profile (populated by extraction above) and, if
            # the current stage has gathered sufficient information,
            # advances the existing onboarding state machine via the
            # existing onboarding service. It is fully defensive: any
            # error is caught and logged, and the chat flow always
            # succeeds. The state machine is never corrupted by an
            # intelligence failure.
            try:
                intelligence.evaluate_and_advance(user)
            except Exception:
                logger.warning("Unexpected error during onboarding intelligence.")

        # 7. Persist exchange in database.
        try:
            append_message(db, user, conversation.id, "user", message)
            append_message(db, user, conversation.id, "assistant", reply_text)
            logger.info(f"AI service: messages persisted successfully for conversation {conversation.id}")
        except Exception:
            # Database write failures should not break the response.
            logger.warning("Failed to persist AI conversation to database.")

        # 8. Return outcome.
        return ChatOutcome(
            conversation_id=conv_id,
            reply=reply_text,
            provider=result.provider,
            model=result.model,
        )
    finally:
        db.close()


def is_nova_ready() -> bool:
    """
    Return whether Nova is initialized and ready to serve requests.

    Nova is considered ready when:
    - The provider config can be loaded.
    - The database is accessible.

    Returns:
        True if Nova is ready.
    """
    try:
        get_config()
        # Use engine directly for health check (no RLS context needed)
        from app.database.connection import engine
        from sqlalchemy import text
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def regenerate_last(user: User, conversation_id: int) -> ChatOutcome:
    """
    Regenerate the assistant's reply to the last user message in a conversation.

    Steps:
        1. Load conversation and verify ownership.
        2. Retrieve messages (chronological).
        3. Ensure the last message is from the assistant; if not, raise ValueError.
        4. Identify the last user message (the message immediately preceding the
           assistant message, or search backwards for a user message).
        5. Build history from all messages before that last user message.
        6. Load user context (profile-based personalization).
        7. Resolve onboarding context (if the conversation is the user's own
           onboarding conversation). We need this for signal extraction and
           stage intelligence later.
        8. Assemble messages for the provider: user context + history + user message.
        9. Call the AI provider to get a new assistant reply.
        10. Apply onboarding signal extraction and stage intelligence if the
           conversation is an onboarding conversation.
        11. Delete the last assistant message.
        12. Persist the new assistant message with the regenerated reply.
        13. Return the outcome (conversation ID, new reply, provider, model).

    This function does NOT add a new user message; it replaces the existing
    assistant message with a new generation based on the same conversation
    history up to the last user input.

    Args:
        user: The authenticated User.
        conversation_id: The conversation ID.

    Returns:
        A ChatOutcome with the regenerated reply and metadata.

    Raises:
        ValueError: If the conversation has no messages or the last message is
                    not from the assistant.
        AIServiceError: If the provider call fails.
    """
    # Get database session with RLS context for this user
    db = get_user_scoped_session(user.id)

    try:
        # 1. Load conversation and verify ownership.
        conversation = get_conversation(db, user, conversation_id)
        if conversation is None:
            raise ValueError("Conversation not found or access denied.")

        # 2. Retrieve messages (chronological).
        messages = get_conversation_messages(db, user, conversation.id)
        if not messages:
            raise ValueError("Conversation has no messages.")

        # 3. Ensure the last message is from the assistant.
        last_message = messages[-1]
        if last_message.role != "assistant":
            raise ValueError("Last message is not from the assistant; nothing to regenerate.")

        # 4. Identify the last user message (search backwards from the end).
        last_user_idx = None
        for i in range(len(messages) - 2, -1, -1):  # start from second-last, go to 0
            if messages[i].role == "user":
                last_user_idx = i
                break
        if last_user_idx is None:
            raise ValueError("No user message found in conversation.")

        # The user message we will use as the latest input.
        last_user_message = messages[last_user_idx]

        # 5. Build history from all messages before that last user message.
        history_before_user = messages[:last_user_idx]

        # 6. Load user context (profile-based personalization).
        user_context = load_user_context(user)

        # 7. Resolve onboarding context (if the conversation is the user's own
        #    onboarding conversation). We need this for signal extraction and
        #    stage intelligence later.
        onboarding = _resolve_onboarding_context(user, str(conversation.id))

        # 8. Assemble messages for the provider: user context + history + user message.
        messages_for_provider = assemble_messages(
            user_context=user_context,
            history=[{"role": m.role, "content": m.content} for m in history_before_user],
            user_message=last_user_message.content,
            onboarding=onboarding,
        )

        # 9. Provider call.
        try:
            # Feature label for token usage tracking.
            feature = "nova_chat_onboarding" if (onboarding and onboarding.is_onboarding) else "nova_chat"
            result = provider_complete(
                messages_for_provider,
                feature=feature,
                user_id=user.id,
            )
        except ProviderError as exc:
            raise AIServiceError(str(exc)) from exc
        except ValueError as exc:
            raise AIServiceError(str(exc)) from exc

        reply_text = result.content

        # 10. Onboarding signal extraction (Phase 2.2).
        if onboarding and onboarding.is_onboarding:
            try:
                _signals, reply_text = extraction.extract_and_apply(
                    user=user,
                    reply=reply_text,
                )
            except Exception:
                logger.warning("Unexpected error during onboarding signal extraction.")
                reply_text = result.content

            # 11. Onboarding stage intelligence (Phase 2.3).
            try:
                intelligence.evaluate_and_advance(user)
            except Exception:
                logger.warning("Unexpected error during onboarding intelligence.")

        # 12. Delete the last assistant message.
        # We need to delete the message object we identified earlier.
        db.delete(last_message)
        db.commit()

        # 13. Persist the new assistant message.
        new_assistant_msg = append_message(
            db,
            user,
            conversation.id,
            "assistant",
            reply_text,
        )
        if new_assistant_msg is None:
            # This should not happen because we just verified ownership and
            # the conversation still exists.
            raise AIServiceError("Failed to persist regenerated assistant message.")

        # 14. Return outcome.
        return ChatOutcome(
            conversation_id=str(conversation.id),
            reply=new_assistant_msg.content,
            provider=result.provider,
            model=result.model,
        )
    finally:
        db.close()
