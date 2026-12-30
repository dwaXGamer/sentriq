"""What people control about their own account: name, look, emails, password and where they are logged in."""
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select

from app.api.auth import Password, SessionPair
from app.api.deps import CurrentUser, Db, audit
from app.core.limits import rate_limit
from app.core.security import hash_password, verify_password
from app.models import UserSession, now
from app.services import mailer
from app.services.glossary import terms

router = APIRouter(tags=["Account"])


class Preferences(BaseModel):
    model_config = ConfigDict(extra="ignore")
    theme: Literal["light", "dark", "system"] = "light"
    accent: Literal["teal", "blue", "violet", "copper", "rose"] = "teal"
    text: Literal["normal", "large", "larger"] = "normal"
    motion: Literal["full", "less"] = "full"
    start: Literal["overview", "findings", "domains", "assessments", "privacy"] = "overview"
    explain: bool = True
    hidden: Annotated[list[Literal["glance", "setup", "history"]], Field(max_length=3)] = []
    email_done: bool = False
    email_serious: bool = True
    email_changes: bool = True


def preferences(user) -> dict:
    return Preferences(**(user.preferences or {})).model_dump()


class NameIn(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=120, pattern=r"\S")]


class PasswordIn(BaseModel):
    current: Annotated[str, Field(max_length=128)]
    new: Password


@router.get("/guide")
def guide(user: CurrentUser):
    return terms()


@router.get("/account/preferences")
def read(user: CurrentUser):
    return preferences(user)


@router.put("/account/preferences")
def save(body: Preferences, user: CurrentUser, db: Db):
    user.preferences = body.model_dump()
    db.commit()
    return preferences(user)


@router.patch("/account")
def rename(body: NameIn, request: Request, user: CurrentUser, db: Db):
    user.name = " ".join(body.name.split())
    audit(db, "account.renamed", request, user.id)
    db.commit()
    return {"name": user.name}


@router.post("/account/password")
def change_password(body: PasswordIn, request: Request, pair: SessionPair, user: CurrentUser, db: Db,
                    tasks: BackgroundTasks):
    rate_limit(f"password:{user.id}", 8, 900)
    if not verify_password(body.current, user.password_hash):
        audit(db, "account.password_failed", request, user.id)
        db.commit()
        raise HTTPException(400, "Your current password is not correct")
    if body.new == body.current:
        raise HTTPException(422, "Choose a password you are not using now")
    user.password_hash = hash_password(body.new)
    db.execute(delete(UserSession).where(UserSession.user_id == user.id, UserSession.id != pair[0].id))
    audit(db, "account.password_changed", request, user.id)
    db.commit()
    tasks.add_task(mailer.send, user.email, "Your Sentriq password was changed",
                   "Your password was changed and every other device was logged out.\n\n"
                   "If this was not you, use Forgot your password on the login page now.")
    return {"ok": True}


@router.get("/account/sessions")
def sessions(pair: SessionPair, user: CurrentUser, db: Db):
    rows = db.scalars(select(UserSession).where(UserSession.user_id == user.id, UserSession.expires_at > now())
                      .order_by(UserSession.created_at.desc()))
    return [{"id": s.id, "created_at": s.created_at, "ip": s.ip, "user_agent": s.user_agent,
             "current": s.id == pair[0].id} for s in rows]


@router.delete("/account/sessions")
def end_others(request: Request, pair: SessionPair, user: CurrentUser, db: Db):
    n = db.execute(delete(UserSession).where(UserSession.user_id == user.id, UserSession.id != pair[0].id)).rowcount
    audit(db, "account.sessions_ended", request, user.id, count=n)
    db.commit()
    return {"ended": n}


@router.delete("/account/sessions/{session_id}")
def end_one(session_id: uuid.UUID, request: Request, pair: SessionPair, user: CurrentUser, db: Db):
    if session_id == pair[0].id:
        raise HTTPException(409, "Use Log out to end this one")
    if not db.execute(delete(UserSession).where(UserSession.user_id == user.id, UserSession.id == session_id)).rowcount:
        raise HTTPException(404, "Not found")
    audit(db, "account.session_ended", request, user.id)
    db.commit()
    return {"ok": True}
