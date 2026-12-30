import json
import logging
import time
import uuid

from sqlalchemy import delete, select, update

from app.core.db import SessionLocal
from app.models import (
    Assessment, AssessmentModule, AssessmentStatus as A, ComplianceAssessment, ComplianceResponse, Domain,
    DomainStatus, RiskScore, ScanResult, now,
)
from app.scanner.engine import MODULES, run_all
from app.services import alerts, findings, livelog, monitoring, scoring
from app.services.frameworks import frameworks
from app.services.verification import still_owned
from app.workers.celery_app import celery

log = logging.getLogger("sentriq.tasks")


def privacy_score(db, org_id) -> dict | None:
    latest = db.scalar(select(ComplianceAssessment).where(ComplianceAssessment.organisation_id == org_id)
                       .order_by(ComplianceAssessment.created_at.desc()).limit(1))
    if not latest or latest.framework_id not in frameworks():
        return None
    ids = {c["id"] for c in frameworks()[latest.framework_id]["controls"]}
    rows = db.scalars(select(ComplianceResponse).where(ComplianceResponse.compliance_assessment_id == latest.id))
    return scoring.score_privacy([r.status for r in rows if r.control_id in ids], len(ids))


def fail(assessment_id: uuid.UUID, reason: str) -> None:
    with SessionLocal() as db:
        db.execute(update(Assessment).where(Assessment.id == assessment_id, Assessment.status.in_(
            [A.QUEUED, A.RUNNING])).values(status=A.FAILED, error=reason, completed_at=now()))
        monitoring.retry_tomorrow(db, assessment_id)
        db.commit()


@celery.task(name="sentriq.run_assessment")
def run_assessment(assessment_id: str) -> None:
    aid = uuid.UUID(assessment_id)
    try:
        _run(aid)
    except BaseException as exc:
        log.exception("assessment %s failed", aid)
        fail(aid, f"The assessment stopped unexpectedly ({type(exc).__name__})")
        if not isinstance(exc, Exception):
            raise


def _run(aid: uuid.UUID) -> None:
    with SessionLocal() as db:
        # Claim it, so a repeated message cannot run the same assessment twice.
        claimed = db.execute(update(Assessment).where(Assessment.id == aid, Assessment.status == A.QUEUED)
                             .values(status=A.RUNNING, started_at=now())).rowcount
        db.commit()
        if not claimed:
            return
        a = db.get(Assessment, aid)
        domain = db.get(Domain, a.domain_id)
        # Permission is checked again here, not only when the button was pressed.
        allowed = domain.status == DomainStatus.VERIFIED and not domain.deleted_at and still_owned(db, domain)
        if not allowed and domain.status == DomainStatus.REVOKED:
            monitoring.pause_domain(db, domain, monitoring.LOST)
        db.commit()
        if not allowed:
            return fail(aid, "Domain ownership could not be confirmed, so nothing was scanned")
        for m in MODULES:
            db.add(AssessmentModule(assessment_id=aid, module=m))
        db.commit()

        def on_module(name: str, status: str, ms: int, error: str | None) -> None:
            db.execute(update(AssessmentModule).where(
                AssessmentModule.assessment_id == aid, AssessmentModule.module == name,
            ).values(status=status, duration_ms=ms, error=error))
            db.commit()

        started = time.monotonic()

        def on_log(area: str, kind: str, text: str) -> None:
            livelog.add(aid, int((time.monotonic() - started) * 1000), area, kind, text)

        results = run_all(domain.name, domain.dkim_selectors, on_module, on_log)
        on_log("score", "step", "Working out your score")

        db.execute(delete(ScanResult).where(ScanResult.assessment_id == aid))
        for r in results:
            db.add(ScanResult(organisation_id=a.organisation_id, assessment_id=aid, check_id=r.check_id,
                              category=r.category, outcome=r.outcome, data=json.loads(json.dumps(r.as_dict()))))
        fresh, fixed = findings.apply(db, a, results)
        s = scoring.score(results, privacy_score(db, a.organisation_id))
        db.add(RiskScore(organisation_id=a.organisation_id, domain_id=domain.id, assessment_id=aid,
                         overall=s["overall"], categories=s["categories"], version=s["version"]))
        changes = monitoring.compare(db, a, results, fresh, fixed, s["overall"])
        monitoring.watch_certificate(db, domain.id, results)
        done = db.execute(update(Assessment).where(Assessment.id == aid, Assessment.status == A.RUNNING).values(
            log=livelog.read(aid), status=A.PARTIAL if scoring.is_incomplete(results) else A.COMPLETED, completed_at=now())).rowcount
        # If it was marked failed as stuck meanwhile, drop these results.
        if not done:
            db.rollback()
            return
        db.commit()
        try:
            alerts.assessment_done(db, a, s["overall"], fresh, changes)
        except Exception:
            log.exception("emails for assessment %s failed", aid)  # the results are already safe


@celery.task(name="sentriq.monitor_tick")
def monitor_tick() -> None:
    """Starts every scheduled check that is due. Safe to run twice at once: each row is claimed under a lock."""
    with SessionLocal() as db:
        due = monitoring.claim_due(db)
    for aid in due:
        try:
            run_assessment.apply_async(args=[str(aid)], retry=False)
        except Exception:
            log.exception("could not queue scheduled assessment %s", aid)
            fail(aid, "The scan queue is not available")
            with SessionLocal() as db:
                monitoring.try_again_soon(db, aid)
