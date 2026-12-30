"""Scheduled checks, and working out what really changed between two checks.

A check that could not finish says nothing. It is never reported as a change, and the next
check is compared with the last time we could look.
"""
import re
import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.plans import limits
from app.models import (
    Assessment, AssessmentStatus as A, Change, Domain, DomainStatus, Finding, FindingStatus, Monitor, Organisation,
    RiskScore, ScanResult, now,
)
from app.scanner.engine import scope_for
from app.scanner.types import CheckResult, Outcome

EVERY = {"daily": timedelta(days=1), "weekly": timedelta(days=7), "monthly": timedelta(days=30)}
STUCK = timedelta(minutes=15)
SOON = timedelta(minutes=10)
LOST = "We could not confirm that this domain is still yours. Verify it again, then turn monitoring back on."
SMALLER_PLAN = "Your plan does not include this schedule any more. Choose another one to start again."


def _technology(found: dict) -> list[str]:
    return [f"{name} {info['version']}" if (info or {}).get("version") else name for name, info in found.items()]


def _issuer(name: str) -> str:
    """The company only. Its internal certificate names change often and mean nothing to customers."""
    m = re.search(r"(?:^|,)O=((?:\\.|[^,])+)", name)
    return m[1].replace("\\", "") if m else name


# check id -> (evidence key, what people call it, how to read it)
WATCHED = {
    "spf.present": ("record", "SPF record", str),
    "dmarc.present": ("record", "DMARC record", str),
    "mx.valid": ("mail_servers", "Mail servers", list),
    "ns.redundant": ("nameservers", "Nameservers", list),
    "cert.trusted": ("issuer", "Company that issued your certificate", _issuer),
    "tech.version": ("technologies", "Technology seen on your website", _technology),
}


def _value(check_id: str, evidence: dict) -> str | None:
    key, _, read = WATCHED[check_id]
    raw = (evidence or {}).get(key)
    if not raw:
        return None
    value = read(raw)
    return ", ".join(sorted(map(str, value))) if isinstance(value, list) else str(value)


def _last_seen(db: Session, a: Assessment, check_id: str) -> dict | None:
    """Evidence from the newest earlier check of this domain that gave a real answer."""
    data = db.scalar(select(ScanResult.data).join(Assessment, Assessment.id == ScanResult.assessment_id).where(
        Assessment.domain_id == a.domain_id, Assessment.id != a.id, ScanResult.check_id == check_id,
        ScanResult.outcome.in_([Outcome.PASS, Outcome.FAIL])).order_by(ScanResult.created_at.desc()).limit(1))
    return data and data.get("evidence")


def compare(db: Session, a: Assessment, results: list[CheckResult], fresh: list[Finding], fixed: list[Finding],
            overall: float | None) -> list[Change]:
    """Saves what is different. The first check of a domain is the starting point, so it changes nothing."""
    earlier = select(RiskScore).where(RiskScore.domain_id == a.domain_id, RiskScore.assessment_id != a.id)
    if not db.scalar(earlier.limit(1)):
        return []
    out: list[Change] = []

    def add(kind: str, tone: str, title: str, **detail) -> None:
        out.append(Change(organisation_id=a.organisation_id, domain_id=a.domain_id, assessment_id=a.id, kind=kind,
                          tone=tone, title=title[:300], detail=detail))

    db.flush()  # new findings need their ids
    for f in fresh:
        add("problem", "worse", f.title, finding_id=str(f.id), severity=f.severity.value,
            came_back=f.status == FindingStatus.REOPENED)
    for f in fixed:
        add("fixed", "better", f.title, finding_id=str(f.id))
    for r in results:
        if r.outcome not in (Outcome.PASS, Outcome.FAIL):
            continue
        if r.check_id in WATCHED:
            before, after = _value(r.check_id, _last_seen(db, a, r.check_id)), _value(r.check_id, r.evidence)
            if before and after and before != after:
                add("config", "info", f"{WATCHED[r.check_id][1]} changed", before=before[:500], after=after[:500])
        elif r.check_id == "cert.expiry" and r.evidence.get("expires"):
            before = (_last_seen(db, a, "cert.expiry") or {}).get("expires")
            if before and r.evidence["expires"] > before:
                add("config", "better", "Certificate renewed", before=before, after=r.evidence["expires"])
    last = db.scalar(earlier.where(RiskScore.overall.is_not(None)).order_by(RiskScore.created_at.desc()).limit(1))
    if last and overall is not None and round(last.overall) != round(overall):
        up = round(overall) > round(last.overall)
        add("score", "better" if up else "worse",
            f"Score went {'up' if up else 'down'} from {round(last.overall)} to {round(overall)}")
    db.add_all(out)
    return out


def watch_certificate(db: Session, domain_id: uuid.UUID, results: list[CheckResult]) -> None:
    """Bring the next check forward when the certificate would run out before it."""
    ends = next((r.evidence.get("expires") for r in results if r.check_id == "cert.expiry"), None)
    m = db.scalar(select(Monitor).where(Monitor.domain_id == domain_id, Monitor.is_active))
    if m and ends:
        look = datetime.fromisoformat(f"{ends}T06:00:00+00:00") - timedelta(days=10)
        if now() + timedelta(days=1) < look < m.next_run_at:
            m.next_run_at = look


def close_stuck(db: Session, domain_id: uuid.UUID) -> None:
    db.execute(update(Assessment).where(
        Assessment.domain_id == domain_id, Assessment.status.in_([A.QUEUED, A.RUNNING]),
        Assessment.created_at < now() - STUCK).values(status=A.FAILED, error="Timed out", completed_at=now()))


def first_run(db: Session, domain_id: uuid.UUID, frequency: str) -> datetime:
    """Counted from the last finished check, so turning this on does not repeat a check you just ran."""
    last = db.scalar(select(func.max(Assessment.created_at)).where(
        Assessment.domain_id == domain_id, Assessment.status.in_([A.COMPLETED, A.PARTIAL])))
    return max(now(), last + EVERY[frequency]) if last else now()


def pause(db: Session, m: Monitor, reason: str) -> None:
    from app.services import alerts
    m.is_active, m.note = False, reason
    name = db.get(Domain, m.domain_id).name
    db.add(Change(organisation_id=m.organisation_id, domain_id=m.domain_id, kind="paused", tone="worse",
                  title=f"Monitoring stopped for {name}", detail={"reason": reason}))
    alerts.monitoring_paused(db, m.organisation_id, name, reason)


def pause_domain(db: Session, domain: Domain, reason: str) -> None:
    m = db.scalar(select(Monitor).where(Monitor.domain_id == domain.id, Monitor.is_active))
    if m:
        pause(db, m, reason)


def claim_due(db: Session) -> list[uuid.UUID]:
    """Creates one assessment for each schedule that is due. A computer that was off runs each check once."""
    started = []
    rows = db.scalars(select(Monitor).where(Monitor.is_active, Monitor.next_run_at <= now())
                      .order_by(Monitor.next_run_at).limit(50).with_for_update(skip_locked=True)).all()
    for m in rows:
        domain, org = db.get(Domain, m.domain_id), db.get(Organisation, m.organisation_id)
        if domain.deleted_at:
            m.is_active = False
        elif not org.is_active:
            m.next_run_at = now() + EVERY["daily"]
        elif domain.status != DomainStatus.VERIFIED:
            pause(db, m, LOST)
        elif m.frequency not in limits(org.plan)["monitoring"]:
            pause(db, m, SMALLER_PLAN)
        else:
            close_stuck(db, domain.id)
            a = Assessment(organisation_id=org.id, domain_id=domain.id, scheduled=True, scope=scope_for(domain.name))
            try:
                with db.begin_nested():
                    db.add(a)
            except IntegrityError:
                m.next_run_at = now() + SOON  # someone is running a check by hand right now
                continue
            m.next_run_at = now() + EVERY[m.frequency]
            started.append(a.id)
    db.commit()
    return started


def retry_tomorrow(db: Session, assessment_id: uuid.UUID) -> None:
    """A scheduled check that failed should not wait a whole week or month for the next try."""
    a = db.get(Assessment, assessment_id)
    if a and a.scheduled:
        db.execute(update(Monitor).where(Monitor.domain_id == a.domain_id, Monitor.next_run_at > now() + EVERY["daily"])
                   .values(next_run_at=now() + EVERY["daily"]))


def try_again_soon(db: Session, assessment_id: uuid.UUID) -> None:
    a = db.get(Assessment, assessment_id)
    db.execute(update(Monitor).where(Monitor.domain_id == a.domain_id).values(next_run_at=now() + SOON))
    db.commit()
