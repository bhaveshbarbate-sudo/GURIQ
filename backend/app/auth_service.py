import bcrypt
import jwt
from datetime import datetime, timedelta
from typing import Optional
import os
from .supabase_client import supabase
import re
from collections import defaultdict
from time import time

SECRET_KEY = os.getenv("JWT_SECRET_KEY")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 1  # SHORT expiry for security
REFRESH_TOKEN_EXPIRE_DAYS = 7

if not SECRET_KEY or SECRET_KEY == "your-secret-key-change-this-in-production":
    raise ValueError("JWT_SECRET_KEY must be set in environment variables!")

# Rate limiting: track failed login attempts per email
login_attempts = defaultdict(lambda: {"count": 0, "first_attempt": None})
MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_DURATION = 900  # 15 minutes in seconds


def is_password_strong(password: str) -> tuple[bool, str]:
    """
    Validate password strength.
    Requirements:
    - Min 8 characters
    - At least 1 uppercase letter
    - At least 1 lowercase letter
    - At least 1 number
    - At least 1 special character
    """
    if len(password) < 8:
        return False, "Password must be at least 8 characters long"
    
    if not re.search(r"[A-Z]", password):
        return False, "Password must contain at least one uppercase letter"
    
    if not re.search(r"[a-z]", password):
        return False, "Password must contain at least one lowercase letter"
    
    if not re.search(r"\d", password):
        return False, "Password must contain at least one number"
    
    if not re.search(r"[!@#$%^&*()_+\-=\[\]{};':\"\\|,.<>\/?]", password):
        return False, "Password must contain at least one special character (!@#$%^&* etc)"
    
    return True, "Password is strong"


def check_rate_limit(email: str) -> tuple[bool, str]:
    """Check if user has exceeded login attempts"""
    attempt_info = login_attempts[email]
    current_time = time()
    
    # Reset if lockout expired
    if attempt_info["first_attempt"] and (current_time - attempt_info["first_attempt"]) > LOCKOUT_DURATION:
        login_attempts[email] = {"count": 0, "first_attempt": None}
        return True, ""
    
    # Check if locked out
    if attempt_info["count"] >= MAX_LOGIN_ATTEMPTS:
        remaining = int(LOCKOUT_DURATION - (current_time - attempt_info["first_attempt"]))
        return False, f"Too many login attempts. Try again in {remaining} seconds."
    
    return True, ""


def record_failed_attempt(email: str):
    """Record a failed login attempt"""
    attempt_info = login_attempts[email]
    if attempt_info["first_attempt"] is None:
        attempt_info["first_attempt"] = time()
    attempt_info["count"] += 1


def clear_login_attempts(email: str):
    """Clear login attempts after successful login"""
    if email in login_attempts:
        login_attempts[email] = {"count": 0, "first_attempt": None}


def hash_password(password: str) -> str:
    """Hash a password using bcrypt with salt"""
    salt = bcrypt.gensalt(rounds=12)  # 12 rounds for stronger hashing
    return bcrypt.hashpw(password.encode(), salt).decode()


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its hash"""
    try:
        return bcrypt.checkpw(plain_password.encode(), hashed_password.encode())
    except Exception:
        return False


def create_access_token(user_id: int, email: str) -> str:
    """Create a JWT access token (short-lived)"""
    payload = {
        "user_id": user_id,
        "email": email,
        "type": "access",
        "exp": datetime.utcnow() + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def create_refresh_token(user_id: int, email: str) -> str:
    """Create a JWT refresh token (long-lived)"""
    payload = {
        "user_id": user_id,
        "email": email,
        "type": "refresh",
        "exp": datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def verify_token(token: str) -> Optional[dict]:
    """Verify and decode a JWT token"""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None


def register_user(email: str, password: str, name: str = "") -> dict:
    """Register a new user with security checks"""
    try:
        # Input sanitization
        email = email.strip().lower()
        name = name.strip()[:100]  # Limit name length
        
        # Validate email format (pydantic handles this, but double-check)
        if not re.match(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$", email):
            return {"error": "Invalid email format"}
        
        # Check password strength
        is_strong, msg = is_password_strong(password)
        if not is_strong:
            return {"error": msg}
        
        # Check if user already exists (don't leak this in error)
        existing = supabase.table("users").select("id").eq("email", email).execute()
        if existing.data:
            # Generic error message for security
            return {"error": "Registration failed. Please try again or log in."}
        
        # Hash password
        hashed_pw = hash_password(password)
        
        # Insert user
        result = supabase.table("users").insert({
            "email": email,
            "password_hash": hashed_pw,
            "name": name
        }).execute()
        
        if result.data:
            user = result.data[0]
            access_token = create_access_token(int(user["id"]), user["email"])
            refresh_token = create_refresh_token(int(user["id"]), user["email"])
            
            return {
                "access_token": access_token,
                "refresh_token": refresh_token,
                "token_type": "bearer",
                "user": {
                    "id": str(user["id"]),
                    "email": user["email"],
                    "name": user.get("name", "")
                }
            }
        return {"error": "Registration failed. Please try again."}
    
    except Exception as e:
        # Don't expose internal errors
        print(f"Registration error: {str(e)}")
        return {"error": "Registration failed. Please try again."}


def login_user(email: str, password: str) -> dict:
    """Login a user with rate limiting"""
    try:
        email = email.strip().lower()
        
        # Check rate limit
        allowed, msg = check_rate_limit(email)
        if not allowed:
            return {"error": msg}
        
        # Get user from database
        result = supabase.table("users").select("*").eq("email", email).execute()
        
        if not result.data:
            record_failed_attempt(email)
            # Generic error message (don't leak if user exists)
            return {"error": "Invalid email or password"}
        
        user = result.data[0]
        
        # Verify password
        if not verify_password(password, user["password_hash"]):
            record_failed_attempt(email)
            return {"error": "Invalid email or password"}
        
        # Clear rate limit on successful login
        clear_login_attempts(email)
        
        # Create tokens
        access_token = create_access_token(int(user["id"]), user["email"])
        refresh_token = create_refresh_token(int(user["id"]), user["email"])
        
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "user": {
                "id": str(user["id"]),
                "email": user["email"],
                "name": user.get("name", "")
            }
        }
    except Exception as e:
        print(f"Login error: {str(e)}")
        return {"error": "Login failed. Please try again."}


def refresh_access_token(refresh_token: str) -> dict:
    """Generate new access token from refresh token"""
    try:
        payload = verify_token(refresh_token)
        
        if not payload or payload.get("type") != "refresh":
            return {"error": "Invalid refresh token"}
        
        user_id = payload.get("user_id")
        email = payload.get("email")
        
        new_access_token = create_access_token(user_id, email)
        
        return {
            "access_token": new_access_token,
            "token_type": "bearer"
        }
    except Exception as e:
        print(f"Token refresh error: {str(e)}")
        return {"error": "Failed to refresh token"}


def get_user_from_token(token: str) -> Optional[dict]:
    """Extract user info from token"""
    payload = verify_token(token)
    if payload and payload.get("type") == "access":
        return {
            "user_id": payload.get("user_id"),
            "email": payload.get("email")
        }
    return None