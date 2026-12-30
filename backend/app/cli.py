"""python -m app.cli make-admin person@example.com"""
import sys

from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import AuditLog, User

if len(sys.argv) != 3 or sys.argv[1] != "make-admin":
    sys.exit(__doc__)
with SessionLocal() as db:
    user = db.scalar(select(User).where(User.email == sys.argv[2].lower()))
    if not user:
        sys.exit("No account with that email")
    user.is_platform_admin = True
    db.add(AuditLog(action="admin.granted", user_id=user.id, target=user.email, detail={"via": "cli"}))
    db.commit()
    print("Done. They must turn on two-step login before the admin area opens.")
