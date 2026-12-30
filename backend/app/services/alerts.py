"""Emails after an assessment, only to people who asked for them."""
from sqlalchemy import select

from app.core.config import get_settings
from app.models import Assessment, Domain, Membership, Severity, User
from app.services import mailer

SERIOUS = {Severity.CRITICAL, Severity.HIGH}


def assessment_done(db, a: Assessment, overall: float | None, fresh: list) -> None:
    from app.api.account import preferences
    domain, serious = db.get(Domain, a.domain_id).name, [f for f in fresh if f.severity in SERIOUS]
    url = f"{get_settings().web_origin}/app/assessments/{a.id}"
    score = "There is no overall score this time." if overall is None else f"Overall score: {round(overall)} out of 100."
    people = db.scalars(select(User).join(Membership, Membership.user_id == User.id).where(
        Membership.organisation_id == a.organisation_id, User.is_active, User.email_verified_at.is_not(None)))
    for user in people:
        p = preferences(user)
        if serious and p["email_serious"]:
            subject = f"{len(serious)} serious {'problem' if len(serious) == 1 else 'problems'} on {domain}"
            lines = "\n".join(f"- {f.title}" for f in serious)
        elif p["email_done"]:
            subject, lines = f"Assessment finished for {domain}", f"New problems found: {len(fresh)}."
        else:
            continue
        mailer.send(user.email, subject, f"Hello {user.name},\n\n{lines}\n\n{score}\n\nSee the details:\n{url}\n\n"
                    "You can change these emails under Settings, Notifications.")
