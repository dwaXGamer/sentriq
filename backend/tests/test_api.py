import logging
import time
import uuid

import pyotp
import pytest
from sqlalchemy import select

from app.models import Assessment, Domain, Finding, FindingStatus, User
from app.scanner.dns import DnsUnknown
from app.scanner.types import CheckResult, Outcome as O
from app.models import Severity as S
from app.services import verification
from app.workers import tasks
from tests.conftest import PW, mail_token


@pytest.fixture
def scan(monkeypatch):
    """Runs the real worker code at once, with chosen scanner results."""
    box = {"results": [], "ran": 0}

    def fake(domain, selectors, on_module, on_log):
        box["ran"] += 1
        on_log("email", "step", f"DNS TXT {domain}: 1 found")
        for m in ("email", "dns", "website", "exposure"):
            on_module(m, "COMPLETED", 1, None)
        return box["results"]
    monkeypatch.setattr(tasks, "run_all", fake)
    monkeypatch.setattr(tasks.run_assessment, "apply_async", lambda args, retry: tasks.run_assessment(*args))
    return box


def spf(outcome):
    return CheckResult("spf.present", "email", outcome, "a.co.zw", "No SPF record", "why", "fix", S.HIGH,
                       evidence={"note": "<img src=file:///etc/passwd>"})


def test_login_needs_confirmed_email_and_hides_accounts(person):
    p = person("a@example.com")
    assert p.get("/auth/me").json()["email"] == "a@example.com"
    again = p.post("/auth/register", name="X", email="a@example.com", password=PW)
    fresh = p.post("/auth/register", name="X", email="b@example.com", password=PW)
    assert (again.status_code, again.json()) == (fresh.status_code, fresh.json())
    assert p.post("/auth/login", email="b@example.com", password=PW).status_code == 403
    a = p.post("/auth/login", email="a@example.com", password="wrong")
    b = p.post("/auth/login", email="nobody@example.com", password="wrong")
    assert (a.status_code, a.json()) == (b.status_code, b.json()) == (401, a.json())


def test_login_is_rate_limited(person):
    p = person("a@example.com")
    codes = [p.post("/auth/login", email="a@example.com", password="wrong").status_code for _ in range(9)]
    assert codes[-1] == 429


def test_logout_and_password_reset_end_sessions(person):
    p, q = person("a@example.com"), None
    p.post("/auth/forgot-password", email="a@example.com")
    token = mail_token("a@example.com", "Reset")
    assert p.post("/auth/reset-password", token=token, password="another long password").status_code == 200
    assert p.get("/auth/me").status_code == 401
    assert p.post("/auth/reset-password", token=token, password="another long password").status_code == 400
    assert p.post("/auth/login", email="a@example.com", password="another long password").status_code == 200
    cookie = p.http.cookies["sentriq_session"]
    p.post("/auth/logout")
    p.http.cookies.set("sentriq_session", cookie)
    assert p.get("/auth/me").status_code == 401


def test_two_step_login(person):
    p = person("a@example.com")
    secret = p.post("/auth/mfa/setup").json()["secret"]
    codes = p.post("/auth/mfa/enable", code=pyotp.TOTP(secret).now()).json()["recovery_codes"]
    p.http.cookies.clear()
    assert p.post("/auth/login", email="a@example.com", password=PW).json() == {"mfa_required": True}
    assert p.get("/auth/me").status_code == 401 and p.get("/organisations").status_code == 401
    assert p.post("/auth/mfa/setup").status_code == 401
    assert p.post("/auth/mfa/verify", code=pyotp.TOTP(secret).now()).status_code == 401  # code already used
    assert p.post("/auth/mfa/verify", code=pyotp.TOTP(secret).at(time.time() + 30)).status_code == 200
    assert p.get("/auth/me").status_code == 200
    p.http.cookies.clear()
    p.post("/auth/login", email="a@example.com", password=PW)
    assert p.post("/auth/mfa/verify", code=codes[0]).status_code == 200
    p.http.cookies.clear()
    p.post("/auth/login", email="a@example.com", password=PW)
    assert p.post("/auth/mfa/verify", code=codes[0]).status_code == 401


def test_other_sites_cannot_post(person):
    p = person("a@example.com")
    for headers in ({"Origin": "https://evil.example"}, {"Origin": ""}):
        assert p.http.post("/api/v1/organisations", json={"name": "Evil"}, headers=headers).status_code == 403


def test_customers_cannot_see_each_other(person, verified, scan):
    a, b = person("a@example.com", "A Ltd"), person("b@example.com", "B Ltd")
    did = verified(a, "a.co.zw")
    scan["results"] = [spf(O.FAIL)]
    aid = a.post("/assessments", domain_id=did).json()["id"]
    fid = a.get("/findings").json()[0]["id"]
    cid = a.post("/compliance/assessments").json()["id"]
    for path in (f"/domains/{did}", f"/assessments/{aid}", f"/assessments/{aid}/report.pdf", f"/findings/{fid}",
                 f"/compliance/assessments/{cid}"):
        assert a.get(path).status_code == 200, path
        assert b.get(path).status_code == 404, path
    assert b.patch(f"/findings/{fid}", status="ACKNOWLEDGED").status_code == 404
    assert b.post("/assessments", domain_id=did).status_code == 404
    assert b.post(f"/domains/{did}/verify").status_code == 404
    assert b.req("DELETE", f"/domains/{did}").status_code == 404
    assert b.post(f"/compliance/assessments/{cid}/responses", responses=[]).status_code == 404
    for path in ("/domains", "/assessments", "/findings", "/compliance/assessments"):
        assert b.get(path).json() == []
    b.org = a.org  # pretend to belong to A
    for path in ("/domains", "/findings", "/members", "/organisation", "/audit-log"):
        assert b.get(path).status_code == 404


def test_roles(person, verified, scan, db):
    owner = person("o@example.com", "Org")
    did = verified(owner, "a.co.zw")
    scan["results"] = [spf(O.FAIL)]
    owner.post("/assessments", domain_id=did)
    fid = owner.get("/findings").json()[0]["id"]
    who = person("x@example.com").join(owner, "VIEWER")
    mid = next(m["id"] for m in owner.get("/members").json() if m["email"] == "x@example.com")

    def allowed():
        return {"read": who.get("/findings").status_code == 200,
                "remediate": who.patch(f"/findings/{fid}", status="IN_PROGRESS").status_code == 200,
                "accept": who.patch(f"/findings/{fid}", status="ACCEPTED_RISK", note="ok").status_code == 200,
                "assess": who.post("/assessments", domain_id=did).status_code == 202,
                "domains": who.post("/domains", name="b.co.zw").status_code != 403,
                "manage": who.patch(f"/members/{mid}", role="OWNER").status_code == 200}
    want = {"VIEWER": {"read"}, "ANALYST": {"read", "remediate"}, "ADMIN": {"read", "remediate", "accept", "assess"}}
    for role, can in want.items():
        assert owner.patch(f"/members/{mid}", role=role).status_code == 200
        assert {k for k, v in allowed().items() if v} == can, role
    me = next(m["id"] for m in owner.get("/members").json() if m["email"] == "o@example.com")
    assert owner.req("DELETE", f"/members/{me}").status_code == 409  # last owner


def test_invitation_only_works_for_the_invited_email(person):
    owner, wrong = person("o@example.com", "Org"), person("w@example.com")
    owner.post("/members", email="right@example.com", role="ADMIN")
    assert wrong.post("/invitations/accept", token=mail_token("right@example.com", "Join")).status_code == 403


def test_domain_verification(person, monkeypatch):
    p, dns = person("a@example.com", "Org"), {"txt": []}
    monkeypatch.setattr(verification.Dns, "txt", lambda self, name: dns["txt"])
    d = p.post("/domains", name="https://www.a.co.zw/").json()
    v = d["verification"]
    assert d["name"] == "a.co.zw" and v["record_name"] == "_sentriq-verification.a.co.zw"
    assert p.post("/assessments", domain_id=d["id"]).status_code == 409
    assert p.post(f"/domains/{d['id']}/verify").json()["status"] == "FAILED"
    dns["txt"] = ["other", v["record_value"]]
    assert p.post(f"/domains/{d['id']}/verify").json()["status"] == "VERIFIED"

    q = person("b@example.com", "Rival")
    assert q.post("/domains", name="a.co.zw").status_code == 409


def test_unverified_claims_do_not_block_the_real_owner(person, monkeypatch):
    squatter, real = person("a@example.com", "Squat"), person("b@example.com", "Real")
    assert squatter.post("/domains", name="a.co.zw").status_code == 201
    d = real.post("/domains", name="a.co.zw")
    assert d.status_code == 201
    monkeypatch.setattr(verification.Dns, "txt", lambda s, n: [d.json()["verification"]["record_value"]])
    assert real.post(f"/domains/{d.json()['id']}/verify").json()["status"] == "VERIFIED"
    theirs = squatter.get("/domains").json()[0]["id"]
    assert squatter.post(f"/domains/{theirs}/verify").json()["status"] == "FAILED"


def test_ownership_is_checked_again_later(person, verified, scan, monkeypatch, db):
    p = person("a@example.com", "Org")
    did = verified(p, "a.co.zw")
    d = db.get(Domain, uuid.UUID(did))
    d.verified_at = d.verified_at.replace(year=2020)
    db.commit()

    def broken(self, name):
        raise DnsUnknown("timeout")
    db.add(verification.DomainVerification(organisation_id=d.organisation_id, domain_id=d.id, token="t", status="VERIFIED",
                                           expires_at=d.created_at, completed_at=d.created_at))
    db.commit()
    monkeypatch.setattr(verification.Dns, "txt", broken)
    a = p.post("/assessments", domain_id=did).json()
    assert p.get(f"/assessments/{a['id']}").json()["status"] == "FAILED"
    assert p.get(f"/domains/{did}").json()["status"] == "VERIFIED"  # DNS trouble does not revoke
    monkeypatch.setattr(verification.Dns, "txt", lambda s, n: [])
    p.post("/assessments", domain_id=did)
    assert p.get(f"/domains/{did}").json()["status"] == "REVOKED" and scan["ran"] == 0


def test_finding_life_cycle(person, verified, scan):
    p = person("a@example.com", "Org")
    did = verified(p, "a.co.zw")

    def run(outcome):
        scan["results"] = [spf(outcome)]
        p.post("/assessments", domain_id=did)
        rows = p.get("/findings").json()
        assert len(rows) == 1
        return rows[0]
    f = run(O.FAIL)
    assert f["status"] == "OPEN"
    path = f"/findings/{f['id']}"
    assert p.patch(path, status="RESOLVED").status_code == 409
    assert p.patch(path, status="ACCEPTED_RISK").status_code == 422
    assert p.patch(path, assigned_to=str(uuid.uuid4())).status_code == 422
    assert p.patch(path, status="IN_PROGRESS", note="on it").status_code == 200
    assert run(O.FAIL)["status"] == "IN_PROGRESS"
    assert run(O.UNKNOWN)["status"] == "IN_PROGRESS"
    assert run(O.PASS)["status"] == "RESOLVED"
    assert run(O.FAIL)["status"] == "REOPENED"
    assert [h["action"] for h in p.get(path).json()["history"]] == ["IN_PROGRESS", "VERIFIED_FIXED", "REOPENED"]


def test_plan_limits(person, verified, scan):
    p = person("a@example.com", "Org")
    did = verified(p, "a.co.zw")
    assert p.post("/domains", name="b.co.zw").status_code == 403
    codes = [p.post("/assessments", domain_id=did).status_code for _ in range(6)]
    assert codes == [202] * 5 + [403]


def test_queue_failure_is_reported(person, verified, monkeypatch):
    p = person("a@example.com", "Org")
    did = verified(p, "a.co.zw")

    def down(**k):
        raise ConnectionError
    monkeypatch.setattr(tasks.run_assessment, "apply_async", down)
    assert p.post("/assessments", domain_id=did).status_code == 503
    assert p.get("/assessments").json()[0]["status"] == "FAILED"


def test_crash_marks_assessment_failed(person, verified, scan, monkeypatch):
    p = person("a@example.com", "Org")
    did = verified(p, "a.co.zw")

    def boom(*a):
        raise RuntimeError("secret detail")
    monkeypatch.setattr(tasks, "run_all", boom)
    p.post("/assessments", domain_id=did)
    a = p.get("/assessments").json()[0]
    assert a["status"] == "FAILED" and "secret" not in a["error"]


def test_report_and_privacy_score(person, verified, scan):
    p = person("a@example.com", "<b>Org</b>")
    did = verified(p, "a.co.zw")
    c = p.post("/compliance/assessments").json()
    ids = [x["id"] for x in c["framework"]["controls"]]
    done = p.post(f"/compliance/assessments/{c['id']}/responses",
                  responses=[{"control_id": i, "status": "IMPLEMENTED"} for i in ids]).json()
    assert done["completed_at"] and done["score"]["score"] == 100
    bad = [{"control_id": "nope", "status": "IMPLEMENTED"}]
    assert p.post(f"/compliance/assessments/{c['id']}/responses", responses=bad).status_code == 422
    scan["results"] = [spf(O.FAIL)]
    a = p.post("/assessments", domain_id=did).json()
    full = p.get(f"/assessments/{a['id']}").json()
    assert full["score"]["categories"]["privacy"]["self_reported"] and full["status"] == "COMPLETED"
    pdf = p.get(f"/assessments/{a['id']}/report.pdf")
    assert pdf.content[:5] == b"%PDF-"


def test_admin_needs_flag_and_two_step(person, db):
    p = person("a@example.com")
    assert p.get("/admin/overview").status_code == 404
    db.scalar(select(User)).is_platform_admin = True
    db.commit()
    assert p.get("/admin/overview").status_code == 403
    secret = p.post("/auth/mfa/setup").json()["secret"]
    p.post("/auth/mfa/enable", code=pyotp.TOTP(secret).now())
    assert p.get("/admin/overview").json()["health"]["database"]
    for path in ("organisations", "assessments", "audit-log"):
        assert p.get(f"/admin/{path}").status_code == 200


def test_every_route_needs_login():
    from fastapi.testclient import TestClient

    from app.main import app
    public = {"/api/v1/auth/" + x for x in ("register", "resend-verification", "verify-email", "login",
                                            "forgot-password", "reset-password", "options", "google/start",
                                            "google/callback")} | {"/api/health"}
    c = TestClient(app, headers={"Origin": "http://localhost:3900", "X-Organisation-Id": str(uuid.uuid4())})
    for path, methods in app.openapi()["paths"].items():
        for m in methods:
            if path not in public:
                url = path.replace("{", "").replace("}", "")
                url = "/".join(str(uuid.uuid4()) if part.endswith("_id") or part == "cid" else part
                               for part in url.split("/"))
                assert c.request(m, url, json={}).status_code == 401, (m, path)


def outbox(to):
    import email
    import email.policy

    from app.core.config import get_settings
    ms = [email.message_from_bytes(f.read_bytes(), policy=email.policy.default)
          for f in (get_settings().storage_dir / "outbox").glob("*.eml")]
    return [m for m in ms if m["To"] == to]


def test_preferences_are_saved_per_person_and_checked(person):
    a, b = person("a@example.com"), person("b@example.com")
    want = a.get("/account/preferences").json() | {"theme": "dark", "accent": "violet", "hidden": ["history"]}
    assert a.req("PUT", "/account/preferences", want).json() == want == a.get("/account/preferences").json()
    assert b.get("/account/preferences").json()["theme"] == "light"
    assert a.req("PUT", "/account/preferences", want | {"accent": "red;}"}).status_code == 422
    assert a.patch("/account", name="  New   Name ").json()["name"] == "New Name"
    assert a.patch("/account", name="   ").status_code == 422


def test_change_password_logs_out_other_devices(person):
    from fastapi.testclient import TestClient

    from app.main import app
    p = person("a@example.com")
    other = TestClient(app, headers={"Origin": "http://localhost:3900", "User-Agent": "Phone"})
    other.post("/api/v1/auth/login", json={"email": p.email, "password": PW})
    assert p.post("/account/password", current="wrong", new="another long password").status_code == 400
    assert p.post("/account/password", current=PW, new="short").status_code == 422
    assert p.post("/account/password", current=PW, new="another long password").status_code == 200
    assert other.get("/api/v1/auth/me").status_code == 401 and p.get("/auth/me").status_code == 200
    assert any("password was changed" in m["Subject"] for m in outbox(p.email))


def test_sessions_belong_to_one_person(person):
    from fastapi.testclient import TestClient

    from app.main import app
    p, q = person("a@example.com"), person("b@example.com")
    other = TestClient(app, headers={"Origin": "http://localhost:3900", "User-Agent": "Phone"})
    other.post("/api/v1/auth/login", json={"email": p.email, "password": PW})
    rows = p.get("/account/sessions").json()
    assert len(rows) == 2 and sum(r["current"] for r in rows) == 1
    phone = next(r["id"] for r in rows if not r["current"])
    assert q.req("DELETE", f"/account/sessions/{phone}").status_code == 404
    assert p.req("DELETE", f"/account/sessions/{phone}").status_code == 200
    assert other.get("/api/v1/auth/me").status_code == 401
    mine = p.get("/account/sessions").json()[0]["id"]
    assert p.req("DELETE", f"/account/sessions/{mine}").status_code == 409


def test_emails_follow_each_persons_choice(person, verified, scan):
    a = person("a@example.com", "Org")
    b = person("b@example.com").join(a, "VIEWER")
    b.req("PUT", "/account/preferences", {"email_serious": False, "email_done": False})
    did = verified(a, "a.co.zw")
    scan["results"] = [spf(O.FAIL)]
    a.post("/assessments", domain_id=did)
    assert [m["Subject"] for m in outbox("a@example.com")] == ["1 serious problem on a.co.zw"]
    assert not outbox("b@example.com")
    a.post("/assessments", domain_id=did)  # the same problem is not announced twice
    assert len(outbox("a@example.com")) == 1
    b.req("PUT", "/account/preferences", {"email_done": True})
    a.post("/assessments", domain_id=did)
    assert [m["Subject"] for m in outbox("b@example.com")] == ["Assessment finished for a.co.zw"]


def test_report_settings(person, verified, scan):
    a = person("a@example.com", "Org")
    b = person("b@example.com").join(a, "ADMIN")
    good = {"colour": "violet", "prepared_by": "<b>Me</b>", "intro": "Hello", "evidence": False, "passed": False}
    assert b.req("PUT", "/organisation/report", good).status_code == 403
    assert a.req("PUT", "/organisation/report", good | {"colour": "url(x)"}).status_code == 422
    assert a.req("PUT", "/organisation/report", good).json()["report"]["colour"] == "violet"
    did = verified(a, "a.co.zw")
    scan["results"] = [spf(O.FAIL)]
    run = a.post("/assessments", domain_id=did).json()
    assert a.get(f"/assessments/{run['id']}/report.pdf").content[:5] == b"%PDF-"


def test_live_log_is_kept_and_private(person, verified, scan):
    a, b = person("a@example.com", "Org"), person("b@example.com", "Other")
    did = verified(a, "a.co.zw")
    scan["results"] = [spf(O.FAIL)]
    run = a.post("/assessments", domain_id=did).json()
    log = a.get(f"/assessments/{run['id']}").json()["log"]
    assert [x["text"] for x in log] == ["DNS TXT a.co.zw: 1 found", "Working out your score"]
    assert b.get(f"/assessments/{run['id']}").status_code == 404


def test_a_lost_live_log_does_not_stop_the_scan(person, verified, scan, monkeypatch):
    import redis

    from app.services import livelog

    class Down:
        def __getattr__(self, _):
            raise redis.ConnectionError
    a = person("a@example.com", "Org")
    did = verified(a, "a.co.zw")
    monkeypatch.setattr(livelog, "client", Down())
    scan["results"] = [spf(O.FAIL)]
    run = a.post("/assessments", domain_id=did).json()
    assert a.get(f"/assessments/{run['id']}").json()["status"] in ("COMPLETED", "PARTIAL")
