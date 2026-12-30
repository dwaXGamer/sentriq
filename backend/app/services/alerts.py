"""Emails about checks, only to people who asked for them. At most one email per person per check."""
import logging

from sqlalchemy import select

from app.core.config import get_settings
from app.models import Assessment, Change, Domain, Membership, Severity, User
from app.services import mailer

log = logging.getLogger("sentriq.alerts")
SERIOUS = {Severity.CRITICAL, Severity.HIGH}
FOOTER = "You can change these emails under Settings, Notifications."


def _people(db, org_id):
    from app.api.account import preferences
    for user in db.scalars(select(User).join(Membership, Membership.user_id == User.id).where(
            Membership.organisation_id == org_id, User.is_active, User.email_verified_at.is_not(None))):
        yield user, preferences(user)


def _line(c: Change) -> str:
    start = {"problem": "Came back" if c.detail.get("came_back") else "New problem", "fixed": "Fixed"}.get(c.kind)
    text = f"- {start}: {c.title}" if start else f"- {c.title}"
    return f"{text}\n  Before: {c.detail['before']}\n  Now: {c.detail['after']}" if "before" in c.detail else text


def _count(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def assessment_done(db, a: Assessment, overall: float | None, fresh: list, changes: list[Change] = ()) -> None:
    domain, serious = db.get(Domain, a.domain_id).name, [f for f in fresh if f.severity in SERIOUS]
    url = f"{get_settings().web_origin}/app/assessments/{a.id}"
    score = "There is no overall score this time." if overall is None else f"Overall score: {round(overall)} out of 100."
    # A moved score is a result of the other changes, so it does not count as one of them.
    real = [c for c in changes if c.kind != "score"]
    for user, p in _people(db, a.organisation_id):
        if serious and p["email_serious"]:
            subject = f"{_count(len(serious), 'serious problem')} on {domain}"
            lines = "\n".join(f"- {f.title}" for f in serious)
        elif a.scheduled and real and p["email_changes"]:
            subject, lines = f"{_count(len(real), 'change')} on {domain}", "\n".join(map(_line, real))
        elif p["email_done"]:
            subject, lines = f"Assessment finished for {domain}", f"New problems found: {len(fresh)}."
        else:
            continue
        mailer.send(user.email, subject, f"Hello {user.name},\n\n{lines}\n\n{score}\n\nSee the details:\n{url}\n\n"
                    + FOOTER)


def monitoring_paused(db, org_id, domain: str, reason: str) -> None:
    for user, p in _people(db, org_id):
        if p["email_changes"]:
            try:
                mailer.send(user.email, f"Monitoring stopped for {domain}", f"Hello {user.name},\n\n{reason}\n\n"
                            f"{get_settings().web_origin}/app/monitoring\n\n{FOOTER}")
            except Exception:
                log.exception("email about paused monitoring failed")
