import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.config import get_settings
from app.core.firebase import get_firestore_client


class BaseRepository:
    """
    Unified repository supporting Firestore in production and thread-safe local
    JSON collection files when LOCAL_DEV_MODE=true and Firestore is not configured.
    """

    def __init__(self, collection_name: str):
        self.collection_name = collection_name
        self._lock = threading.RLock()

    def _local_file(self) -> Path:
        settings = get_settings()
        return Path(settings.STORAGE_DIR) / "db" / f"{self.collection_name}.json"

    def _read_local(self) -> Dict[str, Dict[str, Any]]:
        path = self._local_file()
        if not path.exists():
            return {}
        try:
            with path.open("r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def _write_local(self, data: Dict[str, Dict[str, Any]]) -> None:
        path = self._local_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, default=str)
        tmp.replace(path)

    def create(self, doc_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        db = get_firestore_client()
        if db is not None:
            db.collection(self.collection_name).document(doc_id).set(data)
            return data

        with self._lock:
            store = self._read_local()
            store[doc_id] = data
            self._write_local(store)
        return data

    def get(self, doc_id: str) -> Optional[Dict[str, Any]]:
        db = get_firestore_client()
        if db is not None:
            snap = db.collection(self.collection_name).document(doc_id).get()
            return snap.to_dict() if snap.exists else None

        with self._lock:
            return self._read_local().get(doc_id)

    def update(self, doc_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        db = get_firestore_client()
        if db is not None:
            ref = db.collection(self.collection_name).document(doc_id)
            snap = ref.get()
            if not snap.exists:
                return None
            ref.update(updates)
            merged = snap.to_dict() or {}
            merged.update(updates)
            return merged

        with self._lock:
            store = self._read_local()
            if doc_id not in store:
                return None
            store[doc_id].update(updates)
            self._write_local(store)
            return store[doc_id]

    def delete(self, doc_id: str) -> bool:
        db = get_firestore_client()
        if db is not None:
            ref = db.collection(self.collection_name).document(doc_id)
            if not ref.get().exists:
                return False
            ref.delete()
            return True

        with self._lock:
            store = self._read_local()
            if doc_id not in store:
                return False
            del store[doc_id]
            self._write_local(store)
            return True

    def list_by_field(
        self,
        field: str,
        value: Any,
        order_by: Optional[str] = "created_at",
        descending: bool = True,
    ) -> List[Dict[str, Any]]:
        db = get_firestore_client()
        if db is not None:
            query = db.collection(self.collection_name).where(field, "==", value)
            docs = [d.to_dict() for d in query.stream()]
        else:
            with self._lock:
                docs = [
                    doc for doc in self._read_local().values() if doc.get(field) == value
                ]

        if order_by:
            docs.sort(key=lambda x: str(x.get(order_by, "")), reverse=descending)
        return docs

    def list_by_filters(
        self,
        filters: Dict[str, Any],
        order_by: Optional[str] = "created_at",
        descending: bool = True,
    ) -> List[Dict[str, Any]]:
        db = get_firestore_client()
        if db is not None:
            query = db.collection(self.collection_name)
            for k, v in filters.items():
                query = query.where(k, "==", v)
            docs = [d.to_dict() for d in query.stream()]
        else:
            with self._lock:
                docs = [
                    doc
                    for doc in self._read_local().values()
                    if all(doc.get(k) == v for k, v in filters.items())
                ]

        if order_by:
            docs.sort(key=lambda x: str(x.get(order_by, "")), reverse=descending)
        return docs


users_repo = BaseRepository("users")
datasets_repo = BaseRepository("datasets")
cleaning_history_repo = BaseRepository("cleaning_history")
conversations_repo = BaseRepository("conversations")
messages_repo = BaseRepository("messages")
analyses_repo = BaseRepository("analyses")
dashboards_repo = BaseRepository("dashboards")
reports_repo = BaseRepository("reports")
