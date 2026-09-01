"""
Introduction Router
-------------------
HTTP endpoints for the introduction setup flow.

Endpoints:
- GET  /introduction/state     ->  Returns the authenticated user's
                                  introduction state.
- POST /introduction/submit    ->  Submits the user's introduction
                                  answers.

Security notes:
- All endpoints require a valid Bearer JWT.
- Authentication is enforced via the `get_current_user` dependency.
- Ownership is derived from the authenticated User — the client
  cannot supply a user_id.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.dependencies import get_current_user
from app.core.rate_limiter import rate_limit_general
from app.modules.introduction.schemas import (
    IntroductionStateResponse,
    IntroductionSubmitRequest,
)
from app.modules.introduction.service import (
    IntroductionPersistenceError,
    get_intro_state,
    submit_intro_data,
)
from app.modules.users.models import User


logger = logging.getLogger(__name__)

router = APIRouter()


@router.get(
    "/state",
    response_model=IntroductionStateResponse,
    status_code=status.HTTP_200_OK,
    summary="Get introduction state",
    dependencies=[Depends(rate_limit_general)],
)
def get_intro_state_endpoint(
    current_user: User = Depends(get_current_user),
) -> IntroductionStateResponse:
    """
    Return the currently authenticated user's introduction state.
    """
    try:
        state = get_intro_state(current_user)
    except IntroductionPersistenceError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Introduction state is temporarily unavailable.",
        )

    return IntroductionStateResponse(**state)


@router.post(
    "/submit",
    response_model=IntroductionStateResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit introduction data",
    dependencies=[Depends(rate_limit_general)],
)
def post_submit_intro(
    payload: IntroductionSubmitRequest,
    current_user: User = Depends(get_current_user),
) -> IntroductionStateResponse:
    """
    Submit the authenticated user's introduction answers.
    """
    # Build the data dict — only include non-None fields
    data = {k: v for k, v in payload.model_dump().items() if v is not None}

    try:
        submit_intro_data(current_user, data)
    except IntroductionPersistenceError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not save introduction data. Please try again.",
        )

    # Return the updated state
    state = get_intro_state(current_user)
    return IntroductionStateResponse(**state)
