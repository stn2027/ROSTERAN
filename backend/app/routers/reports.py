"""Laporan rekap absensi: matriks per karyawan per tanggal, total, tren, dan ekspor Excel."""
from collections import defaultdict
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from ..attendance import PRESENT, STATUS_LABELS, DayResult, compute, recap
from ..db import get_db
from ..deps import current_user
from ..excel import xlsx_response
from ..models import Contractor, Crew, Department, Employee, Site, User
from .roster import employee_query

router = APIRouter(prefix="/api/reports", tags=["reports"])

MAX_REPORT_DAYS = 366
MATRIX_MAX_DAYS = 62
EXPORT_EMPLOYEES = 3000
WEEKDAYS = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]

# Kode satu sel di matriks bulanan
CODES = {
    "hadir": "H", "terlambat": "T", "pulang_cepat": "P", "terlambat_pulang_cepat": "TP", "tidak_lengkap": "TL",
    "berlangsung": "B", "alpa": "A", "S": "S", "I": "I", "C": "C", "libur": "-", "libur_masuk": "LM",
    "tanpa_jadwal": "", "tanpa_jadwal_masuk": "M", "belum": "",
}
LEGEND = [("H", "Hadir tepat waktu"), ("T", "Terlambat"), ("P", "Pulang cepat"), ("TP", "Terlambat & pulang cepat"),
          ("TL", "Tidak lengkap (1 scan)"), ("A", "Alpa"), ("S", "Sakit"), ("I", "Izin"), ("C", "Cuti"),
          ("-", "Libur / OFF"), ("LM", "Masuk hari libur"), ("M", "Masuk tanpa jadwal"), ("B", "Sedang bekerja")]
FILLS = {"H": "D3EEF1", "T": "FCE8C3", "P": "FCE8C3", "TP": "F9D7A0", "TL": "FFF2CC", "A": "FFD3CD",
         "S": "DDE2F6", "I": "DDE2F6", "C": "DDE2F6", "-": "EDF1F5", "LM": "B9E3D3", "M": "B9E3D3", "B": "E6F5F7"}
SIA = {"S", "I", "C"}


def _range(date_from: date, date_to: date) -> None:
    if date_to < date_from:
        raise HTTPException(400, "Tanggal akhir sebelum tanggal awal")
    if (date_to - date_from).days + 1 > MAX_REPORT_DAYS:
        raise HTTPException(400, f"Rentang maksimal {MAX_REPORT_DAYS} hari")


def _employees(db: Session, q, site_id, department_id, contractor_id, crew_id, employee_id) -> list[Employee]:
    stmt = employee_query(q, site_id, department_id, contractor_id, crew_id)
    if employee_id:
        stmt = select(Employee).where(Employee.id == employee_id)
    stmt = stmt.options(joinedload(Employee.department), joinedload(Employee.site),
                        joinedload(Employee.crew)).order_by(Employee.name)
    return list(db.scalars(stmt).unique().all())


def _bucket(d: date, granularity: str) -> str:
    if granularity == "bulan":
        return d.strftime("%Y-%m")
    if granularity == "minggu":
        return (d - timedelta(days=d.weekday())).isoformat()
    return d.isoformat()


def _empty_counter() -> dict:
    return {"terjadwal": 0, "hadir": 0, "tepat_waktu": 0, "terlambat": 0, "late_minutes": 0, "pulang_cepat": 0,
            "tidak_lengkap": 0, "alpa": 0, "sia": 0, "masuk_libur": 0, "masuk": 0}


def _add(c: dict, r: DayResult) -> None:
    if r.slot.kind == "shift" and r.status != "belum":
        c["terjadwal"] += 1
    if r.status in PRESENT:
        c["hadir"] += 1
    if r.status == "hadir":
        c["tepat_waktu"] += 1
    if r.late_minutes:
        c["terlambat"] += 1
        c["late_minutes"] += r.late_minutes
    if r.early_minutes:
        c["pulang_cepat"] += 1
    if r.status == "tidak_lengkap":
        c["tidak_lengkap"] += 1
    if r.status == "alpa":
        c["alpa"] += 1
    if r.status in SIA:
        c["sia"] += 1
    if r.status in ("libur_masuk", "tanpa_jadwal_masuk"):
        c["masuk_libur"] += 1
    if r.status in PRESENT or r.status in ("libur_masuk", "tanpa_jadwal_masuk"):
        c["masuk"] += 1  # ada scan, dengan atau tanpa jadwal


def _rates(c: dict) -> dict:
    wajib = c["terjadwal"] - c["sia"]  # hari wajib hadir: terjadwal dikurangi sakit/izin/cuti
    c["pct_hadir"] = round(100 * min(c["hadir"], wajib) / wajib, 1) if wajib > 0 else None
    c["pct_telat"] = round(100 * c["terlambat"] / c["hadir"], 1) if c["hadir"] else None
    c["pct_alpa"] = round(100 * c["alpa"] / wajib, 1) if wajib > 0 else None
    return c


def _emp(e: Employee) -> dict:
    return {"id": e.id, "pin": e.pin, "nik": e.nik, "name": e.name,
            "department_name": e.department.name if e.department else None,
            "site_name": e.site.name if e.site else None, "crew_name": e.crew.name if e.crew else None}


def _build(db, date_from, date_to, granularity, q, site_id, department_id, contractor_id, crew_id, employee_id):
    _range(date_from, date_to)
    if granularity not in ("hari", "minggu", "bulan"):
        raise HTTPException(400, "Granularitas tidak dikenal")
    emps = _employees(db, q, site_id, department_id, contractor_id, crew_id, employee_id)
    if len(emps) > EXPORT_EMPLOYEES:
        raise HTTPException(400, f"Terlalu banyak karyawan ({len(emps)}). Persempit filter.")
    res = compute(db, emps, date_from, date_to)
    total = _empty_counter()
    trend: dict[str, dict] = defaultdict(_empty_counter)
    rows = []
    for e in emps:
        days = res.get(e.id, [])
        per = _empty_counter()
        for r in days:
            _add(total, r)
            _add(per, r)
            _add(trend[_bucket(r.date, granularity)], r)
        rows.append((e, days, {**recap(days), **_rates(per)}))
    ndays: dict[str, int] = defaultdict(int)
    for i in range((date_to - date_from).days + 1):
        ndays[_bucket(date_from + timedelta(days=i), granularity)] += 1
    trend_list = []
    for k in sorted(ndays):
        v = _rates(trend[k])
        trend_list.append({"key": k, "hari": ndays[k], "avg_masuk": round(v["masuk"] / ndays[k], 1), **v})
    return emps, rows, _rates(total), trend_list


def _ranking(rows, key, minutes_key=None, n=10):
    ranked = [(e, c) for e, _, c in rows if c[key]]
    ranked.sort(key=lambda x: (-x[1][key], -(x[1][minutes_key] if minutes_key else 0), x[0].name))
    return [{**_emp(e), "count": c[key], "minutes": c[minutes_key] if minutes_key else None} for e, c in ranked[:n]]


def _by_group(rows, attr):
    groups: dict[str, dict] = defaultdict(_empty_counter)
    heads: dict[str, int] = defaultdict(int)
    for e, days, _ in rows:
        name = getattr(getattr(e, attr), "name", None) or "Belum ada " + {"department": "departemen", "crew": "kelompok"}[attr]
        heads[name] += 1
        for r in days:
            _add(groups[name], r)
    return sorted(({"name": k, "karyawan": heads[k], **_rates(v)} for k, v in groups.items()), key=lambda x: x["name"])


@router.get("/attendance")
def attendance_report(
    date_from: date, date_to: date, granularity: str = "hari", q: str | None = None,
    site_id: int | None = None, department_id: int | None = None, contractor_id: int | None = None,
    crew_id: int | None = None, employee_id: int | None = None,
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db), _: User = Depends(current_user),
):
    emps, rows, total, trend = _build(db, date_from, date_to, granularity, q, site_id, department_id,
                                      contractor_id, crew_id, employee_id)
    ndays = (date_to - date_from).days + 1
    matrix = ndays <= MATRIX_MAX_DAYS
    days = []
    if matrix:
        holidays = {}
        if rows:
            holidays = {r.date: r.slot.holiday for r in rows[0][1] if r.slot.holiday}
        days = [{"date": (date_from + timedelta(days=i)).isoformat(),
                 "weekday": WEEKDAYS[(date_from + timedelta(days=i)).weekday()],
                 "holiday": holidays.get(date_from + timedelta(days=i))} for i in range(ndays)]
    page_rows = rows[(page - 1) * page_size: page * page_size]
    items = []
    for e, dres, c in page_rows:
        item = {**_emp(e), **c}
        if matrix:
            item["cells"] = [[CODES.get(r.status, ""), r.status] for r in dres]
            if employee_id:
                item["days"] = [r.as_dict() for r in dres]
        items.append(item)
    return {
        "date_from": date_from, "date_to": date_to, "granularity": granularity, "employees": len(emps),
        "total": total, "trend": trend, "days": days, "matrix": matrix,
        "page": page, "page_size": page_size, "count": len(rows), "items": items,
        "top_late": _ranking(rows, "terlambat", "late_minutes"),
        "top_alpa": _ranking(rows, "alpa"),
        "by_department": _by_group(rows, "department"),
        "by_crew": _by_group(rows, "crew"),
        "legend": LEGEND, "labels": STATUS_LABELS,
    }


HDR_FONT = Font(bold=True, color="FFFFFF")
HDR_FILL = PatternFill("solid", fgColor="0B1F3A")
CENTER = Alignment(horizontal="center", vertical="center")


def _header(ws, row: int, values: list) -> None:
    for i, v in enumerate(values, start=1):
        c = ws.cell(row=row, column=i, value=v)
        c.font, c.fill, c.alignment = HDR_FONT, HDR_FILL, Alignment(horizontal="center", vertical="center", wrap_text=True)


def _widths(ws, widths: list[int]) -> None:
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def _pct(v):
    return None if v is None else v / 100


def _filter_text(db, q, site_id, department_id, contractor_id, crew_id, employee_id) -> str:
    parts = []
    for label, model, val in (("Site", Site, site_id), ("Departemen", Department, department_id),
                              ("Kontraktor", Contractor, contractor_id), ("Kelompok", Crew, crew_id),
                              ("Karyawan", Employee, employee_id)):
        if val:
            obj = db.get(model, val)
            parts.append(f"{label}: {obj.name if obj else val}")
    if q:
        parts.append(f"Cari: {q}")
    return "; ".join(parts) or "Semua karyawan aktif"


@router.get("/attendance.xlsx")
def attendance_report_export(
    date_from: date, date_to: date, granularity: str = "hari", q: str | None = None,
    site_id: int | None = None, department_id: int | None = None, contractor_id: int | None = None,
    crew_id: int | None = None, employee_id: int | None = None,
    db: Session = Depends(get_db), _: User = Depends(current_user),
):
    emps, rows, total, trend = _build(db, date_from, date_to, granularity, q, site_id, department_id,
                                      contractor_id, crew_id, employee_id)
    fd = lambda d: d.strftime("%d/%m/%Y")  # noqa: E731
    wb = Workbook()

    # 1. Ringkasan + tren
    ws = wb.active
    ws.title = "Ringkasan"
    ws["A1"] = "ROSTERAN · Rekap Absensi"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = f"Periode {fd(date_from)} – {fd(date_to)}"
    ws["A3"] = _filter_text(db, q, site_id, department_id, contractor_id, crew_id, employee_id)
    ws["A4"] = f"Dibuat {datetime.now().strftime('%d/%m/%Y %H:%M')} · {len(emps)} karyawan"
    summary = [("Hari-orang masuk (ada scan)", total["masuk"]), ("Hari terjadwal", total["terjadwal"]), ("Hadir", total["hadir"]), ("Tepat waktu", total["tepat_waktu"]),
               ("Terlambat (x)", total["terlambat"]), ("Total telat (menit)", total["late_minutes"]),
               ("Pulang cepat (x)", total["pulang_cepat"]), ("Tidak lengkap", total["tidak_lengkap"]),
               ("Alpa", total["alpa"]), ("Sakit/Izin/Cuti", total["sia"]), ("Masuk hari libur / tanpa jadwal", total["masuk_libur"]),
               ("% Kehadiran", _pct(total["pct_hadir"])), ("% Terlambat dari hadir", _pct(total["pct_telat"])),
               ("% Alpa", _pct(total["pct_alpa"]))]
    for i, (k, v) in enumerate(summary, start=6):
        ws.cell(row=i, column=1, value=k).font = Font(bold=True)
        c = ws.cell(row=i, column=2, value=v)
        if k.startswith("%"):
            c.number_format = "0.0%"
    start = 6 + len(summary) + 2
    gran = {"hari": "Tanggal", "minggu": "Minggu mulai", "bulan": "Bulan"}[granularity]
    ws.cell(row=start - 1, column=1, value="Tren").font = Font(bold=True, size=12)
    _header(ws, start, [gran, "Rata-rata karyawan masuk/hari", "Terjadwal", "Hadir", "Tepat waktu", "Terlambat (x)", "Telat (menit)", "Pulang cepat (x)",
                        "Tidak lengkap", "Alpa", "S/I/C", "% Kehadiran", "% Terlambat", "% Alpa"])
    for i, t in enumerate(trend, start=start + 1):
        vals = [t["key"], t["avg_masuk"], t["terjadwal"], t["hadir"], t["tepat_waktu"], t["terlambat"], t["late_minutes"], t["pulang_cepat"],
                t["tidak_lengkap"], t["alpa"], t["sia"], _pct(t["pct_hadir"]), _pct(t["pct_telat"]), _pct(t["pct_alpa"])]
        for j, v in enumerate(vals, start=1):
            c = ws.cell(row=i, column=j, value=v)
            if j >= 12:
                c.number_format = "0.0%"
    _widths(ws, [32, 16, 12, 10, 12, 13, 13, 15, 13, 8, 8, 13, 12, 9])

    # 2. Rekap per karyawan
    ws = wb.create_sheet("Rekap per karyawan")
    heads = ["PIN", "NIK", "Nama", "Departemen", "Site", "Kelompok", "Hari masuk", "Hari kerja", "Hadir", "Tepat waktu", "Terlambat (x)",
             "Telat (menit)", "Pulang cepat (x)", "Pulang cepat (menit)", "Tidak lengkap", "Alpa", "Sakit", "Izin", "Cuti",
             "Libur", "Masuk hari libur", "Tanpa jadwal", "Jam kerja", "% Kehadiran", "% Terlambat"]
    _header(ws, 1, heads)
    for i, (e, _, c) in enumerate(rows, start=2):
        vals = [e.pin, e.nik, e.name, e.department.name if e.department else None, e.site.name if e.site else None,
                e.crew.name if e.crew else None, c["masuk"], c["hari_kerja"], c["hadir"], c["tepat_waktu"], c["terlambat"],
                c["late_minutes"], c["pulang_cepat"], c["early_minutes"], c["tidak_lengkap"], c["alpa"], c["sakit"],
                c["izin"], c["cuti"], c["libur"], c["libur_masuk"], c["tanpa_jadwal"], round(c["work_minutes"] / 60, 2),
                _pct(c["pct_hadir"]), _pct(c["pct_telat"])]
        for j, v in enumerate(vals, start=1):
            cell = ws.cell(row=i, column=j, value=v)
            if j >= 24:
                cell.number_format = "0.0%"
    ws.freeze_panes = "D2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(heads))}{max(len(rows) + 1, 1)}"
    _widths(ws, [13, 16, 28, 18, 14, 10] + [10] * 19)

    # 3. Matriks bulanan (kode per tanggal)
    ndays = (date_to - date_from).days + 1
    if ndays <= MATRIX_MAX_DAYS:
        ws = wb.create_sheet("Matriks")
        dates = [date_from + timedelta(days=i) for i in range(ndays)]
        tail = ["Hadir", "Telat", "Alpa", "S", "I", "C"]
        _header(ws, 1, ["PIN", "Nama", "Kelompok"] + [f"{d.day}\n{WEEKDAYS[d.weekday()]}" for d in dates] + tail)
        ws.row_dimensions[1].height = 30
        fills = {k: PatternFill("solid", fgColor=v) for k, v in FILLS.items()}
        for i, (e, dres, c) in enumerate(rows, start=2):
            ws.cell(row=i, column=1, value=e.pin)
            ws.cell(row=i, column=2, value=e.name)
            ws.cell(row=i, column=3, value=e.crew.name if e.crew else None)
            for j, r in enumerate(dres, start=4):
                code = CODES.get(r.status, "")
                cell = ws.cell(row=i, column=j, value=code or None)
                cell.alignment = CENTER
                if code in fills:
                    cell.fill = fills[code]
            for k, v in enumerate([c["hadir"], c["terlambat"], c["alpa"], c["sakit"], c["izin"], c["cuti"]], start=4 + ndays):
                ws.cell(row=i, column=k, value=v).alignment = CENTER
        ws.freeze_panes = "D2"
        _widths(ws, [13, 28, 10] + [4.5] * ndays + [7] * len(tail))
        lr = len(rows) + 3
        ws.cell(row=lr, column=2, value="Keterangan kode").font = Font(bold=True)
        for i, (code, label) in enumerate(LEGEND, start=lr + 1):
            c = ws.cell(row=i, column=1, value=code)
            c.alignment = CENTER
            if code in fills:
                c.fill = fills[code]
            ws.cell(row=i, column=2, value=label)

    # 4. Per orang: tanggal mendatar, satu blok baris per karyawan
    if ndays <= MATRIX_MAX_DAYS:
        _per_person_sheet(wb, rows, date_from, ndays)

    # 5. Detail harian
    ws = wb.create_sheet("Detail harian")
    _header(ws, 1, ["PIN", "Nama", "Tanggal", "Shift", "Jam shift", "Masuk", "Pulang", "Telat (menit)",
                    "Pulang cepat (menit)", "Jam kerja", "Status", "Keterangan"])
    i = 2
    for e, dres, _ in rows:
        for r in dres:
            d = r.as_dict()
            vals = [e.pin, e.name, r.date, d["shift_code"] or ("OFF" if d["slot"] == "off" else None),
                    f'{d["shift_start"]}-{d["shift_end"]}' if d["shift_code"] else None,
                    r.time_in, r.time_out, r.late_minutes or None, r.early_minutes or None,
                    round(r.work_minutes / 60, 2) or None, d["status_label"], d["absence_note"] or d["holiday"] or None]
            for j, v in enumerate(vals, start=1):
                cell = ws.cell(row=i, column=j, value=v)
                if j == 3:
                    cell.number_format = "DD/MM/YYYY"
                elif j in (6, 7) and v:
                    cell.number_format = "DD/MM HH:MM"
            i += 1
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = f"A1:L{max(i - 1, 1)}"
    _widths(ws, [13, 28, 12, 7, 12, 13, 13, 12, 15, 10, 22, 30])

    name = f"rekap-absensi_{date_from}_{date_to}.xlsx"
    return xlsx_response(wb, name)


@router.get("/employees")
def employee_options(q: str | None = None, db: Session = Depends(get_db), _: User = Depends(current_user)):
    """Daftar ringkas karyawan aktif untuk pilihan filter."""
    stmt = employee_query(q, None, None, None, None).order_by(Employee.name).limit(1000)
    return [{"id": e.id, "pin": e.pin, "name": e.name} for e in db.scalars(stmt)]



PERSON_ROWS = ["Shift", "Jam shift", "Masuk", "Pulang", "Telat (mnt)", "Pulang cepat (mnt)", "Jam kerja", "Status"]


def _hm(t) -> str | None:
    return t.strftime("%H:%M") if t else None


def _per_person_sheet(wb: Workbook, rows, date_from: date, ndays: int) -> None:
    ws = wb.create_sheet("Per orang")
    dates = [date_from + timedelta(days=i) for i in range(ndays)]
    fills = {k: PatternFill("solid", fgColor=v) for k, v in FILLS.items()}
    sub_fill = PatternFill("solid", fgColor="E3EDF3")
    row = 1
    for e, dres, c in rows:
        title = ws.cell(row=row, column=1, value=f"{e.name}  ·  PIN {e.pin}" + (f"  ·  {e.crew.name}" if e.crew else "")
                        + (f"  ·  {e.department.name}" if e.department else ""))
        title.font = Font(bold=True, size=12)
        ws.cell(row=row, column=3, value=(f"Masuk {c['masuk']} hari · Hadir {c['hadir']} · Telat {c['terlambat']}x "
                                          f"({c['late_minutes']} mnt) · Alpa {c['alpa']} · S/I/C {c['sakit']}/{c['izin']}/{c['cuti']}"))
        row += 1
        hdr = ws.cell(row=row, column=1, value="Tanggal")
        hdr.font, hdr.fill = HDR_FONT, HDR_FILL
        for j, d in enumerate(dates, start=2):
            cell = ws.cell(row=row, column=j, value=f"{d.day}\n{WEEKDAYS[d.weekday()]}")
            cell.font, cell.fill, cell.alignment = HDR_FONT, HDR_FILL, Alignment(horizontal="center", wrap_text=True)
            if d.weekday() == 6:
                cell.font = Font(bold=True, color="FFC7C3")
        ws.row_dimensions[row].height = 28
        row += 1
        for k, label in enumerate(PERSON_ROWS):
            lc = ws.cell(row=row + k, column=1, value=label)
            lc.font, lc.fill = Font(bold=True), sub_fill
        for j, r in enumerate(dres, start=2):
            d = r.as_dict()
            code = CODES.get(r.status, "")
            vals = [d["shift_code"] or ("OFF" if d["slot"] == "off" else None),
                    f'{d["shift_start"]}-{d["shift_end"]}' if d["shift_code"] else None,
                    _hm(r.time_in), _hm(r.time_out), r.late_minutes or None, r.early_minutes or None,
                    round(r.work_minutes / 60, 1) or None, code or None]
            for k, v in enumerate(vals):
                cell = ws.cell(row=row + k, column=j, value=v)
                cell.alignment = CENTER
                if k == len(vals) - 1 and code in fills:
                    cell.fill = fills[code]
                if k == 4 and v:
                    cell.font = Font(color="9C5700", bold=True)
        row += len(PERSON_ROWS) + 1
    ws.freeze_panes = "B1"
    _widths(ws, [20] + [7.5] * ndays)
