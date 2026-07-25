from pydantic import BaseModel, EmailStr
from typing import Optional


class UserRegister(BaseModel):
    email: EmailStr
    password: str
    name: Optional[str] = ""
    
    class Config:
        description = "User registration with strong password validation"


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class RefreshTokenInput(BaseModel):
    refresh_token: str


class UserResponse(BaseModel):
    id: str
    email: str
    name: Optional[str] = ""


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    user: Optional[UserResponse] = None


class OnboardingInput(BaseModel):
    name: str
    focus_area: str
    timeline: str
    challenge: str
    priority: str
    weekly_time: str
    learning_style: str


class RoadmapResponse(BaseModel):
    roadmap: str
    prompt: str


class RoadmapItem(BaseModel):
    id: int
    user_id: int
    name: str
    focus_area: str
    timeline: str
    challenge: str
    priority: str
    weekly_time: str
    learning_style: str
    roadmap: str
    created_at: str
