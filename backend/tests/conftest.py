import os
import tempfile

TEST_DB = os.environ.get("TEST_DB", "sentriq_test")  # one database and Redis number per parallel run
TEST_REDIS = os.environ.get("TEST_REDIS", "9")

os.environ.update(SENTRIQ_DATABASE_URL=f"postgresql+psycopg://sentriq:sentriq_dev_only@127.0.0.1:55443/{TEST_DB}",
                  SENTRIQ_REDIS_URL=f"redis://127.0.0.1:63790/{TEST_REDIS}", SENTRIQ_STORAGE_DIR=tempfile.mkdtemp(),
                  SENTRIQ_SCAN_REQUEST_DELAY="0", SENTRIQ_SMTP_HOST="", SENTRIQ_GOOGLE_CLIENT_ID="", SENTRIQ_GOOGLE_CLIENT_SECRET="", SENTRIQ_ENV="development")

import email
import email.policy
import re

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.db import SessionLocal, engine
from app.core.limits import client as rds
from app.main import app
from app.models import Base, Domain, DomainStatus, now

ORIGIN = {"Origin": "http://localhost:3900"}
PW = "correct horse battery"


@pytest.fixture(scope="session", autouse=True)
def schema():
    assert engine.url.database .startswith("sentriq_test")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


@pytest.fixture(autouse=True)
def clean():
    with engine.begin() as c:
        for t in reversed(Base.metadata.sorted_tables):
            c.execute(t.delete())
    rds.flushdb()
    for f in (get_settings().storage_dir / "outbox").glob("*.eml"):
        f.unlink()


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


def mail_token(to: str, subject: str) -> str:
    for f in (get_settings().storage_dir / "outbox").glob("*.eml"):
        m = email.message_from_bytes(f.read_bytes(), policy=email.policy.default)
        if m["To"] == to and subject in m["Subject"]:
            token = re.search(r"#token=(\S+)", m.get_content())[1]
            f.unlink()
            return token
    raise AssertionError("no email")


class Person:
    """A signed-up, logged-in browser."""

    def __init__(self, address: str, org: str | None = None):
        self.email, self.http, self.org = address, TestClient(app, headers=ORIGIN), None
        assert self.post("/auth/register", name="Test", email=address, password=PW).status_code == 202
        assert self.post("/auth/verify-email", token=mail_token(address, "Confirm")).status_code == 200
        assert self.post("/auth/login", email=address, password=PW).status_code == 200
        if org:
            self.org = self.post("/organisations", name=org).json()["id"]

    def req(self, method, path, json=None):
        h = {"X-Organisation-Id": self.org} if self.org else {}
        return self.http.request(method, "/api/v1" + path, json=json, headers=h)

    def get(self, path):
        return self.req("GET", path)

    def post(self, path, **json):
        return self.req("POST", path, json)

    def patch(self, path, **json):
        return self.req("PATCH", path, json)

    def join(self, owner: "Person", role: str):
        assert owner.post("/members", email=self.email, role=role).status_code == 202
        assert self.post("/invitations/accept", token=mail_token(self.email, "Join")).status_code == 200
        self.org = owner.org
        return self


@pytest.fixture
def person():
    return Person


@pytest.fixture
def verified(db):
    def make(p: Person, name: str) -> str:
        did = p.post("/domains", name=name).json()["id"]
        d = db.get(Domain, __import__("uuid").UUID(did))
        d.status, d.verified_at = DomainStatus.VERIFIED, now()
        db.commit()
        return did
    return make
