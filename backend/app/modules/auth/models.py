from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    ForeignKey,
    Index,
    Boolean,
    CheckConstraint,
)
from sqlalchemy.orm import relationship

from app.database.base import Base


# ---------------------------------------------------------------------------
# Refresh Token - for session management (opaque, 30-day expiry)
# ---------------------------------------------------------------------------

class RefreshToken(Base):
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
    expires_at = Column(DateTime, nullable=False)
    revoked_at = Column(DateTime, nullable=True)
    replaced_by_id = Column(
        Integer,
        ForeignKey("refresh_tokens.id", ondelete="SET NULL"),
        nullable=True,
    )
    user_agent = Column(String(500), nullable=True)
    created_ip = Column(String(45), nullable=True)

    user = relationship("User", backref="refresh_tokens")

    __table_args__ = (
        CheckConstraint("expires_at > created_at", name="ck_refresh_expires_after_created"),
        Index("ix_refresh_user_family", "user_id", "family_id"),
        Index("ix_refresh_active", "user_id", "revoked_at", "expires_at"),
    )


# ---------------------------------------------------------------------------
# Verification Token - for email verification (single-use, 60s expiry)
# ---------------------------------------------------------------------------

class VerificationToken(Base):
    __tablename__ = "verification_tokens"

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
    expires_at = Column(DateTime, nullable=False)
    revoked_at = Column(DateTime, nullable=True)
    user_agent = Column(String(500), nullable=True)
    created_ip = Column(String(45), nullable=True)

    user = relationship("User", backref="verification_tokens")

    __table_args__ = (
        CheckConstraint("expires_at > created_at", name="ck_verification_expires_after_created"),
        Index("ix_verification_user_family", "user_id", "family_id"),
        Index("ix_verification_active", "user_id", "revoked_at", "expires_at"),
    )


# ---------------------------------------------------------------------------
# Password Reset Token - for password reset (single-use, 60s expiry)
# ---------------------------------------------------------------------------

class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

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
    expires_at = Column(DateTime, nullable=False)
    revoked_at = Column(DateTime, nullable=True)
    replaced_by_id = Column(
        Integer,
        ForeignKey("password_reset_tokens.id", ondelete="SET NULL"),
        nullable=True,
    )
    user_agent = Column(String(500), nullable=True)
    created_ip = Column(String(45), nullable=True)

    user = relationship("User", backref="password_reset_tokens")

    __table_args__ = (
        CheckConstraint("expires_at > created_at", name="ck_reset_expires_after_created"),
        Index("ix_reset_user_family", "user_id", "family_id"),
        Index("ix_reset_active", "user_id", "revoked_at", "expires_at"),
    )