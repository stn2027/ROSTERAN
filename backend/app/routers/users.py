"""User management and activity log: superadmin only."""
from datetime import date, datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, require_superadmin
from ..models import AuditLog, User
from ..security import hash_password
from .auth import MIN_PASSWORD

router = APIRouter(prefix="/api/users", tags=["users"])

Role = Literal["superadmin", "admin", "viewer"]
EMAIL_RE = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


def out(u: User) -> dict:
    return {
        "id": u.id,
        "email": u.email,
        "full_name": u.full_name,
        "role": u.role,
        "is_active": u.is_active,
        "must_change_password": u.must_change_password,
        "last_login_at": u.last_login_at,
        "created_at": u.created_at,
    }


def _active_superadmins(db: Session, exclude_id: int | None = None) -> int:
    q = select(func.count()).select_from(User).where(User.role == "superadmin", User.is_active.is_(True))
    if exclude_id:
        q = q.where(User.id != exclude_id)
    return db.scalar(q)


@router.get("")
def list_users(db: Session = Depends(get_db), _: User = Depends(require_superadmin)):
    return [out(u) for u in db.scalars(select(User).order_by(User.email))]


class UserCreate(BaseModel):
    email: str = Field(max_length=254, pattern=EMAIL_RE)
    full_name: str = Field("", max_length=120)
    role: Role = "viewer"
    password: str

    @field_validator("email")
    @classmethod
    def norm(cls, v: str) -> str:
        return v.strip().lower()


@router.post("")
def create_user(body: UserCreate, request: Request, db: Session = Depends(get_db),
                actor: User = Depends(require_superadmin)):
    if db.scalar(select(User).where(User.email == body.email)):
        raise HTTPException(409, "Email sudah terdaftar")
    if len(body.password) < MIN_PASSWORD:
        raise HTTPException(400, f"Password minimal {MIN_PASSWORD} karakter")
    u = User(email=body.email, full_name=body.full_name, role=body.role, password_hash=hash_password(body.password),
             must_change_password=True)
    db.add(u)
    db.flush()
    audit(db, actor, "user_create", "user", u.id, {"email": body.email, "role": body.role}, request)
    db.commit()
    return out(u)


class UserUpdate(BaseModel):
    full_name: str = Field("", max_length=120)
    role: Role
    is_active: bool


@router.put("/{user_id}")
def update_user(user_id: int, body: UserUpdate, request: Request, db: Session = Depends(get_db),
                actor: User = Depends(require_superadmin)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User tidak ditemukan")
    if u.id == actor.id and (body.role != "superadmin" or not body.is_active):
        raise HTTPException(400, "Tidak bisa menurunkan role atau menonaktifkan akun sendiri")
    losing_super = u.role == "superadmin" and u.is_active and (body.role != "superadmin" or not body.is_active)
    if losing_super and _active_superadmins(db, exclude_id=u.id) == 0:
        raise HTTPException(400, "Harus ada minimal satu superadmin aktif")
    before = {"full_name": u.full_name, "role": u.role, "is_active": u.is_active}
    if (not body.is_active and u.is_active) or body.role != u.role:
        u.token_version += 1  # role change or deactivation: force a fresh login
    u.full_name, u.role, u.is_active = body.full_name, body.role, body.is_active
    audit(db, actor, "user_update", "user", u.id, {"email": u.email, "dari": before, "ke": body.model_dump()}, request)
    db.commit()
    return out(u)


class ResetPassword(BaseModel):
    password: str


@router.post("/{user_id}/reset-password")
def reset_password(user_id: int, body: ResetPassword, request: Request, db: Session = Depends(get_db),
                   actor: User = Depends(require_superadmin)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User tidak ditemukan")
    if len(body.password) < MIN_PASSWORD:
        raise HTTPException(400, f"Password minimal {MIN_PASSWORD} karakter")
    u.password_hash = hash_password(body.password)
    u.token_version += 1
    u.must_change_password = u.id != actor.id
    audit(db, actor, "user_reset_password", "user", u.id, {"email": u.email}, request)
    db.commit()
    return {"ok": True}


@router.get("/activity")
def activity_log(
    q: str | None = None, action: str | None = None, user_id: int | None = None,
    date_from: date | None = None, date_to: date | None = None,
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db), _: User = Depends(require_superadmin),
):
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action) if not action.endswith("*") else \
            stmt.where(AuditLog.action.like(action[:-1].replace("%", "") + "%"))
    if user_id:
        stmt = stmt.where(AuditLog.user_id == user_id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(AuditLog.username.ilike(like), AuditLog.ip.ilike(like), AuditLog.entity_id == q.strip()))
    if date_from:
        stmt = stmt.where(AuditLog.at >= datetime.combine(date_from, time.min).astimezone())
    if date_to:
        stmt = stmt.where(AuditLog.at < datetime.combine(date_to + timedelta(days=1), time.min).astimezone())
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(AuditLog.id.desc()).offset((page - 1) * page_size).limit(page_size))
    return {
        "total": total, "page": page, "page_size": page_size,
        "actions": db.scalars(select(AuditLog.action).distinct().order_by(AuditLog.action)).all(),
        "items": [
            {"id": a.id, "at": a.at, "actor": a.username, "user_id": a.user_id, "ip": a.ip, "action": a.action,
             "entity": a.entity, "entity_id": a.entity_id, "detail": a.detail}
            for a in rows
        ],
    }
