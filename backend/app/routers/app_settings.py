from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import app_settings as cfg
from .. import status_codes
from ..db import get_db
from ..deps import audit, current_user, require_admin, require_superadmin
from ..models import AppSetting, User

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _out(db: Session) -> dict:
    vals = cfg.get_all(db)
    return {
        "values": vals,
        "params": [
            {"key": p.key, "group": p.group, "label": p.label, "unit": p.unit, "min": p.min, "max": p.max,
             "default": p.default, "hint": p.hint}
            for p in cfg.PARAMS
        ],
    }


@router.get("")
def read_settings(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return _out(db)


@router.put("")
def update_settings(body: dict[str, int], db: Session = Depends(get_db), admin: User = Depends(require_superadmin)):
    errors = []
    for key, val in body.items():
        p = cfg.BY_KEY.get(key)
        if not p:
            errors.append(f"{key}: parameter tidak dikenal")
        elif not p.min <= val <= p.max:
            errors.append(f"{p.label}: harus {p.min}–{p.max} {p.unit}")
    if errors:
        raise HTTPException(422, "; ".join(errors))
    before = cfg.get_all(db)
    changed = {}
    for key, val in body.items():
        if before[key] == val:
            continue
        row = db.get(AppSetting, key)
        if row:
            row.value, row.updated_by = val, admin.email
        else:
            db.add(AppSetting(key=key, value=val, updated_by=admin.email))
        changed[key] = {"dari": before[key], "ke": val}
    if changed:
        audit(db, admin, "settings.update", "settings", None, changed)
    db.commit()
    return _out(db)


class CodeIn(BaseModel):
    code: str
    label: str


def _codes_out(db: Session) -> dict:
    cur = status_codes.get_all(db)
    return {"max_code": status_codes.MAX_CODE, "max_label": status_codes.MAX_LABEL,
            "items": [{"status": d.status, **cur[d.status], "default_code": d.code, "default_label": d.label}
                      for d in status_codes.DEFAULTS]}


@router.get("/status-codes")
def read_status_codes(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return _codes_out(db)


@router.put("/status-codes")
def update_status_codes(body: dict[str, CodeIn], db: Session = Depends(get_db),
                        admin: User = Depends(require_superadmin)):
    try:
        merged = status_codes.merge(status_codes.get_all(db), {k: v.model_dump() for k, v in body.items()})
    except ValueError as e:
        raise HTTPException(422, str(e))
    changed = status_codes.save(db, merged, admin.email)
    if changed:
        audit(db, admin, "status_codes.update", "settings", None, changed)
    db.commit()
    return _codes_out(db)
