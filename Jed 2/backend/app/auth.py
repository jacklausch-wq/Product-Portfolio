from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import os

from fastapi import Depends, Header, HTTPException

from .db import pool

# pbkdf2-sha256 parameters. Iterations chosen to be slow enough to blunt offline
# guessing yet cheap enough for a phone that uploads a batch every 15 min / 60 s.
_ALGO = "pbkdf2_sha256"
_ITERATIONS = 120_000


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITERATIONS)
    return f"{_ALGO}${_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt_hex, hash_hex = stored.split("$")
        if algo != _ALGO:
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iters))
        return hmac.compare_digest(dk.hex(), hash_hex)
    except (ValueError, binascii.Error):
        return False


def _parse_basic(header: str | None) -> tuple[str, str] | None:
    """Decode an HTTP Basic Authorization header into (username, password)."""
    if not header or not header.lower().startswith("basic "):
        return None
    try:
        raw = base64.b64decode(header[6:]).decode("utf-8")
    except (ValueError, binascii.Error, UnicodeDecodeError):
        return None
    if ":" not in raw:
        return None
    user, pw = raw.split(":", 1)
    return user, pw


_UNAUTH = HTTPException(
    status_code=401,
    detail="Authentication required",
    headers={"WWW-Authenticate": 'Basic realm="Jed"'},
)


async def current_user(authorization: str | None = Header(default=None)) -> dict:
    """Auth dependency: any valid Jed account. Guards ingest + all read endpoints,
    so nothing on the API is reachable without credentials."""
    creds = _parse_basic(authorization)
    if creds is None:
        raise _UNAUTH
    username, password = creds
    row = await pool().fetchrow(
        "SELECT username, password_hash, is_admin FROM users WHERE username = $1", username
    )
    # Verify even when the user is missing (compare against a dummy hash) so response
    # time doesn't reveal which usernames exist.
    stored = row["password_hash"] if row else "pbkdf2_sha256$1$00$00"
    ok = verify_password(password, stored)
    if not row or not ok:
        raise _UNAUTH
    return {"username": row["username"], "is_admin": row["is_admin"]}


async def require_admin(user: dict = Depends(current_user)) -> dict:
    """Auth dependency: an admin account (you). Guards user management."""
    if not user["is_admin"]:
        raise HTTPException(status_code=403, detail="Admin privilege required")
    return user
