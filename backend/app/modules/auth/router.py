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

import sys
import traceback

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
        domain=settings.AUTH_COOKIE_DOMAIN,
    )
    return response

# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/signup", response_model=TokenResponse)
async def signup(request: SignupRequest, res: Response):
    """Create a new user account and issue tokens."""
    try:
        try:
            user = create_user(request.email, request.password)
        except EmailAlreadyRegisteredError:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
        except ValueError as e:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))

        access_token, token_type, refresh_token = create_access_token_for_user_with_refresh(user)
        _set_refresh_cookie(res, refresh_token)

        return TokenResponse(
            access_token=access_token,
            token_type=token_type,
            user_id=user.id,
            email=user.email,
        )
    except Exception:
        traceback.print_exc(file=sys.stderr)
        sys.stderr.flush()
        raise

@router.post("/login", response_model=TokenResponse, dependencies=[Depends(rate_limit_auth)])
async def login(request: LoginRequest, res: Response):
    """Authenticate an existing user and issue tokens."""
    try:
        user = authenticate_user(request.email, request.password)
    except AuthenticationError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    access_token, token_type, refresh_token = create_access_token_for_user_with_refresh(user)
    _set_refresh_cookie(res, refresh_token)

    return TokenResponse(
        access_token=access_token,
        token_type=token_type,
        user_id=user.id,
        email=user.email,
    )

@router.post("/refresh", response_model=RefreshResponse, dependencies=[Depends(rate_limit_auth)])
async def refresh(request: Request, res: Response = None):
    """Rotate the refresh token and issue a new access token."""
    # Extract refresh token from HttpOnly cookie
    refresh_token = request.cookies.get("refresh_token")
    if not refresh_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")

    from app.modules.auth.service import rotate_refresh_token as service_rotate

    if res is None:
        res = Response()

    try:
        new_access_token, new_refresh_token = service_rotate(refresh_token)
    except RefreshTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token")

    _set_refresh_cookie(res, new_refresh_token)

    return RefreshResponse(access_token=new_access_token, token_type="bearer")

@router.post("/logout", response_model=LogoutResponse, dependencies=[Depends(rate_limit_auth)])
async def logout(request: Request, res: Response):
    """Revoke the refresh token and clear the cookie."""
    refresh_token = request.cookies.get("refresh_token")
    if refresh_token:
        from app.modules.auth.service import revoke_refresh_token
        revoke_refresh_token(refresh_token)
    _clear_refresh_cookie(res)
    return LogoutResponse(message="Logged out successfully")