from fastapi import APIRouter

from app.modules.ai.router import router as ai_router
from app.modules.auth.router import router as auth_router
from app.modules.content.router import router as content_router
from app.modules.evaluations.router import router as evaluations_router
from app.modules.memory.router import router as memory_router
from app.modules.missions.router import router as missions_router
from app.modules.onboarding.router import router as onboarding_router
from app.modules.roadmap.router import router as roadmap_router
from app.modules.introduction.router import router as introduction_router
from app.modules.progress.router import router as progress_router
from app.modules.users.router import router as users_router

from .health import router as health_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router, prefix="/auth")
api_router.include_router(users_router, prefix="/users")
api_router.include_router(ai_router, prefix="/ai")
api_router.include_router(onboarding_router, prefix="/onboarding")
# Phase 1: Content Foundation endpoints
api_router.include_router(content_router, prefix="/content")
# Phase 2.5: existing roadmap endpoints (POST /roadmap, GET /roadmap)
api_router.include_router(roadmap_router, prefix="/roadmap")
# Phase 2.8: modification & rebuild endpoints (PATCH /roadmaps/{id},
# POST /roadmaps/rebuild). The same router is mounted under the
# plural prefix so the new endpoints are exposed at /roadmaps/...
# while the existing /roadmap endpoints remain unchanged for
# backward compatibility.
api_router.include_router(roadmap_router, prefix="/roadmaps")
# Phase 2.9a: mission system foundation endpoints
# (POST /missions, GET /missions/today).
api_router.include_router(missions_router, prefix="/missions")
# Phase 2.9c: Nova AI evaluation read endpoints
# (GET /evaluations/attempts/{attempt_id},
# GET /evaluations/attempts/{attempt_id}/{evaluation_type}).
api_router.include_router(evaluations_router, prefix="/evaluations")
# Phase 2.9d-B: Memory semantic search endpoints
# (GET /memory/search)
api_router.include_router(memory_router, prefix="/memory")
# Phase 2.9f: Growth & Progress System endpoints (Task 9)
# (GET /progress, GET /progress/achievements, GET /progress/weekly_reviews)
api_router.include_router(progress_router, prefix="/progress")
# Introduction setup endpoint
api_router.include_router(introduction_router, prefix="/introduction")
