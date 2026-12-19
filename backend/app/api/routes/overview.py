from fastapi import APIRouter, Depends

from app.core.security import AuthenticatedUser, get_current_user
from app.repositories.store import analyses_repo, conversations_repo, dashboards_repo, datasets_repo

router = APIRouter(prefix="/overview", tags=["Overview"])


@router.get("")
async def get_overview(user: AuthenticatedUser = Depends(get_current_user)):
    datasets = datasets_repo.list_by_field("owner_id", user.uid)
    analyses = analyses_repo.list_by_field("user_id", user.uid)
    conversations = conversations_repo.list_by_field("user_id", user.uid)
    dashboards = dashboards_repo.list_by_field("user_id", user.uid)

    total_rows = sum(int(d.get("row_count", 0)) for d in datasets)
    total_columns = sum(int(d.get("column_count", 0)) for d in datasets)
    total_charts = sum(1 for a in analyses if a.get("visualization"))

    return {
        "metrics": {
            "total_datasets": len(datasets),
            "total_rows": total_rows,
            "total_columns": total_columns,
            "total_conversations": len(conversations),
            "total_charts": total_charts,
            "total_analyses": len(analyses),
            "total_dashboards": len(dashboards),
        },
        "recent_datasets": datasets[:5],
        "recent_analyses": [
            {
                "analysis_id": a.get("analysis_id"),
                "dataset_id": a.get("dataset_id"),
                "question": a.get("question"),
                "intent": a.get("intent"),
                "status": a.get("status"),
                "created_at": a.get("created_at"),
            }
            for a in analyses[:5]
        ],
    }
