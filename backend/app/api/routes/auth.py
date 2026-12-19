from datetime import datetime, timezone
from fastapi import APIRouter, Depends

from app.core.security import AuthenticatedUser, get_current_user
from app.repositories.store import users_repo
from app.schemas.models import AuthVerifyResponse, UserPreferencesUpdate, UserProfile

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.post("/verify", response_model=AuthVerifyResponse)
async def verify_auth(user: AuthenticatedUser = Depends(get_current_user)):
    existing = users_repo.get(user.uid)
    now = _now()
    if not existing:
        users_repo.create(
            user.uid,
            {
                "uid": user.uid,
                "email": user.email,
                "name": user.name or (user.email.split("@")[0] if user.email else "Analyst"),
                "theme": "light",
                "created_at": now,
                "updated_at": now,
            },
        )
    return AuthVerifyResponse(uid=user.uid, email=user.email, name=user.name, auth_mode=user.auth_mode)


@router.get("/me", response_model=UserProfile)
async def get_profile(user: AuthenticatedUser = Depends(get_current_user)):
    existing = users_repo.get(user.uid)
    now = _now()
    if not existing:
        existing = users_repo.create(
            user.uid,
            {
                "uid": user.uid,
                "email": user.email,
                "name": user.name or (user.email.split("@")[0] if user.email else "Analyst"),
                "theme": "light",
                "created_at": now,
                "updated_at": now,
            },
        )
    return UserProfile(**existing)


@router.put("/me", response_model=UserProfile)
async def update_profile(
    payload: UserPreferencesUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
):
    existing = users_repo.get(user.uid)
    now = _now()
    if not existing:
        existing = users_repo.create(
            user.uid,
            {
                "uid": user.uid,
                "email": user.email,
                "name": user.name or "Analyst",
                "theme": "light",
                "created_at": now,
                "updated_at": now,
            },
        )
    updates = {"updated_at": now}
    if payload.name is not None:
        updates["name"] = payload.name
    if payload.theme is not None:
        updates["theme"] = payload.theme
    updated = users_repo.update(user.uid, updates) or existing
    return UserProfile(**updated)
