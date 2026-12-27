import re

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from openpyxl import Workbook
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from ..db import get_db
from ..deps import audit, current_user, require_admin
from ..excel import build_sheet, read_rows, xlsx_response
from ..models import AttendanceLog, Contractor, Crew, Department, Device, DeviceUser, Employee, Fingerprint, Site, User

router = APIRouter(prefix="/api/employees", tags=["employees"])


def out(e: Employee, last_punch=None, devices=None) -> dict:
    return {
        "id": e.id, "pin": e.pin, "nik": e.nik, "name": e.name,
        "department_id": e.department_id, "department_name": e.department.name if e.department else None,
        "site_id": e.site_id, "site_name": e.site.name if e.site else None,
        "contractor_id": e.contractor_id, "contractor_name": e.contractor.name if e.contractor else None,
        "crew_id": e.crew_id, "crew_name": e.crew.name if e.crew else None,
        "is_active": e.is_active, "notes": e.notes, "source": e.source,
        "last_punch": last_punch, "devices": devices or [],
    }


def _filtered(q, site_id, department_id, contractor_id, active, crew_id=None):
    stmt = select(Employee)
    if crew_id:
        stmt = stmt.where(Employee.crew_id == crew_id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Employee.name.ilike(like), Employee.pin.ilike(like), Employee.nik.ilike(like)))
    if site_id:
        stmt = stmt.where(Employee.site_id == site_id)
    if department_id:
        stmt = stmt.where(Employee.department_id == department_id)
    if contractor_id:
        stmt = stmt.where(Employee.contractor_id == contractor_id)
    if active is not None:
        stmt = stmt.where(Employee.is_active == active)
    return stmt


@router.get("")
def list_employees(
    q: str | None = None, site_id: int | None = None, department_id: int | None = None,
    contractor_id: int | None = None, active: bool | None = None, crew_id: int | None = None,
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db), _: User = Depends(current_user),
):
    stmt = _filtered(q, site_id, department_id, contractor_id, active, crew_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(
        stmt.options(joinedload(Employee.department), joinedload(Employee.site), joinedload(Employee.contractor),
                 joinedload(Employee.crew))
        .order_by(Employee.name).offset((page - 1) * page_size).limit(page_size)
    ).all()
    pins = [e.pin for e in rows]
    last = dict(db.execute(select(AttendanceLog.pin, func.max(AttendanceLog.punch_time))
                           .where(AttendanceLog.pin.in_(pins)).group_by(AttendanceLog.pin)).all()) if pins else {}
    devs: dict[str, list[str]] = {}
    if pins:
        for pin, name in db.execute(select(DeviceUser.pin, Device.name).join(Device, Device.id == DeviceUser.device_id)
                                    .where(DeviceUser.pin.in_(pins))):
            devs.setdefault(pin, []).append(name)
    fps = dict(db.execute(select(Fingerprint.pin, func.count()).where(Fingerprint.pin.in_(pins))
                          .group_by(Fingerprint.pin)).all()) if pins else {}
    return {"total": total, "page": page, "page_size": page_size,
            "items": [{**out(e, last.get(e.pin), devs.get(e.pin)), "fp_count": fps.get(e.pin, 0)} for e in rows]}


class EmployeeIn(BaseModel):
    pin: str = Field(min_length=1, max_length=32)
    nik: str | None = Field(None, max_length=32)
    name: str = Field(min_length=1, max_length=120)
    department_id: int | None = None
    site_id: int | None = None
    contractor_id: int | None = None
    crew_id: int | None = None
    is_active: bool = True
    notes: str = ""


@router.post("")
def create_employee(body: EmployeeIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    pin = body.pin.strip()
    if db.scalar(select(Employee).where(Employee.pin == pin)):
        raise HTTPException(409, "PIN sudah terdaftar")
    e = Employee(**{**body.model_dump(), "pin": pin}, source="manual")
    db.add(e)
    db.flush()
    audit(db, admin, "employee_create", "employee", e.id, body.model_dump())
    db.commit()
    db.refresh(e)
    return out(e)


@router.put("/{emp_id}")
def update_employee(emp_id: int, body: EmployeeIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    e = db.get(Employee, emp_id)
    if not e:
        raise HTTPException(404, "Karyawan tidak ditemukan")
    pin = body.pin.strip()
    if db.scalar(select(Employee).where(Employee.pin == pin, Employee.id != emp_id)):
        raise HTTPException(409, "PIN sudah dipakai karyawan lain")
    for k, v in {**body.model_dump(), "pin": pin}.items():
        setattr(e, k, v)
    audit(db, admin, "employee_update", "employee", e.id, body.model_dump())
    db.commit()
    db.refresh(e)
    return out(e)


class ImportDeviceIn(BaseModel):
    device_id: int | None = None


@router.post("/import-device")
def import_from_device(body: ImportDeviceIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Create employees for device users whose PIN is not in the master yet (app DB only)."""
    stmt = select(DeviceUser).order_by(DeviceUser.pin)
    if body.device_id:
        stmt = stmt.where(DeviceUser.device_id == body.device_id)
    existing = set(db.scalars(select(Employee.pin)))
    created = 0
    for du in db.scalars(stmt):
        if du.pin in existing:
            continue
        site_id = db.scalar(select(Device.site_id).where(Device.id == du.device_id))
        db.add(Employee(pin=du.pin, nik=du.pin, name=du.name or du.pin, site_id=site_id, source="device"))
        existing.add(du.pin)
        created += 1
    audit(db, admin, "employee_import_device", "employee", None, {"device_id": body.device_id, "created": created})
    db.commit()
    return {"created": created}


@router.get("/unknown-pins")
def unknown_pins(db: Session = Depends(get_db), _: User = Depends(current_user)):
    """PINs that appear in logs but have no employee record."""
    rows = db.execute(
        select(AttendanceLog.pin, func.count(), func.min(AttendanceLog.punch_time), func.max(AttendanceLog.punch_time))
        .where(~AttendanceLog.pin.in_(select(Employee.pin)))
        .group_by(AttendanceLog.pin).order_by(func.max(AttendanceLog.punch_time).desc())
    ).all()
    names = dict(db.execute(select(DeviceUser.pin, DeviceUser.name).where(DeviceUser.pin.in_([r[0] for r in rows]))).all()) if rows else {}
    return [{"pin": p, "count": c, "first_seen": f, "last_seen": l, "device_name": names.get(p)} for p, c, f, l in rows]


TEMPLATE_HEADERS = ["PIN", "NIK", "Nama", "Departemen", "Site", "Kontraktor", "Kelompok", "Aktif"]


@router.get("/template.xlsx")
def template(_: User = Depends(current_user)):
    wb = build_sheet("Karyawan", TEMPLATE_HEADERS,
                     [["1001", "NIK-001", "Contoh Nama", "Produksi", "Site A", "PT Kontraktor", "Field", "Ya"]],
                     [14, 16, 30, 20, 16, 24, 12, 8])
    return xlsx_response(wb, "template-karyawan.xlsx")


@router.get("/export.xlsx")
def export(
    q: str | None = None, site_id: int | None = None, department_id: int | None = None,
    contractor_id: int | None = None, active: bool | None = None, crew_id: int | None = None,
    db: Session = Depends(get_db), _: User = Depends(current_user),
):
    stmt = _filtered(q, site_id, department_id, contractor_id, active, crew_id).options(
        joinedload(Employee.department), joinedload(Employee.site), joinedload(Employee.contractor),
                 joinedload(Employee.crew)).order_by(Employee.name)
    rows = ([e.pin, e.nik, e.name, e.department.name if e.department else None, e.site.name if e.site else None,
             e.contractor.name if e.contractor else None, e.crew.name if e.crew else None,
             "Ya" if e.is_active else "Tidak"] for e in db.scalars(stmt))
    return xlsx_response(build_sheet("Karyawan", TEMPLATE_HEADERS, rows, [14, 16, 30, 20, 16, 24, 12, 8]), "karyawan.xlsx")


MASTER_COLUMNS = [
    ("department_id", Department, ("departemen", "department", "dept"), "d", "departemen"),
    ("site_id", Site, ("site",), "s", "site"),
    ("contractor_id", Contractor, ("kontraktor", "contractor"), "c", "kontraktor"),
    ("crew_id", Crew, ("kelompok", "regu", "crew", "grup"), "r", "regu"),
]


def _code_from(name: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "-", name.upper()).strip("-")[:30] or "X"


def _resolve_master(db: Session, model, value: str, cache: dict, created: list, dry_run: bool):
    if not value:
        return None
    key = value.strip().lower()
    if key in cache:
        return cache[key]
    r = db.scalar(select(model).where(or_(func.lower(model.name) == key, func.lower(model.code) == key)))
    if not r:
        created.append(value.strip())
        if dry_run:
            cache[key] = "NEW"
            return "NEW"
        code = _code_from(value)
        n = 1
        while db.scalar(select(model).where(model.code == code)):
            n += 1
            code = f"{_code_from(value)[:26]}-{n}"
        r = model(code=code, name=value.strip())
        db.add(r)
        db.flush()
    cache[key] = r.id
    return r.id


@router.post("/import-excel")
async def import_excel(
    file: UploadFile = File(...), dry_run: bool = True,
    db: Session = Depends(get_db), admin: User = Depends(require_admin),
):
    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(400, "File terlalu besar (maks 10 MB)")
    try:
        rows = read_rows(content)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"File tidak bisa dibaca sebagai Excel: {e}") from e

    def col(r, *names):
        for n in names:
            if n in r and r[n] != "":
                return r[n]
        return ""

    header = set(rows[0]) if rows else set()

    def has(*names):
        return any(n in header for n in names)

    errors, created, updated, unchanged = [], 0, 0, 0
    new_masters = {"departemen": [], "site": [], "kontraktor": [], "regu": []}
    caches = {"d": {}, "s": {}, "c": {}, "r": {}}
    seen = set()
    for r in rows:
        pin = col(r, "pin", "user id", "userid")
        name = col(r, "nama", "name")
        if not pin:
            errors.append({"row": r["_row"], "error": "PIN kosong"})
            continue
        if not name:
            errors.append({"row": r["_row"], "error": "Nama kosong"})
            continue
        if pin in seen:
            errors.append({"row": r["_row"], "error": f"PIN {pin} dobel di file"})
            continue
        seen.add(pin)
        # Only columns present in the file are applied; a missing column never clears existing data.
        data = {"name": name[:120]}
        if has("nik"):
            data["nik"] = col(r, "nik") or None
        for field, model, names, ck, label in MASTER_COLUMNS:
            if has(*names):
                data[field] = _resolve_master(db, model, col(r, *names), caches[ck], new_masters[label], dry_run)
        if has("aktif", "active"):
            data["is_active"] = col(r, "aktif", "active").lower() not in ("tidak", "no", "n", "0", "false", "nonaktif")
        e = db.scalar(select(Employee).where(Employee.pin == pin))
        if e is None:
            created += 1
            if not dry_run:
                db.add(Employee(pin=pin, source="excel", **{"nik": pin, **data}))
        else:
            changes = {k: v for k, v in data.items() if getattr(e, k) != v}
            if changes:
                updated += 1
                if not dry_run:
                    for k, v in changes.items():
                        setattr(e, k, v)
            else:
                unchanged += 1
    summary = {"dry_run": dry_run, "rows": len(rows), "created": created, "updated": updated,
               "unchanged": unchanged, "errors": errors, "new_masters": new_masters}
    if dry_run:
        db.rollback()
    else:
        audit(db, admin, "employee_import_excel", "employee", None,
              {k: v for k, v in summary.items() if k != "errors"} | {"error_count": len(errors), "file": file.filename})
        db.commit()
    return summary
