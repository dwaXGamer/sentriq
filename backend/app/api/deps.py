import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Cookie, Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import hash_token
from app.models import AuditLog, Membership, Organisation, Role, User, UserSession, now

COOKIE = "sentriq_session"
Db = Annotated[Session, Depends(get_db)]

PERMISSIONS = {
    "read": {Role.OWNER, Role.ADMIN, Role.ANALYST, Role.VIEWER},
    "remediate": {Role.OWNER, Role.ADMIN, Role.ANALYST},
    "assess": {Role.OWNER, Role.ADMIN},
    "compliance": {Role.OWNER, Role.ADMIN},
    "accept_risk": {Role.OWNER, Role.ADMIN},
    "domains": {Role.OWNER},
    "manage": {Role.OWNER},
}


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def audit(db: Session, action: str, request: Request | None = None, user_id=None, org_id=None,
          target: str | None = None, **detail) -> None:
    db.add(AuditLog(action=action, user_id=user_id, organisation_id=org_id, target=target and str(target)[:300],
                    detail=detail, ip=client_ip(request) if request else None))


def get_session(db: Db, sentriq_session: Annotated[str | None, Cookie()] = None) -> tuple[UserSession, User]:
    if sentriq_session:
        row = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(sentriq_session)))
        if row and row.expires_at > now():
            user = db.get(User, row.user_id)
            if user and user.is_active:
                return row, user
    raise HTTPException(401, "Please log in")


def current_user(pair: Annotated[tuple[UserSession, User], Depends(get_session)]) -> User:
    session, user = pair
    if user.mfa_enabled and not session.mfa_passed:
        raise HTTPException(401, "Two-step code required")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def platform_admin(user: CurrentUser) -> User:
    if not user.is_platform_admin:
        raise HTTPException(404, "Not found")
    if not user.mfa_enabled:
        raise HTTPException(403, "Turn on two-step login to use the admin area")
    return user


@dataclass
class Tenant:
    user: User
    org: Organisation
    role: Role


def tenant(permission: str):
    allowed = PERMISSIONS[permission]

    def dep(db: Db, user: CurrentUser, x_organisation_id: Annotated[uuid.UUID, Header()]) -> Tenant:
        m = db.scalar(select(Membership).where(Membership.organisation_id == x_organisation_id,
                                               Membership.user_id == user.id))
        if not m or not m.organisation.is_active:
            raise HTTPException(404, "Organisation not found")
        if m.role not in allowed:
            raise HTTPException(403, "Your role does not allow this")
        return Tenant(user, m.organisation, m.role)

    return Depends(dep)


def owned(db: Session, model, id_: uuid.UUID, t: Tenant):
    """Load a record only if it belongs to the caller's organisation."""
    row = db.scalar(select(model).where(model.id == id_, model.organisation_id == t.org.id))
    if row is None or getattr(row, "deleted_at", None):
        raise HTTPException(404, "Not found")
    return row
