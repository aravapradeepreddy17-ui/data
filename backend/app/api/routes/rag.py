from fastapi import APIRouter, Depends

from app.core.security import AuthenticatedUser, ensure_ownership, get_current_user
from app.repositories.store import datasets_repo
from app.schemas.models import RagIngestResponse, RagRetrieveRequest, RagRetrieveResponse, RagStatusResponse
from app.services.profiling_service import generate_dataset_profile
from app.services.rag_service import count_dataset_vectors, ingest_dataset_context, retrieve_dataset_context
from app.services.storage_service import load_dataset_dataframe

router = APIRouter(prefix="/rag", tags=["RAG"])


@router.post("/ingest/{dataset_id}", response_model=RagIngestResponse)
async def ingest_dataset(dataset_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    record = ensure_ownership(datasets_repo.get(dataset_id), user.uid, "Dataset")
    version = record.get("active_version", "original")
    df = load_dataset_dataframe(record, version=version)
    profile = generate_dataset_profile(dataset_id, df)
    res = ingest_dataset_context(user.uid, record, profile, df)
    datasets_repo.update(dataset_id, {"rag_status": "indexed", "processing_status": "indexed"})
    return RagIngestResponse(
        dataset_id=dataset_id,
        status="indexed",
        chunks_indexed=res["chunks_indexed"],
        embedding_provider=res["embedding_provider"],
    )


@router.post("/retrieve", response_model=RagRetrieveResponse)
async def retrieve_context(payload: RagRetrieveRequest, user: AuthenticatedUser = Depends(get_current_user)):
    ensure_ownership(datasets_repo.get(payload.dataset_id), user.uid, "Dataset")
    results = retrieve_dataset_context(user.uid, payload.dataset_id, payload.query, payload.top_k)
    return RagRetrieveResponse(dataset_id=payload.dataset_id, query=payload.query, results=results)


@router.get("/status/{dataset_id}", response_model=RagStatusResponse)
async def rag_status(dataset_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    record = ensure_ownership(datasets_repo.get(dataset_id), user.uid, "Dataset")
    try:
        cnt = count_dataset_vectors(user.uid, dataset_id)
    except Exception:
        cnt = 0
    return RagStatusResponse(
        dataset_id=dataset_id,
        rag_status=record.get("rag_status", "not_indexed"),
        chunks_count=cnt,
    )
