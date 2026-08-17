"""
Authentication Schemas
----------------------
Pydantic models for authentication request/response payloads.

These schemas are intentionally minimal for the MVP:
- SignupRequest: email + password
- LoginRequest: email + password
- TokenResponse: access_token + token_type (Bearer)

Passwords are write-only and are never returned in responses.
"""

from pydantic import BaseModel, EmailStr, Field


class SignupRequest(BaseModel):
    """Request payload for user signup."""

    email: EmailStr = Field(..., description="User's email address.")
    password: str = Field(..., min_length=8, description="User's plaintext password (never stored or returned).")
    full_name: str | None = Field(default=None, max_length=100, description="User's full name.")


class LoginRequest(BaseModel):
    """Request payload for user login."""

    email: EmailStr = Field(..., description="User's email address.")
    password: str = Field(..., description="User's plaintext password.")


class TokenResponse(BaseModel):
    """Response payload containing a JWT access token."""

    access_token: str = Field(..., description="Signed JWT access token.")
    token_type: str = Field(default="bearer", description="Token type. Always 'bearer' for OAuth2-style Bearer auth.")
