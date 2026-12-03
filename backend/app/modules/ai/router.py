"""
AI Router
---------
API endpoints for the AI module.

Endpoints:
- GET  /ai/health           -> AI module health (no auth). Does NOT call the provider.
- POST /ai/chat             -> Send a message to Nova (auth required).
- POST /ai/verify           -> Verify real-provider connectivity (auth required).
- GET  /ai/conversations    -> List user's conversations (auth required).
- GET  /ai/conversations/{id} -> Get a conversation with messages (auth required).
- PATCH /ai/conversations/{id} -> Update conversation title (auth required).
- DELETE /ai/conversations/{id} -> Delete a conversation (auth required).

All authenticated endpoints use the existing get_current_user dependency.
No client-supplied user_id is ever accepted.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Body, Depends, HTTPException, status

from app.core.dependencies import get_current_user, get_db
from app.core.rate_limiter import rate_limit_ai, rate_limit_general
from app.modules.ai.persistence import (
    delete_conversation,
    get_conversation,
    get_conversation_messages,
    get_user_conversations,
    update_conversation_title,
)
from app.modules.ai.providers import (
    ProviderAuthError,
    ProviderConfigError,
    ProviderError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    credentials_configured,
    get_config,
    get_mode,
    verify_real_provider,
)
from app.modules.ai.schemas import (
    AIHealthResponse,
    AIVerifyResponse,
    ChatRequest,
    ChatResponse,
)
from app.modules.ai.service import (
    AIServiceError,
    chat as chat_service,
    is_nova_ready,
    regenerate_last,
)
from app.modules.users.models import User


logger = logging.getLogger(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# Health (no auth, no provider call)
# ---------------------------------------------------------------------------

@router.get(
    "/health",
    response_model=AIHealthResponse,
    summary="AI module health check",
    dependencies=[Depends(rate_limit_general)],
)
def ai_health() -> AIHealthResponse:
    """
    Return the AI module's health status.

    Does NOT require authentication. Does NOT call any external provider.
    Does NOT reveal API keys.

    Semantics:
    - status: "ok" if the module is loaded.
    - mode: "mock" or "real" based on configuration + credentials.
    - credentials_configured: whether the relevant API key env var is set.
    """
    config = get_config()
    return AIHealthResponse(
        status="ok",
        mode=get_mode(),
        provider=config.provider,
        model=config.model,
        credentials_configured=credentials_configured(config.provider),
        nova_ready=is_nova_ready(),
    )


# ---------------------------------------------------------------------------
# Chat (auth required)
# ---------------------------------------------------------------------------

@router.post(
    "/chat",
    response_model=ChatResponse,
    summary="Send a message to Nova",
    dependencies=[Depends(rate_limit_ai)],
)
def ai_chat(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
) -> ChatResponse:
    """
    Send a message to Nova and receive a reply.

    Requires authentication. The user identity is derived from the
    JWT — clients cannot impersonate other users.
    """
    try:
        outcome = chat_service(
            user=current_user,
            message=payload.message,
            conversation_id=payload.conversation_id,
        )
    except ValueError as exc:
        # Validation errors -> 400.
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )
    except AIServiceError as exc:
        # Provider / service errors -> 503.
        logger.warning("AI service error: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI service is temporarily unavailable.",
        )
    except Exception as exc:
        # Log full traceback for debugging
        logger.error("AI chat unhandled error: %s", traceback.format_exc())
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error. Please try again later.",
        )

    return ChatResponse(
        conversation_id=outcome.conversation_id,
        reply=outcome.reply,
        provider=outcome.provider,
        model=outcome.model,
    )


# ---------------------------------------------------------------------------
# Regenerate (auth required)
# ---------------------------------------------------------------------------

@router.post(
    "/chat/{conversation_id}/regenerate",
    response_model=ChatResponse,
    summary="Regenerate the assistant's last reply",
    dependencies=[Depends(rate_limit_ai)],
)
def ai_regenerate(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
) -> ChatResponse:
    """
    Regenerate the assistant's reply to the last user message in a conversation.

    Requires authentication. The user identity is derived from the JWT.
    The conversation must belong to the authenticated user.
    The conversation's last message must be from the assistant.
    The new reply replaces the previous assistant message.
    """
    try:
        outcome = regenerate_last(
            user=current_user,
            conversation_id=conversation_id,
        )
    except ValueError as exc:
        # Validation errors -> 400.
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )
    except AIServiceError as exc:
        # Provider / service errors -> 503.
        logger.warning("AI regenerate service error: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI service is temporarily unavailable.",
        )

    return ChatResponse(
        conversation_id=outcome.conversation_id,
        reply=outcome.reply,
        provider=outcome.provider,
        model=outcome.model,
    )


# ---------------------------------------------------------------------------
# Conversations (auth required)
# ---------------------------------------------------------------------------

@router.get(
    "/conversations",
    summary="List user's conversations",
    dependencies=[Depends(rate_limit_general)],
)
def list_conversations(
    current_user: User = Depends(get_current_user),
    limit: int = 50,
):
    """
    List all conversations for the authenticated user.

    Returns conversations ordered by most recent first.
    """
    db = next(get_db())
    try:
        conversations = get_user_conversations(db, current_user, limit)
        return [
            {
                "id": c.id,
                "title": c.title,
                "created_at": c.created_at.isoformat() if c.created_at else None,
                "updated_at": c.updated_at.isoformat() if c.updated_at else None,
            }
            for c in conversations
        ]
    finally:
        db.close()


@router.get(
    "/conversations/{conversation_id}",
    summary="Get a conversation with its messages",
    dependencies=[Depends(rate_limit_general)],
)
def get_conversation_detail(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
):
    """
    Get a conversation with all its messages.

    Returns the conversation and its messages in chronological order.
    """
    db = next(get_db())
    try:
        conversation = get_conversation(db, current_user, conversation_id)
        if conversation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found.",
            )

        messages = get_conversation_messages(db, current_user, conversation_id)
        return {
            "id": conversation.id,
            "title": conversation.title,
            "created_at": conversation.created_at.isoformat() if conversation.created_at else None,
            "updated_at": conversation.updated_at.isoformat() if conversation.updated_at else None,
            "messages": [
                {
                    "id": m.id,
                    "role": m.role,
                    "content": m.content,
                    "created_at": m.created_at.isoformat() if m.created_at else None,
                }
                for m in messages
            ],
        }
    finally:
        db.close()


@router.patch(
    "/conversations/{conversation_id}",
    summary="Update conversation title",
    dependencies=[Depends(rate_limit_general)],
)
def update_conversation_title_endpoint(
    conversation_id: int,
    title: str = Body(..., embed=True),
    current_user: User = Depends(get_current_user),
):
    """
    Update a conversation's title.
    """
    db = next(get_db())
    try:
        conversation = update_conversation_title(db, current_user, conversation_id, title)
        if conversation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found.",
            )
        return {
            "id": conversation.id,
            "title": conversation.title,
            "updated_at": conversation.updated_at.isoformat() if conversation.updated_at else None,
        }
    finally:
        db.close()


@router.delete(
    "/conversations/{conversation_id}",
    summary="Delete a conversation",
)
def delete_conversation_endpoint(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
):
    """
    Delete a conversation and all its messages.
    """
    db = next(get_db())
    try:
        deleted = delete_conversation(db, current_user, conversation_id)
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found.",
            )
        return {"success": True}
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Verify (auth required, makes a real provider probe call)
# ---------------------------------------------------------------------------

@router.post(
    "/verify",
    response_model=AIVerifyResponse,
    summary="Verify real AI provider connectivity",
    dependencies=[Depends(rate_limit_ai)],
)
def ai_verify(
    current_user: User = Depends(get_current_user),  # noqa: ARG001
) -> AIVerifyResponse:
    """
    Verify that the configured real AI provider is reachable and that
    credentials are valid.

    Requires authentication. Makes a tiny probe call (max 5 tokens) to
    the configured real provider. Does NOT leak API keys, stack traces,
    or provider internals to the client.

    Returns:
    - status="ok" with a short reply snippet on success.
    - status="error" with a generic error category on failure.

    If the system is in mock mode or credentials are missing, returns
    status="error" with error="not_configured" and HTTP 400.
    """
    config = get_config()

    # If we're in mock mode or missing credentials, do NOT call any provider.
    if config.provider == "mock" or not credentials_configured(config.provider):
        return AIVerifyResponse(
            status="error",
            mode="mock",
            provider=config.provider,
            model=config.model,
            reply=None,
            error="not_configured",
        )

    try:
        result = verify_real_provider(config, user_id=current_user.id)
    except ProviderConfigError as exc:
        return AIVerifyResponse(
            status="error",
            mode="real",
            provider=config.provider,
            model=config.model,
            reply=None,
            error="not_configured",
        )
    except ProviderAuthError:
        return AIVerifyResponse(
            status="error",
            mode="real",
            provider=config.provider,
            model=config.model,
            reply=None,
            error="auth_failed",
        )
    except ProviderRateLimitError:
        return AIVerifyResponse(
            status="error",
            mode="real",
            provider=config.provider,
            model=config.model,
            reply=None,
            error="rate_limited",
        )
    except ProviderTimeoutError:
        return AIVerifyResponse(
            status="error",
            mode="real",
            provider=config.provider,
            model=config.model,
            reply=None,
            error="timeout",
        )
    except ProviderUnavailableError:
        return AIVerifyResponse(
            status="error",
            mode="real",
            provider=config.provider,
            model=config.model,
            reply=None,
            error="unavailable",
        )
    except ProviderResponseError:
        return AIVerifyResponse(
            status="error",
            mode="real",
            provider=config.provider,
            model=config.model,
            reply=None,
            error="malformed_response",
        )
    except ProviderError:
        # Generic provider error — never leak the original message.
        return AIVerifyResponse(
            status="error",
            mode="real",
            provider=config.provider,
            model=config.model,
            reply=None,
            error="provider_error",
        )
    except Exception:
        # Catch-all: never leak internals.
        logger.exception("Unexpected error during AI provider verification.")
        return AIVerifyResponse(
            status="error",
            mode="real",
            provider=config.provider,
            model=config.model,
            reply=None,
            error="internal_error",
        )

    # Truncate the reply to a safe length.
    snippet = (result.content or "").strip()[:200]

    return AIVerifyResponse(
        status="ok",
        mode="real",
        provider=result.provider,
        model=result.model,
        reply=snippet,
        error=None,
    )
