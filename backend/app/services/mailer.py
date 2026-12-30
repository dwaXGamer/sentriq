import logging
import smtplib
import uuid
from email.message import EmailMessage

from app.core.config import get_settings

log = logging.getLogger("sentriq.mail")


def send(to: str, subject: str, body: str) -> None:
    """Send by SMTP, or save to storage/outbox in development. Bodies hold tokens and are never logged."""
    s = get_settings()
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.mail_from, to, subject
    msg.set_content(body)
    if not s.smtp_host:
        box = s.storage_dir / "outbox"
        box.mkdir(parents=True, exist_ok=True, mode=0o700)
        (box / f"{uuid.uuid4()}.eml").write_bytes(bytes(msg))
        return
    try:
        with smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=10) as smtp:
            smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException) as exc:
        log.error("email not sent (%s)", type(exc).__name__)
