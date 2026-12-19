import json
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List
import numpy as np
import pandas as pd

from app.core.config import get_settings
from app.schemas.models import DatasetProfile, RagChunkResult
from app.services.embedding_service import embed_texts


def _index_path(user_id: str, dataset_id: str) -> Path:
    settings = get_settings()
    safe_user = re.sub(r"[^a-zA-Z0-9._-]", "_", user_id)
    safe_dataset = re.sub(r"[^a-zA-Z0-9._-]", "_", dataset_id)
    index_dir = Path(settings.STORAGE_DIR) / "rag_index"
    index_dir.mkdir(parents=True, exist_ok=True)
    return index_dir / f"{safe_user}__{safe_dataset}.json"


def build_dataset_chunks(
    user_id: str,
    dataset_record: dict,
    profile: DatasetProfile,
    df: pd.DataFrame,
) -> List[Dict[str, Any]]:
    dataset_id = dataset_record["dataset_id"]
    worksheet = dataset_record.get("worksheet_name") or "default"
    dataset_name = dataset_record.get("name", dataset_record.get("original_filename", dataset_id))

    chunks: List[Dict[str, Any]] = []

    col_list_str = ", ".join(f"{c.name} ({c.semantic_type}, {c.dtype})" for c in profile.columns)
    chunks.append(
        {
            "chunk_type": "schema_overview",
            "column_names": [c.name for c in profile.columns],
            "text": (
                f"Dataset '{dataset_name}' (worksheet: {worksheet}) has {profile.row_count} rows "
                f"and {profile.column_count} columns. Quality score: {profile.quality_score}/100. "
                f"Columns: {col_list_str}."
            ),
        }
    )

    for col in profile.columns:
        parts = [
            f"Column '{col.name}' has semantic type '{col.semantic_type}' and dtype '{col.dtype}'.",
            f"Non-null: {col.non_null_count}, Missing: {col.missing_count} ({col.missing_percentage}%), Unique: {col.unique_count}.",
        ]
        if col.mean is not None:
            parts.append(
                f"Stats -> min: {col.min}, max: {col.max}, mean: {col.mean}, median: {col.median}, std: {col.std}, outliers: {col.outlier_count}."
            )
        elif col.min is not None and col.max is not None:
            parts.append(f"Range -> min: {col.min}, max: {col.max}.")

        if col.top_values:
            top_str = ", ".join(f"{tv['value']} ({tv['count']})" for tv in col.top_values)
            parts.append(f"Top values: {top_str}.")

        chunks.append(
            {
                "chunk_type": "column_profile",
                "column_names": [col.name],
                "data_type": col.semantic_type,
                "text": " ".join(parts),
            }
        )

    if profile.issues:
        issue_lines = [f"- [{i.severity}] {i.description}" for i in profile.issues[:15]]
        chunks.append(
            {
                "chunk_type": "quality_summary",
                "column_names": [i.column for i in profile.issues if i.column],
                "text": (
                    f"Data quality summary for '{dataset_name}': "
                    f"duplicates={profile.duplicate_row_count}, missing_cells={profile.total_missing_cells} "
                    f"({profile.missing_cell_percentage}%). Issues:\n" + "\n".join(issue_lines)
                ),
            }
        )

    if profile.correlation_matrix:
        corr_pairs = []
        cols = list(profile.correlation_matrix.keys())
        for i, c1 in enumerate(cols):
            for c2 in cols[i + 1 :]:
                val = profile.correlation_matrix[c1].get(c2, 0.0)
                corr_pairs.append(f"{c1} vs {c2}: {val}")
        if corr_pairs:
            chunks.append(
                {
                    "chunk_type": "correlation_summary",
                    "column_names": cols,
                    "text": f"Numerical column correlations in '{dataset_name}': " + "; ".join(corr_pairs[:20]),
                }
            )

    if not df.empty:
        sample_records = df.head(5).astype(object).fillna("").to_dict(orient="records")
        chunks.append(
            {
                "chunk_type": "sample_rows",
                "column_names": [str(c) for c in df.columns],
                "text": f"Representative sample rows from '{dataset_name}': {sample_records}",
            }
        )

    for ch in chunks:
        ch["user_id"] = user_id
        ch["dataset_id"] = dataset_id
        ch["worksheet_id"] = worksheet
        ch["source"] = dataset_record.get("original_filename", "")

    return chunks


def delete_dataset_vectors(user_id: str, dataset_id: str) -> None:
    path = _index_path(user_id, dataset_id)
    if path.exists():
        path.unlink()


def ingest_dataset_context(
    user_id: str,
    dataset_record: dict,
    profile: DatasetProfile,
    df: pd.DataFrame,
) -> Dict[str, Any]:
    dataset_id = dataset_record["dataset_id"]

    # Remove stale vectors for this dataset before re-indexing
    delete_dataset_vectors(user_id, dataset_id)

    chunks = build_dataset_chunks(user_id, dataset_record, profile, df)
    if not chunks:
        return {"chunks_indexed": 0, "embedding_provider": "none"}

    vectors, provider = embed_texts([c["text"] for c in chunks])
    records = []
    for chunk, vec in zip(chunks, vectors):
        point_id = str(
            uuid.uuid5(
                uuid.NAMESPACE_DNS,
                f"{user_id}:{dataset_id}:{chunk['chunk_type']}:{chunk.get('column_names')}",
            )
        )
        records.append(
            {
                "id": point_id,
                "vector": vec,
                "payload": {
                    "user_id": chunk["user_id"],
                    "dataset_id": chunk["dataset_id"],
                    "worksheet_id": chunk["worksheet_id"],
                    "column_names": chunk.get("column_names", []),
                    "data_type": chunk.get("data_type", "mixed"),
                    "chunk_type": chunk["chunk_type"],
                    "source": chunk["source"],
                    "text": chunk["text"],
                },
            }
        )

    path = _index_path(user_id, dataset_id)
    path.write_text(json.dumps(records), encoding="utf-8")
    return {"chunks_indexed": len(records), "embedding_provider": provider}


def retrieve_dataset_context(
    user_id: str,
    dataset_id: str,
    query: str,
    top_k: int = 6,
) -> List[RagChunkResult]:
    path = _index_path(user_id, dataset_id)
    if not path.exists():
        return []

    records = json.loads(path.read_text(encoding="utf-8"))
    if not records:
        return []

    vectors, _ = embed_texts([query])
    query_vec = np.asarray(vectors[0], dtype=np.float32)
    q_norm = float(np.linalg.norm(query_vec))

    scored: List[tuple[float, Dict[str, Any]]] = []
    for rec in records:
        vec = np.asarray(rec.get("vector", []), dtype=np.float32)
        v_norm = float(np.linalg.norm(vec))
        if q_norm > 0.0 and v_norm > 0.0 and vec.shape == query_vec.shape:
            score = float(np.dot(query_vec, vec) / (q_norm * v_norm))
        else:
            score = 0.0
        scored.append((score, rec))

    scored.sort(key=lambda item: item[0], reverse=True)

    results: List[RagChunkResult] = []
    for score, rec in scored[:top_k]:
        payload = rec.get("payload") or {}
        results.append(
            RagChunkResult(
                chunk_id=str(rec.get("id", "")),
                chunk_type=str(payload.get("chunk_type", "unknown")),
                score=round(score, 4),
                text=str(payload.get("text", "")),
                metadata={
                    "dataset_id": payload.get("dataset_id"),
                    "user_id": payload.get("user_id"),
                    "column_names": payload.get("column_names", []),
                    "chunk_type": payload.get("chunk_type"),
                },
            )
        )
    return results


def count_dataset_vectors(user_id: str, dataset_id: str) -> int:
    path = _index_path(user_id, dataset_id)
    if not path.exists():
        return 0
    records = json.loads(path.read_text(encoding="utf-8"))
    return len(records)
