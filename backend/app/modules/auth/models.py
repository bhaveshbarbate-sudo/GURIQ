from datetime import datetime
from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    ForeignKey,
    Index,
    Boolean,
)
from sqlalchemy.orm import relationship

from app.database.base import Base


class RefreshToken(Base):
    """
    Refresh token model for JWT refresh token rotation.

    Security design:
    - Only the hash of the refresh token is stored (never the raw token)
    - Tokens are associated with a user via foreign key
    - Token family/session tracking enables reuse detection
    - Rotation replaces old tokens with new ones atomically
    - Revoked/expired tokens cannot be used again
    """
    __tablename__ = "refresh_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash = Column(String(255), nullable=False, unique=True, index=True)
    family_id = Column(String(64), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=False, index=True)
    revoked_at = Column(DateTime, nullable=True)
    replaced_by_id = Column(
        Integer,
        ForeignKey("refresh_tokens.id", ondelete="SET NULL"),
        nullable=True,
    )
    user_agent = Column(String(500), nullable=True)
    created_ip = Column(String(45), nullable=True)  # IPv4/IPv6

    # Relationships
    user = relationship("User", backref="refresh_tokens")
    replaced_by = relationship("RefreshToken", remote_side=[id])

    # Composite indexes for common queries
    __table_args__ = (
        Index("ix_refresh_tokens_user_family", "user_id", "family_id"),
        Index("ix_refresh_tokens_user_active", "user_id", "revoked_at", "expires_at"),
    )