import re
from datetime import date, time

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session, joinedload

from .. import status_codes
from ..attendance import OFF_CODES, Roster, daterange
from ..db import get_db
from ..deps import audit, current_user, require_admin
from ..models import (
    Absence,
    Crew,
    Employee,
    Holiday,
    RosterAssignment,
    RosterOverride,
    RosterPattern,
    Shift,
    User,
)

router = APIRouter(prefix="/api/roster", tags=["roster"])

MAX_DAYS = 62


# ---------------------------------------------------------------- shifts


def shift_out(s: Shift) -> dict:
    return {"id": s.id, "code": s.code, "name": s.name, "start_time": s.start_time.strftime("%H:%M"),
            "end_time": s.end_time.strftime("%H:%M"), "break_minutes": s.break_minutes,
            "late_tolerance": s.late_tolerance, "early_tolerance": s.early_tolerance,
            "window_before": s.window_before, "window_after": s.window_after, "color": s.color,
            "require_checkout": s.require_checkout,
            "is_active": s.is_active, "overnight": s.end_time <= s.start_time}


class ShiftIn(BaseModel):
    code: str = Field(min_length=1, max_length=10)
    name: str = Field(min_length=1, max_length=60)
    start_time: time
    end_time: time
    break_minutes: int = Field(60, ge=0, le=600)
    late_tolerance: int = Field(5, ge=0, le=600)
    early_tolerance: int = Field(0, ge=0, le=600)
    window_before: int = Field(180, ge=0, le=720)
    window_after: int = Field(300, ge=0, le=720)
    color: str = "#0FA3B1"
    require_checkout: bool = True
    is_active: bool = True

    @field_validator("code")
    @classmethod
    def up(cls, v: str) -> str:
        v = v.strip().upper()
        if v in OFF_CODES:
            raise ValueError(f"Kode {v} dipakai untuk libur atau cuti")
        return v

    @field_validator("color")
    @classmethod
    def color_ok(cls, v: str) -> str:
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", v):
            raise ValueError("Warna harus format #RRGGBB")
        return v.upper()


@router.get("/shifts")
def list_shifts(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return [shift_out(s) for s in db.scalars(select(Shift).order_by(Shift.code))]


@router.post("/shifts")
def create_shift(body: ShiftIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if db.scalar(select(Shift).where(Shift.code == body.code)):
        raise HTTPException(409, "Kode shift sudah dipakai")
    s = Shift(**body.model_dump())
    db.add(s)
    db.flush()
    audit(db, admin, "shift_create", "shift", s.id, body.model_dump(mode="json"))
    db.commit()
    return shift_out(s)


@router.put("/shifts/{shift_id}")
def update_shift(shift_id: int, body: ShiftIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    s = db.get(Shift, shift_id)
    if not s:
        raise HTTPException(404, "Shift tidak ditemukan")
    if db.scalar(select(Shift).where(Shift.code == body.code, Shift.id != shift_id)):
        raise HTTPException(409, "Kode shift sudah dipakai")
    for k, v in body.model_dump().items():
        setattr(s, k, v)
    audit(db, admin, "shift_update", "shift", s.id, body.model_dump(mode="json"))
    db.commit()
    return shift_out(s)


@router.delete("/shifts/{shift_id}")
def delete_shift(shift_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    s = db.get(Shift, shift_id)
    if not s:
        raise HTTPException(404, "Shift tidak ditemukan")
    used = db.scalar(select(func.count()).select_from(RosterOverride).where(RosterOverride.shift_id == shift_id))
    used += sum(1 for p in db.scalars(select(RosterPattern)) if shift_id in (p.days or []))
    if used:
        raise HTTPException(409, "Shift masih dipakai pola atau jadwal. Nonaktifkan saja.")
    db.delete(s)
    audit(db, admin, "shift_delete", "shift", shift_id)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- patterns


def pattern_out(p: RosterPattern, shifts: dict[int, Shift]) -> dict:
    return {"id": p.id, "name": p.name, "days": p.days, "observe_holidays": p.observe_holidays,
            "is_active": p.is_active, "cycle": len(p.days or []),
            "codes": [shifts[d].code if d in shifts else "OFF" for d in (p.days or [])]}


class PatternIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    days: list[int | None] = Field(min_length=1, max_length=60)
    observe_holidays: bool = False
    is_active: bool = True


def _check_days(db: Session, days: list[int | None]) -> None:
    ids = {d for d in days if d}
    if ids and len(ids) != db.scalar(select(func.count()).select_from(Shift).where(Shift.id.in_(ids))):
        raise HTTPException(400, "Ada shift yang tidak dikenal di pola")


@router.get("/patterns")
def list_patterns(db: Session = Depends(get_db), _: User = Depends(current_user)):
    shifts = {s.id: s for s in db.scalars(select(Shift))}
    return [pattern_out(p, shifts) for p in db.scalars(select(RosterPattern).order_by(RosterPattern.name))]


@router.post("/patterns")
def create_pattern(body: PatternIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    _check_days(db, body.days)
    if db.scalar(select(RosterPattern).where(RosterPattern.name == body.name.strip())):
        raise HTTPException(409, "Nama pola sudah dipakai")
    p = RosterPattern(**{**body.model_dump(), "name": body.name.strip()})
    db.add(p)
    db.flush()
    audit(db, admin, "pattern_create", "pattern", p.id, body.model_dump())
    db.commit()
    return pattern_out(p, {s.id: s for s in db.scalars(select(Shift))})


@router.put("/patterns/{pattern_id}")
def update_pattern(pattern_id: int, body: PatternIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    p = db.get(RosterPattern, pattern_id)
    if not p:
        raise HTTPException(404, "Pola tidak ditemukan")
    _check_days(db, body.days)
    if db.scalar(select(RosterPattern).where(RosterPattern.name == body.name.strip(), RosterPattern.id != pattern_id)):
        raise HTTPException(409, "Nama pola sudah dipakai")
    p.name, p.days, p.observe_holidays, p.is_active = body.name.strip(), body.days, body.observe_holidays, body.is_active
    audit(db, admin, "pattern_update", "pattern", p.id, body.model_dump())
    db.commit()
    return pattern_out(p, {s.id: s for s in db.scalars(select(Shift))})


@router.delete("/patterns/{pattern_id}")
def delete_pattern(pattern_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    p = db.get(RosterPattern, pattern_id)
    if not p:
        raise HTTPException(404, "Pola tidak ditemukan")
    if db.scalar(select(func.count()).select_from(RosterAssignment).where(RosterAssignment.pattern_id == pattern_id)):
        raise HTTPException(409, "Pola masih dipakai penugasan. Nonaktifkan saja.")
    db.delete(p)
    audit(db, admin, "pattern_delete", "pattern", pattern_id)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- assignments


def assignment_out(a: RosterAssignment, emp: Employee | None, crew: Crew | None) -> dict:
    return {"id": a.id, "pattern_id": a.pattern_id, "pattern_name": a.pattern.name if a.pattern else None,
            "employee_id": a.employee_id, "employee_name": emp.name if emp else None, "employee_pin": emp.pin if emp else None,
            "crew_id": a.crew_id, "crew_name": crew.name if crew else None,
            "start_date": a.start_date, "end_date": a.end_date, "notes": a.notes}


class AssignmentIn(BaseModel):
    pattern_id: int
    employee_id: int | None = None
    crew_id: int | None = None
    start_date: date
    end_date: date | None = None
    notes: str = ""

    @model_validator(mode="after")
    def one_target(self):
        if bool(self.employee_id) == bool(self.crew_id):
            raise ValueError("Pilih salah satu: karyawan atau regu")
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("Tanggal selesai sebelum tanggal mulai")
        return self


@router.get("/assignments")
def list_assignments(db: Session = Depends(get_db), _: User = Depends(current_user)):
    rows = db.execute(
        select(RosterAssignment, Employee, Crew)
        .options(joinedload(RosterAssignment.pattern))
        .outerjoin(Employee, Employee.id == RosterAssignment.employee_id)
        .outerjoin(Crew, Crew.id == RosterAssignment.crew_id)
        .order_by(RosterAssignment.start_date.desc(), RosterAssignment.id.desc())
    ).all()
    return [assignment_out(a, e, c) for a, e, c in rows]


def _validate_assignment(db: Session, body: AssignmentIn) -> None:
    if not db.get(RosterPattern, body.pattern_id):
        raise HTTPException(400, "Pola tidak ditemukan")
    if body.employee_id and not db.get(Employee, body.employee_id):
        raise HTTPException(400, "Karyawan tidak ditemukan")
    if body.crew_id and not db.get(Crew, body.crew_id):
        raise HTTPException(400, "Kelompok tidak ditemukan")


@router.post("/assignments")
def create_assignment(body: AssignmentIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    _validate_assignment(db, body)
    a = RosterAssignment(**body.model_dump())
    db.add(a)
    db.flush()
    audit(db, admin, "assignment_create", "assignment", a.id, body.model_dump(mode="json"))
    db.commit()
    db.refresh(a)
    return assignment_out(a, db.get(Employee, a.employee_id) if a.employee_id else None,
                          db.get(Crew, a.crew_id) if a.crew_id else None)


@router.put("/assignments/{aid}")
def update_assignment(aid: int, body: AssignmentIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    a = db.get(RosterAssignment, aid)
    if not a:
        raise HTTPException(404, "Penugasan tidak ditemukan")
    _validate_assignment(db, body)
    for k, v in body.model_dump().items():
        setattr(a, k, v)
    audit(db, admin, "assignment_update", "assignment", a.id, body.model_dump(mode="json"))
    db.commit()
    db.refresh(a)
    return assignment_out(a, db.get(Employee, a.employee_id) if a.employee_id else None,
                          db.get(Crew, a.crew_id) if a.crew_id else None)


@router.delete("/assignments/{aid}")
def delete_assignment(aid: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    a = db.get(RosterAssignment, aid)
    if not a:
        raise HTTPException(404, "Penugasan tidak ditemukan")
    db.delete(a)
    audit(db, admin, "assignment_delete", "assignment", aid)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- holidays


class HolidayIn(BaseModel):
    date: date
    name: str = Field(min_length=1, max_length=120)
    kind: str = Field(default="LN", pattern="^(LN|CB|PK)$")


@router.get("/holidays")
def list_holidays(year: int | None = None, db: Session = Depends(get_db), _: User = Depends(current_user)):
    q = select(Holiday).order_by(Holiday.date)
    if year:
        q = q.where(Holiday.date.between(date(year, 1, 1), date(year, 12, 31)))
    return [{"id": h.id, "date": h.date, "name": h.name, "kind": h.kind} for h in db.scalars(q)]


@router.post("/holidays")
def create_holiday(body: HolidayIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if db.scalar(select(Holiday).where(Holiday.date == body.date)):
        raise HTTPException(409, "Tanggal sudah ada di kalender libur")
    h = Holiday(date=body.date, name=body.name.strip(), kind=body.kind)
    db.add(h)
    db.flush()
    audit(db, admin, "holiday_create", "holiday", h.id, body.model_dump(mode="json"))
    db.commit()
    return {"id": h.id, "date": h.date, "name": h.name, "kind": h.kind}


@router.delete("/holidays/{hid}")
def delete_holiday(hid: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    h = db.get(Holiday, hid)
    if not h:
        raise HTTPException(404, "Tidak ditemukan")
    db.delete(h)
    audit(db, admin, "holiday_delete", "holiday", hid)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- schedule grid + overrides


def employee_query(q: str | None, site_id, department_id, contractor_id, crew_id, active=True):
    stmt = select(Employee)
    if active is not None:
        stmt = stmt.where(Employee.is_active == active)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Employee.name.ilike(like), Employee.pin.ilike(like), Employee.nik.ilike(like)))
    for col, val in ((Employee.site_id, site_id), (Employee.department_id, department_id),
                     (Employee.contractor_id, contractor_id), (Employee.crew_id, crew_id)):
        if val:
            stmt = stmt.where(col == val)
    return stmt


def check_range(date_from: date, date_to: date) -> None:
    if date_to < date_from:
        raise HTTPException(400, "Tanggal akhir sebelum tanggal awal")
    if (date_to - date_from).days + 1 > MAX_DAYS:
        raise HTTPException(400, f"Rentang maksimal {MAX_DAYS} hari")


@router.get("/schedule")
def schedule(
    date_from: date, date_to: date, q: str | None = None, site_id: int | None = None,
    department_id: int | None = None, contractor_id: int | None = None, crew_id: int | None = None,
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db), _: User = Depends(current_user),
):
    check_range(date_from, date_to)
    stmt = employee_query(q, site_id, department_id, contractor_id, crew_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    emps = db.scalars(stmt.options(joinedload(Employee.crew)).order_by(Employee.name)
                      .offset((page - 1) * page_size).limit(page_size)).all()
    roster = Roster(db, emps, date_from, date_to)
    codes = status_codes.get_all(db)
    absences = db.scalars(select(Absence).where(Absence.employee_id.in_([e.id for e in emps] or [0]),
                                                Absence.date_from <= date_to, Absence.date_to >= date_from)).all()
    days = list(daterange(date_from, date_to))
    rows = []
    for e in emps:
        cells = []
        for d in days:
            s = roster.slot(e.id, d)
            ab = next((a.type for a in absences if a.employee_id == e.id and a.date_from <= d <= a.date_to), None)
            cells.append({"kind": s.kind, "shift_id": s.shift.id if s.shift else None,
                          "code": s.shift.code if s.shift else ((s.off_code or "OFF") if s.kind == "off" else ""),
                          "color": s.shift.color if s.shift else None, "source": s.source, "absence": codes[ab]["code"] if ab else None})
        rows.append({"id": e.id, "pin": e.pin, "nik": e.nik, "name": e.name, "crew_name": e.crew.name if e.crew else None, "cells": cells})
    return {"total": total, "page": page, "page_size": page_size,
            "days": [{"date": d.isoformat(), "weekday": d.weekday(), "holiday": roster.holidays.get(d), "event": roster.events.get(d)} for d in days],
            "rows": rows}


class OverrideIn(BaseModel):
    employee_ids: list[int] = Field(min_length=1, max_length=2000)
    date_from: date
    date_to: date
    mode: str = Field(pattern="^(shift|off|clear)$")
    shift_id: int | None = None
    notes: str = ""


@router.post("/overrides")
def set_overrides(body: OverrideIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    check_range(body.date_from, body.date_to)
    if body.mode == "shift" and not (body.shift_id and db.get(Shift, body.shift_id)):
        raise HTTPException(400, "Pilih shift")
    db.execute(delete(RosterOverride).where(RosterOverride.employee_id.in_(body.employee_ids),
                                            RosterOverride.date.between(body.date_from, body.date_to)))
    n = 0
    if body.mode != "clear":
        for eid in body.employee_ids:
            for d in daterange(body.date_from, body.date_to):
                db.add(RosterOverride(employee_id=eid, date=d, shift_id=body.shift_id if body.mode == "shift" else None,
                                      notes=body.notes))
                n += 1
    audit(db, admin, "override_set", "override", None, body.model_dump(mode="json") | {"employee_count": len(body.employee_ids)})
    db.commit()
    return {"ok": True, "cells": n}


class CellIn(BaseModel):
    employee_id: int
    date: date
    code: str = Field(default="", max_length=16)  # "" = kembali ke pola, OFF = libur, lainnya kode shift


class CellsIn(BaseModel):
    cells: list[CellIn] = Field(min_length=1, max_length=20000)


@router.post("/overrides/cells")
def set_override_cells(body: CellsIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Simpan isi lembar Jadwal Kerja: per sel karyawan x tanggal."""
    by_code = {s.code.upper(): s for s in db.scalars(select(Shift))}
    bad = sorted({c.code.strip().upper() for c in body.cells if c.code.strip() and c.code.strip().upper() not in by_code and c.code.strip().upper() not in OFF_CODES})
    if bad:
        raise HTTPException(400, f"Kode shift tidak dikenal: {', '.join(bad)}")
    seen = {}
    for c in body.cells:
        seen[(c.employee_id, c.date)] = c.code.strip().upper()
    emp_ids = {e for e, _ in seen}
    existing = {(o.employee_id, o.date): o for o in db.scalars(select(RosterOverride).where(
        RosterOverride.employee_id.in_(emp_ids), RosterOverride.date.in_({d for _, d in seen})))}
    for (eid, d), code in seen.items():
        o = existing.get((eid, d))
        if not code:
            if o:
                db.delete(o)
            continue
        sid = None if code in OFF_CODES else by_code[code].id
        oc = OFF_CODES.get(code)
        if o:
            o.shift_id, o.off_code = sid, oc
        else:
            db.add(RosterOverride(employee_id=eid, date=d, shift_id=sid, off_code=oc, notes="lembar jadwal"))
    audit(db, admin, "override_sheet", "override", None, {"cells": len(seen), "employees": len(emp_ids)})
    db.commit()
    return {"ok": True, "cells": len(seen)}


@router.post("/seed-defaults")
def seed_defaults(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Create example shifts (D/N) and patterns (5-2, 10-4, 14-7) if none exist."""
    if db.scalar(select(func.count()).select_from(Shift)):
        raise HTTPException(409, "Shift sudah ada")
    ds = Shift(code="D", name="Day Shift", start_time=time(6), end_time=time(18), break_minutes=60, color="#0FA3B1")
    ns = Shift(code="N", name="Night Shift", start_time=time(18), end_time=time(6), break_minutes=60, color="#0B1F3A")
    nm = Shift(code="K", name="Normal (kantor)", start_time=time(8), end_time=time(17), break_minutes=60, color="#B8C7D9")
    db.add_all([ds, ns, nm])
    db.flush()
    pats = [
        RosterPattern(name="5-2 Kantor", days=[nm.id] * 5 + [None] * 2, observe_holidays=True),
        RosterPattern(name="10-4 D", days=[ds.id] * 10 + [None] * 4),
        RosterPattern(name="14-7 D/N", days=[ds.id] * 7 + [ns.id] * 7 + [None] * 7),
        RosterPattern(name="D-N 2-2-2 OFF", days=[ds.id, ds.id, ns.id, ns.id, None, None]),
    ]
    db.add_all(pats)
    audit(db, admin, "roster_seed_defaults", "shift", None)
    db.commit()
    return {"shifts": 3, "patterns": len(pats)}


