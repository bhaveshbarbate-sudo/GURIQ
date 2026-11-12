-- Authentication Router
HTTP endpoints for authentication.

Endpoints:
- POST /api/v1/auth/signup -> creates a new user, returns JWT access token, sets HttpOnly refresh-token cookie.
- POST /api/v1/auth/login -> authenticates an existing user, returns JWT access token, sets HttpOnly refresh-token cookie.
- POST /api/v1/auth/refresh -> rotates refresh token, returns new JWT access token.
- POST /api/v1/auth/logout -> revokes refresh token, clears HttpOnly cookie.
- POST /api/v1/auth/request-email-verification -> request email verification token.
- POST /api/v1/auth/verify-email -> verify email with token.
- POST /api/v1/auth/request-password-reset -> request password reset token.
- POST /api/v1/auth/verify-password-reset -> verify password reset token.
- POST /api/v1/auth/confirm-password-reset -> confirm password reset with new password.

The router is mounted under /api/v1 by app.api.v1.router, so the final public paths are:

    POST /api/v1/auth/signup
    POST /api/v1/auth/login
    POST /api/v1/auth/refresh
    POST /api/v1/auth/logout
    POST /api/v1/auth/request-email-verification
    POST /api/v1/auth/verify-email
    POST /api/v1/auth/request-password-reset
    POST /api/v1/auth/verify-password-reset
    POST /api/v1/auth/confirm-password-reset

Imports:
- fastapi (APIRouter, HTTPException, status, Response, Request, Depends)
- fastapi.responses (JSONResponse)
- app.core.security (create_access_token, hash_password, verify_password, generate_refresh_token, hash_refresh_token, generate_verification_token, hash_verification_token, generate_password_reset_token, hash_password_reset_token, verify_password_reset_token, revoke_password_reset_token)
- app.database.session (SessionLocal)
- app.modules.users.models (User, Profile)
- app.modules.auth.models (RefreshToken, VerificationToken, PasswordResetToken)
- app.core.rate_limiter (RateLimiter)

Dependencies: rate_limit_auth from app.core.rate_limiter

Rate limiting applies to all auth endpoints via the dependency.