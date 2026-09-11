"""
Authentication Schemas
----------------------
Pydantic models for authentication request/response payloads.

- SignupRequest: email + password
- LoginRequest: email + password
- TokenResponse: access_token + token_type (Bearer)
- RefreshResponse: new access token (refresh token is set via HttpOnly cookie)
- LogoutResponse: confirmation of logout

Passwords are write-only and are never returned in responses.
Refresh tokens are NEVER returned in JSON — they are delivered
exclusively via HttpOnly cookies.
"""

from pydantic import BaseModel, EmailStr, Field, field_validator
import re


class SignupRequest(BaseModel):
    """Request payload for user signup."""

    email: EmailStr = Field(..., description="User's email address.")
    password: str = Field(..., min_length=12, max_length=128, description="User's plaintext password (never stored or returned).")
    full_name: str | None = Field(default=None, max_length=100, description="User's full name.")

    @field_validator('password')
    @classmethod
    def validate_password_strength(cls, v: str) -> str:
        if len(v) < 12:
            raise ValueError('Password must be at least 12 characters')
        if not re.search(r'[A-Z]', v):
            raise ValueError('Password must contain at least one uppercase letter')
        if not re.search(r'[a-z]', v):
            raise ValueError('Password must contain at least one lowercase letter')
        if not re.search(r'\d', v):
            raise ValueError('Password must contain at least one digit')
        if not re.search(r'[!@#$%^&*(),.?":{}|<>]', v):
            raise ValueError('Password must contain at least one special character')
        return v


class LoginRequest(BaseModel):
    """Request payload for user login."""

    email: EmailStr = Field(..., description="User's email address.")
    password: str = Field(..., description="User's plaintext password.")


class TokenResponse(BaseModel):
    """Response payload containing a JWT access token."""

    access_token: str = Field(..., description="Signed JWT access token.")
    token_type: str = Field(default="bearer", description="Token type. Always 'bearer' for OAuth2-style Bearer auth.")


class RefreshResponse(BaseModel):
    """
    Response payload for refresh endpoint.

    Contains only the new access token. The refresh token is delivered
    exclusively via HttpOnly cookie — never in the JSON body.
    """

    access_token: str = Field(..., description="New signed JWT access token.")
    token_type: str = Field(default="bearer", description="Token type.")


class LogoutResponse(BaseModel):
    """Response payload for logout endpoint."""

    message: str = Field(default="Successfully logged out.", description="Logout confirmation.")
