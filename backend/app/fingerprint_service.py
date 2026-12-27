"""Server backup of fingerprint templates. Reads the device only; never writes to it.

Disabled unless FINGERPRINT_SYNC_ENABLED=true and BIOMETRIC_KEY is set (production server only).
"""
from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .deps import audit
from .device_service import _open, is_hikvision
from .models import Device, Fingerprint
from .security import encrypt_biometric

log = logging.getLogger("fingerprint")


class FingerprintSyncDisabled(RuntimeError):
    pass


HIK_UNSUPPORTED = "Cadangan data jari hanya untuk mesin ZKTeco/Solution."


def disabled_reason() -> str | None:
    if not settings.fingerprint_sync_enabled:
        return "Tarik data jari nonaktif di server ini (FINGERPRINT_SYNC_ENABLED=false)."
    if not settings.biometric_key:
        return "BIOMETRIC_KEY belum diset."
    return None


def store_templates(db: Session, device: Device, users: list[dict], templates: list[dict],
                    now: datetime | None = None) -> dict:
    """Upsert templates by (pin, finger). Templates missing from the device are kept (backup)."""
    now = now or datetime.now(timezone.utc)
    pin_by_uid = {u["uid"]: u["pin"] for u in users}
    existing = {(f.pin, f.finger_index): f for f in db.scalars(
        select(Fingerprint).where(Fingerprint.pin.in_(list(set(pin_by_uid.values())) or [""])))}
    stats = {"di_mesin": len(templates), "baru": 0, "berubah": 0, "sama": 0, "tanpa_user": 0}
    for t in templates:
        pin = pin_by_uid.get(t["uid"])
        if not pin:
            stats["tanpa_user"] += 1
            continue
        raw: bytes = t["template"]
        digest = hashlib.sha256(raw).hexdigest()
        row = existing.get((pin, t["fid"]))
        if row is None:
            row = Fingerprint(pin=pin, finger_index=t["fid"], captured_at=now)
            db.add(row)
            existing[(pin, t["fid"])] = row
            stats["baru"] += 1
        elif row.template_sha256 != digest:
            stats["berubah"] += 1
        else:
            stats["sama"] += 1
            row.last_seen_at = now
            continue
        row.template_enc = encrypt_biometric(raw)
        row.template_sha256 = digest
        row.size = len(raw)
        row.valid = t.get("valid", 1)
        row.source_device_id, row.source_device_sn = device.id, device.serial_number
        row.updated_at = row.last_seen_at = now
    return stats


def sync_fingerprints(db: Session, device: Device) -> dict:
    reason = disabled_reason()
    if reason:
        raise FingerprintSyncDisabled(reason)
    if is_hikvision(device):
        raise FingerprintSyncDisabled(HIK_UNSUPPORTED)
    try:
        with _open(db, device) as dev:
            users = dev.users()
            templates = dev.templates()
        stats = store_templates(db, device, users, templates)
        device.last_fp_sync_at = datetime.now(timezone.utc)
        device.last_fp_count = len(templates)
        device.last_fp_error = None
        audit(db, None, "fingerprint.sync", "device", device.id, stats)
        db.commit()
        log.info("data jari %s: %s", device.name, stats)
        return stats
    except Exception as e:  # noqa: BLE001
        db.rollback()
        device = db.get(Device, device.id)
        device.last_fp_error = f"{type(e).__name__}: {e}"[:500]
        db.commit()
        raise


def due(device: Device) -> bool:
    if disabled_reason() or is_hikvision(device):
        return False
    last = device.last_fp_sync_at
    return last is None or datetime.now(timezone.utc) - last > timedelta(hours=settings.fingerprint_sync_hours)
