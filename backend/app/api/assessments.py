import uuid
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select, update
from sqlalchemy.exc import IntegrityError

from app.api.deps import Db, Tenant, audit, owned, tenant
from app.core.limits import rate_limit
from app.core.plans import limits
from app.models import (
    Assessment, AssessmentModule, AssessmentStatus as A, Domain, DomainStatus, Finding, FindingStatus as F,
    Membership, Organisation, RemediationAction, RiskScore, Role, ScanResult, Severity, User, now,
)
from app.scanner.engine import scope_for
from app.services import livelog
from app.services.report import assessment_pdf
from app.workers.tasks import run_assessment

router = APIRouter(tags=["Assessments and findings"])
STUCK = timedelta(minutes=15)


class AssessmentIn(BaseModel):
    domain_id: uuid.UUID


class FindingPatch(BaseModel):
    status: F | None = None
    note: Annotated[str, Field(max_length=2000)] | None = None
    assigned_to: uuid.UUID | None = None
    due_date: datetime | None = None


def score_view(s: RiskScore | None) -> dict | None:
    return s and {"overall": s.overall, "categories": s.categories, "version": s.version}


def view(db, a: Assessment) -> dict:
    s = db.scalar(select(RiskScore).where(RiskScore.assessment_id == a.id))
    return {"id": a.id, "domain_id": a.domain_id, "domain": a.domain.name, "status": a.status, "scope": a.scope,
            "created_at": a.created_at, "completed_at": a.completed_at, "error": a.error, "score": score_view(s)}


@router.post("/assessments", status_code=202)
def start(body: AssessmentIn, request: Request, db: Db, t: Tenant = tenant("assess")):
    d = owned(db, Domain, body.domain_id, t)
    if d.status != DomainStatus.VERIFIED:
        raise HTTPException(409, "Verify that you own this domain first")
    rate_limit(f"assess:{d.id}", 6, 3600)
    db.execute(select(Organisation.id).where(Organisation.id == t.org.id).with_for_update())
    month = now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    used = db.scalar(select(func.count()).select_from(Assessment).where(
        Assessment.organisation_id == t.org.id, Assessment.created_at >= month, Assessment.status != A.FAILED))
    if used >= limits(t.org.plan)["assessments_per_month"]:
        raise HTTPException(403, "You have used all assessments in your plan this month")
    db.execute(update(Assessment).where(
        Assessment.domain_id == d.id, Assessment.status.in_([A.QUEUED, A.RUNNING]),
        Assessment.created_at < now() - STUCK).values(status=A.FAILED, error="Timed out", completed_at=now()))
    a = Assessment(organisation_id=t.org.id, domain_id=d.id, initiated_by=t.user.id, scope=scope_for(d.name))
    db.add(a)
    try:
        db.flush()
    except IntegrityError as exc:
        raise HTTPException(409, "An assessment is already running for this domain") from exc
    audit(db, "assessment.started", request, t.user.id, t.org.id, d.name, scope=a.scope)
    db.commit()
    try:
        run_assessment.apply_async(args=[str(a.id)], retry=False)
    except Exception as exc:
        a.status, a.error, a.completed_at = A.FAILED, "The scan queue is not available", now()
        db.commit()
        raise HTTPException(503, "Scanning is not available right now. Please try again soon.") from exc
    return view(db, a)


@router.get("/assessments")
def list_(db: Db, t: Tenant = tenant("read"), domain_id: uuid.UUID | None = None):
    q = select(Assessment).where(Assessment.organisation_id == t.org.id)
    if domain_id:
        q = q.where(Assessment.domain_id == domain_id)
    return [view(db, a) for a in db.scalars(q.order_by(Assessment.created_at.desc()).limit(50))]


@router.get("/assessments/{assessment_id}")
def get(assessment_id: uuid.UUID, db: Db, t: Tenant = tenant("read")):
    a = owned(db, Assessment, assessment_id, t)
    mods = db.scalars(select(AssessmentModule).where(AssessmentModule.assessment_id == a.id)
                      .order_by(AssessmentModule.created_at))
    res = db.scalars(select(ScanResult).where(ScanResult.assessment_id == a.id).order_by(ScanResult.created_at))
    return view(db, a) | {"log": a.log or livelog.read(a.id), "modules": [{"module": m.module, "status": m.status, "error": m.error} for m in mods],
                          "results": [r.data for r in res]}


@router.get("/assessments/{assessment_id}/report.pdf")
def report(assessment_id: uuid.UUID, request: Request, db: Db, t: Tenant = tenant("read")):
    rate_limit(f"report:{t.org.id}", 30, 3600)
    a = owned(db, Assessment, assessment_id, t)
    s = db.scalar(select(RiskScore).where(RiskScore.assessment_id == a.id))
    if not s:
        raise HTTPException(409, "The report is ready once the assessment finishes")
    rows = [r.data for r in db.scalars(select(ScanResult).where(ScanResult.assessment_id == a.id))]
    pdf = assessment_pdf(t.org, a, s, rows)
    audit(db, "report.downloaded", request, t.user.id, t.org.id, a.domain.name)
    db.commit()
    return Response(pdf, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="sentriq-{a.domain.name}-{a.created_at:%Y-%m-%d}.pdf"'})


def finding_view(f: Finding, domain: str) -> dict:
    keys = ("id", "domain_id", "check_id", "asset", "category", "title", "description", "severity", "confidence",
            "evidence", "remediation", "references", "status", "assigned_to", "due_date", "first_seen_at",
            "last_seen_at", "resolved_at")
    return {k: getattr(f, k) for k in keys} | {"domain": domain}


ORDER = case({s.value: i for i, s in enumerate(Severity)}, value=Finding.severity)


@router.get("/findings")
def findings_(db: Db, t: Tenant = tenant("read"), domain_id: uuid.UUID | None = None,
              status: Annotated[list[F] | None, Query()] = None):
    q = select(Finding, Domain.name).join(Domain, Domain.id == Finding.domain_id).where(
        Finding.organisation_id == t.org.id, Domain.deleted_at.is_(None))
    if domain_id:
        q = q.where(Finding.domain_id == domain_id)
    if status:
        q = q.where(Finding.status.in_(status))
    return [finding_view(f, n) for f, n in db.execute(q.order_by(ORDER, Finding.title).limit(500))]


@router.get("/findings/{finding_id}")
def finding(finding_id: uuid.UUID, db: Db, t: Tenant = tenant("read")):
    f = owned(db, Finding, finding_id, t)
    log = db.execute(select(RemediationAction, User.name).outerjoin(User, User.id == RemediationAction.user_id).where(
        RemediationAction.finding_id == f.id).order_by(RemediationAction.created_at))
    return finding_view(f, db.get(Domain, f.domain_id).name) | {
        "history": [{"action": h.action, "note": h.note, "user": n, "created_at": h.created_at} for h, n in log]}


@router.patch("/findings/{finding_id}")
def update_finding(finding_id: uuid.UUID, body: FindingPatch, request: Request, db: Db,
                   t: Tenant = tenant("remediate")):
    f = owned(db, Finding, finding_id, t)
    sent, actions = body.model_fields_set, []
    if "status" in sent and body.status and body.status != f.status:
        if body.status in (F.RESOLVED, F.REOPENED):
            raise HTTPException(409, "Run a new assessment. Sentriq marks this fixed when the check passes.")
        if f.status == F.RESOLVED:
            raise HTTPException(409, "This is already fixed")
        if body.status == F.ACCEPTED_RISK:
            if t.role not in (Role.OWNER, Role.ADMIN):
                raise HTTPException(403, "Only an owner or administrator can accept a risk")
            if not (body.note or "").strip():
                raise HTTPException(422, "Write down why you accept this risk")
        actions.append(body.status.value)
        f.status = body.status
    if "assigned_to" in sent:
        if body.assigned_to and not db.scalar(select(Membership.id).where(
                Membership.organisation_id == t.org.id, Membership.user_id == body.assigned_to)):
            raise HTTPException(422, "That person is not in your organisation")
        f.assigned_to = body.assigned_to
        actions.append("ASSIGNED")
    if "due_date" in sent:
        f.due_date = body.due_date
        actions.append("DUE_DATE")
    if actions or body.note:
        db.add(RemediationAction(organisation_id=t.org.id, finding_id=f.id, user_id=t.user.id,
                                 action=", ".join(actions) or "NOTE", note=body.note))
        audit(db, "finding.updated", request, t.user.id, t.org.id, f.title, actions=actions)
    db.commit()
    return finding(finding_id, db, t)
