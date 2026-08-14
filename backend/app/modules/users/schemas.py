"""
Users Pydantic Schemas
----------------------
Defines request and response schemas for the users module.

Currently exposes:
- UserResponse     ->  Safe public representation of a User.
                        Contains ONLY non-sensitive fields:
                        id, email, created_at.
- ProfileResponse  ->  Safe public representation of a Profile.
                        Contains ONLY non-sensitive fields:
                        id, name, age, skills, interests, future_goal.
- ProfileUpdate    ->  Request schema for creating/updating a Profile.
                        Contains ONLY the fields the client is allowed
                        to set: name, age, skills, interests, future_goal.

Security notes:
- NEVER expose password_hash, password, JWT, secret key, or any
  internal database information through these schemas.
- These schemas are the single source of truth for what user/profile
  data is safe to return from any users endpoint.
- The client must NEVER be able to set profile.id or profile.user_id.
  Those fields are owned by the server and derived from the
  authenticated User.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ---------------------------------------------------------------------------
# User schemas
# ---------------------------------------------------------------------------

class UserResponse(BaseModel):
    """
    Safe public representation of a User.

    Fields:
    - id          : Unique user identifier (integer).
    - email       : User's email address (validated).
    - created_at  : Account creation timestamp (UTC).

    Explicitly excluded:
    - password_hash
    - password
    - updated_at (internal bookkeeping)
    - profile / stats (separate endpoints)
    """

    id: int
    email: EmailStr
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Profile schemas
# ---------------------------------------------------------------------------

class ProfileResponse(BaseModel):
    """
    Safe public representation of a Profile.

    Fields:
    - id           : Profile identifier (integer).
    - name         : User's display name (nullable).
    - age          : User's age (nullable, validated to a sensible range).
    - skills       : User's skills (nullable, free text).
    - interests    : User's interests (nullable, free text).
    - future_goal  : User's future goal (nullable, free text).

    Explicitly excluded:
    - user_id      : Internal ownership field. The client must NEVER
                     receive or supply this. Ownership is always derived
                     from the authenticated User.
    - password / password_hash / JWT / secrets / DB internals.
    """

    id: int
    name: Optional[str] = None
    age: Optional[int] = None
    skills: Optional[str] = None
    interests: Optional[str] = None
    future_goal: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ProfileUpdate(BaseModel):
    """
    Request schema for creating or updating the authenticated user's Profile.

    The client may supply ANY subset of these fields. Fields that are
    omitted are left unchanged on update. Fields set to null are
    explicitly cleared.

    Fields:
    - name         : Display name. Optional, max 100 chars (matches DB).
    - age          : Age in years. Optional, validated to 0..150.
    - skills       : Free-text skills. Optional.
    - interests    : Free-text interests. Optional.
    - future_goal  : Free-text future goal. Optional.

    Explicitly excluded:
    - id           : Owned by the server.
    - user_id      : Owned by the server. Always derived from the
                     authenticated User. The client cannot supply it.
    """

    name: Optional[str] = Field(default=None, max_length=100)
    age: Optional[int] = Field(default=None, ge=0, le=150)
    skills: Optional[str] = None
    interests: Optional[str] = None
    future_goal: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
