"""Global parameters stored in `app_settings`; a missing row falls back to the env/default value."""
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import AppSetting


@dataclass(frozen=True)
class Param:
    key: str
    group: str
    label: str
    unit: str
    min: int
    max: int
    default: int
    hint: str = ""


PARAMS: list[Param] = [
    Param("scan_dedup_minutes", "Kehadiran", "Jarak tap dobel", "menit", 0, 60, settings.scan_dedup_minutes,
          "Scan orang yang sama dalam jarak ini dihitung satu scan. 0 = semua scan dihitung."),
    Param("default_late_tolerance", "Default shift baru", "Toleransi telat", "menit", 0, 600, 5,
          "Nilai awal saat menambah shift. Shift yang sudah ada diatur di Jadwal Shift → Shift."),
    Param("default_early_tolerance", "Default shift baru", "Toleransi pulang cepat", "menit", 0, 600, 0),
    Param("default_break_minutes", "Default shift baru", "Istirahat", "menit", 0, 600, 60),
    Param("default_window_before", "Default shift baru", "Scan diterima sebelum masuk", "menit", 0, 720, 180),
    Param("default_window_after", "Default shift baru", "Scan diterima setelah pulang", "menit", 0, 720, 300),
    Param("poll_interval_seconds", "Tarik data mesin", "Tarik log otomatis tiap", "detik", 60, 3600,
          settings.poll_interval_seconds, "Hanya membaca mesin. Berlaku setelah tarikan berikutnya."),
    Param("full_resync_minutes", "Tarik data mesin", "Unduh ulang semua log tiap", "menit", 10, 1440,
          settings.full_resync_minutes, "Di antara itu, unduhan dilewati bila jumlah log di mesin tidak berubah."),
    Param("hik_backfill_days", "Tarik data mesin", "Riwayat awal mesin Hikvision", "hari", 1, 730, 90,
          "Dibaca sekali saat mesin baru tersambung. Setelah itu hanya log terbaru."),
    Param("device_timeout_seconds", "Tarik data mesin", "Batas waktu koneksi mesin", "detik", 5, 60,
          settings.device_timeout_seconds),
]
BY_KEY = {p.key: p for p in PARAMS}


def get_all(db: Session) -> dict[str, int]:
    vals = {p.key: p.default for p in PARAMS}
    for row in db.scalars(select(AppSetting)):
        if row.key in vals:
            vals[row.key] = row.value
    return vals


def get(db: Session, key: str) -> int:
    row = db.get(AppSetting, key)
    return row.value if row else BY_KEY[key].default
