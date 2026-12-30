import uuid
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import Db, Tenant, audit, owned, tenant
from app.core.plans import limits
from app.models import Assessment, Change, Domain, DomainStatus, Membership, Monitor, RiskScore, now
from app.services import monitoring

router = APIRouter(prefix="/monitoring", tags=["Monitoring"])
Frequency = Literal["daily", "weekly", "monthly"]
RUNS = 30


class MonitorIn(BaseModel):
    domain_id: uuid.UUID
    frequency: Frequency


class MonitorPatch(BaseModel):
    frequency: Frequency | None = None
    is_active: bool | None = None


def allowed(t: Tenant, frequency: str) -> None:
    if frequency not in limits(t.org.plan)["monitoring"]:
        raise HTTPException(403, f"Your plan does not include {frequency} checks")


def view(db, d: Domain, m: Monitor | None) -> dict:
    worse = select(func.count()).select_from(Change).where(
        Change.assessment_id == Assessment.id, Change.tone == "worse").correlate(Assessment).scalar_subquery()
    rows = db.execute(select(Assessment, RiskScore.overall, worse).outerjoin(
        RiskScore, RiskScore.assessment_id == Assessment.id).where(Assessment.domain_id == d.id)
        .order_by(Assessment.created_at.desc()).limit(RUNS)).all()
    return {"id": m and m.id, "domain_id": d.id, "domain": d.name, "verified": d.status == DomainStatus.VERIFIED,
            "frequency": m and m.frequency, "is_active": bool(m and m.is_active),
            "next_run_at": m.next_run_at if m and m.is_active else None, "note": m and m.note,
            "runs": [{"id": a.id, "created_at": a.created_at, "status": a.status, "scheduled": a.scheduled,
                      "overall": overall, "worse": n} for a, overall, n in reversed(rows)]}


@router.get("/configurations")
def list_(db: Db, t: Tenant = tenant("read")):
    rows = db.execute(select(Domain, Monitor).outerjoin(Monitor, Monitor.domain_id == Domain.id).where(
        Domain.organisation_id == t.org.id, Domain.deleted_at.is_(None)).order_by(Domain.created_at))
    return [view(db, d, m) for d, m in rows]


@router.post("/configurations", status_code=201)
def create(body: MonitorIn, request: Request, db: Db, t: Tenant = tenant("assess")):
    d = owned(db, Domain, body.domain_id, t)
    allowed(t, body.frequency)
    if d.status != DomainStatus.VERIFIED:
        raise HTTPException(409, "Verify that you own this domain first")
    m = Monitor(organisation_id=t.org.id, domain_id=d.id, frequency=body.frequency,
                next_run_at=monitoring.first_run(db, d.id, body.frequency))
    db.add(m)
    try:
        db.flush()
    except IntegrityError as exc:
        raise HTTPException(409, "This domain already has a schedule") from exc
    audit(db, "monitoring.started", request, t.user.id, t.org.id, d.name, frequency=m.frequency)
    db.commit()
    return view(db, d, m)


@router.patch("/configurations/{monitor_id}")
def change(monitor_id: uuid.UUID, body: MonitorPatch, request: Request, db: Db, t: Tenant = tenant("assess")):
    m = owned(db, Monitor, monitor_id, t)
    d = owned(db, Domain, m.domain_id, t)
    active = m.is_active if body.is_active is None else body.is_active
    frequency = body.frequency or m.frequency
    if active:
        allowed(t, frequency)
        if d.status != DomainStatus.VERIFIED:
            raise HTTPException(409, "Verify that you own this domain first")
        if not m.is_active or frequency != m.frequency:
            m.next_run_at = monitoring.first_run(db, d.id, frequency)
        m.note = None
    m.frequency, m.is_active = frequency, active
    audit(db, "monitoring.changed" if active else "monitoring.stopped", request, t.user.id, t.org.id, d.name,
          frequency=frequency)
    db.commit()
    return view(db, d, m)


def member(db, t: Tenant) -> Membership:
    return db.scalar(select(Membership).where(Membership.organisation_id == t.org.id,
                                              Membership.user_id == t.user.id))


@router.get("/changes")
def changes(db: Db, t: Tenant = tenant("read")):
    seen = member(db, t).changes_seen_at
    rows = db.execute(select(Change, Domain.name).join(Domain, Domain.id == Change.domain_id).where(
        Change.organisation_id == t.org.id, Domain.deleted_at.is_(None))
        .order_by(Change.created_at.desc(), Change.id).limit(200))
    return [{"id": c.id, "domain_id": c.domain_id, "domain": name, "assessment_id": c.assessment_id, "kind": c.kind,
             "tone": c.tone, "title": c.title, "detail": c.detail, "created_at": c.created_at,
             "new": seen is None or c.created_at > seen} for c, name in rows]


@router.get("/unread")
def unread(db: Db, t: Tenant = tenant("read")):
    seen = member(db, t).changes_seen_at
    q = select(func.count()).select_from(Change).join(Domain, Domain.id == Change.domain_id).where(
        Change.organisation_id == t.org.id, Domain.deleted_at.is_(None))
    return {"count": db.scalar(q.where(Change.created_at > seen) if seen else q)}


@router.post("/seen")
def seen(db: Db, t: Tenant = tenant("read")):
    member(db, t).changes_seen_at = now()
    db.commit()
    return {"ok": True}
