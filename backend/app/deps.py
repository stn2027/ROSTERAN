from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import AuditLog, User
from .security import decode_token


ROLES = ("superadmin", "admin", "viewer")
# paths still allowed while the user must change the password
PASSWORD_CHANGE_PATHS = {"/api/auth/me", "/api/auth/change-password", "/api/auth/logout"}


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(settings.cookie_name)
    payload = decode_token(token) if token else None
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Silakan login")
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active or user.token_version != payload.get("tv"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesi berakhir, silakan login lagi")
    user._impersonator = None
    if payload.get("imp"):
        imp = db.get(User, int(payload["imp"]))
        if not imp or not imp.is_active or imp.role != "superadmin" or imp.token_version != payload.get("itv"):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesi impersonate berakhir, silakan login lagi")
        user._impersonator = imp
        return user
    if user.must_change_password and request.url.path not in PASSWORD_CHANGE_PATHS:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Ganti password dulu sebelum memakai aplikasi")
    return user


def require_admin(user: User = Depends(current_user)) -> User:
    """Operational changes: admin and superadmin."""
    if user.role not in ("admin", "superadmin"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Hanya admin")
    return user


def require_superadmin(user: User = Depends(current_user)) -> User:
    """Users, settings, activity log, device config, biometric data."""
    if user.role != "superadmin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Hanya superadmin")
    return user


def client_ip(request: Request | None) -> str | None:
    if request is None:
        return None
    return request.headers.get("x-real-ip") or (request.client.host if request.client else None)


def audit(db: Session, user: User | None, action: str, entity: str | None = None, entity_id=None, detail=None,
          request: Request | None = None, actor: str | None = None):
    db.add(
        AuditLog(
            user_id=user.id if user else None,
            username=(f"{imp.email} sebagai {user.email}"[:254] if (imp := getattr(user, "_impersonator", None)) else user.email) if user else actor,
            ip=client_ip(request),
            action=action,
            entity=entity,
            entity_id=str(entity_id) if entity_id is not None else None,
            detail=detail,
        )
    )
