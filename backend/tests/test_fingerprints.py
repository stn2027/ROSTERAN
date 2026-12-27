"""Fingerprint backup storage: encrypted, upsert by (pin, finger), kept when gone from device."""
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app import fingerprint_service as fs
from app import security
from app.models import Fingerprint


@pytest.fixture()
def db(monkeypatch):
    monkeypatch.setattr(security.settings, "biometric_key", Fernet.generate_key().decode())
    eng = create_engine("sqlite://")
    Fingerprint.__table__.create(eng)  # only the table under test; sqlite does not enforce the FK
    with Session(eng) as s:
        yield s


DEV = SimpleNamespace(id=1, serial_number="SN1")
USERS = [{"uid": 1, "pin": "4001"}, {"uid": 2, "pin": "4002"}]


def tmpl(uid, fid, data):
    return {"uid": uid, "fid": fid, "valid": 1, "template": data}


def test_store_encrypts_and_upserts(db):
    st = fs.store_templates(db, DEV, USERS, [tmpl(1, 0, b"TPL-ALPHA"), tmpl(1, 1, b"TPL-BRAVO"), tmpl(9, 0, b"X")])
    db.commit()
    assert st == {"di_mesin": 3, "baru": 2, "berubah": 0, "sama": 0, "tanpa_user": 1}
    rows = db.scalars(select(Fingerprint).order_by(Fingerprint.finger_index)).all()
    assert [(r.pin, r.finger_index) for r in rows] == [("4001", 0), ("4001", 1)]
    assert b"TPL-ALPHA" not in rows[0].template_enc  # never stored in plain text
    assert security.decrypt_biometric(rows[0].template_enc) == b"TPL-ALPHA"

    st = fs.store_templates(db, DEV, USERS, [tmpl(1, 0, b"TPL-ALPHA"), tmpl(1, 1, b"TPL-CHARLIE")])
    db.commit()
    assert (st["sama"], st["berubah"], st["baru"]) == (1, 1, 0)
    assert security.decrypt_biometric(db.scalar(select(Fingerprint).where(Fingerprint.finger_index == 1)).template_enc) == b"TPL-CHARLIE"


def test_missing_on_device_is_kept(db):
    fs.store_templates(db, DEV, USERS, [tmpl(2, 3, b"ZZZZ")])
    db.commit()
    fs.store_templates(db, DEV, USERS, [])  # device wiped / replaced
    db.commit()
    assert db.scalar(select(Fingerprint).where(Fingerprint.pin == "4002")) is not None


def test_disabled_by_default(monkeypatch):
    monkeypatch.setattr(fs.settings, "fingerprint_sync_enabled", False)
    assert fs.disabled_reason()
    assert fs.due(SimpleNamespace(vendor="zk", last_fp_sync_at=None)) is False
    with pytest.raises(fs.FingerprintSyncDisabled):
        fs.sync_fingerprints(None, SimpleNamespace(id=1))


def test_due_after_interval(monkeypatch):
    monkeypatch.setattr(fs.settings, "fingerprint_sync_enabled", True)
    monkeypatch.setattr(fs.settings, "biometric_key", "x")
    assert fs.due(SimpleNamespace(vendor="zk", last_fp_sync_at=None))
    assert not fs.due(SimpleNamespace(vendor="zk", last_fp_sync_at=datetime.now(timezone.utc)))
    assert not fs.due(SimpleNamespace(vendor="hikvision", last_fp_sync_at=None))
