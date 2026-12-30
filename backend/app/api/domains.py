import re
import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.api.deps import Db, Tenant, audit, owned, tenant
from app.core.limits import rate_limit
from app.core.plans import limits
from app.models import Domain, DomainStatus as D, Monitor, Organisation, RiskScore, now
from app.scanner.dns import DnsUnknown
from app.scanner.domains import InvalidDomain, normalise_domain
from app.services import verification as ver

router = APIRouter(prefix="/domains", tags=["Domains"])


class DomainIn(BaseModel):
    name: Annotated[str, Field(max_length=500)]


class SelectorsIn(BaseModel):
    dkim_selectors: Annotated[list[str], Field(max_length=10)]

    @field_validator("dkim_selectors")
    @classmethod
    def valid(cls, v):
        v = [s.strip().lower() for s in v if s.strip()]
        if not all(re.fullmatch(r"[a-z0-9]([a-z0-9._-]{0,61}[a-z0-9])?", s) for s in v):
            raise ValueError("A selector may use letters, numbers, dots and hyphens")
        return v


def view(db, d: Domain, with_token: bool = False) -> dict:
    score = db.scalar(select(RiskScore).where(RiskScore.domain_id == d.id).order_by(RiskScore.created_at.desc())
                      .limit(1))
    out = {"id": d.id, "name": d.name, "status": d.status, "verified_at": d.verified_at,
           "dkim_selectors": d.dkim_selectors, "created_at": d.created_at, "score": score.overall if score else None}
    v = ver.latest(db, d) if d.status != D.VERIFIED else None
    if with_token and v:
        out["verification"] = {"record_type": "TXT", "record_name": ver.record_name(d.name), "record_value": v.token,
                               "expires_at": v.expires_at, "detail": v.detail}
    return out


def taken(db, name: str) -> bool:
    return bool(db.scalar(select(Domain.id).where(Domain.name == name, Domain.status == D.VERIFIED,
                                                  Domain.deleted_at.is_(None))))


@router.get("")
def list_(db: Db, t: Tenant = tenant("read")):
    rows = db.scalars(select(Domain).where(Domain.organisation_id == t.org.id, Domain.deleted_at.is_(None))
                      .order_by(Domain.created_at)).all()
    return [view(db, d) for d in rows]


@router.post("", status_code=201)
def add(body: DomainIn, request: Request, db: Db, t: Tenant = tenant("domains")):
    rate_limit(f"domain:{t.org.id}", 20, 86400)
    try:
        name = normalise_domain(body.name)
    except InvalidDomain as exc:
        raise HTTPException(422, str(exc)) from exc
    db.execute(select(Organisation.id).where(Organisation.id == t.org.id).with_for_update())
    used = db.scalar(select(func.count()).select_from(Domain).where(Domain.organisation_id == t.org.id,
                                                                   Domain.deleted_at.is_(None)))
    if used >= limits(t.org.plan)["domains"]:
        raise HTTPException(403, "Your plan does not allow more domains")
    if taken(db, name):
        raise HTTPException(409, "This domain cannot be added. If you own it, contact support.")
    d = Domain(organisation_id=t.org.id, name=name)
    db.add(d)
    try:
        db.flush()
    except IntegrityError as exc:
        raise HTTPException(409, "You already added this domain") from exc
    ver.new_challenge(db, d)
    audit(db, "domain.added", request, t.user.id, t.org.id, name)
    db.commit()
    return view(db, d, True)


@router.get("/{domain_id}")
def get(domain_id: uuid.UUID, db: Db, t: Tenant = tenant("read")):
    return view(db, owned(db, Domain, domain_id, t), t.role == "OWNER")


@router.post("/{domain_id}/verify")
def verify(domain_id: uuid.UUID, request: Request, db: Db, t: Tenant = tenant("domains")):
    rate_limit(f"verify:{domain_id}", 10, 600)
    d = owned(db, Domain, domain_id, t)
    if d.status == D.VERIFIED:
        return view(db, d)
    v = ver.latest(db, d)
    if not v or v.status == D.REVOKED or v.expires_at < now() or v.attempts >= ver.MAX_ATTEMPTS:
        if v and v.status in (D.PENDING, D.FAILED):
            v.status = D.EXPIRED
        ver.new_challenge(db, d).detail = "We made a new code. Replace the old TXT value, then check again."
        db.commit()
        return view(db, d, True)
    v.attempts += 1
    d.last_checked_at = now()
    try:
        ok = ver.token_published(d.name, v.token)
        detail = None if ok else "We did not find the record yet. DNS changes can take a few minutes, sometimes longer."
    except DnsUnknown:
        ok, detail = False, "DNS did not answer. Please try again in a few minutes."
    v.detail = detail
    if ok:
        v.status = d.status = D.VERIFIED
        v.completed_at = d.verified_at = now()
    else:
        v.status = d.status = D.FAILED
    audit(db, "domain.verified" if ok else "domain.verify_failed", request, t.user.id, t.org.id, d.name)
    try:
        db.commit()
    except IntegrityError as exc:
        raise HTTPException(409, "This domain is already verified by another organisation. Contact support.") from exc
    return view(db, d, True)


@router.patch("/{domain_id}")
def selectors(domain_id: uuid.UUID, body: SelectorsIn, request: Request, db: Db, t: Tenant = tenant("assess")):
    d = owned(db, Domain, domain_id, t)
    d.dkim_selectors = body.dkim_selectors
    audit(db, "domain.selectors_updated", request, t.user.id, t.org.id, d.name)
    db.commit()
    return view(db, d)


@router.delete("/{domain_id}")
def delete(domain_id: uuid.UUID, request: Request, db: Db, t: Tenant = tenant("domains")):
    d = owned(db, Domain, domain_id, t)
    d.deleted_at, d.status = now(), D.REVOKED
    db.execute(update(Monitor).where(Monitor.domain_id == d.id).values(is_active=False))
    audit(db, "domain.removed", request, t.user.id, t.org.id, d.name)
    db.commit()
    return {"ok": True}
