import re
from pathlib import Path
from typing import Any, Optional
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.firebase import verify_id_token
from app.core.logging import logger

bearer_scheme = HTTPBearer(auto_error=False)

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


class AuthenticatedUser(BaseModel):
    uid: str
    email: Optional[str] = None
    name: Optional[str] = None
    auth_mode: str = "firebase"


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    x_dev_user_id: Optional[str] = Header(default=None, alias="X-Dev-User-Id"),
    x_dev_user_email: Optional[str] = Header(default=None, alias="X-Dev-User-Email"),
) -> AuthenticatedUser:
    settings = get_settings()

    if settings.LOCAL_DEV_MODE:
        if credentials and credentials.credentials.startswith("dev:"):
            parts = credentials.credentials.split(":", 2)
            uid = parts[1].strip() if len(parts) > 1 and parts[1].strip() else ""
            email = parts[2].strip() if len(parts) > 2 else f"{uid}@local.dev"
            if uid:
                return AuthenticatedUser(uid=uid, email=email, name=uid, auth_mode="local_dev")
        if (not credentials or not credentials.credentials) and x_dev_user_id and x_dev_user_id.strip():
            uid = x_dev_user_id.strip()
            return AuthenticatedUser(
                uid=uid,
                email=x_dev_user_email or f"{uid}@local.dev",
                name=uid,
                auth_mode="local_dev",
            )

    if settings.firebase_configured:
        if not credentials or not credentials.credentials:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing authentication token.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        try:
            decoded = verify_id_token(credentials.credentials)
            uid = decoded.get("uid")
            if not uid:
                logger.warning("Firebase token verification failed: missing uid claim.")
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid Firebase authentication token.",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            return AuthenticatedUser(
                uid=uid,
                email=decoded.get("email"),
                name=decoded.get("name"),
                auth_mode="firebase",
            )
        except HTTPException:
            raise
        except RuntimeError as exc:
            logger.error("Firebase configuration error during token verification: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Firebase authentication is misconfigured on the server.",
            )
        except Exception as exc:
            exc_name = type(exc).__name__
            exc_msg = str(exc)
            logger.warning("Firebase token verification failed at verify_id_token (%s): %s", exc_name, exc_msg)
            if "CertificateFetchError" in exc_name or "TransportError" in exc_name:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Unable to fetch Firebase verification certificates.",
                )
            if "Expired" in exc_name or "expired" in exc_msg.lower():
                detail = "Firebase authentication token has expired."
            elif "Revoked" in exc_name:
                detail = "Firebase authentication token has been revoked."
            else:
                detail = "Invalid or expired Firebase authentication token."
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=detail,
                headers={"WWW-Authenticate": "Bearer"},
            )

    if settings.LOCAL_DEV_MODE:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide a Firebase token or local dev user credentials.",
        )

    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Authentication service is not configured.",
    )


def ensure_ownership(record: Optional[dict], user_id: str, resource_name: str = "Resource") -> dict:
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{resource_name} not found.")
    owner = record.get("owner_id") or record.get("user_id")
    if owner != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"You do not have permission to access this {resource_name.lower()}.",
        )
    return record


def sanitize_filename(filename: str) -> str:
    base = Path(filename).name
    cleaned = re.sub(r"[^a-zA-Z0-9._-]", "_", base)
    return cleaned or "uploaded_file"


def sanitize_export_value(val: Any) -> Any:
    if isinstance(val, str) and val.startswith(FORMULA_PREFIXES):
        return "'" + val
    return val
