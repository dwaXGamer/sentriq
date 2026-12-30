"""Google itself is faked here: only the token exchange is replaced, everything after it is real."""
import base64
import json
import time
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.main import app
from app.models import User
from app.services import google
from tests.conftest import ORIGIN, PW, Person


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    monkeypatch.setattr(get_settings(), "google_client_id", "our-id")
    monkeypatch.setattr(get_settings(), "google_client_secret", "our-secret")


class Trip:
    def __init__(self, monkeypatch):
        self.http, self.mp = TestClient(app, headers=ORIGIN, follow_redirects=False), monkeypatch

    def go(self, state=None, **claims):
        r = self.http.get("/api/v1/auth/google/start")
        self.query = {k: v[0] for k, v in parse_qs(urlparse(r.headers["location"]).query).items()}
        c = {"iss": "https://accounts.google.com", "aud": "our-id", "exp": time.time() + 600, "sub": "g-1",
             "nonce": self.query["nonce"], "email": "ann@gmail.com", "email_verified": True, "name": "Ann", **claims}
        token = "h." + base64.urlsafe_b64encode(json.dumps(c).encode()).rstrip(b"=").decode() + ".s"
        self.mp.setattr(google, "exchange", lambda code, verifier: token)
        r = self.http.get("/api/v1/auth/google/callback", params={"code": "x", "state": state or self.query["state"]})
        assert r.status_code == 303
        return r.headers["location"].split("/login#")[1]

    def me(self):
        return self.http.get("/api/v1/auth/me")


@pytest.fixture
def trip(monkeypatch):
    return lambda: Trip(monkeypatch)


def test_new_person_gets_an_account_and_comes_back_to_it(trip, db):
    t = trip()
    assert t.go() == "ok"
    assert t.query["code_challenge_method"] == "S256" and t.query["redirect_uri"] == google.redirect_uri()
    assert t.me().json()["email"] == "ann@gmail.com" and t.me().json()["has_password"] is False
    assert trip().go(email="renamed@gmail.com") == "ok"  # same Google person, new address
    assert len(db.scalars(select(User)).all()) == 1
    login = t.http.post("/api/v1/auth/login", json={"email": "ann@gmail.com", "password": ""})
    assert login.status_code == 401


@pytest.mark.parametrize("bad", [{"aud": "someone-else"}, {"iss": "https://evil.example"}, {"exp": 1},
                                 {"nonce": "wrong"}, {"sub": ""}])
def test_token_for_someone_else_is_refused(trip, bad):
    t = trip()
    assert t.go(**bad) == "error=google"
    assert t.me().status_code == 401


def test_wrong_state_or_no_cookie_is_refused(trip):
    t = trip()
    assert t.go(state="forged") == "error=expired"
    r = trip().http.get("/api/v1/auth/google/callback?code=x&state=y")
    assert r.headers["location"].endswith("#error=expired")
    assert t.me().status_code == 401


def test_joins_an_account_that_already_exists(trip, person):
    p = person("ann@gmail.com")
    assert trip().go() == "ok"
    assert p.get("/auth/me").json()["google"] is True
    assert p.post("/auth/login", email="ann@gmail.com", password=PW).status_code == 200
    assert trip().go(sub="g-2") == "error=other"


def test_an_unproven_sign_up_cannot_keep_its_password(trip):
    sneaky = TestClient(app, headers=ORIGIN)
    sneaky.post("/api/v1/auth/register", json={"name": "X", "email": "ann@gmail.com", "password": PW})
    assert trip().go() == "ok"
    assert sneaky.post("/api/v1/auth/login", json={"email": "ann@gmail.com", "password": PW}).status_code == 401


def test_address_google_cannot_vouch_for(trip, person):
    person("ann@yahoo.com")
    assert trip().go(email="ann@yahoo.com") == "error=email"
    assert trip().go(email="ann@gmail.com", email_verified=False) == "error=email"
    assert trip().go(email="ann@company.co.zw", hd="company.co.zw") == "ok"


def test_two_step_login_still_applies(trip, person, db):
    person("ann@gmail.com")
    u = db.scalar(select(User))
    u.mfa_enabled = True
    db.commit()
    t = trip()
    assert t.go() == "code"
    assert t.me().status_code == 401


def test_closed_account_and_missing_keys(trip, person, db, monkeypatch):
    person("ann@gmail.com")
    db.scalar(select(User)).is_active = False
    db.commit()
    t = trip()
    assert t.go() == "error=closed"
    assert t.me().status_code == 401
    monkeypatch.setattr(get_settings(), "google_client_id", "")
    assert t.http.get("/api/v1/auth/google/start").headers["location"].endswith("#error=setup")
    assert t.http.get("/api/v1/auth/options").json() == {"google": True}
