import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, status

from app.core.security import AuthenticatedUser, ensure_ownership, get_current_user
from app.repositories.store import dashboards_repo, datasets_repo
from app.schemas.models import DashboardCreate, DashboardUpdate

router = APIRouter(prefix="/dashboards", tags=["Dashboards"])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_dashboard(payload: DashboardCreate, user: AuthenticatedUser = Depends(get_current_user)):
    ensure_ownership(datasets_repo.get(payload.dataset_id), user.uid, "Dataset")
    dash_id = f"dash_{uuid.uuid4().hex[:12]}"
    now = _now()
    doc = {
        "dashboard_id": dash_id,
        "user_id": user.uid,
        "dataset_id": payload.dataset_id,
        "title": payload.title.strip(),
        "description": payload.description.strip(),
        "cards": [c.model_dump() for c in payload.cards],
        "created_at": now,
        "updated_at": now,
    }
    dashboards_repo.create(dash_id, doc)
    return doc


@router.get("")
async def list_dashboards(user: AuthenticatedUser = Depends(get_current_user)):
    items = dashboards_repo.list_by_field("user_id", user.uid)
    return {"dashboards": items}


@router.get("/{dashboard_id}")
async def get_dashboard(dashboard_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    return ensure_ownership(dashboards_repo.get(dashboard_id), user.uid, "Dashboard")


@router.put("/{dashboard_id}")
async def update_dashboard(
    dashboard_id: str,
    payload: DashboardUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
):
    ensure_ownership(dashboards_repo.get(dashboard_id), user.uid, "Dashboard")
    updates = {"updated_at": _now()}
    if payload.title is not None:
        updates["title"] = payload.title.strip()
    if payload.description is not None:
        updates["description"] = payload.description.strip()
    if payload.cards is not None:
        updates["cards"] = [c.model_dump() for c in payload.cards]
    return dashboards_repo.update(dashboard_id, updates)


@router.delete("/{dashboard_id}")
async def delete_dashboard(dashboard_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    ensure_ownership(dashboards_repo.get(dashboard_id), user.uid, "Dashboard")
    dashboards_repo.delete(dashboard_id)
    return {"deleted": True, "dashboard_id": dashboard_id}
