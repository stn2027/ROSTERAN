import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from starlette.concurrency import run_in_threadpool

from .bootstrap import ensure_admin, ensure_defaults
from .config import settings
from .db import SessionLocal
from .deps import audit
from .models import User
from .security import decode_token
from .routers import (absences, api_keys, app_settings, attendance, auth, dashboard, devices, employees, external,
                      fingerprints, logs,
                      masters, reports, roster, users)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="ROSTERAN API", docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)

for r in (auth, users, masters, devices, employees, logs, dashboard, roster, absences, attendance, app_settings,
          fingerprints, reports, api_keys, external):
    app.include_router(r.router)


def _log_export(request: Request) -> None:
    payload = decode_token(request.cookies.get(settings.cookie_name) or "")
    with SessionLocal() as db:
        user = db.get(User, int(payload["sub"])) if payload else None
        audit(db, user, "export", "excel", None,
              {"file": request.url.path.removeprefix("/api/"), "filter": dict(request.query_params)}, request)
        db.commit()


@app.middleware("http")
async def log_exports(request: Request, call_next):
    """Activity log: every Excel download (data leaving the app)."""
    response = await call_next(request)
    path = request.url.path
    if (request.method == "GET" and path.endswith(".xlsx") and not path.endswith("template.xlsx")
            and response.status_code == 200):
        try:
            await run_in_threadpool(_log_export, request)
        except Exception:  # noqa: BLE001
            logging.getLogger("audit").exception("gagal mencatat export")
    return response


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    msgs = []
    for e in exc.errors():
        field = ".".join(str(p) for p in e.get("loc", [])[1:])
        msg = e.get("msg", "").removeprefix("Value error, ")
        msgs.append(f"{field}: {msg}" if field else msg)
    return JSONResponse(status_code=422, content={"detail": "; ".join(msgs)})


@app.get("/api/health")
def health():
    return {"ok": True}


@app.on_event("startup")
def startup():
    if len(settings.secret_key) < 32:
        raise RuntimeError("SECRET_KEY wajib diisi di .env, minimal 32 karakter acak")
    ensure_admin()
    ensure_defaults()


__all__ = ["app", "HTTPException"]
