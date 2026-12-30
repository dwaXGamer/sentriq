import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import func, select

from app.api.auth import TokenIn, consume, issue, link
from app.api.deps import CurrentUser, Db, Tenant, audit, tenant
from app.core.limits import rate_limit
from app.core.plans import limits
from app.models import AuditLog, Membership, Organisation, Role, User
from app.services import mailer

router = APIRouter(tags=["Organisations"])
Short = Annotated[str, Field(max_length=80)]


class OrgIn(BaseModel):
    name: Annotated[str, Field(min_length=2, max_length=160)]
    industry: Short | None = None
    country: Annotated[str, Field(pattern="^[A-Z]{2}$")] = "ZW"
    business_email: EmailStr | None = None
    phone: Annotated[str, Field(max_length=40)] | None = None
    size: Literal["1-10", "11-50", "51-200", "200+"] | None = None


class OrgPatch(OrgIn):
    name: Annotated[str, Field(min_length=2, max_length=160)] | None = None
    country: Annotated[str, Field(pattern="^[A-Z]{2}$")] | None = None


class ReportSettings(BaseModel):
    """Colours are names, not values, so nothing typed here can reach the report's styles."""
    model_config = ConfigDict(extra="ignore")
    colour: Literal["midnight", "teal", "blue", "violet", "copper", "rose"] = "midnight"
    prepared_by: Annotated[str, Field(max_length=120)] = ""
    intro: Annotated[str, Field(max_length=600)] = ""
    explain: bool = True
    evidence: bool = True
    passed: bool = True


class InviteIn(BaseModel):
    email: EmailStr
    role: Role


class RoleIn(BaseModel):
    role: Role


def view(org: Organisation, role: Role) -> dict:
    return {"id": org.id, "name": org.name, "industry": org.industry, "country": org.country,
            "business_email": org.business_email, "phone": org.phone, "size": org.size, "plan": org.plan,
            "limits": limits(org.plan), "role": role, "report": ReportSettings(**(org.report_settings or {})).model_dump(),
            "created_at": org.created_at}


@router.post("/organisations", status_code=201)
def create(body: OrgIn, request: Request, user: CurrentUser, db: Db):
    rate_limit(f"org:{user.id}", 5, 86400)
    org = Organisation(**body.model_dump())
    db.add(org)
    db.flush()
    db.add(Membership(organisation_id=org.id, user_id=user.id, role=Role.OWNER))
    audit(db, "organisation.created", request, user.id, org.id, org.name)
    db.commit()
    return view(org, Role.OWNER)


@router.get("/organisations")
def mine(user: CurrentUser, db: Db):
    rows = db.scalars(select(Membership).where(Membership.user_id == user.id).order_by(Membership.created_at))
    return [view(m.organisation, m.role) for m in rows if m.organisation.is_active]


@router.get("/organisation")
def current(t: Tenant = tenant("read")):
    return view(t.org, t.role)


@router.patch("/organisation")
def edit(body: OrgPatch, request: Request, db: Db, t: Tenant = tenant("manage")):
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items()
               if v is not None or k not in ("name", "country")}
    for k, v in changes.items():
        setattr(t.org, k, v)
    audit(db, "organisation.updated", request, t.user.id, t.org.id, fields=sorted(changes))
    db.commit()
    return view(t.org, t.role)


@router.put("/organisation/report")
def report_settings(body: ReportSettings, request: Request, db: Db, t: Tenant = tenant("manage")):
    t.org.report_settings = body.model_dump()
    audit(db, "report.settings_changed", request, t.user.id, t.org.id)
    db.commit()
    return view(t.org, t.role)


@router.get("/members")
def members(db: Db, t: Tenant = tenant("read")):
    rows = db.scalars(select(Membership).where(Membership.organisation_id == t.org.id).order_by(Membership.created_at))
    return [{"id": m.id, "user_id": m.user_id, "name": m.user.name, "email": m.user.email, "role": m.role,
             "mfa_enabled": m.user.mfa_enabled} for m in rows]


def seats_used(db, org_id) -> int:
    return db.scalar(select(func.count()).select_from(Membership).where(Membership.organisation_id == org_id))


@router.post("/members", status_code=202)
def invite(body: InviteIn, request: Request, db: Db, tasks: BackgroundTasks, t: Tenant = tenant("manage")):
    rate_limit(f"invite:{t.org.id}", 20, 86400)
    if seats_used(db, t.org.id) >= limits(t.org.plan)["seats"]:
        raise HTTPException(403, "Your plan has no free seats")
    email = body.email.lower()
    token = issue(db, "invite", 72, organisation_id=t.org.id, email=email, role=body.role)
    tasks.add_task(mailer.send, email, f"Join {t.org.name} on Sentriq",
                   f"{t.user.name} invited you to {t.org.name} on Sentriq.\n\nSign up or log in with this email "
                   f"address, then open:\n{link('/invite', token)}\n\nThe link works for 3 days.")
    audit(db, "member.invited", request, t.user.id, t.org.id, email, role=body.role)
    db.commit()
    return {"message": "Invitation sent"}


@router.post("/invitations/accept")
def accept(body: TokenIn, request: Request, user: CurrentUser, db: Db):
    row = consume(db, "invite", body.token)
    if row.email != user.email:
        raise HTTPException(403, "This invitation was sent to a different email address")
    org = db.scalar(select(Organisation).where(Organisation.id == row.organisation_id).with_for_update())
    if not org.is_active:
        raise HTTPException(404, "Organisation not found")
    if not db.scalar(select(Membership).where(Membership.organisation_id == org.id, Membership.user_id == user.id)):
        if seats_used(db, org.id) >= limits(org.plan)["seats"]:
            raise HTTPException(403, "This organisation has no free seats")
        db.add(Membership(organisation_id=org.id, user_id=user.id, role=row.role))
        audit(db, "member.joined", request, user.id, org.id, role=row.role)
    db.commit()
    return {"organisation_id": org.id}


def load_member(db, t: Tenant, member_id: uuid.UUID, losing_owner: bool) -> Membership:
    # Lock the organisation, so two owners cannot remove each other at the same moment.
    db.execute(select(Organisation.id).where(Organisation.id == t.org.id).with_for_update())
    m = db.scalar(select(Membership).where(Membership.id == member_id, Membership.organisation_id == t.org.id)
                  .execution_options(populate_existing=True))
    if not m:
        raise HTTPException(404, "Not found")
    owners = db.scalar(select(func.count()).select_from(Membership).where(
        Membership.organisation_id == t.org.id, Membership.role == Role.OWNER))
    if m.role == Role.OWNER and losing_owner and owners <= 1:
        raise HTTPException(409, "An organisation needs at least one owner")
    return m


@router.patch("/members/{member_id}")
def change_role(member_id: uuid.UUID, body: RoleIn, request: Request, db: Db, t: Tenant = tenant("manage")):
    m = load_member(db, t, member_id, body.role != Role.OWNER)
    audit(db, "member.role_changed", request, t.user.id, t.org.id, m.user.email, old=m.role, new=body.role)
    m.role = body.role
    db.commit()
    return {"ok": True}


@router.delete("/members/{member_id}")
def remove(member_id: uuid.UUID, request: Request, db: Db, t: Tenant = tenant("manage")):
    m = load_member(db, t, member_id, True)
    audit(db, "member.removed", request, t.user.id, t.org.id, m.user.email)
    db.delete(m)
    db.commit()
    return {"ok": True}


@router.get("/audit-log")
def audit_log(db: Db, t: Tenant = tenant("manage")):
    rows = db.execute(select(AuditLog, User.name).outerjoin(User, User.id == AuditLog.user_id).where(
        AuditLog.organisation_id == t.org.id).order_by(AuditLog.created_at.desc()).limit(200))
    return [{"id": a.id, "action": a.action, "target": a.target, "user": name, "detail": a.detail,
             "created_at": a.created_at} for a, name in rows]
