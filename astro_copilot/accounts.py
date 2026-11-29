"""Optional sign-in: saves a user's places and settings so they follow the account.

Everything is in one SQLite file (eos_users.db) on this computer. We never store a
password, only a salted scrypt hash of it. We never store a session token either,
only its SHA-256, so a stolen copy of the file can't be used to sign in.
"""
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

DB_PATH = Path(os.getenv("EOS_DB") or Path(__file__).resolve().parent.parent / "eos_users.db")
COOKIE = "eos_session"
SESSION_SECONDS = 30 * 24 * 3600
MAX_FAILS, LOCK_SECONDS = 5, 300

router = APIRouter(prefix="/api/account")
_fails: dict[str, list[float]] = {}
_lock = threading.Lock()


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=30, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=200)


class Password(BaseModel):
    password: str = Field(min_length=1, max_length=200)


class SavedPlace(BaseModel):
    label: str = Field(max_length=40)
    name: str = Field(max_length=300)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    timezone: str | None = Field(default=None, max_length=60)
    population: int | None = None


class SavedData(BaseModel):
    places: list[SavedPlace] = Field(max_length=50)
    current: int = Field(default=0, ge=0)
    gear: Literal["naked_eye", "binoculars", "telescope"] = "naked_eye"
    until: Literal[4, 6, 8, 12] = 6
    h24: bool = False
    night: Literal["auto", "on", "off"] = "auto"


def _db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE,
            salt BLOB NOT NULL, hash BLOB NOT NULL, data TEXT);
        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY, expires REAL NOT NULL,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE);
    """)
    columns = {row[1] for row in con.execute("PRAGMA table_info(users)")}
    for name in ("google_sub", "display"):  # added later, for Google sign-in
        if name not in columns:
            try:
                con.execute(f"ALTER TABLE users ADD COLUMN {name} TEXT")
            except sqlite3.OperationalError:
                pass  # another request added it a moment ago
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_google ON users (google_sub)")
    return con


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def same_site(request: Request) -> None:
    """Refuse requests that another website makes the browser send."""
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).netloc != request.headers.get("host"):
        raise HTTPException(403, "Wrong website.")


def current_user(request: Request) -> tuple[int, str]:
    token = request.cookies.get(COOKIE)
    if token:
        with closing(_db()) as con:
            row = con.execute(
                "SELECT u.id, u.username FROM sessions s JOIN users u ON u.id = s.user_id "
                "WHERE s.token = ? AND s.expires > ?", (_token_hash(token), time.time())).fetchone()
        if row:
            return row
    raise HTTPException(401, "Please sign in.")


def _start_session(con: sqlite3.Connection, response: Response, user_id: int) -> None:
    token = secrets.token_urlsafe(32)
    con.execute("DELETE FROM sessions WHERE expires < ?", (time.time(),))
    con.execute("INSERT INTO sessions VALUES (?, ?, ?)",
                (_token_hash(token), time.time() + SESSION_SECONDS, user_id))
    # httponly: the page's own scripts can't read it. Add secure=True if hosted over https.
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite="strict")


def _check_not_locked(key: str) -> None:
    with _lock:
        recent = [t for t in _fails.get(key, []) if time.time() - t < LOCK_SECONDS]
        _fails[key] = recent
        if len(recent) >= MAX_FAILS:
            raise HTTPException(429, "Too many wrong tries. Wait 5 minutes.")
        recent.append(time.time())  # counts as a failure until the password proves right


def _password_ok(con: sqlite3.Connection, username: str, password: str) -> int | None:
    key = username.lower()
    _check_not_locked(key)
    row = con.execute("SELECT id, salt, hash FROM users WHERE username = ?", (username,)).fetchone()
    salt, expected = (row[1], row[2]) if row else (b"0" * 16, b"0" * 64)
    matches = hmac.compare_digest(_hash(password, salt), expected)  # same work either way
    if not (row and matches):
        return None
    with _lock:
        _fails.pop(key, None)
    return row[0]


@router.post("/signup", dependencies=[Depends(same_site)])
def sign_up(body: Credentials, response: Response):
    salt = secrets.token_bytes(16)
    with closing(_db()) as con, con:
        try:
            user = con.execute("INSERT INTO users (username, salt, hash) VALUES (?, ?, ?)",
                               (body.username, salt, _hash(body.password, salt))).lastrowid
        except sqlite3.IntegrityError:
            raise HTTPException(409, "That username is taken. Pick another one.")
        _start_session(con, response, user)
    return {"username": body.username, "data": None}


@router.post("/signin", dependencies=[Depends(same_site)])
def sign_in(body: Credentials, response: Response):
    with closing(_db()) as con, con:
        user = _password_ok(con, body.username, body.password)
        if user is None:
            raise HTTPException(401, "Wrong username or password.")
        name, data = con.execute("SELECT username, data FROM users WHERE id = ?", (user,)).fetchone()
        _start_session(con, response, user)
    return {"username": name, "data": json.loads(data) if data else None}


@router.get("/me")
def me(request: Request):
    from .google_login import configured  # here, because google_login imports this file

    try:
        user, name = current_user(request)
    except HTTPException:
        return {"username": None, "data": None, "google": configured()}
    with closing(_db()) as con:
        data, sub, display = con.execute(
            "SELECT data, google_sub, display FROM users WHERE id = ?", (user,)).fetchone()
    return {"username": display or name, "data": json.loads(data) if data else None,
            "google": configured(), "by_google": sub is not None}


@router.put("/data", dependencies=[Depends(same_site)])
def save_data(body: SavedData, user=Depends(current_user)):
    with closing(_db()) as con, con:
        con.execute("UPDATE users SET data = ? WHERE id = ?", (body.model_dump_json(), user[0]))
    return {"ok": True}


@router.post("/signout", dependencies=[Depends(same_site)])
def sign_out(request: Request, response: Response):
    with closing(_db()) as con, con:
        con.execute("DELETE FROM sessions WHERE token = ?",
                    (_token_hash(request.cookies.get(COOKIE, "")),))
    response.delete_cookie(COOKIE, httponly=True, samesite="strict")
    return {"ok": True}


@router.post("/delete", dependencies=[Depends(same_site)])
def delete_account(body: Password, response: Response, user=Depends(current_user)):
    with closing(_db()) as con, con:
        by_google = con.execute("SELECT google_sub FROM users WHERE id = ?", (user[0],)).fetchone()[0]
        if by_google:  # no password to ask for, so they type a word instead
            if body.password != "DELETE":
                raise HTTPException(401, "Type DELETE in capital letters.")
        elif _password_ok(con, user[1], body.password) is None:
            raise HTTPException(401, "Wrong password.")
        con.execute("DELETE FROM users WHERE id = ?", (user[0],))
    response.delete_cookie(COOKIE, httponly=True, samesite="strict")
    return {"ok": True}
