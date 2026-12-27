"""Read-only client for ZK-protocol attendance devices (port 4370).

SAFETY: Phase 1 must never change anything on the device. Every packet pyzk
builds goes through ``ZK.__create_header(command, ...)``; we replace it with a
guard that refuses any command code not in ``ALLOWED_COMMANDS``. A blocked
command raises ``WriteBlocked`` before any bytes are sent.

The whitelist was taken from a trace of the read calls below against the real
device (X302-S, firmware Ver 6.60):
  1000 CONNECT, 1001 EXIT, 1102 AUTH, 1100 GET_VERSION, 11 OPTIONS_RRQ,
  50 GET_FREE_SIZES, 69 GET_PINWIDTH, 201 GET_TIME, 9 USERTEMP_RRQ (via buffer),
  13 ATTLOG_RRQ (via buffer), 1503 PREPARE_BUFFER, 1504 READ_BUFFER,
  1502 FREE_DATA (releases the transfer buffer only, not stored data).
1503 PREPARE_BUFFER is further checked: its inner command must be a bulk read
(7 DB_RRQ for fingerprint templates, 9 USERTEMP_RRQ, 13 ATTLOG_RRQ).
This class also exposes only read methods; the underlying ZK object is private.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from datetime import datetime

from zk import ZK

ALLOWED_COMMANDS: frozenset[int] = frozenset(
    {
        1000,  # CMD_CONNECT
        1001,  # CMD_EXIT
        1102,  # CMD_AUTH (comm key)
        1100,  # CMD_GET_VERSION
        11,  # CMD_OPTIONS_RRQ (read option)
        50,  # CMD_GET_FREE_SIZES
        69,  # CMD_GET_PINWIDTH
        201,  # CMD_GET_TIME
        9,  # CMD_USERTEMP_RRQ (read users)
        13,  # CMD_ATTLOG_RRQ (read attendance)
        1503,  # _CMD_PREPARE_BUFFER
        1504,  # _CMD_READ_BUFFER
        1502,  # CMD_FREE_DATA (free transfer buffer)
    }
)

# Inner commands allowed inside 1503 PREPARE_BUFFER (bulk reads only)
ALLOWED_BUFFER_READS: frozenset[int] = frozenset(
    {
        7,  # CMD_DB_RRQ (read data table; used for fingerprint templates)
        9,  # CMD_USERTEMP_RRQ (read users)
        13,  # CMD_ATTLOG_RRQ (read attendance)
    }
)

USER_ADMIN_PRIVILEGE = 14


class WriteBlocked(RuntimeError):
    """Raised when code tries to send a non-read command to a device."""


@dataclass
class DeviceInfo:
    device_name: str | None
    serial_number: str | None
    firmware: str | None
    platform: str | None
    mac: str | None
    device_time: datetime | None
    user_count: int | None
    user_cap: int | None
    finger_count: int | None
    finger_cap: int | None
    record_count: int | None
    record_cap: int | None


def _guard(zk: ZK) -> None:
    original = zk._ZK__create_header  # name-mangled private method

    def guarded_create_header(command, command_string, session_id, reply_id):
        if command not in ALLOWED_COMMANDS:
            raise WriteBlocked(f"Perintah ZK {command} diblokir: aplikasi hanya boleh membaca mesin.")
        if command == 1503:
            inner = struct.unpack("<bhii", bytes(command_string[:11]))[1] if len(command_string) >= 11 else None
            if inner not in ALLOWED_BUFFER_READS:
                raise WriteBlocked(f"Perintah buffer ZK {inner} diblokir: aplikasi hanya boleh membaca mesin.")
        return original(command, command_string, session_id, reply_id)

    zk._ZK__create_header = guarded_create_header


class ReadOnlyDevice:
    """Context manager: ``with ReadOnlyDevice(ip, ...) as dev: dev.info()``."""

    def __init__(self, ip: str, port: int = 4370, comm_key: int = 0, timeout: int = 15, force_udp: bool = False):
        self.__zk = ZK(ip, port=port, timeout=timeout, password=comm_key, force_udp=force_udp, ommit_ping=True)
        _guard(self.__zk)
        self.__conn = None

    def __enter__(self) -> "ReadOnlyDevice":
        self.__conn = self.__zk.connect()
        return self

    def __exit__(self, *exc) -> None:
        if self.__conn is not None:
            try:
                self.__conn.disconnect()
            except Exception:
                pass
            self.__conn = None

    def _c(self):
        if self.__conn is None:
            raise RuntimeError("Belum terhubung ke mesin")
        return self.__conn

    def info(self) -> DeviceInfo:
        c = self._c()

        def safe(fn):
            try:
                v = fn()
                return v.strip() if isinstance(v, str) else v
            except Exception:
                return None

        c.read_sizes()
        return DeviceInfo(
            device_name=safe(c.get_device_name),
            serial_number=safe(c.get_serialnumber),
            firmware=safe(c.get_firmware_version),
            platform=safe(c.get_platform),
            mac=safe(c.get_mac),
            device_time=safe(c.get_time),
            user_count=c.users,
            user_cap=c.users_cap,
            finger_count=c.fingers,
            finger_cap=c.fingers_cap,
            record_count=c.records,
            record_cap=c.rec_cap,
        )

    def users(self) -> list[dict]:
        out = []
        for u in self._c().get_users():
            out.append(
                {
                    "uid": u.uid,
                    "pin": str(u.user_id).strip(),
                    "name": (u.name or "").strip(),
                    "privilege": u.privilege,
                    "card": u.card or None,
                    "has_password": bool(u.password),  # never store the value itself
                    "group_id": str(u.group_id) if u.group_id not in (None, "") else None,
                }
            )
        return out

    def attendance(self) -> list[dict]:
        return [
            {
                "uid": a.uid,
                "pin": str(a.user_id).strip(),
                "punch_time": a.timestamp,
                "status": a.status,
                "punch": a.punch,
            }
            for a in self._c().get_attendance()
        ]

    def templates(self) -> list[dict]:
        """Fingerprint templates (biometric). Caller must encrypt before storing."""
        return [
            {"uid": f.uid, "fid": f.fid, "valid": f.valid, "template": bytes(f.template)}
            for f in self._c().get_templates()
        ]
