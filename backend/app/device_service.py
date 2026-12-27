"""Device operations run by the worker. Read-only towards the device."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from . import app_settings
from .config import settings
from .hikreadonly import HikvisionDevice, LoginRejected, device_now
from .models import AttendanceLog, Device, DeviceUser, PullRun
from .security import decrypt_secret
from .zkreadonly import USER_ADMIN_PRIVILEGE, DeviceInfo, ReadOnlyDevice

log = logging.getLogger("device")

BATCH = 2000


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def is_hikvision(device: Device) -> bool:
    return device.vendor == "hikvision"


def _open(db: Session, device: Device) -> ReadOnlyDevice | HikvisionDevice:
    if is_hikvision(device):
        return HikvisionDevice(
            device.ip,
            port=device.port,
            username=device.username,
            password=decrypt_secret(device.comm_key_enc),
            use_https=device.use_https,
            timeout=app_settings.get(db, "device_timeout_seconds"),
            tz=device.timezone or settings.app_tz,
        )
    comm_key = int(decrypt_secret(device.comm_key_enc) or "0")
    return ReadOnlyDevice(
        device.ip,
        port=device.port,
        comm_key=comm_key,
        timeout=app_settings.get(db, "device_timeout_seconds"),
        force_udp=device.force_udp,
    )


def _apply_info(device: Device, info: DeviceInfo) -> None:
    device.online = True
    device.last_check_at = device.last_ok_at = now_utc()
    device.last_error = None
    device.login_rejected = False
    for f in ("device_name", "serial_number", "firmware", "platform", "mac", "device_time",
              "user_count", "user_cap", "finger_count", "finger_cap", "record_count", "record_cap"):
        setattr(device, f, getattr(info, f))
    if info.device_time:
        local_now = datetime.now(ZoneInfo(device.timezone or settings.app_tz)).replace(tzinfo=None)
        device.time_offset_seconds = int((info.device_time - local_now).total_seconds())
    device.comm_key_is_default = None if is_hikvision(device) else decrypt_secret(device.comm_key_enc) in ("", "0")


def _mark_offline(device: Device, err: Exception) -> None:
    device.online = False
    device.last_check_at = now_utc()
    device.last_error = f"{type(err).__name__}: {err}"[:1000]
    if isinstance(err, LoginRejected):
        device.login_rejected = True
        device.last_error = str(err)[:1000]


def _sync_users(db: Session, device: Device, users: list[dict]) -> None:
    db.execute(delete(DeviceUser).where(DeviceUser.device_id == device.id))
    ts = now_utc()
    seen: set[str] = set()
    for u in users:
        if not u["pin"] or u["pin"] in seen:
            continue
        seen.add(u["pin"])
        db.add(DeviceUser(device_id=device.id, synced_at=ts, **{k: u[k] for k in
               ("uid", "pin", "name", "privilege", "card", "has_password", "group_id")}))
    device.admin_count = sum(1 for u in users if u["privilege"] == USER_ADMIN_PRIVILEGE)
    if is_hikvision(device):
        device.finger_count = sum(u["fingers"] for u in users)
        device.face_count = sum(u["faces"] for u in users)


def hik_range(db: Session, device: Device, serial_number: str, now: datetime, deep: bool) -> tuple[datetime, datetime]:
    """Hikvision sends 30 events per request, so only recent ones are read after the first pull.

    Starts from the newest log stored for this serial number, with an overlap for late events
    (the unique constraint drops duplicates). A new or replaced device gets the initial history.
    """
    last = db.scalar(select(func.max(AttendanceLog.punch_time)).where(AttendanceLog.device_sn == serial_number))
    if last is None:
        since = now - timedelta(days=app_settings.get(db, "hik_backfill_days"))
    else:
        since = min(last, now) - timedelta(days=7 if deep else 1)
    return since, now + timedelta(days=1)


def check_device(db: Session, device: Device) -> dict:
    try:
        with _open(db, device) as dev:
            info = dev.info()
            users = dev.users()
        _apply_info(device, info)
        _sync_users(db, device, users)
        db.commit()
        return {"online": True, "serial_number": info.serial_number, "record_count": info.record_count,
                "user_count": info.user_count}
    except Exception as e:  # noqa: BLE001
        db.rollback()
        _mark_offline(device, e)
        db.commit()
        raise


def pull_device(db: Session, device: Device, trigger: str, force_full: bool = False) -> PullRun:
    run = PullRun(device_id=device.id, trigger=trigger, status="running")
    db.add(run)
    db.commit()
    try:
        with _open(db, device) as dev:
            info = dev.info()
            users = dev.users()
            if not info.serial_number:
                raise RuntimeError("Serial number mesin tidak terbaca; tarik log dibatalkan")
            stale_full = (
                device.last_full_pull_at is None
                or now_utc() - device.last_full_pull_at > timedelta(minutes=app_settings.get(db, "full_resync_minutes"))
            )
            unchanged = device.last_pull_record_count is not None and device.last_pull_record_count == info.record_count
            if is_hikvision(device):
                now = info.device_time or device_now(device.timezone)
                batch = dev.attendance(*hik_range(db, device, info.serial_number, now, stale_full or force_full))
                logs, run.error = batch.logs, batch.note()
                if run.error:
                    log.warning("pull %s (%s): %s", device.name, device.ip, run.error)
            else:
                logs = None if (unchanged and not stale_full and not force_full) else dev.attendance()

        _apply_info(device, info)
        _sync_users(db, device, users)
        run.records_on_device = info.record_count
        device.last_pull_at = now_utc()

        if logs is None:
            run.status, run.fetched, run.inserted = "skipped", 0, 0
        else:
            inserted = 0
            rows = [
                {"device_id": device.id, "device_sn": info.serial_number, "pin": r["pin"],
                 "punch_time": r["punch_time"], "status": r["status"], "punch": r["punch"], "uid": r["uid"]}
                for r in logs if r["pin"]
            ]
            for i in range(0, len(rows), BATCH):
                stmt = (insert(AttendanceLog).values(rows[i:i + BATCH])
                        .on_conflict_do_nothing(constraint="uq_attlog_sn_pin_time")
                        .returning(AttendanceLog.id))
                inserted += len(db.execute(stmt).fetchall())
            run.status, run.fetched, run.inserted = "ok", len(logs), inserted
            device.last_pull_record_count = info.record_count
            if not is_hikvision(device) or stale_full or force_full:
                device.last_full_pull_at = now_utc()
        run.finished_at = now_utc()
        db.commit()
        log.info("pull %s (%s): %s fetched=%s inserted=%s", device.name, device.ip, run.status, run.fetched, run.inserted)
        return run
    except Exception as e:  # noqa: BLE001
        db.rollback()
        device = db.get(Device, device.id)
        run = db.get(PullRun, run.id)
        _mark_offline(device, e)
        run.status, run.error, run.finished_at = "failed", device.last_error, now_utc()
        db.commit()
        log.warning("pull %s (%s) gagal: %s", device.name, device.ip, e)
        return run


def security_flags(device: Device) -> list[dict]:
    """Read-only security audit derived from the latest snapshot."""
    flags = []
    hik = is_hikvision(device)
    if device.login_rejected:
        flags.append({"level": "danger", "code": "login_rejected",
                      "text": "Login ke mesin ditolak. Tarikan otomatis berhenti sampai password diperbarui atau cek koneksi berhasil."})
    if hik and not device.use_https:
        flags.append({"level": "warning", "code": "http_plain",
                      "text": "Data mesin lewat HTTP tanpa enkripsi. Aktifkan HTTPS di mesin, lalu ubah di sini."})
    if device.comm_key_is_default:
        flags.append({"level": "danger", "code": "comm_key_default",
                      "text": "Comm Key masih 0: siapa pun di jaringan bisa membaca, mengubah, atau menghapus data mesin."})
    if device.admin_count == 0 and not hik:  # Hikvision menus always need the activation password
        flags.append({"level": "danger", "code": "no_admin",
                      "text": "Tidak ada user admin di mesin: menu mesin bisa dibuka siapa pun dari layar mesin."})
    if device.time_offset_seconds is not None and abs(device.time_offset_seconds) > 120:
        flags.append({"level": "warning", "code": "clock_drift",
                      "text": f"Jam mesin selisih {device.time_offset_seconds} detik dari server."})
    if device.record_count and device.record_cap and device.record_count / device.record_cap > 0.8:
        flags.append({"level": "warning", "code": "log_capacity",
                      "text": f"Kapasitas log terpakai {device.record_count}/{device.record_cap}."})
    if device.firmware and any(y in device.firmware for y in ("2014", "2015", "2016", "2017", "2018")):
        flags.append({"level": "info", "code": "old_firmware",
                      "text": f"Firmware lama ({device.firmware}); tidak ada fitur keamanan tambahan."})
    return flags


def device_has_logs(db: Session, device_id: int) -> bool:
    return db.scalar(select(AttendanceLog.id).where(AttendanceLog.device_id == device_id).limit(1)) is not None
