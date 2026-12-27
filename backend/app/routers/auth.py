from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..deps import audit, client_ip, current_user
from ..models import User
from ..security import create_token, decode_token, hash_password, login_limiter, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])

MIN_PASSWORD = 6


def user_out(u: User) -> dict:
    imp = getattr(u, "_impersonator", None)
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role,
            "must_change_password": False if imp else u.must_change_password,
            "impersonator": {"id": imp.id, "email": imp.email, "full_name": imp.full_name} if imp else None}


def set_session(response: Response, user: User, imp: User | None = None) -> None:
    response.set_cookie(
        settings.cookie_name,
        create_token(user.id, user.token_version, (imp.id, imp.token_version) if imp else None),
        max_age=(min(settings.token_hours, 2) if imp else settings.token_hours) * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )


class LoginIn(BaseModel):
    email: str  # email or username (the first superadmin has a plain username)
    password: str


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    ip = client_ip(request) or "-"
    key = f"{email}|{ip}"
    if login_limiter.blocked(key):
        raise HTTPException(429, "Terlalu banyak percobaan gagal. Coba lagi 5 menit lagi.")
    user = db.scalar(select(User).where(User.email == email))
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        login_limiter.fail(key)
        reason = "tidak_terdaftar" if not user else "nonaktif" if not user.is_active else "password_salah"
        audit(db, None, "login_failed", "user", user.id if user else None, {"alasan": reason}, request, actor=email[:254])
        db.commit()
        raise HTTPException(401, "Username/email atau password salah")
    login_limiter.reset(key)
    user.last_login_at = datetime.now(timezone.utc)
    audit(db, user, "login", request=request)
    db.commit()
    set_session(response, user)
    return user_out(user)


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    payload = decode_token(request.cookies.get(settings.cookie_name) or "")
    user = db.get(User, int(payload["sub"])) if payload else None
    if user and user.token_version == payload.get("tv"):
        audit(db, user, "logout", request=request)
        db.commit()
    response.delete_cookie(settings.cookie_name, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_out(user)


class ChangePasswordIn(BaseModel):
    old_password: str
    new_password: str
    confirm_password: str


@router.post("/change-password")
def change_password(
    body: ChangePasswordIn, request: Request, response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    if getattr(user, "_impersonator", None):
        raise HTTPException(403, "Tidak bisa ganti password saat impersonate")
    if not verify_password(body.old_password, user.password_hash):
        raise HTTPException(400, "Password lama salah")
    if len(body.new_password) < MIN_PASSWORD:
        raise HTTPException(400, f"Password baru minimal {MIN_PASSWORD} karakter")
    if body.new_password != body.confirm_password:
        raise HTTPException(400, "Ulangi password baru tidak sama")
    if body.new_password == body.old_password:
        raise HTTPException(400, "Password baru harus berbeda dari password lama")
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1  # logs out every other session
    user.must_change_password = False
    audit(db, user, "change_password", "user", user.id, request=request)
    db.commit()
    set_session(response, user)  # keep the current session
    return {"ok": True, "message": "Password berhasil diganti. Sesi di perangkat lain sudah dikeluarkan."}


# ---------------------------------------------------------------- impersonate (superadmin)


@router.post("/impersonate/{uid}")
def impersonate(uid: int, request: Request, response: Response, user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    if getattr(user, "_impersonator", None):
        raise HTTPException(400, "Sedang impersonate. Kembali ke akun Anda dulu.")
    if user.role != "superadmin":
        raise HTTPException(403, "Hanya superadmin")
    target = db.get(User, uid)
    if not target or not target.is_active:
        raise HTTPException(404, "Pengguna tidak ditemukan atau nonaktif")
    if target.id == user.id:
        raise HTTPException(400, "Tidak bisa impersonate diri sendiri")
    audit(db, user, "impersonate_start", "user", target.id, {"sebagai": target.email}, request)
    db.commit()
    set_session(response, target, imp=user)
    target._impersonator = user
    return user_out(target)


@router.post("/impersonate-stop")
def impersonate_stop(request: Request, response: Response, user: User = Depends(current_user),
                     db: Session = Depends(get_db)):
    imp = getattr(user, "_impersonator", None)
    if not imp:
        raise HTTPException(400, "Tidak sedang impersonate")
    audit(db, imp, "impersonate_stop", "user", user.id, {"sebagai": user.email}, request)
    db.commit()
    set_session(response, imp)
    return user_out(imp)
