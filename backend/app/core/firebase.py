import json
from pathlib import Path
from typing import Any, Optional

from app.core.config import get_settings
from app.core.logging import logger

_firebase_app = None
_firestore_client = None
_has_service_account = False
_google_request = None


def init_firebase() -> bool:
    global _firebase_app, _firestore_client, _has_service_account
    settings = get_settings()
    if not settings.firebase_configured:
        return False
    if _firebase_app is not None:
        return True

    try:
        import firebase_admin
        from firebase_admin import credentials, firestore

        cred = None
        cred_path = settings.FIREBASE_CREDENTIALS_PATH.strip()
        if cred_path:
            if cred_path.startswith("{"):
                cred = credentials.Certificate(json.loads(cred_path))
            elif Path(cred_path).exists():
                cred = credentials.Certificate(cred_path)

        _has_service_account = cred is not None

        options = {}
        if settings.FIREBASE_PROJECT_ID.strip():
            options["projectId"] = settings.FIREBASE_PROJECT_ID.strip()

        if firebase_admin._apps:
            _firebase_app = firebase_admin.get_app()
        elif cred is not None:
            _firebase_app = firebase_admin.initialize_app(cred, options or None)
        else:
            _firebase_app = firebase_admin.initialize_app(options=options or None)

        if _has_service_account:
            try:
                _firestore_client = firestore.client(app=_firebase_app)
                logger.info("Firebase Admin SDK & Firestore initialized successfully.")
            except Exception as fs_exc:
                _firestore_client = None
                logger.warning("Firestore initialization failed (%s): %s", type(fs_exc).__name__, fs_exc)
        else:
            _firestore_client = None
            logger.info(
                "Firebase Auth initialized (projectId=%s) using public-key JWT verification; Firestore requires service account credentials.",
                settings.FIREBASE_PROJECT_ID.strip() or "default",
            )
        return True
    except Exception as exc:
        logger.warning("Firebase initialization failed (%s): %s", type(exc).__name__, exc)
        _firebase_app = None
        _firestore_client = None
        _has_service_account = False
        return False


def get_firestore_client() -> Optional[Any]:
    if _firebase_app is None:
        init_firebase()
    return _firestore_client


def verify_id_token(token: str) -> dict:
    global _google_request
    if _firebase_app is None:
        init_firebase()
    if _firebase_app is None:
        raise RuntimeError("Firebase is not configured.")

    if _has_service_account:
        from firebase_admin import auth

        return auth.verify_id_token(token, app=_firebase_app)

    settings = get_settings()
    project_id = settings.FIREBASE_PROJECT_ID.strip()
    if not project_id:
        raise RuntimeError("FIREBASE_PROJECT_ID is required for Firebase ID token verification.")

    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token

    if _google_request is None:
        _google_request = google_requests.Request()

    decoded = google_id_token.verify_firebase_token(
        token,
        _google_request,
        audience=project_id,
        clock_skew_in_seconds=60,
    )
    if "uid" not in decoded:
        uid = decoded.get("user_id") or decoded.get("sub")
        if uid:
            decoded["uid"] = uid
    return decoded
