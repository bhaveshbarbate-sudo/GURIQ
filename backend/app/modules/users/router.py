"""
Users Router
------------
HTTP endpoints for the users module.

Currently exposes:
- GET  /me          ->  Returns the currently authenticated user's public profile.
- GET  /me/profile  ->  Returns the currently authenticated user's Profile.
- PUT  /me/profile  ->  Creates or updates the currently authenticated user's Profile.

Security notes:
- All endpoints in this router require a valid Bearer JWT.
- Authentication is enforced via the `get_current_user` dependency
  defined in `app.core.dependencies`.
- Responses use `UserResponse` / `ProfileResponse`, which NEVER expose
  password_hash, password, JWT, secret key, or any internal database
  information.
- The client can NEVER supply a user_id. Ownership is ALWAYS derived
  from the authenticated User injected by `get_current_user`.
- There is intentionally NO `/users/{user_id}/profile` endpoint. A user
  can only access or modify their own profile.
"""

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.dependencies import get_current_user
from app.core.rate_limiter import rate_limit_general
from app.modules.users.models import User
from app.modules.users.schemas import ProfileResponse, ProfileUpdate, UserResponse
from app.modules.users.service import (
    get_profile_for_user,
    upsert_profile_for_user,
)


router = APIRouter()


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current authenticated user",
    dependencies=[Depends(rate_limit_general)],
    description=(
        "Returns the public profile of the currently authenticated user. "
        "Requires a valid Bearer JWT in the `Authorization` header. "
        "The response contains only safe public fields: id, email, created_at. "
        "Sensitive fields such as password_hash are NEVER returned."
    ),
    responses={
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Invalid or missing authentication credentials.",
            "headers": {
                "WWW-Authenticate": {
                    "schema": {"type": "string"},
                    "description": "Standard HTTP authentication challenge.",
                }
            },
        }
    },
)
def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    """
    Return the currently authenticated user's public profile.

    The `current_user` is injected by the `get_current_user` dependency,
    which validates the Bearer JWT and loads the corresponding User
    from the database. If authentication fails for any reason, the
    dependency raises HTTP 401 before this function is ever called.

    The returned `UserResponse` is constructed explicitly from the
    safe fields only — password_hash and other internal fields are
    never serialized.
    """
    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        created_at=current_user.created_at,
    )


@router.get(
    "/me/profile",
    response_model=ProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current authenticated user's profile",
    dependencies=[Depends(rate_limit_general)],
    description=(
        "Returns the Profile belonging to the currently authenticated user. "
        "Requires a valid Bearer JWT in the `Authorization` header. "
        "Ownership is derived from the authenticated User — the client "
        "cannot supply a user_id. "
        "If the user has no Profile yet, this endpoint returns HTTP 404. "
        "The response contains only safe public fields: "
        "id, name, age, skills, interests, future_goal. "
        "Sensitive fields such as user_id, password_hash, JWT, or any "
        "internal database information are NEVER returned."
    ),
    responses={
        status.HTTP_200_OK: {
            "description": "Profile successfully retrieved.",
        },
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Invalid or missing authentication credentials.",
            "headers": {
                "WWW-Authenticate": {
                    "schema": {"type": "string"},
                    "description": "Standard HTTP authentication challenge.",
                }
            },
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "The authenticated user has no Profile yet.",
        },
    },
)
def get_my_profile(
    current_user: User = Depends(get_current_user),
) -> ProfileResponse:
    """
    Return the currently authenticated user's Profile.

    The `current_user` is injected by the `get_current_user` dependency,
    which validates the Bearer JWT and loads the corresponding User
    from the database. If authentication fails for any reason, the
    dependency raises HTTP 401 before this function is ever called.

    The Profile is loaded via `get_profile_for_user`, which always
    scopes the lookup to `current_user.id`. The client cannot supply
    a user_id and there is no `/users/{user_id}/profile` endpoint.

    If the user has no Profile yet, this endpoint returns HTTP 404.
    """
    profile = get_profile_for_user(current_user)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found for the authenticated user.",
        )
    return ProfileResponse.model_validate(profile)


@router.put(
    "/me/profile",
    response_model=ProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="Create or update current authenticated user's profile",
    dependencies=[Depends(rate_limit_general)],
    description=(
        "Creates or updates the Profile belonging to the currently "
        "authenticated user. Requires a valid Bearer JWT in the "
        "`Authorization` header. "
        "Ownership is derived from the authenticated User — the client "
        "cannot supply a user_id. "
        "If the user has no Profile yet, one is created. If a Profile "
        "already exists, the supplied fields are applied to it. "
        "Fields that are omitted from the request body are left "
        "unchanged. Fields set to null are explicitly cleared. "
        "The response contains only safe public fields: "
        "id, name, age, skills, interests, future_goal. "
        "Sensitive fields such as user_id, password_hash, JWT, or any "
        "internal database information are NEVER returned."
    ),
    responses={
        status.HTTP_200_OK: {
            "description": "Profile successfully created or updated.",
        },
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Invalid or missing authentication credentials.",
            "headers": {
                "WWW-Authenticate": {
                    "schema": {"type": "string"},
                    "description": "Standard HTTP authentication challenge.",
                }
            },
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "description": (
                "Validation error in the request body "
                "(e.g. age out of range, name too long)."
            ),
        },
    },
)
def put_my_profile(
    payload: ProfileUpdate,
    current_user: User = Depends(get_current_user),
) -> ProfileResponse:
    """
    Create or update the currently authenticated user's Profile.

    The `current_user` is injected by the `get_current_user` dependency,
    which validates the Bearer JWT and loads the corresponding User
    from the database. If authentication fails for any reason, the
    dependency raises HTTP 401 before this function is ever called.

    The Profile is created or updated via `upsert_profile_for_user`,
    which always scopes the operation to `current_user.id`. The client
    cannot supply a user_id and there is no `/users/{user_id}/profile`
    endpoint.

    Fields that are omitted from the request body are left unchanged
    on update. Fields set to null are explicitly cleared. The
    distinction between "omitted" and "null" is made via Pydantic's
    `model_fields_set`, which records exactly which fields the client
    supplied in the JSON body.
    """
    # Determine which fields the client explicitly supplied.
    # `model_fields_set` contains the names of fields that were
    # present in the incoming JSON, regardless of their value.
    # This lets us distinguish "field omitted" (leave unchanged)
    # from "field set to null" (explicitly clear).
    provided = payload.model_fields_set

    profile = upsert_profile_for_user(
        user=current_user,
        name=payload.name if "name" in provided else None,
        age=payload.age if "age" in provided else None,
        skills=payload.skills if "skills" in provided else None,
        interests=payload.interests if "interests" in provided else None,
        future_goal=payload.future_goal if "future_goal" in provided else None,
        # Flags telling the service which fields to apply vs. leave alone.
        apply_name="name" in provided,
        apply_age="age" in provided,
        apply_skills="skills" in provided,
        apply_interests="interests" in provided,
        apply_future_goal="future_goal" in provided,
    )
    return ProfileResponse.model_validate(profile)
