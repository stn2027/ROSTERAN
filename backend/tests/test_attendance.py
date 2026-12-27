"""Attendance engine tests (no database)."""
from datetime import date, datetime, time
from types import SimpleNamespace

from app.attendance import Roster, Slot, _compute_employee, recap

D = date(2026, 11, 10)
NOW = datetime(2026, 12, 1, 12, 0)  # everything in the past


def shift(code, start, end, **kw):
    base = dict(id=hash(code) % 1000, code=code, color="#000000", start_time=time(*start), end_time=time(*end),
                break_minutes=60, late_tolerance=5, early_tolerance=0, window_before=180, window_after=300)
    base.update(kw)
    return SimpleNamespace(**base)


DS = shift("DS", (7, 0), (19, 0))
NS = shift("NS", (19, 0), (7, 0))


class FakeRoster:
    def __init__(self, plan: dict):
        self.plan = plan  # date -> Shift | "OFF" | None

    def slot(self, emp_id, d):
        v = self.plan.get(d)
        if v == "OFF":
            return Slot("off")
        if v is None:
            return Slot("none")
        return Slot("shift", v, "employee")

    active_shifts = ()  # no shift detection from scans

    def actual(self, emp_id, d):
        return None, ""  # no admin correction


def run(plan, scans, absences=(), d_from=D, d_to=D, now=NOW, dedup=10):
    return _compute_employee(1, FakeRoster(plan), sorted(scans), list(absences), d_from, d_to, now, dedup)


def dt(day_offset, h, m=0):
    return datetime.combine(D, time(h, m)) + (datetime.combine(date(2000, 1, 1 + day_offset), time()) - datetime(2000, 1, 1))


def test_day_shift_on_time():
    r = run({D: DS}, [dt(0, 6, 50), dt(0, 19, 5)])[0]
    assert r.status == "hadir" and r.late_minutes == 0 and r.early_minutes == 0
    assert r.work_minutes == 12 * 60 + 15 - 60


def test_late_beyond_tolerance():
    r = run({D: DS}, [dt(0, 7, 20), dt(0, 19, 0)])[0]
    assert r.status == "terlambat" and r.late_minutes == 20


def test_within_tolerance_not_late():
    r = run({D: DS}, [dt(0, 7, 4), dt(0, 19, 0)])[0]
    assert r.status == "hadir" and r.late_minutes == 0


def test_early_leave():
    r = run({D: DS}, [dt(0, 6, 55), dt(0, 17, 30)])[0]
    assert r.status == "pulang_cepat" and r.early_minutes == 90


def test_night_shift_belongs_to_start_date():
    res = run({D: NS}, [dt(0, 18, 45), dt(1, 7, 10)], d_to=date(2026, 11, 11))
    assert res[0].status == "hadir"
    assert res[0].time_in == dt(0, 18, 45) and res[0].time_out == dt(1, 7, 10)
    assert res[1].status == "tanpa_jadwal" and not res[1].scans


def test_double_scan_first_in_last_out():
    r = run({D: DS}, [dt(0, 6, 50), dt(0, 6, 50, ) , dt(0, 6, 52), dt(0, 19, 1), dt(0, 19, 3)])[0]
    # 6:50, 6:52 and 19:01, 19:03 are double taps (<10 min): first of each burst is kept
    assert r.time_in == dt(0, 6, 50) and r.time_out == dt(0, 19, 1) and r.status == "hadir"
    assert r.scans == [dt(0, 6, 50), dt(0, 19, 1)]


def test_ns_then_ds_back_to_back_split_at_boundary():
    nxt = date(2026, 11, 11)
    res = run({D: NS, nxt: DS}, [dt(0, 18, 50), dt(1, 6, 58), dt(1, 7, 4), dt(1, 19, 2)], d_to=nxt, dedup=0)
    assert res[0].time_in == dt(0, 18, 50) and res[0].time_out == dt(1, 6, 58)
    assert res[1].time_in == dt(1, 7, 4) and res[1].time_out == dt(1, 19, 2)


def test_ds_to_ns_swap_nearest_shift():
    nxt = date(2026, 11, 11)
    res = run({D: DS, nxt: NS}, [dt(0, 6, 55), dt(0, 19, 2), dt(1, 18, 50), dt(2, 7, 5)], d_to=nxt)
    assert res[0].status == "hadir" and res[0].time_out == dt(0, 19, 2)
    assert res[1].status == "hadir" and res[1].time_in == dt(1, 18, 50)


def test_alpa_when_no_scan():
    assert run({D: DS}, [])[0].status == "alpa"


def test_ongoing_and_future():
    assert run({D: DS}, [], now=datetime.combine(D, time(5)))[0].status == "belum"
    assert run({D: DS}, [dt(0, 6, 58)], now=datetime.combine(D, time(12)))[0].status == "berlangsung"


def test_single_scan_incomplete():
    r = run({D: DS}, [dt(0, 19, 2)])[0]
    assert r.status == "tidak_lengkap" and r.time_out == dt(0, 19, 2) and r.time_in is None


def test_sia_overrides_alpa():
    ab = SimpleNamespace(type="S", date_from=D, date_to=D, notes="demam")
    r = run({D: DS}, [], [ab])[0]
    assert r.status == "S" and r.absence_note == "demam"


def test_off_day_with_scans():
    r = run({D: "OFF"}, [dt(0, 8, 0), dt(0, 16, 0)])[0]
    assert r.status == "libur_masuk" and r.work_minutes == 480
    assert run({D: "OFF"}, [])[0].status == "libur"


def test_recap_counts():
    nxt = date(2026, 11, 11)
    res = run({D: DS, nxt: DS}, [dt(0, 7, 30), dt(0, 19, 0)], d_to=nxt)
    c = recap(res)
    assert c["hari_kerja"] == 2 and c["hadir"] == 1 and c["terlambat"] == 1 and c["late_minutes"] == 30 and c["alpa"] == 1


def test_roster_pattern_cycle_and_priority():
    r = Roster.__new__(Roster)
    emp = SimpleNamespace(id=1, crew_id=7)
    r.employees = {1: emp}
    r.shifts = {DS.id: DS, NS.id: NS}
    pat = SimpleNamespace(id=1, days=[DS.id, DS.id, NS.id, None], observe_holidays=False)
    r.patterns = {1: pat}
    r.holidays = {}
    crew_a = SimpleNamespace(pattern_id=1, start_date=D, end_date=None)
    r.by_emp, r.by_crew, r.overrides = {}, {7: [crew_a]}, {}
    codes = [(r.slot(1, date(2026, 11, 10 + i)).shift or SimpleNamespace(code="OFF")).code for i in range(6)]
    assert codes == ["DS", "DS", "NS", "OFF", "DS", "DS"]
    assert r.slot(1, date(2026, 11, 9)).kind == "none"  # before start
    assert r.slot(1, D).source == "crew"
    r.overrides = {(1, D): SimpleNamespace(shift_id=None, off_code=None)}
    assert r.slot(1, D).kind == "off" and r.slot(1, D).source == "override"


def test_double_tap_seconds_apart_is_one_scan():
    # real device data: same person taps twice within seconds
    r = run({D: DS}, [dt(0, 6, 42), dt(0, 6, 42) + (dt(0, 0, 1) - dt(0, 0, 0)) / 60])[0]
    assert len(r.scans) == 1 and r.status == "tidak_lengkap" and r.time_in == dt(0, 6, 42)


def test_night_shift_one_scan_per_calendar_day():
    # NS worker: in evening D, out morning D+1 -> one scan per calendar date, one complete shift
    nxt = date(2026, 11, 11)
    res = run({D: NS, nxt: NS}, [dt(0, 18, 40), dt(1, 7, 5), dt(1, 18, 45), dt(2, 7, 10)], d_to=nxt)
    assert [r.status for r in res] == ["hadir", "hadir"]
    assert res[0].time_out == dt(1, 7, 5) and res[1].time_in == dt(1, 18, 45)


def test_sia_on_off_day_stays_libur():
    ab = SimpleNamespace(type="S", date_from=D, date_to=D, notes="")
    r = run({D: "OFF"}, [], [ab])[0]
    assert r.status == "libur" and r.absence == "S"


def test_single_in_scan_counts_when_checkout_not_required():
    s = shift("DX", (6, 0), (18, 0), require_checkout=False)
    assert run({D: s}, [dt(0, 5, 50)])[0].status == "hadir"
    r = run({D: s}, [dt(0, 6, 20)])[0]
    assert r.status == "terlambat" and r.late_minutes == 20
    assert run({D: s}, [dt(0, 17, 55)])[0].status == "tidak_lengkap"  # only an out-scan
