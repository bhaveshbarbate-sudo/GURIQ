"""
AI Router
---------
API endpoints for the AI module.

Endpoints:
- GET  /ai/health   -> AI module health (no auth). Does NOT call the provider.
- POST /ai/chat     -> Send a message to Nova (auth required).
- POST /ai/verify   -> Verify real-provider connectivity (auth required).
                        Makes a tiny probe call to the configured real provider.

All authenticated endpoints use the existing get_current_user dependency.
No client-supplied user_id is ever accepted.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.dependencies import get_current_user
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

    return ChatResponse(
        conversation_id=outcome.conversation_id,
        reply=outcome.reply,
        provider=outcome.provider,
        model=outcome.model,
    )


# ---------------------------------------------------------------------------
# Verify (auth required, makes a real provider probe call)
# ---------------------------------------------------------------------------

@router.post(
    "/verify",
    response_model=AIVerifyResponse,
    summary="Verify real AI provider connectivity",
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
        result = verify_real_provider(config)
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
