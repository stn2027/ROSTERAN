from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..device_service import security_flags
from ..models import AttendanceLog, Device, Employee, PullRun, User

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("")
def dashboard(db: Session = Depends(get_db), _: User = Depends(current_user)):
    from ..attendance import _now_local

    today = datetime.combine(_now_local().date(), time.min)
    devices = db.scalars(select(Device).where(Device.is_active.is_(True)).order_by(Device.name)).all()
    logs_today = db.scalar(select(func.count()).select_from(AttendanceLog).where(AttendanceLog.punch_time >= today))
    people_today = db.scalar(select(func.count(func.distinct(AttendanceLog.pin))).where(AttendanceLog.punch_time >= today))
    total_logs = db.scalar(select(func.count()).select_from(AttendanceLog))
    employees = db.scalar(select(func.count()).select_from(Employee).where(Employee.is_active.is_(True)))
    unknown = db.scalar(select(func.count(func.distinct(AttendanceLog.pin)))
                        .where(~AttendanceLog.pin.in_(select(Employee.pin))))
    hourly = db.execute(
        select(func.extract("hour", AttendanceLog.punch_time).label("h"), func.count())
        .where(AttendanceLog.punch_time >= today, AttendanceLog.punch_time < today + timedelta(days=1))
        .group_by("h").order_by("h")
    ).all()
    recent = db.execute(
        select(PullRun, Device.name).join(Device, Device.id == PullRun.device_id).order_by(PullRun.id.desc()).limit(8)
    ).all()
    return {
        "devices": [{"id": d.id, "name": d.name, "ip": d.ip, "online": d.online, "last_check_at": d.last_check_at,
                     "last_pull_at": d.last_pull_at, "record_count": d.record_count, "time_offset_seconds": d.time_offset_seconds,
                     "flags": security_flags(d), "last_error": d.last_error} for d in devices],
        "logs_today": logs_today, "people_today": people_today, "total_logs": total_logs,
        "employees": employees, "unknown_pins": unknown,
        "hourly_today": [{"hour": int(h), "count": c} for h, c in hourly],
        "recent_pulls": [{"id": r.id, "device_name": n, "status": r.status, "inserted": r.inserted,
                          "started_at": r.started_at, "error": r.error, "trigger": r.trigger} for r, n in recent],
    }


@router.get("/today")
def today_presence(db: Session = Depends(get_db), _: User = Depends(current_user)):
    """Siapa yang scan hari ini (jam dinding mesin), scan pertama/terakhir. Tidak butuh jadwal shift."""
    from sqlalchemy.orm import joinedload

    from ..attendance import _now_local

    today = _now_local().date()  # tanggal di zona waktu aplikasi (jam dinding mesin), bukan UTC container
    start = datetime.combine(today, time.min)
    end = start + timedelta(days=1)
    rows = db.execute(
        select(AttendanceLog.pin, func.min(AttendanceLog.punch_time), func.max(AttendanceLog.punch_time),
               func.count(), func.max(AttendanceLog.device_id))
        .where(AttendanceLog.punch_time >= start, AttendanceLog.punch_time < end)
        .group_by(AttendanceLog.pin)
    ).all()
    emps = {e.pin: e for e in db.scalars(
        select(Employee).where(Employee.pin.in_([r[0] for r in rows]))
        .options(joinedload(Employee.department), joinedload(Employee.crew), joinedload(Employee.site)))}
    dev_names = {d.id: d.name for d in db.scalars(select(Device))}
    present = []
    for pin, first, last, n, dev in rows:
        e = emps.get(pin)
        present.append({
            "pin": pin, "employee_id": e.id if e else None, "name": e.name if e else None,
            "crew_name": e.crew.name if e and e.crew else None,
            "department_name": e.department.name if e and e.department else None,
            "site_name": e.site.name if e and e.site else None,
            "first": first, "last": last if n > 1 and last != first else None, "scans": n,
            "device_name": dev_names.get(dev),
        })
    present.sort(key=lambda x: x["first"], reverse=True)
    active = db.scalar(select(func.count()).select_from(Employee).where(Employee.is_active.is_(True)))
    known = sum(1 for p in present if p["employee_id"])
    return {"date": today, "active": active, "present": known, "unknown": len(present) - known,
            "absent": max(0, active - known), "items": present}


@router.get("/overview")
def overview(db: Session = Depends(get_db), _: User = Depends(current_user)):
    """Semua isi Dashboard dalam satu panggilan: status mesin, kehadiran hari ini per kategori, daftar penting."""
    from sqlalchemy.orm import joinedload

    from .. import app_settings
    from ..attendance import _now_local, compute

    now = _now_local()
    today = now.date()
    start = datetime.combine(today, time.min)
    end = start + timedelta(days=1)

    emps = db.scalars(select(Employee).where(Employee.is_active.is_(True))
                      .options(joinedload(Employee.crew), joinedload(Employee.department))
                      .order_by(Employee.name)).unique().all()
    res = compute(db, emps, today, today)

    counts = {k: 0 for k in ("hadir", "terlambat", "belum_datang", "belum_waktu", "alpa", "sia", "libur", "tanpa_jadwal")}
    by_crew: dict[str, dict] = {}
    by_shift: dict[str, dict] = {}
    late, missing, no_sched, changed = [], [], [], []
    for e in emps:
        r = res[e.id][0]
        st = r.status
        crew = e.crew.name if e.crew else "Belum ada kelompok"
        g = by_crew.setdefault(crew, {"name": crew, "expected": 0, "present": 0})
        base = {"id": e.id, "name": e.name, "pin": e.pin, "crew": e.crew.name if e.crew else None,
                "shift": r.slot.shift.code if r.slot.shift else None,
                "start": r.slot.shift.start_time.strftime("%H:%M") if r.slot.shift else None,
                "time_in": r.time_in.strftime("%H:%M") if r.time_in else None}
        if st in ("S", "I", "C"):
            cat = "sia"
        elif st == "alpa":
            cat = "alpa"
        elif st == "belum":
            cat = "belum_waktu"
        elif st == "berlangsung" and not r.scans:
            cat = "belum_datang"
        elif st == "libur":
            cat = "libur"
        elif st == "tanpa_jadwal":
            cat = "tanpa_jadwal"
        elif r.deviation == "tanpa_rencana":
            cat = "hadir"  # belum ada rencana: dihitung hadir, tidak dinilai terlambat
        elif r.late_minutes:
            cat = "terlambat"
        else:
            cat = "hadir"
        counts[cat] += 1
        planned = r.plan or r.slot
        if planned.kind == "shift":
            g["expected"] += 1
        if r.scans:
            g["present"] += 1
        if planned.kind == "shift" and planned.shift:
            s = planned.shift
            b = by_shift.setdefault(s.code, {
                "code": s.code, "name": s.name, "color": s.color, "start": s.start_time.strftime("%H:%M"),
                "end": s.end_time.strftime("%H:%M"), "expected": 0, "present": 0})
            b["expected"] += 1
            if r.scans:
                b["present"] += 1
        if cat == "terlambat":
            late.append({**base, "late": r.late_minutes})
        elif cat in ("belum_datang", "alpa"):
            missing.append({**base, "status": cat})
        if st == "tanpa_jadwal_masuk" or r.deviation == "tanpa_rencana":
            no_sched.append(base)
        elif r.deviation in ("tukar", "masuk_off", "tidak_masuk", "lain"):
            changed.append({**base, "plan": (r.plan or r.slot).code, "actual": r.slot.code,
                            "source": r.actual_source, "label": r.deviation_label()})
    late.sort(key=lambda x: -x["late"])
    missing.sort(key=lambda x: (x["start"] or "", x["name"] or ""))

    emp_by_pin = {e.pin: e for e in emps}
    feed_rows = db.execute(select(AttendanceLog.pin, AttendanceLog.punch_time)
                           .where(AttendanceLog.punch_time >= start, AttendanceLog.punch_time < end)
                           .order_by(AttendanceLog.punch_time.desc()).limit(40)).all()
    feed = [{"pin": p, "time": t.strftime("%H:%M"), "name": emp_by_pin[p].name if p in emp_by_pin else None,
             "crew": emp_by_pin[p].crew.name if p in emp_by_pin and emp_by_pin[p].crew else None} for p, t in feed_rows]
    scans_today = db.scalar(select(func.count()).select_from(AttendanceLog)
                            .where(AttendanceLog.punch_time >= start, AttendanceLog.punch_time < end))
    unknown_today = db.scalar(select(func.count(func.distinct(AttendanceLog.pin)))
                              .where(AttendanceLog.punch_time >= start, AttendanceLog.punch_time < end,
                                     ~AttendanceLog.pin.in_(select(Employee.pin))))
    hourly = db.execute(
        select(func.extract("hour", AttendanceLog.punch_time).label("h"), func.count())
        .where(AttendanceLog.punch_time >= start, AttendanceLog.punch_time < end).group_by("h").order_by("h")
    ).all()

    devices = db.scalars(select(Device).where(Device.is_active.is_(True)).order_by(Device.name)).all()
    active_pins = select(Employee.pin).where(Employee.is_active.is_(True))
    present_by_dev = dict(db.execute(
        select(AttendanceLog.device_id, func.count(func.distinct(AttendanceLog.pin)))
        .where(AttendanceLog.punch_time >= start, AttendanceLog.punch_time < end, AttendanceLog.pin.in_(active_pins))
        .group_by(AttendanceLog.device_id)).all())
    pulls =db.execute(select(PullRun, Device.name).join(Device, Device.id == PullRun.device_id)
                       .order_by(PullRun.id.desc()).limit(5)).all()
    last_pull = {}
    for r, _n in db.execute(select(PullRun, Device.name).join(Device, Device.id == PullRun.device_id)
                            .order_by(PullRun.id.desc()).limit(50)).all():
        last_pull.setdefault(r.device_id, r)
    try:
        poll = app_settings.get(db, "poll_interval_seconds")
    except Exception:
        poll = None

    return {
        "now": now.isoformat(timespec="seconds"), "date": today, "poll_seconds": poll,
        "employees": len(emps), "counts": counts, "scans_today": scans_today, "unknown_today": unknown_today,
        "by_crew": sorted(by_crew.values(), key=lambda g: g["name"]),
        "by_shift": sorted(by_shift.values(), key=lambda b: (b["start"], b["code"])),
        "late": late[:50], "missing": missing[:80], "no_schedule": no_sched[:50], "changed": changed[:50], "feed": feed,
        "hourly": [{"hour": int(h), "count": c} for h, c in hourly],
        "devices": [{
            "id": d.id, "name": d.name, "ip": d.ip, "online": d.online, "last_check_at": d.last_check_at,
            "last_ok_at": d.last_ok_at, "last_pull_at": d.last_pull_at, "last_error": d.last_error,
            "time_offset_seconds": d.time_offset_seconds, "user_count": d.user_count, "finger_count": d.finger_count,
            "vendor": d.vendor, "face_count": d.face_count,
            "record_count": d.record_count, "record_cap": d.record_cap, "flags": security_flags(d),
            "last_pull_status": last_pull[d.id].status if d.id in last_pull else None,
            "last_pull_inserted": last_pull[d.id].inserted if d.id in last_pull else None,
            "present_today": present_by_dev.get(d.id, 0),
        } for d in devices],
        "pulls": [{"id": r.id, "device_name": n, "status": r.status, "inserted": r.inserted,
                   "started_at": r.started_at, "error": r.error, "trigger": r.trigger} for r, n in pulls],
    }
