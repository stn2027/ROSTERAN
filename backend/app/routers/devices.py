import ipaddress
import re
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, current_user, require_admin, require_superadmin
from ..device_service import device_has_logs, security_flags
from ..models import Device, DeviceJob, DeviceUser, PullRun, User
from ..security import encrypt_secret

router = APIRouter(prefix="/api", tags=["devices"])


def out(d: Device) -> dict:
    return {
        "id": d.id, "name": d.name, "vendor": d.vendor, "username": d.username, "use_https": d.use_https,
        "login_rejected": d.login_rejected, "face_count": d.face_count, "site_id": d.site_id, "site_name": d.site.name if d.site else None,
        "ip": d.ip, "port": d.port, "force_udp": d.force_udp, "timezone": d.timezone, "is_active": d.is_active,
        "notes": d.notes, "online": d.online, "last_check_at": d.last_check_at, "last_ok_at": d.last_ok_at,
        "last_error": d.last_error, "serial_number": d.serial_number, "device_name": d.device_name,
        "firmware": d.firmware, "platform": d.platform, "mac": d.mac, "device_time": d.device_time,
        "time_offset_seconds": d.time_offset_seconds, "user_count": d.user_count, "user_cap": d.user_cap,
        "finger_count": d.finger_count, "finger_cap": d.finger_cap, "record_count": d.record_count,
        "record_cap": d.record_cap, "admin_count": d.admin_count, "last_pull_at": d.last_pull_at,
        "security_flags": security_flags(d),
    }


class DeviceIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    vendor: Literal["zk", "hikvision"] = "zk"
    site_id: int | None = None
    ip: str
    port: int = Field(4370, ge=1, le=65535)
    comm_key: str | None = None  # ZK Comm Key or Hikvision password; None/blank on update = unchanged
    username: str = Field("", max_length=32)  # hikvision only
    use_https: bool = False  # hikvision only
    force_udp: bool = False
    timezone: str = "Asia/Jakarta"
    is_active: bool = True
    notes: str = ""

    @field_validator("ip")
    @classmethod
    def valid_ip(cls, v: str) -> str:
        try:
            return str(ipaddress.ip_address(v.strip()))
        except ValueError as e:
            raise ValueError("IP tidak valid") from e

    @model_validator(mode="after")
    def vendor_fields(self) -> "DeviceIn":
        if self.comm_key is not None and self.comm_key.strip() == "":
            self.comm_key = None
        if self.vendor == "hikvision":
            self.username, self.force_udp = self.username.strip(), False
            if not re.fullmatch(r'[^\s":\\]+', self.username):
                raise ValueError("Username mesin wajib diisi, tanpa spasi, titik dua, atau tanda kutip")
            if self.comm_key and len(self.comm_key) > 64:
                raise ValueError("Password mesin maksimal 64 karakter")
            return self
        self.username, self.use_https = "", False
        if self.comm_key is not None:
            key = self.comm_key.strip()
            if not (key.isascii() and key.isdigit()) or len(key) > 9:
                raise ValueError("Comm Key harus angka")
            self.comm_key = str(int(key))
        return self

    @field_validator("timezone")
    @classmethod
    def valid_tz(cls, v: str) -> str:
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError) as e:
            raise ValueError("Zona waktu tidak dikenal") from e
        return v


def enqueue(db: Session, device_id: int, kind: str, user: User | None) -> DeviceJob:
    existing = db.scalar(select(DeviceJob).where(DeviceJob.device_id == device_id, DeviceJob.kind == kind,
                                                 DeviceJob.status.in_(["pending", "running"])))
    if existing:
        return existing
    job = DeviceJob(device_id=device_id, kind=kind, requested_by=user.id if user else None)
    db.add(job)
    db.flush()
    return job


def job_out(j: DeviceJob) -> dict:
    return {"id": j.id, "device_id": j.device_id, "kind": j.kind, "status": j.status, "created_at": j.created_at,
            "started_at": j.started_at, "finished_at": j.finished_at, "result": j.result, "error": j.error}


@router.get("/devices")
def list_devices(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return [out(d) for d in db.scalars(select(Device).order_by(Device.name))]


@router.get("/devices/{device_id}")
def get_device(device_id: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    d = db.get(Device, device_id)
    if not d:
        raise HTTPException(404, "Mesin tidak ditemukan")
    return out(d)


@router.post("/devices")
def create_device(body: DeviceIn, db: Session = Depends(get_db), admin: User = Depends(require_superadmin)):
    if db.scalar(select(Device).where(Device.ip == body.ip, Device.port == body.port)):
        raise HTTPException(409, "Mesin dengan IP dan port ini sudah terdaftar")
    if body.vendor == "hikvision" and not body.comm_key:
        raise HTTPException(422, "Password mesin wajib diisi")
    data = body.model_dump(exclude={"comm_key"})
    d = Device(**data, comm_key_enc=encrypt_secret(body.comm_key or "0"))
    db.add(d)
    db.flush()
    job = enqueue(db, d.id, "check", admin)
    audit(db, admin, "device_create", "device", d.id, data)
    db.commit()
    return {**out(d), "job": job_out(job)}


@router.put("/devices/{device_id}")
def update_device(device_id: int, body: DeviceIn, db: Session = Depends(get_db), admin: User = Depends(require_superadmin)):
    d = db.get(Device, device_id)
    if not d:
        raise HTTPException(404, "Mesin tidak ditemukan")
    if db.scalar(select(Device).where(Device.ip == body.ip, Device.port == body.port, Device.id != device_id)):
        raise HTTPException(409, "Mesin dengan IP dan port ini sudah terdaftar")
    if body.vendor != d.vendor:
        if device_has_logs(db, device_id):
            raise HTTPException(409, "Mesin sudah punya log. Tambahkan mesin baru untuk merek lain.")
        if not body.comm_key:
            raise HTTPException(422, "Isi ulang password atau Comm Key saat mengganti merek mesin")
    if body.comm_key is not None or (body.ip, body.port, body.username) != (d.ip, d.port, d.username):
        d.login_rejected = False
    data = body.model_dump(exclude={"comm_key"})
    for k, v in data.items():
        setattr(d, k, v)
    if body.comm_key is not None:
        d.comm_key_enc = encrypt_secret(body.comm_key)
    audit(db, admin, "device_update", "device", d.id, {**data, "comm_key_changed": body.comm_key is not None})
    db.commit()
    return out(d)


@router.delete("/devices/{device_id}")
def delete_device(device_id: int, db: Session = Depends(get_db), admin: User = Depends(require_superadmin)):
    d = db.get(Device, device_id)
    if not d:
        raise HTTPException(404, "Mesin tidak ditemukan")
    if device_has_logs(db, device_id):
        raise HTTPException(409, "Mesin sudah punya log di aplikasi. Nonaktifkan saja.")
    db.delete(d)
    audit(db, admin, "device_delete", "device", device_id, {"name": d.name, "ip": d.ip})
    db.commit()
    return {"ok": True}


@router.post("/devices/{device_id}/check")
def check(device_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if not db.get(Device, device_id):
        raise HTTPException(404, "Mesin tidak ditemukan")
    job = enqueue(db, device_id, "check", admin)
    db.commit()
    return job_out(job)


@router.post("/devices/{device_id}/pull")
def pull(device_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    d = db.get(Device, device_id)
    if not d:
        raise HTTPException(404, "Mesin tidak ditemukan")
    job = enqueue(db, device_id, "pull", admin)
    audit(db, admin, "device_pull_request", "device", device_id)
    db.commit()
    return job_out(job)


@router.post("/devices/pull-all")
def pull_all(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Tarik log dari semua mesin aktif (tombol Muat Data di Dashboard)."""
    jobs = [enqueue(db, d.id, "pull", admin) for d in db.scalars(
        select(Device).where(Device.is_active.is_(True), Device.login_rejected.is_(False)))]
    audit(db, admin, "device_pull_all", "device", None, {"devices": len(jobs)})
    db.commit()
    return [job_out(j) for j in jobs]


@router.get("/jobs/{job_id}")
def get_job(job_id: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    j = db.get(DeviceJob, job_id)
    if not j:
        raise HTTPException(404, "Job tidak ditemukan")
    return job_out(j)


@router.get("/devices/{device_id}/pulls")
def pulls(device_id: int, limit: int = 50, db: Session = Depends(get_db), _: User = Depends(current_user)):
    rows = db.scalars(select(PullRun).where(PullRun.device_id == device_id).order_by(PullRun.id.desc()).limit(min(limit, 500)))
    return [{"id": r.id, "trigger": r.trigger, "started_at": r.started_at, "finished_at": r.finished_at,
             "status": r.status, "records_on_device": r.records_on_device, "fetched": r.fetched,
             "inserted": r.inserted, "error": r.error} for r in rows]


@router.get("/devices/{device_id}/users")
def device_users(device_id: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    rows = db.scalars(select(DeviceUser).where(DeviceUser.device_id == device_id).order_by(DeviceUser.pin))
    return [{"uid": u.uid, "pin": u.pin, "name": u.name, "privilege": u.privilege,
             "is_admin": u.privilege == 14, "has_password": u.has_password, "card": u.card,
             "synced_at": u.synced_at} for u in rows]
