import os
from pathlib import Path
from typing import Optional
import json

from fastapi import FastAPI, HTTPException, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, StreamingResponse

from .llm_client import generate_roadmap, generate_roadmap_stream
from .schemas import (
    OnboardingInput, RoadmapResponse, UserRegister, UserLogin,
    TokenResponse, RoadmapItem, RefreshTokenInput
)
from .supabase_client import save_onboarding, supabase
from .auth_service import (
    register_user, login_user, get_user_from_token, refresh_access_token
)

app = FastAPI(
    title="GURIQ Roadmap API",
    description="FastAPI backend for generating GURIQ onboarding roadmaps with LiteLLM.",
    version="0.2.0",
)

# Secure CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8000",
        "http://localhost:3000",
        "http://127.0.0.1:8000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
    max_age=3600,
)


# Helper function to extract and validate JWT token
async def get_current_user(authorization: Optional[str] = Header(None)):
    """Extract and validate user from Authorization header"""
    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Missing authorization header. Please log in."
        )

    try:
        if not authorization.startswith("Bearer "):
            raise HTTPException(
                status_code=401,
                detail="Invalid authorization header format. Use 'Bearer <token>'"
            )

        token = authorization.replace("Bearer ", "").strip()

        if not token:
            raise HTTPException(status_code=401, detail="Token is empty")

        user = get_user_from_token(token)
        if not user:
            raise HTTPException(
                status_code=401,
                detail="Invalid or expired token. Please log in again."
            )
        return user

    except HTTPException:
        raise
    except Exception as e:
        print(f"Token validation error: {str(e)}")
        raise HTTPException(status_code=401, detail="Invalid token")


# ============ AUTH ENDPOINTS ============

@app.post("/register", response_model=TokenResponse)
async def register(payload: UserRegister):
    """
    Register a new user with email and password.

    Password requirements:
    - Min 8 characters
    - At least 1 uppercase letter
    - At least 1 lowercase letter
    - At least 1 number
    - At least 1 special character (!@#$%^&* etc)
    """
    result = register_user(payload.email, payload.password, payload.name)
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@app.post("/login", response_model=TokenResponse)
async def login(payload: UserLogin):
    """
    Login with email and password.
    Returns access token and refresh token.
    Rate limited to 5 attempts per 15 minutes.
    """
    result = login_user(payload.email, payload.password)
    if "error" in result:
        raise HTTPException(status_code=401, detail=result["error"])
    return result


@app.post("/refresh-token", response_model=TokenResponse)
async def refresh_token(payload: RefreshTokenInput):
    """
    Generate a new access token using a refresh token.
    Use this endpoint when your access token expires.
    """
    result = refresh_access_token(payload.refresh_token)
    if "error" in result:
        raise HTTPException(status_code=401, detail=result["error"])
    return result


# ============ PROTECTED ROADMAP ENDPOINTS ============

@app.post("/roadmap", response_model=RoadmapResponse)
async def roadmap(
    payload: OnboardingInput,
    current_user: dict = Depends(get_current_user)
):
    """
    Generate a personalized roadmap (PROTECTED - requires authentication).
    Non-streaming — waits for full generation then returns it in one response.
    The generated roadmap is automatically saved to your account.
    """
    try:
        if len(payload.name) > 100:
            raise HTTPException(status_code=400, detail="Name too long (max 100 chars)")
        if len(payload.challenge) > 500:
            raise HTTPException(status_code=400, detail="Challenge description too long (max 500 chars)")

        roadmap_text = generate_roadmap(payload)

        save_result = save_onboarding(
            payload,
            roadmap_text,
            current_user["user_id"]
        )

        if not save_result.get("success"):
            raise Exception("Failed to save roadmap")

        return RoadmapResponse(
            roadmap=roadmap_text,
            prompt="Generated with LiteLLM and Groq (gpt-oss-120b)",
        )

    except HTTPException:
        raise
    except Exception as exc:
        print(f"Roadmap generation error: {str(exc)}")
        raise HTTPException(status_code=500, detail="Failed to generate roadmap. Please try again.")


@app.post("/roadmap-stream")
async def roadmap_stream(
    payload: OnboardingInput,
    current_user: dict = Depends(get_current_user)
):
    """
    Generate a personalized roadmap with streaming output (PROTECTED).
    Streams text chunks as Server-Sent Events so the frontend can show
    progress instead of waiting for the whole response.

    NOTE: the full roadmap is only saved to Supabase AFTER the stream
    finishes — the save step happens inside the generator, once all
    chunks have been yielded.
    """
    if len(payload.name) > 100:
        raise HTTPException(status_code=400, detail="Name too long (max 100 chars)")
    if len(payload.challenge) > 500:
        raise HTTPException(status_code=400, detail="Challenge description too long (max 500 chars)")

    def event_generator():
        full_text = ""
        try:
            for chunk in generate_roadmap_stream(payload):
                full_text += chunk
                yield f"data: {json.dumps({'text': chunk})}\n\n"

            # Save the complete roadmap once streaming is done
            save_result = save_onboarding(payload, full_text, current_user["user_id"])
            if not save_result.get("success"):
                yield f"data: {json.dumps({'error': 'Roadmap generated but failed to save.'})}\n\n"

            yield f"data: {json.dumps({'done': True})}\n\n"

        except Exception as exc:
            print(f"Roadmap stream error: {str(exc)}")
            yield f"data: {json.dumps({'error': 'Failed to generate roadmap. Please try again.'})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.get("/api/roadmaps")
async def get_roadmaps(current_user: dict = Depends(get_current_user)):
    """
    Fetch all of your saved roadmaps (PROTECTED - requires authentication).
    Returns most recent first.
    """
    try:
        response = supabase.table("onboarding_responses").select("*").eq(
            "user_id",
            current_user["user_id"]
        ).order("created_at", desc=True).execute()

        return response.data

    except Exception as exc:
        print(f"Fetch roadmaps error: {str(exc)}")
        raise HTTPException(
            status_code=500,
            detail="Failed to fetch roadmaps. Please try again."
        )

@app.delete("/api/roadmaps/{roadmap_id}")
async def delete_roadmap(
    roadmap_id: int, 
    current_user: dict = Depends(get_current_user)
):
    """
    Delete a specific roadmap (PROTECTED - requires authentication).
    Only allows deletion of roadmaps owned by the logged-in user.
    """
    try:
        # First verify the roadmap belongs to this user
        response = supabase.table("onboarding_responses").select("*").eq(
            "id", roadmap_id
        ).eq("user_id", current_user["user_id"]).execute()
        
        if not response.data:
            raise HTTPException(status_code=404, detail="Roadmap not found")
        
        # Delete the roadmap
        delete_response = supabase.table("onboarding_responses").delete().eq(
            "id", roadmap_id
        ).execute()
        
        return {"success": True, "message": "Roadmap deleted"}
    
    except HTTPException:
        raise
    except Exception as exc:
        print(f"Delete roadmap error: {str(exc)}")
        raise HTTPException(status_code=500, detail="Failed to delete roadmap")


# ============ FRONTEND SERVING ============
# Single source of truth for serving frontend files — the /static mount
# that used to exist here as well was dead code (this catch-all always
# won first) and has been removed.

frontend_out = Path(__file__).parent.parent.parent / "guriq-frontend" / "out"

if frontend_out.exists():
    app.mount("/_next", StaticFiles(directory=frontend_out / "_next"), name="_next")


@app.get("/{full_path:path}")
async def serve_frontend(full_path: str):
    """Serve frontend files; fallback to index.html for SPA routing"""
    file_path = frontend_out / full_path
    if file_path.exists() and file_path.is_file():
        return FileResponse(file_path)

    index_file = frontend_out / "index.html"
    if index_file.exists():
        return FileResponse(index_file)

    return {"error": "Frontend not found. Run 'npm run build' in guriq-frontend."}


@app.get("/")
async def root():
    """Root redirects to frontend"""
    index_file = frontend_out / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": "GURIQ backend is ready. Frontend not built yet."}