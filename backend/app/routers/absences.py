from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from ..db import get_db
from ..deps import audit, current_user, require_admin
from ..excel import build_sheet, xlsx_response
from ..models import ABSENCE_TYPES, Absence, Employee, User

router = APIRouter(prefix="/api/absences", tags=["absences"])


def out(a: Absence) -> dict:
    return {"id": a.id, "employee_id": a.employee_id, "employee_name": a.employee.name, "pin": a.employee.pin,
            "nik": a.employee.nik, "type": a.type, "type_label": ABSENCE_TYPES.get(a.type, a.type),
            "date_from": a.date_from, "date_to": a.date_to, "days": (a.date_to - a.date_from).days + 1,
            "notes": a.notes, "created_at": a.created_at}


def _query(date_from, date_to, q, type_, employee_id):
    stmt = select(Absence).join(Employee, Employee.id == Absence.employee_id).options(joinedload(Absence.employee))
    if date_from:
        stmt = stmt.where(Absence.date_to >= date_from)
    if date_to:
        stmt = stmt.where(Absence.date_from <= date_to)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Employee.name.ilike(like), Employee.pin.ilike(like), Employee.nik.ilike(like)))
    if type_:
        stmt = stmt.where(Absence.type == type_)
    if employee_id:
        stmt = stmt.where(Absence.employee_id == employee_id)
    return stmt


@router.get("")
def list_absences(
    date_from: date | None = None, date_to: date | None = None, q: str | None = None,
    type: str | None = None, employee_id: int | None = None,
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db), _: User = Depends(current_user),
):
    stmt = _query(date_from, date_to, q, type, employee_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Absence.date_from.desc(), Absence.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {"total": total, "page": page, "page_size": page_size, "items": [out(a) for a in rows],
            "types": ABSENCE_TYPES}


@router.get("/export.xlsx")
def export_absences(
    date_from: date | None = None, date_to: date | None = None, q: str | None = None,
    type: str | None = None, db: Session = Depends(get_db), _: User = Depends(current_user),
):
    rows = ([a.employee.pin, a.employee.nik, a.employee.name, ABSENCE_TYPES.get(a.type), a.date_from, a.date_to,
             (a.date_to - a.date_from).days + 1, a.notes]
            for a in db.scalars(_query(date_from, date_to, q, type, None).order_by(Absence.date_from)))
    wb = build_sheet("SIA", ["PIN", "NIK", "Nama", "Jenis", "Dari", "Sampai", "Hari", "Keterangan"], rows,
                     [14, 16, 30, 10, 12, 12, 7, 40])
    return xlsx_response(wb, "sakit-izin.xlsx")


class AbsenceIn(BaseModel):
    employee_id: int
    type: str = Field(pattern="^(S|I|C)$")
    date_from: date
    date_to: date
    notes: str = Field("", max_length=1000)

    @model_validator(mode="after")
    def check(self):
        if self.date_to < self.date_from:
            raise ValueError("Tanggal akhir sebelum tanggal awal")
        if (self.date_to - self.date_from).days > 365:
            raise ValueError("Maksimal 1 tahun per catatan")
        return self


def _overlap(db: Session, body: AbsenceIn, exclude_id: int | None = None) -> None:
    q = select(Absence).where(Absence.employee_id == body.employee_id, Absence.date_from <= body.date_to,
                              Absence.date_to >= body.date_from)
    if exclude_id:
        q = q.where(Absence.id != exclude_id)
    other = db.scalar(q)
    if other:
        raise HTTPException(409, f"Bentrok dengan {ABSENCE_TYPES.get(other.type)} {other.date_from} s/d {other.date_to}")


@router.post("")
def create_absence(body: AbsenceIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if not db.get(Employee, body.employee_id):
        raise HTTPException(400, "Karyawan tidak ditemukan")
    _overlap(db, body)
    a = Absence(**body.model_dump(), created_by=admin.id)
    db.add(a)
    db.flush()
    audit(db, admin, "absence_create", "absence", a.id, body.model_dump(mode="json"))
    db.commit()
    db.refresh(a)
    return out(a)


@router.put("/{aid}")
def update_absence(aid: int, body: AbsenceIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    a = db.get(Absence, aid)
    if not a:
        raise HTTPException(404, "Data tidak ditemukan")
    _overlap(db, body, aid)
    for k, v in body.model_dump().items():
        setattr(a, k, v)
    audit(db, admin, "absence_update", "absence", aid, body.model_dump(mode="json"))
    db.commit()
    db.refresh(a)
    return out(a)


@router.delete("/{aid}")
def delete_absence(aid: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    a = db.get(Absence, aid)
    if not a:
        raise HTTPException(404, "Data tidak ditemukan")
    db.delete(a)
    audit(db, admin, "absence_delete", "absence", aid)
    db.commit()
    return {"ok": True}
