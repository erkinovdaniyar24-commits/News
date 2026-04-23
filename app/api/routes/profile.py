import json
from fastapi import APIRouter, Request, HTTPException
from app.schemas.news import UserProfile

router = APIRouter()


@router.post("/profile/register", response_model=UserProfile, status_code=201)
async def register_profile(body: UserProfile, request: Request):
    """Save user profile to Redis. Returns saved profile with generated user_id."""
    key = f"profile:{body.user_id}"
    await request.app.state.redis.set(key, body.model_dump_json())
    return body


@router.get("/profile/{user_id}", response_model=UserProfile)
async def get_profile(user_id: str, request: Request):
    """Retrieve a saved user profile."""
    raw = await request.app.state.redis.get(f"profile:{user_id}")
    if not raw:
        raise HTTPException(status_code=404, detail=f"Profile '{user_id}' not found")
    return UserProfile(**json.loads(raw))


@router.put("/profile/{user_id}", response_model=UserProfile)
async def update_profile(user_id: str, body: UserProfile, request: Request):
    """Update an existing profile (full replace)."""
    key = f"profile:{user_id}"
    if not await request.app.state.redis.exists(key):
        raise HTTPException(status_code=404, detail=f"Profile '{user_id}' not found")
    body.user_id = user_id
    await request.app.state.redis.set(key, body.model_dump_json())
    return body
