from .schemas import OnboardingInput
from supabase import create_client
import os

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY")

if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
    raise ValueError("SUPABASE_URL and SUPABASE_SERVICE_KEY must be set in environment variables")

supabase = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)


def save_onboarding(data: OnboardingInput, roadmap: str, user_id: int) -> dict:
    """Save onboarding response to Supabase with user association"""
    try:
        payload = {
            "user_id": user_id,
            "name": data.name,
            "focus_area": data.focus_area,
            "timeline": data.timeline,
            "challenge": data.challenge,
            "priority": data.priority,
            "weekly_time": data.weekly_time,
            "learning_style": data.learning_style,
            "roadmap": roadmap,
        }

        response = supabase.table("onboarding_responses").insert(payload).execute()

        if response.data:
            return {"success": True, "id": response.data[0]["id"]}
        return {"success": False, "error": "Failed to save roadmap"}

    except Exception as e:
        print(f"Supabase insert error: {str(e)}")
        raise Exception(f"Failed to save roadmap: {str(e)}")