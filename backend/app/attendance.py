"""Roster resolution + attendance engine.

Schedule for (employee, date):  override  >  employee assignment  >  crew assignment.
A night shift belongs to the date it starts (N 14 Nov 19:00 - 15 Nov 07:00 is "14 Nov").

Scan matching:
  * each scheduled shift has a window [start - window_before, end + window_after];
  * a scan goes to the shift whose window contains it; if two windows overlap
    (D -> N swap, back-to-back shifts) it goes to the shift whose start or end is
    nearest; ties go to the earlier shift (as its "out");
  * in = first scan, out = last scan of that shift; one scan only = incomplete;
  * scans not covered by any shift are reported on their calendar date
    (work on OFF day / without schedule).
Status priority: SIA (Sakit/Izin/Cuti) > Libur > shift result > Alpa.

Rencana vs Aktual:
  * RENCANA = jadwal yang diisi admin (lembar Jadwal Kerja / pola); tidak pernah ditimpa.
  * AKTUAL  = koreksi admin (actual_overrides) bila ada; kalau tidak, dideteksi dari scan:
    rencana diutamakan, tetapi bila scan jauh lebih cocok dengan shift lain (tukar shift),
    atau orang scan di hari OFF / tanpa rencana, shift yang paling cocok dipakai sebagai aktual.
  * keterlambatan dsb. dihitung terhadap AKTUAL; selisih rencana-aktual ditandai (deviation).
"""
from __future__ import annotations

import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from . import app_settings
from .config import settings
from .models import (
    ABSENCE_TYPES,
    Absence,
    ActualOverride,
    AttendanceLog,
    Employee,
    Holiday,
    RosterAssignment,
    RosterOverride,
    RosterPattern,
    Shift,
)

# Kode hari tidak masuk di Jadwal Kerja dan koreksi aktual -> off_code. Tidak boleh dipakai sebagai kode shift.
OFF_CODES = {"OFF": None, "C": "C", "CR": "C", "R": "C", "ROS": "C", "CT": "CT"}
OFF_CODE_LABELS = {"CT": "Cuti tahunan (CT)", "C": "Cuti roster (C)", "CR": "Cuti roster (C)"}
STATUS_LABELS = {
    "hadir": "Hadir",
    "terlambat": "Terlambat",
    "pulang_cepat": "Pulang cepat",
    "terlambat_pulang_cepat": "Terlambat & pulang cepat",
    "tidak_lengkap": "Tidak lengkap",
    "alpa": "Alpa",
    "S": "Sakit",
    "I": "Izin",
    "C": "Cuti",
    "libur": "Libur",
    "libur_masuk": "Masuk hari libur",
    "tanpa_jadwal": "Tanpa jadwal",
    "tanpa_jadwal_masuk": "Masuk tanpa jadwal",
    "berlangsung": "Sedang bekerja",
    "belum": "Belum mulai",
}
DEVIATION_LABELS = {
    "tukar": "Tukar shift",
    "masuk_off": "Masuk saat libur",
    "tanpa_rencana": "Masuk tanpa rencana",
    "tidak_masuk": "Tidak masuk (koreksi)",
    "lain": "Beda rencana",
}
SOURCE_LABELS = {"rencana": "Sesuai rencana", "otomatis": "Terdeteksi dari scan", "koreksi": "Koreksi admin"}

PLAN_BONUS = 120       # menit: rencana diutamakan; shift lain hanya menang bila jauh lebih cocok
DETECT_IN_MAX = 180    # menit: scan masuk paling lambat sejauh ini dari jam mulai shift hasil deteksi
MISSING_PENALTY = 180  # menit: hukuman bila scan masuk atau pulang tidak ada
LOOSE_COST = 1000      # scan dibiarkan lepas (tidak masuk shift mana pun) hanya bila tak ada yang cocok


@dataclass
class Slot:
    """Resolved schedule of one employee on one date."""

    kind: str  # shift | off | none
    shift: Shift | None = None
    source: str = ""  # override | employee | crew
    holiday: str | None = None
    off_code: str | None = None  # C = cuti roster, CT = cuti tahunan, None = OFF biasa

    @property
    def code(self) -> str | None:
        if self.kind == "shift":
            return self.shift.code if self.shift else None
        if self.kind == "off":
            return self.off_code or "OFF"
        return None


@dataclass
class DayResult:
    employee_id: int
    date: date
    slot: Slot
    status: str = ""
    scans: list[datetime] = field(default_factory=list)
    time_in: datetime | None = None
    time_out: datetime | None = None
    late_minutes: int = 0
    early_minutes: int = 0
    work_minutes: int = 0
    absence: str | None = None
    absence_note: str = ""
    plan: Slot | None = None          # rencana (slot = aktual)
    actual_source: str = "rencana"    # rencana | otomatis | koreksi
    correction_note: str = ""

    @property
    def deviation(self) -> str | None:
        p, a = self.plan or self.slot, self.slot
        if self.actual_source == "rencana":
            return "masuk_off" if self.status == "libur_masuk" else None
        if p.code == a.code:
            return None
        if p.kind == "shift" and a.kind == "shift":
            return "tukar"
        if p.kind == "off" and a.kind == "shift":
            return "masuk_off"
        if p.kind == "none" and a.kind == "shift":
            return "tanpa_rencana"
        if p.kind == "shift" and a.kind == "off":
            return "tidak_masuk"
        return "lain"

    def deviation_label(self) -> str | None:
        dev = self.deviation
        if not dev:
            return None
        p = self.plan or self.slot
        if self.actual_source == "rencana":
            return DEVIATION_LABELS[dev]
        return f"{DEVIATION_LABELS[dev]}: {p.code or 'tanpa rencana'} → {self.slot.code or '–'}"

    def as_dict(self) -> dict:
        s = self.slot.shift
        p = self.plan or self.slot
        return {
            "employee_id": self.employee_id,
            "date": self.date.isoformat(),
            "slot": self.slot.kind,
            "source": self.slot.source,
            "holiday": self.slot.holiday,
            "shift_id": s.id if s else None,
            "shift_code": s.code if s else None,
            "shift_color": s.color if s else None,
            "shift_start": s.start_time.strftime("%H:%M") if s else None,
            "shift_end": s.end_time.strftime("%H:%M") if s else None,
            "status": self.status,
            "status_label": (OFF_CODE_LABELS[self.slot.off_code] if self.slot.off_code in OFF_CODE_LABELS and self.status == "libur" else STATUS_LABELS.get(self.status, self.status)),
            "off_code": self.slot.off_code,
            "time_in": self.time_in.isoformat() if self.time_in else None,
            "time_out": self.time_out.isoformat() if self.time_out else None,
            "late_minutes": self.late_minutes,
            "early_minutes": self.early_minutes,
            "work_minutes": self.work_minutes,
            "scan_count": len(self.scans),
            "scans": [t.isoformat() for t in self.scans],
            "absence": self.absence,
            "absence_note": self.absence_note,
            "plan_slot": p.kind,
            "plan_code": p.code,
            "plan_color": p.shift.color if p.shift else None,
            "plan_start": p.shift.start_time.strftime("%H:%M") if p.shift else None,
            "plan_end": p.shift.end_time.strftime("%H:%M") if p.shift else None,
            "actual_code": self.slot.code,
            "actual_source": self.actual_source,
            "actual_source_label": SOURCE_LABELS.get(self.actual_source, self.actual_source),
            "correction_note": self.correction_note,
            "deviation": self.deviation,
            "deviation_label": self.deviation_label(),
        }


def daterange(a: date, b: date):
    d = a
    while d <= b:
        yield d
        d += timedelta(days=1)


def shift_bounds(s: Shift, d: date) -> tuple[datetime, datetime]:
    start = datetime.combine(d, s.start_time)
    end = datetime.combine(d, s.end_time)
    if end <= start:
        end += timedelta(days=1)
    return start, end


def shift_window(s: Shift, d: date) -> tuple[datetime, datetime]:
    start, end = shift_bounds(s, d)
    return start - timedelta(minutes=s.window_before), end + timedelta(minutes=s.window_after)


# ---------------------------------------------------------------- schedule


class Roster:
    """Loads roster data once for a set of employees and a date range."""

    def __init__(self, db: Session, employees: list[Employee], date_from: date, date_to: date):
        self.employees = {e.id: e for e in employees}
        self.shifts = {s.id: s for s in db.scalars(select(Shift))}
        self.patterns = {p.id: p for p in db.scalars(select(RosterPattern))}
        hs = db.scalars(select(Holiday).where(Holiday.date.between(date_from, date_to))).all()
        self.holidays = {h.date: h.name for h in hs if h.kind != "PK"}
        self.events = {h.date: h.name for h in hs if h.kind == "PK"}
        emp_ids = list(self.employees)
        crew_ids = {e.crew_id for e in employees if e.crew_id}
        q = select(RosterAssignment).where(
            RosterAssignment.start_date <= date_to,
            or_(RosterAssignment.end_date.is_(None), RosterAssignment.end_date >= date_from),
            or_(RosterAssignment.employee_id.in_(emp_ids or [0]), RosterAssignment.crew_id.in_(crew_ids or [0])),
        ).order_by(RosterAssignment.start_date.desc(), RosterAssignment.id.desc())
        self.by_emp: dict[int, list[RosterAssignment]] = defaultdict(list)
        self.by_crew: dict[int, list[RosterAssignment]] = defaultdict(list)
        for a in db.scalars(q):
            (self.by_emp[a.employee_id] if a.employee_id else self.by_crew[a.crew_id]).append(a)
        self.overrides = {(o.employee_id, o.date): o for o in db.scalars(
            select(RosterOverride).where(RosterOverride.employee_id.in_(emp_ids or [0]),
                                         RosterOverride.date.between(date_from, date_to)))}
        self.actuals = {(o.employee_id, o.date): o for o in db.scalars(
            select(ActualOverride).where(ActualOverride.employee_id.in_(emp_ids or [0]),
                                         ActualOverride.date.between(date_from, date_to)))}
        self.active_shifts = sorted((s for s in self.shifts.values() if s.is_active), key=lambda s: s.code)

    def actual(self, emp_id: int, d: date) -> tuple[Slot | None, str]:
        """Koreksi aktual dari admin (None bila tidak ada)."""
        o = self.actuals.get((emp_id, d))
        if not o:
            return None, ""
        s = self.shifts.get(o.shift_id) if o.shift_id else None
        return Slot("shift" if s else "off", s, "koreksi", self.holidays.get(d), None if s else o.off_code), o.notes or ""

    @staticmethod
    def _active(assignments: list[RosterAssignment], d: date) -> RosterAssignment | None:
        for a in assignments:  # newest start_date first
            if a.start_date <= d and (a.end_date is None or a.end_date >= d):
                return a
        return None

    def slot(self, emp_id: int, d: date) -> Slot:
        holiday = self.holidays.get(d)
        o = self.overrides.get((emp_id, d))
        if o:
            s = self.shifts.get(o.shift_id) if o.shift_id else None
            return Slot("shift" if s else "off", s, "override", holiday, None if s else o.off_code)
        emp = self.employees[emp_id]
        a = self._active(self.by_emp.get(emp_id, []), d)
        source = "employee"
        if not a and emp.crew_id:
            a, source = self._active(self.by_crew.get(emp.crew_id, []), d), "crew"
        if not a:
            return Slot("none", None, "", holiday)
        p = self.patterns.get(a.pattern_id)
        if not p or not p.days:
            return Slot("none", None, "", holiday)
        if holiday and p.observe_holidays:
            return Slot("off", None, source, holiday)
        sid = p.days[(d - a.start_date).days % len(p.days)]
        s = self.shifts.get(sid) if sid else None
        return Slot("shift" if s else "off", s, source, holiday)


# ---------------------------------------------------------------- engine


def _now_local() -> datetime:
    return datetime.now(ZoneInfo(settings.app_tz)).replace(tzinfo=None)


def compute(db: Session, employees: list[Employee], date_from: date, date_to: date) -> dict[int, list[DayResult]]:
    """Attendance per employee per date (inclusive range)."""
    if not employees:
        return {}
    # one extra day each side so night shifts and windows across the range edges resolve correctly
    roster = Roster(db, employees, date_from - timedelta(days=1), date_to + timedelta(days=1))
    pins = {e.pin: e.id for e in employees}
    scans: dict[int, list[datetime]] = defaultdict(list)
    lo = datetime.combine(date_from - timedelta(days=1), time.min)
    hi = datetime.combine(date_to + timedelta(days=2), time.min)
    for pin, t in db.execute(
        select(AttendanceLog.pin, AttendanceLog.punch_time)
        .where(AttendanceLog.pin.in_(list(pins)), AttendanceLog.punch_time >= lo, AttendanceLog.punch_time < hi)
        .order_by(AttendanceLog.punch_time)
    ):
        scans[pins[pin]].append(t)

    absences: dict[int, list[Absence]] = defaultdict(list)
    for a in db.scalars(select(Absence).where(
            Absence.employee_id.in_([e.id for e in employees]),
            and_(Absence.date_from <= date_to, Absence.date_to >= date_from))):
        absences[a.employee_id].append(a)

    now = _now_local()
    dedup = app_settings.get(db, "scan_dedup_minutes")
    out: dict[int, list[DayResult]] = {}
    for emp in employees:
        out[emp.id] = _compute_employee(emp.id, roster, scans.get(emp.id, []), absences.get(emp.id, []),
                                        date_from, date_to, now, dedup)
    return out


def dedup_scans(scans: list[datetime], minutes: int) -> list[datetime]:
    """Collapse double taps: a scan within `minutes` of the previously kept scan is dropped."""
    out: list[datetime] = []
    gap = timedelta(minutes=minutes)
    for t in sorted(scans):
        if not out or t - out[-1] > gap:
            out.append(t)
    return out


def _compute_employee(emp_id, roster: Roster, emp_scans, emp_abs, date_from, date_to, now,
                      dedup_minutes: int | None = None) -> list[DayResult]:
    emp_scans = dedup_scans(emp_scans, settings.scan_dedup_minutes if dedup_minutes is None else dedup_minutes)
    days = list(daterange(date_from - timedelta(days=1), date_to + timedelta(days=1)))
    results: dict[date, DayResult] = {}
    for d in days:
        plan = roster.slot(emp_id, d)
        act, note = roster.actual(emp_id, d)
        r = DayResult(emp_id, d, act or plan, plan=plan)
        if act:
            r.actual_source, r.correction_note = "koreksi", note
        results[d] = r
    loose = _match_scans(results, roster.active_shifts, emp_scans)

    for d in daterange(date_from, date_to):
        r = results[d]
        ab = next((a for a in emp_abs if a.date_from <= d <= a.date_to), None)
        if r.slot.kind == "shift":
            _eval_shift(r, now)
        else:
            r.scans = loose.get(d, [])
            if r.scans:
                r.time_in, r.time_out = r.scans[0], (r.scans[-1] if len(r.scans) > 1 else None)
                if r.time_out:
                    r.work_minutes = int((r.time_out - r.time_in).total_seconds() // 60)
                r.status = "libur_masuk" if r.slot.kind == "off" else "tanpa_jadwal_masuk"
            else:
                r.status = "libur" if r.slot.kind == "off" else "tanpa_jadwal"
        if ab:
            # SIA counts only on scheduled work days (or days without a schedule); OFF days stay Libur
            r.absence, r.absence_note = ab.type, ab.notes
            if r.slot.kind == "shift" or (r.slot.kind == "none" and not r.scans):
                r.status = ab.type
    return [results[d] for d in daterange(date_from, date_to)]


def _inst(d: date, s: Shift, kind: str) -> tuple:
    start, end = shift_bounds(s, d)
    ws, we = shift_window(s, d)
    return (d, s, start, end, ws, we, kind)


def _mins(a: datetime, b: datetime) -> float:
    return abs((a - b).total_seconds()) / 60


def _match_scans(results: dict[date, DayResult], active_shifts: list[Shift],
                 scans: list[datetime]) -> dict[date, list[datetime]]:
    """Bagi scan ke tanggal/shift dan isi results[d].scans. Tanggal yang aktualnya terdeteksi beda dari rencana
    diganti slot-nya. Scan yang tidak cocok dengan shift mana pun dikembalikan per tanggal kalender."""
    fixed = {d: _inst(d, r.slot.shift, "koreksi" if r.actual_source == "koreksi" else "rencana")
             for d, r in results.items() if r.slot.kind == "shift" and r.slot.shift}
    alts = [_inst(d, s, "otomatis") for d, r in results.items() if r.actual_source != "koreksi"
            for s in active_shifts if not (d in fixed and fixed[d][1].id == s.id)]
    rank = {"koreksi": 0, "rencana": 1, "otomatis": 2}
    by_date: dict[date, list[tuple]] = defaultdict(list)
    for inst in list(fixed.values()) + alts:
        by_date[inst[0]].append(inst)
    one = timedelta(days=1)
    n = len(scans)
    loose: dict[date, list[datetime]] = defaultdict(list)

    def score(sess: list[datetime], inst: tuple) -> float:
        start, end, kind = inst[2], inst[3], inst[6]
        if len(sess) >= 2:
            sc = _mins(sess[0], start) + _mins(sess[-1], end)
        else:
            t = sess[0]
            sc = (_mins(t, start) if kind == "otomatis" else min(_mins(t, start), _mins(t, end))) + MISSING_PENALTY
        if kind == "rencana":
            sc -= PLAN_BONUS
        elif kind == "koreksi":
            sc -= 100000
        return sc

    def options(i: int, used: frozenset):
        """Semua cara scan ke-i memulai sesi: (instance, indeks setelah sesi, skor)."""
        t = scans[i]
        td = t.date()
        for inst in by_date.get(td - one, []) + by_date.get(td, []) + by_date.get(td + one, []):
            d, s, start, _end, ws, we, kind = inst
            if d in used:
                continue
            if kind == "otomatis":
                if not (start - timedelta(minutes=s.window_before) <= t <= start + timedelta(minutes=DETECT_IN_MAX)):
                    continue
            elif not (ws <= t <= we):
                continue
            j = i + 1
            while True:
                yield inst, j, score(scans[i:j], inst)
                if j >= n or scans[j] > we:
                    break
                j += 1

    # pembagian scan dengan total skor terkecil (scan yang tak cocok ke shift mana pun = 'lepas')
    memo: dict = {}

    def best(i: int, used: frozenset) -> tuple:
        if i >= n:
            return (0.0,), None
        key = (i, frozenset(u for u in used if u >= scans[i].date() - one))
        if key in memo:
            return memo[key]
        res = ((LOOSE_COST + best(i + 1, used)[0][0], 9), None)
        for inst, j, sc in options(i, used):
            cand = (sc + best(j, used | {inst[0]})[0][0], rank[inst[6]], inst[2])
            if cand < res[0]:
                res = (cand, (inst, j))
        memo[key] = res
        return res

    old = sys.getrecursionlimit()
    sys.setrecursionlimit(max(old, 4 * n + 200))
    try:
        i, used = 0, frozenset()
        while i < n:
            _cost, choice = best(i, used)
            if choice is None:
                loose[scans[i].date()].append(scans[i])
                i += 1
                continue
            inst, j = choice
            d, s, kind = inst[0], inst[1], inst[6]
            used = used | {d}
            r = results[d]
            if kind == "otomatis":
                r.slot = Slot("shift", s, "otomatis", r.plan.holiday if r.plan else None)
                r.actual_source = "otomatis"
            r.scans = scans[i:j]
            i = j
    finally:
        sys.setrecursionlimit(old)
    return loose


def _eval_shift(r: DayResult, now: datetime) -> None:
    s = r.slot.shift
    start, end = shift_bounds(s, r.date)
    _, wend = shift_window(s, r.date)
    sc = r.scans
    if not sc:
        r.status = "belum" if now < start else ("berlangsung" if now < wend else "alpa")
        return
    if len(sc) == 1:
        t = sc[0]
        if abs((t - start).total_seconds()) <= abs((t - end).total_seconds()):
            r.time_in = t
        else:
            r.time_out = t
        if r.time_in and not getattr(s, "require_checkout", True):
            r.status = "hadir"  # refined to terlambat below
        else:
            r.status = "berlangsung" if (r.time_in and now < wend) else "tidak_lengkap"
    else:
        r.time_in, r.time_out = sc[0], sc[-1]
    if r.time_in and r.time_in > start + timedelta(minutes=s.late_tolerance):
        r.late_minutes = int((r.time_in - start).total_seconds() // 60)
    if r.time_out and r.time_out < end - timedelta(minutes=s.early_tolerance):
        r.early_minutes = int((end - r.time_out).total_seconds() // 60)
    if r.time_in and r.time_out:
        r.work_minutes = max(0, int((r.time_out - r.time_in).total_seconds() // 60) - s.break_minutes)
        if r.late_minutes and r.early_minutes:
            r.status = "terlambat_pulang_cepat"
        elif r.late_minutes:
            r.status = "terlambat"
        elif r.early_minutes:
            r.status = "pulang_cepat"
        else:
            r.status = "hadir"
    elif r.status == "hadir" and r.late_minutes:
        r.status = "terlambat"


PRESENT = {"hadir", "terlambat", "pulang_cepat", "terlambat_pulang_cepat", "tidak_lengkap", "berlangsung"}


def recap(days: list[DayResult]) -> dict:
    c = defaultdict(int)
    for r in days:
        c[r.status] += 1
        if r.slot.kind == "shift":
            c["hari_kerja"] += 1
        if r.deviation == "tukar":
            c["tukar_shift"] += 1
        elif r.deviation == "masuk_off":
            c["masuk_off"] += 1
        elif r.deviation == "tanpa_rencana":
            c["tanpa_rencana"] += 1
        c["late_minutes"] += r.late_minutes
        c["early_minutes"] += r.early_minutes
        c["work_minutes"] += r.work_minutes
        if r.late_minutes:
            c["late_count"] += 1
        if r.early_minutes:
            c["early_count"] += 1
    return {
        "hari_kerja": c["hari_kerja"],
        "hadir": sum(c[k] for k in PRESENT),
        "tepat_waktu": c["hadir"],
        "terlambat": c["late_count"],
        "late_minutes": c["late_minutes"],
        "pulang_cepat": c["early_count"],
        "early_minutes": c["early_minutes"],
        "tidak_lengkap": c["tidak_lengkap"],
        "alpa": c["alpa"],
        "sakit": c["S"],
        "izin": c["I"],
        "cuti": c["C"],
        "libur": c["libur"],
        "libur_masuk": c["masuk_off"],
        "tukar_shift": c["tukar_shift"],
        "tanpa_rencana": c["tanpa_rencana"],
        "tanpa_jadwal": c["tanpa_jadwal"] + c["tanpa_jadwal_masuk"],
        "work_minutes": c["work_minutes"],
    }


__all__ = ["ABSENCE_TYPES", "STATUS_LABELS", "Roster", "compute", "recap", "shift_bounds", "daterange"]
