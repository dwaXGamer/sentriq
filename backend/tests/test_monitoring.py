"""Scheduled checks and change detection. The scanner itself is replaced, everything else is real."""
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app.core.db import SessionLocal
from app.models import Assessment, Domain, Monitor, Organisation, Severity as S, now
from app.scanner.types import CheckResult, Outcome as O
from app.services import verification
from app.workers import tasks
from tests.test_api import outbox, scan, spf  # noqa: F401


def result(check, outcome=O.PASS, **evidence):
    return CheckResult(check, "dns", outcome, "a.co.zw", f"Problem with {check}", "why", "fix", S.LOW, evidence=evidence)


@pytest.fixture
def site(person, verified):
    p = person("a@example.com", "Org")
    return p, verified(p, "a.co.zw")


def check(p, did):
    assert p.post("/assessments", domain_id=did).status_code == 202


def monitor(did):
    with SessionLocal() as s:
        return s.scalar(select(Monitor).where(Monitor.domain_id == uuid.UUID(did)))


def make_due(did):
    with SessionLocal() as s:
        s.execute(update(Monitor).where(Monitor.domain_id == uuid.UUID(did)).values(next_run_at=now() - timedelta(days=90)))
        s.commit()


def titles(p):
    return [c["title"] for c in p.get("/monitoring/changes").json()]


def test_who_can_schedule_what(person, site, db):
    p, did = site
    url = "/monitoring/configurations"
    viewer, other = person("v@example.com").join(p, "VIEWER"), person("o@example.com", "Other")
    waiting = other.post("/domains", name="b.co.zw").json()["id"]
    assert other.post(url, domain_id=waiting, frequency="monthly").status_code == 409  # not proven yet
    assert viewer.post(url, domain_id=did, frequency="monthly").status_code == 403
    assert other.post(url, domain_id=did, frequency="monthly").status_code == 404
    assert p.post(url, domain_id=did, frequency="daily").status_code == 403  # not on the free plan
    assert p.post(url, domain_id=did, frequency="hourly").status_code == 422
    made = p.post(url, domain_id=did, frequency="monthly")
    assert made.status_code == 201
    one = f"{url}/{made.json()['id']}"
    assert p.post(url, domain_id=did, frequency="monthly").status_code == 409
    assert p.patch(one, frequency="daily").status_code == 403
    assert viewer.patch(one, is_active=False).status_code == 403
    assert other.patch(one, is_active=False).status_code == 404
    assert viewer.get(url).json()[0]["is_active"] and other.get(url).json()[0]["id"] is None
    assert p.patch(one, is_active=False).json()["next_run_at"] is None
    db.execute(update(Organisation).values(plan="business"))
    db.commit()
    assert p.patch(one, is_active=True, frequency="daily").json()["frequency"] == "daily"
    assert p.req("DELETE", f"/domains/{did}").status_code in (200, 204)
    assert not monitor(did).is_active and p.get(url).json() == []


def test_a_due_check_runs_once(site, scan):  # noqa: F811
    p, did = site
    p.post("/monitoring/configurations", domain_id=did, frequency="monthly")
    make_due(did)  # three months late, like a server that was switched off
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: tasks.monitor_tick(), range(2)))
    tasks.monitor_tick()
    assert scan["ran"] == 1
    assert timedelta(days=29) < monitor(did).next_run_at - now() <= timedelta(days=30)
    run = p.get("/assessments").json()[0]
    assert run["scheduled"] and run["status"] in ("COMPLETED", "PARTIAL")
    # Automatic checks do not use up the checks a person may start.
    assert [p.post("/assessments", domain_id=did).status_code for _ in range(6)] == [202] * 5 + [403]


def test_turning_it_on_does_not_repeat_a_recent_check(site, scan):  # noqa: F811
    p, did = site
    check(p, did)
    p.post("/monitoring/configurations", domain_id=did, frequency="monthly")
    tasks.monitor_tick()
    assert scan["ran"] == 1 and monitor(did).next_run_at > now() + timedelta(days=29)


def test_changes_are_found_and_only_told_once(site, scan):  # noqa: F811
    p, did = site
    ca = "CN=YR1,O=Let's Encrypt,C=US"
    scan["results"] = [spf(O.PASS), result("mx.valid", mail_servers=["b", "a"]), result("cert.trusted", issuer=ca)]
    check(p, did)
    assert titles(p) == []  # the first check is the starting point
    scan["results"] = [spf(O.PASS), result("mx.valid", mail_servers=["a", "b"]),
                       result("cert.trusted", issuer=ca.replace("YR1", "YR2"))]
    check(p, did)
    assert titles(p) == []  # another order, or another certificate of the same company, is not news
    scan["results"] = [spf(O.UNKNOWN), result("mx.valid", O.UNKNOWN)]
    check(p, did)
    assert titles(p) == []  # could not look
    p.post("/monitoring/configurations", domain_id=did, frequency="monthly")
    scan["results"] = [spf(O.FAIL), result("mx.valid", mail_servers=["evil"]), result("cert.trusted", issuer=ca)]
    make_due(did)
    tasks.monitor_tick()
    rows = {c["kind"]: c for c in p.get("/monitoring/changes").json()}
    assert set(rows) == {"problem", "config", "score"}
    assert rows["config"]["detail"] == {"before": "a, b", "after": "evil"}  # compared across the gap
    assert rows["score"]["tone"] == "worse"
    assert [m["Subject"] for m in outbox("a@example.com")] == ["1 serious problem on a.co.zw"]
    make_due(did)
    tasks.monitor_tick()
    assert len(titles(p)) == 3 and len(outbox("a@example.com")) == 1  # nothing new, so silence
    scan["results"][0] = spf(O.PASS)
    make_due(did)
    tasks.monitor_tick()
    assert {c["kind"] for c in p.get("/monitoring/changes").json()[:2]} == {"fixed", "score"}
    assert "1 change on a.co.zw" in [m["Subject"] for m in outbox("a@example.com")]
    p.req("PUT", "/account/preferences", {"email_changes": False})
    scan["results"][1] = result("mx.valid", mail_servers=["a"])
    make_due(did)
    tasks.monitor_tick()
    assert titles(p)[0] == "Mail servers changed" and len(outbox("a@example.com")) == 2


def test_unread_changes_are_per_person_and_private(person, site, scan):  # noqa: F811
    p, did = site
    friend, stranger = person("f@example.com").join(p, "VIEWER"), person("s@example.com", "Other")
    for outcome in (O.PASS, O.FAIL):
        scan["results"] = [spf(outcome)]
        check(p, did)
    assert p.get("/monitoring/unread").json()["count"] == 2
    assert p.post("/monitoring/seen").status_code == 200
    assert p.get("/monitoring/unread").json()["count"] == 0
    assert friend.get("/monitoring/unread").json()["count"] == 2
    assert stranger.get("/monitoring/changes").json() == [] and stranger.get("/monitoring/unread").json()["count"] == 0


def test_it_stops_when_ownership_is_lost(site, scan, monkeypatch, db):  # noqa: F811
    p, did = site
    p.post("/monitoring/configurations", domain_id=did, frequency="monthly")
    db.execute(update(Domain).values(verified_at=now() - timedelta(days=60)))
    db.commit()
    monkeypatch.setattr(verification.Dns, "txt", lambda s, n: [])
    make_due(did)
    tasks.monitor_tick()
    m = p.get("/monitoring/configurations").json()[0]
    assert scan["ran"] == 0 and not m["is_active"] and "still yours" in m["note"]
    assert [x["Subject"] for x in outbox("a@example.com")] == ["Monitoring stopped for a.co.zw"]
    assert p.patch(f"/monitoring/configurations/{m['id']}", is_active=True).status_code == 409


def test_it_stops_when_the_plan_gets_smaller(site, scan, db):  # noqa: F811
    p, did = site
    db.execute(update(Organisation).values(plan="business"))
    db.commit()
    p.post("/monitoring/configurations", domain_id=did, frequency="daily")
    db.execute(update(Organisation).values(plan="free"))
    db.commit()
    make_due(did)
    tasks.monitor_tick()
    assert scan["ran"] == 0 and not monitor(did).is_active


def test_it_looks_again_before_the_certificate_runs_out(site, scan):  # noqa: F811
    p, did = site
    p.post("/monitoring/configurations", domain_id=did, frequency="monthly")
    scan["results"] = [result("cert.expiry", expires=(now() + timedelta(days=25)).date().isoformat())]
    make_due(did)
    tasks.monitor_tick()
    assert timedelta(days=13) < monitor(did).next_run_at - now() < timedelta(days=16)


def test_it_waits_for_a_check_already_running(site, scan, db):  # noqa: F811
    p, did = site
    p.post("/monitoring/configurations", domain_id=did, frequency="monthly")
    d = db.get(Domain, uuid.UUID(did))
    db.add(Assessment(organisation_id=d.organisation_id, domain_id=d.id, status="RUNNING"))
    db.commit()
    make_due(did)
    tasks.monitor_tick()
    assert scan["ran"] == 0 and monitor(did).next_run_at < now() + timedelta(minutes=11)


def test_a_failed_check_is_tried_again_the_next_day(site, scan, monkeypatch):  # noqa: F811
    p, did = site
    p.post("/monitoring/configurations", domain_id=did, frequency="monthly")

    def boom(*a):
        raise RuntimeError
    monkeypatch.setattr(tasks, "run_all", boom)
    make_due(did)
    tasks.monitor_tick()
    assert monitor(did).is_active and monitor(did).next_run_at < now() + timedelta(days=1, minutes=1)
