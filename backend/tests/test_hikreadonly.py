"""Hikvision client: nothing but reads may reach a device, and what it reads must be attendance."""
from datetime import datetime, timedelta

import httpx
import pytest
from pydantic import ValidationError

from app.hikreadonly import (ALLOWED_REQUESTS, CARD, FACE, FINGER, PASS_CODES, REJECT_CODES, EventBatch,
                             HikvisionDevice, HikvisionError, LoginRejected)
from app.routers.devices import DeviceIn
from app.zkreadonly import WriteBlocked

from hik_simulator import WIB, Simulator

NOW = datetime(2026, 12, 25, 20, 0, tzinfo=WIB)
WALL = NOW.replace(tzinfo=None)


@pytest.fixture
def sim():
    with Simulator(now=NOW) as s:
        yield s


def connect(s: Simulator, password: str | None = None) -> HikvisionDevice:
    return HikvisionDevice("127.0.0.1", port=s.port, username=s.username, password=password or s.password, timeout=5)


def fake(answers) -> HikvisionDevice:
    return HikvisionDevice("192.0.2.1", username="u", password="p", transport=httpx.MockTransport(answers))


# ------------------------------------------------------------ read-only guard

def test_whitelist_has_no_write_method():
    assert {m for m, _ in ALLOWED_REQUESTS} == {"GET", "POST"}
    posts = {p for m, p in ALLOWED_REQUESTS if m == "POST"}
    assert posts == {"/ISAPI/AccessControl/UserInfo/Search", "/ISAPI/AccessControl/AcsEvent",
                     "/ISAPI/AccessControl/AcsEventTotalNum"}


@pytest.mark.parametrize("method,path", [
    ("PUT", "/ISAPI/System/time"),
    ("PUT", "/ISAPI/System/reboot"),
    ("PUT", "/ISAPI/System/factoryReset"),
    ("PUT", "/ISAPI/AccessControl/UserInfo/Delete"),
    ("PUT", "/ISAPI/AccessControl/UserInfo/SetUp"),
    ("PUT", "/ISAPI/AccessControl/RemoteControl/door/1"),
    ("POST", "/ISAPI/AccessControl/UserInfo/Record"),
    ("POST", "/ISAPI/AccessControl/FingerPrintDownload"),
    ("DELETE", "/ISAPI/AccessControl/AcsEvent"),
    ("PUT", "/ISAPI/AccessControl/AcsEvent"),
    ("POST", "/ISAPI/AccessControl/AcsEvent/../UserInfo/Record"),
])
def test_writes_blocked_before_network(method, path):
    sent = []
    dev = fake(lambda r: sent.append(r) or httpx.Response(200))
    with pytest.raises(WriteBlocked):
        dev._request(method, path, {})
    assert sent == []


def test_public_api_is_read_only():
    assert {n for n in dir(HikvisionDevice) if not n.startswith("_")} == {"info", "users", "attendance", "device_time"}


def test_full_read_sends_no_write(sim):
    with connect(sim) as dev:
        dev.info(), dev.users(), dev.attendance(WALL - timedelta(days=3), WALL)
    assert sim.writes == []
    assert set(sim.requests) <= ALLOWED_REQUESTS


# --------------------------------------------------------------------- login

def test_wrong_password_uses_one_attempt(sim):
    with connect(sim, "salah") as dev, pytest.raises(LoginRejected, match="sisa 4"):
        dev.info()
    assert sim.failed_logins == 1


def test_locked_account_is_reported(sim):
    sim.failed_logins = 5
    with connect(sim) as dev, pytest.raises(LoginRejected, match="dikunci"):
        dev.info()


# --------------------------------------------------------------------- reads

def test_info(sim):
    with connect(sim) as dev:
        i = dev.info()
    assert (i.serial_number, i.platform, i.user_count) == ("DS-K1T-UJI00000001", "DS-K1T-UJI", 12)
    assert i.record_count == len(sim.events)
    assert i.user_cap is None  # capability not supported by this device, must not fail the check
    assert abs(i.device_time - datetime.now(WIB).replace(tzinfo=None)) < timedelta(seconds=5)


def test_users(sim):
    with connect(sim) as dev:
        users = dev.users()
    assert [u["pin"] for u in users] == [str(1001 + i) for i in range(12)]
    assert [u["privilege"] for u in users[:2]] == [14, 0]


@pytest.mark.parametrize("opts", [{}, {"max_page": 7}, {"reject_large_page": True}])
def test_attendance_complete_across_pages_and_windows(opts):
    with Simulator(now=NOW, **opts) as s, connect(s) as dev:
        batch = dev.attendance(WALL - timedelta(days=60), WALL + timedelta(days=1))
        want = [e for e in s.events if e["employeeNoString"]]
    assert len(batch.logs) == len(want) == 41 * 12 * 2
    assert len({(r["pin"], r["punch_time"]) for r in batch.logs}) == len(want)
    assert batch.note() is None
    first = batch.logs[0]
    assert first["punch_time"] == datetime(2026, 11, 15, 7, 40)
    assert (first["status"], first["punch"]) == (FACE, 0)


def test_rejected_and_unknown_events_are_not_attendance(sim):
    sim.events.clear()
    t = NOW - timedelta(hours=1)
    sim.add(t, 39, "1001")  # card known, finger wrong
    sim.add(t, 9, "1001")
    sim.add(t, 199, "1001")
    sim.add(t, 75, "1002")
    with connect(sim) as dev:
        batch = dev.attendance(WALL - timedelta(days=1), WALL)
    assert [r["pin"] for r in batch.logs] == ["1002"]
    assert batch.unknown_codes == {199: 1}
    assert "199 (1x)" in batch.note()


def test_generic_pass_uses_single_verify_mode(sim):
    sim.events.clear()
    for i, mode in enumerate(["card", "face", "fp", "cardOrFace"]):
        sim.add(NOW - timedelta(minutes=9 - i), 1, "1001", currentVerifyMode=mode)
    with connect(sim) as dev:
        logs = dev.attendance(WALL - timedelta(days=1), WALL).logs
    assert [r["status"] for r in logs] == [CARD, FACE, FINGER, None]
    assert [r["punch"] for r in logs] == [None] * 4


def test_code_tables_do_not_overlap():
    assert not set(PASS_CODES) & REJECT_CODES


def test_utc_time_becomes_device_time():
    dev = fake(lambda r: httpx.Response(200))
    assert dev._wall("2026-12-25T00:30:00Z") == datetime(2026, 12, 25, 7, 30)
    assert dev._wall("2026-12-25T07:30:00+07:00") == datetime(2026, 12, 25, 7, 30)


def test_device_that_always_says_more_stops_on_empty_page():
    calls = []

    def answer(r):
        calls.append(r)
        return httpx.Response(200, json={"AcsEvent": {"responseStatusStrg": "MORE", "totalMatches": 9}})

    batch = fake(answer).attendance(WALL - timedelta(days=1), WALL)
    assert len(calls) == 1
    assert "melaporkan 9" in batch.note()


def test_refusal_inside_http_200_is_an_error():
    dev = fake(lambda r: httpx.Response(200, json={"statusCode": 4, "subStatusCode": "notSupport"}))
    with pytest.raises(HikvisionError, match="notSupport"):
        dev.attendance(WALL - timedelta(days=1), WALL)


def test_other_web_server_is_explained():
    dev = fake(lambda r: httpx.Response(200, text="<html><br>router</html>"))
    with pytest.raises(HikvisionError, match="ISAPI"):
        dev.info()


def test_empty_batch_has_no_note():
    assert EventBatch().note() is None


# ---------------------------------------------------------------------- form

def test_device_form_per_vendor():
    hik = DeviceIn(name="a", vendor="hikvision", ip="192.0.2.1", port=80, username="admin", comm_key="Ab#1 2", force_udp=True)
    assert (hik.comm_key, hik.force_udp) == ("Ab#1 2", False)
    zk = DeviceIn(name="a", ip="192.0.2.1", comm_key="007", username="x", use_https=True)
    assert (zk.comm_key, zk.username, zk.use_https) == ("7", "", False)
    assert DeviceIn(name="a", ip="192.0.2.1", comm_key=" ").comm_key is None
    with pytest.raises(ValidationError):
        DeviceIn(name="a", ip="192.0.2.1", comm_key="abc")
    with pytest.raises(ValidationError):
        DeviceIn(name="a", vendor="hikvision", ip="192.0.2.1", username='a"b')
