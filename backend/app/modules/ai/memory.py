"""
AI Conversation Memory (Foundation)
-----------------------------------
In-memory conversation store for the AI module.

This is a FOUNDATION implementation:
- Conversations are stored in a process-local dict.
- No persistence to the database yet (that comes in a later phase).
- The interface is designed so it can be swapped for a DB-backed
  implementation without changing callers.

Design notes:
- Each conversation is keyed by conversation_id.
- Each conversation stores a list of {"role", "content"} messages.
- A simple LRU-style cap prevents unbounded memory growth.
- This module is thread-safe via a single lock.
"""

from __future__ import annotations

import threading
import uuid
from collections import OrderedDict
from typing import Dict, List, Optional


# Maximum number of messages retained per conversation.
MAX_MESSAGES_PER_CONVERSATION = 50

# Maximum number of conversations retained in memory.
MAX_CONVERSATIONS = 500


class ConversationMemory:
    """
    Process-local conversation memory.

    Thread-safe via an internal lock.
    """

    def __init__(self) -> None:
        self._conversations: "OrderedDict[str, List[dict]]" = OrderedDict()
        self._lock = threading.Lock()

    def new_conversation_id(self) -> str:
        """Generate a new conversation ID."""
        return uuid.uuid4().hex

    def get(self, conversation_id: str) -> Optional[List[dict]]:
        """
        Return the message list for a conversation, or None if absent.

        Args:
            conversation_id: The conversation ID.

        Returns:
            The list of messages, or None.
        """
        if not isinstance(conversation_id, str) or conversation_id == "":
            return None
        with self._lock:
            return self._conversations.get(conversation_id)

    def append(
        self,
        conversation_id: str,
        role: str,
        content: str,
    ) -> List[dict]:
        """
        Append a message to a conversation, creating it if needed.

        Enforces MAX_MESSAGES_PER_CONVERSATION and MAX_CONVERSATIONS.

        Args:
            conversation_id: The conversation ID.
            role: The message role ("user", "assistant", "system").
            content: The message content.

        Returns:
            The updated message list for the conversation.
        """
        if not isinstance(conversation_id, str) or conversation_id == "":
            raise ValueError("conversation_id must be a non-empty string.")
        if role not in {"user", "assistant", "system"}:
            raise ValueError("role must be one of: user, assistant, system.")
        if not isinstance(content, str):
            raise ValueError("content must be a string.")

        with self._lock:
            messages = self._conversations.get(conversation_id)
            if messages is None:
                # Evict oldest if at capacity.
                while len(self._conversations) >= MAX_CONVERSATIONS:
                    self._conversations.popitem(last=False)
                messages = []
                self._conversations[conversation_id] = messages

            messages.append({"role": role, "content": content})

            # Trim to max length (keep most recent).
            if len(messages) > MAX_MESSAGES_PER_CONVERSATION:
                messages[:] = messages[-MAX_MESSAGES_PER_CONVERSATION:]

            # Mark as recently used.
            self._conversations.move_to_end(conversation_id)
            return list(messages)

    def clear(self, conversation_id: str) -> bool:
        """
        Clear a conversation.

        Args:
            conversation_id: The conversation ID.

        Returns:
            True if the conversation existed and was cleared.
        """
        with self._lock:
            return self._conversations.pop(conversation_id, None) is not None

    def size(self) -> int:
        """Return the number of stored conversations."""
        with self._lock:
            return len(self._conversations)


# Module-level singleton. Importing modules share the same memory.
memory = ConversationMemory()

