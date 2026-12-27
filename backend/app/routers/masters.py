from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, current_user, require_admin
from ..models import Contractor, Crew, Department, Device, Employee, RosterAssignment, Site, User

router = APIRouter(prefix="/api/masters", tags=["masters"])

KINDS = {"sites": Site, "departments": Department, "contractors": Contractor, "crews": Crew}


def model_for(kind: str):
    m = KINDS.get(kind)
    if not m:
        raise HTTPException(404, "Master tidak dikenal")
    return m


def out(r) -> dict:
    return {"id": r.id, "code": r.code, "name": r.name, "is_active": r.is_active}


@router.get("/{kind}")
def list_master(kind: str, db: Session = Depends(get_db), _: User = Depends(current_user)):
    m = model_for(kind)
    return [out(r) for r in db.scalars(select(m).order_by(m.name))]


class MasterIn(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=120)
    is_active: bool = True


@router.post("/{kind}")
def create_master(kind: str, body: MasterIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    m = model_for(kind)
    code = body.code.strip().upper()
    if db.scalar(select(m).where(m.code == code)):
        raise HTTPException(409, "Kode sudah dipakai")
    r = m(code=code, name=body.name.strip(), is_active=body.is_active)
    db.add(r)
    db.flush()
    audit(db, admin, f"{kind}_create", kind, r.id, body.model_dump())
    db.commit()
    return out(r)


@router.put("/{kind}/{item_id}")
def update_master(kind: str, item_id: int, body: MasterIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    m = model_for(kind)
    r = db.get(m, item_id)
    if not r:
        raise HTTPException(404, "Data tidak ditemukan")
    code = body.code.strip().upper()
    if db.scalar(select(m).where(m.code == code, m.id != item_id)):
        raise HTTPException(409, "Kode sudah dipakai")
    r.code, r.name, r.is_active = code, body.name.strip(), body.is_active
    audit(db, admin, f"{kind}_update", kind, r.id, body.model_dump())
    db.commit()
    return out(r)


@router.delete("/{kind}/{item_id}")
def delete_master(kind: str, item_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    m = model_for(kind)
    r = db.get(m, item_id)
    if not r:
        raise HTTPException(404, "Data tidak ditemukan")
    fk = {"sites": Employee.site_id, "departments": Employee.department_id, "contractors": Employee.contractor_id,
          "crews": Employee.crew_id}[kind]
    used = db.scalar(select(func.count()).select_from(Employee).where(fk == item_id))
    if kind == "crews":
        used += db.scalar(select(func.count()).select_from(RosterAssignment).where(RosterAssignment.crew_id == item_id))
    if kind == "sites":
        used += db.scalar(select(func.count()).select_from(Device).where(Device.site_id == item_id))
    if used:
        raise HTTPException(409, "Masih dipakai karyawan/mesin. Nonaktifkan saja.")
    db.delete(r)
    audit(db, admin, f"{kind}_delete", kind, item_id)
    db.commit()
    return {"ok": True}
