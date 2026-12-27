"""Kode status kehadiran di Laporan, rincian karyawan, dan Excel. Baris yang tidak ada di `status_codes` = bawaan.

Hanya huruf dan keterangannya yang bisa diganti; perhitungan memakai kunci status, bukan kodenya.
"""
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import StatusCode

MAX_CODE = 4
MAX_LABEL = 40
SYMBOLS = set("-+/*.√✓")


@dataclass(frozen=True)
class Default:
    status: str
    code: str
    label: str
    fill: str  # warna sel Excel; mengikuti status, bukan kode


DEFAULTS: list[Default] = [
    Default("hadir", "H", "Hadir tepat waktu", "D3EEF1"),
    Default("terlambat", "T", "Terlambat", "FCE8C3"),
    Default("pulang_cepat", "P", "Pulang cepat", "FCE8C3"),
    Default("terlambat_pulang_cepat", "TP", "Terlambat & pulang cepat", "F9D7A0"),
    Default("tidak_lengkap", "TL", "Tidak lengkap (1 scan)", "FFF2CC"),
    Default("alpa", "A", "Alpa", "FFD3CD"),
    Default("S", "S", "Sakit", "DDE2F6"),
    Default("I", "I", "Izin", "DDE2F6"),
    Default("C", "C", "Cuti", "DDE2F6"),
    Default("libur", "-", "Libur / OFF", "EDF1F5"),
    Default("libur_masuk", "LM", "Masuk hari libur", "B9E3D3"),
    Default("tanpa_jadwal_masuk", "M", "Masuk tanpa jadwal", "B9E3D3"),
    Default("berlangsung", "B", "Sedang bekerja", "E6F5F7"),
]
BY_STATUS = {d.status: d for d in DEFAULTS}


def get_all(db: Session) -> dict[str, dict]:
    """{status: {"code", "label"}}, urut seperti DEFAULTS. Status tanpa kode (belum, tanpa_jadwal) tidak ada di sini."""
    out = {d.status: {"code": d.code, "label": d.label} for d in DEFAULTS}
    for row in db.scalars(select(StatusCode)):
        if row.status in out:
            out[row.status] = {"code": row.code, "label": row.label}
    return out


def clean(status: str, code: str, label: str) -> dict:
    """Nilai rapi, atau ValueError dengan pesan untuk pengguna."""
    name = BY_STATUS[status].label
    code, label = code.strip().upper(), " ".join(label.split())
    if not 1 <= len(code) <= MAX_CODE:
        raise ValueError(f"{name}: kode harus 1–{MAX_CODE} karakter")
    if not all(ch.isalnum() or ch in SYMBOLS for ch in code):
        raise ValueError(f"{name}: kode hanya boleh huruf, angka, atau {' '.join('-+/*.√✓')}")
    if not 1 <= len(label) <= MAX_LABEL:
        raise ValueError(f"{name}: keterangan harus 1–{MAX_LABEL} karakter")
    if label.startswith("=") or not label.isprintable():  # "=" di awal dibaca Excel sebagai rumus
        raise ValueError(f"{name}: keterangan tidak valid")
    return {"code": code, "label": label}


def merge(current: dict[str, dict], changes: dict[str, dict]) -> dict[str, dict]:
    """Gabungkan perubahan lalu pastikan tidak ada kode kembar."""
    errors, merged = [], dict(current)
    for status, v in changes.items():
        if status not in BY_STATUS:
            errors.append(f"{status}: status tidak dikenal")
            continue
        try:
            merged[status] = clean(status, v["code"], v["label"])
        except ValueError as e:
            errors.append(str(e))
    if not errors:
        used: dict[str, str] = {}
        for status, v in merged.items():
            if v["code"] in used:
                errors.append(f"Kode {v['code']} dipakai dua kali: {used[v['code']]} dan {v['label']}")
            used.setdefault(v["code"], v["label"])
    if errors:
        raise ValueError("; ".join(errors))
    return merged


def save(db: Session, merged: dict[str, dict], by: str) -> dict:
    """Simpan yang berbeda dari sekarang; nilai yang sama dengan bawaan tidak disimpan. Mengembalikan perubahannya."""
    before = get_all(db)
    changed = {}
    for status, v in merged.items():
        if v == before[status]:
            continue
        changed[status] = {"dari": before[status], "ke": v}
        row = db.get(StatusCode, status)
        d = BY_STATUS[status]
        if v == {"code": d.code, "label": d.label}:
            if row:
                db.delete(row)
        elif row:
            row.code, row.label, row.updated_by = v["code"], v["label"], by
        else:
            db.add(StatusCode(status=status, code=v["code"], label=v["label"], updated_by=by))
    return changed
