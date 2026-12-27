"""Fingerprint backup status. No endpoint returns template data."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, current_user, require_admin, require_superadmin
from ..device_service import is_hikvision
from ..fingerprint_service import HIK_UNSUPPORTED, disabled_reason
from ..models import Device, Employee, Fingerprint, User
from .devices import enqueue, job_out

router = APIRouter(prefix="/api", tags=["fingerprints"])


@router.get("/fingerprints/summary")
def summary(db: Session = Depends(get_db), _: User = Depends(current_user)):
    backed = select(Fingerprint.pin).distinct()
    active = select(func.count()).select_from(Employee).where(Employee.is_active.is_(True))
    return {
        "enabled": disabled_reason() is None,
        "disabled_reason": disabled_reason(),
        "templates": db.scalar(select(func.count()).select_from(Fingerprint)),
        "employees_with_backup": db.scalar(select(func.count()).select_from(
            select(Employee.id).where(Employee.pin.in_(backed)).subquery())),
        "active_employees": db.scalar(active),
        "active_without_backup": db.scalar(active.where(Employee.pin.not_in(backed))),
        "devices": [
            {"id": d.id, "name": d.name, "last_fp_sync_at": d.last_fp_sync_at, "last_fp_count": d.last_fp_count,
             "last_fp_error": d.last_fp_error}
            for d in db.scalars(select(Device).order_by(Device.name))
        ],
    }


@router.get("/fingerprints/employee/{employee_id}")
def employee_fingers(employee_id: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    e = db.get(Employee, employee_id)
    if not e:
        raise HTTPException(404, "Karyawan tidak ditemukan")
    rows = db.scalars(select(Fingerprint).where(Fingerprint.pin == e.pin).order_by(Fingerprint.finger_index))
    return [
        {"finger_index": f.finger_index, "size": f.size, "source_device_sn": f.source_device_sn,
         "captured_at": f.captured_at, "updated_at": f.updated_at, "last_seen_at": f.last_seen_at}
        for f in rows
    ]


@router.delete("/fingerprints/employee/{employee_id}")
def delete_employee_fingers(employee_id: int, db: Session = Depends(get_db), admin: User = Depends(require_superadmin)):
    """Delete the server copy only (e.g. employee left). The device is not touched."""
    e = db.get(Employee, employee_id)
    if not e:
        raise HTTPException(404, "Karyawan tidak ditemukan")
    n = db.execute(delete(Fingerprint).where(Fingerprint.pin == e.pin)).rowcount
    audit(db, admin, "fingerprint.delete", "employee", e.id, {"pin": e.pin, "jumlah": n})
    db.commit()
    return {"deleted": n}


@router.post("/devices/{device_id}/fingerprints/pull")
def pull_fingers(device_id: int, db: Session = Depends(get_db), admin: User = Depends(require_superadmin)):
    d = db.get(Device, device_id)
    if not d:
        raise HTTPException(404, "Mesin tidak ditemukan")
    reason = HIK_UNSUPPORTED if is_hikvision(d) else disabled_reason()
    if reason:
        raise HTTPException(409, reason)
    job = enqueue(db, device_id, "fingerprints", admin)
    audit(db, admin, "fingerprint.pull_request", "device", device_id)
    db.commit()
    return job_out(job)
