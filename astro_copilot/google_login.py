"""Sign in with Google (optional). Setup steps: GOOGLE_LOGIN_SETUP.md.

1. /google/start sends the browser to Google's own sign-in page.
2. The person signs in there. Eos never sees their Google password.
3. Google sends them back to /google/callback with a one-time code.
4. This server swaps the code for an ID token, directly with Google, and signs them in.

Three secrets made in step 1 protect this: `state` (the reply belongs to this browser),
`nonce` (the token belongs to this sign-in) and PKCE's verifier (a stolen code is useless).
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from contextlib import closing
from urllib.parse import urlencode, urlsplit

import requests
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from .accounts import _db, _start_session

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = ("https://accounts.google.com", "accounts.google.com")
COOKIE, PATH = "eos_google", "/api/account/google"

router = APIRouter(prefix=PATH)


def configured() -> bool:
    return bool(_env("GOOGLE_CLIENT_ID") and _env("GOOGLE_CLIENT_SECRET"))


def _env(name: str) -> str:
    return os.getenv(name, "").strip()


def _site() -> str:
    """Eos's one official address. Google only sends people back to addresses you registered."""
    return (_env("EOS_URL") or "http://127.0.0.1:8000").rstrip("/")


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _home(result: str) -> RedirectResponse:
    reply = RedirectResponse(f"{_site()}/?google={result}", 303)
    reply.delete_cookie(COOKIE, path=PATH)
    return reply


@router.get("/start")
def start(request: Request):
    if not configured():
        return _home("off")
    if request.headers.get("host") != urlsplit(_site()).netloc:
        return RedirectResponse(f"{_site()}{PATH}/start", 303)  # e.g. localhost -> 127.0.0.1
    state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    reply = RedirectResponse(AUTH_URL + "?" + urlencode({
        "client_id": _env("GOOGLE_CLIENT_ID"), "redirect_uri": f"{_site()}{PATH}/callback",
        "response_type": "code", "scope": "openid profile", "state": state, "nonce": nonce,
        "code_challenge": _b64(hashlib.sha256(verifier.encode()).digest()),
        "code_challenge_method": "S256", "prompt": "select_account",
    }), 303)
    # "lax", because this cookie must come along when Google sends the browser back
    reply.set_cookie(COOKIE, f"{state}.{nonce}.{verifier}", max_age=600, httponly=True, samesite="lax",
                     path=PATH, secure=_site().startswith("https"))
    return reply


@router.get("/callback")
def callback(request: Request, state: str = "", code: str = "", error: str = ""):
    parts = request.cookies.get(COOKIE, "").split(".")
    if not configured() or len(parts) != 3 or not hmac.compare_digest(state.encode(), parts[0].encode()):
        return _home("failed")
    if error or not code:
        return _home("cancelled" if error == "access_denied" else "failed")
    claims = _claims(code, parts[1], parts[2])
    if not claims:
        return _home("failed")

    name = " ".join(str(claims.get("given_name") or claims.get("name") or "Google user").split())[:40]
    sub, reply = claims["sub"], _home("ok")
    with closing(_db()) as con, con:
        # A password username can't contain ":", so these can never clash. The random
        # bytes are not a hash of anything, so no password opens this account.
        con.execute("INSERT OR IGNORE INTO users (username, salt, hash, google_sub) VALUES (?, ?, ?, ?)",
                    (f"google:{sub}", secrets.token_bytes(16), secrets.token_bytes(64), sub))
        con.execute("UPDATE users SET display = ? WHERE google_sub = ?", (name, sub))
        user = con.execute("SELECT id FROM users WHERE google_sub = ?", (sub,)).fetchone()[0]
        _start_session(con, reply, user)
    return reply


def _claims(code: str, nonce: str, verifier: str) -> dict | None:
    """Swap the code for an ID token and check it. The token comes straight from Google
    over https, so (per OpenID Connect) its signature doesn't have to be checked as well."""
    try:
        resp = requests.post(TOKEN_URL, timeout=10, allow_redirects=False, data={
            "code": code, "client_id": _env("GOOGLE_CLIENT_ID"), "client_secret": _env("GOOGLE_CLIENT_SECRET"),
            "redirect_uri": f"{_site()}{PATH}/callback", "grant_type": "authorization_code",
            "code_verifier": verifier})
        if resp.status_code != 200:
            print("Google sign-in refused:", resp.json().get("error"))  # e.g. invalid_client; never the secret
            return None
        payload = resp.json()["id_token"].split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        good = (claims["iss"] in ISSUERS and claims["aud"] == _env("GOOGLE_CLIENT_ID")
                and claims["exp"] > time.time() and isinstance(claims["sub"], str) and claims["sub"]
                and hmac.compare_digest(str(claims["nonce"]).encode(), nonce.encode()))
    except (requests.RequestException, KeyError, ValueError, TypeError, IndexError, AttributeError):
        return None
    return claims if good else None
