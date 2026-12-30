import secrets
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Domain, DomainStatus as D, DomainVerification, now
from app.scanner.dns import Dns, DnsUnknown

MAX_ATTEMPTS = 50


def record_name(domain: str) -> str:
    return f"_sentriq-verification.{domain}"


def latest(db: Session, domain: Domain) -> DomainVerification | None:
    return db.scalar(select(DomainVerification).where(DomainVerification.domain_id == domain.id)
                     .order_by(DomainVerification.created_at.desc()).limit(1))


def new_challenge(db: Session, domain: Domain) -> DomainVerification:
    v = DomainVerification(organisation_id=domain.organisation_id, domain_id=domain.id,
                           token=f"sentriq-verify={secrets.token_urlsafe(32)}",
                           expires_at=now() + timedelta(days=get_settings().verification_token_days))
    db.add(v)
    domain.status = D.PENDING
    db.flush()
    return v


def token_published(domain: str, token: str) -> bool:
    """Raises DnsUnknown when DNS did not answer."""
    return any(secrets.compare_digest(t.strip().encode(), token.encode()) for t in Dns().txt(record_name(domain)))


def still_owned(db: Session, domain: Domain) -> bool:
    """Check again after some time. Only a clear 'record is gone' answer removes access."""
    if domain.verified_at and now() - domain.verified_at < timedelta(days=get_settings().reverify_after_days):
        return True
    v = db.scalar(select(DomainVerification).where(
        DomainVerification.domain_id == domain.id, DomainVerification.status == D.VERIFIED)
        .order_by(DomainVerification.completed_at.desc()).limit(1))
    try:
        ok = bool(v) and token_published(domain.name, v.token)
    except DnsUnknown:
        return False  # do not scan now, but keep the domain verified
    if ok:
        domain.verified_at = now()
    else:
        domain.status = D.REVOKED
        if v:
            v.status, v.detail = D.REVOKED, "The verification record is no longer in DNS"
    return ok
