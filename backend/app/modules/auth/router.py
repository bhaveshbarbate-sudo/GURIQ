"""
Authentication Router
---------------------
HTTP endpoints for authentication.

Endpoints:
- POST /auth/signup  ->  creates a new user, returns JWT access token,
                          sets HttpOnly refresh-token cookie.
- POST /auth/login   ->  authenticates an existing user, returns JWT access
                          token, sets HttpOnly refresh-token cookie.
- POST /auth/refresh ->  rotates refresh token, returns new JWT access token.
- POST /auth/logout  ->  revokes refresh token, clears HttpOnly cookie.

The router is mounted under /api/v1 by app.api.v1.router, so the final
public paths are:

    POST /api/v1/auth/signup
    POST /api/v1/auth/login
    POST /api/v1/auth/refresh
    POST /api/v1/auth/logout
"""

from fastapi import APIRouter, HTTPException, status, Response, Request, Depends
from fastapi.responses import JSONResponse

from app.config import Settings
from app.core.security import decode_access_token
from app.core.rate_limiter import rate_limit_auth

# Module-level settings instance
settings = Settings()
from app.modules.auth.schemas import LoginRequest, SignupRequest, TokenResponse, RefreshResponse, LogoutResponse
from app.modules.auth.service import (
    AuthenticationError,
    EmailAlreadyRegisteredError,
    RefreshTokenError,
    authenticate_user,
    create_access_token_for_user_with_refresh,
    create_user,
    rotate_refresh_token,
    revoke_refresh_token,
)

router = APIRouter()


# ---------------------------------------------------------------------------
# Cookie helpers
# ---------------------------------------------------------------------------

# Cookie name for the refresh token
REFRESH_COOKIE_NAME = "refresh_token"


def _get_cookie_settings():
    """
    Build cookie security settings from the centralized configuration.

    Reads AUTH_COOKIE_SECURE, AUTH_COOKIE_SAMESITE, AUTH_COOKIE_DOMAIN,
    and AUTH_COOKIE_PATH from settings. This ensures consistent cookie
    behavior across all auth endpoints.
    """
    samesite_raw = settings.AUTH_COOKIE_SAMESITE
    # FastAPI/Starlette supports "lax", "strict", "none"
    if samesite_raw in ("lax", "strict", "none"):
        samesite = samesite_raw
    else:
        samesite = "lax"

    return {
        "httponly": True,
        "secure": settings.AUTH_COOKIE_SECURE,
        "samesite": samesite,
        "path": settings.AUTH_COOKIE_PATH,
        "domain": settings.AUTH_COOKIE_DOMAIN,
        "max_age": settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
    }


def _set_refresh_cookie(response: Response, refresh_token: str, response_class=JSONResponse) -> Response:
    """
    Set the refresh token as an HttpOnly cookie.

    The refresh token is delivered exclusively via this cookie — never
    in the JSON response body.
    """
    cookie_settings = _get_cookie_settings()
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        **cookie_settings,
    )
    return response


def _clear_refresh_cookie(response: Response) -> Response:
    """Clear the refresh token cookie (for logout)."""
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=settings.AUTH_COOKIE_PATH,
        secure=settings.AUTH_COOKIE_SECURE,
        samesite=settings.AUTH_COOKIE_SAMESITE if settings.AUTH_COOKIE_SAMESITE in ("lax", "strict", "none") else "lax",
        domain=settings.AUTH_COOKIE_DOMAIN,
    )
    return response


def _get_refresh_token_from_request(request: Request) -> str | None:
    """
    Extract the refresh token from the request cookie.

    The refresh token is NEVER accepted from query parameters, headers,
    or the JSON body — only from the HttpOnly cookie.
    """
    return request.cookies.get(REFRESH_COOKIE_NAME)


# ---------------------------------------------------------------------------
# Signup
# ---------------------------------------------------------------------------

@router.post(
    "/signup",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new user account",
    description=(
        "Register a new user with email + password, return a JWT access "
        "token, and set a HttpOnly refresh-token cookie."
    ),
    dependencies=[Depends(rate_limit_auth)],
)
def signup(response: Response, payload: SignupRequest) -> TokenResponse:
    """
    Signup endpoint.

    Flow:
    1. Validate the incoming JSON via SignupRequest (Pydantic).
    2. Call create_user() to persist the new user.
    3. Translate EmailAlreadyRegisteredError into HTTP 409 Conflict.
    4. Mint a JWT access token for the newly created user.
    5. Issue a refresh token and set it as an HttpOnly cookie.
    6. Return TokenResponse (access_token + token_type).

    No password, password_hash, refresh token, or database internals
    are ever returned in the JSON body.
    """
    try:
        user = create_user(
            email=payload.email,
            password=payload.password,
            full_name=payload.full_name,
        )
    except EmailAlreadyRegisteredError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email is already registered.",
        )

    # Extract user agent and IP for audit purposes (optional)
    user_agent = None
    client_ip = None

    access_token, token_type, raw_refresh_token = (
        create_access_token_for_user_with_refresh(
            user=user,
            user_agent=user_agent,
            client_ip=client_ip,
        )
    )

    # Set the refresh token as an HttpOnly cookie — NOT in the JSON body
    _set_refresh_cookie(response, raw_refresh_token)

    return TokenResponse(access_token=access_token, token_type=token_type)


# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------

@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate an existing user",
    description=(
        "Authenticate a user with email + password, return a JWT access "
        "token, and set a HttpOnly refresh-token cookie. Returns HTTP 401 "
        "with a generic message on invalid credentials."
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
    dependencies=[Depends(rate_limit_auth)],
)
def login(response: Response, payload: LoginRequest) -> TokenResponse:
    """
    Login endpoint.

    Flow:
    1. Validate the incoming JSON via LoginRequest (Pydantic).
    2. Call authenticate_user() to verify credentials.
    3. Translate AuthenticationError into HTTP 401 Unauthorized with a
       generic message (do not reveal whether the email or password was wrong).
    4. Mint a JWT access token for the authenticated user.
    5. Issue a refresh token and set it as an HttpOnly cookie.
    6. Return TokenResponse (access_token + token_type).

    No password, password_hash, email, user ID, refresh token, or database
    internals are ever returned in the JSON body.
    """
    try:
        user = authenticate_user(email=payload.email, password=payload.password)
    except AuthenticationError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Extract user agent and IP for audit purposes (optional)
    user_agent = None
    client_ip = None

    access_token, token_type, raw_refresh_token = (
        create_access_token_for_user_with_refresh(
            user=user,
            user_agent=user_agent,
            client_ip=client_ip,
        )
    )

    # Set the refresh token as an HttpOnly cookie — NOT in the JSON body
    _set_refresh_cookie(response, raw_refresh_token)

    return TokenResponse(access_token=access_token, token_type=token_type)


# ---------------------------------------------------------------------------
# Refresh
# ---------------------------------------------------------------------------

@router.post(
    "/refresh",
    response_model=RefreshResponse,
    status_code=status.HTTP_200_OK,
    summary="Refresh access token",
    description=(
        "Rotate the refresh token and return a new access token. "
        "The refresh token is read from the HttpOnly cookie only. "
        "On success, a new access token and new refresh token (in cookie) "
        "are returned. The old refresh token is revoked and cannot be reused."
    ),
    responses={
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Invalid or expired refresh token.",
            "headers": {
                "WWW-Authenticate": {
                    "schema": {"type": "string"},
                    "description": "Standard HTTP authentication challenge.",
                }
            },
        }
    },
    dependencies=[Depends(rate_limit_auth)],
)
def refresh(response: Response, request: Request) -> RefreshResponse:
    """
    Refresh endpoint.

    Flow:
    1. Read the refresh token from the HttpOnly cookie (never from body/query).
    2. Rotate the token: validate, revoke old, issue new.
    3. Set new refresh token in HttpOnly cookie.
    4. Return new access token in JSON (token_type is always "bearer").

    If the refresh token is invalid, expired, revoked, or reused:
    - The token family is revoked (if reuse is detected).
    - An HTTP 401 is returned with a generic message.
    - No implementation details are leaked.
    """
    raw_token = _get_refresh_token_from_request(request)
    if raw_token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        access_token, new_raw_refresh_token = rotate_refresh_token(
            raw_token=raw_token,
        )
    except RefreshTokenError:
        # Clear the cookie on auth failure
        _clear_refresh_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Set the rotated refresh token as a new HttpOnly cookie
    _set_refresh_cookie(response, new_raw_refresh_token)

    return RefreshResponse(access_token=access_token, token_type="bearer")


# ---------------------------------------------------------------------------
# Logout
# ---------------------------------------------------------------------------

@router.post(
    "/logout",
    response_model=LogoutResponse,
    status_code=status.HTTP_200_OK,
    summary="Log out the current user",
    description=(
        "Revoke the refresh token (if present), clear the refresh-token "
        "cookie, and return a confirmation. Idempotent — multiple calls are safe."
    ),
    dependencies=[Depends(rate_limit_auth)],
)
def logout(response: Response, request: Request) -> LogoutResponse:
    """
    Logout endpoint.

    Flow:
    1. Read the refresh token from the HttpOnly cookie.
    2. If present, revoke it server-side.
    3. Clear the refresh-token cookie.
    4. Return a confirmation message.

    This is safe to call multiple times. If the token is already revoked
    or the cookie is absent, the response is still a 200 with confirmation.
    """
    raw_token = _get_refresh_token_from_request(request)
    if raw_token is not None:
        # Revoke the token — errors are swallowed to keep logout idempotent
        try:
            revoke_refresh_token(raw_token)
        except Exception:
            # Log but don't fail — logout should always succeed from the
            # client's perspective even if the server-side revocation fails
            pass

    _clear_refresh_cookie(response)

    return LogoutResponse(message="Successfully logged out.")