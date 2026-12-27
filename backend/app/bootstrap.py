import logging
from datetime import date

from sqlalchemy import func, select

from .config import settings
from .db import SessionLocal
from .models import Crew, Employee, RosterAssignment, RosterPattern, Shift, User
from .security import hash_password

log = logging.getLogger("bootstrap")


def ensure_admin() -> None:
    """Create the first superadmin (default superadmin / password, override via env) if the user table is empty. Must change password on first login."""
    with SessionLocal() as db:
        if db.scalar(select(func.count()).select_from(User)):
            return
        login = settings.initial_admin_username.strip().lower()
        if not login or len(settings.initial_admin_password) < 6:
            log.warning("Belum ada user: isi INITIAL_ADMIN_USERNAME dan INITIAL_ADMIN_PASSWORD (min. 6 karakter)")
            return
        db.add(User(email=login, full_name="Superadmin", role="superadmin", must_change_password=True,
                    password_hash=hash_password(settings.initial_admin_password)))
        db.commit()
        log.info("Superadmin awal %s dibuat", login)


def ensure_defaults() -> None:
    """New install only: crews Office and Field, plus the weekly Office schedule (Mon-Fri shift K) shown in Jadwal Shift."""
    with SessionLocal() as db:
        if any(db.scalar(select(func.count()).select_from(m)) for m in (Crew, Employee, RosterPattern)):
            return
        shift = db.scalar(select(Shift).where(Shift.code == "K"))
        if not shift:
            return
        office = Crew(code="OFFICE", name="Office")
        week = RosterPattern(name="Office mingguan", days=[shift.id] * 5 + [None] * 2)
        db.add_all([office, Crew(code="FIELD", name="Field"), week])
        db.flush()
        db.add(RosterAssignment(pattern_id=week.id, crew_id=office.id, start_date=date(2024, 1, 1)))  # a Monday = cycle day 1
        db.commit()
        log.info("Kelompok Office dan Field dibuat")
