import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import func, select, text

from app.api.deps import CurrentUser, Db, audit, platform_admin
from app.core.limits import client as redis_client
from app.models import Assessment, AssessmentStatus as A, AuditLog, Domain, DomainStatus, Membership, Organisation, User

router = APIRouter(prefix="/admin", tags=["Platform administration"], dependencies=[Depends(platform_admin)])


class OrgPatch(BaseModel):
    plan: Literal["free", "starter", "business", "professional"] | None = None
    is_active: bool | None = None


def count(db, model, *where) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*where))


@router.get("/overview")
def overview(db: Db):
    queue, redis_ok = None, True
    try:
        queue = redis_client.llen("scans")
    except Exception:  # noqa: BLE001 - health page must still load
        redis_ok = False
    return {"users": count(db, User), "organisations": count(db, Organisation),
            "verified_domains": count(db, Domain, Domain.status == DomainStatus.VERIFIED, Domain.deleted_at.is_(None)),
            "assessments": {s.value: count(db, Assessment, Assessment.status == s) for s in A},
            "health": {"database": db.scalar(text("select 1")) == 1, "queue": redis_ok, "jobs_waiting": queue}}


@router.get("/organisations")
def organisations(db: Db):
    members = select(func.count()).where(Membership.organisation_id == Organisation.id).scalar_subquery()
    return [{"id": o.id, "name": o.name, "plan": o.plan, "is_active": o.is_active, "members": n,
             "created_at": o.created_at} for o, n in db.execute(
        select(Organisation, members).order_by(Organisation.created_at.desc()).limit(200))]


@router.patch("/organisations/{org_id}")
def edit(org_id: uuid.UUID, body: OrgPatch, request: Request, user: CurrentUser, db: Db):
    o = db.get(Organisation, org_id)
    if not o:
        raise HTTPException(404, "Not found")
    changes = body.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(o, k, v)
    audit(db, "admin.organisation_updated", request, user.id, o.id, o.name, **changes)
    db.commit()
    return {"ok": True}


@router.get("/assessments")
def assessments(db: Db):
    """Operational details only. Customer findings are not shown to platform staff."""
    return [{"id": a.id, "domain": a.domain.name, "organisation": n, "status": a.status, "error": a.error,
             "created_at": a.created_at, "completed_at": a.completed_at} for a, n in db.execute(
        select(Assessment, Organisation.name).join(Organisation, Organisation.id == Assessment.organisation_id)
        .order_by(Assessment.created_at.desc()).limit(100))]


@router.get("/audit-log")
def log(db: Db):
    return [{"id": a.id, "action": a.action, "target": a.target, "user": e, "organisation": o, "ip": a.ip,
             "created_at": a.created_at} for a, e, o in db.execute(
        select(AuditLog, User.email, Organisation.name).outerjoin(User, User.id == AuditLog.user_id)
        .outerjoin(Organisation, Organisation.id == AuditLog.organisation_id)
        .order_by(AuditLog.created_at.desc()).limit(200))]
