"""Turns check results into findings that live across assessments."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Assessment, Finding, FindingStatus as F, RemediationAction, now
from app.scanner.types import CheckResult, Outcome

# When one of these appears, a whole category was not really looked at.
BLOCKERS = {"website.reachable", "website.scope", "website.none", "exposure.scan"}


def apply(db: Session, a: Assessment, results: list[CheckResult]) -> tuple[list[Finding], list[Finding]]:
    """Returns the problems that are new or came back, and the ones that are now fixed."""
    existing = {(f.check_id, f.asset): f for f in db.scalars(select(Finding).where(Finding.domain_id == a.domain_id))}
    seen, stamp, fresh, fixed = set(), now(), [], []

    def note(f: Finding, action: str, text: str) -> None:
        db.add(RemediationAction(organisation_id=a.organisation_id, finding_id=f.id, action=action, note=text))

    def resolve(f: Finding) -> None:
        if f.status != F.RESOLVED:
            f.status, f.resolved_at = F.RESOLVED, stamp
            fixed.append(f)
            note(f, "VERIFIED_FIXED", "A new assessment no longer sees this problem")

    for r in results:
        key = (r.check_id, r.asset)
        f = existing.get(key)
        if r.outcome == Outcome.FAIL and key not in seen:
            seen.add(key)
            fields = dict(assessment_id=a.id, category=r.category, title=r.title, description=r.explanation,
                          severity=r.severity, confidence=r.confidence, evidence=r.evidence, remediation=r.remediation,
                          references=r.references, last_seen_at=stamp)
            if f is None:
                f = Finding(organisation_id=a.organisation_id, domain_id=a.domain_id, check_id=r.check_id,
                            asset=r.asset, status=F.OPEN, first_seen_at=stamp, **fields)
                db.add(f)
                existing[key] = f
                fresh.append(f)
                continue
            for k, v in fields.items():
                setattr(f, k, v)
            if f.status == F.RESOLVED:
                f.status, f.resolved_at = F.REOPENED, None
                note(f, "REOPENED", "The problem came back")
                fresh.append(f)
        elif r.outcome in (Outcome.PASS, Outcome.NOT_APPLICABLE):
            seen.add(key)
            if f:
                resolve(f)
        else:
            seen.add(key)

    # A check that was not reported at all is only fixed if its area was fully looked at.
    unclear = {r.category for r in results if r.check_id in BLOCKERS or r.check_id.endswith(".module")}
    unknown = {r.check_id.split(".")[0] for r in results if r.outcome == Outcome.UNKNOWN}
    for (check_id, _), f in existing.items():
        if (check_id, f.asset) not in seen and f.category not in unclear and check_id.split(".")[0] not in unknown:
            resolve(f)
    return fresh, fixed
