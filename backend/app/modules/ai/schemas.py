"""
AI Module Schemas
-----------------
Pydantic models for AI request/response validation.

All schemas are intentionally strict:
- Messages have a maximum length to prevent abuse.
- Conversation IDs are optional (new conversations are created if omitted).
- Responses never include raw provider internals or API keys.
"""

from typing import List, Optional
from pydantic import BaseModel, Field, field_validator


# Maximum allowed message length (characters). Prevents abuse and
# keeps payloads bounded for provider calls.
MAX_MESSAGE_LENGTH = 4000


class ChatMessage(BaseModel):
    """A single message in a conversation."""

    role: str = Field(
        ...,
        description="The role of the message author. One of: 'user', 'assistant', 'system'.",
    )
    content: str = Field(
        ...,
        description="The message content.",
        max_length=MAX_MESSAGE_LENGTH,
    )

    @field_validator("role")
    @classmethod
    def _validate_role(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("role must be a string.")
        normalized = v.strip().lower()
        if normalized not in {"user", "assistant", "system"}:
            raise ValueError("role must be one of: user, assistant, system.")
        return normalized

    @field_validator("content")
    @classmethod
    def _validate_content(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("content must be a string.")
        stripped = v.strip()
        if stripped == "":
            raise ValueError("content must not be empty.")
        return v


class ChatRequest(BaseModel):
    """Request body for POST /ai/chat."""

    message: str = Field(
        ...,
        description="The user's message to Nova.",
        max_length=MAX_MESSAGE_LENGTH,
    )
    conversation_id: Optional[str] = Field(
        default=None,
        description="Optional conversation ID for continuing a thread.",
        max_length=128,
    )

    @field_validator("message")
    @classmethod
    def _validate_message(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("message must be a string.")
        if v.strip() == "":
            raise ValueError("message must not be empty.")
        return v


class ChatResponse(BaseModel):
    """Response body for POST /ai/chat."""

    conversation_id: str = Field(
        ...,
        description="The conversation ID (new or existing).",
    )
    reply: str = Field(
        ...,
        description="Nova's reply to the user.",
    )
    provider: str = Field(
        ...,
        description="The provider that generated the reply (e.g., 'mock', 'openai').",
    )
    model: str = Field(
        ...,
        description="The model used to generate the reply.",
    )


class AIHealthResponse(BaseModel):
    """Response body for GET /ai/health.

    Semantics:
    - status: "ok" if the AI module is loaded and ready to serve.
    - mode: "mock" if the system will use the mock provider (no external
      calls), "real" if a real provider is configured and credentials
      are present.
    - credentials_configured: whether the relevant API key env var is set.
      Does NOT reveal the key itself.
    - nova_ready: whether Nova's in-process state is initialized.
    """

    status: str = Field(..., description="AI module status.")
    mode: str = Field(..., description="Operating mode: 'mock' or 'real'.")
    provider: str = Field(..., description="Configured AI provider.")
    model: str = Field(..., description="Configured AI model.")
    credentials_configured: bool = Field(
        ...,
        description="Whether API credentials are configured for the provider.",
    )
    nova_ready: bool = Field(..., description="Whether Nova is initialized and ready.")


class AIVerifyResponse(BaseModel):
    """Response body for POST /ai/verify.

    Semantics:
    - status: "ok" if the real provider responded successfully.
    - mode: "real" when a real provider was contacted.
    - provider / model: which provider/model was used.
    - reply: a short snippet from the provider (truncated).
    - error: a generic, client-safe error category if verification failed.
      Never contains API keys, stack traces, or provider internals.
    """

    status: str = Field(..., description="Verification status: 'ok' or 'error'.")
    mode: str = Field(..., description="Operating mode used for verification.")
    provider: str = Field(..., description="Provider that was contacted.")
    model: str = Field(..., description="Model that was contacted.")
    reply: Optional[str] = Field(
        default=None,
        description="Short reply from the provider (truncated).",
    )
    error: Optional[str] = Field(
        default=None,
        description="Generic error category if verification failed.",
    )

