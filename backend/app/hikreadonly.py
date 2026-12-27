"""Read-only client for Hikvision access-control / attendance terminals (ISAPI over HTTP).

SAFETY: same rule as zkreadonly.py, the application never changes anything on the device.
Every request, including the ones httpx builds itself for digest auth or redirects, goes through
``_ReadOnlyTransport``. It refuses anything not in ``ALLOWED_REQUESTS`` before a byte is sent.
ISAPI uses POST for searches, so three POST paths are allowed; all of them only return data.
PUT and DELETE (how ISAPI writes) are never allowed.

LOCKOUT: terminals lock the account after a few failed logins (default 5). ``LoginRejected`` is
raised on the first 401 so callers can stop instead of retrying.

The response shapes follow Hikvision's "Person-Based Access Control" ISAPI guide. Fields that some
firmware leaves out are optional here; a missing serial number or event list is an error.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

import httpx

from .zkreadonly import USER_ADMIN_PRIVILEGE, DeviceInfo, WriteBlocked

log = logging.getLogger("hikvision")

EVENTS = "/ISAPI/AccessControl/AcsEvent"
EVENT_TOTAL = "/ISAPI/AccessControl/AcsEventTotalNum"
USER_SEARCH = "/ISAPI/AccessControl/UserInfo/Search"
USER_COUNT = "/ISAPI/AccessControl/UserInfo/Count"
USER_CAPS = "/ISAPI/AccessControl/UserInfo/capabilities"
DEVICE_INFO = "/ISAPI/System/deviceInfo"
DEVICE_TIME = "/ISAPI/System/time"

ALLOWED_REQUESTS: frozenset[tuple[str, str]] = frozenset(
    {
        ("GET", DEVICE_INFO),
        ("GET", DEVICE_TIME),
        ("GET", USER_COUNT),
        ("GET", USER_CAPS),
        ("POST", USER_SEARCH),  # search only
        ("POST", EVENTS),  # search only
        ("POST", EVENT_TOTAL),  # count only
    }
)

PAGE_SIZE = 30  # most terminals cap a page at 30
SMALL_PAGE_SIZE = 10  # some older ones at 10
MAX_PAGES = 5000  # stops a device that answers MORE forever
WINDOW = timedelta(days=31)  # searchResultPosition is limited, so long ranges are split

MAJOR_EVENT = 5
FINGER, CARD, FACE, PASSWORD = 1, 4, 15, 3  # same "verify" codes ZK devices report

# Successful verifications. Everything else (rejected card, mismatched finger, door events) is not attendance.
PASS_CODES: dict[int, int | None] = {
    1: None,  # legal card; some firmware logs every success as 1, see _verify()
    2: CARD,  # card + password
    38: FINGER,
    40: FINGER,  # card + finger
    43: FINGER,  # card + finger + password
    46: FINGER,  # finger + password
    54: FACE,  # face + finger
    57: FACE,  # face + password
    60: FACE,  # face + card
    63: FACE,  # face + password + finger
    66: FACE,  # face + card + finger
    69: FINGER,  # employee no + finger
    72: FINGER,  # employee no + finger + password
    75: FACE,
    77: FACE,  # employee no + face
    101: PASSWORD,  # employee no + password
}
# Known rejections/timeouts: skipped silently. A code in neither table is reported to the operator.
REJECT_CODES: frozenset[int] = frozenset(
    {3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 39, 41, 42, 44, 45, 47, 48, 49, 55, 56, 58, 59, 61, 62, 64, 65,
     67, 68, 70, 71, 73, 74, 76, 78, 79, 80, 102}
)
VERIFY_MODES = {"card": CARD, "face": FACE, "fp": FINGER, "fingerprint": FINGER}
# attendanceStatus -> ZK "punch" state
PUNCH = {"checkin": 0, "checkout": 1, "breakout": 2, "breakin": 3, "overtimein": 4, "overtimeout": 5}


class HikvisionError(RuntimeError):
    """The device answered, but refused or did not understand the request."""

    def __init__(self, message: str, bad_request: bool = False):
        super().__init__(message)
        self.bad_request = bad_request


class LoginRejected(RuntimeError):
    """Wrong username/password, or the account is locked by the device."""


@dataclass
class EventBatch:
    logs: list[dict] = field(default_factory=list)
    unknown_codes: dict[int, int] = field(default_factory=dict)
    expected: int = 0
    received: int = 0

    def note(self) -> str | None:
        """Shown in the pull history, so skipped data is never silent."""
        parts = []
        if self.received < self.expected:
            parts.append(f"Mesin melaporkan {self.expected} event, terbaca {self.received}.")
        if self.unknown_codes:
            codes = ", ".join(f"{c} ({n}x)" for c, n in sorted(self.unknown_codes.items()))
            parts.append(f"Kode event tidak dikenal dilewati: {codes}.")
        return " ".join(parts) or None


class _ReadOnlyTransport(httpx.BaseTransport):
    """Last stop before the network: only whitelisted reads get through."""

    def __init__(self, inner: httpx.BaseTransport):
        self._inner = inner

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if (request.method, request.url.path) not in ALLOWED_REQUESTS:
            raise WriteBlocked(f"Permintaan {request.method} {request.url.path} diblokir: aplikasi hanya boleh membaca mesin.")
        return self._inner.handle_request(request)

    def close(self) -> None:
        self._inner.close()


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _xml_fields(text: str) -> dict[str, str]:
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise HikvisionError("Jawaban XML mesin tidak wajar")
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError as e:
        raise HikvisionError("Jawaban mesin bukan XML ISAPI. Pastikan IP dan port milik mesin Hikvision.") from e
    return {_local(el.tag): (el.text or "").strip() for el in root}


def _as_list(value) -> list:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


class HikvisionDevice:
    """Same interface as ReadOnlyDevice: ``with HikvisionDevice(...) as dev: dev.info()``."""

    def __init__(self, ip: str, port: int = 80, username: str = "admin", password: str = "", use_https: bool = False,
                 timeout: int = 15, tz: str = "Asia/Jakarta", transport: httpx.BaseTransport | None = None):
        host = f"[{ip}]" if ":" in ip else ip
        self._tz = ZoneInfo(tz)
        self._page = PAGE_SIZE
        self.__client = httpx.Client(
            base_url=f"{'https' if use_https else 'http'}://{host}:{port}",
            auth=httpx.DigestAuth(username, password),
            timeout=timeout,
            follow_redirects=False,
            trust_env=False,  # never send device credentials through a proxy
            # Terminals ship with a self-signed certificate, so TLS here encrypts but does not prove identity.
            transport=_ReadOnlyTransport(transport or httpx.HTTPTransport(verify=False)),
        )

    def __enter__(self) -> "HikvisionDevice":
        return self

    def __exit__(self, *exc) -> None:
        self.__client.close()

    # ------------------------------------------------------------ requests

    def _request(self, method: str, path: str, body: dict | None = None, as_json: bool = True) -> httpx.Response:
        r = self.__client.request(method, path, params={"format": "json"} if as_json else None, json=body)
        if r.status_code == 401:
            raise LoginRejected(self._login_error(r))
        if r.status_code >= 300:
            raise HikvisionError(self._error_text(r), bad_request=r.status_code == 400)
        return r

    @staticmethod
    def _login_error(r: httpx.Response) -> str:
        try:
            f = _xml_fields(r.text)
        except HikvisionError:
            f = {}
        if f.get("lockStatus", "").lower() in ("lock", "locked"):
            wait = f.get("unlockTime")
            return "Akun dikunci oleh mesin" + (f", terbuka lagi dalam {wait} detik" if wait else "") + "."
        left = f.get("retryLoginTime")
        return "Username atau password mesin ditolak" + (f", sisa {left} percobaan" if left else "") + "."

    @staticmethod
    def _error_text(r: httpx.Response) -> str:
        sub = ""
        try:
            data = r.json()
            sub = data.get("subStatusCode") or data.get("statusString") or ""
        except (ValueError, AttributeError):
            try:
                f = _xml_fields(r.text)
                sub = f.get("subStatusCode") or f.get("statusString") or ""
            except HikvisionError:
                pass
        return f"Mesin menolak permintaan (HTTP {r.status_code}{', ' + str(sub)[:80] if sub else ''})"

    def _json(self, method: str, path: str, body: dict | None = None) -> dict:
        r = self._request(method, path, body)
        try:
            data = r.json()
        except ValueError as e:
            raise HikvisionError("Jawaban mesin bukan JSON. Firmware mungkin belum mendukung ISAPI JSON.") from e
        if not isinstance(data, dict):
            raise HikvisionError("Bentuk jawaban mesin tidak dikenal")
        # Some firmware answers 200 and puts the refusal in the body
        if data.get("statusCode") not in (None, 1):
            sub = data.get("subStatusCode") or data.get("statusString") or data["statusCode"]
            raise HikvisionError(f"Mesin menolak permintaan ({str(sub)[:80]})", bad_request=data["statusCode"] in (5, 6))
        return data

    def _search(self, path: str, cond_key: str, cond: dict, result_key: str, list_key: str) -> tuple[list[dict], int]:
        """Read all pages of one ISAPI search. Returns (items, total the device claims)."""
        search_id = str(uuid.uuid4())
        items: list[dict] = []
        expected = 0
        for _ in range(MAX_PAGES):
            body = {cond_key: {"searchID": search_id, "searchResultPosition": len(items), "maxResults": self._page, **cond}}
            try:
                data = self._json("POST", path, body)
            except HikvisionError as e:
                if e.bad_request and not items and self._page > SMALL_PAGE_SIZE:
                    self._page = SMALL_PAGE_SIZE
                    continue
                raise
            result = data.get(result_key)
            if not isinstance(result, dict):
                raise HikvisionError(f"Jawaban mesin tanpa {result_key}")
            page = _as_list(result.get(list_key))
            items.extend(page)
            expected = max(expected, int(result.get("totalMatches") or 0))
            # An empty page also ends the loop: some firmware keeps answering MORE
            if not page or str(result.get("responseStatusStrg", "")).upper() != "MORE":
                return items, expected
        raise HikvisionError("Terlalu banyak halaman data dari mesin")

    def _optional(self, fn):
        """For details some models do not support. Login and network errors still surface."""
        try:
            return fn()
        except HikvisionError as e:
            log.info("data opsional tidak tersedia: %s", e)
            return None

    # --------------------------------------------------------------- reads

    def _wall(self, value: str) -> datetime:
        """Device wall-clock time. '...+07:00' is already local; only a UTC 'Z' needs converting."""
        t = datetime.fromisoformat(value)
        if value.strip().upper().endswith("Z"):
            t = t.astimezone(self._tz)
        return t.replace(tzinfo=None, microsecond=0)

    def _stamp(self, t: datetime) -> str:
        return t.replace(microsecond=0, tzinfo=self._tz).isoformat()

    def device_time(self) -> datetime | None:
        raw = _xml_fields(self._request("GET", DEVICE_TIME, as_json=False).text).get("localTime")
        try:
            return self._wall(raw) if raw else None
        except ValueError:
            return None

    def _event_total(self) -> int | None:
        cond = {"major": 0, "minor": 0}
        data = self._json("POST", EVENT_TOTAL, {"AcsEventTotalNumCond": cond})
        total = (data.get("AcsEventTotalNum") or {}).get("totalNum")
        return int(total) if total is not None else None

    def info(self) -> DeviceInfo:
        d = _xml_fields(self._request("GET", DEVICE_INFO, as_json=False).text)
        count = self._optional(lambda: self._json("GET", USER_COUNT).get("UserInfoCount")) or {}
        caps = self._optional(lambda: self._json("GET", USER_CAPS).get("UserInfo")) or {}
        cap = caps.get("maxRecordNum")
        firmware = " ".join(x for x in (d.get("firmwareVersion"), d.get("firmwareReleasedDate")) if x)
        return DeviceInfo(
            device_name=(d.get("deviceName") or "")[:64] or None,
            serial_number=(d.get("serialNumber") or "")[:64] or None,
            firmware=firmware[:64] or None,
            platform=(d.get("model") or "")[:64] or None,
            mac=(d.get("macAddress") or "")[:32] or None,
            device_time=self._optional(self.device_time),
            user_count=count.get("userNumber"),
            user_cap=cap if isinstance(cap, int) else None,
            finger_count=None,
            finger_cap=None,
            record_count=self._optional(self._event_total),
            record_cap=None,
        )

    def users(self) -> list[dict]:
        rows, _ = self._search(USER_SEARCH, "UserInfoSearchCond", {}, "UserInfoSearch", "UserInfo")
        return [
            {
                "uid": None,
                "pin": str(u.get("employeeNo") or "").strip()[:32],
                "name": str(u.get("name") or "").strip()[:64],
                "privilege": USER_ADMIN_PRIVILEGE if u.get("localUIRight") is True else 0,
                "card": None,  # the search only returns how many cards, not their numbers
                "has_password": bool(u.get("password")),  # never store the value itself
                "group_id": None,
                "fingers": int(u.get("numOfFP") or 0),
                "faces": int(u.get("numOfFace") or 0),
            }
            for u in rows
        ]

    @staticmethod
    def _verify(minor: int, mode: str | None) -> int | None:
        if minor == 1:
            # The mode is what the door accepts; it only names the method when it is a single one
            return VERIFY_MODES.get((mode or "").lower())
        return PASS_CODES[minor]

    def attendance(self, since: datetime, until: datetime) -> EventBatch:
        """Successful verifications with an employee number, device wall time, since <= t <= until."""
        batch = EventBatch()
        start = since
        while start <= until:
            end = min(start + WINDOW, until)
            cond = {"major": MAJOR_EVENT, "minor": 0, "startTime": self._stamp(start), "endTime": self._stamp(end)}
            rows, expected = self._search(EVENTS, "AcsEventCond", cond, "AcsEvent", "InfoList")
            batch.expected += expected
            batch.received += len(rows)
            for e in rows:
                self._collect(batch, e)
            start = end + timedelta(seconds=1)
        return batch

    def _collect(self, batch: EventBatch, e: dict) -> None:
        pin = str(e.get("employeeNoString") or e.get("employeeNo") or "").strip()
        if not pin or pin == "0" or e.get("major", MAJOR_EVENT) != MAJOR_EVENT:
            return  # door events, unknown faces/cards
        minor = int(e.get("minor") or 0)
        if minor not in PASS_CODES:
            if minor not in REJECT_CODES:
                batch.unknown_codes[minor] = batch.unknown_codes.get(minor, 0) + 1
            return
        batch.logs.append(
            {
                "uid": None,
                "pin": pin[:32],
                "punch_time": self._wall(str(e["time"])),
                "status": self._verify(minor, e.get("currentVerifyMode")),
                "punch": PUNCH.get(str(e.get("attendanceStatus") or "").lower()),
            }
        )


def device_now(tz: str) -> datetime:
    return datetime.now(timezone.utc).astimezone(ZoneInfo(tz)).replace(tzinfo=None, microsecond=0)
