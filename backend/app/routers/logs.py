from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..excel import build_sheet, xlsx_response
from ..models import AttendanceLog, Department, Device, DeviceUser, Employee, Site, User

router = APIRouter(prefix="/api/logs", tags=["logs"])

EXPORT_LIMIT = 300_000


def _query(date_from, date_to, q, device_id, site_id, unknown_only):
    if date_to < date_from:
        raise HTTPException(400, "Tanggal akhir sebelum tanggal awal")
    stmt = (
        select(AttendanceLog, Employee.name, Employee.nik, Device.name.label("device_name"),
               Site.name.label("site_name"), Department.name.label("department_name"))
        .join(Device, Device.id == AttendanceLog.device_id)
        .outerjoin(Employee, Employee.pin == AttendanceLog.pin)
        .outerjoin(Site, Site.id == Device.site_id)
        .outerjoin(Department, Department.id == Employee.department_id)
        .where(AttendanceLog.punch_time >= datetime.combine(date_from, time.min),
               AttendanceLog.punch_time < datetime.combine(date_to + timedelta(days=1), time.min))
    )
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(AttendanceLog.pin.ilike(like), Employee.name.ilike(like), Employee.nik.ilike(like)))
    if device_id:
        stmt = stmt.where(AttendanceLog.device_id == device_id)
    if site_id:
        stmt = stmt.where(Device.site_id == site_id)
    if unknown_only:
        stmt = stmt.where(Employee.id.is_(None))
    return stmt


def _row(log: AttendanceLog, name, nik, device_name, site_name, dept_name, device_user_names) -> dict:
    return {
        "id": log.id, "pin": log.pin, "punch_time": log.punch_time, "status": log.status, "punch": log.punch,
        "device_id": log.device_id, "device_sn": log.device_sn, "device_name": device_name, "site_name": site_name,
        "employee_name": name, "nik": nik, "department_name": dept_name, "known": name is not None,
        "device_user_name": device_user_names.get(log.pin) if name is None else None,
    }


@router.get("")
def list_logs(
    date_from: date | None = None, date_to: date | None = None,
    q: str | None = None, device_id: int | None = None, site_id: int | None = None, unknown_only: bool = False,
    page: int = Query(1, ge=1), page_size: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db), _: User = Depends(current_user),
):
    date_from = date_from or date.today()
    date_to = date_to or date_from
    stmt = _query(date_from, date_to, q, device_id, site_id, unknown_only)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.execute(stmt.order_by(AttendanceLog.punch_time.desc(), AttendanceLog.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    unknown = {r[0].pin for r in rows if r[1] is None}
    du = dict(db.execute(select(DeviceUser.pin, DeviceUser.name).where(DeviceUser.pin.in_(unknown))).all()) if unknown else {}
    return {"total": total, "page": page, "page_size": page_size, "items": [_row(*r, du) for r in rows]}


@router.get("/export.xlsx")
def export_logs(
    date_from: date | None = None, date_to: date | None = None,
    q: str | None = None, device_id: int | None = None, site_id: int | None = None, unknown_only: bool = False,
    db: Session = Depends(get_db), _: User = Depends(current_user),
):
    date_from = date_from or date.today()
    date_to = date_to or date_from
    stmt = _query(date_from, date_to, q, device_id, site_id, unknown_only)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    if total > EXPORT_LIMIT:
        raise HTTPException(400, f"Terlalu banyak data ({total} baris). Persempit rentang tanggal (maks {EXPORT_LIMIT}).")
    du = dict(db.execute(select(DeviceUser.pin, DeviceUser.name)).all())
    result = db.execute(stmt.order_by(AttendanceLog.punch_time, AttendanceLog.id)).yield_per(5000)
    rows = (
        [r[0].punch_time.date(), r[0].punch_time.time(), r[0].pin, r[2], r[1] or du.get(r[0].pin),
         "Ya" if r[1] is not None else "Belum di master", r[5], r[3], r[4], r[0].device_sn]
        for r in result
    )
    wb = build_sheet("Log Absen", ["Tanggal", "Jam", "PIN", "NIK", "Nama", "Terdaftar", "Departemen", "Mesin", "Site", "SN Mesin"],
                     rows, [12, 10, 14, 16, 30, 16, 20, 20, 16, 18])
    return xlsx_response(wb, f"log-absen_{date_from}_{date_to}.xlsx")
