"""
AI Conversation Models
----------------------
SQLAlchemy ORM models for persistent AI conversations and messages.

These models provide database-backed persistence for Nova conversations,
replacing the in-memory foundation implementation.
"""

from __future__ import annotations

from datetime import datetime
from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Index,
)
from sqlalchemy.orm import relationship

from app.database.base import Base


class TokenUsage(Base):
    """
    Token usage tracking for LLM requests.

    Records actual token consumption returned by the provider (not estimated).
    One row per LLM request. Does NOT store prompt contents or sensitive user messages.
    """

    __tablename__ = "token_usage"

    id = Column(Integer, primary_key=True, index=True)
    # user_id may be NULL for system‑level or internal AI calls where no authenticated user exists.
    # This avoids foreign‑key violations for provider‑verification or fallback probes.
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    feature = Column(String(64), nullable=False, index=True)  # e.g., "nova_chat", "roadmap_generation"
    provider = Column(String(32), nullable=False)  # e.g., "groq", "openai", "mock"
    model = Column(String(128), nullable=False)  # e.g., "groq/llama-3.1-70b-versatile"
    input_tokens = Column(Integer, nullable=True)  # prompt/input tokens
    output_tokens = Column(Integer, nullable=True)  # completion/output tokens
    total_tokens = Column(Integer, nullable=True)  # total tokens (input + output)
    request_duration_ms = Column(Integer, nullable=True)  # request duration in milliseconds
    success = Column(Integer, nullable=False, default=1)  # 1 = success, 0 = failure
    created_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )

    __table_args__ = (
        Index("ix_token_usage_user_id_created_at", "user_id", "created_at"),
        Index("ix_token_usage_feature_created_at", "feature", "created_at"),
        Index("ix_token_usage_user_id_feature_created_at", "user_id", "feature", "created_at"),
    )


class Conversation(Base):
    """
    Persistent conversation between a user and Nova.

    One row per conversation. Owned by a single user.
    """

    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title = Column(String(200), nullable=True)
    created_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    user = relationship("User")
    messages = relationship(
        "Message",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.created_at",
    )

    __table_args__ = (
        Index("ix_conversations_user_id_updated_at", "user_id", "updated_at"),
    )


class Message(Base):
    """
    A single message within a conversation.

    Many rows per Conversation. Role is either 'user' or 'assistant'.
    """

    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(
        Integer,
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role = Column(String(16), nullable=False)  # 'user' or 'assistant'
    content = Column(Text, nullable=False)
    created_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )

    conversation = relationship("Conversation", back_populates="messages")

    __table_args__ = (
        Index("ix_messages_conversation_id_created_at", "conversation_id", "created_at"),
    )


__all__ = [
    "Conversation",
    "Message",
]