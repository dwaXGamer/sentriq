import hmac
import json
import secrets
from datetime import timedelta
from typing import Annotated

import pyotp
from cryptography.fernet import InvalidToken
from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from app.api.deps import COOKIE, CurrentUser, Db, audit, client_ip, get_session
from app.core.config import get_settings
from app.core.limits import rate_limit
from app.core.security import (
    decrypt, encrypt, hash_password, hash_token, match_totp, new_token, verify_password,
)
from app.models import OneTimeToken, User, UserSession, now
from app.services import google, mailer

router = APIRouter(prefix="/auth", tags=["Authentication"])
Password = Annotated[str, Field(min_length=12, max_length=128)]
SessionPair = Annotated[tuple[UserSession, User], Depends(get_session)]


class RegisterIn(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=120)]
    email: EmailStr
    password: Password


class LoginIn(BaseModel):
    email: EmailStr
    password: Annotated[str, Field(max_length=128)]


class EmailIn(BaseModel):
    email: EmailStr


class TokenIn(BaseModel):
    token: Annotated[str, Field(max_length=200)]


class ResetIn(TokenIn):
    password: Password


class CodeIn(BaseModel):
    code: Annotated[str, Field(min_length=6, max_length=20)]


class DisableMfaIn(CodeIn):
    password: Annotated[str, Field(max_length=128)] = ""


def issue(db, purpose: str, hours: int, **fields) -> str:
    token = new_token()
    db.add(OneTimeToken(purpose=purpose, token_hash=hash_token(token), expires_at=now() + timedelta(hours=hours),
                        **fields))
    return token


def consume(db, purpose: str, token: str) -> OneTimeToken:
    """Atomic, so the same link cannot be used twice at the same moment."""
    row = db.scalar(update(OneTimeToken).where(
        OneTimeToken.token_hash == hash_token(token), OneTimeToken.purpose == purpose,
        OneTimeToken.used_at.is_(None), OneTimeToken.expires_at > now(),
    ).values(used_at=now()).returning(OneTimeToken))
    if not row:
        raise HTTPException(400, "This link is not valid or has expired")
    return row


def start_session(db, response: Response, request: Request, user: User, mfa_passed: bool) -> None:
    s, token = get_settings(), new_token()
    db.add(UserSession(user_id=user.id, token_hash=hash_token(token), mfa_passed=mfa_passed,
                       expires_at=now() + timedelta(hours=s.session_hours), ip=client_ip(request),
                       user_agent=request.headers.get("user-agent", "")[:300]))
    response.set_cookie(COOKIE, token, max_age=s.session_hours * 3600, httponly=True, samesite="lax",
                        secure=s.is_production, path="/")


def link(path: str, token: str) -> str:
    return f"{get_settings().web_origin}{path}#token={token}"  # fragments never reach server logs


def send_verification(db, tasks: BackgroundTasks, user: User) -> None:
    token = issue(db, "verify_email", 24, user_id=user.id)
    tasks.add_task(mailer.send, user.email, "Confirm your Sentriq email",
                   f"Hello {user.name},\n\nConfirm your email address:\n{link('/verify-email', token)}\n\n"
                   "The link works for 24 hours. If you did not sign up, ignore this email.")


@router.post("/register", status_code=202)
def register(body: RegisterIn, request: Request, db: Db, tasks: BackgroundTasks):
    rate_limit(f"register:{client_ip(request)}", 10, 3600)
    email = body.email.lower()
    hashed = hash_password(body.password)
    try:
        user = User(email=email, name=body.name.strip(), password_hash=hashed)
        db.add(user)
        db.flush()
        send_verification(db, tasks, user)
        audit(db, "auth.register", request, user.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        tasks.add_task(mailer.send, email, "You already have a Sentriq account",
                       f"Someone tried to sign up with this email. You can log in here:\n"
                       f"{get_settings().web_origin}/login")
    return {"message": "Check your email to confirm your account"}


@router.post("/resend-verification", status_code=202)
def resend(body: EmailIn, request: Request, db: Db, tasks: BackgroundTasks):
    rate_limit(f"resend:{body.email.lower()}", 3, 3600)
    rate_limit(f"resend-ip:{client_ip(request)}", 20, 3600)
    user = db.scalar(select(User).where(User.email == body.email.lower(), User.email_verified_at.is_(None)))
    if user:
        send_verification(db, tasks, user)
        db.commit()
    return {"message": "If that account needs confirming, we sent a new link"}


@router.post("/verify-email")
def verify_email(body: TokenIn, request: Request, db: Db):
    row = consume(db, "verify_email", body.token)
    user = db.get(User, row.user_id)
    user.email_verified_at = user.email_verified_at or now()
    audit(db, "auth.email_verified", request, user.id)
    db.commit()
    return {"message": "Email confirmed. You can log in."}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Db):
    email = body.email.lower()
    rate_limit(f"login:{email}:{client_ip(request)}", 8, 900)
    rate_limit(f"login-ip:{client_ip(request)}", 60, 900)
    user = db.scalar(select(User).where(User.email == email))
    if not verify_password(body.password, user.password_hash if user else None) or not user.is_active:
        audit(db, "auth.login_failed", request, user.id if user else None)
        db.commit()
        raise HTTPException(401, "Email or password is not correct")
    if not user.email_verified_at:
        raise HTTPException(403, "Confirm your email address first")
    start_session(db, response, request, user, mfa_passed=False)
    audit(db, "auth.login", request, user.id, mfa_pending=user.mfa_enabled)
    db.commit()
    return {"mfa_required": user.mfa_enabled}


GOOGLE_COOKIE = "sentriq_google"
GOOGLE_PATH = "/api/v1/auth/google"


@router.get("/options")
def options():
    """In development the button shows before the keys exist, and explains what is missing."""
    return {"google": google.configured() or not get_settings().is_production}


def to_login(result: str) -> RedirectResponse:
    r = RedirectResponse(f"{get_settings().web_origin}/login#{result}", 303)
    r.delete_cookie(GOOGLE_COOKIE, path=GOOGLE_PATH)
    return r


@router.get("/google/start")
def google_start(request: Request):
    if not google.configured():
        return to_login("error=setup")
    try:
        rate_limit(f"google:{client_ip(request)}", 30, 900)
    except HTTPException:
        return to_login("error=busy")
    trip = {"state": new_token(), "nonce": new_token(), "verifier": new_token()}
    r = RedirectResponse(google.login_url(**trip), 303)
    r.set_cookie(GOOGLE_COOKIE, encrypt(json.dumps(trip)), max_age=600, httponly=True, samesite="lax",
                 secure=get_settings().is_production, path=GOOGLE_PATH)
    return r


@router.get("/google/callback")
def google_callback(request: Request, db: Db, tasks: BackgroundTasks, code: str = "", state: str = "",
                    error: str = "", sentriq_google: Annotated[str | None, Cookie()] = None):
    if error:
        return to_login("error=cancelled")
    try:
        trip = json.loads(decrypt(sentriq_google or ""))
        if not code or not hmac.compare_digest(trip["state"].encode(), state.encode()):
            return to_login("error=expired")
        person = google.claims(google.exchange(code, trip["verifier"]), trip["nonce"])
    except InvalidToken:
        return to_login("error=expired")
    except google.GoogleError:
        audit(db, "auth.google_failed", request)
        db.commit()
        return to_login("error=google")

    user = db.scalar(select(User).where(User.google_sub == person["sub"]))
    if not user:
        if not google.owns_email(person):
            return to_login("error=email")
        email = person["email"].lower()
        user = db.scalar(select(User).where(User.email == email).with_for_update())
        if user and user.google_sub:
            return to_login("error=other")
        name = (str(person.get("name") or "").strip() or email.split("@")[0])[:120]
        if not user:
            user = User(email=email, name=name, google_sub=person["sub"], email_verified_at=now())
            db.add(user)
            try:
                db.flush()
            except IntegrityError:  # two tabs at the same moment
                db.rollback()
                return to_login("error=google")
            audit(db, "auth.register", request, user.id, method="google")
        elif user.is_active:
            if not user.email_verified_at:
                # Whoever typed this address in never proved it was theirs, so their password must not work.
                user.password_hash, user.name, user.email_verified_at = None, name, now()
                db.execute(delete(UserSession).where(UserSession.user_id == user.id))
                db.execute(delete(OneTimeToken).where(OneTimeToken.user_id == user.id))
            else:
                tasks.add_task(mailer.send, user.email, "Google login was added to your Sentriq account",
                               "You can now log in to Sentriq with Google. Your password still works too.\n\n"
                               "If this was not you, change your Google password now.")
            user.google_sub = person["sub"]
            audit(db, "auth.google_linked", request, user.id)
    if not user.is_active:
        return to_login("error=closed")
    r = to_login("code" if user.mfa_enabled else "ok")
    start_session(db, r, request, user, mfa_passed=False)
    audit(db, "auth.login", request, user.id, mfa_pending=user.mfa_enabled, method="google")
    db.commit()
    r.background = tasks
    return r


def check_code(db, user: User, code: str) -> bool:
    code = code.strip().replace(" ", "")
    user = db.scalar(select(User).where(User.id == user.id).with_for_update().execution_options(populate_existing=True))
    if code.isdigit() and len(code) == 6:
        step = match_totp(decrypt(user.mfa_secret_enc), code, user.mfa_last_step)
        if step:
            user.mfa_last_step = step
        return step is not None
    hashed = hash_token(code.lower())
    if hashed in user.recovery_hashes:
        user.recovery_hashes = [h for h in user.recovery_hashes if h != hashed]
        return True
    return False


@router.post("/mfa/verify")
def mfa_verify(body: CodeIn, request: Request, response: Response, pair: SessionPair, db: Db):
    session, user = pair
    rate_limit(f"mfa:{user.id}", 8, 900)
    if not user.mfa_enabled:
        raise HTTPException(400, "Two-step login is not on")
    if not check_code(db, user, body.code):
        audit(db, "auth.mfa_failed", request, user.id)
        db.commit()
        raise HTTPException(401, "That code is not correct")
    db.delete(session)  # new session id after a change in trust
    start_session(db, response, request, user, mfa_passed=True)
    audit(db, "auth.mfa_passed", request, user.id)
    db.commit()
    return {"ok": True}


@router.post("/mfa/setup")
def mfa_setup(user: CurrentUser, db: Db):
    if user.mfa_enabled:
        raise HTTPException(409, "Two-step login is already on")
    secret = pyotp.random_base32()
    user.mfa_secret_enc = encrypt(secret)
    db.commit()
    return {"secret": secret, "uri": pyotp.TOTP(secret).provisioning_uri(user.email, issuer_name="Sentriq")}


@router.post("/mfa/enable")
def mfa_enable(body: CodeIn, request: Request, pair: SessionPair, user: CurrentUser, db: Db):
    rate_limit(f"mfa:{user.id}", 8, 900)
    if user.mfa_enabled or not user.mfa_secret_enc:
        raise HTTPException(409, "Start the setup first")
    step = match_totp(decrypt(user.mfa_secret_enc), body.code.strip(), None)
    if not step:
        raise HTTPException(400, "That code is not correct")
    codes = [f"{secrets.token_hex(3)}-{secrets.token_hex(3)}" for _ in range(8)]
    user.mfa_enabled, user.mfa_last_step = True, step
    user.recovery_hashes = [hash_token(c) for c in codes]
    pair[0].mfa_passed = True
    db.execute(delete(UserSession).where(UserSession.user_id == user.id, UserSession.id != pair[0].id))
    audit(db, "auth.mfa_enabled", request, user.id)
    db.commit()
    return {"recovery_codes": codes}


@router.post("/mfa/disable")
def mfa_disable(body: DisableMfaIn, request: Request, user: CurrentUser, db: Db):
    rate_limit(f"mfa:{user.id}", 8, 900)
    known = user.password_hash is None or verify_password(body.password, user.password_hash)
    if not user.mfa_enabled or not known or not check_code(db, user, body.code):
        raise HTTPException(400, "Password or code is not correct")
    user.mfa_enabled, user.mfa_secret_enc, user.recovery_hashes, user.mfa_last_step = False, None, [], None
    audit(db, "auth.mfa_disabled", request, user.id)
    db.commit()
    return {"ok": True}


@router.post("/logout")
def logout(request: Request, response: Response, pair: SessionPair, db: Db):
    db.delete(pair[0])
    audit(db, "auth.logout", request, pair[1].id)
    db.commit()
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.post("/forgot-password", status_code=202)
def forgot(body: EmailIn, request: Request, db: Db, tasks: BackgroundTasks):
    email = body.email.lower()
    rate_limit(f"forgot:{email}", 3, 3600)
    rate_limit(f"forgot-ip:{client_ip(request)}", 20, 3600)
    user = db.scalar(select(User).where(User.email == email, User.is_active))
    if user:
        token = issue(db, "reset_password", 1, user_id=user.id)
        tasks.add_task(mailer.send, email, "Reset your Sentriq password",
                       f"Choose a new password:\n{link('/reset-password', token)}\n\nThe link works for 1 hour. "
                       "If you did not ask for this, ignore this email.")
        audit(db, "auth.reset_requested", request, user.id)
        db.commit()
    return {"message": "If that account exists, we sent a link"}


@router.post("/reset-password")
def reset(body: ResetIn, request: Request, db: Db):
    row = consume(db, "reset_password", body.token)
    user = db.get(User, row.user_id)
    user.password_hash = hash_password(body.password)
    user.email_verified_at = user.email_verified_at or now()
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    db.execute(update(OneTimeToken).where(OneTimeToken.user_id == user.id, OneTimeToken.purpose == "reset_password",
                                          OneTimeToken.used_at.is_(None)).values(used_at=now()))
    audit(db, "auth.password_reset", request, user.id)
    db.commit()
    return {"message": "Password changed. Please log in."}


@router.get("/me")
def me(user: CurrentUser):
    return {"id": user.id, "name": user.name, "email": user.email, "mfa_enabled": user.mfa_enabled,
            "is_platform_admin": user.is_platform_admin,
            "has_password": user.password_hash is not None, "google": user.google_sub is not None, "created_at": user.created_at}
