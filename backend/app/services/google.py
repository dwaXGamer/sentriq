"""Login with Google: OpenID Connect authorization code flow with PKCE, all on the server.

The ID token comes straight from Google over HTTPS in exchange for our secret, so its claims are checked
but its signature does not have to be (OpenID Connect Core 3.1.3.7).
"""
import base64
import hashlib
import json
import time
from urllib.parse import urlencode

import httpx

from app.core.config import get_settings

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = ("https://accounts.google.com", "accounts.google.com")


class GoogleError(Exception):
    pass


def configured() -> bool:
    s = get_settings()
    return bool(s.google_client_id and s.google_client_secret)


def redirect_uri() -> str:
    return f"{get_settings().web_origin}/api/v1/auth/google/callback"


def login_url(state: str, nonce: str, verifier: str) -> str:
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return f"{AUTH_URL}?" + urlencode({
        "client_id": get_settings().google_client_id, "redirect_uri": redirect_uri(), "response_type": "code",
        "scope": "openid email profile", "state": state, "nonce": nonce, "code_challenge": challenge,
        "code_challenge_method": "S256", "prompt": "select_account"})


def exchange(code: str, verifier: str) -> str:
    s = get_settings()
    try:
        r = httpx.post(TOKEN_URL, timeout=10, data={
            "code": code, "client_id": s.google_client_id, "client_secret": s.google_client_secret,
            "redirect_uri": redirect_uri(), "grant_type": "authorization_code", "code_verifier": verifier})
        r.raise_for_status()
        return r.json()["id_token"]
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        raise GoogleError("exchange failed") from exc


def claims(id_token: str, nonce: str) -> dict:
    try:
        part = id_token.split(".")[1]
        c = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
        good = (c["iss"] in ISSUERS and c["aud"] == get_settings().google_client_id and c["exp"] > time.time()
                and c["nonce"] == nonce and c["sub"] and c["email"])
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        raise GoogleError("bad token") from exc
    if not good:
        raise GoogleError("claims do not match")
    return c


def owns_email(c: dict) -> bool:
    """Google only vouches for an address today if it is Gmail or a Google Workspace one."""
    return c.get("email_verified") is True and (c["email"].lower().endswith("@gmail.com") or bool(c.get("hd")))
