"""API untuk aplikasi lain (baca saja). Autentikasi: header `X-API-Key: <kunci>` (atau `Authorization: Bearer <kunci>`).

Kunci dibuat superadmin di menu Akses API. Semua jam adalah jam dinding mesin (WIB), tanpa zona waktu.
"""
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from ..attendance import DEVIATION_LABELS, STATUS_LABELS, compute
from ..db import get_db
from ..deps import client_ip
from ..models import ApiKey, AttendanceLog, Crew, Device, Employee
from .api_keys import hash_key

router = APIRouter(prefix="/api/v1", tags=["API eksternal (v1)"])

MAX_DAYS = 31
MAX_EMPLOYEES = 500
MAX_SCANS = 5000


def api_client(request: Request, db: Session = Depends(get_db)) -> ApiKey:
    raw = request.headers.get("x-api-key") or ""
    auth = request.headers.get("authorization") or ""
    if not raw and auth.lower().startswith("bearer "):
        raw = auth[7:].strip()
    if not raw:
        raise HTTPException(401, "API key wajib (header X-API-Key)", headers={"WWW-Authenticate": "Bearer"})
    k = db.scalar(select(ApiKey).where(ApiKey.key_hash == hash_key(raw)))
    if not k or not k.is_active:
        raise HTTPException(401, "API key tidak valid atau sudah dicabut", headers={"WWW-Authenticate": "Bearer"})
    k.last_used_at = datetime.now(timezone.utc)
    k.last_used_ip = client_ip(request)
    k.use_count = (k.use_count or 0) + 1
    db.commit()
    return k


def _emp(e: Employee) -> dict:
    return {"pin": e.pin, "nik": e.nik, "name": e.name,
            "crew": e.crew.name if e.crew else None,
            "department": e.department.name if e.department else None,
            "site": e.site.name if e.site else None,
            "contractor": e.contractor.name if e.contractor else None}


def _emp_query(pins: str | None, crew: str | None, active: bool | None = True):
    stmt = select(Employee).options(joinedload(Employee.crew), joinedload(Employee.department),
                                    joinedload(Employee.site), joinedload(Employee.contractor))
    if active is not None:
        stmt = stmt.where(Employee.is_active.is_(active))
    if pins:
        stmt = stmt.where(Employee.pin.in_([p.strip() for p in pins.split(",") if p.strip()]))
    if crew:
        stmt = stmt.join(Crew, Crew.id == Employee.crew_id).where(func.lower(Crew.name) == crew.strip().lower())
    return stmt


@router.get("/employees", summary="Daftar karyawan")
def employees(
    pin: str | None = Query(None, description="Satu atau beberapa PIN, dipisah koma"),
    crew: str | None = Query(None, description="Nama kelompok, misalnya Field atau Office"),
    include_inactive: bool = False,
    db: Session = Depends(get_db), _: ApiKey = Depends(api_client),
):
    emps = db.scalars(_emp_query(pin, crew, None if include_inactive else True).order_by(Employee.name)).unique().all()
    return {"count": len(emps), "items": [{**_emp(e), "is_active": e.is_active} for e in emps]}


@router.get("/attendance", summary="Kehadiran per karyawan per tanggal")
def attendance(
    date_from: date = Query(..., description="YYYY-MM-DD"),
    date_to: date = Query(..., description="YYYY-MM-DD, maksimal 31 hari dari date_from"),
    pin: str | None = Query(None, description="Satu atau beberapa PIN, dipisah koma"),
    crew: str | None = Query(None, description="Nama kelompok, misalnya Field atau Office"),
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=MAX_EMPLOYEES, description="Jumlah karyawan per halaman"),
    db: Session = Depends(get_db), _: ApiKey = Depends(api_client),
):
    """Hasil olahan: rencana shift, shift aktual, jam masuk/pulang, terlambat, pulang cepat, status.
    Shift malam dicatat pada tanggal mulai shift. Status hari ini bisa `berlangsung` sampai shift selesai."""
    if date_to < date_from:
        raise HTTPException(400, "date_to sebelum date_from")
    if (date_to - date_from).days + 1 > MAX_DAYS:
        raise HTTPException(400, f"Rentang maksimal {MAX_DAYS} hari")
    stmt = _emp_query(pin, crew)
    total = db.scalar(select(func.count()).select_from(stmt.with_only_columns(Employee.id).subquery()))
    emps = db.scalars(stmt.order_by(Employee.name, Employee.id).offset((page - 1) * page_size).limit(page_size)).unique().all()
    res = compute(db, emps, date_from, date_to)
    items = []
    for e in emps:
        for r in res[e.id]:
            d = r.as_dict()
            items.append({
                **_emp(e), "date": d["date"],
                "plan_shift": d["plan_code"], "plan_start": d["plan_start"], "plan_end": d["plan_end"],
                "actual_shift": d["actual_code"], "actual_source": d["actual_source"],
                "shift_start": d["shift_start"], "shift_end": d["shift_end"],
                "time_in": d["time_in"], "time_out": d["time_out"], "scan_count": d["scan_count"],
                "late_minutes": d["late_minutes"], "early_minutes": d["early_minutes"], "work_minutes": d["work_minutes"],
                "status": d["status"], "status_label": d["status_label"],
                "off_code": d["off_code"], "absence": d["absence"], "holiday": d["holiday"],
                "deviation": d["deviation"], "deviation_label": d["deviation_label"],
                "correction_note": d["correction_note"],
            })
    return {"date_from": date_from, "date_to": date_to, "page": page, "page_size": page_size,
            "total_employees": total, "has_more": page * page_size < total,
            "status_labels": STATUS_LABELS, "deviation_labels": DEVIATION_LABELS, "items": items}


@router.get("/scans", summary="Scan mentah dari mesin (untuk sinkron bertahap)")
def scans(
    after_id: int = Query(0, ge=0, description="Ambil scan dengan id lebih besar dari ini. Simpan next_after_id untuk panggilan berikutnya."),
    date_from: date | None = Query(None, description="Opsional, YYYY-MM-DD"),
    date_to: date | None = Query(None, description="Opsional, YYYY-MM-DD"),
    pin: str | None = Query(None, description="Satu atau beberapa PIN, dipisah koma"),
    limit: int = Query(1000, ge=1, le=MAX_SCANS),
    db: Session = Depends(get_db), _: ApiKey = Depends(api_client),
):
    stmt = select(AttendanceLog).where(AttendanceLog.id > after_id)
    if date_from:
        stmt = stmt.where(AttendanceLog.punch_time >= datetime.combine(date_from, datetime.min.time()))
    if date_to:
        stmt = stmt.where(AttendanceLog.punch_time < datetime.combine(date_to + timedelta(days=1), datetime.min.time()))
    if pin:
        stmt = stmt.where(AttendanceLog.pin.in_([p.strip() for p in pin.split(",") if p.strip()]))
    rows = db.scalars(stmt.order_by(AttendanceLog.id).limit(limit)).all()
    emps = {e.pin: e for e in db.scalars(select(Employee).where(Employee.pin.in_({r.pin for r in rows})))} if rows else {}
    devs = {d.id: d.name for d in db.scalars(select(Device))}
    return {
        "count": len(rows), "has_more": len(rows) == limit,
        "next_after_id": rows[-1].id if rows else after_id,
        "items": [{"id": r.id, "pin": r.pin, "name": emps[r.pin].name if r.pin in emps else None,
                   "time": r.punch_time.isoformat(), "device": devs.get(r.device_id), "device_sn": r.device_sn,
                   "verify": r.status, "punch": r.punch} for r in rows],
    }
