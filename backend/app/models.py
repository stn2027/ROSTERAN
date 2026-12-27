from datetime import date, datetime, time

from sqlalchemy import (
    JSON,
    LargeBinary,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Time,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class User(TimestampMixin, Base):
    __tablename__ = "app_users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)  # login id: email or username, stored lowercase
    full_name: Mapped[str] = mapped_column(String(120), default="")
    password_hash: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(20), default="viewer")  # superadmin | admin | viewer
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class _Master:
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Site(_Master, TimestampMixin, Base):
    __tablename__ = "sites"


class Department(_Master, TimestampMixin, Base):
    __tablename__ = "departments"


class Contractor(_Master, TimestampMixin, Base):
    __tablename__ = "contractors"


class Crew(_Master, TimestampMixin, Base):
    """Regu / grup kerja; roster can be assigned per crew."""

    __tablename__ = "crews"


class Device(TimestampMixin, Base):
    __tablename__ = "devices"
    __table_args__ = (UniqueConstraint("ip", "port", name="uq_devices_ip_port"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    vendor: Mapped[str] = mapped_column(String(20), default="zk", server_default="zk")  # zk | hikvision
    site_id: Mapped[int | None] = mapped_column(ForeignKey("sites.id"))
    ip: Mapped[str] = mapped_column(String(64))
    port: Mapped[int] = mapped_column(Integer, default=4370)
    comm_key_enc: Mapped[str] = mapped_column(Text)  # zk: Comm Key, hikvision: password
    username: Mapped[str] = mapped_column(String(64), default="", server_default="")  # hikvision only
    use_https: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())  # hikvision only
    # Set when the device refuses the login: scheduled pulls stop, so the account is not locked out
    login_rejected: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    force_udp: Mapped[bool] = mapped_column(Boolean, default=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Jakarta")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str] = mapped_column(Text, default="")

    # Snapshot from the latest read
    online: Mapped[bool | None] = mapped_column(Boolean)
    last_check_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_ok_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    serial_number: Mapped[str | None] = mapped_column(String(64))
    device_name: Mapped[str | None] = mapped_column(String(64))
    firmware: Mapped[str | None] = mapped_column(String(64))
    platform: Mapped[str | None] = mapped_column(String(64))
    mac: Mapped[str | None] = mapped_column(String(32))
    device_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=False))
    time_offset_seconds: Mapped[int | None] = mapped_column(Integer)
    user_count: Mapped[int | None] = mapped_column(Integer)
    user_cap: Mapped[int | None] = mapped_column(Integer)
    finger_count: Mapped[int | None] = mapped_column(Integer)
    finger_cap: Mapped[int | None] = mapped_column(Integer)
    face_count: Mapped[int | None] = mapped_column(Integer)
    record_count: Mapped[int | None] = mapped_column(Integer)
    record_cap: Mapped[int | None] = mapped_column(Integer)
    admin_count: Mapped[int | None] = mapped_column(Integer)
    comm_key_is_default: Mapped[bool | None] = mapped_column(Boolean)

    last_pull_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_pull_record_count: Mapped[int | None] = mapped_column(Integer)
    last_full_pull_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_fp_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_fp_count: Mapped[int | None] = mapped_column(Integer)
    last_fp_error: Mapped[str | None] = mapped_column(Text)

    site: Mapped[Site | None] = relationship()


class DeviceJob(Base):
    """Queue: only the worker talks to devices, the API enqueues jobs."""

    __tablename__ = "device_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # check | pull
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    requested_by: Mapped[int | None] = mapped_column(ForeignKey("app_users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict | None] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(Text)


class PullRun(Base):
    __tablename__ = "pull_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), index=True)
    trigger: Mapped[str] = mapped_column(String(20))  # schedule | manual
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="running")  # running | ok | skipped | failed
    records_on_device: Mapped[int | None] = mapped_column(Integer)
    fetched: Mapped[int | None] = mapped_column(Integer)
    inserted: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(Text)


class AttendanceLog(Base):
    __tablename__ = "attendance_logs"
    __table_args__ = (
        UniqueConstraint("device_sn", "pin", "punch_time", name="uq_attlog_sn_pin_time"),
        Index("ix_attlog_punch_time", "punch_time"),
        Index("ix_attlog_pin_time", "pin", "punch_time"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id"), index=True)
    device_sn: Mapped[str] = mapped_column(String(64))
    pin: Mapped[str] = mapped_column(String(32))
    punch_time: Mapped[datetime] = mapped_column(DateTime(timezone=False))  # device local wall time
    status: Mapped[int | None] = mapped_column(Integer)
    punch: Mapped[int | None] = mapped_column(Integer)
    uid: Mapped[int | None] = mapped_column(Integer)
    pulled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DeviceUser(Base):
    """Snapshot of users enrolled on a device (password values are never stored)."""

    __tablename__ = "device_users"
    __table_args__ = (UniqueConstraint("device_id", "pin", name="uq_device_users_device_pin"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), index=True)
    uid: Mapped[int | None] = mapped_column(Integer)
    pin: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str] = mapped_column(String(64), default="")
    privilege: Mapped[int] = mapped_column(Integer, default=0)
    card: Mapped[str | None] = mapped_column(String(32))
    has_password: Mapped[bool] = mapped_column(Boolean, default=False)
    group_id: Mapped[str | None] = mapped_column(String(16))
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Employee(TimestampMixin, Base):
    __tablename__ = "employees"

    id: Mapped[int] = mapped_column(primary_key=True)
    pin: Mapped[str] = mapped_column(String(32), unique=True)
    nik: Mapped[str | None] = mapped_column(String(32), index=True)
    name: Mapped[str] = mapped_column(String(120))
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))
    site_id: Mapped[int | None] = mapped_column(ForeignKey("sites.id"))
    contractor_id: Mapped[int | None] = mapped_column(ForeignKey("contractors.id"))
    crew_id: Mapped[int | None] = mapped_column(ForeignKey("crews.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(20), default="manual")  # device | excel | manual

    department: Mapped[Department | None] = relationship()
    site: Mapped[Site | None] = relationship()
    contractor: Mapped[Contractor | None] = relationship()
    crew: Mapped[Crew | None] = relationship()


# ---------------------------------------------------------------- roster (Fase 2)


class Shift(TimestampMixin, Base):
    """Shift definition. end_time <= start_time means the shift crosses midnight."""

    __tablename__ = "shifts"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True)
    name: Mapped[str] = mapped_column(String(60))
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    break_minutes: Mapped[int] = mapped_column(Integer, default=60)
    late_tolerance: Mapped[int] = mapped_column(Integer, default=5)  # minutes
    early_tolerance: Mapped[int] = mapped_column(Integer, default=0)  # minutes
    window_before: Mapped[int] = mapped_column(Integer, default=180)  # scans accepted from start - N min
    window_after: Mapped[int] = mapped_column(Integer, default=300)  # until end + N min
    color: Mapped[str] = mapped_column(String(9), default="#0FA3B1")
    # False: a single in-scan counts as present (sites where people only scan in)
    require_checkout: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class RosterPattern(TimestampMixin, Base):
    """Rotation cycle: list of shift ids per day, null = OFF. E.g. 5-2, 10-4, 14-7."""

    __tablename__ = "roster_patterns"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    days: Mapped[list] = mapped_column(JSON)  # [shift_id | None, ...]
    observe_holidays: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class RosterAssignment(TimestampMixin, Base):
    """Pattern applied to an employee or a crew from start_date (= cycle day 1)."""

    __tablename__ = "roster_assignments"

    id: Mapped[int] = mapped_column(primary_key=True)
    pattern_id: Mapped[int] = mapped_column(ForeignKey("roster_patterns.id"))
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    crew_id: Mapped[int | None] = mapped_column(ForeignKey("crews.id", ondelete="CASCADE"), index=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str] = mapped_column(Text, default="")

    pattern: Mapped[RosterPattern] = relationship()


class RosterOverride(TimestampMixin, Base):
    """Per-day change for one employee. shift_id null = OFF."""

    __tablename__ = "roster_overrides"
    __table_args__ = (UniqueConstraint("employee_id", "date", name="uq_override_emp_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"))
    date: Mapped[date] = mapped_column(Date, index=True)
    shift_id: Mapped[int | None] = mapped_column(ForeignKey("shifts.id"))
    notes: Mapped[str] = mapped_column(Text, default="")
    off_code: Mapped[str | None] = mapped_column(String(4))  # R = roster bila shift_id kosong


class ActualOverride(TimestampMixin, Base):
    """Koreksi admin atas jadwal AKTUAL satu karyawan di satu tanggal (rencana tetap di roster_overrides/pola).
    shift_id terisi = aktual masuk shift itu; kosong = tidak masuk (off_code: None OFF, C cuti roster, CT cuti tahunan)."""

    __tablename__ = "actual_overrides"
    __table_args__ = (UniqueConstraint("employee_id", "date", name="uq_actual_emp_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"))
    date: Mapped[date] = mapped_column(Date, index=True)
    shift_id: Mapped[int | None] = mapped_column(ForeignKey("shifts.id"))
    off_code: Mapped[str | None] = mapped_column(String(4))
    notes: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("app_users.id"))


class Holiday(TimestampMixin, Base):
    __tablename__ = "holidays"

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[date] = mapped_column(Date, unique=True)
    name: Mapped[str] = mapped_column(String(120))
    # LN libur nasional, CB cuti bersama (keduanya hari libur), PK peringatan (mis. Hari K3 Nasional, tetap kerja)
    kind: Mapped[str] = mapped_column(String(2), default="LN", server_default="LN")


ABSENCE_TYPES = {"S": "Sakit", "I": "Izin", "C": "Cuti"}


class Absence(TimestampMixin, Base):
    """SIA: Sakit / Izin (/ Cuti). Alpa is computed by the attendance engine."""

    __tablename__ = "absences"

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(2))  # S | I | C
    date_from: Mapped[date] = mapped_column(Date, index=True)
    date_to: Mapped[date] = mapped_column(Date, index=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("app_users.id"))

    employee: Mapped[Employee] = relationship()


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    user_id: Mapped[int | None] = mapped_column(Integer)
    username: Mapped[str | None] = mapped_column(String(254))  # email of the actor
    ip: Mapped[str | None] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(50))
    entity: Mapped[str | None] = mapped_column(String(50))
    entity_id: Mapped[str | None] = mapped_column(String(50))
    detail: Mapped[dict | None] = mapped_column(JSON)


class AppSetting(Base):
    """Global parameters editable from the UI (Pengaturan). Missing key = default from env."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    updated_by: Mapped[str | None] = mapped_column(String(50))


class StatusCode(Base):
    """Kode status kehadiran yang diubah dari Pengaturan. Tidak ada baris = bawaan di status_codes.py."""

    __tablename__ = "status_codes"

    status: Mapped[str] = mapped_column(String(30), primary_key=True)
    code: Mapped[str] = mapped_column(String(4))
    label: Mapped[str] = mapped_column(String(40))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    updated_by: Mapped[str | None] = mapped_column(String(50))


class Fingerprint(Base):
    """Server backup of fingerprint templates (biometric data).

    The template is stored only encrypted with BIOMETRIC_KEY. No API returns it.
    A template that disappears from the device is kept here: this is the backup.
    """

    __tablename__ = "fingerprints"
    __table_args__ = (UniqueConstraint("pin", "finger_index", name="uq_fingerprint_pin_finger"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    pin: Mapped[str] = mapped_column(String(32), index=True)
    finger_index: Mapped[int] = mapped_column(Integer)  # 0-9 as on the device
    template_enc: Mapped[bytes] = mapped_column(LargeBinary)
    template_sha256: Mapped[str] = mapped_column(String(64))
    size: Mapped[int] = mapped_column(Integer)
    valid: Mapped[int] = mapped_column(Integer, default=1)
    source_device_id: Mapped[int | None] = mapped_column(ForeignKey("devices.id", ondelete="SET NULL"))
    source_device_sn: Mapped[str | None] = mapped_column(String(64))
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ApiKey(TimestampMixin, Base):
    """Kunci akses untuk aplikasi lain (API /api/v1, baca saja). Hanya hash yang disimpan."""

    __tablename__ = "api_keys"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    prefix: Mapped[str] = mapped_column(String(16))  # awal kunci, untuk dikenali di daftar
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)  # sha256 hex
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("app_users.id"))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_ip: Mapped[str | None] = mapped_column(String(64))
    use_count: Mapped[int] = mapped_column(BigInteger, default=0)
