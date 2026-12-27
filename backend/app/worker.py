"""Background worker: the only process that talks to devices (read-only).

- Processes jobs queued by the API (check / pull) every few seconds.
- Every POLL_INTERVAL_SECONDS pulls all active devices.
Run exactly one worker replica so a device never gets parallel connections.
"""
import logging
import signal
import time
from datetime import datetime, timezone

from sqlalchemy import select

from . import app_settings
from .config import settings
from .db import SessionLocal
from .device_service import check_device, pull_device
from . import fingerprint_service
from .fingerprint_service import sync_fingerprints
from .models import Device, DeviceJob

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # one line per ISAPI page otherwise
log = logging.getLogger("worker")

running = True


def _stop(*_):
    global running
    running = False


def now() -> datetime:
    return datetime.now(timezone.utc)


def process_jobs() -> None:
    while running:
        with SessionLocal() as db:
            job = db.scalar(select(DeviceJob).where(DeviceJob.status == "pending").order_by(DeviceJob.id)
                            .with_for_update(skip_locked=True).limit(1))
            if not job:
                return
            job.status, job.started_at = "running", now()
            db.commit()
            device = db.get(Device, job.device_id)
            try:
                if device is None:
                    raise RuntimeError("Mesin sudah dihapus")
                if job.kind == "check":
                    job.result = check_device(db, device)
                elif job.kind == "fingerprints":
                    job.result = sync_fingerprints(db, device)
                else:
                    run = pull_device(db, device, "manual", force_full=True)
                    job.result = {"status": run.status, "fetched": run.fetched, "inserted": run.inserted,
                                  "records_on_device": run.records_on_device}
                    if run.status == "failed":
                        raise RuntimeError(run.error)
                job.status = "done"
            except Exception as e:  # noqa: BLE001
                db.rollback()
                job = db.get(DeviceJob, job.id)
                job.status, job.error = "failed", f"{type(e).__name__}: {e}"[:1000]
                log.warning("job %s gagal: %s", job.id, e)
            job.finished_at = now()
            db.commit()


def scheduled_pull() -> None:
    with SessionLocal() as db:
        ids = db.scalars(select(Device.id).where(Device.is_active.is_(True)).order_by(Device.id)).all()
    for device_id in ids:
        if not running:
            return
        with SessionLocal() as db:
            device = db.get(Device, device_id)
            if device and device.is_active and not device.login_rejected:
                pull_device(db, device, "schedule")
                if fingerprint_service.due(device):
                    try:
                        sync_fingerprints(db, device)
                    except Exception as e:  # noqa: BLE001
                        log.warning("tarik data jari %s gagal: %s", device.name, e)
        process_jobs()  # keep manual requests responsive between devices


def poll_interval() -> int:
    try:
        with SessionLocal() as db:
            return app_settings.get(db, "poll_interval_seconds")
    except Exception:  # noqa: BLE001 - e.g. first start, migrations not applied yet
        return settings.poll_interval_seconds


def recover_stuck_jobs() -> None:
    with SessionLocal() as db:
        for j in db.scalars(select(DeviceJob).where(DeviceJob.status == "running")):
            j.status, j.error, j.finished_at = "failed", "Worker restart saat job berjalan", now()
        db.commit()


def main() -> None:
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    log.info("Worker mulai: polling tiap %ss (mode baca saja)", poll_interval())
    while running:  # first deploy: wait until the API has applied migrations
        try:
            recover_stuck_jobs()
            break
        except Exception as e:  # noqa: BLE001
            log.warning("Menunggu database siap: %s", type(e).__name__)
            time.sleep(5)
    next_poll = 0.0
    while running:
        try:
            process_jobs()
            if time.monotonic() >= next_poll:
                scheduled_pull()
                next_poll = time.monotonic() + poll_interval()
        except Exception:  # noqa: BLE001
            log.exception("Error di loop worker")
        time.sleep(settings.job_poll_seconds)
    log.info("Worker berhenti")


if __name__ == "__main__":
    main()
