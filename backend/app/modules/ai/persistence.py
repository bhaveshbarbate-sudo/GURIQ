"""
AI Conversation Persistence
---------------------------
Database-backed persistence layer for AI conversations and messages.

This module replaces the in-memory ConversationMemory with a database-backed
implementation that provides persistent storage across restarts and deployments.
"""

from __future__ import annotations

import logging
import uuid
from typing import List, Optional

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.modules.ai.models import Conversation, Message
from app.modules.users.models import User

logger = logging.getLogger(__name__)

# Maximum number of messages to retrieve per conversation (for context window)
MAX_MESSAGES_PER_CONVERSATION = 50


def create_conversation(
    db: Session,
    user: User,
    title: Optional[str] = None,
) -> Conversation:
    """
    Create a new conversation for the user.

    Args:
        db: Database session.
        user: The authenticated user.
        title: Optional title for the conversation.

    Returns:
        The created Conversation.
    """
    conversation = Conversation(
        user_id=user.id,
        title=title,
    )
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


def get_conversation(
    db: Session,
    user: User,
    conversation_id: int,
) -> Optional[Conversation]:
    """
    Get a conversation by ID, ensuring it belongs to the user.

    Args:
        db: Database session.
        user: The authenticated user.
        conversation_id: The conversation ID.

    Returns:
        The Conversation if found and owned by user, else None.
    """
    stmt = select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.user_id == user.id,
    )
    return db.execute(stmt).scalar_one_or_none()


def get_user_conversations(
    db: Session,
    user: User,
    limit: int = 50,
) -> List[Conversation]:
    """
    Get all conversations for a user, ordered by most recent first.

    Args:
        db: Database session.
        user: The authenticated user.
        limit: Maximum number of conversations to return.

    Returns:
        List of Conversations.
    """
    stmt = (
        select(Conversation)
        .where(Conversation.user_id == user.id)
        .order_by(desc(Conversation.updated_at))
        .limit(limit)
    )
    return list(db.execute(stmt).scalars().all())


def update_conversation_title(
    db: Session,
    user: User,
    conversation_id: int,
    title: str,
) -> Optional[Conversation]:
    """
    Update a conversation's title.

    Args:
        db: Database session.
        user: The authenticated user.
        conversation_id: The conversation ID.
        title: New title.

    Returns:
        The updated Conversation if found and owned by user, else None.
    """
    conversation = get_conversation(db, user, conversation_id)
    if conversation is None:
        return None
    conversation.title = title
    db.commit()
    db.refresh(conversation)
    return conversation


def delete_conversation(
    db: Session,
    user: User,
    conversation_id: int,
) -> bool:
    """
    Delete a conversation and all its messages.

    Args:
        db: Database session.
        user: The authenticated user.
        conversation_id: The conversation ID.

    Returns:
        True if the conversation was deleted, False if not found.
    """
    conversation = get_conversation(db, user, conversation_id)
    if conversation is None:
        return False
    db.delete(conversation)
    db.commit()
    return True


def get_conversation_messages(
    db: Session,
    user: User,
    conversation_id: int,
    limit: int = MAX_MESSAGES_PER_CONVERSATION,
) -> List[Message]:
    """
    Get messages for a conversation, ensuring it belongs to the user.

    Args:
        db: Database session.
        user: The authenticated user.
        conversation_id: The conversation ID.
        limit: Maximum number of messages to return (most recent first).

    Returns:
        List of Messages in chronological order (oldest first).
    """
    # First verify ownership
    conversation = get_conversation(db, user, conversation_id)
    if conversation is None:
        return []

    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(desc(Message.created_at))
        .limit(limit)
    )
    messages = list(db.execute(stmt).scalars().all())
    # Reverse to get chronological order (oldest first)
    messages.reverse()
    return messages


def append_message(
    db: Session,
    user: User,
    conversation_id: int,
    role: str,
    content: str,
) -> Optional[Message]:
    """
    Append a message to a conversation.

    Args:
        db: Database session.
        user: The authenticated user.
        conversation_id: The conversation ID.
        role: Message role ('user' or 'assistant').
        content: Message content.

    Returns:
        The created Message if successful, None if conversation not found/owned.
    """
    conversation = get_conversation(db, user, conversation_id)
    if conversation is None:
        return None

    message = Message(
        conversation_id=conversation_id,
        role=role,
        content=content,
    )
    db.add(message)

    # Update conversation's updated_at timestamp
    conversation.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(message)
    return message


def get_or_create_conversation(
    db: Session,
    user: User,
    conversation_id: Optional[int] = None,
) -> Conversation:
    """
    Get an existing conversation or create a new one.

    Args:
        db: Database session.
        user: The authenticated user.
        conversation_id: Optional existing conversation ID.

    Returns:
        The Conversation (existing or newly created).
    """
    if conversation_id is not None:
        conversation = get_conversation(db, user, conversation_id)
        if conversation is not None:
            return conversation
        # If conversation_id provided but not found/owned, create new
        logger.warning(
            "Conversation %s not found for user %s, creating new",
            conversation_id,
            user.id,
        )

    # Create new conversation with a default title
    return create_conversation(db, user)


# Import datetime here to avoid circular import issues
from datetime import datetime