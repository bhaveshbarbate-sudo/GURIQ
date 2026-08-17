"""
Authentication Router
---------------------
HTTP endpoints for authentication.

Currently exposes:
- POST /auth/signup  ->  creates a new user and returns a JWT access token.
- POST /auth/login   ->  authenticates an existing user and returns a JWT access token.

The router is mounted under /api/v1 by app.api.v1.router, so the final
public paths are:

    POST /api/v1/auth/signup
    POST /api/v1/auth/login
"""

from fastapi import APIRouter, HTTPException, status

from app.modules.auth.schemas import LoginRequest, SignupRequest, TokenResponse
from app.modules.auth.service import (
    AuthenticationError,
    EmailAlreadyRegisteredError,
    authenticate_user,
    create_access_token_for_user,
    create_user,
)

router = APIRouter()


@router.post(
    "/signup",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new user account",
    description=(
        "Register a new user with email + password and immediately return "
        "a JWT access token. The password is never stored in plaintext."
    ),
)
def signup(payload: SignupRequest) -> TokenResponse:
    """
    Signup endpoint.

    Flow:
    1. Validate the incoming JSON via SignupRequest (Pydantic).
    2. Call create_user() to persist the new user.
    3. Translate EmailAlreadyRegisteredError into HTTP 409 Conflict.
    4. Mint a JWT access token for the newly created user.
    5. Return TokenResponse (access_token + token_type).

    No password, password_hash, or database internals are ever returned.
    """
    try:
        user = create_user(
            email=payload.email,
            password=payload.password,
            full_name=payload.full_name,
        )
    except EmailAlreadyRegisteredError:
        # Domain-level duplicate. Do not leak DB internals.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email is already registered.",
        )

    access_token, token_type = create_access_token_for_user(user)

    return TokenResponse(access_token=access_token, token_type=token_type)


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate an existing user",
    description=(
        "Authenticate a user with email + password and return a JWT access "
        "token. Returns HTTP 401 with a generic message on invalid credentials."
    ),
    responses={
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Invalid credentials.",
            "headers": {
                "WWW-Authenticate": {
                    "schema": {"type": "string"},
                    "description": "Standard HTTP authentication challenge.",
                }
            },
        }
    },
)
def login(payload: LoginRequest) -> TokenResponse:
    """
    Login endpoint.

    Flow:
    1. Validate the incoming JSON via LoginRequest (Pydantic).
    2. Call authenticate_user() to verify credentials.
    3. Translate AuthenticationError into HTTP 401 Unauthorized with a
       generic message (do not reveal whether the email or password was wrong).
    4. Mint a JWT access token for the authenticated user.
    5. Return TokenResponse (access_token + token_type).

    No password, password_hash, email, user ID, or database internals
    are ever returned.
    """
    try:
        user = authenticate_user(email=payload.email, password=payload.password)
    except AuthenticationError:
        # Generic failure. Do not leak whether the email exists or the
        # password was wrong. Do not leak DB internals.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token, token_type = create_access_token_for_user(user)

    return TokenResponse(access_token=access_token, token_type=token_type)
