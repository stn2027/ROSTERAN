"""Kelola API key untuk aplikasi lain (superadmin). Kunci asli hanya ditampilkan sekali saat dibuat."""
import hashlib
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, require_superadmin
from ..models import ApiKey, User

router = APIRouter(prefix="/api/api-keys", tags=["api-keys"])

KEY_PREFIX = "rst_"


def hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _row(k: ApiKey, users: dict[int, str]) -> dict:
    return {"id": k.id, "name": k.name, "prefix": k.prefix, "is_active": k.is_active,
            "created_at": k.created_at, "created_by": users.get(k.created_by),
            "last_used_at": k.last_used_at, "last_used_ip": k.last_used_ip, "use_count": k.use_count}


@router.get("")
def list_keys(db: Session = Depends(get_db), _: User = Depends(require_superadmin)):
    users = {u.id: u.email for u in db.scalars(select(User))}
    return [_row(k, users) for k in db.scalars(select(ApiKey).order_by(ApiKey.is_active.desc(), ApiKey.id.desc()))]


class KeyIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)


@router.post("")
def create_key(body: KeyIn, request: Request, db: Session = Depends(get_db), user: User = Depends(require_superadmin)):
    raw = KEY_PREFIX + secrets.token_urlsafe(32)
    k = ApiKey(name=body.name.strip(), prefix=raw[:12], key_hash=hash_key(raw), created_by=user.id)
    db.add(k)
    db.flush()
    audit(db, user, "api_key_create", "api_key", k.id, {"name": k.name, "prefix": k.prefix}, request)
    db.commit()
    db.refresh(k)
    return {**_row(k, {user.id: user.email}), "key": raw}


@router.delete("/{key_id}")
def revoke_key(key_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(require_superadmin)):
    k = db.get(ApiKey, key_id)
    if not k:
        raise HTTPException(404, "API key tidak ditemukan")
    if k.is_active:
        k.is_active = False
        audit(db, user, "api_key_revoke", "api_key", k.id, {"name": k.name, "prefix": k.prefix}, request)
        db.commit()
    return {"ok": True}
