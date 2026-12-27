from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from .. import status_codes
from ..attendance import DEVIATION_LABELS, OFF_CODES, STATUS_LABELS, compute, recap
from ..db import get_db
from ..deps import audit, current_user, require_admin
from ..excel import build_sheet, xlsx_response
from ..models import ActualOverride, Employee, Shift, User
from .roster import check_range, employee_query

router = APIRouter(prefix="/api/attendance", tags=["attendance"])

EXPORT_EMPLOYEES = 3000


def _emp(e: Employee) -> dict:
    return {"id": e.id, "pin": e.pin, "nik": e.nik, "name": e.name,
            "department_name": e.department.name if e.department else None,
            "site_name": e.site.name if e.site else None, "crew_name": e.crew.name if e.crew else None}


def _employees(db, q, site_id, department_id, contractor_id, crew_id, page=None, page_size=None):
    stmt = employee_query(q, site_id, department_id, contractor_id, crew_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    stmt = stmt.options(joinedload(Employee.department), joinedload(Employee.site), joinedload(Employee.crew)).order_by(Employee.name)
    if page:
        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    return total, db.scalars(stmt).all()


def _t(v: str | None) -> str:
    return datetime.fromisoformat(v).strftime("%d/%m %H:%M") if v else ""


@router.get("/daily")
def daily(
    day: date, q: str | None = None, site_id: int | None = None, department_id: int | None = None,
    contractor_id: int | None = None, crew_id: int | None = None, status: str | None = None,
    db: Session = Depends(get_db), _: User = Depends(current_user),
):
    _, emps = _employees(db, q, site_id, department_id, contractor_id, crew_id)
    res = compute(db, emps, day, day)
    items = [{**_emp(e), **res[e.id][0].as_dict()} for e in emps]
    counts: dict[str, int] = {}
    for i in items:
        counts[i["status"]] = counts.get(i["status"], 0) + 1
    if status:
        items = [i for i in items if i["status"] in status.split(",")]
    return {"day": day, "items": items, "counts": counts, "labels": STATUS_LABELS, "deviation_labels": DEVIATION_LABELS}


@router.get("/daily.xlsx")
def daily_export(
    day: date, q: str | None = None, site_id: int | None = None, department_id: int | None = None,
    contractor_id: int | None = None, crew_id: int | None = None,
    db: Session = Depends(get_db), _: User = Depends(current_user),
):
    _, emps = _employees(db, q, site_id, department_id, contractor_id, crew_id)
    res = compute(db, emps, day, day)
    rows = []
    for e in emps:
        r = res[e.id][0].as_dict()
        rows.append([e.pin, e.nik, e.name, e.department.name if e.department else None, e.crew.name if e.crew else None,
                     r["plan_code"] or "", r["actual_code"] or "", r["actual_source_label"],
                     f'{r["shift_start"]}-{r["shift_end"]}' if r["shift_code"] else "", _t(r["time_in"]), _t(r["time_out"]),
                     r["late_minutes"] or None, r["early_minutes"] or None, round(r["work_minutes"] / 60, 2) or None,
                     r["status_label"], r["deviation_label"], r["absence_note"] or r["correction_note"] or None])
    wb = build_sheet("Kehadiran", ["PIN", "NIK", "Nama", "Departemen", "Kelompok", "Rencana", "Aktual", "Sumber aktual",
                                   "Jam shift aktual", "Masuk", "Pulang", "Telat (mnt)", "Pulang cepat (mnt)", "Jam kerja",
                                   "Status", "Beda rencana", "Keterangan"],
                     rows, [14, 16, 30, 18, 12, 9, 9, 18, 12, 13, 13, 11, 16, 10, 22, 26, 30])
    return xlsx_response(wb, f"kehadiran_{day}.xlsx")


@router.get("/recap")
def recap_view(
    date_from: date, date_to: date, q: str | None = None, site_id: int | None = None,
    department_id: int | None = None, contractor_id: int | None = None, crew_id: int | None = None,
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=500),
    sort: str | None = None, dir: str = Query("asc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db), _: User = Depends(current_user),
):
    check_range(date_from, date_to)
    if sort not in RECAP_SORT and sort not in ("name", "pin", "crew_name"):
        sort = None
    if sort in RECAP_SORT:  # urut berdasarkan hasil hitung: hitung semua, urutkan, lalu potong halaman
        total, emps = _employees(db, q, site_id, department_id, contractor_id, crew_id)
        res = compute(db, emps, date_from, date_to)
        items = [{**_emp(e), **recap(res[e.id])} for e in emps]
        items.sort(key=lambda i: i["name"] or "")
        items.sort(key=lambda i: i[sort] or 0, reverse=dir == "desc")
        items = items[(page - 1) * page_size: page * page_size]
    else:
        total, emps = _employees(db, q, site_id, department_id, contractor_id, crew_id)
        if sort:
            key = {"name": lambda e: (e.name or "").lower(), "pin": lambda e: e.pin,
                   "crew_name": lambda e: ((e.crew.name if e.crew else "") or "~", (e.name or "").lower())}[sort]
            emps = sorted(emps, key=key, reverse=dir == "desc")
        emps = emps[(page - 1) * page_size: page * page_size]
        res = compute(db, emps, date_from, date_to)
        items = [{**_emp(e), **recap(res[e.id])} for e in emps]
    return {"total": total, "page": page, "page_size": page_size, "sort": sort, "dir": dir, "items": items}


RECAP_SORT = {"hari_kerja", "hadir", "tepat_waktu", "terlambat", "late_minutes", "pulang_cepat", "early_minutes",
              "tidak_lengkap", "alpa", "sakit", "izin", "cuti", "libur", "libur_masuk", "tukar_shift", "tanpa_rencana",
              "tanpa_jadwal", "work_minutes"}


RECAP_HEADERS = ["PIN", "NIK", "Nama", "Departemen", "Site", "Kelompok", "Hari kerja", "Hadir", "Tepat waktu", "Terlambat (x)",
                 "Telat (mnt)", "Pulang cepat (x)", "Pulang cepat (mnt)", "Tidak lengkap", "Alpa", "Sakit", "Izin", "Cuti",
                 "Libur", "Masuk hari libur", "Tukar shift", "Masuk tanpa rencana", "Tanpa jadwal", "Jam kerja"]


@router.get("/recap.xlsx")
def recap_export(
    date_from: date, date_to: date, q: str | None = None, site_id: int | None = None,
    department_id: int | None = None, contractor_id: int | None = None, crew_id: int | None = None,
    db: Session = Depends(get_db), _: User = Depends(current_user),
):
    check_range(date_from, date_to)
    total, emps = _employees(db, q, site_id, department_id, contractor_id, crew_id)
    if total > EXPORT_EMPLOYEES:
        raise HTTPException(400, f"Terlalu banyak karyawan ({total}). Persempit filter.")
    res = compute(db, emps, date_from, date_to)
    rows = []
    detail = []
    for e in emps:
        c = recap(res[e.id])
        rows.append([e.pin, e.nik, e.name, e.department.name if e.department else None, e.site.name if e.site else None,
                     e.crew.name if e.crew else None, c["hari_kerja"], c["hadir"], c["tepat_waktu"], c["terlambat"],
                     c["late_minutes"], c["pulang_cepat"], c["early_minutes"], c["tidak_lengkap"], c["alpa"], c["sakit"],
                     c["izin"], c["cuti"], c["libur"], c["libur_masuk"], c["tukar_shift"], c["tanpa_rencana"], c["tanpa_jadwal"], round(c["work_minutes"] / 60, 2)])
        for d in res[e.id]:
            r = d.as_dict()
            detail.append([e.pin, e.name, d.date, r["plan_code"] or "", r["actual_code"] or "",
                           _t(r["time_in"]), _t(r["time_out"]), r["late_minutes"] or None, r["early_minutes"] or None,
                           round(r["work_minutes"] / 60, 2) or None, r["status_label"], r["deviation_label"]])
    wb = build_sheet("Rekap", RECAP_HEADERS, rows, [14, 16, 30, 18, 14, 12] + [11] * 18)
    ws = wb.create_sheet("Detail harian")
    ws.append(["PIN", "Nama", "Tanggal", "Rencana", "Aktual", "Masuk", "Pulang", "Telat (mnt)", "Pulang cepat (mnt)", "Jam kerja", "Status", "Beda rencana"])
    for r in detail:
        ws.append(r)
    return xlsx_response(wb, f"rekap-kehadiran_{date_from}_{date_to}.xlsx")


@router.get("/employee/{emp_id}")
def employee_detail(emp_id: int, date_from: date, date_to: date,
                    db: Session = Depends(get_db), _: User = Depends(current_user)):
    check_range(date_from, date_to)
    e = db.scalar(select(Employee).where(Employee.id == emp_id)
                  .options(joinedload(Employee.department), joinedload(Employee.site), joinedload(Employee.crew)))
    if not e:
        raise HTTPException(404, "Karyawan tidak ditemukan")
    res = compute(db, [e], date_from, date_to)[e.id]
    return {"employee": _emp(e), "days": [d.as_dict() for d in res], "recap": recap(res),
            "status_codes": status_codes.get_all(db)}


class ActualIn(BaseModel):
    employee_id: int
    date: date
    code: str = Field(default="", max_length=16)  # "" = ikuti deteksi otomatis; OFF/C/CT; atau kode shift
    notes: str = Field(default="", max_length=500)


@router.put("/actual")
def set_actual(body: ActualIn, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Koreksi jadwal AKTUAL satu karyawan di satu tanggal. Rencana (Jadwal Kerja) tidak berubah."""
    e = db.scalar(select(Employee).where(Employee.id == body.employee_id)
                  .options(joinedload(Employee.department), joinedload(Employee.site), joinedload(Employee.crew)))
    if not e:
        raise HTTPException(404, "Karyawan tidak ditemukan")
    code = body.code.strip().upper()
    o = db.scalar(select(ActualOverride).where(ActualOverride.employee_id == e.id, ActualOverride.date == body.date))
    if not code:
        if o:
            db.delete(o)
        audit(db, admin, "actual_reset", "employee", e.id, {"date": str(body.date)}, request)
    else:
        if code in OFF_CODES:
            sid, oc = None, OFF_CODES[code]
        else:
            s = db.scalar(select(Shift).where(func.upper(Shift.code) == code))
            if not s:
                raise HTTPException(400, f"Kode shift tidak dikenal: {code}")
            sid, oc = s.id, None
        if not o:
            o = ActualOverride(employee_id=e.id, date=body.date)
            db.add(o)
        o.shift_id, o.off_code, o.notes, o.created_by = sid, oc, body.notes.strip(), admin.id
        audit(db, admin, "actual_set", "employee", e.id, {"date": str(body.date), "code": code, "notes": body.notes.strip()}, request)
    db.commit()
    r = compute(db, [e], body.date, body.date)[e.id][0]
    return {**_emp(e), **r.as_dict()}
