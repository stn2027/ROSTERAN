"""Kode status bisa diganti dari Pengaturan; perhitungan dan warna tetap mengikuti status."""
from datetime import date
from io import BytesIO
from types import SimpleNamespace

import pytest
from openpyxl import Workbook, load_workbook
from pydantic import ValidationError
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app import status_codes as sc
from app.attendance import OFF_CODES, STATUS_LABELS
from app.models import StatusCode
from app.routers import reports
from app.routers.reports import _code, _per_person_sheet
from app.routers.roster import ShiftIn


@pytest.fixture
def db():
    eng = create_engine("sqlite://")
    StatusCode.__table__.create(eng)
    with Session(eng) as s:
        yield s


def put(db, **changes):
    merged = sc.merge(sc.get_all(db), {k: {"code": c, "label": l} for k, (c, l) in changes.items()})
    changed = sc.save(db, merged, "tes")
    db.commit()
    return changed


def test_every_status_has_a_code_except_the_empty_ones():
    assert set(STATUS_LABELS) - set(sc.BY_STATUS) == {"belum", "tanpa_jadwal"}
    assert set(sc.BY_STATUS) <= set(STATUS_LABELS)
    assert len({d.code for d in sc.DEFAULTS}) == len(sc.DEFAULTS)
    for d in sc.DEFAULTS:
        assert sc.clean(d.status, d.code, d.label) == {"code": d.code, "label": d.label}


def test_change_is_stored_and_normalised(db):
    changed = put(db, alpa=(" tk ", "  Tanpa   keterangan "), hadir=("1", "Hadir"))
    assert set(changed) == {"alpa", "hadir"}
    cur = sc.get_all(db)
    assert cur["alpa"] == {"code": "TK", "label": "Tanpa keterangan"} and cur["hadir"]["code"] == "1"
    assert cur["terlambat"]["code"] == "T"
    assert _code(cur, "alpa") == "TK" and _code(cur, "belum") == ""


def test_back_to_default_removes_the_row(db):
    put(db, alpa=("TK", "Alpa"))
    put(db, alpa=("A", "Alpa"))
    assert db.scalar(select(func.count()).select_from(StatusCode)) == 0
    assert put(db, alpa=("A", "Alpa")) == {}


def test_two_codes_can_be_swapped(db):
    put(db, alpa=("T", "Alpa"), terlambat=("A", "Terlambat"))
    cur = sc.get_all(db)
    assert (cur["alpa"]["code"], cur["terlambat"]["code"]) == ("T", "A")


@pytest.mark.parametrize("status,code,label", [
    ("alpa", "h", "Alpa"),            # kembar dengan Hadir
    ("alpa", "", "Alpa"),
    ("alpa", "ALPHA", "Alpa"),
    ("alpa", "=A1", "Alpa"),          # rumus Excel
    ("alpa", "A B", "Alpa"),
    ("alpa", "TK", ""),
    ("alpa", "TK", "=1+1"),
    ("alpa", "TK", "a\x07b"),         # openpyxl menolak karakter kontrol
    ("alpa", "TK", "x" * 41),
    ("ngawur", "X", "X"),
])
def test_bad_values_rejected(db, status, code, label):
    with pytest.raises(ValueError):
        put(db, **{status: (code, label)})
    assert db.scalar(select(func.count()).select_from(StatusCode)) == 0


def test_excel_uses_new_code_and_keeps_status_colour(db):
    put(db, alpa=("TK", "Tanpa keterangan"), hadir=("A", "Ada"))  # huruf A pindah ke Hadir
    day = lambda status: SimpleNamespace(  # noqa: E731
        status=status, time_in=None, time_out=None, late_minutes=0, early_minutes=0, work_minutes=0,
        as_dict=lambda: {"shift_code": "D", "slot": "shift", "shift_start": "06:00", "shift_end": "18:00"})
    e = SimpleNamespace(name="Orang", pin="1", crew=None, department=None)
    c = dict.fromkeys(["masuk", "hadir", "terlambat", "late_minutes", "alpa", "sakit", "izin", "cuti"], 0)
    wb = Workbook()
    _per_person_sheet(wb, [(e, [day("alpa"), day("hadir")], c)], date(2026, 12, 1), 2, sc.get_all(db))
    buf = BytesIO()
    wb.save(buf)
    ws = load_workbook(BytesIO(buf.getvalue()))["Per orang"]
    alpa, hadir = ws.cell(row=10, column=2), ws.cell(row=10, column=3)
    assert (alpa.value, hadir.value) == ("TK", "A")
    assert alpa.fill.fgColor.rgb.endswith(sc.BY_STATUS["alpa"].fill)
    assert hadir.fill.fgColor.rgb.endswith(sc.BY_STATUS["hadir"].fill)


def test_full_export_runs_with_custom_codes(db, monkeypatch):
    put(db, alpa=("ALPA", "Tanpa keterangan"))
    total = reports._rates(reports._empty_counter())
    monkeypatch.setattr(reports, "_build", lambda *a: ([], [], total, []))
    monkeypatch.setattr(reports, "xlsx_response", lambda wb, name: wb)
    wb = reports.attendance_report_export(date(2026, 12, 1), date(2026, 12, 31), db=db, _=None)
    legend = {r[0].value: r[1].value for r in wb["Matriks"].iter_rows(min_row=2)}
    assert legend["ALPA"] == "Tanpa keterangan" and "A" not in legend and legend["H"] == "Hadir tepat waktu"


@pytest.mark.parametrize("code", [*OFF_CODES, "ct", " c "])
def test_shift_code_cannot_be_an_off_code(code):
    with pytest.raises(ValidationError):
        ShiftIn(code=code, name="X", start_time="06:00", end_time="18:00")
